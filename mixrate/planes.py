"""Rebuild the three 2,040-panel wave01 inputs on one CPU thread.

Run with python -I -B planes.py ROOT REF. ROOT contains r38, and REF contains
the three original R36 Python sources. No CUDA or device code is loaded.
"""

import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys
from types import ModuleType

for _key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS",
             "NUMEXPR_NUM_THREADS", "BLIS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ[_key] = "1"

import numpy as np


WAVES = "d815c0bb6d2d1b80a157363a758f90e1ac6c5cc8e3bccc19bf61dfe40936324c"
SOURCES = {
    "reference36": "025f7ae0bf4731f20b3be6854accb7b57f27d765cb06418ecb8ca79951fc99aa",
    "wire36": "3e4d7b0ad936070fe5c697ab0f47aaeb1e165197b48ef935a3c9f64369701467",
    "q36": "af748fd4aa089d21dee638244da8837be6bf91ae4ac09e6ee4cf8f9f49e73978",
}
KEYS = ("01", "11", "21")
VALUES = np.array([0, 1, 2, 3, 4, 6, 8, 12, 0, -1, -2, -3, -4, -6, -8, -12],
                  dtype=np.int32)
PERM = np.arange(128).reshape(16, 8)[:, (0, 2, 4, 6, 1, 3, 5, 7)].ravel()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def locked(path, expected):
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == expected, "fingerprint " + path.name)
    return data


def reference(folder):
    # Execute only the exact bytes checked here. Never add REF to the import path.
    files = {k: locked(folder / (k + ".py"), v) for k, v in SOURCES.items()}
    name = "_mixrate_r36_fixture"
    package = ModuleType(name)
    package.__path__ = []
    require(name not in sys.modules, "fixture import already in progress")
    sys.modules[name] = package
    try:
        for k, data in files.items():
            module = ModuleType(name + "." + k)
            module.__package__ = name
            module.__file__ = str(folder / (k + ".py"))
            setattr(package, k, module)
            sys.modules[module.__name__] = module
            exec(compile(data, module.__file__, "exec"), module.__dict__)
        return package.q36
    finally:
        for k in files:
            sys.modules.pop(name + "." + k, None)
        sys.modules.pop(name)


def full_operands(panel, masks):
    """Expand K128 from lane coordinates. Values are in signed half units."""
    lo, hi = masks & 3, (masks >> 2) & 3
    require(np.all(lo < hi) and np.all(masks == (masks & 15) * 0x11111111),
            "ordered metadata")
    r, k = np.indices((128, 64))
    lane = 4 * (r % 8) + (k % 32) // 8
    word = (r % 16) // 8 + 2 * (k // 32)
    a = VALUES[(panel[:, r // 16, lane, word] >> (4 * (k % 8))) & 15]
    # The two selected positions in each group of four are pairs of values.
    pair = np.stack((lo, hi), axis=2)[:, r // 16, (k // 2) % 2]
    pos = 8 * (k // 4) + 2 * pair + k % 2
    left = np.zeros((len(panel), 128, 128), np.int32)
    np.put_along_axis(left, pos, a, axis=2)
    c, j = np.indices((64, 128))
    words = panel[:, 8 + c // 8, 4 * (c % 8) + (j % 32) // 8, j // 32]
    right = VALUES[(words >> (4 * (j % 8))) & 15]
    return left, right


def check_slab(q, p, d, expected, rounds):
    require(rounds in (1, 8192), "rounds")
    require(np.isin(d[:, 8], (0x7e7e7e7e, 0x7f7f7f7f)).all(), "scale encoding")
    left, right = full_operands(p[:, 0], d[:, :8])
    # Absolute partial sums of integral products must remain exact in FP32.
    bound = 64 * int(np.abs(left).max()) * int(np.abs(right).max()) * 2 * rounds
    require(bound < 2**24, "floating-point range")
    full = left.astype("f8") @ right.astype("f8").swapaxes(1, 2)
    split = np.zeros_like(full)
    for half in (0, 1):
        ix = PERM[64 * half:64 * (half + 1)]
        a, b = q.decode64(p[:, half + 1], d[:, :8])
        require(np.array_equal(a, left[:, :, ix]), "A half " + str(half))
        require(np.array_equal(b, right[:, :, ix]), "B half " + str(half))
        require(((a.reshape(-1, 4) != 0).sum(axis=1) == 2).all(), "2:4")
        split += a.astype("f8") @ b.astype("f8").swapaxes(1, 2)
    require(np.array_equal(full, split), "split product")
    # Two K128 products per round, two half-unit operands, two scale factors.
    factor = np.where(d[:, 8] == 0x7e7e7e7e, 0.125, 0.5) * rounds
    actual = (full * factor[:, None, None]).astype("<f4")
    require(np.array_equal(actual.view("<u4"), expected.view("<u4")), "output bits")


def negative(q, p, d, y):
    # A signed dense probe avoids a zero operand masking a sign change.
    i = slice(400, 401)
    check_slab(q, p[i], d[i], y[i], 1)
    caught = []
    for key in ("A128", "B128", "A64a", "B64a", "A64b", "B64b",
                "padding", "swap", "mask", "scale", "result"):
        a, b, c = p[i].copy(), d[i].copy(), y[i].copy()
        if key[0] in ("A", "B"):
            plane = 0 if key.endswith("128") else (1 if key.endswith("a") else 2)
            a[0, plane, 0 if key[0] == "A" else 8, 0, 0] ^= 8 if plane == 0 else 32
        elif key == "padding":
            a[0, 2, 0, 0, 0] |= 1
        elif key == "swap":
            a[:, [1, 2]] = a[:, [2, 1]]
        elif key == "mask":
            b[0, 0] ^= 1
        elif key == "scale":
            b[0, 8] ^= 0x01010101
        else:
            c.view("<u4")[0, -1, -1] ^= 1
        try:
            check_slab(q, a, b, c, 1)
        except ValueError:
            caught.append(key)
        else:
            raise ValueError("undetected mutation " + key)
    return caught


def spec(item, seeds):
    (panels, desc), y, n = item
    require(panels.shape == (2040, 3, 16, 32, 4) and desc.shape == (2040, 9)
            and y.shape == (2040, 128, 64), "geometry")
    require(panels.dtype == desc.dtype == "<u4" and y.dtype == "<f4"
            and all(a.flags.c_contiguous for a in (panels, desc, y)), "storage")
    require(not (y.view("<u4") == 0x96969696).any(), "sentinel collision")
    hashes = [hashlib.sha256(memoryview(a).cast("B")).hexdigest() for a in (panels, desc, y)]
    return dict(seeds=seeds, inputs=hashes[:2], output=hashes[2], rounds=n, words=y.size)


def prepare(root, ref):
    """Return read-only ((panels, desc), FP32 outputs, rounds) for 01, 11, 21."""
    path = Path(root) / "r38" / "g1" / "wave01" / "waves.json.gz"
    wave = json.loads(gzip.decompress(locked(path, WAVES)))
    seeds = wave["seeds"]
    require(len(seeds) == len(set(seeds)) == 8 and
            all(2**63 <= int(x) < 2**64 for x in seeds), "wave01 seeds")
    q = reference(Path(ref))
    data = []
    for group, key in enumerate(KEYS):
        batch = seeds[4 * (group - 1):4 * group] if group else []
        n = 8192 if group else 1
        p = np.empty((2040, 3, 16, 32, 4), "<u4")
        d = np.empty((2040, 9), "<u4")
        y = np.empty((2040, 128, 64), "<f4")
        for j in range(4):
            sl = slice(510 * j, 510 * (j + 1))
            if group:
                (p[sl], d[sl]), y[sl] = q.ref.witness(int(batch[j]), 1)
                y[sl] *= np.float32(n)
            elif j == 0:
                (p[sl], d[sl]), y[sl] = q.probe()
                negative(q, p[sl], d[sl], y[sl])
            else:
                p[sl], d[sl], y[sl] = p[:510], d[:510], y[:510]
            q.check_cross(p[sl], d[sl])
            for start in range(sl.start, sl.stop, 10):
                part = slice(start, start + 10)
                check_slab(q, p[part], d[part], y[part], n)
        item = ((p, d), y, n)
        require(spec(item, batch) == wave["inputs"][key], "wave01 input " + key)
        for array in (p, d, y):
            array.flags.writeable = False
        data.append(item)
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("ref", type=Path)
    args = parser.parse_args()
    results = prepare(args.root, args.ref)
    print(json.dumps(dict(device_tested=False, keys=KEYS, rounds=[x[2] for x in results],
                          checked_words=sum(x[1].size for x in results), negative_tests=11,
                          output_sha256=[hashlib.sha256(x[1]).hexdigest() for x in results]),
                     indent=2))
