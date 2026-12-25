"""真实天正 T20 对象解析（基于 TZ2018.dwg）— 已通 TEntityBase 头 + TgDataEncrypt。

用法: python3 t20_parse.py [handle ...]
依赖: r2004_reader, dwg_objects, dwg_classes_objects, common_entity, t20enc
"""
import sys, struct
sys.path.insert(0, '.')
sys.path.insert(0, '/opt/data/cache/scratch/rea-out')
from r2004_reader import Dwg
from dwg_objects import ObjectMap
from dwg_classes_objects import parse_object_header
from common_entity import BR, parse_entity_common
from t20enc import params, keybyte


def get_text_stream(objs, hd):
    """ACadSharp SetPositionByFlag(handleSectionOffset-1) → (start_bit, size_bits) or (None,0)."""
    hs = hd['handle_stream_start']; pos = hs - 1
    flag = BR(objs, pos).bits(1)
    if not flag:
        return None, 0
    length = pos - 16
    r = BR(objs, length)
    s = r.byte() | (r.byte() << 8)
    if s & 0x8000:
        length -= 16
        r = BR(objs, length)
        hi = r.byte() | (r.byte() << 8)
        size = (s & 0x7fff) | (hi << 15)
    else:
        size = s
    return length - size, size


class TextStream:
    def __init__(self, objs, start):
        self.r = BR(objs, start)
    def read_str(self):
        p = self.r.p
        n = self.r.bshort()          # ACadSharp ReadVariableText: bit-short length in wchar
        if n <= 0:
            return '', n, p
        bs = bytes(self.r.bits(8) for _ in range(n * 2))
        try:
            s = bs.decode('utf-16le')
        except Exception:
            s = bs.decode('utf-16le', 'replace')
        return s, n, p


def layout2wcs(objver, s):
    """TEntityBase::Layout2Wcs @0x1c465530 的对象版本分支。"""
    if objver < 10:
        return 0
    if objver < 0x13:
        if len(s) > 0x23:
            return int(s[4]) * 100 + int(s[16]) * 10 + int(s[30])
        return 0
    # 0x13+ 分支：先做一次字符串拷贝再用 GetAt(6)/GetAt(0x20)/GetAt(0x1c)（反向组合）
    if len(s) > 0x23:
        return int(s[6]) * 100 + int(s[0x20]) * 10 + int(s[0x1c])
    return 0


def decrypt_t20(s, ver, key):
    """FUN_1c4f0cc0 实际逻辑：XOR 后 version 0x12/0x13 删 1 个前缀字符，其他 >0x10 删 2 个。
    （此前按 drop3 的解是错的；真实解码器反编译见 dec_1c4f0cc0.json。）"""
    B, C = params(ver, key)
    kb = ((B & 0xFFFF) >> 8) & 0xFF
    out = []
    for i in range(0, len(s) - 1, 2):
        c1 = ord(s[i]) & 0xFF
        c2 = ord(s[i + 1]) & 0xFF
        v = ((c1 - C) * 26 + (c2 - C)) & 0xFFFF
        out.append(chr((v & 0xFF) ^ kb))
    t = ''.join(out)
    if ver > 0x10:
        # FUN_1c4f0e90 编码插入 / FUN_1c4f0cc0 用 CString::Delete 反插：
        # 0x12/0x13: Insert(1,a), Insert(0,b), Insert(0,c) → Delete(0), Delete(0), Delete(1)
        #   → 去掉 t[0], t[1], t[3]，保留 t[2]+t[4:]。
        # 其他 >0x10: Insert(1,a), Insert(0,b) → Delete(0), Delete(1)
        #   → 去掉 t[0], t[2]，保留 t[1]+t[3:]。
        if ver in (0x12, 0x13):
            t = t[2] + t[4:]
        else:
            t = t[1] + t[3:]
    return t


def parse_entity_base_head(objs, hd):
    """parse TEntityBase::DwgInFields prefix up to flag byte + counts (按 objVer=12 样本)。"""
    common = parse_entity_common(objs, hd)
    p = common['data_end_bit']          # TEntityBase::DwgInFields starts here
    r = BR(objs, p)
    objver = r.byte()
    res = {'common': common, 'start_bit': p, 'objVer': objver}
    if objver < 9:
        res['plain'] = True
        return res
    savever = r.byte()
    res['g_nSaveTArchVer'] = savever
    ts, tsize = get_text_stream(objs, hd)
    res['text_start'] = ts
    if ts is None:
        return res
    tr = TextStream(objs, ts)
    wcs, n, _ = tr.read_str()
    res['wcs_guid'] = wcs
    seed = layout2wcs(objver, wcs)
    res['seed'] = seed
    res['enc_params'] = params(savever, seed)
    res['keybyte'] = keybyte(savever, seed)

    def enc_val(tag):
        s, n, pos = tr.read_str()
        d = decrypt_t20(s, savever, seed)
        res[tag] = (s, d)
        return d
    enc_val('double_0')
    enc_val('double_1')
    flags_s, n, pos = tr.read_str()
    # TDReadItem(uchar) 把 _wtoi 结果截成 uchar
    flags = int(decrypt_t20(flags_s, savever, seed) or 0) & 0xFF
    res['flags'] = flags
    # 注意：0x33c 等对象 flags 的 bit1 置位时，下一个文本串直接是明文 marker（没有 count 串），
    # 说明该分支的精确读法还依赖别处状态。这里只在能解出纯数字时才当 count。
    def maybe_count(tag, adj):
        s2, n2, pos2 = tr.read_str()
        d2 = decrypt_t20(s2, savever, seed)
        if d2.isdigit():
            raw = int(d2) & 0xFF
            res[tag] = (raw - adj) & 0xFF if objver > 6 else raw
            res[tag + '_raw'] = raw
        else:
            res[tag] = None
            res[tag + '_raw'] = s2
            tr.r.p = pos2  # 回退，留给后续字段
    if flags & 1:
        maybe_count('count1', 5)
    if flags & 2:
        maybe_count('count2', 3)
    res['next_text_pos'] = tr.r.p
    return res


def filer_int32(br):
    """AcDbDwgFiler::readInt32 (同 AcDbMemoryDwgFiler 0x180034ae0):
    2-bit 头：00=随后4字节 raw；10=0；01/11=随后1字节（&0xff）。"""
    c = br.bits(2)
    if c == 2:
        return 0
    if c == 0:
        return struct.unpack('<I', bytes(br.byte() for _ in range(4)))[0]
    return br.byte()


def read_xdatamap(objs, br, tx):
    """TDbXDataMap::dwgInFields(0x1c45e490)：text 里 BEGIN/key/END，类型与数值在 main。"""
    s = tx.read_str()[0]
    while s.upper() != 'TDBXDATAMAP_BLOCK_BEGIN_':
        s = tx.read_str()[0]
        if tx.r.p > len(objs) * 8:
            raise ValueError('TDBXDATAMAP BEGIN not found')
    out = []
    k = tx.read_str()[0]
    while k.upper() != 'TDBXDATAMAP_BLOCK_END_':
        typ = filer_int32(br)
        if typ == 3:
            val = filer_int32(br)
        elif typ == 5:
            val = br.bdouble()
        elif typ == 8:
            val = tx.read_str()[0]
        elif typ in (0x13, 0x15):
            val = ('handle-type-not-consumed', typ)
            break
        elif typ in (0x4005, 0x4006):
            val = tuple(br.bdouble() for _ in range(3))
        elif typ in (0x4007, 0x4008):
            val = tuple(br.bdouble() for _ in range(3))
        elif typ == 0x4009:
            val = tx.read_str()[0]
        else:
            val = ('UNKNOWN_TYPE', hex(typ))
            break
        out.append((k, typ, val))
        k = tx.read_str()[0]
    return out


def parse_tdbtext_full(objs, hd, class_name='TDbText'):
    """完整解析一个 flags&3==0 的原生 TDbText（TDbCurveEntity->TEntityBase）。
    返回 TEntityBase 几何、TDbXDataMap、后续 TDbText 字段。
    未消费 handle-stream 引用（仅读取 text/main）。"""
    common = parse_entity_common(objs, hd)
    br = BR(objs, common['data_end_bit'])
    hr = BR(objs, common['handle_pos'])
    objver = br.byte(); savever = br.byte()
    ts, tsize = get_text_stream(objs, hd)
    tx = TextStream(objs, ts)
    res = {'common': common, 'objVer': objver, 'saveVer': savever, 'text_start': ts}
    wcs = tx.read_str()[0]; res['wcs'] = wcs
    seed = layout2wcs(objver, wcs); res['wcs_seed'] = seed
    res['double_0'] = float(decrypt_t20(tx.read_str()[0], savever, seed))
    res['double_1'] = float(decrypt_t20(tx.read_str()[0], savever, seed))
    flags_txt = decrypt_t20(tx.read_str()[0], savever, seed)
    res['flags'] = int(flags_txt) & 0xff
    if res['flags'] & 3:
        res['pointer_lists_unresolved'] = True
        return res
    res['TEntityFields_count'] = filer_int32(br)
    if res['TEntityFields_count'] != 0:
        res['field_count_nonzero'] = True
    res['xdatamap'] = read_xdatamap(objs, br, tx)
    res['tail_wcs'] = tx.read_str()[0]
    key_txt = decrypt_t20(tx.read_str()[0], savever, seed)
    res['object_key_raw'] = key_txt
    res['object_key'] = int(key_txt) & 0xff
    ownver = br.byte(); ownsub = br.byte()
    res['ownVer'] = ownver; res['ownSubVer'] = ownsub
    if ownver >= 3:
        res['text_string'] = tx.read_str()[0]
        res['point3d'] = tuple(br.bdouble() for _ in range(3))
        res['double_170'] = float(decrypt_t20(tx.read_str()[0], ownsub, seed))
        res['double_178'] = float(decrypt_t20(tx.read_str()[0], ownsub, seed))
        res['uint_188'] = int(decrypt_t20(tx.read_str()[0], ownsub, seed)
                              or 0)
        res['uchar_18c'] = int(decrypt_t20(tx.read_str()[0], ownsub, seed)
                               or 0) & 0xff
        # TDbText::dwgInFields: 1 hard pointer (text style) + version>=4 two soft pointers
        res['handle_180'] = hr.handle()
        if ownver >= 4:
            res['soft_pointer_1'] = hr.handle()
            res['soft_pointer_2'] = hr.handle()
        res['handle_pos_after'] = hr.p
    res['main_end_bit'] = br.p
    res['text_end_bit'] = tx.r.p
    return res


if __name__ == '__main__':
    dwg = '/opt/data/cache/scratch/vmup/TZ2018.dwg'
    w = Dwg(dwg)
    objs = w.read_section('AcDb:AcDbObjects')
    om = ObjectMap(w.read_section('AcDb:Handles'))
    mp = dict(om.entries)
    handles = [int(x, 16) for x in sys.argv[1:]] or [0x2bc, 0x33c, 0x397]
    for h in handles:
        off = mp[h]; hd = parse_object_header(objs, off)
        print(f'--- handle {h:#x} class {hd["type"]} size {hd["size"]}')
        r = parse_entity_base_head(objs, hd)
        for k, v in r.items():
            if k == 'common': continue
            print(' ', k, '=', v)
