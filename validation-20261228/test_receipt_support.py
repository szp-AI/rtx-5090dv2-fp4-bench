"""Offline reproductions of a duplicate tail receipt near the 400 TH/s threshold."""
from pathlib import Path
import json,bisect,subprocess,sys,unittest,copy
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from prl_review import DAY,WORK,Log
import fixed_time as fixed,prl_day as d
def scenario(mode):
    times=[1+i*22 for i in range(3836)]
    reports=[[i,3000,bisect.bisect_right(times,i),0,50,20,400,0,1,90] for i in range(0,86400,60)]
    if mode=='before':times.insert(2,times[1])
    if mode=='tail':times+=[86395]
    if mode=='same':times+=[86340]
    if mode=='backed':times+=[86340];reports[-1][2]+=1
    if mode=='repeated':times+=[86395,86395]
    p=dict(first=0,last=86398,version='synthetic',reports=reports,jobs=[1],outcomes=[[v,'ok',10,1] for v in times])
    q=dict(first=86399,last=86460,version='synthetic',jobs=[86399],reports=[[i,2900,0,0,10,20,400,0,1,90] for i in (86400,86460)],outcomes=[])
    data=dict(schema='peakminer-numeric-1',unit=WORK,parts=[p,q])
    data['binding']=fixed.bind(data,1700000000,'a1'*32)
    return data
class Samples(unittest.TestCase):
    def test_coverage(self):
        for mode,n,k in [('base',3836,0),('same',3837,1),('backed',3837,0),('tail',3837,1),('repeated',3838,2)]:
            obj=Log(scenario(mode));z=obj.interval(0,DAY,True)
            self.assertEqual((z['accepted'],z['unconfirmed'],z['confirmed']),(n,k,n-k))
            self.assertEqual(z['verified_local_day'],mode=='backed')
            self.assertEqual(z['await_tail_confirmation'],bool(k))
            q=d.decompose(d.numeric(z))
            self.assertEqual(q['passed_day'],mode=='backed')
            self.assertEqual(q['pending'],bool(k))
        self.assertRaises(ValueError,Log,scenario('before'))
    def test_tags(self):
        data=scenario('base')
        for k,wrong in [('epoch',1700000003),('salt','f0'*32),('source_hash','f9'*32),('plan',fixed.TOKEN)]:
            self.assertRaises(ValueError,Log,dict(data,binding=dict(data['binding'],**{k:wrong})))
        v=copy.deepcopy(data);v['parts'][0]['outcomes'].append([86341,'ok',10,1])
        self.assertRaises(ValueError,Log,v)
    def test_independent(self):
        code="""
const src=require('./prl_source.cjs'),assert=require('node:assert/strict');
const [z,t,u,b,m]=JSON.parse(require('node:fs').readFileSync(0));
for(const [q,n,k] of [[z,3836,0],[t,3837,1],[u,3837,0],[m,3838,2]]){
  const v=src.checked(q,1700000000,true);
  assert.equal(v.tail.length,k);assert.equal(v.included.length,n-k);
  assert.throws(()=>src.checked(q,1700000003,true));
  assert.throws(()=>src.checked(q,1700000000));
}
assert.throws(()=>src.checked(b,1700000000,true));
"""
        subprocess.run(['node','--permission','--allow-fs-read='+str(root),'-e',code],cwd=root,check=True,
            input=json.dumps(list(map(scenario,['base','tail','backed','before','repeated']))).encode())
if __name__=='__main__':unittest.main()

