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
    import fixed_time as plan
    initial=n+1-plan.ADDITIONAL;delta=n-100-initial
    session=doc['parts'][0];session['last']+=delta;session['jobs'][0]+=delta
    for row in session['reports']+session['outcomes']:row[0]+=delta
    doc['binding']=plan.bind(doc,initial,'33'*32)
    log=d/'test.json.gz';write_json(log,doc)
    day=p.evaluate(d/'left',d/'right',(n+1)*p.B)
    write_json(d/'energy.json',day)
    def trial(offset,shift,demo=True):
        return c.build(log,initial+offset,d/'left',d/'right',n+1+shift,day,demo=demo)
    q=trial(0,0);r=c.verify(q,doc['binding']['plan'])
    for off,move,test_mode in [(3,0,True),(3,3,True),(0,-1,True),(0,0,False)]:
        try:trial(off,move,test_mode)
        except ValueError:pass
        else:raise AssertionError('shift accepted')
    require(q['jumps']==[1,0] and r['limit_checks'],'clock or energy')
    require(q['utc_accepted']>q['elapsed_accepted'][0][1],'UTC and monotonic are distinct')
    target=d/'public.json';write_json(target,q)
    args=['node','--permission','--allow-fs-read='+str(root),'--allow-fs-read='+str(d),str(root/'coincident_check.cjs'),
          str(log),str(initial),str(d/'left'),str(d/'right'),str(n+1),str(d/'energy.json'),str(target),'--synthetic']
    subprocess.run(args,check=True)
    def reject(v):
        probe=subprocess.run(v,capture_output=True)
        require(probe.returncode and b'AssertionError' in probe.stderr,'expected Node rejection')
    reject(args[:-1])
    changed=args[:];changed[changed.index(str(initial))]=str(initial+3);reject(changed)
    for field in ['unit','counter','origin']:
        if field=='unit':doc['unit']=WORK+1
        if field=='counter':session['reports'][-1][2]+=17
        if field=='origin':doc['binding']['epoch']+=3
        if field!='origin':doc['binding']=plan.bind(doc,initial,'33'*32)
        write_json(log,doc)
        try:trial(0,0)
        except ValueError:pass
        else:raise AssertionError('bad raw input')
        reject(args)
        doc['unit']=WORK
        if field=='counter':session['reports'][-1][2]-=17
        doc['binding']=plan.bind(doc,initial,'33'*32)
        write_json(log,doc)
    q['elapsed_accepted'][0][0]-=1
    write_json(target,q)
    f=subprocess.run(args,capture_output=True)
    require(f.returncode and b'AssertionError' in f.stderr,'changed count')
    print('Synthetic clock rollback verified. Corrupted count rejected.')
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as name:data(Path(name))

