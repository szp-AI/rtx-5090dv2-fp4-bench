"""Only synthetic records and clocks. Never invokes a device or compiler."""
import argparse
import copy
import json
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
        for direction in (1, -1):
            d, p = simulate(gain=direction * 1_000_000)
            z = t.audit(d, p)
            self.assertFalse(z["clock_review"]["withheld"])
            for timer in z["comparisons"]["clocks"].values():
                self.assertGreater(direction * timer["percent"], .98)
                self.assertEqual(set(timer["tmac_s"]), {"A", "D"})
            self.assertIsNone(z["qualified"])

    def assert_withheld(self, z):
        self.assertTrue(z["clock_review"]["withheld"])
        self.assertIsNone(z["qualified"])
        self.assertFalse(z["comparisons"]["qualification"])
        for key in ("percent", "tmac_s", "passes", "positive_rotations"):
            self.assertNotIn(key, json.dumps(z))

    def test_event_outside_wall(self):
        for bit in (0, 1):
            d, p = simulate()
            i, r = next((i, r) for i, r in enumerate(d["runs"][0])
                        if r["wall_ns"] == 100_000_000 and r["bit"] == bit and r["position"] >= 0)
            r["event_ns"] = 700_000_000
            z = t.audit(d, p)
            self.assert_withheld(z)
            self.assertEqual(z["clock_review"]["event_outside_wall_batches"], [i])

    def test_guard_band_includes_unscored_batches(self):
        d, p = simulate()
        row = d["runs"][1][0]
        self.assertLess(row["position"], 0)
        row["event_ns"] = row["wall_ns"] + max(1_000_000, (row["wall_ns"]+99)//100)
        self.assertFalse(t.audit(d, p)["clock_review"]["withheld"])
        row["event_ns"] += 1
        z = t.audit(d, p)
        self.assert_withheld(z)
        self.assertEqual(z["clock_review"]["event_outside_wall_batches"], [160])

    def test_reversed_clocks(self):
        for direction in (1, -1):
            d, p = simulate(gain=direction * 1_000_000)
            for run in d["runs"]:
                for row in run:
                    if row["bit"] == (0 if direction == 1 else 1):
                        row["event_ns"] -= 2_000_000
            z = t.audit(d, p)
            self.assert_withheld(z)
            self.assertIn("pooled", z["clock_review"]["opposing_directions"])
            self.assertEqual(z["clock_review"]["event_outside_wall_batches"], [])

    def test_subgroup_conflict(self):
        d, p = simulate(gain=1_000_000)
        for run in d["runs"]:
            for row in run:
                if row["bit"] == 0 and row["side"] == 1:
                    row["event_ns"] -= 1_200_000
        z = t.audit(d, p)
        self.assert_withheld(z)
        self.assertIn("side_1", z["clock_review"]["opposing_directions"])
        self.assertNotIn("pooled", z["clock_review"]["opposing_directions"])

    def test_reject(self):
        src, p = simulate()
        for path, value in [
            (("plan",), "bad"), (("complete",), False), (("capacity", "D"), 2),
            (("capacity", "old"), True), (("capacity", "D_check"), 1.0),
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
