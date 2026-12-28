"""CPU replay of the four published R39 steady windows. No device imports.

python -I -B batches.py RELEASE

full_trial.py records lo after the pre-batch guard and hi after verification.
The event interval encloses four launches. The mixed residual (hi-lo-event)
also includes clearing, synchronization, transfer and clock differences.
These timestamps cannot isolate CPU comparison time or identify the cause
of a gap. Neighbor pairs overlap. This is a descriptive, fixed-trace audit.
"""
import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import sys


TRACE = 'cd2cde1cb843c2eb7b0ba44f748bd79ef886bfca8900c5762c322e4385c35b5e'
TRIAL = 'f2ed951f32e5fa449dba7958156a262c1d5715056cd51ce9db46f734c7158b07'
BASE, TEST = 'upstream', 'r29both'
ORDER = [(BASE, 0), (TEST, 0), (TEST, 1), (BASE, 1)]
MAC = 170*16*160*256*65_536
LIMIT = 21_000_000_000
MID, LONG = 1_000_000, 50_000_000


def need(condition, why):
    if not condition:
        raise ValueError(why)


def pinned(file, expected):
    data = file.read_bytes()
    need(sha256(data).hexdigest() == expected, 'unexpected public file ' + file.name)
    return data


def summary(values):
    return dict(n=len(values), min_ns=min(values), max_ns=max(values), total_ns=sum(values))


def bands(values):
    return dict(short=summary([v for v in values if v < MID]),
                middle=summary([v for v in values if MID <= v < LONG]),
                long=summary([v for v in values if v >= LONG]))


def neighbors(deltas):
    # Store the signed sum exactly. An even sample can also yield a
    # quarter-nanosecond median after division by two.
    def report(column):
        return dict(shorter=sum(t < 0 for t in column), equal=column.count(0),
                    longer=sum(t > 0 for t in column), sum_twice_ns=sum(column),
                    median_ns=median(column)/2)
    columns = list(zip(*deltas, strict=True))
    need(len(columns) == 3 and all(e+r == b for e, b, r in deltas), 'neighbor decomposition')
    return dict(n=len(deltas), event=report(columns[0]), batch=report(columns[1]),
                residual=report(columns[2]))


def rate(t):
    return {k: t['launches']*MAC/(1000*t[k+'_ns']) for k in ('wall', 'batch', 'event')}


def window(w):
    start, stop, rows = w['start_ns'], w['stop_ns'], w['batches']
    need(type(start) is type(stop) is int and 0 <= start < stop and len(rows) == 198
         and w['launches'] == 4*len(rows), 'window shape')
    last = start
    gaps, times = [], []
    for lo, hi, event, _, _ in rows:
        need(type(lo) is type(hi) is type(event) is int and last <= lo < hi <= stop
             and 0 < event <= hi-lo < 10**9, 'batch clocks')
        need(last-start < LIMIT, 'continued past first stop')
        gaps.append(lo-last)
        times.append((event, hi-lo, hi-lo-event))
        last = hi
    need(last-start >= LIMIT, 'early stop')
    e, b, r = map(sum, zip(*times, strict=True))
    t = Counter(launches=w['launches'], wall_ns=stop-start, event_ns=e, batch_ns=b,
                residual_ns=r, first_ns=gaps[0], between_ns=sum(gaps[1:]), tail_ns=stop-last)
    need(t['wall_ns'] == b+sum(gaps)+t['tail_ns'] == e+r+sum(gaps)+t['tail_ns'],
         'window decomposition')
    large = [j for j,v in enumerate(gaps) if v >= MID]
    steps = [(i,j-i) for i,j in zip(large,large[1:])]
    longest, = [j for j in large if gaps[j] >= LONG]
    need(len(large) == 66 and sum(step == 3 for _,step in steps) == 64
         and [(i,step) for i,step in steps if step != 3] == [(longest,2)], 'large gap spacing')
    centers = [j for j in large if gaps[j] < LONG and 0 < j < len(rows)-1
               and max(gaps[j-1],gaps[j+1]) < MID]
    deltas = [tuple(2*y-x-z for x,y,z in zip(*times[j-1:j+2], strict=True)) for j in centers]
    report = dict(tag=w['tag'], side=w['side'], sums=dict(t), gaps=bands(gaps),
                  long_batch_1based=longest+1, steps_after_ge_1ms=dict(Counter(v for _,v in steps)),
                  step_two_follows_long=True, margin_at_last_check_ns=last-start-LIMIT,
                  neighbors=neighbors(deltas))
    return report, t, gaps, deltas


def replay(doc):
    need(doc['complete'] is True and doc['scored'] is False and doc['winner'] == TEST
         and doc['macs_per_launch'] == MAC and doc['code']['full_trial.py'] == TRIAL,
         'record identity')
    windows = doc['windows']
    active = [i for i,w in enumerate(windows) if w['phase'] == 'steady']
    need(len(windows) == 36 and active == [29,31,33,35]
         and [(windows[i]['tag'],windows[i]['side']) for i in active] == ORDER,
         'held-out order')
    totals = {BASE: Counter(), TEST: Counter()}
    reports, gaps, deltas = [], [], []
    for i in active:
        w, warm = windows[i], windows[i-1]
        need(warm['phase'] == 'warm' and warm['stop_ns'] <= w['start_ns']
             and (i == active[0] or windows[i-2]['stop_ns'] <= warm['start_ns'])
             and all(warm[k] == w[k] for k in ('tag','side','seed')), 'warmup pairing')
        report, t, g, d = window(w)
        reports.append(report)
        totals[w['tag']].update(t)
        gaps.extend(g)
        deltas.extend(d)
    need(len(gaps) == 792 and len(deltas) == 259 and
         totals[BASE]['launches'] == totals[TEST]['launches'] == 1584, 'volume')
    delta = {k: totals[TEST][k]-totals[BASE][k] for k in totals[BASE] if k.endswith('_ns')}
    waits = [r['wait_ns'] for r in doc['rechecks']]
    need(len(waits) == 4 and all(type(v) is int and v > 0 for v in waits), 'wait records')
    return dict(scope='R39 measured INT8 on synthetic inputs, four separate windows, no accepted work rate',
                qualification=None, macs_per_launch=MAC, launches_per_batch=4,
                residual='batch minus event, includes timing differences and multiple host operations',
                gap_cutoffs_ns=[MID,LONG], gap_definition='lo minus previous hi or window start',
                neighbor_definition='middle gap with two short neighbors, center minus mean of neighbors',
                windows=reports, total_by_tag=totals, candidate_minus_upstream=delta,
                pooled_TMAC_per_s={key:rate(t) for key,t in totals.items()},
                gaps=bands(gaps), neighbors=neighbors(deltas),
                rechecks_all_phases=summary(waits), recheck_window_mapping=None,
                every_margin_below_smallest_wait=max(r['margin_at_last_check_ns'] for r in reports)<min(waits))


def main():
    need(sys.flags.isolated and sys.dont_write_bytecode, 'use python -I -B')
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('release',type=Path)
    folder = cli.parse_args().release/'r39'
    pinned(folder/'full_trial.py',TRIAL)
    doc = json.loads(gzip.decompress(pinned(folder/'hot02.json.gz',TRACE)))
    print(json.dumps(replay(doc),allow_nan=False,sort_keys=True))


if __name__ == '__main__':
    main()
