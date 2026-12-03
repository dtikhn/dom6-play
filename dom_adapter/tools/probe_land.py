"""Exploratory: apply the Dom5 serde_dom5 land layout to turn files."""
import sys
from dom_adapter.binio.cursor import Reader
from dom_adapter.fileformat.document import parse_document
from dom_adapter.fileformat.parsers import parse_body

def land(r):
    f={}
    f['name']=r.xstr(); f['name2']=r.xstr(); f['sites']=[r.u16() for _ in range(8)]; f['unrest']=r.u16()
    f['comrec']=r.u16(); f['unitrec']=r.u16()
    f['unk_0_1']=r.bytes(2).hex(); f['resources']=r.u8(); f['unk_0_2']=r.bytes(1).hex(); f['owner']=r.u16(); f['fortowner']=r.u16(); f['unk_after']=r.bytes(6).hex(); f['defense']=r.u8(); f['unk2_2']=r.bytes(8).hex()
    w=[]
    while True:
        k=r.i8()
        if k==-1: break
        w.append((k,r.u8(),r.u8()))
    f['waddafug']=w
    f['comrec_ids']=[r.u16() for _ in range(f['comrec'])]; f['unitrec_ids']=[r.u16() for _ in range(f['unitrec'])]
    f['comcost']=[r.u16() for _ in range(f['comrec'])]; f['unitcost']=[r.u16() for _ in range(f['unitrec'])]
    f['unk3_6']=[r.i16() for _ in range(4)]; f['population']=r.i16(); f['wall']=r.i16(); f['unk9_11']=[r.i16() for _ in range(3)]; f['unk12']=r.i8(); f['siege']=r.i8()
    f['geomask']=r.u32(); f['rubbish']=[r.i16() for _ in range(22)]; f['unk15_22']=[r.i32() for _ in range(8)]
    f['unk23']=r.xstr(); f['unk24']=r.xstr(); f['unk25_33']=[r.i16() for _ in range(9)]; f['unk34']=r.i32(); f['unk35_37']=[r.i8() for _ in range(3)]; f['supply']=r.i32(); f['unk39']=r.i32()
    f['unk40']=[r.i16() for _ in range(20)]; f['unk41']=r.i16()
    u42=[]
    while True:
        k=r.i8()
        if k==-1: break
        u42.append(k)
    f['unk42']=u42; f['unk43']=r.i16(); f['event_log']=r.xstr(); f['unk44']=r.i32(); f['unk45']=r.i16()
    n=r.u16(); gar=[] if n==0xffff else [r.i16() for _ in range(n)]
    f['garrison']=gar
    if gar: f['gar_sep']=r.i64()
    f['gar_cost']=[r.i16() for _ in range(len(gar))]
    f['unk46_49']=[r.i16() for _ in range(4)]
    ssl=[]
    while True:
        k=r.i16()
        if k==-1: break
        ssl.append((k,r.i8(),r.i8()))
    f['site_search']=ssl
    n=r.u16(); f['unk53']=[] if n==0xffff else [r.i32() for _ in range(n)]
    f['unk54']=r.i8(); f['sentinel']=r.i16()
    return f

if __name__=='__main__':
    fn=sys.argv[1]; count=int(sys.argv[2]) if len(sys.argv)>2 else 3; verbose='-v' in sys.argv
    d=open(fn,'rb').read(); doc=parse_document(d,parse_body)
    blob=doc.body.child('unparsed'); r=Reader(d, blob.offset)
    print('==',fn,'lands start',hex(r.pos))
    for i in range(count):
        koff=r.pos; kid=r.u32(); st=r.pos
        if kid==0xffffffff: print(' terminator at',hex(koff)); break
        try:
            f=land(r)
            ok = (f['sentinel']&0xffff)==0x21a
            print(' id',kid,'sentinel',hex(f['sentinel']&0xffff),'OK' if ok else 'BAD','len',r.pos-st,'name',f['name'])
            if verbose or not ok:
                for k,v in f.items(): print('    ',k,'=',v)
            if not ok: break
        except Exception as e:
            print(' id',kid,'ERR',e,'at',hex(r.pos)); break
    print('end pos',hex(r.pos),'next',d[r.pos:r.pos+32].hex(' '))
