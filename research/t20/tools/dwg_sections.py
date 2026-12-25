#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DWG 非对象段语义解析：SummaryInfo / AppInfo / AuxHeader / Preview。
（AC1032；字节序 little-endian；ReadTextUnicode = 2B 长度 + UTF-16LE）
"""
import struct, sys
sys.path.insert(0, '.')
from r2004_reader import Dwg


class RD:
    def __init__(self, d):
        self.d = d; self.p = 0
    def byte(self):
        v = self.d[self.p]; self.p += 1; return v
    def short(self):
        v = struct.unpack_from('<h', self.d, self.p)[0]; self.p += 2; return v
    def ushort(self):
        v = struct.unpack_from('<H', self.d, self.p)[0]; self.p += 2; return v
    def i32(self):
        v = struct.unpack_from('<i', self.d, self.p)[0]; self.p += 4; return v
    def u32(self):
        v = struct.unpack_from('<I', self.d, self.p)[0]; self.p += 4; return v
    def raw(self, n):
        v = self.d[self.p:self.p + n]; self.p += n; return v
    def text(self):
        n = self.short()
        if n == 0:
            return ''
        b = self.raw(n * 2)
        return b.decode('utf-16le', 'replace').replace('\x00', '')
    def julian(self):
        jd = self.i32(); ms = self.i32()
        return jd, ms


def parse_summary(d):
    r = RD(d)
    out = {}
    for k in ('title', 'subject', 'author', 'keywords', 'comments', 'lastSavedBy',
              'revisionNumber', 'hyperlinkBase'):
        out[k] = r.text()
    r.i32(); r.i32()
    out['created'] = r.julian()
    out['modified'] = r.julian()
    n = r.short()
    props = []
    for _ in range(n):
        props.append((r.text(), r.text()))
    out['properties'] = props
    out['tail'] = (r.i32(), r.i32())
    out['_pos'] = r.p; out['_len'] = len(d)
    return out


def parse_appinfo(d):
    r = RD(d)
    out = {}
    out['unknown1'] = r.i32()
    out['name'] = r.text()
    out['unknown2'] = r.i32()
    out['verData'] = r.raw(16).hex()
    out['version'] = r.text()
    out['commentData'] = r.raw(16).hex()
    # AC1032 实测：commData 后直接是最后一个文本串（ProductInformation XML），
    # 无 ACadSharp 里 R2010+ 的 productData 16 字节 + 第二个串。
    out['comment'] = r.text()
    while r.p < len(d):
        out.setdefault('extra', []).append({'raw16': r.raw(16).hex(), 'text': r.text()})
    out['_pos'] = r.p; out['_len'] = len(d)
    return out


def parse_auxheader(d):
    r = RD(d)
    out = {}
    out['v123'] = [r.byte() for _ in range(3)]
    out['version'] = r.ushort()
    out['maint'] = r.u32()          # AC1032: ReadRawLong
    out['nsaves'] = r.u32()
    out['check'] = r.u32()
    out['nsaves1'] = r.ushort()
    out['nsaves2'] = r.ushort()
    out['zero0'] = r.u32()
    out['ver1'] = r.ushort(); out['maint1'] = r.u32()
    out['ver2'] = r.ushort(); out['maint2'] = r.u32()
    out['v5a'] = r.ushort(); out['v893a'] = r.ushort()
    out['v5b'] = r.ushort(); out['v893b'] = r.ushort()
    out['z1'] = r.ushort(); out['one'] = r.ushort()
    out['zeros'] = [r.u32() for _ in range(5)]
    out['created'] = r.julian()
    out['updated'] = r.julian()
    out['handseed'] = r.u32()
    out['edflag'] = r.u32()
    # 余下按 raw 保存
    out['_rest_raw'] = r.raw(len(d) - r.p).hex()
    out['_pos'] = r.p; out['_len'] = len(d)
    return out


def parse_preview(d):
    r = RD(d)
    out = {}
    out['startSentinel'] = r.raw(16).hex()
    out['overallSize'] = r.u32()
    n = r.byte()
    out['imagesPresent'] = n
    hdr = []
    for _ in range(n):
        hdr.append({'code': r.byte(), 'start': r.u32(), 'size': r.u32()})
    out['images'] = hdr
    # 数据顺序同 hdr
    out['_len'] = len(d)
    return out


def main():
    import json
    w = Dwg(sys.argv[1] if len(sys.argv) > 1 else '../sample/TZ_native4.dwg')
    out = {}
    for name in ('AcDb:SummaryInfo', 'AcDb:AppInfo', 'AcDb:AuxHeader', 'AcDb:Preview'):
        try:
            d = w.read_section(name)
        except Exception as e:
            out[name] = {'error': str(e)}; continue
        fn = {'AcDb:SummaryInfo': parse_summary, 'AcDb:AppInfo': parse_appinfo,
              'AcDb:AuxHeader': parse_auxheader, 'AcDb:Preview': parse_preview}[name]
        try:
            out[name] = fn(d)
        except Exception as e:
            out[name] = {'error': repr(e), 'len': len(d), 'head': d[:32].hex()}
    for k in ('AcDb:Header', 'AcDb:RevHistory', 'AcDb:ObjFreeSpace', 'AcDb:Template',
              'AcDb:AcDsPrototype_1b'):
        try:
            d = w.read_section(k)
            out[k] = {'len': len(d), 'head': d[:48].hex()}
        except Exception as e:
            out[k] = {'error': str(e)}
    print(json.dumps(out, ensure_ascii=False, indent=1, default=str))


if __name__ == '__main__':
    main()
