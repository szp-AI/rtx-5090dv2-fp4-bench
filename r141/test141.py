"""Offline mutation checks. All alterations are transient and rejected."""
from pathlib import Path
import sys,random
sys.path.insert(0,str(Path(__file__).resolve().parent))
import aligned141 as a
from aligned141 import need,NS
def tests(folder):
    d,h=a.load(folder)
    z=a.analyze(d)
    errors=0
    def change(cell,j,v):
        nonlocal errors
        old=cell[j]
        try:
            cell[j]=v
            try:a.check(d)
            except (ValueError,AssertionError):errors+=1
            else:raise AssertionError('undetected parameter')
        finally:cell[j]=old
    change(d,'share',str(2**53+1))
    change(d,'steps',[[10000000,5000000]])
    change(d,'steps',[[60000000,59000000],[56000000,56000000]])
    change(d,'version','2.23.0')
    change(d,'status',d['status'][1:])
    ps=d['energy']
    for i in [0,1,len(ps)//2,-2,-1]:
        r=ps[i]
        for k,v in [(0,-1),(1,r[2]+1),(2,r[3]+1),(3,r[1]-1),(4,r[4]+NS),(5,-1),
                    (6,410000),(7,410000),(8,-1),(9,0),(10,-1),(11,101),(12,-1),(13,-1),(14,-1)]:
            change(r,k,v)
    r=d['events'][3]
    change(r,1,5);change(r,0,d['events'][2][0]-1)
    change(d['jobs'][0],1,len(d['events'])+1)
    for v in [d['tables'][0],d['tables'][len(d['tables'])//2],d['tables'][-1]]:
        change(v,1,-1);change(v,2,v[2]+1);change(v,3,-1)
    ok=[r for r in d['status'] if r[4]]
    for r in (ok[0],ok[len(ok)//2],ok[-1]):
        for k,v in [(0,-1),(1,r[2]+1),(2,r[1]-1),(3,r[3]+NS),(4,0),(5,-1),(6,r[6]+100),(7,-1),
                    (8,-1),(9,0),(10,3000),(11,180),(12,101),(13,-1),(14,-1),(15,-1),(16,2)]:
            change(r,k,v)
    need(a.analyze(d)==z and errors==143,'scope')
    clock=a.Clocks([[40*10**7,39*10**7],[44*10**7,46*10**7]],100)
    need(clock.positions(40)==(40*NS,41*NS) and clock.cut(100)==99*NS,'clock model')
    for t in (39,40,45):
        try:clock.cut(t)
        except ValueError:pass
        else:raise AssertionError('ambiguous or absent time')
    rng=random.Random(141)
    for _ in range(250):
        spans=[sorted([rng.randrange(60),rng.randrange(60)]) for i in range(rng.randrange(35))]
        truth={x for start,stop in spans for x in range(start,stop)}
        group=a.join(spans)
        need(a.intersect(group,0,60)==len(truth) and
             all(a.intersect(group,v,v+1)==int(v in truth) for v in range(60)),'time union')
    print('Rejected',errors,'changes and three clock endpoints. Checked 250 unions.')
if __name__=='__main__':tests(a.HERE)
