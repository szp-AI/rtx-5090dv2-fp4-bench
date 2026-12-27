"""Exact outer duration bounds for three retained FP4 PM traces. No clock model."""
from pathlib import Path
from itertools import accumulate
import gzip,json,hashlib,sys
base=Path(__file__).resolve().parent
original='a08bd42d20b4420ac121307f65f6a2d072649026dfcda6d503ca56ffe114febd'
ops=32768
target=3352*1000  # logical operations per ns
period=1000000   # ns
def need(ok,msg):
    if not ok:raise ValueError(msg)
def extract(path):
    data=Path(path).read_bytes()
    need(hashlib.sha256(data).hexdigest()==original,'parent capture')
    root=json.loads(gzip.decompress(data))
    group=root['captures']['count']
    need(group['metrics'][-1]=='sm__inst_executed_pipe_tensor.sum' and len(group['metrics'])==5,'counter')
    out=[]
    for q in sorted((x for x in group['rows'] if x['tag']=='fp4'),key=lambda x:x['rep']):
        need((q['rep'],q['grid'],q['warps'],q['excluded_tensor'])==(len(out),170,8,0),'workload')
        need(q['overflow']==0 and q['reason']==2 and q['completed']==q['populated']==1+len(q['pm']),'decode')
        t=0;bins=[]
        for row in q['pm']:
            need(len(row)==7 and t==row[0] and int(row[6])==row[6],'contiguous')
            bins.append([row[1]-t,int(row[6])]);t=row[1]
        out.append(bins)
    return out
def sweep(x,window=period,goal=target,unit=ops,caps=(5000,10000)):
    # No interpolation. Give a window the entire count of both end bins
    # even if it overlaps them only briefly. Interior bins are always whole.
    need(window>0 and unit>0 and goal>0,'parameters')
    need(len(x)>0 and all(len(z)==2 and all(type(v) is int for v in z)
         and z[0]>0 and z[1]>=0 for z in x),'bin types')
    a=list(accumulate((z[0] for z in x),initial=0))
    b=list(accumulate((z[1] for z in x),initial=0))
    need(window<=a[-1],'trace shorter than requested interval')
    best=0;aligned=0;maxw=0;n=0
    cap_bounds=[0]*len(caps);survivors=[]
    for l in range(len(x)):
        for r in range(l,len(x)):
            outer=a[r+1]-a[l]
            inner=max(0,a[r]-a[l+1])
            instructions=b[r+1]-b[l]
            gross=instructions*unit
            upper=min(outer*goal,gross)
            # Positive overlap is required at each end, hence a strict >.
            if upper>inner*goal:best=max(best,upper)
            if gross>=outer*goal:aligned=max(aligned,outer)
            if not inner<window<=outer:continue
            n+=1
            maxw=max(maxw,gross)
            internal=max(0,b[r]-b[l+1])
            edge_ns=window-inner
            if gross>=goal*window:
                need_count=max(0,(goal*window+unit-1)//unit-internal)
                survivors.append([l,r,edge_ns,need_count,internal,instructions])
            for j,cap in enumerate(caps):
                bound=min(gross,internal*unit+edge_ns*cap*1000)
                cap_bounds[j]=max(cap_bounds[j],bound)
    return dict(covered_ns=a[-1],bins=len(x),pairs=n,longest_aligned_ns=aligned,
        outer_numerator=best,outer_denominator=goal,window_work_bound=maxw,
        survivors=survivors,hypothetical_caps=list(caps),conditional_bounds=cap_bounds)
def analyze(data):
    need([len(x) for x in data]==[300,300,316],'trace lengths')
    for x in data:
        need(all(16000<=k<=16064 for k,_ in x) and sum(n for _,n in x)==356515840,'counter total')
    return [sweep(x) for x in data]
def run():
    path=base/'fp4_bins.json.gz'
    data=json.loads(gzip.decompress(path.read_bytes()))
    return analyze(data)
if __name__=='__main__':
    if len(sys.argv)>1:
        if len(sys.argv)!=3 or sys.argv[1]!='extract':raise SystemExit('intervals.py [extract PATH_TO_PARENT_GZIP]')
        data=extract(sys.argv[2])
        analyze(data)
        dest=base/'fp4_bins.json.gz'
        if dest.exists():need(json.loads(gzip.decompress(dest.read_bytes()))==data,'parent consistency')
        else:
            with dest.open('xb') as f:f.write(gzip.compress(json.dumps(data,separators=(',',':')).encode(),mtime=0))
    print(json.dumps(run()))
