"""Synthetic event checks including exact thresholds, ties and reversed cycle order."""
from pathlib import Path
import sys,random,json,copy
sys.path.insert(0,str(Path(__file__).resolve().parent))
import marker_order as m

def fixtures():
    cases=[]
    def example(groups):
        s=m.blank()
        m.add(s,[row for group in groups for row in group],len(groups[0]))
        cases.append(dict(blocks=groups,answer=s))
        return s
    def pair(d):
        base=[0,0,64,96,0,1,220,231]
        later=[0,32,96+d,128+d,0,12,240+d,260+d]
        return [base,later]
    for i,t in enumerate(m.LIMITS):
        g=example([pair(t)])
        assert g['exit'][i]==0
        assert g['affected_batches']==int(t>32)
        assert example([pair(t+32)])['exit'][i]==1
    u=pair(320)
    w=list(u[1]);w[6:]=[201,216]
    other=copy.deepcopy(u[0])
    q=example([[u[0],u[1],w,other]])
    assert q['flagged']==1 and q['same_sign']==0 and q['cycles_at_max']==-30
    inverted=[[0,0,32,32,0,1,120,140],[96,96,224,224,70,80,300,300]]
    q=example([inverted])
    assert q['entry'][1]==q['exit'][1]==q['flagged']==q['same_sign']==1
    rng=random.Random(7512)
    for w in (2,4):
        for _ in range(80):
            groups=[]
            for j in range(rng.randint(1,4)):
                g=[]
                for k in range(w):
                    u=rng.randrange(0,5)*32
                    v=u+rng.randrange(0,5)*32
                    t=v+rng.randrange(1,2500)*32
                    x=t+rng.randrange(0,25)*32
                    a,b,c,d=sorted(rng.sample(range(10000),4))
                    g.append([u,v,t,x,0 if not k else a,b,c,d])
                groups.append(g)
            example(groups)
    return cases
def invalid():
    doc=m.read(m.here/'marker_order.json')
    def fails(fn):
        try:fn()
        except ValueError:return
        raise AssertionError('invalid accepted')
    for k in m.LABELS:
        for key in ['blocks','affected_batches','max_exit_ns','flagged']:
            u=copy.deepcopy(doc)
            u['hist']['scored'][k][key]+=1
            v=u['hist']['scored'][k]
            if key=='flagged':v['flagged']=0
            fails(lambda:m.verify(u))
    for k in m.MODES:
        u=copy.deepcopy(doc);u['estimates'][k]['wall_ns']+=1
        fails(lambda:m.verify(u))
    for r in ([0,32,31,64,0,3,4,4],[0,0,96,64,0,1,2,3],[0,32,64,96,0,1,1,2],[0,31,64,64,0,1,2,3]):
        fails(lambda:m.add(m.blank(),[r,r],2))
if __name__=='__main__':
    cases=fixtures()
    invalid()
    print(json.dumps(cases) if '--fixtures' in sys.argv else f'{len(cases)} timing cases and 23 invalid inputs passed')
