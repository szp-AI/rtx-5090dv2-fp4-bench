"""Synthetic timing-only regressions for event_grid.py. Use python -I -B.

No device, genuine receipts or real telemetry are involved.
The timing-only pass below cannot establish a complete device result.
"""
import argparse
from pathlib import Path
import struct
import sys


HERE = Path(__file__).resolve().parent
STEP = 20_910_000
BAD = 20_900_001
COUNT = 86_096


def require(ok, why):
    if not ok:
        raise AssertionError(why)


def emitted(bits):
    # Positive binary32 bit patterns increase monotonically. Use exact
    # integer rounding, including ties to the even integer nanosecond.
    value, = struct.unpack('>f',bits.to_bytes(4,'big'))
    a,b = value.as_integer_ratio()
    q,r = divmod(1_000_000*a,b)
    return q + int(2*r>b or (2*r==b and q%2==1))


def oracle(ns):
    # Search all positive float32 encodings below 1000 ms. This oracle
    # never converts a proposed duration back to a nearest float32.
    lo,hi = 1,0x447a0000
    while lo<hi:
        mid = (lo+hi)//2
        if emitted(mid)<ns:
            lo = mid+1
        else:
            hi = mid
    return lo<0x447a0000 and emitted(lo)==ns


def grid_cases(grid):
    anchors = [1,31_250,BAD,16_007_812,16_023_438,100_000_001,999_999_999]
    anchors += [1_000_000*(1<<k) for k in range(10)]
    probes = {n+d for n in anchors for d in range(-40,41) if 0<n+d<10**9}
    probes.update([750_000,1_200_000])
    for ns in sorted(probes):
        require(grid.possible(ns) is oracle(ns), f'binary32 disagreement at {ns} ns')
    require([oracle(BAD+j) for j in (-1,0,1)]==[True,False,True],'gap controls')
    grid.independent(sorted(probes))
    for invalid in (False,True,0,-1,1.0,1_000_000_000):
        require(grid.possible(invalid) is False,'invalid type or event range')
    return len(probes)


def timeline(count, kernel):
    rows = []
    for i in range(count):
        t = i*STEP
        r = t+3*STEP
        rows.append([t,t+500_000,t+600_000,t+5_000_000,
                     r-3_000_000,r-2_000_000,r-1_000_000,
                     750_000,kernel,1_200_000])
    return rows


def controls():
    # Only the time column is exercised. The two empty data fields are
    # placeholders, never input or output evidence.
    return [[j,1 if j==0 else 32768,[],None,31_250 if j==0 else BAD-1]
            for j in [0,1,2,3,4,5,6,7,8,0]]


def timing(protocol, review, rows, checks):
    n = len(rows)
    elapsed = (n+2)*STEP
    result = protocol.summary(rows,'duration' if n==COUNT else 'pilot',elapsed)

    # Use just the checkpoint positions consumed by the two timing APIs.
    # These partial guards do not model a complete sensor record.
    origin = 19*30_000_000
    cp = [[i*30_000_000,-1] for i in range(19)]
    cp.extend([origin+max(0,i*STEP-4_000_000),-1] for i in range(n))
    cp.extend([origin+elapsed+i*30_000_000,-1] for i in range(8))
    samples = []
    for pos in (13,17,n+20,n+24):
        cp[pos][1] = len(samples)
        samples.append(dict(sample_ns=cp[pos][0]+1_000_000))
    doc = dict(before=checks[:5],after=checks[5:],checkpoints=cp,
               samples=samples,origin_ns=origin)
    if hasattr(review,'ordered_streams'):
        # Alternate temporal API in the three-stream validation branch.
        # Placeholders meet only the shape checks inside controls_fit.
        doc.update(capacity=4,controls=dict(
            seeds=[str(2**63+i) for i in range(9)],
            samples=[dict(input_sha256=[i]) for i in range(9)]))
        review.ordered_streams(rows)
        review.fifo(rows)
        review.fifo(rows,doc)
        review.controls_fit(doc,n,256)
    else:
        review.serial(rows)
        review.retirement(rows)
        review.retirement(rows,doc)
        review.control_timing(doc,n)
    require(result['qualified'] is None and result['shots']==n,'time-only scope')
    return result


def reject(grid, rows, checks):
    try:
        grid.check(rows,checks)
    except ValueError:
        return
    raise AssertionError('impossible event duration accepted')


def duration(protocol,review,grid):
    checks = controls()
    rows = timeline(COUNT,BAD)
    old = timing(protocol,review,rows,checks)
    require(old['monotonic_ns']==1_800_309_180_000 and old['rate_threshold'] is True,
            'unexpected synthetic time arithmetic')
    reject(grid,rows,checks)
    # Both immediately neighboring timer values preserve all host times.
    for valid in (BAD-1,BAD+1):
        for r in rows:
            r[8] = valid
        fixed = timing(protocol,review,rows,checks)
        require(fixed['full_rate']==old['full_rate'] and fixed['rate_threshold'] is True,
                'changing event grid changed host rate')
        require(grid.check(rows,checks)==3*COUNT+10,'duration count')
    return old['monotonic_ns']


def positions(protocol,review,grid):
    rows = timeline(16,BAD-1)
    checks = controls()
    timing(protocol,review,rows,checks)
    require(grid.check(rows,checks)==58,'short count')
    count = 0
    # First, interior and last row in each of upload, compute and readback.
    for i in (0,7,15):
        for j in (7,8,9):
            old = rows[i][j]
            rows[i][j] = BAD
            timing(protocol,review,rows,checks)
            reject(grid,rows,checks)
            rows[i][j] = old
            count += 1
    # Include both one-round layout controls at opposite ends.
    for control in checks:
        old = control[4]
        control[4] = BAD
        timing(protocol,review,rows,checks)
        reject(grid,rows,checks)
        control[4] = old
        count += 1
    require(grid.check(rows,checks)==58,'restored count')
    return count


def envelope(protocol,grid):
    # Only metadata fields consumed by the supplemental parser are present.
    from hashlib import sha256
    import gzip
    import json
    import tempfile
    checks = controls()
    rows = timeline(16,BAD-1)
    raw = json.dumps(rows,separators=(',',':')).encode()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder/'times.json.gz').write_bytes(gzip.compress(raw))
        def run(d):
            (folder/'run.json.gz').write_bytes(gzip.compress(json.dumps(d).encode()))
            return grid.audit(folder)
        for tag in ('dv2-six-1','dv2-residency-1','dv2-contiguous-1'):
            for mode in ('pilot','duration'):
                doc = dict(format=tag,mode=mode,complete=True,attempted_gpu=True,
                           columns=protocol.COLUMNS,shots_saved=len(rows),
                           before=checks[:5],after=checks[5:],times_sha256=sha256(raw).hexdigest())
                require(run(doc)==dict(event_grid_only=True,checked=58,qualification=None),'format')
        for edit in (dict(shots_saved=16.0),dict(columns=protocol.COLUMNS[::-1]),
                     dict(attempted_gpu=False),dict(complete=False),dict(synthetic=True),
                     dict(times_sha256='0'*64),dict(mode='host')):
            try:
                run(dict(doc,**edit))
            except ValueError:
                continue
            raise AssertionError('invalid event envelope')


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--validation-dir',type=Path,default=HERE.parent/'validation-20261228')
    args = cli.parse_args()
    source = args.validation_dir.resolve()
    sys.path[:0] = [str(HERE),str(source)]
    import event_grid as grid
    import stream_protocol as protocol
    import stream_review as review
    for m,folder in ((grid,HERE),(protocol,source),(review,source)):
        require(Path(m.__file__).resolve()==folder/(m.__name__+'.py'),'source directory')
    probes = grid_cases(grid)
    envelope(protocol,grid)
    elapsed = duration(protocol,review,grid)
    faults = positions(protocol,review,grid)
    print(f'Synthetic timing only. {probes} grid probes, {COUNT} rows, {elapsed} ns.')
    print(f'Rejected one impossible duration trace and {faults} single-site mutations.')
    print('No device qualification.')


if __name__=='__main__':
    require(sys.flags.isolated and sys.dont_write_bytecode,'use python -I -B')
    main()
