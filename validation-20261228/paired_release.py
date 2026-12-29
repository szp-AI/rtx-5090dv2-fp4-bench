"""Reconstruct screening and crossed synthetic trials from batch lengths only.

Each batch length is a sum over four launches. No host timestamp, starting
order in production, account or process identifier is carried into these files.
Reproduction from a private folder first runs the full device validators.
"""
from pathlib import Path
import sys,argparse,json
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import read,sha,encode,save,need,number,least_ps,OPS,WORDS,NS
import matched,k780_trial as k,korder_trial as ko,mirror,twelve_trial as t,client_watch,pdh_pair
TYPES={'matrix':'matrix_pair','order':'order_pair','twelve':'twelve_pair'}
def sources(kind):
    inputs={'matrix':['k780_inputs','k780_build'],'order':['k780_inputs','korder_plan'],
            'twelve':['twelve_plan','field_summary']}[kind]
    return {s:sha((root/(s+'.json')).read_bytes()) for s in inputs}
def compact(seq,full):
    def pick(r):return [r['wall_ns'],r['event_ns']]+([r['checked_ns']-r['include_start']] if full else [])
    return [pick(r) for r in seq if r['count']==4]
def restore(plan,values,full=False):
    out=[]
    keys=mirror.CLOCKS if full else matched.CLOCKS
    for layout,row in zip(plan,values,strict=True):
        need(len(row)==len(keys) and all(number(x) and 0<x<2*NS for x in row),'batch lengths')
        wall,event=row[:2]
        need(wall<(1_400_000_000 if full else NS) and event<(1_200_000_000 if full else 800_000_000)
             and least_ps(event)<=(wall+1_000_000)*1000 and (not full or row[2]>=wall),'clock agreement')
        out.append(dict(layout,count=4,**dict(zip(keys,row))))
    return out
def original():
    import field_evidence
    raw=read(root/'field_summary.json')
    confirmed=field_evidence.validate(raw)['short_trials']
    q=dict(duration_choice=confirmed['tag'])
    for part in t.primary.STAGES[1:]:
        v=raw['fp4'][part]
        tag=v['label']
        inputs=list(range(1,9))
        seq=restore(matched.schedule(t.BASE,tag,inputs),v['timed_batches'])
        q[part]=dict(paired=matched.contrast(seq,t.BASE,tag,inputs))
    return t.select_original(q)
def monitor(raw):
    client_watch.audit(raw);pdh_pair.audit(raw)
    return sha(encode(raw))
def create(kind,folder,initial=None):
    full=kind=='twelve'
    if full:
        reference=t.review(folder,initial)
        seq={name:read(folder/(name+'.json.gz')) for name in t.PHASE}
        identity={name:monitor(d) for name,d in seq.items()}
        clocks={name:compact(d['rows'],True) for name,d in seq.items()}
        gaps=[reference['phases'][name]['telemetry']['max_gap_ns'] for name in t.PHASE]
        check=sum(x['words'] for x in reference['phases'].values())
    else:
        old=kind=='matrix'
        raw=read(folder/('k780-record.json.gz' if old else 'samples.json.gz'))
        identity={'trial':monitor(raw)}
        if old:
            reference=k.checked(raw,read(root/'k780_inputs.json'))
            need(encode(reference)==encode(read(folder/'k780-result.json')),'matrix score')
        else:reference=ko.review(folder)
        clocks={key:compact(raw[key],False) for key in (('screen','primary','extra') if old else ('screen','paired'))}
        gaps=[reference['telemetry']['max_gap_ns']]
        check=reference['checked_lanes']
    doc=dict(schema='matched-durations/1',kind=kind,source=sources(kind),artifacts=identity,clocks=clocks,
           maximum_gaps_ns=gaps,compared=check,device_pass=None,production_th=None)
    out=recompute(doc,True)
    if full:
        need(out['rank']==reference['phases']['screen']['rank'] and
             out['signals']==reference['signals'] and out['coverage']==reference['coverage'] and
             out['comparisons']=={key:reference['phases'][key]['pair'] for key in t.PHASE[1:]},'FP4 replay')
    elif old:
        need(out['rank']==reference['screen_order'] and out['comparisons']==reference['comparisons'],'matrix replay')
    else:need(out['rank']==reference['order'] and out['comparisons']['paired']==reference['trial'] and
              out['repeated']==reference['direction_repeated'],'order replay')
    doc['summary']=brief(out)
    return doc
def recompute(doc,internal=False):
    kind=doc['kind'];old=kind=='matrix';full=kind=='twelve'
    required={'schema','kind','source','artifacts','clocks','maximum_gaps_ns','compared','device_pass','production_th'}
    if not internal:required.add('summary')
    need(set(doc)==required
       and doc['schema']=='matched-durations/1' and kind in TYPES and doc['source']==sources(kind)
       and doc['device_pass'] is None and doc['production_th'] is None,'scope')
    if full:t.pin()
    if kind=='order':ko.sealed()
    gaps=doc['maximum_gaps_ns']
    need(set(doc['artifacts'])==(set(t.PHASE) if full else {'trial'}) and
         all(type(v) is str and len(v)==64 and bytes.fromhex(v).hex()==v for v in doc['artifacts'].values()) and
         len(gaps)==(4 if full else 1) and all(number(z) and z>0 for z in gaps),'acquisition metadata')
    coverage=max(gaps)<=NS
    c=doc['clocks']
    need(set(c)==(set(t.PHASE) if full else {'screen','primary','extra'} if old else {'screen','paired'}),'sections')
    args=(t.TAGS,t.BASE,t.SCREEN,t.SALT) if full else k.SCREEN if old else ko.PARAMS
    screen=restore(matched.screen(*args),c['screen'],full)
    rank,_=matched.rank(screen,*args,OPS if full else k.MAC)
    out=dict(rank=rank,comparisons={},coverage=coverage,max_gap_ns=max(gaps),device_pass=None,production_th=None)
    total=sum(len(u) for u in c.values())*4
    if old:
        need(doc['compared']==k.COUNT*82 and total==sum(4*len(k.steps(x)) for x in (None,k.PRIMARY,rank[0])),'matrix size')
        picks=[k.PRIMARY,next(p for p in rank if p!=k.PRIMARY)]
        for name,p in zip(('primary','extra'),picks):
            rows=restore(k.steps(p),c[name])
            out['comparisons'][p]=matched.contrast(rows,'old',p,k.HOLDOUT,k.MAC,False)
        out.update(scope='matrix TMAC/s',launches=total)
    elif kind=='order':
        need(doc['compared']==k.COUNT*48 and total==19584,'order size')
        r=ko.pair(restore(ko.flat(rank[0]),c['paired']),rank[0])
        out['comparisons']['paired']=r
        out.update(scope='matrix TMAC/s',launches=total,repeated=all(x['consistent'] for x in r['clocks'].values()) if coverage else None)
    else:
        total+=2*len(t.TAGS)+4*3
        need(total==44884 and doc['compared']==total*WORDS,'FP4 size')
        picks=(t.AUX,rank[0],original())
        r=out['comparisons']
        for part,tag in zip(t.PHASE[1:],picks):
            r[part]=mirror.verify(tag,restore(mirror.plan(tag),c[part],True))
        out.update(scope='sparse FP4 equivalent TOPS',launches=total,
           signals={s:mirror.screen_signal(r[s],r['placebo']) if coverage else None for s in ('twelve','original')})
    if not internal:need(encode(brief(out))==encode(doc['summary']),'summary')
    return out
def brief(q):
    m=q['comparisons'];out={}
    for name,r in m.items():
        v={}
        for k,g in r['clocks'].items():
            if 'pooled' in g:
                a=g['pooled'];tally=[a['baseline'],a['candidate'],a['percent']]
            elif 'joint' in g:
                a=g['joint'];tally=[a['base'],a['probe'],a['gain_pct']]
            else:
                a=g['all'];tally=[a['control'],a['candidate'],a['change_pct']]
            v[k]=tally
        out[name]=dict(tag=r.get('arm',r.get('pick',r.get('challenger'))),metrics=v)
    return dict(first=q['rank'][0],coverage=q['coverage'],max_gap_ns=q['max_gap_ns'],metrics=out,
           launches=q['launches'],repeated=q.get('repeated'),
           signals={k:r and r['repeatable'] for k,r in q.get('signals',{}).items()})
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('kind',choices=TYPES);a.add_argument('--source',type=Path);a.add_argument('--original',type=Path)
    opt=a.parse_args();target=root/(TYPES[opt.kind]+'.json.gz')
    if opt.source:
        d=create(opt.kind,opt.source,opt.original)
        if not target.exists():save(target,d)
        need(encode(d)==encode(read(target)),'publication')
    print(json.dumps(brief(recompute(read(target))),allow_nan=False))

