"""Replay a tagged mosaic pilot with simulated times. Never launches a kernel."""
from pathlib import Path
import base64,sys,gzip
from collections import Counter
HERE=Path(__file__).resolve().parent
ROOT=HERE if (HERE/'six_pilot.py').is_file() else HERE.parent/'public'
sys.path[:0]=[str(HERE),str(ROOT)]
from stream_protocol import need,sha,encode,NS,WORDS
import mosaic_pilot as app,mosaic_plan as design

def simulated():
    plan=design.locked()
    d=dict(**app.identity(plan,True),samples=[],rows=[],checkpoints=[],rechecks=[],
        complete=True,seen=True,final_check=True,after_release=True,
        device_capacity={k:r['grid']//170 for k,r in plan['arms'].items()})
    d['gpu_clients']=dict(policy=app.client_watch.POLICY,source=d['sources']['client_watch.py'],records=[])
    d['pdh_pair']=dict(schema='paired-pdh/1',source=d['sources']['pdh_pair.py'],reads=[])
    d['pdh_spacing']=dict(schema='continuous-second-reader/1',source=d['sources']['pdh_spacing.py'],delays=[])
    t=0;previous=-NS
    def point(force=False):
        nonlocal t,previous
        t+=2000
        if not force and t-previous<205000000:
            d['checkpoints'].append([t,-1]);return
        i=len(d['samples'])
        previous=t
        d['checkpoints'].append([t,i])
        d['gpu_clients']['records'].append([i,1,1,0,0,int(i>=12),1,0])
        d['pdh_pair']['reads'].append([i,2,2,2,5000])
        used=40*(min(t,12*NS)-NS)+387*max(t-12*NS,0)
        d['samples'].append(dict(W=40 if i<12 else 387,C=43 if i<12 else 54,limit=400,enforced=400,
            clock=1000 if i<12 else 2500,flags=0,util=0 if i<12 else 99,compute=0,external=0,new_mixed=0,
            start_ns=t,e0_ns=t+8000,e1_ns=t+8200,sample_ns=t+10000,
            delta_mJ=(used-80000)//1000000,retry_bad=0))
        t+=10000
    for _ in range(12):t+=NS;point(True)
    t+=36000000;point(True)
    seq=list(design.records(plan['deck']))
    for i,(phase,index,side,tag,count) in enumerate(seq):
        t+=100000;start=t;point()
        t+=300000;begin=t
        delay=0
        if phase=='probe':
            # Arbitrary input/width-specific carryover even at lags 17-20.
            j=index-2
            slot=(i-design.START)%208//26
            w=design.widths(j)[min(slot,7-slot)]
            profile=[index,w,[r[3] for r in seq[i-5:i]]]
            delay=int(sha(encode(profile))[:5],16)+((i-design.START)%208)*(index+w)*7
            delay+=design.TYPES.index('q0' if tag=='q0' else tag[0])*18371
            if j==0 and w==64 and seq[i-5][3]=='p64':delay+=2000000
        t+=count*30300000+delay
        end=t;point();t+=count*2300000
        d['rows'].append(dict(phase=phase,index=index,side=side,tag=tag,count=count,words=WORDS*count,
            errors=0,boundaries=True,include_start=start,begin_ns=begin,end_ns=end,checked_ns=t,
            wall_ns=end-begin,event_ns=end-begin-23000))
    point(True);t+=100000;point(True)
    d['end_ns']=t+3000
    return d

def contrasts(info):
    corrected=raw_off=0
    for area in info['widths'].values():
        for key,v in area['pairs'].items():
            a,b=key.split('-')
            d=(design.TYPES.index(a)-design.TYPES.index(b))*18371
            for norm,wall,event,all_in in v:
                need(wall==event and wall[1]==d*design.DEN and norm<=327*design.DEN//65,'adjusted time')
                corrected+=1
                raw_off+=wall[0]!=2*d
    need(corrected==200 and raw_off>0,'exact alternative')
    return corrected,raw_off

def witness():
    # Add an interaction with the current treatment. The saturated model cannot detect it.
    block=design.coefficients(3)
    pos=max(range(10),key=lambda t:abs(block[0,1][t]))
    bias=block[0,1][pos]*2000000
    need(bias!=0,'interaction test')
    return [pos,bias,design.DEN]
def reject(f,*args):
    try:f(*args)
    except (ValueError,AssertionError):return 1
    raise ValueError('bad example accepted')

def negatives(d):
    bad=0
    bad+=reject(app.audit,d,False)
    rows=d['rows'];v=d['samples']
    cases=[(d,'kind','observation'),(d,'complete',False),(d,'plan','0'*64),(d,'seen',False),
           (d,'end_ns',175*NS),(d['device_capacity'],'m64',17),(d['device_capacity'],'p512',0),
           (v[0],'W',170),(v[11],'C',60),(v[24],'C',63),(v[40],'flags',32),(v[-1],'enforced',401),
           (v[32],'delta_mJ',0),(v[18],'compute',.5),(v[7],'util',25),(d['gpu_clients']['records'][4],7,1),
           (d['pdh_pair']['reads'][10],2,3),(d['pdh_spacing'],'delays',[[0,3]]),(d['checkpoints'][8],1,-1),
           (d['checkpoints'][-1],1,-1),(d['sources'],'section_limits.py','bad')]
    for j in (0,16,17,356,357,374,375,379,511,512,1023,1024,1413):
        for k,x in [('tag','bad'),('side',42),('words',0),('errors',True),('count',8),('boundaries',False),
                    ('index',False),('event_ns',900000000),('wall_ns',1),('checked_ns',1),('include_start',2)]:
            cases.append((rows[j],k,x))
    for obj,k,x in cases:
        old=obj[k]
        obj[k]=x
        try:bad+=reject(app.audit,d,True)
        finally:obj[k]=old
    return bad

def main():
    need(sys.argv[1:] in ([],['--pipe']),'mode')
    d=simulated()
    raw=gzip.compress(encode(d),mtime=0)
    info=app.loads(raw,True)
    need(info['gap_ok'] and info['observed_words']==18942689280,'scope')
    matched=contrasts(info)
    need(reject(app.loads,raw)==1 and info['qualification'] is None,'synthetic')
    if sys.argv[1:]:
        print(encode(dict(simulated=True,source=base64.b64encode(raw).decode('ascii'),report=info)).decode('ascii'))
    else:
        print('Rehearsal only',len(d['rows']),'rows',info['observed_words'],'slots',negatives(d),'rejected')
        print('Recovered and different raw contrasts',matched,'interaction counterexample',witness())
if __name__=='__main__':main()
