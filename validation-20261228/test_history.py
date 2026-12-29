"""CPU-only tests of timing design. No device data."""
from pathlib import Path
import sys,unittest,json,subprocess
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import korder_trial as k, mirror as m, balanced_history as b, matched
def legacy():
    times=[0,0];delay=[0,0];counts=[0,0]
    for half in range(2):
        for side in (0,1,1,0):
            path=''
            for block in (range(7,-1,-1) if side^half else range(8)):
                for pos,ch in enumerate(matched.order(block,side),-2):
                    if pos>=0:
                        arm=int(ch)
                        added=path[-3:] and path[-3:-2]=='1'
                        delay[arm]+=int(added)
                        counts[arm]+=1
                        times[arm]+=100+4*int(added)
                    path+=ch
    return counts,delay,times
def rows(data,key):
    return [[q['side'],q['index'],q[key],q['position'],q['bit'],q['ordinal'],q['history']] for q in data]
class Audit(unittest.TestCase):
    def test_bias(self):
        n,hit,cost=legacy()
        self.assertEqual((n,hit),([256]*2,[174,78]))
        self.assertGreater(100*(cost[0]/cost[1]-1),1.4)
        print('Old lag-3 artifact with a 100 ms synthetic batch, percent:',100*(cost[0]/cost[1]-1))
    def test_cross_language(self):
        bundle=dict(int8=rows(k.flat('ii'),'half'),fp4=rows(m.plan('probe'),'mirror'))
        subprocess.run(['node','--permission','--allow-fs-read='+str(root),str(root/'history_check.cjs')],
                       input=json.dumps(bundle).encode(),cwd=root,check=True)
    def test_drift(self):
        for a in [k.flat('ii'),m.plan('probe')]:
            for i,r in enumerate(a):
                key=int(r['history'] or '0',2)
                ns=(100000000+4000000*a[max(0,i-3)]['bit']+5000000*a[max(0,i-4)]['bit']+
                        110000*key+(key+17*r['side']+23*r['index'])*i)
                r.update(wall_ns=ns,event_ns=ns-10000,checked_span_ns=ns+1000000,count=4)
            if 'half' in a[0]:
                y=k.pair(a,'ii')
                self.assertTrue(all(z['all']['change_pct']==0 and not z['consistent'] for z in y['clocks'].values()))
            else:
                y=m.verify('probe',a)
                self.assertTrue(all(z['joint']['gain_pct']==0 for z in y['clocks'].values()))
    def test_failure(self):
        for n in (3,8):
            for side in (0,1):
                x=b.section(n,side,0);y=b.section(n,side,1)
                b.require_mirrors(x,y,n)
                x[13]['bit']^=1
                self.assertRaises(ValueError,b.audit,x,n)
if __name__=='__main__':unittest.main()
