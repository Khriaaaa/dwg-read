# AutoCAD 2024 vs 2025 · DWG 读取链对照（acdb24.dll Ghidra 12.2 / REA）

2024 二进制：`/opt/data/cache/scratch/vmup/CAD_acdb24.dll` 18,003,744 B，md5 88a1b379cf2ce60953390a8b37513850，sha256 a3bfc86f…；映像基址 0x180000000。
2025 参照：`/opt/data/dwg-re/research/DEEPDIVE.md`（acdb25.dll，同基址）。

## 1. 顶层入口 `acdbReadDrawing`
| | 2024 | 2025（DEEPDIVE §4.2） |
|---|---|---|
| 地址 | **0x180175e68**（RVA 0x175e68） | RVA 0x113e00 |
| 返回/参数 | `ErrorStatus(AcDbDatabase*&, AcDwgFileHandle*, AcDbAuditInfo*, bool×4, wchar_t*)` | 同 |
| 调用者 | 0x18009934c（跨段巨型函数 8.3KB 体） | — |

步骤完全同构（2024 反编译逐条对上）：
1. 句柄非空检查（null → 0x4c）；`vtable+0xa0`、`+0x98` 两个 bool 检查，真则调 `+0xe8`。
2. `vtable+0x48(&ver)` 取两 dword（version enum + maint）：**返回非 0 错误 → 直接透传**；
   若 `ver==0xfe`（AC1032 之前的 sentinel 情况）则要求 audit 非空且 `hasR13Sentinels(fh)` 为真，否则 0x42。
3. `acHeapAlloc(0x10)` + `AcDbDatabase::AcDbDatabase(new,false,param_6)`（2024 0x1801801f0）。
4. 审计/非审计分支：
   - audit==NULL：`AcDbDatabase::readDwgFile(this, fh, false, local_60)`（2024 **0x18014c48c**；2025 0x1800d4ec4）。
   - audit!=NULL：`AcDbImpDatabase::updateSaveData` + `FUN_1803ca798`（2025 同形）。
   失败（!=0，0x78 特殊处理计数）→ 统一收尾。
5. 收尾序列（2024 地址）：`updateSaveData`(0x18009a638) → `curOpenSaveFilename(false)` →
   `FUN_1800e32c8` → 取 plot-style-name 字典（`AcDbLayout::annoAllVisible`/`AcDbHeader::setPlotStyleNameDictionary` 0x1800c5944）→
   `setupPlotStyleForR14AndOlder`(0x1806e452c，旧版本才跑，条件 `2 < ver-0x13`)、
   `AcDbLayoutManagerImp::convertLayouts`(0x1800439d0, !param_7 或 ver<0x16)、
   `AcDbOcImpDefaultStorageUtil::restoreFromSaveasR2000`(0x1807bdbd8, ver<0x18)、
   `FUN_180085cc0` / `FUN_180094870(this,ver,maint)` / `FUN_180084640` /
   `acdbRecomposeAcDsData`(0x18014ed18) → 成功置 `this+0xd51=1` 并写回 `*param_1`。
6. 错误路径：`detachInputFile`(0x1800c0e30)、`xd_close`、析构 `(*this)[1]`、恢复 `DAT_181070df8` 全局递归标志。

结论：**版本判定、句柄接口（+0xa0/+0x98/+0x48/+0xe8）、读取主体、收尾顺序 2024 与 2025 完全一致**，
仅函数 RVA 与内部辅助 RVA 不同（整表重排）。DEEPDIVE 里的读取链规格可直接套用到 2024。

## 2. 2024 可用地址表
| 符号 | 2024 地址 | 2025 对应（DEEPDIVE） |
|---|---|---|
| `acdbReadDrawing` | 0x180175e68 | RVA 0x113e00 |
| `AcDbDatabase::readDwgFile` | 0x18014c48c | 0x1800d4ec4 |
| `hasR13Sentinels` | 0x1803c8e84 | — |
| `acdbRecomposeAcDsData` | 0x18014ed18 | 0x1800491b8 附近 |
| `AcDbOcImpDefaultStorageUtil::restoreFromSaveasR2000` | 0x1807bdbd8 | — |
| `setupPlotStyleForR14AndOlder` | 0x1806e452c | — |
| `AcDbLayoutManagerImp::convertLayouts` | 0x1800439d0 | 0x18011253c |
| `AcDbImpDatabase::updateSaveData` | 0x18009a638 | — |
| `AcDbDatabase::AcDbDatabase` | 0x1801801f0 | 0x180122f70 |
| 状态全局（递归守卫） | DAT_181070df8 | — |

导出表 `?acdbReadDrawing` 序号 3265 / `?readDwgFile` 两重载 3403、3404。

## 3. 下一步
- 对 2024 `AcDbDatabase::readDwgFile`(0x18014c48c) 继续反编译，取 DWG 头/段表/section 入口（对应 DEEPDIVE §1–§3 的实测格式，应同样适用）。
- 试样：拿 T20 写的 DWG 或标准 AC1032 样本验证 2024 路径与解析器；`acdb24` 的 `0x6C` XOR 头/`AcFssFcAJMB` 字符串在本函数内未出现（在更深层），需在 readDwgFile 后续找。
