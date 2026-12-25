"""TDbRadiusDim (TCH_RADIUSDIM, class 531) dwgInFields @0x1c25d640，样本 0x3b8。

链：TDbCurveEntity → TDbRadiusDim。
- ver = filer +0x158 readByte（样本 2）；>2 → 0x12d；ver<2 旧路径
- ver==2: enc = readByte；全部 TgDataEncrypt（key=seed）：
    ushort flags +0x150；hardPointer +0x1b0（handle 流）；double +0x188；
    Point3d +0x158（BD bdouble×3）；Point2d +0x170（raw double×2，filer +0x198 → raw！）
    flags&4 → string +0x190（text）；flags&2 → Point2d +0x198（raw）
"""
import sys, struct, json
sys.path.insert(0, '.')
from t20_baseline import *
from common_entity import BR


def rawdouble(br):
    return struct.unpack('<d', bytes(br.byte() for _ in range(8)))[0]


def rawpoint2d(br):
    return (rawdouble(br), rawdouble(br))


def parse_radiusdim(objs, mp, h):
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

    # ---- TDbRadiusDim::dwgInFields ----
    ver = br.byte(); r['own_ver'] = ver
    if ver > 2: raise ValueError('radiusdim ver %d' % ver)
    if ver < 2: raise NotImplementedError('radiusdim old path')
    enc = br.byte(); r['enc'] = enc

    def D(): return decrypt_t20(tx.read_str()[0], enc, seed)

    r['rflags'] = int(D()) & 0xffff
    r['h1b0'] = hex(hr.handle(h))
    r['d188'] = D()
    r['p158'] = tuple(br.bdouble() for _ in range(3))
    r['p170'] = rawpoint2d(br)
    if r['rflags'] & 4: r['s190'] = tx.read_str()[0]
    if r['rflags'] & 2: r['p198'] = rawpoint2d(br)

    hend = hd['handle_stream_start'] + hd['handle_bits']
    pad = ''
    if hr.p < hend:
        pad = ''.join(str(hr.bits(1)) for _ in range(hend - hr.p))
    r['tail_pad'] = pad
    r['end'] = {'main': br.p, 'text_start': ts, 'tx': tx.r.p,
                'text_end': ts + tsz, 'hr': hr.p, 'handle_end': hend}
    r['closed'] = (br.p == ts and tx.r.p == ts + tsz and set(pad) <= {'1'})
    return r


if __name__ == '__main__':
    objs, mp = open_dwg()
    hs = [int(x, 0) for x in sys.argv[1:]] or [0x3b8]
    for h in hs:
        r = parse_radiusdim(objs, mp, h)
        print(json.dumps(r, ensure_ascii=False, indent=1, default=str))
        if len(hs) == 1:
            open('/opt/data/cache/scratch/rea-out/t20_radiusdim_parse.json', 'w').write(
                json.dumps(r, ensure_ascii=False, indent=1, default=str))
