"""Generated edge conditions, with optional local projection replay."""
from pathlib import Path
from math import comb
import sys,gzip,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from audit94 import aggregate,summary,calculate
from project94 import enc,need,DAY,CUT,END,SPAN,WARM,NS,HERE
from split94 import exact

def fixture():
    def run(i,a,b,events):
        times=list(range(a+60,b,60))
        if i:times.append(b)
        rows=[]
        for t in times:
            # An entry at the same second can come either side of a report.
            n=sum(x<t or x==t and n0%2==0 for n0,(x,k,d) in enumerate(events))
            if t==b:n=len(events)
            yes=sum(k==0 for x,k,d in events[:n])
            bad=sum(k==2 for x,k,d in events[:n])
            rows.append([n,t,None if t==120 else 2700+i,yes,bad,50,60,395,13900+i,2800,1000])
        return dict(version=223+i,start=a,stop=b,events=events,report=rows)
    p=run(0,0,CUT,[[59,0,20],[60,0,30],[60,2,1000],[61,1,20],[CUT-1,0,10]])
    r=run(1,CUT,END+1,[[CUT+1,0,30],[DAY,0,81],[DAY+1,3,None],[DAY+61,0,20],
                         [DAY+62,0,21],[END,0,41],[END+1,0,55]])
    def meter(i):
        power=[]
        for j in [-4,-1,0,1,2,4,5,SPAN-1,SPAN,SPAN+1,SPAN+2,SPAN+4]:
            a=(j+8)*NS+200
            u=(WARM+j)*NS+200000000-(1500000000 if i and j==5 else 0)
            power.append([j,a,a+700,a+970,(j+6)*398000,400000,400000,398000,410000,398500,
                          50,100,2810,13900+i,4,u])
        good=[1,61*NS+800000000,201000000,1,61+i*(DAY-CUT),2+2*i,1-i,270000000000000,
              200,398,50,100,2810,13900+i,200,1,60+i*2]
        failed=[2,90*NS,1000,0]+[None]*13
        return dict(seconds=SPAN,phase_ns=200000000,power=power,status=[good,failed])
    return dict(sessions=[p,r],instruments=[meter(0),meter(1)],through_s=END)

def alterations(q,d):
    p='sessions.0.';r='sessions.1.';m='instruments.0.';b='instruments.1.'
    a=[
        ['through_s',END+1],['through_s',CUT],[p+'start',1],[r+'start',CUT+1],
        [p+'stop',CUT+1],[r+'version',223],[p+'version',224],[r+'stop',END+2],
        [p+'events.0.0',-1],[p+'events.0.0',61],[p+'events.1.1',5],
        [p+'events.1.2',None],[p+'events.2.2',-1],[r+'events.2.2',0],[p+'events.4.0',CUT],
        [r+'events.0.0',CUT],[p+'report.0.0',4],[p+'report.0.1',62],[p+'report.0.2',-3],
        [p+'report.0.3',0],[p+'report.0.4',9],[p+'report.1.1',133],[p+'report.1.5',132],
        [p+'report.0.6',101],[p+'report.0.7',2000],[r+'report.0.1',CUT],[p+'report.0.3',True],
        [m+'phase_ns',NS],[m+'seconds',SPAN-1],[b+'power.1.1',0],[b+'power.0.0',-3],
        [m+'power.1.0',0],[m+'power.1.4',50],[m+'power.2.5',390000],[b+'power.7.6',405000],
        [m+'power.0.8',-500],[m+'power.7.10',-1],[b+'power.2.11',105],
        [m+'power.3.12',0],[m+'power.4.14',-1],[b+'status.0.1',59*NS],[b+'status.0.2',-2],
        [b+'status.1.0',0],[b+'status.1.4',100],[m+'status.0.15',2],[m+'status.0.3',3],
        [b+'status.0.11',200],[m+'status.0.7',-1],[b+'status.1.1',SPAN*NS+100*NS]
    ]
    s='windows.updated.';t='windows.tail.';x='instruments.arms.0.'
    bad=[
        ['shared_s',400],['independent_settlement',True],['proof_of_improvement',True],
        ['manual_frequency_intervention',True],['seconds_per_day',86399],
        [s+'firm',0],[t+'counts.3',3],[s+'counts.2',4],[t+'required',1],[s+'micro_THS',-1],
        [t+'gap',11],[s+'unpaired',9],[s+'display.weighted.0',0],[t+'latency.n',1],
        [t+'latency.p50_p95_max_ms.2',0],[s+'latency.total',0],['hours.0.1.span',3145],
        ['difference.extra',777],['difference.conditional.billionths',-1],
        ['difference.difference_micro_THS',-9],['difference.day_effect_micro_THS',0],
        ['sensitivity.updated.2.1',-1],['paired_display.delta_sign_s.0',-1],
        ['paired_display.memory_pairs.0.0',100],['instruments.start_s',1],['instruments.matching_length',False],
        ['instruments.continuous_power_day',True],[x+'power.monotone_micro_W.0',1],
        [x+'power.limit_mW',399999],[x+'seconds',0],[x+'local.conflict',777],
        [x+'local.failed',2],[x+'power.samples',6],[x+'production.firm',100]
    ]
    return a,bad

def reject(obj,checks,func):
    for path,value in checks:
        keys=[int(k) if k.isdecimal() else k for k in path.split('.')]
        row=obj
        for k in keys[:-1]:row=row[k]
        key=keys[-1];old=row[key]
        need(enc(old)!=enc(value),path)
        row[key]=value
        try:
            func(obj)
        except (ValueError,TypeError,IndexError):pass
        else:raise AssertionError('accepted '+path)
        finally:row[key]=old

def run():
    q=fixture()
    d=summary(aggregate(q))
    w=d['windows'];a,b=d['instruments']['arms']
    need([w[k]['firm'] for k in ('head','shared','tail','resumed','updated')]==[2,2,3,4,5],'boundary credits')
    need(w['head']['counts']==[3,1,1,0] and w['tail']['counts']==[3,0,0,1],'events')
    need(a['local']['same_s']==b['local']['by_finish']==1 and a['local']['failed']==1,'counter edges')
    need(a['power']['wall_backwards']==0 and b['power']['wall_backwards']==1 and
         a['power']['monotone_micro_W']==[397999999,398000001],'energy')
    for i in range(30):
        for j in range(30):
            top=min(2**(i+j),2*sum(comb(i+j,k) for k in range(min(i,j)+1)))
            need(str(top)==exact(i,j)['numerator'],'tail')
    faults,altered=alterations(q,d)
    reject(q,faults,aggregate);reject(d,altered,summary)
    need(aggregate(q)==d,'restored')
    if sys.argv[1:]==['--pipe']:
        print(enc([q,d,faults,altered]).decode());return
    if len(sys.argv)==2:
        b=Path(sys.argv[1]).read_bytes()
        expected=json.loads((HERE/'aggregate94.json').read_bytes())
        need(calculate(b)==expected,'full')
        q=json.loads(gzip.decompress(b))
        q['sessions'][0]['report'][0][3]+=1
        try:calculate(gzip.compress(enc(q),mtime=0))
        except ValueError:pass
        else:raise AssertionError('changed counter')
    else:need(len(sys.argv)==1,'options')
    print('Generated 2-day overlap, 900 tail comparisons, rejected',len(faults),len(altered))
if __name__=='__main__':run()
