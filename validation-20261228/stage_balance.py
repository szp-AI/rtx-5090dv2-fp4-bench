"""Compare matched input/side strata with and without preceding monitor polls.
Clock and flag associations are descriptive. They change no promotion decision.
Public cells combine many physical batches, with no host time or process identity.
"""
from pathlib import Path
from collections import defaultdict,Counter
from fractions import Fraction
import sys,argparse,json,bisect
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import read,encode,save,need,number,NS,OPS,least_ps
import fp4_trial as fp,matched
FIELDS='batches wall_ns event_ns inclusive_ns preceding_gap_ns preceding_probe_ns power_flags peak_C clock_sum'.split()
SCOPE='launch-groups/monitor-alignment/1'
def collect(d,seq):
    rows=d['rows'];cp=d['checkpoints'];samples=d['samples']
    need(len(rows)==len(seq)+4 and len(cp)==15+2*len(rows),'paired test')
    cells=defaultdict(lambda:[0]*len(FIELDS));skipped=0
    ends=[x["sample_ns"] for x in samples]
    need(all(a<b for a,b in zip(ends,ends[1:])),"sample order")
    previous=0
    for j,x in enumerate(rows):
        # Enforce the same event rule for all layout, warmup and timed batches.
        a,b,c,e=[x[v] for v in ('include_start','begin_ns','end_ns','checked_ns')]
        need(all(number(t) for t in (a,b,c,e,x['event_ns'],x['wall_ns'])) and
            previous<=a<=b<c<=e and 0<x['wall_ns']==c-b<1_400_000_000 and
            0<x['event_ns']<1_200_000_000 and least_ps(x['event_ns'])<=(c-b+1_000_000)*1000,'timing')
        previous=e
        if j<4:continue
        q=seq[j-4]
        need((x['phase'],x['index'],x['tag'],x['side'],x['count'])==('paired',q['index'],q['arm'],q['side'],4),'input order')
        if q['position']<0:skipped+=1;continue
        def poll(k):
            t,i=cp[k]
            if i==-1:return 0
            y=samples[i];need(t==y['start_ns'] and t<y['sample_ns'],'probe')
            return y['sample_ns']-t
        back,before,after=map(poll,range(12+2*j,15+2*j))
        gap=b-rows[j-1]['end_ns']
        need(0<=back+before<=gap and after<=e-c,'monitor envelope')
        pos=max(t for t in (cp[12+2*j][1],cp[13+2*j][1],-1))
        if pos<0:
            pos=bisect.bisect_right(ends,b)-1
        need(pos>=0 and samples[pos]['sample_ns']<=b and pos+1<len(samples)
            and samples[pos+1]['start_ns']>=c,'no poll inside timed interval')
        probe=samples[pos]
        key=(q['index'],q['side'],q['bit'],int(back>0),int(before>0),int(after>0))
        y=cells[key]
        for k,value in enumerate([1,c-b,x['event_ns'],e-a,gap,back+before,int(bool(probe['flags']&4)),probe['C'],probe['clock']]):
            if k==7:y[k]=max(value,y[k])
            else:y[k]+=value
    return dict(unscored=skipped,cells=[list(k)+v for k,v in sorted(cells.items())])
def result(doc,kind):
    pairs=defaultdict(dict);rows=doc['cells']
    need(kind in ('short','mirrored') and rows and rows==sorted(rows),'order')
    target=64 if kind=='short' else 1024
    need(doc['unscored']==(32 if kind=='short' else 1640),'warm history')
    seen=Counter()
    for row in rows:
        need(len(row)==6+len(FIELDS) and all(number(v) for v in row),'types')
        i,s,t,back,before,after=row[:6]
        z=row[6:];n,wall,event,total,gap,obs,flags,temp,mhz=z
        need(1<=i<=8 and max(s,t,back,before,after)<=1 and n>0 and 0<wall<=total and 0<=obs<=gap
            and flags<=n and temp<63 and 0<mhz<10000*n and 0<event and
            event*999<=wall*1000+1_002_000_000*n,'cell')
        need(bool(obs)==bool(back or before),'sample timing')
        key=(i,s,back,before,after)
        need(t not in pairs[key],'duplicate')
        pairs[key][t]=z;seen[(i,s,t)]+=n
    need(len(seen)==32 and set(seen.values())=={target//16},'input-side exposure')
    def scope(group):
        cells=[v for k,v in pairs.items() if group is None or k[2]==group]
        common=[v for v in cells if len(v)==2]
        count=sum(min(t[0][0],t[1][0]) for t in common)
        def arm(t):
            u=[x[t] for x in cells if t in x]
            if not u:return dict(batches=0)
            n,a,b,c,j,p,l,_,mhz=map(sum,zip(*u))
            return dict(batches=n,wall_tops=4*n*OPS/(1000*a),event_tops=4*n*OPS/(1000*b),
                checked_tops=4*n*OPS/(1000*c),gap_ms=j/(n*1e6),probe_ms=p/(n*1e6),
                last_observation_limit_pct=100*l/n,last_observation_mhz=mhz/n,peak_last_C=max(v[7] for v in u))
        def change(k):
            m=[sum(Fraction(x[t][k]*min(x[0][0],x[1][0]),x[t][0]) for x in common) for t in (0,1)]
            return float(100*(m[0]/m[1]-1)) if count else None
        return dict(base=arm(0),candidate=arm(1),matched_batches_per_arm=count,
            comparable_cells=len(common),joint_gain_pct=[change(k) for k in (1,2,3)])
    return dict(all=scope(None),prior_sample=scope(1),prior_unread=scope(0))
def build(folder,paired=None):
    q=fp.audit(folder)
    groups={}
    for key in fp.STAGES[1:]:
        tag=q[key]['paired']['challenger']
        seq=list(matched.schedule('q0',tag,list(range(1,9))))
        d=read(folder/(key+'.json.gz'))
        groups[key]=dict(tag=tag,kind='short',**collect(d,seq))
    if paired:
        import twelve_trial as b,mirror
        r=b.review(paired,folder)
        for key in b.PHASE[1:]:
            doc=read(paired/(key+'.json.gz'))
            tag=doc['pick']
            groups['long_'+key]=dict(tag=tag,kind='mirrored',**collect(doc,mirror.plan(tag)))
    return dict(schema=SCOPE,fields=FIELDS,groups=groups)
def check(q):
    g=q['groups']
    short=set(fp.STAGES[1:]);plus={'long_placebo','long_twelve','long_original'}
    need(q['schema']==SCOPE and q['fields']==FIELDS and set(g) in (short,short|plus),'plan')
    out={}
    for k,doc in g.items():
        need(doc['kind']==('short' if k in short else 'mirrored') and type(doc['tag']) is str,'origin')
        out[k]=dict(tag=doc['tag'],**result(doc,doc['kind']))
    return out
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--source',type=Path);a.add_argument('--mirrored',type=Path)
    opt=a.parse_args()
    path=root/('stage_all.json' if opt.mirrored else 'stage_basic.json')
    if opt.source:
        doc=build(opt.source,opt.mirrored)
        check(doc)
        if not path.exists():save(path,doc,False)
        need(encode(read(path))==encode(doc),'timing cells')
    for k,a in check(read(path)).items():
        print(k,a['tag'],[(j,a[j]['matched_batches_per_arm'],a[j]['joint_gain_pct']) for j in ('all','prior_sample','prior_unread')])

