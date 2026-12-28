"""Offline joint-history counterexample. Run with python -I -B test_carry.py.

The Python check uses the full synthetic R61 meter and screen replay. The
Node cross-check sees only the schedule and duration projection. Neither
the test nor the reported ratios measure hardware or qualify a candidate.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
BASE, EXTRA = 40_000_000, 4_000_000


def check(ok, message):
    if not ok:
        raise AssertionError(message)


def carry_ns(i, history):
    # The current reservation, position within a turn, and input are hidden.
    return BASE + EXTRA * (i >= 8 and history[-4] == 29 and history[-8] == 14)


def fixture(duration_ns=carry_ns, occupancy_dir=None, release=None):
    """Return (plan, full simulation) using one integer wall time per launch.

    duration_ns is a sequence or a function (i, prior_KiB_tuple) -> integer ns.
    All physical launches contribute to history, including lead-ins.
    """
    check(sys.flags.isolated and sys.dont_write_bytecode, "use python -I -B")
    directory = Path(occupancy_dir or HERE).resolve()
    root = Path(release or directory.parent).resolve()
    sys.path.insert(0, str(directory))
    import support
    t = support.screen_module(directory)
    import history
    import test_residency as helper
    for module in (support, history, helper, history.legacy, helper.t):
        check(Path(module.__file__).resolve().parent == directory, "occupancy source")
    reference = t.checks(root)
    check(Path(sys.modules["review"].__file__).resolve() == root/"r61"/"review.py", "R61 source")
    plan, scores = t.trial_plan(t.BALANCED)
    check(len(plan) == 1286 and scores == 1024, "balanced plan")
    arms = tuple(v[-1] for v in plan)
    times = ([duration_ns(i, arms[:i]) for i in range(len(plan))]
             if callable(duration_ns) else list(duration_ns))
    check(len(times) == len(plan) and all(type(t) is int and t > 10_000 for t in times),
          "expected one integer duration above 10000 ns per launch")
    # Use only the row metadata from the old example. Set all clocks before
    # simulated_record generates guard samples and checked times in sequence.
    rows = history.example(plan, (0, 29))
    for i, ns in enumerate(times):
        rows[i] = dict(helper.replace_time(rows[i], ns, ns), inner_ns=ns-10_000)
    doc = helper.simulated_record(reference, rows)
    doc.update(t.header(reference, t.BALANCED))
    doc["assessment"] = t.verify(reference, doc, simulation=True)
    check(doc["assessment"]["coverage"]["checkpoints"] == 2587, "checkpoint replay")
    return plan, doc


def inspect(directory, root):
    plan, doc = fixture(carry_ns, directory, root)
    import support
    assessment = doc["assessment"]
    check(assessment["status"] == "SCREEN_ONLY" and not assessment["issues"]
          and assessment["evaluable"] and assessment["simulation"]
          and assessment["qualification"] is False, "unexpected screen verdict")
    replay = json.loads(json.dumps(doc, allow_nan=False))
    report = support.analyze(root, replay, simulation=True, occupancy=directory)
    support.verify_node(report, replay, directory)
    check(report["brief_inner_rows"] == [], "short launch")
    arms = [r[-1] for r in plan]
    results = []
    for item, expected in zip(report["timing"], (18, 20, 20, 22), strict=True):
        index, side = item["index"], item["side"]
        counts = Counter((arms[i-4], arms[i-8], arms[i]) for i, entry in enumerate(plan)
                         if entry[:4] == ("score", index, side, 0))
        hits = [counts[29, 14, arm] for arm in (14, 29)]
        check(hits == [0, expected] and sum(counts.values()) == 128, "joint exposure")
        overlap = sum(min(counts[a, b, 14], counts[a, b, 29])
                      for a, b in {(x, y) for x, y, _ in counts})
        check(overlap > 0, "missing common histories")
        check(not any(item["denominator_conflict"].values()) and
              not any(item["inner_alert"].values()), "clock alert")
        for timer in support.TIMERS:
            main = item[timer]["pair0"]
            a, b = main["ns"]
            check(b-a == expected*EXTRA and (b-a)*100_000 > a*2244, "apparent advantage")
            check(main["omit8"] == [1]*8 and not main["unstable"], "omission sensitivity")
            for key in ("pair1", "repeat14"):
                check(item[timer][key]["direction"] == 0, "unbalanced control")
        a, b = item["wall_ns"]["pair0"]["ns"]
        check(a == 64*BASE and b == a+expected*EXTRA, "wall totals")
        results.append(dict(index=index, side=side, delayed_14_29=hits,
                            wall_ns=[a, b], apparent_gain_pct=100*(b-a)/a,
                            joint_common_weight=overlap))
    # Removing one condition must restore detection by the original lag test.
    _, single = fixture(lambda i, h: BASE + EXTRA*(i >= 8 and h[-8] == 14), directory, root)
    rejected = single["assessment"]
    check(rejected["status"] == "INCONCLUSIVE" and any(
          issue["reason"] == "lag_sensitive" and any(a["lag"] == 8 for a in issue["alerts"])
          for issue in rejected["issues"]), "single-lag control")
    return dict(simulation=True, qualification=False, current_effect_ns=0,
                base_ns=BASE, extra_ns=EXTRA, trigger_KiB={"lag4": 29, "lag8": 14},
                launches=len(plan), checkpoints=len(doc["checkpoints"]),
                screen=assessment["status"], lag8_only=rejected["status"],
                python_replay="full synthetic R61", node_replay="schedule and durations only",
                tied_total_controls=["14_vs_0", "repeat14"], timers=list(support.TIMERS),
                main_positive_omissions_per_layer=8, layers=results)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--occupancy-dir", type=Path, default=HERE)
    cli.add_argument("--release", type=Path)
    args = cli.parse_args()
    directory = args.occupancy_dir.resolve()
    root = (args.release or directory.parent).resolve()
    print(json.dumps(inspect(directory, root), allow_nan=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
