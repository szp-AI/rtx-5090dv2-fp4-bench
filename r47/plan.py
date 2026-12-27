"""Host-only schedule enumeration for GB202 on Windows. No CUDA context or capture."""
from pathlib import Path
from itertools import combinations,permutations
from contextlib import contextmanager
import os,json,gzip,hashlib,sys,ctypes as c
here=Path(__file__).resolve().parent
libs={
 'cupti64_2026.2.0.dll':'b9801f0da0c72d794c73468cfa7faa567b1c3ff6d64359b050d0bea3d45cad46',
 'nvperf_host.dll':'a4bc193c57361dd7efc5249c87f04c21bfec095903c50b2ac5a4e25fa60d1fea',
 'nvperf_target.dll':'795c9594835abf39f0930fa03b3ce04428e32df6a757c68401c8b075da44e610',
 'pcsamplingutil.dll':'a387aba4be91d8f12c6f712b5a10b8a68110a5c6fbb6f41c925b1eab09ebc2c3',
 'checkpoint.dll':'aea4aad74a06031d4a1c87bb7e9c08e522d1d5a45b592f369dd85328ee8fd2b0'}
metrics=dict(E='sm__cycles_elapsed',A='sm__cycles_active',T='sm__inst_executed_pipe_tensor',
    R='smsp__warps_eligible',B='smsp__warps_issue_stalled_barrier',P='sm__pipe_tensor_cycles_active',
    W='smsp__warps_active',I='sm__issue_active',L='smsp__warps_issue_stalled_long_scoreboard',
    M='smsp__warps_issue_stalled_math_pipe_throttle',S='smsp__warps_issue_stalled_short_scoreboard',
    V='smsp__inst_executed_pipe_tensor',F='smsp__warps_issue_stalled_membar',
    X='smsp__warps_issue_stalled_wait',D='smsp__warps_issue_stalled_dispatch_stall',
    C='smsp__warps_issue_stalled_misc',N='smsp__warps_issue_stalled_no_instruction')
chip='GB202'
def need(x,why):
    if not x:raise ValueError(why)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def serial(x):return json.dumps(x,allow_nan=False,separators=(',',':')).encode()
def trials():
    choice='TRBPWILMS'
    first=['EA'+''.join(q) for n in range(len(choice)+1) for q in combinations(choice,n)]
    orders=[''.join(q) for q in permutations('EATRB')]
    extras=[]
    for instr in 'TV':
        for wait in 'BLMSFXDCN':
            for prefix in ['', 'EA']:
                extras.extend(prefix+instr+'R'+wait+add for add in ('','P','W','I'))
                extras.extend([prefix+instr+wait,prefix+'R'+wait])
    extras.extend(metrics)
    extras+=[''.join(g[::-1]) for g in first if {'T','R'}<=set(g)]
    return list(dict.fromkeys(first+orders+extras))
U,P,I,S=c.c_size_t,c.c_void_p,c.c_int,c.c_char_p
def layout(name,*fields):
    return type(name,(c.Structure,),{'_fields_':[('size',U),('reserved',P)]+[(f'x{i}',x) for i,x in enumerate(fields)]})
start=layout('start',I,S,P,P,S)
stop=layout('stop',P)
add=layout('add',P,c.POINTER(S),U)
length=layout('length',P,U)
image=layout('image',P,U,P)
passes=layout('passes',U,P,U)
props=layout('props',P,S,S,S,S,I,I)
def param(t,*items):
    key,kind=t._fields_[-1]
    return t(getattr(t,key).offset+c.sizeof(kind),None,*items)
funcs={'Initialize':start,'Deinitialize':stop,'ConfigAddMetrics':add,'GetConfigImageSize':length,
       'GetConfigImage':image,'GetNumOfPasses':passes,'GetMetricProperties':props}
class Planner:
    def __init__(self,lib):
        self.f={}
        for k,t in funcs.items():
            f=getattr(lib,'cuptiProfilerHost'+k)
            f.argtypes=[c.POINTER(t)]
            f.restype=I
            self.f[k]=f
    def query(self,k,*v):
        q=param(funcs[k],*v)
        rc=self.f[k](c.byref(q))
        if rc:raise RuntimeError(k+' returned '+str(rc))
        return q
    @contextmanager
    def handle(self,mode):
        need(mode in (0,1),'mode')
        h=self.query('Initialize',mode,chip.encode('ascii'),None,None,None)
        need(h.x3,'host object')
        try:yield h.x3
        finally:self.query('Deinitialize',h.x3)
    def describe(self,mode):
        details={}
        with self.handle(mode) as obj:
            for symbol,name in metrics.items():
                p=self.query('GetMetricProperties',obj,(name+'.sum').encode())
                # Store only units and yes/no checks on the descriptions.
                v=p.x2.decode('ascii').lower()
                flags=[term for term in ('cta barrier','memory barrier','fixed latency','tensor pipe',
                                           'eligible to issue','execution pipe','warp sync','syncwarp') if term in v]
                details[symbol]=[p.x3.decode('ascii'),p.x4.decode('ascii'),p.x5,p.x6,flags]
        return details
    def evaluate(self,mode,key):
        need(key and len(set(key))==len(key) and set(key)<=metrics.keys(),'labels')
        with self.handle(mode) as obj:
            names=(S*len(key))(*[(metrics[l]+'.sum').encode() for l in key])
            self.query('ConfigAddMetrics',obj,names,len(key))
            n=self.query('GetConfigImageSize',obj).x1
            need(0<n<=16*1024**2,'size')
            mem=c.create_string_buffer(n)
            self.query('GetConfigImage',obj,n,c.cast(mem,P))
            count=self.query('GetNumOfPasses',n,c.cast(mem,P)).x2
            need(0<count<=128,'pass count')
            return [count,n]
def generate(folder):
    need(sys.platform=='win32' and c.sizeof(P)==8,'Windows x64')
    folder=Path(folder).resolve()
    for name,h in libs.items():need(sha(folder/name)==h,'library '+name)
    keys=trials()
    data=dict(chip=chip,device_capture=False,availability_image=False,library=next(iter(libs.values())),
        source=sha(here/'plan.py'),metrics={k:v+'.sum' for k,v in metrics.items()},plans={})
    with os.add_dll_directory(str(folder)):
        lib=c.WinDLL(str(folder/next(iter(libs))))
        a=Planner(lib)
        for i,kind in enumerate(('range','pm_sampling')):
            info=a.describe(i)
            rows={k:a.evaluate(i,k) for k in keys}
            data['plans'][kind]=dict(info=info,rows=rows)
    return data
if __name__=='__main__':
    if len(sys.argv)!=3:raise SystemExit('plan.py DIRECTORY_OF_TRUSTED_CUPTI_13_3_35 NEW_RESULT.json.gz')
    path=Path(sys.argv[2])
    need(not path.exists() and path.name.endswith('.json.gz'),'new destination')
    body=serial(generate(sys.argv[1]))
    with path.open('xb') as f:f.write(gzip.compress(body,mtime=0))
    need(gzip.decompress(path.read_bytes())==body,'save')
    print('Host plans',2*len(trials()),'uncompressed digest',hashlib.sha256(body).hexdigest())
