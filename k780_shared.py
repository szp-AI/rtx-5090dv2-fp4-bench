"""Short, explicitly contended K780 comparisons. No idle claim or absolute speed inference.
The arithmetic-only controls do not compute proof inputs, targets, or pool work.
"""
from k780_fixed import (d,Path,check,save,ExitStack,argparse,build,verify_guards,series,
                       byrate,balanced,random,digest,SPLIT)
import k780_mix as mix

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('nvrtc',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--device',action='store_true',required=True)
    a=p.parse_args()
    check(not a.output.exists() and not a.output.with_suffix('.partial').exists(),'fresh output required')
    dll=a.nvrtc.resolve(strict=True)
    objs,attempts=build(d.upstream(a.source),dll,64)
    tests=mix.compile_all(dll)
    n126=sorted(n for n,(_,v) in objs.items() if n.startswith(SPLIT+'_') and v['regs']==126)
    groups=[['upstream','PL30','PL33'],['upstream','M160N256_p1s2r0i4','direct4'],
            ['M160N256_p1s1r0i4','M160N256_p1s2r0i4','M160N128_p2s2r1i2']]
    if len(n126)>1: groups.append(n126[:3])
    with ExitStack() as es:
        info=d.gpu()
        dev=d.Device(es)
        meter=d.Meter(es)
        first=meter.sample()
        print('shared workload preflight',first,flush=True)
        check(dev.nsm==170 and first['util']>=80 and first['W']>=280,'no concurrent load, use idle test instead')
        results=dict(mode='shared',pre=first,upstream=d.base.UPSTREAM,nvrtc=digest(dll.read_bytes()),
             gpu=info['gpu'],driver=info['driver'],SMs=dev.nsm,builds=attempts,groups=groups,
             profiles={n:v[1] for n,v in objs.items()},columns=['order','image','event_ms','launches','MHz','C','W','flags','limit_W'])
        loops={k:d.Loop(dev,es,c,s) for k,(c,s) in objs.items()}
        results['verify']=d.verify(dev,loops,meter)
        results['paired']=[]
        rng=random.Random(2998)
        save(a.output,results)
        for seed in [74311,74317,74323,74329]:
            with ExitStack() as sub:
                data=d.Data(dev,sub,1360,65536,seed,'greedy')
                verify=verify_guards(dev,sub,data)
                for names in groups:
                    orders=balanced(rng,names)
                    t=series(loops,data,verify,meter,names,orders,2)
                    print('shared',seed,byrate(t),flush=True)
                    results['paired'].append(dict(seed=seed,**t))
            save(a.output,results)
        out=results['arithmetic']=dict(profiles={k:v[1] for k,v in tests.items()},N=mix.N,
                                     threads=128,blocks=dev.nsm*8,trials=[])
        suite={}
        for k,(cub,m) in tests.items():
            t=mix.Test(dev,es,cub,m,out['blocks'])
            t.run(1,True)
            t.run(1)
            suite[k]=t
            meter.sample()
        out['lane_checks']=True
        for rep in range(6):
            names=list(suite)
            rng.shuffle(names)
            for label in names:
                t=suite[label]
                n=1 if t.m['dp_per_mma']>=8 else 3
                ms=t.run(n)
                out['trials'].append(dict(rep=rep,label=label,event_ms=ms,launches=n,**meter.sample()))
        results['final']=meter.sample()
        save(a.output,results)
        print('completed with concurrent load',results['final'],flush=True)
if __name__=='__main__':main()
