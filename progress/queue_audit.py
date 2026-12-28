"""CPU replay of two public K780-IDLE captures. No trace is a miner receipt."""
from collections import Counter
from fractions import Fraction as F
import gzip
from hashlib import sha256
from itertools import combinations, product
import json
from pathlib import Path
import random
import subprocess
import sys


PINS = {
    'k780_idle_queue.json': 'e87bd6e13e5955d17f9eaa920628c3abc6d26bf23792929998f47fb749f9668c',
    'k780_idle_duration.json.gz': '5e092f001865228deaa8f989882109b3e856b98a233fdeaeb51abd5a99132637',
    'k780_queue.py': 'dd97a154871b269db95c667d093c66fb726970a4d008d92843171d38648f5794',
    'k780_duration.py': '072e37d7898f5a6a6a4661a86ebc2c5bd8261842270da336387f00659de6be3d',
    'k780_scale.py': 'e07abab82bdef938e20c6586645178d557a81013fec4a38a9add959b346bd842',
}
MODES = ('fp4sp', 'u8mix', 'ffma')
WORK = {name: 170 * 8 * 32 * 4096 * ops
        for name, ops in zip(MODES, [32768, 8192, 4*64])}
COUNTS = (1, 2, 4, 8, 16)
CLOCKS = ('event', 'wall')


def need(ok, what):
    if not ok:
        raise ValueError(what)


def load(root):
    files = {}
    for name, digest in PINS.items():
        raw = (root / name).read_bytes()
        need(sha256(raw).hexdigest() == digest, name)
        files[name] = raw
    q = json.loads(files['k780_idle_queue.json'])
    d = json.loads(gzip.decompress(files['k780_idle_duration.json.gz']))
    for doc in (q, d):
        need(doc['mode'] == 'idle' and doc['lane_checks'] and doc['SMs'] == 170
             and doc['shmem'] == 65536 and all(r['limit'] == 400 for r in doc['rows']),
             'capture scope')
    need(q['ptx'] == d['ptx'] and len(q['rows']) == 315 and len(d['rows']) == 357,
         'PTX or length')
    # Queue shuffles the previous permutation. Duration starts each new
    # permutation from the original mode-major order.
    order = ('u8mix','fp4sp','ffma')
    queued, singles = {}, {}
    keys = list(product(order, COUNTS))
    rng = random.Random(904)
    before = None
    for rep in range(21):
        rng.shuffle(keys)
        for i,(mode,count) in enumerate(keys):
            r = q['rows'][15*rep+i]
            need((r['rep'],r['mode'],r['count'],r['ops']) == (rep,mode,count,WORK[mode]),
                 'queue order or work')
            queued[mode,count,rep] = dict(prev=before, event=round(r['event_ms']*1e6),
                                          wall=round(r['wall_s']*1e9))
            before = mode
    rng = random.Random(299031)
    for rep in range(17):
        keys = list(product(order, [256,512,768,896,1024,2048,4096]))
        rng.shuffle(keys)
        for i,(mode,level) in enumerate(keys):
            r = d['rows'][21*rep+i]
            need((r['rep'],r['mode'],r['level']) == (rep,mode,level), 'single order')
            need(r['ops_block']*170*4096 == WORK[mode]*level and
                 r['blocks'] == r['distinct'] == len(r['timing']) == 170
                 and r['nt'] == 256 and r['moved'] == 0, 'single work or placement')
            if 4096 % level == 0:
                singles[mode,4096//level,rep] = round(r['ms']*1e6)
    return queued, singles


def mean(values):
    items = list(values)
    need(items, 'unsupported stratum')
    return F(sum(items),len(items))


def equal(row, omit=()):
    return mean(mean(duration for i,(duration,k) in enumerate(zip(row['ns'],row['prev']))
                     if k == previous and i not in omit) for previous in MODES)


def measure(root):
    queued, single = load(root)
    out = []
    for mode, clock, count in product(MODES, CLOCKS, COUNTS):
        trials = [queued[mode,count,j] for j in range(21)]
        paired = []
        for j,obs in enumerate(trials):
            base = queued[mode,1,j]
            if base['prev'] is not None and base['prev'] == obs['prev']:
                paired.append(obs[clock]-base[clock])
        row = dict(mode=mode, clock=clock, count=count, paired=paired,
                   ns=[r[clock] for r in trials], prev=[r['prev'] for r in trials],
                   solo=[single[mode,count,j] for j in range(17)])
        row['equal'] = list(equal(row).as_integer_ratio())
        row['omit'] = [list(equal(row,(i,)).as_integer_ratio()) for i in range(21)]
        out.append(row)
    return out


def summary(rows, mode, clock):
    selected = {r['count']:r for r in rows if (r['mode'],r['clock']) == (mode,clock)}
    def best(cost):
        return [k for k in COUNTS if cost[k] == min(cost.values())]
    def unadjusted(exclude):
        return {k:mean(x for i,x in enumerate(r['ns']) if i!=exclude)
                for k,r in selected.items()}
    raw = unadjusted(None)
    std = {k:F(*r['equal']) for k,r in selected.items()}
    def votes(adjust):
        counts = Counter()
        for i in range(21):
            cost = ({k:F(*r['omit'][i]) for k,r in selected.items()} if adjust
                    else unadjusted(i))
            counts[tuple(best(cost))] += 1
        return [[list(k),v] for k,v in sorted(counts.items())]
    def delta(skip):
        return equal(selected[4],skip)-equal(selected[1],skip)
    pairs = [delta(v) for v in combinations(range(21),2)]
    # Diagnostic only. The five batches per replicate were sequential.
    oracle = [min(durations) for durations in zip(*(x['ns'] for x in selected.values()),strict=True)]
    return dict(mode=mode, clock=clock, order=list(COUNTS),
                raw_ns=[float(x) for x in raw.values()], equal_ns=[float(x) for x in std.values()],
                shortest=best(raw), shortest_equal=best(std),
                omitted= votes(False), omitted_equal=votes(True),
                equal_4_minus_1_ns=float(delta(())),
                equal_4_minus_1_after_first_19_ns=float(delta((19,20))),
                omit_two_4_slower=sum(d>0 for d in pairs), omit_two_total=len(pairs),
                paired_vs_1=[[len(r['paired']),sum(d<0 for d in r['paired'])] for r in selected.values()],
                hindsight_TOPS=float(WORK[mode]/mean(oracle)/1000),
                min_batch_ns=min(oracle), qualification=None)


def main():
    if len(sys.argv)!=2:
        raise SystemExit('usage: python -I -B queue_audit.py REPO')
    root = Path(sys.argv[1]).resolve()
    rows = measure(root)
    second = json.loads(subprocess.check_output(
        ['node',str(Path(__file__).with_name('queue.cjs')),str(root)]))
    need(rows == second, 'independent queue replay')
    print(json.dumps([summary(rows,m,k) for m,k in product(MODES,CLOCKS)],allow_nan=False))


if __name__ == '__main__':
    main()
