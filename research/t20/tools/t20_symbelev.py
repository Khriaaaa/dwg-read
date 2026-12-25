"""TDbSymbElevation (class 539, TCH_SYMB_ELEVATION) dwgInFields @0x1c345f40。

链 TDbCurveEntity → TDbSymbWithText(ver4/enc19：h150, d158, d160, h168, u170) → 本类。
本类 ver=readByte（样本 5；<6 继续，>=6 → 0x12d）。
ver==5 加密分支 enc=readByte(19)：
  uchar flags +0x178；Point2d +0x180(raw)；string +0x198(明文)；double +0x1a0；
  flags&4 → double +0x1b0；flags&8 → double +0x1a8；
  double +0x1b8；uchar +0x1d8；Point2d +0x1c0(raw)；Point2d +0x1e8(raw)；
  string +0x1e0(明文)；uchar +0x200；end。
ver<5 旧路径明文（未实现）。
"""
import sys, json
sys.path.insert(0, '.')
from t20_baseline import *
from t20_symbindex import parse_common_head, rawpoint2d


def parse_symbelev(objs, mp, h):
    hd = parse_object_header(objs, mp[h])
    r = {'handle': hex(h), 'type': hd['type'], 'size': hd['size']}
    br, hr, tx, seed = parse_common_head(hd, objs, mp, h, r)

    swt = br.byte(); r['swt_ver'] = swt
    if swt > 4: raise ValueError('swt ver %d' % swt)
    if swt < 4: raise NotImplementedError('swt old path')
    enc0 = br.byte(); r['swt_enc'] = enc0

    def D(): return decrypt_t20(tx.read_str()[0], enc0, seed)
    r['h150'] = hex(hr.handle(h)); r['d158'] = D(); r['d160'] = D()
    r['h168'] = hex(hr.handle(h)); r['u170'] = D()

    ver = br.byte(); r['ver'] = ver
    if ver >= 6: raise ValueError('symbelev ver %d' % ver)
    if ver < 5: raise NotImplementedError('symbelev old path ver %d' % ver)
    enc = br.byte(); r['enc'] = enc

    def D2(): return decrypt_t20(tx.read_str()[0], enc, seed)
    flags_raw = D2(); r['flags_raw'] = flags_raw
    flags = int(float(flags_raw)) & 0xff if flags_raw != '' else 0
    r['flags'] = flags
    r['p180'] = rawpoint2d(br)
    r['s198'] = tx.read_str()[0]
    r['d1a0'] = D2()
    if flags & 4: r['d1b0'] = D2()
    if flags & 8: r['d1a8'] = D2()
    r['d1b8'] = D2()
    r['u1d8'] = D2()
    r['p1c0'] = rawpoint2d(br)
    r['p1e8'] = rawpoint2d(br)
    r['s1e0'] = tx.read_str()[0]
    r['u200'] = D2()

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
    hs = [int(x, 0) for x in sys.argv[1:]] or [0x4ce, 0x4cf, 0x4d0]
    out = [parse_symbelev(objs, mp, h) for h in hs]
    txt = json.dumps(out if len(out) > 1 else out[0], ensure_ascii=False, indent=1, default=str)
    print(txt)
    open('/opt/data/cache/scratch/rea-out/t20_symbelev_parse.json', 'w').write(txt)
