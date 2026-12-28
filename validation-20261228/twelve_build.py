"""Offline build of a twelve-fragment sparse FP4 experiment. No GPU execution."""
from pathlib import Path
import sys,os,re,subprocess,tempfile,ctypes as c,itertools,collections
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base))
from stream_protocol import OPS,WORDS,need,read,save,sha,encode
import fp4_choices as tools
LAYOUT=('h','v','s')
ORDERS=('g','z','i')
BLOCKS=(4,8,16)
UNROLL=(16,32,64)
def cases():
    return {f't{m}{o}{w}u{u}':dict(m=m,o=o,w=w,u=u)
            for m,o,w,u in itertools.product(LAYOUT,ORDERS,BLOCKS,UNROLL)}

def tiles(m):
    if m=='h':return [(2,4,True),(2,2,False)]
    if m=='v':return [(4,2,True),(2,2,False)]
    need(m=='s','layout')
    return [(2,2,False)]*3

def indices(m,o):
    """Three groups of four ops per warp. All accumulators are live together."""
    need(m in LAYOUT and o in ORDERS,'layout or order')
    cells=[(t,r,b) for t,(R,C,_) in enumerate(tiles(m)) for r in range(R) for b in range(C)]
    if o=='g':z=list(range(12))
    if o=='z':z=[k for t,(R,C,_) in enumerate(tiles(m)) for r in range(R)
                 for b in (range(C) if not r%2 else reversed(range(C))) for k in [cells.index((t,r,b))]]
    if o=='i':z=[4*a+b for b in range(4) for a in range(3)]
    need(sorted(z)==list(range(12)),'operation count')
    return cells,z

def locations(m,w):
    ans=[]
    for t,(R,C,split) in enumerate(tiles(m)):
        plane=w//8 if split else 2 if m!='s' else t
        cur=w%8 if split else w
        row,col=divmod(cur,8//C)
        ans.extend((plane,row*R+i,col*C+j) for i in range(R) for j in range(C))
    return ans

def coverage(m):
    words=bytearray(3*8192)
    expected=set(itertools.product(range(3),range(8),range(8)))
    got=[]
    for warp in range(16):
        slots=locations(m,warp)
        need(len(slots)==12,'warp work')
        for panel,i,j in slots:
            got.append((panel,i,j))
            for lane in range(32):
                for k in range(4):
                    row=i*16+lane//4+8*(k//2)
                    col=j*8+(lane%4)*2+(k%2)
                    need(0<=row<128 and 0<=col<64,'matrix')
                    addr=panel*8192+row*64+col
                    need(not words[addr],'overwrite')
                    words[addr]=1
    need(len(got)==len(expected) and set(got)==expected and all(words),'no omissions')
    need(len(words)*170==WORDS and 2720*12*16*8*128*2*65536==OPS,'identical work')
    return sha(encode(got))

def source(q,m,o,w,u):
    need(w in BLOCKS and u in UNROLL,'launch configuration')
    groups=tiles(m);cells,order=indices(m,o)
    pfx=q.split('__device__ __forceinline__ void qop')[0]
    def coords(code):
        out=[]
        # Derive output coordinates from the logical warp ID in the source.
        for t,(r,c0,dual) in enumerate(groups):
            panel='z/8' if dual else str(t if m=='s' else 2)
            a='z%8' if dual else 'z'
            out.append(f'const int {code}p{t}=bundle*3+{panel}, {code}r{t}=({a})/{8//c0}*{r}, {code}c{t}=({a})%{8//c0}*{c0};')
        return '\n    '.join(out)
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
        int row=(or{t}+{r})*16+l/4, col=(oc{t}+{b})*8+(l%4)*2;
        #pragma unroll
        for(int k=0;k<4;k++)out[op{t}*8192+(row+8*(k/2))*64+col+k%2]=d[{j}][k];
    }}''')
    ins='\n    '.join(load);outs='\n    '.join(stores)
    return pfx+f'''
extern "C" __global__ __launch_bounds__({32*w},{16//w}) void orbit(
    const Q *__restrict__ panels, const u *__restrict__ desc,
    float *__restrict__ out, unsigned n){{
    if(blockDim.x!={32*w} || gridDim.x!={2720//w} || blockDim.y!=1 || blockDim.z!=1 ||
       gridDim.y!=1 || gridDim.z!=1 || (n!=1 && n!=32768))return;
    const int g=blockIdx.x*{w}+threadIdx.x/32, bundle=g/16,z=g%16,l=threadIdx.x%32;
    {coords('i')}
    {ins}
    float d[12][4]={{}};
    if(n==1){{
            {body}
            {body}
    }}else{{
        #pragma unroll {u}
        for(unsigned k=0;k<65536;++k){{
            {body}
        }}
    }}
    {coords('o')}
    {outs}
}}
'''

def compile_cases(release,nv,selected=None):
    _,_,scr,q=tools.setup(release)
    only=scr.setup(nv)
    old=os.environ.get('PATH','')
    images={};rows={};plans=cases()
    try:
        os.environ['PATH']=str(nv)+os.pathsep+old
        with os.add_dll_directory(str(nv)),tempfile.TemporaryDirectory() as temp:
            lib=c.CDLL(str(nv/'nvrtc64_130_0.dll'),winmode=0x100|0x400|0x800)
            for tag in (plans if selected is None else selected):
                plan=plans[tag];w=plan['w'];u=plan['u']
                src=source(q,**plan);rec={}
                b,log=only(lib,src,'-O3',record=rec)
                need(sha(b)==rec['cubin_sha256'] and sha(src.encode('ascii'))==rec['unit_sha256'],'compiler identity')
                f=Path(temp)/'t.cubin';f.write_bytes(b)
                listing=subprocess.check_output([str(nv/'cuobjdump.exe'),'--dump-sass',str(f)],timeout=45).decode('ascii')
                loops=scr.inspect(listing)
                need(len(loops)==1,'expected one main matrix loop')
                x=loops[0]
                need(x['mma']==12*u and x['mma']*(65536//u)*2720*16*8*128*2==OPS,'matrix loop count')
                def val(t):return int(re.search(r'(\d+) '+t,log)[1])
                info=dict(plan=plan,grid=2720//w,nt=32*w,reg=val('registers'),
                          stack=val('bytes stack frame'),loads=val('bytes spill loads'),stores=val('bytes spill stores'),
                          source=rec['unit_sha256'],image=rec['cubin_sha256'],ptx=rec['ptx_sha256'],
                          text=sha(tools.code_section(b)),loop=x)
                if not (info['stack'] or info['loads'] or info['stores']):
                    need(len(x['destinations'])==12,'distinct accumulators')
                rows[tag]=info;images[tag]=b
    finally:os.environ['PATH']=old
    return images,rows

def select(rows):
    # One unroll per layout, instruction order, block size. Minimize loop
    # overhead per matrix instruction, then registers, then code footprint.
    unique=set();chosen=[]
    for m,o,w in itertools.product(LAYOUT,ORDERS,BLOCKS):
        pool=[]
        for u in UNROLL:
            name=f't{m}{o}{w}u{u}';r=rows[name];b=r['loop']
            need(r['plan']==cases()[name] and r['nt']==w*32 and r['grid']==2720//w and b['mma']==12*u,'case')
            if not any([r['stack'],r['loads'],r['stores']]) and r['reg']<=128 and len(b['destinations'])==12:
                pool.append(((b['count']-b['mma'])*(64//u),r['reg'],b['count'],name))
        if pool:
            k=min(pool)[-1]
            if rows[k]['text'] not in unique:
                chosen.append(k);unique.add(rows[k]['text'])
    need(0<len(chosen)<=27,'selection')
    return sorted(chosen)

def report(rows):
    out=dict(cases=rows,selected=select(rows),gpu_measured=False,words=WORDS,ops=OPS,
             layouts={key:coverage(key) for key in LAYOUT})
    return out

def main():
    _,rows=compile_cases(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
    doc=report(rows)
    path=base/'twelve_build.json'
    if path.is_file():need(read(path)==doc,'rebuild')
    else:save(path,doc,False)
    for mode in LAYOUT:
        items=[v for v in rows.values() if v['plan']['m']==mode]
        print(mode,len(items),collections.Counter(v['reg'] for v in items),
              'stack or spill',sum(bool(v['loads'] or v['stores'] or v['stack']) for v in items))
    print('offline',len(rows),len(doc['selected']),sha(path.read_bytes()))
if __name__=='__main__':main()
