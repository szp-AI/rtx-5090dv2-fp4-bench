"""Warp layouts for three 8x8 panels, each warp produces six fragments. Host only."""
from pathlib import Path
import sys,os,hashlib,itertools,re,json,ctypes as ct,tempfile,subprocess,collections,gzip
HERE=Path(__file__).resolve().parent
DEP=HERE if (HERE/'six_build.py').is_file() else HERE.parent/'public'
sys.path[:0]=[str(HERE),str(DEP)]
from stream_protocol import need,sha,encode,WORDS,OPS
import six_build as engine
PARENT='bc2a4efd7f0787ba62365d24b7ebe2d376ead10268c45ed7264980af2c81bda3'
def original():
    raw=(DEP/'six_scale_h.cu').read_bytes()
    need(sha(raw)==PARENT,'source')
    return raw.decode('ascii')
def geom(tag):
    if tag=='row':
        return [('z/8','(z%8)/2*2','z%2*3',2,3)]
    if tag=='col':
        return [('(z-24)/2','z%2*3','6',3,2)]
    if tag=='edge':
        return [('z-30','6','6',2,2),('2','6+z%2','6',1,2)]
    raise ValueError('shape')
def coords(tag,prefix,scatter):
    z='((g%8)*4+(g/8)%4)' if scatter else 'g%32'
    lines=['const u g=(cta*blockDim.x+tid)/32,bundle=g/32,z='+z+',l=tid%32;']
    for k,(panel,row,col,h,w) in enumerate(geom(tag)):
        lines.append(f'const u {prefix}p{k}=bundle*3+{panel}, {prefix}r{k}={row}, {prefix}c{k}={col};')
    return lines
def pathcode(tag,uf,dup,scatter,order):
    a=['float d[6][4]={};','{','const u cta=blockIdx.x, tid=threadIdx.x;']
    a+=coords(tag,'i',scatter)
    jobs=[];store=[]
    for k,(_,_,_,rows,cols) in enumerate(geom(tag)):
        a.append(f'const u s{k}=desc[9*ip{k}+8];')
        for i in range(rows):
            a.append(f'const u m{k}{i}=desc[9*ip{k}+ir{k}+{i}];')
            a.append(f'const Q a{k}{i}=panels[ip{k}*1536+(ir{k}+{i})*32+l];')
        for j in range(cols):
            a.append(f'const Q b{k}{j}=panels[ip{k}*1536+(8+ic{k}+{j})*32+l];')
        if dup:
            for j in range(1,rows):
                code=['0x7654','0x7210'][j-1]
                a.append(f'u dup{k}{j}; asm volatile("prmt.b32 %0,%1,%1,{code};" : "=r"(dup{k}{j}) : "r"(s{k}));')
        for i,j in itertools.product(range(rows),range(cols)):
            sa=f'dup{k}{i}' if i and dup else f's{k}'
            x=len(jobs)
            jobs.append(f'op(d[{x}],a{k}{i},b{k}{j},m{k}{i},{sa},s{k});')
            store+=['{',f'    u row=16*(or{k}+{i})+l/4, col=8*(oc{k}+{j})+2*(l%4);',
                       '    #pragma unroll',f'    for(u h=0;h<4;h++)out[op{k}*8192+(row+8*(h/2))*64+col+h%2]=d[{x}][h];','}']
    need(len(jobs)==6 and sorted(order)==list('012345'),'order')
    jobs=['    '+jobs[int(k)] for k in order]
    a+=['if(n==1){']+jobs*2+['}else{',f'    #pragma unroll {uf}','    for(u k=0;k<65536;k++){']+['    '+s for s in jobs]+['    }','}','}']
    a+=['u cta,tid;','asm volatile("mov.u32 %0, %%ctaid.x; mov.u32 %1, %%tid.x;" : "=r"(cta), "=r"(tid));']
    a+=coords(tag,'o',scatter)+store
    return '\n'.join('        '+x for x in a)
def source(uf=32,dup=True,scatter=False,order='012345'):
    need(uf in (8,16,32,64) and type(dup) is bool and type(scatter) is bool,'options')
    hdr=original().split('    float d[6][4]={};')[0]
    j='((wid%8)*4+(wid/8)%4)' if scatter else 'wid%32'
    code=[hdr+f'    const u wid=(blockIdx.x*blockDim.x+threadIdx.x)/32, tile={j};']
    for tag,condition in zip(('row','col','edge'),['    if(tile<24){','    }else if(tile<30){','    }else{']):
        code.extend([condition,pathcode(tag,uf,dup,scatter,order)])
    return '\n'.join(code+['    }','}',''])
def layout(w,scatter=False):
    need(type(w) is int and 0<=w<32,'warp')
    z=(w%8)*4+w//8 if scatter else w
    if z<24:
        p,v=divmod(z,8)
        r,c=divmod(v,2)
        return [(p,2*r+i,3*c+j) for i in range(2) for j in range(3)]
    if z<30:
        p,v=divmod(z-24,2)
        return [(p,3*v+i,6+j) for i in range(3) for j in range(2)]
    return [(z-30,6+i,6+j) for i in range(2) for j in range(2)]+[(2,z-24,6+j) for j in range(2)]
def parts(n,lo=1):
    if n==0:yield ()
    for u in range(lo,n+1):
        for v in parts(n-u,u):yield (u,)+v
def cost(boxes):
    r=sum(x for x,y in boxes);c=sum(y for x,y in boxes);s=len(boxes)
    return (r+c,5*r+4*c+s,128*(r+c)+r+s,r+s,16*(r+c)+r+s)
def lower():
    # k different cells in a rectangle need r*c >= k, r,c <= k.
    dims={k:[(r,c) for r in range(1,k+1) for c in range(1,k+1) if r*c>=k] for k in range(1,7)}
    by=[[],[],[]]
    for at in parts(6):
        for dims0 in itertools.product(*(dims[i] for i in at)):
            g=2 if len(at)>1 else int(dims0!=((2,3),))
            by[g].append(cost(dims0))
    floor=[[min(v) for v in zip(*f)] for f in by]
    # Each row permits at most two full 3-column runs, even for non-contiguous columns.
    # Each panel supplies at most ten whole warps, so at least two of 32 are mixed.
    need(floor[0][:3]==[5,23,643] and floor[1][:3]==[5,24,644] and floor[2][:3]==[7,33,901],'three lower bounds')
    need(all(a<=b<=c for a,b,c in zip(*[x[:3] for x in floor])),'monotone')
    bound=[24*a+6*b+2*c for a,b,c in zip(*[x[:3] for x in floor])]
    return dict(relaxed_counts=list(map(len,by)),minimum=[v[:3] for v in floor],bound=bound)
def stats(rows):
    need(len(rows)==32 and all(len(r)==6 for r in rows),'fragments')
    need(sorted(sum(rows,[]))==list(itertools.product(range(3),range(8),range(8))),'bijection')
    boxes=[]
    for warp in rows:
        item=[]
        for p in sorted({t[0] for t in warp}):
            item.append((len({r for u,r,_ in warp if p==u}),len({c for u,_,c in warp if p==u})))
        boxes.append(cost(item))
    return dict(total=list(map(sum,zip(*boxes))),worst=list(map(max,zip(*boxes))),cells=sha(encode(rows)))
def proof():
    bound=lower()
    prior=stats([engine.locations('h',i) for i in range(32)])
    plans=[stats([layout(i,scatter) for i in range(32)]) for scatter in [False,True]]
    need(prior['total']==[224,1056,28832,160,3744],'H totals')
    need(all(z['total']==[164,762,21098,106,2730] and z['total'][:3]==bound['bound'] for z in plans),'lower attained')
    need(32*170*6*128==WORDS and WORDS*65536*128*2==OPS,'same work')
    return dict(prior=prior,plans=plans,bound=bound,warps=5440,words=WORDS,ops=OPS,
        distinct_union=(16*128+9)*3,classes=[24,6,2],device=False)
def uniform_coords(tag,prefix):
    a=['const u g=(cta*blockDim.x+tid)/32, l=tid%32;']
    def group(k,pp,rr,cc):
        a.append(f'const u {prefix}p{k}={pp}, {prefix}r{k}={rr}, {prefix}c{k}={cc};')
    if tag=='row':group(0,'g/8','g%8/2*2','g%2*3')
    elif tag=='col':group(0,'(g-4080)/2','g%2*3','6')
    elif tag=='edge':
        a+=['const u pair=g<5100 ? 0u : (g-5100)/2;']
        group(0,'g<5100 ? (g-4080)/2 : 3*pair+g%2','g<5100 ? g%2*3 : 6','6')
        group(1,'g<5100 ? (g-4080)/2 : 3*pair+2','g<5100 ? g%2*3+2 : 6+g%2','6')
    else:raise ValueError('tile')
    return a
def uniform(uf=32,dup=True,order='012345',skip=False):
    need(type(skip) is bool and uf in (16,32,64) and type(dup) is bool,'shape partition')
    hdr=original().split('    float d[6][4]={};')[0]
    cond='(blockDim.x<=128 ? 5100u : blockDim.x==256 ? 5096u : 5088u)'
    code=[hdr+'    const u first=blockIdx.x*blockDim.x;']
    for tag,condition in zip(('row','col','edge'),['    if(first<4080u*32u){',f'    }}else if(first<{cond}*32u){{','    }else{']):
        body=pathcode(tag,uf,dup,False,order)
        for prefix in ['i','o']:
            sub='\n        '.join(coords(tag,prefix,False))
            need(body.count(sub)==1,'source position')
            body=body.replace(sub,'\n        '.join(uniform_coords(tag,prefix)))
        if tag=='edge' and skip:
            for name,prior in [('s1','s0'),('b10','b00'),('b11','b01')]:
                k=' '+name+'='
                need(body.count(k)==1,'reuse')
                body=body.replace(k,k+'g<5100 ? '+prior+' : ')
        code.extend([condition,body])
    return '\n'.join(code+['    }','}',''])
def variants():
    yield 'H',original(),64,True
    for uf,dup,split,order in itertools.product((16,32,64),(False,True),(False,True),('012345','031425')):
        yield f'u{uf}d{int(dup)}s{int(split)}o{order}',source(uf,dup,split,order),uf,dup
        yield f'block{uf}d{int(dup)}r{int(split)}o{order}',uniform(uf,dup,order,split),uf,dup
def build(release,nv,target):
    need(os.name=='nt' and sys.flags.isolated and sys.dont_write_bytecode,'use isolated Windows host compiler')
    nv=nv.resolve(strict=True)
    scr,_=engine.bind(release)
    run=scr.setup(nv)
    old=os.environ.get('PATH','')
    records={}
    try:
        os.environ['PATH']=str(nv)+os.pathsep+old
        with os.add_dll_directory(str(nv)),tempfile.TemporaryDirectory() as temp:
            lib=ct.CDLL(str(nv/'nvrtc64_130_0.dll'),winmode=0x100|0x800)
            f=Path(temp)/'tile.cubin'
            for key,src,uf,dup in variants():
                rec={}
                cubin,log=run(lib,src,'-O3',record=rec)
                need(sha(cubin)==rec['cubin_sha256'] and sha(src.encode('ascii'))==rec['unit_sha256'],'compiler record')
                f.write_bytes(cubin)
                asm=subprocess.check_output([str(nv/'cuobjdump.exe'),'--dump-sass',str(f)],timeout=45).decode('ascii').replace('\r\n','\n')
                loops=scr.inspect(asm)
                need(len(loops)==(1 if key=='H' else 3) and all(z['mma']==6*uf for z in loops),'mma count')
                def val(t):return int(re.search(r'(\d+) '+t,log)[1])
                row=dict(reg=val('registers'),stack=val('bytes stack frame'),spillin=val('bytes spill loads'),
                         spillout=val('bytes spill stores'),source=rec['unit_sha256'],image=rec['cubin_sha256'],
                         ptx=rec['ptx_sha256'],text=sha(engine.tools.code_section(cubin)),loops=loops)
                records[key]=[row,asm]
    finally:os.environ['PATH']=old
    raw=encode(records)
    if not target.exists():
        with target.open('xb') as f:f.write(gzip.compress(raw,mtime=0))
    need(gzip.decompress(target.read_bytes())==raw,'rebuild changed')
    print('host compilation',len(records),sha(raw))
def open_cache(cache):
    raw=gzip.decompress(cache.read_bytes())
    items=json.loads(raw)
    need(encode(items)==raw and set(items)=={k for k,*_ in variants()},'archive')
    return items
def cluster_assignment(g,length):
    need(length in (64,128,256,512) and 0<=g<5440,'global warp')
    w=length//32
    begin=g-g%w
    cutoff=(5100//w)*w
    if begin<4080:
        panel,v=divmod(g,8)
        return 'row',[(panel,2*(v//2)+y,3*(v%2)+x) for y in range(2) for x in range(3)]
    if begin<cutoff:
        panel,v=divmod(g-4080,2)
        return 'col',[(panel,3*v+y,6+x) for y in range(3) for x in range(2)]
    if g<5100:
        panel,v=divmod(g-4080,2)
        tail,top,base=panel,3*v+2,3*v
    else:
        pair,v=divmod(g-5100,2)
        panel,tail,top,base=pair*3+v,pair*3+2,6+v,6
    return 'edge',[(panel,base+y,6+x) for y in range(2) for x in range(2)]+[(tail,top,6+x) for x in range(2)]
def blocks():
    h=[(p+3*b,r,c) for b in range(170) for w in range(32) for p,r,c in layout(w)]
    ref=sorted(h)
    need(ref==list(itertools.product(range(510),range(8),range(8))),'baseline coverage')
    plans=[]
    for nt in (64,128,256,512):
        conf=[cluster_assignment(k,nt) for k in range(5440)]
        wid=nt//32
        need(all(len({x[0] for x in conf[i:i+wid]})==1 for i in range(0,5440,wid)),'uniform block')
        cells=[row for op,row in conf]
        need(sorted(itertools.chain.from_iterable(cells))==ref,'same fragment set')
        counts=[sum(tag==u for tag,r in conf) for u in ['row','col','edge']]
        extra=counts[2]-340
        need(extra==5100%wid and all(v%wid==0 for v in counts),'block split')
        data=[cost([(len({r for pp,r,c in warp if pp==p}),len({c for pp,r,c in warp if pp==p}))
              for p in {w for w,*_ in warp}]) for warp in cells]
        need(list(map(sum,zip(*data)))==[170*x for x in [164,762,21098,106,2730]],'warp inputs')
        plans.append(dict(threads=nt,groups=counts,blocks=[c//wid for c in counts],folded=extra,cells=sha(encode(cells))))
    return plans
def assembly(meta,asm,k,u,dup):
    ops={int(k,16):s.strip() for k,s in re.findall(r'/\*([\da-fA-F]+)\*/\s+([^;/]+);',asm)}
    need(list(ops)==list(range(0,len(ops)*16,16)),'linear disassembly')
    need(meta['reg'] in (62,63) and meta['stack']==meta['spillin']==meta['spillout']==0,'resources')
    need(meta['reg']==62+int(k[0]=='u' and not dup),'registers')
    loops=meta['loops']
    need(len(loops)==(1 if k=='H' else 3),'partitions')
    need(asm.count('OMMA.')==len(loops)*(6*u+12) and asm.count('STG.')==len(loops)*24,'short/store count')
    need(asm.count('WARPSYNC.ALL')==6*(k[0]=='u'),'warp synchronization')
    paths=[]
    prefix=0
    for j,record in enumerate(loops):
        start=record['start'];end=record['end']
        piece=[ops[i] for i in range(prefix,start,16)];prefix=end+16
        path=[ops[i] for i in range(start,end+1,16)]
        need(re.search(r'\bBRA(?:\.U)?\b.*0x([0-9a-f]+)$',path[-1]) is not None and
             int(path[-1].split('0x')[-1],16)==start,'loop branch')
        need(len(path)==record['count'] and record['mma']==6*u and
             6*u*(65536//u)*5440*32768==OPS,'operation count')
        idx=2 if k=='H' else j
        mem=[z for z in piece if 'LDG.' in z]
        l128=sum('LDG.E.128.CONSTANT' in s for s in mem)
        l32=sum('LDG.E.CONSTANT' in s for s in mem)
        pick=[s for s in mem if s.startswith('@')]
        need([l128,l32]==[[5,3],[5,4],[7,5]][idx] and len(mem)==l128+l32,'load signature')
        need(len(pick)==(3 if idx==2 and 'r1o' in k else 0),'predicated tail')
        if pick:
            pred=pick[0].split()[0][1:]
            need(all(s.startswith('@'+pred+' ') for s in pick) and sum('.128.' in s for s in pick)==2,'load condition')
            need(any(s.startswith('ISETP.GE.U32.AND '+pred+',') and '0x27d80,' in s for s in piece),'split at 163200')
        copies=[s for s in piece if s.startswith('PRMT ')]
        need(len(copies)==int(dup)*[1,2,1][idx],'scale copy count')
        for s in copies:
            v=s.replace('.reuse','').split(', ')
            need(v[1]==v[3] and int(v[2],16)&0xbbbb==0x3210,'scale identity')
        om=[s for s in path if s.startswith('OMMA.')]
        need(len(om)==6*u and all(s.startswith('OMMA.SF.SP.168128.F32.E2M1.E2M1.E8.4X ') for s in om),'mma type')
        reg=[s.split(' ',1)[1].split(', ') for s in om]
        needed=set(record['destinations'])
        need(len(needed)==6 and all(a[0]==a[3] or a[0]+'.reuse'==a[3] for a in reg),'six sums')
        dest=[int(z[0][1:]) for z in reg]
        need(set(dest)==needed and set(collections.Counter(dest).values())=={u},'count by destination')
        # Intervals in the OMMA subsequence, not cycles.
        gaps=[]
        for d in needed:
            pos=[i for i,s in enumerate(dest) if s==d]
            gaps.extend(b-a for a,b in zip(pos,pos[1:]+[len(dest)+pos[0]]))
        reuse=[sum('.reuse' in s for s in col) for col in zip(*reg)]
        sync=path.count('WARPSYNC.ALL')
        mov=sum(s.startswith('MOV ') for s in path)
        need(sync==int(k.startswith('u')) and mov==[1,2,1][idx]*(not dup),'extra loop operations')
        need(not any('LDG.' in s or 'STG.' in s or 'LDL.' in s or 'STL.' in s for s in path),'no loop memory')
        paths.append(dict(memory=[l128,l32,len(pick)],move=mov,sync=sync,gaps=[min(gaps),max(gaps)],
          instructions=len(path),reuse=reuse,body=sha(encode(path))))
    return dict(reg=meta['reg'],source=meta['source'],image=meta['image'],text=meta['text'],paths=paths,program_length=len(ops))
def analyze(cache,host):
    from mosaic_host import audit
    records=open_cache(cache)
    rows={}
    for k,src,uf,d in variants():
        m,a=records[k]
        need(sha(src.encode('ascii'))==m['source'],'source reconstruction')
        rows[k]=assembly(m,a,k,uf,d)
    cpu=audit(host.read_text('ascii'))
    need(all(unit in {v['source'] for v in rows.values()} for unit in cpu['units']),'CPU coverage')
    return dict(archive=sha(encode(records)),math=proof(),plan=blocks(),rows=rows,cpu=cpu)
SELECTED='block64d1r1o031425'
OTHER='block64d1r1o012345'
CACHE='ae8e1a5287c4f476a3228e8be4492818d5ba05976de2950c7d4ad06d7d1e3c8c'
def review(data):
    from mosaic_host import emit,programs
    need(data['math']==proof() and data['plan']==blocks() and data['archive']==CACHE,'proof and source cache')
    need(data['cpu']['units']==[sha(src.encode('ascii')) for src in programs()] and data['cpu']['cpu_source']==sha(emit()),'CPU programs')
    need(data['cpu']['correct_words']==128*WORDS and data['cpu']['total_words']==256*WORDS,'test coverage')
    rows=data['rows']
    need(set(rows)=={k for k,*_ in variants()},'all programs')
    for k,src,u,dup in variants():
        r=rows[k]
        need(r['source']==sha(src.encode('ascii')) and r['reg']==62+int(k[0]=='u' and not dup),'build parameters')
        need(len(r['paths'])==(1 if k=='H' else 3),'branch count')
        for j,a in enumerate(r['paths']):
            i=j if k!='H' else 2
            need(a['move']==(1,2,1)[i]*(not dup) and a['sync']==int(k[0]=='u'),'extra operations')
            need(not dup or a['gaps']==[6,6],'spacing')
            need(a['memory']==[[5,3,0],[5,4,0],[7,5,3 if 'r1o' in k else 0]][i],'input memory')
            need(a['instructions']==6*u+5+a['move']+a['sync'],'loop length')
        if k==SELECTED:
            need([a['reuse'][2] for a in r['paths']]==[191,128,64],'B markers')
        if k==OTHER:
            need([a['reuse'][2] for a in r['paths']]==[0]*3,'B comparison')
    return data
def brief(data):
    r=data['rows'][SELECTED]
    return dict(before=data['math']['prior']['total'],now=data['math']['plans'][0]['total'],
       groups=[p['blocks'] for p in data['plan']],n=len(data['rows'])-1,reg=r['reg'],verified=data['cpu']['correct_words'],
       scores=[v['reuse'][2] for v in r['paths']],lengths=[data['rows'][k]['program_length'] for k in ('H',SELECTED)])
def deliver(data,write):
    files={'mosaic6.json':encode(data)+b'\n','mosaic6.cu':uniform(64,True,'031425',True).encode('ascii'),
           'mosaic_ref.cu':uniform(64,True,'012345',True).encode('ascii')}
    for filename,raw in files.items():
        dest=HERE/filename
        if write and not dest.exists():
            with dest.open('xb') as f:f.write(raw)
        need(dest.read_bytes()==raw,'file differs '+filename)
def current():
    d=review(json.loads((HERE/'mosaic6.json').read_bytes()))
    deliver(d,False)
    return d
if __name__=='__main__':
    args=sys.argv[1:]
    if len(args)==4 and args[0]=='--compile':
        build(*map(Path,args[1:]))
    elif len(args)==3 and args[0] in ['--record','--audit']:
        q=review(analyze(*map(Path,args[1:])))
        deliver(q,args[0]=='--record')
        print('CPU and disassembly checked',brief(q))
    else:
        need(args==['--verify'],'choose --verify, --compile or --audit')
        print('Static check only',brief(current()))
