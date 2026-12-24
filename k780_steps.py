"""Hold CTA count constant for ~1 s at a time, then reverse direction."""
from k780_scale import Device,Meter,ExitStack,check,Path,argparse,test,time,gpu,save
from k780_device import hold

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    p.add_argument('--device',action='store_true',required=True)
    args=p.parse_args()
    check(not args.output.exists() and not args.output.with_suffix('.partial').exists(),'fresh file')
    info=gpu()
    with ExitStack() as es:
        d=Device(es)
        check(d.nsm==170,'170 SMs expected')
        meter=Meter(es)
        print('preflight',meter.sample(),flush=True)
        kernels={}
        nt=512
        tests=['u8mix','fp4sp','ffma']
        pt={m:test(d,es,kernels,m,nt) for m in tests}
        out=dict(gpu=info['gpu'],driver=info['driver'],nt=nt,ptx_sha256=pt,series=[])
        points=[34,68,85,102,119,136,153,170]
        for mode in tests:
            run=kernels[mode,nt]
            for b in points+points[::-1]:
                result=hold(mode+'-'+str(b),lambda n:run.batch(b,n),run.ops*b,8,meter,1.0)
                result.update(blocks=b,mode=mode)
                out['series'].append(result)
            save(args.output,out)
if __name__=='__main__':main()
