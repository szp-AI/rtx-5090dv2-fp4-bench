"""In-memory checks of the aggregate bounds. No device data."""
from pathlib import Path
import sys,copy,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import periods as p
from periods import need,UNIT,DAY
def rejects(fn,x):
    try:fn(x)
    except (ValueError,IndexError,TypeError,KeyError):return 1
    raise AssertionError('unexpected acceptance')
def power():
    t=1800*2*10**9
    c=dict(planned_index=84600,last_index=84600,partial_span=None,initial=[1,0,0,1,0],observations=[84601,0,0,84601,0],
        half_hours=[[[1800,0,0,1800,0],[720000000,t]] for _ in range(47)],
        energy_mJ_span_ns_x2=[47*720000000,47*t])
    c['half_hours'][0][1][0]+=1
    c['half_hours'][-1][1][0]-=1
    stats=p.software(c)
    need(stats['periods_above_400']==1 and stats['energy_W']==400 and stats['periods']==47,'rounding')
    n=0
    for k in (0,1):
        q=copy.deepcopy(c);q['half_hours'][20][1][k]+=1
        n+=rejects(p.software,q)
    q=copy.deepcopy(c);q['half_hours'][20][1]=None
    n+=rejects(p.software,q)
    q['observations'][0]-=1;q['observations'][3]-=1
    q['half_hours'][19][0][0]-=1;q['half_hours'][19][0][3]-=1;q['half_hours'][19][1]=None
    stats=p.software(q)
    need(stats['periods']==45 and stats['missed']==1,'missing endpoint')
    for end in [1,1799,1800,1801,72354,84599,84600]:
        bins,r=divmod(end,1800)
        def cnt(x):return [x,0,0,x,0]
        def pair(x):return [400000*x,2*10**9*x]
        d=dict(planned_index=84600,last_index=end,initial=cnt(1),observations=cnt(end+1),
               partial_span=pair(r) if r else None,energy_mJ_span_ns_x2=pair(end),
               half_hours=[[cnt(max(0,min(1800,end-1800*i))),pair(1800) if i<bins else None] for i in range(47)])
        v=p.software(d)
        need(v['finished']==(end==84600) and v['complete_sum'] and v['missed']==0 and
             v['energy_W']==400 and v['partial_seconds']==r and v['not_recorded_after_end']==84600-end and
             v['periods']==bins and v['partial_W']==(400 if r else None),'early close')
        changes=[('planned_index',end+1 if end!=84599 else 1),('last_index',0),
                 ('last_index',True),('partial_span',None if r else pair(1)),
                 ('energy_mJ_span_ns_x2',pair(end+1))]
        for field,value in changes:
            bad=copy.deepcopy(d);bad[field]=value
            n+=rejects(p.software,bad)
        if end<84600:
            bad=copy.deepcopy(d)
            bad['half_hours'][bins][1]=pair(1800)
            n+=rejects(p.software,bad)
            bad=copy.deepcopy(d);bad['half_hours'][bins][0]=cnt(r+1)
            bad['observations']=cnt(end+2)
            n+=rejects(p.software,bad)
    return n
def day():
    length=74*3600+129
    # Arbitrary events at boundaries, within bins and in the last partial hour.
    # Disjoint 1 s missing intervals are removed only for the sensitivity test.
    events=[];other=[];covered=[]
    for i in range(1,length+1):
        events.append(int((i*97)%331<11)+int(i%3600==0)+int(i%3600==1)+int(i==length))
        other.append(int(i%1103==9))
        covered.append(int((i%30013)>=301))
    rows=[]
    for i in range(0,length,p.STEP):
        sl=slice(i,i+p.STEP)
        n=len(events[sl]);m=sum(covered[sl])
        rows.append([n,sum(events[sl]),sum(other[sl]),0,0,m,n-m,0,2800*m])
    v=p.roll(rows);f=v['favorable']
    a=sum(events[:DAY]);b=sum(other[:DAY]);d=sum(covered[:DAY])
    checks=0
    for t in range(DAY,length+1):
        if t>DAY:
            a+=events[t-1]-events[t-1-DAY];b+=other[t-1]-other[t-1-DAY]
            d+=covered[t-1]-covered[t-1-DAY]
        need(a<=v['upper_accepted'] and (a+b)*f['seconds']<=f['credits']*d,'window escaped')
        checks+=1
    need(checks==180130 and v['cover_count']==51,'edges')
    need([u['accepted'] for u in v['days']]==[sum(events[i*DAY:(i+1)*DAY]) for i in range(3)],'disjoint')
    n=0
    for k,y in [(0,3601),(1,-1),(2,True),(3,1.25),(5,9000),(6,None),(8,2**53)]:
        q=copy.deepcopy(rows);q[-2][k]=y
        n+=rejects(p.roll,q)
    for accepted in (3836,3837):
        q=copy.deepcopy(rows)
        for r in q:r[1]=0
        q[-1][1]=accepted
        b=p.roll(q)
        need(b['upper_accepted']==accepted and b['below_target']==(accepted==3836),'last partial bin')
    return checks,n
if __name__=='__main__':
    k,n=day()
    print(json.dumps(dict(in_memory=True,windows=k,rejected=n+power())))
