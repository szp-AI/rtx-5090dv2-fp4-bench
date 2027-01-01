"""Exercise all 54 serial graphs and reject individual argument changes at every node. Host only."""
from pathlib import Path
from contextlib import ExitStack
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan136 as p,graph136 as d
from model136 import Driver,packs
from graph136 import need,P,S,U
def fail(f,*args):
    try:f(*args)
    except ValueError:return 1
    raise AssertionError('accepted invalid state')
def positive(v):
    m=Driver()
    raw=packs(v['index'],v['graph'])
    original=d.validate(raw)
    with ExitStack() as st:
        exe=d.Graph(st,m,m.stream,m.kernel,raw)
        n=fail(exe.launch)
        exe.upload()
        n+=fail(exe.upload)
        exe.launch();exe.launch()
        need(exe.n==v['nodes']==len(m.nodes) and len(m.edges)==v['edges'],'sizes')
        need(d.validate([ (m.rows[h][2],m.rows[h][1]) for h in m.nodes ])==original,'all parameters')
        need([list(t[3:]) for t in original]==v['sequence'] and m.count==2,'round and resume list')
        need(list(exe.stamps)==sorted(exe.stamps),'creation clock')
    n+=fail(exe.launch)
    m.verify()
    need(m.closed==['exec','graph'],'close')
    return n
def negative(raw,mode,pos=0):
    m=Driver(mode,pos)
    def attempt():
        with ExitStack() as st:
            s=d.Graph(st,m,m.stream,m.kernel,raw)
            s.upload();s.launch()
    n=fail(attempt)
    m.verify()
    need(not m.count,'no bad launches')
    return n
def tests():
    plan=p.verify()
    counts=dict(position=0,arguments=0,edges=0,lifetime=0,allocation=0,contents=0,rows=0)
    for v in plan['cases']:
        counts['lifetime']+=positive(v)
        raw=packs(v['index'],v['graph'])
        for j in range(v['nodes']):
            counts['position']+=negative(raw,'disabled',j)
            for k in range(5):counts['arguments']+=negative(raw,'arg'+str(k),j)
            if j:counts['edges']+=negative(raw,'edge',j-1)
        counts['rows']+=1
    for k in ('cuFuncGetParamInfo cuGraphCreate cuGraphAddKernelNode_v2 cuGraphGetNodes cuGraphGetEdges_v2 '+
              'cuGraphNodeGetType cuGraphKernelNodeGetParams_v2 cuGraphInstantiateWithFlags cuGraphExecGetFlags '+
              'cuGraphNodeGetEnabled cuGraphUpload cuGraphLaunch').split():
        counts['allocation']+=negative(raw,k)
    for k in 'width nodes different edges type null extra func block grid memory flags'.split():
        counts['contents']+=negative(raw,k)
    for j in (0,1,2,3,4):
        q=packs(7,'g31')
        q[-1][0][j].value^=1
        counts['contents']+=fail(d.validate,q)
    q=packs(8,'g24')
    q[0][1][3]=q[-1][1][3]
    counts['contents']+=fail(d.validate,q)
    need(counts==dict(position=1350,arguments=6750,edges=1296,lifetime=162,allocation=12,contents=18,rows=54),'all tests')
    return counts
if __name__=='__main__':print('CPU recorder',tests())
