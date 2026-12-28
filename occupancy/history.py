"""Offline carryover examples for the original c8x64 residency screen."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import residency as legacy

BASE_MS, DELAY_MS = 30, 8
PATTERNS = ((14, 29, 29), (29, 29, 29))


def example(plan, pattern):
    """Build synthetic rows. The extra time depends only on previous launches."""
    pattern = tuple(pattern)
    legacy.require(pattern and all(type(n) is int and n in legacy.KIB for n in pattern),
                   "history in KiB")
    rows, history = [], []
    tick = 0
    for phase, index, side, pair, rotation, position, kib in plan:
        # Include priming launches and cross-group transitions in physical order.
        delayed = tuple(history[-len(pattern):]) == pattern
        ms = BASE_MS + DELAY_MS * delayed
        ns = ms * 1_000_000
        rows.append(dict(phase=phase, index=index, side=side, pair=pair, rotation=rotation,
                         position=position, tag=legacy.NAME, shared_bytes=kib*1024,
                         count=1, words=legacy.WORDS, errors=0, boundaries=True,
                         include_start=tick, begin_ns=tick+1, end_ns=tick+1+ns,
                         checked_ns=tick+2+ns, wall_ns=ns, inner_ns=ns, event_ns=ns,
                         raw_event_ms=float(ms)))
        history.append(kib)
        tick += ns + 1_000_000
    return rows


def summary(rows, pattern):
    """Count affected score rows in each arm and reconstruct the rate ratios."""
    pattern = tuple(pattern)
    values = [r["shared_bytes"] // 1024 for r in rows]
    groups = {}
    for i, r in enumerate(rows):
        if r["phase"] != "score":
            continue
        key = r["index"], r["side"], r["pair"]
        counts, affected = groups.setdefault(key, ([0, 0], [0, 0]))
        arm = legacy.PAIRS[key[2]].index(values[i])
        hit = i >= len(pattern) and tuple(values[i-len(pattern):i]) == pattern
        expected = (BASE_MS + DELAY_MS * hit)*1_000_000
        legacy.require(expected == r["wall_ns"] == r["inner_ns"] == r["event_ns"],
                       "simulated delay disagrees with history")
        counts[arm] += 1
        affected[arm] += int(hit)
    out = []
    for (index, side, pair), (counts, affected) in sorted(groups.items()):
        legacy.require(counts[0] == counts[1] > 0, "unmatched arms")
        totals = [n*BASE_MS + k*DELAY_MS for n, k in zip(counts, affected)]
        out.append(dict(index=index, side=side, pair=pair, KiB=list(legacy.PAIRS[pair]),
                        launches_each=counts[0], affected=affected, total_ms=totals,
                        rate_first_over_second=totals[1]/totals[0]))
    return out


def replay(pattern):
    """Use the original checker without replacing its schedule or entry checks."""
    plan = list(legacy.schedule())
    rows = example(plan, pattern)
    samples = [dict(W=350, delta_mJ=i) for i in range(3)]
    report = legacy.assess(rows, samples, [0, 2])
    legacy.require(report["status"] == "SCREEN_ONLY" and report["evaluable"]
                   and not report["issues"] and report["qualification"] is False,
                   "unexpected screen decision")
    groups = summary(rows, pattern)
    lookup = {(g["index"], g["side"], g["pair"]): g for g in groups}
    pending = {(key, timer) for key in lookup for timer in ("wall_ns", "event_ns")}
    legacy.require(len(lookup) == 8, "missing strata")
    for item in report["timing"]:
        key = item["index"], item["side"], item["pair"]
        pending.remove((key, item["timer"]))
        g = lookup[key]
        legacy.require(item["KiB"] == g["KiB"] and item["launches_each"] == g["launches_each"]
                       and item["ns"] == [t*1_000_000 for t in g["total_ms"]]
                       and item["rate_first_over_second"] == g["rate_first_over_second"],
                       "independent count and timing replay disagree")
    legacy.require(not pending, "missing timing comparison")
    return dict(simulation=True, qualification=False, status=report["status"],
                previous_KiB=list(pattern), base_ms=BASE_MS, extra_ms=DELAY_MS,
                total_launches=len(rows), checked_ratios=len(report["timing"]), groups=groups)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--pattern", type=int, nargs="+", choices=legacy.KIB,
                     help="prior launches in KiB, oldest first")
    opts = cli.parse_args()
    for pattern in ([opts.pattern] if opts.pattern else PATTERNS):
        print(json.dumps(replay(pattern), allow_nan=False))
