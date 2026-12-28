"""Only synthetic records and clocks. Never invokes a device or compiler."""
import argparse
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import trial as t


def simulate(other="D", gain=0):
    from test_trials import Simulation
    sim = Simulation()
    p = t.plan(other)
    offset = sim.t
    d = dict(plan=t.proto.sha(t.proto.encode(p)), bench_start_ns=offset,
             capacity={tag: 1 for tag in p["code"]}, checks=[], runs=[[], []])

    def bind(idx):
        meta = p["records"][idx]
        sim.cp()
        for tag in ("old", other):
            for dt in (30, 1, 30):
                sim.cp()
                sim.t += dt * 1_000_000
            d["checks"].append(dict(tag=tag, seed=meta["seed"], digest=meta["digests"],
                physical=meta["digests"], selected=meta["selected"], count=meta["selections"],
                guards=True, stopped=True, lanes=696320))
    for shift, rows in enumerate(d["runs"]):
        for i, row in enumerate(t.crossed.synthetic("k780", shift, gain=gain)):
            idx = row["index"]
            if i % 10 == 0:
                bind(idx)
            sim.cp()
            sim.t += 10000
            start = sim.t - offset
            sim.t += row["wall_ns"]
            rows.append(dict(row, arm=other if row["bit"] else "old", begin=start,
                end=sim.t-offset, pre=[399., 52, 2800, 97, 4, 400.],
                selected=4*p["records"][idx]["selections"]))
    bind(3)
    sim.finish(d)
    return d, p


class Tests(unittest.TestCase):
    def test_crossover(self):
        for other in "DBC":
            d, p = simulate(other)
            z = t.audit(d, p)["comparisons"]
            self.assertEqual(z["arms"], ["A", other])
            self.assertEqual(z["scored_launches"], 1024)
            self.assertEqual(z["matched_cells"], 128)
            self.assertGreater(z["passes"][0]["wall_percent"], 0.49)
            self.assertLess(z["passes"][1]["wall_percent"], -0.49)
            for timer in z["clocks"].values():
                self.assertEqual(timer["percent"], 0)
                self.assertEqual(timer["tmac_s"]["A"], timer["tmac_s"][other])
            self.assertIsNone(z["mining_rate"])

    def test_positive_control(self):
        d, p = simulate(gain=1_000_000)
        z = t.audit(d, p)
        self.assertGreater(z["comparisons"]["clocks"]["wall_ns"]["percent"], 1)
        self.assertIsNone(z["qualified"])

    def test_reject(self):
        src, p = simulate()
        for path, value in [
            (("plan",), "bad"), (("complete",), False), (("capacity", "D"), 2),
            (("checks", -1, "guards"), False), (("checks", -2, "physical"), "bad"),
            (("checks", 0, "stopped"), False), (("samples", -1, "enforced"), 350),
            (("runs", 1, 0, "index"), 2), (("runs", 0, 2, "event_ns"), 0),
            (("runs", 1, -1, "selected"), 0), (("bench_start_ns",), 0),
            (("after_release",), False), (("runs",), src["runs"][:1])]:
            d = copy.deepcopy(src)
            obj = d
            for k in path[:-1]:
                obj = obj[k]
            obj[path[-1]] = value
            with self.subTest(path=path):
                self.assertRaises(ValueError, t.audit, d, p)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(add_help=False)
    cli.add_argument("--validation-dir", type=Path, default=t.build.REFERENCE)
    a, rest = cli.parse_known_args()
    t.setup(a.validation_dir.resolve())
    unittest.main(argv=sys.argv[:1] + rest)
