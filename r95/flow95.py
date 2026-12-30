"""Trace every compiled K128 loop at register-level, including the back edge."""
from pathlib import Path
from collections import Counter,defaultdict
import json,gzip,re,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from layout95 import HERE,need,sha,enc,ARMS,piece
import factory95 as f
OM='OMMA.SF.SP.168128.F32.E2M1.E2M1.E8.4X '
PAD='@!UPT UIADD3 URZ, UPT, UPT, URZ, URZ, URZ'
def profiles(points):
    buckets=defaultdict(list)
    for p,i,j in points:buckets[p].append((i,j))
    out=[]
    for keys in buckets.values():
        a=Counter(k for k,v in keys);b=Counter(v for k,v in keys)
        rows=sorted(a.values(),reverse=True);cols=sorted(b.values(),reverse=True)
        need(len(keys)==len(set(keys)) and cols==[sum(n>k for n in rows) for k in range(max(rows))],'nested shape')
        out.append((rows,cols))
    return sorted(out)
def registers(text,n):
    parts=text.split(', ')
    need(all(re.fullmatch(r'R\d+(?:\.reuse)?',p) for p in parts),'operands')
    fields=[int(v[1:].split('.')[0]) for v in parts]
    need(max(fields)<n,'register count')
    return fields
def decode(body,loop,reg,u):
    need(0<reg<=255 and len(body)==loop['count'] and loop['start']%16==0 and
         (len(body)-1)*16==loop['end']-loop['start'],'length')
    ops=[];ctl=[];hints=[0]*6;dest=set()
    for s in body:
        if s.startswith(OM):
            need(s.endswith(', URZ, 0x0'),'selector')
            operands=s[len(OM):-10]
            slots=registers(operands,reg)
            d,a,b,c,m,sf=slots
            need(all(v%4==0 and v+3<reg for v in (a,b,c,d)) and m+1<reg,'width')
            for i,t in enumerate(operands.split(', ')):hints[i]+=t.endswith('.reuse')
            ops.append(slots);dest.add(d)
        elif s.startswith('MOV '):
            v=registers(s[4:],reg)
            need(len(v)==2,'copy')
            ops.append(v)
        else:
            ops.append([])
            if s!=PAD:ctl.append(s)
    need(body.count(PAD)==loop['pads'] and len(ctl)==4 and ctl.count('WARPSYNC.ALL')==1,'controls')
    ctl.remove('WARPSYNC.ALL')
    m=re.fullmatch(r'IADD R(\d+), R\1, '+hex(u),ctl[0])
    need(m is not None,'increment')
    counter=int(m[1])
    test=re.fullmatch(r'ISETP.NE.U32.AND P(\d+), PT, R'+m[1]+', 0x10000, PT',ctl[1])
    need(test and ctl[2]==body[-1]=='@P'+test[1]+' BRA '+hex(loop['start']),'loop bound')
    need(sorted(dest)==loop['destinations'] and sum(len(v)==6 for v in ops)==24*u==loop['mma'] and
        len(body)==loop['other']+loop['mma']+loop['pads'],'counts')
    need(counter<reg and all(counter not in v and (len(v)!=6 or (
        all(not a<=counter<a+4 for a in v[:4]) and v[4]+1!=counter)) for v in ops),'independent counter')
    return ops,hints
def analyze(body,loop,reg,u):
    code,hints=decode(body,loop,reg,u)
    state=list(range(reg));counts=Counter()
    seq=[];positions=defaultdict(list);slots=defaultdict(list)
    entry={};left={};right={}
    for trip in range(2):
        for j,v in enumerate(code):
            if len(v)==2:state[v[0]]=state[v[1]]
            if len(v)!=6:continue
            dst,a,b,c,meta,scale=v
            x=tuple(state[a:a+4]);y=tuple(state[b:b+4])
            m,s=state[meta],state[scale]
            need(all(type(t) is int for t in (*x,*y,m,s)) and state[meta+1]==s,'input lifetime')
            need(left.setdefault(x,(m,s))==(m,s) and right.setdefault(y,s)==s,'input pairing')
            key=(s,x,y)
            if key not in entry:
                need(not trip and all(type(t) is int for t in state[c:c+4]),'initial chain')
                entry[key]=tuple(state[c:c+4])
            else:
                need(state[c:c+4]==[(key,counts[key],i) for i in range(4)],'accumulator read')
            if not trip:
                positions[key].append(len(seq));seq.append(key);slots[key].append(j)
            counts[key]+=1
            state[dst:dst+4]=[(key,counts[key],i) for i in range(4)]
        need(len(entry)==24 and set(counts.values())=={(trip+1)*u},'24 chains')
        for key,regs in entry.items():
            need([state[i] for i in regs]==[(key,counts[key],i) for i in range(4)],'back edge')
    sig=profiles(entry)
    sources=[t for v in [*left,*right,*entry.values()] for t in v]+[m for m,s in left.values()]+list(set(right.values()))
    need(len(sources)==len(set(sources)),'alias')
    def distances(q,n):
        return [b-a for xs in q.values() for a,b in zip(xs,xs[1:]+[xs[0]+n])]
    gaps=distances(positions,len(seq));span=distances(slots,len(code))
    need(len(gaps)==len(span)==24*u and sum(gaps)==24*len(seq) and sum(span)==24*len(code),'spacing')
    return dict(shape=sig,distinct_inputs=len(sources)-96,ops=len(seq),control=4,padding=loop['pads'],
         moves=sum(len(v)==2 for v in code),hints=hints,renames=sum(len(v)==6 and v[0]!=v[3] for v in code),
         short=sum(g<=4 for g in gaps),under8=sum(g<8 for g in gaps),gap=min(gaps),high=max(gaps),slots=min(span),
         deviation=sum((g-24)**2 for g in gaps),
         adjacent=[sum(a[i]==b[i] for a,b in zip(seq,seq[1:]+seq[:1])) for i in (1,2)])
def inputs():
    rows=json.loads((HERE/'build95.json').read_bytes())
    tr=json.loads(gzip.decompress((HERE/'traces95.json.gz').read_bytes()))
    need([r['case'] for r in rows]==f.params(),'catalog')
    need(set(tr)=={v for r in rows for v in r['loop_sha256']} and
         all(sha('\n'.join(v).encode('ascii'))==k for k,v in tr.items()),'traces')
    return rows,tr
def replay(row,tr):
    k,style,u,perm,level=row['case'];reg=row['registers']
    need(sha(f.source(row['case']).encode('ascii'))==row['unit_sha256'],'source hash')
    need(not(row['loads'] or row['stores'] or row['local'] or row['stack']) and reg*256<=65536,'registers')
    need(row['options']==['--gpu-architecture=sm_120a','--std=c++20','--ptxas-options=-v',
                         '--ptxas-options='+level,'-no-cache'],'options')
    observed=[analyze(tr[t],loop,reg,u) for t,loop in zip(row['loop_sha256'],row['loops'],strict=True)]
    wanted=[(profiles(shape),len(ws)) for ws,shape,_ in f.groups(k)]
    need(sorted(q['shape'] for q in observed)==sorted(s for s,n in wanted),'instruction shape')
    for v in observed:
        times=[n for s,n in wanted if v['shape']==s]
        need(len(times)==1,'unique mapping')
        v['warps']=times[0]
    need(sum(v['warps'] for v in observed)==8,'warp count')
    return observed
if __name__=='__main__':
    catalog,trace=inputs()
    for i,r in enumerate(catalog):
        try:out=replay(r,trace)
        except Exception:
            print('failed',i,r['case']);raise
    print('Checked',len(catalog),len(trace),'programs and loops')
