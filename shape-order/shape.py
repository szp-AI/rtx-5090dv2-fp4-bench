"""Six shape/order controls using the R61 ABI. Offline compilation only."""
from pathlib import Path
from hashlib import sha256
from itertools import product
import sys

ROOT=Path(__file__).resolve().parent
TAGS=tuple(o+str(h) for h,o in product((4,2,8),'rs'))


def need(ok,why):
    if not ok:
        raise ValueError(why)


def digest(b):
    return sha256(b).hexdigest()


def source(release,tag):
    need(tag in TAGS,'shape')
    h=int(tag[1])
    w=16//h
    q=(release/'r61/q0.cu').read_bytes()
    need(digest(q)=='3966b6d90dfb73cfc9e13bb72b591bf194e87da048c22e621e614cb7be2fecf3','q0 source')
    head,body=q.decode('ascii').split('    const int l=')
    tail=body[body.index('    }\n    #pragma unroll\n    for(int j=0;j<16;j++){'):]
    tail=tail.replace('row+j/4','row+j/'+str(w)).replace('col+j%4','col+j%'+str(w))
    ops=[]
    for i in range(h):
        for col in range(w):
            j=w-1-col if tag[0]=='s' and i%2 else col
            ops.append(f'    op(acc[{i*w+j}],a[{i}],b[{j}],m[{i}],s,s);\n')
    return head+f'''    const int l=threadIdx.x%32, w=threadIdx.x/32, row=(w/{8//w})*{h},col=(w%{8//w})*{w};
    panels+=blockIdx.x*3*16*32; desc+=blockIdx.x*9; out+=blockIdx.x*8192;
    Q a[{h}],b[{w}]; u m[{h}],s=desc[8];
    #pragma unroll
    for(int j=0;j<{h};j++){{
        m[j]=desc[row+j];
        a[j]=panels[(row+j)*32+l];
    }}
    #pragma unroll
    for(int j=0;j<{w};j++)b[j]=panels[(8+col+j)*32+l];
    float acc[16][4]={{}};
    #pragma unroll 16
    for(int k=0;k<2*n;k++){{
'''+''.join(ops)+tail


def export(release,folder):
    folder.mkdir(exist_ok=True)
    for tag in TAGS:
        dest=folder/(tag+'.cu')
        data=source(release,tag).encode('ascii')
        if not dest.exists():
            with dest.open('xb') as f:
                f.write(data)
        need(dest.read_bytes()==data,'source conflict')


def setup(base):
    pins={
        'joules/factors.py':'75750211274adcb3113eccf6ab5d344fbe2150a19683a24f501acf326ca0e877',
        'validation-20261228/fp4_choices.py':'8793ee6b9d9ae992611476813e2ec4ccea95be07cb8c886a2e6635fffa085c06',
        'validation-20261228/stream_protocol.py':'bb60b1f6ee5c6b8955e02e80b1dfa157ba25af164ebe75295c42ee00d6bbb006',
        'validation-20261228/stream_device.py':'04257594687e98035e9efb0f2eea631e5694ebaae081fac65235b438004d5b25',
        'joules/trial.py':'229a56b511b9023dbbf38a575815713bd5f25cbaef26cc43555ce4f8ff832838'}
    for name,expected in pins.items():
        need(digest((base/name).read_bytes())==expected,name)
    sys.path.insert(0,str(base/'joules'))
    import factors
    factors.setup(base/'validation-20261228')
    return factors


def build(f,release,nv):
    import ctypes,os,re,subprocess,tempfile
    arms,_,scr,q=f.fp.setup(release)
    only=scr.setup(nv)
    env=os.environ['PATH']
    records,bins={},{}
    try:
        os.environ['PATH']=str(nv)+os.pathsep+env
        with os.add_dll_directory(str(nv)),tempfile.TemporaryDirectory() as tmp:
            lib=ctypes.CDLL(str(nv/'nvrtc64_130_0.dll'),winmode=0x100|0x400|0x800)
            for tag in ('q0',*TAGS):
                src=q if tag=='q0' else source(release,tag)
                m={}
                blob,log=only(lib,src,'-O3',record=m)
                need(digest(blob)==m['cubin_sha256'] and digest(src.encode('ascii'))==m['unit_sha256'],'binding')
                path=Path(tmp)/'unit.cubin'
                path.write_bytes(blob)
                listing=subprocess.check_output([str(nv/'cuobjdump.exe'),'--dump-sass',str(path)],timeout=45).decode('ascii')
                hot,tail=scr.inspect(listing)
                a,b=hot['start'],hot['end']
                body=f.fp.code_section(blob)
                ops=[op.strip() for addr,op in re.findall(r'/\*([0-9a-fA-F]+)\*/\s+([^;/]+);',listing)
                     if a<=int(addr,16)<=b and op.strip().startswith('OMMA.')]
                need(len(ops)==hot['mma']==256 and tail['mma']==16 and b<tail['start'],'unroll')
                need(all(op.startswith('OMMA.SF.SP.168128.F32.E2M1.E2M1.E8.4X ') for op in ops)
                     and not re.search(r'\bQMMA\.',listing),'FP4 opcode')
                metric=lambda key:int(re.search(r'(\d+) '+key,log)[1])
                r=dict(tag=tag,grid=510,nt=128,reg=metric('registers'),stack=metric('bytes stack frame'),
                       loads=metric('bytes spill loads'),stores=metric('bytes spill stores'),
                       image=digest(blob),ptx=m['ptx_sha256'],source=m['unit_sha256'],text=digest(body),
                       loop=digest(body[a:b+16]),mma=len(ops),loop_slots=hot['count'],tail_slots=tail['count'],
                       physical_destinations=len(hot['destinations']),reuse_count=sum(x.count('.reuse') for x in ops),
                       matrix_assembly=digest('\n'.join(ops).encode('ascii')))
                need(r['stack']==r['loads']==r['stores']==0,'spills')
                records[tag],bins[tag]=r,blob
    finally:
        os.environ['PATH']=env
    need(records['q0']['image']==arms['q0']['image']==f.Q,'historical control')
    need(records['q0']['loop']==records['r4']['loop'],'q0 loop anchor')
    need(len({r['text'] for r in records.values()})==7 and len({r['loop'] for r in records.values()})==6,'distinct bodies')
    for h in '428':
        for prop in ('reg','loop_slots','tail_slots','physical_destinations'):
            need(records['r'+h][prop]==records['s'+h][prop],'unmatched '+prop)
    return records,bins


PIN='0da89d3e5ff004e3a91a1c9a1255e32bcee4336c33256d71ed2ce787f22c6712'


def receipt():
    import json
    b=(ROOT/'receipt.json').read_bytes()
    need(digest(b)==PIN,'compiler receipt')
    return json.loads(b)


def main():
    from argparse import ArgumentParser
    cli=ArgumentParser(description=__doc__)
    cli.add_argument('release',type=Path)
    cli.add_argument('nvrtc',type=Path)
    cli.add_argument('units',type=Path)
    cli.add_argument('--base',type=Path,default=ROOT.parent)
    a=cli.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode,'use python -I -B')
    release=a.release.resolve()
    expected=receipt()
    f=setup(a.base.resolve())
    rows,_=build(f,release,a.nvrtc.resolve())
    need(rows==expected,'rebuild')
    export(release,a.units)
    for k,m in rows.items():
        print(k,m['reg'],m['loop_slots'],m['reuse_count'],m['image'][:12])


if __name__=='__main__':
    main()
