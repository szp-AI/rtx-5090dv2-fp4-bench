"""Offline only. Recheck records and calculate start/end envelopes for gap_windows.
The R74 record and original review are separate inputs, never drawn from this branch's main trace.
"""
from pathlib import Path
import json,sys,hashlib,argparse
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import gap_windows as gw,stream_meter as meter
from stream_protocol import need,number,sha,cut,read,save,encode,OPS,WORDS,NS
from duration_profile import energy_brackets,difference
from stream_review import ordered_streams
from stream_protocol import rows_ok
W=16
RANGES={'pilot':[(0,2048,3072),(1,58000,59024)],'duration':[(0,4096,81920),(1,60000,81920)]}

def receipts(sources,mode,n):
    """Expected frame in R74 is wire+actual+reference per task, with matching
    repeated raw and tagged digests for the 16-entry page. Rebuild in order.
    """
    need(n>0 and n%W==0 and mode in RANGES,'page count')
    out=[];total=hashlib.sha256()
    for which,first,stop in RANGES[mode]:
        for a in range(first,stop,W):
            if len(out)*W==n:break
            page=sources[which][68*a:68*(a+W)]
            need(len(page)==68*W,'manifest page')
            pieces=[]
            for offset in range(0,W*64,64):
                pieces.append(page[offset:offset+64]+page[offset+32:offset+64])
            block=b''.join(pieces)+page[-64:-32]*2+page[-32:]*2
            need(len(block)==104*W,'frame size')
            total.update(block);out.append(sha(block))
    need(len(out)*W==n,'capacity')
    return total.hexdigest(),out

def observe(q,v,summary):
    n=v['units'];start=v['start_ns'];end=v['end_ns']
    checks=meter.replay(q,set(range(13))|{13+n,14+n,15+n})
    a=q['samples'];jobs=v['rows']
    need(len(checks)==n+16 and checks[12][1]<=start and v['close_ns']<=checks[-3][0]
         and checks[-3][1]<=end<=checks[-2][0] and all(z['W']>0 for z in a),'monitor boundaries')
    for i,(x,y) in enumerate(checks[13:-3]):
        lo=v['decisions'][i//W] if i%W==0 else jobs[i-1][3]
        need(lo<=x<=y<=jobs[i][0] and (i<3 or y<=jobs[i-3][5]),'submission guard')
    retries={k:(vv,ww) for k,_,_,vv,ww in q['rechecks']}
    expected=[];pred=3;pairs=q['paired_queries'];j=0
    for i,t in enumerate(a):
        if i in retries:
            one,two=retries[i]
            expected.extend([[i,0],[i,1],[i,1],[i,0]])
            spans=[(one['census1_ns'],one['power0_ns'],t['retry_bad']),(one['power1_ns']+88_000_000,two['census0_ns'],0)]
        else:
            expected.extend([[i,0],[i,1]])
            spans=[(t['start_ns'],t['e0_ns'],0)]
        for left,right,faults in spans:
            row=pairs[j];j+=1
            need(len(row)==10 and all(number(x) for x in row),'poll')
            ix,mask,x0,x1,y0,y1,c,d,r,err=row
            need(ix==i and err==faults and max(c,d)<=r<=c+d and err<=r and left<=x0<=x1<=y0<=y1<=right
                 and y1-x0<250_000_000 and (c or y0-x1>=90_000_000),'poll timing')
            need(mask==(int(c>0)+2*int(d>0)) and (pred==3 or mask==3) and mask&pred,'query overlap')
            pred=mask
    need(j==len(pairs) and expected==q['client_checks'],'poll count')
    check=summary['monitor'];power=check['energy']
    gap=max(y['e1_ns']-x['e0_ns'] for x,y in zip(a[12:-2],a[13:-1]))
    need(gap==check['max_gap_ns'] and gap<=NS and check['observations']==len(a)
         and power['consistent'] is power['enough_coverage'] is True,'power coverage')
    bounds=energy_brackets(a,[start,end])
    energy=difference(*bounds)
    need(0<energy[0]<=energy[1] and power['wall_ns']==end-start,'energy')
    # The longest distinct intervals without observed energy growth must not
    # cover even one minute entirely inside the trial.
    counters=energy_brackets(a,range(start,end+1,NS))
    need(all(b[0]>a0[1] for a0,b in zip(counters,counters[60:])),'flat cumulative energy')
    peak=max([t['C'] for t in a]+[t['C'] for z in retries.values() for t in z])
    need(peak==check['max_C'],'peak temperature')
    return dict(peak_C=peak,samples=len(a),max_query_gap_ns=gap,energy_mJ=energy,limit_W=400)

def timings(v,mode):
    rows=v['rows'];n=len(rows);z=v['decisions']
    t0,beg,done,closed,t1=[v[k+'_ns'] for k in ['start','boot','drain','close','end']]
    need(0<t0<beg<done<=closed<=t1<1840*NS and v['units']==n and n>0 and n%16==0 and
         v['words']==n*WORDS and v['guards'] is True and v['errors']==0,'run interval')
    need(len(z)==n//16+1 and all(number(x) for x in z) and
         all((rows[k*16-1][3] if k else beg)<=x<=(rows[k*16][0] if k*16<n else rows[-1][4])
             for k,x in enumerate(z)),'group envelope')
    if mode=='duration':
        need(z[-2]-t0<1800*NS<=z[-1]-t0<=t1-t0<1803*NS,'duration cutoff')
    else:need(mode=='pilot' and n==2048 and t1-t0<90*NS,'pilot scope')
    result=[]
    up=compute=down=beg*1000
    lb=lambda d:max(0,d*999-2_000_000)
    for i,r in enumerate(rows):
        need(len(r)==14 and all(number(x) and x<1840*NS for x in r),'timestamp fields')
        a,b,c,ref,submit,recv,comp,sign,fill,wait,core,lag,copy,span=r
        need(beg<=a<b<=c<=ref<=recv<=comp<=sign<=done and c<=submit<=recv,'host order')
        if i:
            last=rows[i-1]
            need(last[3]<=a and last[4]<=submit and last[6]<=recv and last[7]<=sign,'FIFO')
        if i>=6:need(rows[i-6][7]<=a,'slot in use')
        if i>=3:need(rows[i-3][6]<=a,'depth')
        if i+2<n:need(rows[i+2][3]<=recv,'receive order')
        if i+1<n:need(rows[i+1][2]<=submit<=rows[i+1][3],'deferred submission')
        else:need(ref<=submit<=rows[i-2][5],'last submission')
        need(max(r[8:])<NS and min(fill,core,copy,span)>0 and abs(sum(r[8:13])-span)<=6000
             and lb(span)<=1000*(recv-b),'CUDA events')
        up=max(up,b*1000)+lb(fill)
        compute=max(compute,up)+lb(core)
        down=max(compute,down)+lb(copy)
        need(down<=recv*1000,'three-stream ordering')
        result.append((b,recv,[fill,wait],core,[lag,copy]))
    return result

def later(folder,mode,sources,pilot=None):
    capture=folder/(mode+'.json.gz');data=cut(capture);doc=json.loads(data)
    report=read(folder/(mode+'.json'));plan=gw.policy()
    need(encode(doc)==data and doc['complete'] is report['ready'] is True and
         report['source']==sha(capture.read_bytes()) and doc['mode']==mode==report['mode'] and
         doc['kind']=='device' and doc['series']==plan['deferred_series'] and
         doc['pilot']==report['pilot']==pilot and doc['tag']==report['tag']=='late' and doc['negative']==26,'original review')
    v=doc['segment'];rows=timings(v,mode)
    elapsed=v['end_ns']-v['start_ns'];core=sum(z[3] for z in rows);n=len(rows)
    root_hash,hashes=receipts(sources,mode,n)
    need(report['record']==root_hash==v['record_hash'] and hashes==v['page_hashes'],'all R74 frames')
    need((n,n*WORDS,elapsed,core)==tuple(report[k] for k in ('shots','words','ns','event_ns')),'report totals')
    need(abs(n*OPS/(1000*elapsed)-report['wall_TOPS'])<1e-9 and
         abs(n*OPS/(1000*core)-report['kernel_TOPS'])<1e-9,'rate')
    required=(3352*1000*elapsed+OPS-1)//OPS
    need(report['required']==required and report['duration_pass'] is ((n>=required) if mode=='duration' else None),'target')
    return dict(series=doc['series'],shots=n,words=n*WORDS,elapsed_ns=elapsed,compute_ns=core,
                source=sha(data),archive=report['source'],pilot=pilot,original_ready=True,
                monitor=observe(doc,v,report),receipt=root_hash),rows

def inputs(reserve,base):
    data=[(f/'expected.bin').read_bytes() for f in (reserve,base)]
    old=read(root/'gpu_run.json')
    need([sha(b) for b in data]==old['manifests'][::-1] and all(len(x)==86080*68 for x in data),'manifest identities')
    return data
def build(main,folder,reserve,base):
    p=gw.policy();x=read(root/'gpu_run.json')
    need(x['image']==p['image'] and x['mode']=='duration' and x['tag']=='q0' and x['errors']==0,'q0')
    raw=cut(main/'times.json.gz')
    need(sha(raw)==x['times']==p['immediate_times'],'exact main')
    t=json.loads(raw);rows_ok(t,'duration',x['elapsed_ns']);ordered_streams(t)
    a=[(v[1],v[4],[v[7]],v[8],[v[9]]) for v in t]
    baseline=dict(source=x['times'],shots=len(t),words=len(t)*WORDS,
        elapsed_ns=x['elapsed_ns'],compute_ns=sum(v[3] for v in a),models=gw.analyze(a,p))
    pair=inputs(reserve,base)
    pilot,_=later(folder,'pilot',pair)
    candidate,b=later(folder,'duration',pair,pilot['archive'])
    candidate['models']=gw.analyze(b,p)
    q=dict(settings=gw.PLAN,immediate=baseline,deferred=candidate,claim=None)
    gw.verify(q);return q

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('main',type=Path);parser.add_argument('late',type=Path)
    parser.add_argument('reserve',type=Path);parser.add_argument('base',type=Path)
    parser.add_argument('--pilot-only',action='store_true')
    a=parser.parse_args()
    if a.pilot_only:
        print(later(a.late,'pilot',inputs(a.reserve,a.base))[0])
    else:
        s=build(a.main,a.late,a.reserve,a.base)
        path=root/'gap_comparison.json'
        if not path.exists():save(path,s,False)
        need(encode(s)==encode(read(path)),'comparison drift')
        print(json.dumps(gw.verify(s),indent=2))
