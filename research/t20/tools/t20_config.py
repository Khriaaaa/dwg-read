"""TDbConfig (TCH_DBCONFIG, class 520) dwgInFields @0x1c21c9c0 解析器。

与 TCH_* 实体不同：TDbConfig 是 **AcDbObject**（不是 AcDbEntity），
body 由 non-entity common 开头：
  owner handle(流，hard/soft? 由 entmode 决定 → 非实体的 owner 总在 handle 流最前)
  numReactors(BL) + reactors(句柄)
  xdict_missing(B)  [=0 → xdict 句柄]
  has_ds_binary(B)
无 TEntityBase、无文字流加密（T20 字符串均为 text 流明文，数值走 main bdouble/bit 编码）。
版本字节 ver（filer +0x158），<0xc 有效；样本 ver=11。
"""
import sys, json
sys.path.insert(0, '.')
from t20_baseline import *
from t20_parse import get_text_stream


def parse_config(objs, mp, h):
    hd = parse_object_header(objs, mp[h])
    ts, tsz = get_text_stream(objs, hd)
    r = BR(objs, hd['header_end_bit'] - 2)
    hr = BR(objs, hd['handle_stream_start'])
    tx = TextStream(objs, ts)

    out = {'handle': hex(h), 'type': hd['type'], 'size': hd['size']}
    out['owner'] = hex(hr.handle(h))
    nr = r.blong(); out['nreact'] = nr
    out['reactors'] = [hex(hr.handle(h)) for _ in range(nr)]
    out['xd_missing'] = r.bits(1)
    if not out['xd_missing']:
        out['xdict'] = hex(hr.handle(h))
    out['has_ds'] = r.bits(1)

    ver = r.byte(); out['ver'] = ver
    if ver >= 0xc:
        out['error'] = 'ver>=0xc'
        return out

    # ---- TDbConfig::dwgInFields body (ver=11) ----
    out['d20'] = r.bdouble(); out['d28'] = r.bdouble()        # +0x188 x2
    out['u30'] = bit_short(r)                                  # +0x148 (USHORT, bit-short)
    out['b32'] = r.byte(); out['b33'] = r.byte()               # +0x158 x2
    out['b34'] = r.byte()                                      # +0x158
    out['b35'] = r.byte()                                      # +0x158
    if ver != 1:
        out['d38'] = r.bdouble(); out['d40'] = r.bdouble()
        out['b48'] = r.byte(); out['b49'] = r.byte()
        if ver > 2:
            out['u4c'] = r.blong() if ver >= 4 else r.byte()

    # ver>=4 段
    out['d50'] = r.bdouble(); out['d58'] = r.bdouble()
    names = ['s60', 's68', 's80', 's88', 's90', 's98', 'sa0', 'sa8',
             'sc0', 's200', 'sd0', 'sd8']
    for n in names:
        out[n] = tx.read_str()[0]
    dnames = [0xe0, 0xe8, 0x100, 0x108, 0x110, 0x118,
              0x120, 0x128, 0x140, 0x148, 0x150, 0x158]
    for off in dnames:
        out['d%x' % off] = r.bdouble()

    # ver>=5：2 个 handle（InitLineType DOTE/DASH 的对象 id）
    if ver < 5:
        out['d1d0'] = out['d1d8'] = 'init'
    else:
        out['d1d0'] = hex(hr.handle(h)); out['d1d8'] = hex(hr.handle(h))
        # ver>=6 段
        for n in ('s1e0', 's1e8', 's70', 'sb0'):
            out[n] = tx.read_str()[0]
        out['df0'] = r.bdouble(); out['d130'] = r.bdouble()
        for n in ('s78', 'sb8'):
            out[n] = tx.read_str()[0]
        out['df8'] = r.bdouble(); out['d138'] = r.bdouble()
        out['b160'] = [r.bits(1) for _ in range(8)]        # bool x8 (0x168)
        out['h180'] = [hex(hr.handle(h)) for _ in range(8)]  # hardpointer x8 (0x88)
        out['u1c0'] = [bit_short(r) for _ in range(8)]     # ushort x8 (0x148)

    # ver>=7
    out['d1f0'] = r.bdouble(); out['b1f8'] = r.byte()
    out['d200'] = r.bdouble(); out['b208'] = r.byte()
    out['d210'] = r.bdouble(); out['d218'] = r.bdouble(); out['d220'] = r.bdouble()

    # ver>7：TEntityFields::DwgIn（+0x228）
    if ver > 7:
        fc = filer_int32(r); out['fields_count'] = fc
        fields = []
        for _ in range(fc):
            nm = tx.read_str()[0]; t = bit_short(r)
            if t == 0x65: v = tx.read_str()[0]
            elif t == 0: v = r.bits(1)
            elif t in (1, 2): v = r.byte()
            elif t == 3: v = r.byte()
            elif t == 4: v = bit_short(r)
            elif t == 5: v = bit_short(r)
            elif t == 6: v = filer_int32(r)
            elif t == 7: v = bit_long(r)
            elif t == 200: v = r.bdouble()
            elif t in (0xce, 0xcf, 0xd0, 0xd1, 0xd2): v = hex(hr.handle(h))
            else: raise ValueError('cfg field type %#x' % t)
            fields.append([nm, t, v])
        out['fields'] = fields

    # ver>=0xb：2 bytes (+0x258/+0x259)
    if ver >= 0xb:
        out['b258'] = r.byte(); out['b259'] = r.byte()
    if ver > 9:
        out['b19'] = r.bits(1); out['b18'] = r.bits(1); out['b1a'] = r.bits(1)
    # saveTArchVer>=0xb → double 0x260
    out['d260'] = r.bdouble()
    out['end'] = {'main_bit': r.p, 'text_start': ts, 'text_bit': tx.r.p,
                  'text_end': ts + tsz,
                  'handle_bit': hr.p,
                  'handle_end': hd['handle_stream_start'] + hd['handle_bits'],
                  'data_end_bit': hd['data_end'] * 8}
    out['closed'] = (r.p == ts and tx.r.p == ts + tsz)
    return out


if __name__ == '__main__':
    objs, mp = open_dwg()
    hs = [int(x, 0) for x in sys.argv[1:]] or [0x2af]
    for h in hs:
        print(json.dumps(parse_config(objs, mp, h), ensure_ascii=False, indent=1, default=str))
