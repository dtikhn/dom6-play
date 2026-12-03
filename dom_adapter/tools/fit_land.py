"""Oracle: parse each province with fileformat.land and compare with true boundaries."""
import sys,struct
sys.path.insert(0,'tools')
from land_bounds import land_records
from dom_adapter.binio.cursor import Reader
from dom_adapter.fileformat.land import parse_land
from dom_adapter.binio.tree import describe

def run(fn, show=1):
    d=open(fn,'rb').read(); recs,end=land_records(d)
    ok=0; shown=0
    for kid,s,e in recs:
        r=Reader(d,s+4)
        try:
            rec=parse_land(r,kid); got=r.pos
            if got==e: ok+=1; continue
            msg=f'END MISMATCH got {got:#x} want {e:#x} (diff {got-e})'
        except Exception as ex:
            msg=f'ERR {ex}'; got=r.pos
        if shown<show:
            shown+=1
            print(f'{fn} land {kid} at {s:#x}..{e:#x} len {e-s}: {msg}')
            seg=d[s:e]
            for off in range(0,len(seg),32): print(f'  {off:4d} {seg[off:off+32].hex(" ")}')
            try:
                r=Reader(d,s+4); rec=parse_land(r,kid); print(describe(rec)[:6000])
            except Exception: pass
    print(f'{fn}: {ok}/{len(recs)} records fit')
    return ok==len(recs)

if __name__=='__main__':
    files=sys.argv[1:] or ['tests/fixtures/games/test_la_tienchi/late_tienchi.trn']
    for f in files: run(f)
