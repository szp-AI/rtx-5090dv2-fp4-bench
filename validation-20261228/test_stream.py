"""Hardware-free adversarial tests. No test fixture is a benchmark result."""
from pathlib import Path
from types import SimpleNamespace
from contextlib import ExitStack
from copy import deepcopy
from concurrent.futures import Future
import sys,unittest,ctypes as c
sys.path.insert(0,str(Path(__file__).resolve().parent))
from stream_protocol import *
import stream_device as sd,stream_run as run,stream_meter as meter
def ready(b):
    f=Future();f.set_result(b);return f
def fixtures():
    info=[{'context':h(b'fixture').hex()}]
    leaves=[(h(str(i).encode()),h(('test'+str(i)).encode())) for i in range(N)]
    batch=[(i,*pair) for i,pair in enumerate(leaves)]
    roots=[(h(b'raw-batch'),index_digest(h(b'fixture'),0,batch))]
    obj=run.Ledger(info,leaves,roots)
    for i,(a,b) in enumerate(leaves):
        x=h(b'raw-batch') if i==N-1 else None
        obj.sign(i,[],[ready(v) for v in (a,b,x,b,x)],[],0)
    return obj
def samples():
    checks=[];rows=[]
    for j in range(17):
        t=(j+1)*NS
        v=dict(W=79 if j<12 else 399,limit=400.,enforced=400.,C=45,util=10 if j<12 else 99,
             clock=2865,flags=4,start_ns=t,e0_ns=t+1000,e1_ns=t+2000,sample_ns=t+3000,delta_mJ=390000*j,
             external=4.,compute=0.,new_mixed=0,retry_bad=0)
        rows.append(v);checks.append([t,j])
    return dict(samples=rows,checkpoints=checks,rechecks=[],end_ns=18*NS,seen=True,final_check=True,after_release=True)
class TestStream(unittest.TestCase):
    def test_arithmetic(self):
        self.assertEqual(WORDS*4,B);self.assertEqual(M*128*64,WORDS)
        self.assertEqual(OPS,70093866270720);self.assertFalse(threshold(86078,DURATION));self.assertTrue(threshold(86079,DURATION))
        boundary=EPOCH*OPS//(3352*1000)
        self.assertTrue(threshold(EPOCH,boundary));self.assertFalse(threshold(EPOCH,boundary+1))
        self.assertRaises(ValueError,threshold,True,1)
    def test_ledger(self):
        f=fixtures()
        def verify(raw):receipts_ok(raw,f.epochs,f.leaves,f.roots,N)
        verify(f.raw)
        for q in (f.raw[:-1],f.raw+b'a',f.raw[96:]+f.raw[:96]):self.assertRaises(ValueError,verify,q)
        for i in range(0,len(f.raw),32):
            bad=f.raw.copy();bad[i]^=1
            self.assertRaises(ValueError,verify,bad)
        f.epochs[0]['context']=h(b'other').hex()
        self.assertRaises(ValueError,verify,f.raw)
    def test_observer(self):
        d=samples();meter.replay(d)
        self.assertEqual(meter.region(d,12,16)['average_W'],390)
        for k in d['samples'][14]:
            for q in ('omit',None,False,float('nan')):
                d=samples();v=d['samples'][14]
                if q=='omit':del v[k]
                else:v[k]=q
                with self.assertRaises((ValueError,KeyError,TypeError)):meter.replay(d)
        for key,v in [('limit',401),('enforced',397),('C',63),('flags',64),('compute',.5),('external',36),('retry_bad',1),('delta_mJ',1)]:
            d=samples();d['samples'][14][key]=v
            self.assertRaises(ValueError,meter.replay,d)
        d=samples();d['samples'].pop(14)
        self.assertRaises(ValueError,meter.replay,d)
    def test_reuse(self):
        rows=[[i*10+j for j in range(7)]+[0,0,0] for i in range(N)]
        rows_ok(rows,'host',170)
        for field in range(10):
            b=deepcopy(rows);b[7][field]=-1
            self.assertRaises(ValueError,rows_ok,b,'host',170)
        b=deepcopy(rows)
        b[0][6]=61
        for r in b[1:6]:r[6]=62
        self.assertRaises(ValueError,rows_ok,b,'host',170)
        self.assertRaises(ValueError,rows_ok,rows[:-1],'host',170)
        self.assertRaises(ValueError,rows_ok,rows,'pilot',170)
    def test_duration(self):
        # A synthetic timing series exercises the exact stop rule at batch edges.
        count=60016
        rows=[[i*30_000_000+j for j in range(7)]+[1,1,1] for i in range(count)]
        ns=rows[-1][6]+10
        score=summary(rows,'duration',ns)
        self.assertEqual(len(score['minute_shots']),30)
        self.assertEqual(score['after_1800_shots']+sum(score['minute_shots']),count)
        self.assertRaises(ValueError,rows_ok,rows[:-N],'duration',ns)
        extra=[[i*30_000_000+j for j in range(7)]+[1,1,1] for i in range(count,count+N)]
        self.assertRaises(ValueError,rows_ok,rows+extra,'duration',extra[-1][6]+10)
        rows[3][8]=NS+2
        self.assertRaises(ValueError,rows_ok,rows,'duration',ns)
    def test_channels(self):
        with ExitStack() as e:
            a=run.Lane(e,True)
            x=[a.accept(i,memoryview(bytes([i]))).result() for i in range(16)]
            self.assertEqual(x,[None]*15+[h(bytes(range(16)))])
            self.assertRaises(ValueError,a.accept(16,memoryview(bytearray(b'fails'))).result)
            self.assertRaises(ValueError,a.accept(17,memoryview(b'fails')).result)
class ShadowDriver:
    """In-memory transport double to check ABI, offsets, waits, and guards."""
    def __init__(self,engine):
        self.engine=engine
        self.active=set();self.streams=set();self.pointers={};self.live={}
        self.launched=0;self.answers={};self.waits=0
    def token(self,ptr):
        v=len(self.live)+100
        ptr._obj.value=v;self.live[v]=1
        return v
    def allocate(self,n):
        buf=c.create_string_buffer(n)
        addr=c.addressof(buf);self.pointers[addr]=buf
        return sd.U(addr)
    def card(self,stack,arms,bins,lib):
        return self.call,sd.P(25),None,None,{'q0':sd.P(30)},{'q0':3},self.allocate
    def call(self,key,*a):
        if key=='cuStreamCreate':self.streams.add(self.token(a[0]))
        elif key=='cuEventCreate':self.token(a[0])
        elif key=='cuMemAllocHost_v2':a[0]._obj.value=self.allocate(a[1].value).value
        elif key=='cuMemsetD8Async':c.memset(a[0].value,a[1],a[2].value)
        elif key in ('cuMemcpyHtoDAsync_v2','cuMemcpyDtoHAsync_v2'):c.memmove(a[0].value,a[1].value,a[2].value)
        elif key=='cuEventRecord':self.active.add(a[0].value)
        elif key=='cuStreamWaitEvent':
            need(a[1].value in self.active and a[2]==0,'wait before event');self.waits+=1
        elif key=='cuEventElapsedTime':
            need(a[1].value in self.active and a[2].value in self.active,'events')
            a[0]._obj.value=1
        elif key=='cuEventSynchronize':need(a[0].value in self.active,'event pending')
        elif key=='cuLaunchKernel':
            need(len(a)==11 and list(a[1:8])==[510,1,1,128,1,1,0],'launch parameters')
            argv=a[9]
            x,y,z=(sd.U.from_address(argv[i]).value for i in range(3))
            n=sd.J.from_address(argv[3]).value
            need(y-x==sd.SKIP and n in (1,32768) and x-PAD in self.pointers and z-PAD in self.pointers,'wire layout')
            self.launched+=1
            if self.engine is not None:need(self.engine.lib.emulate(x,z)==1,'physical CPU oracle')
            else:c.memset(z,0x34,B)
        elif key not in ('cuStreamSynchronize','cuMemFreeHost','cuStreamDestroy_v2','cuEventDestroy_v2'):
            raise ValueError('unhandled call')
def mock(e=None,rounds=2):
    import numpy as np
    fake=ShadowDriver(e)
    with ExitStack() as stack:
        v=sd.GPU(stack,SimpleNamespace(q=SimpleNamespace(SYS=None)),fake,'q0',
                 dict(grid=510,nt=128,image=sha(b'dummy')),b'dummy',{})
        for j in range(rounds):
            s=v.slots[j%RING];s.poison()
            if e:
                e.encode(j,s);e.reference(j,s)
            else:s.data.fill(j+1)
            v.transfer(s,0);v.received(s);s.check()
            if e:e.compare(s)
            else:need((s.test==0x34343434).all(),'short output transfer')
            for arr in [s.echo_all,s.result_all]:
                for pos in [0,PAD-1,-PAD,-1]:
                    arr[pos]^=1
                    try:s.check()
                    except ValueError:pass
                    else:raise AssertionError('failed boundary')
                    finally:arr[pos]^=1
            s.echo[123]^=1
            try:s.check()
            except ValueError:pass
            else:raise AssertionError('failed input change')
            finally:s.echo[123]^=1
        need(fake.launched==rounds and fake.waits==rounds*2,'stream ordering')
        print('CPU copy double, slots and launches',RING,fake.launched,'input/boundary errors rejected',9*rounds)
if __name__=='__main__':
    if '--mock' in sys.argv:
        args=sys.argv[2:];e=None
        if args:
            mod=sd.imports(Path(args[0])/'r61',Path(args[1]))[0]
            e=mod.Engine(57946334,mod.weights(9543127))
        mock(e,13)
    else:unittest.main()
