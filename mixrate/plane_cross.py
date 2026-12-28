"""CPU check of exact binary16 boundaries for the two K64 halves of R61.

python -I -B plane_cross.py RELEASE REF
RELEASE contains r61/host.json. REF contains the three pinned R36 sources.
All dot products come from the K128 words in plane zero. No K64 decoding
routine or precomputed half sums from the reference enter this calculation.

One pair is one logical K128. Signed x and y count quarters before the
common scale product. A reported intermediate value is units / denominator.
This tests representability at instruction boundaries, not device arithmetic.
"""
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from types import ModuleType

for name in ('OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'OMP_NUM_THREADS',
             'NUMEXPR_NUM_THREADS', 'BLIS_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS'):
    os.environ[name] = '1'
import numpy as np


HOST = 'acccc7ec4e0138df66bd15c7cb79af348130e6718c49d2d26a4e075f40afbd96'
PINS = {
    'reference36': '025f7ae0bf4731f20b3be6854accb7b57f27d765cb06418ecb8ca79951fc99aa',
    'wire36': '3e4d7b0ad936070fe5c697ab0f47aaeb1e165197b48ef935a3c9f64369701467',
    'q36': 'af748fd4aa089d21dee638244da8837be6bf91ae4ac09e6ee4cf8f9f49e73978',
}
SHAPE = (510, 128, 64)
E2M1 = np.array([0,1,2,3,4,6,8,12,0,-1,-2,-3,-4,-6,-8,-12], dtype='i2')


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def pinned(path, digest):
    data = path.read_bytes()
    need(sha256(data).hexdigest() == digest, 'fixture digest: '+path.name)
    return data


def generators(folder):
    # Execute only the checked source bytes, independent of local bytecode.
    for name, digest in PINS.items():
        path = folder/(name+'.py')
        code = pinned(path, digest)
        mod = sys.modules[name] = ModuleType(name)
        mod.__file__ = str(path)
        exec(compile(code, path.name, 'exec'), vars(mod))
    return sys.modules['q36']


def halves(packed, desc):
    need(packed.dtype == desc.dtype == '<u4' and packed.shape == (510,3,16,32,4)
         and desc.shape == (510,9), 'physical input')
    mask = desc[:,:8] & 15
    need(np.array_equal(mask*0x11111111, desc[:,:8]) and
         np.all((mask & 3) < (mask >> 2)), 'ordered pairs')
    # For each compressed group of four, retain the even and odd members
    # of each selected pair. The split falls between original K=63 and K=64.
    r, u = np.ogrid[:128, :64]
    c, k = np.ogrid[:64, :128]
    dots = np.empty((2, *SHAPE), dtype='i2')
    for i in range(0, 510, 15):
        sl = slice(i, i+15)
        words = packed[sl,0]
        a = words[:, r//16, 4*(r%8)+(u//8)%4, 2*(u//32)+(r//8)%2]
        b = words[:, 8+c//8, 4*(c%8)+(k//8)%4, k//32]
        av = E2M1[(a >> (4*(u%8))) & 15].reshape(15,8,16,64)
        bv = E2M1[(b >> (4*(k%8))) & 15]
        pair = (mask[sl,:,None] >> (2*((u//2)%2))) & 3
        pos = 8*(u//4) + 2*pair + u%2
        need(np.all(pos[:,:,31] < 64) and np.all(pos[:,:,32] >= 64), 'K split')
        selected = np.take_along_axis(bv[:,None], pos[:,:,None,:], axis=3)
        for half in range(2):
            s = slice(32*half, 32*(half+1))
            # 32 products, each at most 12*12 quarter units. int16 suffices.
            result = av[...,s] @ selected[...,s].swapaxes(-1,-2)
            dots[half,sl] = result.reshape(15,128,64)
    return dots


def scan(x, y, den, pairs):
    # Every intermediate is an integer divided by 4 or 16. Below 65504,
    # in this scale range, only the 11 significant bits can limit exactness.
    bound = pairs*(np.abs(x).astype('i4') + np.abs(y))
    need(bound.max() <= 65504, 'bound outside exactness test')
    loc = np.flatnonzero(bound > 2048)
    a, b = x.ravel()[loc].astype('i4'), y.ravel()[loc].astype('i4')
    bad = np.array([bool(v & ((1 << max(0, v.bit_length()-11))-1))
                    for v in range(int(bound.max())+1)])

    def point(i, step, units):
        word = int(loc[i])
        panel, rc = divmod(word, 8192)
        return dict(step=step, word=word, panel=panel, row=rc//64, column=rc%64,
                    x=int(a[i]), y=int(b[i]), units=int(units[i]), denominator=int(den[panel]))

    def check(first_addend):
        first = first_word = None
        failed = np.zeros(len(loc), dtype=bool)
        steps = 0
        for j in range(pairs):
            base = j*(a+b)
            for step, units in ((2*j+1, base+first_addend), (2*j+2, base+a+b)):
                miss = bad[np.abs(units)]
                if not miss.any():
                    continue
                steps += int(miss.sum())
                failed |= miss
                i = int(miss.argmax())
                if first is None:
                    first = point(i, step, units)
                if first_word is None or loc[i] < first_word['word']:
                    first_word = point(i, step, units)
        return dict(bad_words=int(failed.sum()), bad_steps=steps, first=first,
                    first_word=first_word), failed

    xy, f = check(a)
    yx, g = check(b)
    return dict(pairs=pairs, xy=xy, yx=yx, both=int((f & g).sum()),
                xy_only=int((f & ~g).sum()), yx_only=int((g & ~f).sum()))


def independent(x, y, den, n, gold):
    """Separate accumulators. Every prefix is j*x or j*y in integer units."""
    width = 2 if n == 1 else 32
    groups, remainder = divmod(2*n, width)
    need(not remainder, 'incomplete independent group')
    peaks = [int(np.abs(v).max())*width for v in (x,y)]
    # In the layout probe the first term fits 11 bits. Doubling it gives
    # an even integer through 4096, exact at binary16 spacing two. In a
    # full run all 32 prefix magnitudes are at most 2048. The shared
    # division by 4 or 16 introduces no range problem for either case.
    if n == 1:
        need(max(peaks) <= 4096 and all(v % 2 == 0 for v in peaks), 'layout half prefixes')
    else:
        need(max(peaks) <= 2048, 'full half prefixes')
    need(groups*sum(peaks) <= 2**24, 'FP32 combine bound')
    scale = (width/den).astype('<f4')[:,None,None]
    total = np.zeros(SHAPE, '<f4')
    bad = []
    for panel in (x, y):
        exact = panel*scale
        restored = exact.astype('<f2').astype('<f4')
        bad.append(int(np.count_nonzero(restored.view('<u4') != exact.view('<u4'))))
        total += restored
    # The bound above guarantees repeated FP32 summation is exact. Check
    # the algebraic result once here, without claiming any measured work.
    total *= groups
    errors = int(np.count_nonzero(total.view('<u4') != gold.view('<u4')))
    need(not any(bad) and errors == 0, 'separate plane merge')
    return dict(steps_per_plane=width, groups=groups, peak_abs_units=peaks,
                plane_bad_words=bad, merged_bad_words=errors)


def case(q, j, seed, record):
    n = 32768 if j else 1
    (packed, desc), gold = q.ref.witness(seed,n) if j else q.probe(seed)
    need(record['rounds'] == n and record['words'] == gold.size and gold.shape == SHAPE
         and record['input_sha256'] == [sha256(v).hexdigest() for v in (packed, desc)]
         and record['output_sha256'] == sha256(gold).hexdigest(), 'R61 hashes')
    x, y = halves(packed, desc)
    need(np.isin(desc[:,8], [0x7e7e7e7e,0x7f7f7f7f]).all(), 'scale')
    den = np.where(desc[:,8] == 0x7e7e7e7e, 16, 4)
    answer = (x+y).astype('<f4') * (2*n/den).astype('<f4')[:,None,None]
    need(np.array_equal(answer.view('<u4'), gold.view('<u4')), 'two halves vs reference')
    width = 16 if j else 1
    good = scan(x, y, den, width)
    need(good['xy']['bad_words'] == good['yx']['bad_words'] == 0, 'short group')
    return dict(index=j, words=gold.size, short=good, double=scan(x, y, den, 2*width),
                independent=independent(x, y, den, n, gold))


def main():
    if len(sys.argv) != 3 or not sys.flags.isolated or not sys.dont_write_bytecode:
        raise SystemExit('usage: python -I -B plane_cross.py RELEASE REF')
    data = json.loads(pinned(Path(sys.argv[1])/'r61/host.json', HOST))['inputs']
    q = generators(Path(sys.argv[2]))
    rows = [case(q, i, int(seed), rec) for i, (seed, rec) in
            enumerate(zip(data['seeds'], data['samples'], strict=True))]
    need(len(rows) == 9, 'sample count')
    print(json.dumps(rows, separators=(',', ':')))


if __name__ == '__main__':
    main()
