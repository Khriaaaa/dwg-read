"""TDbSymbMultiLeader (class 533, TCH_SYMB_MULTILEADER) dwgInFields @0x1c346eb0。

链：TDbCurveEntity → TDbSymbWithText(ver4) → 本类 ver=readByte（样本 7，>7→0x12d）。
ver>=7 加密分支 enc2=readByte(19)：
  uchar +0x178；Point2d +0x180 (raw)；double +0x198；
  uchar +0x1e8；string +0x1f0、+0x1f8 (FUN_1c00ce80 = filer +0xc0 明文)；
  uchar n → n×Point2d (raw) 列表 +0x1a0；
  double +0x1e0；double +0x210；uchar → uint +0x17c；double +0x218；
  uchar +0x224；Point2d +0x228 (raw)；Point3d +0x240 (BD)；
  Point3d +0x258 (BD, 600)；end。
"""
import sys, json
sys.path.insert(0, '.')
from t20_baseline import *
from t20_symbindex import parse_common_head, rawpoint2d


def parse_symbmulti(objs, mp, h):
    hd = parse_object_header(objs, mp[h])
    r = {'handle': hex(h), 'type': hd['type'], 'size': hd['size']}
    br, hr, tx, seed = parse_common_head(hd, objs, mp, h, r)

    swt = br.byte(); r['swt_ver'] = swt
    if swt > 4: raise ValueError('swt ver %d' % swt)
    if swt < 4: raise NotImplementedError('swt old path')
    enc = br.byte(); r['swt_enc'] = enc

    def D(): return decrypt_t20(tx.read_str()[0], enc, seed)
    r['h150'] = hex(hr.handle(h)); r['d158'] = D(); r['d160'] = D()
    r['h168'] = hex(hr.handle(h)); r['u170'] = D()

    ver = br.byte(); r['ver'] = ver
    if ver > 7: raise ValueError('symbmulti ver %d' % ver)
    if ver < 7: raise NotImplementedError('symbmulti old path')
    enc2 = br.byte(); r['enc2'] = enc2

    def D2(): return decrypt_t20(tx.read_str()[0], enc2, seed)
    r['u178'] = D2()
    r['p180'] = rawpoint2d(br)
    r['d198'] = D2()
    r['u1e8'] = D2()
    r['s1f0'] = tx.read_str()[0]; r['s1f8'] = tx.read_str()[0]
    n = int(D2() or 0); r['list_n'] = n
    r['list'] = [rawpoint2d(br) for _ in range(n)]
    r['d1e0'] = D2(); r['d210'] = D2()
    r['u17c'] = D2(); r['d218'] = D2()
    r['u224'] = D2()
    r['p228'] = rawpoint2d(br)
    r['p240'] = tuple(br.bdouble() for _ in range(3))
    r['p258'] = tuple(br.bdouble() for _ in range(3))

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
    hs = [int(x, 0) for x in sys.argv[1:]] or [0x3bf]
    out = [parse_symbmulti(objs, mp, h) for h in hs]
    txt = json.dumps(out if len(out) > 1 else out[0], ensure_ascii=False, indent=1, default=str)
    print(txt)
    open('/opt/data/cache/scratch/rea-out/t20_symbmulti_parse.json', 'w').write(txt)
