"""K780 fixed matrix and power setting. Change grid size only, no NVML writes."""
from k780_scope import (d,Path,os,check,digest,json,gzip,ExitStack,verify_guards,attach,
                        C,build_one,trace,argparse)
import time
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('nvrtc',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--device',action='store_true',required=True)
    a=p.parse_args()
    check(not a.output.exists(),'fresh output')
    dll=a.nvrtc.resolve(strict=True)
    os.environ['PATH']=str(dll.parent)+os.pathsep+os.environ['PATH']
    code,nt,sh=d.render(d.upstream(a.source),'upstream',None)
    prior=json.load(gzip.open(Path(__file__).with_name('k780_warm.json.gz')))
    with os.add_dll_directory(str(dll.parent)):
        lib=C.CDLL(str(dll))
        obj={k:build_one(lib,body,nt,sh) for k,body in [('upstream',code),('watch16',trace(code,16))]}
    for k,(cub,m) in obj.items():
        check(digest(cub)==prior['profiles'][k]['module_input_sha256'],'binary changed')
    with ExitStack() as es:
        info=d.gpu()
        dev=d.Device(es)
        meter=d.Meter(es)
        check(dev.nsm==170,'target')
        loops={k:d.Loop(dev,es,cub,m) for k,(cub,m) in obj.items()}
        data=d.Data(dev,es,1360,65536,81131,'greedy')
        verify=verify_guards(dev,es,data)
        reset,read=attach(dev,es,data)
        out=dict(pre=d.wait_idle(meter,18),profiles={k:m for k,(cub,m) in obj.items()},SMs=dev.nsm,
                 gpu=info['gpu'],driver=info['driver'],ops=data.ops,rows=[],upstream=d.base.UPSTREAM)
        data.clear()
        loops['upstream'].run(data)
        expected=verify().copy()
        out['trace']=digest(expected)
        check(out['trace']==prior['watch']['trace'],'reference mismatch')
        for grid in [34,85,170,170,85,34]:
            for loop in loops.values():loop.blocks=grid
            # Condition this grid for two seconds before sampling, keeping every tile.
            t0=time.perf_counter()
            hist=[]
            while time.perf_counter()-t0<2:
                loops['upstream'].run(data,grid//34)
                hist.append(meter.sample())
            verify(expected)
            base=[]
            for _ in range(18):
                ms=loops['upstream'].run(data,grid//34)
                base.append(dict(launches=grid//34,event_ms=ms,**meter.sample()))
            verify(expected)
            reset()
            data.clear()
            elapsed=loops['watch16'].run(data)
            verify(expected)
            record=read(16)
            out['rows'].append(dict(grid=grid,conditioning=hist,samples=base,event_ms=elapsed,**record,**meter.sample()))
            print(grid,round(data.ops*sum(x['launches'] for x in base)/1e9/sum(x['event_ms'] for x in base),2),
                  len(set(record['sm'])),record['moves'],base[-1]['W'],flush=True)
        out['final']=meter.sample()
    with a.output.open('xb') as fp:fp.write(gzip.compress(json.dumps(out,separators=(',',':')).encode(),compresslevel=5,mtime=0))
if __name__=='__main__':main()
