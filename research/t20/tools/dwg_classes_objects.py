#!/usr/bin/env python3
"""Classes + AcDbObjects parsing for R2010+ (AC1024..AC1032) DWG (S36)."""
import struct
import sys
sys.path.insert(0, '.')
from r2004_reader import Dwg
from dwg_objects import ObjectMap, crc16_dwg


class BitReader:
    def __init__(self, data, bitpos=0):
        self.d = data
        self.p = bitpos

    def bits(self, n):
        v = 0
        for _ in range(n):
            byte = self.d[self.p >> 3]
            bit = (byte >> (7 - (self.p & 7))) & 1
            v = (v << 1) | bit
            self.p += 1
        return v

    def b(self):
        return self.bits(1)

    def bb(self):
        return self.bits(2)

    def byte(self):
        return self.bits(8)

    def raw(self, n):
        return bytes(self.byte() for _ in range(n))

    def short_le(self):
        lo = self.byte()
        hi = self.byte()
        return lo | (hi << 8)

    def int_le(self):
        b = self.raw(4)
        return struct.unpack('<i', b)[0]

    def uint_le(self):
        b = self.raw(4)
        return struct.unpack('<I', b)[0]

    def double_le(self):
        b = self.raw(8)
        return struct.unpack('<d', b)[0]

    def bit_short(self):
        k = self.bits(2)
        if k == 0:
            return self.short_le()
        if k == 1:
            return self.byte()
        if k == 2:
            return 0
        return 256

    def bit_long(self):
        k = self.bits(2)
        if k == 0:
            return self.int_le()
        if k == 1:
            return self.byte()
        if k == 2:
            return 0
        raise ValueError('bl 11')

    def bit_double(self):
        k = self.bits(2)
        if k == 0:
            return self.double_le()
        if k == 1:
            return 1.0
        if k == 2:
            return 0.0
        raise ValueError('bd 11')

    def bit_double_default(self, default):
        k = self.bits(2)
        if k == 0:
            return default
        arr = bytearray(struct.pack('<d', default))
        if k == 1:
            arr[0:4] = self.raw(4)
        elif k == 2:
            arr[4:6] = self.raw(2)
            arr[0:4] = self.raw(4)
        else:
            return self.double_le()
        return struct.unpack('<d', bytes(arr))[0]

    def bit_longlong(self):
        size = self.bits(3)
        v = 0
        for i in range(size):
            v |= self.byte() << (i * 8)
        return v

    def handle_ref(self, ref=0):
        form = self.byte()
        code = form >> 4
        counter = form & 0xF
        val = 0
        for _ in range(counter):
            val = (val << 8) | self.byte()
        if code <= 5:
            return val
        if code == 6:
            return ref + 1
        if code == 8:
            return ref - 1
        if code == 0xA:
            return ref + val
        if code == 0xC:
            return ref - val
        raise ValueError(f'bad handle code {code}')

    def object_type(self):
        pair = self.bits(2)
        if pair == 0:
            return self.byte()
        if pair == 1:
            return self.byte() + 0x1F0
        if pair == 2:
            return self.short_le()
        return self.short_le()

    def modular_char(self):
        v = 0
        shift = 0
        while True:
            byte = self.byte()
            v |= (byte & 0x7F) << shift
            if not (byte & 0x80):
                return v
            shift += 7


def read_modular_short_bytes(d, i):
    """MS from byte array; returns (value, new_index)."""
    b1 = d[i]
    b2 = d[i + 1]
    i += 2
    flag = (b2 & 0x80) == 0
    value = b1 | ((b2 & 0x7F) << 8)
    shift = 15
    while not flag:
        b1 = d[i]
        b2 = d[i + 1]
        i += 2
        flag = (b2 & 0x80) == 0
        value |= b1 << shift
        shift += 8
        value |= (b2 & 0x7F) << shift
        shift += 7
    return value, i

def read_modular_char_bytes(d, i):
    v = 0
    shift = 0
    while True:
        b = d[i]
        i += 1
        v |= (b & 0x7F) << shift
        if not (b & 0x80):
            return v, i
        shift += 7


def set_position_by_flag(data, position_bits):
    """Emulates ACadSharp SetPositionByFlag. Returns (start_position_bits, is_empty)."""
    r = BitReader(data, position_bits)
    flag = r.b()
    if not flag:
        return position_bits, True
    length = position_bits - 16
    r2 = BitReader(data, length)
    str_data_size = r2.short_le()
    if str_data_size & 0x8000:
        length -= 16
        r3 = BitReader(data, length)
        str_data_size &= 0x7FFF
        hi = r3.short_le()
        str_data_size += (hi & 0xFFFF) << 15
    return length - str_data_size, False


class Classes:
    def __init__(self, data, version='AC1032', maintenance=0):
        self.data = data
        self.version = version
        self.maintenance = maintenance
        self.classes = []
        self.parse()

    def parse(self):
        d = self.data
        assert d[:16] == bytes.fromhex('8da1c4b8c4a9f8c5c0dcf45fe7cfb68a')
        r = BitReader(d, 0)
        r.raw(16)
        size = r.int_le()
        end_section = r.p + size * 8
        # R2010+ with maintenance > 3 or version > AC1027
        if self.version > 'AC1024' or (self.version >= 'AC1024' and self.maintenance > 3):
            r.int_le()
        flag_pos = 0
        text_pos = 0
        if True:  # R2007+
            flag_pos = r.p + r.int_le() - 1
            saved = r.p
            start, is_empty = set_position_by_flag(d, flag_pos)
            text_pos = start
            r.p = saved
            text = BitReader(d, text_pos)
            # BL 0x00, B flag
            r.bit_long()
            r.bits(1)
        while r.p < start:
            cls = {}
            cls['num'] = r.bit_short()
            cls['proxy'] = r.bit_short()
            # read variable text via text stream (BS len, UTF-16LE len<<1 bytes)
            for key in ('app', 'cpp', 'dxf'):
                if text.p >= len(d) * 8:
                    s = ''
                else:
                    n = text.bit_short()
                    if n == 0:
                        s = ''
                    else:
                        nbits = (n << 1) * 8
                        b = text.raw(n << 1)
                        s = b.decode('utf-16le', 'ignore').replace('\x00', '')
                cls[key] = s
            cls['zombie'] = r.bits(1)
            cls['itemclassid'] = r.bit_short()
            cls['count'] = r.bit_long()
            cls['dwgver'] = r.bit_long()
            cls['maint'] = r.bit_long()
            cls['unk1'] = r.bit_long()
            cls['unk2'] = r.bit_long()
            self.classes.append(cls)
        self.end_pos = r.p
        self.text_pos = text_pos
        self.flag_pos = flag_pos
        self.section_size = len(d)


class ObjHeader:
    pass


def parse_object_header(objs, off):
    """Parse common object header at offset `off` in AcDbObjects section."""
    size, i = read_modular_short_bytes(objs, off)
    if size <= 0:
        raise ValueError(f'bad size {size} at {off:#x}')
    handle_bits, i = read_modular_char_bytes(objs, i)
    r = BitReader(objs, i * 8)
    otype = r.object_type()
    handle = r.handle_ref(0)
    # EED：ACadSharp readExtendedData —— 循环 (BS size, app handle, size 字节数据) 直到 size==0
    eed_size = 0
    while True:
        sz = r.bit_short()
        if sz == 0:
            break
        r.handle_ref(0)                      # app handle（main 流）
        r.p += sz * 8                        # 跳过本块数据
        eed_size += sz
    eed = b''
    # R2004+: B (has XDictionary flag) then R2013+: B (has binary data)
    has_xdict = r.bits(1)  # 1 means NO xdictionary present (spec: "If 1, no XDictionary handle")
    has_binary = r.bits(1)
    end_data_byte = i + size
    end_crc = struct.unpack_from('<H', objs, end_data_byte)[0]
    calc = crc16_dwg(objs[off:end_data_byte])
    return dict(off=off, size=size, handle_bits=handle_bits, type=otype, handle=handle,
                eed_size=eed_size, has_xdict=has_xdict, has_binary=has_binary,
                header_end_bit=r.p, data_end=end_data_byte,
                handle_stream_start=i * 8 + size * 8 - handle_bits,
                crc_ok=(calc == end_crc), crc_stored=end_crc, crc_calc=calc)


FIXED = {
    1: 'TEXT', 2: 'ATTRIB', 3: 'ATTDEF', 4: 'BLOCK', 5: 'ENDBLK', 6: 'SEQEND',
    7: 'INSERT', 8: 'MINSERT', 0x0A: 'VERTEX_2D', 0x0B: 'VERTEX_3D',
    0x0C: 'VERTEX_MESH', 0x0D: 'VERTEX_PFACE', 0x0E: 'VERTEX_PFACE_FACE',
    0x0F: 'POLYLINE_2D', 0x10: 'POLYLINE_3D', 0x11: 'ARC', 0x12: 'CIRCLE',
    0x13: 'LINE', 0x14: 'DIMENSION_ORDINATE', 0x15: 'DIMENSION_LINEAR',
    0x16: 'DIMENSION_ALIGNED', 0x17: 'DIMENSION_ANG3PT', 0x18: 'DIMENSION_ANG2LN',
    0x19: 'DIMENSION_RADIUS', 0x1A: 'DIMENSION_DIAMETER', 0x1B: 'POINT',
    0x1C: '3DFACE', 0x1D: 'POLYLINE_PFACE', 0x1E: 'POLYLINE_MESH',
    0x1F: 'SOLID', 0x20: 'TRACE', 0x21: 'SHAPE', 0x22: 'VIEWPORT',
    0x23: 'ELLIPSE', 0x24: 'SPLINE', 0x25: 'REGION', 0x26: '3DSOLID',
    0x27: 'BODY', 0x28: 'RAY', 0x29: 'XLINE', 0x2A: 'DICTIONARY',
    0x2B: 'OLEFRAME', 0x2C: 'MTEXT', 0x2D: 'LEADER', 0x2E: 'TOLERANCE',
    0x2F: 'MLINE', 0x30: 'BLOCK_CONTROL', 0x31: 'BLOCK_HEADER',
    0x32: 'LAYER_CONTROL', 0x33: 'LAYER', 0x34: 'STYLE_CONTROL',
    0x35: 'STYLE', 0x38: 'LTYPE_CONTROL', 0x39: 'LTYPE', 0x3C: 'VIEW_CONTROL',
    0x3D: 'VIEW', 0x3E: 'UCS_CONTROL', 0x3F: 'UCS', 0x40: 'VPORT_CONTROL',
    0x41: 'VPORT', 0x42: 'APPID_CONTROL', 0x43: 'APPID',
    0x44: 'DIMSTYLE_CONTROL', 0x45: 'DIMSTYLE', 0x46: 'VP_ENT_HDR_CTRL',
    0x47: 'VP_ENT_HDR', 0x48: 'GROUP', 0x49: 'MLINESTYLE', 0x4A: 'OLE2FRAME',
    0x4C: 'LONG_TRANSACTION', 0x4D: 'LWPOLYLINE', 0x4E: 'HATCH',
    0x4F: 'XRECORD', 0x50: 'ACDBPLACEHOLDER', 0x51: 'VBA_PROJECT',
    0x52: 'LAYOUT', 0x1F2: 'ACAD_PROXY_ENTITY', 0x1F3: 'ACAD_PROXY_OBJECT',
}


if __name__ == '__main__':
    for f in sys.argv[1:]:
        w = Dwg(f)
        objs = w.read_section('AcDb:AcDbObjects')
        om = ObjectMap(w.read_section('AcDb:Handles'))
        print('=====', f, 'entries', len(om.entries), 'handles max', hex(om.entries[-1][0]))
        try:
            cl = Classes(w.read_section('AcDb:Classes'), w.version, w.f40 if w.version == 'AC1032' else w.maintenance)
            print('classes:', len(cl.classes), 'text_at', cl.text_pos, 'first3', cl.classes[:3])
        except Exception as e:
            print('classes ERR', repr(e))
        hdr_ok = 0
        hdr_bad = 0
        crc_ok = 0
        type_count = {}
        fails = []
        for h, off in om.entries:
            try:
                hd = parse_object_header(objs, off)
                if hd['handle'] == h:
                    hdr_ok += 1
                else:
                    hdr_bad += 1
                    if len(fails) < 5:
                        fails.append(('handle mismatch', hex(h), hex(hd['handle']), hex(off)))
                if hd['crc_ok']:
                    crc_ok += 1
                t = hd['type']
                name = FIXED.get(t, f'CLASS_{t}')
                type_count[name] = type_count.get(name, 0) + 1
            except Exception as e:
                hdr_bad += 1
                if len(fails) < 5:
                    fails.append(('exc', hex(h), hex(off), repr(e)))
        print(f'objects: entries={len(om.entries)} handle_ok={hdr_ok} bad={hdr_bad} crc_ok={crc_ok} fails={fails[:3]}')
        print('types:', sorted(type_count.items(), key=lambda kv: -kv[1])[:20])
