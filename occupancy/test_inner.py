"""CPU-only synthetic c8x64 nested-clock regressions.

python -I -B test_inner.py RELEASE [--node]
Use --occupancy DIR --baseline to reproduce the original diagnostic.
"""
import argparse
import json
from pathlib import Path
import struct
import sys


HERE = Path(__file__).resolve().parent
OLD = '90739eff8ec55fe8bb2ee8350700e745a078eba8333d8f0bc7b6d099f930639c'
# Per-shot (wall and event ns, nested host ns) for [14 KiB, 29 KiB].
# The 0 KiB control always has the same clocks as 14 KiB.
CASES = {
    'flat': ((30_000_000,29_900_000),(30_000_000,29_900_000)),
    'outer_only': ((30_000_000,29_900_000),(32_000_000,29_900_000)),
    'tracked': ((30_000_000,29_700_000),(32_000_000,31_680_000)),
    'small_reverse': ((30_000_000,29_900_000),(30_030_000,29_870_000)),
    'one_ns': ((30_000_000,1),(32_000_000,1)),
    'fixed_outside': ((30_000_000,29_900_000),(32_000_000,31_900_000)),
}


def need(ok, message):
    if not ok:
        raise AssertionError(message)


def fixture(t, helper, history, locked, plan, case):
    rows = history.example(plan,(0,29))
    for i,row in enumerate(rows):
        arm = int(row['shared_bytes'] == 29*1024)
        wall,inner = CASES[case][arm]
        rows[i] = dict(helper.replace_time(row,wall,wall),inner_ns=inner)
    doc = helper.simulated_record(locked,rows)
    doc.update(t.header(locked,t.BALANCED))
    need(len(doc['rows']) == 1286 and len(doc['checkpoints']) == 2587,'batch count')
    return doc


def expected(case, column, pair):
    # Each rotation has eight rows per arm. No support helper is used to
    # compute signs, omissions or totals in this independent oracle.
    def duration(arm):
        if column == 3:
            # The 30.03 ms event is a binary32 value before ns rounding.
            value, = struct.unpack('<f',struct.pack('<f',arm[0]/1_000_000))
            return round(value*1_000_000)
        return arm[column] if column<2 else arm[0]-arm[1]
    a,b = map(duration,CASES[case])
    if pair != 'pair0':
        b = a
    sign = (b>a)-(b<a)
    return dict(ns=[64*a,64*b],delta8_ns=[8*(b-a)]*8,direction=sign,
                omit8=[sign]*8,unstable=(a==b))


def outer(report,case,baseline):
    need(report['simulation'] is True and report['diagnostic'] is True,'simulation')
    layers = report['timing']
    need([(x['index'],x['side']) for x in layers]==[(3,0),(3,1),(4,0),(4,1)], 'layers')
    for item in layers:
        for pair in ('pair0','pair1','repeat14'):
            for column,timer in [(0,'wall_ns'),(3,'event_ns')]:
                need(item[timer][pair] == expected(case,column,pair),timer+' '+case)
        if case != 'flat':
            need(item['included_ns']['pair0']['direction'] == 1,'including checks')
            if baseline:
                need(item['denominator_conflict']['pair0'] is False,'old direction')


def diagnostics(report,case):
    # A one-nanosecond inner interval also appears in the three layout rows.
    # Only warmup, lead-ins and scores are full length.
    short = list(range(3,1286)) if case == 'one_ns' else []
    need(report['brief_inner_rows'] == short,'full-length short rows')
    for item in report['timing']:
        for pair in ('pair0','pair1','repeat14'):
            for column,timer in [(1,'inner_ns'),(2,'outside_ns')]:
                need(item[timer][pair] == expected(case,column,pair),timer+' '+case)
            alert = pair=='pair0' and case in ('outer_only','small_reverse','one_ns')
            need(item['inner_alert'][pair] is alert,'inner direction '+case)
            # Including readback can change direction even on flat traces.
            # The residual is intentionally excluded from this comparison.
            signs = {expected(case,k,pair)['direction'] for k in (0,1,3)}
            signs.add(item['included_ns'][pair]['direction'])
            need(item['denominator_conflict'][pair] is (len(signs)>1),'clock directions')


def mixed_directions(t,helper,history,locked,plan):
    # The outer clocks oppose each other for pair 0. For pair 1, only
    # 14 KiB incurs the same extra delay on both outer clocks. This makes
    # the repeated 14 KiB contrast point in the opposite direction.
    rows = history.example(plan,(0,29))
    for i,row in enumerate(rows):
        wall = event = 30_000_000
        if row['shared_bytes'] == 29*1024:
            wall += 30_000
            event -= 30_000
        elif row['shared_bytes'] == 14*1024 and row['pair'] == 1:
            wall = event = 30_030_000
        rows[i] = dict(helper.replace_time(row,wall,event),inner_ns=29_900_000)
    doc = helper.simulated_record(locked,rows)
    doc.update(t.header(locked,t.BALANCED))
    doc['assessment'] = t.verify(locked,doc,simulation=True)
    return doc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('release',type=Path)
    parser.add_argument('--occupancy',type=Path,default=HERE)
    parser.add_argument('--baseline',action='store_true')
    parser.add_argument('--node',action='store_true')
    args = parser.parse_args()
    folder = args.occupancy.resolve()
    sys.path.insert(0,str(folder))
    import history
    import residency as t
    import support
    import test_residency as helper
    root = args.release.resolve()
    locked = t.checks(root)
    plan,n = t.trial_plan(t.BALANCED)
    need(n==1024 and Path(t.__file__).resolve()==folder/'residency.py','source selection')
    need(t.digest(folder/'residency.py') == OLD,'original screen source')
    schedule_only = support.analyze()
    if not args.baseline:
        need(schedule_only['brief_inner_rows'] is None,'missing rows')
    if args.node:
        support.verify_node(schedule_only,None)
    for case in CASES:
        doc = fixture(t,helper,history,locked,plan,case)
        doc['assessment'] = t.verify(locked,doc,simulation=True)
        restored = json.loads(json.dumps(doc,allow_nan=False))
        verdict = t.verify(locked,restored,simulation=True)
        need(verdict['qualification'] is False and verdict['simulation'] is True,'scope')
        need(verdict['status']=='SCREEN_ONLY' and not verdict['issues'],'old screen')
        report = support.analyze(root,restored,simulation=True)
        outer(report,case,args.baseline)
        if not args.baseline:
            diagnostics(report,case)
        if args.node:
            support.verify_node(report,restored)
        print(case,verdict['status'])
    doc = mixed_directions(t,helper,history,locked,plan)
    cross = support.analyze(root,doc,simulation=True)
    for layer in cross['timing']:
        for key,a,b in [('pair0',1,-1),('pair1',-1,-1),('repeat14',1,1)]:
            need(layer['wall_ns'][key]['direction']==a and
                 layer['event_ns'][key]['direction']==b,'outer sign control')
            if not args.baseline:
                need(layer['inner_ns'][key]['direction']==0 and
                     layer['inner_alert'][key] is (a==b),'mixed clock alert')
    if args.node:
        support.verify_node(cross,doc)
    # A valid previously supported source retains its original assessment.
    # Change nested durations only on the layout and unscored warmup rows.
    doc = fixture(t,helper,history,locked,plan,'flat')
    doc['code'] = t.PRE_GUARD
    doc['assessment'] = t.verify(locked,doc,simulation=True)
    for row in doc['rows'][:3]:
        row['inner_ns'] = 1
    doc['rows'][3]['inner_ns'] = 999_999
    doc['rows'][4]['inner_ns'] = 1_000_000
    old = support.analyze(root,doc,simulation=True)
    if not args.baseline:
        need(old['brief_inner_rows'] == [3],'layout exemption or one-millisecond boundary')
    if args.node:
        support.verify_node(old,doc)
    print('Seven synthetic screens, schedule only and historical source compatibility checked.')


if __name__=='__main__':
    need(sys.flags.isolated and sys.dont_write_bytecode,'use python -I -B')
    main()
