"""Independent standard-library reconstruction from previous anonymized captures."""
from pathlib import Path
from hashlib import sha256
from statistics import median
from itertools import product
from math import lcm
from fractions import Fraction
import gzip,json,sys,csv,io
HOME=Path(__file__).resolve().parent
RELEASE=HOME.parent if (HOME.parent/'r64').is_dir() else HOME.parent/'release'
TRIALS=[('screen',64,'measured','holdout',['c8x64','q0_repeat']),
        ('paired',64,'paired','paired',['c8x64']),
        ('panel12',64,'panel12','holdout',['p16t0321u32']),
        ('panel24',64,'panel24','holdout',['xv32O3']),
        ('counter',65,'capture','plain',['c8x64','p16t0321u32','xv32O3']),
        ('combined',67,'capture67','measure',['single','grid','loop'])]
COLS=['wall_ns','event_ns','checked']
S=10**9
def need(x,m):
    if not x:raise ValueError(m)
def summ(v):
    return [len(v),min(v),int(median(v)*2),max(v),sum(v)] if v else None
def readouts(group):
    return dict(n=len(group),bit4=sum(bool(v['flags']&4) for v in group),
        below400=sum(v['W']<400 for v in group),both=sum(v['W']<400 and v['flags']&4>0 for v in group),
        mW=summ([round(v['W']*1000) for v in group]),clock=summ([v['clock'] for v in group]),
        temp=summ([v['C'] for v in group]))
def part(data,tags):
    def measures(g):return [len(g)]+[sum(r[k] for r in g) for k in COLS]
    arms={k:measures([v for v in data if v['tag']==k]) for k in ['q0']+tags}
    pairs={}
    def gain(x,y):return int(Fraction(x-y,y)*S)
    for t in tags:
        sub=[v for v in data if v['tag'] in ('q0',t)]
        counts=[];support=[]
        for i in sorted({v['index'] for v in sub}):
            x,y=[measures([v for v in sub if v['tag']==k and v['index']==i]) for k in ('q0',t)]
            counts.append([i,x[0],y[0]])
            if x[0]>0 and y[0]>0:support.append((x,y))
        v=pairs[t]=dict(counts=counts,means=None)
        if not support:continue
        mul=lcm(*(r[0] for k in support for r in k))
        v.update(divisor=mul*len(support),means=[])
        for j in range(1,4):
            fr=[(Fraction(a[j],a[0]),Fraction(b[j],b[0])) for a,b in support]
            x=sum(u for u,w in fr)*mul;y=sum(w for u,w in fr)*mul
            need(x.denominator==y.denominator==1,'factor')
            v['means'].append(dict(ppb=gain(x,y),per_input=[gain(u,w) for u,w in fr],sum_a=int(x),sum_b=int(y)))
    return dict(n=len(data),gap_ns=summ([v['gap'] for v in data]),inside_ns=summ([v['cost'] for v in data]),
        rest_ns=summ([v['gap']-v['cost'] for v in data]),arms=arms,same=pairs)
def signs(unpolled,polled):
    tests={}
    for t,a in unpolled['same'].items():
        b=polled['same'][t]
        def keys(c):return [i for i,x,y in c['counts'] if x and y]
        if not a['means'] or not b['means'] or keys(a)!=keys(b):continue
        change=[y-x for x,y in zip(a['means'][0]['per_input'],b['means'][0]['per_input'],strict=True)]
        observed=sum(change)
        choices=product(*[(v,-v) for v in change])
        tests[t]=dict(ids=keys(a),difference_ppb=change,positive=sum(z>0 for z in change),
            signed_sum=observed,two_sided_count=sum(abs(sum(k))>=abs(observed) for k in choices),
            assignments=2**len(change))
    return tests
def exposure(key,release,name,stage,tags):
    folder=RELEASE/('r'+str(release))
    if not folder.is_dir() and release==67:folder=HOME.parent/'grid67'
    packed=(folder/(name+'.json.gz')).read_bytes();doc=json.loads(gzip.decompress(packed))
    active=doc['samples'][13:-2];rows=doc['rows']
    before=[];after=[];owners={}
    for j,q in enumerate(rows):
        q['reads']=[]
        q['checked']=q['checked_ns']-q['include_start']
        need(q['errors']==0 and q['boundaries'] and q['wall_ns']==q['end_ns']-q['begin_ns'],'original')
    for index,item in enumerate(active,13):
        need(item['limit']==item['enforced']==400 and item['C']<63 and not item['flags']&232,'meter limits')
        left=item['start_ns'];right=item['sample_ns']
        hit=[j for j,q in enumerate(rows) if q['include_start']<=left<=right<=q['checked_ns']]
        need(len(hit)==1,'ownership')
        j=hit[0];q=rows[j];q['reads'].append(item);owners[index]=[j+1,q['phase']]
        if right<=q['begin_ns']:before.append(item)
        elif left>=q['end_ns']:after.append(item)
        else:raise ValueError('overlap')
    aligned=True
    for q,last in zip(rows[1:],rows):
        q['prev']=bool(last['reads'])
        a,b=last['end_ns'],q['begin_ns']
        gap=[t for t in active if a<=t['start_ns']<=t['sample_ns']<=b]
        q['zone']=0 if not gap else 1+int(any(t['flags']&4 for t in gap))
        q['gap']=b-a
        q['cost']=sum(t['sample_ns']-t['start_ns'] for t in gap)
        aligned &= bool(gap)==q['prev']
    extra=[[*owners.get(i,[None,None]),i,time,bad] for i,time,bad,*_ in doc['rechecks']]
    data=[q for q in rows if q['phase']==stage]
    previous=[part([q for q in data if q['prev']==v],tags) for v in [False,True]]
    adjacent=[part([q for q in data if q['zone']==v],tags) for v in range(3)]
    return dict(id=key,hash=sha256(packed).hexdigest(),phase=stage,words_per=data[0]['words'],
        power=dict(all=readouts(active),pre=readouts(before),post=readouts(after),extra=extra),any=part(data,tags),
        previous=previous,adjacent=adjacent,aligned=aligned,sensitivity=signs(*previous))
def totals(rows):
    def block(y):return summ(y)[1:] if y else None
    points=[x for _,_,m in rows for x in m]
    return dict(reports=len(rows),reads=counts(points),display_tenths=block([a for _,a,_ in rows]),
         sum_squares=sum(a*a for _,a,_ in rows),average_mW=block([r[7] for r in points]),
         instant_mW=block([r[8] for r in points]),sm_MHz=block([r[12] for r in points]),
         temp_C=block([r[10] for r in points]))
def counts(rows):
    f=[r for r in rows if r[14]==4]
    return dict(n=len(rows),bit4=len(f),under_mean=sum(x[7]<400000 for x in f),
        under_instant=sum(x[8]<400000 for x in f),both_low=sum(max(x[7:9])<400000 for x in f),
        unflagged_over=sum(r[14]==0 and max(r[7:9])>400000 for r in rows))
def rail(folder):
    from bisect import bisect_left
    with gzip.open(folder/'monitor.csv.gz','rt',encoding='ascii') as stream:
        rd=csv.reader(stream)
        need(next(rd)=='index enter_ns energy_ns exit_ns delta_mJ limit_mW enforced_mW avg_mW instant_mW usage_mW C util sm_mhz mem_mhz flags wall_delta_ns'.split(),'labels')
        v=[list(map(int,row)) for row in rd]
    need(all(len(q)==16 and q[0]==k and q[5:7]==[400000]*2 and q[14] in (0,4) and
         max(abs(q[15]-q[1]),abs(q[15]-q[3]))<4*S for k,q in enumerate(v)),'power inputs')
    ticks=[r[1] for r in v];need(ticks==sorted(set(ticks)),'clock')
    origin=json.loads((folder/'monitor_method.json').read_bytes())['utc_origin_ns']
    records=json.loads((folder/'series.json').read_bytes())
    spans=[];irregular=0;missing=0
    for job in records:
        for a,b in zip(job['reports'],job['reports'][1:]):
            lo=a[0]*S-origin;hi=b[0]*S-origin
            if lo<v[0][3] or hi>v[-1][1]:continue
            if hi-lo!=60*S:irregular+=1
            elif b[1] is None:missing+=1
            else:spans.append((lo,hi,b[7],round(b[1]*10)))
    bins=[]
    for margin in [4,8,12,18]:
        kept=[];thin=step=0
        for lo,hi,mem,speed in spans:
            left=lo+margin*S;right=hi-margin*S
            snap=v[bisect_left(ticks,left):bisect_left(ticks,right)]
            used=[y for y in snap if max(y[3],y[-1])<right and y[-1]>=left]
            if len(used)<54-2*margin:thin+=1;continue
            if any(b[0]!=a[0]+1 or b[15]<=a[15] for a,b in zip(used,used[1:])):step+=1;continue
            kept.append((mem,speed,used))
        cohorts={}
        for mem in (13801,14001):
            match=[q for q in kept if q[0]==mem and {r[13] for r in q[2]}=={mem}]
            high=[q for q in match if min(r[11] for r in q[2])>=90]
            def choice(mask):return totals([q for q in high if {r[14] for r in q[2]}==mask])
            cohorts[str(mem)]=dict(matched=totals(match),high=totals(high),all_flagged=choice({4}),mixed=choice({0,4}),clear=choice({0}))
        bins.append(dict(margin_s=margin,drop=dict(thin=thin,step=step),kept=totals(kept),cohorts=cohorts))
    cross={'0':[[0]*3 for _ in range(3)],'4':[[0]*3 for _ in range(3)]}
    bucket=lambda x:0 if x<400000 else 1 if x==400000 else 2
    for r in v:cross[str(r[14])][bucket(r[7])][bucket(r[8])]+=1
    return dict(all=counts(v),intersection=cross,distinct_power_values=sum(x[7]!=x[9] for x in v),
        high=counts([x for x in v if x[11]>=90]),backsteps=sum(b[15]<a[15] for a,b in zip(v,v[1:])),
        skew_below_four_seconds=True,pairs=len(spans),irregular=irregular,no_rate=missing,by_margin=bins,
        diagnostic=True,acceptance=False,causal=False)
def valid(q):
    c=q['intersection'];a=q['all']
    need(a['n']==sum(sum(map(sum,w)) for w in c.values()) and sum(map(sum,c['4']))==a['bit4'],'power matrix')
    need(a['both_low']==c['4'][0][0] and a['under_mean']==sum(c['4'][0]) and a['under_instant']==sum(x[0] for x in c['4']),'power stats')
    need(q['diagnostic'] and q['causal'] is q['acceptance'] is False,'purpose')
    for part in q['by_margin']:
        need(sum(part['drop'].values())+part['kept']['reports']==q['pairs'],'clock exclusions')
        for g in part['cohorts'].values():
            need(g['high']['reports']<=g['matched']['reports'] and not g['clear']['reads']['bit4'],'load')
            h=g['high']
            pieces=[g[t] for t in ['all_flagged','mixed','clear']]
            need(all(sum(y['reads'][k] for y in pieces)==h['reads'][k] for k in h['reads']),'sum')
            need(sum(y['reports'] for y in pieces)==h['reports'] and
                sum(y['sum_squares'] for y in pieces)==h['sum_squares'],'reports')
            for v in g.values():
                d=v['display_tenths'];n=v['reports']
                if n:need(d[0]*n<=d[3]<=n*d[2] and d[3]**2<=n*v['sum_squares'],'moment')
                else:need(d is None,'empty')
def main():
    if (HOME/'SHA256SUMS').exists():
        files=set()
        for row in (HOME/'SHA256SUMS').read_text('ascii').splitlines():
            h,f=row.split('  ')
            need(Path(f).name==f and f not in files and sha256((HOME/f).read_bytes()).hexdigest()==h,'file')
            files.add(f)
        need(files=={v.name for v in HOME.iterdir() if v.is_file()}-{'SHA256SUMS'},'file set')
    need(len(sys.argv)<3,'optional private ledger folder')
    z=dict(trials=[exposure(*v) for v in TRIALS],diagnostic=True,causal=False,changes_rank=False,columns=COLS)
    need(z==json.loads((HOME/'exposure68.json').read_bytes()),'benchmarks')
    p=json.loads((HOME/'power68.json').read_bytes());valid(p)
    if len(sys.argv)==2:need(rail(Path(sys.argv[1]))==p,'local telemetry')
    print('R68',sum(t['power']['all']['n'] for t in z['trials']),p['all']['n'],'local ledger' if len(sys.argv)==2 else 'aggregate')
if __name__=='__main__':main()
