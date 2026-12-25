#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AC1032 标准 DWG 对象（AutoCAD 内置类）字段读取器。

实现依据：ACadSharp DwgObjectReader（对象级读取逻辑）与 DwgStreamReaderBase /
AC15 / AC18 / AC21 / AC24 的位流原语。仅覆盖本样本 TZ_native4.dwg 中出现的内置类。
验证方式：三流闭合（main 读位 == text_start 或 hs-1；text == text_start+size；
handle 余位只能是全 1 填充）。
"""
import sys, struct
sys.path.insert(0, '.')
from r2004_reader import Dwg
from dwg_objects import ObjectMap
from dwg_classes_objects import (parse_object_header, read_modular_short_bytes,
                                 read_modular_char_bytes)
from common_entity import BR, parse_entity_common
from t20_parse import get_text_stream, TextStream


def _short_le(r):
    b0 = r.byte(); b1 = r.byte()
    return b0 | (b1 << 8)


def _raw_double(r):
    b = bytes(r.byte() for _ in range(8))
    return struct.unpack('<d', b)[0]


class RD:
    """标准对象字段读取器（AC1032）。"""

    def __init__(self, objs, hd, r, hr, tx, ts, tsz):
        self.objs = objs; self.hd = hd
        self.r = r; self.hr = hr; self.tx = tx
        self.ts = ts; self.tsz = tsz

    # ---- main bit-stream primitives ----
    def bit(self):
        return self.r.bits(1)

    def byte(self):
        return self.r.byte()

    def short(self):
        return _short_le(self.r)

    def bshort(self):
        return self.r.bshort()

    def blong(self):
        return self.r.blong()

    def bll(self):
        n = self.r.bits(3)
        v = 0
        for i in range(n):
            v |= self.r.byte() << (i * 8)
        return v

    def bd(self):
        return self.r.bdouble()

    def rawd(self):
        return _raw_double(self.r)

    def raw2(self):
        return (self.rawd(), self.rawd())

    def b3(self):
        return (self.bd(), self.bd(), self.bd())

    def raw3(self):
        return (self.rawd(), self.rawd(), self.rawd())

    def bdd(self, defv):
        k = self.r.bits(2)
        if k == 0:
            return defv
        arr = bytearray(struct.pack('<d', float(defv)))
        if k == 1:
            for i in range(4):
                arr[i] = self.r.byte()
        elif k == 2:
            arr[4] = self.r.byte(); arr[5] = self.r.byte()
            for i in range(4):
                arr[i] = self.r.byte()
        else:
            return self.rawd()
        return struct.unpack('<d', bytes(arr))[0]

    def b2dd(self, defx, defy):
        return (self.bdd(defx), self.bdd(defy))

    def b3dd(self, p):
        return (self.bdd(p[0]), self.bdd(p[1]), self.bdd(p[2]))

    def bt(self):
        # ReadBitThickness: bit=1 -> 0.0 else BD
        return 0.0 if self.bit() else self.bd()

    def be(self):
        # ReadBitExtrusion: bit=1 -> 0,0,1 else 3BD
        return (0.0, 0.0, 1.0) if self.bit() else self.b3()

    def text(self):
        return self.tx.read_str()[0]

    def text_unicode(self):
        # ReadTextUnicode (AC21): short(LE) len chars, then len*2 bytes utf-16le
        n = self.short()
        if n == 0:
            return ''
        b = bytes(self.r.byte() for _ in range(n * 2))
        return b.decode('utf-16le', 'replace').replace('\x00', '')

    def handle(self, base=0):
        return self.hr.handle(base)

    def cmc(self):
        # ReadCmColor (AC18)
        ci = self.bshort()
        rgb = self.blong() & 0xFFFFFFFF
        arr = struct.pack('<I', rgb)
        color = None
        if rgb == 0xC0000000:
            color = 'BYLAYER'
        elif (rgb & 0xFF000000) == 0xC8000000:
            color = 'BYENTITY'
        elif rgb & 0x01000000:
            color = ('index', arr[0])
        else:
            color = ('rgb', arr[2], arr[1], arr[0])
        cid = self.byte()
        name = self.text() if (cid & 1) else None
        book = self.text() if (cid & 2) else None
        return {'index': ci, 'color': color, 'name': name, 'book': book}

    def en_color(self):
        # ReadEnColor (AC18)：返回 (color, transparency, isBookColor)
        size = self.bshort()
        if size == 0:
            return ('byblock', None, False)
        flags = size & 0xFF00
        flag = False
        color = ('index', size & 0x3FFF)
        if flags & 0x4000:
            color = ('byblock',); flag = True
        elif flags & 0x8000:
            v = self.blong()
            color = ('rgb', v & 0xFF, (v >> 8) & 0xFF, (v >> 16) & 0xFF)
        transp = None
        if flags & 0x2000:
            transp = self.blong()
        return color, transp, flag


# --------------------------------------------------------------------------
# 对象读取
# --------------------------------------------------------------------------
def _common_entity(objs, hd):
    c = parse_entity_common(objs, hd)
    return c


class Obj:
    def __init__(self, objs, hd, kind):
        self.objs = objs; self.hd = hd; self.kind = kind
        self.h = hd['handle']
        ts, tsz = get_text_stream(objs, hd)
        self.ts = ts; self.tsz = tsz
        if kind == 'entity':
            c = parse_entity_common(objs, hd)
            self.common = c
            r = BR(objs, c['data_end_bit'])
            hr = BR(objs, c['handle_pos'])
        else:
            # 非实体：AcDbObject 公共头
            r = BR(objs, hd['header_end_bit'] - 2)
            hr = BR(objs, hd['handle_stream_start'])
            self.common = {}
            self.common['owner'] = hr.handle(self.h)
            nr = r.blong(); self.common['nreact'] = nr
            self.common['reactors'] = [hr.handle(self.h) for _ in range(nr)]
            xm = r.bits(1); self.common['xd_missing'] = xm
            if not xm:
                self.common['xdict'] = hr.handle(self.h)
            self.common['has_ds'] = r.bits(1)
        self.tx = TextStream(objs, ts) if ts is not None else None
        self.rd = RD(objs, hd, r, hr, TextStream(objs, ts) if ts is not None else None, ts, tsz)

    # 闭合检查
    def closure(self):
        rd = self.rd
        main_end = rd.r.p
        exp_main = self.ts if self.ts is not None else self.hd['handle_stream_start'] - 1
        text_end = rd.tx.r.p if rd.tx is not None else None
        exp_text = (self.ts + self.tsz) if self.ts is not None else None
        hend = self.hd['handle_stream_start'] + self.hd['handle_bits']
        hp = rd.hr.p
        pad = None
        if hp <= hend:
            b = BR(self.objs, hp)
            pad = ''.join(str(b.bits(1)) for _ in range(hend - hp))
        else:
            pad = 'OVER:' + str(hp - hend)
        ok = (main_end == exp_main and (text_end == exp_text if self.ts is not None else True)
              and pad is not None and set(pad) <= {'1'})
        return ok, {'main_end': main_end, 'exp_main': exp_main,
                    'text_end': text_end, 'exp_text': exp_text,
                    'hp': hp, 'hend': hend, 'pad': pad}


# ---- 各类型 reader ----

def _common_text_data(rd):
    df = rd.byte()
    out = {'dataFlags': df}
    elev = 0.0
    if not df & 0x1:
        elev = rd.rawd()
    x, y = rd.raw2()
    out['insert'] = (x, y, elev)
    if not df & 0x2:
        out['align'] = rd.b2dd(x, y) + (elev,)
    out['normal'] = rd.be()
    out['thickness'] = rd.bt()
    if not df & 0x4:
        out['oblique'] = rd.rawd()
    if not df & 0x8:
        out['rotation'] = rd.rawd()
    out['height'] = rd.rawd()
    if not df & 0x10:
        out['width'] = rd.rawd()
    out['value'] = rd.text()
    if not df & 0x20:
        out['mirror'] = rd.bshort()
    if not df & 0x40:
        out['halign'] = rd.bshort()
    if not df & 0x80:
        out['valign'] = rd.bshort()
    out['style'] = hex(rd.handle())
    return out


def r_text(o):
    return _common_text_data(o.rd)


def r_attdef(o):
    rd = o.rd
    out = _common_text_data(rd)
    # readCommonAttData: version byte (R2010+), attributeType byte (R2018+)
    out['version'] = rd.byte()
    out['attType'] = rd.byte()
    if out['attType'] in (2, 4):  # MultiLine / ConstantMultiLine
        raise NotImplementedError('multiline attdef')
    out['tag'] = rd.text()
    out['length'] = rd.bshort()
    out['flags'] = rd.byte()
    out['locked'] = rd.bit()
    # readAttributeDefinition (R2010+)
    out['defVersion'] = rd.byte()
    out['prompt'] = rd.text()
    return out


def r_block(o):
    return {'name': o.rd.text()}


def r_endblk(o):
    return {}


def r_line(o):
    rd = o.rd
    zflag = rd.bit()
    sx = rd.rawd()
    ex = rd.bdd(sx)
    sy = rd.rawd()
    ey = rd.bdd(sy)
    sz = ez = 0.0
    if not zflag:
        sz = rd.rawd()
        ez = rd.bdd(sz)
    t = rd.bt()
    n = rd.be()
    return {'start': (sx, sy, sz), 'end': (ex, ey, ez), 'thickness': t, 'normal': n}


def r_point(o):
    rd = o.rd
    p = rd.b3()
    t = rd.bt()
    n = rd.be()
    rot = rd.bd()
    return {'pt': p, 'thickness': t, 'normal': n, 'rotation': rot}


def r_3dface(o):
    rd = o.rd
    noflags = rd.bit()
    zzero = rd.bit()
    x = rd.rawd(); y = rd.rawd()
    z = 0.0 if zzero else rd.rawd()
    p1 = (x, y, z)
    p2 = rd.b3dd(p1)
    p3 = rd.b3dd(p2)
    p4 = rd.b3dd(p3)
    flags = None
    if not noflags:
        flags = rd.bshort()
    return {'corners': [p1, p2, p3, p4], 'flags': flags}


def r_circle(o):
    rd = o.rd
    c = rd.b3()
    r = rd.bd()
    t = rd.bt()
    n = rd.be()
    return {'center': c, 'radius': r, 'thickness': t, 'normal': n}


def r_arc(o):
    rd = o.rd
    c = rd.b3()
    r = rd.bd()
    t = rd.bt()
    n = rd.be()
    sa = rd.bd(); ea = rd.bd()
    return {'center': c, 'radius': r, 'thickness': t, 'normal': n,
            'start': sa, 'end': ea}


def r_lwpolyline(o):
    rd = o.rd
    flags = rd.bshort()
    out = {'flags': flags}
    if flags & 0x4:
        out['constWidth'] = rd.bd()
    if flags & 0x8:
        out['elevation'] = rd.bd()
    if flags & 0x2:
        out['thickness'] = rd.bd()
    if flags & 0x1:
        out['normal'] = rd.b3()
    nv = rd.blong()
    nb = rd.blong() if (flags & 0x10) else 0
    nid = rd.blong() if (flags & 0x400) else 0
    nw = rd.blong() if (flags & 0x20) else 0
    pts = []
    if nv > 0:
        x, y = rd.raw2()
        pts.append([x, y, None, None, None, None])
        for i in range(1, nv):
            x, y = rd.b2dd(x, y)
            pts.append([x, y, None, None, None, None])
    for k in range(nb):
        pts[k][2] = rd.bd()
    for k in range(nid):
        pts[k][3] = rd.blong()
    for k in range(nw):
        pts[k][4] = rd.bd()
        pts[k][5] = rd.bd()
    out['n'] = {'v': nv, 'bulges': nb, 'ids': nid, 'widths': nw}
    out['points'] = pts
    return out


# ---------- 非实体 ----------

def r_dictionary(o):
    rd = o.rd
    n = rd.blong()
    out = {'nentries': n, 'cloning': rd.bshort(), 'hardOwner': rd.byte() > 0,
           'entries': []}
    for _ in range(n):
        name = rd.text()
        h = rd.handle()
        out['entries'].append((name, hex(h)))
    return out


def r_xrecord(o):
    rd = o.rd
    n = rd.blong()
    # ACadSharp: offset = ReadBitLong() + Position(字节位置)
    endbyte = (rd.r.p + 7) // 8 + n
    out = {'groups': []}
    while (rd.r.p + 7) // 8 < endbyte:
        code = _short_le(rd.r)
        g = ('code', code)
        out['groups'].append(g)
        v = _xrec_value(rd, code)
        out['groups'][-1] = (code, v)
    out['cloning'] = rd.bshort()
    # 末尾句柄引用，读到 size 边界
    size = o.hd['size']
    i = o.hd['off']
    _, i = read_modular_short_bytes(o.objs, i)
    _, i = read_modular_char_bytes(o.objs, i)
    initial = i * 8
    limit = initial + size * 8 - 7
    hs = []
    while rd.hr.p < limit:
        hs.append(hex(rd.handle()))
    out['tail_handles'] = hs
    return out


_GC = None


def _gc_type(code):
    if 0 <= code <= 4: return 'String'
    if code == 5: return 'Handle'
    if 6 <= code <= 9: return 'String'
    if 10 <= code <= 39: return 'Point3D'
    if 40 <= code <= 59: return 'Double'
    if 60 <= code <= 79: return 'Int16'
    if 90 <= code <= 99: return 'Int32'
    if code in (100, 101, 102): return 'String'
    if code == 105: return 'Handle'
    if 110 <= code <= 149: return 'Double'
    if 160 <= code <= 169: return 'Int64'
    if 170 <= code <= 179: return 'Int16'
    if 210 <= code <= 239: return 'Double'
    if 270 <= code <= 279: return 'Int16'
    if 280 <= code <= 289: return 'Byte'
    if 290 <= code <= 299: return 'Bool'
    if 300 <= code <= 309: return 'String'
    if 310 <= code <= 319: return 'Chunk'
    if 320 <= code <= 329: return 'Handle'
    if 330 <= code <= 369: return 'ObjectId'
    if 370 <= code <= 389: return 'Int16'
    if 390 <= code <= 399: return 'ObjectId'
    if 400 <= code <= 409: return 'Int16'
    if 410 <= code <= 419: return 'String'
    if 420 <= code <= 429: return 'Int32'
    if 430 <= code <= 439: return 'String'
    if 440 <= code <= 459: return 'Int32'
    if 460 <= code <= 469: return 'Double'
    if 470 <= code <= 479: return 'String'
    if 480 <= code <= 481: return 'Handle'
    if code == 999: return 'Comment'
    if 1000 <= code <= 1003: return 'ExtendedDataString'
    if code == 1004: return 'ExtendedDataChunk'
    if 1005 <= code <= 1009: return 'ExtendedDataHandle'
    if 1010 <= code <= 1059: return 'ExtendedDataDouble'
    if 1060 <= code <= 1070: return 'ExtendedDataInt16'
    if code == 1071: return 'ExtendedDataInt32'
    return 'None'


def _xrec_value(rd, code):
    t = _gc_type(code)
    if t in ('String', 'ExtendedDataString'):
        return rd.text_unicode()
    if t == 'Point3D':
        return (rd.rawd(), rd.rawd(), rd.rawd())
    if t in ('Double', 'ExtendedDataDouble'):
        return rd.rawd()
    if t == 'Byte':
        return rd.byte()
    if t in ('Int16', 'ExtendedDataInt16'):
        return rd.short()
    if t in ('Int32', 'ExtendedDataInt32'):
        return struct.unpack('<i', bytes(rd.byte() for _ in range(4)))[0]
    if t == 'Int64':
        return struct.unpack('<q', bytes(rd.byte() for _ in range(8)))[0]
    if t == 'Handle':
        hx = rd.text_unicode()
        try:
            return int(hx, 16)
        except Exception:
            return hx
    if t == 'Bool':
        return rd.byte() > 0
    if t in ('Chunk', 'ExtendedDataChunk'):
        n = rd.byte()
        return bytes(rd.byte() for _ in range(n))
    if t in ('ObjectId', 'ExtendedDataHandle'):
        return struct.unpack('<Q', bytes(rd.byte() for _ in range(8)))[0]
    if t in ('Comment', 'None'):
        return None
    return None


def r_doc_table(o):
    rd = o.rd
    n = rd.blong()
    hs = [hex(rd.handle()) for _ in range(n)]
    return {'nentries': n, 'entries': hs}


def r_block_control(o):
    d = r_doc_table(o)
    rd = o.rd
    d['model_space'] = hex(rd.handle())
    d['paper_space'] = hex(rd.handle())
    return d


def r_ltype_control(o):
    d = r_doc_table(o)
    d['bylayer'] = hex(o.rd.handle())
    d['byblock'] = hex(o.rd.handle())
    return d


def _xrefdep(rd):
    v = rd.bshort()
    return {'xrefindex': v, 'xdep': bool(v & 0x100)}


def r_layer(o):
    rd = o.rd
    d = {'name': rd.text()}
    d.update(_xrefdep(rd))
    values = rd.bshort()
    d['values'] = values
    d['color'] = rd.cmc()
    d['layerControl'] = hex(rd.handle())
    d['plotStyle'] = hex(rd.handle())
    d['material'] = hex(rd.handle())
    d['linetype'] = hex(rd.handle())
    d['unknown'] = hex(rd.handle())
    return d


def r_style(o):
    rd = o.rd
    d = {'name': rd.text()}
    d.update(_xrefdep(rd))
    d['isShape'] = rd.bit()
    d['vertical'] = rd.bit()
    d['height'] = rd.bd()
    d['width'] = rd.bd()
    d['oblique'] = rd.bd()
    d['mirror'] = rd.byte()
    d['lastHeight'] = rd.bd()
    d['font'] = rd.text()
    d['bigfont'] = rd.text()
    d['styleControl'] = hex(rd.handle())
    return d


def r_ltype(o):
    rd = o.rd
    d = {'name': rd.text()}
    d.update(_xrefdep(rd))
    d['desc'] = rd.text()
    d['totalLen'] = rd.bd()
    d['alignment'] = rd.byte()
    nd = rd.byte()
    d['ndashes'] = nd
    segs = []
    is_text = False
    for i in range(nd):
        seg = {}
        seg['length'] = rd.bd()
        seg['shape'] = rd.bshort()
        seg['offset'] = rd.raw2()
        seg['scale'] = rd.bd()
        seg['rotation'] = rd.bd()
        seg['flags'] = rd.bshort()
        if seg['flags'] & 2:
            is_text = True
        segs.append(seg)
    if is_text:
        rd.r.byte(); rd.r.byte()  # placeholder: textarea 512 bytes not expected? keep exact below
    d['segs'] = segs
    d['ltypeControl'] = hex(rd.handle())
    d['styles'] = [hex(rd.handle()) for _ in range(nd)]
    return d


def r_view(o):
    rd = o.rd
    d = {'name': rd.text()}
    d.update(_xrefdep(rd))
    d['height'] = rd.bd()
    d['width'] = rd.bd()
    d['center'] = rd.raw2()
    d['target'] = rd.b3()
    d['direction'] = rd.b3()
    d['angle'] = rd.bd()
    d['lens'] = rd.bd()
    d['frontClip'] = rd.bd()
    d['backClip'] = rd.bd()
    vm = [rd.bit() for _ in range(4)]
    d['viewmode'] = vm
    d['renderMode'] = rd.byte()
    # R2007+
    d['useDefaultLights'] = rd.bit()
    d['defaultLighting'] = rd.byte()
    d['brightness'] = rd.bd()
    d['contrast'] = rd.bd()
    d['ambientColor'] = rd.cmc()
    d['pspace'] = rd.bit()
    d['ucsAssociated'] = rd.bit()
    if d['ucsAssociated']:
        d['ucsOrigin'] = rd.b3()
        d['ucsX'] = rd.b3()
        d['ucsY'] = rd.b3()
        d['ucsElev'] = rd.bd()
        d['ucsOrtho'] = rd.bshort()
    d['viewControl'] = hex(rd.handle())
    d['plottable'] = rd.bit()
    d['background'] = hex(rd.handle())
    d['visualStyle'] = hex(rd.handle())
    d['sun'] = hex(rd.handle())
    if d['ucsAssociated']:
        d['ucsHandle'] = hex(rd.handle())
        d['namedUcs'] = hex(rd.handle())
    d['liveSection'] = hex(rd.handle())
    return d


def r_vport(o):
    rd = o.rd
    d = {'name': rd.text()}
    d.update(_xrefdep(rd))
    d['viewHeight'] = rd.bd()
    d['aspect'] = rd.bd()
    d['center'] = rd.raw2()
    d['target'] = rd.b3()
    d['direction'] = rd.b3()
    d['twist'] = rd.bd()
    d['lens'] = rd.bd()
    d['frontClip'] = rd.bd()
    d['backClip'] = rd.bd()
    d['viewmode'] = [rd.bit() for _ in range(4)]
    d['renderMode'] = rd.byte()
    d['useDefaultLights'] = rd.bit()
    d['defaultLighting'] = rd.byte()
    d['brightness'] = rd.bd()
    d['contrast'] = rd.bd()
    d['ambientColor'] = rd.cmc()
    d['bottomLeft'] = rd.raw2()
    d['topRight'] = rd.raw2()
    d['ucsfollow'] = rd.bit()
    d['circleZoom'] = rd.bshort()
    rd.bit()
    rd.bit(); rd.bit()
    d['gridOn'] = rd.bit()
    d['gridSpacing'] = rd.raw2()
    d['snapOn'] = rd.bit()
    d['isoSnap'] = rd.bit()
    d['isoPair'] = rd.bshort()
    d['snapRot'] = rd.bd()
    d['snapBase'] = rd.raw2()
    d['snapSpacing'] = rd.raw2()
    rd.bit()
    d['ucsPerViewport'] = rd.bit()
    d['ucsOrigin'] = rd.b3()
    d['ucsX'] = rd.b3()
    d['ucsY'] = rd.b3()
    d['ucsElev'] = rd.bd()
    d['ucsOrtho'] = rd.bshort()
    d['gridFlags'] = rd.bshort()
    d['minorGrid'] = rd.bshort()
    d['vportControl'] = hex(rd.handle())
    d['background'] = hex(rd.handle())
    d['visualStyle'] = hex(rd.handle())
    d['sun'] = hex(rd.handle())
    d['namedUcs'] = hex(rd.handle())
    d['baseUcs'] = hex(rd.handle())
    return d


def r_appid(o):
    rd = o.rd
    d = {'name': rd.text()}
    d.update(_xrefdep(rd))
    d['unknown71'] = rd.byte()
    d['block'] = hex(rd.handle())
    return d


def r_group(o):
    rd = o.rd
    d = {'desc': rd.text()}
    d['unnamed'] = rd.bshort() > 0
    d['selectable'] = rd.bshort() > 0
    n = rd.blong()
    d['handles'] = [hex(rd.handle()) for _ in range(n)]
    return d


def r_mlinestyle(o):
    rd = o.rd
    d = {'name': rd.text(), 'desc': rd.text()}
    d['flags'] = rd.bshort()
    d['fillColor'] = rd.cmc()
    d['startAngle'] = rd.bd()
    d['endAngle'] = rd.bd()
    n = rd.byte()
    els = []
    for i in range(n):
        e = {'offset': rd.bd(), 'color': rd.cmc()}
        e['linetype'] = hex(rd.handle())   # R2018+: hard pointer
        els.append(e)
    d['elements'] = els
    return d


def r_placeholder(o):
    return {}


def r_block_header(o):
    rd = o.rd
    d = {'name': rd.text()}
    d.update(_xrefdep(rd))
    d['anon'] = rd.bit()
    d['hasatts'] = rd.bit()
    d['isxref'] = rd.bit()
    d['xrefoverlay'] = rd.bit()
    d['loaded'] = rd.bit()
    nowned = 0
    if not (d['isxref'] or d['xrefoverlay']):
        nowned = rd.blong()
    d['owned'] = nowned
    d['base'] = rd.b3()
    d['xrefPath'] = rd.text()
    ic = 0
    while True:
        b = rd.byte()
        if b == 0:
            break
        ic += 1
    d['insertCount'] = ic
    d['comments'] = rd.text()
    n = rd.blong()
    d['preview'] = n
    for _ in range(n):
        rd.byte()
    d['units'] = rd.bshort()
    d['explodable'] = rd.bit()
    d['canScale'] = rd.byte() > 0
    d['null_h'] = hex(rd.handle())
    d['beginBlock'] = hex(rd.handle())
    d['ownedHandles'] = [hex(rd.handle()) for _ in range(nowned)]
    d['endBlock'] = hex(rd.handle())
    d['insertHandles'] = [hex(rd.handle()) for _ in range(ic)]
    d['layout'] = hex(rd.handle())
    return d


def r_dimstyle(o):
    rd = o.rd
    d = {'name': rd.text()}
    d.update(_xrefdep(rd))
    # R2000+ 分支（AC1032）
    d['postFix'] = rd.text()
    d['altSuffix'] = rd.text()
    names = ['scaleFactor', 'arrowSize', 'extLineOffset', 'dimLineIncrement',
             'extLineExt', 'rounding', 'dimLineExt', 'plusTol', 'minusTol',
             'fixedExtLen', 'jogAngle']
    for i, nm in enumerate(names[:9]):
        d[nm] = rd.bd()
    # R2007+: fixedExtLen, jogAngle
    d['fixedExtLen'] = rd.bd()
    d['jogAngle'] = rd.bd()
    d['textFillMode'] = rd.bshort()
    d['textFillColor'] = rd.cmc()
    # R2000+: bits + bshorts
    d['generateTol'] = rd.bit()
    d['limitsGen'] = rd.bit()
    d['textInsideH'] = rd.bit()
    d['textOutsideH'] = rd.bit()
    d['suppressExt1'] = rd.bit()
    d['suppressExt2'] = rd.bit()
    d['textVertAlign'] = rd.bshort()
    d['zeroHandling'] = rd.bshort()
    d['angularZero'] = rd.bshort()
    d['arcLengthSymPos'] = rd.bshort()   # R2007+
    for nm in ('textHeight', 'centerMarkSize', 'tickSize', 'altUnitScale',
               'linearScale', 'textVertPos', 'tolScale', 'dimGap',
               'altUnitRound'):
        d[nm] = rd.bd()
    d['altUnitDim'] = rd.bit()
    d['altUnitDec'] = rd.bshort()
    d['textOutsideExt'] = rd.bit()
    d['separateArrows'] = rd.bit()
    d['textInsideExt'] = rd.bit()
    d['suppressOutsideExt'] = rd.bit()
    d['dimLineColor'] = rd.cmc()
    d['extLineColor'] = rd.cmc()
    d['textColor'] = rd.cmc()
    d['angularDec'] = rd.bshort()
    for nm in ('decimalPlaces', 'tolDecimalPlaces', 'altUnitFormat',
               'altTolDecimal', 'angularUnit', 'fractionFormat',
               'linearUnit', 'decimalSep', 'textMove', 'textHorizAlign'):
        d[nm] = rd.bshort()
    d['suppressDim1'] = rd.bit()
    d['suppressDim2'] = rd.bit()
    for nm in ('tolAlign', 'tolZero', 'altZero', 'altTolZero'):
        d[nm] = rd.bshort()
    d['cursorUpdate'] = rd.bit()
    d['dimFit'] = rd.bshort()
    d['extLenFixed'] = rd.bit()
    # R2010+
    d['textDirection'] = rd.bit()
    d['altMzf'] = rd.bd()
    d['altMzs'] = rd.text()
    d['mzf'] = rd.bd()
    d['mzs'] = rd.text()
    d['dimLineWeight'] = rd.bshort()
    d['extLineWeight'] = rd.bshort()
    rd.bit()  # unknown B 70
    d['block'] = hex(rd.handle())
    d['textStyle'] = hex(rd.handle())
    d['ldrBlock'] = hex(rd.handle())
    d['dimBlk'] = hex(rd.handle())
    d['dimBlk1'] = hex(rd.handle())
    d['dimBlk2'] = hex(rd.handle())
    d['dimLtype'] = hex(rd.handle())
    d['dimLtex1'] = hex(rd.handle())
    d['dimLtex2'] = hex(rd.handle())
    return d


def _plot_settings(rd):
    d = {}
    d['pageName'] = rd.text()
    d['printer'] = rd.text()
    d['flags'] = rd.bshort()
    d['margin'] = [rd.bd() for _ in range(4)]
    d['paperW'] = rd.bd(); d['paperH'] = rd.bd()
    d['paperSize'] = rd.text()
    d['originX'] = rd.bd(); d['originY'] = rd.bd()
    d['paperUnits'] = rd.bshort()
    d['rotation'] = rd.bshort()
    d['plotType'] = rd.bshort()
    d['winLLx'] = rd.bd(); d['winLLy'] = rd.bd()
    d['winURx'] = rd.bd(); d['winURy'] = rd.bd()
    d['numScale'] = rd.bd(); d['denScale'] = rd.bd()
    d['styleSheet'] = rd.text()
    d['scaledFit'] = rd.bshort()
    d['stdScale'] = rd.bd()
    d['paperImageOrigin'] = rd.raw2() if False else (rd.bd(), rd.bd())
    d['shadePlotMode'] = rd.bshort()
    d['shadeRes'] = rd.bshort()
    d['shadeDPI'] = rd.bshort()
    d['plotViewHandle'] = hex(rd.handle())
    d['visualStyle'] = hex(rd.handle())   # R2007+
    return d


def r_layout(o):
    rd = o.rd
    d = {'plot': _plot_settings(rd)}
    d['name'] = rd.text()
    d['tabOrder'] = rd.blong()
    d['layoutFlags'] = rd.bshort()
    d['origin'] = rd.b3()
    d['minLimits'] = rd.raw2()
    d['maxLimits'] = rd.raw2()
    d['insBase'] = rd.b3()
    d['xaxis'] = rd.b3()
    d['yaxis'] = rd.b3()
    d['elevation'] = rd.bd()
    d['ucsOrtho'] = rd.bshort()
    d['minExt'] = rd.b3()
    d['maxExt'] = rd.b3()
    n = rd.blong()
    d['nViewports'] = n
    d['paperSpaceBlock'] = hex(rd.handle())
    d['activeViewport'] = hex(rd.handle())
    d['baseUcs'] = hex(rd.handle())
    d['namedUcs'] = hex(rd.handle())
    d['viewports'] = [hex(rd.handle()) for _ in range(n)]
    return d



def r_dict_wdefault(o):
    d = r_dictionary(o)
    d['defaultEntry'] = hex(o.rd.handle())
    return d


def r_dictvar(o):
    return {'intval': o.rd.byte(), 'value': o.rd.text()}


def r_scale(o):
    rd = o.rd
    return {'unknown70': rd.bshort(), 'name': rd.text(),
            'paperUnits': rd.bd(), 'drawingUnits': rd.bd(),
            'isUnitScale': rd.bit()}


def r_wipeoutvars(o):
    return {'displayFrame': o.rd.bshort() != 0}


def r_sortents(o):
    rd = o.rd
    d = {'blockOwner': hex(rd.handle())}
    n = rd.blong()
    d['nentries'] = n
    vals = []
    for _ in range(n):
        sh = rd.r.handle(0)
        eh = rd.handle()
        vals.append((hex(sh), hex(eh)))
    d['values'] = vals
    return d


def _rv(rd, fn):
    v = fn()
    if True:  # R2010Plus
        rd.bshort()
    return v


def r_visualstyle(o):
    rd = o.rd
    d = {}
    d['description'] = rd.text()
    d['type'] = rd.blong()
    rd.bshort(); rd.bit()
    d['faceLightingModel'] = _rv(rd, rd.blong)
    d['faceLightingQuality'] = _rv(rd, rd.blong)
    d['faceColorMode'] = _rv(rd, rd.blong)
    d['faceModifiers'] = _rv(rd, rd.blong)
    d['faceSpecularLevel'] = _rv(rd, rd.bd)
    d['faceOpacityLevel'] = _rv(rd, rd.bd)
    d['faceStyleMonoColor'] = _rv(rd, rd.cmc)
    d['edgeStyleModel'] = _rv(rd, rd.blong)
    d['edgeStyle'] = _rv(rd, rd.blong)
    d['edgeIntersectionColor'] = _rv(rd, rd.cmc)
    d['edgeObscuredColor'] = _rv(rd, rd.cmc)
    d['edgeObscuredLineType'] = _rv(rd, rd.blong)
    d['edgeIntersectionLineType'] = _rv(rd, rd.blong)
    d['edgeCreaseAngle'] = _rv(rd, rd.bd)
    d['edgeModifiers'] = _rv(rd, rd.blong)
    d['edgeColor'] = _rv(rd, rd.cmc)
    d['opacityLevel'] = _rv(rd, rd.bd)
    d['edgeWidth'] = _rv(rd, rd.blong)
    d['edgeOverhang'] = _rv(rd, rd.blong)
    d['edgeJitter'] = _rv(rd, rd.blong)
    d['edgeSilhouetteColor'] = _rv(rd, rd.cmc)
    d['edgeSilhouetteWidth'] = _rv(rd, rd.blong)
    d['haloGap'] = _rv(rd, rd.blong)
    d['edgeIsolineCount'] = _rv(rd, rd.blong)
    d['precisionFlag'] = _rv(rd, rd.bit)
    d['displaySettings'] = _rv(rd, rd.blong)
    d['brightness'] = _rv(rd, rd.blong)
    d['shadowType'] = _rv(rd, rd.blong)
    if True:  # R2013Plus
        for nm in ('drawOrderEnabled', 'viewportTransparencyEnabled',
                   'lightingEnabled', 'posterEffectEnabled', 'monoEffectEnabled',
                   'blurEffectEnabled', 'pencilEffectEnabled', 'bloomEffectEnabled',
                   'pastelEffectEnabled'):
            d[nm] = _rv(rd, rd.bit)
        d['blurAmount'] = _rv(rd, rd.blong)
        d['pencilAngle'] = _rv(rd, rd.bd)
        d['pencilScale'] = _rv(rd, rd.bd)
        d['pencilPattern'] = _rv(rd, rd.blong)
        d['pencilColor'] = _rv(rd, rd.cmc)
        d['bloomThreshold'] = _rv(rd, rd.blong)
        d['bloomRadius'] = _rv(rd, rd.blong)
        d['tintColor'] = _rv(rd, rd.cmc)
        d['faceAdjustmentEnabled'] = _rv(rd, rd.bit)
        d['postContrast'] = _rv(rd, rd.blong)
        d['postBrightness'] = _rv(rd, rd.blong)
        d['postPower'] = _rv(rd, rd.blong)
        d['tintEffectEnabled'] = _rv(rd, rd.bit)
        d['bloomIntensity'] = _rv(rd, rd.blong)
        d['color'] = _rv(rd, rd.cmc)
        d['transparency'] = _rv(rd, rd.bd)
        d['edgeWiggleAmount'] = _rv(rd, rd.blong)
        d['edgeTexturePath'] = _rv(rd, rd.text)
        d['depthOfFieldEnabled'] = _rv(rd, rd.bit)
        d['focusDistance'] = _rv(rd, rd.bd)
        d['focusWidth'] = _rv(rd, rd.bd)
    return d


def _matrix4(rd):
    return tuple(rd.bd() for _ in range(16))


def _mat_map(rd, d, prefix, bmap, bproj, btile, bauto, bmat, bsrc, bsname):
    d[prefix + 'Method'] = rd.byte()
    d[prefix + 'Factor'] = rd.bd()
    if d[prefix + 'Method'] == 1:  # Override
        d[prefix + 'Color'] = rd.blong()
    d[prefix + 'Blend'] = rd.bd()
    d[prefix + 'Proj'] = rd.byte()
    d[prefix + 'Tile'] = rd.byte()
    d[prefix + 'Auto'] = rd.byte()
    d[prefix + 'Matrix'] = _matrix4(rd)
    src = rd.byte()
    d[prefix + 'Source'] = src
    if src == 1:  # UseImageFile
        d[prefix + 'File'] = rd.text()


def r_material(o):
    rd = o.rd
    d = {}
    d['name'] = rd.text()
    d['desc'] = rd.text()
    # ambient (no blend)
    d['ambientMethod'] = rd.byte()
    d['ambientFactor'] = rd.bd()
    if d['ambientMethod'] == 1:
        d['ambientColor'] = rd.blong()
    # diffuse
    d['diffuseMethod'] = rd.byte()
    d['diffuseFactor'] = rd.bd()
    if d['diffuseMethod'] == 1:
        d['diffuseColor'] = rd.blong()
    d['diffuseBlend'] = rd.bd()
    d['diffuseProj'] = rd.byte(); d['diffuseTile'] = rd.byte(); d['diffuseAuto'] = rd.byte()
    d['diffuseMatrix'] = _matrix4(rd)
    src = rd.byte(); d['diffuseSource'] = src
    if src == 1:
        d['diffuseFile'] = rd.text()
    # specular
    d['specularMethod'] = rd.byte()
    d['specularFactor'] = rd.bd()
    if d['specularMethod'] == 1:
        d['specularColor'] = rd.blong()
    d['specularBlend'] = rd.bd()
    d['specularProj'] = rd.byte(); d['specularTile'] = rd.byte(); d['specularAuto'] = rd.byte()
    d['specularMatrix'] = _matrix4(rd)
    src = rd.byte(); d['specularSource'] = src
    if src == 1:
        d['specularFile'] = rd.text()
    d['specularGloss'] = rd.bd()
    # reflection
    d['reflectionBlend'] = rd.bd()
    d['reflectionProj'] = rd.byte(); d['reflectionTile'] = rd.byte(); d['reflectionAuto'] = rd.byte()
    d['reflectionMatrix'] = _matrix4(rd)
    src = rd.byte(); d['reflectionSource'] = src
    if src == 1:
        d['reflectionFile'] = rd.text()
    d['opacity'] = rd.bd()
    # opacity map
    d['opacityBlend'] = rd.bd()
    d['opacityProj'] = rd.byte(); d['opacityTile'] = rd.byte(); d['opacityAuto'] = rd.byte()
    d['opacityMatrix'] = _matrix4(rd)
    src = rd.byte(); d['opacitySource'] = src
    if src == 1:
        d['opacityFile'] = rd.text()
    # bump
    d['bumpBlend'] = rd.bd()
    d['bumpProj'] = rd.byte(); d['bumpTile'] = rd.byte(); d['bumpAuto'] = rd.byte()
    d['bumpMatrix'] = _matrix4(rd)
    src = rd.byte(); d['bumpSource'] = src
    if src == 1:
        d['bumpFile'] = rd.text()
    d['refractionIndex'] = rd.bd()
    # refraction map
    d['refractionBlend'] = rd.bd()
    d['refractionProj'] = rd.byte(); d['refractionTile'] = rd.byte(); d['refractionAuto'] = rd.byte()
    d['refractionMatrix'] = _matrix4(rd)
    src = rd.byte(); d['refractionSource'] = src
    if src == 1:
        d['refractionFile'] = rd.text()
    # R2007+ tail
    d['translucence'] = rd.bd()
    d['selfIllumination'] = rd.bd()
    d['reflectivity'] = rd.bd()
    d['illuminationModel'] = rd.blong()
    d['channelFlags'] = rd.blong()
    d['mode'] = rd.blong()
    return d


def r_mleaderstyle(o):
    rd = o.rd
    d = {}
    d['version'] = rd.bshort()
    d['contentType'] = rd.bshort()
    d['multiLeaderDrawOrder'] = rd.bshort()
    d['leaderDrawOrder'] = rd.bshort()
    d['maxLeaderSegmentsPoints'] = rd.blong()
    d['firstSegmentAngle'] = rd.bd()
    d['secondSegmentAngle'] = rd.bd()
    d['pathType'] = rd.bshort()
    d['lineColor'] = rd.cmc()
    d['leaderLineType'] = hex(rd.handle())
    d['leaderLineWeight'] = rd.blong()
    d['enableLanding'] = rd.bit()
    d['landingGap'] = rd.bd()
    d['enableDogleg'] = rd.bit()
    d['landingDistance'] = rd.bd()
    d['description'] = rd.text()
    d['arrowhead'] = hex(rd.handle())
    d['arrowheadSize'] = rd.bd()
    d['defaultTextContents'] = rd.text()
    d['mtextStyle'] = hex(rd.handle())
    d['textLeftAttachment'] = rd.bshort()
    d['textRightAttachment'] = rd.bshort()
    d['textAngle'] = rd.bshort()
    d['textAlignment'] = rd.bshort()
    d['textColor'] = rd.cmc()
    d['textHeight'] = rd.bd()
    d['textFrame'] = rd.bit()
    d['textAlignAlwaysLeft'] = rd.bit()
    d['alignSpace'] = rd.bd()
    d['blockContent'] = hex(rd.handle())
    d['blockContentColor'] = rd.cmc()
    d['blockContentScale'] = rd.b3()
    d['enableBlockContentScale'] = rd.bit()
    d['blockContentRotation'] = rd.bd()
    d['enableBlockContentRotation'] = rd.bit()
    d['blockContentConnection'] = rd.bshort()
    d['scaleFactor'] = rd.bd()
    d['overwritePropertyValue'] = rd.bit()
    d['isAnnotative'] = rd.bit()
    d['breakGapSize'] = rd.bd()
    d['textAttachmentDirection'] = rd.bshort()
    d['textBottomAttachment'] = rd.bshort()
    d['textTopAttachment'] = rd.bshort()
    d['unknown298'] = rd.bit()
    return d


def _read_border(rd):
    b = {}
    b['propertyOverrideFlags'] = rd.blong()
    b['type'] = rd.blong()
    b['color'] = rd.cmc()
    b['lineWeight'] = rd.blong()
    b['linetype'] = hex(rd.handle())
    b['isInvisible'] = (rd.blong() == 1)
    b['doubleLineSpacing'] = rd.bd()
    return b


def _read_cell_style(rd):
    cs = {'type': rd.blong()}
    cs['hasData'] = rd.bshort() != 0
    if not cs['hasData']:
        return cs
    cs['propertyOverrideFlags'] = rd.blong()
    cs['tableCellStylePropertyFlags'] = rd.blong()
    cs['bgColor'] = rd.cmc()
    cs['contentLayoutFlags'] = rd.blong()
    # readCellContentFormat —— 若样本走到这里会抛错，便于发现
    cs['contentFormat'] = _read_cell_content_format(rd)
    cs['marginOverrideFlags'] = rd.bshort()
    if cs['marginOverrideFlags'] & 1:
        cs['margins'] = [rd.bd() for _ in range(6)]
    nb = rd.blong()
    cs['nBorders'] = nb
    bs = []
    for _ in range(nb):
        ef = rd.blong()
        bs.append((ef, _read_border(rd)))
    cs['borders'] = bs
    return cs


def _read_cell_content_format(rd):
    f = {}
    f['propertyOverrideFlags'] = rd.blong()
    f['propertyFlags'] = rd.blong()
    f['valueDataType'] = rd.blong()
    f['valueUnitType'] = rd.blong()
    f['valueFormatString'] = rd.text()
    f['rotation'] = rd.bd()
    f['scale'] = rd.bd()
    f['alignment'] = rd.blong()
    f['color'] = rd.cmc()
    f['textStyle'] = hex(rd.handle())
    f['textHeight'] = rd.bd()
    return f


def r_tablestyle(o):
    rd = o.rd
    d = {}
    d['rc'] = rd.byte()
    d['description'] = rd.text()
    d['bl1'] = rd.blong()
    d['bl2'] = rd.blong()
    d['h'] = hex(rd.handle())
    d['tableCellStyle'] = _read_cell_style(rd)
    d['tableCellStyleId'] = rd.blong()
    d['tableCellStyleClass'] = rd.blong()
    d['tableCellStyleName'] = rd.text()
    n = rd.blong()
    d['nCellStyles'] = n
    cs = []
    for _ in range(n):
        idx = rd.blong()
        st = _read_cell_style(rd)
        sid = rd.blong()
        scls = rd.blong()
        nm = rd.text()
        cs.append({'index': idx, 'style': st, 'id': sid, 'class': scls, 'name': nm})
    d['cellStyles'] = cs
    return d

# 类型表：type -> (kind, fn)
TYPES = {
    1: ('entity', r_text),
    3: ('entity', r_attdef),
    4: ('entity', r_block),
    5: ('entity', r_endblk),
    17: ('entity', r_arc),
    18: ('entity', r_circle),
    19: ('entity', r_line),
    27: ('entity', r_point),
    28: ('entity', r_3dface),
    42: ('nonentity', r_dictionary),
    48: ('nonentity', r_block_control),
    49: ('nonentity', r_block_header),
    50: ('nonentity', r_doc_table),
    51: ('nonentity', r_layer),
    52: ('nonentity', r_doc_table),
    53: ('nonentity', r_style),
    56: ('nonentity', r_ltype_control),
    57: ('nonentity', r_ltype),
    60: ('nonentity', r_doc_table),   # VIEW_CONTROL
    62: ('nonentity', r_doc_table),   # UCS_CONTROL
    64: ('nonentity', r_doc_table),   # VPORT_CONTROL
    65: ('nonentity', r_vport),
    66: ('nonentity', r_doc_table),   # APPID_CONTROL
    67: ('nonentity', r_appid),
    68: ('nonentity', 'dimstyle_ctrl'),
    69: ('nonentity', r_dimstyle),
    72: ('nonentity', r_group),
    73: ('nonentity', r_mlinestyle),
    77: ('entity', r_lwpolyline),
    79: ('nonentity', r_xrecord),
    80: ('nonentity', r_placeholder),
    82: ('nonentity', r_layout),
    500: ('nonentity', r_dict_wdefault),
    503: ('nonentity', r_dictvar),
    504: ('nonentity', r_tablestyle),
    505: ('nonentity', r_material),
    506: ('nonentity', r_visualstyle),
    515: ('nonentity', r_mleaderstyle),
    514: ('nonentity', r_scale),
    516: ('nonentity', r_wipeoutvars),
    521: ('nonentity', r_sortents),
}


def parse_std(objs, hd):
    t = hd['type']
    if t not in TYPES:
        raise KeyError('type %d not supported' % t)
    kind, fn = TYPES[t]
    o = Obj(objs, hd, kind)
    if fn == 'dimstyle_ctrl':
        fields = r_doc_table(o)
        n = o.rd.byte()
        fields['extraCount'] = n
        fields['extraHandles'] = [hex(o.rd.handle()) for _ in range(n)]
    else:
        fields = fn(o)
    ok, info = o.closure()
    return {'handle': hex(hd['handle']), 'type': t, 'kind': kind,
            'closed': ok, 'info': info, 'fields': fields}





# --------------------------------------------------------------------------
# 518 AcDbSectionViewStyle / 519 AcDbDetailViewStyle
# 字段顺序照 LibreDWG test/unit-testing/sectionviewstyle.c / detailviewstyle.c
# --------------------------------------------------------------------------
def r_sectionviewstyle(o):
    # LibreDWG src/dwg2.spec: DWG_OBJECT (SECTIONVIEWSTYLE)
    rd = o.rd; h = o.h; d = {}
    d['mdocClassVersion'] = rd.bshort()
    d['desc'] = rd.text()
    d['isModifiedForRecompute'] = rd.bit()
    d['displayName'] = rd.text()
    d['viewstyleFlags'] = rd.blong()
    d['classVersion'] = rd.bshort()
    d['flags'] = rd.blong()
    d['identifierStyle'] = hex(rd.handle(h))
    d['identifierColor'] = rd.cmc()
    d['identifierHeight'] = rd.bd()
    d['arrowStartSymbol'] = hex(rd.handle(h))
    d['arrowEndSymbol'] = hex(rd.handle(h))
    d['arrowSymbolColor'] = rd.cmc()
    d['arrowSymbolSize'] = rd.bd()
    d['identifierExcludeCharacters'] = rd.text()
    d['arrowSymbolExtensionLength'] = rd.bd()
    d['planeLtype'] = hex(rd.handle(h))
    d['planeLineWeight'] = rd.blong()
    d['planeLineColor'] = rd.cmc()
    d['bendLtype'] = hex(rd.handle(h))
    d['bendLineWeight'] = rd.blong()
    d['bendLineColor'] = rd.cmc()
    d['bendLineLength'] = rd.bd()
    d['endLineLength'] = rd.bd()
    d['viewLabelTextStyle'] = hex(rd.handle(h))
    d['viewLabelTextColor'] = rd.cmc()
    d['viewLabelTextHeight'] = rd.bd()
    d['viewLabelAttachment'] = rd.blong()
    d['viewLabelOffset'] = rd.bd()
    d['viewLabelAlignment'] = rd.blong()
    d['viewLabelPattern'] = rd.text()
    d['hatchColor'] = rd.cmc()
    d['hatchBgColor'] = rd.cmc()
    d['hatchPattern'] = rd.text()
    d['hatchScale'] = rd.bd()
    d['hatchTransparency'] = rd.blong()
    d['unknownB1'] = rd.bit()
    d['unknownB2'] = rd.bit()
    d['identifierPosition'] = rd.blong()
    d['identifierOffset'] = rd.bd()
    d['arrowPosition'] = rd.blong()
    d['endLineOvershoot'] = rd.bd()
    n = rd.blong()
    d['nHatchAngles'] = n
    d['hatchAngles'] = [rd.bd() for _ in range(n)]
    return d


def r_detailviewstyle(o):
    # LibreDWG src/dwg2.spec: DWG_OBJECT (DETAILVIEWSTYLE)
    rd = o.rd; h = o.h; d = {}
    d['mdocClassVersion'] = rd.bshort()
    d['desc'] = rd.text()
    d['isModifiedForRecompute'] = rd.bit()
    d['displayName'] = rd.text()
    d['viewstyleFlags'] = rd.blong()
    d['classVersion'] = rd.bshort()
    d['flags'] = rd.blong()
    d['identifierStyle'] = hex(rd.handle(h))
    d['identifierColor'] = rd.cmc()
    d['identifierHeight'] = rd.bd()
    d['identifierExcludeCharacters'] = rd.text()
    d['identifierOffset'] = rd.bd()
    d['identifierPlacement'] = rd.byte()
    d['arrowSymbol'] = hex(rd.handle(h))
    d['arrowSymbolColor'] = rd.cmc()
    d['arrowSymbolSize'] = rd.bd()
    d['boundaryLtype'] = hex(rd.handle(h))
    d['boundaryLineWeight'] = rd.blong()
    d['boundaryLineColor'] = rd.cmc()
    d['viewLabelTextStyle'] = hex(rd.handle(h))
    d['viewLabelTextColor'] = rd.cmc()
    d['viewLabelTextHeight'] = rd.bd()
    d['viewLabelAttachment'] = rd.blong()
    d['viewLabelOffset'] = rd.bd()
    d['viewLabelAlignment'] = rd.blong()
    d['viewLabelPattern'] = rd.text()
    d['connectionLtype'] = hex(rd.handle(h))
    d['connectionLineWeight'] = rd.blong()
    d['connectionLineColor'] = rd.cmc()
    d['borderlineLtype'] = hex(rd.handle(h))
    d['borderlineLineWeight'] = rd.blong()
    d['borderlineColor'] = rd.cmc()
    d['modelEdge'] = rd.byte()
    return d

TYPES[518] = ('nonentity', r_sectionviewstyle)
TYPES[519] = ('nonentity', r_detailviewstyle)


if __name__ == '__main__':
    W = Dwg('../sample/TZ_native4.dwg')
    objs = W.read_section('AcDb:AcDbObjects')
    mp = dict(ObjectMap(W.read_section('AcDb:Handles')).entries)
    hs = [int(x, 0) for x in sys.argv[1:]]
    for h in hs:
        hd = parse_object_header(objs, mp[h])
        try:
            r = parse_std(objs, hd)
        except Exception as e:
            print(hex(h), hd['type'], 'ERR', repr(e))
            continue
        print(hex(h), hd['type'], 'closed=', r['closed'], r['info'])