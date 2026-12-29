"""Reconcile two private local PRL projections. Never select or publish a window."""
from bisect import bisect_left, bisect_right
from collections import Counter
from pathlib import Path
import argparse
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import receipt_tail as rt
from receipt_tail import need

NS, HZ, DAY = 10**9, 10**7, 86400
RATE, UNIT = 400 * 10**12, 2**53
NAMES = {"ok":"accepted", "stale":"stale", "invalid":"invalid", "closed":"ERROR", "error":"ERROR"}


def required(ns):
    need(type(ns) is int and ns > 0, "duration")
    return (ns * RATE + NS * UNIT - 1) // (NS * UNIT)


def margin_ns(count):
    need(type(count) is int and count >= 0, "receipt count")
    return count * UNIT * NS // RATE - DAY * NS


def clock_model(steps, origin, stop, left, right):
    # A conditional diagnostic. Do not change the UTC interval or certify clock accuracy.
    need(type(steps["ticks_per_second"]) is type(steps["span_ticks"]) is int and
         steps["ticks_per_second"] == HZ and
         steps["span_ticks"] == (stop-origin)*HZ, "clock source coverage")
    start, end = (left-origin)*HZ, (right-origin)*HZ
    need(0 <= start < end <= steps["span_ticks"], "clock interval")
    prior, change, cuts = None, 0, []
    for a,b in steps["steps"]:
        need(type(a) is type(b) is int and max(a,b)>0 and min(a,b)<=steps["span_ticks"]
             and (prior is None or a>=prior), "clock order")
        prior=b
        if a==b:
            continue
        cuts.append((min(a,b)-HZ, max(a,b)+HZ))
        if start<a<end:
            change+=b-a
    shifted=end+change
    if (shifted<=start or shifted+HZ>steps["span_ticks"] or
        any(lo<=start<=hi or (lo<=max(end,shifted) and hi>=min(end,shifted)) for lo,hi in cuts)):
        return None
    return change*100


def reachable_seconds(steps, labels):
    """Can the nondecreasing labels occur on one traversal of the clock?

    Each label denotes a one-second bucket. Multiple records can share one
    tick. Match each distinct second to its earliest remaining visit. Within
    a visit the clock advances, so the next larger label can stay in it.
    A later visit is useful only if it follows all matches so far.
    """
    limit = steps["span_ticks"] + HZ
    ranges = []

    def visit(a, b):
        lo, hi = max(0, a), min(limit, b)
        if lo < hi:
            ranges.append((lo // HZ, (hi - 1) // HZ))

    cursor = 0
    for before, after in steps["steps"]:
        visit(cursor, before)
        cursor = after
    visit(cursor, limit)
    # Keep physical order even if a backward jump reopens an earlier range.
    i = 0
    for t in sorted(set(labels)):
        while i < len(ranges) and not ranges[i][0] <= t <= ranges[i][1]:
            i += 1
        if i == len(ranges):
            return False
    return True


def check_snapshot_order(v, epoch, w, ended_v, ended_w):
    """Compare prefixes of the same append-only process, including open copies."""
    a, b = v["last"]+epoch, w["z"]
    u = [(t+epoch, NAMES[k]) for t, k, *_ in v["outcomes"]]
    z = [tuple(e) for e in w["events"]]
    nr, ns = len(v["reports"]), len(w["reports"])

    if not (ended_v or ended_w):
        # The instant of each read is unknown. At least one read order
        # must preserve the event stream and the number of visible reports.
        def earlier(x, y, n, m, stop, later):
            return (stop <= later and n <= m and x == y[:len(x)] and
                    (len(x) == len(y) or y[len(x)][0] >= stop))
        need(earlier(u,z,nr,ns,a,b) or earlier(z,u,ns,nr,b,a), "open snapshot conflict")
        return min(len(u),len(z))

    def prefix(partial, complete, count, full, offset, stamp, end):
        need(stamp <= end and count <= len(full) and partial == complete[:len(partial)],
             "observation exceeds closed process")
        if count < len(full):
            need(full[count][0]+offset >= stamp, "missing earlier report")
        if len(partial) < len(complete):
            need(complete[len(partial)][0] >= stamp, "missing earlier outcome")

    if ended_v:
        prefix(z, u, ns, v["reports"], epoch, b, a)
    if ended_w:
        prefix(u, z, nr, w["reports"], 0, a, b)
    return min(len(u), len(z))


def paired(doc, epoch, series, left, right):
    # Preserve the original indices. A successor after the window still
    # identifies a closed process but cannot support that process's receipts.
    parts = doc["parts"]
    p = [(i, v) for i, v in enumerate(parts)
         if v["first"]+epoch <= right and v["last"]+epoch > left]
    q = [(i, w) for i, w in enumerate(series) if w["a"] <= right and w["z"] > left]
    need(len(p) == len(q), "session pairing")
    all_hits, backed, stamps, labels = [], [], Counter(), set()
    reports_seen = restart_tail = same_tick = 0
    last_report = None
    for (i, v), (j, w) in zip(p, q, strict=True):
        ended_v, ended_w = i+1 < len(parts), j+1 < len(series)
        closed = ended_v and ended_w
        need(v["first"]+epoch == w["a"], "session start")
        if closed:
            need(v["last"]+epoch == w["z"] and len(v["reports"]) == len(w["reports"]),
                 "truncated closed process")
        else:
            need(min(v["last"]+epoch, w["z"]) >= right, "truncated session")
        common_events = check_snapshot_order(v, epoch, w, ended_v, ended_w)
        need(bool(v["reports"]) == bool(w["reports"]), "report presence")
        reports = v["reports"][:len(w["reports"])]
        for r, s in zip(reports, w["reports"]):
            need(all(type(row[k]) is int and row[k] >= 0
                     for row in (r, s) for k in (0, 2, 3)), "report fields")
            need((r[0]+epoch, r[2], r[3]) == (s[0], s[2], s[3]), "report disagreement")
            need((r[1] is None) == (s[1] is None), "display presence")
        need(all(a[2] <= b[2] and a[3] <= b[3] for a, b in zip(reports, reports[1:])),
             "counter rollback")
        reports_seen += len(reports)
        last_report = reports[-1][0]+epoch if reports else None
        if not closed:
            need(reports and last_report >= right, "missing common endpoint")
        # Compare the full window including R. After R a new line may have
        # arrived in the final report's second after the snapshot was taken.
        through = max(right, last_report-1) if reports else right
        x = [(t+epoch, NAMES[k]) for t, k, *_ in v["outcomes"] if t+epoch <= through]
        y = [(t, k) for t, k in w["events"] if t <= through]
        need(x == y, "event disagreement")
        # Richer projections also preserve the ordered latency and error
        # columns. Match them only over the common part of the event stream.
        if "latency_ms" in w or "reasons" in w:
            times, reasons = iter(w["latency_ms"]), iter(w["reasons"])
            for _, k, ms, _ in v["outcomes"][:common_events]:
                if k in ("closed", "error"):
                    need(next(reasons) == ("closed" if k == "closed" else "other"), "error kind")
                else:
                    actual = next(times)
                    need(type(ms) is type(actual) and ms == actual, "event latency")
        # The first/last stamped lines may carry neither a job nor an
        # outcome. A later snapshot can have a different final stamp.
        # Only common boundaries in the diagnostic interval are used.
        if left < w["a"] <= right:
            labels.add(w["a"])
        if v["last"]+epoch == w["z"] and left < w["z"] <= right:
            labels.add(w["z"])
        # Jobs are in the relative projection only. Include their labels
        # in the conditional diagnostic, never in the receipt numerator.
        labels.update(t+epoch for t in v["jobs"] if left < t+epoch <= right)
        labels.update(t for t, _ in x if left < t <= right)
        labels.update(r[0]+epoch for r in reports if left < r[0]+epoch <= right)
        hits = [t for t, k in x if k == "accepted"]
        n = reports[-1][2] if reports else 0
        all_hits.extend(hits)
        backed.extend(hits[:n])
        stamps.update(set(t for t in hits if left < t <= right))
        tail = [t for t in hits[n:] if left < t <= right]
        # Only count a restart tail when the common report is the last
        # report of a known closed process. Never borrow a successor's count.
        final_seen = (ended_v or ended_w) and len(v["reports"]) == len(w["reports"])
        restart_tail += len(tail) if final_seen else 0
        same_tick += sum(t == last_report for t in tail)
    return dict(all_hits=all_hits, backed=backed, labels=labels, last_report=last_report,
                sessions=len(p), common_reports=reports_seen, restart_tail=restart_tail,
                same_tick=same_tick, shared=sum(n > 1 for n in stamps.values()))


def validate_series(series):
    prev = 0
    for w in series:
        a, z = w["a"], w["z"]
        need(type(a) is type(z) is int and prev <= a <= z, "session order")
        prev = z
        need(type(w["events"]) is type(w["reports"]) is list, "session columns")
        if "latency_ms" in w or "reasons" in w:
            n_errors = sum(k == "ERROR" for _, k in w["events"])
            need(type(w.get("reasons")) is type(w.get("latency_ms")) is list and
                 len(w["reasons"]) == n_errors and
                 len(w["latency_ms"]) == len(w["events"])-n_errors, "detail length")
        groups = {"accepted": [], "invalid": []}
        last = a
        for t, k in w["events"]:
            need(type(t) is int and last <= t <= z and k in NAMES.values(), "event sequence")
            if k in groups:
                groups[k].append(t)
            last = t
        need(w["reports"] or not w["events"], "reportless events")
        last = None
        for r in w["reports"]:
            t = r[0]
            need(all(type(r[j]) is int and r[j] >= 0 for j in (0, 2, 3)) and
                 a <= t <= z and (last is None or 0 < t-last <= 70), "report sequence")
            for hits, n in zip(groups.values(), r[2:4], strict=True):
                need(bisect_left(hits, t) <= n <= bisect_right(hits, t), "event prefix")
            last = t
        rt.joint_prefix(w["events"], w["reports"], "accepted")


def sensitivity(doc, epoch, series, steps, origin, left, right, skew, coverage, endpoint):
    if skew is None:
        return None, "boundary_or_coverage"
    shifted = right*NS+skew
    hi = max(right, (shifted+NS)//NS)
    # A process launched just outside R cannot supply the missing padding
    # for the last process in the fixed interval.
    if hi > coverage or endpoint is None or endpoint < hi:
        return None, "no_padding"
    try:
        extra = paired(doc, epoch, series, left-1, hi)
    except ValueError:
        # The primary window has already been checked without this padding.
        return None, "padding_disagreement"
    if extra["last_report"] is None or extra["last_report"] < hi:
        return None, "no_padding"
    if not reachable_seconds(steps, (t-origin for t in extra["labels"])):
        return None, "unreachable_label"
    low = sum((left+1)*NS < t*NS <= shifted-NS for t in extra["backed"])
    high = sum((left-1)*NS < t*NS <= shifted+NS for t in extra["all_hits"])
    elapsed = (right-left)*NS-skew
    need(0 <= low <= high and elapsed > 0, "time bounds")
    return dict(same_labels_minimum=required(elapsed),
                elapsed_receipt_range=[low, high], calibrated=False), "conditional"


def compare(doc, epoch, series, steps, left, length, review):
    need(type(epoch) is type(left) is type(length) is int and length in (43200, DAY), "scope")
    need(doc["unit"] == UNIT and type(doc["unit"]) is int, "unit")
    if "binding" in doc:
        need(type(doc["binding"]["epoch"]) is int and doc["binding"]["epoch"] == epoch,
             "epoch disagreement")
    right = left+length
    log = rt.covered_log(doc, right-epoch, review)
    validate_series(series)
    for part in doc["parts"]:
        rt.joint_prefix(part["outcomes"], part["reports"], "ok")
    need(series and series[0]["reports"], "missing initial report")
    origin = series[0]["reports"][0][0]
    for w in reversed(series):
        if w["reports"]:
            stop = w["reports"][-1][0]
            break
        need(w["a"] > right and not w["events"], "unreported final process overlaps scope")
    coverage = min(stop, epoch+log.right)
    need(max(origin, epoch+log.left) <= left and coverage >= right, "incomplete fixed interval")
    skew = clock_model(steps, origin, stop, left, right)
    base = paired(doc, epoch, series, left, right)

    def bucket(a, b):
        row = log.interval(a-epoch, b-epoch)
        supported = sum(a < t <= b for t in base["backed"])
        need(sum(a < t <= b for t in base["all_hits"]) == row["accepted"] >= supported,
             "fixed count")
        return dict(accepted=row["accepted"], supported=supported, stale=row["stale"],
                    invalid=row["invalid"], errors=row["errors"],
                    gap_s=row["session_gap_s"], unpaired_s=row["unpaired_s"])

    totals = bucket(left, right)
    hourly = [bucket(a, a+3600) for a in range(left, right, 3600)]
    need(all(sum(row[k] for row in hourly) == v for k, v in totals.items()), "hourly partition")
    raw, supported = totals["accepted"], totals["supported"]
    if length == DAY:
        full = rt.audit(doc, left-epoch, review)
        need(full["raw_receipts"] == raw and full["counter_supported"] >= supported, "tail replay")
    model, status = sensitivity(doc, epoch, series, steps, origin, left, right, skew, coverage,
                                base["last_report"])
    return dict(seconds=length, scope="fixed_day" if length == DAY else "first_half_only",
                sessions=base["sessions"], common_reports=base["common_reports"],
                **totals, hourly=hourly, unresolved=raw-supported, shared_seconds=base["shared"],
                unconfirmed_before_restart=base["restart_tail"],
                unconfirmed_in_final_report_second=base["same_tick"],
                local_th=review.rate(raw, length), supported_th=review.rate(supported, length),
                nominal_minimum=required(length*NS), clock_sensitivity=model, clock_status=status,
                pool_verified=None, qualified=None)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("relative",type=Path)
    cli.add_argument("epoch",type=int)
    cli.add_argument("series",type=Path)
    cli.add_argument("clock_steps",type=Path)
    cli.add_argument("anchor",type=int)
    cli.add_argument("--first-half",action="store_true")
    cli.add_argument("--validation-dir",type=Path,default=rt.DEFAULT)
    a=cli.parse_args()
    r=rt.upstream(a.validation_dir)
    result=compare(r.read(a.relative),a.epoch,json.loads(a.series.read_bytes()),
                   json.loads(a.clock_steps.read_bytes()),a.anchor,43200 if a.first_half else DAY,r)
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
