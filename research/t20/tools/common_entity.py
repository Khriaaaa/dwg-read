import sys, struct; sys.path.insert(0,'.')
from r2004_reader import Dwg
from dwg_objects import ObjectMap
from dwg_classes_objects import parse_object_header
class BR:
    def __init__(self,data,bit): self.d=data; self.p=bit
    def bits(self,n):
        v=0
        for i in range(n): v=(v<<1)|((self.d[(self.p+i)//8]>>(7-(self.p+i)%8))&1)
        self.p+=n; return v
    def byte(self): return self.bits(8)
    def bshort(self):
        c=self.bits(2)
        if c==0: return self.byte()|(self.byte()<<8)
        if c==1: return self.byte()
        if c==2: return 0
        return 256
    def blong(self):
        c=self.bits(2)
        if c==0: return struct.unpack('<I',bytes(self.byte() for _ in range(4)))[0]
        if c==1: return self.byte()
        if c==2: return 0
        raise Exception('blong3')
    def bdouble(self):
        c=self.bits(2)
        if c==0: return struct.unpack('<d',bytes(self.byte() for _ in range(8)))[0]
        if c==1: return 1.0
        if c==2: return 0.0
        raise Exception('bd3')
    def handle(self,base=0):
        form=self.byte(); code=form>>4; cnt=form&0xF
        def rh(n):
            v=0
            for _ in range(n): v=(v<<8)|self.byte()
            return v
        if code<=5: return rh(cnt)
        if code==6: return base+1
        if code==8: return base-1
        if code==0xA: return base+rh(cnt)
        if code==0xC: return base-rh(cnt)
        raise Exception(f'handle code {code:#x} form={form:#x}')

def parse_entity_common(objs, hd, verbose=False):
    r=BR(objs, hd['header_end_bit']-2)
    hr=BR(objs, hd['handle_stream_start'])
    gfx=r.bits(1)
    if gfx:
        n=r.bits(3); sz=0
        for i in range(n): sz|=r.byte()<<(8*i)
        for _ in range(sz): r.byte()
    entmode=r.bits(2)
    if entmode==0: owner=hr.handle(hd['handle'])
    else: owner=None
    nreact=r.blong(); reactors=[hr.handle() for _ in range(nreact)]
    xdmiss=r.bits(1); xdict=None if xdmiss else hr.handle()
    hasds=r.bits(1)
    size=r.bshort(); color=None; transp=None
    if size!=0:
        flags=size & 0xff00
        if flags&0x4000: color='byblock'
        elif flags&0x8000: color=r.blong()
        else: color=size & 0x3fff
        if flags&0x2000: transp=r.blong()
    ltscale=r.bdouble()
    layer=hr.handle()
    ltf=r.bits(2); ltype=hr.handle() if ltf==3 else None
    mf=r.bits(2); material=hr.handle() if mf==3 else None
    shadow=r.byte()
    pf=r.bits(2); plotstyle=hr.handle() if pf==3 else None
    extra=[]
    for k in range(3):
        b=r.bits(1)
        extra.append(hr.handle() if b else None)
    invis=r.bshort(); lw=r.byte()
    res=dict(entmode=entmode,owner=owner,nreact=nreact,reactors=reactors,xdmiss=xdmiss,xdict=xdict,
             hasds=hasds,color=color,transp=transp,ltscale=ltscale,layer=layer,ltf=ltf,ltype=ltype,
             mf=mf,material=material,shadow=shadow,pf=pf,plotstyle=plotstyle,extra=extra,
             invis=invis,lw=lw,data_end_bit=r.p,handle_pos=hr.p,gfx=gfx)
    return res
if __name__=='__main__':
    w=Dwg('/opt/data/cache/scratch/vmup/TZ2018.dwg')
    objs=w.read_section('AcDb:AcDbObjects'); om=ObjectMap(w.read_section('AcDb:Handles'))
    for h,off in om.entries:
        if h not in (0x2bc,0x16a): continue
        hd=parse_object_header(objs,off); res=parse_entity_common(objs,hd)
        print(hex(h),hex(hd['type']),hd['size'],'start_end',hd['header_end_bit'],'endbit',res['data_end_bit'],'delta',res['data_end_bit']-hd['header_end_bit'],'endmod',res['data_end_bit']%8,'handlepos',res['handle_pos'])
        print({k:hex(v) if isinstance(v,int) and k not in('data_end_bit','handle_pos','gfx','nreact','entmode','xdmiss','hasds','shadow','invis','lw','color','transp') else v for k,v in res.items()})
        # next bits
        p=res['data_end_bit']; bs=''.join(str((objs[(p+i)//8]>>(7-(p+i)%8))&1) for i in range(64))
        print('nextbits',bs)
