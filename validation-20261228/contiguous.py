"""Aggregate an already verified CPU or GPU run with no clock origins or hardware IDs.
Time units are integer ns. Privacy-preserving summaries do not replace raw evidence.
"""
from pathlib import Path
from collections import Counter
from bisect import bisect_right
import sys,argparse,re
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import *
import stream_review as audit
SIZE=256
def sliding(times,elapsed,width):
    # Event at t contributes on [t,t+width). Count integer-ns window endpoints.
    need(times and 0<width<=elapsed and times==sorted(times) and min(times)>0 and max(times)<=elapsed,'coverage')
    step=Counter({width:0,elapsed+1:0})
    for x in times:
        step[max(x,width)]+=1
        step[min(elapsed+1,x+width)]-=1
    run=0;hist=Counter()
    ticks=sorted(step)
    for a,b in zip(ticks,ticks[1:]):
        run+=step[a];hist[run]+=b-a
    need(run+step[ticks[-1]]==0 and min(hist)>=0 and sum(hist.values())==elapsed+1-width,'window sizes')
    return sorted([k,v] for k,v in hist.items())
def quantile(hist,num,denom):
    target=sum(v for k,v in hist)*num
    s=0
    for k,v in hist:
        s+=v
        if s*denom>=target:return k
    raise ValueError('quantile')
def check(d):
    mode=d['mode'];n=d['n'];elapsed=d['elapsed_ns'];host=mode=='host';full=mode=='duration'
    need(d['schema']=='verified-blocks-1' and mode in ('host','duration','pilot') and
         number(n) and n>0 and n%N==0 and number(elapsed) and 0<elapsed<=1900*NS,'mode or size')
    need(n<=(EPOCH*2 if full else EPOCH if host else 4096) and (not full or elapsed>=DURATION),'exposure')
    plan=read(root/'stream_plan.json')
    need(d['tag'] in plan['arms'] and d['image']==plan['arms'][d['tag']]['image'],'tag')
    need(d['manifests']==plan['main_manifests'][:len(d['manifests'])] and
         len(d['manifests']) in ([2] if full else [1,2]),'plans')
    for s in ['artifact','times','receipts']:
        need(re.fullmatch('[0-9a-f]{64}',d[s]),'SHA256')
    data=d['blocks']
    need(len(data)==(n+SIZE-1)//SIZE and d['size']==SIZE and d['errors']==0 and
         type(d['errors']) is int and d['checked_words']==n*WORDS,'total')
    t=k=0;speed=[]
    for i,row in enumerate(data):
        count,wall,event=row
        need(all(number(v) for v in row) and 0<wall and count==min(n-i*SIZE,SIZE) and
             (event==0 if host else event>0),'block')
        t+=wall;k+=event
        speed.append(count*NS/wall)
    need(number(d['tail_ns']) and t+d['tail_ns']==elapsed and d['aggregate_kernel_ns']==k,'closing')
    info=dict(mode=mode,shots=n,batches=n//N,words=n*WORDS,input_bytes=n*I,output_bytes=n*B,
              four_output_hash_bytes=4*n*B,seconds=elapsed/NS,block_shots_per_second=stats(speed),
              average_shots_s=n*NS/elapsed,required_shots_s=GOAL*10**12/OPS,
              gate=None,whole_tops=None,events_tops=None)
    if host:
        need(d['gpu'] is False and not d['minutes'] and not d['windows'] and d['power'] is None,'host mixup')
        return info
    need(d['gpu'] is True and k>0 and serial_possible(k,n,elapsed),'single compute stream')
    q=d['power']
    need(q['n']>=2 and q['power_limit_W']==400 and q['temp_C']['maximum']<63 and
         q['energy_mJ']>0 and q['max_gap_ns']>0 and q['elapsed_ns_x2']>0,'monitor')
    bounds=[q[name] for name in ['entry_gap_ns','energy_gap_bound_ns','power_gap_bound_ns','sample_gap_bound_ns','tail_gap_bound_ns']]
    need(all(number(v) for v in bounds) and max(bounds)==q['max_gap_ns'] and
         bounds[3]>=max(bounds[:3]) and 2*(q['n']-1)*max(bounds)>=q['elapsed_ns_x2'],'monitor coverage')
    need(abs(q['average_W']-q['energy_mJ']*2.e6/q['elapsed_ns_x2'])<1e-8,'energy conversion')
    info.update(whole_tops=tops(n,elapsed),events_tops=tops(n,k),goal_shots=(GOAL*1000*elapsed+OPS-1)//OPS,
          avg_W=q['average_W'],peak_C=q['temp_C']['maximum'],rate_fraction=OPS*n/(elapsed*1000*GOAL))
    if not full:
        need(not d['windows'] and not d['minutes'],'pilot')
        return info
    # At the previous batch boundary the last received shot had not
    # reached duration. Reuse of six slots bounds the unsigned tail.
    mins=d['minutes']
    need(len(mins)==31 and all(number(m) for m in mins) and sum(mins)==n and mins[-1]<=N+RING+1,'minute accounting')
    need(set(d['windows'])=={'60','300','1800'},'window set')
    info.update(minutes=[tops(c,60*NS) for c in mins[:30]],after_minutes=mins[-1],
                windows={},gate=threshold(n,elapsed) and q['max_gap_ns']<=NS and q['n']>2)
    for w,hist in d['windows'].items():
        width=int(w)*NS
        counts=[pair[0] for pair in hist]
        need(counts and counts==sorted(set(counts)) and all(number(k) and k<=n and number(v) and v>0 for k,v in hist)
            and sum(v for k,v in hist)==elapsed-width+1,'histogram')
        m=int(w)//60
        need(all(sum(mins[i:i+m]) in counts for i in range(31-m)),'minute nesting')
        info['windows'][w]=dict(minimum=tops(counts[0],width),maximum=tops(counts[-1],width),
           median=tops(quantile(hist,1,2),width),fraction_at_goal=sum(v for k,v in hist if threshold(k,width))/(elapsed-width+1))
    return info
def from_verified(folder,locks):
    result=audit.review(folder,locks)
    r=read(folder/'run.json.gz');rows=read(folder/'times.json.gz')
    t=[v[6] for v in rows]
    mode=r['mode'];duration=mode=='duration';q=result['rate']
    data=[];prev=0
    for i in range(0,len(t),SIZE):
        u=rows[i:i+SIZE];stop=u[-1][6]
        data.append([len(u),stop-prev,sum(j[8] for j in u)])
        prev=stop
    d=dict(schema='verified-blocks-1',mode=mode,gpu=r['attempted_gpu'],tag=result['tag'],image=r['contract']['image'],
         manifests=[z['lock']['manifest'] for z in r['epochs']],artifact=result['artifact'],times=r['times_sha256'],
         receipts=r['receipts_sha256'],n=len(t),checked_words=q['words'],errors=0,elapsed_ns=r['elapsed_ns'],
         size=SIZE,blocks=data,tail_ns=r['elapsed_ns']-prev,aggregate_kernel_ns=sum(v[8] for v in rows),
         minutes=q['minute_shots']+[q['after_1800_shots']] if duration else [],
         windows={str(y):sliding(t,r['elapsed_ns'],y*NS) for y in [60,300,1800]} if duration else {},
         power=result.get('telemetry'))
    test=check(d)
    need(test['whole_tops']==q['full_rate'] and test['events_tops']==q['event_rate'] and test['gate']==result['device_pass'],'cross-check')
    return d
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('summary',type=Path)
    a.add_argument('--from-verified',type=Path,nargs='+',metavar='DIR')
    args=a.parse_args()
    if args.from_verified:
        d=from_verified(args.from_verified[0],args.from_verified[1:])
        if not args.summary.exists():save(args.summary,d,False)
        need(encode(read(args.summary))==encode(d),'rebuild')
    print(json.dumps(check(read(args.summary)),indent=2))
