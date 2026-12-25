"""TDbSymbSection (TCH_SYMB_SECTION, class 528) 解析，样本 0x3a9。

调用链: TDbCurveEntity::dwgInFields → TDbSymbWithText::dwgInFields(@0x1c3482d0)
        → TDbSymbSection::dwgInFields(@0x1c347a10)

关键编码：
- TDbSymbWithText 版本 = filer +0x158 readByte（本样本 4）；4 不走 <4 旧路径，走 else：
  enc = readByte；然后全部走 TgDataEncrypt（key=this[0x120]=seed）。
- TDbSymbSection 版本 = filer +0xa8 readChar（本样本 3 → 3<=ver<4 中间路径）：
  enc2 = readByte；
  uchar +0x178 / double +0x210 / uchar count（text 加密串）；
  count × Point2d（**raw 8 字节 little-endian double×2，无 bit 前缀！**，filer +0x198）；
  string +0x218；2 × Point2d raw；string +0x280；2 × Point2d raw；
  double +0x290；ushort +0x2a0；hardPointer +0x288（handle 流）；
  double +0x298 / +0x2a8；uchar count; count × Point2d raw; ushort +0x2f8;
  double +0x300 / +0x308；uchar +0x310；double +0x318。
"""
import sys, struct, json
sys.path.insert(0, '.')
from t20_baseline import *
from common_entity import BR


def rawdouble(br):
    return struct.unpack('<d', bytes(br.byte() for _ in range(8)))[0]


def rawpoint2d(br):
    return (rawdouble(br), rawdouble(br))


def parse_symbsection(objs, mp, h):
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

    # TDbXDataMap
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

    # ---- TDbSymbWithText::dwgInFields ----
    swt_ver = br.byte(); r['swt_ver'] = swt_ver
    if swt_ver > 4: raise ValueError('symbwithtext ver %d' % swt_ver)
    if swt_ver < 4:
        raise NotImplementedError('swt old path')
    enc = br.byte(); r['swt_enc'] = enc

    def ds():
        return decrypt_t20(tx.read_str()[0], enc, seed) if enc >= 0x10 else \
            str(br.bdouble())
    r['h150'] = hex(hr.handle(h))
    r['d158'] = ds(); r['d160'] = ds()
    r['h168'] = hex(hr.handle(h))
    r['u170'] = ds()

    # ---- TDbSymbSection::dwgInFields ----
    sec_ver = br.byte(); r['sec_ver'] = sec_ver
    if sec_ver >= 4:
        raise NotImplementedError('sec ver>=4 (else branch not implemented)')
    if sec_ver < 3:
        raise NotImplementedError('sec old path')
    enc2 = br.byte(); r['sec_enc'] = enc2

    def d2():
        return decrypt_t20(tx.read_str()[0], enc2, seed)

    r['u178'] = d2(); r['d210'] = d2()
    cnt = int(d2()); r['cnt'] = cnt
    r['pts'] = [rawpoint2d(br) for _ in range(cnt)]
    r['s218'] = tx.read_str()[0]
    r['q220'] = [rawpoint2d(br) for _ in range(2)]
    r['s280'] = tx.read_str()[0]
    r['q250'] = [rawpoint2d(br) for _ in range(2)]
    r['d290'] = d2(); r['u2a0'] = d2()
    r['h288'] = hex(hr.handle(h))
    r['d298'] = d2(); r['d2a8'] = d2()
    lcnt = int(d2()); r['limb_cnt'] = lcnt
    r['limb_pts'] = [rawpoint2d(br) for _ in range(lcnt)]
    r['u2f8'] = d2(); r['d300'] = d2(); r['d308'] = d2()
    r['u310'] = d2(); r['d318'] = d2()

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
    hs = [int(x, 0) for x in sys.argv[1:]] or [0x3a9]
    for h in hs:
        r = parse_symbsection(objs, mp, h)
        out = json.dumps(r, ensure_ascii=False, indent=1, default=str)
        print(out)
        if len(hs) == 1:
            open('/opt/data/cache/scratch/rea-out/t20_symbsection_parse.json', 'w').write(out)
