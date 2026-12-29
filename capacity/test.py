"""CPU-only full synthetic receipt replay and driver stub. Run with -I -B."""
import argparse
import gzip
from contextlib import ExitStack
from importlib import import_module
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from prepare import build, digest, need
import legacy


def accepts(fn):
    try:
        fn()
        return True
    except (ValueError, KeyError):
        return False


def stub(dev, arm, n):
    # No DLL lookup. Only the exact resource queries in card() return data.
    class Driver:
        def __getattr__(self, key):
            def call(*args):
                if key == 'cuDeviceGetCount':
                    args[0]._obj.value = 1
                elif key == 'cuDeviceGetAttribute':
                    args[0]._obj.value = {16:170,75:12,76:0,10:32,39:1536}[args[1]]
                elif key == 'cuFuncGetAttribute':
                    need(args[1]==4, 'attribute')
                    args[0]._obj.value = arm['reg']
                elif key == 'cuOccupancyMaxActiveBlocksPerMultiprocessor':
                    need(args[2]==arm['nt'] and args[3].value==0,'occupancy query')
                    args[0]._obj.value = n
                elif key == 'cuMemGetInfo_v2':
                    args[0]._obj.value = 3*2**30
                else:
                    need(key in {'cuInit','cuDevicePrimaryCtxRetain','cuCtxSetCurrent',
                         'cuStreamCreate','cuEventCreate','cuModuleLoadData','cuModuleGetFunction',
                         'cuModuleUnload','cuEventDestroy_v2','cuStreamDestroy_v2',
                         'cuDevicePrimaryCtxRelease_v2'},'unexpected call')
                return 0
            return call
    mock = SimpleNamespace(sizeof=dev.c.sizeof,WinDLL=lambda path:Driver())
    with patch.object(dev,'sys',SimpleNamespace(platform='win32')), patch.object(dev,'c',mock):
        with ExitStack() as stack:
            try:
                result=dev.card(stack,{'test':dict(arm,image=digest(b'stub'))},{'test':b'stub'},HERE)
            except ValueError as e:
                need(str(e)=='register capacity','unexpected failure')
                return False
            need(result[5]=={'test':n},'driver stub')
            return True


def examine(rev,fixed):
    root = Path.cwd()/rev
    sys.path.insert(0,str(root))
    extra = None
    if rev=='r61':
        import test_balance, review, balance
        plan,doc,link,proof,second = test_balance.build()
        extra = dict(link=link,second=second)
        run = lambda: review.validate(plan,doc)
        paired = lambda: balance.validate(plan,doc,link,proof,second)
        paired()
        doc['device_capacity']['q0']=second['device_capacity']['q0']=4
        need(accepts(paired) != fixed,'linked impossible capacity')
        doc['device_capacity']['q0']=3
        second['device_capacity']['q0']=3.0
        need(accepts(paired) != fixed,'secondary type')
        second['device_capacity']['q0']=3
        suffix = ''
    else:
        suffix = {'r62':'12','r63':'24'}[rev]
        t = import_module('test'+suffix)
        plan = t.t.frozen()
        doc = t.synthetic(plan,30_000_000)
        run = lambda: t.audit.replay(plan,doc)
        score = run()
        need(score['signal'] and score['eligible'] and score['qualification'] is None,'control')
    import device
    run()
    def supplemental():
        pack = lambda obj: gzip.compress(json.dumps(obj).encode(),compresslevel=1,mtime=0)
        raw = pack(doc)
        linked = None
        if extra:
            linked = pack(dict(second, screen_sha256=digest(raw)))
        return legacy.inspect(root.parent,rev,raw,linked)

    if not fixed:
        need(supplemental()['below_bound']==0,'legacy baseline')
        if extra:
            second['device_capacity']['q0']=3.0
            need(not accepts(supplemental),'legacy paired type')
            second['device_capacity']['q0']=3
    seen = []
    for tag,arm in plan['arms'].items():
        saved=doc['device_capacity'][tag]
        ceiling=min(1536//arm['nt'],65536//(arm['reg']*arm['nt']))
        need(saved==ceiling==arm['blocks'],'control capacity')
        for n in range(1,1536//arm['nt']+1):
            doc['device_capacity'][tag]=n
            if not fixed:
                need(accepts(lambda: legacy.bounds(plan['arms'],doc['device_capacity']))==
                     (n<=ceiling),'legacy bound')
            ok=accepts(run)
            need(ok==(not fixed or n<=ceiling),'Python receipt')
            need(stub(device,arm,n)==ok,'driver stub')
            seen.append([tag,n,ok])
        doc['device_capacity'][tag]=saved
    if not fixed:
        doc['device_capacity']['q0']=4
        if extra:
            second['device_capacity']['q0']=4
        need(not accepts(supplemental),'linked or single legacy overflow')
        doc['device_capacity']['q0']=3
        if extra:
            second['device_capacity']['q0']=3
    caps = doc.pop('device_capacity')
    need(not accepts(run),'missing census')
    doc['device_capacity']=caps
    # Each process runs in a new disposable copy. Keep original files untouched.
    original=root/('independent'+suffix+'.cjs')
    with (root/'probe.cjs').open('xb') as f:
        f.write(original.read_bytes()+b'\n;\n'+(HERE/'probe.cjs').read_bytes())
    data=json.dumps(dict(doc=doc,rev=rev,fixed=fixed,extra=extra)).encode()
    out=subprocess.check_output(['node','--permission','--allow-fs-read=.',rev+'/probe.cjs'],
                                input=data,timeout=90)
    need(json.loads(out.splitlines()[-1])==seen,'Python/Node disagreement')
    print(json.dumps(dict(tested=len(seen),admitted=sum(ok for _,_,ok in seen),
                          rejected=sum(not ok for _,_,ok in seen))))


def test(src):
    report=dict(synthetic=True,driver_stub=True,device_run=False,qualification=None)
    for fixed in (False,True):
        label='revised' if fixed else 'original'
        report[label]={}
        with TemporaryDirectory() as tmp:
            root=Path(tmp)/'copy'
            build(src,root,fixed)
            for rev in ('r61','r62','r63'):
                out=subprocess.check_output([sys.executable,'-I','-B',str(HERE/'test.py'),
                    '--worker',rev,label],cwd=root,timeout=120)
                report[label][rev]=json.loads(out)
                (root/rev/'probe.cjs').unlink()
    return report


if __name__=='__main__':
    need(sys.flags.isolated and sys.dont_write_bytecode,'python -I -B')
    if sys.argv[1:2]==['--worker']:
        examine(sys.argv[2],sys.argv[3]=='revised')
    else:
        cli=argparse.ArgumentParser(description=__doc__)
        cli.add_argument('release',type=Path)
        cli.add_argument('--check',action='store_true')
        args=cli.parse_args()
        data=test(args.release)
        if args.check:
            need(json.loads((HERE/'results.json').read_bytes())==data,'counts')
            print('Matched synthetic capacity tests in both languages and the driver stub.')
        else:
            print(json.dumps(data,indent=2))
