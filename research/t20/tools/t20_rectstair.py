"""TDbRectStair (TCH_RECTSTAIR, class 532) dwgInFields @0x1c3e8480，样本 0x3bc。

链: TDbCurveEntity → TDbPolyPathEnt::dwgInFields(@0x1c2cf6b0) → TDbRectStair。
- TDbPolyPathEnt: ver=readByte（样本 3）；<3 读 softpointer；==3：enc=readByte + TDReadItem(SoftPointerId) +0x150
- TDbRectStair: ver=readByte（样本 7）；<8；<7 旧路径；==7 加密分支: enc2=readByte(19)，
    Point3d +0x178(BD×3)；double +0x190；double +0x158/+0x160/+0x168/+0x170；
    uchar +0x198/+0x199；double +0x1a0/+0x1a8；uchar +0x1c0/+0x1c1/+0x1c2；
    double +0x1b0/+0x1b8；uint +0x1c4；double +0x1c8/+0x1d0/+0x1d8；
    hardptr ×4 +0x1e0/+0x1e8/+0x1f0/+0x1f8；double +0x200/+0x208；uchar +0x210；
    double ×9: +0x218,+0x220,+0x228,+0x230,+0x238,+0x248,+0x240,+0x250,+0x258；
    hardptr ×3: +0x268,+0x278,+0x270；
    (saveVer>=0xb && ver>=5) ushort +0x260；end。
"""
import sys, json
sys.path.insert(0, '.')
from t20_baseline import *
from common_entity import BR
from t20_symbindex import parse_common_head


def parse_rectstair(objs, mp, h):
    hd = parse_object_header(objs, mp[h])
    r = {'handle': hex(h), 'type': hd['type'], 'size': hd['size']}
    br, hr, tx, seed = parse_common_head(hd, objs, mp, h, r)

    # TDbPolyPathEnt
    pv = br.byte(); r['polypath_ver'] = pv
    if pv > 3: raise ValueError('polypath ver %d' % pv)
    if pv < 3:
        r['soft150'] = hex(hr.handle(h))
    else:
        penc = br.byte(); r['polypath_enc'] = penc
        r['soft150'] = hex(hr.handle(h))   # TDReadItem(SoftPointerId) → vtable+0x98 直接 handle

    # TDbRectStair
    ver = br.byte(); r['ver'] = ver
    if ver >= 8: raise ValueError('rectstair ver %d' % ver)
    if ver < 7: raise NotImplementedError('rectstair old path')
    enc = br.byte(); r['enc'] = enc

    def D(): return decrypt_t20(tx.read_str()[0], enc, seed)

    r['p178'] = tuple(br.bdouble() for _ in range(3))
    r['d190'] = D()
    r['d158_170'] = [D() for _ in range(4)]
    r['u198_199'] = (D(), D())
    r['d1a0_1a8'] = (D(), D())
    r['u1c0_1c2'] = [D() for _ in range(3)]
    r['d1b0_1b8'] = (D(), D())
    r['u1c4'] = D()
    r['d1c8_d8'] = [D() for _ in range(3)]
    r['h1e0_1f8'] = [hex(hr.handle(h)) for _ in range(4)]
    r['d200_208'] = (D(), D())
    r['u210'] = D()
    r['d218_258'] = [D() for _ in range(9)]
    r['h268_278_270'] = [hex(hr.handle(h)) for _ in range(3)]
    if r['saveVer'] >= 0xb and ver >= 5:
        r['u260'] = D()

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
    hs = [int(x, 0) for x in sys.argv[1:]] or [0x3bc]
    out = [parse_rectstair(objs, mp, h) for h in hs]
    txt = json.dumps(out if len(out) > 1 else out[0], ensure_ascii=False, indent=1, default=str)
    print(txt)
    open('/opt/data/cache/scratch/rea-out/t20_rectstair_parse.json', 'w').write(txt)
