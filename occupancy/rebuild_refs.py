"""Reproduce both public synthetic manifests on Linux. No device code."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import local

INDEX = 'f3dd4aae2360dfb7e94aa74bd627db4fef753bdf8b0789628b19e6834c1baa4b'
SECOND = 'c585d433925eaec9f9ebceab7ff2794aa3464a754e402427f5d0cf83c51f1f70'
TARGETS = ('0fad038244540010589cc32f3c7e6511112baef706eaf1a3dec37a84390e2f39',
           'f261658574d89569f1da88e3dc94a2ed90aea4a45bef56168f05e0fa4d082344')
SOURCES = dict(native_source='host.c', host_source='engine.py',
               framing_source='frames.py', preseal_source='preseal.py')


def need(ok, why):
    if not ok:
        raise ValueError(why)


def pinned(path, expected):
    data = path.read_bytes()
    need(sha256(data).hexdigest() == expected, 'digest mismatch for '+path.name)
    return data


def stage(root, tmp):
    need(sys.flags.isolated and sys.platform == 'linux' and platform.machine() == 'x86_64',
         'use python -I -B on Linux x86-64')
    folder = root/'r40'
    lines = pinned(folder/'SHA256SUMS', INDEX).decode().splitlines()
    pins = {name: h for h,name in (s.split() for s in lines)}
    plans = [json.loads(pinned(folder/'plan.json', pins['plan.json'])),
             json.loads(pinned(root/'r66/plan0.json', SECOND))]
    for field, filename in SOURCES.items():
        raw = pinned(folder/filename, pins[filename])
        need(all(plan[field] == pins[filename] for plan in plans), 'source binding')
        (tmp/filename).write_bytes(raw)
    # Check the original feature list, including BMI2 which NumPy may omit.
    flags = [set(line.split(':', 1)[1].split()) for line in
             Path('/proc/cpuinfo').read_text().splitlines() if line.startswith('flags')]
    need(flags and {'avx2','popcnt','bmi2','avx512f','avx512_vpopcntdq'}
         <= set.intersection(*flags), 'missing CPU feature')
    src = (tmp/'engine.py').read_text()
    old = 'from numpy._core._multiarray_umath import __cpu_features__ as features'
    new = """present=set(Path('/proc/cpuinfo').read_text().split('flags')[1].splitlines()[0].split())
        features={k.upper().replace('_',''):True for k in present}"""
    need(src.count(old) == 1, 'unexpected platform probe')
    (tmp/'linux_engine.py').write_text(src.replace(old, new))
    subprocess.run(['gcc','-shared','-fPIC','-O3','-march=native','-D__declspec(x)=',
                    'host.c','-o','host.dll'], cwd=tmp, check=True)
    return plans


def calculate(engine, frames, plan, groups, workers):
    state = local()
    model = engine.Engine(plan['nonce'], engine.weights(plan['seed']))
    need(engine.negative(model, engine.Slot()) == 13, 'negative controls')
    context = frames.plan_context(plan)

    def group(j):
        if not hasattr(state, 'slot'):
            state.slot = engine.Slot()
        slot = state.slot
        whole = sha256()
        pairs = []
        for i in range(16*j, 16*j+16):
            model.encode(i, slot)
            a = sha256(slot.views[0]).digest()
            model.reference(i, slot)
            b = sha256(slot.views[2]).digest()
            whole.update(slot.views[2])
            if i % 4096 == 0 or i == 86079:
                model.emulate(slot)
                model.compare(slot)
            pairs.append((i,a,b))
        return (b''.join(a+b for i,a,b in pairs) + whole.digest()
                + frames.batch(context,j,pairs))

    with ThreadPoolExecutor(workers) as pool:
        return b''.join(pool.map(group, groups))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root', type=Path, help='separate measurement checkout')
    p.add_argument('out', type=Path, help='local manifest directory outside the sealed evidence')
    p.add_argument('--workers', type=int, default=2)
    p.add_argument('--spot', action='store_true', help='require both files and recompute selected pages')
    a = p.parse_args()
    need(1 <= a.workers <= 16, 'workers must be 1..16')
    with TemporaryDirectory() as name:
        plans = stage(a.root, Path(name))
        sys.path.insert(0, name)
        import linux_engine as engine
        import frames
        frames.fixtures()
        if not a.spot:
            a.out.mkdir(parents=True, exist_ok=True)
        for side,plan in enumerate(plans):
            path = a.out/f'ref{side}.bin'
            if a.spot or path.exists():
                saved = pinned(path, TARGETS[side])
                groups = [0, 128, 256, 3939, 5120, 5379]
                actual = calculate(engine, frames, plan, groups, a.workers)
                need(actual == b''.join(saved[1088*j:1088*(j+1)] for j in groups), 'page mismatch')
                print(path.name, 'full digest and selected pages verified')
            else:
                data = calculate(engine, frames, plan, range(5380), a.workers)
                need(len(data) == 5380*1088 and sha256(data).hexdigest() == TARGETS[side],
                     'reconstruction differs')
                with path.open('xb') as f:
                    f.write(data)
                pinned(path, TARGETS[side])
                print(path.name, 'reconstructed and verified', flush=True)


if __name__ == '__main__':
    main()
