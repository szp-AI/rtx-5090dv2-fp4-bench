"""Carry c8x64 occupancy settings through the two-manifest stream. Default is offline."""
import argparse
from contextlib import ExitStack
import gzip
import json
from pathlib import Path
import shutil
import subprocess
import sys
from time import perf_counter_ns as clock
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "validation-20261228"
sys.path[:0] = [str(HERE), str(BASE)]
import residency as screen
import stream_device as sd
import stream_review as review
import stream_run as run
from stream_protocol import (COLUMNS, DURATION, EPOCH, FLIGHT, LANES, MODE, N, NS, RING, RULE,
                             WORDS, encode, locks, need, number, read, save, sha, threshold)

TAG, KIND = "c8x64", "dv2-residency-1"


def contract(kib):
    need(type(kib) is int and kib in screen.KIB, "expected 0, 14 or 29 KiB")
    return dict(tag=TAG, image=screen.IMAGE, shared_bytes=1024*kib,
                blocks=screen.CAP[screen.KIB.index(kib)])


class ResidentGPU(sd.GPU):
    """Reuse the original copy, compute and readback calls. Change one launch argument."""
    def bind(self, d):
        c = d["contract"]
        need(number(c["shared_bytes"]) and encode(c) == encode(contract(c["shared_bytes"]//1024)),
             "unexpected launch contract")
        need(d["capacity"] == 6 and "launches" not in d, "zero-byte query or duplicate binding")
        need((self.g["grid"], self.g["nt"], self.g["reg"], self.g["image"]) ==
             (1020, 256, 40, screen.IMAGE), "unexpected arm")
        q = SimpleNamespace(cu=self.cu, fs={TAG: self.fn})
        blocks = screen.query(q)[screen.KIB.index(c["shared_bytes"]//1024)]
        need(blocks == c["blocks"], "capacity mismatch")
        self.size, self.kernel = c["shared_bytes"], self.fn
        d["capacity"] = blocks
        self.record = d["launches"] = dict(shared_bytes=self.size, blocks=blocks,
                                            calls=0, layout_calls=0)

    def transfer(self, s, epoch, rounds=32768):
        need(self.fn is self.kernel and self.record["shared_bytes"] == self.size and
             self.g["grid"] == 1020 and self.g["nt"] == 256, "changed launch")
        original = self.cu
        sent = False

        def forward(name, *args):
            nonlocal sent
            if name == "cuLaunchKernel":
                need(not sent and len(args) == 11 and args[0] is self.kernel and
                     args[1:8] == (1020, 1, 1, 256, 1, 1, 0) and args[8] is self.compute and
                     args[9] is s.argv and args[10] is None and s.args[-1].value == rounds, "launch ABI")
                args = (*args[:7], self.size, *args[8:])
                sent = True
            return original(name, *args)

        self.cu = forward
        try:
            super().transfer(s, epoch, rounds)
        finally:
            self.cu = original
        need(sent, "missing launch")
        self.record["calls"] += 1
        self.record["layout_calls"] += int(rounds == 1)


def dual(folder, folders):
    """Replay the same result through the interval and exact-integer checkers."""
    d = read(folder/"run.json.gz")
    need(d["format"] == KIND, "expected a residency result")
    py = review.review(folder, folders)
    code = """const {inspect}=require('./stream_exact.cjs');
    process.stdout.write(JSON.stringify(inspect(process.argv[1],process.argv.slice(2))));"""
    node = json.loads(subprocess.check_output(
        ["node", "-e", code, str(folder), *map(str, folders)], cwd=BASE, timeout=240))
    rate = py["rate"]
    need(py["validated"] is True and py["device_pass"] is None and
         py["artifact"] == sha(encode(d)) and node["inputs"] == 2*EPOCH, "stream identity")
    for k, name in (("mode", "mode"), ("shots", "verified_shots"), ("words", "words"),
                    ("monotonic_ns", "elapsed_ns"), ("batches", "groups")):
        need(rate[k] == node[name], "independent totals")
    if d["mode"] == "host":
        need(node["device_rate"] is node["threshold"] is None, "host scope")
    else:
        need(node["threshold"] is rate["rate_threshold"] and
             abs(node["device_rate"]-rate["full_rate"]) < 1e-8, "independent rates")
        need(py["telemetry"]["max_gap_ns"] <= NS, "monitor gap")
    return d, py


def admission(args, meta):
    need(args.screen is not None and args.release is not None, "short residency result required")
    plan = screen.checks(args.release)
    raw = args.screen.read_bytes()
    short = json.loads(gzip.decompress(raw))
    result = screen.verify(plan, short)
    need(result["status"] == "SCREEN_ONLY" and result["evaluable"] and
         not result["issues"] and result["simulation"] is False, "unusable screen")
    meta["screen_file"] = sha(raw)
    if meta["mode"] == "duration":
        need(args.pilot is not None, "pilot required")
        pilot, checked = dual(args.pilot, args.locks)
        need(pilot["mode"] == "pilot" and pilot["screen_file"] == meta["screen_file"] and
             pilot["contract"] == meta["contract"], "pilot lineage")
        meta["pilot_artifact"] = checked["artifact"]


def verify(args):
    d, parsed = dual(args.review, args.locks)
    rate = parsed["rate"]
    out = dict(mode=d["mode"], contract=d["contract"], shots=rate["shots"], words=rate["words"],
               elapsed_ns=rate["monotonic_ns"], dual_replay=True, device_pass=None)
    if d["mode"] == "host":
        return out
    proof = dict(mode=d["mode"], contract=d["contract"])
    admission(args, proof)
    need(all(d[k] == v for k, v in proof.items()), "stage linkage")
    out["tops"] = rate["full_rate"]
    if d["mode"] == "duration":
        need(parsed["needs_screen_and_pilot"] is True and out["elapsed_ns"] >= DURATION, "exposure")
        out["device_pass"] = threshold(out["shots"], out["elapsed_ns"])
    return out


def prepare(args):
    rule = review.plan()
    c = contract(args.kib)
    r61 = screen.checks(args.release)
    need(r61["arms"][TAG] == rule["arms"][TAG], "arm table")
    mods = sd.imports(args.release/"r61", args.build)
    mode = "duration" if args.mode == "preflight" else args.mode
    need(all(read(folder/"lock.json") == v["lock"] and read(folder/"plan.json") == v["plan"]
             for folder, v in zip(args.locks, rule["input_controls"], strict=True)), "lock revision")
    epochs, leaves, roots = locks(args.locks, c, mode)
    need(len(epochs) == 2 and len(leaves) == 2*EPOCH, "two manifests required")
    engines = sd.engines(epochs, *mods[:2])
    limit = len(leaves) if mode == "duration" else args.count
    need(mode == "duration" or N <= limit <= 4096 and limit % N == 0, "bounded rehearsal")
    meta = dict(format=KIND, mode=mode, complete=False, contract=c, epochs=epochs,
                plan=review.BASE_PIN, sources=review.resident_sources(), columns=COLUMNS,
                lanes=LANES, rule=RULE, fixture=MODE, ring=RING, flight=FLIGHT, limit=limit,
                attempted_gpu=False, negative_controls=26)
    return r61, mods, engines, run.Ledger(epochs, leaves, roots), meta


def device_trial(args, prepared, matrix, binary):
    plan, mods, engines, ledger, d = prepared
    dev, observer = mods[2:4]
    quiet, eng = observer.dependencies()
    sd.wait_idle(quiet, 0)
    with ExitStack() as monitoring:
        w = observer.Monitor(monitoring, d, quiet, eng)
        try:
            w.ready()
            try:
                with ExitStack() as resources:
                    d["attempted_gpu"] = True
                    gpu = ResidentGPU(resources, w, dev, TAG, plan["arms"][TAG], binary, d)
                    gpu.bind(d)
                    w.guard(True)
                    d["before"] = gpu.controls(matrix, [0, 1, 2, 3, 4], w)
                    run.measure(gpu, w, engines, d, ledger, d["limit"])
                    d["after"] = gpu.controls(matrix, [5, 6, 7, 8, 0], w)
                    w.guard(True)
                    d["final_check"] = True
                    need(d["seen"], "missing own context")
            finally:
                w.guard(True)
                d["after_release"] = True
        finally:
            d["end_ns"] = clock()-w.t0


def execute(args):
    prepared = prepare(args)
    plan, mods, engines, ledger, d = prepared
    if args.mode != "host":
        check, matrix = mods[4].replay(args.reference, args.release/"r61/host.json")
        binary = mods[4].compile_set(args.compiler, plan["arms"])[TAG]
        need(sha(binary) == d["contract"]["image"], "wrong image")
        if args.mode == "preflight":
            print("Offline only", len(ledger.leaves), "distinct inputs", len(matrix)*WORDS,
                  "control words", d["contract"])
            return
        admission(args, d)
        d["controls"] = check["inputs"]
    dest = args.target
    need(shutil.disk_usage(dest.parent).free > 320*2**20, "storage buffer")
    dest.mkdir()
    try:
        if args.mode == "host":
            run.measure(sd.CPU(engines), None, engines, d, ledger, d["limit"])
        else:
            device_trial(args, prepared, matrix, binary)
        d["complete"] = True
    except BaseException as exc:
        d.update(complete=False, exception_type=type(exc).__name__)
        raise
    finally:
        d["shots_saved"] = len(ledger.rows)
        d["times_sha256"] = save(dest/"times.json.gz", ledger.rows)
        raw = bytes(ledger.raw)
        with (dest/"receipts.bin").open("xb") as out:
            out.write(raw)
        need((dest/"receipts.bin").read_bytes() == raw, "receipt readback")
        d["receipts_sha256"] = sha(raw)
        save(dest/"run.json.gz", d)
    args.review = dest
    print(json.dumps(verify(args)))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("release", type=Path)
    cli.add_argument("build", type=Path)
    cli.add_argument("locks", type=Path, nargs=2)
    cli.add_argument("--mode", choices=("preflight", "host", "pilot", "duration"), default="preflight")
    cli.add_argument("--kib", type=int, choices=screen.KIB)
    cli.add_argument("--count", type=int, default=64)
    for key in ("target", "review", "compiler", "reference", "screen", "pilot"):
        cli.add_argument("--"+key, type=Path)
    a = cli.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode, "python -I -B")
    for k, v in vars(a).items():
        if isinstance(v, Path):
            setattr(a, k, v.resolve())
    a.locks = [p.resolve() for p in a.locks]
    if a.review:
        need(a.target is None and a.mode == "preflight" and a.kib is None, "review scope")
        print(json.dumps(verify(a)))
        return
    need(a.kib is not None and (a.target is None) == (a.mode == "preflight"), "reservation or target")
    need(a.mode == "host" or (a.reference and a.compiler), "reference and compiler")
    need(a.mode not in ("duration", "pilot") or a.screen, "device requires a screen")
    need(a.mode != "duration" or a.pilot, "duration requires a pilot")
    execute(a)


if __name__ == "__main__":
    main()
