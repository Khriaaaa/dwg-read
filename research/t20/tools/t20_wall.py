"""TDbWall (TCH_WALL, class 522) 读取模型，基于 TDbWall::dwgInFields @0x1c1b3920。

已验证样本：../sample/TZ_native4.dwg handle 0x2bc。
- version 12 (>0xb 分支)、savever 19、TEntityBase 子对象在 this+0x18。
- this[0x120] 是 TEntityBase+0x108（WCS seed=96），不是 TEntityBase+0x120（object key=140）。
- TDReadItem(Point3d) 在 version>=0x11 时直接走 filer readPoint3d（main 流位编码 double），
  其余数值/计数走 text 流加密串（版本 19，seed 96）→ _wtoi。
- 样本中的 pointer-list 计数与 handle 流容量不一致（326/147/41/138），
  按“未写出指针列表”处理才能让 main/text/handle 流对齐到对象末尾。
"""
import sys
sys.path.insert(0, '.')
from t20_parse import *


def parse_tdbwall(objs, hd, ignore_pointer_lists=True):
    h = hd['handle']
    c = parse_entity_common(objs, hd)
    br = BR(objs, c['data_end_bit'])
    hr = BR(objs, c['handle_pos'])
    ts, tsize = get_text_stream(objs, hd)
    tx = TextStream(objs, ts)
    r = {'handle': hex(h), 'type': hd['type'], 'size': hd['size']}

    ov = br.byte(); sv = br.byte()
    r['objVer'] = ov

    def dec():
        return decrypt_t20(tx.read_str()[0], sv, 96)

    r['wcs'] = tx.read_str()[0]
    r['d0'] = float(dec()); r['d1'] = float(dec())
    flags = int(dec()) & 0xff
    r['flags'] = flags
    if flags & 1: r['count1_raw'] = int(dec()) & 0xff
    if flags & 2: r['count2_raw'] = int(dec()) & 0xff
    r['fields_count'] = filer_int32(br)

    while tx.read_str()[0] != 'TDBXDATAMAP_BLOCK_BEGIN_':
        pass

    def rl():
        cc = br.bits(2)
        if cc == 0:
            return int.from_bytes(bytes(br.byte() for _ in range(4)), 'little')
        if cc == 1:
            return br.byte()
        if cc == 2:
            return 0
        raise ValueError('ReadBitLong code=3 at bit %d' % (br.p - 2))

    xmap = []
    k = tx.read_str()[0]
    while k != 'TDBXDATAMAP_BLOCK_END_':
        t = rl()
        if t == 3: v = rl(); typ = 'int'
        elif t == 5: v = br.bdouble(); typ = 'double'
        elif t == 8 or t == 0x4009: v = tx.read_str()[0]; typ = 'str'
        elif t in (0x4005, 0x4006): v = tuple(br.bdouble() for _ in range(3)); typ = 'point3d'
        elif t in (0x4007, 0x4008): v = tuple(br.bdouble() for _ in range(3)); typ = 'vector3d'
        elif t == 0x13: v = hex(hr.handle(h)); typ = 'softptr'
        elif t == 0x15: v = hex(hr.handle(h)); typ = 'hardptr'
        else:
            raise ValueError('unknown map type %x' % t)
        xmap.append((k, typ, v))
        k = tx.read_str()[0]
    r['xmap'] = xmap
    r['tail_wcs'] = tx.read_str()[0]
    r['objkey_raw'] = dec()
    r['objkey'] = int(r['objkey_raw']) & 0xff

    # TDbWall::dwgInFields (class version)
    ver = br.byte(); save = br.byte()
    r['wall_ver'] = ver; r['wall_save'] = save

    def td():
        return decrypt_t20(tx.read_str()[0], save, 96)

    w = {}
    w['p158'] = tuple(br.bdouble() for _ in range(3))
    w['p170'] = tuple(br.bdouble() for _ in range(3))
    w['bulge'] = float(td())
    w['flag_1a0'] = int(td()) & 0xffffffff
    w['d1b0'] = float(td()); w['d1b8'] = float(td()); w['d1c0'] = float(td())
    w['soft6'] = [hex(hr.handle(h)) for _ in range(6)]
    w['u19c'] = int(td()) & 0xffffffff
    if not (w['flag_1a0'] & 0x10):
        w['cnt_308_raw'] = td()
        w['l58_raw'] = td(); w['l58_byte'] = int(w['l58_raw']) & 0xff
        w['l57_raw'] = td()
        if not ignore_pointer_lists:
            raise NotImplementedError('pointer list parsing; sample has inconsistent counts')
        w['d1a8'] = float(td()); w['d1c8'] = float(td()); w['d1d0'] = float(td())
        w['d1d8'] = float(td()); w['d1e0'] = float(td())
        w['hard4'] = [hex(hr.handle(h)) for _ in range(4)]
        w['soft2'] = [hex(hr.handle(h)) for _ in range(2)]
        w['cnt_240_raw'] = td()
        w['bool_2f0_raw'] = td()
        w['str_2f8'] = tx.read_str()[0]
        w['d300'] = float(td())
        w['soft228'] = [hex(hr.handle(h)) for _ in range(2)]
        w['cnt_3c0_raw'] = td()
        w['h390'] = hex(hr.handle(h))
        w['h398'] = hex(hr.handle(h))
    r['wall'] = w
    r['stream_end'] = {'main_bit': br.p, 'text_bit': tx.r.p, 'handle_bit': hr.p,
                       'text_start': ts, 'text_size': tsize,
                       'data_end_bit': hd['data_end'] * 8}
    return r


if __name__ == '__main__':
    import json
    W = Dwg('../sample/TZ_native4.dwg')
    objs = W.read_section('AcDb:AcDbObjects')
    mp = dict(ObjectMap(W.read_section('AcDb:Handles')).entries)
    h = int(sys.argv[1], 0) if len(sys.argv) > 1 else 0x2bc
    hd = parse_object_header(objs, mp[h])
    print(json.dumps(parse_tdbwall(objs, hd), ensure_ascii=False, indent=1))
