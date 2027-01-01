"""A compact, lossless table of loop operands for public CPU checking."""
from pathlib import Path
import sys,json,gzip
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import warp12_code as model
from warp12_code import OM,PAD,gen,trace,parse,need,enc,digest,ext
DATA=HERE/'warp12_flow.json.gz'
def pack(s):
    if s==PAD:return [-1]
    if s.startswith('UIADD3 '):return [-2,int(s.split(', ')[4],16)]
    if s.startswith('UISETP.'):return [-3]
    if s.startswith('BRA.U '):return [-4,int(s.split(', ')[1],16)]
    if s.startswith('MOV '):
        a,b=s[4:].split(', ')
        return [-5,ext(a),ext(b.replace('.reuse','')),int('.reuse'in b)]
    regs,reuse=parse([s])
    need(regs[0][-2:]==['URZ','0x0'] and not any(reuse[6:]),'encoding')
    return [*map(ext,regs[0][:6]),sum(v<<j for j,v in enumerate(reuse))]
def unpack(v):
    if v==[-1]:return PAD
    if v[0]==-2:return f'UIADD3 UR4, UPT, UPT, UR4, {v[1]:#x}, URZ'
    if v==[-3]:return 'UISETP.NE.U32.AND UP0, UPT, UR4, 0x10000, UPT'
    if v[0]==-4:return f'BRA.U UP0, {v[1]:#x}'
    if v[0]==-5:return f'MOV R{v[1]}, R{v[2]}'+'.reuse'*v[3]
    need(len(v)==7 and 0<=v[6]<64,'fields')
    return OM+', '.join('R'+str(x)+'.reuse'*((v[6]>>j)&1)for j,x in enumerate(v[:6]))+', URZ, 0x0'
def extract(file):
    doc=model.listed()
    q,stamp=model.compiler.records(file)
    need(stamp==doc['cache'],'frozen images')
    out={}
    for k,(m,asm)in q.items():
        need(model.kernel(m,asm,gen.variants()[k])==doc['images'][k],'archived analysis')
        ops=model.lines(m,asm)
        out[k]=[]
        for r in m['loops']:
            seq=ops[r['start']//16:r['end']//16+1]
            v=list(map(pack,seq))
            need(list(map(unpack,v))==seq,'lossless')
            out[k].append(v)
    return enc(out)
def decode():
    raw=gzip.decompress(DATA.read_bytes());data=json.loads(raw)
    need(raw==enc(data) and set(data)==set(gen.variants()),'canonical operands')
    return data
def verify(data,negative=False):
    q=model.listed()
    stats=model.summary(q)
    checks=0
    for k,(kind,order,dup,u) in gen.variants().items():
        img=q['images'][k]
        for ops,(_,_,rect),ref in zip(data[k],gen.bands(kind),img['paths'],strict=True):
            seq=[unpack(r)for r in ops]
            need([pack(s)for s in seq]==ops and digest(enc(seq))==ref['body'],'exact body')
            mm,reuse=parse([s for s in seq if s.startswith(OM)])
            mv=[x[1]for x in ops if x[0]==-5]
            def run():return trace(mm,u,rect,mv,img['reg'])
            need(reuse==ref['reuse']and all(ref[key]==value for key,value in run().items()),'flow check')
            if negative:
                ix={}
                for i,r in enumerate(mm):ix.setdefault((r[1],r[2]),[]).append(i)
                for indices in ix.values():
                    for j in (indices[0],indices[-1]):
                        value=mm[j][3]
                        mm[j][3]=next(r[3]for r in mm if r[3]!=value)
                        try:run()
                        except ValueError as err:
                            need(str(err)=='accumulator source','consumer error')
                            checks+=1
                        else:raise ValueError('missed changed accumulator')
                        mm[j][3]=value
    need(not negative or checks==stats['loops']*24,'invalid chain tests')
    return checks
if __name__=='__main__':
    args=sys.argv[1:]
    if args[:1]==['--freeze']:
        raw=extract(Path(args[1]))
        with DATA.open('xb')as f:f.write(gzip.compress(raw,mtime=0))
    elif args[:1]==['--archive']:
        need(extract(Path(args[1]))==gzip.decompress(DATA.read_bytes()),'same disassembly')
    else:need(args in ([],['--tests']),'mode')
    q=decode()
    print('Verified loop table',digest(enc(q)),'bad sources rejected',verify(q,args==['--tests']))
