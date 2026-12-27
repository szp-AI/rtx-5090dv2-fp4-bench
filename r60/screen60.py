"""Compile-only sparse FP4 source exploration. No CUDA device context."""
from pathlib import Path
from collections import Counter
import hashlib,re,json,ctypes as c,subprocess,os,sys,tempfile,runpy
base=Path(__file__).resolve().parent
r38=base.parent/'r38'
def need(ok,s):
    if not ok:raise ValueError(s)
def sha(b):return hashlib.sha256(b).hexdigest()
def exact(f,h):
    need(f.is_file() and not f.is_symlink(),'missing '+f.name)
    raw=f.read_bytes();need(sha(raw)==h,'file '+f.name)
    return raw
def old():
    return exact(base/'O2.cu','4885c4593833f6d97a412c3930785090d7555f2551716112afc8454bfa6c9f46').decode('ascii')
def block(n,un):
    return '\n'.join(['        float acc['+str(n)+'][4]={};','        u m0=desc[row];','        Q a=panels[row*32+l];']+
       ['        Q b%d=panels[(8+col+%d)*32+l];'%(i,i) for i in range(n)]+[
        '        #pragma unroll %d'%un,'        for(unsigned k=0;k<2u*n;k++){']+
       ['            op(acc[%d],a,b%d,m0,s,s);'%(i,i) for i in range(n)]+[
        '        }','        #pragma unroll','        for(int j=0;j<%d;j++){'%n,
        '            int r=16*row+l/4,c=8*(col+j)+2*(l%4);','            #pragma unroll',
        '            for(int h=0;h<4;h++)out[(r+8*(h/2))*64+c+h%2]=acc[j][h];','        }'])
def generate(kind,w,un,cap=0):
    raw=old()
    if kind=='base':
        need(w==4 and not cap,'base')
        return raw.replace('#pragma unroll 64','#pragma unroll '+str(un))
    need(w in (1,2,4,8) and kind in ('mix','split2','split3','short'),'layout')
    root=raw.split('// Each tile')[0]
    blocks={'mix':24,'split2':8,'split3':16,'short':32}[kind]//w
    bounds=str(32*w)+(','+str(cap) if cap else '')
    src=root+f"""
// Contiguous columns, unique outputs, no padded fragments.
extern "C" __global__ __launch_bounds__({bounds}) void orbit(
    const Q *__restrict__ panels, const u *__restrict__ desc,
    float *__restrict__ out, unsigned n){{
    if(blockDim.x!={32*w} || blockDim.y!=1 || blockDim.z!=1 ||
       gridDim.x!={2040*blocks} || gridDim.y!=1 || gridDim.z!=1 || (n!=1 && n!=8192))return;
    const int tile=blockIdx.x/{blocks}, w=threadIdx.x/32, l=threadIdx.x%32;
    const int wi=(blockIdx.x%{blocks})*{w}+w;
    const int row=wi%8, band=wi/8;
    panels+=tile*3*16*32; desc+=tile*9; out+=tile*8192;
    const u s=desc[8];
"""
    if kind=='mix':
        src+='    if(band==2){\n        const int col=6;\n'+block(2,un)+'\n    } else {\n        const int col=3*band;\n'+block(3,un)+'\n    }\n'
    else:
        nc=3 if kind=='split3' else 2
        start={'split3':'3*band','split2':'6','short':'2*band'}[kind]
        src+='    const int col='+start+';\n'+block(nc,un)+'\n'
    return src+'}\n'
def inspect(sass):
    ops={int(k,16):s.strip() for k,s in re.findall(r'/\*([\da-fA-F]+)\*/\s+([^;/]+);',sass)}
    need(list(ops)==list(range(0,16*len(ops),16)),'instruction stream')
    loops=[]
    for e,text in ops.items():
        v=re.search(r'\bBRA(?:\.U)?.*0x([a-f0-9]+)',text)
        if v and (b:=int(v[1],16))<e:
            span=[ops[j] for j in range(b,e+1,16)]
            n=sum(x.startswith('OMMA.') for x in span)
            if not n:continue
            pads=sum(x=='@!UPT UIADD3 URZ, UPT, UPT, URZ, URZ, URZ' for x in span)
            loops.append(dict(start=b,end=e,count=len(span),mma=n,pads=pads,other=len(span)-n-pads,
                destinations=sorted(set(int(x.split(' R')[1].split(',')[0]) for x in span if x.startswith('OMMA.')))))
    return loops
def setup(folder):
    exact(r38/'DV2-Run/compile_nvrtc.py','012df55ec9b4d3bdc85140db407805dd4aa379c03d35405433be9e8b4ea838cf')
    spec=exact(r38/'DV2-Frontier/images.json','92e6ef2a1a7afb466ee2238d12653c776ae80f79c9a91341799c0dc7f00fdcbd')
    for name,h in json.loads(spec)['tools'].items():exact(folder/name,h)
    return runpy.run_path(str(r38/'DV2-Run/compile_nvrtc.py'))['compile_only']
def compile_one(compile_only,lib,folder,src,opt):
    m={}
    blob,log=compile_only(lib,src,opt,record=m)
    with tempfile.TemporaryDirectory() as t:
        f=Path(t)/'ctr.cubin';f.write_bytes(blob)
        txt=subprocess.check_output([str(folder/'cuobjdump.exe'),'--dump-sass',str(f)],timeout=45).decode('ascii')
    num=lambda k:int(re.search(r'(\d+) '+k,log)[1])
    m.update(registers=num('registers'),loads=num('bytes spill loads'),stores=num('bytes spill stores'),stack=num('bytes stack frame'),loops=inspect(txt))
    return m
def sweep(folder,cases):
    only=setup(folder)
    env=os.environ.get('PATH','')
    try:
        os.environ['PATH']=str(folder)+os.pathsep+env
        with os.add_dll_directory(str(folder)):
            lib=c.CDLL(str(folder/'nvrtc64_130_0.dll'),winmode=0x100|0x400|0x800)
            for case in cases:
                kind,w,un,cap,opt=case
                src=generate(kind,w,un,cap)
                record=compile_one(only,lib,folder,src,opt)
                if case==['base',4,64,0,'-O1']:
                    need(record['cubin_sha256']=='d267c05a9810d4bb3293bd7f4018c9f86674ea7bf0e55cf87e568ba56ce75cfc','old image')
                yield dict(case=case,**record)
    finally:os.environ['PATH']=env
def prelim():
    ops=[['base',4,un,0,opt] for un in (4,16,64,128) for opt in ('-O1','-O2','-O3')]
    ops+=[[kind,4,un,cap,opt] for kind in ('short','mix','split3','split2') for un in (16,64) for cap in (0,12) for opt in ('-O1','-O3')]
    return ops
if __name__=='__main__':
    ops=prelim()
    out=Path(sys.argv[2])
    with out.open('x',encoding='ascii') as v:
        for r in sweep(Path(sys.argv[1]).resolve(),ops):
            v.write(json.dumps(r,separators=(',',':'))+'\n');v.flush()
    print(len(ops),'compilations, zero device executions')
