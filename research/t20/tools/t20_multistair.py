"""TDbMultiStair (class 541, TCH_MULTI_STAIR) dwgInFields @0x1c3b9860。

链 TDbCurveEntity → 本类。ver=readByte（样本 5；<6；<5 为明文老版）。
ver>=5 加密分支 enc=readByte(19)：
  uint +0x150(flags) 经 TDReadItem(uint)（加密文本）
  uchar +0x154；uchar +0x155；
  uchar n → n×Point2d(0x158 段多边形，raw)
  double ×11: +0x1e8,+0x1f0,+0x1f8,+0x200,+0x208,+0x210,+0x218,+0x220,+0x228,+0x230,+0x238
  hardptr ×4: +0x250,+0x258,+0x260,+0x268
  [flags&0x200] double +0x240,+0x248（否则置 0）
  uchar +0x270；bool（TDReadBool，未存）；int32 count（TDReadInt32）→ count×uchar 列表(+0x278)
  double ×5: +0x2b8,+0x2c0,+0x2c8,+0x2d0,+0x2d8
  hardptr ×3: +0x2e0,+0x2f0,+0x2e8；end。
"""
import sys, json
sys.path.insert(0, '.')
from t20_baseline import *
from t20_symbindex import parse_common_head, rawpoint2d


def parse_multistair(objs, mp, h):
    hd = parse_object_header(objs, mp[h])
    r = {'handle': hex(h), 'type': hd['type'], 'size': hd['size']}
    br, hr, tx, seed = parse_common_head(hd, objs, mp, h, r)

    ver = br.byte(); r['ver'] = ver
    if ver >= 6: raise ValueError('multistair ver %d' % ver)
    if ver < 5: raise NotImplementedError('multistair plaintext path')
    enc = br.byte(); r['enc'] = enc

    def D(): return decrypt_t20(tx.read_str()[0], enc, seed)
    fr = D(); f = int(float(fr)) & 0xffffffff if fr != '' else 0
    r['flags_raw'] = fr; r['flags'] = f
    r['u154'] = D(); r['u155'] = D()
    n_raw = D(); n = int(float(n_raw)) if n_raw != '' else 0
    r['poly_n'] = n
    r['poly'] = [rawpoint2d(br) for _ in range(n)]
    r['ds'] = [D() for _ in range(11)]  # 0x1e8..0x238
    r['h250'] = [hex(hr.handle(h)) for _ in range(4)]  # 0x250,0x258,0x260,0x268
    if f & 0x200:
        r['d240'] = D(); r['d248'] = D()
    else:
        r['d240'] = 0.0; r['d248'] = 0.0
    r['u270'] = D()
    r['bool_'] = D()
    cnt_raw = D(); cnt = int(float(cnt_raw)) if cnt_raw != '' else 0
    r['list_cnt'] = cnt
    r['list'] = [D() for _ in range(cnt)]
    r['ds2'] = [D() for _ in range(5)]   # 0x2b8..0x2d8
    r['h2e0'] = [hex(hr.handle(h)) for _ in range(3)]  # 0x2e0,0x2f0,0x2e8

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
    hs = [int(x, 0) for x in sys.argv[1:]] or [0x4ed]
    out = [parse_multistair(objs, mp, h) for h in hs]
    txt = json.dumps(out if len(out) > 1 else out[0], ensure_ascii=False, indent=1, default=str)
    print(txt)
    open('/opt/data/cache/scratch/rea-out/t20_multistair_parse.json', 'w').write(txt)
