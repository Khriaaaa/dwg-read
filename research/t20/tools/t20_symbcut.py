"""TDbSymbCut (class 538, TCH_SYMB_CUT) dwgInFields @0x1c3459b0。

链 TDbCurveEntity（父类 TDbCurveEntity，注意不走 TDbSymbWithText）。
本类 ver=readByte（样本 2；>2 → 0x12d）；ver==2 加密分支 enc=readByte(19)：
  ReadPoly2D → TGGePoly2D +0x150；uchar +0x1e0；每 limb（ReadPoly2D 点数）一个 bool → TDPtrList +0x1e8。
ver<2 路径: ReadPoly2D；(无 enc) uchar +0x1e0；每 limb 一个 byte(char)+0x178。
"""
import sys, json
sys.path.insert(0, '.')
from t20_baseline import *
from t20_symbindex import parse_common_head, rawpoint2d


def read_poly(br):
    grip = br.byte()
    n = br.bshort()
    pts = []
    for _ in range(n):
        p = rawpoint2d(br); b = br.bdouble()
        pts.append([p, b])
    return {'grip': grip, 'n': n, 'pts': pts}


def parse_symbcut(objs, mp, h):
    hd = parse_object_header(objs, mp[h])
    r = {'handle': hex(h), 'type': hd['type'], 'size': hd['size']}
    br, hr, tx, seed = parse_common_head(hd, objs, mp, h, r)

    ver = br.byte(); r['ver'] = ver
    if ver > 2: raise ValueError('symbcut ver %d' % ver)
    if ver == 2:
        enc = br.byte(); r['enc'] = enc
        D = lambda: decrypt_t20(tx.read_str()[0], enc, seed)
        r['poly'] = read_poly(br)
        r['u1e0'] = D()
        nlimb = r['poly']['n']
        r['limbs'] = [D() for _ in range(nlimb)]
    else:
        r['poly'] = read_poly(br)
        r['u1e0'] = br.byte()
        r['limbs'] = [br.byte() for _ in range(r['poly']['n'])]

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
    hs = [int(x, 0) for x in sys.argv[1:]] or [0x4c9]
    out = [parse_symbcut(objs, mp, h) for h in hs]
    txt = json.dumps(out if len(out) > 1 else out[0], ensure_ascii=False, indent=1, default=str)
    print(txt)
    open('/opt/data/cache/scratch/rea-out/t20_symbcut_parse.json', 'w').write(txt)
