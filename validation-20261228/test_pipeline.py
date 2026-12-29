"""Device-free clock checks. All generated cases are synthetic."""
from pathlib import Path
import sys,unittest,json,subprocess,random,copy
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
import stream_review as audit, stream_protocol as p
from test_serial import burst
MS=1_000_000
def graph(rows):
    """Independent positive-cycle test for differences of event timestamps."""
    edges=[];size=1+len(rows)*3
    for j,r in enumerate(rows):
        u,c,d=3*j+1,3*j+2,3*j+3
        lo=lambda x:max(0,x*999-2*MS)
        x,y,z=map(lo,r[7:])
        edges.extend([(0,u,r[1]*1000+x),(u,c,y),(c,d,z),
                      (d,c,-r[9]*1001-2*MS),(d,0,-1000*(r[4]+MS))])
        if j:edges.extend([(u-3,u,x),(c-3,c,y),(d-3,d,0)])
    t=[0]*size
    for _ in range(size):
        changed=False
        for i,j,delta in edges:
            if t[j]<t[i]+delta:
                changed=True;t[j]=t[i]+delta
        if not changed:return True
    return False

def example(n=16):
    rows,e=burst(n,18*MS)
    for i,r in enumerate(rows):
        r[7]=MS;r[9]=(2 if i%2 else 38)*MS
    return rows,e

def controls():
    rows,e=burst(16,18*MS)
    a=20*MS
    # Synthetic guard endpoints for this test only, not a power record.
    origin=19*a
    doc=dict(contract=dict(tag='c8x64'),capacity=3,origin_ns=origin,samples=[],checkpoints=[[i*a,-1] for i in range(len(rows)+27)])
    samples=[dict(words=p.WORDS,rounds=1 if i==0 else 32768,errors=0,
                  input_sha256=['%064x'%i,'%064x'%(i+11)],output_sha256='%064x'%(i+21)) for i in range(9)]
    doc['controls']=dict(device_run=False,samples=samples,seeds=[str((1<<63)+i) for i in range(9)])
    records=[[j,x['rounds'],x['input_sha256'],x['output_sha256'],18*MS] for j,x in enumerate(samples)]
    doc.update(before=records[:5],after=records[5:]+[records[0]])
    return doc,rows

foreign=r"""
const assert=require('node:assert/strict'),v=require('./stream_exact.cjs');
const [name,cases]=JSON.parse(require('node:fs').readFileSync(0));
for(const [args,expected] of cases){
  let ok=true;
  if(name==='controls')args.push(({c8x64:40,q0:134})[args[0].contract.tag]);
  try{v[name](...args)}catch(e){if(e.code!=='ERR_ASSERTION')throw e;ok=false}
  assert.equal(ok,expected,name)
}
"""
def dual(name,cases):
    for args,ok in cases:
        if name=='schedule':f=lambda:audit.ordered_streams(args[0])
        if name=='fifo':f=lambda:audit.fifo(*args)
        if name=='controls':f=lambda:audit.controls_fit(*args)
        try:f();result=True
        except ValueError:result=False
        if result!=ok:raise AssertionError(name)
    subprocess.run(['node','--permission','--allow-fs-read='+str(here),'-e',foreign],
        cwd=here,check=True,input=json.dumps([name,cases],separators=(',',':')).encode())

class Pipeline(unittest.TestCase):
    def test_alternating(self):
        a,e=example(90016)
        # Per-row, aggregate, and the former two-stream rules all allow this.
        p.rows_ok(a,'duration',e)
        self.assertTrue(p.threshold(len(a),e))
        self.assertRaisesRegex(ValueError,'download stream order',audit.ordered_streams,a)
        self.assertFalse(graph(a[:3]))
        cases=[([copy.deepcopy(a[:16]),e],False)]
        for i in range(len(a)):a[i][9]=38*MS
        audit.ordered_streams(a)
        # 38 ms per read interval can be valid even at 20 ms submission spacing.
        cases.append(([a[:16],e],True))
        dual('schedule',cases)
    def test_positive_cycles(self):
        r=random.Random(389758)
        cases=[]
        for k in range(1024):
            a,e=burst(16,18*MS)
            for idx in r.sample(range(16),1+k%13):
                a[idx][7]=r.randint(500_000,8*MS)
                a[idx][8]=r.randint(8*MS,24*MS)
                a[idx][9]=r.randint(500_000,45*MS)
            cases.append(([a,e],graph(a)))
        ok=sum(out for _,out in cases)
        print('Clock graph cases',len(cases),'possible',ok,'impossible',len(cases)-ok)
        self.assertTrue(100<ok<924)
        dual('schedule',cases)
    def test_host_order(self):
        d,r=controls()
        cases=[([r,d],True),([r,None],True)]
        for i in range(16):
            v=copy.deepcopy(r)
            v[i][4]=r[min(i+3,16)-1][3]-1
            cases.append(([v,None],False))
        for i in range(13):
            doc=copy.deepcopy(d)
            k=19+3+i;doc['checkpoints'][k][1]=0
            doc['samples']=[{'sample_ns':doc['checkpoints'][k][0]+1}]
            cases.append(([r,doc],False))
        v=copy.deepcopy(r);v[-1][4]=v[-2][4];v[-2][5]+=1
        cases.append(([v,None],False))
        dual('fifo',cases)
    def test_control_windows(self):
        d,rows=controls();n=len(rows)
        cases=[([d,n,256],True),([d,n,1024],False)]
        for slot in ['before','after']:
            for index in range(5):
                bad=copy.deepcopy(d)
                bad[slot][index][-1]=22*MS
                cases.append(([bad,n,256],False))
        for seed in ['1',str(2**63-1),str(2**64),'1'+('0'*20),'0'+str(2**63)]:
            bad=copy.deepcopy(d);bad['controls']['seeds'][0]=seed
            cases.append(([bad,n,256],False))
        bad=copy.deepcopy(d)
        bad['controls']['samples'][1]['input_sha256']=bad['controls']['samples'][0]['input_sha256']
        cases.append(([bad,n,256],False))
        for capacity,ok in [(3,True),(4,False),(0,False)]:
            probe=copy.deepcopy(d);probe['contract']['tag']='q0';probe['capacity']=capacity
            cases.append(([probe,n,128],ok))
        dual('controls',cases)
if __name__=='__main__':unittest.main()
