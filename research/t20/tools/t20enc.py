"""T20 / 天正 TgDataEncrypt 字段加密算法（tch_kernal.arx, 2024 build）
由 Ghidra 反编译还原：FUN_1c4f0af0 (params) / FUN_1c4f0cc0 (decode) /
FUN_1c4f0e90 (encode)，TgDataEncrypt::TDReadDouble/TDWriteDouble 等调用。

结构（16 字节 ctx，undefined2 索引）:
  +0   short A   = (short)B          -> byte +1 是 XOR key byte
  +4   int   version
  +8   int   B
  +12  uint  C   (用作 base，转 short 参与计算)

version < 0x11  -> 不加密，直接 filer->readDouble/readInt32...
version >= 0x11 -> 字符串加密通道：
  写: snprintf("%.16f" / "%d") -> [插入随机前缀] -> 每字符 XOR keybyte ->
      每字节拆两位: hi = b // 26, lo = b % 26 -> 两个 wchar = C + hi, C + lo
  读: 每两字符还原 b = (c1 - C) * 26 + (c2 - C)，再 XOR keybyte -> 去前缀 ->
      _wtof / _wtoi
前缀: ver in {0x12,0x13} 插入 3 个随机字符 (rand()%8, rand()%10, rand()%10)；
      其他 ver>0x10 插 2 个 (rand()%10, rand()%10)。
读侧删除: 反编译显示 0x12/0x13 删 1 个字符，其他 >0x10 删 2 个；
          编码侧 0x12/0x13 插 3 个、其他插 2 个 —— 0x12/0x13 仍需真机样本核对。
"""


def params(ver, k):
    """返回 (B, C)。k = 对象 key 字节（TB 里 this[0x120]）。"""
    if ver < 0x11:
        return 0x528, 0x41
    if ver == 0x12:
        if k < 5:
            return k * 10 + 0x72, k * 8 + 0x76
        if k < 10:
            return k * 11 + 0x93, k * 8 + 0xDA
        if k < 15:
            return k * 13 + 0x13A, k * 8 + 0x13E
        if k < 20:
            return k * 15 + 0x9D, k * 8 + 0x1A2
        return k * 18 + 0xD6, k * 3 + 0x206
    if ver == 0x13:
        if k < 20:
            return k * 10 + 0x68, k * 5 + 0xDA
        if k < 40:
            return k * 11 + 0x89, (k + 0x67) * 6
        if k < 55:
            return k * 13 + 0x144, k * 7 + 0x76
        if k < 90:
            return k * 15 + 0x9D, k * 8 + 0xDA
        return k * 8 + 0xDF, (k + 0x6A) * 3
    # 其他 ver > 0x10
    if k < 100:
        return k + 0x9D2, 0xDF
    return 0x9D2, 0xC6


def keybyte(ver, k):
    B, _ = params(ver, k)
    return ((B & 0xFFFF) >> 8) & 0xFF


def decrypt(s, ver, k):
    """s: 加密的 wchar 字符串（字母/符号序列）。返回明文字符串。"""
    B, C = params(ver, k)
    kb = ((B & 0xFFFF) >> 8) & 0xFF
    out = []
    for i in range(0, len(s) - 1, 2):
        c1 = ord(s[i]) & 0xFF
        c2 = ord(s[i + 1]) & 0xFF
        v = ((c1 - C) * 26 + (c2 - C)) & 0xFFFF
        out.append(chr((v & 0xFF) ^ kb))
    t = ''.join(out)
    if ver > 0x10:
        # FUN_1c4f0cc0 真实调用序列（Ghidra 反编译漏了前两次 Delete）：
        #   0x12/0x13: Delete(0), Delete(0), Delete(1)  → 去掉 t[0],t[1],t[3]
        #   其他 >0x10: Delete(0), Delete(1)            → 去掉 t[0],t[2]
        if ver in (0x12, 0x13):
            t = t[2] + t[4:]
        else:
            t = t[1] + t[3:]
    return t


def encrypt(plain, ver, k, prefix=None):
    """prefix: 显式提供随机前缀字符串，便于复现；默认 '0'。"""
    if ver < 0x11:
        return plain
    B, C = params(ver, k)
    kb = ((B & 0xFFFF) >> 8) & 0xFF
    if prefix is None:
        prefix = '0' * (3 if ver in (0x12, 0x13) else 2)
    t = prefix + plain
    # 编码侧 FUN_1c4f0e90：Insert(1,a), Insert(0,b), (0x12/0x13 再 Insert(0,c))
    # 这里用等价排布：0x12/0x13 → prefix[2],prefix[1],plain[0],prefix[0],plain[1:]
    if ver in (0x12, 0x13) and len(plain) >= 1:
        t = prefix[2] + prefix[1] + plain[0] + prefix[0] + plain[1:]
    elif ver in (0x12, 0x13):
        t = prefix
    elif len(plain) >= 1:
        t = prefix[1] + plain[0] + prefix[0] + plain[1:]
    out = []
    for ch in t:
        b = ord(ch) & 0xFF
        b ^= kb
        out.append(chr(C + b // 26))
        out.append(chr(C + b % 26))
    return ''.join(out)


if __name__ == '__main__':
    # 自检：各版本/各 key 区间往返
    for ver in [0x11, 0x12, 0x13, 0x14]:
        for k in [0, 3, 7, 17, 25, 45, 60, 80, 95, 99, 120]:
            for val in ['12.345', '-12345', '0', '987654']:
                e = encrypt(val, ver, k)
                d = decrypt(e, ver, k)
                exp = val

                assert d == exp, (hex(ver), k, val, e, d)
    print('roundtrip OK (decode 侧按编码前缀 3/2 对齐)')
