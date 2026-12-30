"""CPU-only, pre-data sensitivity analysis for a companion eight-arm design."""
import json
from pathlib import Path
import subprocess
import sys
from itertools import permutations

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import history83 as h
from history83 import np, need

SIDES = ((0, 1, 3), (2, 4, 5))
CASES = [(s, w) for s in SIDES for w in h.WIDTHS]
PICK = (0, 2, 1, 3, 5, 4, 6, 7)


def reorder(blocks, order):
    """Rebuild actual two-job prefixes, including across boundaries."""
    need(sorted(order) == list(range(8)) and order[0] == 0 and order[-1] == 7, 'endpoints')
    prev = [2, 3]
    out = {}
    for key, old in blocks.items():
        new = []
        for r, src in enumerate(order):
            for c in range(8):
                i, _, _, rank, arm, _ = old[8*src+c]
                if any(arm == job[4] for job in new[-2:]):
                    return None
                new.append((i, r, c, rank, arm, tuple(prev[-2:])))
                prev.append(arm)
        need(len(new) == 64 and new[:8] == old[:8] and new[-2:] == old[-2:], 'edges')
        need(all(len({v[4] for v in new[j::8]}) == 8 for j in range(8)), 'columns')
        need(len({(v[-1][1], v[4]) for v in new if v[2]}) == 56, 'adjacent')
        out[key] = new
    return out


def fragile_count(rows):
    # A single dropped response lowers rank iff its full-model leverage
    # is 1. Count only losses exceeding the nuisance rank loss.
    columns = {}
    for k, (i, r, c, _, arm, hist) in enumerate(rows):
        for name in [('position', r, c), ('prefix', i, hist)]:
            columns.setdefault(name, np.zeros(len(rows)))[k] = 1
    nuisance = np.column_stack(list(columns.values()))
    arms = np.eye(8)[[v[4] for v in rows]]

    def loss(x):
        leverage = (x * np.linalg.pinv(x, rcond=1e-11).T).sum(axis=1)
        need(((abs(1-leverage) < 1e-9) | (leverage < 1-1e-6)).all(), 'ambiguous leverage')
        return abs(1-leverage) < 1e-9

    return int(sum(loss(np.column_stack([nuisance, arms])) & ~loss(nuisance)))


def stress(blocks):
    # Another adverse case. Recalculate counts from this order only.
    from collections import Counter, defaultdict
    counts = defaultdict(Counter)
    for (_, width), seq in blocks.items():
        if width == 64:
            for *_, arm, hist in seq:
                counts[hist][arm] += 1

    def bias(hist):
        c = counts[hist]
        v = 4*c[0] + 6*c[1] - 10*c[2]
        return 1400*((v > 0) - (v < 0))

    return bias


def run():
    base = h.design()
    candidates, selected = [], []
    for middle in permutations(range(1, 7)):
        order = (0, *middle, 7)
        blocks = reorder(base, order)
        if blocks is None:
            continue
        delay = stress(blocks)
        worst = peak = 0.
        lost = 0
        for s, w in CASES:
            rows = h.cell(blocks, w, s, False)
            need(len(rows) == 186 and h.exact_rank(rows) == 7, 'full rank')
            weights = h.weights(rows, delay)
            worst = max(worst, float(np.linalg.norm(weights, axis=1).max()))
            peak = max(peak, float(abs(weights).max()))
            lost += fragile_count(rows)
            if order == PICK:
                need(all(h.exact_rank(rows[:j]+rows[j+1:]) == 7
                         for j in range(len(rows))), 'single loss')
                selected.append([s, w, weights.tolist()])
        candidates.append([order, worst, peak, lost])
    candidates.sort(key=lambda row: row[1])
    need(len(candidates) == 15 and candidates[0][0] == PICK and
         candidates[0][-1] == 0 and len(selected) == 6, 'selection')
    picked = reorder(base, PICK)
    trials = h.synthetic(picked, stress(picked))
    need(sum(v[4] != old[4] for k in base for v, old in zip(picked[k], base[k])) == 576, 'order')
    result = subprocess.check_output(
        ['node', HERE / 'rows83.cjs'], input=json.dumps([candidates, selected, trials]).encode(), timeout=90)
    need(json.loads(result) == [15, 90, 16740, 72, 6], 'independent comparison')
    return dict(device_run=False, synthetic_us=trials, cases=candidates, order=PICK,
                contrasts=[[h.TAGS[b], h.TAGS[a]] for a, b in h.PAIRS], weights=selected)


if __name__ == '__main__':
    print(json.dumps(run(), separators=(',', ':')))
