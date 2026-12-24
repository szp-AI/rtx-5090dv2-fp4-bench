"""Out-of-sample A/A/B/C control. A and A2 share the same loaded function.
Only launch synthetic stage-trace kernels on the specified GPU. Windows x64.
"""
from k780_fixed import (d,C,Path,ExitStack,os,check,save,digest,executable,argparse,
                        itertools,random,verify_guards,series,byrate,FULL)
import json

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('nvrtc',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--device',action='store_true',required=True)
    p.add_argument('--shared',action='store_true',help='explicitly allow a contended test')
    p.add_argument('--batch',choices=(1,2,3,5),type=int,default=1)
    a=p.parse_args()
    check(not a.output.exists() and not a.output.with_suffix('.partial').exists(),'fresh file required')
    dll=a.nvrtc.resolve(strict=True)
    src=d.upstream(a.source)
    specs=dict(d.configs(True,extended=True))
    base=json.loads(Path(__file__).with_name('k780_shared.json').read_text(encoding='utf8'))
    os.environ['PATH']=str(dll.parent)+os.pathsep+os.environ.get('PATH','')
    objs={}
    names=['upstream','A2',FULL,'direct4']
    with os.add_dll_directory(str(dll.parent)):
        lib=C.CDLL(str(dll))
        for name in names:
            if name=='A2':continue
            cub,m=d.compile_one(lib,src,name,specs[name],'-O1')
            txt,nb=executable(cub)
            check(digest(cub)==base['profiles'][name]['module_input_sha256'],'new executable, cannot pool')
            m.update(text_sha256=txt,text_bytes=nb,profile=name)
            objs[name]=cub,m
    rng=random.Random(63890)
    with ExitStack() as es:
        info=d.gpu()
        dev=d.Device(es)
        meter=d.Meter(es)
        first=meter.sample() if a.shared else d.wait_idle(meter,20)
        check(dev.nsm==170,'target')
        if a.shared:check(first['W']>=280 and first['util']>=80,'no concurrent load')
        result=dict(mode='shared' if a.shared else 'idle',pre=first,batch=a.batch,aliases={'A2':'upstream'},
             gpu=info['gpu'],driver=info['driver'],SMs=dev.nsm,upstream=d.base.UPSTREAM,nvrtc=digest(dll.read_bytes()),
             profiles={k:v[1] for k,v in objs.items()},columns=base['columns'],tests=[])
        loops={k:d.Loop(dev,es,c,s) for k,(c,s) in objs.items()}
        result['verify']=d.verify(dev,loops,meter)
        loops['A2']=loops['upstream']
        for seed in (75311,75317,75323,75329,75331,75337,75341,75347):
            with ExitStack() as sub:
                data=d.Data(dev,sub,1360,65536,seed,'greedy')
                verify=verify_guards(dev,sub,data)
                orders=list(itertools.permutations(names))
                rng.shuffle(orders)
                t=series(loops,data,verify,meter,names,orders,a.batch)
                result['tests'].append(dict(seed=seed,**t))
                print(seed,byrate(t),flush=True)
                save(a.output,result)
        result['final']=meter.sample()
        save(a.output,result)
if __name__=='__main__':main()
