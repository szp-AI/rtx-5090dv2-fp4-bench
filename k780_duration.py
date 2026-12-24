"""Whole-launch replication with explicit, shuffled lengths and CUDA events.
No in-loop timestamps, no mining or driver controls. Uses the existing PTX JIT probe.
"""
from k780_fixed import d,random,Path,ExitStack,argparse,check
import json,gzip
import k780_scale as s

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    p.add_argument('--device',action='store_true',required=True)
    p.add_argument('--shared',action='store_true')
    a=p.parse_args()
    check(a.output.name.endswith('.json.gz') and not a.output.exists(),'new .json.gz file required')
    info=d.gpu()
    with ExitStack() as es:
        dev=d.Device(es)
        check(dev.nsm==170,'SM count')
        meter=d.Meter(es)
        pre=meter.sample() if a.shared else d.wait_idle(meter,20)
        levels=[256,512,768,896,1024,2048,4096]
        fns,ptx={},{}
        for op in ('u8mix','fp4sp','ffma'):
            for n in levels:
                tmp={}
                rounds=n*(4 if op=='ffma' else 1)
                h=s.test(dev,es,tmp,op,256,rounds=rounds)
                check(h==ptx.setdefault(op,h),'PTX changed')
                fns[op,n]=tmp[op,256]
                meter.sample()
        result=dict(mode='shared' if a.shared else 'idle',gpu=info['gpu'],driver=info['driver'],
                   SMs=dev.nsm,pre=pre,shmem=65536,ptx=ptx,lane_checks=True,levels=levels,
                   timing_columns=['start_ns','end_ns','cycles','start_SM','end_SM'],rows=[])
        rng=random.Random(299031)
        for rep in range(17):
            order=list(fns)
            rng.shuffle(order)
            for mode,n in order:
                row=fns[mode,n](dev.nsm)
                row.update(rep=rep,level=n,**meter.sample())
                result['rows'].append(row)
        result['final']=meter.sample()
        with a.output.open('xb') as file:
            with gzip.GzipFile(filename='',mode='wb',fileobj=file,mtime=0) as g:
                g.write(json.dumps(result,separators=(',',':')).encode('ascii'))
        print(len(result['rows']),result['final'])
if __name__=='__main__':main()
