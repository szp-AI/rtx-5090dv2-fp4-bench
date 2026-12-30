"""Record arithmetic register flow. Addresses are checked separately on the host."""
from pathlib import Path
import sys,re,json,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
import split99 as g
from split99 import need,sha,enc,HERE
OM='OMMA.SF.SP.168128.F32.E2M1.E2M1.E8.4X '
TWO=['LDC.64','IMAD.WIDE.U32','IADD.64']
ONE=['LOP3.LUT','LEA','LEA.HI.X','IADD','IMAD.SHL.U32','IMAD','SHF.L.U32',
     'LDC','SHF.R.U32.HI','S2R','LEA.HI','IADD3']
def controls(q):
    r,c,s,_,n,_=q['case']
    return ['@!UPT UIADD3 URZ, UPT, UPT, URZ, URZ, URZ',
       'UIADD3 UR4, UPT, UPT, UR4, '+hex(n//(r*c*s))+', URZ',
       'UISETP.NE.U32.AND UP0, UPT, UR4, '+hex(65536//s)+', UPT',
       'BRA.U UP0, '+hex(q['loop']['start'])]
def register(t):
    need(re.fullmatch(r'R\d+(?:\.reuse)?',t),'register field '+t)
    return int(t.split('.')[0][1:])
def body(q,v):
    if v in controls(q):return [controls(q).index(v)]
    if v.startswith(OM):
        need(v.endswith(', URZ, 0x0'),'qualifier')
        fs=v[len(OM):-len(', URZ, 0x0')].split(', ')
        need(len(fs)==6,'OMMA')
    else:
        need(v.startswith('MOV '),'unexpected loop op')
        fs=v[4:].split(', ')
        need(len(fs)==2,'copy')
    mask=sum((1<<i) for i,k in enumerate(fs) if k.endswith('.reuse'))
    return [*map(register,fs),mask]
def decode(q,row):
    if len(row)==1:
        need(0<=row[0]<4,'ctl')
        return controls(q)[row[0]]
    *fields,mask=row
    need(len(row) in [3,7] and mask<1<<len(fields) and not mask&1,'reuse field')
    phrase=', '.join('R'+str(k)+('.reuse' if mask&(1<<i) else '') for i,k in enumerate(fields))
    return ('MOV '+phrase if len(row)==3 else OM+phrase+', URZ, 0x0')
def epilogue(v):
    key,args=v.split(' ',1);x=args.split(', ')
    if key in ['LDCU.64','S2UR']:
        need(x[0].startswith('UR'),'uniform')
        return []
    if key=='STG.E':
        need(len(x)==2 and x[0].startswith('desc['),'store form')
        return [3,register(x[1])]
    if key=='FADD':
        need(len(x)==3,'three ports')
        return [2,*map(register,x)]
    target=register(x[0])
    if key=='MOV':
        need(len(x)==2,'MOV')
        if x[1] in ['RZ','0x4b800000','0x0']:return [0,target,1]
        return [1,target,register(x[1])]
    need(key in TWO+ONE,'unexpected epilogue '+key)
    return [0,target,1+int(key in TWO)]
def convert(q,asm):
    need(sha(enc(asm))==q['assembly'] and len(asm)==q['instructions'],'assembly')
    a,b=q['loop']['start']//16,q['loop']['end']//16
    pre=asm[:a];core=asm[a:b+1];after=asm[b+1:];after=after[:after.index('EXIT')]
    short=[t for t in pre if 'OMMA.' in t]
    need('UMOV UR4, URZ' in pre and all(OM in t for t in short),'initial counter and shape')
    trace=[[body(q,t) for t in core],[epilogue(t) for t in after]]
    need(sha(enc(core))==q['body'] and [decode(q,r) for r in trace[0]]==core,'loop bind')
    need(sum(OM in t for t in asm)==q['static_mma']==q['loop']['mma']+len(short),'all matrix operations')
    return trace
def harvest(marked,records,disassembly):
    need(len(records)==len(disassembly)==len(g.cases()),'cases')
    out=[]
    for case,q,ops in zip(g.cases(),records,disassembly):
        need(q['case']==case and sha(g.source(case,marked).encode('ascii'))==q['unit_sha256'],'program')
        out.append(convert(q,ops))
    return out
def check(folder,marked):
    parsed,_,assembly=g.build(folder,g.cases(),marked)
    traces=harvest(marked,parsed,assembly)
    label='tagged' if marked else 'base'
    need(enc(parsed)+b'\n'==(HERE/(label+'99.json')).read_bytes(),'compile')
    need(enc(traces)==gzip.decompress((HERE/(label+'-flow99.json.gz')).read_bytes()),'arithmetic')
    print(label,len(traces),'regenerated')
if __name__=='__main__':
    need(len(sys.argv)==3 and sys.argv[1] in ['base','tagged'],'base/tagged compiler-folder')
    check(Path(sys.argv[2]),sys.argv[1]=='tagged')
