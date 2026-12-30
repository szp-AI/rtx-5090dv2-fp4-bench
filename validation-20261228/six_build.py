"""Six sparse FP4 fragments per warp, fixed job. No device loads or launches."""
from pathlib import Path
import sys,os,re,subprocess,tempfile,ctypes as c,itertools,json,gzip,base64
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base))
from stream_protocol import OPS,WORDS,need,read,save,sha,encode
import fp4_choices as tools
LAYOUT=('h','v')
BLOCKS=(0,2,4,8,16)
UNROLL=(8,16,32,64)
def tours():
    """Modulo two row/column permutations and swapping the final pair."""
    def label(s,r,c,b):
        return ''.join(str((v^(2*r+c)) if v<4 else (v^b)) for v in map(int,s))
    for v in itertools.permutations('012345'):
        s=''.join(v)
        if all(s<=label(s,r,c,b) for r,c,b in itertools.product(range(2),repeat=3)):yield s
def cases():
    seq=list(tours())
    need(len(seq)==90 and len(set(seq))==90,'canonical traversals')
    result={}
    for m in LAYOUT:
        for cap,mode in itertools.product([False,True],['plain','uint','reread']):
            for guard,w in [('bits',0),('div',0),('div',8)]:
                k=f'control_{m}_{mode}_{guard}{w}_{int(cap)}'
                result[k]=dict(m=m,w=w,o='012345',u=32,guard=guard,mode=mode,cap=cap)
    for m,o,u in itertools.product(LAYOUT,seq,(16,32,64)):
        result[f'{m}_{o}_{u}']=dict(m=m,o=o,w=0,u=u,guard='bits',mode='reread',cap=False)
    return result
def tiles(m):
    need(m in LAYOUT,'layout')
    return [(2,2,True), (1,2,False) if m=='h' else (2,1,False)]
def indices(m,o):
    cells=[(t,r,b) for t,(R,C,_) in enumerate(tiles(m)) for r in range(R) for b in range(C)]
    need(type(o) is str and len(o)==6 and sorted(o)==list('012345'),'order')
    return cells,[int(k) for k in o]
def locations(m,w):
    need(type(w) is int and 0<=w<32,'warp id')
    ans=[]
    for t,(R,C,split) in enumerate(tiles(m)):
        plane=w//16 if split else 2
        cur=w%16 if split else w
        row,col=divmod(cur,8//C)
        ans.extend((plane,row*R+i,col*C+j) for i in range(R) for j in range(C))
    return ans
def source(q,m,o,w,u,cap,mode='plain',guard='div'):
    need(w in BLOCKS and u in UNROLL,'launch configuration')
    groups=tiles(m);cells,order=indices(m,o)
    need(mode in ('plain','uint','reread') and type(cap) is bool,'coordinate mode')
    pfx=q.split('__device__ __forceinline__ void qop')[0]
    unsigned=mode!='plain'
    typ='unsigned' if unsigned else 'int'
    def coords(label):
        result=[]
        for t,(rows,cols,dual) in enumerate(groups):
            plane='z/16' if dual else '2'
            offset='z%16' if dual else 'z'
            result.append(f'const {typ} {label}p{t}=bundle*3+{plane}, {label}r{t}=({offset})/{8//cols}*{rows}, {label}c{t}=({offset})%{8//cols}*{cols};')
        return '\n    '.join(result)
    readback=mode=='reread'
    initial=f'blockIdx.x*{w}+threadIdx.x/32' if w else '(blockIdx.x*blockDim.x+threadIdx.x)/32'
    recalc=initial.replace('blockIdx.x','cta').replace('threadIdx.x','tid')
    constraint=str(32*(w or 16))+(f',{32//(w or 16)}' if cap else '')
    check=(f'blockDim.x!={32*w} || gridDim.x!={5440//w}' if w else
        '(blockDim.x!=64 && blockDim.x!=128 && blockDim.x!=256 && blockDim.x!=512) || gridDim.x!=174080u/blockDim.x')
    need(guard in ('div','mul','bits') and (not w or guard=='div'),'shape guard')
    if guard!='div':
        check=check.replace('gridDim.x!=174080u/blockDim.x','gridDim.x>2720 || gridDim.x*blockDim.x!=174080u')
        if guard=='bits':
            check=check.replace('(blockDim.x!=64 && blockDim.x!=128 && blockDim.x!=256 && blockDim.x!=512)',
                                'blockDim.x<64 || blockDim.x>512 || (blockDim.x & (blockDim.x-1u))!=0')
    start=f'const {typ} g={initial}, bundle=g/32,z=g%32,l=threadIdx.x%32;'
    end=''
    if readback:
        start='float d[6][4]={};\n    {\n    '+start
        end=('    }\n    unsigned cta,tid;\n'
            '    asm volatile("mov.u32 %0, %%ctaid.x; mov.u32 %1, %%tid.x;" : "=r"(cta), "=r"(tid));\n'
            f'    const unsigned g={recalc}, bundle=g/32,z=g%32,l=tid%32;\n')
    init='' if readback else '    float d[6][4]={};'
    load=[]
    for t,(r,c0,dual) in enumerate(groups):
        load.append(f'Q a{t}[{r}],b{t}[{c0}]; u m{t}[{r}],s{t}=desc[ip{t}*9+8];')
        for j in range(r):
            load.append(f'm{t}[{j}]=desc[ip{t}*9+ir{t}+{j}]; a{t}[{j}]=panels[ip{t}*1536+(ir{t}+{j})*32+l];')
        for j in range(c0):
            load.append(f'b{t}[{j}]=panels[ip{t}*1536+(8+ic{t}+{j})*32+l];')
    calls=[]
    for k in order:
        t,a,b=cells[k]
        calls.append(f'op(d[{k}],a{t}[{a}],b{t}[{b}],m{t}[{a}],s{t},s{t});')
    body='\n            '.join(calls)
    stores=[]
    for j,(t,r,b) in enumerate(cells):
        stores.append(f'''{{
        {typ} row=(or{t}+{r})*16+l/4, col=(oc{t}+{b})*8+(l%4)*2;
        #pragma unroll
        for(int k=0;k<4;k++)out[op{t}*8192+(row+8*(k/2))*64+col+k%2]=d[{j}][k];
    }}''')
    ins='\n    '.join(load);outs='\n    '.join(stores)
    return pfx+f'''
extern "C" __global__ __launch_bounds__({constraint}) void orbit(
    const Q *__restrict__ panels, const u *__restrict__ desc,
    float *__restrict__ out, unsigned n){{
    if({check} || blockDim.y!=1 || blockDim.z!=1 ||
       gridDim.y!=1 || gridDim.z!=1 || (n!=1 && n!=32768))return;
    {start}
    {coords('i')}
    {ins}
{init}
    if(n==1){{
            {body}
            {body}
    }}else{{
        #pragma unroll {u}
        for(unsigned k=0;k<65536;++k){{
            {body}
        }}
    }}
{end}    {coords('o')}
    {outs}
}}
'''

def bind(release):
    release=release.resolve(strict=True)
    for name,h in [('r60','aa2cad22eb4febee1f4935c3ff7f54339c44e36dd36a945f297f6e6979de5708'),
                   ('r61','1f6572af49f9d1623940b876f91f8c223c70d161529998b28cef5b6375e68542')]:
        folder=release/name
        for key in tools.fixed(folder/'SHA256SUMS',h).decode('ascii').splitlines():
            digest,local=key.split('  ')
            need(Path(local).name==local,'filename')
            tools.fixed(folder/local,digest)
    sys.path.insert(0,str(release/'r60'))
    import screen60
    need(Path(screen60.__file__).resolve()==release/'r60'/'screen60.py','reader')
    return screen60,(release/'r61/q0.cu').read_bytes().decode('ascii')
def compile_cases(release,nv,cases,remember=False,opt='-O3',rewrite_source=None):
    need(opt in ('-O3','-O1'),'compiler optimization level')
    need(os.name=='nt' and sys.flags.isolated and sys.dont_write_bytecode,'isolated Windows host compiler')
    nv=nv.resolve(strict=True)
    scr,q=bind(release)
    only=scr.setup(nv)
    old=os.environ.get('PATH','')
    rows={};dumps={}
    try:
        os.environ['PATH']=str(nv)+os.pathsep+old
        with os.add_dll_directory(str(nv)),tempfile.TemporaryDirectory() as temp:
            lib=c.CDLL(str(nv/'nvrtc64_130_0.dll'),winmode=0x100|0x800)
            for key,plan in cases.items():
                w=plan['w'];u=plan['u']
                src=source(q,**plan);rec={}
                if rewrite_source is not None:src=rewrite_source(src,key)
                b,log=only(lib,src,opt,record=rec)
                need(sha(b)==rec['cubin_sha256'] and sha(src.encode('ascii'))==rec['unit_sha256'],'compiler identity')
                f=Path(temp)/'t.cubin';f.write_bytes(b)
                txt=subprocess.check_output([str(nv/'cuobjdump.exe'),'--dump-sass',str(f)],timeout=45).decode('ascii')
                loops=scr.inspect(txt)
                need(len(loops)==1,'one main loop')
                x=loops[0]
                need(x['mma']==6*u and x['mma']*(65536//u)*5440*16*8*128*2==OPS,'matrix count')
                def val(t):return int(re.search(r'(\d+) '+t,log)[1])
                info=dict(plan=plan,grid=5440//w if w else 0,nt=32*w,reg=val('registers'),
                          stack=val('bytes stack frame'),loads=val('bytes spill loads'),stores=val('bytes spill stores'),
                          source=rec['unit_sha256'],image=rec['cubin_sha256'],ptx=rec['ptx_sha256'],
                          text=sha(tools.code_section(b)),loop=x)
                need(len(x['destinations'])>=6 or info['loads'],'missing results')
                info['log']=sha(log.encode('utf-8'))
                rows[key]=info
                if remember:dumps[key]=(src,b,txt)
    finally:os.environ['PATH']=old
    return rows,dumps

"""Offline compilation in independent groups, local cache containing no runtime measurements."""
def record(release,nv,dest,replay=False,compare=False):
    import gc
    dest=dest.resolve()
    need(not dest.is_symlink() and dest!=nv.resolve() and dest!=release.resolve(),'separate cache')
    dest.mkdir(exist_ok=True)
    catalog=cases()
    keys=[k for k in catalog if not compare or not k.startswith('control_')]
    for i in range(0,len(keys),12):
        group=keys[i:i+12]
        f=dest/('batch-%03d.json.gz'%i)
        if f.exists() and not replay:
            need(list(sorted(read(f)))==sorted(group),'existing batch')
            continue
        rows,dumps=compile_cases(release,nv,{k:catalog[k] for k in group},True,'-O1' if compare else '-O3')
        capsule={}
        for k in group:
            src,b,txt=dumps[k]
            # Source is rebuilt separately. Store disassembly and object only in the local cache.
            capsule[k]=[rows[k],base64.b64encode(b).decode('ascii'),txt.replace('\r\n','\n')]
        payload=encode(capsule)
        if f.exists():need(gzip.decompress(f.read_bytes())==payload,'fresh build changed')
        else:
            with f.open('xb') as target:target.write(gzip.compress(payload,mtime=0))
        print('compiled',i+len(group),'of',len(keys),flush=True)
        gc.collect()
if __name__=='__main__':
    import argparse
    opts=argparse.ArgumentParser(description=__doc__)
    opts.add_argument('release',type=Path);opts.add_argument('tools',type=Path)
    opts.add_argument('cache',type=Path);opts.add_argument('--replay',action='store_true')
    opts.add_argument('--compare',action='store_true',help='compile the same 540 traversals with -O1, using a separate cache')
    args=opts.parse_args()
    record(args.release,args.tools,args.cache,args.replay,args.compare)

