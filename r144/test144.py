"""Offline replay and fault injection. No device code or local credentials are used."""
from copy import deepcopy
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import fixture144 as f,review144 as c
from base144 import need,enc,p
def faults(d):
    witness=deepcopy(d['witness'])
    count=0
    def flip(v,k,x,fn=c.sequences):
        nonlocal count
        old=v[k]
        try:
            v[k]=x
            try:fn(d)
            except (ValueError,TypeError):count+=1
            else:raise AssertionError(k)
        finally:v[k]=old
    whole=lambda data:c.review(data,witness)
    # Common record linkage and visibility.
    for field in ('complete','final_check','after_release','seen'):
        flip(d,field,False,whole)
    flip(d,'plan','0'*64,whole)
    flip(d,'identity',{},whole)
    flip(d['source'],'load144.py','1'*64,whole)
    flip(d['device_capacity'],'a60',2,whole)
    flip(d['transfers'],'words',0,whole)
    flip(d['witness']['links'][0],1,'0'*64,whole)
    flip(d['identity']['observations'][2],2,9,c.health)
    flip(d['client_checks'][0],1,1,c.health)
    flip(d['paired_queries'][-1],2,0,c.health)
    flip(d['samples'][20],'limit',450,c.health)
    flip(d['samples'][21],'enforced',399,c.health)
    flip(d['samples'][10],'C',60,c.health)
    flip(d['samples'][72],'C',63,c.health)
    flip(d['checkpoints'][-1],1,-1,c.health)
    flip(d['checkpoints'][23],0,0,c.health)
    flip(d,'decision','xv32O3')
    # Check both sides of each scheduling boundary.
    for pos in (0,9,10,29,30,129,130,321,322,609):
        r=d['rows'][pos]
        for k,x in [('words',1),('errors',1),('boundaries',1),('index',False),('slot',-1),
             ('rounds',4),('checked_ns',r['end_ns']),('begin_ns',r['submit_ns']),
             ('submitted_ns',r['end_ns']),('wall_ns',r['wall_ns']-1),('inside_ns',0),
             ('event_ns',r['event_ns']+1000000)]:
            flip(r,k,x)
        for j in range(4):
            flip(r['guards'],j,0)
            flip(r['jobs'],j,'foreign')
            flip(r['bundle'],j,99)
            flip(r['spans'][j],j,r['spans'][j][j]+1000000)
    for j in (0,1,17,18,140,287):
        a=d['draws'][j]
        flip(a,0,d['rows'][p.VOTE+j-1]['checked_ns'])
        flip(a,1,d['rows'][p.VOTE+j]['include_start'])
        flip(a,2,False)
        flip(a,2,1-a[2],whole)
    need(count==324 and whole(d)['score']['eligible'],'negative controls')
    return count
if __name__=='__main__':
    need(sys.argv[1:] in ([],['--pipe']),'test mode')
    for name,idle in [(k,False) for k in p.HIGH]+[('a60',True)]:
        d=f.payload(name,idle)
        out=c.review(d,d['witness'])
        need(out['score']['eligible'] is (not idle) and out['duration_result'] is None,'synthetic decision')
        if name=='a60' and not idle:n=faults(d)
        if sys.argv[1:]:print(enc(['synthetic',d,out]).decode(),flush=True)
    if sys.argv[1:]:print(enc(['rejected',n]).decode())
    else:print('Four synthetic comparisons. Rejected',n,'No measurements')
