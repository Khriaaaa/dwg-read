"""TDbAxisLabelSet (class 540, TCH_AXIS_LABEL_SET) dwgInFields @0x1c205710。

链 TDbCurveEntity → 本类。
  ver=readByte（样本 7；<8 才继续，>=8 → 0x12d）
  ver>=3：ushort +0x150 经 readInt16（main bit-short，**明文**）
  ver>=7 加密分支 enc=readByte(19)：
    hardptr +0x200；Point2d +0x160(raw)；Point2d +0x178(raw)；double +0x158(凸度 bulge)；
    uchar n（加密）；
    n×项: ushort flags（加密）；string name（明文 text）；double d0（加密）；
          [flags&0x80] d1；[flags&0x100] d2；[flags&0x400] d3；[flags&0x800] d4（均加密 double）
    double +0x1e0、+0x1e8、+0x1f0、+0x1f8；hardptr +0x208；ushort +0x210、+0x212（加密）；
    end。
ver<7 明文路径（略）。
"""
import sys, json
sys.path.insert(0, '.')
from t20_baseline import *
from t20_symbindex import parse_common_head, rawpoint2d


def parse_axislabelset(objs, mp, h):
    hd = parse_object_header(objs, mp[h])
    r = {'handle': hex(h), 'type': hd['type'], 'size': hd['size']}
    br, hr, tx, seed = parse_common_head(hd, objs, mp, h, r)

    ver = br.byte(); r['ver'] = ver
    if ver >= 8: raise ValueError('axislabelset ver %d' % ver)
    if ver < 3: raise NotImplementedError('axislabelset old ver')
    r['u150'] = br.bshort()
    if ver < 7: raise NotImplementedError('axislabelset plaintext path')
    enc = br.byte(); r['enc'] = enc

    def D(): return decrypt_t20(tx.read_str()[0], enc, seed)
    r['h200'] = hex(hr.handle(h))
    r['p160'] = rawpoint2d(br)
    r['p178'] = rawpoint2d(br)
    r['d158'] = D()
    cnt_raw = D(); cnt = int(float(cnt_raw)) & 0xffff if cnt_raw != '' else 0
    r['cnt'] = cnt
    items = []
    for i in range(cnt):
        f_raw = D(); flags = int(float(f_raw)) & 0xffff if f_raw != '' else 0
        it = {'flags_raw': f_raw, 'flags': flags, 'name': tx.read_str()[0], 'd0': D()}
        if flags & 0x80: it['d1'] = D()
        if flags & 0x100: it['d2'] = D()
        if flags & 0x400: it['d3'] = D()
        if flags & 0x800: it['d4'] = D()
        items.append(it)
    r['items'] = items
    r['d1e0'] = D(); r['d1e8'] = D(); r['d1f0'] = D(); r['d1f8'] = D()
    r['h208'] = hex(hr.handle(h))
    r['u210'] = D(); r['u212'] = D()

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
    hs = [int(x, 0) for x in sys.argv[1:]] or [0x4e2]
    out = [parse_axislabelset(objs, mp, h) for h in hs]
    txt = json.dumps(out if len(out) > 1 else out[0], ensure_ascii=False, indent=1, default=str)
    print(txt)
    open('/opt/data/cache/scratch/rea-out/t20_axislabelset_parse.json', 'w').write(txt)
