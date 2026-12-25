"""Follow-up, start only after the main process exits. Idle counter cadence and all four warp paths."""
from k780_run34 import *
from k780_build34 import path_cases,trace_code,DIR,MAN,re,tempfile,textbytes
from k780_run32 import energy
import lzma
def cadence(meter,s):
    # Same dmon reference and power checks for all four energy-query schedules.
    rows=[]
    cmd=[str(d.SYS/'nvidia-smi.exe'),'dmon','-s','puc','-d','1','-c','45']
    with subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=0x08000000) as proc:
        start=s.at()
        for interval in (0,5,100,20,20,100,5,0):
            issue.guard()
            before=s.safe()
            data=[]
            while True:
                t,e,dt=energy(meter)
                data.append([t-s.zero,e-s.ezero,dt])
                target=data[0][0]+5600000000
                if data[-1][0]>=target:break
                if interval:time.sleep(max(0,(interval*1e6-dt)*1e-9))
                else:time.sleep(max(0,(target-s.at())*1e-9))
            rows.append(dict(ms=interval,pre=before,post=s.safe(),values=data))
            print('poll ms',interval,len(data),round((data[-1][1]-data[0][1])*1e6/(data[-1][0]-data[0][0]),2),flush=True)
        out,err=proc.communicate(timeout=8)
        check(proc.returncode==0 and not err.strip(),'dmon')
    return dict(benchmark_context=False,start=start,dmon=out.decode('ascii').splitlines(),rows=rows)

def full_code():
    return trace_code((DIR/'dual.cu').read_text('utf8'),32).replace('if(t==0){','if((t&31)==0){').replace('blockIdx.x*(1024/stride+1)','(4*blockIdx.x+t/32)*(1024/stride+1)')

def compile_pair(args):
    bins={}
    os.environ['PATH']=str(args.nvrtc.resolve().parent)+os.pathsep+os.environ['PATH']
    with os.add_dll_directory(str(args.nvrtc.resolve().parent)),tempfile.TemporaryDirectory() as tmp:
        lib=issue.tools(args)
        for t,src in [('allwarp',full_code()),('dual',(DIR/'dual.cu').read_text('utf8'))]:
            m={}
            cub,log=d.base.compile_only(lib,src,'-O3',record=m)
            if t=='dual':check(digest(cub)==MAN['dual']['cubin'],'control')
            parse=lambda k:int(re.search(r'(\d+) '+k,log)[1])
            m.update(entry='dual',kind='fp',nt=128,smem=0,registers=parse('registers'),loads=parse('bytes spill loads'),
                     stores=parse('bytes spill stores'),text_sha256=digest(textbytes(cub,'dual')))
            print(t,m['registers'],m['loads'],m['cubin_sha256'][:16],flush=True)
            check(not m['stores'],'spill')
            bins[t]=cub,m
    return bins

def follow(args):
    bins=compile_pair(args)
    hosts={}
    for j,seed in enumerate([34609781,34638549,34666421,34680133]):
        hosts[f'p{j}_1024']=dict(path_cases(seed))[1024]
    print('prepared',flush=True)
    if not args.device:return
    # No launch while the main experiment or a miner is using the card.
    check((D/'raw/loaded.json.gz').is_file(),'first run must be complete')
    with ExitStack() as es:
        b=Bench(args,es,bins,hosts)
        b.save('cadence',cadence(b.meter,b.s))
        b.dev=d.Device(es)
        check(b.dev.nsm==170,'sm')
        b.fn={t:load(b.dev,es,c,m) for t,(c,m) in bins.items()}
        b.im=b.meta['images']
        check(all(m['resident_ctas']==3 for m in b.im.values()),'waves')
        b.save('manifest',b.meta)
        rng=random.Random(340124)
        for j in range(4):
            rows=[]
            with ExitStack() as local:
                c=b.case(local,f'p{j}_1024')
                prime=b.case(local,c.key);prime.clear()
                original=c.argv;size=4080*33*3*8
                mem=d.memory(b.dev,local,size)
                ptrs=(d.ptr*5)(*(C.addressof(x) for x in c.args),C.addressof(mem))
                tasks=[(t,k) for t in ('dual','allwarp') for k in ('rest','train')]
                rng.shuffle(tasks)
                for t,state in tasks:
                    b.check();c.clear()
                    c.argv=ptrs if t=='allwarp' else original
                    b.dev.call('cuMemsetD8Async',mem,255,C.c_size_t(size),b.dev.stream)
                    b.dev.call('cuCtxSynchronize')
                    pre=b.s.read()
                    if state=='rest':time.sleep(.05)
                    else:prime.batch(b.fn['dual'],b.im['dual'],8)
                    a=b.s.at()
                    ns=c.batch(b.fn[t],b.im[t],1)
                    b.dev.call('cuCtxSynchronize')
                    end=b.s.at()
                    data=dict(key=c.key,tag=t,cubin=b.im[t]['cubin_sha256'],start=a,end=end,pre=pre,
                              post=b.s.read(),depth=1,events=[ns],state=state,safe=b.s.safe(),got=b.verify(c))
                    if t=='allwarp':
                        x=np.empty((4080,33,3),'<u8')
                        b.dev.call('cuMemcpyDtoH_v2',d.ptr(x.ctypes.data),mem,C.c_size_t(size))
                        check((x[:,:,0]<65535).all() and (x[:,1:,1]>x[:,:-1,1]).all(),'missing')
                        x[:,:,1]-=x[:,:,1].min()
                        x[:,:,2]-=x[:,:1,2].copy()
                        check(x.max()<2**32,'bounds')
                        packed=x.transpose(2,1,0).astype('<u4').tobytes()
                        data['marks_xz']=base64.b64encode(lzma.compress(packed,preset=2)).decode()
                    rows.append(data)
            b.save('extra'+str(j),dict(rows=rows))
        print('follow-up saved',flush=True)

if __name__=='__main__':follow(r.parse(__doc__))
