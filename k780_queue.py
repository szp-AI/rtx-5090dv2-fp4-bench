"""Fixed total arithmetic work. Single CUDA-event interval per batch.
Vary only the number of consecutive launches per batch, with no intentional sleep.
"""
import k780_scale as s
from k780_fixed import d,random,Path,ExitStack,argparse,check,save,time
import itertools

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    p.add_argument('--device',action='store_true',required=True)
    p.add_argument('--shared',action='store_true')
    a=p.parse_args()
    check(not a.output.exists() and not a.output.with_suffix('.partial').exists(),'fresh output required')
    info=d.gpu()
    with ExitStack() as es:
        dev=d.Device(es)
        meter=d.Meter(es)
        check(dev.nsm==170,'SM count')
        pre=meter.sample() if a.shared else d.wait_idle(meter,20)
        counts=[1,2,4,8,16]
        keys=list(itertools.product(('u8mix','fp4sp','ffma'),counts))
        fns,ptx={},{}
        for mode,count in keys:
            tmp={}
            n=4096*(4 if mode=='ffma' else 1)//count
            h=s.test(dev,es,tmp,mode,256,rounds=n)
            check(h==ptx.setdefault(mode,h),'PTX changed')
            fns[mode,count]=tmp[mode,256]
            meter.sample()
        result=dict(mode='shared' if a.shared else 'idle',gpu=info['gpu'],driver=info['driver'],
                   SMs=dev.nsm,pre=pre,shmem=65536,ptx=ptx,lane_checks=True,counts=counts,rows=[])
        rng=random.Random(904)
        for rep in range(21):
            rng.shuffle(keys)
            for mode,count in keys:
                run=fns[mode,count]
                start=time.perf_counter()
                ms=run.batch(170,count)
                elapsed=time.perf_counter()-start
                result['rows'].append(dict(rep=rep,mode=mode,count=count,ops=170*count*run.ops,
                                      event_ms=ms,wall_s=elapsed,**meter.sample()))
        result['final']=meter.sample()
        save(a.output,result)
        print(len(result['rows']),result['final'])
if __name__=='__main__':main()
