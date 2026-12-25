"""R34 offline build, deterministic inputs. No power, clock, pool or CUDA runtime changes."""
from k780_build33 import issue,d,r,check,digest,DIR,MAN,os,tempfile,C,textbytes,re,Counter,Path,np,cpu,random,json
from r34 import cases33 as s2
D=DIR.parent/'r34'
REF=json.loads((D/'sources.json').read_text())
FP=('f4','f8','f2','f82','f42')
MM=('m0','m3','m10')
GAPS=(0,100,500,1000,2000,5000,10000,50000)
SCAN=(128,288,464,576,640,832,1024,2048,4096)
SEEDS={k:random.Random(346038+i).sample(range(34000000+100000*i,34099999+100000*i),n)
       for i,(k,n) in enumerate([('path',12),('enc',12),('long',1),('int',8),('load',1)])}

def trace_code(dual,stride):
    # Each CTA's lane 0 in warp 0 provides one path. Do not synchronize between marks.
    pos=dual.index('    #pragma unroll 8')
    end=dual.index('    #pragma unroll\n    for(int i=0;i<H;i++){',pos)
    ops=dual[dual.index('        op(',pos):end].rsplit('    }',1)[0]
    check(ops.count('op(')==32,'dual core')
    head=dual[:pos].replace('unsigned rounds) {','unsigned rounds,unsigned long long *marks) {')
    head=head.replace('rounds==0 || rounds>1024','rounds!=1024')
    return head+"""
    using L=unsigned long long;
    constexpr int stride=STRIDE;
    auto stamp=[&](int idx) {
        if(t==0){
            L clk,ns; unsigned sm;
            asm volatile("mov.u64 %0, %%clock64; mov.u64 %1, %%globaltimer; mov.u32 %2, %%smid;"
              :"=l"(clk),"=l"(ns),"=r"(sm)::"memory");
            L *dst=marks+(blockIdx.x*(1024/stride+1)+idx)*3;
            dst[0]=sm; dst[1]=ns; dst[2]=clk;
        }
    };
    __syncthreads();
    stamp(0);
    #pragma unroll 1
    for(int chunk=0;chunk<1024/stride;chunk++){
        #pragma unroll 8
        for(int k=0;k<stride;k++){
""".replace('STRIDE',str(stride))+ops+"""
        }
        asm volatile(""::"f"(d[0][0][0]),"f"(d[1][0][0]):"memory");
        stamp(chunk+1);
    }
"""+dual[end:]

def sources():
    for tag in FP+MM:
        s=(D/(tag+'.cu')).read_text('utf8')
        yield tag,s
        if tag in MM:
            check(s.count('gridDim.x!=170 ')==1,'fixed grid')
            yield tag+'x',s.replace('gridDim.x!=170 ','gridDim.x!=2720 ')
    for t in ('strips','interval'):yield t,(D/(t+'.cu')).read_text('utf8')
    dual=(DIR/'dual.cu').read_text('utf8')
    yield 'dual',dual
    yield 'extended',dual.replace('rounds>1024','rounds>4096')
    for n in (32,128):yield 'trace'+str(n),trace_code(dual,n)
    yield 'phase3',(DIR/'phase3.cu').read_text('utf8')

def build(args):
    os.environ['PATH']=str(args.nvrtc.resolve().parent)+os.pathsep+os.environ['PATH']
    result={};seen=set()
    with os.add_dll_directory(str(args.nvrtc.resolve().parent)),tempfile.TemporaryDirectory() as tmp:
        lib=issue.tools(args)
        for t,code in sources():
            if t=='phase3':entry,nt,dyn='tile28',256,96256
            elif t=='interval':entry,nt,dyn='interval',256,0
            elif t=='strips' or t.startswith('m'):entry,nt,dyn='hetero',256,96256
            else:entry,nt,dyn='dual',128,0
            m={}
            cub,log=d.base.compile_only(lib,code,'-O3',record=m)
            sites=Counter(q.split()[0].split('.')[0] for q in issue.sass(args,cub,tmp))
            grab=lambda k:int(re.search(r'(\d+) '+k,log)[1])
            m.update(entry=entry,nt=nt,smem=dyn,kind='fp' if nt==128 or t in ('strips','interval') else 'mix',
                text_sha256=digest(textbytes(cub,entry)),registers=grab('registers'),loads=grab('bytes spill loads'),
                stores=grab('bytes spill stores'),sites={k:sites[k] for k in ('IMMA','OMMA','IDP','STL','LDL','BAR','CS2R','S2R')})
            print(t,m['cubin_sha256'][:12],m['registers'],m['loads'],m['stores'],[sites[k] for k in ('IMMA','OMMA','IDP')],flush=True)
            for h in (digest(cub),m['text_sha256']):
                check(h not in seen,('binary alias',t))
                seen.add(h)
            if t in REF:check(all(m[k]==v for k,v in REF[t].items()),'S2 mismatch '+t)
            if t in ('dual','phase3'):check(digest(cub)==MAN[t]['cubin'],'R33 mismatch')
            if t in ('strips','interval'):check(not sites['IMMA'] and not sites['OMMA'],'non-tensor control')
            if t=='strips':check(m['registers']<=128 and not m['stores'] and sites['IDP']>0,'DP resources')
            if nt==128:check(sites['OMMA']>0,'FP4')
            result[t]=(cub,m)
    return result

def fp_case(seed,n,tag,verify=True):
    xs,v=s2.sparse(seed,n,tag,verify=verify)
    v.update(ops=510*2*128*64*128*2*n,seed=seed)
    return xs,v

def path_cases(seed):
    xs,ys,m=cpu.sparse(seed,1024)
    gold=(ys[0].astype('f8')/1024*16).astype('i4')
    check(np.array_equal(gold*64.,ys[0]) and np.max(np.abs(gold)) * 4096 < 2**24,'exact FP4')
    for n in sorted(set(SCAN+(512,))):
        expected=(gold*(n/16.)).astype('<f4')
        yield n,(xs,dict(inputs=list(map(cpu.sha,xs)),outputs=[(expected.nbytes,cpu.sha(expected))],kind='fp',
            grid=[1020,1],rounds=n,seed=seed,ops=1020*128*64*128*4*n))

def int_case(seed,w):
    # Repeat independent warps with a different cyclic permutation in each of 16 waves.
    xs,m=s2.integer(seed,16384,verify=True)
    rg=np.random.default_rng(seed+802)
    ix=np.stack([rg.permutation(1360) for _ in range(w)])
    ref=(xs[0].astype('i4')@xs[1].astype('i4').swapaxes(1,2))*16384
    check(cpu.sha(ref)==m['outputs'][0][1],'integer')
    out=ref[ix]
    xs=[x[ix] for x in xs]
    return xs,dict(inputs=list(map(cpu.sha,xs)),outputs=[(out.nbytes,cpu.sha(out))],kind='fp',
        grid=[170*w,1],rounds=16384,seed=seed,ops=1360*w*32*40*32*2*16384)

def hosts():
    values={}
    xs,ys,m=cpu.integer(SEEDS['load'][0],True,0)
    m.update(kind='mix',inputs=list(map(cpu.sha,xs)),outputs=[(t.nbytes,cpu.sha(t)) for t in ys])
    values['load']=xs,m
    for j,seed in enumerate(SEEDS['path']):
        for n,h in path_cases(seed):values[f'p{j}_{n}']=h
    print('CPU path',flush=True)
    for j,seed in enumerate(SEEDS['int']):
        for w in (1,16):values[f'i{j}_{w}']=int_case(seed,w)
    print('CPU int',flush=True)
    for j,seed in enumerate(SEEDS['enc']+SEEDS['long']):
        for n in (16384,32768):
            # Shared tiles and exact reference. Only scale descriptors depend on format.
            xs,v=fp_case(seed,n,'f4')
            for t in FP:
                desc=xs[1].copy()
                if t!='f4':
                    start=1 if t=='f42' else 0
                    desc[:,start:,8:]=np.where(desc[:,start:,8:]==0x38383838,0x7f7f7f7f,0x7e7e7e7e)
                u=[xs[0],desc]
                meta=dict(v,inputs=[v['inputs'][0],cpu.sha(desc)])
                if j==0:
                    _,m=fp_case(seed,n,t)
                    check(m==meta,'encoding '+t)
                values[f'e{j}_{n}_{t}']=u,meta
        print('CPU FP',j+1,flush=True)
    return values

if __name__=='__main__':
    args=r.parse(__doc__)
    check(not args.device,'compile only')
    build(args)
