# AutoCAD Windows 版 DWG 读取实现逆向研究 —— 阶段报告

- 日期：2026-12-18（CST）
- 工作目录：/opt/data/dwg-re/research/
- 指令来源：用户 2026-12-18 消息（S34 任务：下载 → 解包 → 定位 DWG 核心 DLL → 静态分析 → 更新本报告）；验收标准 = 本报告覆盖下载记录、DLL 清单、字符串/导出、DWG 版本识别线索、结论、下一步与卡点。
- 本轮状态：**S34 已完成 2025 版解包与核心 DLL 静态分析；S36 已完成 DWG 读取链深挖（容器/段表/Handles/Classes/对象公共头/头部 128B/版本枚举/反汇编链路 + 样本实测对照），规格见 `DEEPDIVE.md`、原始实测见 `s36_measured.txt`。2024 SFX 仍为专有封装未解。**

## 1. 下载记录

所有文件位于 `/opt/data/dwg-re/research/downloads/`。

| 文件 | 大小 (bytes) | SHA256 | 来源 | 获得日期 |
|---|---:|---|---|---|
| AutoCAD_2024_SC_001.sfx.exe | 2,115,405,152 | a54387d6e4c64fdc3701b2157acafe518e3e95a8751b06d116673340a907cd61 | `https://dds.autodesk.com/NetSWDLD/2024/ACD/C0D3A90A-5925-3283-B826-68A4EAF3698A/SFX/AutoCAD_2024_Simplified_Chinese_Win_64bit_dlm_001_002.sfx.exe`（链接来源：mrwen.net 汇总页） | 2026-12-18 |
| AutoCAD_2024_SC_002.sfx.exe | 393,720,632 | 5328a6620501fb2430b1276f9911970018bf4c201e5f409ae2f1dc72d0b648e0 | 同上 `..._dlm_002_002.sfx.exe` | 2026-12-18 |
| AutoCAD_2025_SC_db_002_002.7z | 2,806,415,716 | 69562c87f41477df988a6c111119f6edd5cccae1b0ba4dab03261b92863fc3b2 | `https://dds.autodesk.com/NetSWDLD/ODIS/prd/2025/ACD/7B66591E-A260-34D2-B2AD-8FDC4EA76CE8/SFX/AutoCAD_2025_Simplified_Chinese_Win_64bit_db_002_002.7z`（链接来源：cgzyu.com/13009.html） | 2026-12-18 |

补充：2024 两分卷的 MD5 与官方 ETag 一致（c88bee1054819468acc18a88e2e61cf1 / fb33ad888a1fb0c59584465731877af9）；2025 包为官方纯 7z（LZMA2:24 BCJ，Solid，414 文件 / 106 目录，解压后 2,971,066,543 字节）。

## 2. 解包情况

### 2.1 AutoCAD 2024 SFX：7z 无法直接解包
- `7z l AutoCAD_2024_SC_001.sfx.exe` 只能识别出 PE（Autodesk Download Manager 4.0.19.0 外壳，FileDescription=Autodesk Download Manager），看不到内部安装文件。
- PE 最后一节结束于文件偏移 0x166000，之后是专有 overlay：开头为 `\x1d` 分隔的元数据块（可见 `AutoCAD_2024_Simplified_Chinese_Win_64bit_dlm_001_002.sfx.exe`、包名、GUID 片段 `fe2160b6-457c-4fe8-8165-79e4`），其后为压缩/随机数据，不含合法 7z/zip/cab 头。
- 结论：Autodesk Download Manager 专有封装。可选后续路径：Wine 下执行 `..._001_002.sfx.exe -suppresslaunch -d <dir>`（官方开关）或逆向 overlay 解压逻辑。

### 2.2 AutoCAD 2025：7z → .adix (ZIP64) → VFS 目录（已完成）
- `7zz x downloads/AutoCAD_2025_SC_db_002_002.7z -oextract2025` 解出 414 个文件。
- `x64/acad/acad.adix`、`x64/acadshared/acadshared.adix`、`x64/dwggraph/dwggraph.adix` 文件头均为 `50 4B 03 04`（Zip64），内部路径为 `VFS/ProgramFilesX64/Autodesk/AutoCAD%202025/...` 与 `VFS/ProgramFilesCommonX64/Autodesk%20Shared/AcDwgFilter/...`。
  - acad.adix：2320 文件，解压后 1,586,854,665 字节
  - acadshared.adix：103,368,015 字节（含 AcDwgFilter/acdb25.dll）
  - dwggraph.adix：43,392,263 字节
- 分别解到 `extract2025/adix_acad/`、`extract2025/adix_shared/`、`extract2025/adix_dwggraph/`。

## 3. 解出的 DWG 读取相关 DLL / 可执行文件清单

路径前缀：
- `ACAD` = `extract2025/adix_acad/VFS/ProgramFilesX64/Autodesk/AutoCAD%202025/`
- `SHARED` = `extract2025/adix_shared/VFS/ProgramFilesCommonX64/Autodesk%20Shared/AcDwgFilter/`

| 文件 | 大小 (bytes) | 文件版本 | 说明 | SHA256 |
|---|---:|---|---|---|
| SHARED/acdb25.dll | 18,973,472 | 25.0.58.0.0 | **AcDb / ObjectDBX 核心库（DWG 读写内核）**；PE32+，ImageBase 0x180000000，TimeDateStamp 2024-01-31 11:40:12 | f63e1536c02725cb139bcd0112dc563b67fc677d67c7e7e52c389db1059d290e |
| ACAD/accore.dll | 14,466,336 | 25.0.58.0.0 | AutoCAD 应用核心（打开/文档/命令层），导入 acdb25.dll、AcGe25.dll、AcPal.dll、AcUt.dll、acbol.dll 等 | 39f925e3360f91b1018526222cc08d0cbcf4e763886e6eaee53c1678db373939 |
| ACAD/acdbmgd.dll | 6,514,464 | 25.0.58.0.0 | .NET 托管封装（AcDbMgd），含 DwgVersion 枚举字符串 AC1001…AC1032 | 46edea175cf58053e8f9715ed3cc34edf141db2b968dc9d4550142b394b5ce3c |
| ACAD/acad.exe | 5,702,944 | R25.0.58.0.0 | AutoCAD 主程序（FileDescription=AutoCAD Application） | e62b7e89fc8fe79dc9976bf7e597424117b996001559ce0aa1fdc5b96137028f |
| ACAD/acmgd.dll | 3,486,496 | 25.0.58.0.0 | 托管应用层封装 | 79da399f05dfb56f0336ed9e37a7f83ce5b92612a5c4b0171b5434eb004465ec |
| ACAD/accoremgd.dll | 978,720 | 25.0.58.0.0 | 托管 Core 封装 | fc6eaa08a3764bdf2cd614ebc3fb5852613b8342e6b919a19a72ce466fcb6a9f |
| ACAD/accoreconsole.exe | 446,752 | 25.0.58.0.0 | 命令行/无界面核心宿主（后续自动化验证用） | d1fd7232893094234f31c65445d0ec9259ffc1df17fb15aad99373e31545cefb |
| ACAD/AcDbPointCloudObj.dbx | 812,320 | — | ObjectDBX 扩展模块（点云对象） | — |
| ACAD/AcDbSmartCenter.dbx | 784,672 | — | ObjectDBX 扩展模块 | — |
| ACAD/AcDwgRecovery.arx | 210,208 | — | DWG 恢复模块 | — |
| ACAD/en-US/acdb25res.dll | 1,052,448 | — | acdb25 资源 DLL | — |

说明：没有独立的 `AcDb*.dll`；AutoCAD 2025 原生 AcDb 内核是 **acdb25.dll**（对应 AcDb 25，AcDwgFilter 目录，acad.adix 内也有一份副本）。`acdbmgd.dll` / `accoremgd.dll` 是 .NET 封装，不是原生解析器。

## 4. 关键字符串与导出清单

### 4.1 版本标识与关键字符串

- `accore.dll`（ASCII 字符串，文件偏移 0xac58a0 起）与 `acdb25.dll`（文件偏移 0xe08a14 起）都内嵌 DWG 版本标签：
  `AC1012`(R13)、`AC1014`(R14)、`AC1015`(R2000)、`AC1018`(R2004)、`AC1021`(R2007)、`AC1024`(R2010)、`AC1027`(R2013)、`AC1032`(R2018)；附带别名/内部版本串 `AC701a`（对应 AC1021）、`AC802`、`AC901`、`AC111`（accore），acdb25 中同样出现 `AC701a`。
- `acdbmgd.dll`（偏移 0x4b79d2 起，.NET 元数据字符串）列出完整枚举：`AC1001`…`AC1032`，以及 `AC1500`、`AC1800a`、`AC1800`、`AC2100a`、`AC1021`、`AC2400a`、`AC1024`、`AC2700a`、`AC1027`、`AC3200a`、`AC1032`、`Newest`、`Max`、`Release0`…`ReleaseN`。
- `acdb25.dll` 的 UTF-16 字符串里含 **AutoCAD 原生 DWG 段名（section 名）**：
  `AcDb:Header`、`AcDb:AuxHeader`、`AcDb:Classes`、`AcDb:Handles`、`AcDb:AcDbObjects`、`AcDb:SummaryInfo`、`AcDb:Preview`、`AcDb:AppInfo`、`AcDb:AppInfoHistory`、`AcDb:ObjFreeSpace`、`AcDb:Template`、`AcDb:FileDepList`、`AcDb:RevHistory`、`AcDb:Security`、`AcDb:ShareInfo`、`AcDb:Signature`、`AcDb:Trace`、`AcDb:VBAProject`、`AcDb:AcDsPrototype_1b`。
- 枚举/元数据字符串（acdb25）：`AcDb::DwgDataType`（kDwgInt8/Int16/Int32/Int64/Real/Dwg3Real/Text/BChunk/Handle/SoftPointerId/HardPointerId/SoftOwnershipId/HardOwnershipId）、`AcDb::kDHL_1021`/`kDHL_1024`/`kDHL_1027`/`kDHL_1032`/`kDHL_CURRENT`、`AcDb::kMRelease*`、`AcDbDwgVersion`、`MaintenanceReleaseVersion`。
- 未出现 ODA/Teigha 的 `OdDb` 字符串；`ObjectDBX` 只以 `acrxObjectDBXRegistryKey` 导出名/字符串出现（内核为 Autodesk 自有 ObjectDBX）。
- RTTI 类名：accore.dll 2183 个、acdb25.dll 4146 个（统计 `.?AV...@@` 类型描述符），包括 `AcDbDatabase`、`AcDbObject`、`AcDbDwgFiler`、`AcDbBlockTableRecord`、`AcDwgFileHandle` 等。

### 4.2 PE 导出表（objdump -p）

- `accore.dll`：导出地址表 7532 项（带名字 6569 项）；`acdb25.dll`：导出地址表 20555 项（带名字 16950 项）。
- **acdb25.dll 关键导出（DWG 读写 API，RVA）**：
  - `?readDwgFile@AcDbDatabase@@QEAA?AW4ErrorStatus@Acad@@PEB_WW4OpenMode@1@_N0@Z`（RVA 0xb364fc，按路径读 DWG）
  - `?readDwgFile@AcDbDatabase@@QEAA?AW4ErrorStatus@Acad@@PEAVAcDwgFileHandle@@_NPEB_W@Z`（RVA 0xd4ec4，按 AcDwgFileHandle 读）
  - `?acdbReadDrawing@@YA?AW4ErrorStatus@Acad@@AEAPEAVAcDbDatabase@@PEAVAcDwgFileHandle@@PEAVAcDbAuditInfo@@_N333PEB_W@Z`（RVA 0x113e00）
  - `?acdbSaveAsDwg@@YA?AW4ErrorStatus@Acad@@PEAVAcDbDatabase@@PEAVAcDwgFileHandle@@PEBUSecurityParams@@_N@Z`（RVA 0x12e214）
  - `?acdbOpenFileForWrite@@YAPEAVAcDwgFileHandle@@PEB_WW4AcDbDwgVersion@AcDb@@PEAVAcDbDatabase@@AEAW4ErrorStatus@Acad@@@Z`（RVA 0x400034）
  - `?open@AcDwgFileHandle@@SA?AW4ErrorStatus@Acad@@PEB_WAEAPEAV1@H@Z`、`?open@DwgFileInt@@...`、`?close@AcDwgFileHandle@@...`
  - `?acdbOpenObject@@...` 4 个重载（按 AcDbObjectId 打开对象）
  - `?acdbValidVersion@@YA_NPEB_W@Z`（RVA 0x19cbb8）
  - `?dwgVersion@AcDbDwgFiler@@UEBA...`、`?dwgVersion@AcDbDxfFiler@@UEBA...`、`?extendedDwgMaintenanceReleaseVersion@AcDbDwgFiler@@UEBA...`
  - `?lastSavedAsVersion@AcDbDatabase@@QEBA...`（RVA 0x18dda8）、`?originalFileVersion@AcDbDatabase@@QEBA...`（RVA 0x192d20）、`?originalFileSavedByVersion@...`
  - `?acdbiGetOutputFilerDrawingVersion@@YA...`、`?dwgFormatString@@YA...`、`?acdbGetLastSavedVersionInfo@@...`、`?acdbAddLastSavedVersionInfo@@...`
  - `?acrxObjectDBXRegistryKey@@YAPEB_WXZ`
  - 对象序列化：`dwgInFields`（71 处字符串）、`dwgOutFields`（67 处）、`?getObjectBirthVersion@AcDbObject@@...`、`?getObjectSaveVersion@AcDbObject@@...`
  - 其他：`?acdbGetFilerCodePageId@@...`、`?attachInputFile@AcDbImpDatabase@@...`、`?inputFiler@AcDbDatabase@@...`、`?hasR13Sentinels@@...`
- **accore.dll 关键导出（应用层入口）**：
  - `?isValidDwgFile@@YA_NVAcString@@@Z`
  - `?openDwgFile@AcDwgOpen@@QEAA?AW4AcDwgInitType@@PEB_W0_N110PEBUDocOpenParams@AcApDocManager@@@Z`
  - `?NewDrawing@AcDwgOpen@@QEAA?AW4AcDwgInitType@@PEB_W@Z`
  - `?OpenDocumentFile@AcApDocImpManager@@QEAAPEAVAcApDocument@@PEB_W_N011W4PartialOpenType@1@1PEAW4AcDwgValidationStatus@@0PEBUDocOpenParams@AcApDocManager@@@Z`
  - `?acedWriteDwg@@YA?AW4ErrorStatus@Acad@@PEB_W_NW4AcDbDwgVersion@AcDb@@@Z`
  - `?acedSaveCurrentDrawing@@...`、`?acedGetDefaultDwgVersion@@...`、`?getDwgVersionFromSaveFormat@AcApDocument@@...`
  - `?acedSendBeginDwgOpen@@...`、`?acedSendEndDwgOpen@@...`、`?GetDwgExtentBox@@...`
- 导入关系：`accore.dll` 导入表含 `acdb25.dll`、`AcGe25.dll`、`AcPal.dll`、`AcUt.dll`、`acbol.dll` 等。

## 5. DWG 文件头 / 版本识别线索

在 `acdb25.dll` 中找到版本判断辅助函数 **VA 0x1801b3360**（RVA 0x1b3360），被 `readDwgAppInfoHistory`（导出 RVA 0x1afda0，调用点 0x1801afdd7）和 `readDwgStrings`（导出 RVA 0x446094，调用点 0x1804479b3）调用。反汇编逻辑：

1. 打开文件并读取最多 **0x80（128）字节** 到栈缓冲 0x50(%rsp)。
2. 用 6 字节比较（r8d=6）依次比对开头 6 字节与字符串常量：
   - AC1012 → 1
   - AC1014 → 2
   - AC1015 → 3
   - AC1018 → 4
   - AC1021（及别名 AC701a）→ 5
   - AC1024 → 6
   - AC1027 → 7
   - AC1032 → 8
3. 调用方 `readDwgAppInfoHistory` 随后 `cmp eax, 4; jge ...`：索引 <4（早于 AC1018/R2004）直接失败，>=4 才继续解析 AppInfoHistory。

对照：`accore.dll` 有逻辑相同的辅助函数 **VA 0x1801de980**（调用点 0x1801dd997），同样先读 0x80 字节头再按 AC1012→1 … AC1032→8 的顺序比较（含 AC701a 别名）。两处即“DWG 魔数 → 版本枚举索引”的判断核心；版本比较表从 AC1012（R13）起，未包含 AC1009（AC1009 仅出现在 acdbmgd 托管枚举字符串中）。

`acdbmgd.dll` 的字符串顺序（AC1001…AC1032、AC1500、AC1800a、AC1800、AC2100a、AC1021…AC3200a、AC1032、Newest、Max、Release0…）对应托管侧 `DwgVersion` 枚举定义，可把版本索引还原为版本名。

## 6. 对「读取 DWG 的关键」的初步结论

1. **职责分层**：`accore.dll` 是应用核心（`AcDwgOpen::openDwgFile` / `isValidDwgFile` / `OpenDocumentFile` / `acedWriteDwg`），通过导入表调用 `acdb25.dll`；`acdb25.dll` 才是 AcDb/ObjectDBX 引擎（20555 个导出、4146 个 RTTI 类），承担 DWG 头识别、段解析、对象序列化。
2. **读取链路（由符号推断）**：`accore!AcDwgOpen::openDwgFile` / `OpenDocumentFile` → `acdb25` 的 `AcDbDatabase::readDwgFile(path, mode, ...)`（RVA 0xb364fc；或 AcDwgFileHandle 版 RVA 0xd4ec4）→ `AcDwgFileHandle::open`/`DwgFileInt::open` 取得句柄 → `acdbReadDrawing`（RVA 0x113e00）创建/填充 `AcDbDatabase` → 经 `AcDbDwgFiler`（`dwgVersion` / `extendedDwgMaintenanceReleaseVersion` 虚函数）做版本化反序列化。
3. **文件头/版本**：先读 128 字节，前 6 字节 ASCII 标签（AC1012…AC1032）与常量表 memcmp，映射为索引 1…8；AC1021 兼容别名 AC701a；旧于 AC1018 的版本在 AppInfoHistory 路径被直接拒绝（其余路径是否允许更老版本待验）。
4. **DWG 结构线索**：`acdb25.dll` 内置全部原生段名（`AcDb:Header`、`AcDb:Classes`、`AcDb:Handles`、`AcDb:AcDbObjects`、`AcDb:ObjFreeSpace`、`AcDb:SummaryInfo`、`AcDb:Preview`、`AcDb:AppInfo`、`AcDb:AppInfoHistory`、`AcDb:AuxHeader`、`AcDb:Template`、`AcDb:FileDepList`、`AcDb:RevHistory`、`AcDb:Security`、`AcDb:ShareInfo`、`AcDb:Signature`、`AcDb:Trace`、`AcDb:VBAProject` 等），读取流程应为“按段名定位 → 解段 → 按 Classes 段定义实例化对象 → 经 dwgInFields 虚函数读字段”。
5. **对象层**：acdb25 导出大量 `dwgInFields`/`dwgOutFields`（各 60–70 处）+ 4146 个 RTTI 类，`AcDbDwgFiler` 是统一读写过滤器基类；`readDwgFile`、`acdbReadDrawing`、`AcDbDatabase`、`AcDbBlockTableRecord` 等符号齐全，指向典型 ObjectDBX 对象图流式反序列化架构。
6. **版本特性**：识别表覆盖 AC1012（R13）至 AC1032（R2018）；未发现 AC1035 等更新版本字符串，AutoCAD 2025 仍以 AC1032 作为当前 DWG 格式（待更多验证）。

## 7. 分析产物

- `accore_objdump_p.txt`（22.9MB）、`acdb25_objdump_p.txt`（34MB）：完整 objdump -p。
- `accore_exports.txt`（7532 行）、`acdb25_exports.txt`（20555 行）：导出名列表。
- `accore_strings.txt`、`acdb25_strings.txt`、`acdbmgd_strings.txt`、`acad_strings.txt`：ASCII 字符串提取。
- `accore_disasm.txt`（88MB）、`acdb25_disasm.txt`（109MB）：完整反汇编（版本比较函数与调用点）。
- 解包产物：`extract2025/`（含 `adix_acad/`、`adix_shared/`、`adix_dwggraph/`）。

## 8. 卡点 / 需要用户提供什么

- 无需用户提供资源/账号。
- 2024 SFX 仍为 Autodesk Download Manager 专有封装（7z 无法识别），暂未解；2025 版已完全可用。
- 本轮解包与静态分析已完成，无阻塞卡点。

## 9. 剩余待做

1. **函数级深挖**：以 `acdb25!acdbReadDrawing`(RVA 0x113e00)、`readDwgFile`(0xb364fc)、`AcDbDatabase::saveAs`、`AcDbDwgFiler` 虚表为入口，反汇编跟踪段表解析、`AcDb:Classes` 建类表、对象字段虚调用链（可用本机 Ghidra 辅助）。
2. **对照测试**：用 `accoreconsole.exe` + 自制或公开 DWG 在 Wine 下验证版本识别与读取 API 行为（需要时安装 wine64）。
3. **版本细节**：确认 AC1009/AC1015 等老版本在哪些路径被接受、别名 AC701a/AC802/AC901/AC111 的用途；查看 `isValidDwgFile`（accore）与 `acdbValidVersion`（acdb25，当前是 thunk）的真实实现。
4. **可选**：Wine 解 2024 SFX 做跨版本对比；分析 `AcDwgRecovery.arx`、`AcDbPointCloudObj.dbx` 等扩展模块。
5. 将关键函数伪代码摘录补充进报告，把推断性描述替换为实测路径。

## 10. S36 深挖结果（详见 DEEPDIVE.md）

- **文件头**：0x00–0x7F 字段表 + 三样本实测；0x80 起 0x6C 字节用 LCG XOR（seed=1, `seed=seed*0x343FD+0x269EC3`, 取 `>>16`）解出 `AcFssFcAJMB`，内含 Section Page Map Id/地址与 Section Map Id。
- **容器**：系统页(0x14B 头)→Page Map/Section Map→数据页(32B 掩码头 `0x4164536b^addr`)→R2004 LZ77（含 errata 距离+1 等）。AC1032 样本 14 段全解压校验通过（AcDbObjects 1,192,851B/41 页、Handles 2,642B、Classes 6,296B）；AecObjects 同样全过（AcDbObjects 690,059B/24 页、Classes 158,282B/6 页 478 类）。
- **Handles**：chunk `[BE u16 size][size-2 body][CRC16 seed 0xC0C1 BE]`，MC 对（handle 无符号/offset 有符号），每 chunk 清零。AC1032 842 条、AecObjects 1573 条全 CRC 通过（AecObjects 末尾 262B 未解释，ACadSharp 亦忽略）。
- **对象**：R2010+ 公共头（MS 大小 / MC handle 位数 / OT 类型 / H handle / EED / xdict 标志 / string stream 反向定位 / handle stream 起点= pos+size*8−hbits / CRC 覆盖 MS+MC+数据）。两样本 842/842、1573/1573 **handle 一致且 CRC 全通过**。
- **对照 ODA /convert**：AC1032 layers 19=LAYER 19、TEXT 29=29、BLOCK_HEADER 27−4 layout=blocks 23，模型/图纸空间类型计数逐项一致；AecObjects layers 7=7、VIEWPORT 3=3（4 个 ACAD_PROXY_ENTITY 实为 AEC 自定义类）。**sample_AC1027.dwg 为截断样本**（header 指针 > 文件长、无系统页魔数，ODA 报 Invalid System Section Page Map），已确认异常、本轮跳过。
- **反汇编**：acdbReadDrawing(0x180113e00) → readDwgFile(0x1800d4ec4 / 0x180b364fc) → 0x1800d3f1c → 0x1800eb7e8（dwgIn@AcDbHeader 0x1800e9304）；头解析 0x1800b914c→0x1800b8c10 + 35 条版本表 0x180cc69b0（AC1012=0x13…AC1032=0x21）；版本函数 0x1801b3360 直接调用仅 readDwgAppInfoHistory 一处(0x1801afdd7)；AcDbDwgFiler 导出 205 项 + RTTI/COL 候选；accore openDwgFile(0x180160490) 与 IAT 槽(acdbReadDrawing 0x1809e89e0 等)、子链 fn_18013996c 调用点已记录（跨函数连接标推断）。
- 安装包：python3-capstone、python3-pefile、poppler-utils（回滚 `apt-get remove -y python3-capstone python3-pefile poppler-utils`）。
