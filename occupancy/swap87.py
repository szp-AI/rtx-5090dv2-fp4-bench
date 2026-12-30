"""Offline R87 position swaps. Reads only a pinned public coefficient table."""
from collections import Counter
from hashlib import sha256
from itertools import combinations, permutations
from pathlib import Path
import json
import subprocess
import sys

TAGS = ('q0', 'c8x64', 'm2l', 'm2h', 'm2e', 'm4l', 'm4h', 'm4e')
OFFSET = (0, 2, 3, 4, 5, 7, 1, 6)
WIDTHS = (64, 128, 256)
P = (0, 1, 2, 4, 3, 7, 5, 6)
CERT = '24f16b7d82889264902ee5c8d4c4d9527e6c9a32f5cee1185e8fe3137fb02df5'


def need(condition, message):
    if not condition:
        raise ValueError(message)


def square(i, h, variant):
    """Return program IDs at each of the 64 wall-clock slots."""
    if variant:
        positions = [(P[t ^ i ^ (0, 4, 2)[h]] + (0, 4, 0)[h]) % 8 for t in range(8)]
        ring = [positions.index(j) for j in range(8)]
    else:
        ring = [(i + 3*h + (1+2*((i+h) % 4))*j) % 8 for j in range(8)]
    return [ring[(r+z) % 8] for r in range(8) for z in OFFSET]


def coverage(groups):
    history, adjacent = Counter(), Counter()
    for q in groups:
        for j in range(64):
            if j % 8 >= 2:
                history[q[j-2], q[j-1]] += 1
            if j % 8:
                adjacent[q[j-1], q[j]] += 1
    return [len(history), len(adjacent)]


def inspect(variant, W, scale):
    plain = []
    blocks = {}
    last = [2, 3]  # final warmup
    boundary = [0, 0]
    for i, order in enumerate(permutations(range(3))):
        for h in order:
            q = square(i, h, variant)
            prev = Counter((q[j-2], q[j-1]) for j in range(64) if j % 8 >= 2)
            need(len(prev) == 16 and set(prev.values()) == {3}, 'histories')
            for k in range(8):
                need(len(set(q[8*k:8*k+8])) == len(set(q[k::8])) == 8, 'Latin')
            blocks[i, h] = q
            plain.append([i+3, WIDTHS[h], q])
    for q in [row[2] for row in plain]+[list(range(8))]:  # first profile prefix
        boundary[0] += last[-1] == q[0]
        boundary[1] += (last[-2] == q[0]) + (last[-1] == q[1])
        last = q[-2:]
    counts = Counter()
    matches = []
    widths = []
    for h, width in enumerate(WIDTHS):
        groups = [blocks[i, h] for i in range(6)]
        widths.append(coverage(groups))
        rings = [g[::8] for g in groups]
        for t in range(2, 8):
            pairs = []
            for b in (0, 1):
                pos = [(r.index(b), r.index(t)) for r in rings]
                swapped = [[i, j] for i, j in combinations(range(6), 2) if pos[i] == pos[j][::-1]]
                pairs.append(swapped)
                if variant:
                    need(len(swapped) == 2 and len(set(sum(swapped, []))) == 4, 'two swaps')
                # Check unrounded estimates with a shared position signal
                # and an input-specific nuisance for each ordered history.
                for i, j in swapped:
                    net = 0
                    for a in (i, j):
                        ref, arm = pos[a]
                        q = groups[a]
                        for k, slot in enumerate(s for s in range(64) if s % 8 >= 2):
                            shared = (slot*123457 + 5000*h) % 900001 - 450000
                            nuisance = (a+1)*(8*q[slot-2]+q[slot-1])*2000
                            y = 30600000 + shared + nuisance - 900000*(q[slot] == t)
                            net += (W[ref][k]-W[arm][k])*y
                    need(net == 2*scale*900000, 'exact recovery')
            matches.append([width, t, pairs])
            for omit in range(6):
                hits = [sum(omit not in pair for pair in v) for v in pairs]
                counts[tuple(hits)] += 1
    hist = {str(x)+str(y): n for (x, y), n in sorted(counts.items())}
    expected = ({'11': 72, '22': 36} if variant else
                {'01': 32, '02': 22, '10': 32, '20': 22})
    need(hist == expected, 'subset coverage')
    need(boundary == ([0, 0] if variant else [1, 1]), 'boundary')
    need(widths == ([[54, 56]] if variant else [[48, 48]])*3, 'width coverage')
    total = coverage([q for _, _, q in plain])
    need(total == ([56, 56] if variant else [48, 48]), 'pooled coverage')
    return dict(plain=plain, pairs=matches, subsets=hist, edges=boundary,
                by_width=widths, pooled=total)


def run(path):
    raw = path.read_bytes()
    need(sha256(raw).hexdigest() == CERT, 'wrong R87 table')
    coeff = json.loads(raw)
    need(tuple(coeff['layout']) == OFFSET, 'layout')
    W = [[0]*48] + coeff['inverse'][-7:]
    reports = [inspect(flag, W, coeff['scale']) for flag in (False, True)]
    check = subprocess.check_output(['node', Path(__file__).with_suffix('.cjs'), path],
                                    input=json.dumps(reports).encode(), timeout=45)
    need(json.loads(check) == [2304, 432, 72], 'Node replay')
    return dict(device_run=False, tags=TAGS, original=reports[0], alternative=reports[1])


if __name__ == '__main__':
    print(json.dumps(run(Path(sys.argv[1])), separators=(',', ':')))
