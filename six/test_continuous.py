"""CPU-only transport double, including the epoch transition. Never loads a device."""
from pathlib import Path
from types import SimpleNamespace as NS
from contextlib import ExitStack
import sys
import ctypes as c
sys.path.insert(0,str(Path(__file__).resolve().parent))
import continuous as run
import test_stream
from stream_protocol import need,EPOCH,RING,WORDS,PAD,B,sha
from stream_device import U,J,P,SKIP,GPU


class Linear(test_stream.ShadowDriver):
    def card(self,stack,arms,bins,lib):
        need(list(arms)==['linear'] and arms['linear']['reg']==63,'kernel')
        return self.call,P(25),None,None,{'linear':P(30)},{'linear':4},self.allocate

    def call(self,key,*args):
        if key!='cuLaunchKernel':
            return super().call(key,*args)
        need(len(args)==11 and list(args[1:8])==[680,1,1,256,1,1,0] and
             args[0].value==30 and args[8].value==25,'linear geometry')
        argv=args[9]
        x,y,z=(U.from_address(argv[i]).value for i in range(3))
        need(y==x+SKIP and x-PAD in self.pointers and z-PAD in self.pointers and
             J.from_address(argv[3]).value==32768,'buffers or loop count')
        self.launched+=1
        need(self.engine.lib.emulate(x,z)==1,'CPU decoder')


def test(release,build,first,second):
    a=NS(release=release,build=build,locks=[first,second],mode='host',count=32)
    rule,mods,engines,ledger,meta=run.prepare(a)
    import numpy as np
    layout=run.oracle.mapping()
    driver=Linear(engines[0])
    stub=b'CPU simulation'
    arm=dict(rule['arms']['linear'],image=sha(stub))
    checks=0
    with ExitStack() as es:
        gpu=GPU(es,NS(q=NS(SYS=None)),driver,'linear',arm,stub,{})
        for g in range(EPOCH-16,EPOCH+16):
            which,j=divmod(g,EPOCH)
            driver.engine=e=engines[which]
            s=gpu.slots[g%RING]
            s.poison()
            e.encode(j,s)
            gpu.transfer(s,which)
            e.reference(j,s)
            gpu.received(s)
            s.check()
            e.compare(s)
            need((sha(s.echo),sha(s.test))==tuple(q.hex() for q in ledger.leaves[g]),'wrong manifest leaf')
            if g in (EPOCH-16,EPOCH-1,EPOCH,EPOCH+15):
                panels=s.echo[:SKIP].view('<u4').reshape(510,3,16,32,4)
                desc=s.echo[SKIP:].view('<u4').reshape(510,9)
                got=run.oracle.oracle(panels,desc,32768,layout)
                need(got.nbytes==B and np.array_equal(got.view('<u4').reshape(-1),s.ref),'six layout mismatch')
                checks+=1
        # Wrong output, input and boundary must fail independently.
        for buf,pos,check in [(s.test,WORDS-1,lambda:e.compare(s)),
                              (s.echo,SKIP+3,s.check),(s.result_all,-1,s.check)]:
            buf[pos]^=1
            try:
                check()
            except (ValueError,RuntimeError,AssertionError):
                pass
            else:
                raise AssertionError('alteration accepted')
            finally:
                buf[pos]^=1
        need(driver.launched==32 and driver.waits==64 and checks==4,'copy dependency')
    print('CPU only:',driver.launched*WORDS,'words across two epochs,',checks*WORDS,
          'independent routed words, 3 negative controls; no device measurement')


if __name__=='__main__':
    test(*(Path(s).resolve() for s in sys.argv[1:]))
