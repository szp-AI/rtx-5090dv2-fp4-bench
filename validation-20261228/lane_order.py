"""Paired reordering study on 32 offline-compiled q0 programs."""
from pathlib import Path
import base64,sys,re
from collections import Counter
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import lane_build as lb,lane_host,column_marks
import basis,six_study as st
from stream_protocol import need,read,sha,encode,OPS,WORDS
FILE=HERE/'lane_order.json'
FLAG=1<<123
def reverse_bit(bits):
    return ''.join('1' if v=='0' else '0' for v in bits)
def adjacent(size,bits):
    return [i for i in range(3) if (size==4 or i!=1) and bits[i]==bits[i+1]]
def at(size,i):
    return i%4 if size==4 else 2*((i%16)//8)+(i%2)
def mark(size,bits,j):
    return j>=32 and (j%4!=3 if size==4 else j%2==0) and at(size,j)in adjacent(size,bits)
def facts(obs):
    return [[int(k),int(v)]for k,v in sorted(obs.items())]
def one(key,t):
    size=int(key[0]);bits=key[2:]
    src,r,raw,txt=t
    need(src==lb.unit(lb.design()[key]) and sha(src.encode('ascii'))==r['source'],'source')
    data=base64.b64decode(raw,validate=True)
    code,v=st.listing(data,txt,r)
    need(len(code)==8576 and r['stats']==[109,0,0,0] and len(r['loops'])==1,'code shape')
    lp=r['loops'][0]
    need([lp[x]for x in ('start','end','count','mma','pads','other')]==[2176,6336,261,256,2,3],'one loop')
    need([sum(t.startswith(h)for t in v)for h in ('LDG','STG',st.MMA)]==[13,64,288],'load/store counts')
    need(not any(t.startswith(('LDL','STL'))for t in v),'local memory')
    body=v[136:397]
    need(body[-1]=='@P1 BRA 0x880' and [i for i,t in enumerate(body)if not t.startswith(st.MMA)]==
         [1,2,258,259,260],'loop placement')
    mma=[t for t in body if t.startswith(st.MMA+' ')]
    flow=basis.flow(body,4)
    need(flow['chains']==flow['names']==16 and flow['shift']==0,'fixed accumulator registers')
    ops=[tuple(map(int,re.findall(r'\bR(\d+)\b',t)))for t in mma]
    need(sum(x[1]==y[1] for x,y in zip(ops,ops[1:]+ops[:1]))==24,'neighbor A')
    need(sum('.reuse' in t.split(', ')[5]for t in mma)==254,'scale flags')
    labels={}
    for i,op in enumerate(ops):
        labels.setdefault(op[0],[]).append(i)
    distances={}
    for d,pos in labels.items():
        need(len(pos)==16,'number of rounds')
        distances[d]=tuple(pos)
    hot=code[2176:6352]
    outside=code[:2176]+code[6352:]
    words=[int.from_bytes(hot[i:i+16],'little')for i in range(0,len(hot),16)]
    marks=[];collected=[];j=0
    for i,t in enumerate(body):
        if not t.startswith(st.MMA):
            collected.append((words[i],t));continue
        hint='.reuse' in t.split(', ')[2]
        need(bool(words[i]&FLAG)==hint==mark(size,bits,j)==(ops[j][2]==ops[(j+1)%256][2]),'B annotation')
        if hint:marks.append(i)
        collected.append((words[i]&~FLAG,t.replace('.reuse','').split(', ')[2]))
        j+=1
    need(len(marks)==56*len(adjacent(size,bits)),'run size')
    info={x:r[x]for x in ['image','text','source','ptx']}
    info.update(hints=len(marks),main=sha(hot),spacing=flow['actual'])
    return info,outside,words,collected,distances
def family(size,records):
    normal=None;dest=None;cases=[];seen=set()
    for n in range(8):
        bits=format(n,'04b')
        x,y=(records[str(size)+'_'+b] for b in (bits,reverse_bit(bits)))
        need(x[0]['hints']==y[0]['hints'],'matching treatment')
        common=[sorted([a,b]) for a,b in zip(x[3],y[3])]
        lists=sorted((d,sorted((x[4][d],y[4][d]))) for d in x[4])
        if normal is None:normal=common;dest=lists
        need(normal==common and dest==lists,'complement did not balance every offset or chain')
        cases.append([bits,x[0]['hints']])
    # Check which of the four row choices each non-hint instruction word depends on.
    vary=Counter()
    for i in range(261):
        words=[records[f'{size}_{m:04b}'][2][i]for m in range(16)]
        def influences(data):
            return tuple(j for j in range(4)if any(data[u]!=data[u^(8>>j)] for u in range(16)))
        changed=influences([w&~FLAG for w in words]);label=influences([w&FLAG for w in words])
        need(len(changed)<=1 and (not label or len(changed)==1 and label==(changed[0],changed[0]+1)),
             'instruction dependence')
        vary[changed,label]+=1
    null=vary[(),()]
    per_row=[sum(t for (h,l),t in vary.items()if h==(r,))for r in range(4)]
    interactions=[sum(t for (h,l),t in vary.items()if l==(r,r+1))for r in range(3)]
    need(null==35 and per_row==[56,56,56,58] and interactions==[56,56 if size==4 else 0,56],'isolation')
    return dict(pairs=cases,identical=null,one_row=per_row,neighbors=interactions,
                # Digest of the canonical unordered pair of entire body words at each offset.
                balanced=sha(b''.join(v[0].to_bytes(16,'little')for pair in normal for v in pair)),
                destinations=sha(encode(lists)))
def summary(cache,receipt):
    need(set(cache)==set(lb.design()),'all programs')
    out={k:one(k,cache[k])for k in sorted(cache)}
    common={x[1]for x in out.values()}
    need(len(common)==1,'outside instructions changed')
    sets={str(k):family(k,out)for k in (2,4)}
    return dict(version=1,programs={k:t[0]for k,t in out.items()},families=sets,
                main_bytes=4176,outside_bytes=4400,outside=sha(common.pop()),registers=109,
                words=WORDS,ops=OPS,host=lane_host.check(receipt),marks=sha(encode(column_marks.verify(
                read(column_marks.FILE)))),device_runs=0,qualified=None)
def verify(q):
    need(q['version']==1 and q['registers']==109 and q['main_bytes']==4176 and q['outside_bytes']==4400 and
         q['words']==WORDS and q['ops']==OPS==510*4*16*65536*32768 and q['device_runs']==0 and
         q['qualified']is None,'scope')
    need(q['host']==lane_host.check(lane_host.expected())and
         q['marks']==sha(encode(column_marks.verify(read(column_marks.FILE)))),'model')
    rows=q['programs'];need(set(rows)==set(lb.design()),'labels')
    for f in ('source','image','main','text'):
        need(len({v[f] for v in rows.values()})==32,'distinct '+f)
    for k,src in lb.programs().items():
        size=int(k[0]);f=rows[k]
        need(sha(src.encode('ascii'))==f['source'] and f['hints']==56*len(adjacent(size,k[2:])),'source order')
        need(sum(n for g,n in f['spacing'])==256 and sum(g*n for g,n in f['spacing'])==4096,'chains')
    for s0 in ('2','4'):
        a=q['families'][s0];tot=None
        need(a['identical']==35 and a['one_row']==[56,56,56,58]and
             a['neighbors']==[56,56 if s0=='4' else 0,56],'counts')
        need([x for x,n in a['pairs']]==[format(j,'04b')for j in range(8)],'pairs')
        for x,n in a['pairs']:
            r,y=[rows[s0+'_'+k]for k in (x,reverse_bit(x))]
            need(r['hints']==y['hints']==n,'paired labels')
            h=Counter(dict(r['spacing']))+Counter(dict(y['spacing']))
            if tot is None:tot=h
            need(tot==h and min(h)==(12 if s0=='2'else 6),'paired distances')
    return q
if __name__=='__main__':
    q=verify(read(FILE))
    if len(sys.argv)>1:
        raw=summary(read(Path(sys.argv[1])),Path(sys.argv[2]).read_text('ascii'))
        need(encode(raw)==encode(q),'offline records')
    print('32 programs and 16 complementary pairs. Host record only.')
