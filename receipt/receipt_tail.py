"""Offline cross-check for one preselected PRL day. Print aggregate counts only."""
import argparse
import bisect
import hashlib
import importlib.util
import json
from pathlib import Path

DEFAULT = Path(__file__).resolve().parent.parent / "validation-20261228"
PINS = {
    "prl_review": "116d8a1e7b5813aa8480ea1be8753b5c606803fb3a7908a7f7a6ceadf08ab084",
    "prl_capture": "6af35e73123c00421ae5eaa3ce31ff2ba53c8f06a5b765aa47d87242434d667b",
}


def need(condition, label):
    if not condition:
        raise ValueError(label)


def upstream(folder=DEFAULT, name="prl_review"):
    """Use only the audited upstream code, allowing a CRLF checkout."""
    path = Path(folder) / (name + ".py")
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    need(hashlib.sha256(raw).hexdigest() == PINS[name], "upstream revision")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    exec(compile(raw, str(path), "exec"), module.__dict__)
    return module


def joint_prefix(events, reports, accepted):
    """Both counters must be attainable at the same cut in the saved order.

    Per-kind timestamp bounds are checked by the caller. After dropping
    non-counter events a report (a, b) fixes the cut at a+b, even when
    many outcomes have the report's second. Do not reorder tied events.
    """
    counts = [0]
    for _, kind, *_ in events:
        if kind in (accepted, "invalid"):
            counts.append(counts[-1] + (kind == accepted))
    prior = (0, 0)
    for row in reports:
        a, b = row[2:4]
        need(type(a) is type(b) is int and a >= prior[0] and b >= prior[1],
             "counter rollback or type")
        need(a+b < len(counts) and counts[a+b] == a, "ambiguous joint counter prefix")
        prior = (a, b)


def covered_log(doc, right, review):
    """Only a strictly post-window reportless suffix can be left out of Log.

    Validate every segment first. Keep the original doc for restart accounting.
    Log needs endpoint reports and uses the final one for coverage.
    """
    parts = doc["parts"]
    need(all(type(part[k]) is list for part in parts for k in ("reports", "jobs", "outcomes")),
         "session columns")
    review.validate(doc)
    need(parts[0]["reports"], "missing initial report")
    n = len(parts)
    for part in reversed(parts):
        if part["reports"]:
            break
        need(type(part["first"]) is type(part["last"]) is int and part["first"] > right
             and not part["outcomes"] and part["version"] is None,
             "unreported final process overlaps scope or carries data")
        n -= 1
    return review.Log(dict(doc, parts=parts[:n]))


def audit(doc, left, review):
    """Preserve (left, left + 86400] and reconcile each session separately."""
    need(type(left) is int and left >= 0, "fixed left endpoint")
    need(type(doc["unit"]) is int and doc["unit"] == 2**53, "work per receipt")
    need((review.WORK, review.DAY, review.GOAL, review.TARGET) ==
         (2**53, 86400, 400, 3837), "unexpected rate convention")
    parts = doc["parts"]
    need(parts and parts[0]["reports"], "missing initial report")
    for part in parts:
        need(all(type(part[k]) is int for k in ("first", "last")), "session bounds")
        for row in part["reports"]:
            need(len(row) == 10 and all(type(n) is int and n >= 0 for n in row[2:4]),
                 "integer counters required")
    right = left + review.DAY
    log = covered_log(doc, right, review)
    need(log.left <= left and right <= log.right, "incomplete day")
    raw = log.interval(left, right, True)
    supported = tail = before_restart = same_tick = 0
    affected = 0
    sessions_by_second = {}
    for i, part in enumerate(parts):
        joint_prefix(part["outcomes"], part["reports"], "ok")
        hits = [t for t, kind, _, _ in part["outcomes"] if kind == "ok"]
        if not hits:
            continue
        # A cumulative report covers a prefix of the *whole session*. It may
        # include only some events in its own second. Clip to the day last.
        stamp, _, counter = part["reports"][-1][:3]
        start = bisect.bisect_right(hits, left)
        end = bisect.bisect_right(hits, right)
        cut = max(start, min(end, counter))
        n = end - cut
        supported += cut - start
        tail += n
        affected += int(n > 0)
        before_restart += n if i + 1 < len(parts) else 0
        same_tick += sum(t == stamp for t in hits[cut:end])
        for t in set(hits[start:end]):
            sessions_by_second[t] = sessions_by_second.get(t, 0) + 1
    # Equal timestamps within a process may correspond to distinct receipts.
    # Touching sessions need separate evidence to settle duplicate identity.
    shared = sum(n > 1 for n in sessions_by_second.values())
    need(raw["accepted"] == supported + tail, "receipt partition")
    threshold = supported * doc["unit"] >= 400 * 10**12 * 86400
    if not raw["verified_local_day"]:
        status = "below_local_threshold"
    elif shared:
        status = "unresolved_session_boundary"
    elif not threshold:
        status = "threshold_depends_on_unconfirmed_tail"
    elif tail:
        status = "threshold_survives_tail_exclusion"
    else:
        status = "counter_supported_local_threshold"
    return dict(schema="prl-session-tail-1", seconds=review.DAY, work=review.WORK,
                target_receipts=review.TARGET, raw_receipts=raw["accepted"],
                raw_th=raw["accepted_th"], raw_local_threshold=raw["verified_local_day"],
                stale=raw["stale"], invalid=raw["invalid"], session_gap_s=raw["session_gap_s"],
                counter_supported=supported, counter_supported_th=review.rate(supported),
                unconfirmed=tail, unconfirmed_before_restart=before_restart,
                unconfirmed_in_final_report_second=same_tick, sessions_with_tail=affected,
                shared_receipt_seconds_across_sessions=shared,
                threshold_after_tail_exclusion=threshold, status=status,
                pool_verified=None, qualified=None)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("filtered", type=Path)
    cli.add_argument("anchor_seconds", type=int)
    cli.add_argument("--validation-dir", type=Path, default=DEFAULT)
    args = cli.parse_args()
    review = upstream(args.validation_dir)
    result = audit(review.read(args.filtered), args.anchor_seconds, review)
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
