"""CPU sensitivity analysis of two finite research screens. No GPU calls.
Rotate historical q0 costs independently by batch width. The constants below
pin the source records. Replay scenarios cannot be submitted as observations.
"""
from pathlib import Path
import sys,json,gzip
HERE=Path(__file__).resolve().parent
PUB=HERE if (HERE/'bound_screen.py').is_file() else HERE.parent/'public'
sys.path.insert(0,str(PUB))
import bound_screen as bs,section_limits as sl
from stream_protocol import sha,encode,need,NS,WORDS,OPS
HASH={
 67:'35ebd7a4f6e5d70b3b4f6f292cfc4dac636a6ba715f2c2e070b3563564e21472',
 69:'c5070579003dc598500797bfd663a834684c9e6c88465cea21f189850cdddd13',
 72:'e36838ac4985b4d6256f86c709b4f7b62946cf55cc08944c8175ad8bceaaa805',
 78:'0019ef1502dc99a1f16958bd91635b84a9773325a95421985c6ac487bf700a31'}
Q0='65bf366cb274aedc80b4b7b8f6f62bcff6f2bbea27cff1831dff7c6a8e651f30'
PROFILE='a3515fed23d1b6fca87d856360d76028964ab8004d10a7b62ae662e9f282426e'
EXPECT={67:(200,'measure',48),69:(456,'measure',36),72:(630,'score',42),78:(2316,'plain',480)}
def source(path,n):
    f=path/f'r{n}'
    buf=(f/f'capture{n}.json.gz').read_bytes()
    need(sha(buf)==HASH[n],'reference bytes')
    v=json.loads(gzip.decompress(buf))
    if n==78:need(v['plan']==PROFILE,'R78 plan')
    else:
        q=json.loads((f/f'images{n}.json').read_bytes())['images']['q0']
        need(q['image']==Q0 and q['nt']==128,'reference image')
    need(v['complete'] and v['after_release'] and v['final_check'] and v['device_capacity']['q0']==3,'record')
    need(v['samples'] and all(s['limit']==s['enforced']==400 and 0<s['C']<63 and not s['flags']&232
         for s in v['samples']),'monitor')
    rows,phase,size=EXPECT[n]
    need(len(v['rows'])==rows,'shape')
    last=0
    samples=[];short=[]
    for r in v['rows']:
        t,b,e,h=(r[k] for k in ('include_start','begin_ns','end_ns','checked_ns'))
        need(last<=t<b<e<h<=v['end_ns'] and e-b==r['wall_ns'] and r['errors']==0 and
            r.get('boundaries',r.get('guard')) is True,'time and outputs')
        last=h
        if r['tag']!='q0':continue
        need(r['words']==WORDS*(4 if n<72 else 1),'q0 size')
        if r['phase']=='layout':short.append(h-t)
        if r['phase']==phase:
            need(r['index']>0,'short run in full work')
            samples.append((h-t,e-b))
    need(len(short)==1 and len(samples)==size,'q0 samples')
    total,wall=map(sum,zip(*samples))
    return [a for a,_ in samples],short[0],dict(sha256=HASH[n],n=size,batch_ns=total,compute_ns=wall,short_ns=short[0])
def sections(mode):
    app,p=bs.fixed(mode)
    need(p['arms']['q0']['image']==Q0 and p['max_seconds']==175 and
         sl.FP_LIMIT==100*NS and sl.FP_BLOCK==512,'plan constants')
    seq=list(app.design.records(p['deck']))
    short,one,four,change=0,0,0,0
    layout=[]
    for phase,i,_,tag,width in seq:
        if i==0:
            need(phase=='layout' and width==1,'layout')
            short+=1
        else:
            need(phase!='layout' and width in (1,4),'width')
            if width==4:four+=1
            else:one+=1
            if tag not in ('q0','q0_repeat'):change+=width
        layout.append((short,one,four,change))
    need(layout[-1][1]+layout[-1][2]*4+layout[-1][0]==p['exposure']['launches'],'all work')
    # Half-open intervals in batches ending immediately before the last launch
    # check, at close, or at the end of each independent 512-batch section.
    spans=[(0,len(seq)-1,161),(0,len(seq),163)]
    spans.extend((i,min(len(seq),i+512),100) for i in range(0,len(seq),512))
    bounds=[]
    for start,end,cap in spans:
        a=layout[start-1] if start else (0,0,0,0)
        b=layout[end-1]
        bounds.append(dict(first=start,stop=end,cap_s=cap,short=b[0]-a[0],single=[a[1],b[1]],
                 quad=[a[2],b[2]],changed=b[3]-a[3]))
    return bounds
def rolling(seq,span):
    lo,hi=span;size=len(seq)
    count,rem=divmod(hi-lo,size);base=sum(seq)*count
    start=lo%size
    part=seq[start:]+seq[:start]
    ring=part*2
    v=base+sum(part[:rem]);out=[]
    for i in range(size):
        out.append(v);v+=ring[i+rem]-ring[i]
    need(sum(out)==sum(seq)*(hi-lo),'rotation sum')
    return out
def assess(bounds,a,b):
    quads=a[0];singles,layout=b[:2]
    costs=[];low=[];high=[]
    for r in bounds:
        x=rolling(quads,r['quad']);y=rolling(singles,r['single'])
        constant=r['cap_s']*NS-layout*r['short']
        low.append(constant-max(x)-max(y))
        high.append(constant-min(x)-min(y))
        costs.append((constant,x,y,r['changed']))
    n=len(quads)*len(singles)
    floors=[1<<62]*2;ceilings=[-(1<<62)]*2
    count=[0]*5;control=0;anchor=[]
    for i in range(len(quads)):
        for j in range(len(singles)):
            t=[(s-x[i]-y[j],d) for s,x,y,d in costs]
            need(min(d for s,d in t)>0,'sensitivity')
            if all(s>0 for s,d in t):control+=1
            for k,reserve in enumerate((0,3*NS)):
                # Maximum integral increase per non-control full launch, strict.
                delta,index=min(((s-reserve-1)//d,z) for z,(s,d) in enumerate(t))
                floors[k]=min(delta,floors[k]);ceilings[k]=max(ceilings[k],delta)
                if k==1:
                    if not anchor:anchor=[index,index]
                    anchor=[min(index,anchor[0]),max(index,anchor[1])]
                    need(all(reserve+d*delta<s for s,d in t) and
                         any(reserve+d*(delta+1)>=s for s,d in t),'strict endpoint')
                    for u in range(5):count[u]+=int(delta>=u*10**6)
    return dict(cases=n,baseline_inside=control,slack_ns=list(map(list,zip(low,high))),
        delay_ns=list(map(list,zip(floors,ceilings))),limiter_indices=anchor,with_3s=count)
def main(root):
    src={i:source(root,i)for i in HASH}
    q={'schema':'historical-cost-1','device_result':None,'references':{str(i):x[2]for i,x in src.items()},'tests':{}}
    for plan in ('six','mosaic'):
        bounds=sections(plan)
        data={f'{a}-{b}':assess(bounds,src[a],src[b])for a in (67,69)for b in (72,78)}
        q['tests'][plan]=dict(bounds=bounds,pairs=data)
        print(plan,'rotations',sum(v['cases']for v in data.values()),
              '3s allowance, passing 0..4 ms extra',list(map(sum,zip(*(v['with_3s']for v in data.values())))))
    return q
if __name__=='__main__':
    need(len(sys.argv)in(2,3)and sys.argv[2:]in([],['--write']),'release')
    result=encode(main(Path(sys.argv[1]).resolve(strict=True)))+b'\n'
    filename=HERE/'fp_margin.json'
    if sys.argv[2:]:
        with filename.open('xb') as f:f.write(result)
    need(filename.read_bytes()==result,'frozen output')
