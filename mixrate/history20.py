"""Synthetic R62 batch durations only. Usage: python -I -B history20.py LEFT

LEFT is the r62 directory. Read only its frozen targets.json. No execution,
telemetry, device eligibility or complete receipt is simulated. A lag counts
physical batches including primers, not individual launches. Both clocks are
assigned the same duration. Only the four-launch batches can be scored.
"""
from collections import Counter
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import sys


PIN = '36ea5dcbfd24406162c7a721f0c6d2248d7357beec8a7c4c3f9078d59db5a567'
THREADS = 512  # The history bit uses block size, ignoring order and image names.
OPS = 70_093_866_270_720
BASE = 128_000_000
DELAY = 8_000_000
RING5 = '00000100011001010011101011011111'


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def extended(schedule):
    """Four predecessors plus one score, once per input and direction.

    Retain the first 78 batches, input order and order of the two sides.
    This longer mathematical control is not a proposed device protocol.
    """
    plan = schedule[:78]
    for rotation in range(8):
        seq = RING5[rotation:] + RING5[:rotation]
        for offset in (0, 10):
            _, index, side, _, _ = schedule[78 + 20 * rotation + offset]
            s = seq[::-1] if side else seq
            for j, bit in enumerate(s[-4:] + s):
                plan.append(['prime' if j < 4 else 'holdout', index, side,
                             'pick' if bit == '1' else 'q0', 4])
    return plan


def history_coverage(schedule, depth):
    """Verify actual preceding rows, including the unscored lead-in."""
    width = 1 << (depth + 1)
    expected = Counter(range(width))
    positions = {(side, p): Counter() for side in range(2) for p in range(8)}
    layers = set()
    for start in range(78, len(schedule), width + depth):
        group = schedule[start:start + width + depth]
        _, index, side, _, _ = group[0]
        layers.add((index, side))
        words = Counter()
        bits = []
        for j, (phase, n, direction, tag, count) in enumerate(group):
            need((n, direction, count) == (index, side, 4) and tag in ('pick', 'q0'),
                 'mixed layer')
            need(phase == ('prime' if j < depth else 'holdout'), 'phase')
            bits.append(int(tag == 'pick'))
            if j >= depth:
                word = sum(bits[j-k] << k for k in range(depth + 1))
                words[word] += 1
                positions[side, (j-depth) % 8][word] += 1
        need(bits[:depth] == bits[-depth:] and words == expected, 'layer coverage')
    need(layers == {(n, d) for n in range(3, 11) for d in range(2)}, 'input coverage')
    need(all(v == expected for v in positions.values()), 'position coverage')
    return width


def compare(rows, pick):
    # Orders of all pairs in the report are [q0, pick]. History cells are
    # 00, 01, 10, 11 in (lag 1, lag 4) order. XOR combines the middle two.
    cells = [[r for r in rows if r[2] == tag] for tag in ('q0', pick)]
    size = len(cells[0])
    need(size > 0 and size == len(cells[1]) and len(rows) == 2 * size, 'arm count')
    hist = [[sum(r[3] == code for r in arm) for code in range(4)] for arm in cells]
    times = [sum(r[4] for r in arm) for arm in cells]
    q, p = times
    work = 4 * OPS * size
    # Independently cross-multiply the two strict cutoffs in audit12.py.
    gain = 100_000 * (q - p) > 2244 * p
    absolute = 100 * work > 231178 * 1000 * p
    return dict(batches_each=size, lag1=[v[2]+v[3] for v in hist],
                lag4=[v[1]+v[3] for v in hist], joint=hist,
                xor=[v[1]+v[2] for v in hist], ns=times,
                tops=[work / (1000 * t) for t in times],
                gain_pct=float(100 * Fraction(q-p, p)), gain=gain, absolute=absolute)


def model(schedule, names, depth, delay):
    width = history_coverage(schedule, depth)
    screen = {name: [0, 0] for name in names}
    slots = Counter()
    pick = None
    bits, scored = [], []
    for i, (phase, index, side, tag, count) in enumerate(schedule):
        if i == 78:
            need(slots == Counter((t, n, s) for t in names for n in (1, 2)
                                  for s in (0, 1)), 'screen coverage')
            pick = min((max(v), sum(v), t) for t, v in screen.items() if t != 'q0')[2]
        if tag == 'pick':
            tag = pick
        need(tag in names, 'unknown image')
        bits.append(int(names[tag]['nt'] == THREADS))
        if i < 26:
            need(count == 1 and phase == ('layout' if i < 13 else 'warm'), 'lead-in')
            continue  # These physical rows count as history but have no score.
        need(count == 4, 'four-launch batch')
        code = 2 * bits[i-1] + bits[i-4]
        duration = BASE + delay * (code in (1, 2))
        if phase == 'screen':
            slots[tag, index, side] += 1
            screen[tag][side] += duration
        elif phase == 'holdout':
            scored.append((index, side, tag, code, duration))
    split = [compare([r for r in scored if r[1] == s], pick) for s in (0, 1)]
    combined = compare(scored, pick)
    return dict(depth=depth, words_per_layer=width, batches=len(schedule),
                launches=sum(r[4] for r in schedule), delay_ns=delay, pick=pick,
                screen_totals_ns=screen, side=split, combined=combined,
                signal_if_eligible=any(c['gain'] or c['absolute'] for c in split))


def run(left):
    raw = (left / 'targets.json').read_bytes()
    need(sha256(raw).hexdigest() == PIN, 'unrecognized R62 plan')
    doc = json.loads(raw)
    plan, names = doc['schedule'], doc['arms']
    need(doc['shape']['logical_ops'] == OPS and len(plan) == 238 and
         sum(r[4] for r in plan) == 874 and len(names) == 13, 'original shape')
    clean = model(plan, names, 2, 0)
    original = model(plan, names, 2, DELAY)
    control = model(extended(plan), names, 4, DELAY)
    need(all(r['pick'] == 'p16a0132u32' for r in (clean, original, control)), 'rank')
    need(not clean['signal_if_eligible'] and not control['signal_if_eligible'] and
         original['signal_if_eligible'], 'conditional trigger')
    for c in original['side']:
        need(all(c[key][0] == c[key][1] for key in ('lag1', 'lag4')), 'marginal')
    need([c['xor'] for c in original['side']] == [[27, 15], [12, 26]] and
         original['combined']['gain_pct'] < 0, 'XOR contrast')
    need(all(c['joint'] == [[32]*4]*2 for c in control['side']), 'control balance')
    return dict(synthetic=True, device_run=False, receipt=False, eligibility=None,
                qualification=None, plan_sha256=PIN, history_threads=THREADS,
                base_batch_ns=BASE, pair_order=['q0', 'pick'], clocks_identical=True,
                no_delay=clean, original=original, four_prior_control=control)


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('usage: python -I -B history20.py LEFT')
    print(json.dumps(run(Path(sys.argv[1])), sort_keys=True, separators=(',', ':')))
