"""Compare exact R82 host artifacts. Never load a compiled GPU image.
Public summaries are class labels and byte counts. A private input cache
can contain the sealed binaries and the original cuobjdump listings.
"""
from pathlib import Path
from collections import Counter
from hashlib import sha256
import re,sys,struct,json,gzip,base64,argparse
HERE=Path(__file__).resolve().parent
PATHS='842ecc2ead1ad127c375099d817ce2134f92fe4a18e047e80df4890dbc0c1f3a'
ORDERS=[0,2,10,21,23,150]
PAIRS=[(0,2),(21,23),(0,21),(2,23),(0,10),(0,150),(21,150)]
NAMES=['representative','members','printed_loop','loop_bytes','main_bytes','main_without_loop','check_bytes']
def digest(x):return sha256(x).hexdigest()
def encode(v):return json.dumps(v,sort_keys=True,separators=(',',':')).encode('ascii')
def need(q,s):
    if not q:raise ValueError(s)
def elf(blob,entry='orbit'):
    need(entry in ('orbit','trace_orbit'),'allowed function')
    need(blob[:8]==b'\x7fELF\x02\x01\x01A' and struct.unpack_from('<HH',blob,16)==(2,190) and
         int.from_bytes(blob[48:52],'little')==0x06007802,'expected sm_120a image')
    begin,=struct.unpack_from('<Q',blob,40)
    step,total,strings=struct.unpack_from('<3H',blob,58)
    need(step==64 and 0<strings<total<=64 and begin+step*total<=len(blob),'section table')
    headers=[struct.unpack_from('<IIQQQQIIQQ',blob,begin+i*step) for i in range(total)]
    off,length=headers[strings][4:6];names=blob[off:off+length]
    out={};executable=[]
    for ix,kind,flags,_,first,n,*rest in headers:
        need(ix<len(names),'section label')
        name=names[ix:names.index(b'\0',ix)].decode('ascii')
        if kind==8 or not n:continue
        need(first+n<=len(blob) and name not in out,'section extent')
        out[name]=(first,n)
        if flags&4:executable.append(name)
    need(executable==['.text.'+entry] and '.nv.capmerc.text.'+entry in out,'function')
    return out
def decode(blob,listing,q):
    need(digest(blob)==q['cubin_sha256'] and len(blob)==q['cubin_bytes'],'R82 file identity')
    sections=elf(blob)
    first,size=sections['.text.orbit'];text=blob[first:first+size]
    dump=listing.decode('ascii')
    need(re.findall(r'Function\s*:\s*(\w+)',dump)==['orbit'] and re.findall(r'\.target\s+(\w+)',dump)==['sm_120a'],'listing identity')
    rx=r'/\*([0-9a-f]+)\*/\s*([^;/]+?)\s*;\s*/\* 0x([0-9a-f]{16}) \*/\s*/\* 0x([0-9a-f]{16}) \*/'
    ins={}
    for pc,s,x,y in re.findall(rx,dump):
        k=int(pc,16)
        need(k==len(ins)*16 and text[k:k+16]==struct.pack('<QQ',int(x,16),int(y,16)),'listed instruction')
        ins[k]=s.strip()
    need(len(ins)*16==size==16*q['count'] and digest('\n'.join(ins.values()).encode('ascii'))==q['full'],'full text')
    lo=q['loop']['start'];hi=q['loop']['end']+16
    body=[ins[p] for p in range(lo,hi,16)]
    need(digest('\n'.join(body).encode('ascii'))==q['body'] and sum(s.startswith('OMMA.') for s in body)==256,'loop')
    need(ins[656]=='LDC R37, c[0x0][0x398]' and ins[672]=='ISETP.NE.U32.AND P0, PT, R37, 0x8000, PT' and
         ins[688]=='@!P0 BRA 0x2e0' and ins[704]==ins[992]=='ISETP.NE.U32.AND P0, PT, R37, 0x1, PT'
         and ins[720]=='@P0 EXIT','argument dispatch')
    need(all(not re.search(r'\bR37\b',ins[k]) for k in range(736,992,16)),'argument reuse')
    jumps=[i for i in range(1008,lo,16) if 'BRA' in ins[i]]
    need(len(jumps)==2,'branch count')
    test,jump=jumps
    need(ins[test]==f'@P0 BRA {hex(jump+16)}' and ins[jump]==f'BRA {hex(hi)}' and
         all(not re.search(r'\bP0\b',ins[i]) for i in range(1008,test,16)) and
         ins[hi-16]==f'BRA.U UP0, {hex(lo)}','branch targets')
    cut=test+16;again=jump+16
    need(sum(ins[i].startswith('OMMA.') for i in range(cut,again,16))==16 and cut<again<lo<hi<=size,'check path')
    regions=[q['body'],text[lo:hi],text[:cut]+text[again:],text[:cut]+text[again:lo]+text[hi:],text[:again]+text[hi:]]
    return dict(regions=regions,bounds=(cut,again,lo,hi),instructions=ins,sections=sections,blob=blob)
def delta(a,b):
    need(a['bounds']==b['bounds'] and a['sections']==b['sections'] and len(a['blob'])==len(b['blob']),'pair shape')
    return [(i,p,q) for i,(p,q) in enumerate(zip(a['blob'],b['blob'])) if p!=q]
def contrast(a,b,changes):
    pc,n=a['sections']['.text.orbit'];aux,size=a['sections']['.nv.capmerc.text.orbit']
    a0,a1,lo,hi=a['bounds']
    g=Counter();classes=Counter();labels=Counter();jump=set();body=[]
    for pos,left,right in changes:
        if aux<=pos<aux+size:
            g['other_section']+=1
            continue
        need(pc<=pos<pc+n,'unexpected file change')
        k=pos-pc;offset=k//16*16
        region='layout' if a0<=k<a1 else 'main_init' if a1<=k<lo else 'loop' if lo<=k<hi else 'write' if k>=hi else 'prefix'
        jump.add(offset);g[region]+=1
        op=a['instructions'][offset];other=b['instructions'][offset]
        classes[region,k%16,left,right]+=1
        if region=='loop':body.append([offset-lo,k%16,left,right])
        need(op.split('.')[0].split()[0]==other.split('.')[0].split()[0],'opcode family')
    for k in jump:
        s=a['instructions'][k]
        labels[s.split()[0].split('.')[0]]+=1
    return dict(bytes=len(changes),text_instructions=len(jump),counts=dict(g),opcodes=dict(labels),
                loop_changes_sha=digest(encode(body)),kinds=[[*p,v] for p,v in sorted(classes.items())])
def inputs(source,root):
    if root.is_dir():
        def get(i):
            return tuple((root/f'{i}.{ext}').read_bytes() for ext in ('cubin','txt'))
    else:
        cache=json.loads(gzip.decompress(root.read_bytes()))
        def get(i):
            return tuple(base64.b64decode(p,validate=True) for p in cache[str(i)])
    path=source.read_bytes()
    need(digest(path)==PATHS,'R82 traversal catalog')
    return json.loads(gzip.decompress(path)),get
def profile(q,trace):
    # Two circular gap distributions. Matrix distances skip non-matrix slots.
    ops=[v for v in trace if len(v)==7]
    need(len(ops)==256 and not any(q[k] for k in ('stack','loads','stores','local')),'resource and extent')
    def spectrum(seq):
        visits={}
        for j,v in enumerate(seq):
            if len(v)==7:visits.setdefault((v[1],v[2]),[]).append(j)
        need(len(visits)==8 and all(len(t)==32 for t in visits.values()),'eight equal chains')
        return tuple(sorted(b-a for row in visits.values() for a,b in zip(row,row[1:]+[row[0]+len(seq)])))
    a,b=[sum(v[k]==u[k] for u,v in zip(ops,ops[1:]+ops[:1])) for k in (1,2)]
    hints=[sum((v[6]>>k)&1 for v in ops) for k in range(1,6)]
    need(hints==q['uses'],'reuse annotations')
    key=(q['case'][0],q['registers'],len(trace),sum(v[0]!=v[3] for v in ops),a,
         tuple(hints[:1]+hints[2:]),spectrum(ops),spectrum(trace))
    return key,b,hints[1]

def audit_classes(rows,images,raw):
    from itertools import combinations
    stats=[];pairs=[]
    for cut in (0,840):
        local=[r for r in rows if cut<=r[0]<cut+840]
        names=[len({r[t] for r in local}) for t in range(2,7)]
        need(sum(r[1] for r in local)==840 and all(r[2]==r[3]==r[4] for r in local),'loop/main partitions')
        reps=[r for r in local if r[0]==r[4]]
        sequence={r[0]:profile(*raw[r[0]]) for r in reps}
        same=external=matched=varied=0
        for p,q in combinations(reps,2):
            i=p[0];j=q[0];x=images[i];y=images[j]
            (key,b,h),(key2,b2,h2)=sequence[i],sequence[j]
            if key==key2:same+=1
            if x['bounds']!=y['bounds'] or p[5]!=q[5]:continue
            external+=1
            if key!=key2:continue
            matched+=1
            if b==b2:continue
            varied+=1
            a=x['regions'][1];z=y['regions'][1]
            diff={k for k,(u,v) in enumerate(zip(a,z,strict=True)) if u!=v}
            marks={k//16 for k in diff}
            need({k%16 for k in diff}=={2,4,8,15} and
                 all(x['instructions'][k*16+x['bounds'][2]].startswith('OMMA.') for k in marks),'changed operations')
            t,r=[[v for v in raw[n][1] if len(v)==7] for n in (i,j)]
            fields=[sum(u[k]!=v[k] for u,v in zip(t,r,strict=True)) for k in range(7)]
            need(fields[:6]==[64,0,64,64,0,0] and all((u[6]^v[6]) in (0,4) for u,v in zip(t,r)),'B and accumulator')
            pairs.append([i,j,b,b2,h,h2,len(marks),fields[6]])
        stats.append(dict(rows=2 if not cut else 4,orders=840,files=len(local),classes=names,
            equal_profile=same,equal_exterior=external,equal_both=matched,different_adjacency=varied))
    return dict(groups=stats,columns=['left','right','B_left','B_right','reuse_left','reuse_right','changed_slots','changed_reuse'],pairs=pairs)

def compute(source,root,save_cache=None):
    raw,load=inputs(source,root)
    images={}
    for i,(q,_) in enumerate(raw):
        images.setdefault(q['cubin_sha256'],[]).append(i)
    need(len(images)==321 and len(raw)==1680,'archive count')
    classes=[{} for _ in NAMES[2:]]
    rows=[];selected={};cache={};shapes=Counter()
    for group in images.values():
        i=group[0];q=raw[i][0]
        blob,dump=load(i);image=decode(blob,dump,q)
        if save_cache:cache[str(i)]=[base64.b64encode(x).decode('ascii') for x in [blob,dump]]
        need(all(raw[j][0]['body']==q['body'] and raw[j][0]['full']==q['full'] for j in group),'class source')
        shapes[image['bounds']]+=1
        row=[i,len(group)]
        for db,signal in zip(classes,image['regions'],strict=True):row.append(db.setdefault(signal,i))
        rows.append(row)
        if i==row[4] or i in ORDERS:selected[i]=image
    contrasts={};sets={}
    for i,j in PAIRS:
        name=f'{i}-{j}';a=selected[i];b=selected[j]
        d=delta(a,b)
        contrasts[name]=contrast(a,b,d);sets[name]=d
    need(sets['0-2']==sets['21-23'] and sets['0-21']==sets['2-23'],'common swaps')
    need({k for k,*_ in sets['0-2']}.isdisjoint(k for k,*_ in sets['0-21']),'disjoint changes')
    matches=audit_classes(rows,selected,raw)
    if save_cache:
        with save_cache.open('xb') as f:f.write(gzip.compress(encode(cache),compresslevel=5,mtime=0))
    return dict(schema='r82-full-images-1',source=PATHS,columns=NAMES,groups=rows,matching=matches,
        shapes=[[*s,n] for s,n in sorted(shapes.items())],pairs=contrasts,identical_full_edits=True,
        disjoint_edits=True,device_run=None,throughput=None)


def entry():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('catalog',type=Path)
    p.add_argument('images',type=Path)
    p.add_argument('--export-cache',type=Path,help='write a new private cache')
    args=p.parse_args()
    result=compute(args.catalog,args.images,args.export_cache)
    need(encode(result)+b'\n'==(HERE/'image_scope.json').read_bytes(),'different image summary')
    print('OK 1680 routes, 321 images, 232 unique long bodies, 12 matched contrasts. No device results.')
if __name__=='__main__':entry()
