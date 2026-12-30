"""Map the generated CUDA indexing statements to basis_host.in for scalar emulation."""
from pathlib import Path
import re,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import mosaic6 as m
from mosaic6 import need,sha,DEP,WORDS
DATA='828ce7d5e6968737142533016be59b99ac3815a1491c119f869ad4f207ac562e'
def kernel(i,src):
    b=src.split('unsigned n){',1)[1]
    pattern=r'u (\w+); asm volatile\("prmt\.b32 %0,%1,%1,(0x[0-9a-f]+);" : "=r"\(\1\) : "r"\((\w+)\)\);'
    b,n=re.subn(pattern,r'u \1=copy_scale(\3,\2);',b)
    need(n==4 and b.count('k<65536;')==3,'three warp bodies')
    b=b.replace('asm volatile("mov.u32 %0, %%ctaid.x; mov.u32 %1, %%tid.x;" : "=r"(cta), "=r"(tid));','cta=blockIdx.x;tid=threadIdx.x;')
    need('asm' not in b,'host substitutions')
    return 'static void run%d(const Q *panels,const u *desc,Out out,u n){'%i+b.replace('k<65536;','k<2;')
def programs():
    return [m.source(64,True,k>=2,'031425' if k%2 else '012345') for k in range(4)] + [m.uniform(64,True,'031425' if k%2 else '012345',k>=2) for k in range(4)]
def emit():
    raw=(DEP/'basis_host.in').read_bytes()
    need(sha(raw)==DATA,'host template')
    text=raw.decode('ascii')
    replace=[('/* INSERT */','\n'.join(kernel(i,src) for i,src in enumerate(programs()))),
     ('if(tag==3)run3(input,labels,{0},rounds);','\n'.join(f'if(tag=={i})run{i}(input,labels,{{0}},rounds);' for i in range(3,8))),
     ('tag<4;','tag<8;'),
     ('frags=tag==0?16:tag==1?4:6;', 'frags=6;'),
     ('copies==size*threads*2*(tag==0?3u:tag==3?2u:1u)','copies==(170*38-(tag<4||threads<=128?0:threads==256?4:12))*32*2'),
     ('if(tag!=0&&len==1)continue;', 'if(len==1)continue;'),
     ('const u bad=tag==0?W*3/4:tag==2?W/3:W/2;', ''),
     ('const u expected=fault==1?bad:fault==2?dataset*W:0;\n                    if(tag==0)trial(tag,510,128,expected);\n                    else if(tag==1)trial(tag,1020,256,expected);\n                    else if(!fault)for(u t=64;t<=512;t*=2)trial(tag,174080/t,t,expected);\n                    else trial(tag,680,256,expected);',
      'for(u t=64;t<=512;t*=2){\n                        const u edge=tag<4||t<=128?0:t==256?4:12;\n                        const u bad=(17000-2*edge)*128;\n                        const u expected=fault==1?bad:fault==2?dataset*W:0;\n                        trial(tag,174080/t,t,expected);\n                    }')]
    for key,value in replace:
        need(text.count(key)==1,'static fixture')
        text=text.replace(key,value)
    return text.encode('ascii')
def audit(raw):
    rows=[]
    for i in range(2):
        for n in (1,32768):
            for tag in range(8):
                for f in (range(3) if n==32768 else [0]):
                    for t in (64,128,256,512):
                        residual=5100%(t//32) if tag>=4 else 0
                        loss=[0,2176000-residual*256,WORDS*i][f]
                        rows.append([tag,t,n,f,loss,loss])
    lines=raw.strip().splitlines()
    need(lines[-1]=='HOST ONLY PASS' and [[int(x) for x in row.split()] for row in lines[:-1]]==rows,'CPU test log')
    return dict(cpu_source=sha(emit()),units=list(map(lambda s:sha(s.encode('ascii')),programs())),tests=len(rows),
        total_words=len(rows)*WORDS,correct_words=sum(WORDS for t in rows if t[3]==0),changed=sum(t[-1] for t in rows),
        blind_control=sum(t[-1]==0 and t[3]==2 for t in rows))
if __name__=='__main__':
    cmd,f=sys.argv[1:]
    if cmd=='--emit':
        src=emit()
        if not Path(f).exists():
            with Path(f).open('xb') as v:v.write(src)
        need(Path(f).read_bytes()==src,'CPU source differs')
        print(sha(src))
    elif cmd=='--verify':print(audit(Path(f).read_text('ascii')))
    else:raise SystemExit('choose --emit or --verify')
