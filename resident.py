"""Signed FP4 register-reuse control. Synthetic repetition, not an inference throughput test."""
from gemm import (Device,ExitStack,THREADS,gpu,health,problem,prepare,Path,
                  argparse,json,time,statistics,M,N,np)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    p.add_argument('--longer',action='store_true',help='Four pairs with 4096 and 8192 reuses')
    p.add_argument('--standalone',action='store_true',help='Only for machines without the local miner')
    a=p.parse_args()
    if a.output.exists():
        raise FileExistsError(a.output)
    init=None if a.standalone else health()
    print('Preflight',gpu(),init,flush=True)
    checks,rows=[],[]
    def check():
        if init:
            curr=health()
            if (curr['uptime_s']<init['uptime_s'] or curr['accepted']<init['accepted']
                    or curr['invalid']>init['invalid']):
                raise RuntimeError('Miner state changed')
    data=problem(34019,k=128)
    counts=[4096,8192] if a.longer else [256,512,1024,2048]
    if np.max(np.abs(data[3]))*4*max(counts)>2**24:
        raise RuntimeError('FP32 exact range check failed')
    with ExitStack() as es:
        dev=Device(es)
        runners={}
        for n in counts:
            check()
            runners[n]=prepare(dev,es,True,data,resident=n)
            runners[n]()
            time.sleep(0.8 if a.longer else 0.35)
        for i in range(4 if a.longer else 10):
            checks.append(dict(completed=len(rows),**gpu()))
            for n in counts[i%len(counts):]+counts[:i%len(counts)]:
                check()
                rows.append(dict(reuses=n,**runners[n]()))
                if sum(r['ms'] for r in rows)>70:
                    raise RuntimeError('Event interval budget exceeded')
                time.sleep(0.85 if a.longer else 0.37)
    check()
    checks.append(dict(completed=len(rows),**gpu()))
    print('Postflight',gpu(),None if a.standalone else health())
    for n in counts:
        t=[r['effective_TOPS'] for r in rows if r['reuses']==n]
        print(n,'min/median/max',*[round(v,2) for v in (min(t),statistics.median(t),max(t))],
              '>=3352',sum(v>=3352 for v in t))
    print('Total kernel intervals in ms',round(sum(r['ms'] for r in rows),4))
    out=dict(test='longer' if a.longer else 'resident',M=M,N=N,K=128,seed=34019,SMs=dev.nsm,threads=THREADS,
             numpy=np.__version__,miner_monitored=init is not None,checks=checks,rows=rows)
    with a.output.open('x',encoding='utf-8') as h:
        json.dump(out,h,indent=2)


if __name__=='__main__':
    main()
