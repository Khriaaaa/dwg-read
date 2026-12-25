#!/usr/bin/env python3
"""R2004+ DWG container reader prototype (S36).

Implements the file header, section page map, section map, data page
extraction and the R2004 LZ77 decompressor (with the errata confirmed on
real samples by ACadSharp / cadkit).
"""
import struct
import sys


def lcg_mask(n=0x6c):
    seed = 1
    out = bytearray()
    for _ in range(n):
        seed = (seed * 0x343FD + 0x269EC3) & 0xFFFFFFFF
        out.append((seed >> 16) & 0xFF)
    return bytes(out)


HEADER_MASK = lcg_mask()


def u32(d, o):
    return struct.unpack_from('<I', d, o)[0]


def i32(d, o):
    return struct.unpack_from('<i', d, o)[0]


def u64(d, o):
    return struct.unpack_from('<Q', d, o)[0]


def page_checksum(seed, data):
    """ODA section page checksum (Adler-like, chunk 0x15B0)."""
    sum1 = seed & 0xFFFF
    sum2 = (seed >> 16) & 0xFFFF
    i = 0
    n = len(data)
    while n:
        chunk = min(0x15B0, n)
        n -= chunk
        for _ in range(chunk):
            sum1 = (sum1 + data[i]) & 0xFFFFFFFF
            sum2 = (sum2 + sum1) & 0xFFFFFFFF
            i += 1
        sum1 %= 0xFFF1
        sum2 %= 0xFFF1
    return ((sum2 << 16) | (sum1 & 0xFFFF)) & 0xFFFFFFFF


def crc32_dwg(data):
    """Standard CRC-32 (reflected, poly 0xEDB88320), seed 0."""
    crc = 0xFFFFFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ 0xEDB88320
            else:
                crc >>= 1
    return crc ^ 0xFFFFFFFF


class LZ77R2004:
    def __init__(self, data):
        self.d = data
        self.i = 0

    def byte(self):
        b = self.d[self.i]
        self.i += 1
        return b

    def literal_count(self, code):
        low = code & 0xF
        if low == 0:
            while True:
                last = self.byte()
                if last == 0:
                    low += 0xFF
                else:
                    low += 0xF + last
                    break
        return low

    def read_compressed_bytes(self, opcode1, valid_bits):
        val = opcode1 & valid_bits
        if val == 0:
            while True:
                last = self.byte()
                if last == 0:
                    val += 0xFF
                else:
                    val += last + valid_bits
                    break
        return val + 2

    def two_byte_offset(self, offset, added):
        first = self.byte()
        offset |= first >> 2
        offset |= self.byte() << 6
        return offset + added, first

    def run(self):
        out = bytearray()
        if self.i >= len(self.d):
            return bytes(out)
        op1 = self.byte()
        if op1 > 0x11:
            n = op1 - 17
            out += self.d[self.i:self.i + n]
            self.i += n
            op1 = self.byte()
        if (op1 & 0xF0) == 0:
            n = self.literal_count(op1) + 3
            out += self.d[self.i:self.i + n]
            self.i += n
            op1 = self.byte()
        while op1 != 0x11:
            comp_offset = 0
            comp_bytes = 0
            if op1 < 0x10 or op1 >= 0x40:
                comp_bytes = (op1 >> 4) - 1
                op2 = self.byte()
                comp_offset = ((op1 >> 2 & 3) | (op2 << 2)) + 1
            elif op1 < 0x20:
                comp_bytes = self.read_compressed_bytes(op1, 0b111)
                comp_offset = (op1 & 8) << 11
                comp_offset, op1 = self.two_byte_offset(comp_offset, 0x4000)
            else:
                comp_bytes = self.read_compressed_bytes(op1, 0b11111)
                comp_offset, op1 = self.two_byte_offset(0, 1)
            # copy back-reference (may overlap: copy byte by byte)
            start = len(out) - comp_offset
            if start < 0:
                raise ValueError(f'bad offset {comp_offset} at {self.i}')
            for k in range(comp_bytes):
                out.append(out[start + k])
            lit = op1 & 3
            if lit == 0:
                op1 = self.byte()
                if (op1 & 0xF0) == 0:
                    lit = self.literal_count(op1) + 3
                elif op1 == 0x11:
                    # terminates: but C# code would copy litCount? litCount=0 so loop ends
                    break
            if lit > 0:
                out += self.d[self.i:self.i + lit]
                self.i += lit
                op1 = self.byte()
        return bytes(out)


def decompress_page(comp, out_size):
    out = LZ77R2004(comp).run()
    if out_size is not None and len(out) != out_size:
        raise ValueError(f'decompressed size {len(out)} != expected {out_size}')
    return out


class Dwg:
    def __init__(self, path):
        self.path = path
        self.d = open(path, 'rb').read()
        self.parse_file_header()
        self.page_map = {}
        self.page_addr = {}
        self.page_size = {}
        self.read_page_map()
        self.sections = []
        self.read_section_map()

    def parse_file_header(self):
        d = self.d
        self.hdr = d[:0x80]
        self.version = d[0:6].decode('ascii')
        self.maintenance = d[0x0B]
        self.hdr01 = d[0x0C]
        self.preview_addr = u32(d, 0x0D)
        self.app_ver = d[0x11]
        self.app_maint = d[0x12]
        self.codepage = struct.unpack_from('<H', d, 0x13)[0]
        self.security = u32(d, 0x18)
        self.summary_addr = u32(d, 0x20)
        self.vba_addr = u32(d, 0x24)
        self.f28 = u32(d, 0x28)
        self.f2c = u32(d, 0x2C)
        self.f30 = u32(d, 0x30)
        self.f34 = u32(d, 0x34)
        self.f38 = u32(d, 0x38)
        self.f3c = u32(d, 0x3C)
        self.f40 = u32(d, 0x40)
        enc = d[0x80:0x80 + 0x6C]
        self.hdr2 = bytes(a ^ b for a, b in zip(enc, HEADER_MASK))
        h2 = self.hdr2
        self.magic = h2[0:12]
        self.spmap_id = u32(h2, 0x50)
        self.spmap_addr = u64(h2, 0x54) + 0x100
        self.smap_id = u32(h2, 0x5C)
        self.gap = u32(h2, 0x3C)
        self.page_amount = u32(h2, 0x40)
        self.header2_addr = u64(h2, 0x34)
        self.crc = u32(h2, 0x68)

    def sys_page(self, addr):
        d = self.d
        typ, usz, csz, comp, csum = struct.unpack_from('<IIIII', d, addr)
        if comp != 2:
            raise ValueError(f'unknown sys page compression {comp}')
        body = d[addr + 0x14:addr + 0x14 + csz]
        # verify checksum: header with checksum zeroed seeded 0, then data seeded with that
        hdr0 = bytearray(d[addr:addr + 0x14])
        hdr0[0x10:0x14] = b'\x00\x00\x00\x00'
        c1 = page_checksum(0, bytes(hdr0))
        c2 = page_checksum(c1, body)
        if c2 != csum:
            print(f'  [warn] sys page checksum mismatch at {addr:#x}: calc {c2:#x} != {csum:#x}')
        out = decompress_page(body, usz)
        return typ, out

    def read_page_map(self):
        typ, out = self.sys_page(self.spmap_addr)
        if typ != 0x41630E3B:
            raise ValueError(f'bad page map type {typ:#x}')
        self.pagemap_raw = out
        i = 0
        addr = 0x100
        pm = {}
        gapinfo = {}
        while i < len(out):
            num = i32(out, i)
            size = u32(out, i + 4)
            i += 8
            if num < 0:
                if i + 16 <= len(out):
                    gapinfo[-num] = out[i:i + 16]
                    i += 16
                pm[num] = (addr, size)
            else:
                pm[num] = (addr, size)
            self.page_addr[num] = addr
            self.page_size[num] = size
            addr += size
        self.page_map = pm

    def read_section_map(self):
        addr = self.page_addr[self.smap_id]
        typ, out = self.sys_page(addr)
        if typ != 0x4163003B:
            # maybe compressed page has type inside? check
            raise ValueError(f'bad section map type {typ:#x}')
        self.smap_raw = out
        i = 0
        count = u32(out, i); i += 4
        f2 = u32(out, i); i += 4
        page_size = u32(out, i); i += 4
        f0 = u32(out, i); i += 4
        f_unknown = u32(out, i); i += 4
        self.smap_header = (count, f2, page_size, f0, f_unknown)
        secs = []
        for _ in range(count):
            size = u64(out, i); i += 8
            page_count = u32(out, i); i += 4
            max_size = u32(out, i); i += 4
            unknown2 = u32(out, i); i += 4
            compressed = u32(out, i); i += 4
            sec_id = u32(out, i); i += 4
            encrypted = u32(out, i); i += 4
            raw_name = out[i:i + 64].split(b'\x00')[0]
            name = raw_name.decode('ascii', 'replace')
            i += 64
            pages = []
            for _ in range(page_count):
                pnum = u32(out, i); i += 4
                dsize = u32(out, i); i += 4
                start = u64(out, i); i += 8
                pages.append((pnum, dsize, start))
            secs.append(dict(name=name, size=size, page_count=page_count,
                             max_page=max_size, unknown=unknown2,
                             compressed=compressed, id=sec_id,
                             encrypted=encrypted, pages=pages))
        self.sections = secs
        self.smap_end = i

    def section(self, name):
        for s in self.sections:
            if s['name'] == name:
                return s
        return None

    def read_section(self, name_or_id, verify=True):
        s = name_or_id if isinstance(name_or_id, dict) else (
            self.section(name_or_id) if isinstance(name_or_id, str) else
            [x for x in self.sections if x['id'] == name_or_id][0])
        out = bytearray(s['size'])
        maxsz = s['max_page']
        # assemble pages in start-offset order
        for (pnum, dsize, start) in sorted(s['pages'], key=lambda p: p[2]):
            if pnum not in self.page_addr:
                raise ValueError(f'page number {pnum} not in page map')
            addr = self.page_addr[pnum]
            raw = self.d[addr:addr + 0x20]
            mask = (0x4164536B ^ (addr & 0xFFFFFFFF)) & 0xFFFFFFFF
            words = struct.unpack('<8I', raw)
            hdr = b''.join(struct.pack('<I', w ^ mask) for w in words)
            t, secnum, pdata_size, phys_size, soff, hcsum, dcsum = struct.unpack('<IIIIQII', hdr)
            if t != 0x4163043B:
                raise ValueError(f'bad data page type {t:#x} at {addr:#x}')
            payload = self.d[addr + 0x20:addr + 0x20 + pdata_size]
            if verify:
                c = page_checksum(0, payload)
                if c != dcsum:
                    print(f'  [warn] data page {pnum} dcsum {c:#x} != {dcsum:#x} ({s["name"]})')
            if s['compressed'] == 2:
                pdata = decompress_page(payload, None)
            else:
                pdata = payload
            # place at logical position: use start offset (or sequential)
            # logical start offset is soff; page logical size = maxsz except last
            pos = soff
            if pos + len(pdata) > len(out):
                pdata = pdata[:len(out) - pos]
            out[pos:pos + len(pdata)] = pdata
        return bytes(out)


if __name__ == '__main__':
    for p in sys.argv[1:]:
        print('=====', p)
        w = Dwg(p)
        print('version', w.version, 'maint', w.maintenance, 'hdr01', hex(w.hdr01),
              'preview', hex(w.preview_addr), 'appver', w.app_ver, 'appmaint', w.app_maint,
              'codepage', w.codepage, 'security', w.security, 'summary', hex(w.summary_addr),
              'vba', w.vba_addr, 'f28', hex(w.f28), 'f2c..f40', [hex(x) for x in (w.f2c, w.f30, w.f34, w.f38, w.f3c, w.f40)])
        print('magic', w.magic, 'spmap', w.spmap_id, hex(w.spmap_addr), 'smap', w.smap_id, 'pages', len(w.page_map))
        print('smap header', w.smap_header, 'sections', len(w.sections))
        for s in w.sections:
            print(f"  {s['name']:24s} id={s['id']:3d} size={s['size']:9d} pages={s['page_count']:3d} maxp={s['max_page']:#x} comp={s['compressed']} enc={s['encrypted']}")
