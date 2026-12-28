"""Offline, equal completed work per path within a single FP4 trace."""
import hashlib
import json
from pathlib import Path
import runpy
import sys

import numpy as np


def budget(w):
    # 1360 warps, 2048 instructions per warp and step, logical sparse work.
    return w * 1360 * 2048 * 32768 // 3352000


def fits(z, w, bound):
    """Does one interval of length bound contain w whole steps on EVERY row?"""
    starts, ends = z[:, :-w], z[:, w:]
    if not (ends - starts <= bound).any(axis=1).all():
        return False
    rows = np.arange(len(z))
    t = int(z[:, 0].min())
    while True:
        # For a window beginning at or after t, these are the earliest
        # possible choices. A later choice can only end later on that row.
        j = np.count_nonzero(starts < t, axis=1)
        if j.max() == starts.shape[1]:
            return False
        required = int(ends[rows, j].max()) - bound
        if required <= t:
            return True
        # All earlier starts fail on the row with the latest required end.
        t = required


def second_half(z):
    # By local work index, not by time. Keep every row on the same clock.
    z = z[:, 64:]
    local = same = common = 0
    for w in range(1, z.shape[1]):
        bound = budget(w)
        a, b = z[:, :-w], z[:, w:]
        if (b - a).min() <= bound:
            local = w
        if (b.max(axis=0) - a.min(axis=0)).min() <= bound:
            same = w
        if fits(z, w, bound):
            common = w
    return dict(maxLocal=local, maxSame=same, maxCommon=common)


def late_counts(a, b, first, last, width):
    # t is the window start. Containment is a closed interval [b-width,a].
    # Its maximum is reached at first or an entering endpoint.
    keep = b - a <= width
    lo = np.sort(b[keep] - width)
    hi = np.sort(a[keep])
    t = np.r_[first, lo[(first <= lo) & (lo <= last)]]
    lower = (lo.searchsorted(t, side="right") - hi.searchsorted(t)).max()
    # A positive intersection corresponds to (a-width,b). The maximum on
    # a nondegenerate domain occurs just to the right of first or an entry
    # strictly before last. At such a right limit exclude exits at t.
    lo = np.sort(a - width)
    hi = np.sort(b)
    t = np.r_[first, lo[(first <= lo) & (lo < last)]]
    side = "right" if first < last else "left"
    upper = (lo.searchsorted(t, side=side) - hi.searchsorted(t, side="right")).max()
    return [int(lower), int(upper)]


def late(case, z):
    # By elapsed device time, not by local work index. Keep every segment.
    dur = int(z.max())
    if dur % 2 or dur < 2_000_000:
        raise ValueError("unexpected duration")
    a, b = z[:, :-1].ravel(), z[:, 1:].ravel()
    counts = [late_counts(a, b, dur//2, dur-L, L) for L in (500_000, 1_000_000)]
    return dict(case=case, dur_ns=dur, counts=counts)


def measure(case, warps, markers):
    z = np.asarray(markers, dtype=np.int64)
    if z.shape != (1360 // warps, 129) or z.min() != 0 or (np.diff(z) <= 0).any():
        raise ValueError("unexpected marker geometry")
    paths = len(z)
    local = same = common = hits = 0
    bw = bn = margin = None
    # Do not assume that success at width w implies success at w-1.
    for w in range(1, 129):
        bound = budget(w)
        span = z[:, w:] - z[:, :-w]
        fastest = int(span.min())
        if fastest <= bound:
            local = w
        if (z[:, w:].max(axis=0) - z[:, :-w].min(axis=0)).min() <= bound:
            same = w
        if fits(z, w, bound):
            common = w
        if w == 51:
            i, j = np.nonzero(span <= bound)
            slack = bound - fastest
        if w >= 52:
            hits += int(np.count_nonzero(span <= bound))
            if bw is None or fastest * bw < bn * w:
                bw, bn = w, fastest
            if margin is None or fastest - bound < margin:
                margin = fastest - bound
    steps = np.diff(z)
    peak = np.lib.stride_tricks.sliding_window_view(steps, 52, axis=1).max(axis=-1)
    keep = j + 51 < 128
    nxt = steps[i[keep], j[keep]+51]
    primary = dict(case=case, paths=paths, maxLocal=local, maxSame=same,
                   maxCommon=common, local51=len(j), start51=int((j == 0).sum()),
                   zeroTime51=int((z[i, j] == 0).sum()), localGE52=hits,
                   bestGE52=dict(w=bw, ns=bn), minimax52_ns=int(peak.min()))
    primary.update(secondHalf=second_half(z), slack51_ns=slack, deficitGE52_ns=margin,
                followCount=len(nxt), followMin_ns=int(nxt.min()) if len(nxt) else None,
                countGE52=paths * (77 * 78 // 2))
    return primary, late(case, z)


def report(root):
    # Follow the same trace selection as R58. sync.cjs decodes the captures
    # separately and does not use the Python decoder or this search.
    source = Path(root) / "r58/windows.py"
    pin = "bf5cabb7b083a06c4b83f793348e2e116a3a6849e130aaba20b9cb447c88921d"
    if source.is_symlink() or hashlib.sha256(source.read_bytes()).hexdigest() != pin:
        raise ValueError("unexpected R58 decoder")
    traces = runpy.run_path(str(source))["traces"]
    rows, elapsed = zip(*(measure(*trace) for trace in traces()))
    names = ("paths", "local51", "start51", "zeroTime51", "localGE52",
             "followCount", "countGE52")
    totals = {k: sum(row[k] for row in rows) for k in names}
    return dict(B51_ns=budget(51), B52_ns=budget(52), rows=rows, totals=totals, late=elapsed)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python -I -B synchrony.py RELEASE")
    print(json.dumps(report(sys.argv[1]), separators=(",", ":")))
