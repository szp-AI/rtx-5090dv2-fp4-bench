"""GB202 host-only PM schedules. Uses the audited R47 host helper, never a GPU context."""
from pathlib import Path
from itertools import permutations,combinations
from importlib.util import spec_from_file_location,module_from_spec
from contextlib import ExitStack
import sys,os,hashlib,gzip,json,ctypes as c
root=Path(__file__).resolve().parent
def need(x,label):
    if not x:raise ValueError(label)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def load():
    p=root.parent/'r47/plan.py'
    if not p.exists():p=root.parent/'release/r47/plan.py'
    need(sha(p)=='5bde9820f94691d4ac5cf8b7bac4631e977ba9e8691b5ffefa22e65df369d72e','R47 host module')
    q=spec_from_file_location('host47',p)
    v=module_from_spec(q);q.loader.exec_module(v)
    return v
plan=load()
extra=dict(H='sm__inst_executed_pipe_tensor_subpipe_hmma_realtime',
    J='sm__inst_executed_pipe_tensor_subpipe_imma_realtime',
    Q='sm__pipe_tensor_cycles_active_realtime',
    h='sm__pipe_tensor_subpipe_hmma_cycles_active_realtime',
    j='sm__pipe_tensor_subpipe_imma_cycles_active_realtime',
    G='sm__inst_executed_realtime',U='sm__warps_active_realtime',
    u='sm__warps_active_shader_cs_realtime',Y='sm__inst_issued')
plan.metrics.update(extra)
main='EAHJQGhj'
modes=('T','R','P','B','M','X','S','W','I','L','D','N','C','F','Y','V','TR','RB','TI','YR','PT','')
def keys():
    trials=[]
    for n in range(7):
        for group in combinations(main[2:],n):
            trials.extend('EA'+''.join(group)+tail for tail in modes)
    trials+=[''.join(p) for p in permutations('EAHJQR')]
    for mode in ('','U','u'):
        for suffix in modes:
            t=main+mode+suffix
            trials.extend((t,t[::-1],suffix+main+mode))
    for k in ('EA','EAT','EATR','EATRB','EAH','EAJ','EAHJ','EAHJR','EAHJRB'):
        trials.extend((k,k[::-1]))
    trials.extend(plan.metrics)
    return list(dict.fromkeys(trials))
def metadata(planner):
    detail={}
    with planner.handle(1) as h:
        for k,name in plan.metrics.items():
            t=planner.query('GetMetricProperties',h,(name+'.sum').encode('ascii'))
            desc=t.x2.decode('ascii').lower()
            matches=[s for s in ('hmma','qmma','omma','imma','eligible to issue','cta barrier','tensor pipe',
                                'warp instructions executed') if s in desc]
            detail[k]=[name+'.sum',t.x3.decode('ascii'),t.x4.decode('ascii'),matches]
    return detail
def generate(folder):
    need(sys.platform=='win32' and c.sizeof(c.c_void_p)==8,'requires Windows x64')
    p=Path(folder).resolve(strict=True)
    for f,h in plan.libs.items():need(sha(p/f)==h,'CUPTI file '+f)
    lib=next(iter(plan.libs))
    with os.add_dll_directory(str(p)):
        planner=plan.Planner(c.WinDLL(str(p/lib)))
        info=metadata(planner)
        rows={key:planner.evaluate(1,key) for key in keys()}
    return dict(chip=plan.chip,mode='pm_sampling',filtered=False,device_capture=False,
        library=plan.libs[lib],source=sha(Path(__file__)),info=info,rows=rows)
if __name__=='__main__':
    need(len(sys.argv)==3,'joint.py CUPTI_DIRECTORY NEW.json.gz')
    dest=Path(sys.argv[2])
    need(not dest.exists() and dest.name.endswith('.json.gz'),'new file')
    records=generate(sys.argv[1])
    buf=plan.serial(records)
    with dest.open('xb') as f:f.write(gzip.compress(buf,mtime=0))
    need(gzip.decompress(dest.read_bytes())==buf,'readback')
    print(len(records['rows']),'PM schedules',hashlib.sha256(buf).hexdigest())
