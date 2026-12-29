"""Same output receipts across short rehearsals under evolving observer versions.

No run is long enough to award a device pass. Use only sample queries fully
inside the host interval. Ignore idle survey and surrounding control launches.
"""
from pathlib import Path
import argparse,sys,json
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import read,save,encode,sha,number,need,NS,OPS,WORDS,tops
import stream_review as sr,clock_consistency as cc,policy_meter as pm
def row(d,t):
    a=d['origin_ns'];b=a+d['elapsed_ns']
    active=[v for v in d['samples'] if a<=v['start_ns'] and v['sample_ns']<=b]
    need(active and all(v['limit']==v['enforced']==400 and v['C']<63 and not v['flags']&232 for v in active),'health')
    flags=[v for v in active if v['flags']&4]
    clocks=None
    if 'clock_events' in d:
        clocks=cc.tighten(d,pm.audit(d))
        cc.check(clocks)
    return dict(artifact=sha(encode(d)),entry=d['sources']['stream_run.py'],elapsed_ns=b-a,
          event_ns=sum(v[8] for v in t),observations=len(active),
          sw_limit=len(flags),limited_below_400=sum(x['W']<400 for x in flags),
          mean_clock_numerator=sum(x['clock'] for x in active),mean_C_numerator=sum(x['C'] for x in active),
          peak_mW=max(round(x['W']*1000) for x in active),counter=clocks)
def build(folders,locks):
    reference=None;rows=[]
    for folder in folders:
        d=read(folder/'run.json.gz');t=read(folder/'times.json.gz')
        raw=(folder/'receipts.bin').read_bytes()
        audit=sr.validate(d,t,raw,locks)
        need(d['mode']=='pilot' and audit['device_pass'] is None and d['contract']['tag']=='q0'
             and d['shots_saved']==len(t)==256 and d['complete'] is True,'trial')
        identity=(d['contract'],d['epochs'],raw)
        if reference is None:reference=identity
        need(identity==reference,'inputs or output bytes changed')
        rows.append(row(d,t))
    return dict(schema='same-work-pilots/1',count=256,images=reference[0],
       identical_receipts=sha(reference[2]),observations=rows,qualifies=None)
def verify(d):
    q=d['observations']
    need(d['schema']=='same-work-pilots/1' and d['qualifies'] is None and d['count']==256 and
        len(q)==5 and len({x['artifact'] for x in q})==5 and
        d['images']==dict(tag='q0',image=read(root/'stream_plan.json')['arms']['q0']['image']),'pilots')
    need(all(type(k) is str and len(k)==64 and bytes.fromhex(k).hex()==k
             for k in [d['identical_receipts']]+[x['artifact'] for x in q]),'references')
    out=[]
    for j,x in enumerate(q):
        name='stream_entry_v'+str(j+1)+'.txt' if j<4 or (root/'stream_entry_v5.txt').is_file() else 'stream_run.py'
        need(x['entry']==sha((root/name).read_bytes()),'recorded source')
        e,t,n,s,k,h,c,w=[x[f] for f in 'elapsed_ns event_ns observations sw_limit limited_below_400 mean_clock_numerator mean_C_numerator peak_mW'.split()]
        need(all(number(v) for v in (e,t,n,s,k,h,c,w)) and 0<t<=e<1800*NS and n>0 and k<=s<=n and
             0<h<=10000*n and 0<c<63*n and 0<w<2000000 and (w>=400000 or s==k),'observations')
        power=None
        if j>=3:
            cc.check(x['counter'])
            p=x['counter']['fields']['sw_power']
            if p['state']=='reported':
                power=p['outer_ns']
                need(number(power) and 0<=p['inner_ns']<=power<=e+x['counter']['extra_ns']+10**6,'counter')
        else:need(x['counter'] is None,'not captured')
        out.append(dict(seconds=e/NS,tops=tops(256,e),events=tops(256,t),readings=n,flags=s,
              below=k,peak_W=w/1000,sampled_mhz=h/n,sampled_C=c/n,reported_power_ns=power))
    speeds=[x['tops'] for x in out]
    return dict(cases=out,distinct_inputs=256,words_per_trial=256*WORDS,spread_pct=100*(max(speeds)/min(speeds)-1),
                total_flags=sum(x['flags'] for x in out),qualification=None)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,nargs=5)
    p.add_argument('--locks',type=Path,nargs=2)
    a=p.parse_args();dest=root/'pilot_comparison.json'
    if a.source:
        doc=build(a.source,a.locks)
        verify(doc)
        if not dest.exists():save(dest,doc,False)
        need(encode(doc)==encode(read(dest)),'comparison mismatch')
    print(json.dumps(verify(read(dest)),allow_nan=False))

