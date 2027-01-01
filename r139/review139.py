"""Admission requires each earlier calculation, extra transfer audit, event conversion and private device tie."""
from pathlib import Path
import json,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from base139 import HERE,ROOT,need,sha,enc,pins,LOCKS,FILL_SHA,TAGS,prior,a,b,large,link83,link93,run124,ms137
from base139 import numeric,draw,screen,known,D
from receive139 import transfer_counts
import inputs139
CODE=('base139.py','inputs139.py','inputs139.json','inputs139.txt','receive139.py','control139.py','review139.py','session139.py')
def sources():
    pins()
    return dict(parents=LOCKS,fill=FILL_SHA,files={f:sha((HERE/f).read_bytes()) for f in CODE})
def paths(folder,k):
    need(k in TAGS,'stage')
    return [folder/(str(k)+tail) for tail in ('.json.gz','.meta.json.gz','.private')]
def times(d):
    rows=d['rows']
    n=ms137.verify(r['event_ns'] for r in rows)
    over=sum(prior.verified.ev.violation(r['wall_ns'],r['event_ns']) for r in rows)
    return n,over
def next_stage(order,results):
    need(tuple(order)==TAGS[:len(order)] and list(results)==order,'stage order')
    if not order:return 97
    k=order[-1]
    if k==97:return 96
    if k==96:return None if results[k]['results']['candidates'] else 83
    if k==83:return 'matched' if D.rank(results[k]) else None
    if k=='matched':return 'drawn' if results[k]['passes'] else None
    return None
def header(k,sources,raw,earlier,identity,counts):
    return dict(stage=k,kind='measured tile comparison',schema=139,programs=sources,
                source=sha(raw),previous=[[j,sha(pair[0]),sha(pair[1])] for j,pair in earlier.items()],
                board=identity,transfers=counts)
def tie(k,d,meta):
    n,over=times(d)
    need(n==inputs139.load()['work'][TAGS.index(k)] and enc(meta['transfers'])==enc(transfer_counts(k,n)),'transfer count')
    need(over==0,'event excess')
    need(all(x['W']>0 for x in d['samples']) and all(x['W']>0 for r in d['rechecks'] for x in r[3:]),'power')
    return b.paired.audit(meta['board'],d)
def analyze(k,pair,prior_pairs,results,programs):
    need(next_stage(list(prior_pairs),results)==k,'applicability')
    raw,payload=pair
    d=large.r.unpack(raw);meta=large.r.unpack(payload)
    template=header(k,programs,raw,prior_pairs,meta['board'],meta['transfers'])
    need(enc(meta)==enc(template) and d['complete'] is True and 'fixture' not in d,'source and predecessor')
    stats=tie(k,d,meta)
    if k==97:
        result,_=link83.witness(raw)
    elif k==96:
        result=draw.study96.audit(raw)
        caps=large.r.unpack(prior_pairs[97][0])['device_capacity']
        need(all(caps[tag]==n for tag,n in result['capacity_blocks'].items()),'matched proof capacity')
    elif k==83:
        result=link83.together(prior_pairs[97][0],raw)['screen']
    else:
        other=[prior_pairs['matched'][0]] if k=='drawn' else []
        chain=link93.audit(prior_pairs[97][0],prior_pairs[83][0],other+[raw])
        result=chain['confirmation']['stages'][-1]
    need(result['source_sha256']==sha(raw) and result['words']==len(d['rows'])*4177920,'identity and volume')
    if k!=97:need(result['timing_usable'] is True and not result['event_excess'],'timing must be usable')
    return result,stats
def decide(files,reports,stats,code):
    order=list(files)
    need(next_stage(order,reports) is None and list(stats)==order,'complete trace')
    sources={k:files[k][0] for k in (97,96)}
    if 'drawn' in files:sources[93]=[files[k][0] for k in (83,'matched','drawn')]
    decision,_=run124.g.assess(sources)
    chosen=decision['selected']
    announced=96 if reports[96]['results']['candidates'] else 93 if 'drawn' in files and reports['drawn']['passes'] else None
    need((chosen is None)==(announced is None),'prior admission')
    return dict(kind='supplemental screen',schema=139,programs=code,order=order,
                records=[[k,sha(files[k][0]),sha(files[k][1]),reports[k]['words'],stats[k]] for k in order],
                selected_stage=announced,selection=chosen,continuous_result=None)
def verify(folder,binding,existing=True):
    code=sources()
    scope=a.bind117.Scope(binding)
    files={};results={};stats={};expected=set()
    while (k:=next_stage(list(files),results)) is not None:
        ps=paths(folder,k)
        need(all(f.is_file() and not f.is_symlink() for f in ps),'new bindings and raw evidence')
        expected.update(f.name for f in ps)
        pair=[f.read_bytes() for f in ps[:2]]
        a.guard.verify(scope,ps[2],'R139/'+str(k),pair)
        result,board=analyze(k,pair,files,results,code)
        results[k]=result;stats[k]=board;files[k]=pair
    summary=decide(files,results,stats,code)
    if existing:
        fn=folder/'stages139.json'
        expected.add(fn.name)
        need(not fn.is_symlink() and fn.read_bytes()==enc(summary)+b'\n','joint summary')
    need({v.name for v in folder.iterdir()}==expected and code==sources(),'full folder and source')
    scope.final()
    return summary
if __name__=='__main__':
    need(len(sys.argv)==3,'local records folder and binding')
    v=verify(Path(sys.argv[1]),Path(sys.argv[2]))
    print('Rechecked',v['order'],'Stage',v['selected_stage'],'No duration result')
