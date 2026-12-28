"""Input-by-position crossover for the existing two-history holdouts.
Run without arguments for a CPU example. No mining, device or networking by default.
"""
import argparse
from collections import Counter
from fractions import Fraction
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import matched
from stream_protocol import OPS, need, read, encode, sha, save

MAC = 2720 * 160 * 256 * 65536
INPUTS = {'fp4': tuple(range(1, 9)), 'k780': (2, 3) * 4}
BASE = {'fp4': 'q0', 'k780': 'old'}


def inputs(kind, shift):
    ids = INPUTS[kind]
    need(type(shift) is int and 0 <= shift < len(set(ids)), 'bad rotation')
    return list(ids[shift:] + ids[:shift])


def tally(kind, challenger, runs):
    """Use only after record-level checks. This is never a duration verifier."""
    ids = INPUTS[kind]
    n = len(set(ids))
    need(len(runs) == n, 'incomplete crossover')
    count = Counter()
    passes = []
    scored = []
    for i, rows in enumerate(runs):
        args = (BASE[kind], challenger, inputs(kind, i))
        stats = matched.contrast(rows, *args, OPS if kind == 'fp4' else MAC, kind == 'fp4')
        same = [r for r in rows if r['position'] >= 0]
        for r in same:
            cell = (r['side'], r['index'], r['position'], r['history'], r['bit'])
            count[cell] += 1
        scored.extend(same)
        passes.append({
            'shift': i,
            'legacy_nomination': stats.get('eligible_for_duration'),
            'positive_rotations': stats['clocks']['wall_ns']['positive_rotations'],
            'wall_percent': stats['clocks']['wall_ns']['pooled']['percent'],
        })
    wanted = 2 * n * 8 * 4
    need(len(count) == 2 * wanted and set(count.values()) == {1}, 'joint cells')
    result = {}
    for tm in matched.CLOCKS:
        def percent(rows):
            a, b = [sum(r[tm] for r in rows if r['bit'] == bit) for bit in (0, 1)]
            return float(100 * (Fraction(a, b) - 1))
        result[tm] = {
            'percent': percent(scored),
            'direction_percent': [percent([r for r in scored if r['side'] == s]) for s in (0, 1)],
            'input_percent': [percent([r for r in scored if r['index'] == j]) for j in sorted(set(ids))],
        }
    return dict(arms=[BASE[kind], challenger], passes=passes, matched_cells=wanted,
                scored_launches=4 * len(scored), clocks=result,
                qualification=False, mining_rate=None)


def synthetic(kind, shift, gain=0, joint=False):
    """No arm term unless gain is explicitly set in the positive control."""
    ai = kind == 'fp4'
    for r in matched.schedule(BASE[kind], 'probe', inputs(kind, shift)):
        q = r['side'] + r['index'] + r['position']
        delay = (q - int(ai)) % 2 == 0
        if joint:
            delay = (q + int(r['history'] or '0', 2)) % 3 == 0
        t = (124_000_000 if ai else 100_000_000) + (6_000_000 if ai else 1_000_000) * delay
        t -= gain * r['bit']
        yield dict(**r, count=4, wall_ns=t, event_ns=t-15_000)


def demo():
    out = {}
    for kind in INPUTS:
        runs = [list(synthetic(kind, i)) for i in range(len(set(INPUTS[kind])))]
        out[kind] = tally(kind, 'probe', runs)
    return dict(source='synthetic clocks only', results=out)


def fp4_evidence(folder, phase):
    import fp4_trial as f
    need(phase in f.STAGES[1:], 'use a holdout')
    scores = f.audit(folder)
    pick = scores[phase]['paired']['challenger']
    return f, pick


def audit(kind, original, extra, phase):
    """Replay original and complementary records against the original validation rules."""
    runs, files = [], []
    if kind == 'fp4':
        f, pick = fp4_evidence(original, phase)
        for i in range(8):
            path = (original if i == 0 else extra / str(i)) / (phase + '.json.gz')
            raw = read(path)
            f.result(raw, phase, pick, shift=i)
            seq = matched.schedule('q0', pick, inputs(kind, i))
            runs.append(f.attach([r for r in raw['rows'] if r['phase'] == 'paired'], seq))
            files.append(sha(path.read_bytes()))
    else:
        import k780_trial as k
        pick = k.PRIMARY
        plan = read(ROOT / 'k780_inputs.json')
        for i in (0, 1):
            path = (original if i == 0 else extra / str(i)) / 'k780-record.json.gz'
            raw = read(path)
            k.checked(raw, plan, shift=i)
            runs.append(raw['primary'])
            files.append(sha(path.read_bytes()))
    need(len(set(files)) == len(files), 'duplicate records')
    return dict(source='replayed short records', records=files, **tally(kind, pick, runs))


def extend(args):
    """Only for a separate, idle-device replicate after the original trial."""
    out, orig = args.extra, args.original
    paths = [Path(x).resolve() for x in args.device]
    if args.kind == 'fp4':
        need(len(paths) == 3, 'expected RELEASE NVRTC REF')
        release, nv, ref = paths
        f, pick = fp4_evidence(orig, args.phase)
        arms, *_ = f.builder.setup(release)
        import observer, preflight
        need(f.reg.all_arms(arms) == f.RULES['arms'], 'registry')
        doc = read(ROOT / 'fp4_inputs.json')[args.phase]
        plan, data = preflight.offline(ref, doc['seeds'])
        need(plan['inputs'] == doc, 'reference replay')
        bins = f.reg.load_bins(release, nv, f.reg.pool())
        more = preflight.compile_set(nv, arms)
        need(all(bins[k] == more[k] for k in bins.keys() & more.keys()), 'image mismatch')
        bins.update(more)
        need(set(bins) == set(f.RULES['arms']), 'binary registry')
        q, eng = observer.dependencies()
        out.mkdir()
        for shift in range(1, 8):
            f.wait_idle(q, 30)
            where = out / str(shift)
            where.mkdir()
            f.stage(plan, bins, data, q, eng, args.phase, pick, where, shift=shift)
    else:
        need(len(paths) == 4, 'expected LAB RELEASE OLD NVRTC')
        import k780_trial as k
        lab, release, old, nv = paths
        lock = read(ROOT / 'k780_inputs.json')
        k.checked(read(orig / 'k780-record.json.gz'), lock)
        modules = k.load_lab(lab, release)
        data, plan = k.fixture(modules[1])
        need(plan == lock, 'reference replay')
        bins = k.compile_lab(lab, old, nv)
        out.mkdir()
        k.measured(modules, data, plan, bins, out / '1', 30, shift=1)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--kind', choices=tuple(INPUTS))
    p.add_argument('--original', type=Path)
    p.add_argument('--extra', type=Path)
    p.add_argument('--phase', choices=('r61', 'eight', 'scale'))
    p.add_argument('--device', nargs='+', help='explicitly collect complementary records on an idle card')
    a = p.parse_args()
    if not a.kind:
        need(not any(vars(a).values()), 'missing kind')
        data = demo()
    else:
        need(a.original and a.extra and (bool(a.phase) == (a.kind == 'fp4')), 'paths and phase')
        if a.device:
            extend(a)
        data = audit(a.kind, a.original, a.extra, a.phase)
        if a.device:
            save(a.extra / 'crossed.json', data, False)
    print(json.dumps(data, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
