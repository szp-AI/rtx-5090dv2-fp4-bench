"""CPU-only check for INT8 warp roles. Run python -I -B check_roles.py ROOT.

ROOT contains r38/DV2-Frontier. No trial code or device image is loaded.
The partition number is a logical label, not a hardware placement guarantee.
"""
import argparse
import hashlib
import json
from pathlib import Path
from types import ModuleType

import numpy as np


FIXTURE_SHA256 = "2f3426f72b3e7d267891273d90d601f8a6c4c1050de98086b92c5b3c9a9941e7"
CTA, THREADS = 170, 512
SIZE = 2 * 128 * 64
REPEATS = (1, 8192)


def require(ok, what):
    if not ok:
        raise ValueError(what)


def fixtures(root):
    path = root / "r38" / "DV2-Frontier" / "fixtures.py"
    source = path.read_bytes()
    require(hashlib.sha256(source).hexdigest() == FIXTURE_SHA256, "fixture checksum")
    mod = ModuleType("r38_cpu_fixtures")
    mod.__file__ = str(path)
    exec(compile(source, str(path), "exec"), mod.__dict__)
    require(tuple(mod.SETS) == (748731, 297208), "seed set")
    return mod


def groups(d):
    """Fragment coordinates within a single 8 by 4 partition."""
    def rows(i, j):
        return [(r, c) for r in range(i, j) for c in range(4)]

    if d == 0:
        return [rows(2*g, 2*g+2) for g in range(4)]
    require(d in (8, 9, 10), "split")
    left = [(r, c) for r in (6, 7) for c in (0, 1)]
    right = [(r, c) for r in (6, 7) for c in (2, 3)]
    if d >= 9:
        left.append((5, 1))
    if d == 10:
        right.append((5, 3))
    return [rows(0, 3), [x for x in rows(3, 6) if x not in left + right], left, right]


def inverse_lane_check(idx):
    # Infer the source lane and accumulator slot from a flattened output address.
    # A permutation of slots preserves the coverage histogram but must fail here.
    row, col = np.divmod(idx, 64)
    source = 4*(row % 8) + (col % 8)//2
    slot = 2*((row % 16)//8) + col % 2
    require(np.all(4*source + slot == np.arange(idx.size) % 128), "lane order")


def routing(d, parts, *, vertical=False):
    # The 170 CTAs have identical routing, with disjoint pairs of output tiles.
    fragments = []
    for warp in range(THREADS // 32):
        p, g = warp % 4, warp // 4
        for r, c in parts[g]:
            fragments.append((p, g, r, c))
    p, g, r, c = np.asarray(fragments).T
    require(len(p) == 128 and np.all((0 <= r) & (r < 8) & (0 <= c) & (c < 4)),
            "fragment bounds")
    # Inverse membership test, independent of the enumeration above.
    if vertical:
        owner = c
        require(all(len(part) == 8 for part in parts), "strip height")
        # Each column owns a bottom-aligned suffix, independently of groups().
        heights = np.array([2, 2 + (d >= 9), 2, 2 + (d == 10)]) if d else np.zeros(4, int)
        is_dot = r >= 8 - heights[c]
    else:
        owner = r // 2 if not d else np.where(r < 3, 0, np.where(r < 6, 1, 2 + c//2))
        if d >= 9:
            owner[(r == 5) & (c == 1)] = 2
        if d == 10:
            owner[(r == 5) & (c == 3)] = 3
        is_dot = (g >= 2) & (d > 0)
    require(np.array_equal(g, owner), "wrong group")
    lane, reg = np.indices((32, 4))
    row = 16*r[:, None, None] + lane//4 + 8*(reg//2)
    col = 8*(c + 4*(p % 2))[:, None, None] + 2*(lane % 4) + reg % 2
    tile = (p//2)[:, None, None]
    idx = ((tile*128 + row)*64 + col).ravel()
    require(np.all(np.bincount(idx, minlength=SIZE) == 1), "missing or duplicate lane")
    inverse_lane_check(idx)
    origin = idx[::128]
    require(np.array_equal(origin//(128*64), p//2) and
            np.array_equal((origin//64 % 128)//16, r) and
            np.array_equal(origin % 64 // 8, c + 4*(p % 2)), "fragment origin")
    require(np.array_equal((2*np.arange(CTA)[:, None] + np.arange(2)).ravel(),
                           np.arange(340)), "tile origins")
    dp = np.repeat(is_dot, 128)
    require(int(dp.sum()) == 4*d*128, "DP4A count")
    return idx, dp


def same_sites(a, b):
    # The two arithmetic methods give identical values. Compare the addresses
    # of their assignments directly, including tile and half-tile offsets.
    ia, da = a
    ib, db = b
    require(np.array_equal(np.sort(ia), np.sort(ib)), "output sites")
    require(np.array_equal(np.sort(ia[da]), np.sort(ib[db])), "DP4A sites")
    require(np.array_equal(np.sort(ia[~da]), np.sort(ib[~db])), "IMMA sites")


def panel(t, reverse_b=False):
    """Decode packed words and evaluate both paths independently for every cell."""
    r, k = np.indices((128, 8))
    a = t[:, r//16, 4*(r%8) + k%4, 2*(k//4) + (r%16)//8]
    c, k = np.indices((64, 8))
    b = t[:, 8 + c//8, 4*(c%8) + k%4, k//4]

    def bytes32(words):
        x = np.ascontiguousarray(words).view(np.uint8)
        require(x.min() >= 1 and x.max() <= 63, "packed range")
        return x.astype(np.int32)

    # Batched 16x8x32 fragment products using the contiguous little-endian bytes.
    ma = bytes32(a).reshape(-1, 8, 1, 16, 32)
    mb = bytes32(b).reshape(-1, 1, 8, 8, 32)
    mma = (ma @ mb.swapaxes(-1, -2)).transpose(0, 1, 3, 2, 4).reshape(-1, 128, 64)
    # Extract four unsigned bytes explicitly per DP4A word, eight updates per K32.
    shifts = np.arange(4, dtype=np.uint32) * 8
    dp = np.zeros_like(mma)
    for j in range(8):
        x = ((a[:, :, j, None] >> shifts) & 255).astype(np.int32)
        y = ((b[:, :, 7-j if reverse_b else j, None] >> shifts) & 255).astype(np.int32)
        dp += x @ y.swapaxes(1, 2)
    require(np.array_equal(mma, dp), "packed dot mismatch")
    return mma.reshape(-1, SIZE), dp.reshape(-1, SIZE)


def scatter(products, route, n):
    idx, dp = route
    out = np.zeros_like(products[0][0])
    # All terms are positive and bounded. Scaling one panel is exactly n
    # repetitions, including every intermediate int32 accumulation.
    for mma, dots in products:
        out[:, idx[~dp]] += mma[:, idx[~dp]] * n
        out[:, idx[dp]] += dots[:, idx[dp]] * n
    return out


def reject(reason, check):
    try:
        check()
    except ValueError as exc:
        if str(exc) == reason:
            return
        raise
    raise ValueError("negative control passed unexpectedly: " + reason)


def plans():
    swapped = groups(9)
    swapped[1][0], swapped[2][0] = swapped[2][0], swapped[1][0]
    reject("wrong group", lambda: routing(9, swapped))
    duplicate = groups(8)
    duplicate[0][0] = duplicate[0][1]
    reject("missing or duplicate lane", lambda: routing(8, duplicate))
    routes = {}
    for d in (0, 8, 9, 10):
        idx, mask = routing(d, groups(d))
        if d:
            routes[f"mixed_{d}"] = idx, mask
        routes[f"imma_{d}" if d else "imma_equal"] = idx, np.zeros_like(mask)
    wrong = routes["mixed_9"][0].copy()
    wrong[[0, 1]] = wrong[[1, 0]]
    reject("lane order", lambda: inverse_lane_check(wrong))
    strips = [[(r, g) for r in range(8)] for g in range(4)]
    for d in (0, 8, 9, 10):
        label = f"u{d}" if d else "v0"
        routes[label] = routing(d, strips, vertical=True)
        same_sites(routes[label], routes[f"mixed_{d}" if d else "imma_equal"])
        require(np.array_equal(routes[label][0], routes["v0"][0]), "strip order")

    strips[0][0], strips[1][0] = strips[1][0], strips[0][0]
    reject("wrong group", lambda: routing(9, strips, vertical=True))
    idx, mask = routes["u9"]
    missing = idx.copy()
    missing[:128] = idx[128:256]
    reject("output sites", lambda: same_sites((missing, mask), routes["mixed_9"]))
    # Preserve the DP4A count in each warp but move its first dot fragment up
    # by one row in column 1 of partition 0.
    shifted = mask.copy().reshape(16, 8, 128)
    shifted[4, [4, 5]] = shifted[4, [5, 4]]
    require(np.all(shifted.sum((1, 2)) == mask.reshape(16, -1).sum(1)), "warp counts")
    reject("DP4A sites", lambda: same_sites((idx, shifted.ravel()), routes["mixed_9"]))
    return routes


def verify(f, seed, routes):
    t, _, ref = f.int_data(seed)
    require(t.shape == (340, 2, 16, 32, 4) and t.dtype == "<u4", "tile ABI")
    require(ref.shape == (340, 128, 64) and ref.dtype == "<i4", "reference ABI")
    require(np.all(t[:, :, 8:, :, 2:] == 0xf5d791e3), "B padding")
    require(2*32*63**2*max(REPEATS) < 2**31, "accumulator bound")
    reject("packed dot mismatch", lambda: panel(t[:2, 0], reverse_b=True))
    result = {n: hashlib.sha256() for n in REPEATS}
    for start in range(0, 340, 20):
        chunk = t[start:start+20]
        products = [panel(chunk[:, i]) for i in (0, 1)]
        gold = ref[start:start+20].reshape(-1, SIZE)
        if start == 0:
            # Swapping complete panels preserves the sum. Check the prefix too.
            first = products[0][0]
            require(np.array_equal(scatter(products[:1], routes["mixed_9"], 1),
                                   first), "panel prefix")
            reject("panel prefix", lambda: require(np.array_equal(
                scatter(products[1:], routes["mixed_9"], 1), first), "panel prefix"))
        for n in REPEATS:
            answer = gold * n
            for label, route in routes.items():
                actual = scatter(products, route, n)
                require(actual.dtype == "<i4" and np.array_equal(actual, answer),
                        f"{label} n={n} output")
            result[n].update(answer.tobytes(order="C"))
    return dict(seed=seed, t_sha256=hashlib.sha256(t.tobytes()).hexdigest(),
                output_sha256={str(n): h.hexdigest() for n, h in result.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", metavar="ROOT", type=Path)
    f = fixtures(parser.parse_args().root)
    routes = plans()
    records = [verify(f, seed, routes) for seed in f.SETS]
    print(json.dumps(dict(cpu_only=True, fixture_sha256=FIXTURE_SHA256,
                          ctas=CTA, threads=THREADS, outputs=CTA*SIZE,
                          routes=list(routes), records=records,
                          negatives_rejected=["wrong_group", "duplicate_fragment", "lane_order",
                                              "reversed_B_words", "swapped_panel_prefix",
                                              "strip_owner", "strip_output_sites",
                                              "strip_dp_sites_same_warp_counts"]),
                     indent=2))


if __name__ == "__main__":
    main()
