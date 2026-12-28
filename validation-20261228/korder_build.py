"""K780 scheduling experiment on synthetic matrices. Offline builds only.
Only the order of independent (i,j) matrix products in non-folding steps changes.
"""
from pathlib import Path
from collections import Counter
import sys,os,re,itertools,tempfile
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base))
from stream_protocol import need,sha,encode,read,save
import k780_compile as upstream
KIND='czip'
CONTROL='cc'
CASES=[a+b for a,b in itertools.product(KIND,repeat=2)]
MARK='const int j = pp / MI, i = pp % MI;'

def order(tag,fz=False):
    need(tag in CASES,'order')
    out=[]
    for offset,width in ((0,2),(2,2),(4,3)):
        mode='c' if fz else tag[int(offset==4)]
        cols=list(range(offset,offset+width))
        if mode in 'cz':
            for j in cols:
                idx=range(5)
                if mode=='z' and j%2:idx=reversed(idx)
                out.extend((i,j) for i in idx)
        else:
            for i in range(5):
                seq=cols[::-1] if mode=='p' and i%2 else cols
                out.extend((i,j) for j in seq)
    return out
def checked(coords):
    need(len(coords)==35 and set(coords)==set(itertools.product(range(5),range(7))),'unique fragment')
    # Use of each B column must finish before its first overwrite.
    last=[max(k for k,(i,c) in enumerate(coords) if c==col) for col in range(7)]
    need(max(last[:2])<=12 and max(last[2:4])<=25 and max(last[4:])<35,'B lifetime')
    return dict(last_use=last,adjacent_A=sum(a[0]==b[0] for a,b in zip(coords,coords[1:])),
                adjacent_B=sum(a[1]==b[1] for a,b in zip(coords,coords[1:])),order=sha(encode(coords)))

def program(tag,source):
    need(source.count(MARK)==1 and all(s in source for s in
        ['#define K780_P2 12','#define K780_P4 25','constexpr int Q = PAR, O = PAR ^ 1;',
         'MI = WM / 16','WM = 80','WN = 64','pp < (NJ - 1) * MI','mma(acc[i][j], af[Q][i], bf[j]);']),'current layout')
    if tag==CONTROL:return source
    def expr(k,b):
        width=3 if b else 2;start='4' if b else '(2*(pp/10))';q='(pp-20)' if b else '(pp%10)'
        if k in 'cz':
            col='(pp/5)'
            row='(pp%5)' if k=='c' else '((pp/5)%2?4-pp%5:pp%5)'
        else:
            row=f'({q}/{width})';pos=f'({q}%{width})'
            if k=='p':pos=f'({row}%2?{width-1}-{pos}:{pos})'
            col=f'({start}+{pos})'
        return row,col
    a,b=expr(tag[0],False),expr(tag[1],True)
    sel=f'const int j = FZ ? pp/MI : (pp<20?{a[1]}:{b[1]}), i = FZ ? pp%MI : (pp<20?{a[0]}:{b[0]});'
    return source.replace(MARK,sel)
def code_info(ops):
    seq=[x for x in ops if x.startswith('IMMA.')]
    need(len(seq)==480,'static IMMA')
    labels=[]
    for line in seq:
        parts=re.findall(r'\bR(\d+)(\.reuse)?',line)
        need(len(parts)>=3,'matrix operands')
        labels.append(parts[:3])
    return dict(imma=len(seq),reuse_B=sum(bool(x[2][1]) for x in labels),reuse_A=sum(bool(x[1][1]) for x in labels),
           adjacent_A=sum(a[1][0]==b[1][0] for a,b in zip(labels,labels[1:])),
           adjacent_B=sum(a[2][0]==b[2][0] for a,b in zip(labels,labels[1:])),
           operand_order=sha(encode(labels)))

def compile_set(lab,old,nv,verbose=False,which=CASES):
    full,trial,args,legacy,cur=upstream.toolchain(lab,old,nv)
    existing=read(base/'k780_build.json')
    src=cur[1]
    prior=os.environ.get('PATH','')
    bins={};summary={};seen={};keep=[]
    try:
        os.environ['PATH']=str(nv)+os.pathsep+prior
        with os.add_dll_directory(str(nv)),tempfile.TemporaryDirectory() as tmp:
            lib=full.issue.tools(args)
            for tag in which:
                steady=checked(order(tag));need(order(tag,True)==order(CONTROL),'fold order')
                code=(cur[0],program(tag,src),cur[2])
                for diag in (False,True):
                    suffix='_check' if diag else ''
                    key=tag+suffix
                    unit='#define K780_F4 28\n#define K780_F6 30\n'+full.unit(code,'upstream',diag)
                    rec={}
                    cub,log=full.d.base.compile_only(lib,unit,'-O1',record=rec)
                    asm=full.issue.sass(args,cub,tmp)
                    def val(t):return int(re.search(r'(\d+) '+t,log)[1])
                    sites=Counter(s.split()[0].split('.')[0] for s in asm)
                    rec.update(entry='kernel',kind='k',nt=256,smem=96272,registers=val('registers'),
                        sites=dict(sites),loads=val('bytes spill loads'),stores=val('bytes spill stores'),
                        stack=val('bytes stack frame'),text_sha256=sha(full.textbytes(cub,'kernel')))
                    need(sha(cub)==rec['cubin_sha256'] and sha(unit.encode())==rec['unit_sha256'],'compile identity')
                    if tag==CONTROL:
                        oldrow=existing['arms']['fold28'+suffix]
                        need(all(rec[k]==oldrow[k] for k in rec),'fold28 binary')
                    item=dict(**rec,source_order=steady,machine=code_info(asm))
                    summary[key]=item;bins[key]=(cub,rec)
                r=summary[tag]
                if not any(r[x] for x in ('loads','stores','stack')) and r['text_sha256'] not in seen:
                    keep.append(tag);seen[r['text_sha256']]=tag
                if verbose:print(tag,r['registers'],r['loads'],r['stores'],r['stack'],
                    r['machine']['adjacent_A'],r['machine']['adjacent_B'],flush=True)
    finally:os.environ['PATH']=prior
    info=dict(variants=summary,kept=keep,control=CONTROL,device_run=False,upstream=existing['source_receipt'])
    return bins,info
if __name__=='__main__':
    _,doc=compile_set(*[Path(k).resolve() for k in sys.argv[1:4]],verbose=True)
    path=base/'korder_build.json'
    if path.exists():need(read(path)==doc,'rebuild')
    else:save(path,doc,False)
    print('No device. Eligible',doc['kept'],sha(encode(doc)))
