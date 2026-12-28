"""Offline 2 x 2 K780 schedule experiment. No device entry point."""
from collections import Counter
from pathlib import Path
import argparse
import hashlib
import json
import os
import re
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
REFERENCE = ROOT.parent / "validation-20261228"
ARMS = {"A": (False, False), "B": (True, False), "C": (False, True), "D": (True, True)}
FLAGS = "#define K780_F4 28\n#define K780_F6 30\n"
BAR = 'asm volatile("bar.sync 0;" ::: "memory");'
LOAD = "LDS4(nxt + BO(2), bf[4][0], bf[4][1], bf[5][0], bf[5][1]);"


def need(condition, why):
    if not condition:
        raise ValueError(why)


def once(text, old, new):
    need(text.count(old) == 1, "schedule anchor " + old[:30])
    return text.replace(old, new, 1)


def schedule(src, early_bar, early_b):
    """Change only the non-fold steps of the steady four-step group."""
    if not early_bar and not early_b:
        return src
    a = src.index("    auto step =")
    b = src.index("    grp.template operator()<true, false>")
    body = src[a:b]
    body = once(body, "int FZ = 0>", "int FZ = 0, bool REGULAR = false>")
    body = once(body, "k == 0)) ? 1 : 0>(", "k == 0)) ? 1 : 0, MID && k != 0>(")
    body = once(body, "constexpr int Q = PAR, O = PAR ^ 1;",
        """constexpr int Q = PAR, O = PAR ^ 1;
      static_assert(MI == 5 && NJ == 8 && (!REGULAR || !FZ));
      static_assert(P0 <= 29 && P2 <= 29 && P4 <= 29 && P5 <= 29);
      static_assert(P2 >= 9 && P4 >= 19);""")
    if early_b:
        body = once(body, LOAD, "if constexpr (!REGULAR) " + LOAD)
    if early_bar:
        body = once(body, BAR, "if constexpr (!REGULAR) " + BAR)
        tail = "          if (pp == P7) ldsm2(prN, 1, 1);\n        }"
        move = "\n        if constexpr (REGULAR) {\n          if (pp == 29) {\n            " + BAR
        if early_b:
            move += "\n            if (doLoad) " + LOAD
        body = once(body, tail, tail + move + "\n          }\n        }")
    elif early_b:
        body = once(body, BAR, BAR + "\n      if constexpr (REGULAR) if (doLoad) " + LOAD)
    return src[:a] + body + src[b:]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def inspect(full, lib, args, src, tmp):
    m = {}
    cub, log = full.d.base.compile_only(lib, src, "-O1", record=m)
    need(m["cubin_sha256"] == sha(cub) and m["unit_sha256"] == sha(src.encode()), "build")
    def stat(field):
        return int(re.search(r"(\d+) " + field, log)[1])
    ops = full.issue.sass(args, cub, tmp)
    count = Counter()
    barriers = []
    timeline = []
    for line in ops:
        op = line.split()[int(line.startswith("@"))].split(".")[0]
        count[op] += 1
        if op == "BAR":
            need(line.startswith("BAR.SYNC"), "unexpected or predicated barrier")
            barriers.append(count["IMMA"])
        elif op == "IMMA":
            need(line.startswith("IMMA."), "predicated IMMA")
        if op in ("BAR", "LDS", "LDSM", "STS") and 160 < count["IMMA"] <= 320:
            timeline.append([count["IMMA"], op, line])
    m.update(text_sha256=sha(full.textbytes(cub, "kernel")), registers=stat("registers"),
             loads=stat("bytes spill loads"), stores=stat("bytes spill stores"),
             stack=stat("bytes stack frame"), barriers=barriers,
             counts={k: count[k] for k in ("IMMA", "BAR", "LDS", "LDSM", "STS", "LDL", "STL")})
    need([count[k] for k in ("IMMA", "BAR", "LDS", "LDSM", "STS")] ==
         [480, 15, 95, 96, 53], "unexpected static instruction mix")
    return m, timeline, cub


def load_pairs(trace):
    """Locate the two 128-bit shared reads at adjacent 512-byte offsets."""
    groups = []
    for ordinal, op, line in trace:
        if op == "BAR":
            groups.append([])
        if not groups or op != "LDS":
            continue
        found = re.fullmatch(r"LDS\.128 R\d+, \[(R\d+)\+(0x[\da-f]+)\]", line)
        if found:
            groups[-1].append((found[1], int(found[2], 16), ordinal))
    need(len(groups) == 4, "middle quartet")
    out = []
    for group in groups:
        need(len(group) == 2, "ambiguous shared pair")
        low, high = sorted(group)
        need(low[0] == high[0] and high[1] - low[1] == 512, "pair addressing")
        out.append([low[2], high[2]])
    return out


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for field in ("lab", "old", "tools"):
        cli.add_argument(field, type=Path)
    cli.add_argument("--validation-dir", type=Path, default=REFERENCE)
    cli.add_argument("--reference-lib", type=Path)
    cli.add_argument("--show-schedule", action="store_true")
    cli.add_argument("--record", action="store_true")
    a = cli.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode, "use python -I -B")
    validation, nv = a.validation_dir.resolve(), a.tools.resolve()
    for var in ("TEMP", "TMP", "TMPDIR"):
        os.environ[var] = str(ROOT)
    tempfile.tempdir = str(ROOT)
    if a.reference_lib:
        sys.path.insert(0, str(a.reference_lib.resolve()))
        import blake3
        need(blake3.__version__ == "1.0.12", "reference version")
    sys.path.insert(0, str(validation))
    import k780_compile as build
    frozen = json.loads((validation / "k780_build.json").read_bytes())
    full, _, args, _, code = build.toolchain(a.lab.resolve(), a.old.resolve(), nv)
    historical = json.loads((full.root / "compiled_local.json").read_bytes())["images"]
    known = {m["text_sha256"] for source in (historical, frozen["arms"]) for m in source.values()}
    os.environ["PATH"] = str(nv) + os.pathsep + os.environ.get("PATH", "")
    results = {}
    with os.add_dll_directory(str(nv)), tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        lib = full.issue.tools(args)
        for arm, flags in ARMS.items():
            probe = code[0], schedule(code[1], *flags), code[2]
            for diagnostic in (False, True):
                tag = arm + ("_check" if diagnostic else "")
                src = FLAGS + full.unit(probe, "upstream", diagnostic)
                m, trace, _ = inspect(full, lib, args, src, tmp)
                if arm == "A":
                    gold = frozen["arms"]["fold28" + tag[1:]]
                    need(all(m[k] == gold[k] for k in gold.keys() & m.keys()), "baseline " + tag)
                if not diagnostic:
                    need(m["loads"] == m["stores"] == m["stack"] == 0, "timing spill")
                    m["middle_lds_pair_after_imma"] = load_pairs(trace)
                    need((m["text_sha256"] in known) == (arm == "A"), "historical duplicate")
                print(tag, m["registers"], m["loads"], m["stores"], m["stack"],
                      m["counts"], m["barriers"], flush=True)
                if a.show_schedule and not diagnostic:
                    for row in trace:
                        print(*row)
                results[tag] = m
    need(len({m["text_sha256"] for m in results.values()}) == 8, "duplicate image")
    doc = dict(scope="NVRTC 13.2 SM120a -O1 static analysis only", device_run=False,
               source_sha256=frozen["source_receipt"], images=results)
    payload = (json.dumps(doc, indent=2, sort_keys=True) + "\n").encode()
    target = ROOT / "build.json"
    if a.record:
        with target.open("xb") as f:
            f.write(payload)
    elif target.exists():
        need(json.loads(target.read_bytes()) == doc, "offline reproduction mismatch")
    print("Rebuilt", len(results), "images", sha(payload))


if __name__ == "__main__":
    main()
