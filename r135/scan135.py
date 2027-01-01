"""Enumerate the bytes in the *expected* FP32 results of fresh device destinations. CPU only."""
from pathlib import Path
from collections import Counter
from hashlib import sha256
import sys,struct,json,gc
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r131').is_dir() else HERE.parent/'release'
def need(ok,why):
    if not ok:raise ValueError(why)
def digest(value):return sha256(value).hexdigest()
def pinned():
    m=ROOT/'r131/SHA256SUMS'
    need(not m.is_symlink() and digest(m.read_bytes())=='47f418becbb0a30174889ba93202e5a1e488eb8ace916cd39eada768d4fd4c42','R131')
    for row in m.read_text('ascii').splitlines():
        h,n=row.split('  ')
        f=m.parent/n
        need(n==Path(n).name and not f.is_symlink() and digest(f.read_bytes())==h,'R131 files')
    f=ROOT/'r114/domain114.json'
    need(not f.is_symlink() and digest(f.read_bytes())=='434f5f885c0219564c3bbd1877959860590328be42b261cc4f89b12ab5544749','domain')
    return json.loads(f.read_bytes())
def anchors():
    pinned()
    sys.path.insert(0,str(ROOT/'r131'))
    import parents131 as src,inputs131 as ip,memory130 as model
    need(src.ROOT==ROOT and Path(model.__file__).resolve()==src.P[130]/'memory130.py','comparison sources')
    return src,ip,model
def collect(ref):
    import numpy as np
    src,ip,model=anchors()
    plan=src.split.plan.axes()
    proof=src.a.proof_inputs()
    book={};usage={};chains={}
    def repeated(y,h):
        data=y.reshape(-1).view('<u4')
        need(y.dtype.str=='<f4' and int(data.size)==4177920,'chain size')
        v,c=np.unique(data,return_counts=True)
        pairs=[[int(word),int(n)] for word,n in zip(v,c,strict=True)]
        need(0<len(pairs)<512 and sum(int(x) for x in c)==4177920,'word support')
        need(chains.setdefault(h,pairs)==pairs,'repeat schedule')
    def mid_check(timed):
        import prefix112 as mid
        p=src.a.t.p
        rot=(1-3)%30
        buf=mid.expected(timed[1][1],6,rot)
        size=p.expected(1,'tap6')
        need(len(buf)==size[1] and digest(memoryview(buf))==size[2],'R112 prefix')
        count=np.zeros(256,dtype=np.int64)
        for j,s,d,length in p.taps.schedule(6,rot):
            if length==p.taps.PAD:continue
            need(length==p.taps.UNIT,'strip length')
            count+=np.bincount(buf[d:d+length],minlength=256)
        need((count>0).all() and int(count.sum())==6*16711680,'complete byte alphabet')
        return dict(anchor=size[2],counts=[int(v) for v in count])
    def add(y,h,k):
        need(y.flags.c_contiguous and y.nbytes==16711680 and y.dtype.str=='<f4' and digest(memoryview(y))==h,'reference word order')
        usage.setdefault(k,[]).append(h)
        if h in book:return
        data=y.reshape(-1).view('u1').reshape(-1,4)
        count=[]
        for j in range(4):
            a=np.bincount(data[:,j],minlength=256)
            need(len(a)==256 and int(a.sum())==4177920,'counts')
            count.append([[int(b),int(a[b])] for b in np.nonzero(a)[0]])
        book[h]=count
    def proofs(proof):
        q,z,e,v=proof
        for k,rows,data in [('105',q['cases'],z),('116',e['rows'],v)]:
            for row in rows:
                if row[6] not in ('clear','full'):continue
                need(row[0]!='mixed' or row[2]==0,'first step')
                target=src.a.proof.reference(row,data,None)
                if row[6]=='full':
                    ref=data[1][row[1]][1].reshape(-1)
                    need(np.array_equal((ref*32768).view('<u4'),target.view('<u4')),'R105 short/long')
                    if row[-1] not in chains:repeated(target,row[-1])
                add(target,row[-1],k)
        x=ip.insert(dict(proofs=proof),plan['basis'])
        for row in plan['basis']['order']:
            add(src.split.plan.expected(x,row),row[-1],'basis')
    proofs(proof)
    del proof
    gc.collect()
    partial=src.split.plan.special(plan['partial'])
    for row in plan['partial']['order']:
        add(src.split.plan.expected(partial,row),row[-1],'partial')
    trial=model.fixture(ref,plan['trial'])
    profiles={106:src.a.s.p.schema(),113:src.a.t.p.schema()}
    ip.timed(dict(inputs=trial,profiles=profiles),plan['trial'])
    for i,(item,h) in enumerate(zip(trial,plan['trial']['outputs'],strict=True)):
        add(item[1],h,'profile')
        if i:repeated(item[1],h)
    args=src.a.p.schema()['arguments']
    lengths={k:x[0][0] for k,x in args.items()}
    need(all(x==src.a.s.p.sequence(1,k) for k,x in args.items()) and
         all(args['c31']==src.a.t.p.sequence(1,k) for k in ('tap0','tap1','tap3','tap6')),'first launches')
    mid=mid_check(trial)
    src.check()
    return dict(device=False,words=4177920,outputs=book,chains=chains,first=lengths,intermediate=mid,uses={k:list(Counter(rows).items()) for k,rows in usage.items()})
def wire(x):return json.dumps(x,sort_keys=True,separators=(',',':')).encode('ascii')+b'\n'
if __name__=='__main__':
    need(len(sys.argv)==3 and sys.argv[1] in ('--save','--verify'),'mode and R36 reference')
    obj=collect(Path(sys.argv[2]))
    raw=wire(obj)
    dst=HERE/'bytes135.json'
    if sys.argv[1]=='--save':
        with dst.open('xb') as f:f.write(raw)
    need(raw==dst.read_bytes(),'histograms')
    print('CPU reference bytes',len(obj['outputs']),len(raw),digest(raw))
