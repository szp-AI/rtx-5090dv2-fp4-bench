"""Read the public R38 sparse FP4 time fields. No private inputs or device mode."""
from hashlib import sha256
import json
from math import gcd
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def describe(values):
    need(all(type(x) is int and x >= 0 for x in values), 'integer timestamps')
    return [len(values),gcd(*values),sum(x%100!=0 for x in values)]


def audit(root, source):
    paths = [source/'r38-timing',source/'occupancy']
    need(sha256((paths[0]/'timing.py').read_bytes()).hexdigest() ==
         'def14aac170eedc4ea0a383e8bc08c2cfcec6358c1ea5c90b84747a2784b4bda','timing source')
    sys.path[:0] = list(map(str,paths))
    import timing as t
    import event_grid as g
    old, pairs = t.upstream(root)
    doc = t.unpack(root/t.F/'holdout01.json.gz')
    result = t.front_audit(doc,old)
    p0 = t.pair_audit(root,pairs)
    t.check(result,p0,t.sensitivity(doc,result['groups']),root)
    host, events, panels = [], [], []
    for w in doc['rows']:
        if w['kind']=='fp4':
            data = w['timed']
            host.extend([w['start_ns'],w['end_ns'],data['wall_ns']])
            for a,b,c,*_ in data['batches']:
                host.extend([a,b])
                events.append(c)
    for folder,stage in [('batch01','steady'),('batch03','confirm')]:
        batches = t.unpack(root/t.P/folder/('sparse-'+stage+'.json.gz'))
        for w in batches['rows']:
            panels.extend(w['batch_end_ns'])
            panels.extend(t for t,_ in w['telemetry'])
            panels.append(w['wall_ns'])
    stats = list(map(describe,(host,panels,events)))
    check = subprocess.check_output(['node',HERE/'archive_ticks.cjs',root], timeout=30)
    need(stats==json.loads(check),'archived time fields')
    # Perturbations below are arithmetic checks of the encoding only.
    shifts = (0,-1,1,100,1_000_000)
    g.independent([x+s for s in shifts for x in events])
    ok = [sum(g.possible(x+s) for x in events) for s in shifts]
    return dict(device_run=False,qualification=None,host_frontier=stats[0],
                host_panels=stats[1],event_frontier=stats[2],
                event_shifts_ns=shifts,event_representable_counts=ok)


if __name__=='__main__':
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('r38',type=Path)
    ap.add_argument('--source',type=Path,default=HERE.parent)
    a = ap.parse_args()
    print(json.dumps(audit(a.r38.resolve(),a.source.resolve())))
