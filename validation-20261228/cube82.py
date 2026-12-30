"""R82 host-only crossover. Derive source routes, compile unmodified kernels
with the original build chain, and check whole instruction streams. This
program never loads a GPU module or writes a modified image.
"""
from pathlib import Path
from collections import Counter
from itertools import permutations
import argparse,json,sys,gzip,base64,subprocess,os
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import image_scope as sc
from image_scope import need,digest,encode
INDEX='5989e372274d88b9d137d12b7af0183d8aae85c0c8c9ce804a81e8c0c1762cbe'
ORIGINAL=[0,2,21,23,150]
TAGS=['U','H','D']

def orders():
    result=[]
    for seq in permutations(range(8)):
        rows={};cols={}
        if all(4*rows.setdefault(k//4,len(rows))+cols.setdefault(k%4,len(cols))==k for k in seq):
            result.append(list(seq))
    need(len(result)==840,'canonical paths')
    return result

def target(raw,k):
    # H and U supply the B fields, D supplies the destination and addend.
    desired,donor=raw[ORIGINAL[k&3]][1],raw[150 if k&4 else 0][1]
    result=[]
    for x,y in zip(desired,donor,strict=True):
        if len(x)==7:result.append([y[0],x[1],x[2],y[3],*x[4:]])
        else:
            need(x==y,'loop control')
            result.append(x[:])
    return result

def candidates(raw,items,want):
    for j,(_,seq) in enumerate(raw[:840]):
        remap={}
        for x,y in zip(seq,want,strict=True):
            if len(x)!=len(y):break
            if len(x)==7:
                if x[:2]+x[3:]!=y[:2]+y[3:] or remap.setdefault(x[2],y[2])!=y[2]:break
            elif x!=y:break
        else:
            if set(remap)==set(remap.values())=={12,16,20,24}:
                cols=[(remap[k]-12)//4 for k in range(12,28,4)]
                yield j,[4*(k//4)+cols[k%4] for k in items[j]]

def load(source):
    cat=source.read_bytes()
    need(digest(cat)==sc.PATHS,'original R82')
    raw=json.loads(gzip.decompress(cat))
    extra=(HERE/'cube82_refs.json').read_bytes()
    need(digest(extra)==INDEX,'extra compilation records')
    additions=json.loads(extra);items=orders()
    selected=[]
    for k in range(8):
        want=target(raw,k)
        if k<5:
            j=ORIGINAL[k];route=items[j];q,trace=raw[j]
            need(want==trace,'original trace')
        else:
            j,route=next(candidates(raw,items,want))
            q={**raw[ORIGINAL[k&3]][0],**additions[k-5]}
        need(sorted(route)==list(range(8)),'traversal permutation')
        selected.append((j,route,q,want))
    return selected

def build(release,tools,scratch,selected):
    from rebuild_image_set import bind
    need(os.name=='nt' and sys.flags.isolated and sys.dont_write_bytecode,'Windows host')
    tools=tools.resolve(strict=True);s=bind(release.resolve(strict=True))
    need(not scratch.exists() and not scratch.is_symlink() and
         all(p not in scratch.resolve().parents for p in (tools,s.HERE)),'new local cache file')
    items=[(2,route) for _,route,_,_ in selected]
    rows,bins=s.build(tools,items)
    import tempfile
    cache=[]
    with tempfile.TemporaryDirectory(dir=scratch.parent) as tmp:
        for k,((_,_,q,x),r,b) in enumerate(zip(selected,rows,bins,strict=True)):
            need(r==[q,x] and digest(b)==q['cubin_sha256'],'recompiled candidate')
            s.validate(k,r,items)
            p=Path(tmp)/'local.cubin'
            p.write_bytes(b)
            listing=subprocess.check_output([str(tools/'cuobjdump.exe'),'--dump-sass',str(p)],timeout=45)
            sc.decode(b,listing,q)
            cache.append([base64.b64encode(z).decode('ascii') for z in (b,listing)])
    with scratch.open('xb') as file:file.write(gzip.compress(encode(cache),mtime=0))

def delta(a,b):
    return [[k,u,v] for k,(u,v) in enumerate(zip(a,b,strict=True)) if u!=v]
def stat(diff):
    kinds=Counter((k%16,x,y) for k,x,y in diff)
    return dict(bytes=len(diff),slots=len({k//16 for k,x,y in diff}),
        kinds=[[*key,n] for key,n in sorted(kinds.items())],change_digest=digest(encode(diff)))

def contrasts(images):
    need(len(images)==8 and len({x['bounds'] for x in images})==1,'aligned images')
    raw=[x['regions'][1] for x in images]
    out=[x['regions'][3] for x in images]
    need(len(set(raw))==8 and len(set(out))==4,'interior and exterior')
    label=[out.index(v) for v in out]
    need(label==[0,1,2,3,2,3,0,1],'exterior classes')
    spans=[];axes=[];support=set()
    for j,tag in enumerate(TAGS):
        axis=1<<j
        edges=[[k,k+axis] for k in range(8) if not k&axis]
        maps=[delta(raw[a],raw[b]) for a,b in edges]
        need(all(m==maps[0] for m in maps),'same signed edit, four backgrounds')
        changed={p for p,x,y in maps[0]}
        need(changed.isdisjoint(support),'disjoint byte sets')
        support.update(changed)
        other=[delta(out[a],out[b]) for a,b in edges]
        full=[len(sc.delta(images[a],images[b])) for a,b in edges]
        axes.append(dict(name=tag,edges=edges,loop=stat(maps[0]),
            exterior_bytes=[len(l) for l in other],file_bytes=full))
        spans.append({k//16 for k in changed if k%16!=15})
    need(spans[1]==spans[2] and not spans[0]&spans[1],'common 64 instruction support')
    need([v['loop']['bytes'] for v in axes]==[64,126,128],'loop axis sizes')
    whole=delta(raw[0],raw[7])
    need({k for k,*_ in whole}==support,'joint span')
    for pos in support:
        k=images[0]['bounds'][2]+(pos//16)*16
        need(all(x['instructions'][k].startswith('OMMA.') for x in images),'matrix operation')
    flipped=[]
    for i in range(4):
        j=i^6
        d=delta(raw[i],raw[j]);v=stat(d)
        need(out[i]==out[j] and v['bytes']==254 and v['slots']==95,'matched long envelope')
        flipped.append([i,j,v['bytes'],v['slots']])
    for i in range(8):
        for axis in (2,4):
            # Same U, both H and D flips exchange exterior classes.
            need(out[i^axis]==out[i^(6^axis)],'paired exterior')
    return dict(axes=axes,exterior_labels=label,matched=flipped,
        union_bytes=len(support),union_slots=len({p//16 for p in support}))

def summary(source,scratch):
    selected=load(source)
    cache=json.loads(gzip.decompress(scratch.read_bytes()))
    need(len(cache)==8,'cache extent')
    images=[];records=[];profiles=[]
    for i,((rank,p,q,trace),pair) in enumerate(zip(selected,cache,strict=True)):
        blob,listing=[base64.b64decode(s,validate=True) for s in pair]
        img=sc.decode(blob,listing,q)
        lo,hi=img['bounds'][2:]
        for n,v in enumerate(trace):
            if len(v)!=7:continue
            fields=', '.join('R'+str(t)+('.reuse' if v[-1]&(1<<j) else '') for j,t in enumerate(v[:6]))
            need(img['instructions'][lo+n*16]=='OMMA.SF.SP.168128.F32.E2M1.E2M1.E8.4X '+fields+', URZ, 0x0','operands')
        sig,adj,hints=sc.profile(q,trace)
        need(adj==hints==(62 if i&2 else 0),'B counts')
        profiles.append(sig)
        images.append(img)
        records.append([i,rank,''.join(map(str,p)),adj,hints,q['unit_sha256'],q['cubin_sha256'],
                        *[digest(r) for r in img['regions'][1:4]]])
    need(len(set(profiles))==1,'complete gap distributions and resources')
    r,reg,width,renames,a,hints,gaps,spans=profiles[0]
    hist=lambda seq:[list(z) for z in sorted(Counter(seq).items())]
    return dict(schema='r82-cube-1',catalog=sc.PATHS,extra=INDEX,
        columns=['cell','base_rank','source_order','adjacent_B','B_reuse','unit','file','loop','long','exterior'],
        rows=records,common=dict(rows=r,registers=reg,loop_slots=width,renames=renames,adjacent_A=a,
            other_hints=list(hints),matrix_gap_counts=hist(gaps),instruction_gap_counts=hist(spans)),
        contrasts=contrasts(images),device_run=None,throughput=None)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path,help='original R82 paths82.json.gz')
    p.add_argument('cache',type=Path,help='local private host result')
    p.add_argument('--compile',type=Path,metavar='TOOL_FOLDER')
    a=p.parse_args()
    if a.compile:build(a.source.parent,a.compile,a.cache,load(a.source))
    current=summary(a.source,a.cache)
    need(encode(current)+b'\n'==(HERE/'cube82.json').read_bytes(),'different host result')
    print('OK 8 original-source compilations, 12 signed loop comparisons, 4 matched exteriors. No device results.')
