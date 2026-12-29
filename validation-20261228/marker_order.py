"""Sensitivity of the R75 placement and best-repeat comparisons to clock ordering.
No durations are interpreted as waits. The raw file is read offline.
"""
from collections import Counter
from pathlib import Path
import base64,struct,sys,zlib,json
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
import schedule_effect as source
from stream_protocol import need,sha,encode,read,save,number
W=8160
LIMITS=[0,32,64,128,1024,10240,102400,512000]
LABELS=('t2','b2','t4','b4')
MODES=('all','exclude_barrier_probes','no_markers')
def records(d,w):
    count=W//w
    need(d['size']==count+W*32 and d['unresolved']==d['split']==0,'stable locations')
    data=zlib.decompress(base64.b64decode(d['data'],validate=True))
    need(len(data)==d['size'] and sha(data)==d['sha'],'marker digest')
    roles=data[:count]
    need(set(roles)==set(range(170)),'placement')
    raw=bytearray(W*32)
    for j in range(32):raw[j::32]=data[count+j*W:count+(j+1)*W]
    values=list(struct.iter_unpack('<8I',raw))
    need(min(row[0] for row in values)==0 and max(row[3] for row in values)==d['span_ns'],'span')
    return roles,values

def blank():
    return dict(blocks=0,flagged=0,same_sign=0,entry=[0]*len(LIMITS),exit=[0]*len(LIMITS),
                max_exit_ns=0,cycles_at_max=0,batches=0,affected_batches=0)
def add(info,values,w):
    # For every tie at the two selected timer extrema use the least
    # favorable cycle comparison. Cycles are local to a single block.
    before=info['flagged'];info['batches']+=1
    for j in range(0,len(values),w):
        grp=values[j:j+w]
        need(all(g[0]<=g[1]<g[2]<=g[3] and g[4]<=g[5]<g[6]<=g[7] and
                 all(v%32==0 for v in g[:4]) for g in grp),'warp trace')
        need(min(g[4] for g in grp)==0 and len(grp)==w,'block cycles')
        info['blocks']+=1
        issue=False;both=True
        for offset,key in [(0,'entry'),(2,'exit')]:
            left=max(g[offset] for g in grp)
            right=min(g[offset+1] for g in grp)
            diff=left-right
            if diff<=0:continue
            for k,cut in enumerate(LIMITS):
                if diff<=cut:break
                info[key][k]+=1
            if diff<=32:continue
            issue=True
            local=min(g[offset+4] for g in grp if g[offset]==left)-max(g[offset+5] for g in grp if g[offset+1]==right)
            if local<=0:both=False
            if key=='exit' and (diff,local)>(info['max_exit_ns'],info['cycles_at_max']):
                info.update(max_exit_ns=diff,cycles_at_max=local)
        info['flagged']+=issue
        info['same_sign']+=issue and both
    info['affected_batches']+=info['flagged']>before

def derive(folder):
    doc,report=source.extract(folder)
    rows=doc['rows']
    need(len(rows)==600 and doc['complete'] and report['source']==source.SOURCE,'completed source')
    scans={key:{t:blank() for t in LABELS} for key in ('layout','warm','scored')}
    counts=Counter()
    for i,q in enumerate(rows):
        tag=q['tag'];w=q['warps']
        need(q['phase']==('measure' if i>=24 else 'layout' if i<12 else 'warm') and tag in source.LABELS,'phase')
        if tag in LABELS:
            need(w==int(tag[1]) and q['mode']==(3 if tag[0]=='b' else 2),'probe mode')
            roles,values=records(q['markers'],w)
            add(scans['scored' if i>=24 else q['phase']][tag],values,w)
            uneven=max(Counter(roles).values())>48//w
        elif tag=='d2':
            p=q['markers']
            need(p['changed']==0 and p['entry']==p['exit'] and
                 sum(x*y for x,y in p['entry'])==4080 and sum(y for x,y in p['entry'])==170,'d2')
            uneven=max(x for x,y in p['entry'])>24
        else:
            need(q['markers'] is None,'unexpected marker')
            continue
        if i>=24:counts[tag,uneven,q['wall_ns']>127000000]+=1
    cross={k:[counts[k,x,y] for x in (False,True) for y in (False,True)] for k in source.TIMERS}
    estimates={}
    for name in MODES:
        skip={'all':set(),'exclude_barrier_probes':{'b2','b4'},'no_markers':set(source.TIMERS)}[name]
        sample=[x for x in rows[24:] if x['tag'] not in skip]
        need(Counter(v['tag'] for v in sample)=={t:48 for t in source.LABELS if t not in skip},'volume')
        best={}
        for key in ('wall_ns','event_ns'):
            best[key]=sum(min(v[key] for v in sample if v['index']==i) for i in range(2,8))
        estimates[name]=dict(n=len(sample),**best)
    return dict(schema='marker-order-and-selection-1',capture=source.SOURCE,thresholds=LIMITS,
                 hist=scans,placement=cross,estimates=estimates,wait_ns=None,duration=None)
def verify(d):
    need(d['schema']=='marker-order-and-selection-1' and d['capture']==source.SOURCE and
         d['thresholds']==LIMITS and d['wait_ns'] is None and d['duration'] is None,'scope')
    need(set(d['hist'])=={'scored','layout','warm'},'panels')
    for section,n in [('scored',48),('layout',1),('warm',1)]:
        by=d['hist'][section]
        need(set(by)==set(LABELS),'arms')
        for k,v in by.items():
            m=v['blocks']
            need(m==n*W//int(k[-1]) and n==v['batches'] and 0<=v['affected_batches']<=n and
                 number(v['max_exit_ns']) and v['max_exit_ns']%32==0,'totals')
            for part in ('entry','exit'):
                a=v[part]
                need(len(a)==len(LIMITS) and all(map(number,a)) and sorted(a,reverse=True)==a and a[0]<=m,'thresholds')
            first,second=[v[x][1] for x in ('entry','exit')]
            need(max(first,second)<=v['flagged']<=min(m,first+second) and 0<=v['same_sign']<=v['flagged']
                 and v['affected_batches']<=v['flagged']<=v['affected_batches']*(W//int(k[-1])),'overlap')
            need(all(bool(u)==(v['max_exit_ns']>t) for t,u in zip(LIMITS,v['exit'])),'maximum')
    ref=read(here/'schedule_effect.json')
    need(set(d['placement'])==set(source.TIMERS),'placement arms')
    for k,bins in d['placement'].items():
        need(len(bins)==4 and all(map(number,bins)) and sum(bins)==48 and
             bins[1]+bins[3]==sum(x[2] for x in ref['groups'][k]),'classification')
    need(set(d['estimates'])==set(MODES),'modes')
    out={}
    for k,excluded in zip(MODES,[[],['b2','b4'],source.TIMERS]):
        groups=[u for t,u in ref['groups'].items() if t not in excluded]
        value=d['estimates'][k]
        need(value['n']==len(groups)*48,'repeat count')
        out[k]={}
        for j,col in [(4,'wall_ns'),(5,'event_ns')]:
            need(value[col]==sum(min(v[i][j] for v in groups) for i in range(6)),'best per input')
            out[k][col]=source.tops(value[col],6)
    return out
if __name__=='__main__':
    f=here/'marker_order.json'
    if len(sys.argv)==2:
        res=derive(sys.argv[1]);verify(res)
        if not f.exists():save(f,res,False)
        need(encode(res)==encode(read(f)),'public totals')
    print(json.dumps(verify(read(f))))
