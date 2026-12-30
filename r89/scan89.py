"""Compare emitted instructions as read-only data. No GPU calls."""
from pathlib import Path
from struct import unpack_from
import sys,re,json,gzip
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parent))
import scale89 as a
from scale89 import need,sha,enc,HERE,LABELS
def section(b):
    need(b[:6]==b'\x7fELF\x02\x01','little-endian ELF64')
    pos=unpack_from('<Q',b,40)[0]
    stride,n,table=unpack_from('<HHH',b,58)
    need(stride==64 and 0<table<n<512 and pos+n*stride<=len(b),'table')
    def get(k):
        q=pos+stride*k
        x,y=unpack_from('<QQ',b,q+24)
        return b[x:x+y]
    strings=get(table)
    items={}
    for i in range(n):
        q=pos+stride*i
        j=unpack_from('<I',b,q)[0]
        need(j<len(strings),'index')
        name=strings[j:strings.index(0,j)].decode('ascii')
        if name.startswith('.text.'):
            need(name not in items,'duplicate code name')
            items[name]=get(i)
    need(set(items)=={'.text.orbit'},'one function')
    return items['.text.orbit']
def registers(x):
    return [int(q) for q in re.findall(r'\bR(\d+)',x)]
def chain(body,g,reg):
    atoms=[];inputs=set();written=set();stores=set()
    start=g['start']//16;finish=g['end']//16
    for j,op in enumerate(body[start:finish+1]):
        q=registers(op)
        if op.startswith('OMMA.'):
            need(len(q)==6,'matrix registers')
            d,u,v,c,m,s=q
            need(all(r%4==0 and 0<=r<=reg-4 for r in [d,u,v,c]) and m+1<reg and s<reg,'operand range')
            inputs.update([u+i for i in range(4)]+[v+i for i in range(4)])
            written.update(range(d,d+4))
            atoms.append(q)
        elif op.startswith('MOV '):
            need(len(q)==2 and max(q)<reg,'copy')
            written.add(q[0]);atoms.append(q)
        else:
            bare=op.split()[0]
            if bare.startswith('IADD'):
                need(len(q)==2 and q[0]==q[1],'increment')
                stores.add(q[0])
            else:need(bare in ('@!UPT','UIADD3','UISETP.NE.U32.AND','ISETP.NE.U32.AND','@P0','BRA.U','@!P0'),'control '+bare)
            atoms.append([])
    need(len(inputs)==32 and not inputs&written and not stores&(inputs|written),'interference')
    positions={};initial={};last={};meta={};sf=set();renamed=0
    state=list(range(reg))
    for turn in range(2):
        loc=0
        for j,op in enumerate(atoms):
            if len(op)==2:state[op[0]]=state[op[1]]
            if len(op)!=6:continue
            d,u,v,c,m,s=op
            if d!=c and turn==0:renamed+=1
            key=(u,v);k=last.get(key,0)
            if k:
                need(state[c:c+4]==[(key,k,lane) for lane in range(4)],'incomplete chain')
            else:
                need(turn==0 and state[c:c+4]==list(range(c,c+4)),'incoming words')
                initial[key]=c;positions[key]=[]
            need(type(state[m]) is type(state[s]) is int and state[m+1]==state[s],'scales')
            sf.add(state[s]);need(meta.setdefault(u,state[m])==state[m],'metadata changes')
            last[key]=k+1;state[d:d+4]=[(key,k+1,lane) for lane in range(4)]
            if turn==0:positions[key].append(loc)
            loc+=1
        need(loc==g['mma'] and len(last)==16 and set(last.values())=={(turn+1)*(loc//16)},'chains')
        for key,c in initial.items():
            need(state[c:c+4]==[(key,last[key],lane) for lane in range(4)],'loop continuity')
    y={q for q,_ in initial};x={q for _,q in initial}
    live={v+j for v in initial.values() for j in range(4)}
    need(len(y)==len(x)==len(set(meta.values()))==4 and len(sf)==1 and len(live)==64,'shape')
    need(len(live|sf|set(meta.values())|inputs)==101,'overlap')
    need(not stores&(sf|set(meta.values())),'increment')
    hist=Counter()
    for q in positions.values():hist.update(b-a for a,b in zip(q,q[1:]+[q[0]+loc]))
    need(sum(hist.values())==loc and sum(k*n for k,n in hist.items())==loc*16,'distances')
    return dict(renamed=renamed,scalar_chains=64,fragments=16,updates=loc//16,
        distances=sorted([k,v] for k,v in hist.items()),trace=sha(enc(atoms)))
def evidence(row,b,body):
    raw=section(b)
    need(len(raw)==16*len(body) and row['slots']==len(body),'executable length')
    ins=[raw[i:i+16] for i in range(0,len(raw),16)]
    subset=[k for k,line in enumerate(body) if line.startswith('OMMA.')]
    need(sha(enc(subset))==row['locations'],'locations')
    left=set(subset)
    outer=b''.join(v for k,v in enumerate(ins) if k not in left)
    row['section']=sha(raw)
    row['non_matrix']=sha(outer)
    row['chains']=[chain(body,g,row['reg']) for g in row['loops']]
    return row,ins,subset
def quartet(samples):
    out=[];values=[]
    for q,b,ops in samples:
        x,v,l=evidence(q,b,ops)
        out.append(x);values.append((v,l))
    need([q['label'] for q in out]==LABELS,'order')
    ref,loc=values[0]
    for q,(v,l) in zip(out,values,strict=True):
        need(len(v)==len(ref) and l==loc,'site movement')
        changed=[i for i,(x,y) in enumerate(zip(ref,v,strict=True)) if x!=y]
        need(changed==([] if q['label']=='base' else loc),'changed instruction sites')
        q['differences']=len(changed)
    return out
def run(folder):
    rows=[];gen=a.compile_set(folder,a.cases())
    for k in range(21):
        group=quartet([next(gen) for j in range(4)])
        rows.extend(group)
        print(len(rows),group[0]['opt'],group[0]['unroll'],group[0]['reg'],group[0]['sites'],flush=True)
    need(next(gen,None) is None,'additional programs')
    return rows
def main():
    need(len(sys.argv)==3 and sys.argv[1] in ('--create','--compare'),'command')
    raw=enc(run(Path(sys.argv[2])))
    f=HERE/'catalog89.json.gz'
    if sys.argv[1]=='--create':
        with f.open('xb') as w:w.write(gzip.compress(raw,mtime=0))
    need(gzip.decompress(f.read_bytes())==raw,'compiler results')
    print(sha(raw),len(raw))
if __name__=='__main__':main()
