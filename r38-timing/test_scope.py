"""CPU regression: exhaustive intervals, retry attribution and mock R61 screens."""
import argparse
from fractions import Fraction
import itertools
from pathlib import Path
import random
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import timing as t
import screen_cost as cost
import cadence
import test_residency as fixture
import history

R38 = HERE.parent/"r38"
ROOT = None


class Scopes(unittest.TestCase):
    def test_search(self):
        rng = random.Random(61)
        for n in (1,2,5,8,17,43):
            for durations in [[3]*n, list(range(1,n+1)), list(range(n,0,-1)),
                              *[[rng.randint(1,13) for _ in range(n)] for _ in range(10)]]:
                edges = [0,*itertools.accumulate(durations)]
                for minimum in {0, 1, edges[-1]//2, edges[-1]}:
                    rate, length = max((Fraction(j-i,edges[j]-edges[i]), i-j)
                        for i in range(n) for j in range(i+1,n+1)
                        if edges[j]-edges[i]>=minimum)
                    p = t.fastest(edges[1:],minimum)
                    self.assertEqual((Fraction(p["n"],p["ns"]),-p["n"]),(rate,length))
        for edges, minimum in (([],0),([4,4],0),([2],3),([1],-1)):
            self.assertRaises(ValueError,t.fastest,edges,minimum)

    def test_retry(self):
        doc = t.unpack(R38/t.F/"holdout01.json.gz")
        wait,gap = t.locate_retry(doc)
        self.assertGreater(gap,wait)
        i = doc["rechecks"][0]["sample"]
        doc["samples"][i][1]["clock"] += 1
        self.assertRaises(ValueError,t.locate_retry,doc)
        doc["samples"][i][1]["clock"] -= 1
        doc["rechecks"][0]["wait_ns"] = gap+1
        self.assertRaises(ValueError,t.locate_retry,doc)

    def test_invalid_event(self):
        doc = t.unpack(R38/t.F/"holdout01.json.gz")
        w = doc["rows"][0]["timed"]
        r = w["batches"][1]
        r[2] = r[1]-r[0]+1
        self.assertRaises(ValueError,t.timing,w)

    def test_cadence(self):
        # Independent absolute deadlines on the two selected phase cells.
        for name, slots, each in cadence.plans(cost.OCC):
            for a in (43_000_000,109_000_000):
                now, due = 0, 205_000_000-a
                hits = [0]*19
                for arm in slots:
                    for work in (30_000_000,3_000_000):
                        if now>=due:
                            due=now+205_000_000
                            now+=7_500_000
                            hits[arm]+=1
                        now+=work
                self.assertEqual(hits,cadence.trace(slots,30_000_000,3_000_000,a)[0])
                if each==64:
                    self.assertEqual(hits[6:8],[17,5] if a==43_000_000 else [3,18])

    def test_post_guard_boundaries(self):
        if ROOT is None:
            self.skipTest("pass --release for checkpoint replay")
        trial=cost.trial
        plan=trial.checks(ROOT)
        for profile in (trial.ORIGINAL,trial.BALANCED):
            steps,n=trial.trial_plan(profile)
            mock=history.example(steps,(0,29))
            # Move the first sample to a pre-guard. Further samples still
            # occur on post-guards at the original scored rate.
            mock[:6]=[dict(fixture.replace_time(r,31_250_000,31_250_000),inner_ns=31_200_000)
                      for r in mock[:6]]
            d=fixture.simulated_record(plan,mock)
            d.update(trial.header(plan,profile))
            d["assessment"]=trial.verify(plan,d,simulation=True)
            # A legitimate legacy receipt still replays. Reuse its saved
            # assessment when checking impossible validation spans.
            d["code"]=trial.PRE_GUARD
            self.assertEqual(trial.verify(plan,d,simulation=True),d["assessment"])
            endings={}
            removed=0
            for j,r in enumerate(d["rows"]):
                for off,key in enumerate(("begin_ns","checked_ns")):
                    at,k=d["checkpoints"][13+2*j+off]
                    stop=d["samples"][k]["sample_ns"] if k>=0 else at
                    endings.setdefault((key,k>=0),(j,stop))
                    if off and r["phase"]=="score" and r["shared_bytes"]==14*1024:
                        removed+=r[key]-stop
            self.assertEqual(removed,n//2*3_000_000)
            self.assertEqual(len(endings),4)
            for (key,sampled),(j,stop) in endings.items():
                saved=d["rows"][j]
                if key=="checked_ns":
                    d["rows"][j]=dict(saved,checked_ns=stop)
                else:
                    d["rows"][j]=dict(saved,begin_ns=stop,wall_ns=saved["end_ns"]-stop)
                with self.subTest(profile=profile,key=key,sampled=sampled):
                    self.assertRaisesRegex(ValueError,"no time after guard",cost.analyze,ROOT,d,simulation=True)
                d["rows"][j]=saved
            damaged=0
            for j,r in enumerate(d["rows"]):
                if r["phase"]=="score" and r["shared_bytes"]==14*1024:
                    at,k=d["checkpoints"][14+2*j]
                    r["checked_ns"]=d["samples"][k]["sample_ns"] if k>=0 else at
                    damaged+=1
            self.assertEqual(damaged,n//2)
            self.assertRaisesRegex(ValueError,"no time after guard",trial.verify,plan,d,simulation=True)

    def test_full_envelope(self):
        if ROOT is None:
            self.skipTest("pass --release for the pinned R61 simulation")
        trial = cost.trial
        plan = trial.checks(ROOT)
        for profile in (trial.ORIGINAL,trial.BALANCED):
            steps, n = trial.trial_plan(profile)
            rows = history.example(steps,(0,29))
            doc = fixture.simulated_record(plan,rows)
            doc.update(trial.header(plan,profile))
            self.assertRaises(ValueError,cost.analyze,ROOT,doc)
            result = cost.analyze(ROOT,doc,simulation=True)
            self.assertFalse(result["qualification"])
            self.assertEqual(result["status"],"SCREEN_ONLY")
            self.assertEqual(result["all_rows"]["count"],len(rows))
            self.assertEqual(sum(v["count"] for g in result["groups"] for v in g["sums"]),n)
            self.assertTrue(any(g["ordering_changed"] for g in result["groups"]))
            # Independently total all measured intervals directly from samples.
            total = sum(x["sample_ns"]-x["start_ns"] for x in doc["samples"][13:-2])
            self.assertEqual(result["all_rows"]["meter_ns"],total)
            doc["rows"][100]["begin_ns"] += 1
            self.assertRaises(ValueError,cost.analyze,ROOT,doc,simulation=True)


if __name__=="__main__":
    cli=argparse.ArgumentParser(add_help=False)
    cli.add_argument("--r38",type=Path,default=R38)
    cli.add_argument("--release",type=Path)
    opts,rest=cli.parse_known_args()
    R38=opts.r38.resolve()
    ROOT=opts.release.resolve() if opts.release else None
    unittest.main(argv=sys.argv[:1]+rest)
