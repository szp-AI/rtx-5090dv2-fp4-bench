"""Offline fake-driver checks, no device or vendor library required."""
import ctypes as ct
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import residency as t


def rejects(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError('mutation passed')


class StandIn:
    def __init__(self):
        self.fs = {t.NAME: object()}
        self.times = 0
        self.launches = []
        self.caps = dict(zip(t.KIB, t.CAP))

    def cu(self, name, *args):
        if name == 'cuOccupancyMaxActiveBlocksPerMultiprocessor':
            ptr, fn, threads, size = args
            assert threads == 256 and fn is self.fs[t.NAME]
            ct.cast(ptr, ct.POINTER(ct.c_int))[0] = self.caps[size.value // 1024]
        elif name == 'cuStreamSynchronize':
            pass
        elif name == 'cuEventElapsedTime':
            ct.cast(args[0], ct.POINTER(ct.c_float))[0] = self.elapsed
        else:
            assert name == 'cuLaunchKernel'
            self.launches.append(args[7])

    def run(self, phase, index, side, tag, count):
        self.cu('cuLaunchKernel', self.fs[tag], 1020, 1, 1, 256, 1, 1, 0, 8, 9, None)
        tick = self.times
        self.times += 100_000_000
        # Latency depends on position, direction, input and both previous launches.
        delay = 31_000_000 + 1000 * sum(self.launches[-3:-1]) // 1024
        delay += (len(self.launches) % 10) * 100_000 * (index + side)
        self.cu('cuStreamSynchronize', 8)
        self.elapsed = delay/1_000_000
        ms = ct.c_float()
        self.cu('cuEventElapsedTime', ct.byref(ms), 0, 0)
        return dict(phase=phase, index=index, side=side, tag=tag, count=count,
                    words=t.WORDS, errors=0, boundaries=True, include_start=tick,
                    begin_ns=tick+1, end_ns=tick+delay+1, checked_ns=tick+delay+2,
                    event_ns=round(ms.value*1_000_000), wall_ns=delay)


def anomalous(rows, readings, reason):
    report = t.assess(rows, readings, [0, len(readings)-1])
    assert report['status'] == 'INCONCLUSIVE' and report['evaluable'] is False
    assert report['qualification'] is False and len(report['timing']) == 16
    assert all('TOPS' not in x and 'rate_first_over_second' not in x and 'ns' in x
               for x in report['timing'])
    assert reason in {v['reason'] for v in report['issues']}


def replace_time(row, wall, event):
    ms = ct.c_float(event / 1_000_000).value
    return dict(row, wall_ns=wall, end_ns=row['begin_ns']+wall,
                checked_ns=max(row['checked_ns'], row['begin_ns']+wall+1),
                event_ns=round(ms*1_000_000), raw_event_ms=ms, inner_ns=wall)


def regressions(rows, normal):
    anomalous(rows, [dict(s, delta_mJ=0) for s in normal], 'no_energy_delta')
    anomalous(rows, [normal[0], dict(normal[1], W=0), normal[2]], 'no_interior_power')
    altered = rows[:-1] + [dict(rows[-1], event_ns=rows[-1]['event_ns']//1000)]
    anomalous(altered, normal, 'event_ms_ns')
    altered = rows[:-1] + [dict(rows[-1], inner_ns=rows[-1]['wall_ns']+1)]
    anomalous(altered, normal, 'host_envelope')
    for wall, event, reason in ((1, 1, 'check_full_length_units'),
                                (31000, 31000, 'check_full_length_units'),
                                (22_000_000, 31_000_000, 'clock_envelope'),
                                (31_000_000, 11_000_000, 'clock_envelope')):
        anomalous(rows[:-1]+[replace_time(rows[-1], wall, event)], normal, reason)
    # Events favor 29 KiB. Host times favor 14 KiB. Each event fits its host.
    altered = [replace_time(r, 31_000_000, 30_900_000) if r['shared_bytes']==14336
               else replace_time(r, 32_000_000, 30_000_000) for r in rows]
    anomalous(altered, normal, 'opposed_clock_ratios')
    altered = [replace_time(r, 31_000_000, 30_000_000) if r['shared_bytes']==14336
               else replace_time(r, 38_000_000, 31_000_000) for r in rows]
    anomalous(altered, normal, 'divergent_clock_ratios')
    print('10 inconclusive traces retained, no rates emitted')


def driver_check(root):
    # Exercise R61's real Work.run against a fake memory buffer and fake timer.
    t.checks(root)
    import device as d
    import numpy as np
    from types import SimpleNamespace
    calls = []
    w = object.__new__(d.Work)
    w.np = np
    w.fs = {t.NAME: object()}
    w.arms = {t.NAME: dict(grid=1020, nt=256)}
    w.watch = SimpleNamespace(t0=d.clock(), guard=lambda: None)
    w.out, w.host = d.U(0), np.empty(d.STRIDE, 'u1')
    w.gold = [np.zeros(t.WORDS, '<u4')]
    w.ins = [[[d.U(0), d.U(0), d.U(0), d.J(1)]]]
    w.stream = w.start = w.stop = None

    def fake(name, *args):
        if name == 'cuEventElapsedTime':
            ct.cast(args[0], ct.POINTER(d.F))[0] = 1.25
        elif name == 'cuMemcpyDtoH_v2':
            w.host.fill(0x96)
            w.host[d.PAD:-d.PAD] = 0
        elif name == 'cuLaunchKernel':
            calls.append(args[7])
        else:
            assert name in ('cuMemsetD8Async', 'cuStreamSynchronize', 'cuEventRecord')

    w.cu = fake
    for entry in list(t.schedule())[:3]:
        assert t.one(w, entry)['errors'] == 0
        assert w.cu is fake
    assert calls == [0, 14336, 29696]
    print('R61 Work.run dispatch and guarded readback checked with a fake driver')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('tests require assertions')
    w = StandIn()
    plan = list(t.schedule())
    assert t.query(w) == [6, 6, 3]
    w.caps[29] = 4
    rejects(lambda: t.query(w))
    assert t.audit(plan) == 512
    rejects(lambda: t.audit(plan[:-1]))
    with patch.object(t, 'clock', side_effect=[0, 30_000_000]*len(plan)):
        rows = [t.one(w, item) for item in plan]
    assert w.launches == [r[-1] * 1024 for r in plan]
    readings = [dict(delta_mJ=i*30_000, W=300) for i in range(3)]
    report = t.assess(rows, readings, [0, 2])
    assert report['status'] == 'SCREEN_ONLY' and report['evaluable'] and not report['qualification']
    scores = report['timing']
    assert len(scores) == 16 and all(x['rate_first_over_second'] == 1 for x in scores)
    rejects(lambda: t.check_rows(rows[:-1]))
    for k, v in dict(index=9, side=9, pair=9, rotation=9, position=9, boundaries=False,
                     shared_bytes=42, errors=1, words=0, wall_ns=True, tag='q0').items():
        rejects(lambda: t.check_rows(rows[:-1] + [dict(rows[-1], **{k: v})]))
    print('646 simulated launches, 512 scored, 16 equal-time ratios, 14 rejected cases')
    regressions(rows, readings)
    if len(sys.argv) == 2:
        driver_check(Path(sys.argv[1]).resolve())
