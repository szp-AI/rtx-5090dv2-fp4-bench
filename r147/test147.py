"""Exercise each launch, carry chain, return phase and original host verifier without loading CUDA."""
from pathlib import Path
from types import SimpleNamespace as Box
from time import perf_counter_ns
from base64 import b64encode
import argparse,ctypes as c,sys,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
import run147 as worker,queue147 as new
from base147 import r,f,g,need,audit,enc,sha,version,extra_clock
from queue147 import Addr,Ptr,I,B,PAD,D,rotor
old=r.queue
def empty(v,slot):
    # Abstract address numbers. This test inspects argument values only.
    base=0x100000000+slot*0x10000000
    src,dst=Addr(base),Addr(base+0x2000000)
    values,program=r.dr.pack(src.value,dst.value,v)
    return Box(src=src,dst=dst,a=base+0x4000000,pending=False,args=values,program=program,
          events=[Ptr(100+slot*10+i) for i in range(6)])
def staged(v,desc,cls):
    d=object.__new__(cls)
    d.slots=[empty(v,i) for i in range(6)]
    d.groups=d.launches=0
    d.v=v;d.fn=Ptr(7);d.up=Ptr(8);d.main=Ptr(9);d.prefix=None
    if desc is not None:
        q=d.prefix=object.__new__(old.Prefix)
        q.storage=[Box(ctypes=Box(data=0x400000000+i*0x10000000),nbytes=desc['bytes']+2*PAD) for i in range(D)]
        q.jobs=0;q.slots=d.slots;q.open=[None]*D;q.desc=desc;q.fold=desc['fold']
        d.plans=rotor.build(d.slots,q.storage,q.fold)
    return d
def commands(d,i):
    s=d.slots[i%D]
    s.token=old.marker(i)
    sent=[]
    def record(key,*args):
        if key=='cuLaunchKernel':
            fn,x,y,z,u,w,t,space,queue,params,post=args
            need((fn.value,x,y,z,u,w,t,space,queue.value,post)==(7,d.v['grid'],1,1,d.v['threads'],1,1,0,9,None),'launch')
            words=[Addr.from_address(p).value for p in params[:3]]
            need(words==[s.src.value+PAD,s.src.value+PAD+tr.SKIP,s.dst.value+PAD],'kernel pointers')
            sent.append([key,*[c.c_uint.from_address(p).value for p in params[3:]]])
        else:
            sent.append([key,*[v.value if hasattr(v,'value') else v for v in args]])
    tr=r.dr.t
    d.cu=record
    d.launch(s,False)
    need(d.groups==i+1 and d.launches==(i+1)*len(d.v['args']) and s.pending,'submission accounting')
    if d.prefix:
        q=d.prefix
        need(q.open[i%D]==[i,q.desc['copies']],'scheduled return')
        q.open[i%D]=None
    s.pending=False
    return sent
def trace(v,desc=None):
    a=staged(v,desc,old.Device);b=staged(v,desc,new.Device)
    total=jobs=copies=bytes_out=0
    for i in range(360 if desc else 12):
        x=commands(a,i);y=commands(b,i)
        s=b.slots[i%D];pos=4
        need(x[pos]==['cuMemsetD8Async',s.dst.value+PAD,112,B,8] and
            y[pos]==['cuMemsetD8Async',s.dst.value+PAD,123,B,8] and x[:pos]+x[pos+1:]==y[:pos]+y[pos+1:],
            'changed CUDA calls')
        need(y[1]==['cuMemsetD8Async',s.src.value,s.token,I+2*PAD,8] and
             y[2]==['cuMemcpyHtoDAsync_v2',s.src.value+PAD,s.a,I,8] and
             y[3]==['cuMemsetD8Async',s.dst.value,s.token,B+2*PAD,8],'data and boundary writes')
        need([row[1:] for row in y if row[0]=='cuLaunchKernel']==v['args'],'rounds and carry flags')
        expected=[]
        if desc:
            page=b.prefix.storage[i%D].ctypes.data
            rot=rotor.rotation(desc['fold'],i)
            for j,off,dst,n in old.t.schedule(desc['fold'],rot):
                expected.append([j,page+PAD+dst,s.dst.value+off,n,9])
        sent=[];j=-1
        for row in y:
            if row[0]=='cuLaunchKernel':j+=1
            elif row[0]=='cuMemcpyDtoHAsync_v2':sent.append([j,*row[1:]])
        need(sent==expected,'per-launch copies')
        total+=len(y);jobs+=1;copies+=len(sent);bytes_out+=sum(w[3] for w in sent)
    return [v['study'],v['tag'],None if desc is None else desc['label'],jobs,b.launches,copies,bytes_out,total]
def dry():
    new.verify()
    programs=g.r.supported()
    traces=[trace(v) for v in programs]
    for label in ('tap0','tap1','tap3','tap6'):
        traces.append(trace(g.r.identity(106,'c31'),g.describe(label)))
    return traces
def real(key,folder,library,decks):
    plans,raw=f.load_decks(decks)
    engines,Reader=r.prior_runner.components(folder.resolve(strict=True),plans)
    check=g.checks.Consumer(library)
    logs=[]
    for label in ('tap0','tap1','tap3','tap6'):
        mode='rehearsal';jobs,books,records=f.assemble(plans,raw,mode)
        now=perf_counter_ns()
        d=old.Host(engines[0],g.describe(label),check,now)
        doc=r.prior_runner.base(mode,key,None,None)
        doc.update(identity=None,screen_records={})
        seg,proof=old.segment(d,mode,(jobs,engines,Reader,books),None,now)
        doc.update(complete=True,prefix=proof,segment=seg)
        output=audit.check(doc,records,None,key,{})
        need(extra_clock(doc)==dict(events=384,largest_ns=0),'host clocks')
        blob=gzip.compress(enc(doc),compresslevel=1,mtime=0)
        result=audit.evaluate(blob,plans,raw,None,key,{})
        need(enc(result)==enc(dict(output,source=sha(blob))) and result['qualified'] is None,'host replay')
        logs.append([b64encode(blob).decode(),result])
    return logs
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--engine',type=Path);parser.add_argument('--library',type=Path)
    parser.add_argument('--decks',nargs=2,type=Path)
    parser.add_argument('--pipe',action='store_true')
    x=parser.parse_args();inputs=x.engine,x.library,x.decks
    need(all(inputs) or not any(inputs),'complete host inputs')
    key=version()
    cases=dry()
    records=real(key,*inputs) if all(inputs) else []
    if x.pipe:print(enc(['host checks only',key,cases,records]).decode())
    else:print('CPU only',len(cases),[sum(v) for v in list(zip(*cases))[3:]],len(records))
if __name__=='__main__':main()
