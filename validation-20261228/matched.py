"""Paired measurements balanced against the preceding two physical kernels.
Schedules and statistics only. Does not import hardware bindings.
"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from fractions import Fraction as F
from collections import Counter
from statistics import median
from stream_protocol import OPS,need,number,sha,NS
ORDER='00010111'
CONTEXTS=('00','01','10','11')
CLOCKS=('wall_ns','event_ns')
def order(i,side):
    need(0<=i<8 and side in (0,1),'order')
    raw=ORDER if side==0 else ORDER[::-1]
    body=raw[i:]+raw[:i]
    v=body[-2:]+body
    need(sorted(v[j-2:j+1] for j in range(2,10))==[format(k,'03b') for k in range(8)],'triples')
    return v
def schedule(a,b,inputs):
    need(a!=b and len(inputs)==8,'contrast')
    for side in (0,1):
        for k in (range(8) if not side else reversed(range(8))):
            v=order(k,side)
            for j,bit in enumerate(v):
                yield dict(side=side,block=k,position=j-2,index=inputs[k],arm=(a,b)[int(bit)],
                           history=v[j-2:j] if j>=2 else None,bit=int(bit))
def layout():
    pairs=list(schedule('q0','choice',list(range(1,9))))
    for side in [0,1]:
        q=[x for x in pairs if x['side']==side and x['position']>=0]
        for k in range(8):
            p=[x for x in q if x['block']==k]
            need(len(p)==8 and len({x['history']+str(x['bit']) for x in p})==8,'complete block')
            p=[x for x in q if x['position']==k]
            need(sum(x['bit'] for x in p)==4 and len({x['history']+str(x['bit']) for x in p})==8,'position')
        need(all(count==8 for count in Counter((x['history'],x['bit']) for x in q).values()),'cell balance')
    return dict(per_arm=64,unscored=32,scored=128,repeats_per_cell_and_side=8)
def contrast(rows,a,b,inputs,operations=OPS,ai=True):
    fixed=list(schedule(a,b,inputs))
    need(len(rows)==len(fixed),'complete experiment')
    for r,v in zip(rows,fixed):
        need(all(r[k]==z and type(r[k]) is type(z) for k,z in v.items()),'schedule mismatch')
        need(r['count']==4 and number(r['count']) and all(number(r[t]) and 0<r[t]<2*NS for t in CLOCKS),'work')
    scored=[r for r in rows if r['position']>=0]
    def rates(items,tm):
        q=[[x for x in items if x['bit']==j] for j in [0,1]]
        need(len(q[0])==len(q[1]) and q[0],'unbalanced')
        return [F(operations*4*len(item),sum(x[tm] for x in item)*1000) for item in q]
    def unit(items,tm):
        old,new=rates(items,tm)
        out=dict(baseline=float(old),candidate=float(new),percent=float(100*(new/old-1)),n_batches_per_arm=len(items)//2)
        if ai:
            out.update(absolute=new>F(231178,100),absolute_fine=new>F(23117824,10000),relative=new>old*F(25561,25000),
                       reaches_3352=new>=3352)
        return out
    clocks={}
    for tm in CLOCKS:
        sides=[unit([r for r in scored if r['side']==z],tm) for z in (0,1)]
        contexts={h:unit([r for r in scored if r['history']==h],tm) for h in CONTEXTS}
        pos=[unit([r for r in scored if r['position']==j],tm) for j in range(8)]
        pairs=[unit([r for r in scored if r['block']==k],tm) for k in range(8)]
        omit=[unit([r for r in scored if r['block']!=k],tm)['percent'] for k in range(8)]
        clocks[tm]=dict(pooled=unit(scored,tm),sides=sides,contexts=contexts,position=pos,rotation=pairs,
                        min_drop_one_rotation_pct=min(omit),max_drop_one_rotation_pct=max(omit),
                        positive_rotations=sum(z['percent']>0 for z in pairs),median_rotation_pct=median(z['percent'] for z in pairs))
    z=dict(control=a,challenger=b,clocks=clocks,design=layout(),operations=operations,
           counted_launches=512,unscored_launches=128,qualification=False)
    if ai:
        flat=[s for v in clocks.values() for s in v['sides']]
        z.update(signal=any(r['absolute'] or r['relative'] for r in flat),
                 both_directions=all(r['absolute'] or r['relative'] for r in flat),
                 eligible_for_duration=all(r['absolute_fine'] or r['relative'] for r in flat) and
                    all(r['percent']>0 for r in flat) and
                    all(v['min_drop_one_rotation_pct']>0 and v['positive_rotations']>=6 for v in clocks.values()))
    return z
def screen(tags,base,indices,salt):
    need(len(tags)==len(set(tags)) and base in tags and len(indices)==len(set(indices))==2,'screen')
    for idx in indices:
        group=sorted([t for t in tags if t!=base],key=lambda x:sha((salt+'|'+str(idx)+'|'+x).encode()))
        arg=[base]
        for i in range(0,len(group),4):arg+=group[i:i+4]+[base]
        for direction,v in enumerate((arg,arg[::-1])):
            for j,x in enumerate(v):yield dict(side=direction,index=idx,position=j,arm=x)
def rank(rows,tags,base,indices,salt,operations):
    # The time of each candidate is compared with the adjacent reference
    # batches on each side of its group. Repeat both input orders in reverse.
    seq=list(screen(tags,base,indices,salt))
    need(len(seq)==len(rows),'screen length')
    for x,y in zip(seq,rows):
        need(all(x[k]==y[k] and type(x[k]) is type(y[k]) for k in x) and number(y['count']) and y['count']==4,'screen order')
        need(all(number(y[t]) and 0<y[t]<2*NS for t in CLOCKS),'screen clocks')
    result={};ranks={}
    for tag in tags:
        if tag==base:continue
        ids=[i for i,x in enumerate(rows) if x['arm']==tag]
        need(len(ids)==4,'input observations')
        out={};tiebreak=[]
        for tm in CLOCKS:
            vals=[]
            for i in ids:
                p=next(j for j in range(i-1,-1,-1) if rows[j]['arm']==base)
                q=next(j for j in range(i+1,len(seq)) if rows[j]['arm']==base)
                need(all(rows[i][k]==rows[j][k] for k in ('side','index') for j in [p,q]),'reference neighbors')
                baseline=F(rows[p][tm]*(q-i)+rows[q][tm]*(i-p),q-p)
                vals.append(baseline/rows[i][tm])
            ratios=[(vals[j]+vals[j+2])/2 for j in range(2)]
            tiebreak.extend([min(ratios),sum(ratios)])
            out[tm]=dict(ratio=[float(v) for v in ratios],rate=operations*16/(1000*sum(rows[i][tm] for i in ids)))
        result[tag]=out;ranks[tag]=tuple(-v for v in tiebreak)+(tag,)
    return sorted(ranks,key=ranks.get),result
if __name__=='__main__':print(layout())
