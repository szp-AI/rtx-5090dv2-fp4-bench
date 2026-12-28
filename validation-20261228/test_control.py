"""Synthetic control timing tests. No manifest, binary, driver or result directory.

python -I -B test_control.py --baseline    # reproduce earlier timing gap
python -I -B test_control.py --node        # exercise both offline checkers

The optional directory contains stream_review.py and stream_exact.cjs. These
tests exercise timing and metadata only. No synthetic run is submitted for
qualification.
"""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys


MS = 1_000_000
FORMATS = ('dv2-contiguous-1', 'dv2-residency-1', 'dv2-six-1')


def fixture(kind, n):
    """Build a valid monitoring timeline with both sampled and skipped guards."""
    checks, samples, rows = [], [], []

    def guard(t, force=False, cost=MS):
        if force or t - samples[-1]['start_ns'] >= 205 * MS:
            checks.append([t, len(samples)])
            samples.append(dict(start_ns=t, e0_ns=t+1, e1_ns=t+2, sample_ns=t+cost,
                                W=70, C=44, limit=400, enforced=400, clock=2300, util=10,
                                flags=0, compute=0, external=0, new_mixed=0,
                                delta_mJ=(t-1000*MS)*70//MS, retry_bad=0))
            return t + cost
        checks.append([t, -1])
        return t

    for j in range(12):
        guard((j+1)*1000*MS, True)
    guard(12500*MS, True)
    controls = []
    spans = []

    def group(t, first):
        for j in range(first, first+5):
            index = j % 9
            # Give full launches unequal host spans. Layout spans are 1 ms.
            span = (31+j)*MS if index else MS
            spans.append(span)
            t = guard(t, cost=80*MS) + span
            controls.append([index, 32768 if index else 1,
                             [f'{2*index+1:064x}', f'{2*index+2:064x}'],
                             f'{index+19:064x}', 25*MS if index else MS//10])
        return t

    origin = guard(group(12750*MS, 0), True) + MS
    for i in range(n):
        base = i*25*MS
        guard(origin+base)
        recv = ((i+3)*25*MS + 1_200_000 if i+3 < n else (n*25+2*(i+3-n))*MS)
        rows.append([base+2*MS, base+2_500_000, base+3*MS, base+4*MS,
                     recv, recv+200_000, recv+600_000, MS, 20*MS, MS])
    elapsed = (n*25+12)*MS
    guard(origin+elapsed-2*MS, True)
    after = guard(group(origin+elapsed+220*MS, 5), True)
    end = guard(after+MS, True)
    sizes = [(680, 8, '012345')] if kind == 'dv2-six-1' else [
        (2040, 4, '0132'), (1020, 8, '0321'), (510, 16, '0321')]
    words = 4_177_920
    control_data = dict(
        device_run=False, seeds=[str(2**63+i) for i in range(9)],
        ownership=[dict(blocks=b, warps=w, order=o, copies_per_word=1, words=words)
                   for b, w, o in sizes],
        samples=[dict(rounds=r, input_sha256=x, output_sha256=y, errors=0, words=words)
                 for _, r, x, y, _ in controls[:9]])
    d = dict(format=kind, mode='pilot', seen=True, final_check=True, after_release=True,
             before=controls[:5], after=controls[5:], controls=control_data,
             origin_ns=origin, after_join_ns=elapsed-3*MS, elapsed_ns=elapsed, end_ns=end+MS,
             checkpoints=checks, samples=samples, rechecks=[])
    return d, rows, spans


def baseline(review, d, rows):
    """Pre-fix timing checks, not a mock of an entire signed trial."""
    review.rows_ok(rows, d['mode'], d['elapsed_ns'])
    review.inputs(d, d['before'] + d['after'])
    review.stream_meter.stream(d, rows)
    review.serial(rows)
    review.retirement(rows, d)
    review.power(d, len(rows))


def cases(d, spans):
    yield 'unmodified', d, True
    for i, span in enumerate(spans):
        # 100 * event <= 101 * host + 100 * MS. A one-nanosecond
        # perturbation separates equality from strict excess.
        limit = 101*span//100 + MS
        for t, valid in [(limit, True), (limit+1, False), (900*MS, False)]:
            x = deepcopy(d)
            x['before' if i < 5 else 'after'][i % 5][4] = t
            yield f'control {i}, {t} ns', x, valid


NODE = """
const {controlTiming} = require(process.argv[1]);
const assert = require('node:assert/strict');
assert.equal(typeof controlTiming, 'function');
const tests = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
for (const [title, doc, n, ok] of tests) {
  if (ok) controlTiming(doc, n);
  else assert.throws(() => controlTiming(doc, n), {code:'ERR_ASSERTION'}, title);
}
"""


def check_identity(review, folder, node):
    cases = []
    arm = dict(nt=256)
    for kind in FORMATS:
        d, _, _ = fixture(kind, 16)
        d['capacity'] = 4
        cases.append((d, True))
        other = deepcopy(d)
        other['capacity'] = 7
        cases.append((other, False))
        same = deepcopy(d)
        hx = same['controls']['samples'][0]['input_sha256']
        same['controls']['samples'][1]['input_sha256'] = hx
        same['before'][1][2] = hx
        cases.append((same, False))
        if kind == 'dv2-contiguous-1':
            for seed in (str(2**63-1), str(2**64), '0'+str(2**63), 2**63):
                bad = deepcopy(d)
                bad['controls']['seeds'][0] = seed
                cases.append((bad, False))
    for doc, valid in cases:
        review.inputs(doc, doc['before']+doc['after'])
        try:
            review.control_identity(doc, arm)
        except ValueError:
            if valid:
                raise
        else:
            if not valid:
                raise AssertionError('control identity')
    if node:
        script = """
const {checkControls} = require(process.argv[1]);
const assert = require('node:assert/strict');
for (const [d,ok] of JSON.parse(require('node:fs').readFileSync(0,'utf8'))) {
  if(ok) checkControls(d,{nt:256});
  else assert.throws(()=>checkControls(d,{nt:256}), {code:'ERR_ASSERTION'});
}
"""
        subprocess.run(['node', '-e', script, str(folder/'stream_exact.cjs')],
                       input=json.dumps(cases).encode('ascii'), check=True)
    return len(cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path, nargs='?',
                        default=Path(__file__).resolve().parent)
    how = parser.add_mutually_exclusive_group()
    how.add_argument('--baseline', action='store_true')
    how.add_argument('--node', action='store_true')
    args = parser.parse_args()
    folder = args.directory.resolve(strict=True)
    sys.path.insert(0, str(folder))
    import stream_review as review
    tests = []
    for kind, n in zip(FORMATS, (16, 32, 48)):
        d, rows, spans = fixture(kind, n)
        baseline(review, d, rows)
        for label, doc, valid in cases(d, spans):
            title = f'{kind}, {label}'
            tests.append([title, doc, n, valid])
            if args.baseline:
                baseline(review, doc, rows)
                continue
            try:
                review.control_timing(doc, n)
            except ValueError:
                if valid:
                    raise
            else:
                if not valid:
                    raise AssertionError('accepted impossible timing: '+title)
    if args.node:
        subprocess.run(['node', '-e', NODE, str(folder/'stream_exact.cjs')],
                       input=json.dumps(tests).encode('ascii'), check=True)
    invalid = sum(not t[-1] for t in tests)
    checks = 0 if args.baseline else check_identity(review, folder, args.node)
    print(json.dumps(dict(identity_cases=checks, cases=len(tests), valid=len(tests)-invalid, invalid=invalid,
                          invalid_accepted=invalid if args.baseline else 0, node=args.node)))


if __name__ == '__main__':
    main()
