"""Strict, offline replay of the locked R61 sampler for longer or different runs."""
from stream_protocol import NS,need,stats,number,math
BASE='W limit enforced C util clock flags'.split()
LOAD='external compute new_mixed'.split()
MAIN='start_ns e0_ns e1_ns sample_ns delta_mJ retry_bad'.split()
EXTRA='census0_ns census1_ns power0_ns power1_ns'.split()
def fields(v,idle,normal):
    ext=MAIN if normal else EXTRA
    need(set(v)==set(BASE+LOAD+ext),'missing or unexpected monitor fields')
    need(all(type(q) in (int,float) and q>=0 and math.isfinite(q) for q in v.values()),'non-numeric monitor')
    need(all(number(v[k]) for k in ext+['clock','flags','C','util','new_mixed']),'integer field')
    need(v['limit']==400 and v['enforced']==400 and v['C']<63 and v['W']<2000 and v['util']<=100 and
         not v['flags']&232 and v['compute']<=v['external']<35 and v['compute']<.5,'guard checks')
    if idle:need(v['C']<60 and v['W']<170 and v['util']<25,'idle sample')
    times=[v[s] for s in ext[:4]]
    need(times==sorted(times),'sampling chronology')
def replay(doc,forced=None):
    samples=doc['samples'];checks=doc['checkpoints']
    need(doc['seen'] is doc['final_check'] is doc['after_release'] is True,'lifetime flags')
    need(len(samples)>=15 and number(doc['end_ns']) and 0<doc['end_ns']<2200*NS,'bounds')
    need(samples[0]['delta_mJ']==0 and samples[0]['start_ns']>0 and samples[-1]['sample_ns']<=doc['end_ns'],'coverage')
    extra=[]
    for j,v in enumerate(samples):
        fields(v,j<12,True)
        if j:
            old=samples[j-1]
            need(v['start_ns']>old['sample_ns'] and v['delta_mJ']>=old['delta_mJ'],'time/energy order')
            if j<12:need(v['start_ns']-old['sample_ns']>=990_000_000,'idle spacing')
        if j>=4:need(min(x['external'] for x in samples[j-4:j+1])<15,'persistent activity')
        if v['retry_bad']:extra.append(j)
    need(samples[11]['start_ns']>=11_900_000_000,'idle duration')
    need([r[0] for r in doc['rechecks']]==extra,'retry count')
    for j,delay,num,a,b in doc['rechecks']:
        need(number(j) and number(delay) and delay<350_000_000 and number(num) and num>0,'retry fields')
        v=samples[j];fields(a,j<12,False);fields(b,j<12,False)
        need(v['retry_bad']==num and v['start_ns']==a['census0_ns'] and
             a['power1_ns']+delay<=b['census0_ns'] and b['census1_ns']<=v['e0_ns'] and
             v['e1_ns']<=b['power0_ns']<=b['power1_ns']<=v['sample_ns'],'retry alignment')
        need(all(v[k]==b[k] for k in BASE) and all(v[k]==max(a[k],b[k]) for k in LOAD),'retry values')
    # Every recorded sample is used once. Only a declared force call may
    # insert a sample earlier than the normal 205 ms decision threshold.
    pos=0;end=0;last=-NS;checked=[]
    for j,(stamp,n) in enumerate(checks):
        need(number(stamp) and type(n) is int and end<=stamp<=doc['end_ns'],'checkpoint')
        due=stamp-last>=205_000_000
        if forced is not None:due|=j in forced
        else:due|=(n>=0)
        need(n==(pos if due else -1),'missed or spurious sample')
        end=stamp
        if due:
            need(n<len(samples) and samples[n]['start_ns']==stamp,'unbound read')
            last=stamp;end=samples[n]['sample_ns'];pos+=1
        checked.append((stamp,end))
    need(pos==len(samples),'unreferenced sample')
    return checked
def region(doc,i,j):
    data=doc['samples'];a=data[i];b=data[j];block=data[i:j+1]
    need(0<=i<j<len(data),'measurement region')
    delta2=b['e0_ns']+b['e1_ns']-a['e0_ns']-a['e1_ns']
    energy=b['delta_mJ']-a['delta_mJ']
    need(energy>0 and delta2>0,'energy interval')
    # The entry time alone is insufficient if a sample is delayed by a retry.
    adjacent=list(zip(block,block[1:]))
    gaps=dict(entry_gap_ns=max(y['start_ns']-x['start_ns'] for x,y in adjacent),
              energy_gap_bound_ns=max(y['e1_ns']-x['e0_ns'] for x,y in adjacent),
              power_gap_bound_ns=max(y['sample_ns']-x['e1_ns'] for x,y in adjacent),
              sample_gap_bound_ns=max(y['sample_ns']-x['start_ns'] for x,y in adjacent))
    active=block[1:-1] or block
    return dict(n=len(block),max_gap_ns=max(gaps.values()),**gaps,power_limit_W=400,
            energy_mJ=energy,elapsed_ns_x2=delta2,average_W=energy*2.e6/delta2,
            power_flag=sum(bool(v['flags']&4) for v in block),
            temp_C=stats([v['C'] for v in block]),reading_W=stats([v['W'] for v in active]),
            sm_clock_mhz=stats([v['clock'] for v in active]),util=stats([v['util'] for v in active]),
            max_external=max(v['external'] for v in block),peak_compute=max(v['compute'] for v in block))
def stream(doc,rows):
    # First twelve are idle, then one after allocation, five controls,
    # before timing, one per timed submission, after joining, five controls,
    # pre-release and post-release. Never infer missing samples as passes.
    size=len(rows);begin=18;end=begin+1+size
    forced=set(range(13))|{begin,end,end+6,end+7}
    need(len(doc['checkpoints'])==end+8,'checkpoint count')
    checked=replay(doc,forced)
    t0=doc['origin_ns'];elapsed=doc['elapsed_ns']
    need(number(t0) and number(elapsed) and checked[begin][1]<=t0 and
         t0+elapsed<=checked[end+1][0] and t0+doc['after_join_ns']<=checked[end][0] and
         checked[end][1]<=t0+elapsed,'timed boundary')
    for k,row in enumerate(rows):
        x,y=checked[begin+k+1]
        prev=rows[k-1][3] if k else 0
        need(t0+prev<=x<=y<=t0+row[0],'guard position')
    i,j=[doc['checkpoints'][key][1] for key in (begin,end)]
    v=region(doc,i,j)
    v['tail_gap_bound_ns']=t0+elapsed-doc['samples'][j]['start_ns']
    v['max_gap_ns']=max(v['max_gap_ns'],v['tail_gap_bound_ns'])
    return v
