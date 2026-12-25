"""R32. Compile only by default. No credential or driver operations."""
import os,json,re,sys,hashlib,tempfile,subprocess,struct,ctypes as C
from pathlib import Path
import k780_issue as issue
from k780_issue import d, r, check, digest
from k780_patch26 import FILES

ROOT=Path(__file__).resolve().parent
DIR=ROOT/'r32'
MAN=json.loads((DIR/'sources.json').read_text('ascii'))
KINDS={'k':('base','ahead','packet','map','compact','spread'),
       'mix':('head12','phase3'),'fp':('dual','flat8','tight8','wide8')}
PATCHES=[ROOT/'k780_port26.patch',DIR/'r29_after_r26.patch',DIR/'r32_after_r29.patch']

def files(base):
    original={k:(base/k).read_text('utf-8') for k in FILES}
    check(all(digest(s.encode())==FILES[k] for k,s in original.items()),'upstream source')
    with tempfile.TemporaryDirectory() as temp:
        work=Path(temp)
        for name,body in original.items():
            f=work/name
            f.parent.mkdir(exist_ok=True,parents=True)
            f.write_bytes(body.encode())
        sources=[]
        for patch in PATCHES:
            raw=patch.read_text('utf-8').encode()
            check(digest(raw)==('1d3cfa861b4cc0ea377898285b54195e64cce97ae2480f7778806c5f4a162174' if patch==PATCHES[0] else MAN[patch.name]['lf']),'patch fingerprint')
            subprocess.run(['git','-c','core.autocrlf=false','apply','-'],cwd=temp,input=raw,check=True)
            sources.append((work/'kernels/kernel780.cu').read_text('utf-8'))
        final={k:(work/k).read_text('utf-8') for k in FILES}
        for patch in PATCHES[::-1]:
            subprocess.run(['git','-c','core.autocrlf=false','apply','--reverse','-'],cwd=temp,input=patch.read_text('utf-8').encode(),check=True)
        check(all((work/k).read_bytes()==v.encode() for k,v in original.items()),'patch reversal')
    check(sources[2].split('auto msg = cute::')[1]==sources[1].split('auto msg = cute::')[1],'final stage')
    return original,sources,final


def isolate(text,bc,mode):
    pre=d.base.preamble
    body=text[text.index('// R29:'):text.index('    {\n      auto msg = cute::')]
    body=body.replace('__global__ __launch_bounds__(NT, 1) void kernel(', 'extern "C" __global__ __launch_bounds__(NT, 1) void probe(')
    update=text[text.index('#if K780_BC\n    column +='):text.index('__global__ void build_pairs')]
    unit=f'#define K780_AP 0\n#define K780_VEC 0\n#define K780_BC {bc}\n'+pre+body+"""    #pragma unroll
    for (int j=0; j<16; j++) p.ids[(tile*16+j)*NT + threadIdx.x] = trace[j*NT + threadIdx.x];
"""+update+'}\n'
    if mode:
        unit=f'#define K780_R32 {mode}\n'+unit.replace('p.ids[(tile*16+j)*NT + threadIdx.x]', 'p.ids[(tile*16+j)*NT + warp*32 + lane]')
    return unit


def units(base):
    old,src,_=files(base)
    yield 'base',isolate(src[1],0,0)
    yield 'ahead',isolate(src[1],3,0)
    for idx,label in enumerate(('packet','compact','spread','map'),1):
        yield label,isolate(src[2],3,idx)
    for label in ('head12','phase3','dual'):
        code=(DIR/(label+'.cu')).read_text('utf-8')
        yield label,code
    for cohort,label in enumerate(('flat8','tight8','wide8')):
        yield label,(DIR/'eight.cu').read_text('utf-8').replace('COHORT 0',f'COHORT {cohort}',1)


def textbytes(cub,name):
    check(cub[:6]==b'\x7fELF\x02\x01','ELF')
    off=struct.unpack_from('<Q',cub,40)[0]
    size,num,strings=struct.unpack_from('<HHH',cub,58)
    def section(i):
        p,n=struct.unpack_from('<QQ',cub,off+size*i+24)
        return cub[p:p+n]
    table=section(strings)
    bodies=[section(i) for i in range(num) if table[struct.unpack_from('<I',cub,off+size*i)[0]:].split(b'\0')[0]==b'.text.'+name.encode()]
    check(len(bodies)==1 and bodies[0],'unique text '+name)
    return bodies[0]


def build(args):
    from collections import Counter
    lib=issue.tools(args)
    out={}
    seen=set()
    with tempfile.TemporaryDirectory() as temp:
        for tag,code in units(args.source.resolve().parent.parent):
            kind=next(k for k in KINDS if tag in KINDS[k])
            if tag in MAN:check(digest(code.encode())==MAN[tag]['cuda'],('unit',tag,digest(code.encode())))
            nt=128 if tag=='dual' else 256
            sym={'k':'probe','mix':'tile28','fp':'dual'}[kind]
            sh=96272 if kind=='k' else (96768 if tag=='head12' else 96256) if kind=='mix' else 0
            m={}
            cub,log=d.base.compile_only(lib,code,'-O1' if kind=='k' else '-O3',record=m)
            if tag in MAN:check(digest(cub)==MAN[tag]['cubin'],('compiler mismatch',tag,digest(cub)))
            text=textbytes(cub,sym)
            sites=Counter(s.split()[0].split('.')[0] for s in issue.sass(args,cub,temp))
            get=lambda k:int(re.search(r'(\d+) '+k,log)[1])
            m.update(text_sha256=digest(text),text_bytes=len(text),nt=nt,smem=sh,registers=get('registers'),
                loads=get('bytes spill loads'),stores=get('bytes spill stores'),kind=kind,entry=sym,
                sites={x:sites[x] for x in ('IMMA','OMMA','IDP','FFMA','BAR','LDL','STL')})
            print(tag,m['registers'],m['stores'],m['loads'],m['cubin_sha256'][:12],m['text_sha256'][:12],m['sites'],flush=True)
            for h in (m['cubin_sha256'],m['text_sha256']):
                check(h not in seen,'identical executable '+tag)
                seen.add(h)
            check(sites['IMMA' if kind!='fp' else 'OMMA']>0,'missing matrix instructions')
            out[tag]=cub,m
    check(len(out)==sum(map(len,KINDS.values())),'count')
    return out


def compile_all(args):
    os.environ['PATH']=str(args.nvrtc.resolve().parent)+os.pathsep+os.environ['PATH']
    with os.add_dll_directory(str(args.nvrtc.resolve().parent)):
        return build(args)


if __name__=='__main__':
    args=r.parse(__doc__)
    check(not args.device,'compile only')
    compile_all(args)
