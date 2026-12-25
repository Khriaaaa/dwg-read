"""TDbParallelStair (class 542, TCH_PARALLEL_STAIR) dwgInFields @0x1c3c9ff0。

链 TDbCurveEntity → TDbPolyPathEnt（ver=readByte 样本 3 + enc=19 + softptr +0x150）→ 本类。
本类 ver=readByte（样本 1；>1 → 0x12d）；ver==1 加密 enc=readByte(19)：
  Point3d +0x190（TDReadItem → main +0x1a8 BD×3）→ double +0x1a8 →
  double ×7: +0x158,+0x160,+0x168,+0x170,+0x178,+0x180,+0x188 →
  uchar +0x1b0,+0x1b1 → double +0x1b8,+0x1c0 → uchar +0x1e8,+0x1e9,+0x1ea →
  double ×4: +0x1c8,+0x1d0,+0x1d8,+0x1e0 → int16 +0x1ec（TDReadInt16）→
  double +0x1f0,+0x1f8 → uint +0x200 → double +0x208,+0x210,+0x218 →
  hardptr ×7: +0x220,+0x228,+0x230,+0x238,+0x240,+0x250,**+0x248** → uchar +0x258 → end。
"""
import sys, json
sys.path.insert(0, '.')
from t20_baseline import *
from t20_symbindex import parse_common_head, rawpoint2d


def parse_parstair(objs, mp, h):
    hd = parse_object_header(objs, mp[h])
    r = {'handle': hex(h), 'type': hd['type'], 'size': hd['size']}
    br, hr, tx, seed = parse_common_head(hd, objs, mp, h, r)

    pv = br.byte(); r['polypath_ver'] = pv
    if pv > 3: raise ValueError('polypath ver %d' % pv)
    penc = br.byte(); r['polypath_enc'] = penc
    r['soft150'] = hex(hr.handle(h))

    ver = br.byte(); r['ver'] = ver
    if ver > 1: raise ValueError('parstair ver %d' % ver)
    if ver < 1: raise NotImplementedError('parstair plaintext path')
    enc = br.byte(); r['enc'] = enc

    def D(): return decrypt_t20(tx.read_str()[0], enc, seed)
    r['p190'] = tuple(br.bdouble() for _ in range(3))
    r['d1a8'] = D()
    r['d158_188'] = [D() for _ in range(7)]
    r['u1b0'] = D(); r['u1b1'] = D()
    r['d1b8'] = D(); r['d1c0'] = D()
    r['u1e8'] = D(); r['u1e9'] = D(); r['u1ea'] = D()
    r['d1c8'] = D(); r['d1d0'] = D(); r['d1d8'] = D(); r['d1e0'] = D()
    r['i16_1ec'] = D()
    r['d1f0'] = D(); r['d1f8'] = D()
    r['u200'] = D()
    r['d208'] = D(); r['d210'] = D(); r['d218'] = D()
    r['h220'] = [hex(hr.handle(h)) for _ in range(7)]  # 0x220,228,230,238,240,250,248
    r['u258'] = D()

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
    hs = [int(x, 0) for x in sys.argv[1:]] or [0x4ee]
    out = [parse_parstair(objs, mp, h) for h in hs]
    txt = json.dumps(out if len(out) > 1 else out[0], ensure_ascii=False, indent=1, default=str)
    print(txt)
    open('/opt/data/cache/scratch/rea-out/t20_parstair_parse.json', 'w').write(txt)
