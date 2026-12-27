"""Boundary fixtures, independent small-grid comparisons and mutation controls."""
from pathlib import Path
import sys,random,copy
sys.path.insert(0,str(Path(__file__).resolve().parent))
import markers as m
import audit_grid as g
n=0
def eq(a,b):
    global n
    if a!=b:raise AssertionError((a,b))
    n+=1
def rejects(call,*args):
    global n
    try:call(*args)
    except (ValueError,KeyError,TypeError,IndexError):
        n+=1
        return
    raise AssertionError('unexpected success')
def line(s):return [s]*8
def t(a):return dict(run=1,first=0,data=[line(a)])
eq(m.check_part(t([0,1]),1,0,2),[[[0,32]]*8])
eq(m.check_part(t([1,2,3]),1,0,3),[[[32,96,192]]*8])
for seq in ([0],[],[0,0],[-1,1],[1.0,2],[0,True],[True,2],[0,-2],[1,2,3],[1,2**24]):
    rejects(m.check_part,t(seq),1,0,2)
for x in [dict(t([0,1]),extra=2),dict(t([0,1]),run=False),dict(t([0,1]),run=3),
          dict(t([0,1]),first=1),dict(t([0,1]),first=False),dict(t([0,1]),data=[]),
          dict(t([0,1]),data=[[[0,1]]*7]),dict(t([0,1]),data=[[[0,1]]*7+[[1,1]]])]:
    rejects(m.check_part,x,1,0,2)
doc,idx=m.open_run()
def check(index):next(m.expand(doc['runs'],index))
rejects(check,idx[:-1])
for change in [dict(parts=['../else.json.gz']),dict(parts=[]),dict(sha256='0'*64),dict(run=False),
               dict(run=1),dict(parts=idx[0]['parts']*2),dict(parts=idx[-1]['parts'])]:
    bad=copy.deepcopy(idx);bad[0].update(change)
    rejects(check,bad)
eq(g.histogram([[],[]],0,6),[6,0,0])
eq(g.histogram([[(1,7)],[(2,5)]],0,8),[2,3,3])
eq(g.histogram([[(1,3),(3,5)],[(3,5)]],2,4),[0,1,1])
eq(g.histogram([[(0,5)],[(5,10)]],0,10),[0,10,0])
rejects(g.histogram,[[(1,8),(7,9)]],0,10)
rejects(g.histogram,[[(1,1)]],0,10)
rejects(g.histogram,[[]],10,10)
rng=random.Random(713)
for _ in range(240):
    groups=[]
    for i in range(8):
        xs=sorted(rng.sample(range(32),rng.randrange(1,6)*2))
        groups.append(list(zip(xs[::2],xs[1::2])))
    bins=[0]*9
    for t0 in range(4,27):
        bins[sum(a<=t0<b for s in groups for a,b in s)]+=1
    eq(g.histogram(groups,4,27),bins)
def at(seq,left=0,right=100):return g.interior([seq],1,left,right,10)
eq(at([0,15,101]),(1,0,0,0,0,0,1,0))
eq(at([0,16,101]),(0,0,0,0,0,0,0,0))
eq(at([0,25,40,100]),(1,0,1,1,1,1,1,25))
eq(at([0,25,40,101],0,101),(1,0,0,1,1,0,1,25))
eq(at([0,26,41,101],0,101),(1,0,1,1,1,1,1,26))
eq(at([0,25,75,100]),(0,0,0,0,1,1,0,0))
eq(at([0,50,100]),(0,0,0,0,1,0,0,0))
eq(at([0,10,20,30,100]),(1,1,0,1,1,0,3,20))
eq(at([0,85,100]),(1,0,0,0,0,0,1,0))
eq(g.interior([[0,30,40,100],[0,100]],0,0,100,10),(0,0,0,0,0,0,0,0))
eq(g.interior([[0,30,40,100]]*2,3,0,100,10),(1,0,1,1,1,1,2,30))
eq(g.pool(1000,[1,1]),1)
rejects(g.pool,0,[1,1])
rejects(g.pool,1000,[0,1])
rejects(g.reduction,1000,[(0,4)])
rejects(g.reduction,1000,[(1,-1)])
rejects(g.passes,1000,[(1,1)],1000001)
eq(g.reduction(3352000,[(1,1)]),10**6)
eq(g.reduction(3351999,[(1,0)]),None)
eq(g.reduction(3352000,[(1,0)]),0)
eq(g.reduction(2*3352000,[(1,2)]),500000)
eq(g.reduction(2*3352000,[(1,3)]*17),666667)
eq(g.reduction(3352000,[(1,0)]*3),0)
eq(g.passes(3352000,[(1,0)]*3,0),True)
eq(g.passes(3352000,[(1,1)]*3,999999),False)
d=g.duration([line([0,10,30,40])]*8,20)
eq(d['group_ns'],[160]+[0]*7+[160])
eq(d['group_ns'],d['regrouped_ns'])
eq(d['long_warp_ns'],1280)
z=g.erase([line([0,10,30,40])],20,3352000*30)
eq(z['min_uniform_ppm'],500000)
rejects(g.erase,[line([0,40])],20,1000)
raw,res=m.profiled()
out=g.budget(raw,res)
eq(sum(v['metrics']['sm__issue_active.sum']%1!=0 for v in out['occupancy']),14)
for phase,i,val in [('occupancy',2,0),('occupancy',5,10**13),('occupancy',4,23.25),
                     ('tensor',0,1),('tensor',3,29),('tensor',2,True),('tensor',2,77.5)]:
    changed=copy.deepcopy(raw)
    changed['ranges'][phase]['raw'][0]['counters'][i]=val
    rejects(g.budget,changed,res)
for phase in ['tensor','occupancy']:
    changed=copy.deepcopy(raw)
    changed['ranges'][phase]['passes']=2
    rejects(g.budget,changed,res)
    changed=copy.deepcopy(raw)
    changed['ranges'][phase]['raw'].reverse()
    rejects(g.budget,changed,res)
print('PASS checks',n)
