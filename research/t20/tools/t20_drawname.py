"""TDbDrawingName (TCH_DRAWINGNAME, class 529) dwgInFields @0x1c274be0 解析。

父链: TDbCurveEntity::dwgInFields (AcDbEntity + TEntityBase) → 自身字段。
自身:
  ver = readInt16 (bit-short, +0x118); g_nVersion < ver → 0x12d
  ver > 3:
    encver = readByte (+0x158)         # TgDataEncrypt 版本参数
    TDReadItem(Point3d) → +0x150       # encver>=0x11 走 filer readPoint3d (main bdouble×3)
    FUN_1c00ce80 ×2 (NameText, ScaleText)  # 走 text 流字符串
    TDReadDouble ×5 → +0x178..+0x198   # encver>=0x10 走 text 加密串
    TDReadHardPointerId ×2 → +0x1a0,+0x1a8  # handle 流
    TDReadBool → +0x1b0 ; TDReadItem(ushort) ×2 → +0x1b2,+0x1b4   # text
    TDReadItem(Point3d) → +0x1c0       # main bdouble×3
  ver <= 3: 旧路径(读 Point3d/2d 直读 + filer readDouble)。
"""
import sys, json
sys.path.insert(0, '.')
from t20_baseline import *


def parse_drawname(objs, mp, h):
    from t20_parse import parse_object_header, get_text_stream, decrypt_t20
    from common_entity import BR, parse_entity_common
    hd = parse_object_header(objs, mp[h])
    c = parse_entity_common(objs, hd)
    br = BR(objs, c['data_end_bit'])
    hr = BR(objs, c['handle_pos'])
    ts, tsz = get_text_stream(objs, hd)
    tx = TextStream(objs, ts)

    r = {'handle': hex(h), 'type': hd['type'], 'size': hd['size']}
    ov = br.byte(); sv = br.byte(); r['objVer'] = ov; r['saveVer'] = sv
    wcs = tx.read_str()[0]; seed = layout2wcs(ov, wcs)
    r['wcs'] = wcs; r['seed'] = seed

    def dec(): return decrypt_t20(tx.read_str()[0], sv, seed)
    r['d0'] = float(dec()); r['d1'] = float(dec())
    flags = int(dec() or 0) & 0xff; r['flags'] = flags
    if flags & 1: r['c1_raw'] = dec()
    if flags & 2: r['c2_raw'] = dec()
    fc = filer_int32(br); r['fields_count'] = fc
    # TEntityFields (same layout as t20_baseline.parse_base)
    fields = []
    for _ in range(fc):
        nm = tx.read_str()[0]; t = bit_short(br)
        if t == 0x65: v = tx.read_str()[0]
        elif t == 0: v = raw_bool(br)
        elif t in (1, 2, 3): v = br.byte()
        elif t in (4, 5): v = bit_short(br)
        elif t == 6: v = filer_int32(br)
        elif t == 7: v = bit_long(br)
        elif t == 100: v = ('nested', filer_int32(br))
        elif t == 200: v = br.bdouble()
        elif t == 0xc9: v = ('pt2', raw_double(br), raw_double(br))
        elif t == 0xca: v = ('pt3',) + tuple(br.bdouble() for _ in range(3))
        elif t == 0xcb: v = ('vec2', raw_double(br), raw_double(br))
        elif t == 0xcc: v = ('vec3',) + tuple(br.bdouble() for _ in range(3))
        elif t == 0xcd: v = ('scale3',) + tuple(br.bdouble() for _ in range(3))
        elif t in (0xce, 0xcf, 0xd0, 0xd1, 0xd2): v = hex(hr.handle(h))
        else: raise ValueError('field type %#x' % t)
        fields.append((nm, t, v))
    r['fields'] = fields

    skip = []
    s = tx.read_str()[0]
    while s != 'TDBXDATAMAP_BLOCK_BEGIN_':
        skip.append(s); s = tx.read_str()[0]
    r['map_pre_strings'] = skip
    xmap = []
    k = tx.read_str()[0]
    while k != 'TDBXDATAMAP_BLOCK_END_':
        cc = br.bits(2)
        if cc == 0: t = int.from_bytes(bytes(br.byte() for _ in range(4)), 'little')
        elif cc == 1: t = br.byte()
        elif cc == 2: t = 0
        else: raise ValueError('xmap type code 3')
        if t == 3: v = filer_int32(br); typ = 'int'
        elif t == 5: v = br.bdouble(); typ = 'double'
        elif t in (8, 0x4009): v = tx.read_str()[0]; typ = 'str'
        elif t in (0x4005, 0x4006, 0x4007, 0x4008): v = tuple(br.bdouble() for _ in range(3))
        elif t == 0x13: v = hex(hr.handle(h)); typ = 'softptr'
        elif t == 0x15: v = hex(hr.handle(h)); typ = 'hardptr'
        else: raise ValueError('xmap %#x' % t)
        xmap.append((k, t, v)); k = tx.read_str()[0]
    r['xmap'] = xmap
    r['tail_wcs'] = tx.read_str()[0]
    r['objkey_raw'] = dec()
    r['objkey'] = int(r['objkey_raw'] or 0) & 0xff
    k2 = seed if seed else 96

    # ---- TDbDrawingName::dwgInFields ----
    ownver = bit_short(br); r['own_ver'] = ownver
    if ownver <= 3:
        # 旧路径（样本 ver>3，不实现）
        r['legacy'] = True
        return r
    encver = br.byte(); r['enc_ver'] = encver

    def dnum():
        return decrypt_t20(tx.read_str()[0], encver, k2)

    def ddouble():
        return float(dnum())

    r['bit_p150'] = br.p
    r['p150'] = tuple(br.bdouble() for _ in range(3))         # TDReadItem(Point3d)
    r['name_text'] = tx.read_str()[0]
    r['scale_text'] = tx.read_str()[0]
    r['d178'] = ddouble(); r['d180'] = ddouble(); r['d188'] = ddouble()
    r['d190'] = ddouble(); r['d198'] = ddouble()
    r['h1a0'] = hex(hr.handle(h)); r['h1a8'] = hex(hr.handle(h))
    r['b1b0'] = dnum()
    r['u1b2'] = dnum(); r['u1b4'] = dnum()
    r['bit_p1c0'] = br.p
    r['p1c0'] = tuple(br.bdouble() for _ in range(3))

    r['end'] = {
        'main': br.p, 'text_start': ts, 'tx': tx.r.p,
        'text_end': ts + tsz,
        'hr': hr.p, 'handle_end': hd['handle_stream_start'] + hd['handle_bits'],
        'data_end': hd['data_end'] * 8,
    }
    hend = hd['handle_stream_start'] + hd['handle_bits']
    pad = ''
    if hr.p < hend:
        pad = ''.join(str(hr.bits(1)) for _ in range(hend - hr.p))
    r['tail_pad'] = pad
    r['closed'] = (br.p == ts and tx.r.p == ts + tsz and set(pad) <= {'1'})
    return r


if __name__ == '__main__':
    objs, mp = open_dwg()
    hs = [int(x, 0) for x in sys.argv[1:]] or [0x3ab]
    for h in hs:
        print(json.dumps(parse_drawname(objs, mp, h), ensure_ascii=False,
                         indent=1, default=str))
