# 天正 T20 + AutoCAD 2024 DWG 对象解析原理报告（阶段版）

时间：2026-12-23T21:35:25Z
样本：`TZ2018.dwg`（AC1032，69,637 B，md5 a1dd9892a51d3a456c6f73ab3442d06d）
目标文件：`TZ_tch_kernal.arx`、`TZ_tch_initstart.arx`、`acdb24.dll`

## 0. 结论摘要

1. 天正 T20 图形对象是注册到 AutoCAD 的 **自定义 AcDbObject / AcDbEntity 类**：天正类名 `TDb*` 注册时同时给出 DWG 持久化类名 `TCH_*`（如 `TDbWall` ↔ `TCH_WALL`，类号 522）。
2. 每个对象物理上仍是标准 DWG 对象：**对象头 + 主位流 + 文本流 + 句柄流**；T20 只是在 `dwgInFields` 里对“主位流之外的文本流”做私有编码，并把数值存成字符串，把字符串解密回去。
3. 自研解析器已经能：
   - 读 AC1032 对象表、句柄表、类表、共用实体头；
   - 定位每个对象的文本流、主位流、句柄流；
   - 用真实天正对象复现 `TEntityBase::DwgInFields` 的版本、WCS-GUID、seed、双精度字段、属性名/值文本；
   - 复现 `TgDataEncrypt` 的 base-26 + XOR 解码。
4. 仍有未解的精确边界：`TEntityBase` flags 后的 pointer list 计数、`TEntityField` 的 main/text/handle 三流分界、`this[0x120]` 逐对象 key 的取得位置。详见第 7 节。因此本报告是“原理与已验证层”的阶段版，不是“所有 TCH 字段已解完”的终版。

---

## 1. 天正类注册（静态逆向已确认）

`TZ_tch_kernal.arx` 的 `rxInit` 函数链调用 `AcRxClass::newAcRxClass`，每类给出：

- C++ 名：`TDbWall` / `TDbText` / `TDbOpening` ...
- DWG 类名：`TCH_WALL` / `TCH_TEXT` / `TCH_OPENING` ...
- 父类：`TDbCurveEntity` / `TDbEntity` / `AcDbBlockReference` ...
- 代理类描述字符串：`TCH_KERNAL|缺乏解释器天正图形看不见, 请下载天正插件|网址: www.tangent.com.cn`

保存到 DWG 的 `AcDb:Classes` 段后，就是实测样本里的类表：

- 520 `TDbConfig` / `TCH_DBCONFIG`
- 522 `TDbWall` / `TCH_WALL`（2 个对象）
- 523 `TDbOpening` / `TCH_OPENING`（4）
- 524 `TDbColumn` / `TCH_COLUMN`（1）
- 525 `TDbText` / `TCH_TEXT`（11）
- 526 `TDbDimension2` / `TCH_DIMENSION2`（6）
- 527 `TDbSymbIndexPointer` / `TCH_INDEXPOINTER`
- 528 `TDbSymbSection` / `TCH_SYMB_SECTION`
- 529 `TDbDrawingName` / `TCH_DRAWINGNAME`
- 530 `TDbMText` / `TCH_MTEXT`
- 531 `TDbRadiusDim`（1）
- 532 `TDbRectStair`（1）
- 541 `TDbMultiStair`（1）
- 542 `TDbParallelStair`（1）
- 543 `TDbMountRoof`（1）
- 544 `TDbSymbDrawingIndex`（1）
- 545 `TDbBuildingManager`（1）
- 546 `TDbOpeningDetailManager`（1）
- 其余 531–546 见 `t20_class_map.json`（110 条记录，含 11 个抽象基类、107 个不同 DWG 类名；`TCH_OPENING` 有 3 个 C++ 类共用，`TCH_CORNER_WINDOW` 有 2 个）。

## 2. DWG 物理布局（ACadSharp + 实测）

每个 AC1032 对象在 `AcDb:AcDbObjects` 内的布局：

```
[modular short size]
[modular char handleSizeBits]
[object header: type / handle / EED / xdict 等]
[对象主数据位流，从对象初始位开始，走到文本流之前]
[文本流：若干 ReadVariableText（bit-short 长度 + UTF-16LE 字符）]
[句柄流：handle reference（form: code<<4|counter）]
[末尾 CRC16]
```

关键公式（与 ACadSharp `DwgObjectReader.getEntityType()` 一致）：

- `handleSectionOffset = 对象数据起始位 + size*8 - handleSizeBits`
- 文本流不是独立指针，而是从 `handleSectionOffset - 1` 的 flag 位向前找：flag=1 时长度字段在 `handleSectionOffset - 16` 的 16 位小端，高位置一继续读高位；`textStart = handleSectionOffset - textSize`。
- 实测 `handle 0x2bc`：
  - 对象区文件偏移 `101356`
  - `size=1825`、`handle_bits=292`
  - `handleSectionOffset/text` 边界：`textStart=811657`、`handleStart=825188`
  - 主位流盘踞 `811029..811657` 共 612 bits，文本流 `811657..825171`，句柄流 `825188..825480`。
- 句柄曲线：`form=0x52` code=5 直读 2 字节 handle `0x267`；`0x42` code=4 直读两字节 `0x33b`；`0x40` = 空 handle；`code 6/8` 相对 ±1；`code A/C` 相对加减偏移。

已核对：该对象 CRC 正确，句柄与 `AcDb:Handles` 条目的 handle 并集一致。

## 3. 继承与 `dwgInFields` 调用链

- `TDbCurveEntity::dwgInFields`（0x1c468690）：
  1. `AcDbObject::assertWriteEnabled`
  2. `AcDbEntity::dwgInFields`
  3. 调 `TEntityBase::DwgInFields(this+0x18, filer)`

- `TDbBaseWall::dwgInFields`（0x1c0c8f20）：
  1. 调 `TDbCurveEntity::dwgInFields`
  2. 读 TDbBaseWall 自己的 version 字节（`>2` 返回 0x12d）
  3. version<2：旧格式直接读 fields + 五个 `AcDbSoftPointerId` 列表
  4. version==2：`TDReadItem/ TDReadDouble(TchGeLib::g_nSaveTArchVer, this[0x120], ...)` 读 Point3d×2、double Bulge、uchar Weight、double×2、六个 SoftPointerId 列表
  5. `filer->filerStatus()`

- `TDbText::dwgInFields`（0x1c36c6d0）：走 `TDbCurveEntity::dwgInFields` 后读自己的 version（>4 返回 0x12d）；version>=3 时用 `this[0x120]` 解密读 HardPointerId、Point3d、double×2、uchar、uchar 及两个可选 SoftPointerId。

## 4. `TEntityBase::DwgInFields`（0x1c460a00）逐字段

流程（对象版本 `objVer<=0x0c`）：

1. 读 1 字节 `objVer`，`>0xc` 返回 `0x12d`。
2. 读 1 字节 `g_nSaveTArchVer`（样本 0x13=19）。
3. 若 `objVer<9`：旧布局：
   - optional doubles、清两个 TDPtrList、读 version>3 的 uchar flags（bit0/bit1 触发两个 SoftPointerId 列表）；
   - `this[0x108]=seed=0`，`this[0x120]=0`。
4. 若 `objVer>=9`（真实样本走这条）：
   - `objVer>=10` 时：
     - 读 **WCS GUID** 字符串（`filer +0xc0`）；
     - 调用 `Layout2Wcs(objVer, guid) -> seed`，存 `this[0x108]`；
   - `TDReadDouble(saveVer, seed, ..., this+8)`
   - `TDReadDouble(saveVer, seed, ..., this+0x10)`
   - 清 `TDPtrList`（this+0x20, this+0x60）
   - `TDReadItem uchar -> flags`
   - flags bit0=1：`TDReadItem uchar -> count1`，再循环 count1 次 `TDReadItem(AcDbSoftPointerId*)`
   - flags bit1=1：`TDReadItem uchar -> count2`，再循环 count2 次 `TDReadItem(AcDbSoftPointerId*)`
   - `this+0xa0` = `TDbEntityField` 同类字段表（`TDbXDataMap` 的核心）
   - `this+0xd0` 子对象 `vtable+0x20(this+0xd0,filer)`
   - 读 `this+0x118` 字符串
   - `TDReadItem uchar -> this[0x120]`（**对象后续字段的统一加密 key 索引**）
5. 返回 `filer->filerStatus()`。

### 4.1 `Layout2Wcs` 的 seed 算法

`TEntityBase::Layout2Wcs` 0x1c465530，objVer<0x13 时取 GUID 的固定位置字符：

```
GetAt(4), GetAt(0x10), GetAt(0x1e) -> 三个字符数字
seed = d1*100 + d2*10 + d3
```

样本 GUID `{F8F0F12F-9389-49FC-835D-8C86C6EEEEDB}` 在 4/16/30 位是 `9,0,6` → **seed=96**。

## 5. `TgDataEncrypt` 数值编码（真实反编译确认）

### 5.1 入口

- `TDReadDouble(saveVer, seed, filer, double*)` @0x1c471910
- `TDReadItem` 模板（uint8/uint16/uint32/int32/…、AcDbSoftPointerId 等）@0x471ed0–0x472420
- `TDReadItem(AcDbSoftPointerId*)` @0x4722d0 直接转 `filer vtable+0x98`，不解密。
- `ver < 0x10`：直接 `filer` 原读。
- `ver >= 0x10`：读文本串 → `FUN_1c472690(ver,seed,s)` 解码 → `_wtoi`/`_wtof` 取数值。

### 5.2 参数表 `FUN_1c4f0af0(ver, seed) -> (B, C)`

- `ver < 0x11`：`B=0x528, C=0x41`
- `ver==0x12` / `0x13` 按 seed 分段线性：

```
0x12:
  k<5      : B=10k+0x72,  C=8k+0x76
  5<=k<10  : B=11k+0x93,  C=8k+0xda
  10<=k<15 : B=13k+0x13a, C=8k+0x13e
  15<=k<20 : B=15k+0x9d,  C=8k+0x1a2
  k>=20    : B=18k+0xd6,  C=3k+0x206
0x13:
  k<20     : B=10k+0x68,  C=5k+0xda
  20<=k<40 : B=11k+0x89,  C=(k+0x67)*6
  40<=k<55 : B=13k+0x144, C=7k+0x76
  55<=k<90 : B=15k+0x9d,  C=8k+0xda
  k>=90    : B=8k+0xdf,   C=(k+0x6a)*3
其他 >0x10:
  k<100    : B=0x9d2+k,   C=0xdf
  k>=100   : B=0x9d2,     C=0xc6
```

样本 `ver=19, seed=96`：`B=991(0x3DF), C=606(0x25E)`，`keybyte=(B>>8)&0xff = 0x03`。

### 5.3 编解码流程

编码一个数值字符串：

1. `double` 用 `"%.16f"`，整数用 `"%d"`；
2. 在文本前插入随机前缀字符（写侧规则与读侧删除规则必须配对）；
3. 每个字符 `b = plain_byte ^ keybyte`；
4. `hi = b // 26`，`lo = b % 26`，保存为两个 wchar：`C+hi, C+lo`。

解码（`FUN_1c4f0cc0`）：

1. 每对 wchar 计算 `v = (w1-C)*26 + (w2-C)`，取低 8 位；
2. 每字符 `byte = v ^ keybyte`（keybyte 为上下文第 1 字节，来自 `B>>8`）；
3. 删除随机前缀：
   - `ver > 0x10` 且 `ver-0x12 < 2` → **删除 1 个字符**；
   - 其他 `ver > 0x10` → 删除 2 个字符；
4. 用 `_wtoi` / `_wtof` 得值。

**重要更正**：drop3 会得到假“干净”数字（`_wtof` 容忍多出来的前导数字）。真实读侧固定删 1（0x12/0x13），所以初值应为 91400.0/308.0，而不是 400.0/8.0。

## 6. 真实样本解析结果（`TZ2018.dwg`）

| 项 | 值 |
|---|---|
| 对象数 | 907（AcDb:AcDbObjects） |
| 句柄与 CRC | 907/907 匹配、907/907 通过 |
| 类表 | 47 类（含 27 个 TCH 类，其余为 AutoCAD/Proxy 类） |
| 类号 522 TDbWall | `0x2bc`（size 1825）、另一例 |
| 类号 525 TDbText | `0x33c` 等 11 个 |
| 类号 523 TDbOpening | `0x397` 等 4 个 |

### 6.1 `0x2bc` TDbWall

主位流起点（TEntityBase 开始）：`811029`，`objVer=0x0c`，`saveVer=0x13`，`textStart=811657`。

文本流前 7 条：

```
0  GUID {F8F0F12F-9389-49FC-835D-8C86C6EEEEDB}
1  encrypted -> 91400.0000000000000000
2  encrypted -> 308.0000000000000000
3  encrypted -> 333   (uchar 后 flags=77/0x4D)
4  encrypted -> 053   (count1=53-5=48)
5  encrypted -> 834
6  TDBXDATAMAP_BLOCK_BEGIN_
```

后续连续文本：

```
T20b2, T20b3, T20d12, T20d7, T20s1, "A级", T20s14, "砖",
T20s4, "普通砖", T20s8, T20s9, "保温层", T20u11, T20u16, T20u6,
TDBXDATAMAP_BLOCK_END_,
{FB4404A7-2317-4C60-90E7-DEE93987E6F6}
```

再接一系列加密数值（用 seed=96 解码）：

```
908, 709.0, 901, 91800.0, 31900.0, 431000.0,
504, 326, 3460, 403, 8870.080000001, 100, 700, 904, 605,
809, 709, (empty), 408.0, 906
```

可解读：`TDBXDATAMAP_BLOCK_BEGIN/END` 是天正内嵌的 **XData 属性表序列化**，字段名 `T20b*` / `T20d*` / `T20s*` / `T20u*` 分别对应 bool / double / string / unsigned 类型（至少命名规律如此）；字符串值以明文 wchar 存在，数值以加密字符串存在。

### 6.2 `0x33c` TDbText

文本流头部：GUID 同，`double0=1300.0`、`double1=704.0`，flags=191(0xBF)，接着出现 `TDBXDATAMAP_BLOCK_BEGIN_` / `T20d1` 等；与 `0x2bc` 符合同一套结构。

### 6.3 `0x397` TDbOpening

文本流头部：`double0=101900.0`、`double1=3403.0`，flags=174(0xAE)，后随 count 串与字段。

坐标量级 91,400/101,900 与建筑平面图 mm 坐标相符，也交叉支持 drop1 才是真实解码。

## 7. 尚未解决 / 禁止过度声称的地方

1. **flags→count→SoftPointerId 列表的边界未钉死**
   - 0x2bc：flags=0x4D（bit0=1）→ count1=48。但该对象句柄流只有 292 bits、其中仅 ~18 个 handle ref；主位流 612 bits 也不够 48 个“每引至少 8 bit”的标准句柄。
   - 说明 `TgDataEncrypt::TDReadItem(AcDbSoftPointerId*)` 背后的 `filer vtable+0x98` 载荷不是我们假设的 8-bit form handle reference，或者 `TEntityBase` 中 flags 的位含义/读取位点与文字伪代码存在微差；必须单独下钻 `AcDbDwgFiler` 具体实现的 `readSoftPointerId`/`readHardPointerId` 行为。
2. **0x33c TDbText 的严格分支与数据不一致**
   - flags=191 同时置 bit0/bit1；若按字面读，会把明文 `TDBXDATAMAP_BLOCK_BEGIN_` 当密文串解出杂讯，`_wtoi` 返回 0，count=(0-5)&255=251，明显不可能。说明该对象在字面 TEntityBase 顺序下有未建模的版本/代理/流重排条件，暂不能把 `0x33c` 当作“全字段已解”。
3. **`this[0x120]` 的 key 来源**
   - 源码明确由 `TEntityBase` 末尾 `TDReadItem uchar` 读取；实测后续多个字段用 seed=96 均可解，但 key 串在文本中的精确位置（以及是否与 seed 相同）尚未逐项核对完。
4. **`TEntityField::DwgIn` 的 type↔vtable 映射已静态列出**（见 `T20_entity_stream_spec.md`），但尚未用真实主位流逐个 field 验证。
5. **`TZ_tch_initstart.arx` 菜单注册链**：21.9MB ARX 的 Ghidra 全量分析超时/取消；`acrxEntryPoint` 已反汇编出 case 表（0x1c424f70 → 0x1c425320），但子函数 `0x1c45bae0`/`0x1c43f630` 尚未全部下钻，因此“为何无天正菜单/命令”仍未闭环。
6. **AutoCAD 2024 acdb24.dll**：头部 LCG 解密、段记录流、`readDwgFile` 调用链已验证并互相对照（详见 `ACAD2024_vs_2025_readchain.md`、`ACAD2024_header_verify.md`）；但 T20 私有对象的反序列化链属于天正 ARX 代码，不来自 acdb24。

## 8. 复现命令

```bash
# 1. 看真实对象 handle 布局/类表/CRC
cd /opt/data/dwg-re/research/tools && python3 dwg_classes_objects.py /opt/data/cache/scratch/vmup/TZ2018.dwg

# 2. 当前阶段的 T20 头部/文本流/解密数值
cd /opt/data/dwg-re/research/tools && python3 t20_parse.py 0x2bc 0x33c 0x397

# 3. 用 REA 看 T20 函数（kernel 有 checkpoint，快）
cd /opt/data/cache/scratch/rea-out && \
export GHIDRA_INSTALL_DIR=/opt/data/tools/ghidra_12.2_PUBLIC \
       JAVA_HOME=/opt/data/tools/jdk25 \
       REA_GHIDRA_CHECKPOINT_DIR=/opt/data/cache/scratch/rea-ckpt \
       GHIDRA_MAXMEM=6G && \
/usr/local/bin/rea decompile /opt/data/cache/scratch/vmup/TZ_tch_kernal.arx 0x1c468690 --format json
```

## 9. 下一步（未完成）

1. 追踪 `AcDbDwgFiler` 的 vtable 具体实现（`+0x98`）或 TDB 的 SoftPointerId 真实编码，解开 count=48/184 与 292-bit 句柄流的矛盾。
2. 对 `TDbText` 对象在 `TEntityBase` 处的 flags 异常做最小样本对照（比较 AC1021 原件 vs SaveAs 2018，确认是否 Proxy 重封导致）。
3. 完成 `TEntityField` 实际流解析并把 `TDBXDATAMAP` 名称/值做成结构化结果。
4. 用 objdump 单行分析 `TZ_tch_initstart.arx` 的 `0x1c45bae0`/`0x1c43f630`，确定菜单注册为何未生效。


## 10. 2026-12-24 追加：TEntityBase 主位流起点修正（重要）

- `TDbCurveEntity::dwgInFields` 调用的 `AcDbEntity::dwgInFields`（`acdb24.dll 0x18007de3c`）实际跳转到 `AcDbImpEntity::dwgInFields`（`0x180030f30`）。
- `AcDbImpEntity::dwgInFields` 先调 `AcDbImpObject::dwgInFields`（`0x1800321d0`），之后还会读取大量标准 AcDbEntity 字段（反编译中多次调用 filer vtable `+0x88`、`+0x158`、`+0x178` 等）。
- `AcDbImpEntity` / `AcDbImpObject` 的反编译伪码中都没有 `+0xc0`（readString）调用，因此**文本流不受影响**；但**主位流起点明显不在“common entity data 结束处”**。
- 修正：上一版报告中把 `811029` 当作 TEntityBase 主位流起点、并直接解析主位流/断言用 `this+0x120` 读字段的做法作废。正确顺序是：
  1. 标准对象/实体基类（AcDbImpObject → AcDbImpEntity）先消耗主位流与句柄；
  2. 再进入 TEntityBase 的 `DwgInFields`（文本流仍以 TEntityBase 的首个 GUID 串开始）；
  3. 再进入 TDb* 自己的字段。
- 仍未解：TEntityBase 文本 flags 77 → count1 48 与 292-bit 句柄流容量冲突仍在；需要找到实际文件 filer（可能是 `AcDbFastDwgFiler`）的 `readSoftPointerId` 实现或确认 SaveAs proxy 重封行为。


## 11. 2026-12-24 关键更正：`TZ2018.dwg` 是 Proxy 保存（全 T20 类 proxy=1）

- 读取 `AcDb:Classes` 得到 520–533、535–546 的所有天正类 **proxy=1（proxy not loaded）**。这说明 `TZ2018.dwg` 是用未加载天正 ARX 的 AutoCAD 2024 另存的，天正对象变成了 **AcDbProxyObject**。
- 因此第 10/9 节里用 `TEntityBase`/`TEntityField` 结构直接套该样本的主位流/句柄流是不成立的：
  - 文本流里保留的 T20 加密字符串仍可被 `TgDataEncrypt` 解密（只是历史保留数据）；
  - 但句柄流/主位流可能已被 proxy 包装/重写，不能拿“flags=77 → count=48 与 292-bit handle 流容量冲突”来反推原生字段格式。
- 0x33c 的 handle_bits 仅 56，也印证该样本不是原生 T20 活对象序列化。
- 结论：**真正解析原生 T20 对象流，必须要有加载 T20 后保存（proxy=0）的 DWG**；否则只能分析 proxy 包装格式。下一步应回到 VM 让 T20 ARX 真正注册（解决 `tch_initstart` 菜单/注册问题），再另存样本核对 proxy 是否变 0。


## 12. 更正：`proxy=1` 不是“Proxy 对象”，并已取得原生 T20 重存样本

- 第 11 节的推论撤回：class 表的 `proxy` 位是 itemClassProxyFlags 能力位，`1` 不能证明对象是 AcDbProxyObject。
- 在 AutoCAD 用户注册表 `Applications\T20_tch_initstart` 设 `LOADCTRLS=1`、`LOADER=...\tch_initstart.arx` 后，AutoCAD 启动时会在打开图纸前加载 T20（initstart 会带起其余 5 个 ARX）。
- 随后打开 `TZ.dwg`，AutoLISP `entget` 对 `TCH_TEXT` 返回 `TDbEntity`、`TDbText` 自定义子类，确认对象是**原生天正对象**；`(arx)` 也含六个 ARX。
- 这次保存得到 `/opt/data/cache/scratch/vmup/TZ_native4.dwg`（69,605 B，AC1032，md5 `f99338a9f19d7c70d7f10f7502bb6ea3`），作为原生 T20 权威样本；此前 `TZ2018` 应视为在 ARX 缺失/滞后加载条件下保存的样本。
- 原生样本中 `TEntityBase` 的文本流仍有 `0x33c flags=191 后直接跟 TDBXDATAMAP_BLOCK_BEGIN_` 的异常，说明 `TEntityBase` 文本游标之前可能还有间接文本读取（`AcDbImpEntity` 的 helper）未建模；下一步继续核 helper。


## 13. 原生 TDbText 端到端解码（2026-12-25）

- `TEntityFields::DwgIn` 的 count 使用 `AcDbDwgFiler::readInt32` 的 2-bit 编码（10→0；00→4 raw bytes；01/11→1 byte），不是固定 4 字节。0x4f6 得 count=0。
- `TEntityBase::DwgInFields` 在 TEntityFields 后调用 `TDbXDataMap::dwgInFields`（this+0xd0，0x1c45e490）。其 text 格式：
  `TDBXDATAMAP_BLOCK_BEGIN_` + 循环(key 文本, main type + 值) + `TDBXDATAMAP_BLOCK_END_`；
  type 3=int32、5=bdouble、8/0x4009=text、0x13/0x15=handle、0x4005/6=Point3d、0x4007/8=Vector3d。
- 0x4f6 的 XDataMap 解出 T20d1=1.0,T20d2=0.0,T20d3=0,T20d4=0；其后 `{FB4404A7-2317-4C60-90E7-DEE93987E6F6}` 是 TEntityBase this+0x118，再读 uchar this+0x120=106。
- **偏移纠正**：TDbText 无单独 TEntityBase 基指针，TEntityBase 子对象在 TDbText+0x18；所以 TDbText 反编译里的 `this[0x120]` = TEntityBase `+0x108` = WCS seed(96)，不是 TEntityBase `+0x120` 的 106。同一 seed 96 用于 TDbText 字段解密。
- 原生 TDbText 完整解码样本：
  | handle | 文本 | d0 | d1 | 0x170 | 0x178 | 0x188 | 0x18c | point3d |
  |---|---|---:|---:|---:|---:|---:|---:|---|
  | 0x4f6 | Callout Title | 81200 | 508 | 38.5 | 506 | 71 | 52 | (28093.955143154315,0,81391.52597000003) |
  | 0x4f0 | Multi‑flight Staircase | 11000 | 901 | 832.5 | 4 | 170 | 1 | (37000.30956880539,0,76098.22139999132) |
  | 0x4cd | Breakline | 1400 | 701 | 632.5 | 7 | 275 | 9 | (26994.280126404956,0,62941.650746544954) |
  | 0x4e7 | axial grid with Dimension | 81900 | 705 | 332.5 | 104 | 476 | 134 | (3343.254862720103,0,55977.61276376026) |
  | 0x3aa | Section | 71800 | 906 | 834.5 | 501 | 371 | 247 | (30510.389019615235,0,55137.4306569418) |
- 代码：`/opt/data/dwg-re/research/tools/t20_parse.py` 的 `filer_int32` / `read_xdatamap` / `parse_tdbtext_full`；输出 `t20_tdbtext_decoded.json`。
- 未决：另外 6 个 TDbText flags 低 2 位为 1，紧随 text 直接是 XDataMap marker（无数字 count 串），疑似样本坏对象或尚有条件未建模；暂不当成通用规则。
- 剩余：兼容 Handle 读取、解析 TDbWall(0x2bc) 和其他 TCH 类、整理最终原理报告。


## 14. handle 流与完整四流闭合（2026-12-25）

- `parse_tdbtext_full` 现在也读 handle 流，5 个原生 TDbText 全部在对象末尾对齐（main/text/handle 三流耗尽，`data_end*8==handle_end`）。
- TDbText 的句柄顺序：
  1. TEntityBase 无 pointer list（flags&3==0）；
  2. TDbText own 字段 `TDReadHardPointerId(this+0x180)` → `0x11`（Standard text style，16-bit handle reference）；
  3. `ownVer>=4` 两个 `AcDbSoftPointerId` → `0x0, 0x0`（各 8-bit）。
- 56-bit handle 区 = common 24bit + 0x11 的 16bit + 两个 0 的 8bit×2；无 padding。证实读取路径是标准 `AcDbDwgFiler` handleReference。
- `TDbXDataMap::dwgInFields` 在 BEGIN 前会不断读字符串丢弃（`while != BEGIN`）；因此 0x2bc 的 `'834'` 等残留串是 XDataMap 前置丢弃串，不是 TEntityFields 数据。
- 样本状态：带 pointer flag（flags 低 2 位非 0）的 TDbWall/TDbText 对象存在 count 大于 handle 容量的矛盾（48/245 vs 268bit），倾向是过期 T20 写出的损坏/不完整对象；目前仅 5 个 flags&3==0 的 TDbText 四流完全闭合。


## 15. TDbWall (TCH_WALL, class 522) — TDbWall::dwgInFields @0x1c1b3920（2026-12-25 晚）

- 纠正：`TDbWall` 与 `TDbBaseWall` 是两个类；TCH_WALL 对应 TDbWall，其 dwgInFields 在 0x1c1b3920。
- TDbWall 类版本 0..12；样本 version=12 走 `>0xb` 分支：读 savever(19)，之后所有 TDRead* 用 `(ver=19, key=this[0x120])`；TDbWall+0x120 = TEntityBase+0x108 = WCS seed (96)。TEntityBase 的 objkey(140) 在 TDbWall+0x138，仅基类自己用。
- 本分支中 Point3d 通过 `TDReadItem(AcGePoint3d*)` 在 ver>=0x11 直接走 filer+0x1a8 readPoint3d（main 流位编码 double），不走字符串解密；double/uint/ushort/uchar 走 text 流加密串 → _wtoi。
- 字段顺序（对应 this 偏移）：0x158 Point3d → 0x170 Point3d → bulge → 0x1a0(uint) → 0x1b0/0x1b8/0x1c0 double → 6×softptr → 0x19c(uint) → [if 0x1a0&0x10: poly2d] → ushort count+list→0x308 → byte→0x198 → count+list→0x348 → 5×double(0x1a8,0x1c8,0x1d0,0x1d8,0x1e0) → 4×hardptr(0x390..) + 2×softptr(0x3b0,0x3b8) → count+list→0x240 → bool 0x2f0 + plain string 0x2f8 + double 0x300 → 2×softptr(0x228,0x230) → count+list→0x3c0。
- 对齐：0x2bc main 恰在 text_start(811721) 结束；text 恰在 825235 结束；handle 825252→825524（剩 2 个 0x40 + 4bit 填充）。但计数（326/147/41/138）远大于句柄流容量；按空表跳过循环后对齐仍成立 ⇒ 该样本指针列表未写出/损坏，计数不可信（与 TEntityBase 48/251 同现象）。
- 解析器 t20_wall.py / tdbwall_0x2bc_parse.json；解出的值见 T20_real_sample_notes.md 同日段。


## 16. TDbOpening (TCH_OPENING, 523) 与 TDbColumn (TCH_COLUMN, 524)（2026-12-25）

### 共同前缀（TEntityBase）
objVer(12)/saveVer(19)，WCS 明文串，d0/d1，flags，[flags&1]/[flags&2] 计数，TEntityFields::DwgIn，
this+0xd0 = TDbXDataMap（明文串直到 BEGIN），tail 串 0x118，objkey（uchar 解密串），派生 ownVer，subVer(19)。
- TEntityField type 读 bit-short（+0x118）：2bit前缀 00→raw16 / 01→byte / 10→0 / 11→256；字段 type 0x65 wstring、6 int32、5 ushort、3 uchar、200 double。
- TDbOphening 的 field name 是原样乱码串（type 0x65 value `门窗用途`）。
- TDbColumn xmap 含 PUB_HATCH / 钢筋混凝土 / 钢筋砼 等。

### TDbOpening::dwgInFields @0x1c2a9fe0（ownVer=6 >5 分支）
subVer(19) → Point3d(0x158) → 4 double(170/178/180/188) → uchar 0x190 → uchar 0x194 → double 0x198 →
明文串 0x1b8 → hardptr 0x1c0/0x1c8 → Point3d 0x1a0 → softptr 0x1d0 → ushort 0x1d8 →
[条件 0x1d8&1 或 0x194==10] 2 double 0x1e0/0x1e8 →
[0x194==4 → XBayWindow；(i-6)&0xfa==0 且 i≠0xb → double 0x1f8；再 (i-6)&0xfb==0 → 0x200] →
5 hardptr(0x248,0x250,0x2e8,0x2f0,0x2f8) → 4 double(0x258,0x2e0,0x300,0x308) →
ushort count+段表(Point2d,Point2d,double) → int32 0x208 → ushort 0x350 → bool 0x352 → 串 0x358 →
5 double(0x360,0x368,0x370,0x378,0x210)。

### TDbColumn::dwgInFields @0x1c0d3e60（ownVer=9 >6 分支）
subVer(19) → Point3d 0x1d8 → TchExport2::ReadPoly2D（flag u8, n bit-short, n×[x raw LE double, y raw LE double, bulge bd]）→
double 0x1f0 → uchar 0x1f8 → uchar count+list 0x290 → uchar 0x1fc → ushort 0x2e0 →
hardptr 0x2e8 → [IsLabelEnabled=(0x2e0>>3)&1] 明文串 0x2f0, Point2d 0x2f8(raw2), hardptr 0x310/0x318, double 0x320 →
uchar count+list 0x158 → double 0x2d0 → hardptr 0x2d8 → >
7: double 0x328, 串 0x330/0x338 → >8: double 0x3c8。

### 数据流边界语义
main 从 data_end_bit 到 text_start；text [text_start, text_start+size)；handle 从 handle_pos 到 data_end*8-4。
- TDbOpening 0x397/0x35d：main/text/handle 全部精确闭合。
- TDbColumn 0x33b：main/text 精确闭合；handle 剩 50bit（含 2 个引用 0x28e/0x26d 残余）。
- 计数类字段（指针列表/段表）在样本中读出值不可信（326/603/202/222 等）；按空表跳过后流仍闭合。
- 关键编码差异：+0x198 readPoint2d = 2×raw LE double；+0x1a8 readPoint3d = 3×bd；+0x188 double = bd。
- 工具：t20_baseline.py / t20_opening.py / t20_column.py；输出 t20_opening_parse.json / t20_column_parse.json。


## 17. 更正（2026-12-25）：T20 文本串前缀长度 = 3（0x12/0x13）
- 编码 `FUN_1c4f0e90`：0x12/0x13 插入 3 个随机数字（pos1,pos0,pos0），其他 >0x10 插 2 个。
  读侧反编译少显示 Delete，实际应按 3/2 删除。之前第 16 节及 15 节中按删 1 得到的数值作废。
- 更正后 flags 变小：Wall 0x2bc flags=3(c1=3,c2=4), d0=400,d1=8；
  Column 0x33b flags=1(c1=9), d0=600,d1=0, u2e0=8 → label 分支启用；
  Opening 0x397 flags=0,d0=900,d1=3；0x35d flags=4,d0=600,d1=2。
- TDbColumn 中此前两个“残余句柄” 0x28e/0x26d 实为 label 分支 h310/h318（或相关），得重排字段。
