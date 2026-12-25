"""R36 negative controls with synthetic inputs only. No driver call or output file."""
from k780_audit36 import measure,RATIO,OPS,SEC,WORDS,policy,check,Q,N,plan,q,wire
import copy,unittest

def screen_fixture():
    rows=[]
    for j,sides in enumerate(plan([(1<<63)+i for i in range(12)])):
        for side,order in enumerate(sides):
            for t in order:
                dt={'q0':32,'q5':41,'q16':75}[t]*10**6
                rows.append(dict(j=j,side=side,tag=t,ok=True,words=WORDS,work=q.totals(t,N),
                            n=N,launches=1,wall_ns=dt+20000,event_ns=dt,binding_sha256=str(j)))
    return rows

class Gates(unittest.TestCase):
    def test_speed_veto_removed(self):
        for speed in (936.83,1094,2200,2390):
            self.assertEqual(policy.next_stage(covered=False,lease=True,layout=True,long_checks=True,
                                               prior_q16=speed),'joint')
    def test_no_missing_as_zero(self):
        rows=screen_fixture()
        score=policy.screen([v for v in rows if v['tag']!='q5'])
        self.assertIsNone(score['q5_wall_TOPS'])
        self.assertEqual(score['state'],'missing_q5_not_failed')
        with self.assertRaises(ValueError):policy.screen(rows[:-1])
    def test_pairing(self):
        for k,v in [('binding_sha256','bad'),('words',WORDS//2),('ok',False),('event_ns',1)]:
            rows=screen_fixture()
            rows[0][k]=v
            with self.assertRaises(ValueError):policy.screen(rows)
    def test_decisions(self):
        rows=screen_fixture()
        self.assertEqual(policy.screen(rows)['state'],'stop_implementation')
        for v in rows:
            if v['tag']=='q5':v.update(event_ns=31000000,wall_ns=31010000)
        self.assertEqual(policy.screen(rows)['state'],'holdout_relative')
        for v in rows:
            if v['tag']=='q5' and v['side']==1:v.update(event_ns=28000000,wall_ns=28010000)
        self.assertEqual(policy.screen(rows)['state'],'discordant')
        for v in rows:
            if v['tag']=='q5':v.update(event_ns=28000000,wall_ns=28010000)
        self.assertEqual(policy.screen(rows)['state'],'holdout_absolute')
    def test_hash(self):
        w=q.layout()[1]['wire36']
        self.assertTrue(wire.verify_record(w,w['inputs'],w['output'],1))
        with self.assertRaises(ValueError):wire.verify_record(w,w['inputs'],'0'*64,1)
        bad=copy.deepcopy(w)
        bad['grid'][0]=1020
        bad['binding_sha256']=wire.bind({k:v for k,v in bad.items() if k!='binding_sha256'})
        with self.assertRaises(ValueError):wire.verify_record(bad,w['inputs'],w['output'],1)
    def test_bitwise_and_guard(self):
        # Raw host memory stand-in. No device API. Signed zero and poisoned
        # boundary bytes must both be distinguishable from a correct buffer.
        import ctypes as c
        from types import SimpleNamespace
        import numpy as np
        from k780_run36 import checked,PAD,STRIDE
        class Host:
            @staticmethod
            def call(api,dest,ptr,size):
                check(api=='cuMemcpyDtoH_v2' and size.value==STRIDE,'host fixture')
                c.memmove(dest,ptr.value,size.value)
        gold=np.zeros(WORDS,dtype='<f4')
        block=np.full(STRIDE,0x96,'u1')
        data=block[PAD:-PAD].view('<u4')
        data[:]=0
        digest=q.sha(gold)
        case=SimpleNamespace(dev=Host(),bufs=[(c.c_uint64(block.ctypes.data),gold.nbytes,digest)],
                             m={'wire36':{'output':digest}})
        self.assertTrue(checked(case,gold)['ok'])
        data[-1]=0x80000000
        self.assertEqual(checked(case,gold)['errors'],1)
        data[-1]=0
        block[-1]=0
        self.assertFalse(checked(case,gold)['ok'])
        case.m['wire36']['output']='0'*64
        with self.assertRaises(ValueError):checked(case,gold)
    def test_energy(self):
        w=dict(a=0,b=21*SEC,mJ=[50000,8450000],calls=2,hz=1,samples=[
              dict(k=k,limit=400,at_ns=k*SEC,C=50,W=400,clock=2850,reasons=4,util=100) for k in range(22)])
        self.assertTrue(measure(w)['consistent'])
        w['mJ'][-1]=8870000
        self.assertTrue(measure(w)['consistent'])
        w['mJ'][-1]+=1
        self.assertFalse(measure(w)['consistent'])
        w['samples'][9]['at_ns']+=60000000
        self.assertIsNone(measure(w)['consistent'])
        for k,v in [('b',19*SEC),('calls',3),('hz',5)]:
            with self.assertRaises(ValueError):measure(dict(w,**{k:v}))

if __name__=='__main__':unittest.main()
