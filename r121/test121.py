"""Recheck narrow windows and deliberate ledger errors without operating a miner."""
from pathlib import Path
from itertools import product
from copy import deepcopy
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import history121 as h
from history121 import j,a,enc,need,validate,generated,END
def reject(f,*args):
    try:f(*args)
    except ValueError:return 1
    raise ValueError('missing rejection')
def ledgers(prior,tail,end):
    rows=j.merge(prior,tail,end)
    failed=0
    def test(mutation):
        nonlocal failed
        alt=deepcopy(tail)
        mutation(alt)
        failed+=reject(j.merge,prior,alt,end)
    test(lambda w:w.update(end=end-1))
    test(lambda w:w['tail'][0].update(v='other'))
    test(lambda w:w['tail'][0]['events'][0].__setitem__(1,1))
    test(lambda w:w['tail'][0]['reports'][0].__setitem__(3,0))
    test(lambda w:w['tail'][0]['reports'][0].__setitem__(1,True))
    test(lambda w:w['tail'][-1]['reports'].pop())
    test(lambda w:w['tail'][-1]['reports'][-1].__setitem__(0,end))
    test(lambda w:w['tail'][-1].update(z=end-1))
    test(lambda w:w['tail'][-1]['events'].append([end,0]))
    test(lambda w:w['tail'][-1]['events'][-1].__setitem__(1,-1))
    test(lambda w:w['tail'][-1]['reports'][-1].__setitem__(5,-1))
    test(lambda w:w['tail'][-1]['reports'][900].__setitem__(0,w['tail'][-1]['reports'][899][0]+71))
    test(lambda w:w['tail'][-1]['reports'][800].__setitem__(2,w['tail'][-1]['reports'][800][1]+1))
    return failed
def public(doc,end):
    changes=[]
    def test(f):
        w=deepcopy(doc)
        f(w)
        changes.append(reject(validate,w,end))
    test(lambda w:w.update(pool_settlement=True))
    test(lambda w:w['benchmark'].update(day=3836))
    test(lambda w:w['benchmark'].update(unit=int(w['benchmark']['unit'])))
    test(lambda w:w['conditional'].update(per_day_ceil_TH=0))
    test(lambda w:w['intervals']['resumed'].__setitem__(6,1))
    test(lambda w:w['intervals']['test_day'].__setitem__(2,2600))
    test(lambda w:w['spans']['all']['witness'].update(peak=0))
    for region in doc['hist']:
        for key in h.STUDY:
            test(lambda w:w['hist'][region][key][1].__setitem__(0,0))
            test(lambda w:w['summary'][region][key].update(count=0))
            test(lambda w:w['summary'][region][key].update(at_target=999999999))
    for k in doc['spans']:
        test(lambda w:w['spans'][k]['witness']['row'].__setitem__(2,0))
        test(lambda w:w['spans'][k]['rows'][-1].__setitem__(2,False))
        test(lambda w:w['spans'][k].update(longest=end))
    return sum(changes)
def small():
    tested=0
    for f in product(range(3),repeat=6):
        events=[t for i,n in enumerate(f) for t in [i*25]*n]
        # Include events at both boundaries, with duplicate arrivals.
        t0=0;end=138
        best=0
        for i in range(1,end+1):
            hits=0
            for k in range(i,end+1):
                if k%25==0:hits+=f[k//25]
                if hits*j.UNIT>=j.RATE*(k-i+1):best=max(best,k-i+1)
        need(best==a.longest(events,t0,end),'duration enumeration')
        for d in [1,22,23,25,50,77,138]:
            bins=h.Counter(sum(i-d<t<=i for t in events) for i in range(d,end+1))
            need(bins==a.histogram(events,d,end,d),'boundary')
        tested+=1
    return tested
if __name__=='__main__':
    need(len(sys.argv)==3,'two numerical projections')
    earlier,tail=(j.decode(Path(k).read_bytes()) for k in sys.argv[1:])
    d=generated(earlier,tail)
    validate(d)
    print('R121 ledger',ledgers(earlier,tail,END),'aggregate',public(d,END),'enumerated',small())
