"""Select one already qualified program. This module cannot launch GPU kernels."""
from pathlib import Path
import gzip,sys,json,math
from functools import lru_cache
sys.path.insert(0,str(Path(__file__).resolve().parent))
from fresh107 import HERE,ROOT,need,sha,enc,pin,seal,OPS,W
LOCKS={83:'f795e42a5006b28cf834a3cce1e5a1254449790f797ef1fbde97c32623c8c14c',
   93:'cab53d2245529c3feae06704b76772bd6f081845ead1f8a27c0ea96a0e185c9f',
   96:'ec7440475e169fc26e99922e3ac6dd3c10fdde1961783572c754bdc65119fd11',
   97:'965857bcf06cf1939fc5785a85025df15fe206f758f6e2dafd600f47a84fadcb',
   101:'cb8fbf1e0ee78cc6a218abcfdaa533d4f1072dcae44145c6829d819aab5db28e',
   106:'eec1f5f398c7a77feb3ed2518ddc8408e5ee0a6d4892a8d066a10533bcbdb4a8'}
for n,h in LOCKS.items():seal(n,h)
sys.path[:0]=[str(ROOT/('r'+str(n))) for n in (106,101,97,96,93,83)]
import plan106,plan101,plan97,plan96,study106,study101,study97,study96
import link93,plan83
SOURCES={106:study106,101:study101,96:study96}
FAMILIES={93:plan83,106:plan106,101:plan101,96:plan96}
TIMES=plan96.TIMES
def bounds():
    counts=[len(plan96.PAIRS),len(plan101.PAIRS),6,2]
    trials=sum(counts)*len(TIMES)
    need(trials==102 and len(TIMES)==3,'planned contrasts')
    cut=sum(math.comb(144,i) for i in range(95,145))
    need(100*trials*cut<2**144<100*trials*(cut+math.comb(144,94)),'conditional bounds')
    return dict(contrasts=trials,trials=144,threshold=95,union_numerator=str(trials*cut),
        denominator=str(2**144),fair_independent_current_assignment_required=True)
@lru_cache(None)
def spec(n):
    need(n in FAMILIES,'study')
    return FAMILIES[n].schema()
@lru_cache(None)
def small_plan():
    q=link93.p.protocol()
    need(q['original']==sha(enc(plan83.schema())) and q['policy']['first_only'] is True,'confirmation plan')
    return sha(enc(q))
def small(tag):
    options={k+'-'+str(n):(k,n) for k in plan83.NEW for n in plan83.SIZES}
    need(tag in options,'unknown tag or size')
    arm,nt=options[tag]
    grid,threads=plan83.shape(arm,nt)
    a=spec(93)['arms'][arm]
    issued=grid*threads//32*a['width']*65536
    need(threads==nt and grid*nt==130560 and a['width']==8 and issued==2139095040 and issued*32768==OPS,'work')
    return dict(study=93,tag=tag,module=arm,args=[[32768]],grid=grid,threads=threads,reg=a['reg'],width=8,
        image=a['image'],ops=OPS,words=W,issued=issued,study_plan=small_plan())
def advance93(checked):
    review=checked['base']['screen'];x=checked['confirmation']
    v=link93.validate(checked['base'],x)
    need(v==checked['verdict'] and v['captures']==4,'all stages required')
    if not v['eligible']:return []
    name,n=v['nominee']
    table=review['results']['timing'][str(n)]
    terms=[table[key]['summary'][name] for key in TIMES]
    need(all(t['n']==48 and type(t['ns']) is int and t['ns']>0 for t in terms),'reference')
    times=[t['ns'] for t in terms];label=name+'-'+str(n)
    count=review['capacity_blocks'][str(n)][name]
    item=identity(93,label)
    need(count>0 and count*n<=1536 and count*item['reg']*n<=65536 and
        count*170>=item['grid'] and review['timing_usable'] is True and review['event_excess']==0,'conditions')
    return [dict(executable=item,blocks=count,fixed_48_ns=times,
        rank=[max(times),times[0],1,93,label],screen=x['screen'])]
def identity(n,tag):
    if n==93:return small(tag)
    q=spec(n)
    need(tag in q['tags'] and tag not in q['controls'],'not a candidate')
    if n==106:module=q['keys'][tag];args=q['args'][tag]
    else:module=tag;args=[[32768]]
    v=q['arms'][module]
    need(q['ops']==OPS and q['words']==W and v['nt']*v['grid']*v['width']==32*32640,'shape')
    need(all(all(type(x) is int for x in row) and row[0]>=1 for row in args),'arguments')
    if n==106:
        count=int(tag[1:])
        schedule=[[8*((j+1)*4096//count-j*4096//count),int(j!=0)] for j in range(count)]
        need(args==schedule and v['nt']==128 and v['width']==16,'partition')
    else:need(args==[[32768]],'single call')
    inst=sum(z[0] for z in args)*2*v['grid']*v['nt']//32*v['width']
    need(inst==2139095040 and inst*32768==OPS,'issue count')
    return dict(study=n,tag=tag,module=module,args=args,grid=v['grid'],threads=v['nt'],reg=v['reg'],
        width=v['width'],image=v['image'],ops=OPS,words=W,issued=inst,study_plan=sha(enc(q)))
def choices(n,review):
    need(review['continuous_verdict'] is None and review['independent_randomness_verified'] is False,'scope')
    r=review['results'];accepted=r['candidates'];out=[]
    if n==106:
        panes={q['selected']:q for q in r['panels']}
        need(list(panes)==r['selected'] and len(panes)==2,'nominations')
    for label in accepted:
        need(review['timing_usable'] is True and review['event_excess']==0,'timing')
        desc=identity(n,label)
        item=panes[label] if n==106 else r
        decision=item if n==106 else r['evidence'][label]
        need(decision['advance'] is True,'insufficient evidence')
        times=[item['plain'][t][label]['ns'] for t in TIMES]
        need(all(type(x) is int and x>0 for x in times),'timing totals')
        need(all(item['plain'][t][label]['n']==48 for t in TIMES),'counts')
        cap=review['capacity_blocks'][desc['module']]
        need(type(cap) is int and 0<cap*desc['threads']<=1536 and cap*desc['threads']*desc['reg']<=65536,'capacity')
        out.append(dict(executable=desc,blocks=cap,fixed_48_ns=times,
            rank=[max(times),times[0],len(desc['args']),n,label],screen=review['source_sha256']))
    return out
def assess(files):
    need(type(files) is dict and files and set(files)<=set(LOCKS)-{83} and (93 in files or 96 in files)==(97 in files),'evidence set')
    all_results={};ordered=[];sources={}
    for n in sorted(files):
        blob=files[n]
        if n==93:
            need(type(blob) is list and len(blob)==3 and all(type(b) is bytes for b in blob),'three R93 files')
            review=link93.audit(files[97],blob[0],blob[1:])
            ordered.extend(advance93(review))
            all_results[str(n)]=review;sources[str(n)]=[sha(b) for b in blob]
            continue
        row=(study97 if n==97 else SOURCES[n]).audit(blob)
        need(sha(blob)==row['source_sha256'],'source')
        all_results[str(n)]=row;sources[str(n)]=sha(blob)
        if n!=97:ordered.extend(choices(n,row))
    if 96 in files:
        main=json.loads(gzip.decompress(files[97]))['device_capacity']
        need(all(main[k]==v for k,v in all_results['96']['capacity_blocks'].items()),'witness occupancy')
    ordered.sort(key=lambda v:v['rank'])
    return dict(sources=sources,bounds=bounds(),ranked=ordered,selected=ordered[0] if ordered else None),all_results
def supported():
    candidates=[identity(93,k+'-'+str(n)) for k in plan83.NEW for n in plan83.SIZES]
    for n in sorted(SOURCES):
        q=spec(n)
        candidates.extend(identity(n,k) for k in q['tags'] if k not in q['controls'])
    need(len(candidates)==38 and len(set(x['image'] for x in candidates))==20,'candidate set')
    return candidates
def cli(ap):
    ap.add_argument('--r93',nargs=3,type=Path,metavar=('SCREEN','MATCHED','DRAWN'))
    for n in sorted(LOCKS.keys()-{83,93}):ap.add_argument('--r'+str(n),type=Path)
def sources(a):
    d={n:f.read_bytes() for n in LOCKS.keys()-{83,93} if (f:=getattr(a,'r'+str(n))) is not None}
    if a.r93:d[93]=[f.read_bytes() for f in a.r93]
    return d
if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser()
    cli(ap);a=ap.parse_args()
    inputs=sources(a)
    if inputs:
        decision,_=assess(inputs)
        print(enc(decision).decode())
    else:print('Programs',len(supported()),'catalog',sha(enc(supported())),bounds())
