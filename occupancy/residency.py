"""Same-image SM120 occupancy control. Offline unless --device is explicit."""
from collections import Counter
from contextlib import ExitStack
from hashlib import sha256
from itertools import product
from pathlib import Path
from time import perf_counter_ns as clock
import argparse
import ctypes as ct
import gzip
import json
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

    def forward(name, *args):
        if name == 'cuLaunchKernel':
            require(not calls and len(args) == 11 and args[0] is work.fs[NAME]
                    and args[1:8] == (1020, 1, 1, 256, 1, 1, 0), 'unexpected ABI')
            args = (*args[:7], n * 1024, *args[8:])
            calls.append(args[7])
        return old(name, *args)

    work.cu = forward
    try:
        row = work.run(phase, index, side, NAME, 1)
    finally:
        work.cu = old
    require(calls == [n * 1024], 'launch count')
    row.update(pair=pair, rotation=rot, position=pos, shared_bytes=calls[0])
    return row


def score(rows):
    plan = list(schedule())
    audit(plan)
    require(len(rows) == len(plan), 'truncated')
    last = 0
    for r, (phase, index, side, pair, rot, pos, n) in zip(rows, plan):
        keys = 'index side pair rotation position shared_bytes count words errors include_start begin_ns end_ns checked_ns event_ns wall_ns'.split()
        require(set(r) == set(keys + ['tag', 'phase', 'boundaries']) and
                all(type(r[k]) is int for k in keys), 'row format')
        require((r['phase'], r['tag'], *(r[k] for k in keys[:9])) ==
                (phase, NAME, index, side, pair, rot, pos, n * 1024, 1, WORDS, 0)
                and r['boundaries'] is True, 'row mismatch')
        require(last <= r['include_start'] <= r['begin_ns'] < r['end_ns'] < r['checked_ns']
                and 0 < r['event_ns'] < 1_200_000_000
                and r['wall_ns'] == r['end_ns'] - r['begin_ns'] < 1_400_000_000,
                'time order')
        last = r['checked_ns']
    out = []
    for index, side, pair in product((3, 4), range(2), range(2)):
        group = [r for r in rows if (r['phase'], r['index'], r['side'], r['pair'])
                 == ('score', index, side, pair)]
        for key in ('wall_ns', 'event_ns'):
            totals = [sum(r[key] for r in group if r['shared_bytes'] == 1024*n)
                      for n in PAIRS[pair]]
            out.append(dict(index=index, side=side, pair=pair, timer=key,
                            KiB=list(PAIRS[pair]), ns=totals, launches_each=32,
                            TOPS=[32 * OPS / (1000 * t) for t in totals],
                            rate_first_over_second=totals[1] / totals[0]))
    return out


def header(plan):
    return dict(input_contract=digest(Path(sys.modules['review'].__file__).parent / 'host.json'),
                code=digest(Path(__file__)), image=plan['arms'][NAME]['image'],
                qualification=False, schedule_sha256=sha256(json.dumps(list(schedule()),
                separators=(',', ':')).encode('ascii')).hexdigest())


def verify(plan, doc):
    import review
    require(doc['complete'] is True and 'exception_type' not in doc
            and doc['device_capacity'] == {NAME: 6} and doc['capacity_blocks'] == CAP
            and all(doc[k] == v for k, v in header(plan).items())
            and doc['qualification'] is False, 'incomplete or changed')
    summary = score(doc['rows'])
    coverage = review.meter(doc, doc['rows'], first=6, required=('score',))
    return dict(timing=summary, coverage=coverage, qualification=False)


def acquire(target, plan, images, data):
    import device, observer
    quiet, eng = observer.dependencies()
    require(not quiet.competing(), 'busy')
    doc = dict(**header(plan), complete=False, rows=[])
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
                            for entry in schedule():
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
        return verify(plan, doc)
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
    action = ap.add_mutually_exclusive_group()
    action.add_argument('--device', type=Path, help='explicit target in a NEW directory')
    action.add_argument('--review', type=Path, help='replay a saved residency.json.gz')
    a = ap.parse_args()
    require(sys.flags.isolated and sys.dont_write_bytecode, 'run python -I -B')
    plan = checks(a.root.resolve())
    print('OFFLINE', audit(list(schedule())), 'scored / 646 launches planned',
          WORDS * 646, 'words planned', flush=True)
    if a.review:
        print(json.dumps(verify(plan, json.loads(gzip.decompress(a.review.read_bytes())))))
        return
    import preflight
    if a.reference:
        _, data = preflight.replay(a.reference.resolve(), a.root / 'r61/host.json')
        print('CPU checked', WORDS * len(data), 'words', flush=True)
    if a.compiler:
        images = preflight.compile_set(a.compiler.resolve(), plan['arms'])
        print('CUBINs verified', len(images), flush=True)
    if a.device:
        require(a.reference and a.compiler, 'need --reference and --compiler')
        print(json.dumps(acquire(a.device.resolve(), plan, images, data)))


if __name__ == '__main__':
    main()
