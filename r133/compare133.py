"""R121 cut on an elapsed axis that removes recorded UTC steps. Raw clocks always stay local."""
from pathlib import Path
import hashlib,json,sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r121').is_dir() else HERE.parent/'release'
sys.path.insert(0,str(HERE))
from model133 import need,StepMap,counts,scan,shortest
SEAL='7cc45078fbeb682f377f7cfe6233c76ac0e0368ba6a7c94e246d78f68ccbc693'
def sha(b):return hashlib.sha256(b).hexdigest()
def check():
    d=ROOT/'r121'
    f=d/'SHA256SUMS'
    need(not d.is_symlink() and not f.is_symlink() and sha(f.read_bytes())==SEAL,'R121')
    for line in f.read_text('ascii').splitlines():
        h,n=line.split('  ')
        need(Path(n).name==n and not (d/n).is_symlink() and sha((d/n).read_bytes())==h,'source bytes')
check()
sys.path.insert(0,str(ROOT/'r121'))
import join121 as j,history121 as old
from join121 import DAY,END,RESUME,REVISION,enc
FOLLOW=REVISION+42966
H=10000000
W=H*DAY
K=3837
ERRORS=(0,1,60)
def axes(c):
    # Fixed elapsed-day endpoints from each named start. A later day never resets to a UTC label.
    y={}
    for stem,left,n in (('restore',RESUME,3),('switch',REVISION,2),('follow',FOLLOW,1)):
        a=left*H;l=c.fixed(a)
        for i in range(n):
            y[stem+str(i+1)]=(a+i*W,a+(i+1)*W,l+i*W,l+(i+1)*W)
    y['three']=(RESUME*H,END*H,c.fixed(RESUME*H),c.fixed(RESUME*H)+3*W)
    for stem,first,second in [('restore_switch','restore1','switch1'),('switch_follow','switch1','follow1')]:
        x,z=y[first],y[second]
        y[stem]=(z[0],x[1],z[2],x[3])
    return y
def info(clock):
    def edge(t):return clock.clock(t)
    out={}
    for k,(a,b,l,r) in axes(clock).items():
        need(0<=l<r<=clock.end,'supported elapsed period')
        out[k]=dict(utc=b-a,elapsed=r-l,utc_actual=clock.fixed(b)-clock.fixed(a),
                    left_shift=edge(l)-a,right_shift=edge(r)-b)
    return out
def evaluate(clock,src):
    table=axes(clock)
    baseline=[(t*H,t*H) for t in src]
    result=dict(records=len(src),utc={k:counts(baseline,a,b)[0] for k,(a,b,l,r) in table.items()},margins=[])
    for margin in ERRORS:
        ranges=[clock.bounds(t*H,margin*H) for t in src]
        high=max(b-a for a,b in ranges)
        peak=scan(ranges,W,clock.end,W)
        shortest_ticks=shortest(ranges,K)
        need(shortest_ticks>high+1 and (shortest_ticks<=W)==(peak['possible'][0]>=K),'duration cross-check')
        result['margins'].append(dict(seconds=margin,max_width=high,
            ambiguous=sum(a!=b for a,b in ranges),peak=peak,fewest_ticks=shortest_ticks,
            fixed={k:counts(ranges,l,r) for k,(a,b,l,r) in table.items()}))
    return result
def read(earlier,tail,steps):
    x=j.decode(earlier.read_bytes());v=j.decode(tail.read_bytes())
    z=json.loads(steps.read_bytes())
    need(set(z)=={'scale','through','step_ticks'} and type(z['scale']) is int and z['scale']==H
         and type(z['through']) is int and z['through']==END,'cut')
    c=StepMap(z['step_ticks'],H*END)
    source=j.a.sources(j.merge(x,v))
    need(all(r==sorted(r) and 0<=r[0]<=r[-1]<=END for r in source.values()),'time support')
    need(enc(old.generated(x,v))+b'\n'==(ROOT/'r121/history121.json').read_bytes(),'R121 numeric replay')
    return c,source
def generate(c,src):
    return dict(schema=133,unit=H,day=W,goal=K,wall=c.wall,elapsed=c.end,
                steps=len(c.steps),clock_digest=sha(enc(c.steps)),axes=info(c),
                histories={k:evaluate(c,v) for k,v in src.items()},independent_pool=None)
