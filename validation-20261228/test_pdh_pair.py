"""Test missing counters, identity, time order and the fail-closed two-query guard."""
from pathlib import Path
from copy import deepcopy
from types import SimpleNamespace
import sys,json,subprocess,unittest
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import pdh_pair as p
class Pair(unittest.TestCase):
    def setUp(self):
        self.a={'pid_9_3d':(1,2.),'pid_8_3d':(0,5.)}
        self.b={'pid_1_copy':(0,3.),'pid_8_3d':(1,7.)}
    def test_conservative_union(self):
        m=p.combine([self.a,self.b])
        self.assertEqual(m,{'pid_1_copy':(0,3.),'pid_9_3d':(1,2.),'pid_8_3d':(0,7.)})
        for x in (self.a,self.b):
            self.assertEqual(x,p.combine([None,x]))
            self.assertEqual(x,p.combine([x,None]))
        for y in [None,{},dict(k=(0,35.)),dict(k=(0,-1.)),dict(k=(0,float('nan'))),
                  dict(k=(5,0.)),dict(cuda=(0,.5)),dict(compute=(0xc0000bba,0.))]:
            self.assertRaises(ValueError,p.combine,[None,y])
        self.assertRaises(ValueError,p.combine,[self.a,dict(z=(0,29.))])
    def test_priming(self):
        def missed():raise RuntimeError(p.MISSING)
        def other():raise RuntimeError('read 0xc0000bba rows 9')
        def fail():raise RuntimeError('sample')
        def make(a,b):
            doc=dict(samples=[])
            pair=iter([a,b])
            poll=p.Pair(SimpleNamespace(reader=lambda stack:next(pair)),doc).reader(None)
            return poll,doc
        poll,d=make(missed,lambda:self.a)
        self.assertEqual(poll(),self.a)
        d['samples'].append(dict(retry_bad=0,start_ns=0,sample_ns=250_000_000))
        self.assertEqual(p.audit(d)['primary_invalid'],1)
        for bad in (fail,other):
            self.assertRaises(RuntimeError,make(bad,lambda:self.a)[0])
        self.assertRaises(ValueError,make(missed,lambda:missed())[0])
        self.assertRaises(ValueError,make,missed,missed)
    def test_evidence(self):
        q=dict(samples=[dict(retry_bad=2,start_ns=1000,sample_ns=3000),dict(retry_bad=0,start_ns=5000,sample_ns=7000)],
            sources={'pdh_pair.py':p.identity()},pdh_pair=dict(schema=p.SCHEMA,source=p.identity(),
                reads=[[0,3,2,4,1000],[0,0,4,4,800],[1,9,0,9,600]]))
        self.assertEqual(p.audit(q),dict(probes=3,primary_invalid=1,backup_invalid=1,both_missing=0,max_query_ns=1000))
        bad=[]
        for j,v in enumerate([1,7,0,1,1100]):
            y=deepcopy(q);y['pdh_pair']['reads'][1][j]=v;bad.append(y)
        y=deepcopy(q);y['pdh_pair']['reads'].pop();bad.append(y)
        y=deepcopy(q);y['pdh_pair']['reads'][2][0]=True;bad.append(y)
        y=deepcopy(q);y['pdh_pair']['source']='wrong';bad.append(y)
        y=deepcopy(q);y['pdh_pair']['reads'][2][4]=0;bad.append(y)
        for v in bad:self.assertRaises(ValueError,p.audit,v)
        code="""
const assert=require('node:assert/strict');
const [valid,examples]=JSON.parse(require('node:fs').readFileSync(0));
const {counterEvidence:test}=require('./stream_exact.cjs');
test(valid);for(const invalid of examples)assert.throws(()=>test(invalid));
"""
        subprocess.run(['node','--permission','--allow-fs-read='+str(root),'-e',code],
                       input=json.dumps([q,bad]).encode(),check=True,cwd=root)
if __name__=='__main__':unittest.main()

