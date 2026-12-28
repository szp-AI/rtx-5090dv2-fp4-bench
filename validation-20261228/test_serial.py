"""CPU-only regression fixture. No GPU, hardware readings, files or real results.

Both traces have the same host timestamps. Only the simulated kernel events
differ. The caller supplies any external manifest and receipt bindings.
"""
from pathlib import Path
import json
import sys
import subprocess
import random

BASE = Path(__file__).resolve().parent
sys.path.insert(0,str(BASE))

import stream_protocol as p
import stream_meter as meter
import stream_review as review

MS = 1_000_000
LABEL = 'SYNTHETIC_TIMING_ONLY_NO_DEVICE'


def controls():
    def token(i, part):
        return p.sha(f'{LABEL}/{i}/{part}'.encode('ascii'))
    seeds = [str(2**63+i) for i in range(9)]
    tests = [dict(rounds=1 if i == 0 else 32768, words=p.WORDS, errors=0,
                  input_sha256=[token(i, 'panel'), token(i, 'metadata')],
                  output_sha256=token(i, 'answer')) for i in range(9)]
    seq = [[i, t['rounds'], t['input_sha256'], t['output_sha256'],
            80_000 if i == 0 else 31*MS] for i, t in enumerate(tests)]
    return dict(synthetic=LABEL, device_run=False, seeds=seeds, samples=tests), seq[:5], seq[5:]+seq[:1]


def make(good=False, n=86_096):
    """Build the legacy duration schema in memory. All telemetry is invented."""
    p.need(type(good) is bool and n == 86_096, 'only the two fixed synthetic cases')
    dt = (20 if good else 31)*MS
    elapsed = p.DURATION + 90*MS
    origin = 12*p.NS + 421*MS
    controls_doc, before, after = controls()
    # attempted_gpu=True is a required field in the legacy validator's mocked
    # device schema. This function never opens a device or generates receipts.
    meta = dict(synthetic=LABEL, simulated_kernel_ns=dt,
                format='dv2-contiguous-1', mode='duration', complete=True,
                attempted_gpu=True, fixture=p.MODE, columns=p.COLUMNS, lanes=p.LANES,
                rule=p.RULE, flight=p.FLIGHT, ring=p.RING, limit=2*p.EPOCH,
                shots_saved=n, negative_controls=26, capacity=4,
                controls=controls_doc, before=before, after=after,
                start_description=LABEL, origin_ns=origin, elapsed_ns=elapsed,
                before_join_ns=elapsed-5*MS, after_join_ns=elapsed-3*MS,
                seen=True, final_check=True, after_release=True,
                rechecks=[], checkpoints=[], samples=[])
    samples = meta['samples']

    def guard(t, force=False):
        due = force or t-samples[-1]['start_ns'] >= 205*MS
        meta['checkpoints'].append([t, len(samples) if due else -1])
        if not due:
            return
        idle = len(samples) < 12
        baseline = min(t-p.NS, 11*p.NS)
        active = t-p.NS-baseline
        samples.append(dict(start_ns=t, e0_ns=t+1000, e1_ns=t+2000,
                            sample_ns=t+50_000, retry_bad=0, new_mixed=0,
                            delta_mJ=(baseline*50+active*390)//MS,
                            W=50 if idle else 390, C=45 if idle else 53,
                            util=2 if idle else 99, limit=400, enforced=400,
                            compute=0, external=1, flags=0, clock=2805))

    for i in range(12):
        guard((i+1)*p.NS, True)
    guard(12*p.NS + 200*MS, True)
    for i in range(5):
        guard(12*p.NS + (225+40*i)*MS)
    guard(origin-MS, True)
    # Three outstanding slots permit a receive latency near 62.7 ms even
    # though the next submission starts about 20.9 ms after the previous one.
    def start(i):
        return MS + i*(p.DURATION+MS)//(n-1)
    rows = []
    for i in range(n):
        a = start(i)
        guard(origin+a-(1_500_000 if i else 500_000))
        received = start(i+p.FLIGHT)-MS
        rows.append([a, a+150_000, a+200_000, a+300_000,
                     received, received+200_000, received+500_000,
                     500_000, dt, 1_500_000])
    close = origin+elapsed
    guard(close-MS, True)
    for i in range(5):
        guard(close+(10+40*i)*MS)
    guard(close+215*MS, True)
    guard(close+230*MS, True)
    meta['end_ns'] = close+232*MS
    meta['times_sha256'] = p.sha(p.encode(rows))
    meta['score'] = p.summary(rows, meta['mode'], elapsed)
    return meta, rows


def python_ok(rows):
    try:
        review.serial(rows)
        return True
    except ValueError:
        return False


def node_ok(cases):
    js="""
    const {serial}=require('./stream_exact.cjs');
    const cases=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
    const values=cases.map(x=>{
      try {serial(x);return true} catch(e){
        if(!e.message.includes('serial timeline'))throw e;
        return false;
      }
    });
    console.log(JSON.stringify(values));
    """
    return json.loads(subprocess.check_output(['node','-e',js],cwd=BASE,
                      input=json.dumps(cases,separators=(',',':')).encode(),timeout=60))


def exhaustive(rows):
    # Enumerate every upload chain, transition into compute, and final read.
    for i in range(len(rows)):
        for j in range(i,len(rows)):
            up=sum(r[7] for r in rows[i:j+1])
            kernels=0
            for k in range(j,len(rows)):
                kernels+=rows[k][8]
                if 100*(up+kernels+rows[k][9]-MS)>101*(rows[k][4]-rows[i][1]):
                    return False
    return True


def boundaries():
    rng=random.Random(512)
    cases=[]
    for _ in range(512):
        rows=[]
        for j in range(rng.randrange(1,14)):
            t=j*20*MS
            rows.append([t,t,t,t,t+58*MS,t+59*MS,t+60*MS,
                         rng.randrange(1,29*MS),rng.randrange(1,29*MS),rng.randrange(1,25*MS)])
        cases.append(rows)
    for dt in (0,1):
        cases.append([[0,0,0,0,100*MS,100*MS,100*MS,MS,100*MS+dt,MS]])
    # The aggregate fits because of the first long idle interval. A local
    # burst is nevertheless impossible even though every single row fits.
    cases.append([[0,0,0,0,100*MS,100*MS,100*MS,MS,5*MS,MS]]+
        [[t,t,t,t,t+60*MS,t+60*MS,t+60*MS,MS,31*MS,MS] for t in range(100*MS,240*MS,20*MS)])
    expected=list(map(exhaustive,cases))
    p.need(expected[-3:]==[True,False,False],'boundary classification')
    p.need(expected==list(map(python_ok,cases))==node_ok(cases),'serial disagreement')
    print(len(cases),'timelines matched direct enumeration')


def demo(good):
    meta, rows = make(good)
    review.inputs(meta, meta['before']+meta['after'])
    region = meter.stream(meta, rows)
    score = meta['score']
    total = sum(r[8] for r in rows)
    elapsed = meta['elapsed_ns']
    p.need(score['rate_threshold'] and region['max_gap_ns'] <= p.NS,
           'legacy timing and sampling conditions')
    p.need((total <= elapsed) == good, 'serial constraint')
    p.need(python_ok(rows) is good and node_ok([rows])==[good], 'dual replay')
    review.power(meta,len(rows))
    for s in meta['samples']:
        s['W']=0
    try:
        review.power(meta,len(rows))
    except ValueError:
        pass
    else:
        raise AssertionError('zero power')
    print(json.dumps(dict(fixture=LABEL, simulated_kernel_ms=rows[0][8]//MS,
                          rows=len(rows), checkpoints=len(meta['checkpoints']),
                          sample_count=region['n'], max_gap_ns=region['max_gap_ns'],
                          serial_sum_ns=total, wall_ns=elapsed,
                          legacy_time_conditions=True, serial_sum_fits=good,
                          device_pass=None)))


if __name__ == '__main__':
    boundaries()
    demo(False)
    demo(True)
