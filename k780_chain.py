"""Out-of-sample: same amount of work, independent masks, no K780 instrumentation.
Compare three issue orders and two batch sizes. One event pair per batch.
"""
import ctypes as C
from itertools import permutations
import random
import time
import numpy as np
import k780_recovery as r
from k780_recovery import N, NT, check, d, h

BATCH = 12
PAD = 64


def plan():
    rng = random.Random(752409)
    jobs = [(n, tag, depth, order) for n in (50, 52, 53) for tag in ('int8', 'fp4')
            for depth in (1, BATCH) for order in permutations(range(3))]
    rng.shuffle(jobs)
    out = []
    for n, tag, depth, order in jobs:
        seed, first = rng.randrange(1, 2**31), rng.randrange(2)
        for inv in (first, first ^ 1):
            for place in (order if first == inv else order[::-1]):
                out.append((n, tag, depth, seed, inv, place))
    return out


class Stream(r.Bench):
    def __init__(self, *args):
        super().__init__(*args)
        es = args[1]
        self.alloc(es, 'out', (BATCH, self.expected.size + 2*PAD), np.uint32)
        self.alloc(es, 'ctl', (BATCH, 2, N, 4), np.uint32)
        self.alloc(es, 'ts', (BATCH, 2, N, h.SAMPLES, 2), np.uint64)

    def trial(self, n, tag, depth, seed, inv, place):
        check(time.monotonic() < self.deadline, 'session timeout')
        mask = r.mask_for(seed) ^ inv
        self.c('cuMemcpyHtoD_v2', self.maskdev, d.ptr(mask.ctypes.data), C.c_size_t(mask.nbytes))
        keys = ('out', 'ctl', 'ts')
        self.begin(keys)
        w = self.loops['upstream']
        refs, work = [], []
        for i in range(depth):
            p = d.Params.from_buffer_copy(self.data.p)
            p.count = 0
            p.ids = self.buffers['out'][1].value + i*self.buffers['out'][3].strides[0] + 4*PAD
            refs.append(p)
            params = (d.ptr*1)(C.addressof(p))
            chain = []
            for j, (op, ctrl, steps) in enumerate(((h.MODES.index(tag), 10, n), (0, 7, 7))):
                a = [d.u64(self.buffers[k][1].value + (2*i+j)*self.buffers[k][3].strides[1])
                     for k in ('ctl', 'ts')] + [self.maskdev]
                a += [d.u32(z) for z in (op, ctrl, steps, h.A, h.B, 0x22222222, 0x3c003c00,
                                          0x44444444, 0x38383838)]
                a += [C.c_float(1), d.u32(0)]
                refs.append(a)
                chain.append((self.f, 65536, (d.ptr * len(a))(*(C.addressof(z) for z in a))))
            s = chain.pop()
            chain.append((w.func, w.sh, params))
            chain.insert(place, s)
            work.extend(chain)
        stream = self.dev.stream
        self.c('cuEventRecord', self.events[0], stream)
        for f, sh, args in work:
            self.c('cuLaunchKernel', f, N, 1, 1, NT, 1, 1, sh, stream, args, None)
        self.c('cuEventRecord', self.events[1], stream)
        self.c('cuEventSynchronize', self.events[1])
        ns = self.elapsed(0, 1)
        meter = self.meter.sample()
        self.fetch(keys)
        out = self.buffers['out'][3]
        check(np.all(out[:depth, PAD:-PAD] == self.expected.reshape(-1)), 'full traces')
        check(np.all(out[:, :PAD] == 0x97979797) and np.all(out[:, -PAD:] == 0x97979797)
              and np.all(out[depth:] == 0x97979797), 'output boundary')
        a = self.buffers['ts'][3][:depth]
        c = self.buffers['ctl'][3][:depth]
        ids = (a[:, :, :, :2, 1] >> 32).astype(np.int64)
        sm = ids[:, :, :, 0]
        check(np.all(ids[:, :, :, 1] == sm) and np.all(np.sort(sm) == np.arange(N)), 'SMs')
        check(np.all(a[:, :, :, 2:] == 0x9797979797979797), 'unused slots')
        check(np.all(c[:, :, :, 3] == sm) and np.all(c[:, :, :, 2] == mask[sm]) and
              np.all(c[:, :, :, 0] == NT), 'lanes')
        check(np.all(c[:, 0, :, 1] == np.where(mask[sm[:, 0]], n, 10))
              and np.all(c[:, 1, :, 1] == 7), 'work')
        stamps = a[:, :, :, :2, 0].astype(np.int64)
        check(np.all(stamps[:, :, :, 1] > stamps[:, :, :, 0]), 'timestamps')
        bounds = np.stack((stamps[:, :, :, 0].min(2), stamps[:, :, :, 1].max(2)), 2)
        if place == 0:
            bounds = bounds[:, ::-1]
        check(np.diff(bounds.reshape(-1)).min() > 0 and ns > 0, 'issue order')
        return dict(tag=tag, n=n, depth=depth, mask=seed, inv=inv, place=place, ns=ns,
                    bounds=(bounds - bounds.min()).reshape(-1, 4).tolist(), lanes=int(c[:, :, :, 0].sum()),
                    words=depth*self.expected.size, **meter)


def run(b, result, path, folder):
    check(folder is None, 'default only')
    result.update(negative_and_positive=r.validate(b), stages=[])
    print('PASS preflight', flush=True)
    for side in (0, 1):
        s = dict(side=side, rows=[])
        for trial in plan()[::1 if not side else -1]:
            time.sleep(.004)
            s['rows'].append(b.trial(*trial))
        result['stages'].append(s)
        print('side', side, len(s['rows']), flush=True)


if __name__ == '__main__':
    cfg = r.parse(__doc__)
    check(cfg.controller is None, 'no clock controller')
    r.launch(cfg, r.prepare(cfg), Stream, run)
