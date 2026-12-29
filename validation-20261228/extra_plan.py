"""Order and decision rule for K780 producer placement on the same known inputs.
The same-control labels measure order noise. No mining or pool-rate inference.
"""
from pathlib import Path
from fractions import Fraction
from collections import Counter
import sys,json
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import read,sha,save,encode,need,NS,number
import extra_layout as layout
from extra_layout import CONTROL,OLD
MAC=2720*160*256*65536
FILES='extra_plan.py extra_layout.py extra_trial.py extra_build.json k780_trial.py k780_compile.py k780_build.json k780_inputs.json section_limits.py precheck.py client_watch.py pdh_pair.py pdh_spacing.py matched.py stream_device.py stream_meter.py stream_protocol.py'.split()
PREFIX=5
def actual(tag):return CONTROL if tag in ('same','repeat') else tag
def labels(kept):
    need(len(kept)>=3 and kept[:2]==[CONTROL,OLD] and set(kept)<={OLD,*layout.CANDIDATES}
        and len(kept)==len(set(kept)),'compiled tags')
    items=kept+(['same'] if len(kept)%2 else ['same','repeat'])
    need(len(items)%2==0 and len(items)<=18,'number of treatments')
    return items
def path(labels,idx,direction):
    n=len(labels)
    need(n%2==0 and n>=4 and len(set(labels))==n and direction in (0,1) and idx in range(4),'balanced design')
    # First-order balanced order for even n, incl. a self-predecessor in slot 0.
    offsets=[0]+[(j+1)//2 if j%2 else -(j//2) for j in range(1,n)]
    seq=sorted(labels,key=lambda t:sha(encode(['extra/v1',idx,t])))
    matrix=[[seq[(j+r)%n] for j in offsets] for r in range(n)]
    if direction:matrix=[row[::-1] for row in matrix[::-1]]
    rows=[];pairs=[]
    for block,v in enumerate(matrix):
        for pos in range(-PREFIX,n):
            tag=v[max(pos,0)];prev=v[max(pos-1,0)]
            if pos>=0:pairs.append((prev,tag))
            rows.append(dict(index=idx,side=direction,block=block,position=pos,tag=tag,arm=actual(tag),previous=prev))
    need(len(set(pairs))==n*n and all(set(col)==set(labels) for col in zip(*matrix)),'first-order history')
    return rows
def sections(tags):
    items=labels(tags)
    out=[]
    for side in [0,1]:
        for i in (range(4) if not side else reversed(range(4))):
            out.append(path(items,i,side))
    for j in range(4):
        f=[x for x in out[j] if x['position']>=0]
        b=[x for x in out[7-j][::-1] if x['position']>=0]
        need([x['tag'] for x in f]==[x['tag'] for x in b],'mirror')
        for entry,x in enumerate(out[j]):
            if x['position']<0:continue
            y=out[7-j][-1-entry+PREFIX]
            need(x['tag']==y['tag'] and x['position']+y['position']==len(items)-1,'physical linear drift')
    return out
def contract():
    built=read(root/'extra_build.json')
    eligible=layout.verify_build(built)
    design=sections(eligible)
    m=len(labels(eligible))
    return dict(version=1,scope='same K780 fragments, alternate row producers',control=CONTROL,
        eligible=eligible,labels=labels(eligible),sections=len(design),schedule=sha(encode(design)),
        launches=sum(map(len,design))*4,scored_per_label=8*m*4,matrix_mac=MAC,margin_pct=0.5,
        all_sources={p:sha((root/p).read_bytes()) for p in FILES},pool_th=None)
def sealed():
    q=contract()
    need(encode(q)==encode(read(root/'extra_plan.json')),'different registered protocol')
    return sha(encode(q))
def compress(rows,eligible):
    idx=0;out=[]
    for group in sections(eligible):
        part=[]
        for plan in group:
            x=rows[idx];idx+=1
            need(encode({k:x[k] for k in plan})==encode(plan),'schedule')
            part.append([x['wall_ns'],x['event_ns']])
        out.append(part)
    need(idx==len(rows),'unused rows')
    return out
def score(data,eligible,gap):
    need(number(gap) and gap>0 and len(data)==8,'measurement')
    plan=sections(eligible);all_labels=labels(eligible);m=len(all_labels)
    rows=[]
    for block,(measurements,design) in enumerate(zip(data,plan,strict=True)):
        need(len(measurements)==len(design),'section')
        for t,x in zip(measurements,design):
            need(len(t)==2 and all(number(v) for v in t) and 0<t[0]<NS and 0<t[1]<800_000_000 and
                t[1]*999-2_000_000<=(t[0]+1_000_000)*1000,'duration')
            rows.append((x['tag'],x['index'],x['side'],x['position'],x['previous'],t))
    scored=[x for x in rows if x[3]>=0]
    def rate(times,c):
        return Fraction(len(times)*4*MAC,1000*sum(t[c] for t in times))
    def subset(records,tag,c):
        control=[r[-1] for r in records if r[0]==CONTROL]
        probe=[r[-1] for r in records if r[0]==tag]
        need(len(probe)==len(control)>0,'paired count')
        a,b=rate(control,c),rate(probe,c)
        return dict(n=len(probe),tmac_s=float(b),gain_pct=float((b/a-1)*100))
    def by(tag,c):
        def changes(q,values):return [subset([a for a in scored if a[q]==v],tag,c)['gain_pct'] for v in values]
        r=subset(scored,tag,c)
        need(r['n']==8*m,'trial count')
        return dict(**r,inputs=changes(1,range(4)),sides=changes(2,range(2)),
                    preceding=changes(4,all_labels),positions=changes(3,range(m)),
                    full=subset(rows,tag,c)['gain_pct'])
    def bounds(q):return [q['gain_pct'],q['full'],*q['inputs'],*q['sides']]
    result={t:{name:by(t,c) for c,name in enumerate(('wall','event'))} for t in all_labels}
    floor=max([.5]+[abs(g) for tag in all_labels if tag!=CONTROL and actual(tag)==CONTROL
             for v in result[tag].values() for g in bounds(v)])
    keep=[]
    for t in eligible[2:]:
        r=result[t]
        if gap<=NS and min(g for v in r.values() for g in bounds(v))>floor and all(
              sum(x>0 for x in v[f])*4>=3*m for v in r.values() for f in ('preceding','positions')):
            keep.append(t)
    return dict(launches=4*len(rows),scored=4*len(scored),per_label=32*m,stats=result,minimum_pct=floor,
                retest=sorted(keep,key=lambda t:(-result[t]['wall']['gain_pct'],t)),pool_th=None)
def verify(doc):
    need(doc['plan']==sealed() and doc['pool_th'] is None,'identity')
    return score(doc['series'],contract()['eligible'],doc['max_gap_ns'])
if __name__=='__main__':
    if sys.argv[1:]==['--seal']:
        p=root/'extra_plan.json';q=contract()
        if not p.exists():save(p,q,False)
        print('Protocol',sealed(),q['launches'],q['scored_per_label'])
    else:
        q=verify(read(root/'extra_summary.json'))
        for t,v in q['stats'].items():print(t,v['wall']['tmac_s'],v['wall']['gain_pct'])
        print('Follow-up',q['retest'])

