"""High-bit signedness controls against published arithmetic CUBIN hashes. No pool work."""
from k780_fixed import d,Path,ExitStack,argparse,check,save,digest
import json
import k780_mix as mix

def dot(a,b,sa,sb):
    def unpack(x,signed):
        return [y-256 if signed and y>=128 else y for y in x.to_bytes(4,'little')]
    return sum(x*y for x,y in zip(unpack(a,sa),unpack(b,sb)))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('nvrtc',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--device',action='store_true',required=True)
    a=p.parse_args()
    check(not a.output.exists() and not a.output.with_suffix('.partial').exists(),'fresh output required')
    orig=json.loads(Path(__file__).with_name('k780_idle_mix.json').read_text('ascii'))
    dll=a.nvrtc.resolve(strict=True)
    obj=mix.compile_all(dll)
    cases={'s8':(0x2e131df9,0x14191b17),'u8':(0x01010180,0x2120200f)}
    info=d.gpu()
    with ExitStack() as es:
        dev=d.Device(es)
        mtr=d.Meter(es)
        out=dict(pre=d.wait_idle(mtr,18),gpu=info['gpu'],driver=info['driver'],nvrtc=digest(dll.read_bytes()),
                 vectors=cases,SMs=dev.nsm,blocks=dev.nsm*8,threads=128,checks={})
        for label,(cub,meta) in obj.items():
            inst=meta['inst']
            if inst not in ('s8','u8','u8k16','dp4a'):continue
            check(orig['profiles'][label]['module_input_sha256']==digest(cub),'different image')
            t=mix.Test(dev,es,cub,meta,out['blocks'])
            s=inst=='s8'
            t.run(1,True)
            t.run(1)
            expected=cases['s8' if s else 'u8']
            opposite=cases['u8' if s else 's8']
            a0,b0=t.a,t.args[2].value
            results=[]
            try:
                for swap in (False,True):
                    for correct,vec in ((True,expected),(False,opposite)):
                        x,y=vec[::-1] if swap else vec
                        t.a=x
                        t.args[2].value=y
                        expected_dot=dot(x,y,s,s)
                        check((expected_dot==mix.DOT)==correct,'vector')
                        if correct:
                            t.run()
                        else:
                            try:t.run()
                            except ValueError as e:
                                check(e.args[0]==('lane count',inst,0,1),'wrong negative result')
                            else:raise ValueError('wrong sign accepted')
                        results.append([int(swap),expected_dot,out['blocks']*128 if correct else 0])
            finally:
                t.a=a0
                t.args[1].value=a0
                t.args[2].value=b0
            t.run()
            out['checks'][label]=dict(sha256=meta['module_input_sha256'],observed=results)
            mtr.sample()
        out['final']=mtr.sample()
        save(a.output,out)
        print('validated',len(out['checks']),out['final'])
if __name__=='__main__': main()
