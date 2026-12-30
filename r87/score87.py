"""Exact, paired screen. A side condition only. Raw timings stay unchanged."""
from pathlib import Path
from itertools import combinations
from hashlib import sha256
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from proof87 import ROOT,ORDER,need,enc,design,labels,mul,dot
FIXED='24f16b7d82889264902ee5c8d4c4d9527e6c9a32f5cee1185e8fe3137fb02df5'
TAGS=['q0','c8x64','m2l','m2h','m2e','m4l','m4h','m4e']
CLOCKS=['wall_ns','inside_ns','event_ns']
PAIRS=[(k,b) for k in TAGS[2:] for b in TAGS[:2]]
POLICY=dict(min_ns=650000,need_inputs=5,drop=2,positive_lower_bound=True,shared_inputs=True,
            first_slot=2,targets=TAGS[2:],controls=TAGS[:2],times=CLOCKS,certificate=FIXED)
def read():
    raw=(ROOT/'certificate87.json').read_bytes()
    need(sha256(raw).hexdigest()==FIXED,'certificate')
    return json.loads(raw)
PROOF=read()
D=PROOF['scale']
MODEL=[[r[j] for j in PROOF['kept']] for r in design(ORDER)]
P=mul(MODEL,PROOF['inverse'])
W=[[0]*48]+PROOF['inverse'][-7:]
DIAG=[D-P[i][i] for i in range(48)]
PAIRED=[(i,j,DIAG[i]*DIAG[j]-P[i][j]**2) for i,j in combinations(range(48),2)]
need(len(PAIRED)==1128 and min(g for i,j,g in PAIRED)>0,'two deletions')
def effects(y):
    need(len(y)==48 and all(type(q) is int and 0<q<2_000_000_000 for q in y),'elapsed')
    fit=[D*t-dot(r,y) for r,t in zip(P,y,strict=True)]
    # Both values below are numerators. The positive common denominator is det.
    terms=[(i,j,g,DIAG[j]*fit[i]+P[i][j]*fit[j],P[i][j]*fit[i]+DIAG[i]*fit[j]) for i,j,g in PAIRED]
    return [dot(w,y) for w in W],fit,terms
def compare(e,ref,arm):
    total,err,pair=e
    w=[x-y for x,y in zip(W[ref],W[arm],strict=True)]
    v=total[ref]-total[arm]
    # Report nanoseconds rounded towards minus infinity. A positive reported
    # lower endpoint therefore excludes a zero at any retained alternative.
    point=v//D
    one=[(v*g-t*f)//(D*g) for g,t,f in zip(DIAG,w,err,strict=True)]
    both=[(v*g-w[i]*a-w[j]*b)//(D*g) for i,j,g,a,b in pair]
    return [point,min(one),min(both),max(one),max(both)]
def qualifies(v):
    return v[0]>=POLICY['min_ns'] and min(v[:3])>0
def block(rows,pairs=PAIRS):
    need(len(rows)==64,'square')
    ring=[rows[i*8]['tag'] for i in range(8)]
    need(set(ring)==set(TAGS) and [r['tag'] for r in rows]==[ring[i] for i in labels(ORDER)],'permutation')
    need(all(v['slot']==j and v['index']==rows[0]['index'] and v['phase']=='plain'
             for j,v in enumerate(rows)),'rows')
    use=[v for v in rows if v['slot']%8>=2]
    output={}
    for clock in CLOCKS:
        levels=effects([r[clock] for r in use])
        output[clock]={k+'_'+b:compare(levels,ring.index(b),ring.index(k)) for k,b in pairs}
    return output
def passed(b,k):
    return all(qualifies(b[t][k+'_'+c]) for c in TAGS[:2] for t in CLOCKS)
def check(series):
    need(len(series)==384,'six squares')
    blocks=[]
    for i in range(6):
        group=series[i*64:i*64+64]
        need(group[0]['index']==i+3,'input order')
        blocks.append(block(group))
    hits={k:[i+3 for i,b in enumerate(blocks) if passed(b,k)] for k in TAGS[2:]}
    return dict(blocks=blocks,passing=hits,eligible=[k for k in TAGS[2:] if len(hits[k])>=POLICY['need_inputs']])
