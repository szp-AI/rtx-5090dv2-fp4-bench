"""Host harness for seven simultaneous input substitutions on the 32 q0 sources."""
from pathlib import Path
from hashlib import sha256
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import lane_host as old, lane_build
from stream_protocol import need,sha

def swaps(group,f):
    need(0<=group<4 and 0<=f<8,'sample or fault')
    return 522240 if f and (group==3 or (group==2 and f&4)) else 0

def code():
    src=old.emit().decode('ascii')
    before=src.index('    // Exchange only B0')
    after=src.index('    const float factor=',before)
    src=src[:before]+'''
    // Bits 1, 2 and 4 exchange A, its sparse metadata and B independently.
    // Only in the second round of each sixteen-round interval.
    const u other=((fault&3)?12u:0u)|((fault&4)?1u:0u);
    const bool hit=(fault!=0 && pos>=16 && pos<32 && (idx==0 || idx==other));
    static Tile changed[16];
    if(hit && lane==0){
        const Tile& q=tile_data[idx^other];
        Tile& v=changed[idx];
        v=t;
        if(fault&1)memcpy(v.a,q.a,sizeof(v.a));
        if(fault&2)v.m=q.m;
        if(fault&4)memcpy(v.b,q.b,sizeof(v.b));
        product(v);
    }
    const Tile& y=hit?changed[idx]:t;
'''+src[after:]
    src=old.replace(src,'return perm(x,fault==1?0:selector);','return perm(x,selector);')
    src=old.replace(src,'check(t==1||t==9);return t==1?1:-1;',
        'static const int v[8]={0,1,2,3,4,6,8,12};check(t&7);return (t&8)?-v[t&7]:v[t&7];')
    src=src[:src.index('int main(){')]+r'''
int main(){
    char file[80];
    for(u dataset=0;dataset<4;dataset++){
        snprintf(file,sizeof(file),"set%u.bin",dataset);
        FILE* f=fopen(file,"rb");get(f,input,sizeof(input));get(f,labels,sizeof(labels));close_checked(f);
        for(u len=0;len<3;len++){
            if(dataset<3 && len!=2)continue;
            rounds=len==0?1:len==1?16384:32768;
            snprintf(file,sizeof(file),"set%u-%u.f32",dataset,2*rounds);
            f=fopen(file,"rb");get(f,refout,sizeof(refout));close_checked(f);
            printf("case %u %u\n",dataset,rounds);
            for(u tag=0;tag<32;tag++){
                if(dataset<3 && tag!=0 && tag!=31)continue;
                const u limit=(len==2?7:0);
                for(fault=0;fault<=limit;fault++){
                    const bool different=fault && (dataset==3 || (dataset==2 && (fault&4)));
                    trial(tag,510,128,different?W/8:0);
                }
                fflush(stdout);
            }
        }
    }
    puts("WARP INPUT HOST PASS");return 0;
}
'''
    return src.encode('ascii')

def transcript():
    lines=[]
    for group in range(4):
        for n in ([32768] if group<3 else [1,16384,32768]):
            lines.append('case %d %d'%(group,n))
            for i in ([0,31]if group<3 else range(32)):
                for fault in range(8 if n==32768 else 1):
                    k=swaps(group,fault)
                    lines.append('%d 128 %d %d %d %d'%(i,n,fault,k,k))
    return '\n'.join(lines+['WARP INPUT HOST PASS',''])

def verify(text):
    need(transcript()==text.replace('\r\n','\n'),'host receipt')
    return dict(source=sha(code()),receipt=sha(transcript().encode('ascii')),new_right=96,
                new_faults=224,prev_right=6,prev_faults=42,changed=522240,
                coverage=96*4177920,old=[[swaps(g,x)for x in range(1,8)]for g in range(3)])

if __name__=='__main__':
    src=code()
    target=Path(sys.argv[1])
    if not target.exists():
        with target.open('xb')as f:
            f.write(src)
    need(target.read_bytes()==src,'emitted host program')
    if len(sys.argv)>2:
        print(verify(Path(sys.argv[2]).read_text('ascii')))
    else:
        print(sha(src))
