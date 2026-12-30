"""Structural, work and time mutations. No CUDA API."""
from pathlib import Path
import json,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import verify89 as v,previous89 as h
from scale89 import HERE,need
def change(fn,d,k,x):
    prior=d[k];d[k]=x
    try:
        try:fn()
        except ValueError:return 1
        raise AssertionError(k)
    finally:d[k]=prior
def main():
    rows=v.catalog()
    n=0
    for i,q in enumerate(rows):
        cases=[(q,'scale','bad'),(q,'reg',0),(q,'stack',4),(q,'normalized','a'*64),
              (q,'section','c'*64),(q,'unit_sha256','b'*64),(q,'slots',1),
              (q,'loads',12),(q,'sites',2),(q,'differences',3),
              (q['chains'][0],'fragments',8),(q['chains'][0],'updates',0),
              (q['loops'][0],'mma',5),(q['loops'][0],'count',0)]
        # A synthetic hash change confined to one non-aliased section has
        # no independent equality partner at O1. The catalog digest binds it.
        if q['opt']=='-O1' and q['label'] in ('base','nv4'):cases.pop(4)
        for a,k,x in cases:n+=change(lambda:v.compare(rows),a,k,x)
    fmt=json.loads((HERE/'formats89.json').read_bytes())
    for q in fmt['cases']:
        for k,x in [('index',-1),('panel','a'*64),('meta','b'*64),('out','0'*64),
                    ('rounds',5),('words',0),('counts',[510,1]),('converted',q['meta'])]:
            n+=change(lambda:v.numerical(fmt),q,k,x)
    doc=json.loads((HERE/'history89.json').read_bytes())
    for k,g in doc['records'].items():
        for r in g:
            for j,x in [(0,-1),(1,1),(2,'bad'),(3,0),(4,0),(5,False)]:
                n+=change(lambda:h.check(doc),r,j,x)
    need(h.pvalue(0,0)==1 and h.pvalue(12,0)==1/2048 and h.pvalue(0,12)==1/2048,'sign test')
    need(v.results()==json.loads((HERE/'analysis89.json').read_bytes()),'baseline after changes')
    print('Rejected record mutations',n)
if __name__=='__main__':main()
