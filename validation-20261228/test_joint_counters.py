"""Ordered same-second counters and non-spliced API traces. No network access."""
from pathlib import Path
from types import SimpleNamespace
from itertools import product
import sys,unittest,subprocess,json
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import prl_review as r,prl_overlap as observe,fixed_time as fixed
from test_receipt_support import scenario
B=10**9;epoch=1700000000

def sealed(parts):
    d=dict(schema='peakminer-numeric-1',unit=r.WORK,parts=parts)
    d['binding']=fixed.bind(d,epoch,'a1'*32)
    return d

def source(bits,a,b):
    labels=('invalid','ok')
    outcomes=[[1,labels[k],1,1] for k in bits]
    outcomes.insert(1,[1,'stale',1,None])
    return sealed([dict(first=0,last=2,jobs=[0],version='fixture',outcomes=outcomes,
                        reports=[[1,2800,a,b,0,0,0,0,0,0]])])
def sample(t,i=1,j=0):
    return [t,t*B,t*B+2040,(t+epoch)*B,1,t,i,j,2**48,r.WORK,32000,0,200,400,55,99,2880,13801,473,1,epoch+1]
def trial(permitted):
    d=scenario('backed')
    p=d['parts'][0]
    p['outcomes'].insert(-1,[86340,'invalid',3,None])
    p['reports'][-1][3]=int(permitted)
    return sealed(d['parts'])

class Cases(unittest.TestCase):
    def test_threshold(self):
        self.assertRaisesRegex(ValueError,'incompatible',r.Log,trial(False))
        good=r.Log(trial(True)).interval(0,r.DAY,True)
        self.assertEqual((good['confirmed'],good['verified_local_day']),(3837,True))
    def test_exhaustive(self):
        table=[]
        for size in range(1,8):
            for bits in product(range(2),repeat=size):
                n=sum(bits)
                for a in range(n+1):
                    for b in range(size-n+1):
                        d=source(bits,a,b)
                        possible=any(bits[:i].count(1)==a and bits[:i].count(0)==b for i in range(size+1))
                        if possible:r.validate(d)
                        else:self.assertRaisesRegex(ValueError,'incompatible',r.validate,d)
                        table.append([possible,d])
        print('Joint same-second report states',len(table),'consistent',sum(k for k,_ in table))
        code="""
const assert=require('node:assert/strict'), audit=require('./prl_source.cjs');
const rows=JSON.parse(require('node:fs').readFileSync(0));
for(let [ok,obj] of rows){
 const go=()=>audit.checked(obj,1700000000,true);
 if(ok)go();else assert.throws(go,/counters must describe one prefix/);
}
"""
        table.extend([[False,trial(False)],[True,trial(True)]])
        subprocess.run(['node','--permission','--allow-fs-read='+str(root),'-e',code],cwd=root,check=True,
                       input=json.dumps(table).encode())
    def test_restart(self):
        early=source([0,1],1,1)['parts'][0]
        later=dict(first=10,last=30,outcomes=[[10,'ok',1,1]])
        log=SimpleNamespace(parts=[early,later])
        rows=[sample(t,1,1) for t in [1,2]]
        result,_=observe.pair(log,epoch,rows)
        self.assertEqual(result['valid'],2)
        self.assertEqual(result['match']['last_share_differences'],0)
        self.assertRaisesRegex(ValueError,'incompatible',observe.pair,log,epoch,[sample(1),rows[1]])
        self.assertRaisesRegex(ValueError,'unique session',observe.pair,log,epoch,[rows[0],sample(12,1,1)])
        ambiguous=SimpleNamespace(parts=[early,dict(later,first=2)])
        self.assertRaisesRegex(ValueError,'unique session',observe.pair,ambiguous,epoch,[rows[1],sample(3,1,1)])
if __name__=='__main__':unittest.main()
