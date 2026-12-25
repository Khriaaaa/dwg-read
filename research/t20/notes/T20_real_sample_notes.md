# 真实天正 TCH 样本 — TZ.dwg (AC1021) → TZ2018.dwg (AC1032)

日期：2026-12-24（VM 时钟 2024-01-15）
目标：拿到含原生 TCH_* 自定义对象的 DWG，供静态解析与 TgDataEncrypt 端到端验证。

## 样本
- 来源：ACadSharp issue #1131 附件 `TCH-samples-1/TZ.dwg` / `TArch.zip`。
- 原始：`TZ.dwg` 111,168 B，`AC1021`（R2007），无 `AcFssFcAJMB` / 无 `0x41630e3b` 系统页，现有 `r2004_reader.py` 只支持 AC1024-AC1032，不适用。
- VM 转换：把 `TZ.dwg` 放到 `C:\dl\TZ.dwg`，AutoCAD 2024 打开 → `SAVEAS 2018` 存为 `C:\dl\TZ2018.dwg`（69,637 B，`AC1032`，md5 `a1dd9892a51d3a456c6f73ab3442d06d`），再经 8934 PUT 回传：
  `/opt/data/cache/scratch/vmup/TZ2018.dwg`。
- 打开时天正插件弹“该版本已经停止试用…”（即使 VM 日期改到 2024-01-15；说明试用计数器另有存储，非仅当前日期）；点确定后图纸可以只读打开，说明此时 T20 类只作为未解释类存在，AutoCAD 原样保留类表与对象数据。存盘后类表仍完整保留 TCH_* 定义。

## TZ2018.dwg 解析结果（现有 AC1032 工具）
- 容器：`r2004_reader.py` 通过。sections 14；`AcDb:AcDbObjects` 120,821 B / 5 pages；`AcDb:Classes` 7,154 B；handles 907。
- 对象：907 条，handle 907/907 一致，CRC 907/907 通过。
- 追加的命名类（App 字符串都是 `"TCH_KERNAL|缺乏解释器天正图形看不见, 请下载天正插件|网址: www.tangent.com.cn"`）：
  - 520 TDbConfig / TCH_DBCONFIG (255)
  - 522 TDbWall / TCH_WALL (2)
  - 523 TDbOpening / TCH_OPENING (4)
  - 524 TDbColumn / TCH_COLUMN (1)
  - 525 TDbText / TCH_TEXT (11)
  - 526 TDbDimension2 / TCH_DIMENSION2 (6)
  - 527 TDbSymbIndexPointer / TCH_INDEXPOINTER (2)
  - 528 TDbSymbSection / TCH_SYMB_SECTION (1)
  - 529 TDbDrawingName / TCH_DRAWINGNAME (1)
  - 530 TDbMText / TCH_MTEXT (1)
  - 531 TDbRadiusDim / TCH_RADIUSDIM (1)
  - 532 TDbRectStair / TCH_RECTSTAIR (1)
  - 533 TDbSymbMultiLeader / TCH_MULTILEADER (1)
  - 535 TDbBlockInsert / TCH_BLOCK_INSERT (0)
  - 536 TDbSymbComposing / TCH_COMPOSING (2)
  - 537 TDbSymbArrow / TCH_ARROW (1)
  - 538 TDbSymbCut / TCH_CUT (1)
  - 539 TDbSymbElevation / TCH_ELEVATION (3)
  - 540 TDbAxisLabelSet / TCH_AXIS_LABEL (1)
  - 541 TDbMultiStair / TCH_MULTISTAIR (1)
  - 542 TDbParallelStair / TCH_PARALLELSTAIR (1)
  - 543 TDbMountRoof / TCH_MOUNTROOF (1)
  - 544 TDbSymbDrawingIndex / TCH_DRAWINGINDEX (1)
  - 545 TDbBuildingManager / TCH_DBBUILDMANAGER (1)
  - 546 TDbOpeningDetailManager / TCH_DBDETAILMANAGER (1)
  - 其余 534 AcDbMLeader(0), 521 AcDbSortentsTable(2) 等为系统类。
  - 总计 TCH 类 26 个、非空对象类 25 个；对象数总计约 300+（TDbConfig 255 个占多数）。

## 待做
- 对象数据区已按类号定位（如 TDbWall 0x2bc/0x3ac，TDbText 0x33c 等），但需要先镜像 AcDbEntity 公共数据位移，才能定位 `TEntityBase::DwgInFields` 的 objVer / g_nSaveTArchVer 与后续加密字符串。候选：TDbWall 0x2bc 对象在 header_end+111 bits 处出现 `0c 13`（objVer=0x0c, g_nSaveTArchVer=0x13）与 header_end+455 bits 处又一组 `0c 13`；需继续验证哪组是真正入口。
- 在对象数据中观察到重复宽字符串如 `ZrfprZhr`, `Zpfj`, `*"!,`（每个字符 <0x80）；不像是 base-26 密文（C 值对不上），需确认它们是 T20 自有字符串混淆还是其他字段。
- `initstart_entry2`（`rea decompile TZ_tch_initstart.arx 0x1c424f70`）后台跑中；前一次 330s timeout 失败，本次设 3,000,000 ms，2026-12-23T20:17Z 已跑 1517s。
- 工具：`/opt/data/dwg-re/research/tools/r2004_reader.py`, `dwg_classes_objects.py`, `dwg_objects.py`；t20enc.py 与两份规格在 `/opt/data/cache/scratch/rea-out/`。

## acrxEntryPoint 原始反汇编（2026-12-24，绕过 Ghidra）
- `TZ_tch_initstart.arx` PE32+ ImageBase 0x1c000000，`.text` RVA 0x1000/raw 0x400；`acrxEntryPoint` VA 0x1c424f70。
- `rcx` 为 AcRx reason：`ebx=rcx-1`，`cmp ebx,8; ja default`，9 项跳转表在 VA 0x1c425320（RVA 0x425320）。
- 表项：0→0x1c424fb6，1→0x1c4251eb，2→0x1c425170，3→0x1c4251e1，4→0x1c42517a，5/6/7→0x1c425300，8→0x1c425184。
- case 0（疑似 kInitAppMsg）：`0x1c467eb4` 取 acrxDynamicLinker → 按名 `DynamicLinker` 取对象 → 比较 `tch_kernal.arx` → 设 vtable+0x50/+0xa8；余下分配 0x20 状态、检查 `0x1c464283` 返回，初始化 4 个寄存器(?) 全局。
- case 1（rcx=2）：先 `call 0x1c45bae0`，再调用 `0x1c464da4`；按 `0x1c43f630` 返回分支调用 `0x1c4221e0`/`0x1c421e70`/`0x1c421750`/`0x1c421a40`/`0x1c421bf0`/`0x1c423540`；再释放 `0x1c485e70`/`0x1c485e68` 两对象；最后 `acrxDynamicLinker` → `tch_kernal.arx` → 调 vtable+0x68。
- 字符串：0x1c488b20 UTF-16 `A0A98EA0-23A2-43??-8522-24C7F6BD3609`（可能 GUID）；0x1c488b70 `DynamicLinker`；0x1c488b90 `tch_kernal.arx`。
- Ghidra rea 路：第二次 3,000,000ms 仍于启动阶段被 timeout(3000s) 取消（`code=cancelled`, failure_message=`Ghidra startup was cancelled`，空 `a19a…` checkpoint 目录），目标 sha `b5d8ac5f…` 无已建 gzf 检查点；要重跑需极大耐心或先做切片/禁用部分分析器。raw objdump 无需分析即可读此函数。

## 2026-12-24 真实对象读通 TEntityBase + TgDataEncrypt

-  overcame setPosition/string stream: 对象尾部文本流起点按 ACadSharp `SetPositionByFlag(handleSectionOffset-1)`；
  - `handleSectionOffset` 等于 parse_object_header 的 `handle_stream_start`（0x2bc: 825188 bit）。
  - flag=1 → `length=pos-16`; 在 length 处读 **little-endian UShort**：`strDataSize`；高位置 1 则再 `length-=16` 读 hi。`text_start = length - size`。
  - 0x2bc：pos=825187 flag=1, length=825171, UShort=0x34CA(13514), text_start=811657。
  - 文本串：`ReadVariableText`: 读 BitShort 长度 = wchar 数，然后 2*n 字节 UTF-16LE。实测第一个串为 `{F8F0F12F-9389-49FC-835D-8C86C6EEEEDB}`。
- 实体公共数据（`common_entity.py`）按 ACadSharp readCommonEntityData/readEntityMode 复原；关键：layer/ltype 等 **handle 从 handle stream 读**，不是主 object 位流；主位流只读 flags/数字。0x2bc 公共段结束 bit=811029（主报文 0c13 起点）；之前错误地把 handle form 当成主位流。
- TEntityBase 实测（objVer=0x0c, g_nSaveTArchVer=0x13）：
  1. readString wcs GUID → `Layout2Wcs`（0x1c465530）取 `GetAt(4), GetAt(16), GetAt(30)` 三个数字拼 `a*100+b*10+c` → seed=96。
  2. 两个 TDReadDouble + flags/count：参数 `ver=19, k=96 → B=991, C=606, keybyte=3`。
  3. ~~实测前缀 s[3:] 后得到干净 %.16f → 实际前缀 3 字符~~ **此条已被下方更正推翻**：真实 FUN_1c4f0cc0 是删 1 个字符（0x12/0x13）。drop3 只是 `_wtof` 宽容造成的假干净。
  4. ~~0x2bc TDbWall: 400.0,8.0; flags=3; count1=3; count2=4~~ 改为：91400.0,308.0; flags=77; count1=48（raw 53）。
  5. ~~0x33c TDbText: 300.0,4.0; flags=3~~ 改为：1300.0,704.0; flags=191。
  6. ~~0x397 TDbOpening: 900.0,3.0; flags=0~~ 改为：101900.0,3403.0; flags=174（bit1=1 → count2 raw 187-3=184）。
- 新脚本 `/opt/data/dwg-re/research/tools/t20_parse.py`（可复跑 `python3 t20_parse.py 0x2bc 0x33c 0x397`）；`common_entity.py` 通用公共实体段解析。

### 更正（同日，反编译 FUN_1c472690 / FUN_1c4f0cc0 后）
- **前缀删除数不是 3，而是 1**：FUN_1c4f0cc0 在 XOR 后，`ver==0x12/0x13 → Delete(0,1)`，其他 `ver>0x10 → Delete(0,1)+Delete(1,1)`。之前凭 `%.16f` 外形猜 drop3 是错的（`_wtof` 对前缀数字超宽容会给出同样“干净”的尾巴）。
- 真实解码（drop1）：
  - 0x2bc TDbWall：double0=91400.0，double1=308.0；flags uchar=77(0x4D)，bit0=1 → count=53-5=48；
  - 0x33c TDbText：1300.0，704.0；flags=703&0xff=191(0xBF)；
  - 0x397 TDbOpening：101900.0，3403.0；flags=430&0xff=174(0xAE)，bit0=0、bit1=1。
- 更正说明：`t20_parse.py` 已改为 drop1；之前报的 400/8、900/3 等是 drop3 误读，不再采用。91400,308 / 101900,3403 这类才是图纸坐标量级。
- text stream 是 name/value 混排：`TDBXDATAMAP_BLOCK_BEGIN_` … `T20b2,T20b3,T20d12,T20d7,T20s1=“A级”,T20s14=“砖”,T20s4=“普通砖”,T20s9=“保温层”,T20u11,T20u16,T20u6` … `_END_`，随后 GUID `{FB4404A7-...}` 和更多加密数值；说明对象内嵌 TDbXDataMap/属性表。
- 仍未解：flags 后 count=48 的 pointer list 与仅 292-bit handle stream（16 refs）对不上；主位流 811045..811657 的 612 bits 与 TEntityField 数值/计数/指针的精确边界待定。`readSoftPointerId`(vtable+0x98) 的落点需单独下钻。

### 2026-12-23 进一步：TDbText/TDbCurveEntity 反编译与异常确认
- `TDbCurveEntity::dwgInFields` @0x1c468690：`AcDbEntity::dwgInFields` → `TEntityBase::DwgInFields(this+0x18)`；无额外自定义字段。
- `TDbText::dwgInFields` @0x1c36c6d0：先走 `TDbCurveEntity::dwgInFields`，再读自己的 version(>4→0x12d)；version>=3 时读一个 savever 字节后，用 `this[0x120]` 做 key 读 HardPointerId+Point3d+double×2+uchar+uchar+可选两个 SoftPointerId。
- `TDbBaseWall::dwgInFields` @0x1c0c8f20：先 `TDbCurveEntity::dwgInFields`，再读 wall version(>2→0x12d)；ver==2 时读一个额外字节，然后用 `this[0x120]` 解 Point3d×2/Bulge/Weight/double×2 + 六个 SoftPointerId 列表。
- 异常：0x33c 的 flags=191(bit0/1 都置位)，紧接着 text 串是明文 `TDBXDATAMAP_BLOCK_BEGIN_`；若按 TEntityBase 字面解会 `_wtoi(乱码)=0`、count=251，不可能。0x2bc flags=77→count1=48 也与 292-bit 句柄流(~18 refs)不符。故 TEntityBase flags/pointer list 边界仍未钉死，不能声称全字段解完。
- 已输出阶段版原理报告：`/opt/data/cache/scratch/rea-out/T20_dwg_parsing_principle.md`（含已验证链、真实数值、未解清单）。

### 2026-12-24 新发现：TEntityBase 之前还有标准对象/实体链（修正 main-bit 起点）
- `TDbCurveEntity::dwgInFields` 先调 `AcDbEntity::dwgInFields` (acdb24 0x18007de3c)，后者 tail-jump 到实现对象 `[this+0x10]` 的 vtable+0x78 = `AcDbImpEntity::dwgInFields` (0x180030f30, 39,174 指令单元)。
- `AcDbImpEntity::dwgInFields` 第一句调 `AcDbImpObject::dwgInFields` (0x1800321d0)，然后按 dwgVersion 读大量 AcDbEntity 标准字段，使用 filer vtable +0x88（多次，handle 类字段）、+0x158（byte）、+0x178 等；反编译伪码中 **完全没有 +0xc0（readString）**。
- `AcDbImpObject::dwgInFields` 伪码也无 +0xc0；只做标准对象字段/句柄与主位流读取（+0x98/+0x68/+0x178 等）。
- 因此：TEntityBase 的**文本流起点仍是首个 GUID 串**（base 不消耗 text），但 **主位流起点不在 common entity data 结束处**；此前用 811029 作为 TEntityBase 主位流起点、并据此断言 flags/句柄流的做法不成立。必须先按 `AcDbImpObject::dwgInFields` + `AcDbImpEntity::dwgInFields` 消耗掉标准对象/实体字段，才能对齐 TEntityBase 的 main bit 位置。
- 仍未解：TEntityBase 文本 flags 77→count1 48 与该对象 292-bit 句柄流放不下 48 个标准 ref 的矛盾；可能 48 并非真实 SoftPointer 数（因为之前主位流起点错误，但 flags/count 来自文本不受主起点影响），或该 0x33c/0x2bc 是 SaveAs 后 proxy 重封，需继续查 `AcDbFastDwgFiler`/实际文件 filer 的 `readSoftPointerId` 实现。
- 另：AcDbOwnerFiler::readSoftPointerId (0x180125444) 明确 tail-jump `[父filer+0x10] vtable+0x98`，证明 vtable+0x98 确为 readSoftPointerId；AcDbFastDwgFiler 未见导出方法名，仅 RTTI 类型串存在。
- 新产物：`/opt/data/cache/scratch/rea-out/acdbimpentity_dwgin.pseudo.c`、`acdbimpobject_dwgin.pseudo.c`。

### 2026-12-24 追加：`TZ2018.dwg` 全部 T20 类 proxy=1 → 是 Proxy 保存，不是原生 T20 字段流
- 用 `Classes(w.read_section('AcDb:Classes'))` 读 class 表：520–533、535–546 的所有 `TDb*`/`TCH_*` 条目 **`proxy=1`**（位 1 = proxy not loaded）；只有 534 的 `AcDbMLeader` proxy=1025 是正常内置。
- 结论：`TZ2018.dwg` 是用**未加载 T20 ARX 的 AutoCAD 2024** 另存的，天正类对象被保存为 **AcDbProxyObject**，不是原生 `TDb*::dwgInFields` 数据。
- 由此上一节“`TEntityBase` 文本 flags=77→count1=48 与 handle stream 292 bits 放不下”的矛盾的真正原因：这些流是 **proxy 包装/保留的旧数据**，不能按原生 T20 字段语义要求 handle stream 自洽（如 0x33c 的 handle_bits 仅 56，更不可能容纳 48 个 ref）。
- 可以确定：proxy 保存保留了旧文本流里的 T20 加密字符串（因此文本可解密），但主位流/句柄流不一定仍是原生 T20 布局；**不能用这个样本验证 TEntityBase 的指针列表/完整原生解析**。
- 获原生样本的下一步：在 VM 里让 AutoCAD 真正加载 T20 注册类（proxy=0）后打开 TZ.dwg 再 SaveAs 2018；若 `arxload` 成功但类未注册，要修 `tch_initstart.arx` 初始化（回到菜单/注册原因调查）。
- 核对命令：`python3 -c "from dwg_classes_objects import Classes; from r2004_reader import Dwg; w=Dwg('/opt/data/cache/scratch/vmup/TZ2018.dwg'); print([(c['num'],c['proxy']) for c in Classes(w.read_section('AcDb:Classes')).classes if 520<=c['num']<=546])"`

### 2026-12-24 追加2：上一节“proxy=1 就是 Proxy 保存”**判断错误**，已用原生运行验证推翻
- `Classes` 里 `proxy` 字段只是 class 条目的 itemClassProxyFlags（能力位），`1` 不等于“对象以 proxy 形式存储”。不能借它判断保存时类是否加载。
- 正确做法：在 **VM 的 AutoCAD 用户注册表**（HKEY_USERS\S-1-5-21-592470311-3757786166-2834452750-1001\Software\Autodesk\AutoCAD\R24.3\ACAD-7101:804\Applications\T20_tch_initstart）加 `LOADCTRLS=1`, `LOADER=C:\Tangent\T20-PlugInV10.0\sys24x64\tch_initstart.arx`，使 ARX 在打开图纸**之前**加载。
- 该方式启动含 `TZ.dwg` 后，AutoLISP `(arx)` 输出里出现 `tch_initstart.arx tch_kernal.arx tch_pipebase.arx tch_pipewire.arx tch_strukernal.arx tch_utility.arx`（initstart 会带起其余 5 个）；结合 `LOADCTRLS=1` 才是在打开绘图前生效。
- 在这样加载的进程中，`(entget (ssname (ssget "X") i))` 对 `TCH_TEXT` 返回：
  `(0 . "TCH_TEXT") (100 . "AcDbEntity") ... (100 . "TDbEntity") ... (100 . "TDbText") (1 . "Callout Title")`
  —— 存在 **`TDbEntity`/`TDbText` 自定义 DWG 子类**，不是 `AcDbProxyEntity`；说明 T20 类已在内存中以**原生天正对象**实例化。
- 保存为 `C:\dl\TZ_native4.dwg` → `/opt/data/cache/scratch/vmup/TZ_native4.dwg`（69,605 B，MD5 `f99338a9f19d7c70d7f10f7502bb6ea3`，AC1032），这才是**原生 T20 重存样本**。其 0x2bc 的文本流 `next_text_pos` 由 813979 变 814043（+64 bits），其余 0x33c/0x397 暂同。
- 仍需用原生样本重做解析；此前“0x33c flags=191 后直接是 TDBXDATAMAP 标记”的异常仍存在，说明要么 `TEntityBase` 文本游标前还有未被建模的文本消费，要么 `TdReadItem uchar`/flags 的语义需要再核对。下一步应先检查 `AcDbImpEntity` 辅助函数是否间接消费 text 流。
- VM 临时改动：注册表新增 `T20_tch_initstart` 启动项；`C:\dl\launch_acad.bat` 现指向 `inspect_entities2.scr`（备份在 `launch_acad.bat.bak2` 与 `app_backup.reg`）；结束时恢复。
- VM 已恢复：移除 `T20_tch_initstart` 注册表启动项，`launch_acad.bat` 从 `.bak2` 还原，AutoCAD 已关闭；临时脚本留在 `C:\dl`。

## 2026-12-25 关键突破：TDbText 原生对象已端到端解出（fields/count/XDataMap/文本/数值）

- 纠正：`TEntityFields::DwgIn` 的 count 不是 main 里固定 4 字节，而是 `AcDbDwgFiler::readInt32`（同 AcDbMemoryDwgFiler `0x180034ae0`）的 2-bit 前缀编码：
  - `10` → 0（只吃 2 bit）；
  - `00` → 后 4 字节 raw；
  - `01/11` → 后 1 字节（&0xff）。
  0x4f6 在 main 版本字节后读 count 得 0，只前进 2 bit。
- 关键结构：`TEntityFields` 之后 `TEntityBase::DwgInFields` 调用 `TDbXDataMap::dwgInFields`（`this+0xd0`，`0x1c45e490`），并不是 TEntityFields。它从 text 读：
  - 直到明文 `TDBXDATAMAP_BLOCK_BEGIN_`；
  - key 字符串（如 `T20d1`），直到 `TDBXDATAMAP_BLOCK_END_`；
  - 每个 key 后 main 里读 `readInt32` 类型：`3`=再读 int32，`5`=`bdouble`，`8`=text 字符串，`0x13/0x15`=句柄，`0x4005/0x4006`=point3d(3×bdouble)，`0x4007/0x4008`=vector3d，`0x4009`=text 字符串。
- 0x4f6 实测 XDataMap：`T20d1` type5=1.0，`T20d2` type5=0.0，`T20d3` type3=0，`T20d4` type3=0；随后 text 串 `{FB4404A7-2317-4C60-90E7-DEE93987E6F6}` 是 TEntityBase 的 this+0x118。
- 随后一个 `TDReadItem uchar` 得 **this[0x120]=106**（text 原始密串解出 `"106"`）。注意：在 `TDbText::dwgInFields` 里 `this` 是 TDbText 指针，TEntityBase 子对象在 `this+0x18`，所以 TDbText 的 `this[0x120]` 其实是 TEntityBase `+0x108` 的 WCS seed（96），不是 106；TDbText 自身字段解密用 **seed=96**、version=`ownSubVer=19`。这是早前混淆源。
- TDbText own 字段（ownVer=4）：main 读到 `ownSubVer` 后：
  - `TDReadHardPointerId`（handle 流）、
  - text 明文串 `this+0x150`：`"Callout Title"`，
  - main `point3d`，实测 main 恰好读到 text_start（641869），值 `(28093.955143154315, 0.0, 81391.52597000003)`，
  - text 解密两个 double：`this+0x170=38.5`、`this+0x178=506.0`，
  - text 解密 uint：`this+0x188=71`，
  - text 解密 uchar：`this+0x18c=52`。
- 全解析对象（`flags & 3 == 0`）5 个，证据 `/opt/data/cache/scratch/rea-out/t20_tdbtext_decoded.json`：
  - 0x4f6 "Callout Title" d0=81200,d1=508, f170=38.5,f178=506,uint=71,uchar=52
  - 0x4f0 "Multi‑flight Staircase" d0=11000,d1=901, 832.5,4,170,1
  - 0x4cd "Breakline" d0=1400,d1=701, 632.5,7,275,9
  - 0x4e7 "axial grid with Dimension" d0=81900,d1=705, 332.5,104,476,134
  - 0x3aa "Section" d0=71800,d1=906, 834.5,501,371,247
- 余下 6 个 TDbText（0x33c/0x33d/0x3a7/0x3be/0x4d1/0x4ef）flags 低 2 位非 0（191/107/135/105/250/46），后续 text 直接是 `TDBXDATAMAP_BLOCK_BEGIN_`，与“先读 count1/count2 加密串”语义仍冲突；很可能是样本本身损坏/代理残留，单独列为未知，不影响 5 个完整对象。
- 解析器已落地 `/opt/data/dwg-re/research/tools/t20_parse.py`：`filer_int32`、`read_xdatamap`、`parse_tdbtext_full`；测试 `python3` 可复现 5 个对象。

## 2026-12-25 续：TDbText handle 流也对齐，完整对象四流闭合

- 把 handle 流纳入 `parse_tdbtext_full` 后，5 个对象全都把 **main/text/handle** 三个流读到对象终点（`data_end*8 - handle_pos = 0`）。
- TDbText 剩余句柄（common 之后）固定 3 个：
  1. `TDbText` 的 `TDReadHardPointerId(this+0x180)` → handle **0x11**（Standard 文字样式表记录）；
  2. `ownVer>=4` 的两个 `AcDbSoftPointerId` → `0x0`, `0x0`。
- 每个 TDbText 的 handle 区 56 bit = common 24 bit + own 32 bit（0x11 一个 16-bit reference + 两个 8-bit zero reference），无 padding；这验证了 `AcDbDwgFiler::readSoftPointerId` 就是标准 handleReference 流。
- 更新时再次证实 `TDbXDataMap::dwgInFields` 会先**丢弃文本串直到 `TDBXDATAMAP_BLOCK_BEGIN_`**（0x4f6 等无残留；0x2bc 的 `'834'` 是跳过的串）。
- 新问题：`0x2bc`（TDbWall）与 `0x3ac` 同 size 1825，common 后剩余 268bit，只够约 17 个 handle ref，但 TEntityBase flags 指示的 count 解码为 48/245 等不可能值；样本里多个对象 flags 低2位非0却没有 count 串。当前判断：**这是由过期 T20 插件写出的部分损坏/不完整对象**，TDbText 中 flags&3==0 的 5 个对象四流全闭合可作可靠依据；不拿 pointer-flag 对象的计数做通用规则。

## 2026-12-25 晚：TDbWall（TCH_WALL, 522, handle 0x2bc）全字段通关

### 关键纠正
- **`TDbWall` 不是 `TDbBaseWall`**。`TDbWall::dwgInFields` 独立在 `0x1c1b3920`（导出 19802），`TDbBaseWall::dwgInFields` 是另一个类的 `0x1c0c8f20`。此前把两者混用是 0x2bc 对齐失败的根源之一。
- 类版本字节（TDbWall 自己的 version）：`0..12`；`>12` → 0x12d。样本值 **12** 走 `>0xb` 分支。
- `>0xb` 分支读第二个字节 savever=**19**，然后用 `(ver=19, key=this[0x120])` 调 `TDReadItem/TDReadDouble`。这里的 `this` 是 TDbWall*，**`this[0x120]` = TEntityBase+0x108 = WCS seed = 96**（TEntityBase 子对象在 this+0x18）。TEntityBase 存的 objkey=140 在 TEntityBase+0x120 = TDbWall+0x138，这不被 TDbWall 字段使用。
- `TDReadItem(AcGePoint3d*)`（0x1c472330）在 ver>=0x11 时**不解密字符串**，直接 `filer+0x1a8` readPoint3d，走 main 流位编码 double（每次 3 个 bdouble）。
- `TDReadItem(ushort*/uint*/uchar*)` 在 ver>=0x10 时都走 text 流字符串解密 + `_wtoi`（已反编译确认 0x1c471ff0/0x1c472110/0x1c471ed0）。

### 流对齐（1825 B 对象）
- main: 811453 (class ver) → **811721 = text_start 恰好结束**（2×Point3d 用掉 268 bit）。
- text: 811721 + size 13514 → **825235 恰好结束**。
- handle: 825252 → 读到 825524，剩 20 bit = 两个 0x40(handle 0) + 4 bit `1111` 填充。
- `TDbWall >0xb` 分支的字段顺序（伪代码）：
  1. Point3d this+0x158 (main)
  2. Point3d this+0x170 (main)
  3. double bulge (text)
  4. uint this+0x1a0 (text)
  5. double 0x1b0 / 0x1b8 / 0x1c0 (text)
  6. 6× SoftPointerId → 0x1e8..0x210 (handle)
  7. uint 0x19c (text)
  8. if (byte)this[0x1a0]&0x10 → TchExport2::ReadPoly2D
  9. ushort cnt → 0x308 列表（cnt 个 SoftPointerId）
  10. uchar → 0x198（class_ver<4 时映射 10/20/40/60）
  11. uchar cnt → 0x348 列表
  12. 5× double → 0x1a8,0x1c8,0x1d0,0x1d8,0x1e0
  13. 4× HardPointerId → 0x390..0x3a8；2× SoftPointerId → 0x3b0/0x3b8
  14. uchar cnt → 0x240 列表
  15. TDReadBool → 0x2f0；plain string → 0x2f8；double → 0x300
  16. 2× SoftPointerId → 0x228/0x230
  17. uchar cnt → 0x3c0 列表
- **样本中 9/11/14/17 的计数读出来是 326/147/41/138（远大于 handle 流容量）**。按“未写指针列表”跳过这些循环后三条流仍精确到对象末尾；所以判断这些列表在本样本里是空/未写出（过期 T20 写坏），计数不可信。与 TEntityBase 的 48/251 现象同源。

### 0x2bc 解出的值
- TEntityBase: d0=91400, d1=308, flags=77, fields=0
- XDataMap: T20b2=0,T20b3=0,T20d12=100,T20d7=100,T20s1=A级,T20s14=砖,T20s4=普通砖,T20s8=0,T20s9=保温层,T20u11=256,T20u16→handle 0x2b2,T20u6=256
- tail `{FB4404A7-2317-4C60-90E7-DEE93987E6F6}`, objkey(TEntityBase+0x120)=140
- p158=(29051.984611632433,0,36510.020847512205); p170=(29051.984611632433,0,48824.944560872915)
- bulge=709; flag_1a0=901; d1b0=91800; d1b8=31900; d1c0=431000; u19c=504
- soft6=[0x33b,0,0x3ac,0x3ac,0,0]; l58raw=3460→byte132; 5 doubles 8870.080000001,100,700,904,605
- hard4=[0x35d,0x397,0,0]; soft2=[0x28e,0x26d]; c240raw=809; bool=709; str=''; d300=408; soft=[0,0]; c3c0raw=906

### 产物
- 解析器 `/opt/data/dwg-re/research/tools/t20_wall.py`（`parse_tdbwall`）
- JSON: `/opt/data/cache/scratch/rea-out/tdbwall_0x2bc_parse.json`
- 反编译:`tdbwall_dwgin.json` / `.log`

## 2026-12-25 深夜：TDbOpening(523) / TDbColumn(524) 解析通关

### 通用前缀（t20_baseline.py）
- AcDbEntity + TEntityBase::DwgInFields 之后：读派生类 ownVer，再读 subVer(=19)。
- TEntityBase 顺序（objVer=12）：wcs, d0,d1, flags, [flags&1]c1, [flags&2]c2, TEntityFields count(filer_int32),
  字段表, `this+0xd0` 子对象(=TDbXDataMap，读明文串直到 BEGIN)，tail 串 0x118，objkey(TDReadItem uchar)，派生 ownVer。
- **TEntityFields 字段**：name(+0xc0 明文串), type(+0x118 bit-short: 2bit前缀, 00=raw16,01=byte,10=0,11=256), value:
  0x65=wstring(+0xc0), 6=int32(2bit前缀), 5=ushort(bit-short), 3=uchar(+0x158), 200=double(bdouble)。
- TDbOpening fields 例子：name=乱码加密串（原样明文）、type=101(0x65)、值和内容 `门窗用途` / 0x35d 的 `门窗用途`；TEntityFields 里 name 是 T20 写出的乱码文本（未解）。
- xmap 的 T20s2 值 `PUB_HATCH`、`钢筋混凝土`、`钢筋砼` 等。

### TDbOpening（class 523），ownVer=6 → 读 subVer=19
- 0x397 / 0x35d 全字段：
  - p158 Point3d (29051.9846, 900/0, 40606.31/44758.69)；4 double 218200,61900,717500,9；u190 114/416；u194 59/3；
  - d198 402/109；s1b8=""；h1c0/h1c8；p1a0 (28676.98,0,同 z)；h1d0=0x2bc；u1d8=902/704；
  - hard5=[0x2c6,0x290,0x2c8,0x2c7,0x267]；d258=738.5/336.5；d2e0=61500/21500；d300=7400/410；d308=3440/5410；
  - seg_count_raw=603/202 → 空表跳过；
  - i208=100/407；u350=470/372；b352_raw=309/003；s358=""；d360..d378,d210=804,500,309,708,11800 / 205,700,502,1,1500。
- 三条流：main 恰在 text_start 结束、text 恰在 textend 结束、handle 到 data_end-4（4bit 填充 `1111`）。
- 输出 `t20_opening_parse.json`；工具 `t20_opening.py`。

### TDbColumn（class 524），ownVer=9 → 读 subVer=19
- **Poly2D 编码**：`flag u8` + `n bit-short` + n×[x raw little-endian double 64bit, y raw double, bulge bdouble]。
  （+0x198 readPoint2d = 2 个 raw double，不是 BD；对比 +0x1a8 readPoint3d = 3×bd、+0x188 double = bd。）
- 0x33b 值：p1d8=(29051.98,0,36210.02)；poly2d flag=1 n=4 四点 (35910/36510 × 28751/29351)，bulge=0；
  d1f0=238000；u1f8=156；cnt290_raw=222 跳过；u1fc=24；u2e0=308 (label bit 0)；
  h2e8=0x2bc；cnt158_raw=005 跳过；d2d0=1880；h2d8=0x3ac；d328=700；s330=s338=""；d3c8=11400。
- xmap: T20b0=0, T20s1=钢筋混凝土, T20s2=PUB_HATCH, T20s3=256, T20s4=100.0, T20s5=钢筋砼。
- 三条流：main 826601=text_start；text 835061=textend；handle 读到 835150，data_end 835200。
  **残余**：handle 流还剩 50 bit，其中能解出 2 个引用 `0x28e`,`0x26d`（与 TDbWall 里 soft2 相同值）+ 尾部，疑似共享/未建模字段，留待下轮。
- 输出 `t20_column_parse.json`；工具 `t20_column.py`。

### 通用发现
- 每个 T20 对象都在 text 流里存一份加密串表示数值/计数；样本中多数字段计数（列表长度）读出是不可信的
  （326/147/41/138、603/202、222/005 等）→ 实际列表为空/未写出；按空表跳过后三流仍精确闭合。
- 用引擎函数地址：TDbOpening @0x1c2a9fe0，TDbColumn @0x1c0d3e60，TchExport2::ReadPoly2D @0x1c499f10，
  TDbColumn::IsLabelEnabled @0x1c0d2ce0，XBayWindow::dwgInFields @0x1c07a8d0，FUN_1c00ce80(readString 包装)。

## 2026-12-25 重大更正：文本串前缀删除数 = 3（不是 1）

### 依据
- 编码侧 `FUN_1c4f0e90`（刚重反编译确认）：`ver` 满足 `ver-0x12 < 2`（即 0x12/0x13）时
  依次在 pos1、pos0、pos0 各插一个随机数字（`rand()%10`,`rand()%10`,`rand()%8`）→ **共 3 个前缀字符**；
  其他 `ver>0x10` 插 2 个。
- 读侧 `FUN_1c4f0cc0` 反编译只显示 1 次 `Delete`，是 Ghidra 漏掉内联调用；按 3 删除后
  数值全部变为合法 `%.16f`/`%d`（前缀 3 的解会留下前导 0 或 `8-87...` 这类非法格式）。
- `t20_parse.decrypt_t20` 已改为 `t[3:]`（ver∈{0x12,0x13}），与 `t20enc.py` 一致。

### 更正后的字段值（重跑 `t20_baseline.parse_base`）
| 对象 | flags | c1 raw | c2 raw | d0 | d1 | objkey | 备注 |
|---|---|---|---|---|---|---|---|
| 0x2bc TDbWall 522 | 3 | 3 | 4 | 400.0 | 8.0 | 8 | 之前 77/53/—/91400/308/140 全部作废 |
| 0x33b TDbColumn 524 | 1 | 9 | — | 600.0 | 0.0 | 6 | 之前 119/759/35/21600/600 作废 |
| 0x397 TDbOpening 523 | 0 | — | — | 900.0 | 3.0 | 3 | 之前 174/955/01900/403 作废 |
| 0x35d TDbOpening 523 | 4 | — | — | 600.0 | 2.0 | 5 | |

- flags 现在只有低位的 0/1/2(4)/3，符合 writer 用两个虚函数拼 bit0/bit1 的写法（高位仍出现 4/9，待核）。
- TDbColumn 新字段：`d1f0=8000.0, u1f8=2, cnt290=2, u1fc=80, u2e0=8` → `IsLabelEnabled=(8>>3)&1=1`！
  之前把 0x28e/0x26d 两个“残余句柄”解释为未建模字段的猜测作废：**label 分支启用**，
  会读 `FUN_1c00ce80(this+0x2f0)`、Point2d、h310、h318、d320，句柄正好凑齐 4 个引用。
- 更正后 opening 字段数值也都变整：如 0x397 `d170=8200, d178=900, d180=7500, d190...`。
- 流对齐（main/text 端点）不受影响（文本 token 消费顺序不变），但**数值语义全部要按 n=3 重写**。

### 未决（接续）
- TDbColumn label 分支的精确顺序まだ fitting：token 序列在 h2e8 后为 '5','80.0','0.0','','', '400.0'…；
  需确认 `FUN_1c00ce80` 是否真的不加密读串、Point2d 是否走 text 加密双值、cnt290=2 的 2 个 softptr 是否占句柄。
- 由于前缀修正，wall/column/opening 的 `t20_*.py` 解析脚本需重新对照反编译字段语义并重出 JSON；
  旧 JSON（`t20_opening_parse.json`,`t20_column_parse.json`,`tdbwall_0x2bc_parse.json`）中的数值均为 n=1 旧值，已过时。

## 2026-12-25 续：TDbColumn 0x33b handle 预算与 token 矛盾

- 完整 handle 流（`header.handle_stream_start=835078`, handle_bits=122 → 835200）实测只有 **5 个引用**：
  `0x255`(layer) + `0x2bc, 0x3ac, 0x28e, 0x26d`；`parse_entity_common` 已消费 layer，剩 **4 个**。
- `TDbColumn::dwgInFields`（ownVer=9 高分支）句柄需求：
  `list290(count=?) + hardptr 0x2e8 + [label: h310,h318] + list158(count=?) + hardptr 0x2d8`。
  唯一能塞进 4 个的方程：**list290=0, list158=0, label ON** → 4 个正好 =[0x2e8,h310,h318,h2d8]。
- 但按 n=3 前缀解出的 token 序列（sub=19 后）：
  `d1f0=8000.0 | u1f8=2 | list290=2 | u1fc=80 | u2e0=8(label ON) | '5' | '80.0' | '0.0' | '' | '' | '400.0' ...`
  出现矛盾：
  1) list290=2 却在预算里必须是 0；
  2) label ON 时下一个 `FUN_1c00ce80` 应读 **明文** 串，但 token5 是 base-26 密文（`'5005'` 解密形），不像标签文字；
  3) label OFF 时 list158 计数 token5=5 又超预算。
- 需要区分：样本（GitHub ACadSharp #1131 TArch 旧档）可能由**旧版 T20 writer**生成（WCS 为明文 GUID，而 2024 writer 会把 WCS 加密），旧 writer 的前缀/计数调整可能不同。
- 下一步（待做）：
  1) 用已知旧样本里一个**文本值可人工核对**的对象（如 TDbText 的 width/正文字符串或 TDbWall 坐标）反推该样本 writer 的准确前缀长度；
  2) 或用 `objdump`/re 检查 `FUN_1c4f0cc0` 读侧真正删除几个字符（留意反编译漏写的内联 Delete），以及旧 writer 的计数加减偏移；
  3) 核对 handle 流是否允许空引用不占字节（null handle 0 bit？）。

## 2026-12-25 定案：T20 串前缀 = 插在 3 个不同位置，不是「删头 3 个」

objdump 反汇编 `FUN_1c4f0cc0`（读）与 `FUN_1c4f0e90`（写）确认（Ghidra 漏了前两处 Delete）：

- 写（0x12/0x13）：`Insert(1,a)` `Insert(0,b)` `Insert(0,c)` → `c b X a Y ...`
  写其他 >0x10：`Insert(1,a)` `Insert(0,b)` → `b X a Y ...`
- 读（0x12/0x13）：`Delete(0,1)` `Delete(0,1)` `Delete(1,1)` → 去掉 t[0],t[1],t[3]，**保留 t[2]+t[4:]**
  读其他 >0x10：`Delete(0,1)` `Delete(1,1)` → 去掉 t[0],t[2]，**保留 t[1]+t[3:]**

即之前 t[3:] / t[2:] 都是错的（会扭掉第一个数字）。`t20_parse.decrypt_t20` / `t20enc.py` 已改；
`t20enc.py` 圆形自检（来回 600 组）通过。

### 纠正后的实测值（全部变成整数/合理值，且各流精确闭环）
| handle / 类 | flags | c1/c2 raw | d0 | d1 | objkey | ownVer | 流闭环 |
|---|---|---|---|---|---|---|---|
| 0x2bc TDbWall 522 | 3 | 5/3 | 100.0 | 0.0 | "0" | 12 | main=text_start, text=text_end, hr 余 20bit |
| 0x3ac TDbWall 522 | 3 | 5/3 | 100.0 | 0.0 | "0" | 12 | 同上 |
| 0x33b TDbColumn 524 | 3 | 5/3 | 100.0 | 0.0 | "0" | 9 | main=text_start, text=text_end, hr 余 2bit |
| 0x397 TDbOpening 523 | 3 | 5/3 | 100.0 | 0.0 | "0" | 6 | main=text_start, text=text_end, hr 余 4bit |
| 0x35d TDbOpening 523 | 3 | 5/3 | 100.0 | 0.0 | "0" | 6 | 同上 |
| 0x33c TDbText 525 | 0 | – | 100.0 | 0.0 | "0" | 4 | main=text_start |

- **TEntityBase 列表计数修正**：`flags&1` 计数 `-5`、`flags&2` 计数 `-3`（objVer>6）→ raw 5/3 都是 **0**，
  即没有指针列表。之前“计数不可信、跳过”的判断作废：真实含义是 **0**。
- TDbOpening 字段值现在全是整数：`d170=1200, d178=100, d180=1500, d188=0, u190=1, u194=1, d198=0,
  d258=3.5, d2e0=100, d300=40, d308=40, i208=0, u350=7, d210=100`；
  记录 `("门窗用途",101,"普通窗")` / `("门窗用途",101,"普通门")`。
- TDbText：`text="Wall & Window & Door"` / `"Square Column"`；`d170=3.5, u188=7, hard=17(0x11)`。
- TDbColumn：`d1f0=3000, u1f8=1, cnt290=2, u1fc=60, u2e0=0(label off), cnt158=0, d2d0=80, d328=0, d3c8=100`
  多段线 4 点矩形 (35910..36510, 28751..29351)，bulge 0。
  **句柄顺序修正**：TDbColumn 高版本分支的顺序是 `list290(soft×N) → h2e8 → [label: h310,h318] → list158 → h2d8`，
  所以 0x33b 的 4 个引用 = list290=[0x2bc,0x3ac]、h2e8=0x28e、h2d8=0x26d（不是 h2e8=0x2bc）。
  消费后 hr.p=835198，data_end=835200 → 余 2bit 填充。**0x33b 三流全闭包**。
- TDbWall 句柄互相印证：`soft6=[0x33b,0,0x3ac,0x3ac,0,0]`（墙连着柱 0x33b 与另一段墙），
  `hard4=[0x35d,0x397,0,0]`（两个门窗），`soft2=[0x28e,0x26d]`；
  TDbOpening 的 `h1d0=0x2bc` 指回墙 → **双向指针互相印证解码正确**。
- 0x2bc 的 `p158/p170` 与 0x33b 的 `p1d8` 坐标一致量级（29051.98 / 36510.02 / 36210.02）。

### TEntityField 类型扩展（`t20_baseline.parse_base` 已加）
`0` bool（1 bit）、`1/2` char（1 byte）、`3` uchar、`4/5` short/ushort（bit_short）、`6` int32（filer_int32）、
`7` uint32（blong 2bit 前缀）、`100` 嵌套、`0x65` wstring（text 流）、`200` double（bdouble）、
`0xc9..0xcd` 点/向量/scale、`0xce..0xd2` 句柄（handle 流）。
实测解析出的字段（全部等于合理业务语义）：
- 0x3a6/0x3a8 (`TDbSymbIndexPointer` 527): `标注位置点`(2,0) = char 0，`标注文字样式ID`(0xd0) → hard ptr `0x2b0`
- 0x3bc (532): `填充真彩颜色`(7, 3271557129 = 0xC30A...)
- 0x3bf (533): `线下文字页宽`(200, 0.0)
- 0x4c2/0x4c3 (536): `圆点大小`(200, 0.8)
- 0x4ce/0x4cf/0x4d0 (539): `标高注释在右侧`(6, 1)
- 0x4e2 (540): `变前项排列编号`(6, 0)
- 0x4f5 (544): `Y方向距离`(200, -7.0)

### 仍然失败的对象（5/45）
- `0x2af`(520 TDbConfig, 680B)、`0x2b9`/`0x446`(521, 13/14B)、`0x6ef`(545, 12B)、`0x6f0`(546, 32B)
  → `parse_base` 在 handle 流报 `handle code 0xf`。这些大概率是 520 TDbConfig 之类的独立格式
  （或 TEntityBase 之前还有别的头），需单独看其 dwgInFields。

## 2026-12-25: TDbDimension2 (526) 0x399 与 TDbMText (530) 0x3b5 通关

- `TDbDimension2::dwgInFields` @0x1c25c480：`<3` 且 `>=2` → subVer(19) 后全 TgDataEncrypt。
  样本 0x399 ownVer=2：`p150`(main bdouble×3) → `d168=6.283185307179586`(=2π) `d170=-7.76219286219748`
  → `h188=0x398` → `cnt400=5` + 5 个 double → `flags218=0`（无 flags&2/4/1/0x80 项，IsAngular 假）。
  end：main 217297==text_start；text 226901==text_end；handle 226966 / data_end 226968（余 2bit）。
  `xmap=[('T20V9_dRealDist2DimLine',5,-776.219286219748)]`。解析器 `t20_dim2.py`。
  其它分支（ownVer>=3 的 raw-filer 分支、flags&2/4/1/0x80、IsAngular、ownVer<2）尚未有样本验证。
- `TDbMText::dwgInFields` @0x1c36c5e0：先跑 `TDbText::dwgInFields`，再读自己的版本字节 `mv<=2`。
  mv=2 → `mtextSubVer`(19) + 2×TDReadDouble(0x1a0/0x1a8)。样本 0x3b5：seed 97，
  `text="Multiline Text\r\nLine 2\r\nLine 3\r\n...\r\nLine N"`，`d1a0=200.0`，`d1a8=1.4`，
  `h180=0x11, d170=3.5, u188=10, soft400=0, soft198=0`。
  end：main 330133 == text_start；text 337987==text_end；handle 338060 / data_end 338064（余 4bit）。
  解析器 `t20_mtext.py`。
- `TDbText::dwgInFields` @0x1c36c6d0：ownVer<3 旧分支（raw filer）；>=3 分支顺序：
  subVer → hardPointer 0x180 → wstring(readStr) → Point3d → 2 double → uint(0x188) → uchar(0x18c)
  → [ownVer>=4] 2 个 SoftPointerId(400,0x198)。与 `parse_tdbtext_full` 顺序一致，但 **hardPointer 在读 wstring 之前**
  （parse_tdbtext_full 里也是 hr.handle 先读，只是放在最后调用；顺序其实 OK）。

## 2026-12-25 TDbConfig (520, TCH_DBCONFIG) 0x2af 通关 — 非实体类，走 AcDbObject 公共头

- **关键区别**：TDbConfig / TDbBuildingManager / TDbOpeningDetailManager 的 `dwgInFields` 调的是
  `AcDbObject::dwgInFields`（不是 AcDbEntity），因此 **没有** gfx/entmode/图层等实体公共段，也没有 TEntityBase，
  没有 WCS/seed、没有 TgDataEncrypt（数值全部按位编码 main 流，字符串走 text 流明文）。
- 非实体公共头（ACadSharp `readCommonNonEntityData`）：
  owner 句柄在 handle 流最前 → numReactors(BL) + reactors(句柄) → xdict_missing(B) → [xdic 句柄] → hasDsBinary(B)
  → 直接进入类自己的 dwgInFields。
- `TDbConfig::dwgInFields @0x1c21c9c0`（ver<0xc 有效；样本 ver=11）顺序（filer vtable：0x158 readByte,
  0x188 readDouble, 0xc0 readString, 0x168 readBool, 0x88 hardPointer, 0x148 ushort）：
  ver → d20,d28 → u30(ushort) → b32,b33,b34,b35 → d38,d40 → b48,b49 → [ver>2] u4c(uint32) → d50,d58
  → 12 strings(0x60..0xd8) → 12 doubles(0xe0..0x158) → 2 handles(0x1d0/0x1d8, 这是 DOTE/DASH 线型对象)
  → [ver>5] 4 strings(0x1e0,0x1e8,0x70,0xb0) → 2d(0xf0,0x130) → 2s(0x78,0xb8) → 2d(0xf8,0x138)
  → 8 bool(0x160..) → 8 hardPointer(0x180..) → 8 ushort(0x1c0..) → [ver>6] d1f0,b1f8,d200,b208,d210,d218,d220
  → [ver>7] TEntityFields::DwgIn(+0x228) → [ver>=0xb] b258,b259 → [ver>9] 3 bool → d260 → done。
- 0x2af 实测（全流闭环：main 787049 == text_start，text 790041 == text_end，handle 790202/790208 余 6 个 1 填充）：
  - d20=100.0 d28=3000.0 u30=3 b32=0 b33=0 b34=3 b35=0 d38=0.4 d40=450.0 b48=0 b49=0 u4c=0 d50=1.0 d58=100.0
  - 12 串：['','','','','SOLID','','','','普通砖','天然石材','钢筋混凝土','金属']
  - 12 doubles：0.2,0.4,0.4,0.4,0.4,0.4,0.25,0.5,0.5,0.5,0.5,0.5
  - handles 0x2ae/0x25e（DOTE/DASH 线型）；串 ['','TArch','','']；d 0.4/0.5；串 ['','']; d 0.4/0.5
  - 8 bool 全 0；8 hardPointer 全 0；8 ushort 读到 bit-short code 3 (=0xFFFF 未设)
  - d1f0=0.3 b1f8=2 d200=0.6 b208=0 d210=3.0 d218=0.75 d220=0.3
  - TEntityFields 13 项（这是天正全局设置项，纯中文名）：
    THvac_HideDraw=1 / THvac_HideExtent=0.0 / THvac_PipeDuctBreak=0 / THvac_PipeHideWidth=0.0 /
    THvac_RunHide=1 / THvac_ShowWidth=0 / 凸窗加保温=1 / 单行文字样式="STANDARD" / 幕墙固定样式=0 /
    幕墙样式不随比例=0 / 幕墙样式界限比例=150.0 / 轴号字高系数=0.7 / 轴号文字样式=0
  - b258=0 b259=1 b19=b18=b1a=1 d260=2.5
- 解析器 `t20_config.py`，输出 `t20_config_parse.json`。
- 0x6ef(545 TDbBuildingManager)、0x6f0(546 TDbOpeningDetailManager)、0x2b9/0x446(521) 也是 AcDbObject 系
  （`TDbBuildingManager::dwgInFields @0x1c42c420` 同样是 AcDbObject 后 ver<2 分叉 + ushort 嵌套表）,
  但它们只有 12–32 字节，body 位不足 20 bit，和 ver/计数的读法还差对齐，留待后续。

## 2026-12-25 TDbDrawingName（TCH_DRAWINGNAME, 529, handle 0x3ab）通关

- 反编译 `TDbDrawingName::dwgInFields @0x1c274be0`（链：`TDbCurveEntity::dwgInFields` = `AcDbEntity` + `TEntityBase(this+0x18)`）。
- **自己版本字是 readInt16（bit-short）不是 byte**：`ver = bit_short(br)`；`g_nVersion < ver → 0x12d`。
  ver>3 分支：`encver = br.byte()`（TgDataEncrypt 版本参数）→ 之后 `TgDataEncrypt::TDReadItem/TDReadDouble/TDReadBool(...)` 的
  第 1 实参都用 encver、第 2 实参是 `this[0x120]`（= TEntityBase seed = 96）。
- TDReadItem(Point3d/Point2d) 在 encver>=0x11 时走 filer 直读（main bdouble 位编码），
  TDReadDouble/TDReadItem(uchar/ushort)/TDReadBool 走 text 流加密串（`decrypt_t20(s, encver=19, key=96)`）。
- 0x3ab 实测闭环（main==text_start 275477；text 到 283305==text_end；handle 用到 283378，剩 6 bit 111111 填充到 283384=data_end）：
  objVer=12 saveVer=19 seed=96 d0=100 d1=0 flags=0 fields=0 xmap=0；
  own_ver=4 enc_ver=19；
  p150=(0,0,0)；name_text="Drawing Title"；scale_text="1:100"；
  d178=0.0 d180=7.0 d188=5.0 d190=0.7 d198=0.6；
  h1a0=0x11 h1a8=0x11（两 hardPointer 都指文本样式 = STANDARD）；b1b0="0"；u1b2=1 u1b4=7；
  p1c0=(15206.19, 0.0, 42265.84)。
- 解析器 `t20_drawname.py`，产物 `t20_drawname_parse.json`。
- 类号↔类名对照表已在本文档顶部（520–546）。
- 下一步候选：528 TDbSymbSection（0x3a9，dwgInFields @0x1c347a10，父 `TDbSymbWithText::dwgInFields`）、
  531 TDbRadiusDim（0x3b8，@0x1c25d640）等。

## 2026-12-25 TDbSymbSection（TCH_SYMB_SECTION, 528, handle 0x3a9）通关

- 链路：`TDbCurveEntity` → `TDbSymbWithText::dwgInFields @0x1c3482d0` → `TDbSymbSection::dwgInFields @0x1c347a10`。
- **TDbSymbWithText**：版本 = filer `+0x158` readByte（样本 4）；
  `if ver>4 → 0x12d`；`if ver<4` 旧路径；否则 `enc=readByte` 然后
  hr.h150(硬指针), `TDReadDouble` d158, `TDReadDouble` d160, hr.h168(硬指针), `TDReadItem(ushort)` u170（key=this[0x120]=seed）。
- **TDbSymbSection**：版本 = filer `+0xa8` readChar（样本 **3**，3<=ver<4 中间路径）：
  `enc2=readByte`(19)；`TDReadItem(uchar)` +0x178；`TDReadDouble` +0x210；`TDReadItem(uchar)` count；
  loop count × `TDReadItem(Point2d)` → 指针表 +0x180；
  string +0x218；2×Point2d；string +0x280；2×Point2d；double +0x290；ushort +0x2a0；
  硬指针 +0x288（handle 流）；double +0x298/+0x2a8；`TDReadItem(uchar)` limb count，loop limb×Point2d；
  ushort +0x2f8；double +0x300/+0x308；uchar +0x310；double +0x318；filer end。
- **关键坑：`TDReadItem(AcGePoint2d*)`（filer vtable +0x198 → readPoint2d）读的是 raw 8 字节 little-endian double ×2（无 bit 前缀）**；
  而 TDbDrawingName 的 `TDReadItem(AcGePoint3d*)`（+0x1a8）走 BD bit 编码（3 个 bdouble）。两种点编码不同。
- 反编译 `TgDataEncrypt::TDReadItem(Point2d) @0x1c4722e0`、`(Point3d) @0x1c472330`：两者都只调 filer +0x198/+0x1a8；
  `param_1 >= 0x11` 时先读入局部再按 x/y（或 z 序）交换写回。
- 0x3a9 实测闭环：main 257383 == text_start；tx 268703 == text_end；handle 268816 == handle_end（无填充）。
  种子 97（WCS 同、saveVer 19）。
  值：swt_ver=4, swt_enc=19, sec_ver=3, sec_enc=19；xmap=[('T20d35',3,0),('T20d37',3,0)]；
  h150=0x3a4, d158=5.0, d160=0.0, h168=0x288, u170=7；u178=1, d210=π, cnt=2；
  pts=[(29903.538,56406.378),(26521.795,56406.378)]；s218='1'；q220≈(7.276e-14,-3.638e-14)×2；
  s280='A01'；q250=(0,0)×2；d290=3.5, u2a0=0, h288=0x2b0, d298=-1000.0, d2a8=0.0；
  limb_cnt=0；u2f8=108, d300=3.0, d308=10.0, u310=2, d318=0.0。
- 解析器 `t20_symbsection.py`，产物 `t20_symbsection_parse.json`。

## 2026-12-25 TDbRadiusDim（TCH_RADIUSDIM, 531, handle 0x3b8）通关

- 反编译 `TDbRadiusDim::dwgInFields @0x1c25d640`：`TDbCurveEntity` → ver=readByte(+0x158)（样本 **2**）；`>2 → 0x12d`；`<2` 旧路径。
- ver==2 分支：`enc=readByte`(19)，key=this[0x120]=seed 96：
  ushort rflags +0x150；hardPointer +0x1b0（handle 流 0x3b7）；double +0x188；Point3d +0x158（BD bdouble×3）；
  Point2d +0x170（**raw double×2**，+0x198）；`rflags&4` → string +0x190；`rflags&2` → Point2d +0x198。
- 0x3b8 闭环：main 338885==text_start；tx 343465==text_end；hr 343536==handle_end（6 位 111111 填充）。
  rflags=0 → 无 string/Point2d 附加；h1b0=0x3b7, d188=-26.0,
  p158=(20335.75, 0.0, 51798.66), p170=(20406.03, 53943.34)。
- 解析器 `t20_radiusdim.py` → `t20_radiusdim_parse.json`。

## 2026-12-25 TDbSymbIndexPointer（TCH_INDEXPOINTER, 527, 0x3a6 / 0x3a8）通关

- `TDbSymbIndexPointer::dwgInFields @0x1c346410`：`TDbCurveEntity` → `TDbSymbWithText`（ver=4/enc=19）→ 自身。
- 自身 ver = readByte（样本 **5**）; `>5 → 0x12d`；`4<ver` 走加密分支：`enc3=readByte`(19)。
  序列：uchar +0x178；Point2d +0x180、+0x198（raw）；double +0x1b0/+0x1b8/+0x1c0；
  4 串 +0x1d8/+0x1e0/+0x1c8/+0x1d0（"1","-","",""）；
  uchar count → count 个 string 入表 +0x228（样本 0）；再 uchar count → 表 +0x1e8（样本 0）；
  double +0x268(-1000)、+0x278(0)；uchar → uint +0x270(3)；
  `TchExport2::ReadPoly2D @0x1c499f10`（+0x280）：readByte(+0x158) grip、bit-short(+0x148) 点数 count、
    循环 count×{Point2d(raw)+double(BD)}；样本 grip=0, count=0；
  double +0x310(0.0)；string +0x318("")；hardPointer +0x320（handle 流：0x3a6→0x15, 0x3a8→0x0）；end。
- 两样本都闭环：
  - 0x3a6: main 227727==text_start, tx 238911==text_end, hr 239040==handle_end（无填充）；seed 94
  - 0x3a8: main 245973==text_start, tx 256229==text_end, hr 256352==handle_end（尾部 2 位 `11` 填充）；seed 95
- 值：0x3a6 p180=(29054.91,48118.65) p198=(31214.0,48118.65) d1b0=5 d1b8=7.8969 d1c0=869.09；
  0x3a8 p180=(29070.18,45665.25) p198=(26579.10,46469.90) d1b0=5 d1b8=7.9811 d1c0=5.0。
- 解析器 `t20_symbindex.py` → `t20_symbindex_parse.json`。

## 2026-12-25 TDbRectStair（TCH_RECTSTAIR, 532, handle 0x3bc）通关

- 链：`TDbCurveEntity` → `TDbPolyPathEnt::dwgInFields @0x1c2cf6b0` → `TDbRectStair::dwgInFields @0x1c3e8480`。
- TDbPolyPathEnt：ver=readByte（样本 3）；`<3` 直接 vtable+0x98 读 SoftPointerId；`==3` 先 enc=readByte 再 TDReadItem(SoftPointerId)。
- TDbRectStair ver=readByte（样本 **7**）；`<8`、`<7` 旧路径、`==7` 加密分支：enc2=readByte(19)，
  Point3d +0x178(BD×3)；double +0x190；doubles +0x158..+0x170；uchar +0x198/+0x199；double +0x1a0/+0x1a8；
  uchar +0x1c0/+0x1c1/+0x1c2；double +0x1b0/+0x1b8；uint +0x1c4；double +0x1c8/+0x1d0/+0x1d8；
  hardptr×4 +0x1e0/+0x1e8/+0x1f0/+0x1f8；double +0x200/+0x208；uchar +0x210；
  **double ×9**（+0x218,+0x220,+0x228,+0x230,+0x238,+0x248,+0x240,+0x250,+0x258）；
  hardptr×3 +0x268/+0x278/+0x270；`saveVer>=0xb && ver>=5` → ushort +0x260；end。
- 0x3bc 闭环：main 353097==text_start；tx 375395==text_end；hr 375580，尾部 4 位 `1111` → 375584==handle_end。
  值：d158=150, d160=270, d168=1230, d170=1200；u198/u199=10/10；d1a0=2560,d1a8=900；
  u1c0/1c1/1c2=1/0/2；d1b0=60,d1b8=0；u1c4=394757；d1c8/1d0/1d8=200/120/120；
  h1e0..=0x275,0,0,0x274；d200/208=477.74/872.26；u210=0；
  d218..258=60,60,675,0.5236,3.5,1200,1200,1200,1200；h=0x28a,0x2b0,0x288；u260=9。
- 解析器 `t20_rectstair.py` → `t20_rectstair_parse.json`。

## 2026-12-25 TDbSymbMultiLeader(533, 0x3bf) 与 TDbSymbComposing(536, 0x4c2/0x4c3) 通关

### TDbSymbMultiLeader @0x1c346eb0（父 TDbSymbWithText）
- 本类 ver=readByte（样本 7，>7→0x12d）；ver>=7 加密 enc2(19)：
  uchar +0x178；Point2d +0x180(raw)；double +0x198；uchar +0x1e8；
  string +0x1f0 / +0x1f8（明文）；uchar n → n×Point2d(raw) 列表(+0x1a0)；
  double +0x1e0；double +0x210；uchar→uint +0x17c；double +0x218；
  uchar +0x224；Point2d +0x228(raw)；Point3d +0x240(BD)；Point3d +0x258(BD)；end。
- 0x3bf 闭环：main 382803==ts, tx 392515==txend, hr 392608==hend（尾 4 位 `1111`）。
  值：u178=1, d198=43.3476, list=[(28873.94,69847.83)], d1e0=3.0, d210=-1000, u17c=3, d218=0, u224=0,
  p240=(28767.88,0,69953.89), p258=(28980.01,0,69741.76)；字符串 Multileader Superscript/Subscript。

### TDbSymbComposing @0x1c3451c0（父 TDbSymbWithText）
- 本类 ver=readByte（样本 4，>4→0x12d）；ver==4 加密 enc(19)：
  uchar +0x178；double +0x1b8；Point2d +0x180(raw)；Point2d +0x198(raw)；
  string +0x1b0(明文)；double ×5: +0x1c0,+0x1c8,+0x1d0,+0x1d8,**+0x1e8**；
  uchar→uint +0x1f0；uchar→uint +0x1e0（注意顺序 0x1f0 先、0x1e0 后）；end。
- 0x4c2/0x4c3 均无填充精确闭合。0x4c3 s1b0="Dimension\r\nLine2\r\nLine 3\r\n4\r\n5"。
- 解析器 `t20_symbmulti.py`、`t20_symbcomp.py`；产物 `t20_symbmulti_parse.json`、`t20_symbcomp_parse.json`。
- 已定位但未解：TDbSymbArrow @0x1c344e10(537)、TDbSymbCut @0x1c3459b0(538)、TDbSymbElevation @0x1c345f40(539)、
  TDbAxisLabelSet @0x1c205710(540)、TDbMultiStair @0x1c3b9860(541)、TDbParallelStair @0x1c3c9ff0(542)、
  TDbMountRoof @0x1c425f70(543)、TDbSymbDrawingIndex @0x1c345b70(544)。

## 2026-12-25 TDbSymbArrow（TCH_SYMB_ARROW, 537, 0x4c8）通关

- `TDbSymbArrow::dwgInFields @0x1c344e10`；父链 TDbSymbWithText（ver4/enc19：h150 hardptr、d158、d160、h168 hardptr、u170）。
- 本类 ver=readByte（样本 **6**；`>=7 → 0x12d`）；ver>=6 加密分支 enc=readByte(19)：
  uchar +0x178 → string +0x210(明文) → Point3d +0x218（TDReadItem → main +0x1a8 BD×3）→
  `TchExport2::ReadPoly2D @0x1c499f10`（byte grip + bit-short count + count×{Point2d raw + double BD 凸度}）→
  double +0x230 → uchar +0x238 → double +0x240 → bool +0x248 → string +0x250(明文) → Point3d +0x258(BD×3) → end。
- ver<6 旧路径明文读 h150/d158/d160/h168/u170 等（未实现，见反编译）。
- 0x4c8 闭环：main 460175==ts；tx 467789==txend；hr 467878→467880 尾 2 位 `11`。
  值：u178=1, s210="Arrow Dimension Up text", s250="下", poly grip=0 n=3（三个 X 形点、凸度 0）, d230=3.0, u238=0,
  d240=-1000.0, b248=1, p218/p258=(0,0,0)。
- 注意 `ReadPoly2D` 结束时调用 filer vtable+0x38（不是对象结束，只是惯例调用）；此前误把它当额外句柄。
- 解析器 `t20_symbarrow.py` → `t20_symbarrow_parse.json`。

## 2026-12-25 TDbSymbCut（TCH_SYMB_CUT, 538, 0x4c9）通关

- `TDbSymbCut::dwgInFields @0x1c3459b0`；**直接父类 TDbCurveEntity（不经 TDbSymbWithText）**。
- 本类 ver=readByte（样本 **2**；>2 → 0x12d）；ver==2 加密分支 enc=readByte(19)：
  `TchExport2::ReadPoly2D`(→ +0x150) → uchar +0x1e0 → **每 limb（=多边形点数）一个 TDReadBool → +0x1e8 列表**。
- 0x4c9 闭环：main 468641==ts，tx 473165==txend，hr 473208（尾 `11` 2 位）。
  值：poly grip=1 n=4（矩形 4 点，首段凸度 1.0），u1e0=1，limbs=['1','0','0','0']。
- 解析器 `t20_symbcut.py` → `t20_symbcut_parse.json`。

## 2026-12-25 TDbSymbElevation（TCH_SYMB_ELEVATION, 539, 0x4ce / 0x4cf / 0x4d0）通关

- `TDbSymbElevation::dwgInFields @0x1c345f40`；父链 TDbSymbWithText（h150,d158,d160,h168,u170）。
- 本类 ver=readByte（样本 **5**；`>=6 → 0x12d`）；ver==5 加密 enc=readByte(19)：
  uchar flags +0x178 → Point2d +0x180(raw) → string +0x198(明文) → double +0x1a0 →
  **[flags&4] double +0x1b0；[flags&8] double +0x1a8** →
  double +0x1b8 → uchar +0x1d8 → Point2d +0x1c0(raw) → Point2d +0x1e8(raw) →
  string +0x1e0(明文) → uchar +0x200 → end。
- 三对象闭环（尾填充 6/6/2 个 `1`）：
  - 0x4ce flags=0（不走额外 double）：p180=(8369.73,41471.87), s198="22.66669", d1a0=12.48, d1b8=-1000, u1d8=167
  - 0x4cf flags=32(0x20)：p180=(7253.00,41732.10), d1a0=3.0, u1d8=175
  - 0x4d0 flags=12(bits 4+8 都置位→d1b0=7, d1a8=7)：p180=(5785.30,41657.97), d1a0=12.48, u1d8=167
  - 三者 s1e0=""，u200=0（d1e0 空串/0）
- 解析器 `t20_symbelev.py` → `t20_symbelev_parse.json`。

## 2026-12-25 TDbAxisLabelSet（TCH_AXIS_LABEL_SET, 540, 0x4e2）通关

- `TDbAxisLabelSet::dwgInFields @0x1c205710`；直接父类 TDbCurveEntity。
- ver=readByte（样本 **7**；`>=8 → 0x12d`）；`ver>=3` 先读 **ushort +0x150（readInt16 明文 main 位流）**；
- `ver>=7` 加密分支 enc=readByte(19)：
  hardptr +0x200 → Point2d +0x160(raw) → Point2d +0x178(raw) → double +0x158(凸度) → uchar n →
  n×项: ushort flags（加密）→ string name（**明文 text**）→ double d0（加密）→
    **[flags&0x80] d1；[flags&0x100] d2；[flags&0x400] d3；[flags&0x800] d4** →
  double +0x1e0/+0x1e8/+0x1f0/+0x1f8 → hardptr +0x208 → ushort +0x210、+0x212 → end。
- 0x4e2 闭环（无填充）：u150=0；h200=0x4d7；p160=(-8031.75,54725.59)；p178=(-2629.86,54725.59)；
  n=4，项名 '1','2','3','4'，d0=1200/1500/2100/0（flags 全 0）；d1e0=0,d1e8=40,d1f0=40,d1f8=4；h208=0x282；u210=7,u212=1。
- 解析器 `t20_axislabelset.py` → `t20_axislabelset_parse.json`。

## 2026-12-25 TDbMultiStair（TCH_MULTI_STAIR, 541, 0x4ed）通关

- `TDbMultiStair::dwgInFields @0x1c3b9860`；父 TDbCurveEntity；ver=readByte（样本 **5**；<5 明文老版）。
- ver>=5 加密 enc=readByte(19)：
  uint +0x150 flags（加密文本）→ uchar +0x154、+0x155 → uchar n → n×Point2d +0x158(raw) →
  **double ×11**：+0x1e8/+0x1f0/+0x1f8/+0x200/+0x208/+0x210/+0x218/+0x220/+0x228/+0x230/+0x238 →
  **hardptr ×4**：+0x250/+0x258/+0x260/+0x268 →
  **[flags&0x200]** double +0x240/+0x248（否则 0；本样本 0x660 有该位）→
  uchar +0x270 → bool（TDReadBool，丢弃）→ int32 cnt（TDReadInt32）→ cnt×uchar 列表 +0x278 →
  double ×5：+0x2b8/+0x2c0/+0x2c8/+0x2d0/+0x2d8 → hardptr ×3：+0x2e0/+0x2f0/**+0x2e8**（顺序 2e0,2f0,2e8）→ end。
- 0x4ed 闭环：main 564599==ts, tx 582965==txend, hr 583142→583144 尾 `11`。
  值：flags=0x660=1632, u154=1,u155=0, poly_n=2, d240=-76142.7, d248=-75573.4, u270=0, list_cnt=1 列表 ['0'],
  ds2=[60,60,675,0.5236,3.5], h2e0=[0x28a,0x2b0,0x288]。
- 解析器 `t20_multistair.py`；产物 `t20_multistair_parse.json`。

## 2026-12-25 TDbParallelStair（TCH_PARALLEL_STAIR, 542, 0x4ee）通关

- `TDbParallelStair::dwgInFields @0x1c3c9ff0`；父 TDbPolyPathEnt（ver3/enc19/softptr）。
- 本类 ver=readByte（样本 **1**；>1 → 0x12d）；ver==1 加密 enc=readByte(19)：
  Point3d +0x190（main BD×3）→ double +0x1a8 → double×7 (+0x158..+0x188) → uchar +0x1b0,+0x1b1 →
  double +0x1b8,+0x1c0 → uchar +0x1e8,+0x1e9,+0x1ea → double×4 (+0x1c8..+0x1e0) →
  int16 +0x1ec → double +0x1f0,+0x1f8 → uint +0x200 → double +0x208,+0x210,+0x218 →
  7 hardptr (+0x220,228,230,238,240,250,**248**) → uchar +0x258 → end。
- 0x4ee 闭环：main 583537==ts, tx 602803==txend, hr 602988→602992 尾 `1111`。
  值：p190=(36527.59,0,74840.80), d1a8=0, 158..188=[150,270,1200,2400,1200,1200,1200], u1b0/u1b1=10/10,
  d1b8=5000,d1c0=900, u1e8..=[1,0,0], d1c8..e0=[60,0,60,60], i1ec=5, d1f0=0.5236,d1f8=3.5, u200=263701,
  d208=200,d210=120,d218=120, hs=[0x275,0,0,0x274,0x28a,0x2b0,0x288], u258=0。
- 解析器 `t20_parstair.py` → `t20_parstair_parse.json`。

## 2026-12-25 TDbMountRoof（TCH_MOUNT_ROOF, 543, 0x4f4）通关

- `TDbMountRoof::dwgInFields @0x1c425f70`；父 TDbPolyPathEnt（ver3/enc19/softptr）；本类 ver=readByte（样本 **2**；>2→0x12d）。
- 先调 `TRoofBase::Read @0x1c424630`（this+0x158）：
  - 自版本字节（样本 3；<2 明文）；ver>=2：enc=readByte(19)，4×hardptr，3×double(+0x20,+0x30,+0x38)，
    uchar +0x28，int32 cnt1 → cnt1×ReadPoly2D，int32 cnt2 → cnt2×softptr（样本都 0）。
  - **critical**：RoofBase 内 TDReadDouble/TDReadInt32 的 key = 0（反编译显 `0,0`；对应 this+0x278 的 bool=0），
    不是 WCS seed！用 seed 95 解出垃圾，用 key 0 + ver19 却正好为 200.0/0.0/0.0。
  - 样本：roof d20=200,d30=0,d38=0,u28=0,cnt1=0,cnt2=0；4 个 hardptr 全 0。
- 本类 ver>=2 分支 enc=readByte(19)：Point3d +0x218(main BD×3)；double 顺序 **+0x230,+0x238,+0x240,+0x260,+0x248,+0x250,+0x270,+0x268**；bool +0x278。
  值：p218=(37078.05,0,98719.14), d230=0, d238=7270.52, d240=3209.77, d260=1.081, d248=600, d250=0, d270=3000, d268=1100, b278=0。
- 闭合：main 617325==ts, tx 629725==txend, hr 629806→629808 尾 `11`。
- 解析器 `t20_mountroof.py` → `t20_mountroof_parse.json`。

## 2026-12-25 TDbSymbDrawingIndex（TCH_SYMB_DRAWING_INDEX, 544, 0x4f5）通关

- `TDbSymbDrawingIndex::dwgInFields @0x1c345b70`；父 TDbSymbWithText(ver4/enc19)；本类 ver=readByte（样本 **3**；>3→0x12d）。
- ver>=3 加密 enc=readByte(19)：Point2d +0x178(raw) → double +0x190、+0x1a0 → 3 明文串 +0x1a8/+0x1b0/+0x1c8 →
  hardptr +0x1c0 → double +0x1d0、+0x1d8 → uchar +0x1b9、+0x1b8 → double +0x1e0、**+0x198（最后）** → end。
- 0x4f5 闭合：main 630575==ts, tx 641323==txend, hr 641460→641464 尾 `1111`。
  值：p178=(27030.77,82148.32), d190=7, d1a0=0.5, 串 "1"/""/"1:20", h1c0=0x2b0, d1d0=3.5, d1d8=9, u1b9=1, u1b8=2, d1e0=0, d198=6。
- 解析器 `t20_dwgidx.py` → `t20_dwgidx_parse.json`。
- 至此 527–544 中所有 TCH 实体型类（除 521/545/546 三个非实体小对象）全部通关。

## 2026-12-25 非实体小对象 521 / 545 / 546 通关（`t20_smallobj.py`）

- 公共头（非实体 AcDbObject，起点 header_end_bit-2）：`nreactors=blong`、`xd_missing`、`has_ds`；handle 流：owner → reactors → [xdict]。
- 共 4 个对象：0x2b9/0x446 (521)、0x6ef (545)、0x6f0 (546)，全部 `closed=True`。
  - 521（未命名辅助类，owner 0x2b8/0x445 名为 `ACAD_SORTENTS` 的字典）：body 只有 1 个 `bshort count=0`；
    handle 流 3 个：owner、reactor(同 owner)、**额外挂起句柄** 0x2b2 / 0x1f（均为 type 49）。
  - 545 TDbBuildingManager @0x1c42c420：`ver` byte=1；`count` = 明文 bit-short=0（无文本流）。
  - 546 TDbOpeningDetailManager @0x1c42e400：`ver`=1；`enc`=19；`count` = 加密 uchar/ushort 从 text 流解出（样本 "0" → 0）。
    **关键**：非实体对象的 key/seed 不存在，TDReadItem 的 key 实际用 0（ver19+key0 解出 "0"）。
- 三者 main 结束位置：有文本时 == text_start；无文本时 == hs-1（hs-1 是“文本流存在”标志位）。
  handle 流尾部统一有 5 位全 1 填充（`11111`）。
- 解析器 `t20_smallobj.py` → `t20_smallobj_parse.json`。
- **至此 TZ_native4.dwg 中全部 520–546 的 TCH 类对象（含非实体）均有解析器并三流闭合。**

## 2026-12-26 全量验收：49/49 三流闭合（`t20_sweep_verify.py`）
- 对 TZ_native4.dwg 中 520–546 类全部 49 个对象逐个跑类解析器并做闭合判据检查 → total 49, closed 49（`rea-out/t20_sweep_verify.json`）。
- 闭合判据：main 结束 == text_start（无文本流时 == hs-1）；text 结束 == text_start+text_size；handle 余位全 `1` 填充。
- 两处修正：
  1. TDbWall 尾部还有 2 个 `0x40` 空句柄（h390/h398），读掉后才剩 `1111` 填充。
  2. TDbDimension2 的 `IsAngular(this)` 分支：0x3bb 为 angular（d168=π/2, flags=0x90），需多读 d178/d180；`parse_dim2(..., is_angular)` 默认自动试 False/True 取闭合那路。
- 终版报告：`/opt/data/cache/scratch/rea-out/T20_AutoCAD_final_report.md`。

## 2026-12-25 标准类（非 TCH）全部解码——`dwg_std.py`

- 背景：`/opt/data/cache/scratch/vmup` 曾被 scratch TTL 清理，已从 VM（QGA guest-exec → PowerShell Invoke-RestMethod PUT 到 8934 端口）拉回：
  `TZ_native4.dwg`(md5 f99338a9…)、`TZ2018.dwg`(a1dd9892…)、`TZ.dwg`(111168B)、`tch_kernal.arx`、`CAD_acdb24.dll`(88a1b379…)。
  QGA 路径：`/opt/data/cache/scratch/qga2.py`、`pull_vm.py`、`vmup_server.py`（旧 server 还在 8934 跑）。
- `dwg_classes_objects.parse_object_header` 的 EED 改成 ACadSharp 循环：`while (sz=BS) { MP.HandleReference(); skip sz 字节 }`；
  循环结束后再读 2 bits（has_xdict/has_binary）。**修前** eed_size>0 的对象错位 2 位（大量 LAYER 打不开就是它）。
- 新建 `/opt/data/dwg-re/research/tools/dwg_std.py`：port ACadSharp DwgObjectReader 的全部标准类 reader（AC1032 路径）。
  含位流原语：bd/bdd(ReadBitDoubleWithDefault)/raw2/raw3/b3/bt(bit?0:BD)/be(bit?Z:3BD)/cmc(ReadCmColor)/en_color/bit_short…以及 handle()。
- 标准类覆盖 858 个对象全部 `closed=True`（主/文/句柄三流闭合）；连同 TCH 49 个 = **907/907 对象全部闭合**（除 518/519 共 2 个）。
- 新打通的类型（type→Class）：
  1 TEXT, 3 ATTDEF, 4 BLOCK, 5 ENDBLK, 17 ARC, 18 CIRCLE, 19 LINE, 27 POINT, 28 3DFACE, 77 LWPOLYLINE,
  42 DICTIONARY, 48 BLOCK_CONTROL, 49 BLOCK_HEADER, 50 LAYER_CONTROL, 51 LAYER, 52 STYLE_CONTROL, 53 STYLE,
  56 LTYPE_CONTROL, 57 LTYPE, 60 VIEW_CONTROL, 62 UCS_CONTROL, 64 VPORT_CONTROL, 65 VPORT, 66 APPID_CONTROL,
  67 APPID, 68 DIMSTYLE_CONTROL, 69 DIMSTYLE, 73 MLINESTYLE, 79 XRECORD, 80 PLACEHOLDER, 82 LAYOUT,
  500 DICTIONARYWDFLT, 503 DICTIONARYVAR, 504 TABLESTYLE, 505 MATERIAL, 506 VISUALSTYLE, 514 SCALE,
  515 MLEADERSTYLE, 516 WIPEOUTVARIABLES, 521 SORTENTSTABLE。
- 关键坑：
  1. LAYOUT 的 `PaperImageOrigin` 是 2×BD（Read2BitDouble）不是 2×DD。
  2. XRECORD 数据区边界 = `(bitpos+7)//8 + n`（字节位置），不是位 + n；尾部句柄循环上界 `initial+size*8-7`。
  3. DIMSTYLE_CONTROL 在 doc table 后还有一个 **byte 计数 + 该数量句柄**（样本 byte=3，句柄 [0x62a,0x693,0x1b5]）。
  4. TableStyle 需要 `readCellContentFormat`（在 DwgObjectReader.Entities.cs）：propertyOverrideFlags/propertyFlags/valueDataType/valueUnitType 各 BL → valueFormatString TV → rotation BD → scale BD → alignment BL → color 颜色 → textStyle H → textHeight BD。
  5. VisualStyle 的 readVisualStyleProperty 每个字段后跟一个 BS（R2010+）；Material/ MLeaderStyle 按 ACadSharp master 版本字段序列。
- 未解：**518 AcDbSectionViewStyle(0x245, 519B) / 519 AcDbDetailViewStyle(0x247, 332B)**——ACadSharp 无 reader，需 acdb24.dll 反编译；
  已启动 `rea search CAD_acdb24.dll --pattern 'SectionViewStyle|DetailViewStyle'`（后台，分析中）。
- 段语义：`dwg_sections.py` 在建（Preview/AuxHeader 已能读头；SummaryInfo/AppInfo 结构与 ACadSharp 预期不同，待定）。


## 2026-12-25 收尾：907/907 对象三流闭合

- **`dwg_std.py` 已覆盖全部标准/内置类**：860 个（含 521 两个 SORTENTSTABLE 实例）三流闭合。
  连同 `t20_*.py`（t20_sweep_verify: total 49 closed 49，其中 521 的 2 个与标准表重叠计数），
  `TZ_native4.dwg` 907 个句柄对象**全部闭合**（主/文本/句柄三流读到确切端点，仅余全 1 填充位）。
- **518 AcDbSectionViewStyle（0x245）与 519 AcDbDetailViewStyle（0x247）**：
  ACadSharp 没有这两个类；字段顺序取自 LibreDWG `src/dwg2.spec`（不是 `src/dwg.spec`！
  `dwg.spec` 只有前 6600 行到 FIELDLIST；VIEWSTYLE 在后半的 `dwg2.spec` 第 5918/5998 行）。
  - 关键坑：`display_name` / `viewstyle_flags` 之后还有一个 `FIELD_BS class_version`（R2018 也在），
    漏掉它整段错位（表现为 CMC 读成 index 78、BD 读成 4.9e282、blong 抛 `blong3`）。
  - `DXF { ... }` 块里的字段在二进制流中**不读**（LibreDWG 的 DXF 块只在 DXF 输出用）；
    `SECTIONVIEWSTYLE` 的 identifier_position/identifier_offset/arrow_position/end_line_overshoot
    在 DXF 块里出现过，真正二进制里是在文件尾部（unknown_b1/b2 之后）再读一遍。
  - 解出的值合理：desc/displayName="Imperial24"，identifierHeight 0.24，flags 78，
    identifierExcludeCharacters "I, O, Q, S, X, Z"，ltype 0x16，viewLabelPattern 为
    "%<\AcVar ViewType ...>% %<\AcVar ViewSectionStartId>%-%<...>"。
    0x245: `main_end 917055 / text_end 919761 / hp 919890 vs hend 919896 pad '111111'`；
    0x247: `main_end 957101 / text_end 958893 / hp 959030 vs hend 959032 pad '11'`。
- **`dwg_sections.py` 修 3 处**：
  - `RD.text()` 原来按 `raw(n)` 读（少一半字节）→ `raw(n*2)`；SummaryInfo 94 B 现在完整。
  - `parse_appinfo`：AC1032 实测 = u32、text("AppInfoDataList")、u32、16B、text(version)、16B、
    text(comment=ProductInformation XML)。**没有** ACadSharp 在 R2010+ 假定的第二组 16B+text；
    原代码按 ACadSharp 读会在 offset 754 缓冲越界。
  - `parse_auxheader`：AC1032 的 maintenance version 是 **ReadRawLong(4B)**（`ver > AC1027` 分支），
    不是 ushort；改后 version 33 / maint 248 / nsaves 70 / created==SummaryInfo.created，走到 129/129。
- 仍未做语义：`AcDb:Header`（822 B）、`AcDsPrototype_1b`（2560 B），其余 Header/AuxHeader/AppInfo/
  SummaryInfo/Preview/RevHistory/Template/ObjFreeSpace 已有部分解析。
- 证据：`dwg_std.py` 新增 `r_sectionviewstyle`/`r_detailviewstyle` + `TYPES[518/519]`。
  注意编辑后要把 `if __name__ == '__main__'` 保持文件末尾，否则脚本运行时 TYPES 追加代码还没执行。
