"""Match the R61 wire format with 8 independent output fragments per warp.
Offline NVRTC compiler and coverage proof. Does not execute GPU work.
"""
from pathlib import Path
import os,ctypes as c,sys,json,tempfile,subprocess,re
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import need,sha,h,WORDS,OPS,read,save,encode
from stream_device import fixed,R61
VARIANTS=('e8x4','e8x2','mx2','e4x4')
def code_section(blob):
    import struct
    need(blob[:6]==b'\x7fELF\x02\x01','cubin format')
    base=struct.unpack_from('<Q',blob,40)[0]
    stride,count,idx=struct.unpack_from('<HHH',blob,58)
    need(stride==64 and 0<idx<count and base+count*stride<=len(blob),'ELF section table')
    def area(i):
        pos,n=struct.unpack_from('<QQ',blob,base+stride*i+24)
        need(pos+n<=len(blob),'code span')
        return blob[pos:pos+n]
    strings=area(idx)
    values=[]
    for i in range(count):
        name=struct.unpack_from('<I',blob,base+stride*i)[0]
        if strings[name:].split(b'\0',1)[0]==b'.text.orbit':values.append(area(i))
    need(len(values)==1 and len(values[0])%16==0 and values[0],'entry body')
    return values[0]
def setup(release):
    core=release/'r61'
    for s in fixed(core/'SHA256SUMS',R61).decode('ascii').splitlines():
        v,n=s.split('  ');need(Path(n).name==n,'filename');fixed(core/n,v)
    sys.path.insert(0,str(core))
    import protocol
    arms=protocol.prepared()
    import single,screen60
    return arms,single,screen60,(core/'q0.cu').read_text('ascii')
def replace_one(s,old,new):
    need(s.count(old)==1,'source mismatch '+old)
    return s.replace(old,new)
def scale(s,variant):
    need(variant in VARIANTS,'scale variant')
    if variant=='e8x4':return s
    if variant=='e4x4':
        s=replace_one(s,'4X.f32.e2m1.e2m1.f32.ue8m0 ','4X.f32.e2m1.e2m1.f32.ue4m3 ')
        # These trials deliberately constrain each word to four equal 0.5 or
        # 1 scales. This is exact for that family only, not a general converter.
        return replace_one(s,'s=desc[8]','s=((desc[8]&255u)-120u)*0x08080808u')
    s=replace_one(s,'4X.f32.e2m1.e2m1.f32.ue8m0 ','2X.f32.e2m1.e2m1.f32.ue8m0 ')
    return replace_one(s,'kind::mxf4nvf4.','kind::mxf4.') if variant=='mx2' else s
def eight(q,R,C,w,u,order):
    need(R*C==8 and w in (4,8) and u in (16,32,64) and order in ('r','z','t'),'settings')
    mapping=list(range(8))
    if order=='z':mapping=[r*C+(c if r%2==0 else C-1-c) for r in range(R) for c in range(C)]
    if order=='t':mapping=[r*C+c for c in range(C) for r in range(R)]
    need(sorted(mapping)==list(range(8)),'fragment order')
    calls='\n'.join('            op(acc[%d],a[%d],b[%d],m[%d],s,s);'%(j,j//C,j%C,j//C) for j in mapping)
    prefix=q.split('__device__ __forceinline__ void qop')[0]
    return prefix+f'''
extern "C" __global__ __launch_bounds__({w*32},{24//w}) void orbit(
    const Q *__restrict__ panels, const u *__restrict__ desc,
    float *__restrict__ out, unsigned n){{
    if(blockDim.x!={w*32} || blockDim.y!=1 || blockDim.z!=1 ||
       gridDim.x!={4080//w} || gridDim.y!=1 || gridDim.z!=1 || (n!=1 && n!=32768))return;
    const int tile=blockIdx.x/{8//w}, l=threadIdx.x%32;
    const int wi=(blockIdx.x%{8//w})*{w}+threadIdx.x/32;
    const int row=(wi/{8//C})*{R},col=(wi%{8//C})*{C};
    panels+=tile*3*16*32;desc+=tile*9;out+=tile*8192;
    const u s=desc[8];
    u m[{R}];Q a[{R}],b[{C}];
    #pragma unroll
    for(int i=0;i<{R};++i){{m[i]=desc[row+i];a[i]=panels[(row+i)*32+l];}}
    #pragma unroll
    for(int i=0;i<{C};++i)b[i]=panels[(8+col+i)*32+l];
    float acc[8][4]={{}};
    if(n==1){{
{calls}
{calls}
    }}else{{
        #pragma unroll {u}
        for(unsigned k=0;k<65536u;++k){{
{calls}
        }}
    }}
    #pragma unroll
    for(int j=0;j<8;++j){{
        int r=16*(row+j/{C})+l/4,c=8*(col+j%{C})+2*(l%4);
        #pragma unroll
        for(int h=0;h<4;h++)out[(r+8*(h/2))*64+c+h%2]=acc[j][h];
    }}
}}
'''
def candidates():
    pairs={}
    for tag in ['q0','c8x64']:
        for sf in VARIANTS:pairs[tag+('_'+sf if sf!='e8x4' else '')]=dict(base=tag,scale=sf)
    for r in [1,2,4,8]:
        for w in [4,8]:
            for u in [16,32,64]:
                for order in (['r','z','t'] if r in (2,4) else ['r']):
                    key=f'p{r}x{8//r}w{w}u{u}{order}'
                    pairs[key]=dict(base='eight',R=r,C=8//r,w=w,u=u,order=order,scale='e8x4')
    return pairs
def unit(inputs,plan):
    arms,single,scr,q=inputs
    if plan['base']=='eight':
        s=eight(q,*[plan[k] for k in ('R','C','w','u','order')])
        grid,nt=4080//plan['w'],32*plan['w']
    else:
        tag=plan['base'];g=arms[tag];grid=g['grid'];nt=g['nt']
        s=q if tag=='q0' else single.small(*g['case'])
        need(sha(s.encode('ascii'))==g['source'],'reference')
    return scale(s,plan['scale']),grid,nt
def coverage(R,C,w):
    require=set()
    for b in range(8//w):
        for warp in range(w):
            wi=b*w+warp
            r0=wi//(8//C)*R;c0=wi%(8//C)*C
            for j in range(8):
                for lane in range(32):
                    for k in range(4):
                        r=16*(r0+j//C)+lane//4+8*(k//2)
                        c0x=8*(c0+j%C)+2*(lane%4)+k%2
                        need(0<=r<128 and 0<=c0x<64,'output range')
                        require.add((r,c0x))
    need(len(require)==8192 and 510*len(require)==WORDS and
          4080*8*65536*16*8*128*2==OPS,'coverage')
    return len(require)*510
def verify_layout():
    need([((x&255)-120)*0x08080808 for x in [0x7e7e7e7e,0x7f7f7f7f]]==[0x30303030,0x38383838],'UE4M3')
    return [coverage(r,8//r,w) for r in (1,2,4,8) for w in (4,8)]
def compile_set(release,nv,tags=None,verbose=True):
    all_cases=candidates()
    if tags is None:tags=list(all_cases)
    inp=setup(release)
    arms,single,scr,q=inp
    only=scr.setup(nv)
    prev=os.environ.get('PATH','')
    records={};bins={};seen={};bodies={}
    try:
        os.environ['PATH']=str(nv)+os.pathsep+prev
        with os.add_dll_directory(str(nv)),tempfile.TemporaryDirectory() as t:
            lib=c.CDLL(str(nv/'nvrtc64_130_0.dll'),winmode=0x100|0x400|0x800)
            for tag in tags:
                plan=all_cases[tag];src,grid,nt=unit(inp,plan);record={}
                cub,log=only(lib,src,'-O3',record=record)
                need(sha(cub)==record['cubin_sha256'] and sha(src.encode('ascii'))==record['unit_sha256'],'image')
                if tag in arms:need(sha(cub)==arms[tag]['image'],'control image')
                file=Path(t)/'one.cubin';file.write_bytes(cub)
                listing=subprocess.check_output([str(nv/'cuobjdump.exe'),'--dump-sass',str(file)],timeout=45).decode('ascii')
                code=re.findall(r'/\*([0-9a-fA-F]+)\*/\s+([^;/]+);',listing)
                need(code and all(int(k,16)==16*i for i,(k,s) in enumerate(code)),'SASS sequence')
                text='\n'.join(s.strip() for k,s in code).encode('ascii')
                name=seen.setdefault(sha(text),tag)
                body=sha(code_section(cub));same=bodies.setdefault(body,tag)
                meta=scr.inspect(listing)
                def attr(s):return int(re.search(r'(\d+) '+s,log)[1])
                rec=dict(plan=plan,grid=grid,nt=nt,reg=attr('registers'),stack=attr('bytes stack frame'),
                      loads=attr('bytes spill loads'),stores=attr('bytes spill stores'),image=sha(cub),
                      source=sha(src.encode('ascii')),ptx=record['ptx_sha256'],listing=sha(text),
                      equal_listing=name,text_sha256=body,equal_code=same,loops=meta)
                need(len(meta)>0,'missing loop')
                eligible=not (rec['stack'] or rec['loads'] or rec['stores'])
                if plan['base']=='eight':
                    long=max(meta,key=lambda v:v['mma'])
                    need(long['mma']==plan['u']*8,'matrix count')
                    if eligible:need(len(long['destinations'])==8,'register allocation')
                    need(long['mma']*(65536//plan['u'])*grid*nt//32==OPS//(16*8*128*2),'dynamic MMA')
                rec['spill_free']=eligible
                records[tag]=rec;bins[tag]=cub
                if verbose:print(tag,rec['reg'],len(code),name,'spill-free',eligible,flush=True)
    finally:os.environ['PATH']=prev
    return bins,dict(coverage=verify_layout(),cases=records)
if __name__=='__main__':
    need(sys.flags.isolated and sys.dont_write_bytecode,'-I -B')
    _,d=compile_set(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[4:] or None)
    f=Path(sys.argv[3])
    if f.is_file():need(d==read(f),'rebuild')
    else:print(save(f,d,False))
