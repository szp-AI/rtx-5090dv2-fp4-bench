"""Emit a scalar checker for the exact 32 source schedules. Never loads an image."""
from pathlib import Path
import sys,re
sys.path.insert(0,str(Path(__file__).resolve().parent))
import lane_build as lb
from stream_protocol import need,sha
TABLE='828ce7d5e6968737142533016be59b99ac3815a1491c119f869ad4f207ac562e'
def replace(src,a,b):
    need(src.count(a)==1,'template count')
    return src.replace(a,b)
def matrix(tag,src):
    lines=[x for x in src.splitlines()if x.startswith('    op(acc[')]
    need(len(lines)==288,'256 long, 32 short')
    seq=[]
    for line in lines:
        i=int(re.search(r'acc\[(\d+)\]',line)[1])
        r,c=divmod(i,4)
        sf=('sc'+str(r))if r<3 else's'
        need(line==f'    op(acc[{i}],a[0][{r}],b[0][{c}],m[{r}],{sf},s);','MMA arguments')
        seq.append(i)
    need(seq==list(range(16))+list(lb.design()[tag])*14+list(range(16))*3,'source operations')
    return '{'+','.join(str(i)for i in seq)+'}'
def shell(src):
    body=src.split('unsigned n){',1)[1]
    f=body.index('    #pragma unroll 1\n')
    g=body.index('    }\n    {\n',f)
    body=body[:f]+'''    u scales[4]={sc0,sc1,sc2,s};
    for(u step=(n==1?256:0);step<(n==1?288u:256u);step++){
        const u j=sequence[tag][step], r=j/4;
        op(j,acc[j],a[0][r],b[0][j%4],m[r],scales[r],s);
    }
'''+body[g+6:]
    pattern=r'unsigned (\w+); asm volatile\("prmt\.b32 %0,%1,%1,(0x[0-9a-f]+);" : "=r"\(\1\) : "r"\((\w+)\)\);'
    body,n=re.subn(pattern,r'u \1=copy_scale(\3,\2);',body)
    need(n==3 and 'asm' not in body,'three scale moves')
    return 'static void run(u tag,const Q *panels,const u *desc,Out out,u n){'+body
def emit():
    files=lb.programs()
    need(len(files)==32 and len({shell(u)for u in files.values()})==1,'identical addresses')
    arrays=',\n'.join(matrix(k,files[k])for k in sorted(files))
    prefix=(lb.ROOT/'basis_host.in').read_text('ascii')
    need(sha(prefix.encode('ascii'))==TABLE,'host template')
    head=prefix.split('static void op(')[0]
    code=head+'''
static const unsigned char sequence[32][288]={
'''+arrays+'''
};
static void op(u idx,float* d,Q a,Q b,u m,u sa,u sb){
    const u steps=rounds==1?2:16,pos=calls++;
    check(pos<steps*16 && idx<16);
    Tile& t=tile_data[idx];
    if(!phase && pos<16){
        check(idx==pos);
        t.a[lane]=a;t.b[lane]=b;
        if(!lane){t.m=m;t.sa=sa;t.sb=sb;}
    }
    check(t.m==m && t.sa==sa && t.sb==sb &&
          !memcmp(&a,&t.a[lane],sizeof(Q)) && !memcmp(&b,&t.b[lane],sizeof(Q)));
    if(!phase)return;
    // Exchange only B0 and B1 of the first row in one interior round.
    const bool bad=fault==3 && pos>=16 && pos<32 && idx<2;
    const Tile& y=bad?tile_data[idx^1]:t;
    check(y.m==m && y.sa==sa && y.sb==sb && !memcmp(&a,&y.a[lane],sizeof(Q)));
    const float factor=float(2*rounds)/float(256*steps);
    for(u k=0;k<4;k++){
        const u r=lane/4+8*(k/2),c=lane%4*2+k%2;
        d[k]+=float(y.answer[r][c])*factor;
    }
}
'''+shell(next(iter(files.values())))
    end=prefix[prefix.index('static void trial('):prefix.index('int main(){')]
    end=replace(end,'frags=tag==0?16:tag==1?4:6;','frags=16;')
    pos=end.index('                if(tag==0)run0')
    last=end.index('            }\n            if(!phase)',pos)
    end=end[:pos]+'''                run(tag,input,labels,{0},rounds);
                check(calls==(rounds==1?32u:256u));
'''+end[last:]
    end=replace(end,'(tag==0?3u:tag==3?2u:1u)','3u')
    return (code+end+'''
int main(){
    char file[80];
    for(u dataset=0;dataset<3;dataset++){
        snprintf(file,sizeof(file),"set%u.bin",dataset);
        FILE* f=fopen(file,"rb");get(f,input,sizeof(input));get(f,labels,sizeof(labels));close_checked(f);
        for(u len=0;len<3;len++){
            if(dataset<2 && len!=2)continue;
            rounds=len==0?1:len==1?16384:32768;
            snprintf(file,sizeof(file),"set%u-%u.f32",dataset,2*rounds);
            f=fopen(file,"rb");get(f,refout,sizeof(refout));close_checked(f);
            printf("case %u %u\\n",dataset,rounds);
            for(u tag=0;tag<32;tag++){
                if(dataset==2){fault=0;trial(tag,510,128,0);}
                if(len==2 && (tag%16==0||tag%16==5||tag%16==10||tag%16==15)){
                   fault=3;trial(tag,510,128,dataset==2?W/8:0);
                }
            }
            fflush(stdout);
        }
    }
    puts("SCALAR ONLY PASS");return 0;
}
''').encode('ascii')
def expected():
    lines=[]
    for d in range(3):
        for r in ([32768]if d<2 else [1,16384,32768]):
            lines.append(f'case {d} {r}')
            for tag in range(32):
                if d==2:lines.append(f'{tag} 128 {r} 0 0 0')
                if r==32768 and tag%16 in (0,5,10,15):
                    v=522240 if d==2 else 0
                    lines.append(f'{tag} 128 {r} 3 {v} {v}')
    return '\n'.join(lines+['SCALAR ONLY PASS',''])
def check(raw):
    need(raw.replace('\r\n','\n')==expected(),'all scalar receipts')
    return dict(correct_cases=96,fault_cases=24,words=96*4177920,changed=522240,
                emitted=sha(emit()),receipt=sha(expected().encode('ascii')))
if __name__=='__main__':
    src=emit()
    target=Path(sys.argv[1])
    if not target.exists():
        with target.open('xb')as f:f.write(src)
    need(target.read_bytes()==src,'emitted program')
    if len(sys.argv)>2:print(check(Path(sys.argv[2]).read_text('ascii')))
    else:print('Host source',sha(src))
