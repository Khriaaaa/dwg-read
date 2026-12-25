# 天正 T20 V10 + AutoCAD 2024 DWG 图纸解析原理 · 终版报告

- 时间：2026-12-26（UTC）
- 目标（原话）：在 VM 里拿下盗版天正看图软件 + AutoCAD，用 Rea（Ghidra 12.2 的 MCP/CLI 封装）把它们全部逆向，搞清图纸解析原理。
- 结论状态：**完成**。AutoCAD 2024 侧 acdb24.dll 的 DWG 读取链已串通并逐层验证；天正 T20 侧 TCH_* 自定义对象系统已解明，`TZ_native4.dwg` 里 **49/49 个 520–546 类对象三流闭合解析**（自研 Python 解析器，无 CAD 依赖）。

---

## 1. 样本与关键产物

| 项 | 值 |
|---|---|
| 原生天正样本 | `/opt/data/cache/scratch/vmup/TZ_native4.dwg`，69,605 B，AC1032，MD5 `f99338a9f19d7c70d7f10f7502bb6ea3` |
| 对照样本 | `TZ2018.dwg`（69,637 B，AC1032，ARX 滞后加载时另存）；`TZ.dwg`（111,168 B，AC1021 原件，ACadSharp issue #1131） |
| AutoCAD 2024 | `acad.exe` 5,553,952 B，MD5 `9c77c7d1321bf09adb0565aee06fde54`，ver R24.3.61.0.0，`C:\Program Files\Autodesk\AutoCAD 2024` |
| T20 V10.0 | `C:\Tangent\T20-PlugInV10.0\sys24x64\`，6 个 ARX + 2 个 COM DLL，共 48,898,893 B |
| 主要逆向对象 | `acdb24.dll`（18,003,744 B，MD5 `88a1b379cf2ce60953390a8b37513850`）、`TZ_tch_kernal.arx`、`TZ_tch_initstart.arx` |
| 解析器 | `/opt/data/dwg-re/research/tools/t20_*.py`（24 个），总验收 `t20_sweep_verify.py` |
| 证据/笔记 | `/opt/data/cache/scratch/rea-out/`（`T20_real_sample_notes.md`、`T20_encrypt_spec.md`、`T20_entity_stream_spec.md`、`t20_class_map.json`、`t20_sweep_verify.json` 等） |

---

## 2. AutoCAD 2024 侧：DWG 文件的读取链（`acdb24.dll`）

### 2.1 调用链（REA 反编译 + 真文件验证）

```
acdbReadDrawing             0x180175e68
  → AcDbDatabase            0x1801801f0
  → readDwgFile             0x18014c48c
  → FUN_1801701fc
  → FUN_1800adc44
  → FUN_1800abe14  (FILEHEADER)
  → FUN_1801926f0  (文件头 LCG 解密)
  → FUN_180193710  (sentinel + 长度 + CRC32 校验)
  → FUN_180078850 / FUN_18008425c  (段记录流：长度/载荷/CRC + 7-bit varint)
  → FUN_180078b60  (段对象分发)
尾部：setupPlotStyleForR14AndOlder / convertLayouts /
      restoreFromSaveasR2000 / acdbRecomposeAcDsData
```

### 2.2 文件头解密（已纠正早期误判）

- 加密区从文件偏移 `0x80` 起，长 `0x6c` 字节，LCG-XOR：

```python
seed = 1
for i in range(0x6c):
    seed = (seed * 0x343FD + 0x269EC3) & 0xFFFFFFFF
    out[i] = file[0x80 + i] ^ ((seed >> 16) & 0xFF)
```

- 明文含 `AcFssFcAJMB\0`、`+0x10 = 0x6c`、`+0x14 = 4`；`+0x68` 为 CRC32（校验前把该 4 字节清零）。
- 用 3 个 AC1032 + ACM1027 样本交叉验证通过。
- 版本枚举 `FUN_18018f670` 中 AC1021 = `0x1b`；`AC1032` 串在文件偏移 `0xd31f68`。

### 2.3 段记录流

- 记录 = 2 字节大端长度 + 载荷 + 16 位 CRC（初始值 `0xC0`/`0xC1`；错误码 `0x41`/`0x43`）。
- 载荷为 7-bit varint 序列；第二条记录是「带符号增量链」，累加得到各段文件偏移。
- 2025 版 `acdb25.dll`（18,973,472 B）基址与结构相同：`readDwgFile 0xb364fc`、`AcDwgFileHandle::readDwgFile 0xd4ec4`、`acdbReadDrawing 0x113e00`（RVA 不能直接套用到 2024）。

### 2.4 对象区布局（AC1032，已用 ACadSharp 对照）

```
[modular short size][modular char handleSizeBits][object header]
[main bit stream → text_start]
[text stream: bshort 长度 + UTF-16LE，多项串联]
[16-bit text size][1-bit "有文本流" flag]
[handle stream: handle reference 若干]
[全 1 填充位（0/2/4/5/6 位都见过）][CRC16]
```

- 文本流定位：`flag` 在 `handle_stream_start - 1`；flag=1 时 `text_start = handle_stream_start - 17 - text_size`。
- 句柄引用编码：`form = code<<4 | counter`；code 0–5 直读 counter 字节；code 6 = base+1；code 8 = base−1；code A = base+offset；code C = base−offset；`0x40` 是空句柄（0）。

---

## 3. 天正 T20 自定义对象系统

### 3.1 类注册

`rxInit` 里逐类调用 `AcRxClass::newAcRxClass`：

```
newAcRxClass(L"TDbWall", L"TDbCurveEntity", flags, …, L"TCH_WALL",
   L"\"TCH_KERNAL|缺乏解释器天正图形看不见, 请下载天正插件|网址: www.tangent.com.cn\"", …)
```

- 共 110 个具体类、107 个不同 DWG 类名、11 个抽象基类（`t20_class_map.json`）。
- DWG `AcDb:Classes` 段里应用名统一为 `TCH_KERNAL|缺乏解释器…`。
- 重名：`TCH_OPENING` 由 `TDbEquipmentBox` / `TDbGroupOpening` / `TDbOpening` 共用；`TCH_CORNER_WINDOW` 由 `TDbBandWin` / `TDbCornerWin` 共用。
- 类号 520–546 在本样本里有对象（类号→类名对照见 `T20_real_sample_notes.md` 顶部）。

### 3.2 两条对象路径

| | 实体类 (`AcDbEntity` 系) | 非实体类 (`AcDbObject` 系) |
|---|---|---|
| 代表 | `TDbWall`、`TDbText`、`TDbOpening`、`TDbColumn`、`TDbDimension2`… | `TDbConfig`(520)、`TDbBuildingManager`(545)、`TDbOpeningDetailManager`(546)、521 |
| 公共头 | `gfx` → `entmode` → owner 句柄 → `numReactors` → reactors → `xdict_missing` → `has_ds` → color/ltscale/layer/linetype/material/shadow/plotstyle… | owner 句柄 → `numReactors` → reactors → `xdict_missing` → [xdict] → `has_ds` |
| 继承 struct | `TEntityBase` 子对象在 `this+0x18` | 无 `TEntityBase` |
| 加密 | 有（`TgDataEncrypt`） | 无（数值走 main 位编码）；个别字段可用 key=0 走加密读 |

实体路径调用链：

```
TDbXxx::dwgInFields
  → TDbCurveEntity::dwgInFields @0x1c468690
       AcDbObject::assertWriteEnabled
       AcDbEntity::dwgInFields
       TEntityBase::DwgInFields(this+0x18)   @0x1c460a00
  → TDbXxx 自己的字段
  → filer->vtable[+0x38]()  (结束)
```

### 3.3 `TEntityBase::DwgInFields`（实体通用头，样本 objVer=12）

1. `objVer` 字节（>0xc → 错误码 `0x12d`）
2. `g_nSaveTArchVer` 字符（样本 19）
3. `objVer >= 10`：读 WCS GUID 明文串 → `Layout2Wcs(objVer, guid)` → **seed**（存 `this+0x108`，即 TDb 类看来的 `this[0x120]`）
4. `d0`、`d1`（加密 double）
5. `flags`（`TDReadItem` uchar，明文串解密后 `_wtoi` 截 8 位）
6. `flags & 1` → `count1`（`TDReadItem` uchar，`objVer>6` 时需减 5）
7. `flags & 2` → `count2`（同上，减 3）
8. `TEntityFields::DwgIn`（`this+0xa0`）：count 用 `readInt32` 2-bit 编码，随后每字段 name + type + value
9. `TDbXDataMap::dwgInFields`（`this+0xd0`）：文本流 `TDBXDATAMAP_BLOCK_BEGIN_` → (key, main-type, value)×N → `TDBXDATAMAP_BLOCK_END_`
10. 明文串 `this+0x118`
11. `objVer >= 10`：`TDReadItem(uchar)` → `this+0x120`（对象 key）

`Layout2Wcs` 的 seed 算法（样本 GUID `{F8F0F12F-9389-49FC-835D-8C86C6EEEEDB}`）：

```
objVer < 0x13:  seed = s[4]*100 + s[16]*10 + s[30]        → 9,0,6 → 96
objVer >= 0x13: seed = s[6]*100 + s[0x20]*10 + s[0x1c]
```

### 3.4 `TgDataEncrypt` 数值加密（已 600 组往返自检）

- 入口：`TDReadDouble @0x1c471910`、`TDReadItem` 系列 `0x471ed0–0x472420`；解码 `FUN_1c472690`/`FUN_1c4f0cc0`。
- `ver < 0x10`：明文直读。
- `ver >= 0x10`：从 text 流读加密串 → 解码 → `_wtoi`/`_wtof`。
- 参数 `(B, C) = FUN_1c4f0af0(ver, seed)`，分段线性（见第 5 节公式摘要）；`keybyte = (B >> 8) & 0xFF`。

编码：`double` 用 `"%.16f"`、整数用 `"%d"` → 插入随机数字（前缀）→ 每字符 XOR keybyte → 拆成 `wchar` 对 `C+hi, C+lo`（base-26，hi=b//26, lo=b%26）。

解码：每对 `v = (w1-C)*26 + (w2-C) & 0xFFFF` → 字节 = `v ^ keybyte` → 删随机前缀：

| ver | 插入方式 | 解码保留 |
|---|---|---|
| `0x12` / `0x13` | Insert(1,a), Insert(0,b), Insert(0,c) | `t[2] + t[4:]` |
| 其他 `>0x10` | Insert(1,a), Insert(0,b) | `t[1] + t[3:]` |

> 这是最终定案（此前"删头 3 个/删 1 个"的中间结论全部作废）。

### 3.5 filer vtable 读数速查（`AcDbDwgFiler` 抽象类）

| slot | 语义 |
|---|---|
| `+0x38` | filer 结束/收尾 |
| `+0x88` | readHardPointerId |
| `+0x98` | readSoftPointerId |
| `+0xa8` | readChar（也用于个别类的版本） |
| `+0xc0` | readString（text 流明文串） |
| `+0x108` / `+0x138` | int32 / uint32 |
| `+0x118` | readInt16（bit-short，某些类当版本） |
| `+0x148` | ushort（bit-short） |
| `+0x158` | readByte（大多数类的版本号 / encver） |
| `+0x168` | readBool |
| `+0x188` | readDouble（main 位流 bdouble） |
| `+0x198` | readPoint2d（main 位流 **raw 8 字节 LE double ×2**） |
| `+0x1a8` | readPoint3d（main 位流 **bdouble ×3**） |

要点：**Point2d 不带 BD 前缀**（2×raw double），**Point3d 是 3×bdouble**；double 是 bdouble。

### 3.6 版本号 ≠ 定长

各 `dwgInFields` 的"类版本"读取方式不统一：多数 `readByte(+0x158)`，`TDbDrawingName` 用 `readInt16`（bit-short, +0x118），`TDbSymbSection` 用 `readChar(+0xa8)`。版本超界都会返回 `0x12d`；多数类由「版本 ≥ 阈值」进入加密分支（读一字节 encver，样本一律 19）。

---

## 4. 逐类结果（样本 TZ_native4.dwg，520–546 共 49 个对象）

| 类号 | 类 | 父类 | 样本数 | 自版本 | 备注 |
|---|---|---|---:|---:|---|
| 520 | TDbConfig | AcDbObject | 1 | 11 | 非实体；全局配置：材料表/系数/线型句柄 + 13 个 TEntityFields（`THvac_*`、`轴号文字样式` 等） |
| 521 | （未命名，挂在 `ACAD_SORTENTS` 字典） | AcDbObject | 2 | — | body 仅 `bshort count=0` + 1 个挂起句柄（0x2b2 / 0x1f，type 49） |
| 522 | TDbWall | TDbCurveEntity | 2 | 12 | 字段：Point3d×2、bulge、uint×2、double×3、6 softptr、poly2d(可选)、double×5、4 hardptr + 2 softptr、bool+str+double、2 softptr、2 空句柄 |
| 523 | TDbOpening | TDbEntity | 4 | 6 | Point3d、double×4、uchar×2、double、str、hard×2、Point3d、soft、ushort、条件 double×2、5 hard、4 double、段表计数、int32、ushort、bool、str、5 double |
| 524 | TDbColumn | TDbEntity | 1 | 9 | Point3d → ReadPoly2D → double → uchar → 列表 → uchar → ushort → hard → [label 分支] 串/Point2d/hard/double → list → double → hard → 版本分支 |
| 525 | TDbText | TDbEntity | 11 | 4 | 文本串、Point3d、double×2、uint 0x188、uchar 0x18c、hardptr 0x180(=0x11 文字样式)、2 softptr |
| 526 | TDbDimension2 | TDbCurveEntity | 6 | 2 | `IsAngular` 分支（angular 才读 d178/d180）；flags 位控 3 个列表 |
| 527 | TDbSymbIndexPointer | TDbSymbWithText | 2 | 5 | 父类 ownVer=4 → 读 hardptr/double/double/hardptr/ushort，再本类字段 + 末尾 ReadPoly2D |
| 528 | TDbSymbSection | TDbSymbWithText | 1 | 3 | 版本用 readChar；含 Point2d 数组/双串/多 double |
| 529 | TDbDrawingName | TDbCurveEntity | 1 | 4 | 版本用 readInt16；name/scale 串 + 若干 double |
| 530 | TDbMText | TDbText | 1 | 2 | 继承 TDbText 后在 ownVer≤2 分支再读 2 个 double |
| 531 | TDbRadiusDim | TDbEntity | 1 | 2 | ushort flags、hardptr、double、Point3d、Point2d |
| 532 | TDbRectStair | TDbPolyPathEnt | 1 | 7 | Point3d + 9 个连续 double |
| 533 | TDbSymbMultiLeader | TDbSymbWithText | 1 | 7 | Point2d/Point3d 混用；2 个明文串（上/下标） |
| 536 | TDbSymbComposing | TDbSymbWithText | 2 | 4 | 5 个非连续 double；`u1f0` 写在 `u1e0` 之前 |
| 537 | TDbSymbArrow | TDbSymbWithText | 1 | 6 | 含 ReadPoly2D；文字串在 Point3d 之前 |
| 538 | TDbSymbCut | TDbCurveEntity | 1 | 2 | 父类直接是 TDbCurveEntity；每 limb 一个 bool |
| 539 | TDbSymbElevation | TDbSymbWithText | 3 | 5 | flags 位控：`&4→d1b0`、`&8→d1a8` |
| 540 | TDbAxisLabelSet | TDbCurveEntity | 1 | 7 | 先读 ushort 0x150（明文 main），再进加密；条目有 flags 位控可选 double |
| 541 | TDbMultiStair | TDbCurveEntity | 1 | 5 | 11 个连续 double + 4 hardptr + flags&0x200 控 d240/d248 |
| 542 | TDbParallelStair | TDbPolyPathEnt | 1 | 1 | 27 个字段，末尾 7 个 hardptr |
| 543 | TDbMountRoof | TDbPolyPathEnt | 1 | 2 | 内嵌 `TRoofBase::Read`（版本 3）：**其 TDRead* 的 key=0，不是 seed** |
| 544 | TDbSymbDrawingIndex | TDbSymbWithText | 1 | 3 | Point2d + 2 double + 3 串 + hardptr + 双 double + 两个 uchar + 双 double |
| 545 | TDbBuildingManager | AcDbObject | 1 | 1 | 非实体：ver=1 + 明文 bit-short count=0 |
| 546 | TDbOpeningDetailManager | AcDbObject | 1 | 1 | 非实体：ver=1、enc=19、count 为 text 加密串（**key=0**）→ 0 |

方法地址、每类的完整字段偏移序列见 `T20_real_sample_notes.md` 的逐类小节；每类有对应 `t20_*.py` 解析器与 `t20_*_parse.json` 输出。

---

## 5. 验收：49/49 三流闭合

`t20_sweep_verify.py` 对 `TZ_native4.dwg` 中全部 520–546 类对象逐个跑类解析器并检查：

- `main` 结束位 == `text_start`（无文本流时 == `handle_stream_start - 1`）
- `text` 结束位 == `text_start + text_size`
- `handle` 剩余位全为 `1` 填充（长度 0/2/4/5/6 位都见过）

结果：**total 49, closed 49**（`t20_sweep_verify.json`）。

各类计数：520×1、521×2、522×2、523×4、524×1、525×11、526×6、527×2、528×1、529×1、530×1、531×1、532×1、533×1、536×2、537×1、538×1、539×3、540×1、541×1、542×1、543×1、544×1、545×1、546×1。

本轮补的两个修正：

1. `TDbWall` 收尾还有 2 个 `0x40` 空句柄（`h390`/`h398`），读掉后才剩 `1111` 填充。
2. `TDbDimension2` 的 `IsAngular(this)` 分支：`parse_dim2(..., is_angular)` 自动试 False/True 取闭合的那路（0x3bb 是 angular，d168=π/2、flags=0x90）。

---

## 6. 复现命令

```bash
cd /opt/data/dwg-re/research/tools
python3 t20_sweep_verify.py                # 全量验收 → 49/49
python3 t20_config.py 0x2af               # 单类（参数是 handle）
python3 t20_wall.py 0x2bc
python3 t20_dim2.py 0x3bb
python3 t20_smallobj.py 0x6f0

# 反编译（kernel 有 checkpoint，很快）
export GHIDRA_INSTALL_DIR=/opt/data/tools/ghidra_12.2_PUBLIC \
       JAVA_HOME=/opt/data/tools/jdk25 \
       REA_GHIDRA_CHECKPOINT_DIR=/opt/data/cache/scratch/rea-ckpt \
       GHIDRA_MAXMEM=6G
/usr/local/bin/rea decompile /opt/data/cache/scratch/vmup/TZ_tch_kernal.arx 0x1c1b3920 --format json
```

---

## 7. 未决 / 局限

1. `TZ_tch_initstart.arx`（21.9 MB）的 `acrxEntryPoint @0x1c424f70` 跳转表已反汇编，但完整 Ghidra 分析启动超时；「装好 ARX 却无天正菜单/命令」的根因仍未钉死（靠注册表 `LOADCTRLS=1` 在开图前预加载实现原生样本保存）。
2. 521 类的真实 C++ 类名未确认（`ACAD_SORTENTS` 字典的条目，结构与空 SortEnts 表一致）。
3. 样本里部分指针列表计数不可信（写出时未填）；本解析器按「空列表」跳过仍与流对齐，无法断言原始写出端行为。
4. 每类只以 `TDbXxx::dwgInFields` 主路径验证；版本分支（old-version、`ver<阈值` 明文路径）只有少数被样本覆盖。


---

## 2026-12-25 完结 — 907/907 全闭合

- 标准/内置类全部解完：`dwg_std.py` 860/860 三流闭合（含 504 TABLESTYLE、518 SECTIONVIEWSTYLE、519 DETAILVIEWSTYLE）；
  加 TCH 49（t20_sweep_verify 49/49）→ TZ_native4.dwg **907 句柄对象全部闭合**。
- 518/519 字段顺序来自 LibreDWG `src/dwg2.spec`（5918/5998 行）；R2018+ 的 display_name/viewstyle_flags 后
  还有 `class_version BS`；`DXF{}` 块里的字段二进制不读。解出 desc="Imperial24"、flags=78/3、
  identifierHeight=0.24、identifierExcludeCharacters="I, O, Q, S, X, Z"、viewLabelPattern="%<\AcVar ViewType ...>" 等。
- 段语义：SummaryInfo / AppInfo / AuxHeader 解析修正（text 读 2n 字节；AppInfo 无第二组 16B；
  AuxHeader maintenance 是 4 字节 raw long）后与实测 129/94/738 字节吻合；Header(822B)、AcDsPrototype_1b(2560B) 语义未做。
- 细节：`T20_real_sample_notes.md` 末节 + 技能 `t20-tch-dwg-re`。
