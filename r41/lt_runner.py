"""Bounded independent GEMM screen using NVIDIA cuSPARSELt. No network or miner control.
Only --device NEW_OUTPUT runs any CUDA operations. Reuse the R38 safety and all-word comparator.
"""
from pathlib import Path
from contextlib import ExitStack
import sys,time,os,ctypes as c,struct,argparse
root=Path(__file__).resolve().parent
sys.path[:0]=[str(root),str(root.parent/'g1'),str(root.parent/'DV2-P0')]
from fixture import check,sha,generate,CASES,SEEDS,np,configure
from lt_api import P,I,F,Z,ref,Library,Failure,file_sha,PIN,NV
from guarded_confirm import Monitor
from paired_local import quiet,record,now,pc
from probe import Device
U=c.c_uint64
CLOCK=time.perf_counter_ns
GROUP=4
PAD=4096
MIB=1<<20
SEC=10**9
LAYOUTS=['NT-R','TN-C','NN-R','NT-C','TN-R','NN-C']
SHAPES=['balanced','square','longk']
MAX_ALG=12
def bind_order(n,default):
    ids=[default]+[i for i in range(n) if i!=default]
    if n>MAX_ALG:
        ids=[default]+[ids[1+((n-2)*j)//(MAX_ALG-2)] for j in range(MAX_ALG-1)]
    check(len(ids)==len(set(ids))==min(n,MAX_ALG),'candidate range')
    return ids
class Session:
    def __init__(self,es,watch,api,doc):
        self.start=CLOCK()
        self.watch=watch;self.lt=api;self.doc=doc
        self.dev=Device(es)
        self.cu=self.dev.call
        self.st=self.dev.stream
        check(self.dev.nsm==170 and self.dev.attr(10)==32,'SM scope')
        self.guard()
        mod=P();self.verify=P()
        check(sha(pc.CHECKER)=='181a1e3d2902e2ff1106ff926219beb20506dbe438b5b81104858cd16d134ed6','checker')
        self.cu('cuModuleLoadData',ref(mod),c.c_char_p(pc.CHECKER))
        es.callback(self.cu,'cuModuleUnload',mod)
        self.cu('cuModuleGetFunction',ref(self.verify),mod,b'all_words')
        doc['version']=self.lt.init(es)
        self.guard()
        self.h=self.lt.h
        self.call=self.lt.call
        self.alpha=F(1);self.beta=F(0)
        es.callback(self.sync)
    def t(self):return CLOCK()-self.start
    def guard(self):
        check(self.t()<=165*SEC,'test budget')
        z=self.watch.guard()
        if z is not None:check(z['C']<63 and z['limit']==400 and not z['flags']&232,'thermal or power')
    def sync(self):self.cu('cuStreamSynchronize',self.st)
    def available(self):
        free,total=Z(),Z()
        self.cu('cuMemGetInfo_v2',ref(free),ref(total))
        return free.value
    def alloc(self,es,n):
        if n==0:return None
        check(0<n<3*1024*MIB and self.available()>n+5*1024*MIB,'memory reserve')
        u=U()
        self.cu('cuMemAlloc_v2',ref(u),Z(n))
        es.callback(self.cu,'cuMemFree_v2',u)
        check(u.value%16==0,'pointer alignment')
        return u.value
    def read(self,p,n):
        dst=c.create_string_buffer(n)
        self.cu('cuMemcpyDtoH_v2',dst,U(p),Z(n))
        return dst.raw
    def fill(self,p,n,val):
        self.cu('cuMemsetD8Async',U(p),val,Z(n),self.st)
    def compare_host(self,p,x):
        buf=np.empty(min(16*MIB,x.nbytes),'u1')
        src=x.view('u1').reshape(-1)
        for off in range(0,x.nbytes,buf.size):
            n=min(buf.size,x.nbytes-off)
            self.cu('cuMemcpyDtoH_v2',P(buf.ctypes.data),U(p+off),Z(n))
            if not np.array_equal(buf[:n],src[off:off+n]):
                bad=np.flatnonzero(buf[:n]!=src[off:off+n])
                k=int(bad[0])//4*4
                pair=(buf[k:k+4].tobytes().hex(),src[off+k:off+k+4].tobytes().hex())
                raise ValueError('output differs at word '+str((off+k)//4)+' '+str(pair))
    def upload(self,es,x):
        self.guard()
        check(x.flags.c_contiguous and x.nbytes>0,'upload buffer')
        p=self.alloc(es,x.nbytes)
        self.cu('cuMemcpyHtoD_v2',U(p),P(x.ctypes.data),Z(x.nbytes))
        self.compare_host(p,x)
        return p
    def elapsed(self):
        r=F()
        self.cu('cuEventElapsedTime',ref(r),self.dev.start,self.dev.end)
        check(0<r.value<800,'event time')
        return round(r.value*1e6)
class Matrix:
    def __init__(self,ss,es,fixture):
        self.s=ss
        host,self.meta=fixture
        check([sha(x) for x in host]==self.meta['sha256'],'binding')
        self.m,self.n,self.k=[self.meta[x] for x in ['m','n','k']]
        self.a,self.b,self.sa,self.sb=[ss.upload(es,x) for x in host[:4]]
        self.ref=host[4]
        self.size=self.ref.nbytes
        self.es=es
        self.c=ss.alloc(es,self.size)
        ss.fill(self.c,self.size,0)
        self.golds={}
        self.capacity=self.size+2*PAD
        self.out=ss.alloc(es,GROUP*self.capacity)
        self.valid=ss.alloc(es,4)
        self.scores=ss.alloc(es,4*GROUP)
        self.grid=min(170*8,self.size//(16*256))
        check(self.grid>0,'comparison grid')
        self.lanes=self.grid*256
        ss.fill(self.out,self.capacity*GROUP,255)
        self.dst=[self.out+j*self.capacity+PAD for j in range(GROUP)]
        for p in self.dst:
            ss.fill(p-PAD,PAD,0x6a);ss.fill(p+self.size,PAD,0xa6)
        ss.sync()
        es.callback(ss.sync)
        ss.guard()
    def final_check(self,host):
        s=self.s
        s.sync()
        for ptr,x in zip([self.a,self.b,self.sa,self.sb],host[:4]):
            s.guard();s.compare_host(ptr,x)
        for ptr,x in self.golds.values():
            s.guard();s.compare_host(ptr,x)
        self.guards(GROUP)
        s.doc['readbacks'].append([self.meta['kind'],self.meta['seed']])
    def gold(self,layout):
        key=layout[-1]
        if key not in self.golds:
            v=self.ref if key=='R' else np.ascontiguousarray(self.ref.T)
            self.golds[key]=self.s.upload(self.es,v),v
        self.g,self.expected=self.golds[key]
    def controls(self):
        s=self.s
        self.gold('NT-R')
        for i in [-1,0,self.size-4]:
            s.cu('cuMemcpyDtoDAsync_v2',U(self.dst[0]),U(self.g),Z(self.size),s.st)
            if i>=0:s.fill(self.dst[0]+i,4,255)
            s.fill(self.scores,4,0)
            self.compare(0)
            s.sync()
            check(int.from_bytes(s.read(self.scores,4),'little')==self.lanes-int(i>=0),'comparator control')
            self.guards(1)
        s.fill(self.scores,4,0);self.compare(0);s.sync()
        check(s.read(self.scores,4)==b'\0'*4,'stale result control')
    def compare(self,j):
        s=self.s
        v=(U(self.dst[j]),U(self.g),c.c_uint32(self.size//16),U(self.scores+j*4))
        av=(P*4)(*(c.addressof(a) for a in v))
        s.cu('cuLaunchKernel',s.verify,self.grid,1,1,256,1,1,0,s.st,av,None)
    def guards(self,n):
        s=self.s
        for p in self.dst[:n]:
            check(s.read(p-PAD,PAD)==b'\x6a'*PAD and s.read(p+self.size,PAD)==b'\xa6'*PAD,'guard bytes')
    def descriptor(self,es,layout):
        s=self.s
        self.gold(layout)
        mm=s.lt.new(es,self.m,self.n,self.k,layout,self.sa,self.sb)
        s.fill(self.valid,4,0xff)
        s.call('SpMMAPruneCheck',s.h,mm,self.a,self.valid,s.st)
        s.sync()
        check(s.read(self.valid,4)==b'\0'*4,'sparsity check')
        return mm

class Plan:
    def __init__(self,es,m,mm,cfg=None):
        self.m=m
        s=self.s=m.s
        s.guard()
        begin=s.t()
        self.plan,self.info=s.lt.algorithm(es,mm,cfg)
        st=self.info
        check(0<st['packed']<3*1024*MIB,'compressed bytes')
        self.work=s.alloc(es,st['workspace'])
        self.compressed=s.alloc(es,st['packed'])
        tmp=s.alloc(es,st['scratch'])
        es.callback(s.sync)
        s.sync()
        t=s.t()
        s.call('SpMMACompress',s.h,self.plan,m.a,self.compressed,tmp,s.st)
        s.sync()
        st.update(plan_ns=t-begin,compression_ns=s.t()-t)
    def launch(self,j):
        s=self.s;m=self.m
        s.call('Matmul',s.h,self.plan,ref(s.alpha),self.compressed,m.b,ref(s.beta),
            m.c,m.dst[j],self.work,ref(s.st),1)
    def verify(self):
        s=self.s;m=self.m
        s.guard()
        s.fill(m.dst[0],m.size,255)
        s.sync()
        self.launch(0);s.sync()
        s.compare_host(m.dst[0],m.expected)
        m.guards(GROUP)
        s.fill(m.dst[0],m.size,255)
        s.sync()
        return dict(words=m.size//4,sha256=sha(m.expected))
    def batch(self,n=GROUP):
        s=self.s;m=self.m
        check(1<=n<=GROUP,'batch')
        s.guard()
        a=s.t()
        s.fill(m.scores,4*n,0)
        s.cu('cuEventRecord',s.dev.start,s.st)
        for j in range(n):self.launch(j)
        s.cu('cuEventRecord',s.dev.end,s.st)
        for j in range(n):m.compare(j)
        s.sync()
        t=s.elapsed()
        check(s.read(m.scores,4*n)==struct.pack('<I',m.lanes)*n,'all-word comparison')
        m.guards(n)
        b=s.t()
        check(0<b-a<SEC and t<b-a+100000,'batch or timer')
        return [a,b,t,n]

def meter(s):
    a=s.t()
    z=s.watch.read()
    x=U()
    check(s.watch.lib.nvmlDeviceGetTotalEnergyConsumption(s.watch.handle,ref(x))==0,'energy')
    check(z['C']<63 and z['limit']==400 and not z['flags']&232,'meter')
    return [a,s.t(),x.value,z]

def window(p,role,span=0,groups=0):
    s=p.s;m=p.m
    check((span>0)^(groups>0),'duration mode')
    rec=dict(role=role,kind=m.meta['kind'],seed=m.meta['seed'],index=p.info['index'],
        requested_ns=span,groups=groups,batches=[],meter=[])
    s.doc['windows'].append(rec)
    s.guard()
    # Power samples bracket the wall interval. No monitoring thread competes
    # with the launch loop, and in-window safety checks stay inside the clock.
    rec['meter'].append(meter(s))
    start=rec['start']=s.t()
    next_meter=start+SEC
    while True:
        r=p.batch()
        rec['batches'].append(r)
        if (span and r[1]-start>=span) or (groups and len(rec['batches'])==groups):break
        if r[1]>=next_meter:
            rec['meter'].append(meter(s))
            next_meter+=SEC
    end=rec['end']=s.t()
    rec['meter'].append(meter(s))
    work=sum(x[3] for x in rec['batches'])*m.meta['ops']
    ev=sum(x[2] for x in rec['batches'])
    rec.update(event_tops=work/(ev*1000),wall_tops=work/((end-start)*1000))
    print(role,rec['kind'],rec['seed'],p.info['index'],'event %.2f wall %.2f'%(
        rec['event_tops'],rec['wall_tops']),'groups',len(rec['batches']),flush=True)
    return rec

def identify(p,layout,role):
    r=p.verify()
    r.update(role=role,layout=layout,kind=p.m.meta['kind'],seed=p.m.meta['seed'],plan=p.info)
    p.s.doc['checks'].append(r)
    return r

def smoke(s,data):
    best=None
    for i in range(4):
        with ExitStack() as outer:
            m=Matrix(s,outer,data['smoke',i])
            m.controls()
            s.doc['controls'].append(m.meta['seed'])
            for layout in LAYOUTS if best is None else [best]:
                print('SMOKE',layout,i,flush=True)
                try:
                    with ExitStack() as es:
                        mm=m.descriptor(es,layout)
                        p=Plan(es,m,mm)
                        identify(p,layout,'smoke')
                        window(p,'smoke',groups=1)
                except Failure as e:
                    if best is not None or e.code not in (3,8,10) or e.op in (
                            'Matmul','SpMMACompress','SpMMAPruneCheck'):raise
                    s.doc['skipped'].append(dict(layout=layout,op=e.op,code=e.code))
                    continue
                best=layout
                break
            check(best is not None,'no supported layout')
            m.final_check(data['smoke',i][0])
    s.doc['layout']=best
    return best

def run(s,data):
    layout=smoke(s,data)
    champions={}
    for kind in SHAPES:
        with ExitStack() as outer:
            m=Matrix(s,outer,data[kind,0])
            mm=m.descriptor(outer,layout)
            choices=[]
            todo=[None]
            while todo:
                cfg=todo.pop(0)
                with ExitStack() as es:
                    p=Plan(es,m,mm,cfg)
                    identify(p,layout,'search')
                    if cfg is None:
                        todo=bind_order(p.info['count'],p.info['index'])[1:]
                    window(p,'prime',groups=1)
                    rec=window(p,'search',groups=5)
                    choices.append(rec)
            champs=max(choices,key=lambda x:x['event_tops'])
            champions[kind]=champs['index']
            m.final_check(data[kind,0][0])
    s.doc['selection']=champions
    # Independent selection among shapes using fresh data. Seed 2 does not
    # influence this choice. There are no unverified warm-up launches.
    ranks=[]
    for kind in reversed(SHAPES):
        with ExitStack() as es:
            m=Matrix(s,es,data[kind,1])
            mm=m.descriptor(es,layout)
            p=Plan(es,m,mm,champions[kind])
            identify(p,layout,'rank')
            window(p,'rank-warm',span=200000000)
            ranks.append(window(p,'rank',span=SEC))
            m.final_check(data[kind,1][0])
    winner=max(ranks,key=lambda r:r['event_tops'])
    kind=winner['kind']
    s.doc['choice']=kind
    with ExitStack() as es:
        m=Matrix(s,es,data[kind,2])
        mm=m.descriptor(es,layout)
        p=Plan(es,m,mm,champions[kind])
        identify(p,layout,'holdout')
        window(p,'warm',span=1500000000)
        window(p,'holdout',span=21*SEC)
        m.final_check(data[kind,2][0])

def prepare(api,device,wait,small):
    check(not small or not device,'smoke-only is a CPU check')
    if device:check(device.parent.is_dir() and not device.exists(),'new output file required')
    for n in (1,2,3,11,12,13,14,54,117,8192):
        for i in {0,1 if n>1 else 0,n//2,n-1}:
            ids=bind_order(n,i)
            check(ids[0]==i and all(0<=j<n for j in ids),'enumeration')
    configure()
    keys=[('smoke',i) for i in range(4)]
    if not small:keys+=[(kind,i) for kind in ('longk','square','balanced') for i in range(3)]
    data={x:generate(*x) for x in keys}
    doc=dict(complete=False,scored=False,scope='paired FP4 GEMM, full signed K, exact FP32, offline',
        group=GROUP,pad=PAD,algorithm_budget=MAX_ALG,library=PIN,nvrtc=NV,
        checker=sha(pc.CHECKER),inputs=[v[1] for v in data.values()],
        controls=[],checks=[],readbacks=[],windows=[],skipped=[],code={k:file_sha(root/k)
        for k in ('lt_runner.py','fixture.py','lt_api.py')})
    if not device:
        print('OFFLINE PASS',len(data),'CPU fixtures',len(api.api),'exports')
        return
    print('READY FOR EXCLUSIVE SHORT TEST',now(),flush=True)
    limit=time.monotonic()+wait
    while quiet.competing():
        check(time.monotonic()<limit,'busy')
        time.sleep(.4)
    with ExitStack() as es:
        watch=Monitor(es)
        try:
            watch.ready()
            with ExitStack() as gpu:
                ss=Session(gpu,watch,api,doc)
                run(ss,data)
            watch.guard(force=True)
            check(watch.card==quiet.health() and watch.seen_self,'device validation')
            doc['complete']=True
        except BaseException as exc:
            doc['reason']=str(exc)
            raise
        finally:
            print('GPU RELEASED',now(),flush=True)
            doc.update(samples=watch.all,rechecks=watch.rechecks,seen=watch.seen_self)
            record(device,doc)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('dll',type=Path)
    ap.add_argument('nvrtc',type=Path)
    ap.add_argument('--device',type=Path)
    ap.add_argument('--wait',type=int,default=360)
    ap.add_argument('--small',action='store_true')
    a=ap.parse_args()
    check(0<=a.wait<=600,'wait time')
    with ExitStack() as es:
        api=Library(es,a.dll,a.nvrtc)
        prepare(api,a.device,a.wait,a.small)
if __name__=='__main__':main()
