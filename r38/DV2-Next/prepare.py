"""CPU only: construct comparable variants, compile sm_120a and read SASS.
No CUDA runtime or driver calls, no changes to installed tools. Run with -I -B.
"""
from pathlib import Path
import argparse, collections, ctypes, hashlib, json, os, re, subprocess, sys, tempfile
HERE=Path(__file__).resolve().parent
M,N,R=640,768,128
# TM,TN,WROWS,per-page K steps,pages,per-warp strip permutation
INT={
    'base160':(160,256,2,1,1,0),
    'base128':(128,384,1,1,1,0),
    'flip32':(128,384,1,1,2,0),
    'flip64':(128,384,1,2,2,0),
    'self64':(128,384,1,2,2,1),
    'self128':(128,384,1,4,1,1),
    'flip128':(128,384,1,4,2,0),
    # One warp row, eight warp columns. The two B strips in each warp
    # have separate ... x 128 x 16 planes. No 32-byte rank stride.
    'planar32':(128,256,1,1,2,0),
    'planar64':(128,256,1,2,2,0),
    'planar128':(128,256,1,4,2,0),
    'planarOwn':(128,256,1,4,2,1),
}
FP={f'{order}{h}':(h,order) for h in [4,2,8] for order in ['rows','snake','interleave']}
TOOLS={
 'nvrtc64_130_0.dll':'d9adefe6df8a585ddbfabeab4a3a374d7601faf32d31316df933be71bcb14240',
 'nvrtc-builtins64_132.dll':'b1a3f27ae868e40b2fd6b846bae9488478d735b35fe96baf5d1808ebde2ff12f',
 'cuobjdump.exe':'0c9ec320a015c60022d3994327acfd1832b4531280da8a2cecc3f6f7fbf26282',
 'nvdisasm.exe':'5140b4751141c3ef7263a53d50a33bb378f3fea3a13a216ed6cb09f3aa990a3f'}
HELPER='012df55ec9b4d3bdc85140db407805dd4aa379c03d35405433be9e8b4ea838cf'
def check(ok,what):
    if not ok:raise ValueError(what)
def digest(x):return hashlib.sha256(x).hexdigest()
def sha(p):return digest(p.read_bytes())
def plan(h,order):
    w=16//h
    if order in ['rows','snake']:
        v=[(p,i,w-1-j if order=='snake' and (i&1) else j)
           for p in range(2) for i in range(h) for j in range(w)]
    else:
        check(order=='interleave','order')
        # Complete a half tile on two panels before advancing. At least
        # 8 unrelated updates separate dependencies within this schedule.
        v=[(p,i,w-1-j if i&1 else j) for half in range(2) for p in range(2)
           for i in range(half*h//2,(half+1)*h//2) for j in range(w)]
    check(sorted(v)==[(p,i,j) for p in range(2) for i in range(h) for j in range(w)],'cover')
    check(all(v.index((0,i,j))<v.index((1,i,j)) for i in range(h) for j in range(w)),'K order')
    return v
def render(name):
    if name in INT:
        m,n,r,g,p,x=INT[name]
        s=(HERE/'batched.cu').read_text('ascii')
        if name.startswith('planar'):
            for src,dst in [
                ('((col/BN)*R+(t%R))*BN+col%BN','t'),
                ('((wn*R+c[g].z)*BN+j)','((wn*BN+j)*R+c[g].z)'),
                ('((wn*R+c[g].w)*BN+j)','((wn*BN+j)*R+c[g].w)'),
                ('Rank-major B strips within a warp column, unique stride = 48 B for 128 x 384.',
                 'Planar B strips at 16 bytes per rank, two strips per warp column.'),
            ]:
                check(s.count(src)==1,'B plane source')
                s=s.replace(src,dst)
        for key,val in zip(['TILE_M','TILE_N','ROW_GROUPS','GROUP_K','PAGES','OWN_FIRST'],INT[name]):
            s=s.replace(key,str(val))
        tiles=(M//m)*(N//n)
        sh=(m+n)*128+g*p*(m//16)*32*16
        check(sh<=101376 and M%m==N%n==0,'tile')
        return s,dict(kind='int8',dynamic=sh,threads=256,tiles_per_item=tiles,
                      blocks_170=tiles*170,work_per_128=2*M*N*128,
                      barriers_per_128=(4//g)*(1+(p==1)),space_for_16KiB=(sh+16384<=101376))
    h,order=FP[name]
    s=(HERE/'sparse.cu').read_text('ascii').replace('FRAGROWS',str(h))
    seq=plan(h,order)
    ops=[f'op(d[{i}][{j}], a[{p}][{i}], b[{p}][{j}], m[{p}][{i}], sa[{p}], sb[{p}]);' for p,i,j in seq]
    s=s.replace('EMIT_ISSUES','\n        '.join(ops))
    return s,dict(kind='sparse_fp4',dynamic=0,threads=128,work_per_cta_round=2*128*64*256,
                  warp_shape=[16*h,8*(16//h)],issue_order=order)
def analyze(code):
    lines=[m[1].strip() for m in re.finditer(r'/\*[0-9a-fA-F]+\*/\s+([^;/]*);',code)]
    check(len(lines)>16,'SASS')
    counts=collections.Counter(s.split('@')[-1].split()[(1 if s.startswith('@') else 0)].split('.')[0] for s in lines)
    return dict(opsites=dict(sorted(counts.items())),reuse_hints=sum(s.count('.reuse') for s in lines),
                nsites=len(lines),inst_digest=digest('\n'.join(lines).encode()))
def build(folder,keep=False,reuse=None):
    folder=folder.resolve(strict=True)
    for name,h in TOOLS.items():check(sha(folder/name)==h,name)
    helper=HERE.parent/'DV2-Run'/'compile_nvrtc.py'
    check(sha(helper)==HELPER,'compiler wrapper')
    sys.path.insert(0,str(helper.parent))
    from compile_nvrtc import compile_only
    os.environ['PATH']=str(folder)+os.pathsep+os.environ['PATH']
    res={}
    if reuse:
        check(sha(reuse)=='c0c63d7cba1399ed98113f806a478dcd474a2d39a3fe9722c1ebf7a4cefef7e4','first pass')
        old=json.loads(reuse.read_text())
        check(old['tools']==TOOLS and old['helper']==HELPER,'toolchain changed')
        for n,r in old['records'].items():
            src,config=render(n)
            check(all(r[k]==v for k,v in config.items()) and r['reverse_match'] and
                  digest(src.encode())==r['unit_sha256'] and
                  sha(HERE/'bin'/(n+'.cubin'))==r['cubin_sha256'],'reuse mismatch')
            res[n]=r
    with os.add_dll_directory(str(folder)), tempfile.TemporaryDirectory(dir=HERE) as d:
        lib=ctypes.CDLL(str(folder/'nvrtc64_130_0.dll'))
        path=Path(d)/'unit.cubin'
        names=[n for n in list(INT)+list(FP) if n not in res]
        for name in names+names[::-1]:
            code,meta=render(name)
            binary,log=compile_only(lib,code,'-O3',record=meta)
            if name in res:
                for k in ['cubin_sha256','ptx_sha256','unit_sha256']:
                    check(meta[k]==res[name][k],name+' reverse compilation '+k)
                res[name]['reverse_match']=True
                continue
            def value(label):
                r=re.search(r'(\d+)\s+'+label,log)
                if not r:raise ValueError(log)
                return int(r[1])
            meta.update(registers=value('registers'),stack=value('bytes stack frame'),
                        stores=value('bytes spill stores'),loads=value('bytes spill loads'))
            path.write_bytes(binary)
            sas=subprocess.run([str(folder/'cuobjdump.exe'),'--dump-sass',str(path)],
                            capture_output=True,timeout=12,check=True,cwd=d).stdout.decode('ascii','ignore')
            meta.update(analyze(sas))
            meta['no_spill']=not any(meta[k] for k in ['stack','stores','loads'])
            res[name]=meta
            if keep:
                b=HERE/'bin'
                b.mkdir(exist_ok=True)
                f=b/(name+'.cubin')
                if f.exists():check(sha(f)==meta['cubin_sha256'],'old image')
                else:
                    with f.open('xb') as w:w.write(binary)
            print(name,meta['dynamic'],meta['registers'],meta['stores'],meta['loads'],
                {k:v for k,v in meta['opsites'].items() if 'MMA' in k or k in ['LDSM','BAR','LDS','STS','LDSMT']},
                meta['reuse_hints'],flush=True)
    return dict(scope='offline compilation only',tools=TOOLS,helper=HELPER,files={p:sha(HERE/p) for p in ['prepare.py','batched.cu','sparse.cu']},records=res)
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('tools',type=Path)
    a.add_argument('--keep',action='store_true')
    a.add_argument('--reuse',type=Path,help='Use only the pinned first-pass records with identical sources')
    a.add_argument('--result',type=Path)
    opt=a.parse_args()
    if opt.result:check(not opt.result.exists(),'record exists')
    data=build(opt.tools,opt.keep,opt.reuse)
    if opt.result:
        with opt.result.open('x') as f:json.dump(data,f,indent=1)

