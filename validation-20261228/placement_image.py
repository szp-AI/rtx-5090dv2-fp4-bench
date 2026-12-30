"""Offline code and trace format checks, never a performance decision."""
import sys,json,base64,struct
from pathlib import Path
from collections import Counter
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
import placement_build as build,six_study as st
from stream_protocol import need,read,sha,encode,OPS
FILE=ROOT/'placement_image.json'
SOURCE=ROOT/'placement_trace.cu'
SLOTS=16320
def inspect(name,row,source):
    unit,r,data,listing=row
    need(build.change(source,name)==unit and r['source']==sha(unit.encode('ascii')),'trace source')
    if name=='both':need(SOURCE.read_text('ascii')==unit,'published code')
    entry='orbit' if name=='original' else 'trace_orbit'
    need(r['entry']==entry,'symbol')
    code,v=st.listing(base64.b64decode(data,validate=True),listing,r,entry)
    loop=r['loop'];a=loop['start']//16;b=1+loop['end']//16
    need(16*a==loop['start'] and 16*(b-1)==loop['end'] and v[b-1]=='BRA.U UP0, '+hex(a*16),'loop target')
    body=v[a:b];raw=code[16*a:16*b]
    matrix=[j for j,x in enumerate(v)if x.startswith(st.MMA+' ')]
    stores=[j for j,x in enumerate(v)if x.startswith('STG.E ')]
    counts=[sum(x.startswith(op)for x in body) for op in ('LDL','STL')]
    short=len(matrix)-256
    need(short==(8 if name in ('original','entry','exit') else 9) and len(stores)==16 and
         sum(x.startswith(st.MMA+' ')for x in body)==loop['mma']==256 and
         b-a==loop['count'] and len(loop['destinations'])==4,'fixed arithmetic')
    sm=[j for j,s in enumerate(v) if s.endswith(', SR_VIRTUALSMID')]
    timer=[j for j,s in enumerate(v) if s.endswith(', SR_GLOBALTIMERLO')]
    memo=[j for j,s in enumerate(v) if s.startswith('STG.E.128 ')]
    edges=list(map(list,zip(sm,timer,memo,strict=True)))
    need(all(i<j<k and (k<min(matrix) or i>max(stores)) for i,j,k in edges),'ordering in the listing')
    need([int(z[0]>max(stores))for z in edges]=={'original':[],'entry':[0],'exit':[1]}.get(name,[0,1]),'endpoints')
    need(1020*8*256*1024*32768==OPS,'work')
    return dict(source=r['source'],ptx=r['ptx'],image=r['image'],text=r['text'],stats=r['stats'],
                pc=a*16,loop=sha(raw),length=b-a,local=counts,short=short,markers=edges,positions=len(v)),raw,body

def derive(cache):
    rows=read(Path(cache));need(set(rows)==set(build.NAMES),'test cases')
    info={};raw={};ins={}
    for name in build.NAMES:info[name],raw[name],ins[name]=inspect(name,rows[name],rows['original'][0])
    for name in ('entry','exit','both'):
        need(raw[name]==raw['original'] and ins[name][:-1]==ins['original'][:-1],'unmodified loop bytes')
    need(raw['or']==raw['xor'] and raw['or']!=raw['both'],'identity contrasts')
    return dict(format='placement-image-1',images=info,gpu_runs=0,qualified=None)
def verify(q):
    need(q['format']=='placement-image-1' and q['gpu_runs']==0 and q['qualified']is None,'no result')
    items=q['images']
    need(set(items)==set(build.NAMES) and items['original']['image']==build.IMAGE and
         items['original']['source']==build.PARENT and
         items['both']['source']==sha(SOURCE.read_text('ascii').encode('ascii')),'input identity')
    for name,x in items.items():
        ok=name not in ('or','xor')
        need(x['stats']==([40,0,0,0] if ok else [40,8,24,24]) and x['length']==(263 if ok else 314),'resources')
        need(x['local']==([0,0]if ok else[6,3]) and x['loop']==items['original' if ok else 'or']['loop'],'loop')
        need(x['short']==(8 if name in ('original','entry','exit') else 9),'short section')
        need(len(x['markers'])=={'original':0,'entry':1,'exit':1}.get(name,2),'samples')
    need(items['both']['loop']!=items['or']['loop'],'nonidentical negative')
def trace(payload,control):
    """Decode one padded buffer. The caller supplies fresh data and a unique
    control. The caller must establish device and transfer validity separately."""
    need(type(control)is int and 4<=control<=65535,'nonce and mode')
    need(len(payload)==128+16*SLOTS and payload[:64]==b'\xa5'*64 and payload[-64:]==b'\x5a'*64,'bounds')
    snapshots=[[],[]]
    for j,(loc,key,lo,hi) in enumerate(struct.iter_unpack('<4I',payload[64:-64])):
        t=j//8160
        if not (control&(1<<t)):
            need((loc,key,lo,hi)==(0xffffffff,)*4,'unexpected write');continue
        need(key==(control<<16)+j and loc!=0xffffffff,'slot generation')
        snapshots[t].append((loc,(hi<<32)+lo))
    flat=[s for s in snapshots if s]
    if not flat:return dict(records=0,placement=None)
    counts=Counter()
    for b in range(1020):
        roles={s[j][0] for s in flat for j in range(b*8,b*8+8)}
        need(len(roles)==1,'sample locations disagree')
        counts[roles.pop()]+=1
    need(len(counts)<=170,'unresolved identifier set')
    if len(flat)==2:
        need(all(a[1]<b[1] for a,b in zip(*flat,strict=True)),'invalid endpoint order')
    return dict(records=8160*len(flat),placement=sorted(Counter(counts.values()).items()),
                observed=len(counts),paired=len(flat)==2)
def synthetic(code,skew):
    need(4<=code<=65535,'fixture code')
    ans=bytearray(b'\xa5'*64+b'\xff'*(SLOTS*16)+b'\x5a'*64)
    for b in range(1020):
        sm=b%170 if not skew or b!=1019 else 0
        for w in range(8):
            for side in range(2):
                if code&(1<<side):
                    j=8160*side+8*b+w
                    clock=(1<<32)-10000+b+w+side*20000
                    struct.pack_into('<4I',ans,64+16*j,5+sm*3,(code<<16)+j,clock&0xffffffff,clock>>32)
    return ans
def fixtures():
    for code in [4,5,6,7,65535]:
        for skew in [True,False]:
            r=trace(synthetic(code,skew),code)
            need(r['records']==8160*(code&3).bit_count() and
                 r['placement']==(None if not(code&3)else [(5,1),(6,168),(7,1)]if skew else[(6,170)]),'mapping')
    errors=0
    def reject(payload,c):
        nonlocal errors
        try:trace(payload,c)
        except ValueError:errors+=1
        else:raise AssertionError('accepted corruption')
    x=synthetic(7,True)
    for code in [3,True,65536,11,6,5]:reject(x,code)
    for j in [0,len(x)-1,64,68,64+8160*16,68+8160*16,68+16319*16]:
        y=x[:];y[j]^=1;reject(y,7)
    y=x[:];y[72+8160*16:80+8160*16]=y[72:80];reject(y,7)
    y=x[:];y[64:80]=b'\xff'*16;reject(y,7)
    reject(x[:-1],7)
    return errors
if __name__=='__main__':
    if len(sys.argv)>1:
        q=derive(sys.argv[1]);verify(q)
        if '--write' in sys.argv:
            with FILE.open('xb')as f:f.write(encode(q)+b'\n')
        need(q==read(FILE),'frozen')
    verify(read(FILE));need(fixtures()==16,'negative tests')
    print('Six host images, 10 synthetic buffers and 16 negative tests. No device samples.')

