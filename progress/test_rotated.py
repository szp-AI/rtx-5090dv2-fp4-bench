"""Offline only. No driver import, kernel loading, execution or device claim."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from contextlib import nullcontext
import ast
import gzip
import json
import subprocess
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import rotated as host
from rotated import need
import rotation
import entry


def reject(fn, reason):
    try:
        fn()
    except (ValueError, TypeError) as exc:
        need(reason in str(exc), str(exc))
        return
    raise AssertionError('accepted: '+reason)


def positions(rows):
    # Use the physical predecessor and group by position. Compare inputs
    # by (current blocks, current detail) rather than by row number.
    scores = {}
    for i, (kind, seed, _, pos, p, d) in enumerate(rows):
        if pos > 0:
            k = (kind, seed, pos, p, d)
            need(k not in scores, 'duplicate')
            scores[k] = tuple(rows[i-1][-2:])
    need(len(scores) == 224, 'count')
    summary = []
    for kind in host.KINDS:
        tables, matching, repeat, union = [[],[]], [[],[]], [], []
        for j in range(1,8):
            pairs = set()
            repeat.append(sum(scores[kind,0,j,p,d] == scores[kind,1,j,p,d] for p,d in host.ARMS))
            for i in range(2):
                votes = Counter()
                same = 0
                for p, d in host.ARMS:
                    q, e = scores[kind,i,j,p,d]
                    votes[e,d] += 1
                    pairs.add((q,p))
                    same += (q == p)
                tables[i].append([votes[0,0], votes[0,1], votes[1,0], votes[1,1]])
                matching[i].append(same)
            union.append(len(pairs))
        summary.append(dict(kind=kind,tables=tables,sameBlocks=matching,
                            samePrior=repeat,unionBlocks=union))
    return summary


def plans():
    host.preflight()
    for new, rows in ((False,list(rotation.order())), (True,host.order())):
        def node(name):
            return json.loads(subprocess.check_output(['node',HERE/name],input=json.dumps(rows).encode()))
        need(node('rotation.cjs')['scored'] == 256, 'structure')
        result = positions(rows)
        need(result == node('position.cjs'), 'independent contingency tables')
        for r in result:
            need(r['samePrior'] == [0 if new else 8]*7, 'matched predecessor')
            need(r['unionBlocks'] == ([13,12,12,11,12,12,13] if new else [8,4,8,4,8,4,8]), 'pairs')
            for t, same in zip(r['tables'],r['sameBlocks'],strict=True):
                need(sum((n-2)**2 for col in t for n in col) == (8 if new else 112), 'imbalance')
                need(sorted(same) == ([1]*6+[2] if new else [0]*5+[4,4]), 'same block')
        print('new' if new else 'old', json.dumps(result[1]))


def history(root):
    rows, grids = entry.load(root)
    db = {}
    n = 0
    for _, r, grid in grids:
        if r['phase'] == 'small':
            continue
        ids = np.repeat(np.arange(170),8)
        ns = np.asarray(grid, dtype=np.int64).reshape(1360,-1)
        kind, seed, p = (r[k] for k in ('kind','seed','requested'))
        d = int(r['phase'] == 'observed')
        row = dict(plan=[kind,host.SEEDS.index(seed),None,None,p,d],wall_ns=r['wall_ns'])
        row.update(host.pack(np,ids,ns,row['wall_ns'],d))
        for src, dst in zip((ids,ns),host.unpack(np,row),strict=True):
            need(np.array_equal(src,dst), 'marker loss')
        db.setdefault((kind,seed,p,d),[]).append(r['wall_ns'])
        n += 1
    need(n == 48, 'long launch count')
    summaries = []
    for kind in host.KINDS:
        cells = [db[kind,host.SEEDS[i],p,d] for k,i,_,_,p,d in host.order() if k == kind]
        need(len(cells) == 144, 'physical count')
        summaries.append(dict(kind=kind,min_ns=sum(map(min,cells)),max_ns=sum(map(max,cells)),
                              slowest_ns=max(map(max,cells))))
    need(summaries == json.loads(subprocess.check_output(['node',HERE/'budget.cjs',root])), 'budget')
    print('48 archived marker roundtrips, cost scenarios only', json.dumps(summaries))


def pinned(path, expected):
    data = path.read_bytes()
    need(sha256(data).hexdigest() == expected, 'source '+path.name)
    return data


def isolated_loop(front):
    # Apply only to a disposable copy. Never import the driver-facing module.
    src = pinned(front/'partition_trial.py',entry.PINS[entry.FRONT+'partition_trial.py'])
    with TemporaryDirectory() as d:
        original = Path(d)/entry.FRONT/'partition_trial.py'
        original.parent.mkdir(parents=True)
        original.write_bytes(src)
        subprocess.run(['git','-c','core.autocrlf=false','apply','--whitespace=error',HERE/'rotation.patch'],cwd=d,check=True)
        code = pinned(original, '7d1f4cd97840392d442217735d8e503a2cff5638caa5c344826d0a409da1e33b')
    need(sha256((HERE/'rotated.py').read_bytes()).hexdigest().encode() in code, 'host binding')
    need(b'--device' not in code, 'no device CLI')
    compile(code,'trial','exec')

    def function(source, name):
        return next(x for x in ast.parse(source).body if isinstance(x,ast.FunctionDef) and x.name==name)
    device = function(code, 'device')
    snapshot = next(x for x in device.body if isinstance(x,ast.FunctionDef) and x.name=='snapshot')
    loop, = [x for x in ast.walk(device) if isinstance(x,ast.For) and
             isinstance(x.target,ast.Name) and x.target.id == 'plan']
    cohort = pinned(front/'cohort.py','f7f8c8f7905b24d7c0c673d7e2bedac12d73ba2a5afadc470259b3e00e264d89')
    fixtures = pinned(front/'fixtures.py',entry.PINS[entry.FRONT+'fixtures.py'])
    body = [function(cohort,'validate'),function(fixtures,'geometry'),snapshot,loop]
    mod = ast.Module(body=body,type_ignores=[])
    need(not any(isinstance(x,(ast.Import,ast.ImportFrom)) for x in ast.walk(mod)),'offline')
    return compile(mod,'offline-inner-loop','exec')


class Sim:
    """Synthetic clock and marker payloads. No driver bindings or real pointers."""
    def __init__(self, code, root, fault=None):
        self.code, self.fault = code, fault
        self.issued, self.now = 0, 0
        self.out = dict(runs=[],scope='rotation-v2, short synthetic only',simulation=True)
        self.sample = dict(C=51,flags=0,limit=400,W=115,clock=0,util=0,new_mixed=0,
                           other_engines=0,other_compute=0)
        refs = json.loads((root/'oracles.json').read_bytes())['records']
        self.outputs = {(r['kind'],r['seed']):r['outputs']['128'][0] for r in refs}
        self.out.update(context_seen=True,rechecks=[],samples=[[i*1000,self.sample] for i in range(15)],
            images={k:r['cubin_sha256'] for k,r in json.loads((root/'images.json').read_bytes())['records'].items()},
            occupancy_search=[[n,{k:[1,2,4,m] for k in host.KINDS}] for n,m in ((81920,9),(82944,8))])

    def clock(self):
        self.now += 100
        return self.now

    def read(self):
        z = self.sample.copy()
        if self.issued and self.fault == 'heat':
            z['C'] = 63
        return z

    def launch(self, name, f, grid, a, b, nt, c, d, mem, stream, argv, extra):
        self.issued += 1
        _, _, _, _, p, detail = self.g['plan']
        need((name,f,grid,nt,mem,argv[-2:]) ==
             ('cuLaunchKernel',self.g['kind'],170*p,256//p,82944//p,(128,detail)), 'launch')
        self.now += {'long':149999900,'session':host.LIMIT,'total':7000000}.get(self.fault,5000000)

    def marker(self):
        z = np.full((1360,129,4),0xa5a5a5a5,dtype='<u4')
        ix = np.arange(129) if self.g['detail'] else np.array([0,128])
        z[:,ix,0] = 1 + ix*30000
        z[:,ix,1] = 0
        z[:,ix,2] = np.arange(1360)[:,None]//8
        z[:,ix,3] = ix
        if self.fault == 'bad partial':
            z[0,-1,3] += 1
        if self.fault == 'migration':
            z[1,-1,2] = 1
        if self.fault == 'unwritten':
            z[10,20,1] = 1
        return z.tobytes()

    def run(self):
        noop = lambda: None
        ident = lambda x:x
        f = self.fault
        for kind in host.KINDS:
            spent = 0
            for seed in host.SEEDS:
                value = self.outputs[kind,seed]
                fake = SimpleNamespace(guard=noop,read=self.read,mixed=set(),all=[[0,self.sample]],
                    clients=lambda label:{2} if f=='client' and self.issued else set())
                self.g = dict(watch=fake,np=np,need=need,host=host,seed=seed,kind=kind,total=82944,
                    SETS=host.SEEDS,SPLITS=host.BLOCKS,N=340,WARPS=1360,POISON=0xa5a5a5a5,
                    ap=0,bp=0,dest=0,marker=0,stream=0,ro=noop,rc=noop,sync=noop,cu=self.launch,
                    fun={kind:kind},J=int,P=SimpleArray(),c=SimpleNamespace(addressof=ident),
                    clock=self.clock,start=0,out=self.out,os=SimpleNamespace(getpid=lambda:1),
                    quiet=SimpleNamespace(competing=lambda:bool(self.issued and f=='competition')),
                    owner=lambda:not(self.issued and f=='revoked'),spent=spent,
                    expected={128:(0,value,np.broadcast_to(np.arange(129),(1360,129)))},
                    readmarker=self.marker,readout=lambda:'bad' if f=='output' else value)
                self.g['sc'] = SimpleNamespace(digest=ident,validate=lambda *a:self.g['validate'](*a))
                exec(self.code,self.g)
                spent = self.g['spent']
        self.out['elapsed_ns'] = self.now
        return self.out


class SimpleArray:
    def __mul__(self, n):
        return lambda *a:a


def controls(front):
    code = isolated_loop(front)
    for mode,reason,n in [('revoked','external workload',1),('competition','external workload',1),
                         ('client','new client',1),('heat','health',1),('output','output mismatch',1),
                         ('migration','unsupported placement',1),('bad partial','partial accumulator',1),
                         ('unwritten','unexpected sample writes',1),('long','screen cap',1),
                         ('session','time budget',1),('total','screen cap',143)]:
        sim = Sim(code,front,mode)
        reject(sim.run,reason)
        need(sim.issued == n, 'extra work after failure')
    out = Sim(code,front).run()
    host.audit(np,out,front)
    need(len(out['runs']) == 288 and sum(r['plan'][3] < 0 for r in out['runs']) == 32,'count')
    for key,bad,reason in [('output','x','output'),('pre',dict(C=63,limit=400,flags=0),'health'),
                           ('post',dict(C=56,limit=399,flags=0),'health'),
                           ('post',dict(C=56,limit=400,flags=8),'health'),
                           ('kind','fp4','arm identity'),('requested',8,'arm identity'),
                           ('plan',out['runs'][1]['plan'],'physical order'),('pre_ns',-1,'timeline'),
                           ('shared',81920,'geometry'),('placement',{},'placement'),
                           ('digest','x','marker bytes')]:
        row = out['runs'][0]
        saved,row[key] = row[key],bad
        reject(lambda:host.audit(np,out,front),reason)
        row[key] = saved
    reject(lambda:host.audit(np,dict(out,elapsed_ns=host.LIMIT),front),'session')
    reject(lambda:host.audit(np,dict(out,context_seen=False),front),'monitor')
    reject(lambda:host.timing(999999999,1),'screen cap')
    reject(lambda:host.audit(np,dict(out,runs=out['runs'][:1]),front),'zip()')
    # Mock the stream in memory so there is never a complete artificial file.
    class Lines:
        def __init__(self, end):
            self.end = end
            self.rows = iter(out['runs'])
            self.first = True

        def readline(self):
            if self.first:
                self.first = False
                meta = {k:v for k,v in out.items() if k not in ('runs','simulation')}
                return json.dumps(dict(meta,script='0'*64,host=sha256(Path(host.__file__).read_bytes()).hexdigest()))
            return json.dumps(next(self.rows,dict(complete=self.end,count=288)))

        def read(self, size):
            return b''

    def read(end, pin):
        with patch.object(gzip, 'open', return_value=nullcontext(Lines(end))):
            return host.replay(np,None,front,pin)
    reject(lambda:read(False,'0'*64),'receipt footer')
    reject(lambda:read(True,'1'*64),'receipt header')
    need(read(True,'0'*64)==host.audit(np,out,front),'in-memory replay')
    # Only an explicitly incomplete synthetic fragment is written, in a temporary directory.
    with TemporaryDirectory() as d:
        p = Path(d)/'partial.gz'
        tiny = dict(complete=False,simulation=True,runs=out['runs'][:2])
        host.save(p,tiny)
        with gzip.open(p) as f:
            need(json.loads(list(f)[-1]) == dict(count=2,complete=False),'incomplete')
        try:
            host.save(p,tiny)
        except FileExistsError:
            pass
        else:
            raise AssertionError('overwritten')
    print('288 simulated dispatches, 11 stop controls and 17 replay rejection checks, no device')


if __name__ == '__main__':
    need(len(sys.argv)==2 and sys.flags.isolated and sys.dont_write_bytecode,
         'python -I -B test_rotated.py RELEASE')
    root = Path(sys.argv[1]).resolve()
    plans()
    history(root)
    controls(root/entry.FRONT)
