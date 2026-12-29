"""K780 shared row assignment. Arithmetic, tile coordinates, and outputs stay fixed.
Each block has two rows of four warps. Each row must also produce the fifth
16-row fragment of A. This experiment changes which of the four produces it.
"""
from pathlib import Path
from itertools import product
from collections import Counter
import sys,os,tempfile,re
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import need,read,sha,save,encode,number
import k780_compile as upstream
CONTROL='w05'
CANDIDATES=[f'w{a}{b}' for a,b in product(range(4),range(4,8))]
OLD='old'
MARK='warp == 0 || warp == 5'
def owners(tag):
    need(tag in CANDIDATES,'warp pair')
    return [int(tag[1]),int(tag[2])]
def assignment(chosen):
    need(len(chosen)==2 and all(number(x) for x in chosen) and 0<=chosen[0]<4<=chosen[1]<8,'one extra per row')
    # Fragment numbers include the 10 A fragments, followed by 16 of B.
    writers={};routes=[];requests=[]
    for warp in range(8):
        r,c=divmod(warp,4)
        b=10+c*4+2*r
        slots=[5*r+c,b,b+1]+([5*r+4] if warp in chosen else [])
        for slot,frag in enumerate(slots):
            need(frag not in writers,'multiple writes')
            writers[frag]=(warp,slot)
        # Same operand indices used by the current MMA fragment sequence.
        a_order=[5*r+c]+[5*r+k for k in range(5) if k!=c]
        b_order=[b,b+1,10+c*4+2*(1-r),10+c*4+2*(1-r)+1]
        shared=a_order[1:]+b_order[2:]
        if warp in chosen:
            need(a_order[-1]==slots[-1],'local bypass')
            shared.remove(5*r+4)
        need(a_order[0]==slots[0] and b_order[:2]==slots[1:3],'operand bypass')
        requests.append((warp,shared))
        for a,col in product(a_order,b_order):
            for half in [0,1]:routes.append((warp,a,(col-10)*2+half))
    need(set(writers)==set(range(26)),'write coverage')
    need(len(routes)==len({(a,b) for _,a,b in routes})==320 and
        {(a,b) for _,a,b in routes}==set(product(range(10),range(32))),'consumer coverage')
    edges=[]
    for warp,reads in requests:
        for frag in reads:
            src,slot=writers[frag]
            need(src!=warp,'misclassified bypass')
            edges.append([src,warp,frag,slot])
    need(len(edges)==46 and Counter(a for _,_,a,_ in edges)==Counter({i:3 if i<10 else 1 for i in range(26)}),'shared reads')
    return dict(extra=chosen,writes=26,external_reads=len(edges),mma=320,
                producers=sha(encode(sorted(writers.items()))),communication=sha(encode(edges)),output_map=sha(encode(routes)))
def program(tag,source):
    chosen=owners(tag)
    need(source.count(MARK)==2 and all(x in source for x in
        ['const unsigned xq = ('+MARK+')','(('+MARK+') ? fExtra : FR)',
         'if (q == 3) PSTS4(xq','if (k == MI - 1) PLDS4(nxq','fExtra = wr * MI + 4',
         'PLDSM(xq, RB(q) + po','PLDSM(xq, RB(q) + mo','nxq = xq ^ 1u']),'upstream geometry')
    alias=f'warp == {chosen[0]} || warp == {chosen[1]}'
    output=source.replace(MARK,alias)
    need(output.count(alias)==2 and output.replace(alias,MARK)==source and
         sum(a!=b for a,b in zip(output,source,strict=True))==2*sum(a!=b for a,b in zip(tag,CONTROL)),'edit scope')
    return output
def verify_build(q):
    ref=read(root/'k780_build.json')
    need(set(q['arms'])=={k+s for k in [OLD,*CANDIDATES] for s in ('','_check')} and
         q['source_receipt']==ref['source_receipt'] and q['device_run'] is False,'build table')
    routes={k:assignment(owners(k)) for k in CANDIDATES}
    need(routes==q['layouts'] and len({r['output_map'] for r in routes.values()})==1 and
         len({r['producers'] for r in routes.values()})==16,'invariant work')
    for tag in (CONTROL,OLD):
        for end in ('','_check'):
            gold=ref['arms'][('fold28' if tag==CONTROL else OLD)+end]
            need(all(k in gold and v==gold[k] for k,v in q['arms'][tag+end].items()),'published control')
    kept=[];seen=set()
    for tag in [CONTROL,OLD,*[k for k in CANDIDATES if k!=CONTROL]]:
        for suffix in ('','_check'):
            m=q['arms'][tag+suffix]
            need(m['nt']==256 and m['smem']==96272 and m['entry']=='kernel' and 0<m['registers']<=255
                 and m['sites']['IMMA']==480 and all(number(m[k]) for k in ('loads','stores','stack')),'executable')
        row=q['arms'][tag]
        if row['text_sha256'] not in seen and row['loads']==row['stores']==row['stack']==0:
            kept.append(tag);seen.add(row['text_sha256'])
    need(kept[:2]==[CONTROL,OLD] and kept==q['kept'],'eligible code')
    return kept
def compile_set(lab,old,nv,verbose=False):
    full,trial,args,legacy,cur=upstream.toolchain(lab,old,nv)
    src=cur[1]
    ref=read(root/'k780_build.json')
    docs={};bins={};prior=os.environ.get('PATH','')
    kept=[];seen=set()
    try:
        os.environ['PATH']=str(nv)+os.pathsep+prior
        with os.add_dll_directory(str(nv)),tempfile.TemporaryDirectory() as tmp:
            lib=full.issue.tools(args)
            for tag in [CONTROL,OLD,*[k for k in CANDIDATES if k!=CONTROL]]:
                code=legacy if tag==OLD else (cur[0],program(tag,src),cur[2])
                prefix='' if tag==OLD else '#define K780_F4 28\n#define K780_F6 30\n'
                for diagnostic in (False,True):
                    name=tag+('_check' if diagnostic else '')
                    unit=prefix+full.unit(code,'upstream',diagnostic)
                    rec={}
                    cub,log=full.d.base.compile_only(lib,unit,'-O1',record=rec)
                    ops=full.issue.sass(args,cub,tmp)
                    def val(field):return int(re.search(r'(\d+) '+field,log)[1])
                    rec.update(entry='kernel',nt=256,kind='k',smem=96272,registers=val('registers'),
                        sites=dict(Counter(row.split()[0].split('.')[0] for row in ops)),
                        stores=val('bytes spill stores'),loads=val('bytes spill loads'),stack=val('bytes stack frame'),
                        text_sha256=sha(full.textbytes(cub,'kernel')))
                    need(sha(cub)==rec['cubin_sha256'] and sha(unit.encode())==rec['unit_sha256'],'compiler')
                    docs[name]=rec;bins[name]=(cub,rec)
                row=docs[tag]
                if not any(row[k] for k in ('stores','loads','stack')) and row['text_sha256'] not in seen:
                    kept.append(tag);seen.add(row['text_sha256'])
                if verbose:print(tag,row['registers'],row['stores'],row['loads'],tag in kept,flush=True)
    finally:os.environ['PATH']=prior
    q=dict(source_receipt=ref['source_receipt'],layouts={k:assignment(owners(k)) for k in CANDIDATES},
        arms=docs,kept=kept,device_run=False)
    verify_build(q)
    return bins,q
if __name__=='__main__':
    _,q=compile_set(*[Path(t).resolve() for t in sys.argv[1:4]],verbose=True)
    f=root/'extra_build.json'
    if not f.exists():save(f,q,False)
    need(encode(read(f))==encode(q),'changed build')
    print('Fresh builds',len(q['arms']),'eligible',q['kept'])

