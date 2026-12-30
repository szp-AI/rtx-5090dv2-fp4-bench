"""Verify six-fragment loop and pre-loop identities without loading a GPU image."""
from pathlib import Path
import re,base64,sys,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
import six_build as sb,six_study as st,six_scale_build as build
from stream_protocol import need,sha,encode,read,OPS,WORDS
ROOT=Path(__file__).resolve().parent
FROZEN=ROOT/'six_scale.json.gz'

def identity(t,imm):
    # For an arbitrary x, its two copies have the same byte i.
    if t=='prmt':
        return 0<=imm<=65535 and all(((imm>>(4*i))&15) in (i,i+4) for i in range(4))
    if t=='xor':
        # Index 0 for three zeroes, 7 for three ones.
        return 0<=imm<=255 and imm&129==128
    raise ValueError(t)

def instructions(kind,m,ins):
    prologue=ins[:next(i for i,s in enumerate(ins) if s.startswith(st.MMA+' '))]
    rows=[]
    for i,s in enumerate(ins):
        if kind=='prmt' and s.startswith('PRMT '):
            match=re.fullmatch(r'PRMT R(\d+), R(\d+), (0x[0-9a-f]+), R\2',s)
        elif kind=='xor' and s.startswith('LOP3.LUT ') and '0x96,' in s:
            match=re.fullmatch(r'LOP3.LUT R(\d+), R(\d+), R\2, R\2, (0x[0-9a-f]+), !PT',s)
        else:continue
        need(match is not None and i<len(prologue),'identity precedes both branches')
        d,a,c=match.groups()
        need(d!=a and identity(kind,int(c,16)) and c==('0x7654' if kind=='prmt' else '0x96'),'equal bits')
        need(any(z.startswith('LDG.E.CONSTANT R'+a+', ') and z.endswith('+0x20]') for z in ins[:i]),'scale load')
        rows.append([i,int(d),int(a)])
    n=1 if m=='h' else 2
    need(len(rows)==(0 if kind=='mov' else n),'number of identity instructions')
    need(len({v for row in rows for v in row[1:]})==len(rows)*2,'distinct copies')
    wide=sum(z.startswith('LDG.E.128.') for z in ins)
    all_load=sum(z.startswith('LDG.') for z in ins)
    need(wide==7 and all_load==11+n and all_load==sum(z.startswith('LDG.') for z in prologue),'pre-loop loads')
    return [all_load,rows]

def source_check(src,key):
    # Remove only the expected identity definitions, then recover each A scale
    # and compare the complete CUDA source to the previously frozen unit.
    kind,m,o,u=key.split('_')
    for p in range(1 if m=='h' else 2):
        needle='    u dup%d; asm volatile("%s" : "=r"(dup%d) : "r"(s%d));\n'%(p,build.TRICKS[kind],p,p)
        need(src.count(needle)==1 and src.index(needle)<src.index('    if(n==1){'),'definition before both lengths')
        src=src.replace(needle,'')
        marker='m%d[1],dup%d,s%d);'%(p,p,p)
        need(src.count(marker)==(6 if p==0 else 3),'row and scale direction')
        src=src.replace(marker,'m%d[1],s%d,s%d);'%(p,p,p))
    return sha(src.encode('ascii'))

def inspect(data,k,cat,q,old):
    kind,stem=k.split('_',1)
    r,raw,tx=data
    src=build.transform(sb.source(q,**cat[k]),k)
    need(source_check(src,k)==old[stem][0],'original source')
    need(r['source']==sha(src.encode('ascii')),'actual transformed source')
    base=st.analyze(stem,cat[k],data,q,src)
    code,ins=st.listing(base64.b64decode(raw,validate=True),tx,r)
    ld,positions=instructions(kind,stem[0],ins)
    for i,d,_ in positions:
        code=code[:16*i]+bytes(16)+code[16*i+16:]
    return base+[ld,positions,sha(code)]

def groups(rows):
    stats=[]
    for m in 'hv':
        for n in [16,32,64]:
            group=[r for k,r in rows.items() if k.startswith('prmt_'+m+'_') and k.endswith('_'+str(n))]
            need(len(group)==90,'paired units')
            stats.append([m,n,len(group),len({z[2] for z in group}),len({z[13] for z in group}),
                          group[0][4],group[0][14],group[0][15][0][0]])
    return stats
def proof(rows,old):
    cat=build.plans()
    need(len(cat)==552 and set(rows)==set(cat),'complete catalog')
    variants=[]
    for t in ['prmt','xor','mov']:
        for m in 'hv':
            n=1 if m=='h' else 2
            a=[r for k,r in rows.items() if k.startswith(t+'_'+m+'_')]
            need(len(a)==(270 if t=='prmt' else 3),'groups')
            for k,r in rows.items():
                if not k.startswith(t+'_'+m+'_'):continue
                ref=old[k.split('_',1)[1]];u=cat[k]['u']
                need(len(r)==21 and all(re.fullmatch('[0-9a-f]{64}',r[j]) for j in [0,1,2,3,13,20]),'digest')
                need(r[4:8]==ref[4:8]==[60+2*n,0,0,0] and r[9:11]==[6*u,2] and r[12]==6,'resources')
                need(r[18]==11+n and len(r[19])==(0 if t=='mov' else n),'load and copy count')
                need(r[0]!=ref[0] and r[1]!=ref[1],'changed source and PTX')
                if t=='mov':
                    need(r[3:18]==ref[3:18] and r[20]==r[3],'mov coalescing')
                else:
                    need(r[11]==3 and r[14:16]==[0,[[6,6*u]]],'one full rotation')
                    need(r[13]!=ref[13] and ref[14]==n,'baseline')
                    if t=='xor':
                        p=rows[k.replace('xor_','prmt_')]
                        need(r[3]!=p[3] and r[4:]==p[4:],'only copy instruction slots change')
            variants.append([t,m,len(a),len({r[2] for r in a}),len({r[13] for r in a}),min(r[8] for r in a),max(r[8] for r in a)])
    totals=[sum(identity(t,i) for i in range(size)) for t,size in [('prmt',65536),('xor',256)]]
    need(totals==[16,64],'all selectors')
    return dict(format='six-scales-1',gpu_runs=0,passed=None,work=OPS,outputs=WORDS,
                base=sha(encode(old)),plan=sha(encode(cat)),columns=read(st.FROZEN)['columns']+
                ['loads_before_loop','identity_slots','masked_text'],details=rows,summary=variants,identities=totals,groups=groups(rows))

def generate(cache,release):
    old=read(st.FROZEN)['details']
    q=sb.bind(release)[1];cat=build.plans();keys=list(cat);rows={}
    for i in range(0,len(keys),12):
        z=read(cache/('batch-%03d.json.gz'%i))
        need(set(z)==set(keys[i:i+12]),'batch')
        for k,v in z.items():rows[k]=inspect(v,k,cat,q,old)
    return proof(rows,old)
def main():
    old=read(st.FROZEN)['details']
    for m in 'hv':
        key='prmt_'+m+'_012345_64'
        src=(ROOT/('six_scale_'+m+'.cu')).read_text('ascii')
        need(source_check(src,key)==old[key[5:]][0],'published source')
    if len(sys.argv)>1:
        result=generate(Path(sys.argv[1]),Path(sys.argv[2]))
        if '--write' in sys.argv:
            with FROZEN.open('xb') as f:f.write(gzip.compress(encode(result),mtime=0))
    else:result=proof(read(FROZEN)['details'],old)
    need(result==read(FROZEN),'record mismatch')
    for m in 'hv':
        need(result['details']['prmt_'+m+'_012345_64'][0]==sha((ROOT/('six_scale_'+m+'.cu')).read_text('ascii').encode('ascii')),'published identity')
    print('Verified',len(result['details']),'scale units. No device timings.')
if __name__=='__main__':main()
