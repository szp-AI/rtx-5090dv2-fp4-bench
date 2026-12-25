"""Read-only CPU analysis. No CUDA imports, subprocess, network or file writes."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from statistics import mean, median
import gzip
import json

PINS = {
    "factor25": "bd952e694f982c3f648cf08c6d8725d500ca53fb2f7ce6a55b83e03b919892e4",
    "fold25": "16e1d57846fc4f4810be586e733bf863961d48fe501da31aec229b0c8ff99086",
    "hold25": "6639f53bb584c7319894a8eb55e05b17ee36be9750fb1653d3321740b7c97602",
    "issue": "be1d447a89b2ef4091a2f730f23b8fa023581492183b13ca8a0e2cd29b5f1b35",
    "reg25": "8eb01c19af8933f3df4b8e12d4225bf6d3b99c65d44b8326b7985ebd4a61b09c",
    "space25": "f3a1d1374d3142b3f86dc52cdf0e26a380c65799b272e25bf1451799550cc872",
    "tile25": "0f3aeeead90824d72e76ef0f488acf0ec2b4c2b7b79930dbe383f05141b3ef39"
}
LOCAL = {
    "barrier": "694da0b4641e77c5007c5ee74d01a7739f2e93ca3add1ae1b2f0ae7592b3e021",
    "screen": "8eb3a6ce974680f3c2172a31e28f774291ab67f94470ffefc5026830f7c41bce",
}
N, STEP, DEPTH = 170, 2621440, 3072
OPS = STEP * N * DEPTH


def verify(ok, name):
    if not ok:
        raise ValueError(name)


def read(path, pin):
    b = path.read_bytes()
    verify(sha256(b).hexdigest() == pin, path.name)
    return json.loads(gzip.decompress(b))


def check_image(im):
    v = im["compile_audit"]
    verify(len(v["ptx_sha256"]) == 64 and v["cubin_sha256"] == im["module_input_sha256"], "image")
    return v["cubin_sha256"]


def keyed(rows, fields):
    a = {tuple(r[j] for j in fields): r for r in rows}
    verify(len(a) == len(rows), "duplicate pair key")
    return a


def paired(a, b):
    verify(a.keys() == b.keys() and len(a), "unpaired observations")
    return [b[j] - a[j] for j in sorted(a)]


def summary(label, v):
    print(f"{label}: mean {mean(v):+.4f}, median {median(v):+.4f}, "
          f"range [{min(v):+.4f},{max(v):+.4f}], positive {sum(x>0 for x in v)}/{len(v)}")


def local(root):
    for name, pin in LOCAL.items():
        d = read(root / (name+".json.gz"), pin)
        print(name, "paired CUDA event ns per grid K32")
        for k, v in d["images"].items():
            verify(v["driver_input_sha256"] == v["cubin_sha256"] and len(v["ptx_sha256"]) == 64, k)
            if name == "barrier":
                verify(v["spill_bytes"] == [0, 0] and v["max_active_ctas"] == 1, k)
                print(k, v["ptx_sha256"][:12], v["cubin_sha256"][:12], v["device_regs"])
        for run in d["runs"]:
            if not run.get("rows"):
                continue
            verify(run["postcheck"] and run["ops_per_launch"] == STEP*N*run["steps"], "validation")
            arms = {}
            for arm in run["validated"]:
                x = [row for row in run["rows"] if row["arm"] == arm]
                by = keyed(x, ["round"])
                arms[arm] = {i: r["event_ns"]/(run["reps"]*run["steps"]) for i, r in by.items()}
                if name == "barrier" and arm.endswith(":free"):
                    posts = [r["post"] for r in x]
                    verify(all(p["cap_mW"] == 400000 for p in posts), "power setting")
                    print(run["steps"], arm, round(mean(arms[arm].values()), 4), "post MHz",
                          median(p["MHz"] for p in posts), "post flag4", sum(bool(p["throttle"] & 4) for p in posts))
            if name == "barrier":
                verify(all(r[j]["cap_mW"]==400000 and r[j]["new_compute"]==0
                           for r in run["rows"] for j in ["pre","post"]), "guard")
                aa,bb=({r["round"]:r for r in run["rows"] if r["arm"]=="sync_"+q+":free"}
                       for q in ["mma","d96"])
                same=[(bb[j]["event_ns"]-x["event_ns"])/(run["steps"]*run["reps"])
                      for j,x in aa.items() if all(x["post"][k]==bb[j]["post"][k]
                                                  for k in ["MHz","throttle","power_mW"])]
                summary("d96 - mma same post snapshots (descriptive only)",same)
                for left, right in [("mma","d96"),("d96","r96"),("d96","d80")]:
                    a, b = (arms["sync_"+q+":free"] for q in (left, right))
                    summary(right+" - "+left, paired(a, b))
                a, b = (arms["sync_"+q+":free"] for q in ("mma","d96"))
                g = paired(a,b)
                print("slower after round 0", sum(x>0 for x in g[1:]), "of", len(g)-1)
                for q in ["mma", "d96"]:
                    summary(q+" barrier cost", paired(arms["sync_"+q+":free"],arms["sync_"+q+":bar"]))
                for first in [True, False]:
                    ix = {r["round"]: r["position"] for r in run["rows"] if r["arm"]=="sync_mma:free"}
                    ids = [r["round"] for r in run["rows"] if r["arm"]=="sync_d96:free"
                           and (r["position"] > ix[r["round"]]) == first]
                    summary("mma first "+str(first),[b[(i,)]-a[(i,)] for i in ids])
            else:
                for prefix,suffix in [("original","original"),("mask","distinct"),("mask","reuse4")]:
                    a, b = (prefix+"_"+q+":"+suffix for q in ("d96","x96"))
                    if a in arms:
                        summary(suffix+" XOR layout - d96",paired(arms[a],arms[b]))


def reg(d, h):
    print("Register probes, ns/grid K32, CUDA events")
    verify(d["ops"] == OPS, "ops")
    v = d["images"]
    aliases = ["12","12front","12back"]
    verify(len({check_image(v[q]) for q in aliases})==1, "aliases")
    verify(len({v[q]["compile_audit"]["ptx_sha256"] for q in aliases})==3, "distinct PTX")
    print("one loaded image", check_image(v["12"]))
    out = {}
    for k, image in v.items():
        check_image(image)
        x = keyed([r for r in d["rows"] if r["key"]==k], ["seed","batch"])
        verify(len(x)==16 and all(r["passed"]==696320 for r in x.values()), k)
        out[k] = {i:r["ns"]/(16*DEPTH) for i,r in x.items()}
        mu = mean(out[k].values())
        print(k, round(mu,4), round(N*STEP/mu/1000,4), "TOPS")
    av = {i:mean(out[k][i] for k in aliases) for i in out["0"]}
    summary("alias average - 0",paired(out["0"],av))
    for k in ["10half","10whole"]:
        summary(k+" - 10",paired(out["10"],out[k]))
    print("Repeated 1.5 s batches, pooled by actual launches")
    x = {}
    for k in ["0","8","12"]:
        verify(check_image(h["images"][k])==check_image(v[k]), "same image "+k)
        y = keyed([r for r in h["runs"] if r["key"]==k], ["seed","batch"])
        verify(len(y) == 8 and all(r["seconds"] == 1.5 for r in y.values()),k)
        n = sum(r["launches"] for r in y.values())
        ev = {i:sum(b[1] for b in r["blocks"]) for i,r in y.items()}
        x[k] = {i:ev[i]/(r["launches"]*DEPTH) for i,r in y.items()}
        print(k, n, "launches", round(sum(ev.values())/(n*DEPTH),4), "ns",
              round(OPS*n/sum(ev.values())/1000,4), "event TOPS",
              round(OPS*n/sum(r["wall"] for r in y.values())/1000,4), "wall TOPS")
    summary("12 - 0 per batch",paired(x["0"],x["12"]))
    summary("8 - 0 per batch",paired(x["0"],x["8"]))
    for k in ["8","12"]:
        for seed in sorted({i[0] for i in x[k]}):
            us,vs=([r for r in h["runs"] if r["key"]==q and r["seed"]==seed] for q in ["0",k])
            def ns_per_launch(rows,wall):
                return sum(r["wall"] if wall else sum(b[1] for b in r["blocks"])
                           for r in rows)/sum(r["launches"] for r in rows)
            print(k, seed, "gain event / wall pct",
                  *(round(100*(ns_per_launch(us,z)/ns_per_launch(vs,z)-1),4) for z in [False,True]))


def space(d):
    print("Spatial split",check_image(d["image"]))
    verify(d["ops"] == OPS, "space ops")
    solo = {}
    for stage in ["pilot","hold"]:
        g = {}
        for k,w in sorted(set(tuple(r["tag"]) for r in d[stage])):
            sel = [r for r in d[stage] if r["tag"] == [k,w]]
            by = keyed(sel, ["batch","seed","shift"])
            verify(all(r["unique"]==[N]*12 and r["it"]==[N*DEPTH]*12 and
                       r["passed"]==N*256*12 for r in sel), "space validation")
            g[k,w]=by
            if k not in (0,17,170) and w!=100:
                continue
            z=round(N*DEPTH*k*w/(k*w+(N-k)*100))
            event=sum(r["ns"] for r in sel)
            tops=OPS*12*len(sel)/event/1000
            if stage=="pilot" and k in (0,N):
                solo[k]=tops
            if k==N:
                print(stage,k,w,"DP4A only",round(tops,5))
                continue
            m=320*(N*DEPTH-z)/(N-k)
            mm=[x for r in sel for x in r["mma"]]
            late=[b-a for r in sel for a,b in zip(r["mma"],r["dot"] or [0]*12)]
            print(stage,k,w,"matrix instructions per active matrix SM",round(m,4),
                  "rates median / pooled / first / remaining / event",
                  *(round(q,6) for q in (m/median(mm), m/mean(mm), m/mean(mm[::12]),
                     m/mean([v for i,v in enumerate(mm) if i%12]), m*len(mm)/event)),
                  "DP last",sum(x>0 for x in late),len(late),"event TOPS",round(tops,4))
            if k==17 and w==100:
                summary("DP finish minus matrix finish us", [x/1000 for x in late])
        if stage=="pilot":
            for k in range(17,103,17):
                for a, label in [(slice(0,1),"first"),(slice(1,None),"remaining"),(slice(None),"all")]:
                    base, alt = ({i:mean(r["mma"][a])/1000 for i,r in g[q,100].items()} for q in [0,k])
                    summary(f"matrix us {k} vs 0, "+label, paired(base,alt))
            sub = [{i:r for i,r in g[k,100].items() if i[0]!=0} for k in [0,17]]
            print("0 vs 17 excluding batch 0, post clocks MHz, diff us per pair")
            for i in sorted(sub[0]):
                a,b = (v[i] for v in sub)
                print(i[0],a["meter"]["clock"],b["meter"]["clock"],round((mean(b["mma"])-mean(a["mma"]))/1000,4))
    tm=.7*N*STEP/1000/solo[0]
    td=.3*N*STEP/1000/solo[N]
    target=N*STEP/800000
    print("If isolated rates transfer unchanged: ns M/D, remaining ns, overlap needed",
          tm,td,target-max(tm,td),(tm+td-target)/min(tm,td))


def factors(d):
    print("Transfer / grouped reads / layout. Ratio of total event times.")
    for a,b in [("000","100"),("001","101"),("010","110"),("011","111"),
                ("100","110"),("101","111"),("110","111"),("100","101"),("111","ring3"),("111","ring4")]:
        u,v=(keyed([r for r in d["rows"] if r["key"]==q], ["seed","batch"]) for q in [a,b])
        verify(u.keys()==v.keys() and len(v)==24 and all(r["n"]==56 for r in [*u.values(),*v.values()]), "pairs")
        def gain(keys):
            return 100*(sum(u[i]["ns"] for i in keys)/sum(v[i]["ns"] for i in keys)-1)
        print(a,b,"gain pct",round(gain(list(u)),4),"wins",sum(v[i]["ns"]<u[i]["ns"] for i in u),
              "skip batch 0",round(gain([i for i in u if i[1]!=0]),4))


def bands(i, f, tile):
    for key in ["i8-1","i8-2","i8-4","i8-8","i8-16"]:
        check_image(i["images"][key])
        r=[x for x in i["rows"] if x["w"]==8 and x["key"]==key]
        print(key, "8 warps", round(len(r)*i["depth"]*N*i["work"]*8192/sum(x["ns"] for x in r)/1000,4))
    for d in [f,tile]:
        for k in sorted({r["key"] for r in d["hold"]}):
            a=[r for r in d["hold"] if r["key"]==k]
            if d is f:
                check_image(d["images"][k])
            print(k,"hold event TOPS",round(d["ops"]*sum(r["n"] for r in a)/sum(r["ns"] for r in a)/1000,4))


def budget():
    print("Conditional model, no measured hardware limit")
    m=.414*N*8192/1000
    target=800
    print("pure MMA TOPS",m,"minimum offload",1-m/target,"required per-SM rate",target*1000/(N*8192))
    for f in [2.715,2.84,2.925]:
        s=f*64*8*N/1000
        cap=min(m/.7,s/.3)
        print("GHz",f,"DP peak",s,"mixed bound",cap,"overhead fraction",1-target/cap,
              "lane DP4A required/cycle/SM",240000/(8*N*f))
    print("grid K32 ns target",STEP*N/800000)


def main():
    ap=ArgumentParser()
    ap.add_argument("--r25",type=Path,default=Path(__file__).resolve().parents[2])
    ap.add_argument("--local",type=Path, help="optional directory of private split26 traces, never uploaded by this reader")
    a=ap.parse_args()
    d={k:read(a.r25/("k780_"+k+".json.gz"),p) for k,p in PINS.items()}
    if a.local:
        local(a.local)
    reg(d["reg25"],d["hold25"])
    space(d["space25"])
    factors(d["factor25"])
    bands(d["issue"],d["fold25"],d["tile25"])
    budget()


if __name__=="__main__":
    main()
