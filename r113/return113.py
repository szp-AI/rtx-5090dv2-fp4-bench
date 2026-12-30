"""Pinned return storage with a distinct host destination for every intermediate read."""
from pathlib import Path
import sys,ctypes as c
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan113 as p
from plan113 import need,digest,taps as t
PAD=t.PAD
LIMIT=max(t.size(m) for m in t.FOLDS)
RETAIN=2*PAD+LIMIT
def references(inputs):
    import prefix112
    signatures=p.schema()['outputs']
    need(len(inputs)==9,'data')
    results={}
    for i,(_,y,n) in enumerate(inputs):
        need(digest(memoryview(y))==signatures[i] and n==(32768 if i else 1),'reference output')
        if not i:continue
        for tag,m in p.FOLD.items():
            case=i,tag
            expect=prefix112.expected(y,m,(i-3)%30)
            count,size,anchor=p.expected(i,tag)
            need(expect.dtype.name=='uint8' and expect.ndim==1 and expect.flags.c_contiguous and
               len(expect)==size and digest(memoryview(expect))==anchor,'intermediate reference')
            expect.flags.writeable=False
            results[case]=expect
    need(len(results)==32 and sum(v.size for v in results.values())==1368391680,'allocation')
    return results
def allocate(w,stack):
    from device import P,U,ref
    addr=P()
    w.cu('cuMemAllocHost_v2',ref(addr),U(RETAIN))
    stack.callback(w.cu,'cuMemFreeHost',addr)
    stack.callback(w.cu,'cuStreamSynchronize',w.stream)
    need(addr.value and addr.value%16==0,'pinned pointer')
    return w.np.ctypeslib.as_array((c.c_uint8*RETAIN).from_address(addr.value))
def bindings(addr,src,m,rot):
    from device import P,U
    need(type(addr) is int and type(src) is int and min(addr,src)>0 and max(addr,src)<2**63 and
         addr%16==src%16==0,'aligned addresses')
    plan=t.schedule(m,rot);t.check(plan,m,rot)
    steps=[[] for _ in range(31)]
    for j,off,slot,size in plan:
        steps[j].append((P(addr+PAD+slot),U(src+off),U(size)))
    need(not steps[-1] and all(len(v)==2+m for v in steps[:-1]),'intermediate copies')
    return tuple(tuple(x) for x in steps)
def fill(np,dst,expected):
    need(dst.dtype.name=='uint8' and dst.ndim==1 and dst.flags.c_contiguous and dst.flags.writeable
         and dst.size>=2*PAD+len(expected) and not np.shares_memory(dst,expected),'host allocation')
    end=PAD+len(expected)
    dst[:PAD].fill(0xa5);dst[end:end+PAD].fill(0x5a)
    np.bitwise_not(expected,out=dst[PAD:end])
def verify(np,dst,expected):
    end=PAD+len(expected)
    need(dst.size>=end+PAD and (dst[:PAD]==0xa5).all() and (dst[end:end+PAD]==0x5a).all(),'host guards')
    source=dst[PAD:end]
    for i in range(0,len(expected),1<<20):
        need(np.array_equal(source[i:i+(1<<20)],expected[i:i+(1<<20)]),'partial result or guard')
def program(w,stack,refs):
    page=allocate(w,stack)
    table={}
    for (i,tag),data in refs.items():
        table[i,tag]=(data,bindings(page.ctypes.data,w.out.value,p.FOLD[tag],(i-3)%30))
    w.staged=table;w.page=page
def prepare(w,i,tag,n):
    if i==0 or tag in p.BASE:return (None,((),)*n)
    data,steps=w.staged[i,tag]
    need(len(steps)==n and len(data)==t.size(p.FOLD[tag]),'kernel chain')
    fill(w.np,w.page,data)
    return data,steps
def submit(cu,fn,grid,threads,stream,argv,steps):
    count=0
    for (_,arg),sends in zip(argv,steps,strict=True):
        cu('cuLaunchKernel',fn,grid,1,1,threads,1,1,0,stream,arg,None)
        for dst,src,n in sends:
            cu('cuMemcpyDtoHAsync_v2',dst,src,n,stream)
            count+=1
    return count
