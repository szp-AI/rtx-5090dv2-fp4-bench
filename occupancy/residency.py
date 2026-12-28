"""Same-image SM120 occupancy control. Offline unless --device is explicit."""
from collections import Counter
from contextlib import ExitStack
from fractions import Fraction
from hashlib import sha256
from itertools import product
from pathlib import Path
from time import perf_counter_ns as clock
import argparse
import ctypes as ct
import gzip
import json
import math
import sys

NAME = 'c8x64'
MANIFEST = '1f6572af49f9d1623940b876f91f8c223c70d161529998b28cef5b6375e68542'
IMAGE = '2db95ed9545f9e23bb32b359f81d4d9579b3120a9b397e50bbcf523ce8fbc8a2'
WORDS, OPS = 510 * 128 * 64, 70_093_866_270_720
KIB = (0, 14, 29)
CAP = [6, 6, 3]
PAIRS = ((14, 29), (14, 0))
RING = (0, 0, 0, 1, 0, 1, 1, 1)


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def checks(root):
    src = root / 'r61'
    listing = src / 'SHA256SUMS'
    require(digest(listing) == MANIFEST, 'unrecognized R61 checkout, check LF')
    for line in listing.read_text('ascii').splitlines():
        h, name = line.split('  ')
        require(digest(src / name) == h, name)
    sys.path.insert(0, str(src))
    import review
    doc = review.frozen()
    arm = doc['arms'][NAME]
    require((arm['image'], arm['grid'], arm['nt'], arm['reg']) ==
            (IMAGE, 1020, 256, 40), 'kernel identity')
    require(1020 * 8 * 4 * 65536 * 32768 == WORDS * 2 * 128 * 65536 == OPS,
            'work')
    return doc


def schedule():
    for n in KIB:
        yield 'layout', 0, 0, -1, -1, -1, n
    for n in reversed(KIB):
        yield 'warm', 1, 0, -1, -1, -1, n
    # Complementary order by seed. Every rotation appears in each stratum.
    for index in (3, 4):
        for step in range(8):
            rotation = (step * 3 + index) % 8
            for side in (0, 1):
                rev = side ^ (index % 2)
                ring = RING[::-1] if rev else RING
                seq = ring[rotation:] + ring[:rotation]
                order = (step + side + index) % 2
                for pair in (order, 1 - order):
                    for pos in range(-2, 8):
                        yield ('prime' if pos < 0 else 'score', index, rev, pair,
                               rotation, pos, PAIRS[pair][seq[pos]])


def audit(plan):
    cells = Counter()
    for i, (phase, index, side, pair, rot, pos, n) in enumerate(plan):
        if phase != 'score':
            continue
        prior = plan[i-2:i]
        require(all(v[1:5] == (index, side, pair, rot) and v[5] == pos + j - 2
                    for j, v in enumerate(prior)), 'history missing')
        bits = tuple(PAIRS[pair].index(v[-1]) for v in prior + [plan[i]])
        cells[(index, side, pair, pos, *bits)] += 1
    expected = product((3, 4), range(2), range(2), range(8), range(2), range(2), range(2))
    require(cells == Counter(expected) and len(plan) == 646, 'schedule imbalance')
    return len(cells)


BALANCED = 'paired-four-v1'
ORIGINAL = 'ring-v1'
PRE_GUARD = '650ff35f0697e970ca7f8b920259860daf80272f8e9914ca30466ef65934d401'
PREVIOUS = 'cd27ac5dacd8328431e471644cc11c8807e59d382c59d903846db94f41efd5c6'


def turns():
    """Two complementary eight-shot orders sharing one four-shot lead-in."""
    for row in list(schedule())[:6]:
        yield row
    for index in (3, 4):
        for step in range(8):
            a, b, c = (step >> 2, (step >> 1) & 1, step & 1)
            seed = (a ^ b, a ^ c, b ^ c, a ^ b ^ c)
            for side in (0, 1):
                rev = side ^ (index % 2)
                s = seed[::-1] if rev else seed
                opposite = tuple(1-v for v in s)
                sequence = s + s + opposite + opposite + s
                order = (step + side + index) % 2
                for pair in (order, 1-order):
                    for j, bit in enumerate(sequence):
                        pos = j-4 if j<4 else (j-4)%8
                        yield ('prime' if j<4 else 'score', index, rev, pair, step,
                               pos, PAIRS[pair][bit])


def balanced_audit(plan):
    require(len(plan)==1286 and plan[:6]==list(schedule())[:6], 'turns header')
    cells, longer, physical, trend = Counter(), Counter(), Counter(), Counter()
    for start in range(6, len(plan), 20):
        group = plan[start:start+20]
        key = group[0][1:5]
        index, side, pair, rotation = key
        require(0<=rotation<8 and all(row[1:5]==key for row in group), 'mixed turn')
        bits = tuple(PAIRS[pair].index(row[-1]) for row in group)
        require(sum(bits[4:])==8 and sum(j*b for j,b in enumerate(bits[4:]))==60,
                'within-turn drift')
        for j, (phase, *_, pos, kib) in enumerate(group):
            if j<4:
                require(phase=='prime' and pos==j-4, 'turn lead-in')
                continue
            require(phase=='score' and pos==(j-4)%8, 'turn position')
            cells[index,side,pair,pos,*bits[j-3:j+1]] += 1
            longer[index,side,pair,pos%4,*bits[j-4:j+1]] += 1
            physical[index,side,pair,j-4,bits[j]] += 1
            for power in range(4):
                trend[index,side,pair,power] += (2*bits[j]-1)*(start+j)**power
    common = ((3,4), range(2), range(2))
    require(cells==Counter(product(*common,range(8),*[range(2)]*4)), 'three-step history')
    require(longer==Counter(product(*common,range(4),*[range(2)]*5)), 'four-step history')
    require(physical==Counter({k:4 for k in product(*common,range(16),range(2))}), 'physical position')
    require(not any(trend.values()), 'drift imbalance')
    require(plan==list(turns()), 'turn order')
    return len(cells)


def trial_plan(profile):
    require(profile in (ORIGINAL,BALANCED), 'screen profile')
    steps = list(turns() if profile==BALANCED else schedule())
    count = (balanced_audit if profile==BALANCED else audit)(steps)
    return steps, count


def query(work):
    blocks = []
    for n in KIB:
        b = ct.c_int()
        work.cu('cuOccupancyMaxActiveBlocksPerMultiprocessor', ct.byref(b),
                work.fs[NAME], 256, ct.c_size_t(n * 1024))
        blocks.append(b.value)
    require(blocks == CAP, 'driver capacity differs from plan')
    return blocks


def one(work, entry):
    phase, index, side, pair, rot, pos, n = entry
    old = work.cu
    calls = []
    stamps = []
    elapsed = []

    def forward(name, *args):
        if name == 'cuLaunchKernel':
            require(not calls and len(args) == 11 and args[0] is work.fs[NAME]
                    and args[1:8] == (1020, 1, 1, 256, 1, 1, 0), 'unexpected ABI')
            args = (*args[:7], n * 1024, *args[8:])
            calls.append(args[7])
            stamps.append(clock())
        rc = old(name, *args)
        if name == 'cuStreamSynchronize' and calls:
            stamps.append(clock())
        if name == 'cuEventElapsedTime':
            elapsed.append(ct.cast(args[0], ct.POINTER(ct.c_float))[0])
        return rc

    work.cu = forward
    try:
        row = work.run(phase, index, side, NAME, 1)
    finally:
        work.cu = old
    require(calls == [n * 1024] and len(stamps) == 2 and len(elapsed) == 1,
            'launch, sync or event count')
    row.update(pair=pair, rotation=rot, position=pos, shared_bytes=calls[0],
               inner_ns=stamps[1]-stamps[0], raw_event_ms=elapsed[0])
    return row


def check_rows(rows, profile=ORIGINAL):
    plan, _ = trial_plan(profile)
    require(len(rows) == len(plan), 'truncated')
    last = 0
    for r, (phase, index, side, pair, rot, pos, n) in zip(rows, plan):
        keys = 'index side pair rotation position shared_bytes count words errors include_start begin_ns end_ns checked_ns event_ns wall_ns'.split()
        require(set(r) == set(keys + ['tag', 'phase', 'boundaries', 'inner_ns', 'raw_event_ms'])
                and all(type(r[k]) is int for k in keys + ['inner_ns'])
                and type(r['raw_event_ms']) is float and math.isfinite(r['raw_event_ms']),
                'row format')
        require((r['phase'], r['tag'], *(r[k] for k in keys[:9])) ==
                (phase, NAME, index, side, pair, rot, pos, n * 1024, 1, WORDS, 0)
                and r['boundaries'] is True, 'row mismatch')
        # Replay the same entry deadline as R61 Work.run. A batch may finish later.
        require(r['include_start'] < 100_000_000_000, 'trial ceiling')
        require(last <= r['include_start'] <= r['begin_ns'] < r['end_ns'] < r['checked_ns']
                and 0 < r['event_ns'] < 1_200_000_000
                and r['wall_ns'] == r['end_ns'] - r['begin_ns'] < 1_400_000_000,
                'time order')
        last = r['checked_ns']


def disagreement(a, b, c, d):
    """Compare the two ratios b/a and d/c with exact integer arithmetic."""
    delta, smaller = abs(a*d - b*c), min(a*d, b*c)
    if (a-b)*(c-d) < 0 and 100*delta >= smaller:
        return 'opposed'
    if 10*delta >= smaller:
        return 'divergent'
    return None


def lag_diagnostic(rows, selected, pair, timer, sums):
    """Reweight one earlier reservation at a time over common support."""
    a,b = sums
    if 100*abs(a-b) < min(a,b):
        return []
    alerts = []
    for lag in range(5,17):
        by_prior = {v:[[],[]] for v in KIB}
        for i in selected:
            if i>=lag:
                prior = rows[i-lag]['shared_bytes']//1024
                current = PAIRS[pair].index(rows[i]['shared_bytes']//1024)
                by_prior[prior][current].append(rows[i][timer])
        effect = Fraction(0)
        overlap = 0
        for x,y in by_prior.values():
            weight = min(len(x),len(y))
            if weight:
                overlap += weight
                effect += weight*(Fraction(sum(y),len(y))-Fraction(sum(x),len(x)))
        if not overlap or (b-a)*effect<=0:
            alerts.append(dict(lag=lag,common_weight=overlap,
                               adjusted_delta_ns=float(effect/overlap) if overlap else None))
    return alerts


def assess(rows, samples, bracket, profile=ORIGINAL):
    """Return no rate at all if a complete trace needs manual timing review."""
    check_rows(rows, profile)
    each = 64 if profile==BALANCED else 32
    issues = []
    lo, hi = bracket
    require(0 <= lo < hi < len(samples), 'energy bracket')
    if samples[hi]['delta_mJ'] <= samples[lo]['delta_mJ']:
        issues.append(dict(reason='no_energy_delta', bracket=bracket))
    if not any(s['W'] > 0 for s in samples[lo+1:hi]):
        issues.append(dict(reason='no_interior_power', bracket=bracket))
    for i, r in enumerate(rows):
        host, event = r['wall_ns'], r['event_ns']
        raw = r['raw_event_ms']
        if not (0 < raw < 1200 and raw == ct.c_float(raw).value
                and round(raw * 1_000_000) == event):
            issues.append(dict(reason='event_ms_ns', row=i))
        if not 0 < r['inner_ns'] <= host:
            issues.append(dict(reason='host_envelope', row=i))
        if r['phase'] == 'layout':
            continue
        # Coarse diagnostic only. Never use a short batch for qualification.
        if min(host, event) < 1_000_000:
            issues.append(dict(reason='check_full_length_units', row=i))
        if event * 100 > host * 105 + 10_000_000 or host > event * 2:
            issues.append(dict(reason='clock_envelope', row=i))
    out = []
    for index, side, pair in product((3, 4), range(2), range(2)):
        selected = [i for i,r in enumerate(rows) if (r['phase'], r['index'], r['side'], r['pair'])
                    == ('score', index, side, pair)]
        group = [rows[i] for i in selected]
        def totals(key):
            return [sum(r[key] for r in group if r['shared_bytes'] == 1024*n)
                    for n in PAIRS[pair]]

        sums = {key: totals(key) for key in ('wall_ns', 'event_ns')}
        for key, times in sums.items():
            out.append(dict(index=index, side=side, pair=pair, timer=key,
                            KiB=list(PAIRS[pair]), ns=times, launches_each=each))
        reason = disagreement(*sums['wall_ns'], *sums['event_ns'])
        if reason:
            issues.append(dict(reason=reason+'_clock_ratios', index=index, side=side, pair=pair))
            continue
        # A delay after the start event and before submission can affect both
        # outer measurements. Use the nested host span only as a consistency
        # check. Compare matched group totals, never individual launch rates.
        inner = totals('inner_ns')
        if profile==BALANCED:
            for timer,times in {**sums,'inner_ns':inner}.items():
                alerts = lag_diagnostic(rows, selected, pair, timer, times)
                if alerts:
                    issues.append(dict(reason='lag_sensitive', index=index, side=side,
                                       pair=pair, timer=timer, alerts=alerts))
        if min(inner) > 0:
            for timer, times in sums.items():
                reason = disagreement(*times, *inner)
                if reason:
                    issues.append(dict(reason=reason+'_inner_ratios', index=index,
                                       side=side, pair=pair, timer=timer, inner_ns=inner))
                    break
    if not issues:
        for item in out:
            a, b = item['ns']
            item.update(TOPS=[each * OPS / (1000 * t) for t in (a, b)],
                        rate_first_over_second=b/a)
    return dict(status='INCONCLUSIVE' if issues else 'SCREEN_ONLY',
                evaluable=not issues, issues=issues, timing=out, qualification=False)


def header(plan, profile=ORIGINAL):
    steps, _ = trial_plan(profile)
    values = dict(input_contract=digest(Path(sys.modules['review'].__file__).parent / 'host.json'),
                code=digest(Path(__file__)), image=plan['arms'][NAME]['image'],
                qualification=False, schedule_sha256=sha256(json.dumps(steps,
                separators=(',', ':')).encode('ascii')).hexdigest())
    if profile==BALANCED:
        values['profile'] = profile
    return values


def verify(plan, doc, *, simulation=False):
    import review
    require(doc.get('simulation') is simulation, 'simulation marker')
    profile = doc.get('profile', ORIGINAL)
    expected = header(plan, profile)
    if profile==ORIGINAL and doc.get('code')==PREVIOUS:
        expected['code'] = PREVIOUS
    if doc.get('code') == PRE_GUARD:
        expected['code'] = PRE_GUARD
    require(doc['complete'] is True and 'exception_type' not in doc
            and doc['device_capacity'] == {NAME: 6} and doc['capacity_blocks'] == CAP
            and all(doc[k] == v for k, v in expected.items())
            and doc['qualification'] is False, 'incomplete or changed')
    check_rows(doc['rows'], profile)
    coverage = review.meter(doc, doc['rows'], first=6, required=('score',))
    # A sampled checkpoint can extend well beyond the event. Even after
    # it finishes, the memset/sync or DtoH plus full validation takes time.
    for j, r in enumerate(doc['rows']):
        for off, key in enumerate(('begin_ns', 'checked_ns')):
            stamp, k = doc['checkpoints'][13+2*j+off]
            exit_ns = stamp if k == -1 else doc['samples'][k]['sample_ns']
            require(exit_ns < r[key], 'no time after guard: '+key)
    result = dict(**assess(doc['rows'], doc['samples'], coverage['bracket'], profile), coverage=coverage,
                  simulation=simulation)
    if 'assessment' in doc:
        require(result == doc['assessment'], 'saved assessment differs from replay')
    return result


def acquire(target, plan, images, data, profile=ORIGINAL):
    import device, observer
    quiet, eng = observer.dependencies()
    require(not quiet.competing(), 'busy')
    steps, _ = trial_plan(profile)
    doc = dict(**header(plan, profile), complete=False, rows=[], simulation=False)
    target.mkdir()
    try:
        with ExitStack() as observers:
            watch = observer.Monitor(observers, doc, quiet, eng)
            try:
                watch.ready()
                try:
                    with ExitStack() as es:
                        work = device.Work(es, watch, doc, {NAME: plan['arms'][NAME]},
                                           images, data)
                        try:
                            doc['capacity_blocks'] = query(work)
                            for entry in steps:
                                doc['rows'].append(one(work, entry))
                        finally:
                            watch.guard(True)
                            doc['final_check'] = True
                finally:
                    watch.guard(True)
                    doc['after_release'] = True
            finally:
                doc['end_ns'] = clock() - watch.t0
        doc['complete'] = True
        result = verify(plan, doc)
        doc['assessment'] = result
        return result
    except BaseException as e:
        doc.update(complete=False, exception_type=type(e).__name__)
        raise
    finally:
        with (target / 'residency.json.gz').open('xb') as f:
            f.write(gzip.compress(json.dumps(doc, allow_nan=False).encode(), mtime=0))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root', type=Path, help='directory containing r38, r60, r61')
    ap.add_argument('--reference', type=Path, help='r36/s2 CPU input generators')
    ap.add_argument('--compiler', type=Path, help='pinned NVRTC folder')
    ap.add_argument('--balanced', action='store_true', help='1286 launches with four-step control')
    ap.add_argument('--dump-turns', action='store_true', help='print the offline 1286-row schedule only')
    action = ap.add_mutually_exclusive_group()
    action.add_argument('--device', type=Path, help='explicit target in a NEW directory')
    action.add_argument('--review', type=Path, help='replay a saved residency.json.gz')
    a = ap.parse_args()
    require(sys.flags.isolated and sys.dont_write_bytecode, 'run python -I -B')
    if a.dump_turns:
        require(not (a.device or a.review or a.compiler or a.reference), 'schedule only')
        print(json.dumps(trial_plan(BALANCED)[0]))
        return
    plan = checks(a.root.resolve())
    if a.review:
        doc = json.loads(gzip.decompress(a.review.read_bytes()))
        require(not a.balanced or doc.get('profile')==BALANCED, 'expected balanced receipt')
        print(json.dumps(verify(plan, doc)))
        return
    profile = BALANCED if a.balanced else ORIGINAL
    steps, count = trial_plan(profile)
    print('PLAN', count, 'scored /',len(steps),'launches planned',
          WORDS * len(steps), 'words planned', flush=True)
    import preflight
    if a.reference:
        _, data = preflight.replay(a.reference.resolve(), a.root / 'r61/host.json')
        print('CPU checked', WORDS * len(data), 'words', flush=True)
    if a.compiler:
        images = preflight.compile_set(a.compiler.resolve(), plan['arms'])
        print('CUBINs verified', len(images), flush=True)
    if a.device:
        require(a.reference and a.compiler, 'need --reference and --compiler')
        print(json.dumps(acquire(a.device.resolve(), plan, images, data, profile)))


if __name__ == '__main__':
    main()
