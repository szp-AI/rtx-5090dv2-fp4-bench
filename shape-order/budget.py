"""Offline launch budget. Run python -I -B budget.py. No trace files or devices."""
from itertools import product
import json

MS = 1_000_000
HIT, PERIOD, LIMIT = 7_500_000, 205 * MS, 100_000 * MS
BODY = range(30 * MS, 34 * MS + 1, MS // 2)
READ = range(MS, 4 * MS + 1, MS // 2)
# Same convention as r38-timing/cadence.py. The start of forced check 13 is
# the reference for age. Twelve idle waits and their checks precede it.
ORIGIN = 12 * (1000 * MS + HIT) + MS
FINAL = 2 * (MS + HIT)
LAYERS, ROWS, ARMS = 8 * 2, 6, 7
JOINT = 14 + LAYERS * ROWS * (1 + 2 * ARMS)


def check(ok):
    if not ok:
        raise ValueError('cadence invariant')


def run(count, body, read, age):
    # Absolute decision deadlines, based on sample START, never completion.
    due = ORIGIN + PERIOD
    now = ORIGIN + age
    hits = 0
    for _ in range(count):
        entry, before = now, hits
        if now >= due:
            due = now + PERIOD
            hits += 1
            now += HIT
        now += body
        if now >= due:
            due = now + PERIOD
            hits += 1
            now += HIT
        now += read
    check(entry == ORIGIN + age + (count - 1) * (body + read) + before * HIT)
    check(now == ORIGIN + age + count * (body + read) + hits * HIT)
    return dict(last_entry_ns=entry, last_checked_ns=now, through_release_ns=now + FINAL,
                normal_before_last_entry=before, normal_samples=hits, total_samples=hits + 15)


def max_body(count, read, age=PERIOD):
    # Remove sampling costs from guard offsets, leaving j*(body+read)+{0,body}.
    # A feasible list of hits starts at offset >= PERIOD-age, and subsequent
    # offsets are separated by >= PERIOD-HIT. Taking the earliest eligible
    # guard greedily maximizes this count. Increasing body/read never reduces
    # any forward spacing, and increasing age relaxes the first threshold.
    # Hence last entry is monotone, with worst age PERIOD over the stated grid.
    def entry(b):
        return run(count, b, read, age)['last_entry_ns']
    lo, hi = 0, LIMIT // (count - 1) + 1
    check(entry(lo) < LIMIT <= entry(hi))
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if entry(mid) < LIMIT:
            lo = mid
        else:
            hi = mid
    good, bad = entry(lo), entry(hi)
    check(good < LIMIT <= bad)
    return dict(read_ns=read, max_uniform_body_ns=lo, last_entry_ns=good,
                entry_if_body_plus_one_ns=bad)


def budget(count, body, read):
    worst = run(count, body, read, PERIOD)
    # Uniform setup delay before the age reference leaves all subsequent
    # decisions unchanged. Distributed stalls may instead create more hits.
    # Prior to the first crossing of LIMIT, hit k cannot have started before
    # ORIGIN + k*PERIOD. Charging all such hits bounds that first crossing.
    max_hits = (LIMIT - 1 - ORIGIN) // PERIOD
    base = ORIGIN + PERIOD + (count - 1) * (body + read)
    margin = LIMIT - 1 - worst['last_entry_ns']
    safe = LIMIT - 1 - base - max_hits * HIT
    check(0 <= safe <= margin)
    return dict(body_ns=body, read_ns=read, **worst, max_extra_setup_ns=margin,
                sufficient_distributed_delay_budget_ns=safe)


def profile(count):
    # The same monotonicity applies to completed rows and the number of hits.
    # Use both extreme ages for each duration pair, including every first and
    # final row. Total samples include all 15 forced checks.
    grid = [run(count, b, r, a) for b, r, a in product(BODY, READ, (HIT, PERIOD))]
    spans = {k: [min(v[k] for v in grid), max(v[k] for v in grid)] for k in grid[0]}
    for k, bounds in spans.items():
        check(bounds == [grid[0][k], grid[-1][k]])
    return dict(launches=count, checkpoints=15 + 2 * count, grid_ranges=spans,
                all_grid_entries_below_limit=spans['last_entry_ns'][1] < LIMIT,
                budgets=[budget(count, b, r) for b, r in
                         [(30*MS, MS), (32*MS, 3*MS), (34*MS, 4*MS)]],
                worst_age_limits=[max_body(count, r) for r in READ])


def main():
    check(JOINT == 1454 and LAYERS * ROWS * ARMS == 672)
    # At equality the first pre-guard samples. One nanosecond earlier, the
    # first pre-guard misses, and a short synthetic body can trigger the post.
    check(run(1, 1, MS, PERIOD)['normal_samples'] == 1)
    check(run(1, 1, MS, PERIOD - 1)['normal_samples'] == 1)
    check(run(1, 1, MS, PERIOD - 2)['normal_samples'] == 0)
    check(run(2, PERIOD - HIT, MS, PERIOD)['normal_before_last_entry'] == 2)
    check(run(2, PERIOD - HIT - 1, MS, PERIOD)['normal_before_last_entry'] == 1)
    report = dict(simulation=True, qualification=False,
        joint_counts=dict(layout_and_warm=14, layers=LAYERS, row_prefix=LAYERS*ROWS,
                          preparation=LAYERS*ROWS*ARMS, scored=LAYERS*ROWS*ARMS),
        model=dict(body_grid_ns=list(BODY), read_grid_ns=list(READ), sample_ns=HIT,
                   due_ns=PERIOD, age_ns=[HIT, PERIOD], reference_ns=ORIGIN,
                   entry_limit_exclusive_ns=LIMIT, forced_samples=15,
                   max_normal_hits_before_limit=(LIMIT - 1 - ORIGIN) // PERIOD,
                   setup='12 idle waits of 1 s, 15 forced samples, 3 outside gaps of 1 ms. No other setup.',
                   timing='Two guards per physical launch, with fixed body between, then readback. Hits cost 7.5 ms.',
                   limit='Entry before the final pre-guard. Completion can be later. No device health claim.',
                   age='Time since forced sample 13 began. Beyond 205 ms, charge excess separately as setup.',
                   body_limit='Largest equal body for every launch at each fixed read cost and worst initial age.',
                   setup_budget='Exact extra time shifting the whole trace at worst age, excluding distributed stalls.',
                   distributed_budget='Conservative total extra delay before last entry with unchanged 205 ms rule. '
                                      'Includes setup. Do not add both budgets. No retries or extra forced checks.'),
        profiles=[profile(878), profile(JOINT)])
    print(json.dumps(report, separators=(',', ':'), allow_nan=False))


if __name__ == '__main__':
    main()
