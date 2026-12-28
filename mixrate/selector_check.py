"""Independent CPU audit of the R38 4 x 2 sparse FP4 selector.

Use python -I -B selector_check.py ROOT NVRTC. Rebuild the source directly from
the two pinned PTX helpers, compile offline, then inspect the nvdisasm JSON.
"""

import argparse
from collections import Counter
import ctypes as ct
import hashlib
from itertools import product
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
Q0 = "3966b6d90dfb73cfc9e13bb72b591bf194e87da048c22e621e614cb7be2fecf3"
TOOLS = {
    "nvrtc64_130_0.dll": "d9adefe6df8a585ddbfabeab4a3a374d7601faf32d31316df933be71bcb14240",
    "nvrtc-builtins64_132.dll": "b1a3f27ae868e40b2fd6b846bae9488478d735b35fe96baf5d1808ebde2ff12f",
    "nvdisasm.exe": "5140b4751141c3ef7263a53d50a33bb378f3fea3a13a216ed6cb09f3aa990a3f",
}
SELECTOR = "a9ef360cfc81de6292325730c6c6a649584949a4a77911cd60cd6cdde901dfc3"


def need(condition, why):
    if not condition:
        raise ValueError(why)


def sha(buf):
    return hashlib.sha256(buf).hexdigest()


def pinned(path, digest):
    data = path.read_bytes()
    need(sha(data) == digest, "changed " + path.name)
    return data


def source(root):
    prefix = pinned(root / "r61/q0.cu", Q0).decode("ascii").partition("// Compile-only")[0]
    need(prefix.count("mma.sp::ordered_metadata") == 2
         and "m16n8k128.row.col.kind::mxf4nvf4" in prefix
         and "m16n8k64.row.col.kind::mxf8f6f4" in prefix, "matrix primitives")
    head = """
// Each tile contains 8x8 m16n8 output fragments. All warps in the CTA
// read a single panel, and each warp owns a disjoint rectangle.
extern "C" __global__ __launch_bounds__(256) void orbit(
    const Q *__restrict__ panels, const u *__restrict__ desc,
    float *__restrict__ out, unsigned n, unsigned mask, unsigned swap){
    if(blockDim.x!=256 || blockDim.y!=1 || blockDim.z!=1 ||
       gridDim.x!=2040 || gridDim.y!=1 || gridDim.z!=1 || (n!=1 && n!=8192))return;
    const int tile=blockIdx.x/1, w=threadIdx.x/32, l=threadIdx.x%32;
    const int wi=(swap && (w==4 || w==5)) ? (w^1) : w;
    const int row=(wi/4)*4, col=(wi%4)*2;
    panels+=tile*3*16*32; desc+=tile*9; out+=tile*8192;
    const u s=desc[8];
    float acc[8][4]={};
"""
    tail = """
    #pragma unroll
    for(int j=0;j<8;j++){
        int r=16*(row+j/2)+l/4,c=8*(col+j%2)+2*(l%4);
        #pragma unroll
        for(int h=0;h<4;h++)out[(r+8*(h/2))*64+c+h%2]=acc[j][h];
    }
}
"""
    lines = []
    for branch, op, planes, unroll in (("if((mask>>w)&1u){", "qop", (1, 2), 8),
                                        ("}else{", "op", (0,), 16)):
        lines.append("    " + branch)
        lines.extend(f"        u m{i}=desc[row+{i}];" for i in range(4))
        for plane in planes:
            for axis, addr, extent in (("a", "row", 4), ("b", "8+col", 2)):
                for i in range(extent):
                    lines.append(f"        Q {axis}{plane}_{i}=panels[({plane}*16+{addr}+{i})*32+l];")
        lines.extend([f"        #pragma unroll {unroll}", "        for(unsigned k=0;k<2u*n;k++){"])
        for plane, j in product(planes, (0, 2, 4, 6, 1, 3, 5, 7)):
            r, c = divmod(j, 2)
            lines.append(f"            {op}(acc[{j}],a{plane}_{r},b{plane}_{c},m{r},s,s);")
        lines.append("        }")
    return (prefix + head + "\n".join(lines) + "\n    }\n" + tail).encode("ascii")


def compile_unit(nv, unit):
    for name, digest in TOOLS.items():
        pinned(nv / name, digest)
    flags = (b"--gpu-architecture=sm_120a", b"--std=c++20", b"--ptxas-options=-v",
             b"--ptxas-options=-O1", b"-no-cache")
    handle = ct.c_void_p()
    string = ct.c_char_p
    options = (string * len(flags))(*flags)
    with os.add_dll_directory(str(nv)):
        builtins = ct.CDLL(str(nv / "nvrtc-builtins64_132.dll"), winmode=0x100 | 0x400 | 0x800)
        lib = ct.CDLL(str(nv / "nvrtc64_130_0.dll"), winmode=0x100 | 0x400 | 0x800)

        def request(name, *args):
            result = getattr(lib, "nvrtc" + name)(*args)
            need(result == 0, f"NVRTC {name} returned {result}")

        def get(name):
            size = ct.c_size_t()
            request("Get" + name + "Size", handle, ct.byref(size))
            need(0 < size.value < 2**24, name + " length")
            payload = ct.create_string_buffer(size.value)
            request("Get" + name, handle, payload)
            return payload.raw

        request("CreateProgram", ct.byref(handle), string(unit), string(b"isolated.cu"), 0, None, None)
        try:
            status = lib.nvrtcCompileProgram(handle, len(flags), options)
            log = get("ProgramLog").decode("ascii").rstrip("\0")
            need(status == 0, log)
            return get("CUBIN"), get("PTX").removesuffix(b"\0"), log
        finally:
            request("DestroyProgram", ct.byref(handle))


def disassembly(nv, cubin):
    need(sha(cubin) == SELECTOR, "selector binary drift")
    with tempfile.TemporaryDirectory(dir=HERE) as folder:
        path = Path(folder) / "orbit.cubin"
        path.write_bytes(cubin)
        result = subprocess.check_output([str(nv / "nvdisasm.exe"), "--emit-json", str(path)],
                                         timeout=45, cwd=folder)
    return json.loads(result)


MMA = {
    "O": "OMMA.SF.SP.168128.F32.E2M1.E2M1.E8.4X",
    "Q": "QMMA.SF.SP.16864.F32.E2M1.E2M1.E8",
}


def loops_from_json(dis):
    header, functions = dis
    need(header["SM"]["version"] == {"major": 12, "minor": 0}, "chip")
    fn, = functions
    ins = fn["sass-instructions"]
    need(fn["function-name"] == "orbit" and fn["start"] == 0 and
         fn["length"] == 16 * len(ins), "instruction indexing")
    counts = Counter(x["opcode"] for x in ins)
    need(counts["STG.E"] == 32 and not any(k.startswith(("LDL", "STL")) for k in counts),
         "output stores or local memory")
    loops = []
    loads = {}
    sites = set()
    for last, inst in enumerate(ins):
        op = inst["opcode"]
        if op == "LDG.E.128.CONSTANT":
            # The A and B address registers are based on the warp row and column.
            m = re.fullmatch(r"(R\d+),desc\[UR6\]\[(R[48])\.64(?:\+(0x[0-9a-f]+))?\]",
                             inst["operands"])
            need(m is not None, "operand load")
            reg, base, offset = m.groups()
            plane, offset = divmod(int(offset or "0", 16), 8192)
            slot, within = divmod(offset, 512)
            need(not within and base == ("R8" if slot < 4 else "R4"), "lane address")
            loads[reg] = (plane, slot)
        if op.split(".")[0] != "BRA":
            continue
        addr = int(inst["operands"].split(",")[-1], 16)
        need(addr % 16 == 0 and addr < fn["length"], "branch target")
        first = addr // 16
        if first >= last:
            continue
        need(inst.get("predicate") == "@P0", "loop predicate")
        block = ins[first:last + 1]
        increment, = [x["operands"] for x in block if x["opcode"] == "IADD"]
        need(increment.startswith("R0,R0,0x"), "loop increment")
        stride = int(increment.split(",")[-1], 16)
        cls = "Q" if any(x["opcode"] == MMA["Q"] for x in block) else "O"
        planes = (1, 2) if cls == "Q" else (0,)
        observed = Counter()
        for idx, x in enumerate(block, first):
            if "MMA" not in x["opcode"]:
                continue
            need(x["opcode"] == MMA[cls] and "predicate" not in x and idx not in sites,
                 "matrix site")
            sites.add(idx)
            ra, rb = [s.split(".")[0] for s in x["operands"].split(",")[1:3]]
            a, b = loads[ra], loads[rb]
            need(a[0] == b[0], "mixed K halves")
            observed[a[0], a[1], b[1] - 8] += 1
        need(observed == Counter({k: stride for k in product(planes, range(4), range(2))}),
             "one use per plane and fragment per K step")
        need(not any(x["opcode"].startswith(("LD", "ST")) for x in block), "loop memory")
        loops.append((cls, stride, len(block), sum(observed.values())))
    need(sites == {i for i, x in enumerate(ins) if "MMA" in x["opcode"]}, "unassigned sites")
    need([(k, s) for k, s, _, _ in loops] == [("Q", 8), ("Q", 1), ("O", 16), ("O", 1)],
         "loop structure")
    return loops


def check_work(loops):
    # Inverse map: start at each output coordinate and reconstruct the register
    # owner. Check both the forward address and the per-thread output index.
    masks = (0, 1, 16, 17, 32, 33)
    plans = []
    for swap, mask in product(range(2), masks):
        inverse = (0, 1, 2, 3, 5, 4, 6, 7) if swap else tuple(range(8))
        registers = set()
        qwords = 0
        for r, c in product(range(128), range(64)):
            slot = (r // 64) * 4 + c // 16
            warp = inverse[slot]
            lane = 4 * (r % 8) + c % 8 // 2
            j = (r % 64 // 16) * 2 + c % 16 // 8
            h = (r % 16 // 8) * 2 + c % 2
            wi = warp ^ 1 if swap and warp in (4, 5) else warp
            row = 16 * (4 * (wi // 4) + j // 2) + lane // 4 + 8 * (h // 2)
            col = 8 * (2 * (wi % 4) + j % 2) + 2 * (lane % 4) + h % 2
            need((row, col) == (r, c), "output address")
            registers.add((warp, lane, j, h))
            qwords += (mask >> warp) & 1
        need(len(registers) == 8192 and qwords == 1024 * mask.bit_count(), "coverage")
        plans.append((swap, mask, qwords))

    result = {}
    for n in (1, 8192):
        counts = {}
        for family, k in (("O", 128), ("Q", 64)):
            main, tail = [x for x in loops if x[0] == family]
            repeats, residual = divmod(2 * n, main[1])
            instructions = main[3] * repeats + tail[3] * residual
            need(instructions * k == 8 * 128 * 2 * n, "warp K work")
            counts[family] = dict(main=repeats, tail=residual, instructions=instructions)
        expected = 2040 * 128 * 64 * 2 * 128 * 2 * n
        for _, mask, _ in plans:
            subtotal = sum(counts["Q"]["instructions"] * 16384 if (mask >> w) & 1
                           else counts["O"]["instructions"] * 32768 for w in range(8))
            need(2040 * subtotal == expected, "grid work")
        result[n] = dict(per_warp=counts, operations=expected)
    return dict(mappings=len(plans), words_per_block=8192, lengths=result)


def audit(root, nv):
    unit = source(root)
    cubin, ptx, log = compile_unit(nv, unit)
    entry = ptx.decode("ascii").split(".entry orbit(")[1].split(")")[0]
    args = re.findall(r"\.param \.(u\d+).*?orbit_param_(\d+)", entry)
    need(args == [(kind, str(i)) for i, kind in enumerate(["u64"] * 3 + ["u32"] * 3)],
         "kernel arguments")
    loops = loops_from_json(disassembly(nv, cubin))
    def resource(label):
        value, = re.findall(r"(\d+) " + label, log)
        return int(value)
    actual = dict(source=sha(unit), image=sha(cubin), ptx=sha(ptx), nt=256, grid=2040,
                  reg=resource("registers"), loads=resource("bytes spill loads"),
                  stores=resource("bytes spill stores"), stack=resource("bytes stack frame"),
                  OMMA=sum(v for k, _, _, v in loops if k == "O"),
                  QMMA=sum(v for k, _, _, v in loops if k == "Q"),
                  loops=[[length, v if k == "O" else 0, v if k == "Q" else 0]
                         for k, _, length, v in loops])
    target = json.loads((HERE / "images.json").read_bytes())["selector"]
    need(json.dumps(actual, sort_keys=True) == json.dumps(target, sort_keys=True),
         "selector mismatch")
    return dict(device_tested=False, selector=actual, work=check_work(loops))


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("root", type=Path)
    args.add_argument("compiler", type=Path)
    config = args.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode, "python -I -B required")
    print(json.dumps(audit(config.root.resolve(), config.compiler.resolve()), indent=2))
