"""CPU-only regressions. No local receipts are loaded."""
import argparse
from itertools import combinations, product
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bridge
import carry
from test_carry import BASE, EXTRA, carry_ns, check, fixture


def must_reject(root, doc, folder, simulation):
    try:
        carry.diagnose(root, doc, occupancy=folder, simulation=simulation)
    except ValueError:
        return
    raise AssertionError('invalid record accepted')


def test_replay(folder):
    root = folder.parent
    plan, doc = fixture(carry_ns, folder, root)
    result = carry.diagnose(root, doc, occupancy=folder, simulation=True)
    check(result['qualification'] is None and result['sensitive'] and
          result['simulation'] and result['comparisons'] == 960, 'report')
    for layer, weight in zip(result['layers'], (20,0,12,0,12,0,12,0), strict=True):
        if layer['pair']:
            check(not weight and not layer['alerts'] and layer['raw_signs']==[0]*4, 'control')
        else:
            alerts = [[4,8,weight,['wall_ns','event_ns','inner_ns']]]
            check(layer['raw_signs']==[1]*4 and layer['alerts']==alerts and
                  layer['lag4_8_signs']==[0,0,0,1], 'history sensitivity')
    must_reject(root, doc, folder, False)
    doc['rows'][-1]['shared_bytes'] += 1024
    must_reject(root, doc, folder, True)
    for increment in (EXTRA,0):
        durations = [BASE + increment * (r[-1]==29) for r in plan]
        _, d = fixture(durations, folder, root)
        report = carry.diagnose(root, d, occupancy=folder, simulation=True)
        check(not report['sensitive'], 'spurious alert')
        for layer in report['layers']:
            sign = int(increment>0 and layer['pair']==0)
            check(layer['raw_signs']==[sign]*4, 'current-only direction')
    return plan


def test_order(folder, old):
    summary = bridge.check(folder)
    check(summary == json.loads((HERE/'overlap.json').read_bytes()), 'static summary')
    plan = list(bridge.proposal())
    idx = list(combinations(range(1,17),2)).index((5,16))
    for order, bounds in ((old,(42,52)),(plan,(27,31))):
        values = [bridge.layer(order,*k)[1][idx] for k in product((3,4),range(2),range(2))]
        check((min(values),max(values)) == bounds, 'loss of support')
    for pos in (0,6,1285):
        damaged = [list(v) for v in plan]
        damaged[pos][-1] = 14 if damaged[pos][-1] != 14 else 0
        p = subprocess.run(['node',HERE/'bridge_check.cjs'],input=json.dumps(damaged).encode(),
                           capture_output=True,timeout=30)
        check(p.returncode==1 and b'Invalid bridge schedule.' in p.stderr, 'damaged order')


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    cli.add_argument('--occupancy-dir',type=Path,default=HERE)
    directory = cli.parse_args().occupancy_dir.resolve()
    test_order(directory,test_replay(directory))
    print('OK. Synthetic sensitivity, two controls, record rejection and static order checks.')
