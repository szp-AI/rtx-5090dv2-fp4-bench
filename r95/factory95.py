"""Make typed, warp-uniform sparse FP4 kernels. No runtime or device calls."""
from pathlib import Path
import sys,os,ctypes as ct,subprocess,tempfile,re,gzip,json
from itertools import groupby,product
sys.path.insert(0,str(Path(__file__).resolve().parent))
from layout95 import HERE,need,sha,enc,ARMS,piece,coverage
ROOT=HERE.parent if (HERE.parent/'r82').is_dir() else HERE.parent/'release'
sys.path.insert(0,str(ROOT/'r82'))
import tile82 as b
b.sealed('r82','9811f531c3bcf55bcc598275cff0cb149de147f17198dfa851412577a1677c3f')
def relative(cells):
    panels=list(dict.fromkeys(p for p,r,c in cells))
    anchors=[(p,min(i for q,i,j in cells if q==p),min(j for q,i,j in cells if q==p)) for p in panels]
    shape=[(panels.index(p),i-anchors[panels.index(p)][1],j-anchors[panels.index(p)][2]) for p,i,j in cells]
    need(len(cells)==24 and len(shape)==len(set(shape)) and len(anchors) in (1,2),'warp')
    return shape,anchors
def groups(arm):
    out=[]
    for shape,ids in groupby(range(8),lambda w:relative(piece(arm,w))[0]):
        ws=list(ids);bases=[relative(piece(arm,w))[1] for w in ws]
        for w,origin in zip(ws,bases):
            back=[(origin[t][0],origin[t][1]+r,origin[t][2]+c) for t,r,c in shape]
            need(back==piece(arm,w),'anchor')
        out.append((ws,shape,bases))
    need(len(out)==(4 if arm=='a69' else 3),'classes')
    return out
def params():
    return [list(v) for v in product(ARMS,('row','col','wave'),(4,8,16,32),('plain','split'),('-O1','-O3'))]
def extra():
    return [['a61','mix'+str(i),32,'plain','-O1'] for i in range(120)]
def transfer():
    return [['a69','mix'+str(i),32,'plain','-O1'] for i in (57,59,69,71)]
def special(shape,code):
    if shape!=[(0,y,z) for y in range(3) for z in range(8)]:
        return order(shape,'col')
    from itertools import permutations
    perm=list(permutations(range(3)))
    if code<108:
        p=code%36
        seq=[perm[0],perm[p//6],perm[p%6]]
        form=code//36
        if form==0:seq=[seq[c%3] for c in range(8)]
        if form==1:seq=[seq[j] for j in (0,1,0,2)*2]
        if form==2:seq=[seq[j] for j in (0,1,2,1,2,0,2,1)]
        path=[8*y+c for c,piece in enumerate(seq) for y in piece]
    else:
        a,b,c=perm[(code-108)%6]
        path=[8*a+j for j in range(8)]+[8*y+j for j in range(8) for y in (b,c)]
        if code>=114:path.reverse()
    need(sorted(path)==list(range(24)),'strip')
    return path
def order(shape,tour):
    if tour.startswith('mix'):return special(shape,int(tour[3:]))
    def rank(i):
        q,y,z=shape[i]
        if tour=='row':return q,y,z
        if tour=='col':return q,z,y
        need(tour=='wave','traversal')
        return (y+z)%8,q,y,z
    seq=sorted(range(24),key=rank)
    need(sorted(seq)==list(range(24)),'path')
    return seq
def expression(ws,values):
    if len(set(values))==1:return str(values[0])+'u'
    e=str(values[-1])+'u'
    for w,x in reversed(list(zip(ws[:-1],values[:-1]))):
        e=f'(w=={w}u?{x}u:{e})'
    return e
def branch(ws,shape,bases,tour,unroll):
    pre=[];body=[];stores=[]
    for i in range(len(bases[0])):
        off,y,x=[expression(ws,[b[i][k] for b in bases]) for k in range(3)]
        pre.extend([f'const u panel{i}=blockIdx.x*3u+{off};',
             f'const u row{i}={y},col{i}={x};',
             f'const Q *q{i}=panels+panel{i}*1536u;',
             f'const u *d{i}=desc+panel{i}*9u;',
             f'const u sf{i}=d{i}[8];'])
        for a in sorted(set(r for p,r,c in shape if p==i)):
            pre.extend([f'const Q a{i}_{a}=q{i}[(row{i}+{a})*32u+l];',
                        f'const u m{i}_{a}=d{i}[row{i}+{a}];'])
        for bcol in sorted(set(c for p,r,c in shape if p==i)):
            pre.append(f'const Q b{i}_{bcol}=q{i}[(8u+col{i}+{bcol})*32u+l];')
    for index in order(shape,tour):
        p,r,c=shape[index]
        body.append(f'    op(acc[{index}],a{p}_{r},b{p}_{c},m{p}_{r},sf{p},sf{p});')
    for j,(p,r,c) in enumerate(shape):
        stores.extend(['#pragma unroll',f'for(u h=0;h<4;++h){{',
         f'    const u y=(row{p}+{r})*16u+l/4+8u*(h/2),x=(col{p}+{c})*8u+2u*(l%4)+h%2;',
         f'    out[panel{p}*8192u+y*64u+x]=acc[{j}][h];','}'])
    return pre+['float acc[24][4]={};','if(n==1){']+2*body+['}else{',f'#pragma unroll {unroll}',
        'for(u t=0;t<65536u;++t){']+body+['}','}']+stores
def source(case):
    need(case in params()+extra()+transfer(),'kernel')
    k,tour,unroll,perm,opt=case
    line='id' if perm=='plain' else '2u*(id%4u)+id/4u'
    src=b.OP+f"""
extern "C" __global__ __launch_bounds__(256,1) void orbit(
 const Q *__restrict__ panels,const u *__restrict__ desc,float *__restrict__ out,u n){{
 if(gridDim.x!=170 || gridDim.y!=1 || gridDim.z!=1 || blockDim.x!=256 ||
    blockDim.y!=1 || blockDim.z!=1 || (n!=1 && n!=32768))return;
 const u id=threadIdx.x/32u,l=threadIdx.x%32u,w={line};
"""
    pieces=groups(k)
    for i,(ws,shape,bases) in enumerate(pieces):
        src+=(' ' if not i else ' else ')+(f'if(w<{ws[-1]+1})' if ws[-1]!=7 else '')+'{\n'
        for s in branch(ws,shape,bases,tour,unroll):src+='  '+s+'\n'
        src+=' }'
    src+='\n}\n'
    need(src.count('op(acc[')==len(pieces)*72 and src.count('out[panel')==len(pieces)*24,'body')
    return src
def inspect(text):
    ops={int(k,16):s.strip() for k,s in re.findall(r'/\*([\da-fA-F]+)\*/\s+([^;/]+);',text)}
    loops=b.screen60.inspect(text)
    bodies=[[ops[k] for k in range(q['start'],q['end']+16,16)] for q in loops]
    return ops,loops,bodies
def build(folder,cases,verbose=False):
    need(os.name=='nt' and sys.flags.isolated and sys.dont_write_bytecode,'isolated Windows compiler')
    folder=folder.resolve(strict=True)
    make=b.screen60.setup(folder)
    env=os.environ.get('PATH','')
    try:
        os.environ['PATH']=str(folder)+os.pathsep+env
        with os.add_dll_directory(str(folder)),tempfile.TemporaryDirectory(dir=HERE) as home:
            lib=ct.CDLL(str(folder/'nvrtc64_130_0.dll'),winmode=0x100|0x800)
            for ordinal,case in enumerate(cases):
                text=source(case)
                row=dict(case=case)
                blob,log=make(lib,text,case[-1],record=row)
                for k,m in [('registers','registers'),('loads','bytes spill loads'),('stores','bytes spill stores'),('stack','bytes stack frame')]:
                    row[k]=int(re.search(r'(\d+) '+m,log)[1])
                image=Path(home)/'image.cubin';image.write_bytes(blob)
                dump=subprocess.check_output([str(folder/'cuobjdump.exe'),'--dump-sass',str(image)],timeout=45).decode('ascii')
                ops,loops,bodies=inspect(dump)
                need(sha(blob)==row['cubin_sha256'] and sha(text.encode('ascii'))==row['unit_sha256'],'compiler')
                row.update(local=sum('LDL.' in t or 'STL.' in t for t in ops.values()),count=len(ops),
                   loops=loops,full=sha('\n'.join(ops.values()).encode('ascii')),
                   loop_sha256=[sha('\n'.join(s).encode('ascii')) for s in bodies])
                if verbose and ordinal%12==0:print(ordinal,len(cases),case,row['registers'],len(loops),flush=True)
                yield row,blob,bodies
    finally:os.environ['PATH']=env
def main():
    need(len(sys.argv)==3,'mode folder')
    action=sys.argv[1];allcases=params()
    if action=='--example':
        for row,blob,bodies in build(Path(sys.argv[2]),[[k,'row',8,'plain','-O3'] for k in ARMS]):
            print(row['case'],row['registers'],row['count'],row['stack'],row['loads'],row['local'],
                 [(t['count'],t['mma'],t['other']) for t in row['loops']])
            for x in bodies:print(sorted({i.split(' ')[0] for i in x if not i.startswith('OMMA.')}))
        return
    mix=action in ('--mix','--check-mix')
    hold=action in ('--transfer','--check-transfer')
    if mix:allcases=extra()
    if hold:allcases=transfer()
    need(action in ('--freeze','--replay','--mix','--check-mix','--transfer','--check-transfer'),'action')
    catalog=[];traces={}
    for row,_,bodies in build(Path(sys.argv[2]),allcases,True):
        catalog.append(row)
        for h,v in zip(row['loop_sha256'],bodies,strict=True):
            need(traces.setdefault(h,v)==v,'distinct')
    for name,raw in [('build95.json',enc(catalog)+b'\n'),('traces95.json.gz',enc(traces)+b'\n')]:
        f=HERE/(('mix-' if mix else 'next-' if hold else '')+name)
        if action in ('--freeze','--mix','--transfer'):
            with f.open('xb') as g:g.write(gzip.compress(raw,mtime=0) if f.suffix=='.gz' else raw)
        data=f.read_bytes()
        need((gzip.decompress(data) if f.suffix=='.gz' else data)==raw,'record')
    print('Catalog',len(catalog),len(traces))
if __name__=='__main__':main()
