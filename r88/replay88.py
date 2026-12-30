"""Bounded-memory CPU replay of archived sparse FP4 input and result receipts."""
from pathlib import Path
from time import perf_counter
from hashlib import sha256
import os,sys,json,argparse,ctypes as c,random
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
import bind88 as b
from bind88 import p,need,enc,sha,pinned,MASKS,MODES,WORDS,SIZE_IN,M
P=c.c_void_p
U=c.c_uint32
def weights(seed):
    rng=random.Random(seed)
    out=[]
    for _ in range(2):
        v=rng.choices([-2,-1,1,2],k=64)
        if sum(abs(x)==2 for x in v)%2==0:v[-1]=1 if abs(v[-1])==2 else -2
        out+=v
    return (c.c_int32*128)(*out)
def load(path,digest,api):
    f=path.resolve(strict=True)
    need(len(digest)==64 and f.suffix.lower() in ('.dll','.so'),'library')
    pinned(f,digest)
    lib=c.CDLL(str(f))
    for name,args in api:
        fn=getattr(lib,name);fn.argtypes=args;fn.restype=c.c_int
    return lib
class Reader:
    def __init__(self,args):
        import numpy as np
        from numpy._core._multiarray_umath import __cpu_features__ as caps
        need(all(caps[k] for k in ('BMI2','POPCNT','AVX512F','AVX512VNNI','AVX512VPOPCNTDQ')),'CPU support')
        self.np=np
        self.host=load(args.host,args.encoder_sha,[('table_bytes',[]),('prepare',[P,U,P]),
           ('encode',[P,U,P]),('reference',[P,U,P])])
        self.decode=load(args.lane,args.decoder_sha,[('decode88',[P,P,U,U,P,P])])
        length=self.host.table_bytes();need(10000<length<200000,'table')
        self.tables=[]
        for plan in p.PLANS:
            table=c.create_string_buffer(length)
            w=weights(plan['seed'])
            need(self.host.prepare(table,plan['nonce'],w)==1,'table')
            self.tables.append(table)
        self.wire=np.empty(SIZE_IN,'u1')
        self.actual=np.empty(WORDS,'<u4')
        self.ref=np.empty(WORDS,'<u4')
        self.counts=np.empty(16,'<u8')
        self.x=memoryview(self.wire).cast('B').toreadonly()
        self.y=memoryview(self.actual).cast('B').toreadonly()
        self.m=self.wire[-9*4*M:].view('<u4').reshape(M,9)
    def setup(self,side,i):
        need(0<=side<=1 and 0<=i<86080,'source')
        need(self.host.encode(self.tables[side],i,self.wire.ctypes.data)==1,'input')
        need(self.host.reference(self.tables[side],i,self.ref.ctypes.data)==1,'output')
    def run(self,mode=1,count=M):
        need(mode in (0,1) and 1<=count<=M,'operation')
        return self.decode.decode88(self.wire.ctypes.data,self.m.ctypes.data,count,mode,
            self.actual.ctypes.data,self.counts.ctypes.data)
    def multiply(self):
        self.actual.fill(0x7fc00101)
        need(self.run()==0,'decode')
        need(self.np.array_equal(self.actual,self.ref),'words')
        need(self.counts.tolist()==[M*128*16//6 if k in MASKS else 0 for k in range(16)],'descriptor coverage')
    def cross(self):
        self.actual.fill(0x7fc00101)
        need(self.run(0)==0 and self.np.array_equal(self.actual,self.ref),'scalar')
    def faults(self):
        self.setup(0,4096)
        cases=[]
        for r in (0,7,8,15,16,63,64,127):
            base=16*4*(r%8)+512*(r//16)+4*((r//8)%2)
            for plane in (0,1,2):
                for mask in ([1,8,128] if not plane else [1,2,4,32,64,128]):
                    cases.append((8192*plane+base,mask))
        for r in (0,7,8,31,32,63):
            base=4096+16*4*(r%8)+512*(r//8)
            for plane in (0,1,2):
                for mask in ([1,8,128] if not plane else [1,2,4,32,64,128]):
                    cases.append((8192*plane+base,mask))
        for x,mask in cases:
            self.wire[x]^=mask
            need(self.run(1,1)>0,'bad tile accepted')
            self.wire[x]^=mask
        start=len(cases)
        for j in range(9):
            for k in range(32):
                self.m[0,j]^=1<<k
                need(self.run(1,1)>0,'bad descriptor accepted')
                self.m[0,j]^=1<<k
                start+=1
        self.multiply()
        self.actual[-1]^=1;need(not self.np.array_equal(self.ref,self.actual),'damaged result')
        self.actual[-1]^=1
        return start+1
def single_page(reader,side,first,scalar=False):
    leaves=[];raw=sha256()
    for idx in range(first,first+16):
        reader.setup(side,idx)
        # Hash the regenerated input. The decoder is read-only on the wire.
        x=sha256(reader.x).digest()
        reader.multiply()
        y=sha256(reader.y).digest()
        raw.update(reader.y)
        if scalar:reader.cross()
        leaves.append((x,y))
    return b.packet(p.PLANS[side],first,leaves,raw.digest())
def smoke(r,segments):
    n=r.faults()
    t=perf_counter()
    count=0
    for mode in MODES:
        seq=b.positions(mode)
        for j in sorted(set([0,len(seq)//16-1]+([63,64] if mode=='pilot' else []))):
            side,i=seq[j*16]
            v=single_page(r,side,i,scalar=True)
            need(sha(v)==segments[mode]['pages'][j],'pilot page')
            count+=1
    print('CPU check, mutations',n,'groups',count,'scalar and vector words each',count*16*WORDS,
          'seconds',round(perf_counter()-t,3),flush=True)
    return dict(negative=n,full_groups=count,scalar_words=count*16*WORDS)
def replay(r,seq,mode,dest,tests,receipt):
    start=perf_counter()
    pages=receipt['pages']
    outpath=dest/(mode+'.json')
    need(not outpath.exists(),'new record required')
    record=sha256()
    tags=[0,0]
    with (dest/(mode+'.tsv')).open('x',encoding='ascii',newline='\n') as log:
        for j,stamp in enumerate(pages):
            side,first=seq[16*j]
            need(first%16==0 and seq[j*16:j*16+16]==[(side,first+k) for k in range(16)],'ordered group')
            raw=single_page(r,side,first)
            need(sha(raw)==stamp,'receipt '+str(j))
            record.update(raw);tags[side]+=16
            log.write('%d\t%d\t%d\t%s\n'%(j,side,first,stamp))
            if not j%64 or j+1==len(pages):
                print(mode,j+1,len(pages),'CPU elapsed',round(perf_counter()-start,2),flush=True)
                log.flush()
    info=b.proof(mode,receipt)
    need(record.hexdigest()==info['record'] and info['decks']==tags,'capture totals')
    result=dict(scope='cpu_replay',archive=b.R74,source=b.sources(),checks=tests,summary=info,device=False)
    with outpath.open('xb') as f:f.write(enc(result)+b'\n')
    print('Replay complete',mode,sha(outpath.read_bytes()),flush=True)
def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('host',type=Path)
    a.add_argument('lane',type=Path)
    a.add_argument('decoder_sha')
    a.add_argument('--encoder-sha',default=p.PLANS[0]['native_binary'])
    m=a.add_mutually_exclusive_group(required=True)
    m.add_argument('--test',action='store_true')
    m.add_argument('--all',type=Path,metavar='NEW_DIR')
    args=a.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode and sys.byteorder=='little' and c.sizeof(P)==8,'isolated LE64')
    if os.name=='nt':
        lib=c.WinDLL('kernel32.dll')
        need(lib.SetPriorityClass(P(-1),0x4000)==1,'priority')
    sources=b.sources()
    datasets=b.segments()
    reader=Reader(args)
    tests=smoke(reader,datasets)
    if args.test:return
    dest=args.all.resolve()
    need(not dest.exists() and dest.parent.is_dir(),'fresh folder')
    dest.mkdir()
    for mode in MODES:
        replay(reader,b.positions(mode),mode,dest,tests,datasets[mode])
        need(b.sources()==sources,'code changed')
if __name__=='__main__':main()
