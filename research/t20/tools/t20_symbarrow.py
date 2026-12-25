"""TDbSymbArrow (class 537, TCH_SYMB_ARROW) dwgInFields @0x1c344e10。

链 TDbCurveEntity → TDbSymbWithText(ver4, enc19: h150 hardptr, d158, d160, h168 hardptr, u170 ushort)
→ 本类 ver=readByte（样本 6；<7 才继续，>=7 → 0x12d）。
ver>=6 加密分支 enc=readByte(19)：
  uchar +0x178；string +0x210（明文）；Point3d +0x218（TDReadItem → main +0x1a8 BD×3）；
  TchExport2::ReadPoly2D @0x1c499f10 → TGGePoly2D +0x180: byte grip + bit-short count +
      循环 count×{Point2d(raw, +0x198) + double(+0x188 BD 凸度)}；
  double +0x230；uchar +0x238；double +0x240；bool +0x248；
  string +0x250（明文）；Point3d +0x258（BD×3，文本位置）；end。
ver<6 旧路径：明文 h150?/… 简化未实现（见反编译分支）。
"""
import sys, json
sys.path.insert(0, '.')
from t20_baseline import *
from t20_symbindex import parse_common_head, rawpoint2d


def parse_symbarrow(objs, mp, h):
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
    if ver >= 7: raise ValueError('symbarrow ver %d' % ver)
    if ver < 6: raise NotImplementedError('symbarrow old path ver %d' % ver)
    enc = br.byte(); r['enc'] = enc

    def D2(): return decrypt_t20(tx.read_str()[0], enc, seed)
    r['u178'] = D2()
    r['s210'] = tx.read_str()[0]
    r['p218'] = tuple(br.bdouble() for _ in range(3))
    r['poly_grip'] = br.byte()
    n = br.bshort(); r['poly_n'] = n
    pts = []
    for _ in range(n):
        p = rawpoint2d(br); b = br.bdouble()
        pts.append([p, b])
    r['poly'] = pts
    r['d230'] = D2()
    r['u238'] = D2()
    r['d240'] = D2()
    r['b248'] = D2()
    r['s250'] = tx.read_str()[0]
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
    hs = [int(x, 0) for x in sys.argv[1:]] or [0x4c8]
    out = [parse_symbarrow(objs, mp, h) for h in hs]
    txt = json.dumps(out if len(out) > 1 else out[0], ensure_ascii=False, indent=1, default=str)
    print(txt)
    open('/opt/data/cache/scratch/rea-out/t20_symbarrow_parse.json', 'w').write(txt)
