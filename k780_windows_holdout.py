"""Independent default-clock holdout after 6f811f0. No power or frequency writes.
Freeze event and group windows [1650000,1800000) ns, exploratory event
boundary 1950000 ns, n=52 primary and n=51 transfer, short gaps <=128 us.
Do not tune the split on this batch. Test both orders and both treatments.
"""
import random

SEED = 73502061
N_VALUES = (51, 52)
GAPS = (-1, 0, 64, 128, 256, 512, 1024)


def plan(side):
    rng = random.Random(SEED)
    cases = [(n, tag, j) for n in N_VALUES for tag in ('int8', 'fp4') for j in range(12)]
    rng.shuffle(cases)
    out = []
    for n, tag, _ in cases:
        m = rng.randrange(1, 2**31)
        first = rng.randrange(2)
        gaps = list(GAPS)
        rng.shuffle(gaps)
        for inv in (first, first ^ 1):
            for g in (gaps if inv == first else gaps[::-1]):
                out.append((tag, n, g, m, inv))
    return out if side == 0 else out[::-1]


def run(b, result, path, folder):
    import k780_recovery as r
    r.check(folder is None, 'default only')
    result.update(short=True, seed=SEED, negative_and_positive=r.validate(b), stages=[])
    print('PASS preflight', flush=True)
    for side in (0, 1):
        s = dict(mhz=0, side=side, pure=r.pure(b, side))
        s['rows'] = r.run_rows(b, plan(side), True)
        result['stages'].append(s)
        print('side', side, len(s['rows']), flush=True)


if __name__ == '__main__':
    import k780_recovery as r
    cfg = r.parse(__doc__)
    r.check(cfg.controller is None, 'default frequency only')
    r.launch(cfg, r.prepare(cfg), runner=run)
