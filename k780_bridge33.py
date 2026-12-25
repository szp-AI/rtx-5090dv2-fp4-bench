"""R33 follow-up. Same dual CUBIN at three launch lengths, paired with the timed companion."""
from k780_run33 import *
from k780_build33 import digest
import gzip,json
SEEDS=tuple(random.Random(339819).sample(range(33920000,33989999),8))
LENGTH=(512,768,1024)

def prepare2():
    hosts={}
    for j,seed in enumerate(SEEDS):
        inputs=None
        for n in LENGTH:
            xs,ys,m=cpu.sparse(seed,n)
            hh=[cpu.sha(u) for u in xs]
            if inputs is None:inputs=hh
            check(inputs==hh,'input drift')
            m.update(inputs=hh,outputs=[[u.nbytes,cpu.sha(u)] for u in ys],kind='fp')
            hosts[f'{j}_{n}']=xs,m
        print('C2 inputs',j,flush=True)
    return hosts

def order2(j):
    rng=random.Random(339917+j)
    lengths=list(LENGTH);rng.shuffle(lengths)
    for n in lengths:
        # Alternate AB/BA at each depth. Total work in longer windows is identical.
        a=['dual','shadow']
        if (j+LENGTH.index(n))%2:a.reverse()
        depths=[1,6144//n]
        if (j//2+LENGTH.index(n))%2:depths.reverse()
        for cnt in depths:
            for tag in a:yield n,cnt,tag
            a.reverse()

class Bridge(Runner):
    def once(self,c,j,n,depth,tag):
        self.check()
        fn,m=self.choose(c,tag)
        self.pilot(c,tag)
        # Same preconditioning work at each depth/length. Poison again after warmup.
        c.clear()
        c.batch(self.fn['dual'],self.images['dual'],49152//n)
        c.clear()
        if tag=='shadow':
            self.dev.call('cuMemsetD8Async',c.shadow,255,C.c_size_t(1020*5*8),self.dev.stream)
        self.dev.call('cuCtxSynchronize')
        before=self.s.read()
        t0=self.s.at()
        self.dev.call('cuCtxSynchronize')
        elapsed=c.batch(fn,m,depth)
        self.dev.call('cuCtxSynchronize')
        t1=self.s.at()
        after=self.s.read()
        data=dict(kind='C2',key=c.key,tag=tag,j=j,rounds=n,depth=depth,cubin=m['cubin_sha256'],
                  start=t0,end=t1,events=[elapsed],before=before,after=after,safety=self.s.safe(),checked=self.verify(c))
        if tag=='shadow':
            a=np.empty((1020,5),'<u8')
            self.dev.call('cuMemcpyDtoH_v2',d.ptr(a.ctypes.data),c.shadow,C.c_size_t(a.nbytes))
            check(np.all(a[:,3]>a[:,2]) and np.all(a[:,:2]<65535),'missing stamps')
            a[:,2:4]-=a[:,2].min()
            data['last_launch']=a.tolist()
        self.doc['rows'].append(data)
    def run(self):
        self.doc['part']='matched FP4 follow-up'
        for j in range(len(SEEDS)):
            device_free()
            from itertools import groupby
            for n,rows in groupby(order2(j),key=lambda z:z[0]):
                with ExitStack() as es:
                    c=self.case(es,f'{j}_{n}')
                    for _,cnt,tag in rows:self.once(c,j,n,cnt,tag)
            print('C2',j+1,len(self.doc['rows']),flush=True)
        self.save()

if __name__=='__main__':
    args=r.parse(__doc__)
    prev=json.loads(gzip.decompress(Path(__file__).with_name('k780_measure33.json.gz').read_bytes()))
    bins={k:v for k,v in compile33(args).items() if k in ('dual','shadow')}
    for k,(_,m) in bins.items():check(m['cubin_sha256']==prev['images'][k]['cubin_sha256'],'image drift')
    hosts=prepare2()
    print('C2 READY',flush=True)
    if args.device:
        until=clock()+240*10**9
        while True:
            try:issue.guard();break
            except ValueError as ex:
                if str(ex)!='competing load' or clock()>=until:raise
                time.sleep(.5)
        with ExitStack() as es:Bridge(args,es,bins,hosts).run()
