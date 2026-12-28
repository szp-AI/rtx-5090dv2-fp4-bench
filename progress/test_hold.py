"""CPU-only Fraction replay and ten in-memory rejection tests for hold.cjs.

Run python -I -B test_hold.py REPO. No output files or device libraries.
"""
import argparse
from fractions import Fraction as F
from hashlib import sha256
import json
from math import ceil, floor
from pathlib import Path
import subprocess
import sys


SCRIPT = Path(__file__).with_name('hold.cjs').resolve()
TRACE = '304c7883ebe826f800e94041419a7c4647b869674e9820029f61ea6a410bac38'
PS = 10**12
RATE_SLACK = F(1,20000) + F(1,10**9)


def check(ok, message):
    if not ok:
        raise ValueError(message)


def limits(value, unit, half, rate, work):
    # Intersect the direct decimal observation with the independently
    # rounded throughput. Round the latter outwards to integer picoseconds.
    center = value*unit
    check(center == int(center) and rate > RATE_SLACK, 'decimal scale')
    low = max(int(center)-half, floor(work/(rate+RATE_SLACK)))
    high = min(int(center)+half, ceil(work/(rate-RATE_SLACK)))
    check(0 < low <= high, 'empty time interval')
    return low, high


def diff(a,b):
    return [a[0]-b[1],a[1]-b[0]]


def replay(hold, label, n, each, k, extra, target):
    rows = hold['windows']
    check(hold['label'] == label and len(rows) == n, 'hold order')
    # 170 SMs, eight blocks per SM, four warps per block. The independent
    # dot operations contribute to arithmetic work but not matrix work.
    issues = 170*8*4*2048*32
    matrix = issues*16*8*k*2
    arithmetic = matrix + issues*extra*32*4*2
    check(hold['per_launch_ops'] == arithmetic, 'launch work')
    work = arithmetic*each
    starts = [0]
    event_ns, elapsed_ns, low_events, high_events = [], [], [], []
    low_sum = high_sum = lower_shift = upper_shift = ticks = 0
    for row in rows:
        check(row['launches'] == each, 'launch count')
        dt = limits(row['elapsed'], PS, 500001, row['wall_T'], work)
        ev = limits(row['event_ms'], 10**9, 500, row['event_T'], work)
        check(dt[0] >= 24*PS//100 and dt[0] > ev[1], 'interval order')
        # Express each cumulative timestamp as a constraint on a prefix
        # sum. At every prefix retain the tightest lower and upper shifts.
        low_sum += dt[0]
        high_sum += dt[1]
        t = row['t']*PS
        check(t == int(t), 'printed cumulative seconds')
        lower_shift = max(lower_shift, int(t)-500001-low_sum)
        upper_shift = min(upper_shift, int(t)+500001-high_sum)
        check(low_sum+lower_shift <= high_sum+upper_shift, 'prefix bounds')
        if len(starts) < n:
            check(high_sum+upper_shift < 45*PS, 'extra window')
        low_events.append(ev[0])
        high_events.append(ev[1])
        starts.append(int(row['t']*10**9))
        elapsed_ns.append(int(row['elapsed']*10**9))
        event_ns.append(int(row['event_ms']*10**6))
        # Conditional lattice compatibility does not constrain the totals.
        tick = round(row['event_ms']*(1<<19))
        check(ev[0] <= F(tick*10**9,1<<19) <= ev[1], 'conditional event lattice')
        ticks += tick
    wall = [low_sum+lower_shift,high_sum+upper_shift]
    events = [sum(low_events),sum(high_events)]
    residual = diff(wall,events)
    check(wall[0] >= 45*PS, 'short hold')
    allowed = F(n*each*matrix,target)
    gap = floor(wall[0]-allowed)
    check(gap > 0 and residual[0] > 0, 'gap bounds')

    def section(i,j):
        a = starts[j]-starts[i]
        b = sum(event_ns[i:j])
        return dict(windows=j-i,wall_ns=a,event_ns=b,residual_ns=a-b)

    half = n//2
    return dict(label=label, **section(0,n), launches=n*each, batches=n*each//4,
                ops=str(n*work), matrix_ops=str(n*each*matrix),
                sum_elapsed_minus_t_ns=sum(elapsed_ns)-starts[-1],
                wall_ps=list(map(str,wall)), event_ps=list(map(str,events)),
                residual_ps=list(map(str,residual)), grid_ticks_if_all_batches_at_least_16ms=str(ticks),
                matrix_target_TOPS=target, minimum_wall_gap_ps=str(gap),
                minimum_event_gap_ps=str(floor(events[0]-allowed)),
                residual_share_of_gap_upper_ppm=str(ceil(F(10**6*residual[1],gap))),
                fastest_event_repeated_share_of_gap_upper_ppm=str(
                    ceil(F(10**6*(wall[1]-n*min(low_events)),gap))),
                first=section(0,1),last=section(n-1,n),front=section(0,half),
                back=section(n-half,n),interior=section(1,n-1))


# Exercise the exported verifier, so file digest rejection cannot mask a
# missing arithmetic or chronology check. Never write the modified documents.
MUTATIONS = r"""
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {replay} = require(process.argv[1]);
const original = JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const changes = [
  d=>d.lane_checks=false,
  d=>d.holds.reverse(),
  d=>d.holds[0].windows.pop(),
  d=>d.holds[1].per_launch_ops++,
  d=>d.holds[1].windows[5].launches=44,
  d=>d.holds[2].windows[1].elapsed=.29,
  d=>d.holds[0].windows[4].t+=.01,
  d=>d.holds[1].windows[2].wall_T=1,
  d=>d.holds[2].windows[0].event_ms=15,
  d=>d.holds[0].windows[4].event_T=1
];
assert.equal(replay(original).holds.length,3);
for (const change of changes) {
  const d=structuredClone(original);
  change(d);
  assert.throws(()=>replay(d),assert.AssertionError);
}
console.log(changes.length);
"""


def node(*args):
    job = subprocess.run(['node',*args],capture_output=True,timeout=30)
    check(job.returncode == 0, 'Node verification failed')
    return json.loads(job.stdout)


def main(repo):
    trace = repo/'k780_idle_mix.json'
    content = trace.read_bytes()
    check(sha256(content).hexdigest() == TRACE, 'public trace identity')
    raw = json.loads(content,parse_float=F)['holds']
    actual = node(SCRIPT,repo)
    specs = [('u8_8c_0d',183,48,32,0,800), ('u8_8c_8d',178,40,32,8,800),
             ('nv4_4c_0d',183,48,128,0,3352)]
    holds = [replay(h,*args) for h,args in zip(raw,specs,strict=True)]
    check(holds == actual['holds'] and actual['qualification'] is None, 'Fraction disagreement')
    matched = dict(windows=183,launches=8784,launches_per_window=48,fp4_to_int8_logical_work=4)
    for key in ('wall_ps','event_ps','residual_ps'):
        u,f = [list(map(int,h[key])) for h in (holds[0],holds[-1])]
        matched['fp4_minus_int8_'+key] = list(map(str,diff(f,u)))
    check(matched == actual['matched'], 'matched windows')
    rejected = node('-e',MUTATIONS,SCRIPT,trace)
    check(rejected == 10, 'mutation count')
    print(json.dumps(dict(scope='offline Fraction replay',holds=len(holds),
                          windows=sum(h['windows'] for h in holds),rejected=rejected,
                          qualification=None)))


if __name__ == '__main__':
    check(sys.flags.isolated and sys.dont_write_bytecode,'use python -I -B')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('repo',type=Path)
    main(parser.parse_args().repo.resolve())
