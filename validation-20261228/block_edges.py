"""Where does concurrency disappear in marked sparse FP4 launches?
No new instrumentation or GPU access. All summaries use relative intervals.
"""
import sys,json,argparse
from pathlib import Path
from collections import defaultdict
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import warp_summary as w,warp_cycles as wc
from stream_protocol import NS,OPS,number,read,cut,save,encode,sha,need
SM=w.SM
FORMAT='warp-block-edges/1'
def bins(spans,n,end):
    events=[]
    for a,b in spans:
        need(number(a) and number(b) and a<b<=end,'timer')
        events.extend([(a,1),(b,-1)])
    t=0;level=0;areas=[0]*(n+1)
    for now,change in sorted(events):
        areas[level]+=now-t
        t=now;level+=change
        need(0<=level<=n,'simultaneous spans')
    need(level==0,'open interval')
    areas[0]+=end-t
    return areas
def schedule(rows,width,capacity,sm_count):
    need(width>0 and capacity>=width and capacity%width==0 and len(rows)==sm_count*capacity,'grid')
    ends=[];starts=[]
    by_sm=defaultdict(list);combined=defaultdict(list);total=0
    for i in range(0,len(rows),width):
        group=rows[i:i+width]
        ids={u for u,v,a,b,ticks in group}|{v for u,v,a,b,ticks in group}
        need(len(ids)==1 and all(0<=a<b<2*NS and ticks>0 for u,v,a,b,ticks in group),'SM and stamps')
        sm=next(iter(ids))
        l=[r[2] for r in group];r=[r[3] for r in group]
        need(max(l)<min(r),'common block interval')
        starts.append(max(l)-min(l));ends.append(max(r)-min(r))
        total+=max(r)-min(l)
        by_sm[sm].extend(zip(l,r));combined[sm].append((max(l),min(r)))
    latest=max(r[3] for r in rows)
    need(min(r[2] for r in rows)==0 and len(by_sm)==sm_count and
         all(len(v)==capacity for v in by_sm.values()),'equal scheduled counts')
    h=[0]*(capacity+1);whole=0
    for key,group in by_sm.items():
        hist=bins(group,capacity,latest)
        for j,z in enumerate(hist):h[j]+=z
        whole+=latest-bins(combined[key],capacity//width,latest)[0]
    need(sum(h)==sm_count*latest and sum(k*s for k,s in enumerate(h))==sum(z[3]-z[2] for z in rows),'area')
    return dict(counts_ns=h,whole_block_sm_ns=whole,block_ns=total,
        entry_ns=sum(starts),exit_ns=sum(ends),max_entry_ns=max(starts),max_exit_ns=max(ends))
def summarize(folder):
    audit=w.audit(folder)
    prior=read(root/'warp_cycles.json')
    need(encode(prior)==encode(wc.capture(folder)),'marker identity')
    doc=read(folder/'markers.json.gz');blob=cut(folder/'warps.bin.gz')
    images=read(root/'warp_compile.json')
    out={k:[] for k in w.TAGS}
    pos=0
    for r in doc['rows']:
        name=r['tag']
        if not name.endswith('_m'):continue
        t=name[:-2];arm=images[name]
        n=arm['warps']*w.REC.size
        data=blob[pos:pos+n];pos+=n
        if r['phase'] not in ('forward','reverse'):continue
        result=schedule(list(w.REC.iter_unpack(data)),arm['nt']//32,
                    audit['cases'][t]['marked_capacity'],SM)
        out[t].append(result)
    need(pos==len(blob),'unused rows')
    return dict(format=FORMAT,source=sha(encode(prior)),cases=out,pass_3352=None)
def verify(q):
    prior=read(root/'warp_cycles.json');images=read(root/'warp_compile.json')
    clocks=wc.verify(prior)
    need(q['source']==sha(encode(prior)) and q['format']==FORMAT and q['pass_3352'] is None
         and set(q['cases'])==set(prior['cases'])==set(w.TAGS),'origin')
    out={}
    for tag in w.TAGS:
        v=q['cases'][tag]
        cfg=images[tag+'_m'];width=cfg['nt']//32;cap=cfg['warps']//SM
        time=prior['cases'][tag]['markers']
        need(len(v)==len(time)==8 and cap%width==0 and cfg['grid']*width==SM*cap,'geometry')
        total=full=common=union=summed=block=entry=exit=0
        for x,(_,span,area,sm,*_) in zip(v,time,strict=True):
            h=x['counts_ns']
            a,b,c,d,g,j=[x[k] for k in 'block_ns entry_ns exit_ns max_entry_ns max_exit_ns whole_block_sm_ns'.split()]
            need(sm==SM and len(h)==cap+1 and all(number(z) for z in h+[a,b,c,d,g,j]) and
                 d<=b<=d*cfg['grid'] and g<=c<=g*cfg['grid'] and sum(h)==span*SM and sum(h[1:])==area,'sizes')
            mass=sum(k*z for k,z in enumerate(h))
            need(0<j<=area<=a and 0<a-b-c<=a and
                 (a-b-c)*width<=mass<=a*width and area-j<=b+c and h[cap]<=j,'block coverage')
            total+=sum(h);full+=h[cap];common+=j;union+=area
            summed+=mass;block+=a;entry+=b;exit+=c
        out[tag]=dict(launches=len(v),blocks=cfg['grid']*len(v),warps=cfg['warps']*len(v),
          width=width,capacity=cap,common_ratio=1-(entry+exit)/block,
          any_warp=union/total,any_common=common/total,all_warps=full/total,mean_warps=summed/total,
          warps_fraction=summed/(cap*total),max_exit_ns=max(x['max_exit_ns'] for x in v),
          max_entry_ns=max(x['max_entry_ns'] for x in v),
          projection_tops=len(v)*OPS*SM*cap/(1000*summed),plain_tops=clocks[tag]['control_tops'])
    return out
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--source',type=Path)
    args=a.parse_args();p=root/'block_edges.json'
    if args.source:
        q=summarize(args.source)
        verify(q)
        if not p.exists():save(p,q,False)
        need(encode(q)==encode(read(p)),'reported timing')
    print(json.dumps(verify(read(p)),allow_nan=False,indent=2))
