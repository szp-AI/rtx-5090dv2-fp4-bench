"""Bounded A vs D synthetic trial. The device path requires explicit opt-in."""
import argparse
from contextlib import ExitStack
from pathlib import Path
from time import perf_counter_ns
import os
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import compile_steady as build
from compile_steady import need


def setup(validation):
    global k, crossed, meter, proto
    sys.path.insert(0, str(validation))
    import k780_trial as k, crossed, stream_meter as meter, stream_protocol as proto
    need(k.MAC == crossed.MAC == 7301444403200 and k.COUNT == 696320, "work")


def plan(other):
    need(other in ("D", "B", "C"), "challenger")
    base = proto.read(k.root / "k780_inputs.json")
    images = proto.read(ROOT / "build.json")["images"]
    # R39's harness calls its control "old". Explicitly bind it to A (fold28).
    tags = {"old": "A", other: other}
    code = {key + s: images[tag + s]["cubin_sha256"]
            for key, tag in tags.items() for s in ("", "_check")}
    need(code["old"] == base["code"]["fold28"] and
         code["old_check"] == base["code"]["fold28_check"], "control")
    return dict(arms=tags, challenger=other, code=code, records=base["records"],
                order=k.matched.ORDER, shifts=[0, 1], macs=k.MAC)


def load_host(a, p):
    for name in ("TEMP", "TMP", "TMPDIR"):
        os.environ[name] = str(ROOT)
    tempfile.tempdir = str(ROOT)
    if a.reference_lib:
        sys.path.insert(0, str(a.reference_lib.resolve()))
        import blake3
        need(blake3.__version__ == "1.0.12", "reference library")
    pw, release, old, nv = (path.resolve() for path in (a.lab, a.release, a.old, a.tools))
    modules = k.load_lab(pw, release)
    data, manifest = k.fixture(modules[1])
    need(manifest == proto.read(k.root / "k780_inputs.json"), "R39 fixtures")
    full, trial, args, _, code = k.build.toolchain(pw, old, nv)
    need((full, trial) == modules[:2], "host module mismatch")
    os.environ["PATH"] = str(nv) + os.pathsep + os.environ["PATH"]
    images = proto.read(ROOT / "build.json")["images"]
    bins = {}
    with os.add_dll_directory(str(nv)), tempfile.TemporaryDirectory(dir=ROOT) as temp:
        lib = full.issue.tools(args)
        for key, arm in p["arms"].items():
            full.SPECS[key] = (0, 0, 0, 0)
            changed = code[0], build.schedule(code[1], *build.ARMS[arm]), code[2]
            for suffix in ("", "_check"):
                src = build.FLAGS + full.unit(changed, "upstream", bool(suffix))
                m, trace, cub = build.inspect(full, lib, args, src, temp)
                if not suffix:
                    m["middle_lds_pair_after_imma"] = build.load_pairs(trace)
                    need(m["stack"] == m["loads"] == m["stores"] == 0, "timing spill")
                need(m == images[arm + suffix] and build.sha(cub) == p["code"][key + suffix],
                     "static image drift")
                bins[key + suffix] = cub, dict(m, kind="k", entry="kernel", nt=256, smem=96272)
    trial.TAGS[:] = list(p["arms"])
    need(set(bins) == set(p["code"]), "image set")
    return modules, data, bins


def clock_review(runs):
    """Treat both arms symmetrically. Keep doubtful raw records for review."""
    rows = [r for run in runs for r in run]
    bad = [i for i, r in enumerate(rows) if r["event_ns"] - r["wall_ns"] >
           max(1_000_000, (r["wall_ns"] + 99) // 100)]
    scored = [r for r in rows if r["position"] >= 0]
    groups = {"pooled": scored}
    for key, values in (("side", (0, 1)), ("index", (2, 3))):
        for value in values:
            groups[f"{key}_{value}"] = [r for r in scored if r[key] == value]
    for j, run in enumerate(runs):
        groups[f"shift_{j}"] = [r for r in run if r["position"] >= 0]
    conflicts = []
    for label, group in groups.items():
        need(sum(r["bit"] == 0 for r in group) * 2 == len(group) > 0, "equal work")
        # Equal work per arm, so compare sums in integer nanoseconds.
        wall, event = [sum((1 - 2 * r["bit"]) * r[field] for r in group)
                       for field in ("wall_ns", "event_ns")]
        if wall * event < 0:
            conflicts.append(label)
    return dict(withheld=bool(bad or conflicts), event_outside_wall_batches=bad,
                opposing_directions=conflicts)


def audit(d, p):
    other = p["challenger"]
    need(d["complete"] is True and d["plan"] == proto.sha(proto.encode(p)) and
         type(d["capacity"]) is dict and set(d["capacity"]) == set(p["code"]) and
         all(type(v) is int and v == 1 for v in d["capacity"].values()), "record binding")
    origin = d["bench_start_ns"]
    need(proto.number(origin) and d["end_ns"] < 190 * proto.NS, "budget")
    n = len(d["checkpoints"])
    cps = meter.replay(d, set(range(13)) | {n-2, n-1})
    wanted, seq, cursor = [], [], 13

    def bind(index):
        for tag in p["arms"]:
            x = p["records"][index]
            wanted.append(dict(tag=tag, seed=x["seed"], digest=x["digests"], physical=x["digests"],
                               lanes=k.COUNT, guards=True, stopped=True, selected=x["selected"],
                               count=x["selections"]))
    need(len(d["runs"]) == 2, "both input assignments required")
    for shift, rows in enumerate(d["runs"]):
        pairs = k.check_rows(rows, p["records"], other, shift)
        j = 0
        for group in k.sections(other, shift):
            bind(group[0]["index"])
            cursor += 7
            for _ in group:
                start, end = pairs[j]
                need(cursor + 1 < n and cps[cursor][1] <= origin + start and
                     origin + end <= cps[cursor+1][0], "timing placement")
                seq.append((start, end))
                j += 1
                cursor += 1
    bind(3)
    cursor += 7
    need(len(wanted) == 66 and proto.encode(wanted) == proto.encode(d["checks"]), "full checks")
    need(cursor + 2 == n and len(seq) == 320 and all(b <= c for (_, b), (c, _) in zip(seq, seq[1:])),
         "checkpoint or batch count")
    stats = crossed.tally("k780", other, d["runs"])
    need(stats["matched_cells"] == 128 and stats["scored_launches"] == 1024, "complete crossover")
    stats["arms"] = ["A", other]
    clocks = clock_review(d["runs"])
    if clocks["withheld"]:
        # Remove the per-pass figures too. Neither clock arbitrates a conflict.
        stats = {key: stats[key] for key in
                 ("arms", "matched_cells", "scored_launches", "qualification", "mining_rate")}
    else:
        rows = [r for run in d["runs"] for r in run if r["position"] >= 0]
        for field in k.matched.CLOCKS:
            stats["clocks"][field]["tmac_s"] = {
                name: k.MAC * 512 / (1000 * sum(r[field] for r in rows if r["arm"] == tag))
                for tag, name in p["arms"].items()}
    samples = d["samples"]
    i = max(q for q, r in enumerate(samples) if r["sample_ns"] <= origin + seq[0][0])
    j = min(q for q, r in enumerate(samples) if r["start_ns"] >= origin + seq[-1][1])
    return dict(scope="synthetic K780 only", comparisons=stats, clock_review=clocks, full_checks=len(wanted),
                measured_launches=1280, telemetry=meter.region(d, i, j), qualified=None)


def measure(host, p, out, seconds):
    modules, values, bins = host
    _, trial, observer, q, eng = modules
    d = dict(complete=False, plan=proto.sha(proto.encode(p)), runs=[[], []], checks=[])
    out.mkdir()
    try:
        k.wait_idle(q, seconds)
        with ExitStack() as es:
            w = observer.Monitor(es, d, q, eng)
            w.ready()
            try:
                with ExitStack() as stack:
                    b = trial.Benchmark(stack, w, bins, d)
                    d["bench_start_ns"] = b.t0 - w.t0
                    d["capacity"] = {tag: m["resident_ctas"] for tag, m in b.meta.items()}
                    w.guard(True)
                    for shift, rows in enumerate(d["runs"]):
                        k.execute_part(b, values, rows, p["challenger"], shift)
                    with ExitStack() as final:
                        b.bind(final, values[3])
                        for tag in p["arms"]:
                            b.verify(tag)
                    w.guard(True)
                    d["final_check"] = True
            finally:
                w.guard(True)
                d["after_release"] = True
                d["end_ns"] = perf_counter_ns() - w.t0
        d["complete"] = True
        result = audit(d, p)
    except BaseException as error:
        d.update(complete=False, exception_type=type(error).__name__)
        raise
    finally:
        proto.save(out / "record.json.gz", d)
    proto.save(out / "result.json", result, False)
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--validation-dir", type=Path, default=build.REFERENCE)
    cli.add_argument("--reference-lib", type=Path)
    cli.add_argument("--challenger", choices=("D", "B", "C"), default="D")
    cli.add_argument("--wait", type=int, default=30)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--host", action="store_true")
    mode.add_argument("--device", type=Path)
    mode.add_argument("--audit", type=Path)
    for arg in ("lab", "release", "old", "tools"):
        cli.add_argument(arg, type=Path, nargs="?")
    a = cli.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode, "use python -I -B")
    setup(a.validation_dir.resolve())
    p = plan(a.challenger)
    if a.audit:
        print(audit(proto.read(a.audit / "record.json.gz"), p))
        return
    need(a.tools is not None, "LAB RELEASE OLD_SOURCE NVRTC_DIR required")
    h = load_host(a, p)
    print("CPU reference and 4 binaries verified", p["arms"], flush=True)
    if a.device:
        print(measure(h, p, a.device.resolve(), a.wait))


if __name__ == "__main__":
    main()
