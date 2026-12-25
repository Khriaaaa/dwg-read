"""TDbSymbIndexPointer (TCH_INDEXPOINTER, class 527) dwgInFields @0x1c346410。

链：TDbCurveEntity → TDbSymbWithText::dwgInFields(@0x1c3482d0) → TDbSymbIndexPointer。
- TDbSymbWithText: ver=readByte（样本 4）；enc=readByte；hardptr/double/double/hardptr/ushort
- 自身: ver=readByte（样本 5，>5→0x12d；4<ver 走加密分支）
  enc3=readByte；然后全部 TgDataEncrypt(key=this[0x120]=seed)：
    uchar +0x178；Point2d +0x180、+0x198（raw double×2）；
    double ×3 +0x1b0/+0x1b8/+0x1c0；4 个 string(+0x1d8,+0x1e0,+0x1c8,+0x1d0)；
    uchar count → count 个 string 入表 +0x228；
    uchar count → count 个 string 入表 +0x1e8；
    double +0x268, double +0x278；uchar → uint +0x270；
    TchExport2::ReadPoly2D(+0x280)：byte +0x158(bit)、ushort +0x148 count、
      循环 count×{Point2d(raw)+double(BD)}；
    double +0x310；string +0x318；hardptr +0x320（handle 流）；end。
"""
import sys, struct, json
sys.path.insert(0, '.')
from t20_baseline import *
from common_entity import BR


def rawdouble(br):
    return struct.unpack('<d', bytes(br.byte() for _ in range(8)))[0]


def rawpoint2d(br):
    return (rawdouble(br), rawdouble(br))


def parse_common_head(hd, objs, mp, h, r):
    """TEntityBase + TEntityFields + XDataMap + objkey，返回 (br, hr, tx, seed, enc_swt)."""
    c = parse_entity_common(objs, hd)
    br = BR(objs, c['data_end_bit'])
    hr = BR(objs, c['handle_pos'])
    ts, tsz = get_text_stream(objs, hd)
    tx = TextStream(objs, ts)
    r['text_start'] = ts; r['text_size'] = tsz
    ov = br.byte(); sv = br.byte(); r['objVer'] = ov; r['saveVer'] = sv
    wcs = tx.read_str()[0]; seed = layout2wcs(ov, wcs)
    r['wcs'] = wcs; r['seed'] = seed

    def dec(): return decrypt_t20(tx.read_str()[0], sv, seed)
    r['d0'] = float(dec()); r['d1'] = float(dec())
    flags = int(dec() or 0) & 0xff; r['flags'] = flags
    if flags & 1: r['c1_raw'] = dec()
    if flags & 2: r['c2_raw'] = dec()
    fc = filer_int32(br); r['fields_count'] = fc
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

    skip = []; s = tx.read_str()[0]
    while s != 'TDBXDATAMAP_BLOCK_BEGIN_':
        skip.append(s); s = tx.read_str()[0]
    r['map_pre_strings'] = skip
    xmap = []; k = tx.read_str()[0]
    while k != 'TDBXDATAMAP_BLOCK_END_':
        cc = br.bits(2)
        if cc == 0: t = int.from_bytes(bytes(br.byte() for _ in range(4)), 'little')
        elif cc == 1: t = br.byte()
        elif cc == 2: t = 0
        else: raise ValueError('xmap type code 3')
        if t == 3: v = filer_int32(br)
        elif t == 5: v = br.bdouble()
        elif t in (8, 0x4009): v = tx.read_str()[0]
        elif t in (0x4005, 0x4006, 0x4007, 0x4008): v = tuple(br.bdouble() for _ in range(3))
        elif t == 0x13: v = hex(hr.handle(h))
        elif t == 0x15: v = hex(hr.handle(h))
        else: raise ValueError('xmap %#x' % t)
        xmap.append((k, t, v)); k = tx.read_str()[0]
    r['xmap'] = xmap
    r['tail_wcs'] = tx.read_str()[0]
    r['objkey_raw'] = dec()
    r['objkey'] = int(r['objkey_raw'] or 0) & 0xff
    return br, hr, tx, seed


def parse_symbindex(objs, mp, h):
    hd = parse_object_header(objs, mp[h])
    r = {'handle': hex(h), 'type': hd['type'], 'size': hd['size']}
    br, hr, tx, seed = parse_common_head(hd, objs, mp, h, r)

    # TDbSymbWithText
    swt_ver = br.byte(); r['swt_ver'] = swt_ver
    if swt_ver > 4: raise ValueError('swt ver')
    if swt_ver < 4: raise NotImplementedError('swt old path')
    enc = br.byte(); r['swt_enc'] = enc

    def D(): return decrypt_t20(tx.read_str()[0], enc, seed)
    r['h150'] = hex(hr.handle(h))
    r['d158'] = D(); r['d160'] = D()
    r['h168'] = hex(hr.handle(h))
    r['u170'] = D()

    # TDbSymbIndexPointer
    ver = br.byte(); r['ver'] = ver
    if ver > 5: raise ValueError('symbindex ver %d' % ver)
    if ver < 5: raise NotImplementedError('symbindex old path')
    enc3 = br.byte(); r['enc3'] = enc3

    def D3(): return decrypt_t20(tx.read_str()[0], enc3, seed)

    r['u178'] = D3()
    r['p180'] = rawpoint2d(br)
    r['p198'] = rawpoint2d(br)
    r['d1b0'] = D3(); r['d1b8'] = D3(); r['d1c0'] = D3()
    r['s1d8'] = tx.read_str()[0]; r['s1e0'] = tx.read_str()[0]
    r['s1c8'] = tx.read_str()[0]; r['s1d0'] = tx.read_str()[0]
    n1 = int(D3()); r['list1'] = [tx.read_str()[0] for _ in range(n1)]
    n2 = int(D3()); r['list2'] = [tx.read_str()[0] for _ in range(n2)]
    r['d268'] = D3(); r['d278'] = D3()
    r['u270'] = int(D3())

    # TchExport2::ReadPoly2D
    r['poly_grip'] = br.byte()
    pc = bit_short(br); r['poly_count'] = pc
    r['poly'] = []
    for _ in range(pc):
        pt = rawpoint2d(br)
        d = br.bdouble()
        r['poly'].append((pt, d))

    r['d310'] = D3()
    r['s318'] = tx.read_str()[0]
    r['h320'] = hex(hr.handle(h))

    hend = hd['handle_stream_start'] + hd['handle_bits']
    pad = ''
    if hr.p < hend:
        pad = ''.join(str(hr.bits(1)) for _ in range(hend - hr.p))
    r['tail_pad'] = pad
    r['end'] = {'main': br.p, 'text_start': r['text_start'], 'tx': tx.r.p,
                'text_end': r['text_start'] + r['text_size'],
                'hr': hr.p, 'handle_end': hend}
    r['closed'] = (br.p == r['text_start'] and
                   tx.r.p == r['text_start'] + r['text_size'] and
                   set(pad) <= {'1'})
    return r


if __name__ == '__main__':
    objs, mp = open_dwg()
    hs = [int(x, 0) for x in sys.argv[1:]] or [0x3a6, 0x3a8]
    out = [parse_symbindex(objs, mp, h) for h in hs]
    print(json.dumps(out if len(out) > 1 else out[0], ensure_ascii=False,
                     indent=1, default=str))
    if len(hs) > 1:
        open('/opt/data/cache/scratch/rea-out/t20_symbindex_parse.json', 'w').write(
            json.dumps(out, ensure_ascii=False, indent=1, default=str))
