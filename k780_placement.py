"""Move exactly the same extra scalar work. No clock control or power writes."""
from itertools import permutations
import ctypes as C
import random
import time
import numpy as np
import k780_recovery as r
from k780_recovery import N, NT, check, d, h


class Placement(r.Bench):
    place = None

    def __init__(self, *args):
        super().__init__(*args)
        es = args[1]
        self.alloc(es, 'scalar', (N, 4), np.uint32)
        self.alloc(es, 'stamps', (N, h.SAMPLES, 2), np.uint64)

    def timed(self, mode, gap, argv, av):
        if self.place is None:
            return super().timed(mode, gap, argv, av)
        check(mode == 'watch16' and gap == -1, 'fixed run')
        self.begin(['scalar', 'stamps'])
        count = self.count
        args = [self.buffers['scalar'][1], self.buffers['stamps'][1], self.maskdev]
        args += [d.u32(k) for k in (0, count, count, h.A, h.B, 0x22222222, 0x3c003c00, 0x44444444, 0x38383838)]
        args += [C.c_float(1), d.u32(0)]
        extra = (d.ptr * len(args))(*(C.addressof(k) for k in args))
        w = self.loops[mode]
        stream = self.dev.stream
        ops = [(self.f, 65536, argv), (w.func, w.sh, self.data.argv)]
        ops.insert(self.place, (self.f, 65536, extra))
        self.c('cuEventRecord', self.events[0], stream)
        for j, (func, sh, params) in enumerate(ops):
            self.c('cuLaunchKernel', func, N, 1, 1, NT, 1, 1, sh, stream, params, None)
            self.c('cuEventRecord', self.events[j+1], stream)
        self.c('cuEventSynchronize', self.events[3])
        spans = [self.elapsed(i, i+1) for i in range(3)]
        work = spans.pop(self.place)
        return [spans[0], work, spans[1], self.elapsed(0, 3)]

    def trial(self, tag, n, count, place, seed, inv):
        self.count, self.place = count, place
        q = self.one(tag, n, -1, seed, inv, short=True)
        self.place = None
        self.fetch(['scalar', 'stamps'])
        ctrl = self.buffers['scalar'][3]
        m = r.mask_for(seed) ^ inv
        v = self.buffers['stamps'][3]
        ids = (v[:, :2, 1] >> 32).astype(np.int64)
        check(np.all(v[:, 2:] == 0x9797979797979797), 'unused')
        check(np.all(ids[:, 0] == ids[:, 1]) and set(ids[:, 0]) == set(range(N)), 'IDs')
        check(np.all(ctrl[:, 0] == NT) and np.all(ctrl[:, 1] == count) and
              np.all(ctrl[:, 3] == ids[:, 0]) and np.all(ctrl[:, 2] == m[ids[:, 0]]), 'all scalar lanes')
        a = self.buffers['prior'][3][:, :2, 0].astype(np.int64)
        k = self.buffers['marks'][3][:, :, 0].astype(np.int64)
        times = v[:, :2, 0].astype(np.int64)
        check((times[:, 1] > times[:, 0]).all(), 'scalar time')
        lo, hi = times.min(), times.max()
        check((hi <= a.min(), a.max() <= lo and hi <= k.min(), k.max() <= lo)[place], 'order')
        q.update(place=place, count=count, extra_lanes=int(ctrl[:, 0].sum()),
                 extra_bounds=[int(lo - a.min()), int(hi - a.min())])
        return q


def plan():
    rng = random.Random(593127)
    jobs = [(n, tag, count, order) for n in (50, 52, 53) for tag in ('int8', 'fp4')
            for count in (4, 7, 10) for order in permutations(range(3))]
    rng.shuffle(jobs)
    rows = []
    for n, tag, count, order in jobs:
        seed = rng.randrange(1, 2**31)
        first = rng.randrange(2)
        for inv in (first, first ^ 1):
            for place in (order if inv == first else order[::-1]):
                rows.append((tag, n, count, place, seed, inv))
    return rows


def run(b, result, path, folder):
    check(folder is None, 'default frequency only')
    result.update(short=True, negative_and_positive=r.validate(b), stages=[])
    print('PASS preflight', flush=True)
    for side in (0, 1):
        s = dict(mhz=0, side=side, pure=r.pure(b, side), rows=[])
        for trial in plan()[::1 if not side else -1]:
            time.sleep(.004)
            s['rows'].append(b.trial(*trial))
        result['stages'].append(s)
        print('side', side, len(s['rows']), flush=True)


if __name__ == '__main__':
    cfg = r.parse(__doc__)
    check(cfg.controller is None, 'no clock controller')
    r.launch(cfg, r.prepare(cfg), Placement, run)
