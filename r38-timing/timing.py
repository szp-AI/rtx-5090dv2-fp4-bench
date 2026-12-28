"""Reconcile archived R38 trial clocks. No selection or production evidence."""
import argparse
from bisect import bisect_right
from collections import defaultdict
from fractions import Fraction
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import statistics as stats
import subprocess

HERE = Path(__file__).resolve().parent
PIN = "a99f7cf57cf4ba1693507e53193fd23e020ad4f7db57d8fd34ad814fecc18180"
NS = 10**9
P, F = "DV2-P0", "DV2-Frontier"
DURATIONS = (0, NS, 10*NS)
BYTES = ("W", "clock", "C", "util", "flags", "limit")


def need(ok, message):
    if not ok:
        raise ValueError(message)


def unpack(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def upstream(root):
    listing = (root/"SHA256SUMS").read_bytes()
    need(hashlib.sha256(listing).hexdigest() == PIN, "expected original R38 listing, LF")
    verified = {}
    for line in listing.decode("utf8").splitlines():
        digest, name = line.split("  ", 1)
        if not name.startswith((F+"/", P+"/")):
            continue
        path = (root/name).resolve(strict=True)
        need(root in path.parents and name not in verified, "source path")
        raw = path.read_bytes()
        need(hashlib.sha256(raw).hexdigest() == digest, "changed public source")
        verified[name] = raw

    def module(folder, name):
        key = folder+"/"+name+".py"
        path = root/key
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        exec(compile(verified[key], str(path), "exec"), mod.__dict__)
        return mod

    front = module(F, "partition_audit").audit()
    pairs = module(P, "replay_pair").replay(root/P/"batch01", root/P/"batch03")
    need(pairs["complete"] and front["heldout"]["timed_launches"] == 31360, "archive replay")
    return front["heldout"]["windows"], pairs


def fastest(ends, minimum):
    """Maximum count/time over complete batches via lower hull of eligible starts."""
    edge = [0, *ends]
    need(type(minimum) is int and minimum >= 0 and
         all(type(y) is int and x < y for x,y in zip(edge, ends)), "completion times")
    hull = []
    start, count, duration = 0, 0, 1

    def nondecreasing(i,j,k):
        return (j-i)*(edge[k]-edge[j]) <= (k-j)*(edge[j]-edge[i])

    for stop in range(1,len(edge)):
        while start < stop and edge[stop]-edge[start] >= minimum:
            while len(hull)>1 and not nondecreasing(hull[-2],hull[-1],start):
                hull.pop()
            hull.append(start)
            start += 1
        if not hull:
            continue
        lo, hi = 0, len(hull)-1
        while lo < hi:
            mid = (lo+hi)//2
            if nondecreasing(hull[mid], hull[mid+1], stop):
                lo = mid+1
            else:
                hi = mid
        begin = hull[lo]
        n, ns = stop-begin, edge[stop]-edge[begin]
        diff = n*duration-count*ns
        if diff > 0 or (diff == 0 and n < count):
            count, duration = n, ns
    need(count > 0, "insufficient complete batches")
    return dict(n=count, ns=duration)


def pair_window(r):
    ends = r["batch_end_ns"]
    need(ends[-1] <= r["wall_ns"] and ends[-2] < 60*NS <= ends[-1], "window")
    stamps = [t for t,_ in r["telemetry"]]
    at = {bisect_right(ends, t): t for t in stamps}
    need(len(at) == len(stamps) and max(at)<len(ends), "sample not in a unique batch")
    observed = excluded = 0
    for i,t in at.items():
        prev = ends[i-1] if i else 0
        need(prev <= t < ends[i], "sample scope")
        observed += t-prev
        excluded += ends[i]-prev
    return dict(name=r["name"], wall_ns=r["wall_ns"], work=str(r["operations"]),
                n=len(ends), observed_ns=observed, no_sample_ns=ends[-1]-excluded,
                no_sample_batches=len(ends)-len(at),
                best=[fastest(ends,d) for d in DURATIONS])


def pair_audit(root, archived):
    rows = []
    for kind, stage, folder in (("sparse","steady","batch01"), ("sparse","confirm","batch03"),
                                ("integer","steady","batch01"), ("integer","confirm","batch01")):
        doc = unpack(root/P/folder/(kind+"-"+stage+".json.gz"))
        for r in doc["rows"]:
            out = pair_window(r)
            need(out["wall_ns"] == archived[kind][stage]["wall_ns"][r["name"]] and
                 r["operations"] == archived[kind][stage]["operations"][r["name"]], "P0 replay")
            rows.append(out)
    need(len(rows)==8, "P0 scope")
    return rows


def paired_summary(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[r["name"]].append(r)
    report = {}
    for name, members in groups.items():
        work = sum(int(r["work"]) for r in members)
        ns = sum(r["wall_ns"] for r in members)
        op, = {int(r["work"])//r["n"] for r in members}
        peaks = [max(Fraction(v["n"]*op, 1000*v["ns"]) for v in col)
                 for col in zip(*(r["best"] for r in members), strict=True)]
        report[name] = dict(full_tops=work/(1000*ns), best_complete_batch_tops=list(map(float,peaks)),
                            observed_prefix_pct=100*sum(r["observed_ns"] for r in members)/ns,
                            no_sample_tops=op*sum(r["no_sample_batches"] for r in members)/
                                          (1000*sum(r["no_sample_ns"] for r in members)))
    return report


def timing(w):
    rows = w["batches"]
    event = [r[2] for r in rows]
    body = [r[1]-r[0] for r in rows]
    done = [r[1] for r in rows]
    need(all(0<e<=b for e,b in zip(event,body)) and
         all(r[4] == [16,0,0,0,0] for r in rows), "event or placement")
    complete = [t-a for t,a in zip(done,[0]+done)]
    gaps = [t-b for t,b in zip(complete,body)]
    need(min(gaps)>=0 and w["wall_ns"]>=done[-1], "batch overlap")
    return event, complete, gaps


def joint(windows, cutoff=1_600_000):
    series = [timing(r["timed"]) for r in windows]
    def corr(k):
        x,y = [],[]
        for seq in series:
            data = seq[k]
            avg = stats.mean(data)
            v = [z-avg for z in data]
            x.extend(v[:-1])
            y.extend(v[1:])
        return stats.correlation(x,y)
    large = [[j for j,t in enumerate(gaps) if j and t>cutoff] for _,_,gaps in series]
    diff = [b-a for v in large for a,b in zip(v,v[1:])]
    return dict(event_r=corr(0),complete_r=corr(1),gap_count=sum(map(len,large)),
                gap3=diff.count(3),gap_pairs=len(diff))


def front_audit(doc, archived):
    windows = []
    groups = defaultdict(list)
    for r,old in zip(doc["rows"],archived,strict=True):
        w = r["timed"]
        event, complete, gaps = timing(w)
        n = len(event)
        item = dict(n=n, wall_ns=w["wall_ns"], event_ns=sum(event),
                    batch_ns=sum(complete)-sum(gaps),work=str(16*n*r["ops"]))
        need((int(item["work"]),item["event_ns"],item["wall_ns"]) ==
             tuple(old[k] for k in ("work","event_ns","wall_ns")), "original audit")
        windows.append(item)
        groups[r["kind"]+"/"+str(r["requested"])].append(item)
    def combine(v):
        need(len(v)==2,"ABBA pair")
        out = {k:sum(int(x[k]) for x in v) for k in v[0]}
        out["work"] = str(out["work"])
        return out
    combined = {k:combine(v) for k,v in groups.items()}
    joint_stats = [joint(doc["rows"][j:j+4]) for j in (0,4)]
    return dict(windows=windows,groups=combined,joint=joint_stats)


def decomposition(groups):
    out = {}
    for key,r in groups.items():
        n = r["n"]*16
        e,b,w = (r[k] for k in ("event_ns","batch_ns","wall_ns"))
        out[key] = dict(launches=n,us_per_launch=[x/(1000*n) for x in (e,b-e,w-b)],
                        tops=[int(r["work"])/(1000*t) for t in (e,b,w)])
    return out


def locate_retry(doc):
    # No alignment of observer and entry clock origins. The recorded wait has
    # to fit wholly within an untimed part of the entry or a meter interval.
    retry, = doc["rechecks"]
    wait = retry["wait_ns"]
    idx = retry["sample"]
    need(12 <= idx < len(doc["samples"])-1, "idle or closing check")
    match = [doc["samples"][idx][1][k] for k in BYTES]
    options = []
    for i,r in enumerate(doc["rows"]):
        need(r["end_ns"]-r["start_ns"]-r["warm"]["wall_ns"]-r["timed"]["wall_ns"] < wait,
             "possible retry outside a window")
        for label in ("warm","timed"):
            w = r[label]
            prev = 0
            for a,b,_,sample,_ in w["batches"]:
                if a-prev>=wait and sample==match:
                    options.append((i,label,a-prev))
                prev=b
            if w["wall_ns"]-prev>=wait and w["after"]==match:
                options.append((i,label,w["wall_ns"]-prev))
    need(len(options)==1 and options[0][:2]==(3,"timed"),"retry placement")
    return wait,options[0][2]


def sensitivity(doc,groups):
    wait,gap = locate_retry(doc)
    base = groups["fp4/1"]
    alt = groups["fp4/8"]
    a,b = base["wall_ns"],alt["wall_ns"]
    n,m = base["n"],alt["n"]
    need(n+1==m,"batch difference")
    boundary = Fraction(a)-Fraction(n*b,m)
    w = doc["rows"][3]["timed"]
    finish = w["batches"][-1][1]
    tail = w["wall_ns"]-finish
    short = 21*NS-(finish-wait)
    need(short>tail>=0 and 0<boundary<wait<=gap,"sensitivity scope")
    return dict(wait_ns=wait,gap_ns=gap,strict_ns=int(boundary)+1,
                actual_pct=100*(m*a/(n*b)-1),fixed_count_pct=100*(m*(a-wait)/(n*b)-1),
                minimum_extra_ns=short,tie_with_tail_ns=b-a+wait+tail,
                tie_same_tail_ns=b-a+wait,still_21s=False)

def independent(name, root):
    return json.loads(subprocess.check_output(
        ["node", HERE/(name+".cjs"), root], timeout=60))


def check(analysis, p0, retry, root):
    js = independent("envelope", root)
    need(js["windows"] == analysis["windows"] and js["groups"] == analysis["groups"],
         "independent window or arm mismatch")
    for row, other in zip(analysis["joint"],js["joint"],strict=True):
        need(all(abs(y-other[k])<1e-12 for k,y in row.items()), "cadence disagreement")
    verify = independent("recheck", root)
    interval = verify["attribution"]
    short, extra = verify["fixed_batches"], verify["one_more_batch"]
    need(verify["qualification"] is None and verify["sensitivity_only"] is True and
         (interval["kind"], interval["blocks_per_sm"], interval["phase"], interval["site"])
         == ("fp4", 1, "timed", "pre_batch"), "retry attribution")
    need((retry["wait_ns"], retry["gap_ns"], retry["strict_ns"], retry["still_21s"],
          retry["minimum_extra_ns"], retry["tie_with_tail_ns"], retry["tie_same_tail_ns"]) ==
         (interval["wait_ns"], interval["containing_gap_ns"], short["first_strict_win_cut_ns"],
          short["meets_21s_stop"], extra["min_precheck_plus_batch_ns"],
          extra["gross_including_new_closing_tie_ns"],
          1+extra["same_closing_precheck_plus_batch_max_win_ns"]), "retry thresholds")
    need(short["one_faster_without_wait"] is (retry["fixed_count_pct"]<0), "retry sign")
    need(independent("pair",root)["windows"] == p0, "independent peak search")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path, nargs="?", default=HERE.parent/"r38")
    root = cli.parse_args().root.resolve(strict=True)
    old, pairs = upstream(root)
    doc = unpack(root/F/"holdout01.json.gz")
    result = front_audit(doc,old)
    sensitivity_only = sensitivity(doc,result["groups"])
    p0 = pair_audit(root,pairs)
    check(result,p0,sensitivity_only,root)
    # Report elapsed-time aggregates only. Keep all wall observations intact.
    out = dict(scope="archived R38 only", qualified=None, independent_replay=True,
               front=decomposition(result["groups"]), sensitivity_only=sensitivity_only,
               correlation=dict(zip(("fp4","int8"),result["joint"],strict=True)),
               pair=paired_summary(p0))
    print(json.dumps(out, indent=2, allow_nan=False))


if __name__=="__main__":
    main()
