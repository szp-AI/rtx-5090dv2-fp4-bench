from pathlib import Path
import sys,copy
w=Path(__file__).resolve().parent
sys.path.insert(0,str(w))
import stream_protocol as t,stream_meter as m,test_stream as st,stream_review as audit
import unittest,random,subprocess,json
def burst(n=90016,event=30_000_000):
    out=[]
    for i in range(n):
        x=i*20_000_000
        out.append([x,x+200000,x+400000,x+500000,x+60_000_000,x+60_000_000,x+61_000_000,1000,event,1000])
    return out,out[-1][6]+20_000_000
def gap():
    v=st.samples()
    dt=12*t.NS
    for j in range(12,17):
        y=v['samples'][j];a=dt+900_000_000*(j-11);d=149_000_000 if j==14 else 0
        y.update(start_ns=a,e0_ns=a+1000+d,e1_ns=a+2000+d,sample_ns=a+3000+d)
        v['checkpoints'][j][0]=a
    m.replay(v);return m.region(v,12,16)

def cases():
    rng=random.Random(7854)
    for i in range(256):
        a,e=burst(128,19_000_000)
        start=rng.randrange(1,83)
        for j in range(start,start+rng.randrange(1,39)):
            a[j][7]=rng.randrange(1,4_000_000)
            a[j][8]=rng.randrange(17_100_000,31_000_000)
            a[j][9]=rng.randrange(500_000,7_000_000)
        try:t.rows_ok(a,'pilot',e);audit.ordered_streams(a);good=True
        except ValueError:good=False
        yield [a,e,good]
js="""
const v=require('./stream_exact.cjs'),assert=require('node:assert/strict');
const [a,g]=JSON.parse(require('node:fs').readFileSync(0));
let pass=0;
for(const [r,e,k] of a){
  let ok=true;try{v.schedule(r,e)}catch{ok=false}
  assert.equal(ok,k);pass+=Number(ok)
}
assert(pass>0&&pass<a.length);
const rows=Array.from({length:90016},(_,i)=>[0,i*20000000+200000,0,0,i*20000000+60000000,0,0,1000,30000000,1000]);
assert.throws(()=>v.schedule(rows,1800381000000));
const b=v.gapBound(g,g.at(-1).sample_ns);
assert.equal(b,1049003000);console.log('Independent stream checks',pass,a.length-pass,'gap bound',b);
"""
class Serial(unittest.TestCase):
    def test_sum(self):
        rows,e=burst()
        self.assertEqual((len(rows),e,sum(q[8] for q in rows)),(90016,1800381000000,2700480000000))
        self.assertTrue(t.threshold(len(rows),e))
        self.assertRaises(ValueError,t.rows_ok,rows,'duration',e)
        rows,e=burst(90016,19_997_000)
        t.rows_ok(rows,'duration',e)
    def test_local(self):
        for k in [7,8,9]:
            q,e=burst(4096,10_000_000)
            for j in range(1050,1111):q[j][k]=34_000_000 if k!=9 else 52_000_000
            self.assertTrue(t.serial_possible(sum(v[8] for v in q),len(q),e))
            self.assertRaises(ValueError,t.rows_ok,q,'pilot',e)
    def test_gap(self):
        z=gap()
        self.assertEqual(z['entry_gap_ns'],900_000_000)
        self.assertGreater(z['energy_gap_bound_ns'],1_048_000_000)
        self.assertEqual(z['max_gap_ns'],1_049_003_000)
    def test_dual(self):
        v=st.samples()['samples'][12:]
        for j,s in enumerate(v):
            a=900_000_000*(j+1);d=149_000_000 if j==2 else 0
            s.update(start_ns=a,e0_ns=a+1000+d,e1_ns=a+2000+d,sample_ns=a+3000+d)
        subprocess.run(['node','--permission','--allow-fs-read='+str(w),'-e',js],
           cwd=w,input=json.dumps([list(cases()),v],separators=(',',':')).encode(),check=True)
if __name__=='__main__':unittest.main()
