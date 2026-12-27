"""Interior tests, concurrent durations and matched range budgets. CPU-only, Python 3.12."""
from pathlib import Path
from bisect import bisect_left,bisect_right
from collections import Counter,defaultdict
from itertools import pairwise
from math import fsum
import json,sys,statistics
sys.path.insert(0,str(Path(__file__).resolve().parent))
import markers as m
from markers import need
def histogram(intervals,lo,hi):
    """Time under exactly k simultaneous long intervals, clipped to [lo,hi)."""
    need(lo<hi and intervals,'span')
    edges=Counter()
    for line in intervals:
        end=-1
        for a,b in line:
            need(end<=a<b,'overlap')
            end=b
            if b<=lo or a>=hi:continue
            edges[max(lo,a)]+=1
            edges[min(hi,b)]-=1
    result=[0]*(len(intervals)+1)
    last,n=lo,0
    for now,change in sorted(edges.items()):
        result[n]+=now-last
        n+=change
        need(0<=n<len(result),'depth')
        last=now
    result[0]+=hi-last
    need(n==0 and sum(result)==hi-lo and min(result)>=0,'time conservation')
    return result
def duration(grid,cut):
    lo=max(v[0] for g in grid for v in g)
    hi=min(v[-1] for g in grid for v in g)
    need(0<=lo<hi,'common span')
    spans=[[[[a,b] for a,b in pairwise(v) if b-a>=cut] for v in g] for g in grid]
    real=[0]*9
    mix=[0]*9
    for i,group in enumerate(spans):
        cross=[spans[(i+j)%len(grid)][j] for j in range(8)]
        for result,g in [(real,group),(mix,cross)]:
            part=histogram(g,lo,hi)
            for k,n in enumerate(part):result[k]+=n
    total=sum(max(0,min(b,hi)-max(a,lo)) for g in spans for v in g for a,b in v)
    for h in [real,mix]:
        need(sum(h)==(hi-lo)*len(grid) and sum(i*v for i,v in enumerate(h))==total,'permutation')
    return dict(span_ns=hi-lo,long_warp_ns=total,group_ns=real,regrouped_ns=mix)
def pool(ops,durations):
    need(ops>0 and durations and min(durations)>0,'work or lane duration')
    return fsum(ops/(1000*len(durations)*t) for t in durations)
def static_costs(k,r,grid):
    # Hypothetical fluid redistribution of equal panels at fixed observed
    # service rates. All scheduling overhead is waived.
    groups=[max(v[-1] for v in s)-min(v[0] for v in s) for s in grid]
    lanes=[v[-1]-v[0] for s in grid for v in s]
    ops=r['ops']
    need(ops==1360*128*64*2*4*4*(32768 if r['kind']=='fp4' else 8192),'panel work')
    need(0<min(lanes)<=max(lanes)<=max(groups)<=max(v[-1] for s in grid for v in s)
         <=r['wall_ns'],'span bounds')
    return dict(run=k,kind=r['kind'],blocks=r['requested'],phase=r['phase'],seed=r['seed'],
         ops=ops,wall_ns=r['wall_ns'],wall_tops=ops/(1000*r['wall_ns']),
         group_tops=pool(ops,groups),warp_tops=pool(ops,lanes),best_warp_ns=min(lanes),
         clone_tops=ops/(1000*min(lanes)))
def passes(ops,terms,ppm):
    # Interval comparison. Each lane adds an error strictly below 1e-9 TOPS.
    need(type(ppm) is int and 0<=ppm<=10**6 and ops>0 and terms,'budget')
    num=ops*(10**6)*(10**9)
    count=1000*len(terms)
    target=3352*10**9
    ticks=[ordinary*10**6+same*(10**6-ppm) for ordinary,same in terms]
    need(min(ticks)>0,'zero time')
    low=sum(num//(count*t) for t in ticks)
    if low>=target:return True
    if low+len(terms)<=target:return False
    from fractions import Fraction
    return sum(Fraction(num,count*t) for t in ticks)>=target
def reduction(ops,terms):
    need(terms and all(a>0 and b>=0 for a,b in terms),'terms')
    if passes(ops,terms,0):return 0
    if not passes(ops,terms,10**6):return None
    lo,hi=0,10**6
    while lo+1<hi:
        mid=(lo+hi)//2
        if passes(ops,terms,mid):hi=mid
        else:lo=mid
    return hi
def erase(grid,cut,ops):
    # Deliberately unrealistic sensitivity calculation. Keep only the
    # intersection of all eight long spans, eliminating even real computation
    # in non-common parts. Each group has its own span here.
    times=[];joint_ns=long_ns=0
    for seq in grid:
        line=[[(a,b) for a,b in pairwise(v) if b-a>=cut] for v in seq]
        shared=histogram(line,max(v[0] for v in seq),min(v[-1] for v in seq))[8]
        joint_ns+=shared
        for v,ranges in zip(seq,line):
            dur=sum(b-a for a,b in ranges)
            need(0<=shared<=dur<v[-1]-v[0],'duration bounds')
            times.append((v[-1]-v[0]-dur,shared))
            long_ns+=dur
    return dict(cut_ns=cut,long_warp_ns=long_ns,joint_group_ns=joint_ns,
                keep_common_tops=pool(ops,[a+b for a,b in times]),
                erase_all_tops=pool(ops,[a for a,b in times]),
                min_uniform_ppm=reduction(ops,times))
def interior(seq,skip,a,b,med):
    # Return one indicator per anchor, even if several peers hit it.
    cnt=central=gap=two=middle_mark=middle_any=mx=0
    u=a+(b-a+3)//4
    w=b-(b-a+3)//4
    for j,v in enumerate(seq):
        if skip==j:continue
        start=bisect_left(v,a);stop=bisect_right(v,b)-1
        mid=bisect_left(v,u)
        middle_mark|=int(mid<len(v) and v[mid]<=w)
        middle_any|=int(mid+1<len(v) and v[mid+1]<=w)
        normal=0
        for k in range(start,stop):
            left,right=v[k],v[k+1]
            if 2*(right-left)>3*med:continue
            normal+=1
            margin=min(left-a,b-right)
            mx=max(mx,margin)
            gap|=int(margin>=med)
            central|=int(margin*4>=b-a)
        two|=int(normal>=2)
        cnt+=normal
    return (int(cnt>0),two,central,gap,middle_mark,middle_any,cnt,mx)
fields=('any','two_same_peer','central','margin','central_mark','central_any_segment','segments','max_margin_ns')
def tally(x,values):
    for k,n in zip(fields,values):
        if k=='max_margin_ns':x[k]=max(x[k],n)
        else:x[k]+=n
def compare(g,cut,med):
    all_n=n=0
    sam=Counter()
    dif=Counter()
    local_n=0
    local=Counter()
    ungated=Counter()
    witnesses=[]
    for i,group in enumerate(g):
        ref=g[(i+1)%len(g)]
        first=max(q[0] for q in group)
        last=min(q[-1] for q in group)
        other_first=max(q[0] for q in ref)
        other_last=min(q[-1] for q in ref)
        for j,v in enumerate(group):
            for t,(a,b) in enumerate(pairwise(v)):
                if b-a<cut:continue
                all_n+=1
                own=interior(group,j,a,b,med)
                tally(ungated,own)
                if own[2] or own[3]:
                    for l,q in enumerate(group):
                        if j==l:continue
                        u=bisect_left(q,a);stop=bisect_right(q,b)-1
                        for slot in range(u,stop):
                            c,d=q[slot],q[slot+1]
                            delta=min(c-a,b-d)
                            if 2*(d-c)<=3*med and (delta>=med or 4*delta>=b-a):
                                witnesses.append([i,j,t,l,slot,a,b,c,d,4*delta>=b-a])
                if a<first or b>last:continue
                local_n+=1
                tally(local,own)
                if a<other_first or b>other_last:continue
                n+=1
                tally(sam,own)
                tally(dif,interior(ref,j,a,b,med))
    central=[v for v in witnesses if v[-1]]
    need(ungated['central']==len({tuple(v[:3]) for v in central}),'central witnesses')
    return dict(anchors=all_n,ungated=ungated,local_n=local_n,local=local,matched=n,own=sam,other=dif,
                deep=witnesses,central_groups=len({v[0] for v in central}),central_pairs=len(central),
                central_peers=len({(v[0],v[3],v[4]) for v in central}))
def probe(i,r,g):
    med=statistics.median(b-a for s in g for v in s for a,b in pairwise(v))
    need(med==int(med)==r['overlap']['median_ns'],'median')
    med=int(med)
    cut=max(150000,med*3)
    c=compare(g,cut,med)
    need(c['anchors']==r['overlap']['all_anchors'] and 0<c['matched']<=c['local_n']<=c['anchors'],'anchors')
    return dict(run=i,kind=r['kind'],blocks=r['requested'],seed=r['seed'],median_ns=med,cut_ns=cut,
                **c,**duration(g,cut),sensitivity=[erase(g,t,r['ops']) for t in (100000,150000,200000)]
                if r['kind']=='fp4' else [])
def aggregate(rows):
    out={}
    for typ in ('int8','fp4'):
        for size in (1,2,4,8,0):
            rec=[d for d in rows if d['kind']==typ and size in (0,d['blocks'])]
            need(len(rec)==(2 if size else 8),'groups')
            agg={s:sum(d[s] for d in rec) for s in ('anchors','local_n','matched','span_ns','long_warp_ns',
                        'central_groups','central_pairs','central_peers')}
            for f in ('ungated','local','own','other'):
                agg[f]={k:(max if k=='max_margin_ns' else sum)(d[f][k] for d in rec) for k in fields}
            for f in ('group_ns','regrouped_ns'):
                agg[f]=[sum(ns) for ns in zip(*(d[f] for d in rec))]
            out[typ+('-'+str(size) if size else '')]=agg
    return out
def budget(raw,summary):
    # Account for each record in its own pass. No join of simultaneous
    # instructions, eligible warps, sync reasons or marker intervals.
    def rows(phase):return [r for r in raw['rows'] if r['phase']==phase]
    data={}
    for name in ('occupancy','tensor'):
        group=raw['ranges'][name]
        need(group['passes']==1 and group['manual'] is True and not group['dropped'] and
             len(group['raw'])==len(rows(name))==34,'pass')
        vals=[]
        for k,(x,r) in enumerate(zip(group['raw'],rows(name))):
            tag=r['tag']
            need(group['planned'][k]==x['name'] and r['count']==1 and not r['errors'] and
                 r['pre']['limit']==r['post']['limit']==400,'phase check')
            reads=dict(zip(group['metrics'],x['counters'],strict=True))
            for metric,v in reads.items():
                units=2 if metric=='sm__issue_active.sum' else 1
                need(type(v) in (int,float) and v>0 and (v*units)%1==0,'metric precision')
            elapsed=reads['sm__cycles_elapsed.sum']
            active=reads['sm__cycles_active.sum']
            need(0<active<=elapsed and r['wall_ns']>0,'duration')
            item=dict(tag=tag,side=r['side'],wall_ns=r['wall_ns'],event_ns=r['event_ns'],metrics=reads)
            if name=='occupancy':
                need(0<reads['smsp__warps_eligible.sum']<=reads['smsp__warps_active.sum']<=48*active
                     and reads['sm__issue_active.sum']<=active and 'sm__inst_executed_pipe_tensor.sum' not in reads,'warps')
            else:
                a=summary['arms'][tag]
                ops=a['omma']*32768+a['qmma']*16384
                need(ops==510*128*64*2*128*65536 and 'smsp__warps_eligible.sum' not in reads and
                     a['omma']+a['qmma']==reads['sm__inst_executed_pipe_tensor.sum'],'instruction identity')
                item.update(operations=ops,omma=a['omma'],qmma=a['qmma'],
                    pre_mhz=r['pre']['clock'],post_mhz=r['post']['clock'],
                    target_ns=ops/(3352*1000),wall_tops=ops/(1000*r['wall_ns']),
                    event_tops=ops/(1000*r['event_ns']),
                    fixed_active_ratio_tops=ops*elapsed/(1000*r['event_ns']*active),
                    effective_elapsed_mhz=elapsed*1000/(170*r['event_ns']),
                    required_active_mhz=active*3352*10**6/(ops*170))
            vals.append(item)
        data[name]=vals
    return data
def run():
    old,index=m.open_run()
    projections=[];details=[];costs=[];count=0
    for i,r,g in m.expand(old['runs'],index):
        projections.append(m.project(r,g))
        count+=sum(len(v) for s in g for v in s)
        if r['phase']=='observed':details.append(probe(i,r,g))
        if r['phase']!='small':costs.append(static_costs(i,r,g))
    need(count==2937600 and len(details)==16 and len(costs)==48,'measurements')
    n,k=m.recompute(projections)
    need(n==16 and k==1295,'offsets')
    return dict(total_markers=count,r42_cases=k,records=details,summary=aggregate(details),costs=costs,
                counters=budget(*m.profiled()))
if __name__=='__main__':
    m.manifest()
    x=run()
    need(m.compact(x)==m.compact(m.load(m.root/'analysis.json.gz')),'analysis')
    print(json.dumps(dict(markers=x['total_markers'],r42=x['r42_cases'],int8=x['summary']['int8'],
          fp4=x['summary']['fp4'],ranges={k:len(v) for k,v in x['counters'].items()}),indent=2))
