"""Additional position- and predecessor-balanced confirmation after the original R61 trial.
All comparisons and schedule construction in this module are offline.
"""
from pathlib import Path
from fractions import Fraction
from collections import Counter
import json,sys,gzip,math
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import protocol as p,review
from protocol import need,sha
LABELS=('q0','q0_repeat','pick','pick_repeat')
CODE=('protocol.py','preflight.py','device.py','observer.py','balance.py','paired_device.py')
TOKEN='482950f7063915969afcbf9560b58e38d8fbfb5b3d9a4159ea1e4caaf5b33745'
def kind(t):return int(t in LABELS[2:])
def actual(t,pick):return pick if kind(t) else 'q0'
def schedule(seeds):
    need(len(seeds)==len(set(seeds))==9 and all(type(v) is str and 2**63<=int(v)<2**64 for v in seeds),'inputs')
    rows=[['layout',0,0,t,1] for t in ['q0','pick']]
    order=sorted(range(1,9),key=lambda i:sha(('pair|'+seeds[i]).encode('ascii')))
    for k,n in enumerate(order):
        base=list(LABELS) if k<4 else [LABELS[j] for j in (1,0,3,2)]
        j=k%4
        f=base[j:]+base[:j]
        for side,seq in enumerate((f,f[::-1])):
            # The preceding primer closes the four-element cycle. It is always checked.
            rows.append(['primer',n,side,seq[-1],4])
            rows.extend(['paired',n,side,t,4] for t in seq)
    audit_order(rows)
    return rows
def audit_order(rows):
    need(len(rows)==82 and sum(r[4] for r in rows)==322,'volume')
    positions=Counter();roles=Counter();inputs=Counter();transitions=Counter()
    for i in range(2,82,5):
        primer,*block=rows[i:i+5]
        _,n,side,label,_=primer
        need(primer==['primer',n,side,block[-1][3],4],'primer')
        need({r[3] for r in block}==set(LABELS),'labels')
        for seat,(a,b) in enumerate(zip([primer]+block,block)):
            need(b==['paired',n,side,b[3],4],'block')
            src,dst=kind(a[3]),kind(b[3])
            roles[side,b[3],seat]+=1
            positions[side,src,dst,seat]+=1
            inputs[n,side,src,dst]+=1
            transitions[side,b[3],src==dst]+=1
    for table,keys,each in [(roles,32,2),(positions,32,2),(inputs,64,1),(transitions,16,4)]:
        need(len(table)==keys and set(table.values())=={each},'first-order balance')
def old_control(plan,pick):
    table=Counter();delay=Counter();prev=None
    for phase,n,side,t,count in plan['schedule']:
        if phase!='holdout':continue
        now=(n,actual(t,pick))
        duplicate=prev==now
        table[side,t]+=int(duplicate)
        delay[side,t]+=124+9*int(duplicate)
        prev=now
    out=[]
    for side in (0,1):
        keep=[table[side,t] for t in ['pick','q0','q0_repeat']]
        need(keep==[[0,2,2],[2,4,4]][side],'old control')
        need(delay[side,'q0']==delay[side,'q0_repeat'],'zero duplicate deviation')
        out.append(dict(repeats=keep,ratio=delay[side,'q0']/delay[side,'pick']))
    return out
def frozen(primary):
    doc=json.loads(p.locked(root/'paired_host.json',TOKEN))
    inputs=doc['inputs']
    need(doc['screen_plan']==p.RECEIPT and inputs['device_run'] is False and doc['device_run'] is False,'no device')
    need(not set(primary['inputs']['seeds'])&set(inputs['seeds']),'new seeds')
    need(doc['schedule']==schedule(inputs['seeds']),'order')
    cases=inputs['samples']
    need(len(cases)==len({v['output_sha256'] for v in cases})==9,'references')
    for i,v in enumerate(cases):
        need(v['errors']==0 and v['rounds']==(p.FULL if i else 1) and v['words']==p.WORDS,'reference size')
    return doc
def group(part,clock):
    counts=Counter();tot=Counter()
    for r in part:
        counts[r['label']]+=r['count']
        tot[r['label']]+=r[clock]
    n=[sum(counts[t] for t in LABELS[k:k+2]) for k in (0,2)]
    need(n[0]==n[1] and n[0]>0,'matched work')
    a,b=[sum(tot[t] for t in LABELS[k:k+2]) for k in (0,2)]
    control,test=[Fraction(p.OPS*n[0],1000*t) for t in (a,b)]
    higher=test>Fraction(25561,25000)*control
    absolute=test>Fraction('2311.78')
    return dict(count_each=n[0],ns=[a,b],control=float(control),picked=float(test),ratio=a/b,
        relative=higher,absolute=absolute,fine=test>Fraction('2311.7824'),
        signal=higher or absolute,at_target=test>=3352)
def analyze(rows):
    part=[]
    for i,r in enumerate(rows):
        if r['phase']!='paired':continue
        prev=rows[i-1]
        need(prev['index']==r['index'] and prev['side']==r['side'],'matched predecessor')
        part.append(dict(r,same=prev['tag']==r['tag'],slot=(i-3)%5))
    results={}
    for timer in p.TIMERS:
        summaries=[]
        for s in (0,1,None):
            batch=[r for r in part if s is None or r['side']==s]
            pair=group(batch,timer)
            label_ns={k:sum(v[timer] for v in batch if v['label']==k) for k in LABELS}
            summaries.append(dict(side=s,all=pair,by_label=label_ns,
                q0_ratio=label_ns['q0']/label_ns['q0_repeat'],pick_ratio=label_ns['pick']/label_ns['pick_repeat'],
                repeated=group([r for r in batch if r['same']],timer),
                switched=group([r for r in batch if not r['same']],timer),
                positions=[group([r for r in batch if r['slot']==j],timer) for j in range(4)],
                inputs=[group([r for r in batch if r['index']==j],timer) for j in range(1,9)]))
        results[timer]=summaries
    tests=[s['all'] for side in results.values() for s in side[:2]]
    return dict(timers=results,signal=any(t['signal'] for t in tests),all_directions=all(t['signal'] for t in tests),
        target_all=all(t['at_target'] for t in tests),qualification=False,words=sum(r['words'] for r in rows),
        scored_launches=sum(r['count'] for r in part),launches=sum(r['count'] for r in rows))
def lag_table(rows):
    """Match actual implementations within input and direction after identical histories.
    Include preceding primers and the earlier direction. Do not connect different inputs.
    """
    out=[]
    for depth in range(1,6):
        by_side=[]
        for s in (0,1):
            cells={};frequencies=Counter()
            for j,r in enumerate(rows):
                if r['phase']!='paired' or r['side']!=s:continue
                # '-' means a position before the first batch on this input.
                seq=''.join(str(kind(v['label'])) if v['index']==r['index'] else '-'
                            for v in rows[max(0,j-depth):j]).rjust(depth,'-')
                arm=kind(r['label'])
                frequencies[seq+str(arm)]+=1
                a=cells.setdefault((r['index'],seq),[None,None])
                need(a[arm] is None and r['count']==4,'duplicate matched arm')
                a[arm]=r
            overlap=[v for v in cells.values() if all(v)]
            total={}
            for t in p.TIMERS:
                ns=[sum(v[k][t] for v in overlap) for k in (0,1)]
                total[t]=dict(ns=ns,ratio=ns[0]/ns[1] if overlap else None)
            by_side.append(dict(side=s,patterns=dict(frequencies),cells=len(cells),pairs=len(overlap),
                 batches_outside_pairs=32-2*len(overlap),timers=total))
        need(tuple(v['pairs'] for v in by_side)==[(16,16),(0,8),(0,4),(0,4),(0,0)][depth-1],'support')
        out.append(dict(depth=depth,sides=by_side))
    return out
def validate(primary,primary_record,screen_hash,proof,doc):
    old=review.validate(primary,primary_record)
    pick=old['result']['selected']
    need(set(doc)==set('complete input_contract screen_sha256 pick rows code device_capacity samples checkpoints rechecks seen final_check after_release end_ns summary'.split()),'record columns')
    need(doc['complete'] is True and doc['input_contract']==TOKEN and doc['screen_sha256']==screen_hash and
        doc['pick']==pick,'linkage')
    need(doc['code']=={k:sha((root/k).read_bytes()) for k in CODE},'code')
    need(doc['device_capacity']=={k:primary_record['device_capacity'][k] for k in ['q0',pick]},'capacity')
    rows=doc['rows'];schedule=proof['schedule']
    need(len(rows)==len(schedule)==82,'entry count')
    last=0
    for r,(phase,n,side,t,count) in zip(rows,schedule):
        need(set(r)==set('phase index side tag label count words errors boundaries include_start begin_ns end_ns checked_ns event_ns wall_ns'.split()),'batch columns')
        need(all(type(v) is int for k,v in r.items() if k not in ('tag','phase','boundaries','label')),'batch types')
        need([r[k] for k in ('phase','index','side','tag','label','count')]==[phase,n,side,actual(t,pick),t,count],'entry')
        need(r['words']==count*p.WORDS and r['errors']==0 and r['boundaries'] is True,'output')
        need(last<=r['include_start']<=r['begin_ns']<r['end_ns']<r['checked_ns'],'clock order')
        need(0<r['event_ns']<1200_000_000 and r['wall_ns']==r['end_ns']-r['begin_ns']<1400_000_000,'timing')
        last=r['checked_ns']
    v=analyze(rows)
    need(doc['summary']==v and v['scored_launches']==256 and v['launches']==322 and v['words']==p.WORDS*322,'counts')
    return dict(pick=pick,summary=v,coverage=review.meter(doc,rows,first=2,required=('paired',)),
                history=lag_table(rows),primary_signal=old['result']['heldout_signal'],diagnostic_only=True)
def verify_files(first,second):
    plan=review.frozen();extra=frozen(plan)
    raw=first.read_bytes()
    return validate(plan,json.loads(gzip.decompress(raw)),sha(raw),extra,json.loads(gzip.decompress(second.read_bytes())))
if __name__=='__main__':
    if len(sys.argv)==1:
        plan=review.frozen();frozen(plan)
        for pick in plan['arms']:
            if pick!='q0':old_control(plan,pick)
        print('Offline confirmation plan only. 82 batches, 322 launches, 256 scored.')
    else:
        print(json.dumps(verify_files(Path(sys.argv[1]),Path(sys.argv[2])),allow_nan=False,separators=(',',':')))
