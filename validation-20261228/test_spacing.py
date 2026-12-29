"""Failure injection, no real device or system counter calls."""
from pathlib import Path
import sys,unittest,json,subprocess,copy
from types import SimpleNamespace
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import pdh_pair as p,pdh_spacing as v
def read(q):
    def get():
        a=next(q)
        if isinstance(a,Exception):raise a
        return a
    return get
def reader(a,b):
    d=dict(samples=[],sources={'pdh_pair.py':p.identity(),'pdh_spacing.py':v.identity()})
    engines=iter([read(iter(a)),read(iter(b))])
    poll=p.Pair(v.Stagger(SimpleNamespace(reader=lambda _:next(engines)),d),d).reader(None)
    return poll,d
A={'pid_1_3d':(0,1.5)}
B={'pid_1_3d':(0,2.)}
E=RuntimeError(p.MISSING)
class Check(unittest.TestCase):
    def test_cover(self):
        use,d=reader([A,E,A,A],[B,B,B,E])
        for seq in (B,B,B,A):
            self.assertEqual(use(),seq)
            d['samples'].append(dict(retry_bad=0,start_ns=0,sample_ns=250_000_000))
        q=v.audit(d)
        self.assertEqual(q['held'],1);self.assertGreaterEqual(q['delay_ns'],90_000_000)
        bad=[]
        for k in ([2,90_000_000],[1,-1],[1,80_000_000],[1,250_000_001]):
            z=copy.deepcopy(d);z['pdh_spacing']['delays'][0]=k;bad.append(z)
        z=copy.deepcopy(d);z['pdh_spacing']['delays']=[];bad.append(z)
        z=copy.deepcopy(d);z['pdh_pair']['reads'][2][2]=0;bad.append(z)
        z=copy.deepcopy(d);z['pdh_spacing']['source']='wrong';bad.append(z)
        for x in bad:self.assertRaises(ValueError,v.audit,x)
        code="""const assert=require('node:assert/strict'),check=require('./pdh_spacing.cjs').validate;
let [d,q,bad]=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
assert.deepEqual(q,check(d));for(let b of bad)assert.throws(()=>check(b));"""
        subprocess.run(['node','--permission','--allow-fs-read='+str(root),'-e',code],
                       input=json.dumps([d,q,bad]).encode(),check=True,cwd=root)
    def test_no_coverage(self):
        with self.assertRaises(ValueError):reader([E],[E])[0]()
        for a,b in [([E,A],[B,E]),([A,E],[E,B])]:
            force,_=reader(a,b)
            force()
            self.assertRaises(ValueError,force)
    def test_other_errors(self):
        self.assertRaises(RuntimeError,reader([RuntimeError('unexpected')],[B])[0])
        self.assertRaises(ValueError,reader([A],[{'pid_9_compute':(1,1.)}])[0])
        self.assertRaises(ValueError,reader([A],[{'pid_2_cuda':(0xc0000bba,0.)}])[0])
        self.assertRaises(ValueError,reader([A],[{'pid_1_3d':(1,35.)}])[0])
if __name__=='__main__':unittest.main()

