# AutoCAD 2024 `acdb24.dll` DWG 头校验 / 段表读取（Ghidra 12.2 新发现）

基址 0x180000000；.text 0x180001000+0xb27f7c。

## 调用链（已逐层反编译）
```
acdbReadDrawing (0x180175e68)
 └ AcDbDatabase::readDwgFile (0x18014c48c)
    └ FUN_1801701fc (0x1801701fc)  ← 权限标志 this+0xd5a；版本读 vtable+0x48(&major,&maint)；
    │   密码分支 AcDbPasswordedFile::open → FUN_180426f48；之后 FUN_1800adc44(this,fh,param_3)
    └ FUN_1800adc44 (0x1800adc44) 10.9 KB 主读取体
        ├ fh->vtable+0x150 → AcDbDwgFiler*  (头部 filer)
        ├ FUN_1800abe14(this, filer)  ← 读 **FILEHEADER 段**
        │    · 版本 (major at +0xb4c / maint at +0xb48)，calls vtable+0x58
        │    · 保存 fh 的编码码页、原始头副本；0x1f<major 时另一分支
        ├ vtable+0x58(filer,&major,&maint) 再取版本
        ├ fh->vtable+0x40 → 码页；UnicodeConvert::canInterpretEncoding
        ├ fh->vtable+0x198(fh,5) / +0x1a0 → section map 定位
        ├ FUN_180078850(this, fh, dh, &flag) ← **段表 / section 遍历器**
        ├ AcDbHeader::dwgIn / AcDbDocumentProperties::dwgIn
        ├ AcDbHeader::setFontTable $(0x1800e4d10 …)、processRoundTripData
        └ attachInputFile / AcDbImpObject::close / 等
```

## 文件头（FILEHEADER）校验 — 2024 实测
`FUN_1801926f0`（0x1801926f0，9 KB）：从保存的 `fh+0xb8` 的 `*(int*)(base+300)+*(int*)(base+0x4c)` 处 seek，
读 `0x14` 字节（22 字节的 header 指针表？），随后调用 `FUN_180193710`。

`FUN_180193710`（0x180193710，校验器，被 0x180192636 和 0x180195cf4 调用）：
- `memcmp(buf, "AcFssFcAJMB", ...)` —— 16 字节 sentinel 在 offset 0；
- `*(int*)(buf+0x10) == 0x6c`（=108，头部长度）；
- `*(int*)(buf+0x14) == 4`；
- 取 `*(int*)(buf+0x68)` 保存为 crc，**把 buf+0x68 的 4 字节清零**，
  调 `FUN_1801aa3d0(0, buf, 0x6c)` 算 **CRC32** 并比对；
- **CRC32 表在 `DAT_180b7c640`（标准 CRC-32，初值 0，~取反，多项式见常数）**。
- 后续范围校验：`*(uint*)(buf+0x60) < *(int*)(buf+0x40)`、`buf+0x64` 在 `[buf+0x3c, ...]`、
  `buf+0x54` 指针 `< *(longlong*)(buf+0x2c)` 等。

另有 `FUN_1801932a0`（0x1801932a0）是构造一份“默认 FILEHEADER”模板：
0x00=`"AcFssFcAJMB"`，0x10=`0x6c`，0x14=`4`，0x44=`0x20`，0x48=`0xFFFFFF80`，0x4c=`0x40`，其余 0；
——可用来反推 0x6C 字节各字段（0x10 len、0x14 ver、0x3c/0x40/0x44/0x48/0x4c/0x54/0x60/0x64/0x68 crc）。

## 段表
`FUN_180078850`：循环 `fh->vtable+0x210` + `FUN_18008425c` 读取**可变长整数**（逐字节 7 位 + 续位），
多段 `local_888/0x800 缓冲区` 逐个 section 记录；之后再 `vtable+0x198(section取指针)`。
可判定：2024 用**位紧凑 varint 编码的 section map**（与 R2004+ 的 section locator 同形）。

## `0x343FD / 0x269EC3`（R2000 LCG 头加密）
在 acdb24 的 .text 里确有 45 处 `0x343FD` 立即数字节（0x269EC3 未出现），
但不在上述 2024 主读取链的反编译体里；2024 主链用的是 sentinel+CRC32 头，**不是 R2000 LCG 加密**。
旧 R2000 LCG 头只在读 R2000 及更早文件的老路径（`restoreFromSaveasR2000` 条件分支）里用得到。
