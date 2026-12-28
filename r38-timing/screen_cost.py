"""Offline review of c8x64 measurement scope. Print only local aggregates."""
import argparse
from collections import defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import sys

OCC = Path(__file__).resolve().parent.parent/"occupancy"
if hashlib.sha256((OCC/"residency.py").read_bytes()).hexdigest() != (
        "90739eff8ec55fe8bb2ee8350700e745a078eba8333d8f0bc7b6d099f930639c"):
    raise ValueError("expected reviewed residency source")
sys.path.insert(0,str(OCC))
import residency as trial

FIELDS = ("count", "entry_ns", "body_ns", "exit_ns", "checked_ns",
          "interslot_ns", "samples", "meter_ns", "retries")


def direction(x):
    return (x>0)-(x<0)


def analyze(root, doc, *, simulation=False):
    # No diagnostic output until the original schedule, work, checks and
    # sensor positions pass. Synthetic unit tests call this with an explicit flag.
    verified = trial.verify(trial.checks(root), doc, simulation=simulation)
    samples = doc["samples"]
    rows = doc["rows"]
    checkpoints = doc["checkpoints"]
    measures = defaultdict(lambda: dict.fromkeys(FIELDS, 0))
    previous = rows[0]["include_start"]
    for i,r in enumerate(rows):
        a,b,c,d = (r[k] for k in ("include_start","begin_ns","end_ns","checked_ns"))
        key = (r["phase"],r["index"],r["side"],r["pair"],r["shared_bytes"]//1024)
        item = measures[key]
        item["count"] += 1
        item["interslot_ns"] += a-previous
        item["entry_ns"] += b-a
        item["body_ns"] += c-b
        item["exit_ns"] += d-c
        item["checked_ns"] += d-a
        previous = d
        for j,(left,right) in enumerate(((a,b),(c,d))):
            stamp,q = checkpoints[13+2*i+j]
            if q == -1:
                continue
            sample = samples[q]
            trial.require(left <= stamp == sample["start_ns"] <= sample["sample_ns"] <= right,
                          "meter outside its assigned interval")
            item["samples"] += 1
            item["meter_ns"] += sample["sample_ns"]-stamp
            item["retries"] += int(sample["retry_bad"]>0)
    all_rows = {k:sum(v[k] for v in measures.values()) for k in FIELDS}
    span = rows[-1]["checked_ns"]-rows[0]["include_start"]
    trial.require(all_rows["checked_ns"]+all_rows["interslot_ns"]==span, "span identity")
    trial.require(all_rows["samples"]==len(samples)-15,"excluded idle and edge samples")
    for row in measures.values():
        trial.require(row["entry_ns"]+row["body_ns"]+row["exit_ns"] == row["checked_ns"]
                      and row["meter_ns"]<=row["entry_ns"]+row["exit_ns"], "time partition")

    groups = []
    for entry in verified["timing"]:
        if entry["timer"]!="wall_ns":
            continue
        key = ("score",entry["index"],entry["side"],entry["pair"])
        x,y = (measures[(*key,kib)] for kib in entry["KiB"])
        trial.require(x["count"]==y["count"]==entry["launches_each"]
                      and [x["body_ns"],y["body_ns"]]==entry["ns"], "official comparison")
        # An extra diagnostic only. Never deduct monitoring from a score.
        body = direction(y["body_ns"]-x["body_ns"])
        checked = direction(y["checked_ns"]-x["checked_ns"])
        groups.append(dict(input_index=key[1],side=key[2],pair=key[3],kib=entry["KiB"],
                           sums=[x,y], ordering_changed=body!=checked))
    trial.require(len(groups)==8,"missing comparison")
    return dict(scope="short-screen timing only", status=verified["status"],
                qualification=False, simulation=simulation, all_rows=all_rows,
                span_ns=span, groups=groups)


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root",type=Path)
    cli.add_argument("receipt",type=Path)
    args = cli.parse_args()
    payload = json.loads(gzip.decompress(args.receipt.read_bytes()))
    print(json.dumps(analyze(args.root.resolve(),payload),indent=2,allow_nan=False))
