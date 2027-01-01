"""Synthetic CPU-only records for two related but distinct schedules.
Nothing generated here is a pilot observation, holdout observation or local seal.
"""
from pathlib import Path
import sys,base64,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
import rot_trial as t
from rot_trial import order,screen,bp,signal,encode,sha,need,NS,WORDS
import client_watch
CASES=('null','gain','lag8','lag8+16','mixture','one_side','one_input','alias')
def simulate(seq,meta,pick,scenario):
    need(scenario in CASES and meta['kind']=='simulation' and meta['fixture'] is True,'synthetic input')
    d=dict(**meta,complete=True,seen=True,final_check=True,after_release=True,samples=[],
           rows=[],checkpoints=[],rechecks=[],device_capacity={k:1 for k in meta['arms']})
    d['gpu_clients']=dict(policy=client_watch.POLICY,source=meta['sources']['client_watch.py'],records=[])
    d['pdh_pair']=dict(schema='paired-pdh/1',source=meta['sources']['pdh_pair.py'],reads=[])
    d['pdh_spacing']=dict(schema='continuous-second-reader/1',source=meta['sources']['pdh_spacing.py'],delays=[])
    now=0;last=-NS
    def point(force=False):
        nonlocal now,last
        now+=4000
        if not force and now-last<205000000:
            d['checkpoints'].append([now,-1])
            return
        i=len(d['samples']);last=now;idle=i<12
        d['checkpoints'].append([now,i])
        d['gpu_clients']['records'].append([i,1,1,0,0,int(not idle),2,0])
        d['pdh_pair']['reads'].append([i,2,2,2,6000])
        energy=45*(min(12*NS,now)-NS-4000)+379*max(0,now-12*NS)
        d['samples'].append(dict(W=45 if idle else 379,limit=400,enforced=400,C=44 if idle else 55,
            clock=900 if idle else 2415,util=0 if idle else 98,flags=0,external=0,compute=0,new_mixed=0,
            start_ns=now,e0_ns=now+8000,e1_ns=now+8500,sample_ns=now+10000,
            delta_mJ=energy//1000000,retry_bad=0))
        now+=10000
    for _ in range(12):now+=NS;point(True)
    now+=32000000;point(True)
    body=len(seq)-1008
    for i,(phase,index,side,tag,count)in enumerate(seq):
        now+=90000;start=now;point()
        now+=350000;begin=now
        ms=31*count
        gain=scenario in ('gain','mixture')or scenario=='one_side' and side==1 or scenario=='one_input' and index==2
        if gain and tag==pick:ms-=count
        if scenario=='alias' and tag=='q0_repeat':ms+=count
        if scenario.startswith('lag') and i>=body:
            ms+=7*sum(i>=body+v and seq[i-v][3]==pick for v in ([8]if scenario=='lag8'else [8,16]))
        if scenario=='mixture' and phase=='probe':
            # Add arbitrary integer-valued functions of the preceding eleven
            # physical batches. Buckets never link separate content cells.
            a=max(i-11,i-(i-body)%84)
            hist=[int(v[3]==pick)for v in seq[a:i]]
            ms+=int(sha(encode([index,side,hist]))[:5],16)%6
        now+=ms*1000000
        end=now;point();now+=count*2200000
        d['rows'].append(dict(phase=phase,index=index,side=side,tag=tag,count=count,
           errors=0,boundaries=True,words=count*WORDS,include_start=start,begin_ns=begin,
           end_ns=end,checked_ns=now,event_ns=end-begin,wall_ns=end-begin))
    now+=20000;point(True);now+=45000;point(True)
    d['end_ns']=now+25000
    if meta['schema']==t.VERSION:d['readback']=t.transfer.receipt(t.transfer.layout(seq))
    return d
def packets(mode,d):
    need(d['kind']=='simulation'and d.get('fixture')is True,'only synthetic fixtures')
    raw=gzip.compress(encode(d),compresslevel=2,mtime=0)
    history=[[[0,1],[0,1]]for _ in d['pdh_pair']['reads']]
    scope=bp.document(d,raw,mode,bp.positions(d),history)
    return raw,scope
def box(raw,scope,summary):
    need(summary['kind']=='simulation'and scope['kind']=='simulation','fixture')
    return dict(raw=base64.b64encode(raw).decode('ascii'),scope=scope,summary=summary)
def pilot(mode,pick):
    app,p=screen.fixed(mode)
    seq=list(app.design.records(p['deck']))
    d=simulate(seq,app.identity(p,True),pick,'gain'if pick else 'null')
    raw,scope=packets(mode,d)
    info=app.loads(raw,True)
    need(bp.audit(mode,d,raw,scope,True)['reads']==t.limits.review('scope',d,scope),'checks')
    decision=signal.signal(mode,d['rows'])
    need(decision['proposed']==pick and info['qualification'] is None,'pilot')
    return decision,box(raw,scope,info)
def prior(mode,pick):
    decision,data=pilot(mode,pick)
    link=t.binding(mode,decision,base64.b64decode(data['raw']),data['scope'])
    return link,dict(**data,decision=decision)
def holdout(p,case):
    link=p['prior']
    seq=list(order.samples(link['family'],link['pick']))
    d=simulate(seq,t.identity(p,True),link['pick'],case)
    raw,scope=packets(link['family'],d)
    report=t.review(raw,scope,link,True)
    need(report['qualification']is None and report['kind']=='simulation'and
         report['stricter_mismatches']==0,'replay')
    return d,box(raw,scope,report)
if __name__=='__main__':
    need(sys.flags.isolated and sys.dont_write_bytecode,'isolated')
    for mode,pick in [('six','p128'),('mosaic','c512')]:
        link,_=prior(mode,pick)
        plan=t.plan(link)
        for case in CASES:
            d,r=holdout(plan,case)
            print('simulation',mode,case,len(d['rows']),r['summary']['score']['relative_counts'],flush=True)
