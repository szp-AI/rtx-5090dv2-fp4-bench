"""R35. NVRTC compilation and reference data only. Never opens a CUDA device."""
from k780_build34 import (issue,d,r,check,digest,DIR,MAN,os,tempfile,C,textbytes,re,
                           Counter,Path,np,cpu,random,json)
from k780_follow34 import full_code
from r35.s2 import q35,edge35
BASE=DIR.parent
D=BASE/'r35'
S=D/'s2'
def read(name):return json.loads((S/name).read_bytes())
IM=read('contract35.json')
N=16
TAGS=('anchor','full','half','middle','even','odd','prefix','i32','f32','bare')
SEEDS=random.Random(3501941).sample(range(35000000,35999999),N+1)
QSEED=random.Random(350477)
QSEEDS=[QSEED.getrandbits(63)+(1<<63) for _ in range(12)]
def order():
    # Each set of eight tensor/control fixtures is paired with its reverse on new inputs.
    rng=random.Random(350449)
    for i in range(N//2):
        a=rng.sample(TAGS,len(TAGS))
        yield a
        yield a[::-1]

def pacing(scalar=None):
    dual=(DIR/'dual.cu').read_text('utf8')
    head=dual[:dual.index('    #pragma unroll 8')]
    head=head.replace('unsigned rounds) {','''unsigned rep, unsigned *marks, unsigned *check_out,
        unsigned loops, unsigned mode, unsigned lead, unsigned scalar_bits) {''')
    head=head.replace('gridDim.x>1020 || rounds==0 || rounds>1024',
        'gridDim.x!=510 || rep<1 || rep>8 || loops>4096 || lead>4096 || mode>3')
    end=dual.index('    #pragma unroll\n    for(int i=0;i<H;i++){',dual.index('    #pragma unroll 8'))
    ops=dual[dual.index('        op('):end].rsplit('    }',1)[0]
    check(ops.count('op(')==32,'OMMA work')
    tail=dual[end:]
    if scalar:head=head[:head.index('    int row=')]
    code=head+"""
    unsigned id=blockIdx.x*128+t;
    unsigned sm;
    asm volatile("mov.u32 %0, %%smid;":"=r"(sm));
    unsigned x=id+7u;
    auto step=[&](unsigned it){
        #pragma unroll 1
        for(unsigned j=0;j<it;j++){
            #pragma unroll
            for(int k=0;k<32;k++){
                asm volatile("mad.lo.u32 %0,%0,1664525,1013904223;":"+r"(x));
            }
        }
    };
    auto stamp=[&](unsigned i){
        if(l==0){
            unsigned c,ns,s;
            asm volatile("mov.u32 %0, %%clock; mov.u32 %1, %%globaltimer_lo; mov.u32 %2, %%smid;"
               :"=r"(c),"=r"(ns),"=r"(s)::"memory");
            unsigned *dst=marks+((blockIdx.x*4+g)*34+i)*3;
            dst[0]=s;dst[1]=ns;dst[2]=c;
        }
    };
    bool active=mode==0 || (mode==1 && (sm&1)==0) || (mode==2 && (sm&1)!=0);
    __syncthreads();
    stamp(0);
    step(lead);
    stamp(1);
    #pragma unroll 1
    for(unsigned j=0;j<32;j++){
"""
    if scalar:
        code+="""
        step(loops);
        asm volatile(""::"r"(x):"memory");
        stamp(j+2);
    }
    check_out[id]=x;
}
"""
        if scalar=='f32':
            code=code.replace('unsigned x=id+7u;', 'float x=float(id+7u), mul=__uint_as_float(scalar_bits);')
            code=code.replace('asm volatile("mad.lo.u32 %0,%0,1664525,1013904223;":"+r"(x));',
                'asm volatile("fma.rn.f32 %0,%0,%1,0f3f800000;":"+f"(x):"f"(mul));')
            code=code.replace('::"r"(x)', '::"f"(x)').replace('check_out[id]=x;','check_out[id]=__float_as_uint(x);')
        return code
    return code+"""
        if(active){
            #pragma unroll 1
            for(int z=0;z<rep;z++){
                #pragma unroll 8
                for(int k=0;k<8;k++){
"""+ops+"""
                }
                if(mode==0 && loops)step(loops);
            }
        }else{
            step(loops);
        }
        asm volatile(""::"f"(d[0][0][0]),"f"(d[1][0][0]),"r"(x):"memory");
        stamp(j+2);
    }
    check_out[id]=x;
"""+tail

def units():
    for tag,m in IM.items():
        src=(S/'cu'/(tag+'.cu')).read_bytes()
        check(digest(src)==m['unit_sha256'],tag+' source')
        yield tag,src.decode(),m['entry'],m['nt'],m['smem'],m['kind']
    yield 'anchor',full_code(),'dual',128,0,'fp'
    yield 'bare',(DIR/'dual.cu').read_text('utf8'),'dual',128,0,'fp'
    for k in ('paced','i32','f32'):
        yield k,pacing(None if k=='paced' else k),'dual',128,28672,'fp'

def compile35(args):
    for file,h in read('s3pins.json').items():check(digest((BASE/file).read_bytes())==h,file+' bytes')
    os.environ['PATH']=str(args.nvrtc.resolve().parent)+os.pathsep+os.environ['PATH']
    check(digest((args.nvrtc.resolve().parent/'nvrtc-builtins64_132.dll').read_bytes())==
          'b1a3f27ae868e40b2fd6b846bae9488478d735b35fe96baf5d1808ebde2ff12f','builtins')
    images={};seen=set()
    with os.add_dll_directory(str(args.nvrtc.resolve().parent)),tempfile.TemporaryDirectory() as tmp:
        lib=issue.tools(args)
        for tag,source,entry,nt,sh,kind in units():
            m={}
            cub,log=d.base.compile_only(lib,source,'-O1' if kind=='k' else '-O3',record=m)
            parse=lambda k:int(re.search(r'(\d+) '+k,log)[1])
            m.update(entry=entry,nt=nt,smem=sh,kind=kind,registers=parse('registers'),loads=parse('bytes spill loads'),
                stores=parse('bytes spill stores'),stack=parse('bytes stack frame'),text_sha256=digest(textbytes(cub,entry)))
            m['sites']=dict(Counter(x.split()[0].split('.')[0] for x in issue.sass(args,cub,tmp)))
            print(tag,m['cubin_sha256'][:12],m['registers'],m['loads'],m['stores'],
                 [m['sites'].get(k,0) for k in ('OMMA','QMMA','IMAD','FFMA')],flush=True)
            if tag in IM:
                check(all(m[k]==v for k,v in IM[tag].items()),('S2 build',tag,[k for k in IM[tag] if m[k]!=IM[tag][k]]))
            if tag in ('i32','f32'):check(not any('MMA' in k for k in m['sites']),'tensor control')
            if tag=='anchor':check(m['cubin_sha256'].startswith('10fbc4e8256f0e6f'),'anchor')
            if tag=='bare':check(m['cubin_sha256']==MAN['dual']['cubin'],'bare')
            check(m['stores']==m['loads']==0 and m['text_sha256'] not in seen,'spill/alias')
            if tag not in IM:check(m['registers']<=168,'residency')
            seen.add(m['text_sha256']);images[tag]=cub,m
    return images

def qcase(seed=None):
    (p,desc),truth=q35.probe() if seed is None else q35.ref.witness(seed,q35.N)
    check(not (p[:,1:]&0xc3c3c3c3).any(),'K64 padding')
    case=q35.case((p,desc),truth,1 if seed is None else q35.N)
    if seed is None:
        old=read('original_layout_gold.json')['spec']
        orig=p.copy();orig[:,1:]>>=2
        check(q35.sha(orig)==old['inputs'][0] and q35.sha(desc)==old['inputs'][1]
              and q35.sha(truth)==old['outputs'][0][1],'only K64 changed')
    return case,truth

def material():
    a=[qcase()]+[qcase(seed) for seed in QSEEDS]
    print('Q references ready',flush=True)
    edges=list(edge35.fixtures())
    refs=read('edge_gold.json')['rows']
    check(len(edges)==203,'edges')
    for j,(lab,host,out) in enumerate(edges):
        check(dict(**lab,output=host[1]['outputs'][0][1])==refs[j] and out.nbytes==host[1]['outputs'][0][0]
              and host[0][0].nbytes==32800*128,'C2')
    print('C2 references ready',flush=True)
    base=[]
    for seed in SEEDS:
        data,y,m=cpu.sparse(seed,1024)
        check(np.max(abs(y[0]))*32<2**24,'exact products')
        base.append((data,y[0]))
    print('Trace references ready',flush=True)
    return a,edges,base
if __name__=='__main__':
    args=r.parse(__doc__)
    check(not args.device,'compile only')
    compile35(args)
