"""Inspect six-fragment SM120a images offline. The cache is never loaded as code."""
from pathlib import Path
from collections import Counter
import sys,re,json,struct,itertools,base64,gzip
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
import six_build as sb
from stream_protocol import sha,need,read,encode,OPS,WORDS
from image_scope import elf
FROZEN=ROOT/'six_study.json.gz'
PAD='@!UPT UIADD3 URZ, UPT, UPT, URZ, URZ, URZ'
MMA='OMMA.SF.SP.168128.F32.E2M1.E2M1.E8.4X'
COLUMNS='source ptx image text reg stack loads stores positions loop_mma loop_pads loop_other destinations loop_hash'.split()
def verify_addresses(m):
    hit=set();tot=0
    for w in range(32):
        six=sb.locations(m,w)
        need(len(six)==6 and len(set(six))==6,'six fragments')
        for p,i,j in six:
            need(0<=p<3 and 0<=i<8 and 0<=j<8,'panel scope')
            for l in range(32):
                for k in range(4):
                    r=i*16+l//4+(k//2)*8;c=j*8+2*(l%4)+k%2
                    address=p*8192+r*64+c
                    need(address not in hit and 0<=address<24576,'output coverage')
                    hit.add(address);tot+=1
    need(hit==set(range(24576)) and tot*170==WORDS,'every word')
    return [len(hit),len(hit)*170]
def listing(blob,txt,record,entry='orbit'):
    need(sha(blob)==record['image'],'image identity')
    pos,n=elf(blob,entry)['.text.'+entry];code=blob[pos:pos+n]
    need(sha(code)==record['text'] and re.findall(r'Function\s*:\s*(\w+)',txt)==[entry] and
         re.findall(r'\.target\s+(\w+)',txt)==['sm_120a'],'function')
    rx=r'/\*([0-9a-f]+)\*/\s*([^;/]+?)\s*;\s*/\* 0x([0-9a-f]{16}) \*/\s*/\* 0x([0-9a-f]{16}) \*/'
    inst=[]
    for p,v,x,y in re.findall(rx,txt):
        k=int(p,16)
        need(k==16*len(inst) and code[k:k+16]==struct.pack('<QQ',int(x,16),int(y,16)),'instruction match')
        inst.append(v.strip())
    need(n==16*len(inst),'full list')
    return code,inst
def operands(main):
    # Trace only the printed source operand for plain copies. No claim about
    # implicit register fields, actual forwarding or physical reuse.
    state=list(range(256))
    rounds=[]
    for _ in range(2):
        v=[]
        for op in main:
            if op.startswith('MOV '):
                a,b=re.fullmatch(r'MOV R(\d+), R(\d+)(?:\.reuse)?',op).groups()
                state[int(a)]=state[int(b)]
            if op.startswith(MMA+' '):
                raw=[int(t) for t in re.findall(r'\bR(\d+)\b',op)]
                need(len(raw)==6 and all(state[x]==x for x in raw[:4]),'copy outside control words')
                v.append(raw[:4]+[state[x] for x in raw[4:]])
        rounds.append(v)
    need(rounds[0]==rounds[1],'first pass and wrap differ')
    return rounds[0]
def properties(m,u,instructions,lo,hi):
    main=instructions[lo:hi+1];other=[s for s in main if not s.startswith(MMA+' ')]
    ops=operands(main)
    need(len(ops)==6*u and all(len(o)==6 and o[0]==o[3] for o in ops),'persistent accumulator')
    need(len(Counter(map(tuple,ops)))==6 and set(Counter(map(tuple,ops)).values())=={u},'operand assignment')
    for k,t in enumerate([6,3 if m=='h' else 4,4 if m=='h' else 3,6,3 if m=='h' else 4,2]):
        need(len({o[k] for o in ops})==t,'operand set')
    bases={v for o in ops for v in o[:3]}
    need(len(bases)==13 and all(v%4==0 for v in bases),'non-overlapping fragments')
    need(all(v//4*4 not in bases for o in ops for v in o[4:]),'control register')
    need(not any(re.search(r'\b(?:LD|ST)[A-Z.]',s) for s in main),'no movement through memory in loop')
    need(sum(s.startswith('STG.E ') for s in instructions)==24 and
         not any(re.search(r'\b(?:STL|LDL)\b',s) for s in instructions),'24 stores, no local memory')
    need(hi+1<len(instructions) and instructions[hi]=='BRA.U UP0, '+hex(lo*16),'loop target')
    need(sum(s.startswith(MMA+' ') for s in instructions)==6*u+12,'two-step check')
    need(instructions[:lo].count('UMOV UR4, URZ')==1 and
         'UIADD3 UR4, UPT, UPT, UR4, '+hex(u)+', URZ' in main and
         'UISETP.NE.U32.AND UP0, UPT, UR4, 0x10000, UPT' in main,'iteration count')
    loads=[s for s in instructions if s.startswith('LDG.')]
    need(len(loads)==(12 if m=='h' else 13) and sum(s.startswith('LDG.E.128.') for s in loads)==7,'panel loads')
    moves=sum(s.startswith('MOV ') for s in other)
    need(len(other)==3+other.count(PAD)+moves,'non-matrix count')
    dis=Counter()
    for reg in {o[0] for o in ops}:
        positions=[k for k,o in enumerate(ops) if o[0]==reg]
        need(len(positions)==u,'chain length')
        dis.update([b-a for a,b in zip(positions,positions[1:]+[positions[0]+len(ops)])])
    marks=[sum(op.split(', ')[k].endswith('.reuse') for op in main if op.startswith(MMA+' ')) for k in range(1,6)]
    adjacency=[sum(v[j]==ops[i-1][j] for i,v in enumerate(ops)) for j in (1,2)]
    return [moves,[[k,dis[k]] for k in sorted(dis)],marks,adjacency]
def analyze(k,plan,data,q,unit=None):
    row,raw,tx=data
    if unit is None:unit=sb.source(q,**plan)
    need(row['plan']==plan and row['source']==sha(unit.encode('ascii')),'source '+k)
    binary=base64.b64decode(raw,validate=True)
    code,ins=listing(binary,tx,row)
    loop=row['loop'];lo,hi=loop['start']//16,loop['end']//16
    need(loop['count']==hi-lo+1 and loop['start']==lo*16 and loop['end']==hi*16,'back edge')
    body=ins[lo:hi+1]
    need(sum(x.startswith(MMA+' ') for x in body)==loop['mma']==plan['u']*6 and body.count(PAD)==loop['pads'] and
         loop['other']+loop['pads']+loop['mma']==len(body),'loop mix')
    need(5440*65536//plan['u']*loop['mma']*32768==OPS,'work')
    record=[row[t] for t in COLUMNS[:8]]+[len(ins),loop['mma'],loop['pads'],loop['other'],
            len(loop['destinations']),sha(code[lo*16:hi*16+16])]
    if not k.startswith('control_'):record+=properties(plan['m'],plan['u'],ins,lo,hi)
    return record
def summarize(items):
    out=[]
    for m,u in itertools.product('hv',(16,32,64)):
        rows=[x for k,x in items.items() if k.startswith(m+'_') and k.endswith('_'+str(u))]
        need(len(rows)==90 and all(z[9]==u*6 and z[12]==6 and z[4]<=64 and z[5:8]==[0,0,0] for z in rows),'fit')
        def hist(vals):return [list(p) for p in sorted(Counter(vals).items())]
        for z in rows:
            need(sum(n for v,n in z[15])==6*u and sum(v*n for v,n in z[15])==36*u,'cyclic distances')
        out.append(dict(layout=m,unroll=u,count=len(rows),images=len(set(z[2] for z in rows)),
            bodies=len(set(z[13] for z in rows)),programs=len(set(z[3] for z in rows)),
            regs=hist(z[4] for z in rows),moves=hist(z[14] for z in rows),near=hist(z[15][0][0] for z in rows),
            pad=hist(z[10] for z in rows),control=hist(z[11] for z in rows),
            peak_min_gap=max(z[15][0][0] for z in rows),fewest_short=min(sum(n for d,n in z[15] if d<6) for z in rows)))
    return out
def proof(items):
    cases=sb.cases()
    need(len(items)==len(cases)==576 and sorted(items)==sorted(cases),'complete set')
    for k,plan in cases.items():
        row=items[k]
        need(len(row)==(14 if k.startswith('control_') else 18) and row[9]==6*plan['u'],'record')
        need(all(re.fullmatch('[0-9a-f]{64}',row[i]) for i in [0,1,2,3,13]),'digest')
    for m in 'hv':need(items[m+'_012345_32'][:14]==items['control_'+m+'_reread_bits0_0'],'anchor recompile')
    return dict(format='six-images-1',work=OPS,outputs=WORDS,columns=COLUMNS+['moves','gaps','reuse','adjacent'],
        plan_sha=sha(encode(cases)),coverage=[verify_addresses(m) for m in 'hv'],
        details=items,summary=summarize(items),gpu_runs=0,passed=None)
def generate(cache,release):
    cases=sb.cases();keys=list(cases);q=sb.bind(release)[1]
    result={}
    for i in range(0,len(keys),12):
        corpus=read(cache/('batch-%03d.json.gz'%i))
        need(set(corpus)==set(keys[i:i+12]),'whole batch')
        for k,data in corpus.items():result[k]=analyze(k,cases[k],data,q)
    return proof(result)
def main():
    if len(sys.argv)>1:
        x=generate(Path(sys.argv[1]),Path(sys.argv[2]))
        if '--write' in sys.argv:
            with FROZEN.open('xb') as f:f.write(gzip.compress(encode(x),mtime=0))
    else:x=proof(read(FROZEN)['details'])
    need(x==read(FROZEN),'full record')
    print('Verified',len(x['details']),'rows,',len(x['summary']),'families. No throughput measurement.')
if __name__=='__main__':main()
