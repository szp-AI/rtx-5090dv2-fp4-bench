"""R38 wave captures: compare instructions with equal logical work.
Do not transfer active-cycle counts between separately recorded runs.
"""
from pathlib import Path
from fractions import Fraction as F
import gzip,json,hashlib,sys,math
here=Path(__file__).resolve().parent
base=here.parent if here.name=='r62' else here/'release'
file=base/'r38/g1/wave01/waves.json.gz'
raw_sha='d815c0bb6d2d1b80a157363a758f90e1ac6c5cc8e3bccc19bf61dfe40936324c'
OPS=510*128*64*2*128*65536
SMS=170
GOAL=3352
def need(x,m):
    if not x:raise ValueError(m)
def checked():
    raw=file.read_bytes()
    need(hashlib.sha256(raw).hexdigest()==raw_sha,'expected wave data')
    return json.loads(gzip.decompress(raw))
def metrics(x):
    # Keep all three components as fractions up to the final display.
    n=x['instructions'];c=x['active'];t=x['ns']
    v=dict(instructions_per_active_cycle=F(n,c),active_cycles_per_SM_ns=F(c,SMS*t),
           logical_ops_per_instruction=F(OPS,n),logical_ops_per_active_cycle=F(OPS,c),
           instructions_per_SM_ns=F(n,SMS*t),tops=F(OPS,t*1000),
           separate_eligible_per_active_cycle=F(x['ready'],x['other_cycles']))
    need(math.prod(list(v.values())[:3])*F(SMS,1000)==v['tops'],'identity')
    return v
def report(d):
    need(d['complete'] and d['scored'] is False,'screen status')
    cap=d['ranges']
    rows=d['rows'];tags=list(d['images'])
    need(len(tags)==len(set(tags))==17 and tags[0]=='q0' and len(rows)==153,'scope')
    need(cap['tensor']['metrics']==['sm__cycles_elapsed.sum','sm__cycles_active.sum',
        'sm__pipe_tensor_cycles_active.sum','sm__inst_executed_pipe_tensor.sum'],'tensor order')
    need(cap['occupancy']['metrics'][1]=='sm__cycles_active.sum' and
         cap['occupancy']['metrics'][5]=='smsp__warps_eligible.sum','ready order')
    timing={k:[x for x in rows if x['phase']==k] for k in ['tensor','occupancy','screen']}
    need(len(timing['screen'])==68 and all(len(timing[k])==len(cap[k]['raw'])==34 and
             cap[k]['passes']==1 and not cap[k]['dropped'] for k in ('occupancy','tensor')),'captures')
    need(all(x['errors']==0 and x['canaries'] and x['words']==x['count']*d['images'][x['tag']]['layout']['words'] and
        x['pre']['limit']==x['post']['limit']==400 and x['wall_ns']>0 for x in rows),'data')
    tdata={name:[] for name in tags}
    for j,tag in enumerate(tags+tags[::-1]):
        side=int(j>=17)
        g=d['images'][tag]['layout'];k64=g['qmma'];k128=g['omma']
        need(k128*32768+k64*16384==OPS==g['ops'] and k64>=0 and k128>=0,'logical work')
        need(g['words'] in (4177920,16711680) and g['rounds']*g['words']*512==OPS,'shape')
        expect_key=str(1+side)+str(int(g['words']==16711680))
        captures=[]
        for phase in ['tensor','occupancy']:
            item=timing[phase][j];rec=cap[phase]['raw'][j]
            expect='x%02d_%s_%d_%d'%(j,tag,g['grid'],g['nt']//32)
            need((item['tag'],item['side'],item['key'],item['count'])==(tag,side,expect_key,1) and
                 rec['name']==cap[phase]['planned'][j]==expect and
                 cap[phase]['ms'][j]==item['wall_ns']/10**6,'counter binding')
            captures.append(rec['counters'])
        _,active,_,raw_n=captures[0];other=captures[1][1];ready=captures[1][5]
        need(raw_n==k128+k64 and all(0<v<2**53 and v==int(v) for v in [active,other,ready]),'dynamic counts')
        record=timing['tensor'][j]
        tdata[tag].append(dict(instructions=int(raw_n),active=int(active),ns=record['wall_ns'],
                    other_cycles=int(other),ready=int(ready)))
    def relative(m,b):
        return {k:float(100*(m[k]/b[k]-1)) for k in m}
    entries={}
    for tag,pair in tdata.items():
        g=d['images'][tag]['layout'];ratio=F(g['qmma']*16384,OPS);cost=1+ratio
        need(ratio<=1 and all(p['instructions']==cost*OPS/32768 for p in pair),'expansion')
        ref='q0' if g['words']==4177920 else 'O16'
        factor=[relative(metrics(x),metrics(b)) for x,b in zip(pair,tdata[ref])]
        sub=[x for x in timing['screen'] if x['tag']==tag]
        contrast=[]
        need(len(sub)==4 and len({(x['key'],x['side']) for x in sub})==4 and
              all(x['count']==4 for x in sub),'matched no-counter timing')
        for x in sorted(sub,key=lambda z:(z['key'],z['side'])):
            y,=[u for u in timing['screen'] if u['tag']==ref and u['key']==x['key'] and u['side']==x['side']]
            r=F(y['wall_ns'],x['wall_ns'])
            contrast.append([float(100*(cost*r-1)),float(100*(r-1))])
        entries[tag]=dict(reference=ref,panels=g['words']//8192,k64_percent=float(100*ratio),expansion=float(cost),comparisons=factor,
            screen=contrast,screen_tops=16*OPS/(1000*sum(x['wall_ns'] for x in sub)),
            raw_per_SM_ns_needed=float(cost*F(GOAL*1000,SMS*32768)))
    source=[(tag,j,metrics(x)) for tag in tags for j,x in enumerate(tdata[tag])]
    def leaders(label):
        tag,side,r=max(source,key=lambda a:a[2][label])
        return dict(tag=tag,side=side,quantity=label,value=float(r[label])),r[label]
    a,u=leaders('logical_ops_per_active_cycle');b,v=leaders('active_cycles_per_SM_ns')
    estimate=u*v*SMS/1000
    need(all(r['tops']<=estimate for _,_,r in source),'component example')
    by_shape=[]
    for key,panels in (('q0',510),('O16',2040)):
        group=[x for x in source if entries[x[0]]['reference']==key]
        winners=[max(group,key=lambda x:x[2][label]) for label in ('logical_ops_per_active_cycle','active_cycles_per_SM_ns')]
        comb=winners[0][2]['logical_ops_per_active_cycle']*winners[1][2]['active_cycles_per_SM_ns']*SMS/1000
        by_shape.append(dict(panels=panels,entries=len(group),best=[[x[0],x[1]] for x in winners],tops=float(comb)))
    return dict(arms=entries,by_shape=by_shape,leaders=[a,b],combination=float(estimate),
        each_gain_percent=100*(math.sqrt(GOAL/estimate)-1),
        raw_sha=raw_sha,device_pass=None)
if __name__=='__main__':
    print(json.dumps(report(checked()),sort_keys=True,allow_nan=False,separators=(',',':')))
