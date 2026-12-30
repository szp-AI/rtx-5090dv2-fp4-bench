"""Follow each printed accumulation from its previous producer, including wrap."""
import sys,base64,re,json,hashlib,struct
from pathlib import Path
from collections import Counter
from array import array
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
import basis_build as bb,six_study as st,scale_bytes as sf,independent_check as profile
from stream_protocol import need,sha,read,encode,OPS,WORDS
FILE=ROOT/'basis.json'
CHOICES={'q0_1_7_0':'basis_q0.cu','c8x64_1_1_0':'basis_c8.cu'}
SERIES='5b6ee5856cbdedd70470e443a743558fff1f50948f5eee22a2e850c0554c021e'
def link(folder):
    payload=(folder/'policy74.json').read_bytes().rstrip(b'\r\n')
    raw=profile.frozen(folder)
    need(sha(payload)==raw['series']==SERIES and raw['mode']=='duration' and raw['complete'] and
         raw['segment']['units']==58944 and raw['segment']['errors']==0 and
         json.loads(payload)['kernel']==bb.SEALED['q0'][1],'R74 recorded kernel')
def route(tag):
    # Forward order: block, warp, fragment, lane, component.
    q=tag=='q0';grid,n,size=(510,4,4)if q else(1020,8,2)
    seen=bytearray(WORDS);raw=array('I')
    for b in range(grid):
        tile=b if q else b//2
        for w in range(n):
            wi=w if q else (b%2)*8+w
            r=wi//(8//size)*size;c=wi%(8//size)*size
            for j in range(size*size):
                base=tile*8192+(r+j//size)*1024+(c+j%size)*8
                for lane in range(32):
                    target=base+(lane//4)*64+2*(lane%4)
                    for addr in (target,target+1,target+512,target+513):
                        if seen[addr]:raise ValueError('overwritten')
                        seen[addr]=1;raw.append(addr)
    need(raw.itemsize==4 and len(raw)==WORDS and 0 not in seen and grid*n*size**2*65536*32768==OPS,'single writer')
    if sys.byteorder!='little':raw.byteswap()
    return sha(raw.tobytes())

def gaps(x):
    loc={}
    for i,v in enumerate(x):loc.setdefault(v,[]).append(i)
    c=Counter(b-a for cols in loc.values()for a,b in zip(cols,cols[1:]+[len(x)+cols[0]]))
    return [[i,c[i]]for i in sorted(c)]

def flow(body,k):
    # Only when the fixed A and B fragment registers are untouched. A live
    # chain can change its register. Distinct register names are not chains.
    ops=[tuple(int(y)for y in re.findall(r'\bR(\d+)\b',x))for x in body if x.startswith(st.MMA+' ')]
    need(len(ops)==256 and all(len(v)==6 for v in ops),'operand form')
    a={v[1]for v in ops};b={v[2]for v in ops};d={v[0]for v in ops};ptr=[v[1:3]for v in ops]
    need(len(a)==len(b)==k and not a&b and not (a|b)&d and
         len(set(ptr))==k*k and set(Counter(ptr).values())=={256//(k*k)},'Cartesian fragments')
    used=a|b|d
    need(all(t%4==0 for t in used) and not any(c//4*4 in used for z in ops for c in z[4:]),'fragments')
    other=[x for x in body if not x.startswith(st.MMA+' ')]
    need(not any(int(y)//4*4 in used for z in other for y in re.findall(r'\bR(\d+)\b',z)),'state clobber')
    need(not any(re.search(r'\b(?:LD|ST)[A-Z.]',x) for x in body),'fixed operands')
    current={v[1:3]:v[0]for v in ops}
    need(len(set(current.values()))==len(current),'initial state')
    for z in ops:
        cell=z[1:3]
        need(current[cell]==z[3] and (z[0]==z[3] or z[0]not in current.values()),'producer')
        current[cell]=z[0]
    return dict(chains=len(current),names=len(d),shift=sum(v[0]!=v[3]for v in ops),
                actual=gaps(ptr),by_name=gaps([z[0]for z in ops]))

def inspect(key,row,original):
    unit,r,raw,txt=row
    tag,late,mask,share=bb.plans()[key];size=4 if tag=='q0'else 2
    need(unit==bb.transform(original,*bb.plans()[key]) and r['source']==sha(unit.encode('ascii')),'unit')
    if key in CHOICES:need(unit==(ROOT/CHOICES[key]).read_text('ascii'),'published kernel')
    data=base64.b64decode(raw,validate=True)
    code,v=st.listing(data,txt,r)
    loops=sorted(r['loops'],key=lambda z:-z['mma']);lp=loops[0]
    need([x['mma']for x in loops]==([256,16] if size==4 else[256]),'main and residue')
    start=lp['start']//16;stop=1+lp['end']//16
    body=v[start:stop]
    need(lp['start']==16*start and lp['end']==16*(stop-1) and body[-1].endswith('BRA '+hex(16*start)
         if size==4 else 'BRA.U UP0, '+hex(16*start)) and lp['count']==len(body),'target')
    need(sum(x.startswith(st.MMA+' ') for x in body)==256 and sum(x.startswith('STG.E ')for x in v)==4*size*size,'stores and ops')
    loads=sum(x.startswith('LDG.')for x in v)
    need(loads==3*size+1 and sum(x.startswith('LDG.E.128.')for x in v)==2*size,'loads')
    identity=[]
    for i,x in enumerate(v):
        if x.startswith('PRMT '):
            parts=x.replace('.reuse','').split(', ')
            need(len(parts)==4 and parts[1]==parts[3] and i<start and parts[2].startswith('0x'),'identity placement')
            c=int(parts[2],16)
            need(all(((c>>(4*j))&15)in (j,j+4) for j in range(4)),'identity operation')
            identity.append(c)
    expect=sorted({int(bb.SELECTORS[0 if share else j],16) for j in range(size) if mask&(1<<j)})
    need(sorted(identity)==expect,'identity set')
    trace=flow(body,size) if r['stats'][1:]==[0,0,0] else None
    extras=sum(z.startswith(st.MMA+' ') for z in v)-256
    if tag=='q0':need(extras==16,'residue loop')
    else:need(extras==8 if key in CHOICES else extras in (8,9),'layout path')
    return dict(**{x:r[x] for x in ['source','ptx','image','text','stats']},trace=trace,
        main=sha(code[start*16:stop*16]),length=len(body),moves=sum(x.startswith('MOV ')for x in body),
        loads=loads,extra=extras,identities=expect)
def rebuild(cache,folder):
    link(folder)
    q=read(Path(cache));need(set(q)==set(bb.plans()),'full cache')
    return {k:inspect(k,v,q[k.split('_')[0]+'_0_0_0'][0]) for k,v in q.items()}
def proof(rows):
    need(set(rows)==set(bb.plans()),'coverage')
    for tag,(src,img) in bb.SEALED.items():
        orig=rows[tag+'_0_0_0']
        need((orig['source'],orig['image'])==(src,img),'measured reference')
    for k,path in CHOICES.items():
        t=rows[k];n=16 if k.startswith('q0_')else 4
        need(t['source']==sha((ROOT/path).read_text('ascii').encode('ascii')),'source digest')
        need(t['stats']==([110,0,0,0]if n==16 else[40,0,0,0]) and t['moves']==0 and t['length']==261 and
             t['trace']['actual']==[[n,256]] and t['extra']==(16 if n==16 else 8),'candidate')
    need(rows['q0_0_0_0']['trace']['actual']==[[4,1],[12,1],[15,8],[16,236],[17,8],[20,1],[28,1]],'prior chains')
    need(rows['q0_0_0_0']['trace']['by_name'][-1]==[148,1],'name alias')
    need(rows['c8x64_0_1_0']['stats']==[40,1048,1060,1076] and
         rows['c8x64_1_0_0']['stats']==[40,32,44,44],'interaction')
    for k,row in rows.items():
        need((row['trace']is None)==any(row['stats'][1:]),'local-memory conditions')
        if row['trace'] is not None:
            for how in ['actual','by_name']:
                freq=row['trace'][how]
                need(sum(b for a,b in freq)==256 and sum(a*b for a,b in freq)==256*row['trace']['chains' if how=='actual' else 'names'],'cyclic counts')
    routes={tag:route(tag)for tag in bb.SEALED}
    counts=Counter()
    for k,r in rows.items():
        t=r['trace'];tag=k.split('_')[0]
        counts[(tag,'spills' if t is None else 'uniform' if len(t['actual'])==1 else 'other')]+=1
    summary=[[a,b,n]for (a,b),n in sorted(counts.items())]
    return dict(format='basis-1',series=SERIES,work=OPS,words=WORDS,addresses=routes,counts=summary,
                rows=rows,gpu_runs=0,qualified=None)
if __name__=='__main__':
    if len(sys.argv)>1:
        q=proof(rebuild(Path(sys.argv[1]),Path(sys.argv[2])))
        if '--write' in sys.argv:
            with FILE.open('xb')as f:f.write(encode(q)+b'\n')
    else:q=proof(read(FILE)['rows'])
    need(q==read(FILE),'records')
    print('Two baseline identities, 64 images, two complete address maps. No GPU launch.')
