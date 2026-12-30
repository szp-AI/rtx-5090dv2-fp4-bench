"""Emit a standalone CPU test of four selected CUDA source bodies. No device code."""
from pathlib import Path
import sys,re,hashlib
HERE=Path(__file__).resolve().parent
FIXED=[
 ('basis_q0.cu','8cbd402cc6fb6d7af733b902395920280d3e00bcc3ed4bd8c26ca915a880b8b0',3),
 ('basis_c8.cu','d6e470bf5b5576a586efffef20ac76a6237ebc95caf0e260e17c398db0e35e11',1),
 ('six_scale_h.cu','bc2a4efd7f0787ba62365d24b7ebe2d376ead10268c45ed7264980af2c81bda3',1),
 ('six_scale_v.cu','4ce8d7dcc76eb0a867c09015e290071c4871703d47f4ed44e47afc26aa2128b2',2)]
def embed(i,text):
    if hashlib.sha256(text.encode('ascii')).hexdigest()!=FIXED[i][1]:raise ValueError('unreviewed source')
    body=text.split('unsigned n){',1)[1]
    pattern=r'(?:u|unsigned) (\w+); asm volatile\("prmt\.b32 %0,%1,%1,(0x[0-9a-f]+);" : "=r"\(\1\) : "r"\((\w+)\)\);'
    body,n=re.subn(pattern,r'u \1=copy_scale(\3,\2);',body)
    if n!=FIXED[i][2]:raise ValueError('copies')
    if i>=2:
        body=body.replace('asm volatile("mov.u32 %0, %%ctaid.x; mov.u32 %1, %%tid.x;" : "=r"(cta), "=r"(tid));','cta=blockIdx.x;tid=threadIdx.x;')
    key=['k<2*n;','k<65536u;','k<65536;','k<65536;'][i]
    if 'asm' in body or body.count(key)!=1:raise ValueError('unexpected body')
    return 'static void run%d(const Q *panels,const u *desc,Out out,u n){'%i+body.replace(key,'k<2;')
def emit():
    units=[embed(i,(HERE/f).read_text('ascii'))for i,(f,h,n)in enumerate(FIXED)]
    src=(HERE/'basis_host.in').read_text('ascii')
    if src.count('/* INSERT */')!=1:raise ValueError('template')
    return src.replace('/* INSERT */','\n'.join(units)).encode('ascii')
if __name__=='__main__':
    text=emit()
    dest=Path(sys.argv[1])
    if not dest.exists():
        with dest.open('xb')as f:f.write(text)
    if dest.read_bytes()!=text:raise ValueError('existing output differs')
    print('Host source SHA-256',hashlib.sha256(text).hexdigest())
