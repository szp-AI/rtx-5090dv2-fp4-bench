"""Synthetic examples for the offline clocks and readings. Output travels only through a pipe."""
from pathlib import Path
from copy import deepcopy
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import base140 as u,view140 as v,meter140 as m
from base140 import need,enc,sha,ROOT
def tile_fixture():
    folder=ROOT/'r139' if (ROOT/'r139').is_dir() else u.HERE.parent/'tiles139'
    sys.path.insert(0,str(folder))
    from fixture139 import test_case,evaluate
    items=[];links=[]
    for k in (96,83,'matched','drawn'):
        d=test_case(k)
        s=evaluate(k,d)
        obj=m.export(k,d)
        need(s['timing_usable']==obj['summary']['usable'] and enc(s['electrical'])==
            enc(obj['summary']['electrical']),'parent energy comparison')
        items.append(obj)
        links.append([k,sha(enc(['synthetic A',k])),sha(enc(['synthetic B',k])),s['words']])
    return v.package(139,'synthetic',links,items)
def older():
    import test132 as t,testclock137 as tc
    series=tc.artificial()
    pairs=t.test118.example()
    pairs.update(t.test130.sample())
    docs={}
    for k in (106,'trial',113):
        d=(u.split.r if k=='trial' else u.large.r).unpack(pairs[k][0])
        # Deliberate disagreement. The all-stage R137 test fixes the three gates at false.
        for row in d['rows']:row['event_ns']=u.ms137.from_float(row['event_ns'])
        for r in d['samples']:r['W']=91
        docs[k]=d
    combined=v.screens_data(series,docs,'synthetic')
    for q in combined['meters']:
        need(q['summary']['electrical']['consistent'] is False and not q['summary']['usable'],'ineligible')
    return combined
def rejects(z):
    x=z['meters'][0]['observation'];b=z['legacy']['setup']
    trials=0
    def change(table,j,new):
        nonlocal trials
        prior=table[j]
        try:
            table[j]=new
            try:m.summarize(x,b)
            except (AssertionError,ValueError,RuntimeError):trials+=1
            else:raise AssertionError('accepted invalid reading')
        finally:table[j]=prior
    change(b,'start',11800000000)
    change(b,'start',x['polls'][11][3])
    change(b,'end',x['polls'][12][0])
    for r in [0,1,11,12,26,78,-2,-1]:
        p=x['polls'][r]
        for j,n in [(0,0),(1,p[2]+1),(2,p[3]+1),(3,p[0]-1),(4,-1),(5,0),(6,401),(7,399),(8,63),
                    (9,101),(10,100000),(11,232),(12,35),(13,.5),(14,-1),(15,1)]:change(p,j,n)
    for i in (0,11,12,13,14,16,490,860,-3,-2,-1):
        item=x['checkpoints'][i]
        change(item,0,0);change(item,1,-1 if item[1]>=0 else 5)
    for i in (0,25,100,978,1800,-1):
        r=x['rows'][i]
        for j,n in [(0,0),(1,r[2]),(2,r[1]),(3,r[2]),(4,30500001)]:change(r,j,n)
    change(x,'end',x['polls'][-1][3])
    change(x,'polls',x['polls'][:-1]);change(x,'rows',x['rows'][1:])
    change(x,'checkpoints',x['checkpoints'][:-1])
    return trials
if __name__=='__main__':
    mode=sys.argv[1:]
    need(mode in ([],['--pipe']),'test action')
    graph=v.synthetic()
    n=rejects(graph)
    need(n==187,'mutation count')
    if mode:print(enc(graph).decode(),flush=True)
    for fn in [older,tile_fixture]:
        d=fn()
        if mode:print(enc(d).decode(),flush=True)
    if mode:print(enc(['synthetic clocks',n]).decode())
    else:print('Synthetic clocks, rejected',n,'No measurement')
