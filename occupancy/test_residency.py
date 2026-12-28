"""Offline fake-driver checks, no device or vendor library required."""
import ctypes as ct
import json
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import residency as t


def rejects(fn, reason=None):
    try:
        fn()
    except ValueError as exc:
        if reason is not None and str(exc) != reason:
            raise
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


def nested_checks(rows, readings):
    # Keep just one 32-vs-32 comparison affected. Pooling both inputs and
    # directions would dilute the discrepancy to less than ten percent.
    def modify(r, outer, inner):
        selected = (r['phase'], r['index'], r['side'], r['pair'], r['shared_bytes'])
        if selected != ('score', 3, 0, 0, 29*1024):
            outer, inner = 31, 30
        ns = outer*1_000_000
        return dict(replace_time(r, ns, ns), inner_ns=inner*1_000_000)

    delayed = [modify(r, 39, 30) for r in rows]
    anomalous(delayed, readings, 'divergent_inner_ratios')
    issues = t.assess(delayed, readings, [0, 2])['issues']
    assert len(issues) == 1
    assert (issues[0]['index'], issues[0]['side'], issues[0]['pair']) == (3, 0, 0)
    assert issues[0]['inner_ns'] == [32*30_000_000]*2
    # The very same outer times are usable when the inner interval tracks them.
    tracked = [modify(r, 39, 38) for r in rows]
    report = t.assess(tracked, readings, [0, 2])
    assert report['status'] == 'SCREEN_ONLY'
    assert sum(x['rate_first_over_second'] == 39/31 for x in report['timing']) == 2
    # A common fixed offset has no ratio effect. Keep the original boundaries.
    assert t.disagreement(30, 33, 29, 29) == 'divergent'
    assert t.disagreement(30000, 32999, 29000, 29000) is None
    assert t.disagreement(1001, 1010, 1001, 1000) == 'opposed'
    assert t.disagreement(1001, 1009, 1001, 1000) is None
    for entry, reject in ((99_999_999_999, False), (100_000_000_000, True)):
        shifted = dict(rows[-1])
        offset = entry - shifted['include_start']
        for key in ('include_start', 'begin_ns', 'end_ns', 'checked_ns'):
            shifted[key] += offset
        case = rows[:-1]+[shifted]
        if reject:
            rejects(lambda: t.check_rows(case), 'trial ceiling')
        else:
            t.check_rows(case)
    print('Nested timing, matched positive control and exact entry boundary checked')
    return delayed, tracked


def simulated_record(plan, rows):
    """In-memory test data only. Exercise R61 meter and checkpoint replay."""
    doc = dict(**t.header(plan), complete=True, rows=[], simulation=True, device_capacity={t.NAME: 6},
               capacity_blocks=list(t.CAP), seen=True, final_check=True, after_release=True,
               samples=[], checkpoints=[], rechecks=[])
    tick = 0
    last = -1_000_000_000

    def guard(force=False):
        nonlocal tick, last
        tick += 1000
        sample = force or tick-last >= 205_000_000
        j = len(doc['samples'])
        doc['checkpoints'].append([tick, j if sample else -1])
        if not sample:
            return
        watts = 40 if j < 12 else 355
        energy = (doc['samples'][-1]['delta_mJ'] + (tick-last)*watts//1_000_000) if j else 0
        last = tick
        doc['samples'].append(dict(W=watts, limit=400., enforced=400., C=49,
            util=2 if j < 12 else 99, clock=2850, flags=4, external=1., compute=0.,
            new_mixed=0, retry_bad=0, start_ns=tick, e0_ns=tick+100, e1_ns=tick+120,
            sample_ns=tick+2000, delta_mJ=energy))
        tick += 2000

    for _ in range(12):
        tick += 1_000_000_000
        guard(True)
    guard(True)
    for r in rows:
        tick += 100
        start = tick
        guard()
        begin = tick+1000
        end = tick = begin+r['wall_ns']
        guard()
        tick += 3_000_000
        doc['rows'].append(dict(r, include_start=start, begin_ns=begin, end_ns=end,
                                checked_ns=tick))
    guard(True)
    guard(True)
    doc['end_ns'] = tick+5000
    return doc


def replay_checks(plan, delayed, tracked):
    for rows, expected in ((delayed, 'INCONCLUSIVE'), (tracked, 'SCREEN_ONLY')):
        doc = simulated_record(plan, rows)
        rejects(lambda: t.verify(plan, doc), 'simulation marker')
        doc['assessment'] = t.verify(plan, doc, simulation=True)
        result = t.verify(plan, json.loads(json.dumps(doc, allow_nan=False)), simulation=True)
        assert result['simulation'] is True
        assert result['status'] == expected and result['qualification'] is False
        assert result['coverage']['checkpoints'] == 13+2*646+2
        assert result['coverage']['active']['score'] > 0
        assert all(('TOPS' in x) == ('rate_first_over_second' in x) == (expected == 'SCREEN_ONLY')
                   for x in result['timing'])
    late = [dict(replace_time(r, 140_000_000, 140_000_000), inner_ns=139_850_000)
            for r in tracked]
    doc = simulated_record(plan, late)
    assert doc['end_ns'] < 120_000_000_000
    assert sum(r['include_start'] >= 100_000_000_000 for r in doc['rows']) == 30
    rejects(lambda: t.verify(plan, doc, simulation=True), 'trial ceiling')
    print('R61 replay checked in memory, 1307 checkpoints, 30 late entries rejected')


def driver_check(root, delayed, tracked):
    # Exercise R61's real Work.run against a fake memory buffer and fake timer.
    plan = t.checks(root)
    replay_checks(plan, delayed, tracked)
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
    with patch.object(d, 'clock', return_value=w.watch.t0+100_000_000_000):
        rejects(lambda: t.one(w, list(t.schedule())[0]), 'trial ceiling')
    assert calls == [0, 14336, 29696] and w.cu is fake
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
    delayed, tracked = nested_checks(rows, readings)
    if len(sys.argv) == 2:
        driver_check(Path(sys.argv[1]).resolve(), delayed, tracked)
