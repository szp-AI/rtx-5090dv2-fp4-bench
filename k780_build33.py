"""R33 compiler and input definitions. Without --device no CUDA context is created."""
import ctypes as C, os, re, tempfile, json, hashlib, random
from pathlib import Path
from collections import Counter
import k780_inputs32 as cpu
import numpy as np
from k780_build32 import issue,d,r,digest,check,MAN,DIR,textbytes

RATIOS=(0,20,30,40,50,100)
WAVES=(1,4,8,16)
SEED={k:tuple(random.Random(3391754+i).sample(range(33000001+i*100000,33099999+i*100000),n))
      for i,(k,n) in enumerate([('AA',64),('AB',16),('B',4),('C',4)])}
SHARES={**{('phase3' if p==30 else 'p'+str(p)):p for p in RATIOS},'head12':30}
SWEEP=tuple(list(SHARES)[:-1])
def split_kernel(p):
    code=(DIR/'phase3.cu').read_text('utf8')
    if p==30:return code
    check(p in RATIOS,'share')
    n=40*p//100
    a,b=divmod(n,5)
    if n==0:
        i=code.index('    U bv[6];')
        j=code.index('\n}',i)
        code=code[:i]+'    (void)acc;'+code[j:]
    else:
        cols=a+bool(b)
        for prev,new in [('bv[6]',f'bv[{2*cols}]'),('j<3;j++',f'j<{cols};j++'),('j<2+(i<2)',f'j<{a}+(i<{b})')]:
            check(code.count(prev)==1,prev)
            code=code.replace(prev,new)
    if n==40:
        i=code.index('    int x=(r+I*16)')
        j=code.index('\n}',i)
        code=code[:i]+'    (void)acc;'+code[j:]
    else:
        code=code.replace('j=2+(I<2)',f'j={a}+(I<{b})')
    if p in (40,100):code=code.replace('#define REGCAP 252','#define REGCAP 254')
    return code

def shadow_kernel():
    # Companion image only. Never combine its throughput with the unchanged dual.
    code=(DIR/'dual.cu').read_text('utf8').replace('unsigned rounds) {','unsigned rounds,unsigned long long* rec) {')
    code=code.replace('    #pragma unroll 8','''    __syncthreads();
    unsigned long long t0,c0;
    unsigned sm0;
    asm volatile("mov.u32 %0, %%smid; mov.u64 %1, %%globaltimer; mov.u64 %2, %%clock64;"
                 :"=r"(sm0),"=l"(t0),"=l"(c0)::"memory");
    asm volatile("" : "+r"(rounds) : "l"(c0) : "memory");
    #pragma unroll 8''')
    i=code.rindex('    #pragma unroll\n    for(int i=0;i<H;i++){')
    return code[:i]+'''    asm volatile(""::"f"(d[0][0][0]),"f"(d[1][0][0]):"memory");
    __syncthreads();
    if(t==0){
      unsigned long long c1,t1;
      unsigned sm1;
      asm volatile("mov.u64 %0, %%clock64; mov.u64 %1, %%globaltimer; mov.u32 %2, %%smid;"
                   :"=l"(c1),"=l"(t1),"=r"(sm1)::"memory");
      auto v=rec+blockIdx.x*5;
      v[0]=sm0;v[1]=sm1;v[2]=t0;v[3]=t1;v[4]=c1-c0;
    }
'''+code[i:]

def sources():
    yield 'head12',(DIR/'head12.cu').read_text('utf8')
    for name in SWEEP:yield name,split_kernel(SHARES[name])
    yield 'dual',(DIR/'dual.cu').read_text('utf8')
    yield 'shadow',shadow_kernel()

def compile33(args):
    os.environ['PATH']=str(args.nvrtc.resolve().parent)+os.pathsep+os.environ['PATH']
    with os.add_dll_directory(str(args.nvrtc.resolve().parent)),tempfile.TemporaryDirectory() as tmp:
        lib=issue.tools(args)
        out={};seen=set()
        for tag,s in sources():
            fp=tag in ('dual','shadow')
            entry='dual' if fp else 'tile28'
            m={}
            cub,log=d.base.compile_only(lib,s,'-O3',record=m)
            if tag in ('head12','phase3','dual'):
                check(digest(cub)==MAN[tag]['cubin'] and digest(s.encode())==MAN[tag]['cuda'],'R32 anchor')
            txt=textbytes(cub,entry)
            sites=Counter(q.split()[0].split('.')[0] for q in issue.sass(args,cub,tmp))
            parse=lambda key:int(re.search(r'(\d+) '+key,log)[1])
            m.update(entry=entry,kind='fp' if fp else 'mix',nt=128 if fp else 256,
                smem=0 if fp else 96768 if tag=='head12' else 96256,
                text_sha256=digest(txt),registers=parse('registers'),loads=parse('bytes spill loads'),
                stores=parse('bytes spill stores'),dp_pct=SHARES.get(tag),
                sites={k:sites[k] for k in ('IMMA','IDP','OMMA','LDL','STL','BAR','CS2R','S2R')})
            for h in (digest(cub),digest(txt)):
                check(h not in seen,'duplicate executable')
                seen.add(h)
            if fp:check(sites['OMMA']>0,'FP4')
            else:
                check((sites['IMMA']>0)==(SHARES[tag]<100),'IMMA')
                check((sites['IDP']>0)==(SHARES[tag]>0),'IDP')
                n=SHARES[tag]*40//100
                check(sites['IMMA']==2*(40-n) and sites['IDP']==64*n,'unrolled body')
            out[tag]=cub,m
            print(tag,m['registers'],m['loads'],m['stores'],digest(cub)[:12],m['sites'],flush=True)
        return out

def fixture(kind,j,w=1,steps=1024):
    seed=SEED[kind][j]
    if kind=='C':
        xs,ys,m=cpu.sparse(seed,steps)
        m.update(kind='fp')
    else:
        xs,ys,m=cpu.integer(seed,True,0,w)
        m.pop('imma')
        m.update(kind='mix',waves=w)
    m.update(inputs=[cpu.sha(u) for u in xs],outputs=[[u.nbytes,cpu.sha(u)] for u in ys])
    return xs,m

def host_key(kind,j,w=1,steps=1024):
    return f'{kind}_{j}_{w}_{steps}'

def all_hosts():
    hosts={}
    for kind,group in SEED.items():
        for j in range(len(group)):
            for w in (WAVES if kind=='B' else (1,)):
                for n in ((512,1024) if kind=='C' else (1024,)):
                    hosts[host_key(kind,j,w,n)]=fixture(kind,j,w,n)
            if j%8==7:print('reference',kind,j+1,flush=True)
        print('CPU checks',kind,len(hosts),flush=True)
    return hosts

def prepare(path):
    hosts=all_hosts()
    kw={'meta':np.frombuffer(json.dumps({k:h[1] for k,h in hosts.items()}).encode(),dtype='u1')}
    for key,(arrays,_) in hosts.items():
        for i,t in enumerate(arrays):kw[key+'_'+str(i)]=t
    with path.open('xb') as out:np.savez(out,**kw)
    print('Local input cache SHA256',digest(path.read_bytes()),flush=True)

def restore(path,h):
    check(digest(path.read_bytes())==h,'fixture cache')
    with np.load(path,allow_pickle=False) as z:
        hosts={}
        for key,m in json.loads(z['meta'].tobytes()).items():
            kind,j,w,steps=key.split('_')
            check(m['seed']==SEED[kind][int(j)],'seed binding')
            x=[z[key+'_'+str(i)] for i in range(len(m['inputs']))]
            check([cpu.sha(t) for t in x]==m['inputs'],'inputs')
            n=170*int(w)
            check(all(t.flags.c_contiguous for t in x),'packed buffers')
            if kind=='C':
                check([t.nbytes for t in x]==[1020*1024*16,1020*20*4] and m['grid']==[1020,1] and
                      m['rounds']==int(steps) in (512,1024) and [p[0] for p in m['outputs']]==[1020*128*64*4],'FP sizes')
            else:
                check([t.nbytes for t in x]==[17*int(w)*160*128,10*256*128,65536*8,64] and m['grid']==[10,17*int(w)] and
                      m['k']==65536 and [p[0] for p in m['outputs']]==[n*40960*4,n*4096*4],'int sizes')
            hosts[key]=(x,m)
        check(len(hosts)==104,'cache count')
        return hosts

if __name__=='__main__':
    args=r.parse(__doc__)
    check(not args.device,'compile only')
    compile33(args)
