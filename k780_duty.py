"""Compare separated and back-to-back calls of the exact same instruction probes.
Both rates are reported. No launch gaps are counted as throughput in wall_T.
"""
from k780_device import Device,ExitStack,Pure,gpu,Meter,Path,time,save,check,argparse

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    p.add_argument('--device',required=True,action='store_true')
    a=p.parse_args()
    check(not a.output.exists() and not a.output.with_suffix('.partial').exists(),'fresh file')
    info=gpu()
    with ExitStack() as es:
        d=Device(es)
        check(d.nsm==170,'expected 170 SMs')
        meter=Meter(es)
        tests=[Pure(d,es,mode,8,4) for mode in ['u8mix','fp4sp']]
        out={'gpu':info['gpu'],'driver':info['driver'],'sequences':[]}
        for t in tests:
            t.run(1,True)
            t.run(1)
        for t in tests:
            for gap in [.25,0,.25,0]:
                sample=meter.sample()
                begin=time.perf_counter()
                now=begin
                seq=[]
                ms_sum=0
                count=0
                while now-begin<3:
                    if gap: time.sleep(gap)
                    ms=t.run(1)
                    ms_sum+=ms
                    count+=1
                    now=time.perf_counter()
                    if count<30 or count%10==0:
                        seq.append([round(now-begin,6),ms,t.ops/1e9/ms])
                    if count%80==0:meter.sample()
                report=dict(label=t.label,requested_gap=gap,elapsed=now-begin,total_ms=ms_sum,launches=count,
                            single_ops=t.ops,event_T=t.ops*count/1e9/ms_sum,wall_T=t.ops*count/1e12/(now-begin),
                            before=sample,after=meter.sample(),samples=seq)
                out['sequences'].append(report)
                print(t.label,gap,count,round(report['event_T'],3),round(report['wall_T'],3),flush=True)
        save(a.output,out)
if __name__=='__main__':main()
