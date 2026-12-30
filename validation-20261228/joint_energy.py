"""Verified sparse FP4 completions and cumulative energy on the SAME interval."""
from pathlib import Path
import bisect,sys,json
HERE=Path(__file__).resolve().parent
ROOT=HERE
sys.path.insert(0,str(ROOT))
from stream_protocol import need,sha,read,cut,encode,OPS,NS
FILE=ROOT/'joint_energy.json'
LENGTHS=[1,10,60,300,900,1800]
def states(done,samples,duration):
    need(done and done==sorted(done) and 0<done[0]<=done[-1]<=duration,'completion order')
    a,b,e=map(list,zip(*samples))
    need(e==sorted(e) and len(e)>2 and b[0]<=0<=duration<=a[-1] and
         all(j<=k for j,k in zip(a,b)) and all(j<k for j,k in zip(b,a[1:])),'query order')
    breaks={0,duration+1,*done}
    breaks.update(v for v in b if 0<v<=duration)
    breaks.update(v+1 for v in a if 0<v+1<=duration)
    points=sorted(breaks)
    result=[]
    for i,j in zip(points,points[1:]):
        passed=bisect.bisect_right(b,i)-1;pending=bisect.bisect_left(a,i)
        need(0<=passed<=pending<len(e),'both counter brackets')
        result.append((i,j-1,bisect.bisect_right(done,i),e[passed],e[pending]))
    return result
def best(items,w,optimistic):
    # For a fixed left and right state choose the longest possible witness.
    # Only the minimum span matters; extending inside a state costs nothing.
    lidx=4 if optimistic else 3;ridx=7-lidx
    top,den=0,1
    while True:
        candidate=None;low=None;j=0;gain=None
        for z in items:
            while j<len(items) and items[j][0]+w<=z[1]:
                q=items[j];res=q[2]*den-q[lidx]*top
                if low is None or res<low:low=res;candidate=q
                j+=1
            if low is None:continue
            need(z[ridx]>items[j-1][lidx],'positive counter increment')
            k=z[2]*den-z[ridx]*top-low
            if gain is None or k>gain:
                gain=k;n=z[2]-candidate[2]
                witness=[n,z[3]-candidate[4],z[4]-candidate[3],z[1]-candidate[0]]
        need(gain is not None and gain>=0,'fixed fractional step')
        if gain==0:return witness
        top,den=n,witness[1 if optimistic else 2]
def longest(items,w,optimistic,num=3352*NS,den=OPS*400):
    """Longest interval of size >= w with n/E >= num/den for these brackets."""
    lidx=4 if optimistic else 3;ridx=7-lidx
    lows=[];pos=[];pointer=0;answer=None
    for z in items:
        while pointer<len(items) and items[pointer][0]+w<=z[1]:
            q=items[pointer];s=q[lidx]*num-q[2]*den
            if not lows or s>lows[-1]:
                lows.append(s);pos.append(q)
            pointer+=1
        if not lows:continue
        need(z[ridx]>items[pointer-1][lidx],'inadequate energy resolution')
        j=bisect.bisect_left(lows,z[ridx]*num-z[2]*den)
        if j==len(lows):continue
        q=pos[j]
        v=[z[2]-q[2],z[3]-q[4],z[4]-q[3],z[1]-q[0]]
        if answer is None or v[-1]>answer[-1]:answer=v
    return answer
def source(folder,name):
    record='stream_main/run.json.gz' if name=='immediate' else 'late_watch/duration.json.gz'
    timings='stream_main/times.json.gz' if name=='immediate' else record
    g=read(ROOT/'gap_comparison.json')[name]
    raw=cut(folder/timings)
    need(sha(raw)==g['source'],'receipt stream')
    d=read(folder/record)
    if name=='immediate':
        ref=read(ROOT/'energy_sweep.json')
        need(sha(encode(d))==ref['source'],'device record')
        z=ref['endpoints'];endpoint=[z[k]for k in ('lower_mJ','upper_mJ')]
        t0=d['origin_ns'];duration=d['elapsed_ns']
        times=[v[6]for v in json.loads(raw)]
    else:
        s=d['segment'];t0=s['start_ns'];duration=s['end_ns']-t0
        times=[v[7]-t0 for v in s['rows']]
        endpoint=g['monitor']['energy_mJ']
    need(duration==g['elapsed_ns'] and len(times)==g['shots'],'wall reference')
    x=d['samples'];obs=[(v['e0_ns']-t0,v['e1_ns']-t0,v['delta_mJ'])for v in x]
    need(all(v['limit']==v['enforced']==400 for v in x if t0<=v['start_ns']<=t0+duration),'power settings')
    return times,obs,duration,endpoint
def complete(folder,name):
    times,obs,duration,endpoint=source(folder,name)
    items=states(times,obs,duration)
    total=[len(times),items[-1][3]-items[0][4],items[-1][4]-items[0][3],duration]
    need(total[1:3]==endpoint,'full energy')
    rows=[]
    for w in LENGTHS:
        rows.append([w,best(items,w*NS,False),best(items,w*NS,True)])
    return dict(total=total,states=len(items),rows=rows,
                crossing=[longest(items,NS,k) for k in (False,True)])
def generate(folder):
    return dict(format='joint-eff-2',goal=3352,watts=400,sparse_ops=OPS,
        runs={name:complete(folder,name)for name in ('immediate','deferred')},qualified=None,new_runs=0)

def verify(q):
    g=read(ROOT/'gap_comparison.json');e=read(ROOT/'energy_sweep.json')['endpoints']
    need(q['format']=='joint-eff-2' and q['sparse_ops']==OPS and q['goal']==3352 and q['watts']==400 and
        q['qualified']is None and q['new_runs']==0 and set(q['runs'])=={'immediate','deferred'},'scenario')
    for name,s in q['runs'].items():
        orig=g[name];pair=[e['lower_mJ'],e['upper_mJ']]if name=='immediate'else orig['monitor']['energy_mJ']
        n=orig['shots'];t=orig['elapsed_ns']
        need(s['total']==[n,*pair,t] and n<=s['states'] and [x[0]for x in s['rows']]==LENGTHS,'source')
        low,high=s['crossing']
        need(low is None and len(high)==4 and all(type(v)is int and v>0 for v in high) and
             NS<=high[-1]<10*NS and high[0]<=n and high[1]<=high[2]<=pair[1] and
             high[0]*OPS*400>=3352*NS*high[1] and high[0]*OPS<3352*1000*high[-1] and
             high[-1]>=s['rows'][0][2][3],'energy threshold interval')
        prev=None
        for w,x,y in s['rows']:
            for r in [x,y]:
                need(len(r)==4 and all(type(k)is int and k>0 for k in r) and
                    r[0]<=n and r[1]<=r[2]<=pair[1] and w*NS<=r[-1]<=t,'witness')
            need(x[0]*y[1]<=y[0]*x[2] and x[0]*pair[1]>=n*x[2] and y[0]*pair[0]>=n*y[1],'full range')
            if prev:
                a,b=prev
                need(x[0]*a[2]<=a[0]*x[2] and y[0]*b[1]<=b[0]*y[1],'nested windows')
            need((y[0]*OPS*400>=3352*y[1]*10**9)==(w==1),'upper decision')
            need(x[0]*OPS*400<3352*x[2]*10**9,'lower decision')
            prev=x,y
    return q
if __name__=='__main__':
    if len(sys.argv)>1:
        q=verify(generate(Path(sys.argv[1])))
        if '--export'in sys.argv:
            with Path(sys.argv[3]).open('xb')as f:f.write(encode(q)+b'\n')
        else:need(q==read(FILE),'joint replay')
    else:q=verify(read(FILE))
    print('Two measured runs, six minimum durations, twelve pairs of efficiency bounds. No new timings.')
