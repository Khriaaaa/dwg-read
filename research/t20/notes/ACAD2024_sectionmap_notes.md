# AutoCAD 2024 段表记录读取 + 真实 AC1032 样本观察（补记）

## 1. `FUN_18008425c`（段记录读取，被 0x180078850 循环调用）
```
uVar2 = fh->vtable[0x1e8](fh, buf8, 2)       // 读 2 字节 → 记录长度（BE: CONCAT11(b0,b1)）
len = CONCAT11(p0,p1); if (len<2 || len>cap) return 0x43;
fh->vtable[0x1e8](fh, buf+2, len)             // 读 len 字节（buf 为 8 字节静态缓冲）
if (prefs 变量 &1) {                           // acadInternalGetvar(L"prefs")
   ushort crc = fh->vtable[0x230]();  // 取 buffer 指针
   // 每字节: uVar5=b ^ uVar2; uVar2 = TBL1[uVar5] ^ uVar6; uVar6 = TBL2[uVar5]  (16-bit CRC 查表)
   // 比对: 结果 vs 数据末 2 字节 (CONCAT11(buf[len-2], buf[len-1]))，不等 → 0x41
}
if (len==0) { ...清零 param_1 的若干字段 (offset/size = 0, section id = -1)... }
return len;
```
- 即段记录 = **2 字节大端长度 + 载荷**，载荷末 2 字节是 16-bit CRC（两张 256 字节表 `DAT_180bf5bd0` / `DAT_180bf5cd0`，初值 0xC1 / 0xC0 的查表变体）。
- 校验仅在 `prefs` 变量 bit0 打开时执行。

## 2. `FUN_180078850`（section map 反序列化）
- 循环：先 `fh->vtable[0x210]` 取当前段指针 → `FUN_18008425c` 读一条记录 → 若记录长度 <3 结束。
- 记录载荷用 **UCS-2 风格变长整数**（7-bit 续位）流式解码：
  - 首字节 `b & 0x7f`，续位（bit7）为 1 则继续；后续每字节贡献 `(b&0x7f) << shift`；
  - 同时另有一条 **有符号 delta 链**：`v=varint; sign = (b&0x40)? -v : (b&0xbf)` 的 zig-zag 变体，
    `offsetAcc += delta` 得下一段偏移；`local_8a0` 存 size。
  - 每个段描述 = {offset, size, ...}；第一个段记在 `lVar14 / local_890`。
- 每条记录解完后调 `FUN_180078b60(param_1, &obj, &local_898)`（按 id/offset 建/找段对象）；
  返回值 10 → `*param_4=1`（标记）；0 正常。
- 段对象标志位：`flags |= 0x100` 后清 `0x4000`、`0x20000`；size==0 时按句柄类型设置；最后写入 offset。
- 循环外 `param_3` 非空时 `FUN_1800b56a0(param_3, &local_890, &local_898, local_868)` 走末尾收尾。

**结论**：假设 = 段表是「记录流」而非单块：首条记录含 section 数，随后是 varint 压缩的 (offset,size) 增量表，
每个 section 在后面按 offset 定位；记录带 16-bit 校验。

## 3. 真实样本验证（更正上一版结论）
上版写成“AC1032 整文件搜不到 sentinel → 疑为哈希块”是错读：0x80 处的 0x6C 字节是 **LCG XOR 加密后的 file header**，
解密后开头就是 `AcFssFcAJMB\0`。实测（seed=1；`seed=seed*0x343FD+0x269EC3`；`out[i]=file[0x80+i]^(seed>>16 & 0xff)`）：
5 个样本（3 AC1032 / AecObjects / AC1027）全部 12-byte sentinel ✓、+0x10=0x6c、+0x14=4、**+0x68 CRC32 == zlib.crc32(0x6c 清零 0x68 后) 全部 True**
（0x8f2b576f / 0xc0b85511 / 0x250b4ef1…，与 DEEPDIVE.md §1.2 表一致）。
0x80 处“24 字节常量前缀 + 8 字节变值”只是密文外形（LCG 前几拍相同）。
- 2024 `acdb24.dll` 里 LCG 立即数确认：.text 45 处 `imul reg,0x343FD; add reg,0x269EC3; shr 16; 存 1 字节`（如 RVA 0x927e2 / 0x94f32 / 0x980c8 …）。
- `FUN_180193710` 校验器（sentinel/0x6c/4/0x68 CRC）与上面实测完全一致 → **AC1032 也走这套，2024 与 2025 无差异**。
- AC1032/AecObjects/AC1027/CAD 模板等 4 个 AC1032 文件 + 1 个 AC1027 都是明文可解（此前算作“样本 0x80 随机块”的其实是加密头）。
- 另：`AC1032` 字符串的 2 处 xref 只是 `FUN_18018f670`/`FUN_1803ecb2c` 的版本枚举函数（AC1012→1 … AC1032→8），并非头校验。

## 4. 下一步
- 段表字段同 DEEPDIVE §2：已可直接用 2024 的 `FUN_180078850`（2 字节长度记录 + CRC16）与 §2 的 system page/section map 结构对应。
- 可以把 DEEPDIVE 里的解析器参数在 2024 上重跑，确认没有布局变化。
