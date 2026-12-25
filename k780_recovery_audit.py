"""Offline checks and summary. Python 3.10+ and NumPy. No GPU access."""
import base64
from collections import Counter
from functools import lru_cache
import gzip
import hashlib
import json
from pathlib import Path
import random
import sys

import numpy as np

BASE = Path(__file__).resolve().parent
CLOCKS = (0,) + tuple(range(1200, 2701, 150))
CLOCKS += CLOCKS[::-1]
OPS = {'int8': 8192, 'fp4': 32768, 'h16': 4096, 'h32': 4096}
PLANS = {
    'default': 'f0f9768b9c2c853d68aed367aeb48ad0e7c7a77b15fae845a5645287be0946db',
    'short': '91e97191229bb67ecc3948f770ebe9326915204c67cbf19fbf8e7f263829a9b2',
    'placement': 'e352ae48fe066e3640f8d6b19d8989eedb440f1d506172dcca2c637809a16540',
    'chain': '4d2516df6bdfd427680b1f78e31c5facc1f85d3be0b9df13511f2e49ab680a3b',
    'scan': '51cd03ae606d8f96ef70e1ad58d26c52d3df23fee8b91affd3cc57d42228e98b',
}
CUBINS = {
    'fixed': '23844826b295a18837c41ea5c584a615b6ca45daaede303379c6f7542f318614',
    'watch16': '762fe97bb54399443d6fa101e88fbff577a4044d1c0e3d28d6d3610ff509d4fe',
    'upstream': 'c8b39af0e3feb0ffaa009b62f6218f660de8267e3cbbb4a6d2acfd7ba5727ec5',
    'delay': '94934c9c822e3ac944befc195472bf9a1bbc52304df1dd2763feb3ab5efccb75',
}


def check(ok, why):
    if not ok:
        raise ValueError(why)


def unpack(raw, n):
    data = base64.b64decode(raw, validate=True)
    return np.frombuffer(data, '<u4').reshape(170, n).astype(np.int64)


@lru_cache(None)
def group(seed, inv):
    m = [1, 0] * 85
    random.Random(seed).shuffle(m)
    return (np.array(m) ^ inv).astype(bool)


def stats(x, mhz, side, pure):
    pre, gap, kernel, total = x['ev']
    check(abs(pre + gap + kernel - total) < 32 and pre > 0 and total < 150000000, 'events')
    check(x['lanes'] == 43520 and x['limit'] == 400 and x['C'] < 70, 'guards')
    tag, n = x['tag'], x['n']
    a = unpack(x['prior'], 3)
    dt = a[:, 1] - a[:, 0]
    end = a[:, 1].max()
    check(a[:, 0].min() == 0 and min(dt) > 0 and min(a[:, 2]) > 0, 'pre')
    r = dict(mhz=mhz, side=side, tag=tag, n=n, mask=x['mask'], inv=x['inv'], g=x['gap'],
             pre=pre / 1000, win=1650000 <= pre < 1800000, matrix=kernel / 1000,
             total=total / 1000, freq=x['clock'], ev_ns=pre, span=end / 1000)
    if pure:
        check(x['mode'] == 'none' and x['gap'] == -1 and not gap and not kernel and
              (n, x['mask'], x['inv']) == (80 if tag == 'h32' else 160, 0, 0), 'all-SM')
        return dict(**r, ghz=np.median(a[:, 2] / dt))
    check(x['mode'] == 'watch16' and kernel > 0, 'K780')
    t, c = unpack(x['t'], 3), unpack(x['cycles'], 2)
    check(np.diff(t).min() > 0 and np.diff(c).min() > 0 and min(c[:, 0]) > 0, 'progress')
    if 'place' in x:
        lo, hi = x['extra_bounds']
        check(gap > 0 and x['gap'] == -1 and x['extra_lanes'] == 43520 and 'spacer' not in x,
              'moved work')
        check(lo < hi and (hi <= 0, end <= lo and hi <= t.min(), t.max() <= lo)[x['place']]
              and end <= t.min(), 'placement')
        r.update(count=x['count'], place=x['place'], extra=gap / 1000)
    elif x['gap'] >= 0:
        p, q, sm, _ = x['spacer']
        check(end <= p <= q <= t.min() and q - p >= x['gap'] * 1000 and 0 <= sm < 170, 'spacing')
    else:
        check('spacer' not in x and not gap and end <= t.min(), 'direct')
    m = group(x['mask'], x['inv'])
    delta = t[m, 1].max() - t[~m, 1].max()
    rel = t[:, 1] - t[:, 0]
    return dict(**r, late=delta > 100000, rev=delta < -100000, lag=delta / 1000,
                relative=rel[m].max() - rel[~m].max() > 100000,
                lead=(end - a[m, 1].max()) / 1000, gap=(t[:, 0].min() - a[m, 1].max()) / 1000,
                med=np.median(dt[m]) / 1000, ctrl=np.median(dt[~m]) / 1000,
                ghz=np.median(a[m, 2] / dt[m]), kghz=np.median(c[:, 1] / (t[:, 2] - t[:, 0])))


def checked(key):
    with gzip.open(BASE / ('k780_recovery_' + key + '.json.gz'), 'rt', encoding='utf8') as f:
        o = json.load(f)
    check(o['gpu'] == 'NVIDIA GeForce RTX 5090 D v2' and o['driver'] == '595.79', 'board')
    check(o['cpu_sha256'] == '2dd9a70f30d07de48b998d6e26cff2f30f831cac01eb45dd5ae2fd90b098a683', 'CPU')
    check(all(o[k]['limit'] == 400 for k in ('idle', 'last')), 'power')
    check(o.get('short', False) == (key not in ('default', 'chain')), 'control mode')
    check(o['negative_and_positive'] == [[t, b, 0 if b else 43520] for t in ('scalar', *OPS)
                                        for b in (True, False)], 'negative/positive')
    check({k: v['compile_audit']['cubin_sha256'] for k, v in o['profiles'].items()} == CUBINS, 'cubin')
    return o['stages']


def read(key):
    stages = checked(key)
    check(tuple(s['mhz'] for s in stages) == (CLOCKS if key == 'scan' else (0, 0)), 'stages')
    allrows, pure = [], []
    for index, s in enumerate(stages):
        mhz, side = s['mhz'], s['side']
        check(side == int(index >= len(stages) // 2), 'direction')
        fields = (('tag', 'n', 'count', 'place', 'mask', 'inv') if key == 'placement' else
                  ('tag', 'n', 'gap', 'mask', 'inv'))
        plan = [[x[k] for k in fields] for x in s['rows']]
        ordered = plan[::-1] if side else plan
        check(hashlib.sha256(json.dumps(ordered, separators=(',', ':')).encode()).hexdigest() ==
              PLANS[key], 'fixed plan, reverse order and complementary assignment')
        check(Counter(x['tag'] for x in s['pure']) == Counter({k: 3 for k in OPS}), 'pure plan')
        pure.extend(stats(x, mhz, side, True) for x in s['pure'])
        rows = [stats(x, mhz, side, False) for x in s['rows']]
        if mhz:
            check(abs(median(rows, 'freq') - mhz) <= 80, 'sampled clock')
        allrows.extend(rows)
    return allrows, pure


def median(rows, field):
    return float(np.median([r[field] for r in rows]))


def avg(rows, field):
    return sum(x[field] for x in rows) / len(rows)


def hits(rows, field='late'):
    return '%d/%d' % (sum(r[field] for r in rows), len(rows))


def cell(rows):
    return (hits(rows), hits([x for x in rows if x['win']]), hits([x for x in rows if not x['win']]),
            '%.1f %.1f %.1f' % (median(rows, 'gap'), avg(rows, 'matrix'), avg(rows, 'total')))


def rate(rows):
    return sum(x['n'] * 8 * 2048 for x in rows) / sum(x['ev_ns'] for x in rows)

def compare(rows, base, g):
    def by(k):
        return {(r['mhz'], r['side'], r['tag'], r['n'], r['mask'], r['inv']): r
                for r in rows if r['g'] == k}
    a, b = by(base), by(g)
    check(a and a.keys() == b.keys(), 'matched delays')
    u, v = list(a.values()), [b[k] for k in a]
    return len(u), sum(r['late'] and not s['late'] for r, s in zip(u, v)), \
        sum(s['late'] and not r['late'] for r, s in zip(u, v)), \
        [round(avg(v, key) - avg(u, key), 3) for key in ('pre', 'matrix', 'total')]


def report(key):
    rows, pure = read(key)
    a = [r for r in rows if r['tag'] in ('int8', 'fp4')]
    print(key, 'rows', len(rows), 'matrix prefixes', len(a), 'all-SM probes', len(pure))
    print('positive, opposite, adjusted', hits(a), hits(a, 'rev'), hits(a, 'relative'))
    for t in ('scalar', 'h32'):
        b = [r for r in rows if r['tag'] == t]
        if b:
            print(t, hits(b), hits(b, 'rev'))
    print('delay, late, inside, outside, median measured separation, mean K780, mean chain (us)')
    for g in sorted({r['g'] for r in a}):
        print(g, *cell([r for r in a if r['g'] == g]))
    near = [x for x in a if x['g'] <= 128]
    for dim in ('tag', 'side', 'n'):
        for v in sorted({x[dim] for x in near}):
            b = [r for r in near if r[dim] == v]
            print('<=128', dim, v, *cell(b), 'pre mean, SM med, control med',
                  *(round(avg(b, k), 2) for k in ('pre', 'med', 'ctrl')))
    for lo, hi in [(1500, 1650), (1650, 1800), (1800, 1950)]:
        print('<=128', lo, hi, hits([x for x in near if lo <= x['pre'] < hi]))
    if key != 'default':
        for g in (0, 64, 128, 256, 512, 1024):
            print('vs direct', g, 'pairs, disappear, appear, delta pre/matrix/total (us)',
                  *compare(a, -1, g))
    print('clock, SM MHz (pre & K), all-SM instr/ns/SM, equiv TOPS (INT8 FP4 h16 h32), near late, 512, 1024')
    for mhz in sorted({r['mhz'] for r in a}):
        b = [r for r in a if r['mhz'] == mhz]
        rates = [rate([r for r in pure if r['mhz'] == mhz and r['tag'] == t]) for t in OPS]
        print(mhz, *(round(1000 * median(b, k)) for k in ('ghz', 'kghz')),
              *(round(v, 4) for v in rates), *(round(v * 0.17 * o, 2) for v, o in zip(rates, OPS.values())),
              hits([x for x in b if x['g'] <= 128]), *(hits([x for x in b if x['g'] == g]) for g in (512, 1024)))


def chains():
    stages = checked('chain')
    check([s['side'] for s in stages] == [0, 1], 'chain sides')
    rows = []
    for s in stages:
        side = s['side']
        plan = [[x[k] for k in ('n', 'tag', 'depth', 'mask', 'inv', 'place')] for x in s['rows']]
        check(hashlib.sha256(json.dumps(plan[::-1] if side else plan, separators=(',', ':')).encode())
              .hexdigest() == PLANS['chain'], 'chain order')
        for x in s['rows']:
            n, g = x['depth'], x['place']
            check(x['limit'] == 400 and x['C'] < 70 and 0 < x['ns'] < 150000000, 'chain guards')
            check(x['words'] == n * 696320 and x['lanes'] == n * 87040, 'verified work')
            b = np.array(x['bounds'], np.int64)
            check(b.shape == (n, 4) and b.min() == 0 and np.diff(b.ravel()).min() > 0, 'bounds')
            r = dict(**x, side=side, total=x['ns'] / n / 1000)
            if n > 1:
                p = b[:, 2 if g == 0 else 0]
                r.update(first=(p[1]-p[0])/1000, later=(p[-1]-p[1])/(n-2)/1000)
            rows.append(r)
    return rows


def triplets(a, which='total', intervals=False):
    groups = {}
    for x in a:
        key = x['mask'], x['side'], x['inv']
        values = groups.setdefault(key, {})
        check(x['place'] not in values, 'duplicate place')
        values[x['place']] = x[which]
    blocks = {}
    for k, v in groups.items():
        check(set(v) == {0, 1, 2}, 'missing place')
        blocks.setdefault(k[0], []).append([v[j] for j in range(3)])
    data = np.array(list(blocks.values()), np.float64)
    check(data.shape == (len(blocks), 4, 3) or (not intervals and data.shape == (len(blocks), 2, 3)),
          'mask balance')
    m = data.mean((0, 1))
    print(which, 'triples', len(groups), 'mean us', m.round(3),
          'middle vs first/last %', ((m[[0, 2]] / m[1] - 1) * 100).round(3),
          'beats last', int((data[:, :, 1] < data[:, :, 2]).sum()))
    if intervals:
        # Keep each mask, its complement and both passes together. This is
        # descriptive across masks on this session, not a multi-card interval.
        a = data.mean(1)
        rng = np.random.default_rng(752559)
        means = a[rng.integers(len(a), size=(20000, len(a)))].mean(1)
        print('mask bootstrap p2.5/p97.5 vs last',
              np.round(np.percentile(100 * (means[:, 2] / means[:, 1] - 1), (2.5, 97.5)), 3))


def mixed(key):
    rows = chains() if key == 'chain' else read(key)[0]
    print(key, len(rows), 'batches, K780 launches', sum(x.get('depth', 1) for x in rows))
    for depth in sorted({x.get('depth', 1) for x in rows}):
        b = [r for r in rows if r.get('depth', 1) == depth]
        print('depth', depth)
        triplets(b, intervals=True)
        if key == 'placement':
            print('late by place', [hits([r for r in b if r['place'] == v]) for v in range(3)])
            print('mean scalar us', [round(avg([r for r in b if r['place'] == v], 'extra'), 3)
                                     for v in range(3)])
        if depth > 1:
            triplets(b, 'first', True)
            triplets(b, 'later', True)
        for dim in ('side', 'n', 'tag', 'count'):
            if dim in b[0]:
                for v in sorted({r[dim] for r in b}):
                    print(dim, v, end=' ')
                    c = [r for r in b if r[dim] == v]
                    triplets(c)
                    if depth > 1 and dim == 'side':
                        triplets(c, 'later')


if __name__ == '__main__':
    for key in sys.argv[1:] or ['default', 'short', 'placement', 'chain']:
        if key in ('placement', 'chain'):
            mixed(key)
        else:
            report(key)
