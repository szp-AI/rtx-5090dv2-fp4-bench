"""Offline replay of the R38 partition screen and its R46 marker matrices.

python -I -B entry.py RELEASE

One unit is one entire segment across 1,360 warps. small performs one unit.
forward, reverse and observed perform 128 each. Only observed records all
intermediate markers. The duration of prefix w brackets the first marker of
any warp through marker w of the last completing warp. A prefix does not
include output stores, is not a separate launch, and has no measured host
duration. wall_ns covers submission and synchronization of the whole launch.
Adjacent gaps include checks and preparation, with no per-component timing.
The first setup and final verification of each precision lie outside its
elapsed span. A gap between inputs or precisions is retained on both adjacent
rows for context, never counted twice in a summary.

The same precision and input use one binary and the same operands. Observed
always follows forward and reverse. Order, marker frequency, and the gaps
around launches are not independently randomized. No device or qualification.
crossing is the largest common intersection of the same ordinal segment
across all paths. Lack of another marker inside it does not imply idle time.
"""
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from types import ModuleType
import json
import sys

GOAL = 3_352_000  # sparse FP4 logical operations/ns
UNITS = {'fp4': 1360 * 2048 * 32768, 'int8': 1360 * 2048 * 8192}
PHASES = ('small', 'forward', 'reverse', 'observed')
FRONT = 'r38/DV2-Frontier/'
PINS = {
    FRONT+'partition_audit.py': 'e8c5b5067207d4e83e56776017a29eff9cb99803df2dc545a9cd2b894aff1de8',
    FRONT+'partition_trial.py': 'b137757b89d56159085a541bd463dde9fcf978b5cb8cddb3741f91b37bdeefc8',
    FRONT+'screen.py': '27d274cb2f22c9dfbefcf67d9e185e3213a796af0abd32bbeb57e98ecb4292b8',
    FRONT+'locality.cu': '57672b139c90a024580b6214d34e41446db792615a29c131212bf3ab8cf91f02',
    FRONT+'images.json': '92e6ef2a1a7afb466ee2238d12653c776ae80f79c9a91341799c0dc7f00fdcbd',
    FRONT+'oracles.json': '8e5c7843e970c0659cb7b16744aa7589349954c8b4c9a6ca1689d64815f9e632',
    FRONT+'fixtures.py': '2f3426f72b3e7d267891273d90d601f8a6c4c1050de98086b92c5b3c9a9941e7',
    'r46/markers.py': 'a77722b639ca4bcbcf3b5fb58ba436973a3f89659f3fa9e71549450d889e4b7d',
    'r46/SHA256SUMS': '38691d697fe7d8ebcd67fe51824e3ab3720abe0a65cc205a97fbe4342bd2f6c8',
}


def require(ok):
    if not ok:
        raise ValueError('inconsistent archived screen')


def load(root):
    files = {}
    for name, digest in PINS.items():
        path = root/name
        raw = path.read_bytes()
        require(not path.is_symlink() and sha256(raw).hexdigest() == digest)
        files[name] = raw

    def offline(name):
        mod = ModuleType('offline')
        mod.__file__ = str(root/name)
        exec(compile(files[name], name, 'exec'), mod.__dict__)
        return mod

    # open_run pins the compressed R38 capture, R42 offsets and matrix index.
    # expand verifies the reconstructed, anonymized 32 ns grids against their
    # stored digests. Only the portable host-side initial audit is called.
    m = offline('r46/markers.py')
    doc, ix = m.open_run()
    audit = offline(FRONT+'partition_audit.py')
    require(audit.initial(doc, full=False)['runs'] == 64)
    for line in files['r46/SHA256SUMS'].decode('ascii').splitlines():
        pin, file = line.split('  ')
        if file.startswith('matrices/'):
            require(sha256((root/'r46'/file).read_bytes()).hexdigest() == pin)
    return doc['runs'], m.expand(doc['runs'], ix)


def gap(a, b):
    return b['start_ns'] - a['start_ns'] - a['wall_ns']


def prefix(rows, kind):
    t = [max(col) for col in zip(*rows, strict=True)]
    require(len(t) == 129)
    common = [min(path[j+1] for path in rows)-t[j] for j in range(128)]
    j = max(range(128), key=common.__getitem__)
    crossing = dict(j=j, common_ns=common[j],
                    shortest_ns=min(path[j+1]-path[j] for path in rows),
                    prior_max_ns=max((path[i+1]-path[i] for path in rows for i in range(j)),
                                     default=None))
    widths = range(1,129)
    peak = min(widths, key=lambda w: Fraction(t[w], w))
    out = dict(prefix1_ns=t[1], peak_w=peak, peak_ns=t[peak],
               crossing=crossing, hit=None, slack_w=None, slack_ns=None)
    if kind == 'fp4':
        margin = {w: w*UNITS[kind]//GOAL - t[w] for w in widths}
        best = max(widths, key=margin.get)
        out.update(hit=[w for w in widths if margin[w] >= 0],
                   slack_w=best, slack_ns=margin[best])
    return out


def report(root):
    runs, grids = load(root)
    cells = {}
    for i, r, grid in grids:
        paths = [v for group in grid for v in group]
        require(len(paths) == 1360 and min(v[0] for v in paths) == 0)
        kind, phase, blocks = r['kind'], r['phase'], r['requested']
        which = (748731,297208).index(r['seed'])
        key = kind, which, blocks
        row = cells.setdefault(key, dict(kind=kind, input=which, blocks=blocks,
                                        unit_ops=UNITS[kind]))
        require(phase not in row and r['ops'] == UNITS[kind]*(1 if phase == 'small' else 128))
        span = max(v[-1] for v in paths)
        require(0 < span <= r['wall_ns'])
        row[phase] = dict(position=i%4, wall_ns=r['wall_ns'], span_ns=span,
                          prior_gap_ns=gap(runs[i-1],r) if i else None,
                          next_gap_ns=gap(r,runs[i+1]) if i+1 < len(runs) else None)
        if phase == 'observed':
            row.update(prefix(paths, kind))
    rows, summary = [], {}
    for kind, unit in UNITS.items():
        selected = [cells[kind, i, p] for i in (0,1) for p in (1,2,4,8)]
        rows.extend(selected)
        physical = [r for r in runs if r['kind'] == kind]
        gaps = [gap(a,b) for a,b in zip(physical,physical[1:])]
        elapsed = physical[-1]['start_ns']+physical[-1]['wall_ns']-physical[0]['start_ns']
        wall = sum(r['wall_ns'] for r in physical)
        ops = sum(r['ops'] for r in physical)
        require(len(physical) == 32 and min(gaps) >= 0 and elapsed == wall+sum(gaps))
        require(ops == 8*(1+3*128)*unit)
        def hits(key, field):
            if kind == 'fp4':
                return sum((row[key][field] if key else row[field])*GOAL <= unit
                           for row in selected)
            return None
        summary[kind] = dict(launches=len(physical), ops=ops, wall_ns=wall,
            span_ns=sum(row[phase]['span_ns'] for row in selected for phase in PHASES),
            elapsed_ns=elapsed, gaps_ns=sum(gaps), min_gap_ns=min(gaps), max_gap_ns=max(gaps),
            small_hits=hits('small','span_ns'), prefix1_hits=hits(None,'prefix1_ns'),
            small_wall_hits=hits('small','wall_ns'))
    return dict(rows=rows, summary=summary)


if __name__ == '__main__':
    if len(sys.argv) != 2 or not (sys.flags.isolated and sys.dont_write_bytecode):
        raise SystemExit('Usage: python -I -B entry.py RELEASE')
    try:
        print(json.dumps(report(Path(sys.argv[1]).resolve()), separators=(',',':'), allow_nan=False))
    except (ValueError, KeyError, OSError, TypeError, IndexError):
        raise SystemExit('Unable to verify the pinned public screen and markers.') from None
