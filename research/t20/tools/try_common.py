import sys, struct; sys.path.insert(0,'.')
from r2004_reader import Dwg
from dwg_objects import ObjectMap
from dwg_classes_objects import parse_object_header
w=Dwg('/opt/data/cache/scratch/vmup/TZ2018.dwg')
objs=w.read_section('AcDb:AcDbObjects'); om=ObjectMap(w.read_section('AcDb:Handles'))
off=dict(om.entries)[0x2bc]; hd=parse_object_header(objs,off); print(hd)
class BR:
    def __init__(self,data,bit):
        self.d=data; self.p=bit
    def bits(self,n):
        v=0
        for i in range(n):
            b=(self.d[(self.p+i)//8]>>(7-(self.p+i)%8))&1
            v=(v<<1)|b
        self.p+=n; return v
    def byte(self): return self.bits(8)
    def _read_short_le(self): return self.byte() | (self.byte()<<8)
    def bshort(self):
        c=self.bits(2)
        if c==0: return self._read_short_le()
        if c==1: return self.byte()
        if c==2: return 0
        return 256
    def blong(self):
        c=self.bits(2)
        if c==0: return struct.unpack('<I',bytes(self.byte() for _ in range(4)))[0]
        if c==1: return self.byte()
        if c==2: return 0
        raise Exception('blong 3')
    def bdouble(self):
        c=self.bits(2)
        if c==0: return struct.unpack('<d',bytes(self.byte() for _ in range(8)))[0]
        if c==1: return 1.0
        if c==2: return 0.0
        raise Exception('bdouble 3')
    def handle(self,base=0):
        form=self.byte(); code=form>>4; counter=form&0xF
        def rh(n):
            v=0
            for _ in range(n): v=(v<<8)|self.byte()
            return v
        if code<=5: return rh(counter)
        if code==6: return base+1
        if code==8: return base-1
        if code==0xA: return base+rh(counter)
        if code==0xC: return base-rh(counter)
        raise Exception(f'handle code {code:#x}')

r=BR(objs, hd['header_end_bit'])
# header_end after 2 bits -> rewind 2 bits (graphic flag + first bit?) Actually parser consumed 2 bits after EED. rewind 2.
r.p -= 2
print('start bit',r.p,'byte',r.p//8,'mod',r.p%8)
gfx=r.bits(1); print('graphic',gfx)
if gfx:
    # R2010+ BLL size = ReadBitLongLong: 3 bits size then bytes? source read3bits + bytes
    n=r.bits(3); print('gfx size nbytes',n)
    sz=0
    for i in range(n): sz |= r.byte()<<(i*8)
    print('gfx size',sz)
    for _ in range(sz): r.byte()
# readEntityMode
entmode=r.bits(2); print('entmode',entmode)
if entmode==0:
    print('owner', hex(r.handle(0)))
# readReactorsAndDictionaryHandle
nreact=r.blong(); print('nreact',nreact)
for i in range(nreact): print(' reactor',hex(r.handle(0)))
flag=r.bits(1); print('xdict_missing',flag)
if not flag: print('xdict',hex(r.handle(0)))
hasds=r.bits(1); print('hasds',hasds)
# color ReadEnColor
size=r.bshort(); print('color bshort',hex(size))
if size!=0:
    flags=size & 0xff00
    if flags&0x4000: print(' color byblock/book')
    elif flags&0x8000: print(' rgb',hex(r.blong()))
    else: print(' color index',size&0x3fff)
    if flags&0x2000: print(' transp',hex(r.blong()))
# ltype scale
print('ltypescale',r.bdouble())
print('layer',hex(r.handle(0)))
lf=r.bits(2); print('ltypeflags',lf)
if lf==3: print('ltype',hex(r.handle(0)))
mf=r.bits(2); print('material flags',mf)
if mf==3: print('material',hex(r.handle(0)))
print('shadow',r.byte())
pf=r.bits(2); print('plotstyle flags',pf)
if pf==3: print('plotstyle',hex(r.handle(0)))
b1=r.bits(1); print('r2010 b1',b1)
for i in range(3):
    if b1 if i==0 else True:
        pass
# need exactly: bit has full visual style; if -> handle; bit; if -> handle; bit; if -> handle
# above b1 is first. implement loop:
if b1: print(' vs handle',hex(r.handle(0)))
for k in range(2):
    b=r.bits(1)
    if b: print(' b handle',hex(r.handle(0)))
print('invisible bshort',r.bshort())
print('lineweight',r.byte())
print('END bit',r.p,'delta from base',r.p-hd['header_end_bit'],'byte',r.p/8,'mod',r.p%8)
# dump next 64 bits and bytes aligned at this bit
s=''.join(str((objs[(r.p+i)//8]>>(7-(r.p+i)%8))&1) for i in range(96))
print('next96',s)
