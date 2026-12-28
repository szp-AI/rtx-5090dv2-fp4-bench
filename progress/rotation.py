"""Offline only. Generate and check marker/placement orders for the R38 geometry.

Each row is [kind, input index, group, position, requested blocks, detail].
A position of -1 establishes the first predecessor and is never scored.
This schedule contains no measurements. It does not launch or bind a device.
"""
from collections import Counter
from itertools import product
import json
import sys


KINDS = ('int8', 'fp4')
ARMS = tuple(product((1, 2, 4, 8), (0, 1)))
STEPS = (0, 1, 7, 2, 6, 3, 5, 4)


def order():
    # The directed differences modulo eight visit each nonzero residue
    # exactly once. Repeating the first arm contributes difference zero.
    for kind, seed, turn in product(KINDS, range(2), range(8)):
        sequence = [ARMS[(turn+x) % 8] for x in STEPS]
        if seed:
            sequence.reverse()
        for i, arm in enumerate([sequence[0], *sequence]):
            yield [kind, seed, turn, i-1, *arm]


def check(rows):
    if len(rows) != 288:
        raise ValueError('plan size')
    good = list(order())
    if json.dumps(rows) != json.dumps(good):
        raise ValueError('noncanonical order')
    for kind, seed in product(KINDS, range(2)):
        group, position, previous, leads = (Counter() for _ in range(4))
        for i, (op, k, turn, pos, blocks, detail) in enumerate(rows):
            if (op, k) != (kind, seed):
                continue
            now = blocks, detail
            if pos < 0:
                leads[now] += 1
                continue
            group[turn, now] += 1
            position[pos, now] += 1
            previous[tuple(rows[i-1][-2:]), now] += 1
        cells = Counter(product(range(8), ARMS))
        if (group != cells or position != cells or leads != Counter(ARMS)
                or previous != Counter(product(ARMS, repeat=2))):
            raise ValueError('unbalanced schedule')


if __name__ == '__main__':
    if len(sys.argv) != 1:
        raise SystemExit('usage: python -I -B rotation.py')
    rows = list(order())
    check(rows)
    print(json.dumps(rows, separators=(',', ':')))
