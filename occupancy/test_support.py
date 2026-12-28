"""CPU-only support replay and optional independent Node comparison.

python -I -B test_support.py RELEASE [--node]
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import history
import residency as t
import support
from test_residency import rejects, replace_time, simulated_record


def identical(a, b, key='result'):
    # A Boolean is not an integer flag, even though True == 1 in Python.
    assert type(a) is type(b), key
    if isinstance(a, dict):
        assert a.keys() == b.keys(), key
        return sum(identical(v, b[k], key+'.'+k) for k, v in a.items())
    if isinstance(a, list):
        assert len(a) == len(b), key
        return sum(identical(v, b[j], f'{key}[{j}]') for j, v in enumerate(a))
    assert a == b, key
    return int(type(a) is int)


def compare_node(plan, rows, expected):
    payload = dict(plan=plan, rows=rows, simulation=rows is not None)
    command = ['node', str(HERE/'support_check.cjs')]
    proc = subprocess.run(command, input=json.dumps(payload).encode('ascii'),
                          capture_output=True, timeout=30)
    assert proc.returncode == 0, 'support_check.cjs failed'
    return identical(expected, json.loads(proc.stdout))


def structure(report):
    assert report['diagnostic'] is True and report['simulation'] is False
    assert report['launches'] == 1286 and report['timing'] is None
    layers = report['layers']
    assert len(layers) == 8
    short = [32,16,8,4,1,1,1,1,0,0,0,0]
    extended = [32,16,8,4,0,0,0,0,1,1,1,1]
    for j, row in enumerate(layers):
        assert (row['index'], row['side'], row['pair']) == (3+j//4, (j//2)%2, j%2)
        assert row['kib'] == [14, 29 if j%2 == 0 else 0]
        assert row['run'] == [short if j in (3,4) else extended, short]
        assert row['lag8'] == dict(prior=[20,12,16,15,15,16,12,20][j],
                                  prior_position=[4,8,8,9,7,8,8,4][j])


def fixture(reference, plan, variant):
    # No scored row in either pair has the preceding word (0,29).
    rows = history.example(plan, (0,29))
    for i, row in enumerate(rows):
        kib = row['shared_bytes']//1024
        rotation, pair = row['rotation'], row['pair']
        wall = event = 30_000_000
        if variant == 'influential':
            # Only rotation zero favors 14 over 29. The repeated 14 KiB
            # baseline also costs 2 us more in pair 1, independently.
            wall += {0:-4000, 14:0, 29:100000 if rotation == 0 else -12000}[kib]
            if kib == 14 and pair == 1:
                wall += 2000
            event = wall
        elif variant == 'clocks':
            # Distinguish input, direction and timer. Opposing small effects
            # here are below the original screen's disagreement threshold.
            tick = 1000 * (1 + row['index'] + 2*row['side'] + rotation)
            wall += 2*tick if kib == 29 else tick
            event -= tick if kib == 29 else 0
        rows[i] = replace_time(row, wall, event)
    doc = simulated_record(reference, rows)
    doc.update(t.header(reference, t.BALANCED))
    doc['assessment'] = t.verify(reference, doc, simulation=True)
    assert doc['assessment']['status'] == 'SCREEN_ONLY'
    return doc


def timing(variant, report):
    assert report['diagnostic'] is True and report['simulation'] is True
    assert len(report['timing']) == 4
    for n, item in enumerate(report['timing']):
        assert (item['index'], item['side']) == (3+n//2,n%2)
        x = item['wall_ns']
        if variant == 'equal':
            for timer in ('wall_ns','event_ns'):
                for c in item[timer].values():
                    assert c == dict(ns=[1_920_000_000]*2, delta8_ns=[0]*8,
                                     direction=0, omit8=[0]*8, unstable=True)
        elif variant == 'influential':
            assert x['pair0'] == dict(ns=[1_920_000_000,1_920_128_000],
                                      delta8_ns=[800000]+[-96000]*7,
                                      direction=1, omit8=[-1]+[1]*7, unstable=True)
            assert x['pair1']['delta8_ns'] == [-48000]*8
            assert x['pair1']['direction'] == -1 and not x['pair1']['unstable']
            assert x['repeat14'] == dict(ns=[1_920_000_000,1_920_128_000],
                                         delta8_ns=[16000]*8, direction=1,
                                         omit8=[1]*8, unstable=False)
        else:
            assert x['pair0']['direction'] == 1
            assert item['event_ns']['pair0']['direction'] == -1
            assert item['denominator_conflict']['pair0'] is True
        for name in ('pair0','pair1','repeat14'):
            y = item['included_ns'][name]
            assert all(a > b for a,b in zip(y['ns'],x[name]['ns']))
            assert sum(y['delta8_ns']) == y['ns'][1]-y['ns'][0]


def main():
    if not (__debug__ and sys.flags.isolated and sys.dont_write_bytecode):
        raise RuntimeError('use python -I -B with assertions enabled')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('--node', action='store_true')
    args = parser.parse_args()
    root = args.root.resolve()
    plan, reference = list(t.turns()), t.checks(root)
    base = support.analyze()
    structure(base)
    compared = compare_node(plan, None, base) if args.node else 0
    for variant in ('equal', 'influential', 'clocks'):
        doc = fixture(reference, plan, variant)
        report = support.analyze(root, doc, simulation=True)
        identical(base['layers'], report['layers'])
        timing(variant, report)
        if args.node:
            support.verify_node(report, doc)
            compared += compare_node(plan, doc['rows'], report)
    rejects(lambda: support.analyze(root, doc), 'simulation marker')
    for changed in (dict(doc, profile=t.ORIGINAL), dict(doc, rows=doc['rows'][:-1]),
                    dict(doc, assessment={}), dict(doc, simulation=False)):
        rejects(lambda: support.analyze(root, changed, simulation=True))
    # A replay can be structurally complete yet inconclusive. It must not
    # turn into a fresh set of directions through this diagnostic.
    suspect = dict(doc, rows=doc['rows'][:-1]+[dict(doc['rows'][-1], raw_event_ms=1.0)])
    suspect.pop('assessment')
    suspect['assessment'] = t.verify(reference, suspect, simulation=True)
    assert suspect['assessment']['status'] == 'INCONCLUSIVE'
    rejects(lambda: support.analyze(root, suspect, simulation=True), 'unusable screen')
    print('Schedule, three synthetic receipts, five invalid replays and one inconclusive screen checked.')
    if args.node:
        print(f'Node agreed on every field including {compared} integer values.')


if __name__ == '__main__':
    main()
