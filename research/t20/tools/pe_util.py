#!/usr/bin/env python3
"""PE analysis helper for acdb25.dll / accore.dll (S36)."""
import pefile
from capstone import Cs, CS_ARCH_X86, CS_MODE_64, CS_OPT_SYNTAX_INTEL

BASE = '/opt/data/dwg-re/research/'
ACDB = BASE + 'extract2025/adix_shared/VFS/ProgramFilesCommonX64/Autodesk%20Shared/AcDwgFilter/acdb25.dll'
ACCORE = BASE + 'extract2025/adix_acad/VFS/ProgramFilesX64/Autodesk/AutoCAD%202025/accore.dll'


class Bin:
    def __init__(self, path):
        self.path = path
        self.pe = pefile.PE(path)
        self.base = self.pe.OPTIONAL_HEADER.ImageBase
        self.data = open(path, 'rb').read()
        self.md = Cs(CS_ARCH_X86, CS_MODE_64)
        self.md.detail = True
        self.secs = []
        for s in self.pe.sections:
            self.secs.append((s.Name.decode().rstrip('\x00'), self.base + s.VirtualAddress,
                              self.base + s.VirtualAddress + s.Misc_VirtualSize,
                              s.PointerToRawData, s.SizeOfRawData))
        self.exports = {}
        self.export_names = {}
        self.pe.parse_data_directories(directories=[
            pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_EXPORT'],
            pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_IMPORT']])
        if hasattr(self.pe, 'DIRECTORY_ENTRY_EXPORT'):
            for sym in self.pe.DIRECTORY_ENTRY_EXPORT.symbols:
                if sym.name:
                    n = sym.name.decode('utf-8', 'replace')
                    self.export_names[n] = self.base + sym.address
                    self.exports[self.base + sym.address] = n

    def va2off(self, va):
        for n, a, b, off, raw in self.secs:
            if a <= va < b:
                return off + (va - a)
        return None

    def off2va(self, off):
        for n, a, b, p, raw in self.secs:
            if p <= off < p + raw:
                return a + (off - p)
        return None

    def read(self, va, n):
        o = self.va2off(va)
        return self.data[o:o + n]

    def find_strings(self, s):
        res = []
        for enc in ('utf-16le', 'ascii', 'utf-8'):
            b = s.encode(enc)
            i = 0
            while True:
                i = self.data.find(b, i)
                if i < 0:
                    break
                va = self.off2va(i)
                if va is not None:
                    res.append((enc, va, i))
                i += 1
        return res

    def dis(self, va, nbytes=256, stop_ret=True):
        code = self.read(va, nbytes)
        out = []
        for ins in self.md.disasm(code, va):
            out.append(ins)
            if stop_ret and ins.mnemonic in ('ret', 'int3'):
                break
        return out

    def dis_txt(self, va, nbytes=256):
        lines = []
        for ins in self.dis(va, nbytes):
            res = ''
            if ins.mnemonic in ('call', 'jmp', 'je', 'jne', 'jz', 'jnz', 'jg', 'jl', 'jge', 'jle', 'ja', 'jb', 'jae', 'jbe', 'js', 'jns', 'jo', 'jno', 'jp', 'jnp', 'jmp') and ins.operands:
                op = ins.operands[0]
                if op.type == 2:  # imm
                    res = '  ; -> ' + hex(op.imm)
                    if op.imm in self.export_names:
                        res += ' ' + self.export_names[op.imm]
            lines.append(f'{ins.address:012x}:  {ins.mnemonic:8s} {ins.op_str}{res}')
        return '\n'.join(lines)


if __name__ == '__main__':
    import sys
    b = Bin(ACDB if (len(sys.argv) < 2 or sys.argv[1] != 'accore') else ACCORE)
    if len(sys.argv) >= 3 and sys.argv[2].startswith('0x'):
        va = int(sys.argv[2], 16)
        n = int(sys.argv[3], 16) if len(sys.argv) > 3 else 256
        print(b.dis_txt(va, n))
