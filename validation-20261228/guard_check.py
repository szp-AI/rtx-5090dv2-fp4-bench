"""Replay short paths in compiled Blackwell FP4 probes. Does not run a kernel."""
from pathlib import Path
import sys,base64,re,gzip
from collections import Counter
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
import guard_build as build,six_study as st
from stream_protocol import need,sha,read,encode
F=ROOT/'guard.json.gz'
OLD=ROOT/'placement_image.json'
ARG=re.compile(r'R(\d+), R(\d+), R(\d+), R(Z|\d+), R(\d+), R(\d+), URZ, 0x0')
ALU='IADD IADD.64 IMAD IMAD.SHL.U32 IMAD.WIDE.U32 LDC LDC.64 LEA LEA.HI LEA.HI.X LOP3.LUT MOV S2R SHF.R.U32.HI'.split()
def writes(text):
    if text.startswith(('LDCU.64 ','ULOP3.LUT ','UMOV ','USHF.L.U32 ','PLOP3.LUT ')):return []
    if re.match(r'LOP3\.LUT P\d+, ',text):text=re.sub(r'^LOP3\.LUT P\d+, ','LOP3.LUT ',text)
    t=text.split(' ')
    need(t[0]in ALU and t[1].startswith('R') and t[1].endswith(','),'epilogue opcode '+text)
    if t[1]=='RZ,':return []
    i=int(t[1][1:-1])
    return range(i,i+(2 if t[0].endswith('.64') or 'WIDE' in t[0] else 1))
def flow(v):
    # Tokens represent one scalar value per component of a four-register fragment.
    loads=v['loads']
    expect={2:'ma',3:'scale',36:'mb',4:'b0',8:'b1',12:'a0',16:'a1'}
    need(sorted(loads)==sorted(expect),'origin set')
    regs={}
    for r in loads:
        for h in range(4 if r in (4,8,12,16)else 1):regs[r+h]=(expect[r],h)
    def get(i):
        need(i in regs,'missing register')
        return regs[i]
    def fragment(i,names):
        name=get(i)[0]
        need(name in names and all(get(i+h)==(name,h)for h in range(4)),'unmodified operand')
        return int(name[-1])
    matrix=[];moves=[];results=[]
    for k,text in enumerate(v['short']):
        z=text.replace('.reuse','')
        if z==st.PAD:continue
        m=re.fullmatch(r'MOV R(\d+), R(\d+)',z)
        if m:
            d,s=map(int,m.groups())
            regs[d]=get(s);moves.append([k,d,s]);continue
        need(z.startswith(st.MMA+' '),'unexpected short-path operation')
        m=ARG.fullmatch(z[len(st.MMA)+1:]);need(m,'OMMA form')
        d,a,b,c,aux,s=m.groups()
        d,a,b,aux,s=map(int,[d,a,b,aux,s])
        row=fragment(a,('a0','a1'));col=fragment(b,('b0','b1'))
        cell=2*row+col
        need(d%4==0 and get(aux)==(('ma','mb')[row],0) and
             get(aux+1)==get(s)==('scale',0),'metadata and scaling operands')
        step=len(matrix)
        matrix.append([k,d,cell,-1 if c=='Z'else int(c)])
        incoming=[]
        for h in range(4):
            x=[]if c=='Z'else get(int(c)+h)
            need(type(x)==list and all(t[0]==cell and t[1]==h for t in x),'component chain')
            incoming.append(x+[(cell,h,step)])
        for h,x in enumerate(incoming):regs[d+h]=x
    # Keep the data operand of each scalar store. Address arithmetic separately
    # kills every register it can affect. No destination addresses inferred.
    for text in v['post']:
        m=re.fullmatch(r'STG\.E desc\[UR\d+\]\[R\d+\.64(?:\+0x[0-9a-f]+)?\], R(\d+)',text)
        if not m:
            for i in writes(text):regs.pop(i,None)
            continue
        r=int(m[1]);path=get(r)
        need(type(path)==list and len(path)==2,'two contributions to every result')
        x,y=path
        need(x[:2]==y[:2] and x[2]<y[2],'producer order')
        results.append([x[0],x[1],r,x[2],y[2]])
    results.sort()
    need([4*r[0]+r[1]for r in results]==list(range(16)),'all components')
    take=[0]*len(matrix)
    for _,h,r,a,b in results:
        for j in (a,b):
            need(not take[j]&(1<<h),'duplicate contribution')
            take[j]|=1<<h
    need(sum(t.bit_count()for t in take)==32,'useful contributions')
    return dict(matrix=matrix,moves=moves,provenance=results,used=take)
def extract(name,row,base):
    unit,r,raw,listing=row
    need(build.turn(base,name)==unit and r['source']==sha(unit.encode('ascii')),'unit')
    entry='orbit'if name=='original'else'trace_orbit'
    need(r['entry']==entry,'function')
    c,v=st.listing(base64.b64decode(raw,validate=True),listing,r,entry)
    a=r['loop']['start']//16;b=r['loop']['end']//16+1
    need(16*a==r['loop']['start'] and 16*(b-1)==r['loop']['end'] and v[b-1]=='BRA.U UP0, '+hex(a*16),'long jump')
    fp=[j for j,z in enumerate(v)if z.startswith(st.MMA+' ')]
    need(sum(a<=j<b for j in fp)==256 and max(fp)<b,'loop')
    # Conditional branch skips the short body. The unconditional jump joins
    # the common sequence immediately after the loop.
    branch=max(i for i,z in enumerate(v[:fp[0]])if ' BRA 'in z)
    end=next(i for i,z in enumerate(v)if z.startswith('BRA '))
    need(v[branch]in ('@P0 BRA '+hex(16*(end+1)),'@P1 BRA '+hex(16*(end+1))) and
         fp[0]<end<a and v[end]=='BRA '+hex(16*b),'short jump')
    last=max(i for i,z in enumerate(v)if z.startswith('STG.E '))
    starts=lambda op:[j for j,z in enumerate(v)if z.startswith(op)]
    sm=[j for j,z in enumerate(v)if z.endswith(', SR_VIRTUALSMID')]
    clk=[j for j,z in enumerate(v)if z.endswith(', SR_GLOBALTIMERLO')]
    stamps=[list(r) for r in zip(sm,clk,starts('STG.E.128 '),strict=True)]
    need(all(i<j<k and (k<fp[0] or i>last)for i,j,k in stamps),'marker order')
    need(len(stamps)==(0 if name=='original'else 2) and len(starts('STG.E '))==16,'output stores')
    loads=[]
    for i in starts('LDG.'):
        z=v[i]
        m=re.fullmatch(r'LDG\.E(\.128)?\.CONSTANT R(\d+), desc\[UR\d+\]\[R(\d+)\.64(?:\+(0x[0-9a-f]+))?\]',z)
        need(i<branch and m,'global loads')
        reg,addr=int(m[2]),int(m[3]);off=int(m[4]or'0',0)
        need(bool(m[1])==(reg in [4,8,12,16]) and off=={3:32,36:4,8:512,16:512}.get(reg,0),'input displacement')
        loads.append([reg,addr])
    ptr=dict(loads)
    need(ptr[4]==ptr[8] and ptr[12]==ptr[16] and ptr[2]==ptr[36],'paired bases')
    short=v[branch+1:end]
    need(len(fp)==256+sum(z.startswith(st.MMA+' ')for z in short),'full split')
    proof=dict(loads=sorted(ptr),begin=branch+1,short=short,bytes=c[(branch+1)*16:end*16].hex(),
               post=v[b:last+1],stamps=stamps)
    return dict(**{k:r[k]for k in ('image','source','ptx','text','stats')},pc=a*16,loop=sha(c[a*16:b*16]),
        length=b-a,local=[sum(z.startswith(op)for z in v[a:b]) for op in ('LDL','STL')],
        part=proof,check=flow(proof))

def rebuild(path):
    q=read(Path(path));need(set(q)==set(build.NAMES),'factorial matrix')
    rows={k:extract(k,v,q['original'][0])for k,v in q.items()}
    return dict(format='guard-1',images=rows,gpu_runs=0,qualified=None)

def conditions():
    # Every state of the mode and the lane is represented independently of the generation.
    pairs=0
    for mode in range(4):
        for lane in range(32):
            for bit in (1,2):
                p=bool(mode&bit);q=lane==0
                need((p and q)==(q and p),'guard')
                pairs+=int(p and q)
    need(pairs==4,'one marker per enabled side')
    for slot in range(16320):
        need(0<=slot<65536 and (slot&0xffff0000)==0,'disjoint bits')
    # The tag and location use disjoint halves of an unsigned 32-bit word.
    for tag in range(4,65536):
        need((tag<<16)&65535==0 and (tag<<16)<=0xffff0000,'tag extent')
    return pairs
def verify(q):
    need(q['format']=='guard-1' and q['gpu_runs']==0 and q['qualified']is None,'no timings')
    conditions()
    rows=q['images'];previous=read(OLD)['images']
    need(set(rows)==set(build.NAMES),'coverage')
    base=rows['original']
    for k,x in rows.items():
        orig=k=='original'
        kind,flag=('original',-1)if orig else k.split('_');flag=int(flag)
        first=bool(flag&1);spill=not first and kind!='both'
        if orig or flag==0:
            need(all(x[z]==previous[kind][z]for z in ('image','source','ptx','text','loop','stats','local','length')),'earlier image')
        need(x['stats']==([40,8,24,24] if spill else [40,0,0,0]),'resources')
        need(x['local']==([6,3] if spill else [0,0]) and x['length']==(314 if spill else 263),'local operations')
        need(x['loop']==previous['or'if spill else 'original']['loop'],'loop bytes')
        p=x['part'];f=flow(p);need(f==x['check'] and len(p['stamps'])==(0 if orig else 2),'short graph')
        need(len(p['bytes'])==32*len(p['short']),'short bytes')
        if first:
            need(f==base['check'] and p['short']==base['part']['short'] and f['used']==[15]*8,'reference data flow')
            if not orig:
                a=bytes.fromhex(p['bytes']);b=bytes.fromhex(base['part']['bytes'])
                need([i for i,(u,v)in enumerate(zip(a,b,strict=True))if u!=v]==[30,31,46,62,63],'different encodings')
        else:
            masks=[1,14]+[15]*7 if kind=='both'else [1]+[15]*4+[14]+[15]*3
            need(f['used']==masks,'duplicated first contribution')
            a=f['matrix'][0];b=f['matrix'][masks.index(14)]
            need(a[2:]==b[2:]==[1,-1] and a[1]!=b[1] and
                any(r[1:]==[b[1],a[1]]for r in f['moves']),'split result')
    for kind in ['both','or','xor']:
        a,b,c,d=[rows[kind+'_'+str(i)] for i in range(4)]
        need(a['image']==c['image']!=b['image']==d['image'],'order interaction')
        need(a['ptx']==c['ptx'] and b['ptx']!=d['ptx'],'intermediate forms')
    need(len({v['image']for v in rows.values()})==7 and len({v['ptx'] for v in rows.values()})==10,'distinct units')
    need(len({v['source']for v in rows.values()})==13 and
        rows['both_3']['source']==sha((ROOT/'guard_trace.cu').read_text('ascii').encode('ascii')),'source')
if __name__=='__main__':
    data=rebuild(sys.argv[1]) if len(sys.argv)>1 else read(F)
    verify(data)
    if '--write'in sys.argv:
        with F.open('xb') as f:f.write(gzip.compress(encode(data),mtime=0))
    need(read(F)==data,'frozen table')
    print('Thirteen images. All 208 output operands have two contributions. No device time.')
