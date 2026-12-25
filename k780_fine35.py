"""Independent fine scalar negative controls. No Tensor code, clocks, or power writes."""
from k780_run35 import *
from k780_pack35 import encode,decode
import lzma,gzip
def source(fp):
    code=r"""
    using u=unsigned;
    extern "C" __global__ __launch_bounds__(32) void fine(u *out,u *marks,u n,u salt,u factor){
        if(gridDim.x!=170 || blockDim.x!=32 || blockDim.y!=1 || n<24 || n>140)return;
        u b=blockIdx.x,t=threadIdx.x;
        u x=b*32+t+7;
        auto stamp=[&](unsigned j){
            if(t==0){
                unsigned long long c,ns;u sm;
                asm volatile("mov.u64 %0, %%clock64; mov.u64 %1, %%globaltimer; mov.u32 %2, %%smid;"
                    :"=l"(c),"=l"(ns),"=r"(sm)::"memory");
                u *p=marks+3*(b*513+j);
                p[0]=sm;p[1]=(u)ns;p[2]=(u)c;
            }
        };
        u move=(37*b+salt)%n;
        stamp(0);
        #pragma unroll 1
        for(u i=0;i<512;i++){
            u loops=(i==0)?n+move:((i==511)?n-move:n);
            #pragma unroll 1
            for(u j=0;j<loops;j++){
                #pragma unroll
                for(int k=0;k<32;k++){
                    asm volatile("mad.lo.u32 %0,%0,1664525,1013904223;":"+r"(x));
                }
            }
            asm volatile(""::"r"(x):"memory");
            stamp(i+1);
        }
        out[32*b+t]=x;
    }"""
    if fp:
        code=code.replace('u x=b*32+t+7;', 'float x=float(b*32+t+7),a=__uint_as_float(factor);')
        code=code.replace('asm volatile("mad.lo.u32 %0,%0,1664525,1013904223;":"+r"(x));',
            'asm volatile("fma.rn.f32 %0,%0,%1,0f3f800000;":"+f"(x):"f"(a));')
        code=code.replace('::"r"(x)','::"f"(x)').replace('out[32*b+t]=x;', 'out[32*b+t]=__float_as_uint(x);')
    return code

def compile_fine(args):
    os.environ['PATH']=str(args.nvrtc.resolve().parent)+os.pathsep+os.environ['PATH']
    bins={}
    with os.add_dll_directory(str(args.nvrtc.resolve().parent)),tempfile.TemporaryDirectory() as tmp:
        lib=issue.tools(args)
        for tag in ('i32','f32'):
            m={}
            cub,log=d.base.compile_only(lib,source(tag=='f32'),'-O3',record=m)
            parse=lambda k:int(re.search(r'(\d+) '+k,log)[1])
            m.update(entry='fine',nt=32,smem=65536,kind='fp',registers=parse('registers'),
                 loads=parse('bytes spill loads'),stores=parse('bytes spill stores'),text_sha256=digest(textbytes(cub,'fine')))
            m['sites']=dict(Counter(x.split()[0].split('.')[0] for x in issue.sass(args,cub,tmp)))
            print(tag,m['cubin_sha256'][:12],m['sites'],flush=True)
            check(not any('MMA' in k for k in m['sites']) and not m['stores'] and not m['loads'],'scalar')
            bins[tag]=cub,m
    return bins

def plan():
    rng=random.Random(3530119)
    for _ in range(6):
        q=[(tag,n) for tag in ('i32','f32') for n in (73,89)]
        rng.shuffle(q)
        for order_ in [q,q[::-1]]:
            for tag,n in order_:yield tag,n,rng.randrange(n)

class Fine(Test):
    def timing(self,unused):
        rows=[]
        with ExitStack() as es:
            dev=self.dev
            q=d.memory(dev,es,5440*4+2*PAD)
            y=d.u64(q.value+PAD)
            nbytes=170*513*3*4
            m=d.memory(dev,es,nbytes)
            for j,(tag,k,salt) in enumerate(plan()):
                if not j%12:device_free()
                pre=self.status()
                dev.call('cuMemsetD8Async',q,150,C.c_size_t(5440*4+2*PAD),dev.stream)
                dev.call('cuMemsetD8Async',m,255,C.c_size_t(nbytes),dev.stream)
                args=[y,m,d.u32(k),d.u32(salt),d.u32(0x3f800000)]
                argv=(d.ptr*len(args))(*(C.addressof(a) for a in args))
                dev.call('cuCtxSynchronize')
                time.sleep(.05)
                a=self.now()
                dev.call('cuEventRecord',dev.start,dev.stream)
                dev.call('cuLaunchKernel',self.fn[tag],170,1,1,32,1,1,65536,dev.stream,argv,None)
                dev.call('cuEventRecord',dev.end,dev.stream)
                dev.call('cuCtxSynchronize')
                b=self.now()
                ms=C.c_float()
                dev.call('cuEventElapsedTime',C.byref(ms),dev.start,dev.end)
                u=tmpread(dev,q.value,5440*4+2*PAD)
                check((u[:PAD]==150).all() and (u[-PAD:]==150).all(),'guards')
                got=u[PAD:-PAD].view('<u4')
                check(np.array_equal(got,scalar_ref(k*512*32,tag=='f32')[:5440]),'result')
                v=tmpread(dev,m.value,nbytes).view('<u4').reshape(170,513,3).transpose(2,1,0).astype('i8')
                v[1]=(v[1]-v[1,0,0]+2**31)%2**32-2**31
                v[1]-=v[1].min()
                v[2]=(v[2]-v[2,:1].copy())%2**32
                check(len(np.unique(v[0]))==170 and (v[0]==v[0,:1]).all() and v[1:].max()<100000000,'IDs/timing')
                check((np.diff(v[1:],axis=1)>0).all(),'monotonic')
                buf=v[:,:,:,None].astype('<u4')
                data=buf.tobytes()
                with (self.root/f'fine{j}.bin').open('xb') as f:f.write(data)
                rows.append(dict(j=j,tag=tag,loops=k,salt=salt,pre=pre,post=self.meter.sample(),got=cpu.sha(got),
                    sha256=digest(data),shape=list(buf.shape),start=a,end=b,event_ns=round(ms.value*1e6)))
        save(self.root,'fine',rows)
        print('Verified fine',len(rows),flush=True)

def pack(root):
    import shutil
    dest=D/'fine'
    dest.mkdir(exist_ok=True)
    assert not any(dest.iterdir())
    rows=json.loads(gzip.decompress((root/'fine.json.gz').read_bytes()))
    for n in ('manifest','power','fine'):shutil.copyfile(root/(n+'.json.gz'),dest/(n+'.json.gz'))
    for start in range(0,len(rows),8):
        body=bytearray()
        for x in rows[start:start+8]:
            data=(root/('fine%d.bin'%x['j'])).read_bytes()
            assert digest(data)==x['sha256']
            p=encode(np.frombuffer(data,'<u4').reshape(x['shape']))
            assert decode(p,x['shape']).tobytes()==data
            body+=len(p).to_bytes(4,'little')+p
        (dest/f'fine{start}.xz').write_bytes(lzma.compress(body,preset=2))
if __name__=='__main__':
    args=r.parse(__doc__)
    bins=compile_fine(args)
    if args.device:
        wait_ready()
        with ExitStack() as es:Fine(args,es,bins).run((None,None,None))
        pack(args.device)
