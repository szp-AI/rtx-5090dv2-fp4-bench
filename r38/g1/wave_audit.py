"""Portable structural replay of short screens and two separate manual counter captures.
Use --full from the prepared lab to regenerate CPU references and CUDA sources.
Counter collection and timing are deliberately disjoint.
"""
from pathlib import Path
import sys,gzip,json,hashlib,math
from statistics import fmean
root=Path(__file__).resolve().parent
def require(x,s):
    if not x:raise ValueError(s)
def sha(b):return hashlib.sha256(b).hexdigest()
tags='q0 q5 q16 Or4x1s0O1 O16 Or16 O8r O8c O4 O2 Q16 Q8 Q4 M16b4 M8w4 M8w8 M4b8'.split()
qt=dict(q5=(5,16),q16=(1,1),Q16=(1,1),Q8=(1,1),Q4=(1,1),
        M16b4=(1,4),M8w4=(1,4),M8w8=(1,8),M4b8=(1,8))
ops=510*128*64*2*128*65536
def replay(a,watch,full=False):
    require(a['complete'] and a['scored'] is False and set(a['images'])==set(tags),'capture')
    require(watch['completed'] and watch['fault'] is None and len(watch['samples'])>=30
            and any(s[-1] for s in watch['samples']) and not any(s[1] for s in watch['samples']),'watch')
    require(all(0<y[0]-x[0]<1500 for x,y in zip(watch['samples'],watch['samples'][1:])),'watch interval')
    require(set(a['code'])=={'wave_build.py','wave_run.py','observed_run.py'}
           and all(sha((root/f).read_bytes())==h for f,h in a['code'].items()),'source digest')
    require(len(a['seeds'])==len(set(a['seeds']))==8 and len(a['inputs'])==6,'seeds')
    if full:
        sys.path.insert(0,str(root))
        import wave_run as wr
        seeds=list(map(int,a['seeds']))
        require(wr.orders(seeds)==a['plan'] and wr.datasets(seeds)[1]==a['inputs'],'inputs or schedule')
        for tag in wr.CONFIG:
            m=a['images'][tag]
            require(wr.geometry(tag)==m['layout'] and sha(wr.source(tag).encode())==m['unit_sha256'],'CUDA identity')
        for tag in wr.Q:
            m=a['images'][tag]
            require(all(m[k]==v for k,v in wr.IM[tag].items()),'pinned image')
        require(a['images'][wr.TAG]['cubin_sha256']==json.loads((root/(wr.TAG+'.json')).read_bytes())['cubin'],'alternate image')
    require(len(a['plan'])==2 and all(len(p)==2 and p[1]==p[0][::-1] and sorted(p[0])==sorted(tags)
                                      for p in a['plan']),'matched orders')
    seq=[('layout',t,0,None,1) for t in tags]
    seq+=[('screen',t,k,j,4) for k,pair in enumerate(a['plan'],1) for j,p in enumerate(pair) for t in p]
    ctr_order=tags+tags[::-1]
    seq+=[(group,t,i//17+1,i//17,1) for group in ['occupancy','tensor'] for i,t in enumerate(ctr_order)]
    require(len(seq)==len(a['rows']),'row count')
    require(len(set(m['cubin_sha256'] for m in a['images'].values()))==len(tags),'images')
    for (phase,t,k,side,count),x in zip(seq,a['rows']):
        big=t not in tags[:4]
        key=str(k)+str(int(big))
        require([x[v] for v in ['phase','tag','side','key','count']]==[phase,t,side,key,count],'row')
        require(x['words']==count*a['inputs'][key]['words']==count*(4 if big else 1)*510*8192 and
                a['inputs'][key]['rounds']==((8192 if big else 32768) if k else 1) and
                not x['errors'] and x['canaries'],'readback')
        require(0<x['wall_ns']<1400000000 and 0<x['event_ns']<1200000000,'duration')
        if phase=='screen':require(min(x['wall_ns'],x['event_ns'])>20_000_000,'short duration')
        for z in (x['pre'],x['post']):
            require(z['limit']==400 and z['C']<65 and z['flags']&232==0,'device')
    common=['sm__cycles_elapsed.sum','sm__cycles_active.sum']
    pipe='sm__pipe_tensor_cycles_active.sum'
    metrics={'tensor':common+[pipe,'sm__inst_executed_pipe_tensor.sum'],
        'occupancy':common+['smsp__warps_active.sum',pipe,'sm__issue_active.sum','smsp__warps_eligible.sum']}
    for group,names in metrics.items():
        r=a['ranges'][group]
        require(r['manual'] and not r['dropped'] and r['passes']==1 and names==r['metrics'] and
                len(r['raw'])==len(r['planned'])==len(r['ms'])==34,'range metadata')
        for i,t in enumerate(ctr_order):
            m=a['images'][t]
            label='x%02d_%s_%d_%d'%(i,t,m['layout']['grid'],m['nt']//32)
            v=r['raw'][i]['counters']
            require(r['raw'][i]['name']==r['planned'][i]==label and len(v)==len(names) and
                    all(math.isfinite(x) and x>0 for x in v) and v[0]>=v[1],'counter identity')
            require(r['ms'][i]==[x['wall_ns'] for x in a['rows'] if x['phase']==group][i]/1e6,'timing link')
    result={}
    for j,t in enumerate(tags):
        im=a['images'][t]
        g=im['layout']
        num,den=qt.get(t,(0,1))
        q=ops*num//(den*16384)
        o=ops*(den-num)//(den*32768)
        require((q,o,ops)==(g['qmma'],g['omma'],g['ops']) and
                im['loads']==im['stores']==im['stack']==0 and im['resident_ctas']==a['loaded'][t],'static work')
        xx=[x for x in a['rows'] if x['phase']=='screen' and x['tag']==t]
        require(len(xx)==4 and sum(x['count'] for x in xx)==16,'timed launches')
        w,e=(16*ops/(1000*sum(x[z] for x in xx)) for z in ['wall_ns','event_ns'])
        occupancy=[];active=[];ratios=[];cycles=[];elapsed=[];eligible=[];samples=[]
        for i in (j,33-j):
            time,busy,warps,tensor,issue,ready=a['ranges']['occupancy']['raw'][i]['counters']
            el,ac,tc,total=a['ranges']['tensor']['raw'][i]['counters']
            require(total==o+q,'hardware instruction total '+t)
            require(0<warps<=48*busy,'active warps')
            occupancy.append(100*warps/(48*busy))
            active.append(100*busy/time)
            ratios.append(100*tensor/(4*busy))
            cycles.append(ac/total)
            elapsed.append(el/total)
            eligible.append(100*ready/warps)
            samples.append(total)
        result[t]=dict(wall=w,event=e,registers=im['registers'],cta_limit=im['resident_ctas'],
            warps_limit=im['resident_ctas']*im['nt']//32,occupancy_pct=fmean(occupancy),
            sm_active_pct=fmean(active),tensor_cycles_over_four_active_pct=fmean(ratios),
            eligible_over_active_pct=fmean(eligible),active_sm_cycles_per_instruction=fmean(cycles),
            elapsed_sm_cycles_per_instruction=fmean(elapsed),inst_total=samples,omma=o,qmma=q,
            windows=[x['count']*ops/(x['wall_ns']*1000) for x in xx])
    return dict(arms=result,screen_launches=272,ranges=68,counter_match=34,
                layouts=17,scored=False,verified_words=sum(x['words'] for x in a['rows']),
                peak_C=max(x['post']['C'] for x in a['rows']),monitor_samples=len(watch['samples']),
                new_mixed_max=max(s[3] for s in watch['samples']))
def load(folder):
    return json.loads(gzip.decompress((folder/'waves.json.gz').read_bytes())),json.loads((folder/'watch.json').read_bytes())
if __name__=='__main__':
    print(json.dumps(replay(*load(root/'wave01'),full='--full' in sys.argv),indent=2))
