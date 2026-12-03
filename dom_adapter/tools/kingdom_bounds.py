import struct,re
from dom_adapter.fileformat.document import parse_document
from dom_adapter.fileformat.parsers import parse_body
def kingdom_records(d):
    doc=parse_document(d,parse_body); pos=doc.body.child('unparsed').offset
    recs=[]
    while True:
        k=struct.unpack_from('<i',d,pos)[0]
        if k==-1: return recs,pos
        assert d[pos+4:pos+6]==b'\x02\x31', (hex(pos), d[pos:pos+8].hex())
        q=pos+6
        while True:
            q=d.find(b'\x86\x22',q)
            if q<0: raise RuntimeError('no end')
            nk=struct.unpack_from('<i',d,q+2)[0]
            if (nk==-1 or (nk>k and d[q+6:q+8]==b'\x02\x31')): break
            q+=1
        recs.append((k,pos,q+2)); pos=q+2
