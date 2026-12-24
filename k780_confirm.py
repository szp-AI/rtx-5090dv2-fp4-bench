"""Out-of-sample comparison of the screening winners. See K780-DEVICE.md."""
from k780_device import (Path,os,Device,Meter,Loop,ExitStack,Data,upstream,compile_one,
                         configs,save,C,check,argparse,np,random,gpu,ranked)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('upstream',type=Path)
    p.add_argument('nvrtc',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--device',action='store_true',required=True)
    args=p.parse_args()
    check(not args.out.exists() and not args.out.with_suffix('.partial').exists(),'choose fresh file')
    src=upstream(args.upstream)
    dll=args.nvrtc.resolve(strict=True)
    os.environ['PATH']=str(dll.parent)+os.pathsep+os.environ.get('PATH','')
    profiles=['upstream','PL14','PL30','PL33','M160N128_p2s2r1i2','M160N128_p2s1r1i0',
              'M80N128_p4s2r1i0_two','M80N128_p4s2r1i0']
    conf=dict(configs(True))
    with os.add_dll_directory(str(dll.parent)):
        lib=C.CDLL(str(dll))
        objects={k:compile_one(lib,src,k,conf[k],'-O1') for k in profiles}
    info=gpu()
    with ExitStack() as es:
        d=Device(es)
        check(d.nsm==170,'expected 170 SMs')
        m=Meter(es)
        loops={k:Loop(d,es,c,s) for k,(c,s) in objects.items()}
        out=dict(gpu=info['gpu'],driver=info['driver'],profile_info={k:s for k,(c,s) in objects.items()},
                 repetitions=7,launches=2,tiles=1360,k=65536,layout='greedy',seeds={})
        rng=random.Random(517)
        for seed in [8701,8773,13341,29999,65019]:
            with ExitStack() as sub:
                data=Data(d,sub,out['tiles'],out['k'],seed,'greedy')
                data.clear()
                loops['upstream'].run(data)
                expected=data.read().copy()
                check(np.array_equal(data.reference(),expected[0,:,0,:]),'CPU mismatch')
                rows=[]
                for rep in range(out['repetitions']):
                    order=profiles[:]
                    rng.shuffle(order)
                    for k in order:
                        data.clear()
                        ms=loops[k].run(data,out['launches'])
                        sample=m.sample()
                        if rep in (0,out['repetitions']-1):
                            check(np.array_equal(data.read(),expected),'full trace mismatch')
                        rows.append([rep,k,ms,data.ops*out['launches']/(ms*1e9),sample['clock'],sample['W']])
                print(seed,ranked(rows),flush=True)
                out['seeds'][seed]=rows
        save(args.out,out)
if __name__=='__main__':main()
