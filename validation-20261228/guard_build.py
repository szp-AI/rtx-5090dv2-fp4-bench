"""Compare the order of two side-effect-free conditions. No launch path."""
import sys,gzip
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
import placement_build as prior
from stream_protocol import encode,read,sha,need
NAMES=['original']+[f'{label}_{i}'for label in ['both','or','xor']for i in range(4)]
def turn(source,name):
    need(name in NAMES,'plan')
    if name=='original':return prior.change(source,name)
    method,order=name.split('_')
    x=prior.change(source,method)
    for j in [1,2]:
        left='(threadIdx.x%32)==0'
        right=f'(control&{j}u)'
        if j&int(order):x=prior.fp.replace_one(x,left+' && '+right,right+' && '+left)
    if name=='both_3':
        need(x==(ROOT/'guard_trace.cu').read_text('ascii'),'selected source')
    return x
def build(base,nv):
    return prior.compile_units(base,nv,NAMES,turn)
if __name__=='__main__':
    if len(sys.argv)!=4:raise SystemExit('guard_build.py BASE TOOLS OBJECTS.json.gz')
    q=build(Path(sys.argv[1]),Path(sys.argv[2]))
    dest=Path(sys.argv[3])
    if not dest.exists():
        with dest.open('xb')as f:f.write(gzip.compress(encode(q),mtime=0))
    need(read(dest)==q,'compiled bytes')
    print('Thirteen units. No GPU execution.')

