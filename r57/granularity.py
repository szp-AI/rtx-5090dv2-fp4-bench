"""Constraints on a hypothetical counter model. Does not correct any counter."""
from pathlib import Path
import gzip,json,hashlib,math
from itertools import accumulate,groupby
from functools import reduce
base=Path(__file__).resolve().parent
def need(ok,why):
    if not ok:raise ValueError(why)
def band(gaps):
    v=list(accumulate(gaps,initial=0))
    size=max(v)-min(v)
    # If P[i] = C - R[i] + e[i], 0 <= R[i] <= 3*170, then the
    # span of the prefix errors P is at most 510 + 2 max |e[i]|.
    return dict(total=v[-1],span=size,other_min_abs=max(0,(size-3*170+1)//2))
def analyze(v):
    need(len(v)>0 and all(len(r)==10 and all(type(n) is int and 0<=n<10**12 for n in r)
         and r[0]>0 and r[4]==0 for r in v),'record')
    active=[r for r in v if r[3] or r[9]]
    need(active and all(bool(x[3])==bool(x[9]) for x in v),'support')
    need(all(x[3]%4==0 for x in active),'not a multiple of four')
    residues=[sum(x[9]%4==i for x in active) for i in range(4)]
    diffs=[r[3]-r[9] for r in v]
    result=dict(nonzero=len(active),T_mod4=residues,forced=sum(residues[1:]),
        observed=sum(x!=0 for x in diffs),grid_min_l1=residues[1]+2*residues[2]+residues[3],
        observed_l1=sum(abs(x) for x in diffs),all=band(diffs),parts=[],
        gcd={k:reduce(math.gcd,(r[i] for r in v)) for k,i in [('H',3),('Q',5),('G',6),('T',9)]})
    n=0
    for live,items in groupby(v,lambda r:bool(r[9])):
        chunk=list(items);end=n+len(chunk)
        result['parts'].append(dict(live=live,first=n,stop=end,ns=sum(x[0] for x in chunk),
            nonzero_G=sum(x[6]>0 for x in chunk),**band(diffs[n:end])))
        n=end
    return result
def run():
    raw=(base.parent/'r56/calibration.json.gz').read_bytes()
    need(hashlib.sha256(raw).hexdigest()=='e0ac2fde0eb620926f5b2dffdfd3d633b999a8a221436460541b9f6e2d969937','R56 archive')
    q=json.loads(gzip.decompress(raw))
    need(q['sequence']=='EAHJQGhjT' and q['first'][2]==q['first'][8]==0,'columns')
    z=analyze(q['bins'])
    need(z['all']['total']==-564 and z['all']['span']==983 and z['all']['other_min_abs']==237,'prefix movement')
    need(band([510,0,-510])['other_min_abs']==0 and band([0,511,-1])['other_min_abs']==1,'model edge')
    return z
if __name__=='__main__':print(json.dumps(run(),separators=(',',':')))
