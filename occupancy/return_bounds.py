"""Sensitivity of the original c8x64 screens to check completion timestamps.

No device mode. The optional --host-hz is a documented assumption about
the producer's counter. Never infer its value from a later replay host.
"""
import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
RESIDENCY = '90739eff8ec55fe8bb2ee8350700e745a078eba8333d8f0bc7b6d099f930639c'


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def host_stamps(doc):
    # Only readings and differences of the R61 host perf_counter_ns.
    # CUDA binary32 milliseconds have a different representation.
    yield doc['end_ns']
    for row in doc['rows']:
        for k in ('include_start','begin_ns','end_ns','checked_ns','wall_ns','inner_ns'):
            yield row[k]
    for stamp, _ in doc['checkpoints']:
        yield stamp
    for sample in doc['samples']:
        for k in ('start_ns','e0_ns','e1_ns','sample_ns'):
            yield sample[k]
    for _, delay, _, a, b in doc['rechecks']:
        yield delay
        for stamp in (a,b):
            for k in ('census0_ns','census1_ns','power0_ns','power1_ns'):
                yield stamp[k]


def grid(doc, hz):
    if hz is None:
        return 1
    need(type(hz) is int and hz > 0 and 10**9 % hz == 0, 'need an integral ns tick')
    tick = 10**9 // hz
    need(all(type(t) is int and t % tick == 0 for t in host_stamps(doc)),
         'inconsistent with the selected host tick')
    return tick


def projection(doc, tick):
    rows = doc['rows']
    base = rows[0]['include_start']
    out = []
    for i,r in enumerate(rows):
        stamp, k = doc['checkpoints'][14+2*i]
        exit_ns = stamp if k == -1 else doc['samples'][k]['sample_ns']
        cap = (rows[i+1]['include_start'] if i+1 < len(rows)
               else doc['samples'][-2]['start_ns']-tick)
        need(exit_ns+tick <= r['checked_ns'] <= cap, 'check completion')
        layer = 4*(r['index']-3)+2*r['side']+r['pair'] if r['phase']=='score' else -1
        out.append([r['shared_bytes']//1024,layer,r['include_start']-base,
                    exit_ns-base,r['checked_ns']-base,cap-base])
    return out


def report(rows, tick):
    groups = []
    span = sum(r[5]-r[2] for r in rows)+tick
    need(span == rows[-1][5]+tick and rows[0][2] == 0, 'time partition')
    for layer in range(8):
        stats = []
        for arm in (14, 0 if layer%2 else 29):
            selected = [(i,r) for i,r in enumerate(rows) if r[0]==arm and r[1]==layer]
            def total(fn):
                return sum(fn(i,r)-r[2] for i,r in selected)
            stats.append([len(selected), total(lambda i,r:r[4]), total(lambda i,r:r[3]+tick),
                          total(lambda i,r:r[5]), total(lambda i,r:r[5]+tick*(i==len(rows)-1))])
        a,b = stats
        need(a[0]==b[0] and a[0] in (32,64), 'arm sizes')
        groups.append([a[0], b[1]-a[1], b[2]-a[3], b[3]-a[2], b[4]-a[4]])
    independent = json.loads(subprocess.check_output(
        ['node',HERE/'return_check.cjs'], input=json.dumps(dict(tick=tick,rows=rows)).encode(),
        timeout=30))
    need(groups == independent, 'independent bound check')
    return groups


def review(root, doc, *, hz=None, simulation=False, occupancy=HERE):
    need(sys.flags.isolated and sys.dont_write_bytecode, 'use python -I -B')
    directory = Path(occupancy).resolve()
    path = directory/'residency.py'
    need(sha256(path.read_bytes()).hexdigest()==RESIDENCY, 'reviewed source required')
    sys.path.insert(0,str(directory))
    import residency as trial
    need(Path(trial.__file__).resolve()==path and type(simulation) is bool, 'source or mode')
    plan = trial.checks(Path(root).resolve())
    verdict = trial.verify(plan, doc, simulation=simulation)
    need(verdict['status']=='SCREEN_ONLY' and verdict['evaluable'] and
         not verdict['issues'] and verdict['qualification'] is False, 'inconclusive screen')
    tick = grid(doc,hz)
    rows = projection(doc,tick)
    groups = []
    for j,(count,raw,lo,hi,span) in enumerate(report(rows,tick)):
        need(lo<=raw<=hi, 'outside bounds')
        groups.append(dict(index=3+j//4,side=j//2%2,pair=j%2,n_each=count,
                           checked_delta_ns=raw,checked_range_ns=[lo,hi],
                           entry_to_next_delta_ns=span,both_signs=lo<0<hi,
                           strict_order_robust=hi<0 or lo>0))
    return dict(qualification=None,simulation=simulation,host_hz_assumption=hz,
                unit_ns=tick,launches=len(rows),groups=groups)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    ap.add_argument('root',type=Path)
    ap.add_argument('--review',required=True,type=Path)
    ap.add_argument('--host-hz',type=int)
    args = ap.parse_args()
    try:
        with gzip.open(args.review,'rb') as f:
            data = json.load(f)
        print(json.dumps(review(args.root,data,hz=args.host_hz),allow_nan=False))
    except (ValueError,RuntimeError,KeyError,IndexError,OSError,TypeError,EOFError,
            subprocess.SubprocessError,ImportError):
        raise SystemExit('No bounds issued. Check the original screen and counter assumption.') from None
