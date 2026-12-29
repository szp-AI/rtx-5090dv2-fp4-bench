"""Synthetic checks of slot confounding, drift and refusal of partial screens."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import repeat78 as audit
import test_residency as fake
from tempfile import TemporaryDirectory
import json
import gzip

t = audit.main


def check(ok):
    if not ok:
        raise AssertionError('test failed')


def test(source, root):
    steps,_ = t.trial_plan(t.BALANCED)
    # Pure slot delay and pure lag-two delay are identical on this R78 order.
    from itertools import permutations
    for p in permutations(range(4)):
        q = [p[(k+x)%4] for k in range(4) for x in (0,1,3,2)]
        check([j for j in range(2,16) if q[j]==q[j-2]]==[5,9,13])
    for kind, expected in [('slot',[0,0]),('lag2',[8,8]),('linear',[0,1280])]:
        values=[]
        for i,step in enumerate(steps):
            effect = dict(slot=int((i-10)%20 in (5,9,13)),
                          lag2=int(steps[i-2][-1]==29),linear=i)[kind]
            values.append([30_000_000+effect]*3)
        b = audit.run(source,values)['balanced']
        check(all(b[str(j)][3]==[x]*3 for j,x in enumerate(expected)))
    plan=t.checks(root)
    rows=[]
    for i,(phase,x,side,pair,rot,pos,kib) in enumerate(steps):
        rows.append(dict(phase=phase,index=x,side=side,pair=pair,rotation=rot,position=pos,
                         shared_bytes=kib*1024,tag=t.NAME,words=t.WORDS,count=1,
                         errors=0,boundaries=True,wall_ns=31_000_000,inner_ns=30_999_000,
                         event_ns=31_000_000,raw_event_ms=31.0))
    doc=fake.simulated_record(plan,rows)
    doc.update(t.header(plan,t.BALANCED))
    check(t.verify(plan,doc,simulation=True)['status']=='SCREEN_ONLY')
    with TemporaryDirectory() as tmp:
        path=Path(tmp)/'sample.gz'
        path.write_bytes(gzip.compress(json.dumps(doc).encode()))
        fake.rejects(lambda:audit.sealed(root,path))
    for changes in [dict(complete=False),dict(rows=doc['rows'][:-1]),
                    dict(capacity_blocks=[6,6,6]),dict(checkpoints=[])]:
        fake.rejects(lambda:t.verify(plan,dict(doc,**changes),simulation=True))
    print('24 orderings, 3 synthetic effects, complete synthetic replay and 5 rejections')


if __name__=='__main__':
    test(*map(Path,sys.argv[1:]))
