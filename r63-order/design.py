"""Audit the pinned R63 order and emit a separate, offline design."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

PIN = '31d897df10d51d44575144ae09bc6f0e20344371381ab2e694f257fc07dfad88'
# Indexed by input appearance, then by original side ID, not execution order.
PAIRS = [
    ('10100101101', '00011110000'),
    ('01101001011', '01111000011'),
    ('01011010010', '10000111100'),
    ('10010110100', '11100001111'),
    ('11000011110', '01001011010'),
    ('11110000111', '11010010110'),
    ('00001111000', '10110100101'),
    ('00111100001', '00101101001'),
]


def need(ok, why):
    if not ok:
        raise ValueError(why)


def windows(row):
    return [int(row[i:i+4], 2) for i in range(8)]


def slots(pair):
    for side, row in enumerate(pair):
        for i, word in enumerate(windows(row)):
            yield 'suffix', side, i, word % 8
            yield 'position', i, word
            yield 'adjacent', side, i//2, word


def drift(pair):
    return abs(sum(i for row in pair for i, b in enumerate(row[3:]) if b == '1') - 28)


def search():
    masks = defaultdict(list)
    for bits in product('01', repeat=11):
        row = ''.join(bits)
        if row[3:].count('1') != 4:
            continue
        words = set(windows(row))
        if len(words) == 8:
            masks[sum(1 << w for w in words)].append(row)
    pairs = [(a, b) for key, group in masks.items() for a in group
             for b in masks.get(key ^ 65535, ())]
    need(all(pair in pairs for pair in PAIRS), 'input coverage')
    cover = Counter(s for pair in PAIRS for s in slots(pair))
    need(len(cover) == 384 and max(cover.values()) == 1, 'position coverage')
    best = max(map(drift, PAIRS))
    better = [p for p in pairs if drift(p) < best]
    reach = len({s for p in better for s in slots(p)})
    need(reach < 384, 'lower bound')
    hist = Counter(''.join(str(len({w % 8 for w in windows(r)})) for r in pair)
                   for pair in pairs)
    return dict(input_pairs=len(pairs), reversed_tails=sum(a[3:] == b[:2:-1] for a,b in pairs),
                suffix_counts=dict(hist), max_D=best, strictly_better_pairs=len(better),
                reachable_slots=reach, covered_slots=len(cover))


def revised(rows):
    new = rows[:78]
    for g in range(16):
        group = rows[78+10*g:88+10*g]
        _, index, side, _, _ = group[0]
        need(all(r[1:3] == [index, side] and r[4] == 4 for r in group), 'group')
        for i, bit in enumerate(PAIRS[g//2][side]):
            new.append(['prime' if i < 3 else 'holdout', index, side,
                        'pick' if bit == '1' else 'q0', 4])
    return new


def describe(rows):
    result = []
    # All non-q0 arms in this plan use 256 threads, including the last screen.
    bits = [int(r[3] != 'q0') for r in rows]
    for side in (0, 1):
        ids = [i for i, r in enumerate(rows) if r[0] == 'holdout' and r[2] == side]
        need(Counter(bits[i] for i in ids) == {0:32, 1:32}, 'arm sizes')
        hits = [sum(bits[i-3] for i in ids if bits[i] == b) for b in (0, 1)]
        support = defaultdict(set)
        for i in ids:
            if rows[i-1][0] == 'holdout':  # drop first position in both designs
                support[tuple(bits[i-3:i])].add(bits[i])
        need(len(support) == 8, 'histories')
        # For equal work the relative rate equals baseline time / candidate time.
        q, p = hits
        k = 25000*q - 25561*p
        first = 561*32*124000000//k + 1 if k > 0 else None
        ratios = [(32*t + 10000000*q)/(32*t + 10000000*p) for t in (124000000,123999000)]
        result.append(dict(hits_q0_pick=hits, first_wall_ns=first,
                           ratios_10ms=[round(x, 10) for x in ratios],
                           histories_with_both_after_first=sum(len(z) == 2 for z in support.values())))
    n = sum(r[4] for r in rows)
    return dict(batches=len(rows), launches=n, words=n*4177920,
                scored=sum(r[4] for r in rows if r[0] == 'holdout'), sides=result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('release', type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--dump', action='store_true')
    group.add_argument('--check', type=Path)
    args = parser.parse_args()
    raw = (args.release/'r63'/'targets24.json').read_bytes()
    need(sha256(raw).hexdigest() == PIN, 'pinned plan')
    plan = json.loads(raw)
    need(all(v['nt'] == (128 if k == 'q0' else 256) for k,v in plan['arms'].items()), 'nt')
    original = plan['schedule']
    new = revised(original)
    result = dict(offline=True, target_sha256=PIN, search=search(),
                  original=describe(original), proposal=describe(new))
    if args.check:
        need(result == json.loads(args.check.read_bytes()), 'summary mismatch')
        print('Checked original order and paired design. No device data.')
    else:
        print(json.dumps(dict(offline=True, schedule=new) if args.dump else result, indent=2))
