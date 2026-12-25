"""TDbMountRoof (class 543, TCH_MOUNT_ROOF) dwgInFields @0x1c425f70。

链 TDbCurveEntity → TDbPolyPathEnt（ver3/enc19/softptr）→ 本类。
  ver=readByte（样本 2；>2 → 0x12d）
  TRoofBase::Read @0x1c424630（this+0x158）：
    版本字节（样本 3；<2 为明文旧路径）
    ver>=2：enc=readByte(19)
      4×hardpointer（+0x00,+0x08,+0x10,+0x18，样本全 0）
      3×double +0x20,+0x30,+0x38（**用 key=0**：即字节 this+0x278 的 0）
      uchar +0x28；int32 cnt1 → cnt1×ReadPoly2D 列表(+0x40)
      int32 cnt2 → cnt2×softptr 列表(+0x80)   (样本 cnt1=cnt2=0)
  本类 ver>=2 加密分支 enc=readByte(19)：
    Point3d +0x218（TDReadItem → main BD×3）
    double 顺序: +0x230,+0x238,+0x240,+0x260,+0x248,+0x250,+0x270,+0x268
    bool +0x278；end。
"""
import sys, json
sys.path.insert(0, '.')
from t20_baseline import *
from t20_symbindex import parse_common_head, rawpoint2d


def parse_mountroof(objs, mp, h):
    hd = parse_object_header(objs, mp[h])
    r = {'handle': hex(h), 'type': hd['type'], 'size': hd['size']}
    br, hr, tx, seed = parse_common_head(hd, objs, mp, h, r)

    pv = br.byte(); r['polypath_ver'] = pv
    if pv > 3: raise ValueError('polypath ver %d' % pv)
    penc = br.byte(); r['polypath_enc'] = penc
    r['soft150'] = hex(hr.handle(h))

    ver = br.byte(); r['ver'] = ver
    if ver > 2: raise ValueError('mountroof ver %d' % ver)

    # TRoofBase::Read
    rv = br.byte(); r['roof_ver'] = rv
    if rv < 2: raise NotImplementedError('roofbase plaintext path')
    renc = br.byte(); r['roof_enc'] = renc
    r['roof_h'] = [hex(hr.handle(h)) for _ in range(4)]  # +0,8,10,18

    def R():
        # RoofBase 的 key = this[0x120]，对应本对象 this+0x278（bool，样本=0）
        return decrypt_t20(tx.read_str()[0], renc, 0)
    r['roof_d20'] = R(); r['roof_d30'] = R(); r['roof_d38'] = R()
    r['roof_u28'] = R()
    c1_raw = R(); c1 = int(float(c1_raw)) if c1_raw != '' else 0
    r['roof_polys'] = []
    for _ in range(c1):
        g = br.byte(); n = br.bshort()
        r['roof_polys'].append({'grip': g, 'n': n})
    c2_raw = R(); c2 = int(float(c2_raw)) if c2_raw != '' else 0
    r['roof_soft'] = [hex(hr.handle(h)) for _ in range(c2)]

    if ver >= 2:
        enc = br.byte(); r['enc'] = enc

        def D(): return decrypt_t20(tx.read_str()[0], enc, seed)
        r['p218'] = tuple(br.bdouble() for _ in range(3))
        r['d230'] = D(); r['d238'] = D(); r['d240'] = D(); r['d260'] = D()
        r['d248'] = D(); r['d250'] = D(); r['d270'] = D(); r['d268'] = D()
        b_raw = D(); r['b278'] = b_raw
    else:
        raise NotImplementedError('mountroof plaintext path')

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
    hs = [int(x, 0) for x in sys.argv[1:]] or [0x4f4]
    out = [parse_mountroof(objs, mp, h) for h in hs]
    txt = json.dumps(out if len(out) > 1 else out[0], ensure_ascii=False, indent=1, default=str)
    print(txt)
    open('/opt/data/cache/scratch/rea-out/t20_mountroof_parse.json', 'w').write(txt)
