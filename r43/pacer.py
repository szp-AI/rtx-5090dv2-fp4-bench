"""Keep the original clock, work, five readers, slot limit and verification.
Experimental change: finish a relative wait with a bounded QPC loop.
"""
from pathlib import Path
import ctypes as c,sys,time,os,json
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import pipeline as run
from frames import check,PERIOD,L,sha
from audit_host import audit
BASE=run.wait_till
class Waiter:
    def __init__(self,slack):
        check(0<=slack<=2500000,'wait margin')
        self.slack=slack
        self.dll=c.CDLL(str(root/'jitter.dll'))
        self.end=self.dll.await_ns
        self.end.argtypes=[c.c_uint32]
        self.end.restype=c.c_int
        check(self.end(2500001)==0,'long wait must fail')
    def wait(self,target):
        if not self.slack:return BASE(target)
        while (left:=target-run.CLOCK())>self.slack:time.sleep((left-self.slack)*1e-9)
        while (left:=target-run.CLOCK())>0:check(self.end(left)==1,'timer')
def execute(out,plan,buf,lock,label,count,slack):
    path=out/(label+'.npz')
    worker=Waiter(slack)
    mode='heldout' if count==L else 'paced-pilot'
    run.wait_till=worker.wait
    try:
        stamp=time.process_time_ns()
        run.trial(plan,buf,path,count,0,PERIOD,12000000,mode)
        process=time.process_time_ns()-stamp
    finally:run.wait_till=BASE
    d=audit(path,lock)
    return dict(name=label,slack_ns=slack,process_ns=process,
        data={k:v for k,v in d.items() if k!='checked_blocks'})
def pilot(out):
    out.mkdir(exist_ok=False)
    arms=[0,1250000,1250000,0]
    entries=[]
    for side in range(2):
        p=run.make_plan()
        raw=run.pilot_lock(run.Engine(p['nonce'],run.weights(p['seed'])),p,64)
        lock=out/f'expected{side}.bin'
        lock.write_bytes(raw)
        for j,v in enumerate(arms):
            entries.append(execute(out,p,raw,lock,f's{side}r{j}',64,v))
        arms=[1250000-x for x in arms]
    return entries
def main():
    check(len(sys.argv)==3 and sys.argv[1]=='pilot','pilot NEW_FOLDER')
    run.background();run.fixtures()
    path=Path(sys.argv[2])
    results=pilot(path)
    r=dict(files={k:sha((root/k).read_bytes()).hex() for k in
           ['pipeline.py','pacer.py','jitter.c','jitter.dll']},entries=results)
    (path/'timing.json').write_bytes(json.dumps(r,indent=2).encode())
    for z in results:
        d=z['data'];s=d['stats_ns']
        print(z['name'],z['slack_ns'],s['start_lag']['p99'],s['release_to_end']['median'],
            d['service_over_period'],d['after_due'],round(z['process_ns']/d['elapsed_ns'],3))
if __name__=='__main__':main()
