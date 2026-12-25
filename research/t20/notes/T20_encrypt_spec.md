# T20 天正 DWG 自定义对象字段加密（tch_kernal.arx 2024, Ghidra 12.2）

## 对象读写链
`TDbBaseWall::dwgInFields` (0x1c0c8f20) 模式（143 个 TDb* 类同构）：

1. 调基类 `TDbCurveEntity::dwgInFields`。
2. 读 1 字节 `ver`（`filer->readInt8` 类），`ver > 2` → 返回 `0x12d` 错误。
3. `ver < 2`：老格式，直接 `AcDbDwgFiler` 字段："Start"/"Bulge"/"Weight"/"End" 等，外加 `AcDbSoftPointerId` 数组。
4. `ver == 2`：所有字段走 `TgDataEncrypt::TDReadItem / TDReadDouble / TDReadInt32 ...`，
   参数为 `(TchGeLib::g_nSaveTArchVer, this[0x120], filer, ...)` —— 第二个参数是对象内偏移 0x120 的字节，作为每个对象/字段流密钥的 seed。

`dwgOutFields` 对应 `TDWrite*`，同参数。

## TgDataEncrypt
- `g_nSaveTArchVer < 0x10`（16）：不加密，直接 filer 读写 double/int。
- `>= 0x10`：数值 → `CString` 文本（double 用 `"%.16f"`，int 用 `"%d"`）→ 加随机前缀 →
  每字符 XOR keybyte → base-26 拆成两字符 → `filer->writeString`（wchar）。
- `TDReadString/TDWriteString` **不加密**（直接 filer 读字符串）。

## 密钥调度（FUN_1c4f0af0: ver=v, k=seed 字节）
ctx: +0 short A, +4 int ver, +8 int B, +12 uint C；A = (short)B，keybyte = 字节(+1) = (B>>8)&0xff。

| 版本 | seed 范围 | B | C |
|---|---|---|---|
| v<17 | 任意 | 0x528 | 0x41 |
| 0x12 | k<5 | 10k+0x72 | 8k+0x76 |
| 0x12 | 5≤k<10 | 11k+0x93 | 8k+0xda |
| 0x12 | 10≤k<15 | 13k+0x13a | 8k+0x13e |
| 0x12 | 15≤k<20 | 15k+0x9d | 8k+0x1a2 |
| 0x12 | k≥20 | 18k+0xd6 | 3k+0x206 |
| 0x13 | k<20 | 10k+0x68 | 5k+0xda |
| 0x13 | 20≤k<40 | 11k+0x89 | (k+0x67)*6 |
| 0x13 | 40≤k<55 | 13k+0x144 | 7k+0x76 |
| 0x13 | 55≤k<90 | 15k+0x9d | 8k+0xda |
| 0x13 | k≥90 | 8k+0xdf | (k+0x6a)*3 |
| 其他 >16 | k<100 | 0x9d2+k | 0xdf |
| 其他 >16 | k≥100 | 0x9d2 | 0xc6 |

## 编解码
编码（FUN_1c4f0e90）：
- 前缀：v∈{0x12,0x13} 插 3 个随机字符（`rand()%8` 插 0、`rand()%10` 插 0、`rand()%10` 插 1）；其他 >0x10 插 2 个（`rand()%10`）。
- 每字符 `b = ord(c) ^ keybyte`，输出 `C + b//26`, `C + b%26`（wchar，C 为 short 截断）。

解码（FUN_1c4f0cc0）：
- 每 2 wchar：`v = (c1 & 0xff - (short)C) * 26 + (c2 & 0xff - (short)C)`（short 截断到 16 位），`chr(v & 0xff ^ keybyte)`。
- 前缀删除：反编译 0x12/0x13 显示只删 1 个字符，其他 >0x10 删 2 个 —— 与编码前缀 3 个不等，需真实样本核对（C 超过 0xff 时 `&0xff` 也会导致失真，可能这些区间实际不可用）。

## 参考实现
`/opt/data/cache/scratch/rea-out/t20enc.py`（encode/decrypt + 自检）。

## 2026-12-25 更正（取代前述前缀结论）
- 编码 FUN_1c4f0e90：ver∈{0x12,0x13} 依次 Insert(1,a)、Insert(0,b)、Insert(0,c)；其他 ver>0x10 只 Insert(1,a)、Insert(0,b)。
- 解码 FUN_1c4f0cc0：ver∈{0x12,0x13} → Delete(0,1), Delete(0,1), Delete(1,1)；其他 >0x10 → Delete(0,1), Delete(1,1)。
  即 0x12/0x13 保留 t[2]+t[4:]，其他保留 t[1]+t[3:]。**不是简单删头 1/2/3 个字符。**
- 修正后所有 `%.16f` / `%d` 数值都是干净整数（100.0、0.0、1200.0、3.5…），此前算出的 91400/308 等均为错值。
