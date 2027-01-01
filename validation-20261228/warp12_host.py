"""Run the generated CUDA loads, branches, stores and descriptors as scalar C++.
The long loop is shortened on the host. The device code remains unmodified.
"""
from pathlib import Path
import sys,struct,re,itertools,json
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import warp12_emit as gen
from warp12_emit import need,digest,enc,ORDER,FORM,WIDTH,PUB
from warp12_geometry import layout
from mosaic_host import DATA
from stream_protocol import WORDS
TAGS=tuple(itertools.product(ORDER,FORM,(False,True)))
def cube():
    table=[]
    for kind,order in itertools.product(ORDER,FORM):
        for begin,size,boxes in gen.bands(kind):
            base=gen.cells(boxes,'row')
            turn=[base.index(v)for v in gen.cells(boxes,order)]
            for w in range(begin,begin+size):
                a=layout(kind,w)
                table.extend(64*a[t][0]+8*a[t][1]+a[t][2] for t in turn)
    need(len(table)==4*32640 and min(table)==0 and max(table)==32639,'route size')
    return struct.pack('<130560H',*table)
def adapt(i,src):
    b=src.split('unsigned n){',1)[1]
    pattern=r'u (\w+); asm volatile\("prmt\.b32 %0,%1,%1,(0x[0-9a-f]+);" : "=r"\(\1\) : "r"\((\w+)\)\);'
    b,n=re.subn(pattern,r'u \1=copy_scale(\3,\2);',b)
    need(n==(5 if i<4 else 7)*(i%2) and b.count('k<65536;')==3+(i>=4),'path count')
    b=b.replace('asm volatile("mov.u32 %0, %%ctaid.x; mov.u32 %1, %%tid.x;" : "=r"(cta), "=r"(tid));','cta=blockIdx.x;tid=threadIdx.x;')
    need('asm'not in b,'host substitutions')
    return 'static void run%d(const Q* panels,const u* desc,Out out,u n){'%i+b.replace('k<65536;','k<2;')
def programs():
    for i,spec in enumerate(TAGS):
        full=adapt(i,gen.source(*spec,64))
        for u in gen.UF:
            need(adapt(i,gen.source(*spec,u)).replace(f'#pragma unroll {u}\n','#pragma unroll 64\n')==full,'only unroll differs')
        yield full
def dispatch():
    return '\n'.join(f'    if(tag=={i})run{i}(input,labels,{{0}},rounds);'for i in range(len(TAGS)))
LABELS=r'''
static bool checking;
static u slot,warp;
static unsigned short mapping[4][2720][12];
static void route(u ord,float* d,Q a,Q b,u m,u sa,u sb){
    const u cell=mapping[slot][warp][ord%12];
    check(cell<32640);
    const u p=cell/64,r=cell/8%8,c=cell%8;
    check(m==9*p+r && sa==9*p+8 && sb==sa);
    for(u j=0;j<4;j++){
        check(a.v[j]==4*(p*1536+r*32+lane)+j);
        check(b.v[j]==4*(p*1536+(8+c)*32+lane)+j);
        const u ix=p*8192+(16*r+lane/4+8*(j/2))*64+8*c+2*(lane%4)+j%2;
        const float value=float(ix+1);
        check(d[j]==(ord<12?0.f:value));
        d[j]=value;
    }
}
'''
CHECK=r'''
static void apply(u tag){
    @@DISPATCH@@
}
static void verify_route(const char* path){
    static_assert(sizeof(mapping)==261120,"little endian 16-bit coordinate table");
    FILE* f=fopen(path,"rb");get(f,mapping,sizeof(mapping));close_checked(f);
    for(u i=0;i<M*1536;i++)for(u j=0;j<4;j++)input[i].v[j]=4*i+j;
    for(u i=0;i<M*9;i++)labels[i]=i;
    for(u i=0;i<W;i++)refout[i]=float(i+1);
    checking=true;
    for(u tag=0;tag<8;tag++){
        slot=tag/2;
        for(u t=64;t<=128;t*=2){
            for(u mode=0;mode<2;mode++){
                rounds=mode?32768:1;
                trial(tag,87040/t,t,0);
            }
            for(u err=0;err<14;err++){
                calls=0;blockDim={t,1,1};gridDim={87040/t,1,1};rounds=32768;
                blockIdx={0,0,0};threadIdx={0,0,0};
                switch(err){
                 case 0: blockDim.y++;break;
                 case 1: blockDim.z++;break;
                 case 2: gridDim.y++;break;
                 case 3: gridDim.z++;break;
                 case 4: gridDim.x++;break;
                 case 5: gridDim.x--;break;
                 case 6: gridDim.x+=0x80000000u;break;
                 case 7: rounds=0;break;
                 case 8: rounds=16384;break;
                 case 9: rounds=0xffffffffu;break;
                 case 10: blockDim.x=32;gridDim.x=2720;break;
                 case 11: blockDim.x=256;gridDim.x=340;break;
                 case 12: blockDim.x=0;break;
                 case 13: blockDim.x=80;gridDim.x=1088;break;
                }
                apply(tag);
                check(!calls);
            }
        }
    }
    checking=false;
}
'''
def emit():
    raw=(PUB/'basis_host.in').read_bytes()
    need(digest(raw)==DATA,'unchanged scalar code')
    text=raw.decode('ascii')
    def swap(key,value):
        nonlocal text
        need(text.count(key)==1,'fixture point')
        text=text.replace(key,value)
    swap('/* INSERT */','\n'.join(programs()))
    swap('static void op(',LABELS+'\nstatic void op(')
    swap('const u j=calls++;','const u j=calls++;\n    if(checking){route(j,d,a,b,m,sa,sb);return;}')
    swap('frags=tag==0?16:tag==1?4:6;','frags=12;')
    swap('blockIdx={b,0,0};','blockIdx={b,0,0};warp=b*(threads/32)+w;')
    swap('if(!phase)for(u j=0;j<frags;j++)','if(!phase&&!checking)for(u j=0;j<frags;j++)')
    swap('if(tag==3)run3(input,labels,{0},rounds);',dispatch()[dispatch().index('if(tag==3)'):])
    swap('copies==size*threads*2*(tag==0?3u:tag==3?2u:1u)','copies==(tag%2)*(tag<4?5100u:4760u)*32*2')
    swap('int main(){',CHECK.replace('@@DISPATCH@@',dispatch())+'\nint main(int argc,char** argv){\n    check(argc==2);verify_route(argv[1]);')
    swap('tag<4;','tag<8;')
    swap('if(tag!=0&&len==1)continue;', 'if(len==1)continue;')
    start=text.index('const u bad=tag==0?')
    end=text.index('else trial(tag,680,256,expected);')+len('else trial(tag,680,256,expected);')
    swap(text[start:end],'''const u bad=tag%2*(tag<4?20400u:19380u)*128;
                    const u expected=fault==1?bad:fault==2?dataset*W:0;
                    for(u t=64;t<=128;t*=2)trial(tag,87040/t,t,expected);''')
    return text.encode('ascii')
def expected():
    for tag in range(8):
        for width in WIDTH:
            for n in (1,32768):yield [tag,width,n,0,0,0]
    for data in (0,1):
        for n in (1,32768):
            for tag,(kind,order,dup)in enumerate(TAGS):
                count=0
                for start,size,boxes in gen.bands(kind):
                    count+=size*sum((h-1)*w for *_,h,w in boxes)
                for f in (range(3)if n==32768 else [0]):
                    loss=[0,128*count*dup,data*WORDS][f]
                    for width in WIDTH:yield [tag,width,n,f,loss,loss]
def audit(folder,file,log):
    need(cube()==file.read_bytes(),'coordinate input')
    snapshots=(PUB/'scale_bytes.json').read_bytes()
    for j,record in enumerate(json.loads(snapshots)['sets']):
        name='set%d'%j
        for ext,sha in [('.bin',record['input'])]+[('-'+str(n)+'.f32',record['outputs'][str(n)])for n in (2,32768,65536)]:
            need(digest((folder/(name+ext)).read_bytes())==sha,'known input')
    rows=list(expected())
    lines=log.read_text('ascii').strip().splitlines()
    need(lines[-1]=='HOST ONLY PASS'and [[int(y) for y in x.split()]for x in lines[:-1]]==rows,'host results')
    return dict(template=DATA,host=digest(emit()),fixtures=digest(snapshots),route=digest(cube()),
       log=digest(enc(rows)),route_words=32*WORDS,address_calls=32*2*12*87040,
       bad_launches=8*2*14,reference_words=sum(WORDS for row in rows[32:]if row[3]==0),
       deliberate_errors=sum(x[-1]for x in rows),no_dup_controls=sum(1 for x in rows if x[3]==1 and not x[-1]),
       blind_controls=sum(1 for x in rows if x[3]==2 and not x[-1]),rows=len(rows))
def put(path,data):
    if not path.exists():
        with path.open('xb')as f:f.write(data)
    need(path.read_bytes()==data,'different output exists')
if __name__=='__main__':
    cmd=sys.argv[1];args=list(map(Path,sys.argv[2:]))
    if cmd=='--emit':
        cpp,path=args
        put(cpp,emit());put(path,cube())
        print('CPU code',digest(emit()),'routes',digest(cube()))
    elif cmd=='--audit':print(audit(*args))
    else:raise ValueError('emit or audit')
