"""TDbSymbComposing (class 536, TCH_SYMB_COMPOSING) dwgInFields @0x1c3451c0。

链 TDbSymbWithText(ver4, enc19) → 本类 ver=readByte（样本 4，>4→0x12d）。
ver==4 加密分支 enc=readByte(19)：
  uchar +0x178；double +0x1b8；Point2d +0x180 raw；Point2d +0x198 raw；
  string +0x1b0 (明文 filer +0xc0)；double ×5: +0x1c0,+0x1c8,+0x1d0,+0x1d8,+0x1e8；
  uchar → uint +0x1f0；uchar → uint +0x1e0；end。
"""
import sys, json
sys.path.insert(0, '.')
from t20_baseline import *
from t20_symbindex import parse_common_head, rawpoint2d


def parse_symbcomp(objs, mp, h):
    hd = parse_object_header(objs, mp[h])
    r = {'handle': hex(h), 'type': hd['type'], 'size': hd['size']}
    br, hr, tx, seed = parse_common_head(hd, objs, mp, h, r)

    swt = br.byte(); r['swt_ver'] = swt
    if swt != 4: raise NotImplementedError('swt ver %d' % swt)
    enc0 = br.byte(); r['swt_enc'] = enc0

    def D(): return decrypt_t20(tx.read_str()[0], enc0, seed)
    r['h150'] = hex(hr.handle(h)); r['d158'] = D(); r['d160'] = D()
    r['h168'] = hex(hr.handle(h)); r['u170'] = D()

    ver = br.byte(); r['ver'] = ver
    if ver > 4: raise ValueError('symbcomp ver %d' % ver)
    if ver != 4: raise NotImplementedError('symbcomp old path')
    enc = br.byte(); r['enc'] = enc

    def D2(): return decrypt_t20(tx.read_str()[0], enc, seed)
    r['u178'] = D2()
    r['d1b8'] = D2()
    r['p180'] = rawpoint2d(br)
    r['p198'] = rawpoint2d(br)
    r['s1b0'] = tx.read_str()[0]
    r['ds'] = [D2() for _ in range(5)]   # 0x1c0,0x1c8,0x1d0,0x1d8,0x1e8
    r['u1f0'] = D2()
    r['u1e0'] = D2()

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
    hs = [int(x, 0) for x in sys.argv[1:]] or [0x4c2, 0x4c3]
    out = [parse_symbcomp(objs, mp, h) for h in hs]
    txt = json.dumps(out if len(out) > 1 else out[0], ensure_ascii=False, indent=1, default=str)
    print(txt)
    open('/opt/data/cache/scratch/rea-out/t20_symbcomp_parse.json', 'w').write(txt)
