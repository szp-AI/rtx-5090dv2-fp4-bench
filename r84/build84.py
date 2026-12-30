"""Generate exactly paired direct and seven-product integer matrix kernels offline."""
from pathlib import Path
from collections import Counter
from hashlib import sha256
import sys,os,ctypes as c,re,subprocess,tempfile,json
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r60').is_dir() else HERE.parent/'release'
def need(v,msg):
    if not v:raise ValueError(msg)
def digest(b):return sha256(b).hexdigest()
def enc(x):return json.dumps(x,allow_nan=False,sort_keys=True,separators=(',',':')).encode('ascii')
def pin(f,h):
    need(f.is_file() and not f.is_symlink(),'file')
    b=f.read_bytes();need(digest(b)==h,'digest '+f.name)
    return b
R60='aa2cad22eb4febee1f4935c3ff7f54339c44e36dd36a945f297f6e6979de5708'
for ln in pin(ROOT/'r60/SHA256SUMS',R60).decode('ascii').splitlines():
    h,k=ln.split('  ');need(Path(k).name==k,'basename');pin(ROOT/'r60'/k,h)
sys.path.insert(0,str(ROOT/'r60'))
import screen60
DIRECT=['uu(sums[%d][j],x%d,y%d);'%(2*r+c,2*r+m,2*m+c) for r in range(2) for c in range(2) for m in range(2)]
FAST=['uu(sums[0][j],plus(x0,x3),plus(y0,y3));',
      'uu(sums[1][j],plus(x2,x3),y0);',
      'us(sums[2][j],x0,minus8(y1,y3));',
      'us(sums[3][j],x3,minus8(y2,y0));',
      'uu(sums[4][j],plus(x0,x1),y3);',
      'su(sums[5][j],minus8(x2,x0),plus(y0,y1));',
      'su(sums[6][j],minus8(x1,x3),plus(y2,y3));']
def source(rec):
    short,order,unroll,flag=rec
    ops=FAST if short else DIRECT
    need(short in (0,1) and sorted(order)==list(range(len(ops))) and unroll in [1,2]
        and flag in ('-O1','-O2','-O3'),'build parameters')
    text=(HERE/'panel84.cuh').read_bytes().decode('ascii')
    p='#define TERMCOUNT %d\n#define SEVEN %d\n'%(7 if short else 4,short)
    return p+text.replace('BODY84','\n                '.join(ops[i] for i in order)).replace('#pragma unroll 2','#pragma unroll '+str(unroll))
def compile_set(folder,specs,unit=source):
    need(sys.flags.isolated and sys.dont_write_bytecode and os.name=='nt','isolation')
    make=screen60.setup(folder)
    prev=os.environ.get('PATH','')
    meta=[];images=[];assembly=[]
    try:
        os.environ['PATH']=str(folder)+os.pathsep+prev
        with os.add_dll_directory(str(folder)),tempfile.TemporaryDirectory(dir=HERE) as td:
            lib=c.CDLL(str(folder/'nvrtc64_130_0.dll'),winmode=0x100|0x400|0x800)
            for spec in specs:
                x=unit(spec);rec=dict(spec=spec)
                blob,log=make(lib,x,spec[-1],record=rec)
                for k,item in [('reg','registers'),('stack','bytes stack frame'),('loads','bytes spill loads'),('stores','bytes spill stores')]:
                    rec[k]=int(re.search(r'(\d+) '+item,log)[1])
                need(digest(blob)==rec['cubin_sha256'] and digest(x.encode('ascii'))==rec['unit_sha256'],'compiler hash')
                f=Path(td)/'out.cubin';f.write_bytes(blob)
                d=subprocess.check_output([str(folder/'cuobjdump.exe'),'--dump-sass',str(f)],timeout=30).decode('ascii')
                ops={int(k,16):s.strip() for k,s in re.findall(r'/\*([\da-fA-F]+)\*/\s+([^;/]+);',d)}
                need(len(ops)>100,'object')
                meta.append(rec);images.append(blob);assembly.append(ops)
    finally:os.environ['PATH']=prev
    return meta,images,assembly
def basic():
    return [[short,list(range(8-short)),u,flag] for short in [0,1] for u in [1,2] for flag in ['-O1','-O3']]
if __name__=='__main__':
    need(len(sys.argv)==2,'compiler folder')
    m,bins,inst=compile_set(Path(sys.argv[1]).resolve(strict=True),basic())
    for row,ops in zip(m,inst,strict=True):
        print(row['spec'][0],*row['spec'][2:],row['reg'],row['stack'],row['loads'],row['stores'],len(ops),
            dict(Counter(v.split()[0] for v in ops.values() if v.startswith('IMMA'))))
