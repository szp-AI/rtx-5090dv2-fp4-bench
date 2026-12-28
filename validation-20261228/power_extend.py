"""One bounded secondary observation of the existing GPU. No CUDA, clock,
mining, account or network interface. Always stop on a local stop request.
"""
from pathlib import Path
import time,datetime,sys,os,hashlib,csv,json,importlib.util
B=1_000_000_000
STEP=999_713_000
PIN='e8ff2b96aa69f6765651378983805fb358351a941c5f0cffec41da8a72dfd143'
def load(path):
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=PIN:raise ValueError('reviewed sampler')
    spec=importlib.util.spec_from_file_location('passive_observer',path)
    data=importlib.util.module_from_spec(spec)
    exec(compile(raw,str(path),'exec'),data.__dict__)
    return data
def main():
    given,dest,utc=sys.argv[1:]
    path=Path(given).resolve();target=Path(dest).resolve();src=load(path)
    cutoff=int(datetime.datetime.fromisoformat(utc).timestamp())*B
    if not 1800*B<cutoff-time.time_ns()<60000*B or target.exists():raise ValueError('time/output')
    target.mkdir();stop=target/'stop-observation'
    with src.device() as (t,wall,sample):
        duration=(cutoff-wall+STEP-1)//STEP
        doc=dict(step_ns=STEP,duration=duration,utc_origin_ns=wall,reader_sha256=PIN,logger_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
        with (target/'method.json').open('x',encoding='ascii') as f:json.dump(doc,f,separators=(',',':'))
        with (target/'power.csv').open('x',encoding='ascii',newline='') as f:
            w=csv.writer(f,lineterminator='\n');w.writerow(src.columns)
            n=0;idx=0;last=0
            while idx<=duration and not stop.exists():
                left=t+idx*STEP-time.perf_counter_ns()
                if left>0:time.sleep(left/1e9)
                a,b,c,e,*values=sample()
                if not (0<=a<=b<=c and e>=last):raise ValueError('timing or energy')
                if not idx:e0=e
                w.writerow([idx,a,b,c,e-e0,*values]);f.flush()
                n+=1;last=e
                if idx==0:print('Read-only NVML overlapping acquisition',duration,'intervals',values[:2],flush=True)
                if idx==duration:break
                idx=min(duration,max(idx+1,(time.perf_counter_ns()-t)//STEP+1))
    print('Stopped',n,round(c/1e9,4),'s',flush=True)
if __name__=='__main__':main()
