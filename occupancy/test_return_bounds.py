"""Two original c8x64 orders, full CPU-only replays and independent bounds."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import return_bounds as bounds
from return_bounds import need


def run(root):
    sys.path[:0]=[str(root/'r38-timing'),str(root/'occupancy')]
    import test_return_scope as sim
    plan = sim.t.checks(root)
    def refused(fn):
        try:
            fn()
        except ValueError:
            return
        raise AssertionError('expected rejection')
    for profile in (sim.t.ORIGINAL,sim.t.BALANCED):
        doc = sim.fixture(root,profile)
        # Use grid-aligned synthetic sensor readings too. The earlier fixture
        # has a 120 ns offset in its second energy read, unsuitable at 10 MHz.
        for sample in doc['samples']:
            sample['e1_ns'] = sample['start_ns']+200
        doc.pop('assessment')
        doc['assessment'] = sim.t.verify(plan,doc,simulation=True)
        def check(d,hz=10_000_000,synthetic=True):
            return bounds.review(root,d,hz=hz,simulation=synthetic,
                                 occupancy=root/'occupancy')['groups']
        strong = sim.fixture(root,profile,penalty_ns=5_000_000)
        need(all(g['strict_order_robust'] and g['checked_range_ns'][1]<0
                 for g in check(strong,hz=None)),'strong effect lost')
        original = check(doc)
        refused(lambda:check(doc,synthetic=False))
        refused(lambda:check(doc,hz=3_000_000))
        compressed = sim.compress(doc,tail_ns=1)
        refused(lambda:check(compressed))
        need(all(g['both_signs'] for g in check(compressed,hz=None)),'integer grid')
        for ns in (100,1_500_000):
            changed = sim.compress(doc,tail_ns=ns)
            alt = check(changed)
            for x,y in zip(original,alt,strict=True):
                need(x['checked_delta_ns']<0<y['checked_delta_ns'] and
                     x['entry_to_next_delta_ns']<0 and x['both_signs'],'reversal')
                need(dict(y,checked_delta_ns=x['checked_delta_ns'])==x,'bounds changed')
        for edge in (0,1):
            extreme = deepcopy(doc)
            for i,row in enumerate(extreme['rows']):
                if row['phase']=='score':
                    lo,hi = sim.limits(doc,i)
                    if i+1==len(extreme['rows']):
                        hi -= 99
                    row['checked_ns'] = (lo+99,hi)[edge ^ int(row['shared_bytes']==14*1024)]
            for x,y in zip(original,check(extreme),strict=True):
                need(x['checked_range_ns'][edge]==y['checked_delta_ns'],'extreme not attained')
        for k in ('e0_ns','e1_ns'):
            bad = deepcopy(doc)
            bad['samples'][0][k]+=1
            refused(lambda:bounds.grid(bad,10_000_000))
        rows = bounds.projection(doc,100)
        for field,change in ((2,100),(3,1),(4,-4_000_000),(5,100)):
            altered=deepcopy(rows)
            altered[7][field]+=change
            p=subprocess.run(['node',HERE/'return_check.cjs'],capture_output=True,timeout=30,
                             input=json.dumps(dict(tick=100,rows=altered)).encode())
            need(p.returncode==1 and b'return_check:' in p.stderr,'Node negative control')
        print(profile,'eight intervals attained, gap and grid tests passed')


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path,nargs='?',default=HERE.parent)
    run(cli.parse_args().root.resolve())
