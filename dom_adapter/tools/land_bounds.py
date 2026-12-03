"""Find Dom6 province record boundaries in a trn/ftherlnd (after the preamble)."""
import struct
from dom_adapter.fileformat.document import parse_document
from dom_adapter.fileformat.parsers import parse_body

def land_records(d):
    doc=parse_document(d,parse_body); pos=doc.body.child('unparsed').offset
    recs=[]
    while True:
        kid=struct.unpack_from('<I',d,pos)[0]
        if kid==0xffffffff: return recs, pos
        q=pos+4
        while True:
            q=d.find(b'\x1a\x02',q)
            if q<0: raise RuntimeError(f'no end for {kid}')
            nxt=struct.unpack_from('<I',d,q+2)[0]
            if nxt==kid+1 or nxt==0xffffffff: break
            q+=1
        recs.append((kid,pos,q+2)); pos=q+2
