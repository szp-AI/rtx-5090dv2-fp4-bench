"""Exact small windows, then cross-check against a one-second replay."""
from pathlib import Path
import sys,json,random
from copy import deepcopy
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
import single_process as s
def part(reports,events,n=None,version='2.23.0'):
    log=sorted(events,key=lambda v:v[0])
    values=[[t,v,sum(q[0]<=t and q[1]=='ok' for q in log)] for t,v in reports]
    if n is not None:values[-1][2]=n
    return dict(reports=values,outcomes=log,version=version)
def cases():
    rows=[]
    def trial(parts,width):
        x=s.scan(parts,width)
        rows.append(dict(parts=parts,width=width,result=x))
        return x['2.23.0']
    events=[[0,'error'],[0,'ok'],[1,'ok'],[4,'ok'],[4,'invalid'],[4,'ok'],[4,'stale']]
    first=part([[0,None],[4,30]],events,n=3)
    q=trial([first],4)
    assert q['reported']==q['no_error'] and q['reported']['confirmed']==[2,[1]]
    assert q['reported']['all_replies']==[5,[1]] and q['reported']['area']==[120,120]
    second=part([[0,300],[3,0],[6,500],[9,None],[12,7]],[[6,'closed'],[6,'error']])
    q=trial([second],3)
    assert q['reported']['area']==[0,1500] and q['reported']['longest_s']==6
    assert q['no_error']['area']==[0,1000] and q['no_error']['longest_s']==5
    assert q['reported']['confirmed']==[0,[5]] and q['no_error']['confirmed']==[0,[4]]
    third=part([[0,5],[3,10],[8,1],[12,40],[14,2],[19,20]],[[9,'error'],[10,'error']])
    q=trial([third],6)
    assert q['reported']['area']==[15,164]
    assert q['no_error']['area']==[15,124]
    trial([second,third],1)
    q=trial([part([[0,20],[4,10]],[]),part([[4,20],[8,10]],[])],5)
    assert not q['reported']['eligible']
    assert trial([part([[0,10]],[])],1)['no_error']['longest_s']==0
    gen=random.Random(6224)
    for _ in range(240):
        parts=[]
        for j in range(gen.randrange(1,5)):
            t=100*j;reports=[[t,5]]
            for k in range(gen.randrange(2,13)):
                t+=gen.randint(1,6)
                reports.append([t,gen.choice([None,0,10,300,321,650])])
            events=[[gen.randint(j*100,t),gen.choice(['ok','ok','error','stale','closed','invalid'])] for _ in range(14)]
            parts.append(part(reports,events,version='2.23.0' if j%2==0 else '2.22.7'))
        trial(parts,gen.randint(1,18))
    return rows
def rejected():
    ref=s.read(here/'single_process.json')
    for name in ('reported','no_error'):
        for k in ('confirmed','all_replies','area','eligible','longest_s'):
            doc=deepcopy(ref)
            d=doc['versions']['2.22.7'][name]
            if k=='area':d[k][0]=d[k][1]+1
            elif k=='longest_s':d[k]=100000000
            elif k=='eligible':d[k]=0
            else:d[k][1][0]+=1
            try:s.verify(doc)
            except ValueError:pass
            else:raise AssertionError((name,k))
if __name__=='__main__':
    v=cases();rejected()
    print(json.dumps(v) if '--fixtures' in sys.argv else f'Passed {len(v)} window cases and 10 mutations')
