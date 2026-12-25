"""TDbSymbDrawingIndex (class 544, TCH_SYMB_DRAWING_INDEX) dwgInFields @0x1c345b70。

链 TDbCurveEntity → TDbSymbWithText(ver4/enc19) → 本类 ver=readByte（样本 3；>3 → 0x12d）。
ver>=3 加密分支 enc=readByte(19)：
  Point2d +0x178(raw)；double +0x190；double +0x1a0；
  string +0x1a8(明文)、+0x1b0、+0x1c8；
  hardptr +0x1c0；double +0x1d0、+0x1d8；
  uchar +0x1b9；uchar +0x1b8；double +0x1e0；double +0x198；end。
"""
import sys, json
sys.path.insert(0, '.')
from t20_baseline import *
from t20_symbindex import parse_common_head, rawpoint2d


def parse_dwgidx(objs, mp, h):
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
    if ver > 3: raise ValueError('dwgidx ver %d' % ver)
    if ver < 3: raise NotImplementedError('dwgidx old path')
    enc = br.byte(); r['enc'] = enc

    def D2(): return decrypt_t20(tx.read_str()[0], enc, seed)
    r['p178'] = rawpoint2d(br)
    r['d190'] = D2(); r['d1a0'] = D2()
    r['s1a8'] = tx.read_str()[0]; r['s1b0'] = tx.read_str()[0]; r['s1c8'] = tx.read_str()[0]
    r['h1c0'] = hex(hr.handle(h))
    r['d1d0'] = D2(); r['d1d8'] = D2()
    r['u1b9'] = D2(); r['u1b8'] = D2()
    r['d1e0'] = D2(); r['d198'] = D2()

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
    hs = [int(x, 0) for x in sys.argv[1:]] or [0x4f5]
    out = [parse_dwgidx(objs, mp, h) for h in hs]
    txt = json.dumps(out if len(out) > 1 else out[0], ensure_ascii=False, indent=1, default=str)
    print(txt)
    open('/opt/data/cache/scratch/rea-out/t20_dwgidx_parse.json', 'w').write(txt)
