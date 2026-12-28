"""Offline R61 Work.run argument checks and CPU-only DtoH omission model.

python -I -B dispatch26.py ROOT REF
Only the call order and the host check are exercised. No device, stream,
event, transfer rate, GPU result, or failure probability is measured.
"""
import argparse
import ctypes as ct
from hashlib import sha256
import json
from pathlib import Path
import sys
from time import perf_counter_ns as clock
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parent))
from prime26 import prime_known


def need(condition, why):
    if not condition:
        raise ValueError(why)


def pin(path, digest):
    raw = path.read_bytes()
    need(not path.is_symlink() and sha256(raw).hexdigest() == digest, path.name)
    return raw


def load(root, ref):
    rates, r61 = root/'rates24', root/'r61'
    for name, digest in {
        'plan25.py': 'c92ad2c83695065fd3aa94edb667a7f7df9f32de3b727be68c04438f7fd841e8',
        'oracle24.py': '4aa6890ba70be1dbf73a927ac818295d353525ab25c1223ef70a0508eafdac62',
        'layout24.py': '3c6cd3ff4947bb1d9b5c8c750c2039d0b49a979b9777dfc5b5c1b91964716715',
    }.items():
        pin(rates/name, digest)
    manifest = pin(r61/'SHA256SUMS', '1f6572af49f9d1623940b876f91f8c223c70d161529998b28cef5b6375e68542')
    for row in manifest.decode('ascii').splitlines():
        digest, name = row.split('  ')
        pin(r61/name, digest)
    sys.path.insert(0, str(rates))
    import oracle24, plan25
    jobs, plan = plan25.design(root)
    need(plan == json.loads(pin(rates/'plan25.json',
         'df79eb2e4f73cf1c401009cf0daf07a76a6321185635ef32d0abbb5fe0f95d19')), 'plan')
    import design24
    report, fixtures = oracle24.controls(root, ref)
    need(report == json.loads(pin(rates/'oracle.json', design24.ORACLE)), 'oracle')
    # controls() first verifies the original nine and then replaces the first
    # two with mixed scales. Keep both sets distinct, including their inputs.
    mixed = fixtures[:2]
    bits, q = oracle24.helpers(root, ref)
    inputs = json.loads(pin(r61/'host.json', oracle24.HOST))['inputs']
    for i in range(2):
        seed = int(inputs['seeds'][i])
        xs, y = q.ref.witness(seed, 32768) if i else q.probe(seed)
        fixtures[i] = (xs, y, 32768 if i else 1)
    for (xs, y, n), sample in zip(fixtures, inputs['samples'], strict=True):
        need(sample == dict(input_sha256=list(map(bits.sha, xs)),
                            output_sha256=bits.sha(y), rounds=n,
                            words=4_177_920, errors=0), 'R61 input')
    for ((x, meta), y, n), probe in zip(mixed, report['probes'], strict=True):
        need([bits.sha(x), bits.sha(meta), bits.sha(y), n] ==
             [probe[k] for k in ('raw', 'meta', 'golden', 'rounds')], 'mixed input')
    sys.path.insert(0, str(r61))
    import device
    need(Path(device.__file__).resolve() == r61/'device.py', 'Work source')
    return jobs, plan['arms'], fixtures, mixed, device


class Harness:
    """Use the original unmodified run method, bypassing Work.__init__."""
    def __init__(self, d, arms, fixtures):
        import numpy as np
        need((d.PAD, d.STRIDE, d.p.WORDS, ct.sizeof(d.U)) ==
             (16_384, 16_744_448, 4_177_920, 8), 'ABI')
        self.d = d
        self.fixtures = fixtures
        self.tokens = {a['image']: object() for a in arms.values()}
        need(len(self.tokens) == len(arms) == 7, 'function count')
        w = self.w = object.__new__(d.Work)
        w.np = np
        w.arms = arms
        w.fs = {key: self.tokens[a['image']] for key, a in arms.items()}
        w.host = np.zeros(d.STRIDE, 'u1')
        w.out = d.U(0x200000000)
        w.stream, w.start, w.stop = object(), object(), object()
        w.gold = [y.view('<u4').reshape(-1) for _, y, _ in fixtures]
        w.ins = [[[d.U(a.ctypes.data), d.U(b.ctypes.data),
                   d.U(w.out.value + d.PAD + k*d.STRIDE), d.J(n)]
                  for k in range(4)] for (a, b), _, n in fixtures]
        w.watch = SimpleNamespace(t0=clock(), guard=lambda: self.actions.append('guard'))
        w.cu = self.call

    def call(self, name, *args):
        d, w = self.d, self.w
        self.actions.append(name)
        _, i, _, tag, count = self.job
        if name == 'cuMemsetD8Async':
            need(args[0] is w.out and args[1] == 0x96 and
                 args[2].value == count*d.STRIDE and args[3] is w.stream, 'device fill')
        elif name == 'cuStreamSynchronize':
            need(args == (w.stream,), 'sync')
        elif name == 'cuEventRecord':
            event = w.stop if 'cuLaunchKernel' in self.actions else w.start
            need(args == (event, w.stream), 'event record')
        elif name == 'cuLaunchKernel':
            need(args[0] is self.tokens[w.arms[tag]['image']] and
                 args[1:8] == (510 if tag == 'q0' else 340, 1, 1, 128, 1, 1, 0)
                 and args[8] is w.stream and args[10:] == (None,), 'launch')
            values = [ct.cast(ptr, ct.POINTER(typ))[0] for ptr, typ in
                      zip(args[9], (d.U, d.U, d.U, d.J), strict=True)]
            (a, b), _, n = self.fixtures[i]
            need(values == [a.ctypes.data, b.ctypes.data, w.out.value+d.PAD, n]
                 and n == (32768 if i else 1), 'arguments')
        elif name == 'cuEventElapsedTime':
            need(args[1:] == (w.start, w.stop), 'event pair')
            ct.cast(args[0], ct.POINTER(d.F))[0] = 30.0  # synthetic, strictly inside the gate
        elif name == 'cuMemcpyDtoH_v2':
            need(tuple(type(x) for x in args) == (d.P, d.U, d.U) and
                 tuple(x.value for x in args) == (w.host.ctypes.data, w.out.value, d.STRIDE),
                 'DtoH destination, source or length')
            self.copy_start = clock() - w.watch.t0
            host, gold, pad = w.host, w.gold[i].view('u1'), d.PAD
            # This callback runs inside Work.run after the second guard and
            # before its checked_ns. No extra copy or timing subtraction.
            if self.prep == 'invert':
                prime_known(host,gold)
            else:
                need(self.prep == 'original', 'preparation')
            if self.fault != 'no_copy':
                host[:pad].fill(0x96)
                host[-pad:].fill(0x96)
                body = host[pad:-pad]
                if self.fault == 'one_byte':
                    k = self.skip
                    need(0 <= k < len(gold), 'skipped offset')
                    body[:k] = gold[:k]
                    body[k+1:] = gold[k+1:]
                elif self.fault != 'guards_only':
                    need(self.fault == 'clean', 'copy mode')
                    body[:] = gold
            self.copy_end = clock() - w.watch.t0
        else:
            raise AssertionError('unexpected call')

    def run(self, job, prep, fault='clean', skip=None):
        self.job, self.prep, self.fault, self.skip = job, prep, fault, skip
        need(job[-1] == 1, 'single-shot plan')
        self.actions = []
        status = 'accepted'
        try:
            row = self.w.run(*job)
        except ValueError as exc:
            status = str(exc)
            need(status in ('boundary', 'FP32 result'), 'unexpected failure')
        else:
            need(tuple(row[k] for k in ('phase','index','side','tag','count')) == job and
                 row['words'] == 4_177_920 and row['errors'] == 0 and row['boundaries'] is True
                 and row['event_ns'] == 30_000_000 and row['wall_ns'] == row['end_ns']-row['begin_ns']
                 and 0 <= row['include_start'] <= row['begin_ns'] < row['end_ns'] <=
                 self.copy_start <= self.copy_end <= row['checked_ns'], 'receipt scope')
        need(self.actions == ['guard','cuMemsetD8Async','cuStreamSynchronize','cuEventRecord',
             'cuLaunchKernel','cuEventRecord','cuStreamSynchronize','cuEventElapsedTime',
             'guard','cuMemcpyDtoH_v2'], 'call order')
        return status


def test(root, ref):
    jobs, arms, original, mixed, d = load(root, ref)
    import numpy as np
    all_sets = original + mixed
    counts = []
    for _, y, _ in all_sets:
        raw = y.view('u1').reshape(-1)
        need(len(raw) == 4*4_177_920 and not np.any(np.bitwise_not(raw) == raw), 'poison')
        counts.append(int(np.count_nonzero(raw == 0x69)))
    schemes = ['original', 'invert']
    need(counts==[1702]+[0]*8+[1702,0],'byte collisions')
    first = {}
    for job in jobs:
        first.setdefault((job[1], job[3]), job)
    need(set(first) == {(i, tag) for i in range(9) for tag in arms}, '63 pairs')
    h = Harness(d, arms, original)
    for job in first.values():
        for prep in schemes:
            need(h.run(job, prep) == 'accepted', 'good data rejected')
    # Use consecutive plan entries with a common input, including a full
    # scoring shot preceded by a different function. Repeat on both probes.
    def pair(i):
        return next((a, b) for a, b in zip(jobs, jobs[1:]) if a[1] == b[1] == i
                    and a[3] != b[3] and (i < 2 or b[0] == 'score'))
    alt = Harness(d, arms, mixed)
    cases = [(h, pair(3), counts[3]), (alt, pair(0), counts[9]), (alt, pair(1), counts[10])]
    faults = ['no_copy', 'guards_only', 'one_byte']
    result = {}
    for prep in schemes:
        rows = []
        for model, (a, b), collisions in cases:
            gold = model.w.gold[b[1]].view('u1')
            # On the mixed layout probe, omit a byte that even a complete
            # 0x69 fill would leave indistinguishable from the correct byte.
            skip = int(np.argmax(gold == 0x69)) if collisions else len(gold)//2 + 1
            need(bool(gold[skip] == 0x69) == bool(collisions), 'single-byte location')
            row = []
            for fault in faults:
                need(model.run(a, prep) == 'accepted', 'first shot')
                row.append(model.run(b, prep, fault, skip))
            need(row == (['accepted']*3 if prep == 'original' else
                         ['boundary', 'FP32 result', 'FP32 result']), 'omission behavior')
            rows.append(row)
        need(rows[0] == rows[1] == rows[2], 'mixed controls')
        result[prep] = rows[0]
    a, b = next((a,b) for a,b in zip(jobs, jobs[1:]) if a[1] != b[1])
    need(h.run(a, 'original') == 'accepted' and
         h.run(b, 'original', 'no_copy') == 'FP32 result', 'different-input control')
    return dict(device_run=False, qualification=None, model='CPU substitute',
                input_arm_pairs_per_scheme=len(first), words_per_scheme=len(first)*d.p.WORDS,
                bytes_per_DtoH=d.STRIDE, byte_69_hex_r61=counts[:9], byte_69_hex_mixed=counts[9:],
                repeated_input_cases=['R61_3', 'mixed_0', 'mixed_1'],
                skipped_byte_is_0x69=[bool(c) for _, _, c in cases],
                changed_input_original_no_copy='FP32 result',
                second_copy=faults, status_each_case=result)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root', type=Path)
    cli.add_argument('reference', type=Path)
    cli.add_argument('--check',type=Path)
    args = cli.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode, 'use python -I -B')
    result = test(args.root.resolve(), args.reference.resolve())
    if args.check:
        need(json.loads(args.check.read_bytes()) == result, 'dispatch mismatch')
        print('Matched 63 host cases per preparation and the omission controls.')
    else:
        print(json.dumps(result, separators=(',', ':')))
