"""Host-only recompile of the two published K780 defaults and nearby scheduling choices.
Compares only standard matrix workloads with the existing, synthetic R39 reference.
Does not access any pool, account or GPU. No miner process or clock control.
"""
from pathlib import Path
import collections,sys,json,os,hashlib,re,tempfile,types,contextlib
root=Path(__file__).resolve().parent
up=Path(os.environ.get('K780_UPSTREAM',root/'upstream')).resolve()
def sha(b):return hashlib.sha256(b).hexdigest()
def need(x,why):
    if not x:raise ValueError(why)
def source():
    rev=json.loads((up/'revision.json').read_bytes())
    need(rev['revision']=='70d246a909efd61d526b62382c9727ca24eaf422','revision')
    names={'kernel780.cu':'2449a8dbdede6ea0f7aa59c6e8bcf16c0a2c20cb','variants.txt':'5f3674445dc1655e19792ada956a99ad51febe69'}
    for k,h in names.items():
        b=(up/k).read_bytes()
        need(hashlib.sha1(b'blob %d\0'%len(b)+b).hexdigest()==h,k)
    src=(up/'kernel780.cu').read_bytes().decode()
    need(re.search(r'(?m)^fold28\s+-O1\s+F4=28 F6=30$',(up/'variants.txt').read_text('utf8')),'default')
    before,sep,_=src.partition('// Bank-conflict-aware column order.')
    need(sep and before.rstrip().endswith('}'),'K780 source marker')
    # The R39 test imports the compute entry only, after pairs have been
    # reordered. This end marker is the name of the older preprocessing entry.
    return before+'__global__ void build_pairs'
def spec():
    # F4/F6 are positions of existing shared-memory operations, in a
    # single K-step. No change to arithmetic or to the receipt conditions.
    v={'old':None,'u6':(0,0,1),'fold28':(28,30,1)}
    for f4,f6 in [(20,28),(23,29),(25,30),(26,29),(27,30),(28,29),(28,31),(29,31),(30,32),(31,33),(32,34)]:
        v[f'f{f4}_{f6}']=(f4,f6,1)
    for o in [2,3]:v[f'fold28_O{o}']=(28,30,o)
    return v
def modules(pw):
    need(sys.dont_write_bytecode and sys.flags.isolated,'run using python -I -B')
    lab=pw/'r39' if (pw/'r39/full.py').is_file() else pw/'kernel-offline'
    need((lab/'full.py').is_file(),'R39 preparation directory')
    sys.path.insert(0,str(lab))
    import full,full_trial
    return full,full_trial
def toolchain(pw,old,nv):
    full,trial=modules(pw)
    a=types.SimpleNamespace(source=old/'kernels/kernel780.cu',nvrtc=nv/'nvrtc64_130_0.dll',cuobjdump=nv/'cuobjdump.exe',controller=None,short_control=False)
    for k,h in json.loads((pw/'DV2-Frontier/images.json').read_bytes())['tools'].items():
        need(sha((nv/k).read_bytes())==h,k)
    oldcode=full.read_source(old)
    cn=source()
    need(cn.split('struct Params {')[1].split('};')[0]==oldcode[1].split('struct Params {')[1].split('};')[0],'changed ABI')
    return full,trial,a,oldcode,(oldcode[0],cn,oldcode[2])
def compile_set(pw,old,nv,only=None,verbose=True):
    full,trial,a,oldcode,newcode=toolchain(pw,old,nv)
    orig=os.environ.get('PATH','')
    meta={};images={};seen={}
    try:
        os.environ['PATH']=str(nv)+os.pathsep+orig
        with os.add_dll_directory(str(nv)),tempfile.TemporaryDirectory(dir=root) as tmp:
            lib=full.issue.tools(a)
            for name,settings in spec().items():
                if only is not None and name not in only:continue
                full.SPECS[name]=(0,0,0,0)
                if settings is None:code=oldcode;flags='';opt=1
                else:
                    u,v,opt=settings;code=newcode
                    flags=f'#define K780_F4 {u}\n#define K780_F6 {v}\n'
                for dump in (False,True):
                    key=name+('_check' if dump else '')
                    src=flags+full.unit(code,'upstream',dump)
                    # Compile-time assertions enforce the existing launch ABI.
                    need('constexpr int SHARED = OFF_BAR + 16;' in src and 'constexpr int BM = 160, BN = 256' in src,'shared layout')
                    m={}
                    cub,log=full.d.base.compile_only(lib,src,'-O'+str(opt),record=m)
                    def find(k):return int(re.search(r'(\d+) '+k,log)[1])
                    ops=full.issue.sass(a,cub,tmp)
                    sites=collections.Counter(x.split()[0].split('.')[0] for x in ops)
                    m.update(sites=dict(sites),entry='kernel',kind='k',nt=256,smem=96272,registers=find('registers'),
                      loads=find('bytes spill loads'),stores=find('bytes spill stores'),stack=find('bytes stack frame'),
                      text_sha256=sha(full.textbytes(cub,'kernel')),args=list(settings) if settings else None)
                    need(sites['IMMA']>=160 and sha(cub)==m['cubin_sha256'] and sha(src.encode())==m['unit_sha256'],'compile')
                    if key=='old':
                        legacy=json.loads((full.root/'compiled_local.json').read_bytes())['images']['upstream']
                        for k in ('text_sha256','cubin_sha256','registers','sites'):need(m[k]==legacy[k],'R39 '+k)
                    m['same_code_as']=seen.setdefault(m['text_sha256'],key)
                    images[key]=cub,m
                    meta[key]=m
                    if verbose:print(key, m['registers'],m['loads'],m['stores'],m['stack'],sites['IMMA'],m['same_code_as'],flush=True)
    finally:os.environ['PATH']=orig
    keep=[]
    for name in spec():
        if name not in meta:continue
        pair=[meta[name+x] for x in ('','_check')]
        # The timing kernel determines eligibility. The separate diagnostic
        # writes every digest for correctness, and does not contribute time.
        q=pair[0]
        if q['loads']==q['stores']==q['stack']==0 and q['same_code_as']==name:keep.append(name)
    return images,dict(scope='Offline compiler and static assembly only',compiler='NVRTC 13.2 SM120a',source_receipt=sha((up/'kernel780.cu').read_bytes()),arms=meta,eligible=keep)
def main():
    pw,old,nv=map(lambda x:Path(x).resolve(),sys.argv[1:4])
    _,doc=compile_set(pw,old,nv)
    print('Eligible',doc['eligible'])
    out=root/'k780_build.json'
    b=json.dumps(doc,sort_keys=True,separators=(',',':')).encode()
    if out.exists():need(out.read_bytes()==b,'pinned outputs changed')
    else:out.write_bytes(b)
    print(len(b),sha(b))
if __name__=='__main__':main()
