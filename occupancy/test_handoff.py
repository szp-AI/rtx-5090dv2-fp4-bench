"""Exercise reservation identity using synthetic metadata or three CPU rehearsals."""
import argparse
from copy import deepcopy
import gzip
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import resident_stream as rs
import stream_protocol as sp


class Handoff(unittest.TestCase):
    def test_context_identity(self):
        rule = rs.review.plan()
        for epoch in rule["input_controls"]:
            identities = {sp.ctx(epoch, rs.contract(k), mode)
                          for k in rs.screen.KIB for mode in ("host", "pilot", "duration")}
            self.assertEqual(len(identities), 9)

    def test_pilot_links(self):
        # Replace the screen and device readers with synthetic records.
        with TemporaryDirectory() as temp:
            path = Path(temp)/"short.gz"
            path.write_bytes(gzip.compress(b"{}", mtime=0))
            args = SimpleNamespace(release=Path(temp), screen=path, pilot="fixture", locks=[])
            pilot = dict(mode="pilot", contract=rs.contract(14), screen_file=sp.sha(path.read_bytes()))
            screen = dict(status="SCREEN_ONLY", evaluable=True, issues=[], simulation=False)
            with patch.object(rs.screen, "checks", return_value={}), \
                 patch.object(rs.screen, "verify", return_value=screen), \
                 patch.object(rs, "dual", return_value=(pilot, {"artifact": "a"*64})):
                meta = dict(mode="duration", contract=rs.contract(14))
                rs.admission(args, meta)
                self.assertEqual(meta["pilot_artifact"], "a"*64)
                for k in (0, 29):
                    with self.assertRaises(ValueError):
                        rs.admission(args, dict(mode="duration", contract=rs.contract(k)))
                for key, value in (("simulation", True), ("evaluable", False),
                                   ("status", "INCONCLUSIVE"), ("issues", ["test"])):
                    with patch.dict(screen, {key: value}), self.assertRaises(ValueError):
                        rs.admission(args, meta.copy())
                pilot["screen_file"] = "c"*64
                with self.assertRaises(ValueError):
                    rs.admission(args, meta.copy())

    def test_prior_review_pair(self):
        rule = rs.review.plan()
        sources = rs.review.resident_sources()
        d = dict(contract=rs.contract(29), mode="host", plan=rs.review.BASE_PIN,
                 sources=sources, epochs=rule["input_controls"])
        prior = {"validation-20261228/stream_review.py":
                 "5285415e2aec0b1c8293a45aa51e80db5de21673c97922f6f08eba8e4b93e0b1",
                 "validation-20261228/stream_exact.cjs":
                 "8aa3b1533ca8fe0220b16e011b7ca8a9b56ac2a40fe220536e0f305ca7bfe5c6"}
        with patch.dict(sources, prior):
            rs.review.resident_record(d, rule)
        for key, value in prior.items():
            with patch.dict(sources, {key: value}), self.assertRaises(ValueError):
                rs.review.resident_record(d, rule)

    def test_residency_meta(self):
        rule = rs.review.plan()
        for k in (0, 14, 29):
            c = rs.contract(k)
            d = dict(contract=c, mode="host", plan=rs.review.BASE_PIN,
                     sources=rs.review.resident_sources(), epochs=rule["input_controls"])
            rs.review.resident_record(d, rule)
            for key, v in (("shared_bytes", c["shared_bytes"]+1), ("blocks", 4),
                           ("tag", "other"), ("image", "1"*64), ("shared_bytes", False)):
                with patch.dict(c, {key: v}), self.assertRaises(ValueError):
                    rs.review.resident_record(d, rule)
            for key, v in (("capacity", 6), ("launches", {}),
                           ("sources", {}), ("epochs", d["epochs"][::-1])):
                with patch.dict(d, {key: v}), self.assertRaises(ValueError):
                    rs.review.resident_record(d, rule)


def separation(folders, locks):
    """Keep per-shot receipts, rewrite the 0 KiB header as 14 KiB and replay."""
    docs, raw = [], []
    for folder, k in zip(folders, rs.screen.KIB, strict=True):
        d, _ = rs.dual(folder, locks)
        sp.need(d["mode"] == "host" and d["contract"] == rs.contract(k), "host order")
        docs.append(d)
        raw.append((folder/"receipts.bin").read_bytes())
    n = docs[0]["shots_saved"]
    sp.need(all(d["shots_saved"] == n for d in docs), "mismatched host lengths")
    step = sp.N*96+128
    for pos in range(0, n*104, step):
        # Each 16-shot group has three digests per shot and four batch digests.
        # The final two batch digests include the live contract.
        rows = [v[pos:pos+step] for v in raw]
        sp.need(len({v[:-64] for v in rows}) == 1, "different per-shot or reference data")
        sp.need(len({v[-64:] for v in rows}) == 3, "live roots must differ")
    # Substitute all epoch metadata, including the expected roots. Keep the
    # original host run and raw batch records intact. The outer digests match.
    d = deepcopy(docs[0])
    d.update(contract=docs[1]["contract"], epochs=docs[1]["epochs"])
    with TemporaryDirectory() as temp:
        root = Path(temp).resolve()
        sp.save(root/"run.json.gz", d)
        for key in ("times.json.gz", "receipts.bin"):
            (root/key).write_bytes((folders[0]/key).read_bytes())
        try:
            rs.review.review(root, locks)
        except ValueError as exc:
            sp.need("batch" in str(exc), "unexpected rejection path: "+str(exc))
        else:
            raise AssertionError("Python accepted swapped reservation")
        script = r"""const {inspect}=require('./stream_exact.cjs');
          try { inspect(process.argv[1],process.argv.slice(2)); }
          catch(e) { if(e.code==='ERR_ASSERTION' && /frame\(act/.test(e.message))process.exit(9);
                     throw e; }"""
        proc = subprocess.run(["node", "-e", script, str(root), *map(str, locks)], cwd=rs.BASE,
                              capture_output=True, timeout=240)
        sp.need(proc.returncode == 9, "Node did not reject at the live batch root")
    print(json.dumps(dict(host_shots=3*n, words=3*n*sp.WORDS, distinct_live_groups=3*n//sp.N,
                          swapped_0_to_14_rejected=2, device_pass=None)))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(add_help=False)
    cli.add_argument("--host", type=Path, nargs=3)
    cli.add_argument("--locks", type=Path, nargs=2)
    args, rest = cli.parse_known_args()
    if args.host or args.locks:
        sp.need(args.host and args.locks, "supply all three hosts and both manifests")
        separation([p.resolve() for p in args.host], [p.resolve() for p in args.locks])
    else:
        unittest.main(argv=sys.argv[:1]+rest)
