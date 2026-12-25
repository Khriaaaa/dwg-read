#!/usr/bin/env python3
"""dwg_read.py — lightweight DWG reader / LLM extractor (Python 3 stdlib only).

Input : a .dwg file (R2004+ containers: AC1018/AC1021/AC1024/AC1027/AC1032;
        detailed objects are decoded for AC1024+ and AC1018/R2004; AC1021/AC1027 best effort).
Output: structured JSON (default summary, --json full) or Markdown (--md).

Built from the DWG container format (AutoCAD acdb25 / OpenDesign spec v5.4.1 conventions):
  128B header + 0x6C XOR-LCG block -> page map / section map -> sections
  AcDb:Header / Classes / Handles / AcDbObjects -> handles -> objects
  -> object common header (MS/MC/OT/H/EED) -> per-type fields.

Usage:
  python3 dwg_read.py FILE.dwg                     # summary JSON
  python3 dwg_read.py FILE.dwg --json              # full JSON
  python3 dwg_read.py FILE.dwg --md                # LLM-friendly markdown
  python3 dwg_read.py FILE.dwg --type TEXT --layer 0 --limit 20
  python3 dwg_read.py FILE.dwg --oda --oda-url URL  # optional remote converter service (user-supplied)
  python3 dwg_read.py FILE.dwg --oda --oda-url URL --compare   # local vs ODA check
  --oda-url URL   (env DWG_SVC_URL; required for --oda, no default)
  --oda-token T   (env DWG_SVC_TOKEN; optional, sent as X-Token)

Notes:
  * Local parser is read-only, pure stdlib, no network unless --oda.
  * For pixel-accurate geometry use --oda against your own converter service (e.g. ODA File Converter + ezdxf).
  * Object field decoding covers TEXT/MTEXT/INSERT/LAYER/BLOCK_HEADER/LAYOUT
    for AC1024+; other types contribute to counts (by_type/by_layer) only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import struct
import sys
import time
import traceback
import urllib.error
import urllib.request
import uuid
from collections import Counter, defaultdict

APP_VERSION = "1.2.0"
DEFAULT_ODA_URL = os.environ.get("DWG_SVC_URL", "")
DEFAULT_ODA_TOKEN = os.environ.get("DWG_SVC_TOKEN", "")

# ============================================================================
# 0. Local JSONL logging (beta troubleshooting)
#    default on; write failures never break the main flow; no secrets/file content
# ============================================================================
LOG_MAX_BYTES = 5 * 1024 * 1024
LOG_BACKUPS = 1
DEFAULT_LOG_DIR = os.path.expanduser(os.environ.get("DWG_READ_LOG_DIR", "~/.dwg-read-logs"))
DEFAULT_LOG_FILE = os.path.join(DEFAULT_LOG_DIR, "dwg_read.log")

_LOG = None
_SECRET_ARG_HINTS = ("token", "password", "passwd", "secret", "api-key", "api_key", "apikey")


def _now_iso():
    t = time.time()
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t)) + ".%03dZ" % int((t % 1) * 1000)


def _ms(t0):
    return round((time.perf_counter() - t0) * 1000.0, 1)


class _Logger:
    def __init__(self, path, run_id, debug=False):
        self.path = path
        self.run_id = run_id
        self.debug = debug
        self._warned = False

    def rotate(self):
        """Simple rotation: > LOG_MAX_BYTES -> <path>.1 (keep 1 backup)."""
        try:
            if os.path.exists(self.path) and os.path.getsize(self.path) > LOG_MAX_BYTES:
                os.replace(self.path, self.path + ".1")
        except Exception:
            pass

    def emit(self, event, level="info", **fields):
        rec = {
            "ts": _now_iso(),
            "level": level,
            "event": event,
            "run_id": self.run_id,
            "v": APP_VERSION,
            "py": "%d.%d.%d" % sys.version_info[:3],
            "os": platform.platform(),
        }
        rec.update(fields)
        try:
            line = json.dumps(rec, ensure_ascii=False, default=str)
        except Exception:
            line = json.dumps({"ts": rec["ts"], "level": "error", "event": "log_encode_error",
                               "run_id": self.run_id, "v": APP_VERSION})
        try:
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except Exception as e:  # never break the main flow
            if not self._warned:
                self._warned = True
                try:
                    print("dwg_read: log write failed (%s); logging disabled" % e, file=sys.stderr)
                except Exception:
                    pass


def _log(event, level="info", **fields):
    if _LOG is not None:
        _LOG.emit(event, level, **fields)


def _log_debug(event, **fields):
    if _LOG is not None and _LOG.debug:
        _LOG.emit(event, "debug", **fields)


def _sanitize_cmdline(argv):
    """Copy argv with token-like option values masked."""
    out = []
    mask_next = False
    for a in argv:
        if mask_next:
            out.append("<redacted>")
            mask_next = False
            continue
        s = str(a)
        low = s.lower()
        if s.startswith("-") and "=" in s:
            k, _, _v = s.partition("=")
            if any(h in k.lower() for h in _SECRET_ARG_HINTS):
                out.append(k + "=<redacted>")
                continue
            out.append(s)
            continue
        if s.startswith("-") and any(h in low for h in _SECRET_ARG_HINTS):
            out.append(s)
            mask_next = True
            continue
        out.append(s)
    return out


def _setup_logging(args):
    """Resolve log path; return _Logger or None. Never raises."""
    global _LOG
    try:
        if getattr(args, "no_log", False):
            _LOG = None
            return None
        path = None
        if getattr(args, "log", None):
            path = args.log
        elif getattr(args, "log_dir", None):
            path = os.path.join(args.log_dir, "dwg_read.log")
        elif os.environ.get("DWG_READ_LOG"):
            path = os.environ["DWG_READ_LOG"]
        else:
            path = DEFAULT_LOG_FILE
        path = os.path.abspath(os.path.expanduser(path))
        d = os.path.dirname(path)
        if d:
            os.makedirs(d, exist_ok=True)
        lg = _Logger(path, uuid.uuid4().hex[:12], debug=bool(getattr(args, "debug", False)))
        lg.rotate()
        _LOG = lg
        return lg
    except Exception as e:  # never break the main flow
        try:
            print("dwg_read: logging disabled (%s)" % e, file=sys.stderr)
        except Exception:
            pass
        _LOG = None
        return None

# ============================================================================
# 1. R2004+ container: header / page map / section map / LZ77
# ============================================================================
def lcg_mask(n=0x6C):
    seed = 1
    out = bytearray()
    for _ in range(n):
        seed = (seed * 0x343FD + 0x269EC3) & 0xFFFFFFFF
        out.append((seed >> 16) & 0xFF)
    return bytes(out)


HEADER_MASK = lcg_mask()


def page_checksum(seed, data):
    """ODA page checksum (Adler-like, chunk 0x15B0)."""
    s1 = seed & 0xFFFF
    s2 = (seed >> 16) & 0xFFFF
    i = 0
    n = len(data)
    while n:
        chunk = min(0x15B0, n)
        n -= chunk
        for _ in range(chunk):
            s1 = (s1 + data[i]) & 0xFFFFFFFF
            s2 = (s2 + s1) & 0xFFFFFFFF
            i += 1
        s1 %= 0xFFF1
        s2 %= 0xFFF1
    return ((s2 << 16) | (s1 & 0xFFFF)) & 0xFFFFFFFF


class LZ77R2004:
    """R2004+ DWG section-page LZ77 decompressor."""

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

    def compressed_bytes(self, opcode1, valid_bits):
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
            comp_bytes = 0
            if op1 < 0x10 or op1 >= 0x40:
                comp_bytes = (op1 >> 4) - 1
                op2 = self.byte()
                comp_offset = ((op1 >> 2 & 3) | (op2 << 2)) + 1
            elif op1 < 0x20:
                comp_bytes = self.compressed_bytes(op1, 0b111)
                comp_offset = (op1 & 8) << 11
                comp_offset, op1 = self.two_byte_offset(comp_offset, 0x4000)
            else:
                comp_bytes = self.compressed_bytes(op1, 0b11111)
                comp_offset, op1 = self.two_byte_offset(0, 1)
            start = len(out) - comp_offset
            if start < 0:
                raise ValueError(f"LZ77 bad offset {comp_offset} at {self.i}")
            for k in range(comp_bytes):
                out.append(out[start + k])
            lit = op1 & 3
            if lit == 0:
                op1 = self.byte()
                if (op1 & 0xF0) == 0:
                    lit = self.literal_count(op1) + 3
                elif op1 == 0x11:
                    break
            if lit > 0:
                out += self.d[self.i:self.i + lit]
                self.i += lit
                op1 = self.byte()
        return bytes(out)


def decompress_page(comp, out_size=None):
    out = LZ77R2004(comp).run()
    if out_size is not None and len(out) != out_size:
        raise ValueError(f"decompressed size {len(out)} != expected {out_size}")
    return out


def _u32(d, o):
    return struct.unpack_from('<I', d, o)[0]


def _i32(d, o):
    return struct.unpack_from('<i', d, o)[0]


def _u64(d, o):
    return struct.unpack_from('<Q', d, o)[0]


class DwgContainer:
    """R2004+ DWG container (header, page map, section map, section bytes)."""

    def __init__(self, path):
        self.path = path
        with open(path, 'rb') as f:
            self.d = f.read()
        self.warnings = []
        self._parse_file_header()
        self.page_map = {}
        self.page_addr = {}
        self.page_size = {}
        self.sections = []

    # ---- 128-byte header + 0x6C encrypted block ----
    def _parse_file_header(self):
        d = self.d
        if len(d) < 0x100:
            raise ValueError("file too short for DWG header")
        self.hdr = d[:0x80]
        self.version = d[0:6].decode('ascii', 'replace').strip('\x00')
        self.maintenance = d[0x0B]
        self.hdr01 = d[0x0C]
        self.preview_addr = _u32(d, 0x0D)
        self.app_ver = d[0x11]
        self.app_maint = d[0x12]
        self.codepage = struct.unpack_from('<H', d, 0x13)[0]
        self.security = _u32(d, 0x18)
        self.summary_addr = _u32(d, 0x20)
        self.vba_addr = _u32(d, 0x24)
        self.f28 = _u32(d, 0x28)
        self.f2c = _u32(d, 0x2C)
        self.f30 = _u32(d, 0x30)
        self.f34 = _u32(d, 0x34)
        self.f38 = _u32(d, 0x38)
        self.f3c = _u32(d, 0x3C)
        self.f40 = _u32(d, 0x40)
        enc = d[0x80:0x80 + 0x6C]
        self.hdr2 = bytes(a ^ b for a, b in zip(enc, HEADER_MASK))
        h2 = self.hdr2
        self.magic = h2[0:12]
        self.spmap_id = _u32(h2, 0x50)
        self.spmap_addr = _u64(h2, 0x54) + 0x100
        self.smap_id = _u32(h2, 0x5C)
        self.gap = _u32(h2, 0x3C)
        self.page_amount = _u32(h2, 0x40)
        self.header2_addr = _u64(h2, 0x34)
        self.hdr2_crc = _u32(h2, 0x68)

    def header_dict(self):
        """Human/model-friendly header view (128B fields + decoded 0x6C block)."""
        d = self.hdr
        return {
            "version": self.version,
            "code": d[0:6].decode('ascii', 'replace'),
            "maintenance_byte_0x0b": self.maintenance,
            "byte_0x0c": self.hdr01,
            "preview_addr_0x0d": self.preview_addr,
            "app_version_0x11": self.app_ver,
            "app_maintenance_0x12": self.app_maint,
            "codepage_0x13": self.codepage,
            "security_flags_0x18": self.security,
            "summary_info_addr_0x20": self.summary_addr,
            "vba_project_addr_0x24": self.vba_addr,
            "unknown_0x2c": self.f2c,
            "unknown_0x30": self.f30,
            "unknown_0x34": self.f34,
            "unknown_0x38": self.f38,
            "maintenance_0x3c": self.f3c,
            "maintenance_0x40": self.f40,
            "h2_magic": self.magic.decode('latin1', 'replace'),
            "section_page_map_id": self.spmap_id,
            "section_page_map_addr": self.spmap_addr,
            "section_map_id": self.smap_id,
            "section_page_count": self.page_amount,
            "gap_array_count": self.gap,
            "second_header_addr": self.header2_addr,
            "header2_crc32": self.hdr2_crc,
        }

    # ---- system pages ----
    def _sys_page(self, addr):
        typ, usz, csz, comp, csum = struct.unpack_from('<IIIII', self.d, addr)
        if comp != 2:
            raise ValueError(f"unknown system page compression {comp}")
        body = self.d[addr + 0x14:addr + 0x14 + csz]
        hdr0 = bytearray(self.d[addr:addr + 0x14])
        hdr0[0x10:0x14] = b'\x00\x00\x00\x00'
        c1 = page_checksum(0, bytes(hdr0))
        c2 = page_checksum(c1, body)
        if c2 != csum:
            self.warnings.append(f"sys page checksum mismatch at {addr:#x}")
        return typ, decompress_page(body, usz)

    def read_page_map(self):
        typ, out = self._sys_page(self.spmap_addr)
        if typ != 0x41630E3B:
            raise ValueError(f"bad section page map type {typ:#x}")
        i = 0
        addr = 0x100
        while i + 8 <= len(out):
            num = _i32(out, i)
            size = _u32(out, i + 4)
            i += 8
            if num < 0:
                if i + 16 <= len(out):
                    i += 16
            self.page_map[num] = (addr, size)
            self.page_addr[num] = addr
            self.page_size[num] = size
            addr += size

    def read_section_map(self):
        addr = self.page_addr[self.smap_id]
        typ, out = self._sys_page(addr)
        if typ != 0x4163003B:
            raise ValueError(f"bad section map type {typ:#x}")
        i = 0
        count = _u32(out, i); i += 4
        f2 = _u32(out, i); i += 4
        page_size = _u32(out, i); i += 4
        f0 = _u32(out, i); i += 4
        f_unk = _u32(out, i); i += 4
        self.smap_header = (count, f2, page_size, f0, f_unk)
        secs = []
        for _ in range(count):
            size = _u64(out, i); i += 8
            page_count = _u32(out, i); i += 4
            max_size = _u32(out, i); i += 4
            unknown2 = _u32(out, i); i += 4
            compressed = _u32(out, i); i += 4
            sec_id = _u32(out, i); i += 4
            encrypted = _u32(out, i); i += 4
            raw_name = out[i:i + 64].split(b'\x00')[0]
            name = raw_name.decode('ascii', 'replace')
            i += 64
            pages = []
            for _ in range(page_count):
                pnum = _u32(out, i); i += 4
                dsize = _u32(out, i); i += 4
                start = _u64(out, i); i += 8
                pages.append((pnum, dsize, start))
            secs.append(dict(name=name, size=size, page_count=page_count,
                             max_page=max_size, unknown=unknown2,
                             compressed=compressed, id=sec_id,
                             encrypted=encrypted, pages=pages))
        self.sections = secs

    def section(self, name):
        for s in self.sections:
            if s['name'] == name:
                return s
        return None

    def read_section(self, name):
        s = self.section(name)
        if s is None:
            raise KeyError(f"section not found: {name}")
        out = bytearray(s['size'])
        for (pnum, dsize, start) in sorted(s['pages'], key=lambda p: p[2]):
            addr = self.page_addr[pnum]
            raw = self.d[addr:addr + 0x20]
            mask = (0x4164536B ^ (addr & 0xFFFFFFFF)) & 0xFFFFFFFF
            words = struct.unpack('<8I', raw)
            hdr = b''.join(struct.pack('<I', w ^ mask) for w in words)
            t, secnum, pdata_size, phys_size, soff, hcsum, dcsum = struct.unpack('<IIIIQII', hdr)
            if t != 0x4163043B:
                raise ValueError(f"bad data page type {t:#x} at {addr:#x}")
            payload = self.d[addr + 0x20:addr + 0x20 + pdata_size]
            if page_checksum(0, payload) != dcsum:
                self.warnings.append(f"data page {pnum} checksum mismatch ({s['name']})")
            pdata = decompress_page(payload, None) if s['compressed'] == 2 else payload
            pos = soff
            if pos + len(pdata) > len(out):
                pdata = pdata[:max(0, len(out) - pos)]
            out[pos:pos + len(pdata)] = pdata
        return bytes(out)


# ============================================================================
# 2. Object map (AcDb:Handles) / CRC16 / modular encodings
# ============================================================================
def crc16_dwg(data, seed=0xC0C1):
    crc = seed & 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = ((crc >> 1) ^ 0xA001) if (crc & 1) else (crc >> 1)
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
    """AcDb:Handles section -> list of (handle, offset) into AcDb:AcDbObjects."""

    def __init__(self, data):
        self.data = data
        self.entries = []
        self.chunks = []
        self.crc_bad = 0
        self.trailing = 0
        self._decode()

    def _decode(self):
        d = self.data
        i = 0
        n = len(d)
        while i + 2 <= n:
            size = struct.unpack_from('>H', d, i)[0]
            if size == 0 or i + size + 2 > n:
                break
            body_start = i + 2
            body_end = i + size
            crc_stored = struct.unpack_from('>H', d, body_end)[0]
            calc = crc16_dwg(d[i:body_end])
            if calc != crc_stored:
                self.crc_bad += 1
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
        self.trailing = n - i


def read_modular_short_bytes(d, i):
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


# ============================================================================
# 3. Bit stream reader (MSB-first) + DWG primitives
# ============================================================================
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
        v = (self.d[self.p >> 3] >> (7 - (self.p & 7))) & 1
        self.p += 1
        return v

    def bb(self):
        return self.bits(2)

    def byte(self):
        return self.bits(8)

    def raw(self, n):
        return bytes(self.byte() for _ in range(n))

    def skip(self, nbits):
        self.p += nbits

    def short_le(self):
        b = self.raw(2)
        return b[0] | (b[1] << 8)

    def int_le(self):
        return struct.unpack('<i', self.raw(4))[0]

    def double_le(self):
        return struct.unpack('<d', self.raw(8))[0]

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

    def bit_extrusion(self):
        if self.b():
            return [0.0, 0.0, 1.0]
        return [self.bit_double(), self.bit_double(), self.bit_double()]

    def bit_thickness(self):
        if self.b():
            return 0.0
        return self.bit_double()

    def read_3bd(self):
        return [self.bit_double(), self.bit_double(), self.bit_double()]

    def read_2rd(self):
        return [self.double_le(), self.double_le()]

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
        return self.short_le()


def set_position_by_flag(data, position_bits):
    """ACadSharp SetPositionByFlag -> (string_stream_start_bit, is_empty)."""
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


class TextStream:
    """String stream reader (R2007+ UTF-16LE variable text)."""

    def __init__(self, data, bitpos):
        self.r = BitReader(data, max(0, bitpos))
        self.empty = False

    def read_variable_text(self):
        n = self.r.bit_short()
        if n <= 0:
            return ''
        b = self.r.raw(n * 2)
        return b.decode('utf-16le', 'replace').replace('\x00', '')


def _first_string(objs, handle_start_bit):
    """First string in the object's string stream (LAYER/BLOCK_HEADER name)."""
    sstart, is_empty = set_position_by_flag(objs, handle_start_bit - 1)
    if is_empty:
        return ''
    ts = TextStream(objs, sstart)
    try:
        return ts.read_variable_text()
    except Exception:
        return ''


def _read_string_list(objs, handle_start_bit, n=8):
    """Read up to n successive strings from an object's string stream."""
    sstart, is_empty = set_position_by_flag(objs, handle_start_bit - 1)
    if is_empty:
        return []
    ts = TextStream(objs, sstart)
    out = []
    for _ in range(n):
        try:
            out.append(ts.read_variable_text())
        except Exception:
            break
    return out


def _pick_layout_name(strs):
    """LAYOUT objects: after plot-settings strings the layout name follows
    (observed order: '', device, paper, '', <name>)."""
    if len(strs) > 4 and strs[4].strip():
        nm = strs[4].strip()
        if 0 < len(nm) <= 64:
            return nm
    for s in strs:
        s = (s or '').strip()
        if s and s.lower() != 'none_device' and '(' not in s and len(s) <= 64:
            return s
    return ''


# ============================================================================
# 4. Classes section parser (R2010+ layout)
# ============================================================================
def _decode_legacy_str(raw, codepage=None):
    """R2004 Class/TV strings: single-byte codepage bytes (GBK etc.)."""
    encs = []
    if codepage == 39:
        encs.append('gbk')
    encs += ['gbk', 'big5', 'cp1252']
    for enc in encs:
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode('latin1', 'replace')


def parse_classes(data, version='AC1032', maintenance=0):
    if data[:16] != bytes.fromhex('8da1c4b8c4a9f8c5c0dcf45fe7cfb68a'):
        raise ValueError('bad Classes sentinel')
    r = BitReader(data, 0)
    r.raw(16)
    if version < 'AC1024':
        # R2004 (AC1018) layout: size(RL) -> max_num(BS) -> RC -> RC -> B
        # then n = max_num - 499 records with inline TV strings (BS len incl. NUL)
        size = r.int_le()
        max_num = r.bit_short()
        r.byte()
        r.byte()
        r.bits(1)
        out = []
        for _ in range(max(0, max_num - 499)):
            cls = {}
            cls['num'] = r.bit_short()
            cls['proxy'] = r.bit_short()
            for key in ('app', 'cpp', 'dxf'):
                n = r.bit_short()
                if n <= 0:
                    cls[key] = ''
                else:
                    raw = r.raw(n).split(b'\x00', 1)[0]
                    cls[key] = _decode_legacy_str(raw)
            cls['zombie'] = r.bits(1)
            cls['itemclassid'] = r.bit_short()
            cls['count'] = r.bit_long()
            cls['dwgver'] = r.bit_long()
            cls['maint'] = r.bit_long()
            cls['unk1'] = r.bit_long()
            cls['unk2'] = r.bit_long()
            out.append(cls)
        return out
    size = r.int_le()
    if version > 'AC1024' or (version >= 'AC1024' and maintenance > 3):
        r.int_le()
    flag_pos = r.p + r.int_le() - 1
    saved = r.p
    start, _ = set_position_by_flag(data, flag_pos)
    text_pos = start
    r.p = saved
    text = BitReader(data, text_pos)
    r.bit_long()
    r.bits(1)
    out = []
    guard = 0
    while r.p < start and guard < 100000:
        guard += 1
        cls = {}
        cls['num'] = r.bit_short()
        cls['proxy'] = r.bit_short()
        for key in ('app', 'cpp', 'dxf'):
            n = text.bit_short()
            if n <= 0:
                s = ''
            else:
                s = text.raw(n << 1).decode('utf-16le', 'ignore').replace('\x00', '')
            cls[key] = s
        cls['zombie'] = r.bits(1)
        cls['itemclassid'] = r.bit_short()
        cls['count'] = r.bit_long()
        cls['dwgver'] = r.bit_long()
        cls['maint'] = r.bit_long()
        cls['unk1'] = r.bit_long()
        cls['unk2'] = r.bit_long()
        out.append(cls)
    return out


# ============================================================================
# 5. Object type names / entity classification
# ============================================================================
FIXED_TYPES = {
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
    0x4B: 'DUMMY', 0x4C: 'LONG_TRANSACTION', 0x4D: 'LWPOLYLINE',
    0x4E: 'HATCH', 0x4F: 'XRECORD', 0x50: 'ACDBPLACEHOLDER', 0x51: 'VBA_PROJECT',
    0x52: 'LAYOUT', 0x1F2: 'ACAD_PROXY_ENTITY', 0x1F3: 'ACAD_PROXY_OBJECT',
}

ENTITY_TYPES = (set(range(1, 0x2A)) | {0x2B, 0x2C, 0x2D, 0x2E, 0x2F,
                                       0x4A, 0x4D, 0x4E, 0x1F2})


def type_name(code, cls_by_num):
    if code in FIXED_TYPES:
        return FIXED_TYPES[code]
    c = cls_by_num.get(code)
    if c:
        return (c.get('dxf') or c.get('cpp') or f'CLASS_{code}').upper()
    return f'CLASS_{code}' if code >= 500 else f'UNKNOWN_{code:#x}'


def is_entity_code(code, cls_by_num):
    if code in ENTITY_TYPES:
        return True
    if code >= 500:
        c = cls_by_num.get(code)
        if c is not None:
            return c.get('itemclassid') == 0x1F2  # 0x1F2 = entity
    return False


YEAR_MAP = {
    'AC1012': 1997, 'AC1014': 1998, 'AC1015': 2000, 'AC1018': 2004,
    'AC1021': 2007, 'AC1024': 2010, 'AC1027': 2013, 'AC1032': 2018,
}


# ============================================================================
# 6. Object parsing (common + detail for TEXT / MTEXT / INSERT)
# ============================================================================
def _skip_eed(r):
    guard = 0
    while True:
        size = r.bit_short()
        if size == 0:
            return
        if size < 0:
            raise ValueError(f'negative EED size {size}')
        r.handle_ref(0)      # application handle
        r.skip(size * 8)     # EED data bytes (size is in BYTES, cf. ACadSharp Position)
        guard += 1
        if guard > 1000:
            raise ValueError('EED loop')


def _read_entity_common(r, hs, obj_handle, year):
    """Walk common entity data up to layer handle.

    Returns (entmode, layer_handle).
    """
    if r.b():                                   # proxy graphics present
        gsize = r.bit_longlong() if year >= 2010 else r.int_le()
        if gsize > 0:
            r.skip(gsize * 8)
    entmode = r.bits(2)
    owner = None
    if entmode == 0:                            # owner relative handle
        owner = hs.handle_ref(obj_handle)
    nr = r.bit_long()                           # reactors
    for _ in range(nr):
        hs.handle_ref(0)
    xdic_missing = r.b()
    if not xdic_missing:
        hs.handle_ref(0)
    if year >= 2013:                            # R2013+ DS binary flag
        r.b()
    # color CMC
    bs = r.bit_short()
    book_color = False
    if bs != 0:
        flags = bs & 0xFF00
        if flags & 0x4000:
            book_color = True
        elif flags & 0x8000:
            r.bit_long()
        if flags & 0x2000:
            r.bit_long()
    if book_color:
        hs.handle_ref(0)
    r.bit_double()                              # linetype scale BD 48
    layer_handle = hs.handle_ref(0)             # 8 LAYER (hard pointer)
    ltype_flags = r.bits(2)
    if ltype_flags == 3:
        hs.handle_ref(0)
    if year >= 2007:                            # R2007+ material flags + shadow
        if r.bits(2) == 3:
            hs.handle_ref(0)
        r.byte()
    if r.bits(2) == 3:                          # plotstyle flags (R2000+)
        hs.handle_ref(0)
    if year >= 2010:                            # R2010+ visual style handles
        for _ in range(3):
            if r.b():
                hs.handle_ref(0)
    r.bit_short()                               # invisibility BS 60
    r.byte()                                    # lineweight RC 370
    return entmode, layer_handle, owner


def _decode_text(r, ts, year=None):
    flags = r.byte()
    r2004 = year is not None and year <= 2004
    elevation = 0.0 if (flags & 0x01) else (r.double_le() if r2004 else r.double_le())
    x = r.double_le()
    y = r.double_le()
    if not (flags & 0x02):
        if r2004:
            _ = (r.double_le(), r.double_le())
        else:
            ax = r.bit_double_default(x)
            ay = r.bit_double_default(y)
            _ = (ax, ay)
    r.bit_extrusion()
    r.bit_thickness()
    if not (flags & 0x04):
        r.double_le() if r2004 else r.bit_double()   # oblique angle
    rotation = 0.0 if (flags & 0x08) else (r.double_le() if r2004 else r.bit_double())
    height = r.double_le() if r2004 else r.bit_double()
    if not (flags & 0x10):
        r.double_le() if r2004 else r.bit_double()   # width factor
    if r2004:
        n = r.bit_short()
        text = ''
        if n > 0:
            text = _decode_legacy_str(r.raw(n).split(b'\x00', 1)[0])
    else:
        text = ts.read_variable_text() if ts else ''
    if not (flags & 0x20):
        r.bit_short()                           # generation
    if not (flags & 0x40):
        r.bit_short()                           # horizontal alignment
    if not (flags & 0x80):
        r.bit_short()                           # vertical alignment
    return {
        'insert': [round(x, 6), round(y, 6), round(elevation, 6)],
        'height': round(height, 6),
        'rotation': round(rotation, 6),
        'text': text,
    }


def _decode_mtext(r, ts, year=None):
    r2004 = year is not None and year <= 2004
    ins = r.read_3bd()
    r.read_3bd()                                # normal
    r.read_3bd()                                # x-axis direction
    r.bit_double()                              # rectangle width
    if not r2004:
        r.bit_double()                          # rectangle height (R2007+)
    height = r.bit_double()
    r.bit_short()                               # attachment point
    r.bit_short()                               # drawing direction
    r.bit_double()                              # extents height
    r.bit_double()                              # extents width
    if r2004:
        n = r.bit_short()
        text = _decode_legacy_str(r.raw(n).split(b'\x00', 1)[0]) if n > 0 else ''
    else:
        text = ts.read_variable_text() if ts else ''
    return {
        'insert': [round(v, 6) for v in ins],
        'height': round(height, 6),
        'rotation': 0.0,
        'text': text,
    }


def _decode_insert(r, hs, year):
    ins = r.read_3bd()
    flag = r.bits(2)
    if flag == 0:
        xs = r.double_le()
        ys = r.bit_double_default(xs)
        zs = r.bit_double_default(xs)
    elif flag == 1:
        xs = 1.0
        ys = r.bit_double_default(1.0)
        zs = r.bit_double_default(1.0)
    elif flag == 2:
        xs = r.double_le()
        ys = zs = xs
    else:
        xs = ys = zs = 1.0
    rotation = r.bit_double()
    r.bit_double()
    r.bit_double()
    r.bit_double()                              # extrusion 3BD
    has_atts = r.b()
    owned = 0
    if year >= 2004 and has_atts:
        owned = r.bit_long()
    block_header = hs.handle_ref(0)
    if has_atts:
        for _ in range(owned):
            hs.handle_ref(0)
        hs.handle_ref(0)                        # SEQEND
    return {
        'insert': [round(v, 6) for v in ins],
        'scale': [round(xs, 6), round(ys, 6), round(zs, 6)],
        'rotation': round(rotation, 6),
        'block_header_handle': block_header,
        'has_attribs': bool(has_atts),
    }


# ============================================================================
# 7. Local summary (container + objects)
# ============================================================================
def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def md5_file(path):
    h = hashlib.md5()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def read_local(path, max_texts=None, max_inserts=None):
    _t0 = time.perf_counter()
    w = DwgContainer(path)
    if not re.match(r'^AC\d{4}$', w.version or ''):
        raise ValueError(f'not a DWG file (bad version tag {w.version!r})')
    _log('stage', stage='header', ms=_ms(_t0), dwg_version=w.version,
         size=len(w.d))
    warnings = w.warnings
    year = YEAR_MAP.get(w.version)
    out = {
        'ok': True,
        'source': 'local',
        'file': {
            'name': os.path.basename(path),
            'size': os.path.getsize(path),
            'sha256': sha256_file(path),
        },
        'version': w.version,
        'year': year,
        'header': w.header_dict(),
    }
    if year is None or year < 2004:
        warnings.append(f'unsupported DWG version {w.version} (need AC1018+/R2004+)')
        out['warnings'] = warnings
        _log('local_summary', level='warn', status='unsupported_version',
             dwg_version=w.version, ms=_ms(_t0), warnings=len(warnings))
        return out

    w.read_page_map()
    _log('stage', stage='page_map', ms=_ms(_t0), pages=len(w.page_map))
    w.read_section_map()
    _log('stage', stage='section_map', ms=_ms(_t0), sections=len(w.sections))
    out['sections'] = [{'id': s['id'], 'name': s['name'], 'size': s['size'],
                        'pages': s['page_count']} for s in w.sections]

    handles_blob = w.read_section('AcDb:Handles')
    objs = w.read_section('AcDb:AcDbObjects')
    om = ObjectMap(handles_blob)
    _log('stage', stage='handles', ms=_ms(_t0), entries=len(om.entries), crc_bad=om.crc_bad)
    if om.crc_bad:
        warnings.append(f'Handles chunks crc mismatch: {om.crc_bad}')

    cls = []
    cls_by_num = {}
    try:
        maintenance = w.f40 if w.version == 'AC1032' else w.maintenance
        cls = parse_classes(w.read_section('AcDb:Classes'), w.version, maintenance)
        cls_by_num = {c['num']: c for c in cls}
        _log('stage', stage='classes', ms=_ms(_t0), count=len(cls))
    except Exception as e:  # noqa: BLE001
        warnings.append(f'Classes parse failed: {type(e).__name__}: {e}')
        _log('stage', stage='classes', level='warn', ms=_ms(_t0),
             error=f'{type(e).__name__}: {e}')

    layer_names = {}      # handle -> name
    block_names = {}      # handle -> name
    layout_names = []
    records = []
    obj_errors = 0
    handle_mismatch = 0
    parse_walk_fail = 0

    is_r2004 = w.version <= 'AC1018'
    for h, off in om.entries:
        try:
            size, i = read_modular_short_bytes(objs, off)
            if size <= 0:
                continue
            data_start = i * 8
            if is_r2004:
                # R2004 (AC1018): header = BS type, u32-LE bitsize, own handle;
                # handle stream starts at data_start + bitsize (no modular hbits)
                r = BitReader(objs, data_start)
                otype = r.bit_short()
                bitsize = r.short_le() | (r.short_le() << 16)
                ohand = r.handle_ref(0)
                hstart = data_start + bitsize
                hbits = size * 8 - bitsize
                if hstart < r.p or hstart > data_start + size * 8:
                    warnings.append(f'object {h:#x}: bad R2004 bitsize {bitsize}')
                    continue
            else:
                hbits, i = read_modular_char_bytes(objs, i)
                data_start = i * 8
                hstart = data_start + size * 8 - hbits
                if hstart < data_start:
                    warnings.append(f'object {h:#x}: bad handle section start')
                    continue
                r = BitReader(objs, data_start)
                otype = r.object_type()
                ohand = r.handle_ref(0)
            rec = {'handle': ohand, 'type_code': otype,
                   'type': type_name(otype, cls_by_num)}
            if ohand != h:
                handle_mismatch += 1
            # named table objects: name = first string in string stream
            if otype in (0x33, 0x31, 0x52):
                if is_r2004 and otype in (0x33, 0x31):
                    # R2004: inline name after 3-bit prefix + BS length + TV
                    _save = r.p
                    try:
                        _skip_eed(r)
                        r.bits(3)
                        _n = r.bit_short()
                        nm = _decode_legacy_str(r.raw(_n).split(b'\x00', 1)[0], w.codepage) if _n > 0 else ''
                    except Exception:
                        nm = ''
                    r.p = _save
                    rec['name'] = nm
                    if otype == 0x33:
                        layer_names[ohand] = nm
                    elif otype == 0x31:
                        block_names[ohand] = nm
                elif otype == 0x52:
                    nm = '' if is_r2004 else _pick_layout_name(_read_string_list(objs, hstart, 8))
                    rec['name'] = nm
                    if nm:
                        layout_names.append(nm)
                else:
                    try:
                        nm = _first_string(objs, hstart)
                    except Exception:
                        nm = ''
                    rec['name'] = nm
                    if otype == 0x33:
                        layer_names[ohand] = nm
                    elif otype == 0x31:
                        block_names[ohand] = nm
            # skip EED to reach object data
            try:
                _skip_eed(r)
            except Exception:
                parse_walk_fail += 1
                records.append(rec)
                continue
            if is_entity_code(otype, cls_by_num):
                rec['is_entity'] = True
                try:
                    hs = BitReader(objs, hstart)
                    ss_start, ss_empty = set_position_by_flag(objs, hstart - 1)
                    ts = None if ss_empty else TextStream(objs, ss_start)
                    entmode, layer_handle, owner = _read_entity_common(r, hs, ohand, year)
                    rec['entmode'] = entmode
                    rec['layer_handle'] = layer_handle
                    rec['owner'] = owner
                    if otype == 1 and year >= 2004:      # TEXT
                        d = _decode_text(r, ts, year)
                        rec['detail'] = d
                    elif otype == 0x2C and year >= 2004:  # MTEXT
                        d = _decode_mtext(r, ts, year)
                        rec['detail'] = d
                    elif otype == 7 and year >= 2004:     # INSERT
                        d = _decode_insert(r, hs, year)
                        rec['detail'] = d
                except Exception:
                    parse_walk_fail += 1
            records.append(rec)
        except Exception as e:  # noqa: BLE001
            obj_errors += 1
            if obj_errors <= 20:
                warnings.append(f'object {h:#x} off {off:#x}: {type(e).__name__}: {e}')

    _log('stage', stage='objects', ms=_ms(_t0), records=len(records),
         walk_failures=parse_walk_fail, envelope_errors=obj_errors,
         handle_mismatch=handle_mismatch)
    if handle_mismatch:
        warnings.append(f'object handle mismatch: {handle_mismatch}')
    if parse_walk_fail:
        warnings.append(f'object data walk failures: {parse_walk_fail}')
    if obj_errors:
        warnings.append(f'object envelope errors: {obj_errors}')

    def layer_of(rec):
        lh = rec.get('layer_handle')
        if lh is None:
            return None
        nm = layer_names.get(lh)
        if nm is None:
            return f'#{lh:x}'
        return nm

    # --- entity counts: model + paper space (= ODA/ezdxf entity_count scope) ---
    layout_block_re = re.compile(r'^\*(Model_Space|Paper_Space\d*)$')
    struct_types = {'BLOCK', 'ENDBLK'}

    def is_layout_member(rec):
        if not rec.get('is_entity'):
            return False
        em = rec.get('entmode')
        if em in (1, 2):
            return True
        if em == 0:
            own = rec.get('owner')
            return bool(layout_block_re.match(block_names.get(own, '') or ''))
        return False

    def norm_entity_type(t):
        if t.startswith('DIMENSION_'):
            return 'DIMENSION'
        if t.startswith('POLYLINE_'):
            return 'POLYLINE'
        if t in ('PDFUNDERLAY', 'PDFREFERENCE'):
            return 'PDFREFERENCE'
        if t == 'OLE2FRAME':
            return 'OLE2FRAME'
        return t

    ent = [r for r in records
           if is_layout_member(r) and r['type'] not in struct_types]
    by_type = Counter(norm_entity_type(r['type']) for r in ent)
    by_layer = defaultdict(Counter)
    layer_unknown = 0
    for r in ent:
        ln = layer_of(r)
        if ln is None or ln.startswith('#'):
            layer_unknown += 1
        by_layer[ln or '?'][norm_entity_type(r['type'])] += 1
    if layer_unknown:
        warnings.append(f'entities with unresolved layer handle: {layer_unknown}')

    # --- texts ---
    texts = []
    texts_total = 0
    for r in ent:
        d = r.get('detail')
        if r['type'] in ('TEXT', 'MTEXT') and d is not None:
            texts_total += 1
            if max_texts is None or len(texts) < max_texts:
                texts.append({
                    'type': r['type'],
                    'text': d.get('text', ''),
                    'layer': layer_of(r),
                    'space': 'Model' if r.get('entmode') == 2 else 'Paper',
                    'insert': d.get('insert'),
                    'height': d.get('height'),
                    'rotation': d.get('rotation'),
                    'handle': f'{r["handle"]:x}',
                })

    # --- inserts & blocks ---
    inserts = []
    inserts_total = 0
    ins_by_bheader = Counter()
    for r in ent:
        d = r.get('detail')
        if r['type'] in ('INSERT', 'MINSERT') and d is not None:
            inserts_total += 1
            bh = d.get('block_header_handle')
            ins_by_bheader[bh] += 1
            if max_inserts is None or len(inserts) < max_inserts:
                inserts.append({
                    'name': block_names.get(bh, f'#{bh:x}' if bh else '?'),
                    'layer': layer_of(r),
                    'space': 'Model' if r.get('entmode') == 2 else 'Paper',
                    'insert': d.get('insert'),
                    'scale': d.get('scale'),
                    'rotation': d.get('rotation'),
                    'has_attribs': d.get('has_attribs'),
                    'block_header_handle': f'{bh:x}' if bh is not None else None,
                })

    blocks = []
    for bh, nm in block_names.items():
        if layout_block_re.match(nm or ''):
            continue
        blocks.append({'name': nm, 'handle': f'{bh:x}',
                       'insert_count': int(ins_by_bheader.get(bh, 0))})
    blocks.sort(key=lambda b: (-b['insert_count'], b['name']))

    if not layout_names:
        # fall back to layout block names (*Paper_Space*)
        _lc = 0
        for bh, nm in block_names.items():
            m = re.match(r'^\*Paper_Space(\d*)$', nm)
            if m:
                _lc += 1
                layout_names.append('Layout' + (m.group(1) or str(_lc)))
        if layout_names:
            warnings.append('layouts derived from *Paper_Space blocks (no LAYOUT objects decoded)')
    if not layout_names:
        layout_names = ['Model']

    all_types = Counter(r['type'] for r in records)

    out.update({
        'layers': list(layer_names.values()),
        'layer_details': [{'handle': f'{h:x}', 'name': n}
                          for h, n in layer_names.items()],
        'entity_count': {
            'total': len(ent),
            'by_type': dict(sorted(by_type.items())),
            'by_layer': {k: dict(sorted(v.items())) for k, v in sorted(by_layer.items())},
            'scope': 'model+paper-space entities (entmode 1/2)',
        },
        'object_count': {'total': len(records),
                         'by_type': dict(sorted(all_types.items()))},
        'texts': texts,
        'texts_total': texts_total,
        'texts_truncated': texts_total > len(texts),
        'inserts': inserts,
        'inserts_total': inserts_total,
        'inserts_truncated': inserts_total > len(inserts),
        'blocks': blocks,
        'block_count': len(blocks),
        'layouts': layout_names,
        'bbox': None,
        'handles': {'count': len(om.entries), 'crc_bad': om.crc_bad},
        'classes': len(cls),
        'warnings': warnings,
    })
    if year < 2010:
        warnings.append('detail decode (TEXT/MTEXT/INSERT) verified on R2010+; AC1018/R2004 natively supported; other older versions best effort')
    if not warnings:
        out['warnings'] = []
    _log('local_summary', ms=_ms(_t0), dwg_version=w.version, year=year,
         sections=len(w.sections), handles=len(om.entries), handles_crc_bad=om.crc_bad,
         classes=len(cls), objects=len(records), entity_total=len(ent),
         objects_text=all_types.get('TEXT', 0), objects_mtext=all_types.get('MTEXT', 0),
         objects_insert=all_types.get('INSERT', 0), objects_layout=all_types.get('LAYOUT', 0),
         texts_total=texts_total, inserts_total=inserts_total, block_count=len(blocks),
         layout_count=len(layout_names), layer_count=len(layer_names),
         warning_count=len(warnings), warnings_sample=warnings[:10],
         by_type=dict(sorted(by_type.items())))
    return out


# ============================================================================
# 8. Remote high-precision path: user-supplied converter service (ODA File Converter + ezdxf)
# ============================================================================
def _safe_url(u):
    """Strip token-like query params before logging a URL."""
    return re.sub(r'(?i)((?:token|key|api_key|apikey)=)[^&]+', r'\1<redacted>', str(u))


def call_oda(path, url=None, token=None, timeout=180):
    url = (url or DEFAULT_ODA_URL or '').rstrip('/')
    if not url:
        raise ValueError('--oda requires a service URL: pass --oda-url or set DWG_SVC_URL')
    token = token if token is not None else DEFAULT_ODA_TOKEN
    target = f'{url}/convert'
    t0 = time.perf_counter()
    try:
        fsize = os.path.getsize(path)
    except Exception:
        fsize = None
    _log('oda_request', url=_safe_url(target), timeout=timeout, file_size=fsize)
    boundary = '----dwgr' + uuid.uuid4().hex
    try:
        with open(path, 'rb') as f:
            payload = f.read()
        name = os.path.basename(path).replace('"', '_')
        body = (
            f'--{boundary}\r\n'
            f'Content-Disposition: form-data; name="file"; filename="{name}"\r\n'
            f'Content-Type: application/octet-stream\r\n\r\n'
        ).encode() + payload + f'\r\n--{boundary}--\r\n'.encode()
        req = urllib.request.Request(target, data=body, method='POST')
        req.add_header('Content-Type', f'multipart/form-data; boundary={boundary}')
        if token:
            req.add_header('X-Token', token)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, 'status', None)
            raw = resp.read().decode('utf-8')
        _log('oda_response', status=status, ms=_ms(t0), bytes=len(raw), fallback=False)
        return json.loads(raw)
    except urllib.error.HTTPError as e:
        try:
            err_body = e.read().decode('utf-8', 'replace')[:300]
        except Exception:
            err_body = ''
        _log('oda_error', level='error', status=e.code, error=str(e),
             body_preview=err_body, ms=_ms(t0), fallback=False)
        raise
    except Exception as e:
        _log('oda_error', level='error', error_type=type(e).__name__, error=str(e),
             ms=_ms(t0), fallback=False)
        raise


def normalize_oda(oda, local_file=None, local_version=None):
    ec = oda.get('entity_count', {})
    blocks = []
    ins_by_name = Counter(i.get('name', '') for i in oda.get('inserts', []))
    for b in oda.get('blocks', []):
        blocks.append({
            'name': b.get('name', ''),
            'insert_count': int(ins_by_name.get(b.get('name', ''), 0)),
            'entity_count': b.get('entity_count'),
            'attdefs': b.get('attdefs', []),
        })
    return {
        'ok': bool(oda.get('ok', True)),
        'source': 'oda (remote converter service)',
        'file': local_file or oda.get('file'),
        'version': (oda.get('meta') or {}).get('acadver') or local_version,
        'header': oda.get('meta', {}),
        'layers': [l['name'] for l in oda.get('layers', [])],
        'layer_details': oda.get('layers', []),
        'entity_count': ec,
        'object_count': None,
        'texts': oda.get('texts', []),
        'texts_total': oda.get('texts_total', len(oda.get('texts', []))),
        'inserts': oda.get('inserts', []),
        'inserts_total': oda.get('inserts_total', len(oda.get('inserts', []))),
        'blocks': blocks,
        'block_count': oda.get('block_count', len(blocks)),
        'layouts': [l.get('name') for l in oda.get('layouts', [])],
        'bbox': oda.get('bbox'),
        'conversion': oda.get('conversion'),
        'warnings': oda.get('warnings', []),
    }


def compare_local_oda(local, oda):
    """Diff local parser vs ODA summary (compact)."""
    res = {}

    ll = set(local.get('layers', []))
    ol = {x if isinstance(x, str) else x.get('name')
          for x in oda.get('layers', []) if x}
    res['layers'] = {
        'local': len(ll), 'oda': len(ol), 'equal': ll == ol,
        'missing_in_local': sorted(ol - ll)[:20],
        'extra_in_local': sorted(ll - ol)[:20],
    }

    lb = local.get('entity_count', {}).get('by_type', {})
    ob = oda.get('entity_count', {}).get('by_type', {})
    diff = {}
    for k in sorted(set(lb) | set(ob)):
        a, b = lb.get(k, 0), ob.get(k, 0)
        if a != b:
            diff[k] = [a, b]
    res['entity_by_type'] = {
        'local_total': local.get('entity_count', {}).get('total'),
        'oda_total': oda.get('entity_count', {}).get('total'),
        'diff_types': diff,
        'equal': not diff and local.get('entity_count', {}).get('total') == oda.get('entity_count', {}).get('total'),
    }

    lt = [t.get('text', '') for t in local.get('texts', [])]
    ot = [t.get('text', '') for t in oda.get('texts', [])]
    res['texts'] = {
        'local_total': local.get('texts_total'),
        'oda_total': oda.get('texts_total'),
        'text_multiset_equal': Counter(lt) == Counter(ot),
        'only_in_local': list((Counter(lt) - Counter(ot)).elements())[:10],
        'only_in_oda': list((Counter(ot) - Counter(lt)).elements())[:10],
    }

    def block_key(n):
        n = n or ''
        return re.sub(r'\d+$', '', n) if n.startswith('*') else n

    lbk = Counter(block_key(b['name']) for b in local.get('blocks', []))
    obk = Counter(block_key(b['name']) for b in oda.get('blocks', []))
    res['blocks'] = {
        'local': sum(lbk.values()), 'oda': sum(obk.values()), 'equal': lbk == obk,
        'diff': {k: [lbk.get(k, 0), obk.get(k, 0)]
                 for k in sorted(set(lbk) | set(obk)) if lbk.get(k) != obk.get(k)},
        'note': 'anonymous *D/*T/*U blocks normalized by prefix (ODA DXF adds numeric suffix)',
    }

    lly = set(local.get('layouts', []))
    oly = {x for x in oda.get('layouts', []) if x}
    res['layouts'] = {
        'local': sorted(lly), 'oda': sorted(oly),
        'missing_in_local': sorted(oly - lly)[:10],
        'extra_in_local': sorted(lly - oly)[:10],
    }
    return res


# ============================================================================
# 9. Filters / Markdown / CLI
# ============================================================================
def apply_filters(data, types=None, layer=None, limit=None):
    """--type / --layer / --limit query over texts + inserts."""
    if not types and not layer and limit is None:
        return data
    tl = {t.upper() for t in types} if types else None
    items = []
    for t in data.get('texts', []):
        if tl and t['type'].upper() not in tl:
            continue
        if layer is not None and t.get('layer') != layer:
            continue
        items.append(t)
    for i in data.get('inserts', []):
        if tl and 'INSERT' not in tl and 'MINSERT' not in tl:
            continue
        if layer is not None and i.get('layer') != layer:
            continue
        items.append(i)
    if limit is not None and limit >= 0:
        items = items[:limit]
    res = {
        'ok': data.get('ok'),
        'source': data.get('source'),
        'file': data.get('file'),
        'query': {'type': types, 'layer': layer, 'limit': limit},
        'count': len(items),
        'items': items,
    }
    return res


def _query_to_markdown(d):
    """Markdown for the filtered query shape returned by apply_filters()."""
    q = d.get('query') or {}
    f = d.get('file') or {}
    L = [f"# DWG 查询 — {f.get('name', '?')}", '']
    L.append(f"- 文件: {f.get('name')} · 来源: {d.get('source')} · 筛选: "
             f"type={q.get('type')} layer={q.get('layer')} limit={q.get('limit')} · 命中 {d.get('count')} 条")
    L.append('')
    for it in d.get('items', []):
        if it.get('type'):
            ins = it.get('insert') or [None, None]
            L.append(f"- [{it.get('type')}] L={it.get('layer')} ({it.get('space')}) @({ins[0]},{ins[1]}) "
                     f"h={it.get('height')} :: {str(it.get('text', '')).replace(chr(10), ' / ')[:200]}")
        else:
            L.append(f"- [INSERT] {it.get('name')} L={it.get('layer')} @{it.get('insert')}")
    return '\n'.join(L)


def to_markdown(d):
    if 'items' in d and 'entity_count' not in d:
        return _query_to_markdown(d)
    L = []
    f = d.get('file', {})
    L.append(f"# DWG 摘要 — {f.get('name', '?')}")
    L.append('')
    L.append(f"- 文件: {f.get('name')} · {f.get('size')} B · sha256 `{str(f.get('sha256'))[:16]}…`")
    L.append(f"- 版本: **{d.get('version')}** ({d.get('year')}) · 来源: {d.get('source')}")
    h = d.get('header', {})
    if 'codepage_0x13' in h:
        L.append(f"- header: codepage {h.get('codepage_0x13')} · appver 0x{int(h.get('app_version_0x11') or 0):x} · "
                 f"maint 0x{int(h.get('maintenance_0x3c') or 0):x} · sections {len(d.get('sections', []))}")
    ec = d.get('entity_count', {})
    L.append(f"- 图层: {len(d.get('layers', []))} · 实体: {ec.get('total')} · 文本: {d.get('texts_total')} · "
             f"块: {d.get('block_count')} · 布局: {', '.join(d.get('layouts', []) or []) or '-'} · handles: "
             f"{(d.get('handles') or {}).get('count', '-')}")
    if d.get('conversion'):
        c = d['conversion']
        L.append(f"- 转换器: {c.get('converter')} ({c.get('out_version')})")
    L.append('')
    if d.get('layers'):
        L.append('## 图层')
        L.append(', '.join(str(x) for x in d.get('layers')[:200]))
        L.append('')
    bt = ec.get('by_type', {})
    if bt:
        L.append('## 实体计数（模型+图纸空间）')
        L.append(f"{ec.get('total')} = " + ', '.join(f"{k} {v}" for k, v in sorted(bt.items(), key=lambda kv: -kv[1])))
        L.append('')
    bl = d.get('blocks', [])
    if bl:
        L.append(f"## 块（{len(bl)}）")
        for b in bl[:30]:
            L.append(f"- {b.get('name')} ×{b.get('insert_count', 0)}")
        if len(bl) > 30:
            L.append(f"- … 其余 {len(bl) - 30} 个")
        L.append('')
    tx = d.get('texts', [])
    if tx:
        L.append(f"## 文本（共 {d.get('texts_total')}，列前 {min(len(tx), 80)}）")
        for t in tx[:80]:
            ins = t.get('insert') or [None, None, None]
            L.append(f"- [{t.get('type')}] L={t.get('layer')} ({t.get('space')}) @({ins[0]},{ins[1]}) "
                     f"h={t.get('height')} :: {t.get('text', '').replace(chr(10), ' / ')[:200]}")
        if d.get('texts_total', 0) > 80:
            L.append(f"- … 其余 {d.get('texts_total', 0) - 80} 条用 --json 或 --limit 查")
        L.append('')
    bb = d.get('bbox')
    if bb:
        L.append(f"## bbox\nmin {bb.get('min')} max {bb.get('max')}")
    w = d.get('warnings') or []
    if w:
        L.append(f"## warnings ({len(w)})")
        for x in w[:15]:
            L.append(f"- {x}")
    return '\n'.join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description='Lightweight DWG reader / LLM extractor (stdlib only)')
    ap.add_argument('file', help='input .dwg')
    ap.add_argument('--json', action='store_true', help='full JSON (no truncation)')
    ap.add_argument('--md', action='store_true', help='Markdown summary for LLM reading')
    ap.add_argument('--type', help='filter: object types, e.g. TEXT,MTEXT,INSERT')
    ap.add_argument('--layer', help='filter: layer name')
    ap.add_argument('--limit', type=int, help='filter: max items')
    ap.add_argument('--oda', action='store_true', help='use a remote converter service (ODA+ezdxf) instead of local parse')
    ap.add_argument('--compare', action='store_true', help='with --oda: compare local vs ODA')
    ap.add_argument('--oda-url', default=None, help='converter service base URL (default: env DWG_SVC_URL)')
    ap.add_argument('--oda-token', default=None, help='optional token sent as X-Token (default: env DWG_SVC_TOKEN)')
    ap.add_argument('--log', help='JSON Lines log file (default ~/.dwg-read-logs/dwg_read.log)')
    ap.add_argument('--log-dir', help='log directory (writes dwg_read.log inside)')
    ap.add_argument('--no-log', action='store_true', help='disable logging')
    ap.add_argument('--debug', action='store_true', help='verbose (debug) log events')
    args = ap.parse_args(argv)

    _setup_logging(args)
    t0 = time.perf_counter()
    raw_argv = list(sys.argv) if argv is None else ['dwg_read.py'] + [str(x) for x in argv]
    rc = 0
    try:
        _log('start', cmdline=_sanitize_cmdline(raw_argv), mode=('oda' if args.oda else 'local'),
             debug=bool(args.debug))
        if not os.path.isfile(args.file):
            raise FileNotFoundError(f'no such file: {args.file}')
        try:
            st = os.stat(args.file)
            _log('file', path=os.path.abspath(args.file), size=st.st_size,
                 mtime=int(st.st_mtime), md5=md5_file(args.file))
        except Exception as e:  # noqa: BLE001
            _log('file', level='warn', path=os.path.abspath(args.file),
                 error=f'{type(e).__name__}: {e}')

        def load_local():
            return read_local(args.file,
                              max_texts=None if args.json else 500,
                              max_inserts=None if args.json else 200)

        if args.oda:
            oda = call_oda(args.file, args.oda_url, args.oda_token)
            if args.compare:
                loc = load_local()
                norm = normalize_oda(oda, loc['file'], loc['version'])
                out = {'ok': True, 'source': 'compare',
                       'compare': compare_local_oda(loc, norm),
                       'local': loc, 'oda': norm}
            else:
                out = normalize_oda(oda)
        else:
            out = load_local()

        if args.type or args.layer or args.limit is not None:
            out = apply_filters(out, args.type.split(',') if args.type else None,
                                args.layer, args.limit)

        if args.md:
            print(to_markdown(out))
        else:
            print(json.dumps(out, ensure_ascii=False, indent=1 if args.json else None,
                             default=str))
        rc = 0
    except FileNotFoundError as e:
        rc = 2
        print(json.dumps({'ok': False, 'error': f'no such file: {args.file}'}, ensure_ascii=False))
        _log('error', level='error', error_type='FileNotFoundError', error=str(e),
             traceback=traceback.format_exc())
    except Exception as e:  # noqa: BLE001
        rc = 1
        print(json.dumps({'ok': False, 'error': f'{type(e).__name__}: {e}'}, ensure_ascii=False))
        _log('error', level='error', error_type=type(e).__name__, error=str(e),
             traceback=traceback.format_exc())
    finally:
        _log('finish', exit_code=rc, total_ms=_ms(t0))
        if _LOG is not None:
            try:
                print(f'log: {_LOG.path}', file=sys.stderr)
            except Exception:
                pass
    return rc


if __name__ == '__main__':
    sys.exit(main())
