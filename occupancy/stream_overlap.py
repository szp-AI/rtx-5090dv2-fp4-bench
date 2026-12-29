"""Overlapping preparation and kernel intervals, after producer receipt replay.

This local diagnostic cannot authenticate a device run or issue a pass.
"""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import subprocess

DEVICE = '04257594687e98035e9efb0f2eea631e5694ebaae081fac65235b438004d5b25'
COLUMNS = ('packed_start encoded enqueued expected_ready received compared '
           'signed prep_ns kernel_ns read_ns').split()


def need(ok):
    if not ok:
        raise ValueError('requires a replayed q0 device trace')


def widths(u, k, lo, hi):
    out = []
    for shift in range(-3, 4):
        a = sorted(u[i] - k[i+shift] for i in range(lo, hi))
        out.append(a[9*len(a)//10] - a[len(a)//10])
    return out


def analyze(u, k, wall):
    n = len(u)
    need(n == len(k) and n >= 32 and type(wall) is int and 0 < wall < 2**53)
    need(all(type(x) is int and 0 < x < 10**9 for x in u+k))
    # Forward recurrence for ordered stages. New uploads need not wait for
    # the previous kernel. No copy-back, CPU delays or buffer limit here.
    ready = finish = 0
    for upload, compute in zip(u, k):
        ready += upload
        finish = max(ready, finish) + compute
    need(finish <= wall)
    ranges = ((4, n-4), (4, n//2), (n//2, n-4))
    return dict(shots=n, wall_ns=wall, prep_ns=ready, kernel_ns=sum(k),
                overlap_min_ns=max(0, ready+sum(k)-wall),
                two_stage_min_ns=finish, qualification=None,
                widths_ns=[widths(u, k, a, b) for a, b in ranges])


def review(folder):
    d = json.loads(gzip.decompress((folder/'run.json.gz').read_bytes()))
    raw = gzip.decompress((folder/'times.json.gz').read_bytes())
    rows = json.loads(raw)
    need(d['format'] == 'dv2-contiguous-1' and d['mode'] in ('pilot', 'duration')
         and d['contract']['tag'] == 'q0' and d['sources']['stream_device.py'] == DEVICE
         and d['attempted_gpu'] is True and d['complete'] is True
         and not set(d).intersection(('synthetic','exception_type','unreadable'))
         and d['ring'] == 6 and d['flight'] == 3 and d['columns'] == COLUMNS)
    need(hashlib.sha256(raw).hexdigest() == d['times_sha256']
         and hashlib.sha256((folder/'receipts.bin').read_bytes()).hexdigest() == d['receipts_sha256']
         and d['shots_saved'] == d['score']['shots'] == len(rows) <= 172160
         and len(rows) % 16 == 0 and all(len(r) == 10 for r in rows))
    wall = d['elapsed_ns']
    need(wall == d['score']['monotonic_ns'] and (d['mode'] == 'pilot' or wall >= 1800*10**9))
    u, k = [r[7] for r in rows], [r[8] for r in rows]
    result = analyze(u, k, wall)
    need(result['kernel_ns'] == d['score']['aggregate_event_ns'])
    prep = d['score']['pcie_prep_ns']
    need(prep['n'] == len(u) and abs(prep['mean']*len(u)-sum(u)) < 0.01)
    need(result == independent([(u, k, wall)])[0])
    return dict(result, mode=d['mode'])


def independent(cases):
    script = Path(__file__).with_suffix('.cjs')
    return json.loads(subprocess.check_output(
        ['node', script], input=json.dumps(cases).encode(), timeout=60))


def test():
    cases = []
    for pos in range(32):
        u, k = [1]*32, [1]*32
        u[pos], k[pos] = 101, 87
        cases.append((u, k, sum(u)+sum(k)))
    cases += [([2]*32, [1]*32, 65), ([1]*32, [2]*32, 65)]
    results = [analyze(*case) for case in cases]
    need(results == independent(cases))
    need(all(r['two_stage_min_ns'] == 219 for r in results[:32]))
    need(results[-1]['overlap_min_ns'] == 31)
    for u, k, w in (([1]*32, [2]*32, 64), ([1]*31, [1]*32, 100),
                    ([1]*32, [0]*32, 100), ([True]*32, [1]*32, 100)):
        try:
            analyze(u, k, w)
        except ValueError:
            continue
        raise AssertionError('invalid fixture accepted')
    print('34 cross-checks and 4 negative fixtures passed')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument('--test', action='store_true')
    group.add_argument('--review', type=Path)
    args = p.parse_args()
    if args.test:
        test()
    else:
        print(json.dumps(review(args.review)))
