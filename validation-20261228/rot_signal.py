"""A postflight check for the existing fixed H and three-panel screens.
Reads verified timing tables. Does not change a capture, existing gate or score.
"""
import sys,struct,itertools,json
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import rot_order as design
from stream_protocol import need,OPS,read,encode,sha,WORDS
import bound_screen,pair_limits
AXES=('wall_ns','event_ns')
LABELS=('forward','reverse')
ABS=231178
REL=102244
def compatible(n):
    if type(n)is not int or not 0<n<1200000000:return False
    return round(1e6*struct.unpack('<f',struct.pack('<f',n/1e6))[0])==n
def clocks(rows):
    previous=0
    flagged=0
    for r in rows:
        e,t=r['event_ns'],r['wall_ns']
        need(compatible(e),'single-precision CUDA event')
        a,b,c,d=(r[k]for k in ('include_start','begin_ns','end_ns','checked_ns'))
        need(all(type(v)is int for v in [a,b,c,d,t])and previous<=a<b<c<d and
             0<t==c-b<1400000000 and 999*e-2000000<=1000*(t+1000000),'wall time')
        need(r['errors']==0 and r['boundaries']is True and r['count']in(1,4)and
             r['words']==r['count']*WORDS,'results')
        previous=d
        flagged+=int(999*e-2000000>1000*t)
    return flagged
def level(t,reference,n):
    need(all(type(v)is int and v>0 for v in (t,reference,n)),'integer totals')
    strict=10*n*OPS>23117824*t
    fast=reference*100000>REL*t
    absolute=n*OPS>10*ABS*t
    return dict(ns=t,ref=reference,absolute=absolute,fine=strict,relative=fast,
           signal=absolute or fast,target=n*OPS>=3352000*t)
def compare(items,tag,baseline):
    def total(t,axis):return sum(r[axis]for r in items if r['tag']==t)
    left=[v['index']for v in items if v['tag']==tag]
    right=[v['index']for v in items if v['tag']==baseline]
    need(sorted(left)==sorted(right) and left,'same input distribution')
    n=len(left)*4
    return {axis:level(total(tag,axis),total(baseline,axis),n)for axis in AXES}
def signal(mode,rows):
    app,plan=bound_screen.fixed(mode)
    schedule=list(app.design.records(plan['deck']))
    need(len(rows)==len(schedule) and all(tuple(v[k]for k in ('phase','index','side','tag','count'))==r
            for v,r in zip(rows,schedule,strict=True)),'full pilot')
    tight=clocks(rows)
    results={};rank=[]
    for tag in design.possible(mode):
        if mode=='six':probe=[r for r in rows if r['phase']=='probe']
        else:
            width=int(tag[1:])
            probe=[rows[i] for j in range(5)for i in app.design.rows_at(j,width)]
        rates=[];by_dir=[]
        for side in [0,1]:
            group=[r for r in probe if r['side']==side]
            info=compare(group,tag,'q0')
            rates.extend(v['signal']for v in info.values())
            by_dir.append(info)
        t=[x['wall_ns']['ns']for x in by_dir]
        repeat=[compare([r for r in probe if r['side']==s],tag,'q0_repeat')for s in (0,1)] if mode=='six'else None
        results[tag]=dict(directions=by_dir,repeat=repeat,signals=sum(rates))
        if any(rates):rank.append([int(not all(rates)),max(t),sum(t),tag])
    rank.sort()
    return dict(schema='direction-signal-1',mode=mode,rows=len(rows),stricter_mismatches=tight,
                scores=results,ranking=[z[-1]for z in rank],proposed=rank[0][-1]if rank else None,
                qualification=None)
def verified(mode,folder,local):
    # Full local integrity, idle, temperature, load and result checks under the
    # original plan. Machine binding cannot be inferred from a public report.
    bound_screen.replay(mode,folder,local)
    d=read(folder/'observed.json.gz')
    pair_limits.review('scope',d,read(folder/'scope.json.gz'))
    return signal(mode,d['rows'])
if __name__=='__main__':
    need(sys.flags.isolated and sys.dont_write_bytecode and len(sys.argv)==5,'mode observation local-anchor new-output')
    mode=sys.argv[1]
    q=verified(mode,Path(sys.argv[2]),Path(sys.argv[3]))
    with Path(sys.argv[4]).open('xb')as f:f.write(encode(q))
    print('Screen choice only',q['proposed'],q['stricter_mismatches'])
