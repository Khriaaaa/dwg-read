#!/usr/bin/env python3
"""Object map (AcDb:Handles), Classes, and AcDb:AcDbObjects parsing (S36)."""
import struct
import sys
sys.path.insert(0, '.')
from r2004_reader import Dwg, page_checksum


def crc16_dwg(data, seed=0xC0C1):
    """CRC-16 used by DWG object map / classes / objects (table CRC, poly 0xA001)."""
    crc = seed & 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1
    return crc & 0xFFFF


def read_mc(data, i, signed=False):
    val = 0
    shift = 0
    neg = False
    while True:
        b = data[i]
        i += 1
        if not (b & 0x80):
            if signed and (b & 0x40):
                neg = True
                val |= (b & 0x3F) << shift
            else:
                val |= (b & 0x7F) << shift
            break
        val |= (b & 0x7F) << shift
        shift += 7
        if shift > 63:
            raise ValueError('mc too long')
    return (-val if neg else val), i


class ObjectMap:
    def __init__(self, data):
        self.data = data
        self.entries = []          # list of (handle, offset)
        self.chunks = []
        self.decode()

    def decode(self):
        d = self.data
        i = 0
        n = len(d)
        total_crc_bad = 0
        while i + 2 <= n:
            size = struct.unpack_from('>H', d, i)[0]
            if size == 0 or i + size + 2 > n:
                # trailing
                break
            body_start = i + 2
            body_end = i + size
            crc_stored = struct.unpack_from('>H', d, body_end)[0]
            calc = crc16_dwg(d[i:body_end])
            if calc != crc_stored:
                total_crc_bad += 1
            handle = 0
            offset = 0
            j = body_start
            cnt = 0
            while j < body_end:
                dh, j = read_mc(d, j, signed=False)
                do, j = read_mc(d, j, signed=True)
                handle += dh
                offset += do
                self.entries.append((handle, offset))
                cnt += 1
            self.chunks.append(dict(off=i, size=size, crc_ok=(calc == crc_stored), count=cnt))
            i = body_end + 2
        self.crc_bad = total_crc_bad
        self.trailing = n - i
        self.end = i

    def map(self):
        return dict(self.entries)


if __name__ == '__main__':
    for f in sys.argv[1:]:
        w = Dwg(f)
        h = w.read_section('AcDb:Handles')
        om = ObjectMap(h)
        print('=====', f, 'handles bytes', len(h), 'chunks', len(om.chunks), 'entries', len(om.entries),
              'crc_bad', om.crc_bad, 'trailing', om.trailing)
        for c in om.chunks[:6]:
            print('  chunk', c)
        print('  first 8 entries:', [(hex(a), hex(b)) for a, b in om.entries[:8]])
        print('  last 3 entries:', [(hex(a), hex(b)) for a, b in om.entries[-3:]])
        print('  handle min/max', om.entries[0][0], om.entries[-1][0],
              'offset max', max(o for _, o in om.entries),
              'objsec size', w.section('AcDb:AcDbObjects')['size'])
