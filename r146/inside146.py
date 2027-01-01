"""A submit-side lower bound for every R144 row. Must follow complete R144 validation."""
from pathlib import Path
from hashlib import sha256
from struct import pack
import sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r144').is_dir() else HERE.parent/'release'
sys.path.insert(0,str(ROOT/'r144'))
import base144 as b,review144
from base144 import need,enc,sha
def minimum(row):
    # Unknowns are remaining device nanoseconds before J (index 9).
    # For a measured elapsed a -> b, remaining[a] - remaining[b] is in [lo,hi].
    arcs=[]
    def time(a,b,n):
        arcs.extend(((b,a,max(0,n-2000)),(a,b,-n-2000)))
    time(0,9,row['event_ns'])
    for j,(x,y,k,t) in enumerate(row['spans']):
        a=1+2*j
        time(0,a,x);time(0,a+1,y);time(a,a+1,k);time(a+1,9,t)
    arcs.extend(((5,2,0),(7,6,0)))
    if not row['tag'].startswith('P/'):arcs.extend(((3,2,0),(5,4,0)))
    r=[0]*10
    for _ in range(10):
        before=r[:]
        for j,k,n in arcs:r[k]=max(r[k],r[j]+n)
        if r==before:break
    else:raise ValueError('incompatible packet')
    need(r[9]==0,'join epoch')
    return r
def checks(row):
    r=minimum(row)
    # First event was recorded after begin. All four kernel start events
    # were enqueued after submit. Synchronizing the root waits for J.
    outer=row['end_ns']-row['begin_ns']
    inner=row['end_ns']-row['submit_ns']
    need(outer==row['wall_ns'] and inner==row['inside_ns'],'recomputed clocks')
    return [1000*outer-999*r[0]]+[1000*inner-999*r[i] for i in (1,3,5,7)]
def verify(records):
    need(len(records)==b.p.COUNT,'all rows')
    h=sha256();slack=[];wall=[]
    for j,row in enumerate(records):
        margins=checks(row)
        need(min(margins)>=0,'insufficient host interval at packet '+str(j))
        wall.append(margins[0]);slack.extend(margins[1:])
        h.update(pack('<5q',*margins))
    tight=min(slack);i=slack.index(tight)
    return dict(packets=len(wall),starts=len(slack),earliest_margin_ps=tight,outer_margin_ps=min(wall),
                first_tightest=[i//4,i%4],digest=h.hexdigest())
def cli():
    need(len(sys.argv)==2 and sys.flags.isolated and sys.dont_write_bytecode,'R144 folder')
    folder=Path(sys.argv[1])
    raw=(folder/'dual144.json.gz').read_bytes()
    d=b.LARGE.r.unpack(raw)
    v=review144.review(d,d['witness'])
    need(enc(dict(v,raw=sha(raw)))+b'\n'==(folder/'summary144.json').read_bytes(),'R144 summary')
    print(enc(dict(source=sha(raw),inside=verify(d['rows']))).decode())
if __name__=='__main__':cli()
