"""A fresh, complete confirm pair. Resolve newly created non-compute PDH rows
before dispatching further work. The benchmark clock never pauses. This does
not certify absence of sub-sample WDDM desktop activity.
"""
import sys,time,math,json,gzip,hashlib
from pathlib import Path
from contextlib import ExitStack
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
import repeat_confirm as prior
from repeat_confirm import p
import check_engine as engine
need=p.check
def compute(key):return 'compute' in key or 'cuda' in key

def classify(current,previous):
    need(current,'empty PDH result')
    count=0;busy=0.;work=0.
    for name,(status,value) in current.items():
        if status not in (0,1):
            need(status==0xc0000bba and bool(previous) and name not in previous and not compute(name),
                 'invalid existing or compute row')
            count+=1
            continue
        need(math.isfinite(value) and value>=0,'numerical PDH fault')
        busy+=value
        if compute(name):work+=value
    need(len(current)>count and busy<35 and work<.5,'PDH budget')
    return count,busy,work

class Monitor(p.Live):
    def __init__(self,es):
        super().__init__(es)
        self.poll=engine.reader(es)
        self.previous=set()
        self.rechecks=[]
        self.engine=self.fresh
    def clients_ok(self):
        need(not p.quiet.competing(),'other task')
        ext=self.clients('Compute')-{p.os.getpid()}
        need(not (ext-self.clients('Graphics')),'new CUDA task')
        z=self.read()
        need(z['C']<65 and z['limit']==400 and not z['flags']&232,'power or thermal')
    def fresh(self):
        now=self.poll()
        count,load,work=classify(now,self.previous)
        self.previous=set(now)
        if not count:return load,work
        self.clients_ok()
        # Do not substitute a zero, skip a sample, or remove this time from the interval.
        begin=time.perf_counter_ns()
        time.sleep(.09)
        other=self.poll()
        more,b,c=classify(other,self.previous)
        self.previous=set(other)
        self.clients_ok()
        wait=time.perf_counter_ns()-begin
        need(more==0 and 0<wait<350000000,'unresolved PDH rows')
        self.rechecks.append(dict(sample=len(self.all),wait_ns=wait,new_noncompute_rows=count,
           valid_load_before=load,valid_load_after=b,compute_before=work,compute_after=c))
        return max(load,b),max(work,c)

def negative():
    older={'a'}
    new={'a':(0,0.),'new':(0xc0000bba,0.)}
    need(classify(new,older)==(1,0.,0.),'new row')
    for case in [{'a':(0xc0000bba,0.)}, {'a':(0,0.),'compute':(0xc0000bba,0.)},
                 {'a':(0,0.),'cuda':(0,1.)}, {'a':(0,40.)}, {'a':(1,float('nan'))},
                 {'a':(0,-1.)}, {}, {'a':(0,0.),'new':(7,0.)}]:
        try:classify(case,older)
        except RuntimeError:continue
        raise ValueError('bad row was not rejected')
    print('PDH negative controls 8/8',flush=True)
def main(dest):
    negative()
    prior.main(here/'batch01',None,False)
    def load(d,key):return json.loads(gzip.decompress((here/d/(key+'.json.gz')).read_bytes()))
    failed=load('batch02','sparse-confirm-failed')
    need(failed['reason']=='invalid engine row' and failed['stage']=='confirm' and
        failed['kind']=='sparse' and not load('batch02','observer-repeat')['complete'],'retry metadata')
    if not dest:return
    winner=load('batch01','sparse-screen')['summary']['candidate']
    dest.mkdir(exist_ok=False)
    print('READY FOR FRESH CONFIRM',p.now(),flush=True)
    limit=time.monotonic()+180
    while p.quiet.competing():
        need(time.monotonic()<limit,'busy')
        time.sleep(.4)
    with ExitStack() as es:
        w=Monitor(es); start=time.monotonic(); done=False
        try:
            w.ready()
            need(w.card==load('batch01','sparse-steady')['device'],'setup mismatch')
            p.test_one(dest,w,'sparse','confirm',winner)
            done=True
        finally:
            p.record(dest/'observer-repeat.json.gz',dict(complete=done,elapsed_s=time.monotonic()-start,
                samples=w.all,seen_self=w.seen_self,script=p.ME,end=p.now(),rechecks=w.rechecks,
                caller=p.sha(Path(__file__).read_bytes()),engine=p.sha((here/'check_engine.py').read_bytes())))
            print('GPU RELEASED',p.now(),'PDH rechecks',len(w.rechecks),flush=True)
if __name__=='__main__':
    need(len(sys.argv)==1 or len(sys.argv)==3 and sys.argv[1]=='--device','--device <fresh directory>')
    main((here/sys.argv[-1]) if len(sys.argv)>1 else None)
