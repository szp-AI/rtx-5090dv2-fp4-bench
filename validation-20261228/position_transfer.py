"""R65 matched transfer of the slower half, using only existing public data.
Sort the four positions once within an implementation, input and metric mode.
Carry that exact partition to plain runs and to other metric modes. Descriptive
only. Comparisons share controls and need not be statistically independent.
"""
from fractions import Fraction as F
from statistics import median
from collections import defaultdict
from pathlib import Path
import argparse,sys,json,gzip
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import cycle_budget as cy
from stream_protocol import need,number,save,read,sha,encode
MODES=sorted(cy.METRICS)
METER=['duration','elapsed_cycles','cycles_per_ns','activity','tensor_per_active','eligible_per_tensor','same_plain','other_modes']
def matches(p):
    obs,plain=cy.unfold(p)
    out=defaultdict(dict)
    for t,m,k,E,A,T,d,w,id in obs:
        g,s=divmod(id,16)
        v=p['groups'][g]['raw'][s]['counters']
        need(v[2]==cy.T and all(y>=0 and int(y*2)==y*2 and y<2**51 for y in v[3:]),'counter representation')
        out[t,k,s][m]=dict(E=E,A=A,T=T,event=d,wall=w,R=F(v[3]),X=F(v[4]))
    for r in plain:
        q=out[r['tag'],r['index'],r['slot']]
        need('plain' not in q,'plain reuse')
        q['plain']=dict(event=r['event_ns'],wall=r['wall_ns'])
    need(len(out)==96 and all(set(g)==set(MODES+['plain']) for g in out.values()),'all six timing sets')
    return out
def dist(v):
    return dict(n=len(v),up=sum(y>1 for y in v),down=sum(y<1 for y in v),
                median_pct=float(100*(median(v)-1)))
def view(table,timer,select):
    metrics=defaultdict(list)
    totals=[0,0]
    for tag in cy.ARMS:
        for i in range(3,9):
            slots=sorted(j for t,k,j in table if t==tag and k==i)
            need(len(slots)==4,'four positions')
            for m in select:
                pair=[table[tag,i,j] for j in sorted(slots,key=lambda s:table[tag,i,s][m][timer])]
                need(pair[1][m][timer]!=pair[2][m][timer],'partition tie')
                def sums(label,field):
                    return [sum(v[label][field] for v in a) for a in [pair[:2],pair[2:]]]
                def ratio(field,label=m):
                    x,y=sums(label,field)
                    need(x>0 and y>0,'positive half')
                    return F(y,x)
                e,a,t,d=map(ratio,('E','A','T',timer))
                need(t==1 and d>1 and (e/d)*(a/e)*(t/a)==1/d,'identity')
                row=[d,e,e/d,a/e,t/a,ratio('R'),ratio(timer,'plain')]
                for label,r in zip(METER[:-1],row,strict=True):metrics[label].append(r)
                for x in MODES:
                    if x!=m:metrics['other_modes'].append(ratio(timer,x))
                if len(select)==1:
                    metrics['specific_per_tensor'].append(ratio('X'))
                    for j,x in enumerate(sums(m,'X')):totals[j]+=x
    q={k:dist(v) for k,v in metrics.items()}
    if len(select)==1:q['pooled_specific_pct']=float(100*(F(totals[1],totals[0])-1))
    return q
def derive(p):
    table=matches(p)
    return dict(format='R65/paired-position-replay/1',source=cy.HASH,causality=None,
        clocks={k:dict(combined=view(table,k,MODES),modes={m:view(table,k,[m]) for m in MODES})
        for k in ('event','wall')})
def verify(d):
    import math
    need(d['format']=='R65/paired-position-replay/1' and d['source']==cy.HASH and d['causality'] is None and
         set(d['clocks'])=={'event','wall'},'record')
    for q in d['clocks'].values():
        a=q['combined'];z=q['modes']
        need(set(a)==set(METER) and sorted(z)==MODES,'fields')
        for k,g in [('',a),*z.items()]:
            if k:need(math.isfinite(g['pooled_specific_pct']) and set(g)==set(METER+['specific_per_tensor','pooled_specific_pct']),'auxiliary')
            for name,r in g.items():
                if name=='pooled_specific_pct':continue
                need(r['n']==(24 if k else 120)*(4 if name=='other_modes' else 1) and number(r['up']) and
                     number(r['down']) and r['up']+r['down']<=r['n'] and math.isfinite(r['median_pct']) and
                    (r['median_pct']<0 if r['down']>r['n']//2 else True) and
                    (r['median_pct']>0 if r['up']>r['n']//2 else True),'distribution')
            need(g['duration']['up']==g['duration']['n'],'split order')
        for n in METER:
            need(all(a[n][k]==sum(v[n][k] for v in z.values()) for k in ['up','down']),'coverage')
    return {k:v['combined'] for k,v in d['clocks'].items()}
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--source',type=Path)
    opt=a.parse_args();dest=root/'position_transfer.json'
    if opt.source:
        raw=opt.source.read_bytes()
        need(sha(raw)==cy.HASH,'R65 file')
        d=derive(json.loads(gzip.decompress(raw)));verify(d)
        if not dest.exists():save(dest,d,False)
        need(encode(read(dest))==encode(d),'changed table')
    print(json.dumps(verify(read(dest))))

