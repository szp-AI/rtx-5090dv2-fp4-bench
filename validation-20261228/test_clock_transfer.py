"""Reconstruct altered schedules through both readers and count every factor combination directly."""
from pathlib import Path
import subprocess,sys,json
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
import clock_transfer as t
def faults(n):
    start=1 if n==78 else 3
    yield ['complete'],False
    yield ['plan'],'wrong'
    yield ['seen'],False
    for k in (12,28,44,12+48*start+16,12+48*start+47,-1):
        for name,bad in [('slot',16),('index',9),('tag','other'),('words',0),
                         ('boundaries',False),('errors',1),('wall_ns',1)]:
            yield ['rows',k,name],bad
    g=['groups',start]
    for key,bad in [('dropped',1),('manual',False),('passes',2)]:
        yield g+[key],bad
    yield g+['metrics',1],'other'
    yield g+['planned',0],'missing'
    yield g+['event_ns',0],1
    yield g+['raw',0,'name'],'wrong'
    for i,val in ((0,1),(1,0),(2,t.OPS//32768-1),(1,1.5),(2,False)):
        yield g+['raw',0,'counters',i],val
def rejected(q,n):
    f=t.study71 if n==71 else t.study78
    checks=[]
    for path,value in faults(n):
        v=q
        for k in path[:-1]:v=v[k]
        key=path[-1]
        prev=v[key]
        v[key]=value
        try:
            f(q)
        except (ValueError,AssertionError,KeyError):checks.append([n,path,value])
        else:raise ValueError(path)
        finally:v[key]=prev
    return checks
def full(data,report):
    # Enumerate the Cartesian product directly at the threshold for both clocks.
    a=[x['A'] for x in data if 'A'in x]
    ops=t.OPS
    total=0
    for k in ['wall_ns','event_ns']:
        model=report['clocks'][k]['pooled']['near']
        ppm=model['first_possible_ppm']
        rates=[(ops*x['E'],3352000*min(r[k]for r in x['trio'][::2]))for x in data]
        for tol in (ppm-1,ppm,25000):
            hits=0
            for x,y in rates:
                lo=x*(1000000+tol)
                hi=y*(1000000-tol)
                hits+=sum(lo>=hi*v for v in a)
            t.need([hits==0,hits>0,hits==model['possible'][3]][[ppm-1,ppm,25000].index(tol)],'integer boundary')
            total+=len(a)*len(rates)
    return total
if __name__=='__main__':
    folder=Path(sys.argv[1]).resolve()
    x,y=t.load(folder)
    tasks=rejected(x,71)+rejected(y,78)
    script="""const a=require('node:assert/strict'),s=require('./clock_transfer.cjs')
    const data=s.load(process.argv[1]),tests=JSON.parse(require('node:fs').readFileSync(0))
    for(const [n,path,value]of tests){
      const d=data[n===71?0:1]
      let p=d
      for(let i of path.slice(0,-1))p=p[i<0?p.length+i:i]
      const k=path.at(-1),old=p[k]
      p[k]=value
      try{a.throws(()=>s.readings(d,n))}finally{p[k]=old}
    }
    console.log('JS rejected',tests.length)"""
    subprocess.run(['node','--permission','--allow-fs-read='+str(here),'--allow-fs-read='+str(folder),
                    '--allow-fs-read='+str(t.PUB),'-e',script,str(folder)],input=t.encode(tasks),cwd=here,check=True)
    verified=t.analysis(x,y)
    t.need(t.encode(verified)==(here/'clock_transfer.json').read_bytes(),'report')
    steps=full(t.study71(x)+t.study78(y)[0],verified)
    print('Python rejected',len(tasks),'direct comparisons',steps)
