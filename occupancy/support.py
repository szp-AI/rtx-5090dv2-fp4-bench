"""Offline support diagnostics for the 1,286-launch c8x64 schedule.

python -I -B support.py
python -I -B support.py RELEASE --review SCREEN --node

All comparisons use score rows only. A positive direction means B took more
total time than A. Pair 0 compares 14 with 29 KiB, pair 1 compares 14 with
0 KiB. repeat14 compares identical 14 KiB launches in those two contexts.
It is a check for context dependence, never a bridge to rank 29 against 0.
Each omission removes the same rotation on both sides. Omission sensitivity
is descriptive, not a confidence interval. The included time counts guards
and readback for that row, excluding gaps between rows. It does not replace
the original wall or event clock. No device, candidate or acceptance action.
"""
import argparse
from collections import Counter
import gzip
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys
import subprocess
from types import ModuleType

SCREEN_SHA256 = '90739eff8ec55fe8bb2ee8350700e745a078eba8333d8f0bc7b6d099f930639c'
PAIRS = ((14, 29), (14, 0))
TIMERS = ('wall_ns', 'event_ns', 'included_ns', 'inner_ns')
COMPARISONS = ('pair0', 'pair1', 'repeat14')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def screen_module(directory):
    # Only run the pinned module's definitions, never its CLI. Use the same
    # source bytes for the digest and compilation, without importing a cache.
    path = (Path(directory) if directory else Path(__file__).resolve().parent) / 'residency.py'
    raw = path.read_bytes()
    require(sha256(raw).hexdigest() == SCREEN_SHA256, 'unrecognized residency module')
    screen = ModuleType('offline_residency')
    screen.__file__ = str(path)
    exec(compile(raw, 'residency.py', 'exec'), screen.__dict__)
    return screen


def structure(plan):
    # Count physical streaks before dropping any rows. A new logical group
    # does not reset an identical launch immediately before it.
    arms = [v[-1] for v in plan]
    streak = []
    for i, arm in enumerate(arms):
        streak.append(streak[-1]+1 if i and arm == arms[i-1] else 1)
    slots, layers = {}, []
    for index, side, pair in product((3, 4), range(2), range(2)):
        keys = PAIRS[pair]
        runs, prior, physical = [], [], []
        for arm in keys:
            ids = [i for i, row in enumerate(plan)
                   if row[:4] == ('score', index, side, pair) and row[-1] == arm]
            rotations = [[i for i in ids if plan[i][4] == r] for r in range(8)]
            require(len(ids) == 64 and all(len(v) == 8 for v in rotations), 'unequal scores')
            slots[index, side, pair, arm] = rotations
            hist = Counter(streak[i] for i in ids)
            require(max(hist) <= 12, 'unexpected run length')
            runs.append([hist[k] for k in range(1, 13)])
            prior.append(Counter(arms[i-8] for i in ids if i >= 8))
            # Each 20-row group has 4 lead-ins and 16 scores. Keep both
            # halves distinct, even though the saved position is modulo 8.
            physical.append(Counter((arms[i-8], (i-10) % 20) for i in ids if i >= 8))
        support = dict(prior=sum((prior[0] & prior[1]).values()),
                       prior_position=sum((physical[0] & physical[1]).values()))
        layers.append(dict(index=index, side=side, pair=pair, kib=list(keys),
                           run=runs, lag8=support))
    return layers, slots


def sign(value):
    return (value > 0) - (value < 0)


def contrast(a, b):
    require(len(a) == len(b) == 8, 'rotation count')
    difference = [y-x for x, y in zip(a, b)]
    total = sum(difference)
    direction = sign(total)
    omitted = [sign(total-v) for v in difference]
    return dict(ns=[sum(a), sum(b)], delta8_ns=difference, direction=direction,
                omit8=omitted, unstable=direction == 0 or any(k != direction for k in omitted))


def timing(plan, slots, rows):
    out = []
    for index, side in product((3, 4), range(2)):
        def cell(pair, arm):
            return slots[index, side, pair, arm]
        # Pair the same physical score positions and require 4 rotations
        # with each context first. The preceding reservations can differ.
        offsets = []
        for a, b in zip(cell(0, 14), cell(1, 14)):
            for i, j in zip(a, b):
                require((i-10) % 20 == (j-10) % 20 and plan[i][4:] == plan[j][4:],
                        'unmatched 14 KiB context')
                offsets.append(j-i)
        require(Counter(offsets) == Counter({-20: 32, 20: 32}), 'context order')
        result = dict(index=index, side=side)
        # Outside is the residual between two nested host spans. It is
        # neither a throughput denominator nor an independent device clock.
        for timer in (*TIMERS, 'outside_ns'):
            def totals(pair, arm):
                def value(i):
                    r = rows[i]
                    if timer == 'outside_ns':
                        return r['wall_ns'] - r['inner_ns']
                    return r['checked_ns']-r['include_start'] if timer == 'included_ns' else r[timer]
                return [sum(map(value, ids)) for ids in cell(pair, arm)]
            first, second = totals(0, 14), totals(1, 14)
            result[timer] = dict(pair0=contrast(first, totals(0, 29)),
                                 pair1=contrast(second, totals(1, 0)),
                                 repeat14=contrast(first, second))
        result['denominator_conflict'] = {
            key: len({result[timer][key]['direction'] for timer in TIMERS}) > 1
            for key in COMPARISONS}
        result['inner_alert'] = {
            key: result['wall_ns'][key]['direction'] != 0 and
                 result['wall_ns'][key]['direction'] == result['event_ns'][key]['direction'] and
                 result['wall_ns'][key]['direction'] != result['inner_ns'][key]['direction']
            for key in COMPARISONS}
        out.append(result)
    return out


def analyze(root=None, doc=None, *, simulation=False, occupancy=None):
    """In-memory simulation fixtures must pass the original full replay too."""
    require((root is None) == (doc is None), 'supply both release and receipt')
    require(type(simulation) is bool and (not simulation or doc is not None), 'simulation flag')
    screen = screen_module(occupancy)
    if doc is not None:
        require(sys.flags.isolated and sys.dont_write_bytecode, 'use python -I -B')
        require(doc.get('profile') == screen.BALANCED, 'balanced profile required')
        reference = screen.checks(Path(root).resolve())
        verdict = screen.verify(reference, doc, simulation=simulation)
        require(verdict['status'] == 'SCREEN_ONLY' and verdict['evaluable'] is True
                and not verdict['issues'] and verdict['simulation'] is simulation,
                'unusable screen')
    plan, scores = screen.trial_plan(screen.BALANCED)
    require(len(plan) == 1286 and scores == 1024 and screen.PAIRS == PAIRS, 'unexpected plan')
    layers, slots = structure(plan)
    return dict(diagnostic=True, simulation=simulation, launches=len(plan), layers=layers,
                brief_inner_rows=None if doc is None else [
                    i for i,r in enumerate(doc['rows'])
                    if r['phase'] != 'layout' and r['inner_ns'] < 1_000_000],
                timing=None if doc is None else timing(plan, slots, doc['rows']))


def verify_node(result, doc, occupancy=None):
    """Send only the schedule and per-row durations to a local second implementation."""
    screen = screen_module(occupancy)
    rows = None
    if doc is not None:
        rows = []
        for item in doc['rows']:
            keep = ('phase','index','side','pair','rotation','position',
                    'shared_bytes','wall_ns','event_ns','inner_ns')
            r = {k:item[k] for k in keep}
            r.update(include_start=0, checked_ns=item['checked_ns']-item['include_start'])
            rows.append(r)
    data = dict(plan=list(screen.turns()), rows=rows, simulation=result['simulation'])
    cmd = ['node', str(Path(__file__).with_name('support_check.cjs'))]
    completed = subprocess.run(cmd, input=json.dumps(data).encode('ascii'),
                               capture_output=True, timeout=30, check=True)
    require(json.dumps(json.loads(completed.stdout), sort_keys=True) ==
            json.dumps(result, sort_keys=True), 'independent support check')


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('root', type=Path, nargs='?')
    parser.add_argument('--review', type=Path)
    parser.add_argument('--node', action='store_true')
    parser.add_argument('--occupancy', type=Path)
    args = parser.parse_args()
    if (args.root is None) != (args.review is None):
        parser.error('supply both RELEASE and --review SCREEN, or neither for schedule only')
    doc = None
    if args.review is not None:
        with gzip.open(args.review, 'rb') as f:
            doc = json.load(f)
    result = analyze(args.root, doc, occupancy=args.occupancy)
    if args.node:
        verify_node(result, doc, args.occupancy)
    print(json.dumps(result, separators=(',', ':'), allow_nan=False))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, IndexError, EOFError, subprocess.SubprocessError):
        raise SystemExit('Support check failed. Verify the locked sources and balanced receipt.') from None
