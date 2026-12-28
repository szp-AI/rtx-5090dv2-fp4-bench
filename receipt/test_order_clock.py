"""CPU-only clock-order oracle. Use python -I -B test_order_clock.py.

--source selects a receipt directory during staging. --baseline reproduces
the old membership-only result and is expected to fail on the repaired code.
All timelines, events and jobs are synthetic.
"""
import argparse
from pathlib import Path
import sys


def check(value, why):
    if not value:
        raise AssertionError(why)


def paths(n, cursor=0):
    """The next clock setting must start no earlier than the previous landing."""
    if not n:
        yield ()
        return
    for before in range(cursor,5):
        for after in range(5):
            if before != after:
                for tail in paths(n-1,after):
                    yield ((before,after),) + tail


def masks(path):
    # Walk the clock in physical order. Integer jumps land on exact second
    # boundaries, so one visit per complete second is sufficient here.
    sequence = []
    cursor = 0
    for before,after in path:
        sequence.extend(range(cursor,before))
        cursor = after
    sequence.extend(range(cursor,5))  # the final label 4 is included
    membership = 0
    ordered = {0}
    for second in sequence:
        bit = 1 << second
        membership |= bit
        # Keep every old subsequence, and also append the new label to
        # each subsequence whose selected labels are all strictly smaller.
        ordered |= {mask | bit for mask in ordered if mask < bit}
    return membership, ordered


def exhaustive(c, baseline):
    labels = [tuple(i for i in range(5) if mask & (1 << i)) for mask in range(32)]
    counts, discrepancies = [], 0
    for n in range(4):
        paths_seen = changed_paths = ordered_hits = false_passes = 0
        for path in paths(n):
            paths_seen += 1
            trace = dict(span_ticks=4*c.HZ,ticks_per_second=c.HZ,
                         steps=[[a*c.HZ,b*c.HZ] for a,b in path])
            seen, valid = masks(path)
            old_errors = 0
            for mask,subset in enumerate(labels):
                old = mask & seen == mask
                possible = mask in valid
                check(not possible or old, 'invalid oracle')
                ordered_hits += possible
                old_errors += old and not possible
                actual = c.reachable_seconds(trace,iter(subset))
                discrepancies += actual is not (old if baseline else possible)
            changed_paths += bool(old_errors)
            false_passes += old_errors
        counts.append((paths_seen,changed_paths,ordered_hits,false_passes))
    check(counts == [(1,0,32,0),(20,0,418,0),(240,0,6142,0),(3040,52,82724,382)],
          'enumeration drift')
    print('paths 3301, cases 105632, ordered passes 89316, old false passes 382 on 52 paths')
    check(not discrepancies, f'clock implementation disagrees on {discrepancies} cases')


def regressions(c, f, review, baseline):
    def observe(times, jobs, jumps, possible):
        doc = f.one(times)
        doc['parts'][0]['jobs'] = jobs
        series, clock = f.project(doc)
        clock['steps'] = [[a*c.HZ,b*c.HZ] for a,b in jumps]
        result = c.compare(doc,f.EPOCH,series,clock,f.LEFT,c.DAY,review)
        count = len(times)
        check(result['accepted'] == result['supported'] == count and not result['unresolved'],
              'primary fixed day changed')
        check(sum(h['accepted'] for h in result['hourly']) == count and
              result['qualified'] is result['pool_verified'] is None, 'scope')
        sensitivity = result['clock_sensitivity']
        if possible or baseline:
            check(result['clock_status'] == 'conditional' and sensitivity is not None and
                  sensitivity['elapsed_receipt_range'] == [count,count], 'missing valid revisit')
        else:
            check(result['clock_status'] == 'unreachable_label' and sensitivity is None,
                  'impossible conditional observation')

    # The first report is at 60, so 160 and 165 have labels 100 and 105.
    # Both traces have zero net adjustment. Only the second allows 105
    # to be observed after 100 on the backward revisit.
    reversed_only = [(100,104),(110,100),(104,110)]
    revisit = [(100,104),(110,100),(106,112)]
    for jumps,possible in [(reversed_only,False),(revisit,True)]:
        observe([160,165],[0],jumps,possible)
        observe([160,165] + [180+22*j for j in range(3835)],[0],jumps,possible)
        observe([165],[0,160],jumps,possible)
    # No event or report is in the skipped interval. Only the job can
    # reveal the inconsistency. A genuine revisit restores the job label.
    observe([180],[0,161],[(100,104)],False)
    observe([180],[0,161],[(100,104),(104,100)],True)
    print('8 synthetic fixed-day regressions passed')


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--source',type=Path,default=Path(__file__).resolve().parent)
    cli.add_argument('--validation-dir',type=Path)
    cli.add_argument('--baseline',action='store_true')
    args = cli.parse_args()
    source = args.source.resolve()
    sys.path.insert(0,str(source))
    import clock_tail as c
    import test_clock_tail as f
    check(Path(c.__file__).resolve() == source/'clock_tail.py' and f.c is c, 'source selection')
    exhaustive(c,args.baseline)
    regressions(c,f,c.rt.upstream(args.validation_dir or c.rt.DEFAULT),args.baseline)
    print('verified', 'old baseline' if args.baseline else 'ordered clock')


if __name__ == '__main__':
    check(sys.flags.isolated and sys.dont_write_bytecode,'use python -I -B')
    main()
