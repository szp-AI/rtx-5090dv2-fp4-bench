"""Offline bounds for the four public R38 Or4 versus q0 windows.

Assumptions:
  * Every completed 4-launch batch does 4 equal units of logical sparse work
    inside its recorded host bracket. No work is counted in gaps. All board
    energy, including idle gaps between batches, remains in the numerator.
  * The two NVML energy samples track cumulative board energy at their call
    times minus a common fixed lag. Each time is expanded by one full call
    duration on EACH side, even though the recorded time is a midpoint.
  * The interval may start in the gap after the last warm-up but must not reach
    any warm-up work or extend beyond the last recorded timed batch. No partial
    batch is claimed as fully executed. No power interpolation or subtraction.

These are alignment bounds conditional on the reported counter values. They
do not bound sensor bias, filtering, a varying lag, or unobserved system load.
The reported clock average is a mean of samples, not a cycle integral. Event
times are per batch. The per-launch figures are averages. Readback follows
the timed window. Neither a sustained result nor a hardware limit is implied.
"""
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
import argparse
import gzip
import json

TAGS = ('q0', 'Or4x1s0O1')
LAGS = (0, 25, 50, 100, 200, 500, 1000)
ROOT = Path(__file__).resolve().parent.parent / 'r38'
OPS = 70_093_866_270_720
WORDS = 4_177_920
MS = 1_000_000
PINS = {
    (0, TAGS[0]): 'b0ebec1e48f518ef794b3e9cb09ab1f352039b13d61130768015628f29c55b34',
    (0, TAGS[1]): 'c06d89558e81fdb78cc2188b4118e1be496a7ce9861d4128cd7506b45e9851a2',
    (1, TAGS[1]): '8056f2f83bfbfd0a188acfa0b337e6d93dbf3121ceaf22430917f2dfa6d7e660',
    (1, TAGS[0]): '48ade0f5751585138db84f7ea12103854eefde953016ad917ec7e3ba2fd12993',
}


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def validate(d, side, tag):
    need((d['side'], d['j'], d['tag'], d['n'], d['status']) ==
         (side, 12+side, tag, 32768, 'complete'), 'window identity')
    need(d['work'] == dict(omma=2_139_095_040, qmma=0, ops=OPS, words=WORDS),
         'unequal work')
    blocks = d['blocks']
    warm = d['warm_batches']
    need(warm == 12 and len(blocks) == 184 and d['batch'] == 4 and
         d['launches'] == 4*(len(blocks)-warm) == 688, 'batch count')
    need(all(type(x) is int and x > 0 for row in blocks for x in row) and
         all(s < e for s, e, _ in blocks) and
         all(a[1] <= b[0] for a, b in zip(blocks, blocks[1:])), 'overlap')
    need(d['begin_ns'] == blocks[warm][0] and d['end_ns'] == blocks[-1][1]
         and d['wall_ns'] == d['end_ns']-d['begin_ns'] >= 21_000*MS
         and d['event_ns'] == sum(row[2] for row in blocks[warm:]), 'timing')
    check = d['readback']
    n = len(blocks)*4
    need(check['ok'] is True and check['errors'] == [0]*n and
         check['canary_pairs'] == n and check['words'] == WORDS*n, 'readback')
    m = d['meter']
    need(m['hz'] == 1 and m['calls'] == 2 and len(m['call_ns']) == 2 and
         all(type(x) is int and x > 0 for x in m['call_ns']) and
         len(m['mJ']) == 2 and m['mJ'][1] > m['mJ'][0] == 0 and
         m['a']+sum(m['call_ns']) < m['b'], 'energy')
    need([s['k'] for s in m['samples']] == list(range(22)) and
         all(s['limit'] == 400 and s['clock'] > 0 for s in m['samples']), 'telemetry')


def load(root):
    folder = root if (root/'g1').is_dir() else root/'r38'
    data = []
    for (side, tag), expected in PINS.items():
        path = folder / 'g1' / 'r36' / 'or4' / f'long_{side}_{tag}.json.gz'
        raw = path.read_bytes()
        need(sha256(raw).hexdigest() == expected, 'changed '+path.name)
        d = json.loads(gzip.decompress(raw))
        validate(d, side, tag)
        data.append(d)
    need(all(a['blocks'][-1][1] <= b['blocks'][0][0] for a, b in zip(data, data[1:])),
         'ABBA order')
    for a, b in (data[:2], data[2:]):
        need(a['binding_sha256'] == b['binding_sha256'] and
             a['readback']['expected'] == b['readback']['expected'], 'paired input')
    need(data[0]['binding_sha256'] != data[2]['binding_sha256'], 'holdout reuse')
    return data


def bounds(d, lag_ms):
    need(type(lag_ms) is int and lag_ms >= 0, 'nonnegative whole milliseconds')
    m = d['meter']
    a, b = (m[k]-lag_ms*MS for k in ('a', 'b'))
    left, right = m['call_ns']
    blocks, w = d['blocks'], d['warm_batches']
    earliest, latest = a-left, b+right
    result = dict(side=d['side'], tag=d['tag'], lag_ms=lag_ms,
                  after_warm_ns=earliest-blocks[w-1][1],
                  before_end_ns=blocks[-1][1]-latest, work=None)
    if earliest < blocks[0][0] or latest > blocks[-1][1]:
        return dict(result, reason='outside_record')
    if earliest < blocks[w-1][1]:
        return dict(result, reason='warmup_possible')
    full = sum(a+left <= s and e <= b-right for s, e, _ in blocks[w:])
    touch = sum(s < latest and e > earliest for s, e, _ in blocks[w:])
    if not full:
        return dict(result, reason='no_guaranteed_work')
    need(0 < full <= touch <= len(blocks)-w, 'coverage order')
    result.update(reason=None, work=dict(min_launches=full*4, max_launches=touch*4,
                                         mJ=m['mJ'][1]-m['mJ'][0]))
    return result


def compare(windows):
    if any(v['work'] is None for v in windows):
        return None
    amounts = {}
    for tag in TAGS:
        parts = [v['work'] for v in windows if v['tag'] == tag]
        joules = Fraction(sum(x['mJ'] for x in parts), 1000)
        amounts[tag] = [joules / sum(x[key] for x in parts)
                        for key in ('max_launches', 'min_launches')]
    (qlo, qhi), (olo, ohi) = (amounts[t] for t in TAGS)
    return dict(J_per_equivalent_launch={t: list(map(float, amounts[t])) for t in TAGS},
                Or4_savings_percent=[float(100*(1-ohi/qlo)), float(100*(1-olo/qhi))])


def summary(ds):
    n = sum(d['launches'] for d in ds)
    duration = sum(d['wall_ns'] for d in ds)
    event = sum(d['event_ns'] for d in ds)
    samples = [s for d in ds for s in d['meter']['samples']]
    mj = sum(d['meter']['mJ'][1]-d['meter']['mJ'][0] for d in ds)
    ns = sum(d['meter']['b']-d['meter']['a'] for d in ds)
    return dict(timed_launches=n, excluded_warm_launches=sum(d['warm_batches']*4 for d in ds),
                wall_ns=duration, event_ns=event, mean_event_ms=event/(MS*n),
                wall_TOPS=n*OPS/(1000*duration), event_TOPS=n*OPS/(1000*event),
                meter_ns=ns, energy_mJ=mj, nominal_meter_W=mj*MS/ns,
                sample_count=len(samples), sample_mean_MHz=sum(s['clock'] for s in samples)/len(samples),
                sample_mean_W=sum(s['W'] for s in samples)/len(samples),
                reason_4_count=sum(s['reasons'] == 4 for s in samples))


def interior(rows, trim):
    need(1 <= trim <= 5, 'trim')
    arms = {}
    for t in TAGS:
        values = [Fraction(str(s['W'])) for d in rows if d['tag'] == t
                  for s in d['meter']['samples'] if trim <= s['k'] < 22-trim]
        arms[t] = (len(values), sum(values)/len(values), min(values), max(values))
    a,b = (arms[t] for t in TAGS)
    need(a[0] == b[0], 'interior count')
    return dict(trim=trim, n_per_arm=a[0], difference_W=float(a[1]-b[1]),
                minimum_separation_W=float(a[2]-b[3]))


def report(root=ROOT):
    data = load(root)
    scans = []
    for lag in LAGS:
        windows = [bounds(d, lag) for d in data]
        scans.append(dict(lag_ms=lag, windows=windows,
                          sides=[compare(windows[:2]), compare(windows[2:])],
                          pooled=compare(windows)))
    return dict(scope='R38 observed counters, conditional alignment only',
                assumptions=__doc__.splitlines(), qualified=None,
                pooled={t: summary([d for d in data if d['tag'] == t]) for t in TAGS},
                individual=[dict(side=d['side'], tag=d['tag'], **summary([d])) for d in data],
                lag_scan=scans, interior=[interior(data,k) for k in range(1,6)],
                interior_by_side=[interior(pair,1) for pair in (data[:2], data[2:])],
                maximum_common_lag_ns=min(x['after_warm_ns'] for x in scans[0]['windows']))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', nargs='?', type=Path, default=ROOT)
    args = parser.parse_args()
    print(json.dumps(report(args.root), indent=2, allow_nan=False))
