"""Require one compatible chronological assignment of all six R74 events per completed result."""
from pathlib import Path
from functools import lru_cache
from collections import Counter
import json,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import route115 as route
from route115 import need,enc,sha,HERE,ROOT,a,r,f
import streams74
RATE=1
PAD_PS=2000000
def assess(rows,stop,rate=RATE):
    need(rows and all(len(v)==14 for v in rows),'ordered rows')
    end=rows[-1].copy()
    need(type(stop) is int and end[3]<=stop<=end[4],'last append decision')
    # run74 enqueues the last download only AFTER deciding to stop.
    end[3]=stop
    return streams74.fit([*rows[:-1],end],rate,PAD_PS)
def require(rows,stop):
    w=assess(rows,stop)
    need(w['feasible'] is True,'no joint event timeline')
    return w
def local_cases(rows,rate,pad):
    # Translation does not change feasibility. Memoize identical three-result fragments.
    # Use the fragment's own final reference timestamp as a lower bound for the last
    # download. In the interior this deliberately drops the following row's later enqueue.
    @lru_cache(None)
    def trial(key):
        u=streams74.fit(list(key),rate,pad)
        return 0 if u['feasible'] else u['miss_ps']
    def key(v,offset):return (0,v[1]-offset,v[2]-offset,v[3]-offset,0,v[5]-offset,0,0,*v[8:])
    tally=Counter(trial(tuple(key(v,rows[i][0]) for v in rows[i:i+3])) for i in range(len(rows)-2))
    return dict(tested=sum(tally.values()),conflicts=sum(n for x,n in tally.items() if x),
         misses_ps=[list(v) for v in sorted(tally.items())])
def synth():
    import test107 as old
    # Only placeholder records are used. There is no matching device screen or pilot.
    choice={'selected':dict(executable=r.identity(106,'c31'),blocks=4)}
    first,frames=old.make(2048,choice)
    pilot=a.check(first,frames,choice,old.KEY,simulated=True)
    need(pilot['qualified'] is True,'synthetic prior')
    pilot['source']=sha(enc(first))
    doc,fake=old.make(86096,choice,link=pilot['source'])
    rows=doc['segment']['rows']
    out={}
    for label in ('ordered','alternating'):
        ordered=label=='ordered'
        for i,row in enumerate(rows):
            high=i<len(rows)//2 if ordered else i%2==0
            row[9]=31000000 if high else 400000
            row[13]=sum(row[8:13])
        need(len(rows)==86096 and sum(row[9]==31000000 for row in rows)==43048,'balanced')
        verdict=a.check(doc,fake,choice,old.KEY,pilot,simulated=True)
        need(verdict['kind']=='synthetic_timing' and verdict['duration_pass'] is True,'legacy synthetic case')
        data=[]
        for rate in (1,10):
            q=streams74.fit(rows,rate,PAD_PS)
            tiny=local_cases(rows,rate,PAD_PS)
            need(q['feasible'] is ordered and tiny['conflicts']==(0 if ordered else 43047),'regression')
            data.append(dict(permille=rate,pad_ps=PAD_PS,joint=q,triple=tiny))
        out[label]=dict(synthetic_check=sha(enc(verdict)),result_count=verdict['shots'],elapsed_ns=verdict['ns'],
            timeline=sha(enc(rows)),attempts=data)
    need(out['ordered']['synthetic_check']==out['alternating']['synthetic_check'],'old summaries')
    need(out['ordered']['timeline']!=out['alternating']['timeline'],'distinct order')
    return out
def ending():
    import test107 as old
    pick={'selected':dict(executable=r.identity(106,'c31'),blocks=4)}
    first,frames=old.make(2048,pick)
    v=first['segment'];rows=v['rows'];last=rows[-1][5]
    rows[-1][4]=last-85000
    for i,lag in zip((-3,-2,-1),(75000,35000,0),strict=True):
        t=last-lag
        rows[i][5:8]=[t,t+15000,t+20000]
    prior=streams74.fit(rows,1,PAD_PS)
    need(prior['feasible'],'original tail')
    cases=[]
    for gap in (690000,90000):
        v['decisions'][-1]=last-gap
        accepted=a.check(first,frames,pick,old.KEY,simulated=True)
        need(accepted['qualified'] is True,'legacy case')
        fits=[assess(rows,v['decisions'][-1],rate) for rate in (1,10)]
        need(all(e['feasible']==(gap>550000) for e in fits),'tail constraint')
        cases.append(dict(before_return_ns=gap,attempts=fits))
    need([r['miss_ps'] for r in fits]==[457450000,452500000],'late download')
    return dict(legacy=prior,cases=cases,download_ns=rows[-1][12],simulated=True)
def summary():
    evidence=streams74.calculate()
    need(enc(evidence)==(ROOT/'r74/streams74.json').read_bytes().rstrip(b'\r\n'),'real R74 replay')
    past={}
    cat=json.loads((ROOT/'r74/catalog74.json').read_bytes())
    for stage,x in evidence.items():
        v=x['trial'][1]
        need(v['permille']==RATE and v['pad_ps']==PAD_PS and v['feasible'] is True,'real control')
        part=streams74.pieces.unpack_data(streams74.pieces.unpack(cat[stage],stage))['segment']
        joint=require(part['rows'],part['decisions'][-1])
        past[stage]=dict(source=x['source'],shots=x['shots'],permille=RATE,pad_ps=PAD_PS,**joint)
    return dict(original=past,illustration=synth(),tail=ending(),scope='original R74 and synthetic timing comparisons only',
        credited_device_results=0,policy=dict(permille=RATE,pad_ps=PAD_PS))
def main():
    need(sys.argv[1:] in (['--write'],['--verify']),'operation')
    path=HERE/'order115.json'
    s=summary();data=enc(s)+b'\n'
    if sys.argv[1]=='--write':
        with path.open('xb') as w:w.write(data)
    need(path.read_bytes()==data,'results')
    print('R74 event order',sha(data),s['illustration']['alternating']['attempts'][1]['triple'])
if __name__=='__main__':main()
