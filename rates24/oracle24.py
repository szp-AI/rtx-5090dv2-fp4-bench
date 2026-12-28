"""CPU-only 24-fragment sparse FP4 route and full-word comparison.

python -I -B oracle24.py ROOT REF [--check SUMMARY.json]
ROOT contains r60 and r61. REF contains the three pinned R36 sources.
No CUDA code is loaded. Only aggregate results and hashes go to stdout.
"""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from types import ModuleType

for key in ('OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'OMP_NUM_THREADS',
            'NUMEXPR_NUM_THREADS', 'BLIS_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS'):
    os.environ[key] = '1'
import numpy as np

PINS = {
    'reference36': '025f7ae0bf4731f20b3be6854accb7b57f27d765cb06418ecb8ca79951fc99aa',
    'wire36': '3e4d7b0ad936070fe5c697ab0f47aaeb1e165197b48ef935a3c9f64369701467',
    'q36': 'af748fd4aa089d21dee638244da8837be6bf91ae4ac09e6ee4cf8f9f49e73978',
    'bits': '2b3577623fe7b1ce78a65e19be9be219a08fbf800e587101c2d9e58afbc5ca67',
}
HOST = 'acccc7ec4e0138df66bd15c7cb79af348130e6718c49d2d26a4e075f40afbd96'
WORDS = 510 * 128 * 64
OPS = WORDS * 128 * 2 * 65536
LOW, HIGH = 0x7e7e7e7e, 0x7f7f7f7f
VALUES = np.array([0, 1, 2, 3, 4, 6, 8, 12, 0, -1, -2, -3, -4, -6, -8, -12], dtype='i2')


def need(ok, why):
    if not ok:
        raise ValueError(why)


def pinned(path, digest):
    raw = path.read_bytes()
    need(not path.is_symlink() and sha256(raw).hexdigest() == digest, 'reference digest')
    return raw


def helpers(root, ref):
    # Execute only the verified bytes. No search path changes or device imports.
    source = {k: pinned((root/'r60' if k == 'bits' else ref)/(k+'.py'), h)
              for k, h in PINS.items()}
    name = '_cpu24_pinned'
    need(name not in sys.modules, 'reference module conflict')
    pkg = ModuleType(name)
    pkg.__path__ = []
    sys.modules[name] = pkg
    try:
        for k, raw in source.items():
            mod = ModuleType(name + '.' + k)
            mod.__package__ = name
            mod.__file__ = k + '.py'
            setattr(pkg, k, mod)
            sys.modules[mod.__name__] = mod
            exec(compile(raw, mod.__file__, 'exec'), vars(mod))
        return pkg.bits, pkg.q36
    finally:
        for k in source:
            sys.modules.pop(name + '.' + k, None)
        sys.modules.pop(name)


def route(mode):
    """Generate reads by warp, derive writes independently by inverting each output."""
    need(mode in ('split', 'even'), 'route')
    w, j = np.indices((8, 24))
    large = (mode == 'split') & (j < 16)
    p = np.where(large, w // 4, 2 if mode == 'split' else j // 8)
    r = np.where(large, 4 * ((w % 4) // 2) + j // 4, 2 * (w // 2) + (j % 8) // 4)
    c = 4 * (w % 2) + j % 4
    p, r, c = (v.ravel() for v in (p, r, c))
    need(np.array_equal(np.sort(64*p + 8*r + c), np.arange(192)), 'fragment coverage')

    # Given the dense result, determine its group-local warp, fragment,
    # lane and accumulator. The two four-by-four panel quadrants use
    # different warp ranges. All two-by-four blocks use warp 2*(r//2)+c//4.
    panel, y, x = np.indices((3, 128, 64))
    fr, fc = y // 16, x // 8
    block = 2 * (fr // 2) + fc // 4
    small = 4 * (fr % 2) + fc % 4
    if mode == 'split':
        owner = np.where(panel < 2, 4*panel + 2*(fr//4) + fc//4, block)
        piece = np.where(panel < 2, 4*(fr % 4) + fc % 4, 16 + small)
    else:
        owner, piece = block, 8 * panel + small
    f = 24 * owner + piece
    need(np.array_equal(p[f], panel) and np.array_equal(r[f], fr) and
         np.array_equal(c[f], fc), 'operand selection')
    lane = 4*(y % 8) + (x % 8)//2
    h = 2*((y//8) % 2) + x % 2
    reg = 4*(32*f + lane) + h
    need(np.array_equal(np.sort(reg.ravel()), np.arange(3*8192)), 'register ownership')
    # Inverse gather for one group from dots shaped [192, 16, 8].
    local_y = lane // 4 + 8 * (h // 2)
    local_x = 2 * (lane % 4) + h % 2
    source = 128*f + 8*local_y + local_x
    need(np.array_equal(np.sort(source.ravel()), np.arange(3*8192)), 'output ownership')
    need(170*8*24*128 == WORDS and OPS == 70_093_866_270_720, 'logical volume')
    return p, r, c, source.ravel()


def verify(bits, routes, raw, meta, gold, n, mixed):
    need(n in (1, 32768) and gold.shape == (510, 128, 64) and gold.dtype == '<f4',
         'reference shape')
    need(not (gold.view('<u4') == 0x96969696).any(), 'poison collision')
    faults = {mode: np.zeros((3, 3), dtype='i8') for mode in routes}
    # Ten disjoint groups at a time. Keep the packed 3*group+panel address
    # and output address independent. Repeat the integer dot for each route.
    for g in range(0, 170, 10):
        slab = slice(3*g, 3*(g+10))
        left, right = bits.decode(raw[slab], meta[slab])
        a = VALUES[left]
        b = VALUES[right.reshape(30, 8, 8, 8, 64)]
        need(int(abs(a).max()) * int(abs(b).max()) * 64 * (2*n) < 2**24,
             'FP32 integer bound')
        scale = np.where(meta[slab, 8] == LOW, n/8, n/2).astype('<f4')
        for mode, (p, r, c, source) in routes.items():
            tile = 3*np.arange(10)[:, None] + p
            dot = np.einsum('gfik,gfjk->gfij', a[tile, r], b[tile, r, c],
                            dtype='i4', optimize=False)
            result = dot.astype('<f4') * scale[tile, None, None]
            dense = result.reshape(10, -1)[:, source].reshape(30, 128, 64)
            need(np.array_equal(dense.view('<u4'), gold[slab].view('<u4')), mode + ' output')
            if mixed:
                # Entry [target, wrong] substitutes only that scale word.
                for target in range(3):
                    keep = p == target
                    for wrong in range(3):
                        if target == wrong:
                            continue
                        bad = dot[:, keep].astype('<f4') * scale[wrong::3, None, None, None]
                        faults[mode][target, wrong] += np.count_nonzero(
                            bad.view('<u4') != result[:, keep].view('<u4'))
    if mixed:
        for counts in faults.values():
            need(np.count_nonzero(counts) == 6 and not np.trace(counts), 'scale substitution')
        need(np.array_equal(faults['split'], faults['even']), 'fault accounting')
        return faults['split'].tolist()


def controls(root, ref, *, keep=True):
    """Return (report, buffers). Replace 0 and 1 only in the returned probe set."""
    root, ref = Path(root), Path(ref)
    host = json.loads(pinned(root/'r61/host.json', HOST))
    bits, q = helpers(root, ref)
    inputs = host['inputs']
    need(host['device_run'] is False and len(inputs['samples']) == len(inputs['seeds']) == 9,
         'R61 selection')
    routes = {name: route(name) for name in ('split', 'even')}
    reports, probes, buffers = [], [], []
    for i, (seed, sample) in enumerate(zip(inputs['seeds'], inputs['samples'], strict=True)):
        n = 32768 if i else 1
        (raw, meta), gold = q.ref.witness(int(seed), n) if i else q.probe(int(seed))
        need(dict(input_sha256=[bits.sha(raw), bits.sha(meta)], output_sha256=bits.sha(gold),
                  rounds=n, words=WORDS, errors=0) == sample, 'R61 fixture')
        verify(bits, routes, raw, meta, gold, n, False)
        reports.append(dict(index=i, rounds=n, words=WORDS, output=bits.sha(gold)))
        if i < 2:
            meta = meta.copy()
            # Rotate the odd panel so every ordered pair of different
            # panels is exercised at both probe lengths.
            meta[:, 8] = LOW if not i else HIGH
            group = np.arange(170)
            meta[3*group + (group+i) % 3, 8] = HIGH if not i else LOW
            gold = np.concatenate([bits.one(raw[s:s+30], meta[s:s+30], n)
                                   for s in range(0, 510, 30)])
            bad = verify(bits, routes, raw, meta, gold, n, True)
            probes.append(dict(index=i, rounds=n, words=WORDS, raw=bits.sha(raw),
                               meta=bits.sha(meta), golden=bits.sha(gold),
                               wrong_scale_words_by_target_source=bad))
        if keep:
            for x in (raw, meta, gold):
                x.flags.writeable = False
            buffers.append(((raw, meta), gold, n))
    report = dict(device_run=False, routes=list(routes), warps=1360, fragments_per_warp=24,
                  full_logical_ops=OPS, words_per_launch=WORDS, r61=reports, probes=probes,
                  r61_words_per_route=9*WORDS, mixed_words_per_route=2*WORDS,
                  device_result=None)
    return report, buffers


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root', type=Path)
    cli.add_argument('reference', type=Path)
    cli.add_argument('--check', type=Path)
    args = cli.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode, 'use python -I -B')
    result, _ = controls(args.root, args.reference, keep=False)
    if args.check:
        need(json.loads(args.check.read_bytes()) == result, 'summary mismatch')
    print(json.dumps(result, sort_keys=True, separators=(',', ':')))
