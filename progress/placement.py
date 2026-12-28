"""Offline phase alignment of the existing R49 common marker gaps.

python -I -B placement.py RELEASE

The gap list and its threshold are R49's. Only the segment indices and
screen-order positions are reported here. A common ordinal means all paths
were bracketed by the same marker numbers, not that the device was idle.
run is the public R46 row number. ordinal and position are zero-based within
the run and the four observed launches for that input, respectively.
"""
from bisect import bisect_left, bisect_right
from collections import Counter
import gzip
from hashlib import sha256
from itertools import pairwise
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from entry import load, require

PIN = 'a33ad22c196ea5ef1ae31fae4186ddcf83477c8c6001c544a9444bc3ec344223'
CUT = 150_000


def locate(paths, left, right):
    buckets = Counter()
    for t in paths:
        # Last marker at or before the left edge, first at or after the
        # right. There must be no intervening endpoint on this path.
        j = bisect_right(t, left)-1
        require(0 <= j < 128 and bisect_left(t, right) == j+1)
        buckets[j] += 1
    require(sum(buckets.values()) == 1360)
    return dict(distinct=len(buckets), first_j=min(buckets), last_j=max(buckets),
                largest=max(buckets.values()), coherent=len(buckets) == 1)


def report(root):
    path = root/'r49/gaps.json.gz'
    raw = path.read_bytes()
    require(not path.is_symlink() and sha256(raw).hexdigest() == PIN)
    records = json.loads(gzip.decompress(raw))['records']
    runs, grids = load(root)
    actual = [(i, row, grid) for i, row, grid in grids if row['phase'] == 'observed']
    require(len(records) == len(actual) == 16)
    rows = []
    for base, (i, row, grid) in zip(records, actual, strict=True):
        require((base['run'], base['kind'], base['blocks'], base['wall_ns'], base['ops']) ==
                (i, row['kind'], row['requested'], row['wall_ns'], row['ops']))
        require(all(r['phase'] == 'observed' and r['seed'] == row['seed'] and
                    r['kind'] == row['kind'] for r in runs[i-i%4:i-i%4+4]))
        paths = [v for group in grid for v in group]
        lo, hi = max(t[0] for t in paths), min(t[-1] for t in paths)
        require(lo == base['first_ns'] < base['last_ns'] == hi)
        markers = sorted({v for t in paths for v in t if lo <= v <= hi})
        gaps = [(a, b) for a, b in pairwise(markers) if b-a >= CUT]
        require(gaps == [(g['left_ns'], g['right_ns']) for g in base['gaps']])
        require(sum(b-a for a, b in gaps) == base['total_ns'])
        for n, (a, b) in enumerate(gaps):
            require(b-a == base['gaps'][n]['width_ns'])
            rows.append(dict(run=i, kind=row['kind'], blocks=row['requested'],
                             ordinal=n, position=i%4, **locate(paths, a, b)))
    mixed = [r for r in rows if not r['coherent']]
    require(len(rows) == 15 and mixed)
    return dict(rows=rows, summary=dict(gaps=len(rows), same=len(rows)-len(mixed),
        mixed=len(mixed), min_distinct_mixed=min(v['distinct'] for v in mixed),
        max_distinct_mixed=max(v['distinct'] for v in mixed),
        max_bucket_mixed=max(v['largest'] for v in mixed)))


if __name__ == '__main__':
    if len(sys.argv) != 2 or not (sys.flags.isolated and sys.dont_write_bytecode):
        raise SystemExit('Usage: python -I -B placement.py RELEASE')
    try:
        print(json.dumps(report(Path(sys.argv[1]).resolve()), separators=(',', ':')))
    except (ValueError, OSError, KeyError, TypeError, IndexError):
        raise SystemExit('Could not match the public marker grids and R49 gaps.') from None
