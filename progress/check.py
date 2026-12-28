"""Check the public timing records offline. Usage: python -I -B check.py RELEASE"""
from collections import Counter
import gzip
import json
from pathlib import Path
import random
import runpy
import subprocess
import sys

import numpy as np


HERE = Path(__file__).resolve().parent


def need(ok, why):
    if not ok:
        raise ValueError(why)


def exercise():
    """Direct enumeration on small matrices, including endpoints and ties."""
    mod = runpy.run_path(str(HERE / 'synchrony.py'))
    rng = random.Random(74)
    for _ in range(240):
        z = np.cumsum([[rng.randrange(1, 9) for j in range(7)]
                       for i in range(rng.randrange(1, 6))], axis=1)
        z -= z.min()
        w, bound = rng.randrange(1, 7), rng.randrange(1, 36)
        a, b = z[:, :-w], z[:, w:]
        # Feasible common intervals can be shifted up to a retained start.
        ok = any(((a >= t) & (b <= t + bound)).any(axis=1).all() for t in a.ravel())
        need(ok == mod['fits'](z, w, bound), 'common start search')
        # Integer endpoints and a representative of every open unit interval.
        left = rng.randrange(0, 5)
        right = left + rng.randrange(0, 17)
        u, v = z[:, :-1].ravel(), z[:, 1:].ravel()
        actual = mod['late_counts'](u, v, left, right, bound)
        t = np.arange(2*left, 2*right + 1)[:, None] / 2
        lo = ((u >= t) & (v <= t+bound)).sum(axis=1).max()
        hi = ((u < t+bound) & (v > t)).sum(axis=1).max()
        need(actual == [lo, hi], 'window endpoint handling')


def check_blocks(root, report):
    """Independent, vectorized R57 decoder and integer reference test."""
    need(set(report['kinds']) == {'fp4', 'int8', 'h16', 'h32'}, 'R57 coverage')
    for tag, rows in report['kinds'].items():
        with gzip.open(root / 'r57' / (tag+'.json.gz')) as stream:
            data = json.load(stream)
        grid = np.vstack([matrix for group in data.values() for _, matrix in group])
        z = np.cumsum(grid * np.int64(32), axis=1)
        steps = np.diff(z)
        long = steps >= 150_000
        need(z.shape == (1530, 129) and len(rows['widths']) == 128, 'R57 shape')
        need([rows[k] for k in ('segments', 'sum_block_ns', 'long_segments', 'sum_long_ns')]
             == [steps.size, steps.sum(), long.sum(), steps[long].sum()], 'R57 totals')
        longest = np.zeros(len(z), dtype=int)
        for w, record in enumerate(rows['widths'], 1):
            dt = z[:, w:] - z[:, :-w]
            good = dt * 3_352_000 <= w * 1360 * 2048 * 32768
            ok = good.any(axis=1)
            longest[ok] = w
            need(record == dict(width=w, windows=dt.size, fast_windows=good.sum(),
                                fast_blocks=ok.sum(), best_ns=dt.min()), tag+' width '+str(w))
            if w == 1:
                need(rows['fast_segments'] == good.sum() and
                     rows['fast_segments_per_block'] == Counter(map(str, good.sum(axis=1))),
                     'R57 single segments')
            if w == 51:
                i, j = np.nonzero(good)
                need(rows['fast51_starts_zero_based'] == Counter(map(str, j)), 'R57 starts')
                sel = j + w < steps.shape[1]
                nxt = steps[i[sel], j[sel]+w]
                need(rows['after_fast51'] == dict(count=len(nxt), min_ns=min(nxt, default=None),
                     max_ns=max(nxt, default=None)), 'R57 next segment')
        need(rows['longest_per_block'] == Counter(map(str, longest)), 'R57 longest')
        peaks = np.lib.stride_tricks.sliding_window_view(steps, 52, axis=1).max(axis=-1)
        need(rows['min_peak52_ns'] == peaks.min(), 'R57 minimax')


def verify(root):
    def run(name):
        cmd = [sys.executable, '-I', '-B'] if name.endswith('.py') else ['node']
        return json.loads(subprocess.check_output(cmd + [str(HERE / name), str(root)]))

    exercise()
    dual = run('timing.cjs')
    or4 = run('or4.py')
    need(or4 == dual['or4'], 'R38 dual replay')
    batches = run('batches.py')
    for key in ('scope', 'residual', 'gap_definition', 'neighbor_definition'):
        del batches[key]
    need(batches == dual['batches'], 'R39 dual replay')
    block = run('block.py')
    check_blocks(root, block)
    sync = run('synchrony.py')
    late = sync.pop('late')
    need(sync == run('sync.cjs'), 'local and equal work replay')
    need(late == run('late.cjs'), 'late aggregate replay')
    rows = sync['rows']
    need(len(rows) == len(late) == 17 and all(r['maxLocal'] == 51 for r in rows),
         'local widths')
    need(all(r['maxSame'] == r['maxCommon'] for r in rows) and
         Counter(r['maxCommon'] for r in rows) == {17: 2, 18: 2, 25: 13}, 'full trace')
    need(Counter(r['secondHalf']['maxCommon'] for r in rows) == {0: 15, 7: 1, 15: 1}
         and all(r['secondHalf']['maxSame'] == 0 for r in rows), 'later steps')
    need(min(r['slack51_ns'] for r in rows) == 35312 and
         min(r['deficitGE52_ns'] for r in rows) == 96441, 'margin')
    need(sync['totals']['localGE52'] == 0 and sync['totals']['countGE52'] == 37267230,
         'wide windows')
    need(min(r['followMin_ns'] for r in rows) == 159680 and
         sync['totals']['local51'] == sync['totals']['followCount'] == 1686, 'next step')
    print('Local windows:', sync['totals'])
    for k, length in enumerate((500_000, 1_000_000)):
        work = [[n * (8 if r['case'][0] == 'block' else 1) * 2048 * 32768
                 for n in r['counts'][k]] for r in late]
        results = [[max(col)/(1000*length), sum(q >= length*3_352_000 for q in col)]
                   for col in zip(*work, strict=True)]
        expected = ((3170*8, 3509*8, 1, 3), (43780, 46497, 0, 0))[k]
        observed = tuple(max(col)//(2048*32768) for col in zip(*work, strict=True))
        need(observed + tuple(item[1] for item in results) == expected, 'late totals')
        print('Later device time, ns, [best TOPS, runs reaching reference] per bound:',
              length, results)
    print('R38 q0 minus Or4, ns:', or4['q0_minus_or4'])
    print('R39 candidate minus upstream, ns:', batches['candidate_minus_upstream'])
    print('PASS: 240 endpoint tests, 512 R57 widths, 17 FP4 grids, R38 and R39 timings')


if __name__ == '__main__':
    if len(sys.argv) != 2 or not sys.flags.isolated or not sys.dont_write_bytecode:
        raise SystemExit('usage: python -I -B check.py RELEASE')
    verify(Path(sys.argv[1]).resolve())
