"""Equal-work scans of individual R57 blocks. Run with python -I -B block.py RELEASE.

Each marker interval brackets 8 warps x 64 x 32 matrix instructions.
The local reference rate divides the FP4 target equally among 170 blocks.
Other types are compared only at that instruction rate. Windows can overlap.
No time alignment between blocks, PM bins, or separate runs is assumed.
"""

from collections import Counter
import gzip
from hashlib import sha256
from itertools import accumulate
import json
from pathlib import Path
import sys


DIGESTS = {
    "fp4": "9c57a22cc2833e4156e29742d161eef3ee35165e86dcb235013fcb53ff3dda2b",
    "int8": "4ef93cb9f1e7763a136e4b0b5d43388d6e957b09714b9e873687b53d81fb6a0b",
    "h16": "60e7f7cd00ad30c9e42a75ec9297f4a1a74ac9651b5a396134184fb8ba24b4aa",
    "h32": "a6eacef1229f3f27968a88141b06829820300bfa59677d80a1a3e5f26cae4ffe",
}
RUNS = {"count": 3, "eligible": 2, "issue": 2, "pipe": 2}
BLOCKS, SEGMENTS, TICK_NS = 170, 128, 32
INSTRUCTIONS = 8 * 64 * 32
TARGET = 3352 * 1000  # FP4 logical ops/ns across the device
DIVISOR = BLOCKS * 32768
LONG_NS = 150_000


def intervals(release, kind):
    raw = (Path(release) / "r57" / (kind + ".json.gz")).read_bytes()
    if sha256(raw).hexdigest() != DIGESTS[kind]:
        raise ValueError(f"{kind}: R57 checksum mismatch")
    data = json.loads(gzip.decompress(raw))
    if {name: len(runs) for name, runs in data.items()} != RUNS:
        raise ValueError(f"{kind}: unexpected run counts")
    for runs in data.values():
        for _, rows in runs:
            if len(rows) != BLOCKS or min(row[0] for row in rows) != 0:
                raise ValueError(f"{kind}: invalid block count or origin")
            for row in rows:
                if (len(row) != SEGMENTS + 1 or any(type(t) is not int for t in row)
                        or min(row[1:]) <= 0):
                    raise ValueError(f"{kind}: invalid marker row")
                # The first value is the offset from the earliest block.
                yield [n * TICK_NS for n in row[1:]]


def scan(release, kind):
    # For integer ns, t <= floor(width * instructions * divisor / target)
    # is exactly the desired comparison, including equality.
    budget = [w * INSTRUCTIONS * DIVISOR // TARGET for w in range(SEGMENTS + 1)]
    windows = [0] * (SEGMENTS + 1)
    blocks = [0] * (SEGMENTS + 1)
    fastest = [None] * (SEGMENTS + 1)
    single_hist, longest_hist, starts = Counter(), Counter(), Counter()
    following = []
    min_peak = None
    total_ns = long_ns = long_count = 0
    for dt in intervals(release, kind):
        end = list(accumulate(dt, initial=0))
        total_ns += end[-1]
        for t in dt:
            if t >= LONG_NS:
                long_ns += t
                long_count += 1
        # Smallest possible largest single segment in any 52-segment window.
        peak = min(max(dt[i:i + 52]) for i in range(SEGMENTS - 52 + 1))
        min_peak = peak if min_peak is None else min(min_peak, peak)
        longest = 0
        for w in range(1, SEGMENTS + 1):
            spans = [b - a for a, b in zip(end, end[w:])]
            best = min(spans)
            if fastest[w] is None or best < fastest[w]:
                fastest[w] = best
            limit = budget[w]
            count = sum(t <= limit for t in spans) if best <= limit else 0
            windows[w] += count
            if count:
                blocks[w] += 1
                longest = w
            if w == 1:
                single_hist[count] += 1
            if w == 51 and count:
                for i, t in enumerate(spans):
                    if t <= limit:
                        starts[i] += 1
                        if i + w < SEGMENTS:
                            following.append(dt[i + w])
        longest_hist[longest] += 1

    n = sum(single_hist.values())
    widths = [
        dict(width=w, windows=n * (SEGMENTS + 1 - w), fast_windows=windows[w],
             fast_blocks=blocks[w], best_ns=fastest[w])
        for w in range(1, SEGMENTS + 1)
    ]
    best_w = 52
    for w in range(53, SEGMENTS + 1):
        # Maximize width / best_ns. Keep the shortest width in a tie.
        if w * fastest[best_w] > best_w * fastest[w]:
            best_w = w
    return dict(
        blocks=n, segments=n * SEGMENTS, fast_segments=windows[1],
        fast_segments_per_block=dict(sorted(single_hist.items())),
        longest_per_block=dict(sorted(longest_hist.items())),
        sum_block_ns=total_ns, long_segments=long_count, sum_long_ns=long_ns,
        widths=widths, best_ge52=widths[best_w - 1],
        fast_ge52=sum(windows[52:]), windows_ge52=sum(v["windows"] for v in widths[51:]),
        fast51_starts_zero_based=dict(sorted(starts.items())),
        after_fast51=dict(count=len(following), min_ns=min(following, default=None),
                          max_ns=max(following, default=None)),
        min_peak52_ns=min_peak,
    )


def report(release):
    return {
        "basis": dict(blocks_per_run=BLOCKS, segments_per_block=SEGMENTS, tick_ns=TICK_NS,
                      matrix_instructions_per_segment=INSTRUCTIONS,
                      reference_instructions_per_block_ns=[TARGET, DIVISOR],
                      long_min_ns=LONG_NS, sha256=DIGESTS),
        "kinds": {kind: scan(release, kind) for kind in DIGESTS},
    }


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python -I -B block.py RELEASE")
    print(json.dumps(report(sys.argv[1]), separators=(",", ":")))
