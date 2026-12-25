# AutoCAD 2025 DWG 读取链深挖（S36）—— 自写 reader 规格 + 实测

- 日期：2026-12-18（CST）
- 目标：AutoCAD 2025（acdb25.dll 25.0.58.0，RVA/VA 基址 0x180000000）DWG 读取链拆到底，产出可开工的自写 reader 规格。
- 样本：`samples/sample_AC1032.dwg`（1,081,979B）、`samples/AecObjects.dwg`（423,600B）、`samples/sample_AC1027.dwg`（634,467B，**截断异常，见 §1.3**）。
- 工具脚本：`tools/pex.py`（PE 函数边界/导出/反汇编）、`tools/r2004_reader.py`（R2004+ 容器）、`tools/dwg_objects.py`（Handles 对象映射）、`tools/dwg_classes_objects.py`（Classes + 对象公共头）。
- 实测原始输出：`s36_measured.txt`。
- 系统包（回滚：`apt-get remove -y python3-capstone python3-pefile poppler-utils`）：python3-capstone 5.0.7、python3-pefile、poppler-utils（仅本轮读 ODA 规范 PDF 用）。
- 参考：ODA Open Design Specification v5.4.1（章节号引用即此版）；ACadSharp 读端实现的位级语义（MIT）用于对照容器/对象头细节。

---

## 1. 文件头（128 字节 + 0x80 加密块）

### 1.1 0x00–0x7F 字段表（实测值）

| 偏移 | 长度 | 规范含义 | AC1032 样本 | AecObjects | AC1027 样本 |
|---|---|---|---|---|---|
| 0x00 | 6 | 版本串 | `AC1032` | `AC1032` | `AC1027` |
| 0x06 | 5 | 0x00 | ✓ | ✓ | ✓ |
| 0x0B | 1 | maintenance（≤AC1027） | 0 | 0 | 0x7d=125 |
| 0x0C | 1 | 字节 0x00/0x01/0x03 | 0x03 | 0x03 | 0x03 |
| 0x0D | 4 | preview 地址（指向 image page+0x20） | 0x1c0 | 0x1c0 | 0x1c0 |
| 0x11 | 1 | app version（=版本枚举，见 §4.1：AC1032=0x21） | 0x21 | 0x21 | 0x21 |
| 0x12 | 1 | app maintenance | 0 | 0 | 0 |
| 0x13 | 2 | codepage（30=ANSI_1252） | 30 | 30 | 30 |
| 0x15 | 3 | 0x00 | ✓ | ✓ | 00 00 00 |
| 0x18 | 4 | security flags（bit0 数据加密/bit1 属性/0x10 签名/0x20 时间戳） | 0 | 0 | 0 |
| 0x1C | 4 | unknown | 0 | 0 | 0 |
| 0x20 | 4 | SummaryInfo 地址（page+0x20） | 0x120 | 0x120 | 0x120 |
| 0x24 | 4 | VBA Project 地址（无则 0） | 0 | 0 | 0 |
| 0x28 | 4 | 0x00000080 | 0x80 | 0x80 | 0x80 |
| 0x2C | 4 | 规范写 0x00；实测非零（未知字段） | 0x9e0 | 0x9e0 | 0x9e0 |
| 0x30 | 4 | 同上 | 0xd00 | 0xd00 | 0xd00 |
| 0x34 | 4 | 同上 | 0x202 | 0x202 | 0x202 |
| 0x38 | 4 | 同上 | 0x17b | 0xff | 0x17b |
| 0x3C | 4 | AC1032 maintenance 实际读取处（见 §4.1） | 0x149=329 | 0xcd=205 | 0 |
| 0x40 | 4 | 同上（app maintenance） | 0x149=329 | 0xcd=205 | 0 |
| 0x41..0x7F | — | 0x00 | ✓ | ✓ | ✓ |

> 说明：0x2C..0x40 非零是 ODA 规范 v5.4.1 该表未覆盖的扩展；acdb25 的头解析函数对 AC1032 明确读取 0x3C 与 0x40（见 §4.1），0x2C/0x30/0x34/0x38 含义**推断**为内部/兼容字段，尚未在反汇编中定位到读取点。

### 1.2 0x80 起的 0x6C 字节（XOR 加密头）

解密算法（与原算法一致，实测两样本首 12 字节均为 `AcFssFcAJMB\0`）：

```python
seed = 1
for i in range(0x6C):
    seed = (seed * 0x343FD + 0x269EC3) & 0xFFFFFFFF
    out[i] = file[0x80 + i] ^ ((seed >> 16) & 0xFF)
```

解密后的字段（偏移相对 0x6C 块起点，实测）：

| 偏移 | 长度 | 含义 | AC1032 | AecObjects | AC1027 |
|---|---|---|---|---|---|
| 0x00 | 12 | `AcFssFcAJMB\0` | ✓ | ✓ | ✓ |
| 0x10 | 4 | 0x6C | 108 | 108 | 108 |
| 0x14 | 4 | 4 | 4 | 4 | 4 |
| 0x28 | 4 | 最后 section page id | 58 | 51 | 58 |
| 0x2C | 8 | 最后 section page 结束地址 | 0x1087e0 | 0x67a00 | 0x10af20 |
| 0x34 | 8 | 第二份头部数据地址（文件末尾） | 0x10820f | 0x67644 | 0x10a90b |
| 0x40 | 4 | section page 数量 | 56 | 43 | 56 |
| 0x44/0x48/0x4C | 4 | 0x20 / 0x80 / 0x40 | ✓ | ✓ | ✓ |
| 0x50 | 4 | **Section Page Map Id** | 58 | 51 | 58 |
| 0x54 | 8 | **Section Page Map 地址（+0x100）** | 0x1081248→文件 0x1080a0 | 0x673c0→0x674c0 | 0x10a6a0→0x10a7a0（>文件长） |
| 0x5C | 4 | **Section Map Id** | 57 | 50 | 57 |
| 0x60 | 4 | section page 数组大小 | 58 | 51 | 58 |
| 0x64 | 4 | gap 数组大小 | 0 | 10 | 0 |
| 0x68 | 4 | CRC32（含自身 4 字节，seed 0） | 0x8f2b576f | 0xc0b85511 | 0x250b4ef1 |

### 1.3 sample_AC1027.dwg 异常结论（已确认，跳过）

- 头里 page map 地址 0x10a7a0、第二头地址 0x10a90b 都 > 文件长度 0x9ae63；
- 文件内搜索不到系统页魔数 0x41630e3b / 0x4163003b；
- ODA /convert 报 `Invalid System Section Page Map type 0x41645262 != 0x41630e3b`（同样原因）。
- 结论：**样本被截断**（疑似只下载了前 ~634KB，原文件应 ≥1.09MB）。本轮只做 AC1032 两样本；建议重下该样本。测试时未修改它。

---

## 2. 容器：系统页 / Page Map / Section Map（R2004+，AC1024–AC1032 同构）

### 2.1 结构

- 系统页（0x14 字节头）：`type(4) decompSize(4) compSize(4) compression=2(4) checksum(4)`，后接 LZ77 压缩体；`type=0x41630e3b`（page map）/`0x4163003b`（section map）。
- Page Map 解压后：`[i32 pageNo][u32 size]` 重复（负页号为 gap，后跟 16 字节）；地址从 **0x100** 起累加。
- Section Map（解压）：头 `count, 0x02, 0x7400, 0, count`，然后每段：
  `u64 size, u32 pageCount, u32 maxPage(0x7400), u32 unk, u32 compressed(2), u32 id, u32 encrypted, char[64] name(ASCII, 零填充)`
  随后 `pageCount` 项：`u32 pageNo, u32 dataSize, u64 startOffset`。
- 数据页：页地址处 32 字节掩码头，`mask = 0x4164536b ^ page_file_addr`，8 个 u32 各 XOR mask；解出 `type(0x4163043b), sectionNo, dataSize, pageSize, startOffset(u64), hdrCksum, dataCksum`；payload 从其 +0x20 起，压缩=2 时走 R2004 LZ77。
- LZ77 R2004 要点（与 ACadSharp 一致，已在样本全部页校验通过）：首字节 >0x11 先拷 `b-17` 字面量；opcode 0x10–0x1F 长度 = `(op&7)+2`、距离 = `(op&8)<<11` | 双字节偏移 + 0x4000；0x20–0x3F 长度含 0x1F 基数、距离双字节偏移 +1；0x40+ 长度 = `(op>>4)-1`、距离 = `((op>>2&3)|(b2<<2))+1`；距离按 errata 全部 **+1**。

### 2.2 三样本段表实测（AC1032 / AecObjects；AC1027 截断无段表）

| id | 名称 | AC1032 size / pages / maxPage | AecObjects size / pages / maxPage |
|---|---|---|---|
| 0 | (empty) | 0 / 0 / 0x7400 | 0 / 0 / 0x7400 |
| 1 | AcDb:Header | 870 / 1 / 0x7400 | 923 / 1 / 0x7400 |
| 2 | AcDb:AuxHeader | 129 / 1 / 0x7400 | 129 / 1 / 0x7400 |
| 3 | AcDb:Classes | 6296 / 1 / 0x7400 | 158282 / 6 / 0x7400 |
| 4 | AcDb:Handles | 2642 / 1 / 0x7400 | 5557 / 1 / 0x7400 |
| 5 | AcDb:Template | 6 / 1 | 6 / 1 |
| 6 | AcDb:ObjFreeSpace | 89 / 1 | 89 / 1 |
| 7 | AcDb:AcDbObjects | 1,192,851 / 41 | 690,059 / 24 |
| 8 | AcDb:RevHistory | 16 / 1 | 16 / 1 |
| 9 | AcDb:SummaryInfo | 76 / 1 / 0x80 | 82 / 1 / 0x80 |
| 10 | AcDb:Preview | 1548 / 1 / 0x800 | 1124 / 1 / 0x800 |
| 11 | AcDb:AppInfo | 718 / 1 / 0x300 | 740 / 1 / 0x300 |
| 12 | AcDb:AppInfoHistory | 1478 / 1 / 0x600 | 2426 / 1 / 0x980 |
| 13 | AcDb:AcDsPrototype_1b | 46208 / 2 / 0x7400 | 28416 / 1 / 0x7400 |

校验：两样本**全部段**按页解压后长度 == 段表 size，数据页 checksum 全通过（无 warning）。
`AcDb:Header` 首 16 字节为 sentinel `cf 7b 1f 23 fd de 38 a9 5f 7c 68 b8 4e 6d 33 5f`；
`AcDb:AcDbObjects` 首 4 字节 RL = 0x0DCA（规范值）；`AcDb:Classes` 首 16 字节 sentinel `8da1c4b8c4a9f8c5c0dcf45fe7cfb68a`。

---

## 3. Handles 段（对象映射）→ handle→offset

### 3.1 格式（实测确认）

`AcDb:Handles` 解压后为若干 chunk：
`[u16 BE size][size-2 字节 body][u16 BE crc]`，`size==2` 为空终结块。
- 每 chunk 重新把 running handle/offset 清 0（实测：不仅 ACadSharp 如此，两样本 all-chunk CRC 均通过）。
- body：重复 `MC(handle_delta, 无符号)` + `MC(offset_delta, 有符号，末字节 0x40 为负号)` 直到耗尽。
- CRC16（poly 0xA001，seed 0xC0C1）覆盖 `[size 2B + body]`，按 BE 存。
- offset 相对 `AcDb:AcDbObjects` 段起点。

### 3.2 实测

| 样本 | Handles 字节 | chunks (size,count,crc) | entries | handles 范围 | offset 最大 | Objects 段大小 | 尾部 |
|---|---|---|---|---|---|---|---|
| sample_AC1032 | 2642 | (2032,656,T),(602,186,T),(2,0,T) | 842 | 0x1–0xe63 | 1192823 | 1192851 | 0（恰好吃完） |
| AecObjects | 5557 | (2019,618,T),(2031,590,T),(1216,359,T),(17,6,T),(2,0,T) | 1573 | 0x1–0x3df6 | 690028 | 690059 | **262B 未解释**（紧跟 `size==2` 终结块之后；ACadSharp 在此 break 不再读；内容呈 MC 类结构但非合法 chunk，**推断**为 AutoCAD 扩展/遗留数据） |

前 5 条 AC1032：`(0x1→0x4) (0x2→0x2070c) (0x3→0x20c29) (0x5→0x20d1a) (0x6→0x20e91)`。
AecObjects 前 5：`(0x1→0x4) (0x2→0xd90) (0x3→0xe42) (0x5→0xe5e) (0x6→0xa7e2c)`。

---

## 4. 读链反汇编（acdb25.dll，VA=0x180000000+RVA）

### 4.1 头部解析 / 版本判定

- `0x1800b914c`：`AcDwgFileHandle` 构造路径——先读 0x80 字节（`lea eax,[rdi+0x7f]`，读后 `cmp 长度,0x80`），再调 **`0x1800b8c10`** 解析头部；输出 7 个字段（codepage/version enum…）写回 handle 对象 +0x10..+0x28。
- `0x1800b8c10`：版本串匹配循环——在 **`0x180cc69b0`** 的 35 条 24 字节表中（`{wchar* name; void* x; u32 enum; u16 flags;}`）从末条往前线性比较 header[0..5] 与 UTF-16 名。枚举实测：AC1009=0x10、AC1012=0x13、AC1014=0x15、AC1015=0x17、AC1018=0x19、AC701a=0x1a、AC1021=0x1b、AC1024=0x1d、AC1027=0x1f、AC1032=0x21（别名 AC802@=0x1c、AC901@=0x1e、AC111@=0x20、AC1500=0x16、AC402a=0x18、AC402b=0x19）。
  - 读的 header 字段：0x00 版本串、0x0B maintenance（enum≤0x1f 时）、0x3C/0x40（enum>0x1f 即 AC1032 时读 dword 作 maintenance/app-maint，实测 0x149/0xcd）、0x11/0x12（≤0x1f）、0x13 codepage、0x0C/0x0D 字节变体。
- `0x1801b3360`（版本判断辅助，读 0x80 字节 → 返回 1..8 索引）：**直接 call 仅 1 处**：`0x1801afdd7`（`?readDwgAppInfoHistory@AcHsUtil` 0x1801afda0 内），调用后 `cmp eax,4; jge`（<4 即早于 AC1018 直接失败）。`readDwgStrings`（0x180446094）走 `0x180444280 → 0x180445e80`，**不直接**调用 0x1801b3360（0x1804479b3 的 lea 属另一 helper `fn_180447934`，引用 0x180e0961c 字符串）。
- 读文件/段访问层：对象由 `0x1801b9c60` 创建（vtable `0x180c53708`）：+0x18 open、+0x48 version、+0x110 按段名查段、+0x118 段名查段；配置缓冲 0x7400/0xf800、页 0x20 等；`0x1801b5fe0`→`0x1801b8ce0`→`0x1801b5b50` 为打开流程。

### 4.2 acdbReadDrawing（RVA 0x113e00）步骤

1. `r8`(audit) 判空；调 filehandle 虚表 **+0xa0**（bool）与 **+0x98**（bool）做状态检查；
2. 调虚表 **+0x48** 取版本（写两 dword：`[rbp-0x19]`=version enum、`[rbp-0x15]`）；
3. 校验：`version != 0xfe`，且 `version >= 0x13 (AC1012/R13)`，否则返回错误；
4. 分配 0x10 字节、调 **`AcDbDatabase` 构造 0x180122f70**（`??0AcDbDatabase@@QEAA@_N0@Z`）；
5. 调 **`0x1800d4ec4`** = `AcDbDatabase::readDwgFile(AcDwgFileHandle*, bool, wchar*)`（0x1800d4ef4 取句柄名 → `0x1800d3f1c` → **`0x1800eb7e8`** 主读取：调 `?dwgIn@AcDbHeader` 0x1800e9304 等；路径版 `0x180b364fc` 走同一体系：0x180b364fc → 0x1804847d0）；
6. 之后：`convertLayouts` 0x18011253c、版本阈值分支（`cmp ecx,0x17`/`0x19`）、`acdbPostInitialReadActions` 0x1800491b8 等收尾。

### 4.3 AcDbDwgFiler 虚函数面（导出证实）

- `??0AcDbDwgFiler` 0x1800b9f3c；`?controller` 0x1800e28fc；`?usesReferences` 0x1801910d0；`?readAddress` 0x180b11710；`?writeAddress` 0x180b11774；含 `DwgFiler@@` 的导出共 205 个（readBitDouble/writeBitDouble/readInt32/dwgVersion/extendedDwgMaintenanceReleaseVersion 等族）。
- RTTI type descriptor `.?AVAcDbDwgFiler@@` VA 0x1810f07d8（RVA 0x10f07d8）；对应 COL 候选 RVA 0xcf0614 / 0xd4de34。基类 vtable 槽位未能唯一钉死（多派生类共用同一 `usesReferences` 桩），**标推断**：可从 `??0AcDbDwgFiler` 0x1800b9f3c 的 vftable 赋值处跟进确认。
- 对象字段读写即走 `AcDbDwgFiler` 虚表（`dwgInFields` 105+ 处导出、`readBitDouble` 等 100+ 虚方法），每类对象实现各自的 `dwgInFields(filer)`。

### 4.4 accore.dll 的 openDwgFile 流程

- 导出：`?openDwgFile@AcDwgOpen` VA 0x180160490；`?OpenDocumentFile@AcApDocImpManager` 0x1800fe554；`?isValidDwgFile` 0x18061346c；版本辅助函数 0x1801de980（调用点 0x1801dd997）。
- accore 对 acdb25 的 IAT 关键槽：`open@AcDwgFileHandle` 0x1809e87e0、`acdbReadDrawing` 0x1809e89e0、`readDwgFile(path)` 0x1809e9020。
- 核心打开子链（实测调用点）：`fn_18014e2f8` →(call 0x18014e408)→ `fn_1801392f8` →(call 0x180139880)→ **`fn_18013996c`**（1113B）：在 0x180139c7c 调 IAT `AcDwgFileHandle::open`，0x180139cb7 调 IAT `acdbReadDrawing`，再取 `AcDbDatabase` 结果。
- openDwgFile 0x180160490 共 20 个直接 call 目标；到上述子链的连接是跨函数间接路径，**推断**为：openDwgFile →（文档/初始化）→ fn_18014e2f8 → fn_1801392f8 → fn_18013996c → acdb25。

---

## 5. Classes 段 & AcDbObjects 对象

### 5.1 AcDb:Classes（R2010+ 布局，实测解析成功）

```
sentinel 16B (8d a1 c4 b8 c4 a9 f8 c5 c0 dc f4 5f e7 cf b6 8a)
RL classDataSize
[R2010+ 且 maint>3 / >AC1027] RL unknown
[R2007+] RL flagOffset；按 flag 位（handle 前）反向求 string stream 起点
         BL 0x00; B flag
（R2004+ 才有的 maxClass 等仅 AC1018 分支）
每类记录（bit-coded）：BS classnum, BS proxyFlags,
  TV appname, TV cpp, TV dxfname（R2007+ 从 string stream 读：BS 长度, len*2 字节 UTF-16LE）,
  B wasZombie, BS itemClassId(0x1F2 实体/0x1F3 对象),
  BL instanceCount, BS dwgVersion, BS maintVersion, BL unk, BL unk
CRC(RS) + 16B sentinel
```
实测：AC1032 **50 类**（编号 500–549；首条 500=ACDBDICTIONARYWDFLT/AcDbDictionaryWithDefault, item=499=0x1F3, count=1, dwgver=22, maint=42）；AecObjects **478 类**（500–977）。

### 5.2 对象公共头（R2010+，实测 842/842、1573/1573 handle 一致且 CRC 全通过）

对象位于 `AcDb:AcDbObjects[offset]`：
1. **MS**（modular short，字节流）：`b1 | (b2&0x7F)<<8`，若 b2 bit7 置位再续对读（<2GB 一般 2 字节）。= size（**MC 之后的字节数**）。
2. **MC**（modular char，字节流，7-bit LSB 组）：handle stream 位数（含字节对齐 padding）。
3. bit 流起点 = `pos_after_mc`；先读 **OT**：2-bit pair：0→1 字节；1→1 字节+0x1F0；2/3→LE u16。
4. **H** handle：byte = code(4bit)|counter(4bit)，随后 counter 字节**大端**；code 0x2-0x5 为绝对，0x6=ref+1，0x8=ref-1，0xA=ref+offset，0xC=ref-offset。
5. **BS** EED 长度（若有则读 EED 字节）；
6. R2004+: B `has_xdict`（1=无 xdictionary）；R2013+: B `has_binary`；
7. 数据区（类型专属，`dwgInFields` 走 bit 流）；**string stream** 位于 `handle_stream_start-1` 位处的 flag：flag=1 时
   `length = pos-16bits` 处读 LE u16 `strDataSize`（bit15 置位再向前 16bit 读 hi，拼 `(hi<<15)|size`），`strStart = length - strDataSize`；
8. **handle stream** 起点 = `pos_after_mc_bits + size*8 - handle_bits`；之后 padding 到字节，**CRC16**（seed 0xC0C1，含 MS+MC+数据）2 字节 LE，结束位置 = `pos_after_mc + size`。
- 对象类型=固定类（TEXT=1, LINE=0x13, LAYER=0x33, LWPOLYLINE=0x4D, HATCH=0x4E, ACAD_PROXY_ENTITY=0x1F2…）或 classnum≥500 查 Classes 表。

### 5.3 实测类型分布 vs ODA /convert

sample_AC1032（ODA: layers 19 / entity_total 168 / texts 34 / blocks 23 / layouts 4）：
- 我们解析：LAYER **19**（=ODA layers ✓）；TEXT **29**（=ODA TEXT 29 ✓）；BLOCK_HEADER 27（−4 个 layout block = 23 = ODA blocks ✓）；
- 模型/图纸空间计数一致：MULTILEADER 15、HATCH 8、VIEWPORT 6、TOLERANCE 3、MLINE 3、ELLIPSE 1、LEADER 1、RAY 1、XLINE 1、SPLINE 2、3DFACE 1、ACAD_TABLE 2、3DSOLID 2、MESH 2、REGION 1、IMAGE 1、PDFUNDERLAY 1、WIPEOUT 1；
- 全对象计数含块内定义（如 LINE 98 vs ODA 26、MTEXT 36 vs 5、INSERT 14 vs 6）→ *ODA 的 entity_count 只算模型/图纸空间*（块定义内实体另计）。
- LAYER 对象的 string stream 首串 = 图层名，19 个全与 ODA layers 列表逐一相同（0, Layer1, Layer_Off, Layer_Freeze, … color_125_33_79）；进一步多串解析需按字段序（**推断/未完全验证**）。
AecObjects（ODA: layers 7 / entity 7 (ACAD_PROXY_ENTITY 4 + VIEWPORT 3) / texts 0 / blocks 4 / layouts 2）：
- 我们解析：LAYER **7** ✓、VIEWPORT **3** ✓；ODA 说的 4 个 ACAD_PROXY_ENTITY 在本文件是 AEC 自定义类对象（ODA 无 AEC 模块 → 转成 proxy）✓；BLOCK_HEADER 6 − 2 layout = 4 ✓。

---

## 6. 自写最小 reader 伪代码（Python 风格）

```python
# 1) 读头部
hdr = f.read(0x80); ver = hdr[:6]; maint = hdr[0x0b] or (u32(hdr,0x3c) if ver=='AC1032')
if ver != 'AC1032': raise Unsupported
sec = u32(hdr,0x18); assert sec == 0        # 有密码/加密标志需另外处理
# 2) 解 0x6C 头
enc = f.read(0x6c); key = lcg(1, 0x6c); h2 = xor(enc, key)
spmap_id = u32(h2,0x50); spmap_addr = u64(h2,0x54) + 0x100; smap_id = u32(h2,0x5c)
# 3) 系统页
def sys_page(addr):
    t,usz,csz,comp,cks = u32s(f, addr, 5)
    body = f[addr+0x14: addr+0x14+csz]
    return lz77_r2004(body)          # 结果长度应 == usz
pm = [] ; addr = 0x100
for no,size in pairs(sys_page(spmap_addr)):  # 负号后跟16字节 gap
    pm[no] = (addr, size); addr += size
smap = sys_page(pm[smap_id][0])
sections = parse_section_map(smap)   # 64B ASCII 名 + 每页 (no,size,start)
# 4) 按段取数据（数据页 32B 掩码头 + lz77 或原样），按 startOffset 拼
objs = read_section('AcDb:AcDbObjects')
handles_blob = read_section('AcDb:Handles')
classes = parse_classes(read_section('AcDb:Classes'))
# 5) Handles → 对象表
for chunk in chunks(handles_blob):        # u16BE size; body size-2; crc16(0xC0C1) BE
    h=o=0
    for dh, do in mc_pairs(chunk): h += dh; o += signed_mc(do); objmap[h]=o
# 6) 对象
def read_obj(off):
    size, i = ms(objs, off); hbits, i = mc(objs, i)
    br = BitReader(objs, i*8)
    t = ot(br); h = handle_ref(br, 0); eed = read_eed(br)
    data_end = i + size                  # CRC 在其后 2 字节 LE
    hstart = i*8 + size*8 - hbits
    strstart = str_stream_start(objs, hstart-1)
    # 依类型读字段（br=bit 流; str=ntext 流; hr=handle 流）
    return t, h, data_end
```

---

## 7. 位流原语速查（实现自 ACadSharp/规范对照，已在样本验证）

- 位序：每字节 bit7 先；BS 的 2-bit 后缀 00→LE u16，01→u8，10→0，11→256；BL 00→LE u32，01→u8，10→0；BD 00→LE f64，01→1.0，10→0.0；DD 00 默认/01 补 4 字节/10 补 6 字节/11 RD；BLL = 3bit 字节数 + LE；3B = 读至多 3 bit 到 0 位止；OT=2bit pair(1B/+0x1F0/2B)；MC/UMC=7bit 组 LSB 先 + 高 bit 续；RS/RL/RD/RC=原样 LE（位流中按 8bit 对齐读）；H=code/counter+大端字节；TV(R2004-)=BS 长度+8bit 串，TV(R2007+)/TU=string stream 里 BS 长度+UTF-16LE(len*2 字节)；MS=短对续读；对齐 padding 后 RS CRC。

## 8. 待做 / 未验证（标推断）

1. AcDbDwgFiler 基类 vtable 精确地址未钉死（建议从 ??0AcDbDwgFiler 0x1800b9f3c 的 vftable 赋值跟进）。
2. `readDwgStrings` 路径的版本/版本头读取实现（仅确认不直接 call 0x1801b3360）。
3. 对象字段级完整解码（dwgInFields 按类型；本轮只做了公共头 + LAYER 首字符串）。
4. AecObjects Handles 段尾部 262 字节含义未解（ACadSharp 同样忽略）。
5. 0x2C–0x38 头部未知字段。
6. openDwgFile 到 0x18013996c 的完整调用链仍需逐层 call 追踪（本轮找到 fn_18014e2f8→fn_1801392f8→fn_18013996c 且 openDwgFile 未直接 call）。
7. sample_AC1027 需重下。

## 9. 实测输出节选（完整见 s36_measured.txt）

```
sample_AC1032.dwg size 1081979
hdr: ver AC1032 h0c 0x3 preview 0x1c0 appver 33 cp 30 sum 0x120 f2c..f40 [0x9e0,0xd00,0x202,0x17b,0x149,0x149]
hdr2: magic b'AcFssFcAJMB\0' spmap_id 58 spmap_addr 0x1080a0 smap_id 57 pages 56
sec 7 AcDb:AcDbObjects size=1192851 pages=41; sec 4 AcDb:Handles 2642; sec 3 Classes 6296
handles: chunks [(2032,656,T),(602,186,T),(2,0,T)] entries 842 crc_bad 0 trailing 0
classes: 50 range 500-549; first: 500 ACDBDICTIONARYWDFLT
objects: handle_ok 842/842 crc_ok 842; LAYER 19, TEXT 29, MULTILEADER 15, HATCH 8, VIEWPORT 6
ODA: layers 19, entity_total 168, texts 34, blocks 23, layouts 4  (counts match)
AecObjects.dwg size 423600
hdr2: spmap_id 51 spmap_addr 0x674c0 smap_id 50 pages 46; classes 478 (500-977)
handles: chunks [(2019,618),(2031,590),(1216,359),(17,6),(2,0)] entries 1573 trailing 262
objects: handle_ok 1573/1573 crc_ok 1573; LAYER 7, VIEWPORT 3
ODA: layers 7, entity_total 7, texts 0, blocks 4
```
