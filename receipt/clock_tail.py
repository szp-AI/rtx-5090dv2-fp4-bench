"""Reconcile two private local PRL projections. Never select or publish a window."""
from collections import Counter
from pathlib import Path
import argparse
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import receipt_tail as rt
from receipt_tail import need

NS, HZ, DAY = 10**9, 10**7, 86400
RATE, UNIT = 400 * 10**12, 2**53
NAMES = {"ok":"accepted", "stale":"stale", "invalid":"invalid", "closed":"ERROR", "error":"ERROR"}


def required(ns):
    need(type(ns) is int and ns > 0, "duration")
    return (ns * RATE + NS * UNIT - 1) // (NS * UNIT)


def margin_ns(count):
    need(type(count) is int and count >= 0, "receipt count")
    return count * UNIT * NS // RATE - DAY * NS


def clock_model(steps, origin, stop, left, right):
    # A conditional diagnostic. Do not change the UTC interval or certify clock accuracy.
    need(steps["ticks_per_second"] == HZ and
         steps["span_ticks"] == (stop-origin)*HZ, "clock source coverage")
    start, end = (left-origin)*HZ, (right-origin)*HZ
    need(0 <= start < end <= steps["span_ticks"], "clock interval")
    prior, change, cuts = None, 0, []
    for a,b in steps["steps"]:
        need(type(a) is type(b) is int and max(a,b)>0 and min(a,b)<=steps["span_ticks"]
             and (prior is None or a>=prior), "clock order")
        prior=b
        if a==b:
            continue
        cuts.append((min(a,b)-HZ, max(a,b)+HZ))
        if start<a<end:
            change+=b-a
    shifted=end+change
    if (shifted<=start or shifted+HZ>steps["span_ticks"] or
        any(lo<=start<=hi or (lo<=max(end,shifted) and hi>=min(end,shifted)) for lo,hi in cuts)):
        return None
    return change*100


def compare(doc, epoch, series, steps, left, length, review):
    need(type(epoch) is type(left) is type(length) is int and length in (43200,DAY), "scope")
    need(doc["unit"]==UNIT and type(doc["unit"]) is int, "unit")
    log=review.Log(doc)
    right=left+length
    origin=series[0]["reports"][0][0]
    stop=series[-1]["reports"][-1][0]
    need(epoch+log.left<=left and min(stop,epoch+log.right)>=right, "incomplete fixed interval")
    skew=clock_model(steps,origin,stop,left,right)
    # If timing sensitivity cannot be bounded, still retain the primary interval.
    hi=right
    if skew is not None:
        hi=max(right,(right*NS+skew+NS)//NS)
        if hi>min(stop,epoch+log.right):
            hi,skew=right,None
    lo=left-1
    p=[r for r in doc["parts"] if r["first"]+epoch<=hi and r["last"]+epoch>=lo]
    q=[r for r in series if r["a"]<=hi and r["z"]>=lo]
    need(len(p)==len(q)>0, "session pairing")
    all_hits, backed, stamps, report_count = [], [], Counter(), 0
    for i,(v,w) in enumerate(zip(p,q,strict=True)):
        need(v["first"]+epoch==w["a"] and (i==len(q)-1 or v["last"]+epoch==w["z"]),
             "session boundary")
        # Snapshots can close at different times. End at the last report both
        # contain, never at a report in the next process.
        need(bool(v["reports"])==bool(w["reports"]), "report presence")
        cutoff=min(v["reports"][-1][0]+epoch,w["reports"][-1][0]) if v["reports"] else hi
        def prefix(rows, offset):
            out=[]
            for r in rows:
                need(all(type(r[j]) is int and r[j]>=0 for j in (0,2,3)), "report fields")
                if r[0]+offset<=cutoff:
                    out.append((r[0]+offset,r[2],r[3]))
            return out
        reports=prefix(v["reports"],epoch)
        need(reports==prefix(w["reports"],0), "report disagreement")
        if i<len(q)-1:
            need(len(reports)==len(v["reports"])==len(w["reports"]), "truncated closed process")
        need(reports or not v["outcomes"], "reportless outcomes")
        if i==len(q)-1:
            need(reports and reports[-1][0]>=hi, "missing post-window report")
        through=max(hi,reports[-1][0]) if reports else hi
        x=[(t+epoch,NAMES[k]) for t,k,*_ in v["outcomes"] if t+epoch<=through]
        y=[(t,k) for t,k in w["events"] if t<=through]
        need(x==y and all(type(t) is int for t,k in y),"event disagreement")
        need(all(a[1]<=b[1] and a[2]<=b[2] for a,b in zip(reports,reports[1:])), "counter rollback")
        report_count+=len(reports)
        hits=[t for t,k in x if k=="accepted"]
        all_hits.extend(hits)
        backed.extend(hits[:reports[-1][1]] if reports else [])
        stamps.update(set(t for t in hits if lo<t<=hi))
    primary=log.interval(left-epoch,right-epoch)
    def count(seq,a,b):
        return sum(a<t*NS<=b for t in seq)
    raw=count(all_hits,left*NS,right*NS)
    backed_n=count(backed,left*NS,right*NS)
    need(raw==primary["accepted"] and 0<=backed_n<=raw, "fixed count")
    if length==DAY:
        full=rt.audit(doc,left-epoch,review)
        # Later reports might support additional same-second events.
        need(full["raw_receipts"]==raw and full["counter_supported"]>=backed_n, "tail replay")
    model=None
    if skew is not None:
        shifted=right*NS+skew
        low=count(backed,(left+1)*NS,shifted-NS)
        high=count(all_hits,(left-1)*NS,shifted+NS)
        need(0<=low<=high and length*NS-skew>0, "time bounds")
        model=dict(same_labels_minimum=required(length*NS-skew),
                   elapsed_receipt_range=[low,high],calibrated=False)
    return dict(seconds=length, scope="fixed_day" if length==DAY else "first_half_only",
        sessions=len(p), common_reports=report_count, accepted=raw, supported=backed_n,
        unresolved=raw-backed_n, shared_seconds=sum(n>1 for n in stamps.values()),
        stale=primary["stale"],invalid=primary["invalid"],errors=primary["errors"],
        gap_s=primary["session_gap_s"],unpaired_s=primary["unpaired_s"],
        local_th=review.rate(raw,length), supported_th=review.rate(backed_n,length),
        nominal_minimum=required(length*NS),clock_sensitivity=model,
        pool_verified=None,qualified=None)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("relative",type=Path)
    cli.add_argument("epoch",type=int)
    cli.add_argument("series",type=Path)
    cli.add_argument("clock_steps",type=Path)
    cli.add_argument("anchor",type=int)
    cli.add_argument("--first-half",action="store_true")
    cli.add_argument("--validation-dir",type=Path,default=rt.DEFAULT)
    a=cli.parse_args()
    r=rt.upstream(a.validation_dir)
    result=compare(r.read(a.relative),a.epoch,json.loads(a.series.read_bytes()),
                   json.loads(a.clock_steps.read_bytes()),a.anchor,43200 if a.first_half else DAY,r)
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
