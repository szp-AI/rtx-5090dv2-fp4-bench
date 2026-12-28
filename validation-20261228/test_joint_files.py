"""Run a complete synthetic dual-file replay in Python and Node.
Synthetic logs stay in a temporary directory, never in measurement files.
"""
from pathlib import Path
import sys,subprocess,json,csv,gzip,tempfile
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import test_power_window as test,coincident_day as c,power_window as p
from prl_review import WORK,require
def write_json(f,q):
    b=json.dumps(q,separators=(',',':')).encode()
    f.write_bytes(gzip.compress(b,mtime=0) if f.suffix=='.gz' else b)
def data(d):
    n=test.W//p.B
    x,y,a,b=test.example(8)
    cut=18000
    # Simulate a local jump before the overlap while keeping all energy increments.
    for j in range(cut,len(x)):x[j][15]-=11*p.B
    for i,(name,rows,origin) in enumerate([('left',x,n*p.B),('right',y,b[0]-y[0][15]-11*p.B)]):
        t=d/name;t.mkdir()
        meta=dict(reader_sha256=p.READER,utc_origin_ns=origin,step_ns=p.STEPS[i],duration=rows[-1][0])
        if i:meta['logger_sha256']=p.SECONDARY
        with (t/'power.csv').open('w',newline='') as f:
            w=csv.writer(f,lineterminator='\n')
            w.writerow(p.NVML);w.writerows(rows)
        write_json(t/'method.json',meta)
    end=86580
    marks=sorted([86486,86490,86491,86491,86493,86496,86499,86503,100,102,102]+list(range(12,end,30)))
    reports=[[j,2800,sum(v<=j for v in marks),0,56,50,400,14000,2800,900] for j in range(0,end+1,60)]
    doc=dict(schema='peakminer-numeric-1',unit=WORK,parts=[dict(first=0,last=end,version='synthetic',
        jobs=[1],reports=reports,outcomes=[[k,'ok',50,None] for k in marks])])
    log=d/'test.json.gz';write_json(log,doc)
    day=p.evaluate(d/'left',d/'right',(n+1)*p.B)
    write_json(d/'energy.json',day)
    q=c.build(log,n-100,d/'left',d/'right',n+1,day);r=c.verify(q)
    require(q['jumps']==[1,0] and r['limit_checks'],'clock or energy')
    require(q['utc_accepted']>q['elapsed_accepted'][0][1],'UTC and monotonic are distinct')
    target=d/'public.json';write_json(target,q)
    args=['node','--permission','--allow-fs-read='+str(root),'--allow-fs-read='+str(d),str(root/'coincident_check.cjs'),
          str(log),str(n-100),str(d/'left'),str(d/'right'),str(n+1),str(d/'energy.json'),str(target)]
    subprocess.run(args,check=True)
    q['elapsed_accepted'][0][0]-=1
    write_json(target,q)
    f=subprocess.run(args,capture_output=True)
    require(f.returncode and b'AssertionError' in f.stderr,'changed count')
    print('Synthetic clock rollback verified. Corrupted count rejected.')
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as name:data(Path(name))

