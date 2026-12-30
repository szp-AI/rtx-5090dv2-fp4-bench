"""Check distinct synthetic panels on the R40 and R66 input schedules."""
from pathlib import Path
from hashlib import sha256
from struct import unpack_from
import ctypes as c,sys,os,json,math
sys.path.insert(0,str(Path(__file__).resolve().parent))
import bind88 as b,replay88 as r
from bind88 import M,SIZE_IN,WORDS,p,enc,need,sha,HERE,MASKS,MODES
DOMAIN=2**26
COEFF=0x15739b1
SRC='dc976d13db1e333ba7ba6e00bd2673f94f360c93a80032ce00aca626dcc1207c'
FIELDS=[k for k in range(64) if k not in (0,1,2,3,4,5,8,16,32)]
PANELS=[0,1,2,3,4,5,504,505,506,507,508,509]
SAMPLE=[(0,2048),(0,3071),(1,58000),(1,59023),(0,4096),(0,63039)]
def spectra(w):
    return [sum(t if (i&j).bit_count()%2==0 else -t for i,t in enumerate(w)) for j in range(64)]
def sign(z,dom):
    x=((dom*2+3)*z+dom*153973)%DOMAIN
    y=((x^0x2345678)*0x183def1+dom)%DOMAIN
    bits=x+y*DOMAIN
    for j in range(3):bits+=(((x//(64**j))%64).bit_count()%2)<<(52+j)
    return [int(k==5) if k not in FIELDS else (bits>>FIELDS.index(k))&1 for k in range(64)]
def plan_info():
    b.pinned(b.ROOT/'r40/host.c',SRC)
    need(len(FIELDS)==55 and len(FIELDS[:26])==26 and 0 not in FIELDS,'reserved')
    need(all(math.gcd(q,DOMAIN)==1 for q in (COEFF,5,11)),'one-to-one affine maps')
    need(86080*M<DOMAIN and M%6==0,'panel coordinates')
    data=[];sigs=set();magnitudes=set()
    for deck,plan in enumerate(p.PLANS):
        need(plan['shots']==86080 and plan['native_source']==SRC,'encoder')
        ws=list(r.weights(plan['seed']))
        for half in (0,1):
            w=ws[64*half:64*(half+1)]
            s=spectra(w);need(len(s)==64 and all(v%2 for v in s),'nonzero')
            shifts={tuple(abs(s[u^i]) for u in range(64)) for i in range(64)}
            need(len(shifts)==64 and not sigs&shifts,'separable output')
            sigs.update(shifts)
            mag=tuple(map(abs,w));need(mag not in magnitudes,'separable physical B')
            magnitudes.add(mag)
            data.append(dict(deck=deck,half=half,weights=w,spectrum=s))
    all_jobs=[q for k in MODES for q in b.positions(k)]
    need(len(set(all_jobs))==len(all_jobs) and all(0<=i<86080 for k,i in all_jobs),'unambiguous input')
    return dict(groups=data,shifts=len(sigs),fields=FIELDS[:26],source=SRC,
        panels=len(all_jobs)*M,upper=86080*M,tag_domain=DOMAIN,distinct_inputs=True,
        distinct_outputs=True,independent_random_draws=False)
def theoretical(info,deck,i,m):
    z=((i*M+m)*COEFF+p.PLANS[deck]['nonce'])%DOMAIN
    q=(m+i)%6
    rows=[];magnitudes=[];out=[]
    for half in (0,1):
        desc=info['groups'][deck*2+half]
        row=sign(z,4+half)
        twist=(z>>(6*half))%64
        # chi_0 is zero and bit 0 of every sign vector is zero.
        rows+=sign(z,1+half)
        magnitudes+=[abs(x) for x in desc['weights']]
        out+=[desc['spectrum'][u^twist]*(-1 if row[u] else 1) for u in range(64)]
    key=[MASKS[q],MASKS[5-q]]
    return dict(mask=key,stored_signs=rows,absolute_B=magnitudes,first_column=out)
def observe(data,result,m):
    def word(j):return unpack_from('<I',data,m*24576+4*j)[0]
    flags=unpack_from('<9I',data,M*24576+36*m)
    need(flags[8]==0x7f7f7f7f,'scale')
    key=[flags[0]&15,flags[4]&15]
    rows=[];magnitudes=[];out=[]
    for g,sel in enumerate(key):
        need(sel in MASKS and flags[4*g:4*(g+1)]==(sel*0x11111111,)*4,'mask')
        for j in range(64):
            pos=512*g+4*((j//8)%4)+2*(j//32)
            x=(word(pos)>>(4*(j%8)))&15
            need(x in (1,9),'A')
            rows.append(x>>3)
        for k in range(16):
            block=word(1024+4*(k%4)+k//4)
            for pair in [sel&3,sel>>2]:
                for lane in (0,1):
                    x=(block>>(4*(2*pair+lane)))&7
                    need(x in (1,2),'B')
                    magnitudes.append(x)
    for i in range(128):
        v=unpack_from('<f',result,m*32768+i*256)[0]/16384.
        need(v==int(v) and v!=0,'C')
        out.append(int(v))
    return dict(mask=key,stored_signs=rows,absolute_B=magnitudes,first_column=out)
def sample(library,digest):
    info=plan_info()
    fn=r.load(library,digest,[('table_bytes',[]),('prepare',[r.P,r.U,r.P]),
              ('encode',[r.P,r.U,r.P]),('reference',[r.P,r.U,r.P])])
    x=c.create_string_buffer(SIZE_IN);y=c.create_string_buffer(4*WORDS)
    raw=[]
    for deck,i in SAMPLE:
        plan=p.PLANS[deck]
        n=fn.table_bytes();need(10000<n<200000,'library')
        table=c.create_string_buffer(n)
        need(fn.prepare(table,plan['nonce'],r.weights(plan['seed']))==1 and
             fn.encode(table,i,x)==1 and fn.reference(table,i,y)==1,'example')
        for m in PANELS:
            record=observe(x,y,m)
            need(record==theoretical(info,deck,i,m),'same physical data')
            raw.append(sha(enc(record)))
    need(len(raw)==len(set(raw))==72,'coverage')
    return dict(info=info,examples=raw,device=False)
def verify(doc):
    info=plan_info()
    expect=[sha(enc(theoretical(info,k,i,m))) for k,i in SAMPLE for m in PANELS]
    need(len(set(expect))==72 and enc(doc)==enc(dict(info=info,examples=expect,device=False)),'expected evidence')
    return info
if __name__=='__main__':
    path=HERE/'support88.json'
    if len(sys.argv)>1:
        need(len(sys.argv) in [3,4] and sys.argv[1] in ('--record','--compare'),'mode')
        lib=Path(sys.argv[2])
        from numpy._core._multiarray_umath import __cpu_features__ as caps
        need(all(caps[k] for k in ('BMI2','POPCNT','AVX512F','AVX512VPOPCNTDQ')),'machine')
        digest=p.PLANS[0]['native_binary'] if len(sys.argv)==3 else sys.argv[3]
        raw=enc(sample(lib,digest))+b'\n'
        if sys.argv[1]=='--record':
            with path.open('xb') as f:f.write(raw)
        need(path.read_bytes()==raw,'different example')
    v=verify(json.loads(path.read_bytes()))
    print('Distinct panels',v['panels'],'shifted signatures',v['shifts'],'examples',72,sha(path.read_bytes()))
