#!/usr/bin/env python3
"""Function-level graph helper: parse .pdata, resolve function bounds & call targets."""
import struct
from capstone import Cs, CS_ARCH_X86, CS_MODE_64
from capstone.x86 import X86_OP_IMM, X86_OP_MEM
import pefile

BASE = '/opt/data/dwg-re/research/'
ACDB = BASE + 'extract2025/adix_shared/VFS/ProgramFilesCommonX64/Autodesk%20Shared/AcDwgFilter/acdb25.dll'
ACCORE = BASE + 'extract2025/adix_acad/VFS/ProgramFilesX64/Autodesk/AutoCAD%202025/accore.dll'


class PeX:
    def __init__(self, path):
        self.pe = pefile.PE(path)
        self.base = self.pe.OPTIONAL_HEADER.ImageBase
        self.data = open(path, 'rb').read()
        self.secs = []
        for s in self.pe.sections:
            self.secs.append((s.Name.decode().rstrip('\x00'), self.base + s.VirtualAddress,
                              self.base + s.VirtualAddress + max(s.Misc_VirtualSize, s.SizeOfRawData),
                              s.PointerToRawData, s.SizeOfRawData))
        self.exp = {}
        self.exp_by_name = {}
        self._parse_exports()
        # pdata -> function bounds
        self.funcs = []
        pdata = None
        for s in self.pe.sections:
            if s.Name.startswith(b'.pdata'):
                pdata = self.data[s.PointerToRawData:s.PointerToRawData + s.SizeOfRawData]
                break
        if pdata:
            for i in range(0, len(pdata) - 11, 12):
                b, e, _ = struct.unpack_from('<III', pdata, i)
                if b == 0 and e == 0:
                    continue
                self.funcs.append((self.base + b, self.base + e))
        self.funcs.sort()
        self.fstart = [f[0] for f in self.funcs]
        self.fend = {f[0]: f[1] for f in self.funcs}
        self.md = Cs(CS_ARCH_X86, CS_MODE_64)
        self.md.detail = True

    def _parse_exports(self):
        import struct as st
        dd = self.pe.OPTIONAL_HEADER.DATA_DIRECTORY[0]
        if not dd.VirtualAddress:
            return
        off = self._rva_off_raw(dd.VirtualAddress)
        raw = self.data[off:off + 40]
        _, _, _, _, _, nfuncs, nnames, af, an, ao = st.unpack('<IIIIIIIIII', raw[:40])
        off_f = self._rva_off_raw(af)
        off_n = self._rva_off_raw(an)
        off_o = self._rva_off_raw(ao)
        funcs = st.unpack_from(f'<{nfuncs}I', self.data, off_f)
        names = st.unpack_from(f'<{nnames}I', self.data, off_n)
        ords = st.unpack_from(f'<{nnames}H', self.data, off_o)
        for i in range(nnames):
            noff = self._rva_off_raw(names[i])
            if noff is None:
                continue
            end = self.data.find(b'\x00', noff)
            nm = self.data[noff:end].decode('utf-8', 'replace')
            rva = funcs[ords[i]]
            va = self.base + rva
            self.exp[va] = nm
            self.exp_by_name[nm] = va

    def _rva_off_raw(self, rva):
        for s in self.pe.sections:
            a = s.VirtualAddress
            b = a + max(s.Misc_VirtualSize, s.SizeOfRawData)
            if a <= rva < b:
                return s.PointerToRawData + (rva - a)
        return None

    def sec_of(self, va):
        for n, a, b, off, raw in self.secs:
            if a <= va < b:
                return n, off + (va - a)
        return None, None

    def read(self, va, n):
        _, off = self.sec_of(va)
        if off is None:
            return b''
        return self.data[off:off + n]

    def func_of(self, va):
        import bisect
        i = bisect.bisect_right(self.fstart, va) - 1
        if i >= 0 and self.funcs[i][0] <= va < self.funcs[i][1]:
            return self.funcs[i]
        return None

    def name(self, va):
        if va in self.exp:
            return self.exp[va]
        f = self.func_of(va)
        if f and f[0] in self.exp:
            return self.exp[f[0]] + f'+{va-f[0]:#x}'
        if f:
            return f'fn_{f[0]:x}'
        return '???'

    def fn_disasm(self, va, max_insns=2000):
        f = self.func_of(va)
        start, end = (f if f else (va, va + 0x400))
        code = self.read(start, min(end - start, 0x20000))
        out = []
        for ins in self.md.disasm(code, start):
            annot = ''
            if ins.mnemonic in ('call', 'jmp'):
                op = ins.operands[0]
                if op.type == X86_OP_IMM:
                    annot = f'  ; {self.name(op.imm)}'
                elif op.type == X86_OP_MEM and op.mem.base == 0:  # rip-relative
                    pass
            if len(out) >= max_insns:
                break
            out.append(ins)
        return out, start, end

    def disasm_txt(self, va, max_insns=2000, annotate=True):
        out = []
        f = self.func_of(va)
        start, end = (f if f else (va, va + 0x400))
        code = self.read(start, min(end - start, 0x20000))
        for ins in self.md.disasm(code, start):
            if len(out) >= max_insns:
                break
            annot = ''
            if annotate and ins.mnemonic in ('call', 'jmp') and ins.operands:
                op = ins.operands[0]
                if op.type == X86_OP_IMM:
                    annot = f'  ; {self.name(op.imm)}'
            out.append(f'{ins.address:012x}:  {ins.mnemonic:7s} {ins.op_str}{annot}')
        return '\n'.join(out), start, end

    def strings_at_mem(self, va):
        # decode utf-16/ascii at VA
        raw = self.read(va, 256)
        try:
            u = raw.decode('utf-16le', 'ignore').split('\x00')[0]
            if len(u) > 2:
                return u
        except Exception:
            pass
        return ''

    def xrefs_to(self, va, disasm_path):
        """Find lines in objdump text referencing 0x... address via comment or call/lea."""
        # caller handles grep externally; return regex targets
        return None


if __name__ == '__main__':
    import sys
    which = sys.argv[1] if len(sys.argv) > 1 else 'acdb'
    p = PeX(ACDB if which == 'acdb' else ACCORE)
    if len(sys.argv) > 2:
        va = int(sys.argv[2], 16)
        n = int(sys.argv[3]) if len(sys.argv) > 3 else 2000
        t, s, e = p.disasm_txt(va, n)
        print(f'; func {s:#x} .. {e:#x}  {p.name(s)}')
        print(t)
    else:
        print(len(p.funcs), 'functions,', len(p.exp), 'named exports')
