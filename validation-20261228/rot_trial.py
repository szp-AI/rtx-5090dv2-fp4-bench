"""A finite holdout comparison. Only rot_run.py --device may access a GPU.
A decision is linked to an earlier full pilot. Neither record is a duration test.
"""
import gzip,json,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
PUB=HERE if (HERE/'bound_screen.py').is_file() else HERE.parent/'public'
sys.path[:0]=[str(HERE),str(PUB)]
import rot_order as order,rot_signal as signal,rot_weights as weights,rot_deck as deck
import rot_copy as transfer
import bound_screen as screen,bound_pair as bp,pair_limits as limits
import stream_meter as meter,section_limits as sections,client_watch,pdh_spacing
from stream_protocol import NS,OPS,WORDS,read,encode,need,number,sha

VERSION='heldout-rotation-1'
SELF='rot_trial.py rot_run.py rot_replay.cjs rot_meter.cjs rot_copy.py'.split()
COMMON=('bound_plan.json bound_pair.cjs pair_limits.py pair_limits.cjs fp_route.py '
        'rot_order.py rot_order.cjs rot_order.json rot_weights.py rot_weights.json rot_weights.cjs '
        'rot_deck.py rot_inputs.json rot_signal.py rot_signal.cjs').split()
LOCK=HERE/'rot_trial.json'
STEPS=('phase','index','side','tag','count')
BASELINES=('q0','q0_repeat')
AXES=signal.AXES
def contract():
    common={k:sha((PUB/k).read_bytes()) for k in COMMON}
    own={k:sha((HERE/k).read_bytes()) for k in SELF}
    data=read(PUB/'bound_plan.json')
    need(bp.files()==data['runner'],'base binding')
    need(deck.inspect(read(deck.DECK))==common['rot_inputs.json'],'fixed input fingerprints')
    plans={}
    for mode in order.MODE:
        _,base=screen.fixed(mode)
        need(base['max_seconds']==175 and base['ops']==OPS and base['words']==WORDS and
             set(base['arms'])=={'q0',*order.possible(mode)},'original pilot')
        plans[mode]=dict(pilot=sha(encode(base)),candidates=order.possible(mode),
             sequence={k:sha(encode(list(order.samples(mode,k)))) for k in order.possible(mode)})
    return dict(schema=VERSION,plans=plans,source={**common,**own,**bp.files()},power_limit_W=400,
              section=[sections.FP_BLOCK,sections.FP_LIMIT//NS],max_seconds=175,stop_before_seconds=173,
              lead=3,inputs=6,matched=[11,15],ops=OPS,words=WORDS,qualification=None)
def locked():
    q=contract()
    need(encode(q)==LOCK.read_bytes(),'rotation lock changed')
    return q
def binding(mode,choice,raw,scope):
    need(choice['mode']==mode and choice['qualification'] is None and
         choice['proposed'] in order.possible(mode) and choice['ranking'][0]==choice['proposed'],'no pilot signal')
    return dict(family=mode,pick=choice['proposed'],capture=sha(raw),scope=sha(encode(scope)),
                choice=sha(encode(choice)))
def nomination(mode,folder,key):
    # Verify one canonical pilot snapshot including its locally sealed scope.
    need(not (folder/'partial.json.gz').exists(),'interrupted pilot')
    app,_=screen.fixed(mode)
    raw=(folder/'observed.json.gz').read_bytes()
    report=app.loads(raw)
    need(report['gap_ok'] and encode(report)==(folder/'summary.json').read_bytes(),'original summary')
    d=json.loads(gzip.decompress(raw))
    scope=read(folder/'scope.json.gz')
    bp.cs.confirm(key,encode(scope),bp.STAGE,(folder/'scope.local').read_bytes())
    bp.audit(mode,d,raw,scope)
    limits.review('scope',d,scope)
    choice=signal.signal(mode,d['rows'])
    need((folder/'choice.json').read_bytes()==encode(choice),'different nominee')
    return binding(mode,choice,raw,scope)
def plan(link):
    q=locked()
    mode,pick=link['family'],link['pick']
    need(set(link)=={'family','pick','capture','scope','choice'} and mode in order.MODE and
         pick in order.possible(mode) and all(len(link[k])==64 and
         bytes.fromhex(link[k]).hex()==link[k] for k in ('capture','scope','choice')),'pilot link')
    _,base=screen.fixed(mode)
    seq=list(order.samples(mode,pick))
    proof=order.proof(mode,pick,seq)
    need(q['plans'][mode]['sequence'][pick]==proof['sequence_sha'],'canonical order')
    arms={k:base['arms'][k] for k in ('q0',pick)}
    need(arms['q0']['image']!=arms[pick]['image'],'distinct kernels')
    return dict(locked=sha(encode(q)),schema=VERSION,prior=link,exposure=proof,
            arms=arms,sources={**base['source'],**q['source']},max_seconds=q['max_seconds'],
            stop_before_seconds=q['stop_before_seconds'])
def identity(p,fixture):
    need(type(fixture)is bool,'record kind')
    return dict(**({'fixture':True} if fixture else {}),kind='simulation' if fixture else 'observation',
        schema=VERSION,plan=sha(encode(p)),prior=p['prior'],sources=p['sources'],arms=p['arms'])
def score(rows,mode,pick):
    probes=[r for r in rows if r['phase']=='probe']
    need(len(probes)==216,'scoring rows')
    per_side=[]
    for side in range(2):
        selected=[r for r in probes if r['side']==side]
        def contrast(sample):
            return {t:signal.compare(sample,pick,t) for t in BASELINES}
        per_side.append(dict(all=contrast(selected),
            by_input=[contrast([r for r in selected if r['index']==i])for i in range(2,8)]))
    summary={}
    for label in (*BASELINES,pick):
        q=[r for r in probes if r['tag']==label]
        need(len(q)==72,'balanced')
        cost={k:sum(r[k]for r in q)for k in AXES}
        cost['including_ns']=sum(r['checked_ns']-r['include_start'] for r in q)
        summary[label]=dict(jobs=4*len(q),totals=cost,
                     milli={k:4*len(q)*OPS//v for k,v in cost.items()})
    weighted=weights.evaluate(rows,mode,pick)
    # These counts are descriptive only. Keep the independent aliases and
    # all per-input results, even where the overall direction differs.
    counts=dict(raw=sum(v['relative']for d in per_side for pair in d['all'].values()for v in pair.values()),
        matched=sum(v['relative']for w in weighted.values() for axis in w.values()for v in axis),
        inputs=sum(v['relative']for d in per_side for cell in d['by_input']for pair in cell.values()for v in pair.values()))
    whole=rows[-1]['checked_ns']-rows[-1008]['include_start']
    return dict(by_tag=summary,directions=per_side,matched=weighted,relative_counts=counts,
        body_ns=whole,body_milli=4032*OPS//whole,body_jobs=4032,qualification=None)
def row_check(item,want):
    app=screen.module('six')
    need(set(item)==app.ROW and item['boundaries'] is True and
          all(type(item[k]) is int for k in app.ROW-{'phase','tag','boundaries'}),'row types')
    need(tuple(item[k] for k in STEPS)==want,'planned position')
    return signal.clocks([item])
def check(doc,link,fixture=False):
    p=plan(link)
    mode,pick=link['family'],link['pick']
    app=screen.module(mode)
    meta=identity(p,fixture)
    need(set(doc)==(app.KEYS|set(meta)|{'readback'}) and doc['complete'] is True and
         encode(meta)==encode({k:doc[k]for k in meta}),'record identity')
    caps=app.capacity(p['arms'],doc['device_capacity'])
    seq=list(order.samples(mode,pick))
    need(encode(doc['readback'])==encode(transfer.receipt(transfer.layout(seq))),'reference readback sequence')
    n=len(seq);rows=doc['rows'];s=doc['samples']
    need(len(rows)==n and len(doc['checkpoints'])==2*n+15 and
         number(doc['end_ns']) and doc['end_ns']<p['max_seconds']*NS,'length or deadline')
    client_watch.audit(doc);pdh_spacing.audit(doc)
    cp=meter.replay(doc,set(range(13))|{2*n+13,2*n+14})
    need(all(q['W']>0 for q in s) and all(z['W']>0 for _,_,_,x,y in doc['rechecks']for z in [x,y]),'power')
    app.validate_new(doc,0)
    prior=cp[12][1];tight=0;last_read=12
    for j,(r,want) in enumerate(zip(rows,seq,strict=True)):
        tight+=row_check(r,want)
        a,b,c,e=(r[k]for k in ('include_start','begin_ns','end_ns','checked_ns'))
        i=13+2*j
        if j:
            last_read=max(last_read,doc['checkpoints'][i-2][1],doc['checkpoints'][i-1][1])
        need(prior<=a<=cp[i][0]<=cp[i][1]<=b<c<=cp[i+1][0]<=cp[i+1][1]<=e<=cp[i+2][0],
             'guard order')
        need(a-s[last_read]['start_ns']<=NS and a<p['stop_before_seconds']*NS,'launch limit')
        sections.check_time(rows[j-j%sections.FP_BLOCK]['include_start'],e,sections.FP_LIMIT)
        prior=e
    need(sum(q['words']for q in rows)==p['exposure']['words'],'checked words')
    left=max(j for j,q in enumerate(s) if q['sample_ns']<=rows[0]['include_start'])
    right=min(j for j,q in enumerate(s) if q['start_ns']>=rows[-1]['checked_ns'])
    window=meter.region(doc,left,right)
    need(left==12 and right==len(s)-2 and window['max_gap_ns']<=NS,'meter coverage')
    return dict(kind=doc['kind'],schema=VERSION,pick=pick,mode=mode,plan=doc['plan'],capacity=caps,
          readback=doc['readback'],
          known=p['exposure'],stricter_mismatches=tight,observations=len(s),peak_C=max(q['C']for q in s),
          energy_mJ=window['energy_mJ'],elapsed_energy_ns_x2=window['elapsed_ns_x2'],
          max_gap_ns=window['max_gap_ns'],sample_bounds=[left,right],score=score(rows,mode,pick),
          qualification=None)
def review(raw,scope,link,fixture=False):
    plain=gzip.decompress(raw)
    d=json.loads(plain)
    need(plain==encode(d),'canonical raw')
    out=check(d,link,fixture)
    witness=bp.audit(link['family'],d,raw,scope,fixture)
    need(witness['reads']==limits.review('scope',d,scope),'paired count')
    return dict(**out,capture=sha(raw),witness=witness,scope=sha(encode(scope)))
if __name__=='__main__':
    need(sys.flags.isolated and sys.dont_write_bytecode and sys.argv[1:] in ([],['--freeze']),'offline only')
    if sys.argv[1:]:
        with LOCK.open('xb')as f:f.write(encode(contract()))
    print('Source and schedule only',sha(encode(locked())))
