"""Offline synthetic checks for the clock labels at process boundaries.

Use python -I -B test_boundary.py [--receipt-dir DIR] [--validation-dir DIR].
--baseline expects the older omission, and must fail on the fixed code.
"""
import argparse
from copy import deepcopy
from pathlib import Path
import sys


def check(ok, message):
    if not ok:
        raise AssertionError(message)


def extracted(c, validation):
    # Reproduce the boundary fields through the pinned extractor, without
    # opening any real logs. The two status lines have no job or outcome.
    from datetime import datetime, timezone, timedelta
    from types import SimpleNamespace
    origin=datetime(2000,1,1,tzinfo=timezone.utc)
    text=""
    for sec,body in ((165,"INFO synthetic start"),(180,"INFO new job demo_2097152"),
                     (195,"INFO synthetic stop")):
        text+=(origin+timedelta(seconds=sec)).strftime("%Y-%m-%d %H:%M:%S ")+body+chr(10)
    start=int(origin.timestamp())
    extractor=c.rt.upstream(validation,"prl_capture")
    v=extractor.load(SimpleNamespace(read_bytes=lambda:text.encode()),start,start+300)
    check((v["first"],v["last"],v["jobs"],v["reports"],v["outcomes"])==
          (165,195,[180],[],[]),"capture boundary projection")


def run(c, f, review, baseline):
    # Report origin 60. The only observation at label 105 is a process
    # boundary. In particular the second process's first job is at 180.
    def timeline(end=140, start=180):
        old = f.session(0, end, 60, 120, [62])
        new = f.session(start, 86580, 240, 86580, [190 + 22*j for j in range(3836)])
        new["jobs"] = [180]
        return dict(schema="peakminer-numeric-1", unit=c.UNIT, parts=[old, new])

    def score(relative, absolute, jumps):
        review.Log(relative)
        review.Log(absolute)
        series, clock = f.project(absolute)
        clock["steps"] = [[a*c.HZ, b*c.HZ] for a, b in jumps]
        return c.compare(relative, f.EPOCH, series, clock, f.LEFT, c.DAY, review)

    def observe(relative, absolute, jumps, possible):
        result = score(relative, absolute, jumps)
        check((result["accepted"], result["supported"], result["unresolved"]) ==
              (3837, 3837, 0), "primary counts changed")
        check(result["sessions"] == 2 and result["scope"] == "fixed_day" and
              sum(row["accepted"] for row in result["hourly"]) == 3837,
              "primary partition changed")
        check(result["pool_verified"] is result["qualified"] is None, "scope changed")
        sensitivity = result["clock_sensitivity"]
        if possible or baseline:
            check(result["clock_status"] == "conditional" and sensitivity is not None and
                  sensitivity["elapsed_receipt_range"] == [3837, 3837],
                  "expected a conditional diagnostic")
        else:
            check(result["clock_status"] == "unreachable_label" and sensitivity is None,
                  "impossible boundary passed the clock diagnostic")

    skip = [(104, 106), (110, 108)]
    revisit = [(104, 106), (106, 104)]
    reverse_only = [(100, 104), (110, 100), (104, 110)]
    ordered = [(100, 104), (110, 100), (106, 112)]
    for first in (False, True):
        d = timeline(start=165) if first else timeline(end=165)
        observe(d, d, skip, False)
        observe(d, d, revisit, True)
        # Job label 100 and boundary label 105 must be attainable in order.
        ordered_doc = deepcopy(d)
        old = ordered_doc["parts"][0]
        if first:
            old["last"] = 160
        old["jobs"].append(160)
        observe(ordered_doc, ordered_doc, reverse_only, False)
        observe(ordered_doc, ordered_doc, ordered, True)

    clean = timeline()
    observe(clean, clean, skip, True)
    # The open session extends beyond the common window. Its two observed
    # ends may legitimately differ, even beyond the final report's second.
    later = deepcopy(clean)
    later["parts"][-1]["last"] += 15
    for a, b in ((clean, later), (later, clean)):
        observe(a, b, skip, True)

    # A conflicting start or a conflicting end of a closed session is still
    # a primary reconciliation error, even with a perfectly uniform clock.
    for changed, reason in ((timeline(start=165), "session start"),
                            (timeline(end=165), "truncated closed process")):
        for a, b in ((clean, changed), (changed, clean)):
            try:
                score(a, b, [])
            except ValueError as exc:
                check(reason in str(exc), "unexpected rejection reason")
            else:
                raise AssertionError("conflicting process bounds were accepted")
    print("15 synthetic boundary checks passed,", "old baseline" if baseline else "fixed")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--receipt-dir", type=Path, default=Path(__file__).resolve().parent)
    cli.add_argument("--validation-dir", type=Path)
    cli.add_argument("--baseline", action="store_true")
    args = cli.parse_args()
    source = args.receipt_dir.resolve()
    sys.path.insert(0, str(source))
    import clock_tail as c
    import test_clock_tail as f
    check(Path(c.__file__).resolve() == source/"clock_tail.py" and f.c is c, "source selection")
    extracted(c,args.validation_dir or c.rt.DEFAULT)
    run(c, f, c.rt.upstream(args.validation_dir or c.rt.DEFAULT), args.baseline)


if __name__ == "__main__":
    check(sys.flags.isolated and sys.dont_write_bytecode, "use python -I -B")
    main()
