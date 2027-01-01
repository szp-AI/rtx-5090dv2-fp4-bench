"""Exact byte frequencies for both R107 decks, including every allowed sign."""
from pathlib import Path
import json,math,struct,sys
from hashlib import sha256
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r114').is_dir() else HERE.parent/'release'
sys.path.insert(0,str(ROOT/'r114'))
import alphabet114 as domain
from alphabet114 import need,enc
TOKEN=123
OLD=112
def count(row,marker):
    # Each possible Walsh coefficient occurs once per row after XOR permutation.
    # The sign can change byte three only (indices start at zero).
    hits=0
    for k in range(64):
        value=sum((1 if (k&j).bit_count()%2==0 else -1)*v for j,v in enumerate(row))
        a,b=(struct.pack('<f',sign*value*16384) for sign in (-1,1))
        need(a.count(marker)==b.count(marker),'sign-dependent byte')
        hits+=a.count(marker)
    return hits*64*510
def proof():
    digest=domain.validate()
    need(digest=='434f5f885c0219564c3bbd1877959860590328be42b261cc4f89b12ab5544749','R114 byte set')
    d=domain.plan()
    values=d['possible_final']
    words=[struct.pack('<f',v) for v in values]
    need(len(values)==34 and set(d['end_markers'])=={150,105} and TOKEN in d['unused'] and
        all(TOKEN not in w for w in words),'final and intermediate fill')
    n=struct.unpack('<f',bytes([TOKEN])*4)[0]
    need(math.isfinite(n) and n>1e30 and
        all(struct.pack('<f',n+x)!=w for x,w in zip(values,words,strict=True)),'nonzero initial destination')
    sites=[(v,j) for v,w in zip(values,words,strict=True) for j,c in enumerate(w) if c==OLD]
    need(sites==[(-245760,2),(245760,2)],'old byte sites')
    old=[sum(count(w,OLD) for w in info['weights']) for info in d['inputs']]
    new=[sum(count(w,TOKEN) for w in info['weights']) for info in d['inputs']]
    need(old==[261120,228480] and new==[0,0],'per-input frequencies')
    return dict(domain=digest,marker=TOKEN,replaced=OLD,values=len(values),positions=sites,
                old_per_result=old,new_per_result=new,old_pilot=sum(old)*1024,finite_offset_cases=len(values))
if __name__=='__main__':print(enc(proof()).decode())
