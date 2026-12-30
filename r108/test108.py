"""Negative controls have no performance meaning. All exported examples are marked."""
from pathlib import Path
from itertools import product
from copy import deepcopy
import sys,random,json,gzip,base64
sys.path.insert(0,str(Path(__file__).resolve().parent))
import span108 as m,test103 as old
from span108 import need,enc,sha
def brute():
    rng=random.Random(108);checked=0;instances=0
    for size in range(8):
        for _ in range(20):
            steps=[rng.randrange(1,12) for k in range(7)]
            work=[1]*7;parts=[[],[],[]]
            for j in range(size):parts[rng.randrange(3)].append(rng.randrange(1,13))
            bins=[];values=[];keys=[]
            for j,period in enumerate(steps):
                if j in (0,2,4,6):keys.append(len(bins))
                bins.append(period);values.append(1)
                if j in (0,2,4):
                    extra=parts[j//2];bins+=extra;values+=[0]*len(extra)
            answer=m.sensitivity(bins,values,[keys[:2],keys[2:]])
            # Enumerate each individual zero's three destinations independently.
            starts=[(v,j) for j,b in enumerate(parts) for v in b]
            options=set();cost=[None,None]
            for dest in product(range(3),repeat=size):
                t=[sum(v for (v,_),d in zip(starts,dest) if d==j) for j in (0,2)]
                changes=sum(j!=d for (_,j),d in zip(starts,dest))
                x=steps[1]+t[0];y=steps[5]+t[1]
                early=x+steps[0]+steps[2]<y
                late=y+steps[4]+steps[6]<x
                options.add((early,late))
                for j,valid in enumerate((early,late)):
                    if valid and (cost[j] is None or changes<cost[j]):cost[j]=changes
                checked+=1
            need((len(options)==1)==answer['robust'] and cost==[answer['min_moves_early_less'],
                answer['min_moves_late_less']],'exhaustive assignment')
            instances+=1
    return instances,checked
def rewrite(doc,where,num,pad,at):
    old_row=doc['profiles'][where]
    q=old.series(old_row['tag'],num)
    q['grid'][at:at]=[q['grid'][0][:] for _ in range(pad)]
    q.update(event_ns=old_row['event_ns'],ordinal=old_row['ordinal'],filled=len(q['grid'])+1)
    doc['profiles'][where]=q
    return q
def make():
    doc=old.simulate()
    selected=[i for i,v in enumerate(doc['profiles']) if v['tag']=='u2'][:8]
    config=[(768,128),(768,4),(768,3),(764,3)]
    for h,(n,pad) in enumerate(config):
        a,b=[rewrite(doc,i,n,pad,at) for i,at in zip(selected[h*2:h*2+2],[31,721])]
        need(a['event_ns']==b['event_ns']==123000000 and sorted(a['grid'])==sorted(b['grid']),'paired')
        need([v for v in a['grid'] if v[3]]==[v for v in b['grid'] if v[3]],'same nonzero order')
    return doc,selected
def run(pipe):
    d,where=make()
    baseline=m.base.check(d)
    need(baseline['timing_usable'] is True and baseline['verified_pm']==96,'legacy accepted')
    raw=gzip.compress(enc(dict(d,fixture=True)),compresslevel=2,mtime=0)
    baseline['sha256']=sha(raw)
    out=m.screened(d,baseline)
    need(out['preserved_events']==296 and out['permitted_pm']==90 and out['robust']==88,'retention')
    expected=[]
    for j,i in enumerate(where):
        prev=baseline['series'][i]
        sign=m.old.compare_ends(prev)['time']
        now=out['checks'][i];bounds=now['bounds']
        need(now['status']==['conflict','conflict','edge','inside'][j//2] and
            sign==('late_less' if j%2==0 else 'early_less'),'direction')
        need(now['stable_sign'] is None and now['pm_usable']==(j>=6),'uncertainty')
        if j>=6:
            x=now['observed']
            need(bounds['outer_ns']<123000000 and not x['robust'] and
                sorted([x['min_moves_early_less'],x['min_moves_late_less']])==[0,3],'passes time only')
        expected.append([bounds['interior_zero_bins'],bounds['required_ns'],sign,now['status']])
    if pipe:
        print(enc(dict(fixture=True,source=base64.b64encode(raw).decode(),legacy=baseline,revised=out)).decode())
        return
    need(m.minimum([17,19,3],[0,1,0])['required_ns']==0 and m.minimum([3,5],[1,1])['required_ns']==0,'short')
    need(m.minimum([3,5,11],[1,0,1])['required_ns']==5,'zero gap')
    need(m.band(123000000,123000000)=='inside' and m.band(123000001,123000000)=='edge','nominal')
    limit=(1000*123000000+2000000)//999
    need(m.band(limit,123000000)=='edge' and m.band(limit+1,123000000)=='conflict','margin')
    try:m.verify(raw)
    except ValueError:pass
    else:raise RuntimeError('fixture entered device reader')
    print('Synthetic only',expected[::2],expected[-1])
    print('Independent enumeration',brute(),'events',out['preserved_events'],'time',out['permitted_pm'],'robust',out['robust'])
if __name__=='__main__':
    need(sys.argv[1:] in ([],['--pipe']),'mode')
    run(bool(sys.argv[1:]))
