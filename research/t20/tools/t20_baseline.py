"""T20 自定义实体通用前缀解析：AcDbEntity + TEntityBase（objVer=12 样本）。

块边界：main 流从 data_end_bit 到 text_start；text 流 [text_start, text_start+size)；
handle 流从 handle_pos 到 data_end*8（末尾 4 bit `1111` 填充）。

已确认：
- TEntityBase::DwgInFields: objVer/u8, saveVer/u8, WCS 明文串, d0/d1 加密 double,
  flags(TDReadItem uchar), [flags&1]count1, [flags&2]count2, TEntityFields::DwgIn,
  (+0xd0 子对象 = TDbXDataMap::dwgInFields), [objVer>7]明文串 0x118,
  [objVer>=10]TDReadItem(uchar) 对象 key。
- 指针列表计数（c1/c2/fields）在本样本中不可信（远超 handle 容量）：跳过其指针读取。
- TDbXDataMap::dwgInFields: 读明文串直到 BEGIN，key/type/value 交错，END 结束；
  type 3=int32(2bit前缀), 5=double(bdouble), 8/0x4009=str, 0x4005/0x4006=point3d(bdouble×3),
  0x4007/0x4008=vector3d, 0x13=softptr(handle), 0x15=hardptr(handle)。
"""
import sys, struct
sys.path.insert(0, '.')
from t20_parse import *
from common_entity import BR

DWG = '../sample/TZ_native4.dwg'


def open_dwg():
    w = Dwg(DWG)
    objs = w.read_section('AcDb:AcDbObjects')
    mp = dict(ObjectMap(w.read_section('AcDb:Handles')).entries)
    return objs, mp


def raw_double(br):
    """readPoint2d / readRawDouble 用的 raw little-endian double：从位流读 64 bit。"""
    return struct.unpack('<d', br.bits(64).to_bytes(8, 'big'))[0]


def bit_short(br):
    c = br.bits(2)
    if c == 0: return br.bits(16)
    if c == 1: return br.byte()
    if c == 2: return 0
    return 256


def raw_bool(br):
    c = br.bits(1)
    return bool(c)


def bit_long(br):
    return BR.blong(br)


def parse_base(objs, mp, h, log=None):
    hd = parse_object_header(objs, mp[h])
    c = parse_entity_common(objs, hd)
    br = BR(objs, c['data_end_bit'])
    hr = BR(objs, c['handle_pos'])
    ts, tsz = get_text_stream(objs, hd)
    tx = TextStream(objs, ts)

    ov = br.byte(); sv = br.byte()
    wcs = tx.read_str()[0]
    seed = layout2wcs(ov, wcs)

    def dec(ver=None, key=None):
        return decrypt_t20(tx.read_str()[0], ver if ver is not None else sv,
                           key if key is not None else seed)

    d = dict(h=h, hd=hd, common=c, br=br, hr=hr, tx=tx, text_start=ts,
             text_size=tsz, objVer=ov, saveVer=sv, seed=seed, wcs=wcs)
    d['d0'] = float(dec()); d['d1'] = float(dec())
    flags = int(dec() or 0) & 0xff
    d['flags'] = flags
    if flags & 1: d['c1_raw'] = dec()
    if flags & 2: d['c2_raw'] = dec()
    fc = filer_int32(br)
    d['fields_count'] = fc

    fields = []
    for i in range(fc):
        nm = tx.read_str()[0]
        t = bit_short(br)
        if t == 0x65:
            v = tx.read_str()[0]
        elif t == 0:
            v = raw_bool(br)
        elif t in (1, 2):
            v = br.byte()                      # char via filer+0xa8
        elif t == 3:
            v = br.byte()
        elif t == 4:
            v = bit_short(br)
        elif t == 5:
            v = bit_short(br)
        elif t == 6:
            v = filer_int32(br)
        elif t == 7:
            v = bit_long(br)
        elif t == 100:
            v = ('nested', filer_int32(br))
        elif t == 200:
            v = br.bdouble()
        elif t == 0xc9:
            v = ('pt2', raw_double(br), raw_double(br))
        elif t == 0xca:
            v = ('pt3',) + tuple(br.bdouble() for _ in range(3))
        elif t == 0xcb:
            v = ('vec2', raw_double(br), raw_double(br))
        elif t == 0xcc:
            v = ('vec3',) + tuple(br.bdouble() for _ in range(3))
        elif t == 0xcd:
            v = ('scale3',) + tuple(br.bdouble() for _ in range(3))
        elif t in (0xce, 0xcf, 0xd0, 0xd1, 0xd2):
            v = hex(hr.handle(h))
        else:
            raise ValueError('TEntityField type %#x not handled' % t)
        fields.append((nm, t, v))
    d['fields'] = fields

    skip = []
    s = tx.read_str()[0]
    while s != 'TDBXDATAMAP_BLOCK_BEGIN_':
        skip.append(s); s = tx.read_str()[0]
    d['map_pre_strings'] = skip

    xmap = []
    k = tx.read_str()[0]
    while k != 'TDBXDATAMAP_BLOCK_END_':
        t = filer_int32(br) if False else None
        # TDbXDataMap::dwgInFields 用 +0x108 (readInt32 → 2bit 前缀) 读类型
        cc = br.bits(2)
        if cc == 0: t = int.from_bytes(bytes(br.byte() for _ in range(4)), 'little')
        elif cc == 1: t = br.byte()
        elif cc == 2: t = 0
        else: raise ValueError('xmap type code 3')
        if t == 3:
            v = filer_int32(br)
        elif t == 5:
            v = br.bdouble()
        elif t in (8, 0x4009):
            v = tx.read_str()[0]
        elif t in (0x4005, 0x4006, 0x4007, 0x4008):
            v = tuple(br.bdouble() for _ in range(3))
        elif t == 0x13:
            v = hex(hr.handle(h))
        elif t == 0x15:
            v = hex(hr.handle(h))
        else:
            raise ValueError('xmap value type %#x' % t)
        xmap.append((k, t, v))
        k = tx.read_str()[0]
    d['xmap'] = xmap
    d['tail_wcs'] = tx.read_str()[0]
    d['objkey_raw'] = dec()
    d['ownVer'] = br.byte()   # 派生类自己的版本字节
    return d
