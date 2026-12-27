"""CUPTI host-only GB202 PM plans. Does not access the CUDA driver or create a workload."""
from pathlib import Path
import ctypes as c,sys,runpy,os,json,gzip,hashlib
here=Path(__file__).resolve().parent
def need(v,s):
    if not v:raise ValueError(s)
def get():
    f=here.parent/'r47/plan.py'
    need(hashlib.sha256(f.read_bytes()).hexdigest()=='5bde9820f94691d4ac5cf8b7bac4631e977ba9e8691b5ffefa22e65df369d72e','R47')
    m=runpy.run_path(str(f))
    m['metrics'].update(Y='sm__inst_issued',Z='smsp__inst_issued',i='smsp__issue_active',
        a='smsp__cycles_active',e='smsp__cycles_elapsed',p='smsp__pipe_tensor_cycles_active',
        H='sm__inst_executed_pipe_tensor_subpipe_hmma_realtime',J='sm__inst_executed_pipe_tensor_subpipe_imma_realtime',
        G='sm__inst_executed_realtime',Q='sm__pipe_tensor_cycles_active_realtime',
        h='sm__pipe_tensor_subpipe_hmma_cycles_active_realtime',j='sm__pipe_tensor_subpipe_imma_cycles_active_realtime',
        s='smsp__warps_issue_stalled_selected',n='smsp__warps_issue_stalled_not_selected')
    return m
choices='I Y i Z IY IYiZ T V TV TR VR R IYR Rn Rs ns Tn Ts Tns Rns EATY EATIY EATYViZ EATYHJQGhj EATYHJQGhjViZ EATYa EATPIY EATIR EATR EAVR EATns EARQGhj EATRM EATRB EATIP EATRn'.split()
def plans(folder):
    m=get()
    for nm,h in m['libs'].items():need(m['sha'](folder/nm)==h,'library')
    need({p.name for p in folder.glob('*.dll')}==set(m['libs']),'isolated library directory')
    with os.add_dll_directory(str(folder)):
        lib=c.WinDLL(str(folder/next(iter(m['libs']))))
        h=m['Planner'](lib)
        t=m['layout']('list',m['P'],m['I'],c.POINTER(m['S']),m['U'])
        f=lib.cuptiProfilerHostGetBaseMetrics
        f.argtypes=[c.POINTER(t)];f.restype=m['I']
        with h.handle(1) as obj:
            v=m['param'](t,obj,0)
            need(f(c.byref(v))==0 and v.x3==928,'PM catalog')
            opts=sorted(v.x2[i].decode('ascii') for i in range(v.x3) if v.x2[i].startswith((b'sm__',b'smsp__')))
        need(len(set(opts))==len(opts)==237,'scope')
        pairs={}
        for key in ['T','R']:
            rows=[]
            for name in opts:
                if name==m['metrics'][key]:continue
                m['metrics']['z']=name
                rows.append([name,h.evaluate(1,key+'z'),h.evaluate(1,'z'+key)])
            pairs[key]=rows
        extra={k:[h.evaluate(1,k),h.evaluate(1,k[::-1])] for k in choices}
        return dict(device_run=False,availability_image=False,arch=m['chip'],pairs=pairs,extra=extra)
def verify(doc):
    need(doc['arch']=='GB202' and doc['device_run']==doc['availability_image']==False,'host only')
    m=get()['metrics'];out={}
    for k,rows in doc['pairs'].items():
        names=[r[0] for r in rows]
        need(len(set(names))==len(rows)==236 and names==sorted(names) and all(n.startswith(('sm__','smsp__')) for n in names),'pair scope')
        need(m[k] not in names,'self')
        out[k]=dict(first=sum(a[0]==1 for _,a,b in rows),last=sum(b[0]==1 for _,a,b in rows),
             any_order=sum(min(a[0],b[0])==1 for _,a,b in rows),
             order_changes=sum(a[0]!=b[0] for _,a,b in rows))
    need(set(out)=={'T','R'} and out['T']['first']==118 and out['R']['first']==47,'coverage')
    extras=doc['extra']
    need(set(extras)==set(choices),'named')
    for k in ['TR','VR','EATR','EAVR','Rs','Rn','Tn','Ts']:
        need(all(x[0]==2 for x in extras[k]),'two passes '+k)
    for k in ['I','Y','i','Z','IY','IYiZ']:need(extras[k]==[[1,1784]]*2,'issue configuration')
    for k in ['EATY','EATIY','EATYViZ']:need(extras[k]==[[1,2784]]*2,'Tensor + issue')
    return dict(pairs=out,plans=4*236+2*len(choices))
if __name__=='__main__':
    p=here/'host.json.gz'
    if len(sys.argv)==2:
        res=plans(Path(sys.argv[1]).resolve(strict=True))
        verify(res)
        raw=json.dumps(res,separators=(',',':'),sort_keys=True).encode('ascii')
        if not p.exists():
            with p.open('xb') as f:f.write(gzip.compress(raw,mtime=0))
        need(gzip.decompress(p.read_bytes())==raw,'host plans')
    print(json.dumps(verify(json.loads(gzip.decompress(p.read_bytes())))))
