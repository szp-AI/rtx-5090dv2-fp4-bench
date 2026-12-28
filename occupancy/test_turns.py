"""Offline paired-turn regression. Optional R61 sampler replay with ROOT."""
from collections import Counter
from itertools import product
from pathlib import Path
import json
import subprocess
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import history
import residency as t
from test_residency import rejects, replace_time, simulated_record, StandIn

METER = [dict(W=350, delta_mJ=i) for i in range(3)]


def dispatch(plan):
    driver = StandIn()
    assert t.query(driver)==[6,6,3]
    rows = []
    with patch.object(t,"clock",side_effect=[0,30_000_000]*len(plan)):
        for i,entry in enumerate(plan):
            driver.times = i*50_000_000
            rows.append(t.one(driver,entry))
    assert driver.launches==[r[-1]*1024 for r in plan]
    t.check_rows(rows,t.BALANCED)
    rejects(lambda: t.check_rows(rows,t.ORIGINAL))
    print("1286 mock launches agree with the requested reservations")


def run(rows):
    return t.assess(rows, METER, [0, 2], t.BALANCED)


def node(plan, ok):
    p = subprocess.run(["node", HERE/"turn_check.cjs"], input=json.dumps(plan).encode("ascii"),
                       capture_output=True, timeout=20)
    assert (p.returncode==0) is ok
    if ok:
        result = json.loads(p.stdout)
        assert result["scored"] == result["four_bit_cells"] == result["five_bit_cells"] == 1024
        assert [q["first_over_second"] for q in result["synthetic"]["pairs"]] == [1, 1]


def histories(plan):
    # Test every possible preceding physical word, including histories across
    # the two comparisons. Count effects from positions in the emitted list.
    counts = Counter()
    for i, (phase, index, side, pair, turn, pos, kib) in enumerate(plan):
        if phase != "score":
            continue
        for length in range(1, 5):
            prior = tuple(v[6] for v in plan[i-length:i])
            counts[index, side, pair, kib, prior] += 1
    total = 0
    for size in range(1, 5):
        for prior in product(t.KIB, repeat=size):
            for index, side, pair in product((3,4), range(2), range(2)):
                a,b = t.PAIRS[pair]
                x,y = (counts[index,side,pair,k,prior] for k in (a,b))
                assert x == y == (64//(2**size) if set(prior)<={a,b} else 0)
            total += 1
    assert total == 120
    for p in (*history.PATTERNS, (14,29,29,29)):
        legacy = history.replay(p)
        assert all(x["rate_first_over_second"] != 1 for x in legacy["groups"] if x["pair"]==0)
        rows = history.example(plan,p)
        combined = run(rows)
        assert combined["status"] == "SCREEN_ONLY" and not combined["qualification"]
        assert len(combined["timing"]) == 16
        for x in combined["timing"]:
            assert x["rate_first_over_second"] == 1 and x["launches_each"] == 64
            assert x["TOPS"] == [64*t.OPS/(n*1000) for n in x["ns"]]
        assert all(x["rate_first_over_second"] == 1 for x in history.summary(rows,p))
    print("120 physical histories, both carryover examples and a four-step example checked")


def long_lag(plan):
    rows = history.example(plan,(0,29))  # impossible within either pair
    assert all(r["wall_ns"]==30_000_000 for r in rows if r["phase"]=="score")
    last = None
    for lag in range(5,17):
        altered = []
        for i,r in enumerate(rows):
            delay = 8_000_000*int(i>=lag and plan[i-lag][-1]==29)
            ns = 30_000_000+delay
            r = dict(r, include_start=i*42_000_000, begin_ns=i*42_000_000+1,
                     checked_ns=(i+1)*42_000_000-1)
            altered.append(replace_time(r,ns,ns))
        report = run(altered)
        effects = {(v["index"],v["side"],v["pair"]) for v in report["issues"]
                   if v["reason"]=="lag_sensitive" for m in v["alerts"] if m["lag"]==lag
                   and m["adjusted_delta_ns"]==0 and m["common_weight"]>0}
        wanted = set()
        for item in report["timing"]:
            a,b = item["ns"]
            if 100*abs(b-a)>=min(a,b):
                wanted.add((item["index"],item["side"],item["pair"]))
        assert effects==wanted
        if lag==8:
            assert len(effects) == 8 and report["status"] == "INCONCLUSIVE"
            assert all("TOPS" not in it and "rate_first_over_second" not in it for it in report["timing"])
            last = altered
    # Positive control. Add time to the current arm only.
    genuine = []
    for r in last:
        ns = 34_000_000 if r["shared_bytes"]==29*1024 else 30_000_000
        genuine.append(replace_time(r,ns,ns))
    valid = run(genuine)
    assert not valid["issues"]
    assert all(x["rate_first_over_second"]==(34/30 if x["pair"]==0 else 1) for x in valid["timing"])
    print("Lags 5 to 16 checked. Lag 8 suppressed, current-only delay retained.")
    return genuine,last


def sampler(root, positive, negative):
    locked = t.checks(root)
    for rows, state in ((positive,"SCREEN_ONLY"),(negative,"INCONCLUSIVE")):
        d = simulated_record(locked,rows)
        d.update(t.header(locked,t.BALANCED))
        rejects(lambda: t.verify(locked,d), "simulation marker")
        d["assessment"] = t.verify(locked,d,simulation=True)
        replay = t.verify(locked,json.loads(json.dumps(d)),simulation=True)
        assert replay["status"]==state and replay["coverage"]["checkpoints"]==2587
        rejects(lambda: t.verify(locked,dict(d,profile=t.ORIGINAL),simulation=True))
        rejects(lambda: t.verify(locked,dict(d,code=t.PREVIOUS),simulation=True))
    slow = [replace_time(r,70_000_000,70_000_000) for r in positive]
    d = simulated_record(locked,slow)
    d.update(t.header(locked,t.BALANCED))
    assert d["end_ns"]<120_000_000_000 and d["rows"][-1]["include_start"]>=100_000_000_000
    rejects(lambda: t.verify(locked,d,simulation=True), "trial ceiling")
    print("R61 simulated 2587 checkpoints, profile isolation and unchanged deadline checked")


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("tests need assertions")
    plan,n = t.trial_plan(t.BALANCED)
    assert n==1024 and len(plan)==1286
    dispatch(plan)
    node(plan,True)
    for i in (0, 6, 10, 18, len(plan)-1):
        altered = plan.copy()
        altered[i] = (*altered[i][:-1], (altered[i][-1]+1)%30)
        rejects(lambda: t.balanced_audit(altered))
        node(altered,False)
    rejects(lambda: t.balanced_audit(plan[:-1]))
    histories(plan)
    passed,bad = long_lag(plan)
    if len(sys.argv)==2:
        sampler(Path(sys.argv[1]).resolve(),passed,bad)
