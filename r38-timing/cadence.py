"""CPU-only cadence sensitivity for the two public occupancy screens.

python -I -B cadence.py [--occupancy ../occupancy]

Equal synthetic launches. Only a due guard consumes time. The tested quantity
is attribution of the complete include_start..checked_ns span to the current
arm. It is never substituted for wall_ns, an event, or a qualification result.
"""
import argparse
from collections import Counter
from fractions import Fraction
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

MS = 1_000_000
PERIOD = 205 * MS
HIT = 7_500_000
LIMIT = 100_000 * MS
BODY = range(30 * MS, 34 * MS + 1, MS // 2)
READ = range(MS, 4 * MS + 1, MS // 2)
LAYERS = list(product((3, 4), (0, 1), (0, 1)))
PAIRS = ((14, 29), (14, 0))
SOURCE = '90739eff8ec55fe8bb2ee8350700e745a078eba8333d8f0bc7b6d099f930639c'


def require(test):
    if not test:
        raise ValueError('unexpected schedule or cadence invariant')


def plans(directory):
    # Only the pinned public Python module, run as a library. Its two plan
    # functions are pure. Do not call checks(), main(), or any driver method.
    path = directory / 'residency.py'
    text = path.read_text(encoding='utf-8')
    require(sha256(text.encode()).hexdigest() == SOURCE)
    module = {'__name__': 'offline_schedule', '__file__': str(path)}
    exec(compile(text, 'residency.py', 'exec'), module)
    require(module['PAIRS'] == PAIRS)
    for name, n, each in [('ring-v1', 646, 32), ('paired-four-v1', 1286, 64)]:
        rows, count = module['trial_plan'](name)
        require(len(rows) == n and count == 16 * each)
        slots = []
        for phase, index, side, pair, _, _, kib in rows:
            if phase == 'score':
                cell = LAYERS.index((index, side, pair))
                slots.append(2 * cell + PAIRS[pair].index(kib))
            else:
                slots.append({'layout': 16, 'warm': 17, 'prime': 18}[phase])
        require(Counter(slots) == Counter(dict(enumerate([each]*16 + [3, 3, 4*each]))))
        yield name, slots, each


def partitions(body, read):
    # Until the first due guard, offsets are j*(body+read)+{0,body}.
    # After it, elapsed times since the last sample start no longer depend
    # on initial age. Thus every integer ns in one closed interval has the
    # same guard decisions. An age >= PERIOD always samples at the first guard.
    cuts = {HIT, PERIOD + 1}
    for start in range(0, PERIOD - HIT + 1, body + read):
        for elapsed in (start, start + body):
            if PERIOD - elapsed > HIT:
                cuts.add(PERIOD - elapsed)
    bounds = sorted(cuts)
    for a, b in zip(bounds, bounds[1:]):
        yield a, b - 1


def trace(slots, body, read, age):
    # Relative to the start of forced sample 13. Each of the first twelve
    # idle checks follows a one-second wait. Assume 1 ms between the forced
    # checks outside rows (12->13, last row->final, final->after release).
    origin = 12 * (1000 * MS + HIT) + MS
    now, last = age, 0
    hits = [0] * 19
    pre = post = 0
    for slot in slots:
        entry = now
        if now - last >= PERIOD:
            last = now
            now += HIT
            hits[slot] += 1
            pre += 1
        # begin_ns .. end_ns: exactly body on either arm.
        now += body
        if now - last >= PERIOD:
            last = now
            now += HIT
            hits[slot] += 1
            post += 1
        now += read
    require(pre + post == sum(hits))
    require(now - age == len(slots)*(body + read) + sum(hits)*HIT)
    return hits, dict(pre=pre, post=post, normal=pre+post, total_samples=15+pre+post,
                      scored=sum(hits[:16]), layout=hits[16], warm=hits[17], prime=hits[18],
                      last_entry_ns=origin+entry, last_checked_ns=origin+now,
                      through_release_ns=origin+now+2*(MS+HIT))


def extend(ranges, key, value):
    lo, hi = ranges.get(key, (value, value))
    ranges[key] = [min(lo, value), max(hi, value)]


def simulate(name, slots, each):
    spans = {}
    layers = [dict(index=i, side=s, pair=p, KiB=PAIRS[p], ranges={})
              for i, s, p in LAYERS]
    extrema = [{} for _ in layers]
    cases = 0
    for body, read in product(BODY, READ):
        covered = 0
        for lo, hi in partitions(body, read):
            cases += 1
            covered += hi - lo + 1
            hits, first = trace(slots, body, read, lo)
            hits2, last = trace(slots, body, read, hi)
            require(hits2 == hits)
            for key, value in first.items():
                require(last[key] == value + (hi-lo if key.endswith('_ns') else 0))
                extend(spans, key, value)
                extend(spans, key, last[key])
            for j, layer in enumerate(layers):
                a, b = hits[2*j:2*j+2]
                wall = body * each
                ta = wall + read*each + a*HIT
                tb = wall + read*each + b*HIT
                extend(layer['ranges'], 'first_hits', a)
                extend(layer['ranges'], 'second_hits', b)
                extend(layer['ranges'], 'second_minus_first_ns', tb-ta)
                delta = Fraction(tb-ta, ta)
                for label, sign in (('min', -1), ('max', 1)):
                    if label not in extrema[j] or sign*delta > sign*extrema[j][label]:
                        extrema[j][label] = delta
                        layer[label] = dict(body_ns=body, read_ns=read,
                            initial_age_ns=[lo, hi], hits=[a, b], wall_ns=[wall, wall],
                            included_ns=[ta, tb], bias_pct=float(100*delta))
        require(covered == PERIOD - HIT + 1)
    return dict(profile=name, launches=len(slots), launches_each_per_layer=each,
                phases=dict(layout=3, warm=3, prime=4*each, score=16*each),
                checkpoints=13+2*len(slots)+2, forced_samples=15, phase_cells=cases,
                full_trace_ranges=spans, all_entries_below_100s=spans['last_entry_ns'][1]<LIMIT,
                official_wall_bias_pct=0, layers=layers)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--occupancy', type=Path,
                        default=Path(__file__).resolve().parent.parent / 'occupancy')
    args = parser.parse_args()
    report = dict(simulation=True, qualification=False, residency_lf_sha256=SOURCE,
        model=dict(body_ns=list(BODY), read_ns=list(READ), due_ns=PERIOD, sample_ns=HIT,
                   initial_age_ns=[HIT, PERIOD], entry_limit_exclusive_ns=LIMIT,
                   age='Since forced sample 13 started. Overdue ages map to 205 ms for decisions only.',
                   timing='All launches equal. Guard before and after body, then fixed readback. No jitter or retries.',
                   setup='12 idle waits of 1 s, 15 forced samples, 3 off-row gaps of 1 ms. Other setup omitted.',
                   diagnostic='Per-arm sum of checked_ns - include_start on score rows only.',
                   bias_pct='100 * (second included time / first included time - 1). Positive favors 14 KiB.',
                   extrema='Exact integer age cells per duration pair. Layer extrema need not occur together.'),
        profiles=[simulate(*plan) for plan in plans(args.occupancy)])
    print(json.dumps(report, separators=(',', ':'), allow_nan=False))


if __name__ == '__main__':
    main()
