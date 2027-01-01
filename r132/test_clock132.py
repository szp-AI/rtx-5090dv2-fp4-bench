"""In-memory clock diagnostics against R132's own numerical fixtures.
--original is for an isolated checkout of the original release only.
"""
from pathlib import Path
from collections import defaultdict
from copy import deepcopy
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import project132 as p,test132 as fixtures,review132 as review
from parents132 import need,enc,sha,window
PRIOR='62f84cb132d05166ac283e81dee498f8a50e40bce1d9a52c5d9a2f37c8c1485b'
def pairs(rows):
    groups=defaultdict(list)
    for i,r in enumerate(rows):
        if r['phase']=='plain' and r['slot']%8<2:
            groups[r['index'],r['slot']//64,r['tag']].append(i)
    return [sorted(g) for g in groups.values()]
def shifts(k,source,rows):
    n,d,g=p.ACTIVE[k]
    lead=next(i for i,r in enumerate(rows)if r['phase']=='draw')
    def mutation(label):
        z=deepcopy(source);x=z['vectors']
        if label=='draw':x[lead][0]=rows[lead-1]['checked_ns']+1
        if label=='initial':x[0][0]=1
        if label=='late':
            x[-1][0]=111*10**9
            z['observed_end_ns']=117*10**9
        if label=='sampling':z['gap_ns']=1
        if label=='end':z['observed_end_ns']=120*10**9
        if label=='polls':z['polls']=999999
        if label=='hidden':z['observed_end_ns']=rows[-1]['checked_ns']+1
        return z
    for name in ('draw','initial','late','sampling','end','polls','hidden'):
        yield name,mutation(name)
def rejected(fn,*args):
    try:fn(*args)
    except ValueError:return 1
    raise AssertionError('inconsistent record accepted')
def edge_cases(k,source,negative,rows):
    n,d,g=p.ACTIVE[k]
    r=deepcopy(rows)
    possible=p.STAGES[k][0]-n-d
    for q in (0,1,possible):
        need(p.visible_limits(k,dict(negative,event_excess=q),r)==0,'hidden faults possible')
    failures=rejected(p.visible_limits,k,dict(negative,event_excess=possible+1),r)
    for idx in (0,next(i for i,v in enumerate(r) if v['phase']=='draw'),len(r)-1):
        v=r[idx]
        old=v['event_ns']
        allow=(1000*v['wall_ns']+2000000)//999
        v['event_ns']=allow
        need(p.visible_limits(k,source,r)==0,'last admissible integer')
        v['event_ns']=allow+1
        failures+=rejected(p.visible_limits,k,source,r)
        failures+=rejected(p.visible_limits,k,negative,r)
        for q in (1,possible+1):
            need(p.visible_limits(k,dict(negative,event_excess=q),r)==1,'unusable and flagged')
        failures+=rejected(p.visible_limits,k,dict(negative,event_excess=possible+2),r)
        v['event_ns']=old
    # A narrower-than-possible sampling span, even if every row alone fits.
    wall=max(z['wall_ns']for z in rows)
    failures+=rejected(p.visible_limits,k,dict(source,gap_ns=wall),rows)
    failures+=rejected(p.visible_limits,k,dict(source,polls=17),rows)
    if k!='trial':
        # The first draw is preceded by the nomination, each needs an instant.
        row=deepcopy(rows)
        row[n]['include_start']=row[n-1]['checked_ns']+2
        failures+=rejected(p.visible_limits,k,source,row)
    return failures
def main(old,pipe):
    need(old==(sha(Path(p.__file__).read_bytes())==PRIOR),'choose the matching source revision')
    data,unusable,_=fixtures.make()
    output=[]
    totals=[0,0,0]
    for k in (106,'trial',113):
        source=data[k]
        prefix=[]
        for key in window.PRIORITY:
            if key==k:break
            prefix.append(unusable.get(key,data[key]))
        def check(x):return review.read(review.pack(prefix+[x]))
        baseline=check(source)
        rows,_=p.recover(k,source)
        pairs_here=pairs(rows)
        need(len(pairs_here)==(96 if k==106 else 48),'disjoint pairs')
        for i,j in pairs_here:
            v=deepcopy(source)
            r=v['vectors']
            r[i][4]+=100000;r[j][4]-=100000
            need(sum(999*x[4]>1000*x[2]+2000000 for x in r)==1,'single visible excess')
            if old:need(enc(check(v))==enc(baseline),'score changed')
            else:
                try:check(v)
                except ValueError as err:need(str(err)=='inconsistent event excess','other rejection')
                else:raise AssertionError('unreported excess')
            totals[0]+=1
        for key,v in shifts(k,source,rows):
            if old:check(v)
            else:rejected(check,v)
            totals[1]+=1
        if not old:totals[2]+=edge_cases(k,source,unusable[k],rows)
        if pipe:output.append(dict(source=source,groups=pairs_here))
    need(totals==[192,21,0 if old else 38],'coverage')
    if pipe:print(enc(dict(kind='clock fixtures',cases=output)).decode('ascii'))
    else:print('original accepted' if old else 'replay rejected',*totals)
if __name__=='__main__':
    need(sys.argv[1:] in ([],['--pipe'],['--original']),'option')
    main('--original'in sys.argv,'--pipe'in sys.argv)
