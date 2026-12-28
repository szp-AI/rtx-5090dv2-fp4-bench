"""CPU-only replay of the public R38 q0/Or4 ABBA capture.

python -I -B or4.py RELEASE

The four-window envelope starts at the first warm batch. Its saved finish
follows verification of the final pool and disposal of the capture buffers,
before the final safety call completes. It mixes two implementations. Its
throughput cannot be attributed to either arm or used for qualification.
Window tails include verification, housekeeping and any changeover. Their
components have no separate timestamps. Host minus event is a cross-clock
residual. MHz sample means are not measured cycle counts. Aligned subwindows
overlap and compare batch ordinals within paired inputs, not simultaneous runs.
"""
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
import gzip
import json
import sys

Q, O = 'q0', 'Or4x1s0O1'
ORDER = ((Q, O), (O, Q))
WORDS = 510 * 128 * 64
OPS = WORDS * 2 * 128 * 65536
BATCH, WARM, TIMED = 4, 12, 172
PINS = {
    'manifest': 'aab02594e649e578029e628e35789ce14b18b78cb4a665bae4f59d4fb98ddd9a',
    'q': 'c162a2abb39a79450283a17f6de7691c4c1b9d3f483bc363c7de9da5b2e257a1',
    'long_0_q0': 'b0ebec1e48f518ef794b3e9cb09ab1f352039b13d61130768015628f29c55b34',
    'long_0_Or4x1s0O1': 'c06d89558e81fdb78cc2188b4118e1be496a7ce9861d4128cd7506b45e9851a2',
    'long_1_Or4x1s0O1': '8056f2f83bfbfd0a188acfa0b337e6d93dbf3121ceaf22430917f2dfa6d7e660',
    'long_1_q0': '48ade0f5751585138db84f7ea12103854eefde953016ad917ec7e3ba2fd12993',
    'end': '32384cbd0b6f93391f5ac76531bbd386afe65ff42c7b99604923c5e3ea1b3c9c',
    'watch': 'd0606cc38143e05596c846ad0cf649fdb34193b2f444be2a5d36334b0c6f7375',
    'runner': '4b2943c1eaebe9557634d2f58f8bb25d838f92d371092192dae176480434fc65',
}


def require(test):
    if not test:
        raise ValueError('inconsistent public capture')


def read(root, key):
    folder = root / 'r38' / 'g1'
    path = {'watch': folder/'r36/or4.watch.json', 'runner': folder/'or4_run.py'}.get(
        key, folder/'r36/or4'/(key+'.json.gz'))
    raw = path.read_bytes()
    require(sha256(raw).hexdigest() == PINS[key])
    if key != 'runner':
        return json.loads(gzip.decompress(raw) if path.suffix == '.gz' else raw)


def load(root):
    read(root, 'runner')  # hash the source only
    watch, end = read(root, 'watch'), read(root, 'end')
    require(watch['completed'] is True and watch['fault'] is None and
            watch['sources']['or4_run.py'] == PINS['runner'])
    seen = watch['samples']
    require(any(v[-1] for v in seen) and all(v[1] == 0 for v in seen)
            and all(a[0] < b[0] for a, b in zip(seen, seen[1:])))
    require(end['all_done'] is True and end['status'] == 'complete'
            and end['safety']['limit'] == 400 and end['safety']['C'] < 70
            and not end['safety']['reasons'] & 232)
    manifest, q = read(root, 'manifest'), read(root, 'q')
    require(q['completed'] is True and q['layout_pass'] is True and
            all(q[k] == manifest[k] for k in ('plan', 'images', 'contracts', 'pins', 'queue')))
    plan = q['plan']
    require(plan['steady'] == list(map(list, ORDER)) and len(set(plan['seeds'])) == 14
            and len(plan['bindings']) == 14 and len(q['rows']) == 48)
    require(len({b['binding_sha256'] for b in plan['bindings']}) == 14)
    windows = []
    previous = q['rows'][-1]['end_ns']
    for side, pair in enumerate(ORDER):
        binding = plan['bindings'][12+side]
        require(binding['grid'] == [510, 1, 1] and binding['threads'] == 128
                and binding['rounds'] == 32768)
        for tag in pair:
            d = read(root, f'long_{side}_{tag}')
            require((d['tag'], d['side'], d['j'], d['status'], d['n']) ==
                    (tag, side, 12+side, 'complete', 32768))
            require(d['cubin'] == q['images'][tag]['cubin_sha256'] and
                    d['binding_sha256'] == binding['binding_sha256'])
            control, = [v for v in q['checks'] if v['phase'] == 'steady_input'
                        and v['tag'] == tag and v['j'] == d['j']]
            require(control['inputs'] == binding['inputs'] and control['ok'] is True
                    and control['got'] == [binding['output']] and control['canaries']
                    and control['errors'] == 0 and control['words'] == WORDS
                    and control['binding_sha256'] == d['binding_sha256']
                    and control['cubin'] == d['cubin'])
            require(d['work'] == control['work'] ==
                    dict(ops=OPS, words=WORDS, omma=OPS//32768, qmma=0))
            validate(d, binding['output'])
            require(d['blocks'][0][0] > previous)
            previous = d['end_ns']
            windows.append(d)
    require(previous < end['finish'])
    return windows, end['finish'], len(seen)


def validate(d, expected):
    b, m, r = d['blocks'], d['meter'], d['readback']
    n = len(b)*BATCH
    require(len(b) == WARM + TIMED and d['warm_batches'] == WARM and d['batch'] == BATCH
            and d['launches'] == TIMED*BATCH and d['stride'] == WORDS*4 + 32768
            and d['warm_slots'] >= WARM*BATCH and d['timed_slots'] >= TIMED*BATCH
            and d['slots'] == d['warm_slots'] + d['timed_slots'])
    require(all(type(x) is int and x > 0 for row in b for x in row)
            and all(s < e and event < 1_200_000_000 for s, e, event in b)
            and all(x[1] <= y[0] for x, y in zip(b, b[1:])))
    require(b[WARM-2][1]-b[0][0] < 1_500_000_000 <= b[WARM-1][1]-b[0][0])
    require(d['begin_ns'] == b[WARM][0] and d['end_ns'] == b[-1][1] and
            d['wall_ns'] == d['end_ns'] - d['begin_ns'] >= 21_000_000_000 and
            d['event_ns'] == sum(z[2] for z in b[WARM:]))
    require(r['ok'] is True and r['errors'] == [0]*n and r['canary_pairs'] == n
            and r['words'] == n*WORDS and r['expected'] == expected)
    samples = m['samples']
    require(m['calls'] == 2 and m['hz'] == 1 and m['mJ'][1] > m['mJ'][0] == 0
            and m['b'] - m['a'] >= 20_000_000_000)
    require([v['k'] for v in samples] == list(range(22)) and
            m['a'] <= samples[0]['at_ns'] < samples[-1]['at_ns'] <= m['b'] and
            all(x['at_ns'] < y['at_ns'] for x, y in zip(samples, samples[1:])))
    require(all(type(v['clock']) is int and v['clock'] > 0 and v['limit'] == 400
                and v['W'] > 0 and v['C'] < 70 and not v['reasons'] & 232 for v in samples))
    require(all(d['begin_ns'] < v['at_ns'] < d['end_ns'] for v in samples[1:-1]))


def components(d):
    b = d['blocks'][WARM:]
    body = sum(e-s for s, e, _ in b)
    gaps = sum(y[0]-x[1] for x, y in zip(b, b[1:]))
    require(body + gaps == d['wall_ns'])
    return dict(launches=d['launches'], event_ns=d['event_ns'], batch_host_ns=body,
                host_minus_event_ns=body-d['event_ns'], gaps_ns=gaps, wall_ns=body+gaps)


def compare(q, o, length, clock):
    # Complete, equal-count contiguous batches. Host spans include all gaps
    # internal to the selected batches. No leading/trailing gap is added.
    def spans(d):
        b = d['blocks'][WARM:]
        for i in range(len(b)-length+1):
            group = b[i:i+length]
            yield sum(x[2] for x in group) if clock == 'event' else group[-1][1]-group[0][0]
    pairs = list(zip(spans(q), spans(o), strict=True))
    ratios = [Fraction(a, b) for a, b in pairs]
    return dict(windows=len(pairs), or4_faster=sum(a > b for a, b in pairs),
                tied=sum(a == b for a, b in pairs),
                min_q0_over_or4_ns=list(min(pairs, key=lambda v: Fraction(*v))),
                max_q0_over_or4_ns=list(max(pairs, key=lambda v: Fraction(*v))),
                min_gain_ppm_floor=(min(ratios)-1)*1_000_000//1,
                max_gain_ppm_floor=(max(ratios)-1)*1_000_000//1)


def clocks(ds, trim):
    # Drop the same number of points from each end of EACH window. No
    # interpolation, time weighting or inference of per-launch cycles.
    values = [s['clock'] for d in ds for s in d['meter']['samples'][trim:-trim]]
    return dict(n=len(values), sum_MHz=sum(values), min_MHz=min(values), max_MHz=max(values))


def report(root):
    ds, finish, observed = load(root)
    matched = []
    for side in range(2):
        q, o = [next(d for d in ds if d['side'] == side and d['tag'] == k) for k in (Q, O)]
        matched.append(dict(q0=components(q), or4=components(o),
                            clocks_trim1=dict(q0=clocks([q], 1), or4=clocks([o], 1)),
                            aligned={clock: {str(n): compare(q, o, n, clock) for n in (1, 32)}
                                     for clock in ('event', 'wall')}))
    totals = {arm: {k: sum(row[arm][k] for row in matched) for k in matched[0][arm]}
              for arm in ('q0', 'or4')}
    delta = {k: totals['q0'][k]-totals['or4'][k] for k in totals['q0']}
    require(delta['launches'] == 0 and delta['wall_ns'] ==
            delta['event_ns'] + delta['host_minus_event_ns'] + delta['gaps_ns'])
    trimmed = {str(k): {name: clocks([d for d in ds if d['tag'] == tag], k)
                        for name, tag in (('q0', Q), ('or4', O))} for k in range(1, 6)}
    # These elapsed durations partition ONE monotonic timeline. All 736
    # slots per window, including the 48 warm launches, were read back.
    starts = [d['blocks'][0][0] for d in ds]
    tails = [t-d['end_ns'] for t, d in zip(starts[1:]+[finish], ds, strict=True)]
    warm = sum(d['begin_ns']-t for t, d in zip(starts, ds, strict=True))
    timed = sum(d['wall_ns'] for d in ds)
    span = finish - starts[0]
    require(min(tails) > 0 and span == warm + timed + sum(tails))
    count = sum(d['readback']['canary_pairs'] for d in ds)
    mixed = dict(timed_launches=4*TIMED*BATCH, warm_launches=4*WARM*BATCH,
                 verified_launches=count, checked_words=count*WORDS, timed_ns=timed,
                 warm_and_transition_ns=warm, readback_and_other_ns=sum(tails),
                 min_tail_ns=min(tails), max_tail_ns=max(tails), through_saved_finish_ns=span,
                 aggregate_milli_TOPS_floor=count*OPS//span)
    return dict(ops_per_launch=OPS, launches_per_batch=BATCH, observer_samples=observed,
                pairs=matched, totals=totals, q0_minus_or4=delta,
                sample_MHz_by_trim=trimmed, mixed_arms_only=mixed)


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Usage: python -I -B or4.py RELEASE')
    try:
        print(json.dumps(report(Path(sys.argv[1])), allow_nan=False, separators=(',', ':')))
    except (OSError, ValueError, KeyError, TypeError, StopIteration):
        raise SystemExit('The pinned public q0/Or4 capture could not be verified.') from None
