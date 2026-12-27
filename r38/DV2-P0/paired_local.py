"""Local, bounded performance experiment with no clock or miner control.
This imports the original full readback and device comparator routines. It uses
the live WDDM process census instead of historical session handoff markers.
This protocol does not provide an external power measurement or 1800 s pass.
"""
from contextlib import ExitStack
from pathlib import Path
from datetime import datetime,timezone
import os,sys,time,json,gzip,hashlib,ctypes as c,math
here=Path(__file__).resolve().parent
def check(x,msg):
    if not x:raise RuntimeError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def now():return datetime.now(timezone.utc).isoformat(timespec='milliseconds')
check(sys.flags.isolated and sys.dont_write_bytecode,'python -I -B only')
check(sha((here/'pair_trial.py').read_bytes())=='e2a0ed866b122755f61ad49ae3a1f46d34c8ad1947ad962ffea4eca382298b3c','pair_trial')
sys.path.insert(0,str(here))
import pair_trial as api
import quiet
from pair_trial import pc,REF,SEEDS,LIST,BASE
from core import P,J,ref,SYS
ME=sha(Path(__file__).read_bytes())
class Proc(c.Structure):
    _fields_=[('pid',J),('used',c.c_uint64),('gid',J),('cid',J)]

class Live:
    def __init__(self,es):
        quiet.exclusive(es)
        self.card=quiet.health()
        check(self.card['driver']=='595.79' and self.card['name']=='NVIDIA GeForce RTX 5090 D v2','device')
        self.read=quiet.meter(es)
        self.lib=c.WinDLL(str(SYS/'nvml.dll'))
        self.handle=P()
        check(self.lib.nvmlDeviceGetHandleByIndex_v2(0,ref(self.handle))==0,'device handle')
        self.engine=quiet.engines(es)
        self.all=[]
        self.last=0.
        self.mixed=None
        self.t0=time.monotonic()
        self.seen_self=False
    def clients(self,label):
        a=(Proc*512)();n=J(len(a))
        f=getattr(self.lib,'nvmlDeviceGet'+label+'RunningProcesses_v3')
        check(f(self.handle,ref(n),a)==0,'NVML client census')
        return {v.pid for v in a[:n.value]}
    def guard(self,force=False):
        t=time.monotonic()
        if not force and t-self.last<.22:return None
        check(not quiet.competing(),'other computing job or miner')
        gpu=self.clients('Compute')
        self.seen_self|=os.getpid() in gpu
        external=gpu-{os.getpid()}
        other=external-self.clients('Graphics')
        if other:
            other=other & (self.clients('Compute')-self.clients('Graphics'))
        check(not other,'dedicated external GPU job')
        if self.mixed is None:self.mixed=external
        load,comp=self.engine()
        z=self.read()
        z.update(other_engines=round(load,4),other_compute=round(comp,4),new_mixed=len(external-self.mixed))
        self.all.append([round((t-self.t0)*1e3),z])
        check(z['C']<65 and z['limit']==400,'device safety')
        check(comp<.5 and load<35.,'external GPU work above desktop budget')
        check(len(self.all)<5 or min(a[1]['other_engines'] for a in self.all[-5:])<15,'continued desktop load')
        self.last=t
        return z
    def ready(self):
        check(quiet.no_compute(),'compute in use')
        for _ in range(12):
            time.sleep(1)
            z=self.guard(force=True)
            check(z['util']<25 and z['W']<170 and z['C']<60,'card busy')
        check(quiet.no_compute(),'GPU client appeared')
        print('WDDM IDLE, 12 checks',z,now(),flush=True)

def record(path,data):
    raw=json.dumps(data,separators=(',',':'),allow_nan=False).encode('utf8')
    with path.open('xb') as f:f.write(gzip.compress(raw,compresslevel=3,mtime=0))
    check(json.loads(gzip.decompress(path.read_bytes()))==data,'serialization')

def precompute():
    api.checks()
    db={}
    for kind in LIST:
        for seed in SEEDS:
            a,y,refcase=pc.dataset(kind,seed)
            check(refcase==REF['cases'][kind+str(seed)],'reference identity')
            check(y.size==refcase['words'],'reference size')
            for x in a+[y]:x.flags.writeable=False
            db[kind,seed]=(a,y,refcase)
            print('CPU',kind,seed,y.size,refcase['expected'][:16],flush=True)
    def offline(kind,seed):
        a,y,r=db[kind,seed]
        check(sha(memoryview(y))==r['expected'] and [sha(memoryview(x)) for x in a]==r['input'],'buffer changed')
        return a,y,r
    pc.dataset=offline

def test_one(folder,watch,kind,stage,winner):
    label=kind+'-'+stage
    p=folder/(label+'.json.gz')
    print('BEGIN',label,now(),winner,flush=True)
    start=len(watch.all)
    doc=dict(scope='paired synthetic with full readback, per-launch comparator and guarded wall clock; not mining or 1800s qualification',
             kind=kind,stage=stage,images=REF['images'][kind],manifest=api.SPEC,script=api.ME,
             controller=ME,selected=winner,complete=False,rows=[],device=watch.card,
             start=now(),origin=time.perf_counter_ns())
    with ExitStack() as es:
        names={n for _,n in api.expect(kind,stage,winner)}
        state=api.context(es,kind,watch,names)
        limit=time.monotonic()+(100 if stage in ('validate','screen') else 180)
        for seed in api.starts(stage):
            try:
                with ExitStack() as scratch:api.phase(scratch,kind,seed,doc,watch,state,limit)
            except Exception as ex:
                record(folder/(label+'-failed.json.gz'),dict(kind=kind,stage=stage,reason=str(ex),
                       progress=doc.get('in_progress'),completed=len(doc['rows']),at=now()))
                raise
        doc.pop('in_progress',None)
        time.sleep(.25)
        watch.guard(force=True)
        check(quiet.health()==watch.card,'setup changed')
        doc['end']=now()
        doc['observer']=[start,len(watch.all)]
        doc['summary']=api.analyze(doc)
    doc['complete']=True
    record(p,doc)
    replay=json.loads(gzip.decompress(p.read_bytes()))
    check(api.analyze(replay)==replay['summary'],'raw replay')
    print('DONE',label,doc['summary'],now(),flush=True)
    return doc

def run(folder,mode):
    check(mode in ('screen','compare','all'),'mode')
    if mode=='compare':
        check(folder.is_dir() and not (folder/'observer-compare.json.gz').exists(),'previous screens required')
    else:folder.mkdir(exist_ok=False)
    precompute()
    print('READY FOR NORMAL PAUSE',now(),flush=True)
    cutoff=time.monotonic()+240
    while quiet.competing():
        check(time.monotonic()<cutoff,'no idle slot')
        time.sleep(.4)
    t=time.monotonic()
    status=False
    with ExitStack() as es:
        w=Live(es)
        try:
            w.ready()
            winners={}
            for stage in ['validate','screen']:
                for kind in ['integer','sparse']:
                    if mode!='compare':doc=test_one(folder,w,kind,stage,None)
                    else:
                        doc=json.loads(gzip.decompress((folder/(kind+'-'+stage+'.json.gz')).read_bytes()))
                        check(doc['controller']==ME and doc['device']==w.card and doc['complete'] and
                              doc['kind']==kind and doc['stage']==stage and doc['summary']==api.analyze(doc),'prior results')
                    if stage=='screen':winners[kind]=doc['summary']['candidate']
            if mode!='screen':
                for kind in ['integer','sparse']:
                    for stage in ['steady','confirm']:
                        check(time.monotonic()-t<740,'bounded test budget')
                        test_one(folder,w,kind,stage,winners[kind])
            status=True
        finally:
            record(folder/('observer-'+mode+'.json.gz'),dict(complete=status,elapsed_s=time.monotonic()-t,
                   seen_self=w.seen_self,samples=w.all,script=ME,end=now()))
            print('DEVICE RELEASED',now(),flush=True)
if __name__=='__main__':
    if len(sys.argv)==1:api.checks();print('CPU preflight OK',ME)
    else:run(here/sys.argv[1],sys.argv[2])
