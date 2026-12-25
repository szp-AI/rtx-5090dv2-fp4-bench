"""Exploratory reanalysis of the eight-segment subset. CPU only, Python 3 + NumPy.
No new measurements. The event window was selected after seeing the measurements.
"""
from collections import Counter, defaultdict
import argparse
import gzip
import json
from pathlib import Path
import zipfile

import numpy as np
import k780_progress_audit as audit


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def collect():
    out = []
    for tag in ('progress', 'peerwait'):
        dataset = audit.read(tag)
        records = dataset['timing']['rows']
        check(len(records) == 1680, 'incomplete source')
        masks = audit.partitions(dataset)
        for i, (r, m) in enumerate(zip(records, masks, strict=True)):
            if r['n'] != 8:
                continue
            t = audit.decoded(r['coarse']).reshape(170, 9).astype(np.int64)
            _, common, _ = audit.coarse(t)
            pre, matrix, total = r['events']
            check(r['limit'] == 400 and r['pass_lanes'] == 43520 and m.sum() == 85, 'layout')
            check(abs(pre + matrix - total) < 16 and min(pre, matrix) > 0, 'event')
            def diff(times):
                return int(times[m].max() - times[~m].max())
            out.append(dict(batch=tag, index=i, seed=r['seed'], rep=r['rep'], arm=r['prime'],
                            us=r['us'], dense=r['dense'], inv=r['inv'], mask=m, pre=pre, matrix=matrix,
                            total=total, gap=diff(t[:, 4]), elapsed=diff(t[:, 4] - t[:, 0]),
                            last=diff(t[:, 8]), common=int(common)))
    return out


def counts(rows, lo=1650, hi=1800):
    inside = [r for r in rows if lo*1000 <= r['pre'] < hi*1000]
    outside = [r for r in rows if not lo*1000 <= r['pre'] < hi*1000]
    return tuple((sum(x['gap'] > 100000 for x in b), len(b)) for b in (inside, outside))


def match(rows, changed, lo=1650, hi=1800):
    # Complementary masks at fixed density, or fixed mask with two densities.
    keys = ['batch', 'seed', 'rep', 'arm', 'us', 'dense', 'inv']
    keys.remove(changed)
    groups = defaultdict(list)
    for r in rows:
        groups[tuple(r[k] for k in keys)].append(r)
    result = Counter()
    for pair in groups.values():
        check(len(pair) == 2 and {r[changed] for r in pair} == {0, 1}, 'incomplete pair')
        x, y = pair
        check(np.all((x['mask'] ^ y['mask']) == (changed == 'inv')), 'wrong mask')
        x_in, y_in = [lo*1000 <= r['pre'] < hi*1000 for r in pair]
        if x_in == y_in:
            result['both in' if x_in else 'both out'] += 1
            continue
        inside, outside = (x, y) if x_in else (y, x)
        a, b = inside['gap'] > 100000, outside['gap'] > 100000
        key = 'both' if a and b else 'in only' if a else 'out only' if b else 'neither'
        result[key] += 1
    check(sum(result.values()) * 2 == len(rows), 'pairs')
    return dict(result)


def historical(archive):
    old = audit.read('preindex')
    rows = old['rows']
    valid = [(i, r) for i, r in enumerate(rows) if r['n'] == 8]
    check(len(valid) == 280, 'eight-segment count')
    pos = Counter()
    overlap = both = 0
    for i, r in valid:
        t = audit.decoded(r['coarse']).reshape(170, 9).astype(np.int64)
        same, gap, _ = audit.coarse(t)
        slow = np.flatnonzero(np.diff(t).min(axis=0) > 400000) + 1
        pos.update(map(int, slow))
        overlap += int(gap > 400000)
        both += int(min(same, gap) > 400000)
        if i in (167, 609):
            print('old id, event, span, outside, max minimum, common gap in ns',
                  i, r['event_ns'], t.max(), r['event_ns']-t.max(), same, gap)
    print('old same by segment, overlap, intersection', sorted(pos.items()), overlap, both)
    if archive is None:
        return
    check(audit.extract(archive) == old, 'original archive vs public subset')
    with zipfile.ZipFile(archive) as z:
        original = json.loads(gzip.decompress(z.read('phases.json.gz')))['data']['rows']
    for i in (167, 609):
        p = audit.decoded(original[i]['stamps']).reshape(170, 22).astype(np.int64)
        before = p[:, 5].min() - p[:, 3].max()
        bound = rows[i]['event_ns'] - (p[:, 13].max() - p[:, 3].max())
        print('id, pre-to-first ns, conditional lower bound ns', i, before, max(0, bound))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--archive', type=Path, help='optional original graph timing ZIP')
    historical(ap.parse_args().archive)
    full = collect()
    rows = [r for r in full if r['arm'] != 'scalar']
    controls = [r for r in full if r['arm'] == 'scalar']
    check(len(rows) == 960 and len(controls) == 160, 'strata')
    for name, subset in [('matrix', rows), ('scalar', controls)]:
        print(name, 'inside and outside (late, total)', counts(subset))
        for field in ('gap', 'elapsed', 'last'):
            print(field, 'positive, reverse', sum(x[field] > 100000 for x in subset),
                  sum(x[field] < -100000 for x in subset))
    for key in ('batch', 'seed', 'us', 'arm', 'dense'):
        for value in sorted({r[key] for r in rows}):
            group = [r for r in rows if r[key] == value]
            print(key, value, counts(group), 'mean pre, matrix, total us',
                  np.round([np.mean([x[k] for x in group])/1000 for k in ('pre','matrix','total')], 3))
    for l, h in [(1600, 1750), (1650, 1750), (1650, 1800), (1650, 1850), (1600, 1800), (1700, 1800)]:
        print('window', l, h, counts(rows, l, h), 'complementary masks', match(rows, 'inv', l, h))
    print('same mask across densities', match(rows, 'dense'))
    for dense in (0, 1):
        print('density', dense, match([r for r in rows if r['dense'] == dense], 'inv'))
    print('late and common >400 us',
          Counter((r['gap'] > 100000, r['common'] > 400000) for r in rows))
    print('no common >400 us', counts([r for r in rows if r['common'] <= 400000]))
    for rate in (0.415, 2375e3/(170*32768), 3352e3/(170*32768)):
        print('normalized rate, FP4 equivalent TOPS', round(rate, 7), round(rate*170*32768/1000, 4))


if __name__ == '__main__':
    main()
