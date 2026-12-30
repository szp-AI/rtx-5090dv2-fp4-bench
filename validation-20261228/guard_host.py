"""Prepare a scalar check from one specific guard source. No accelerator API."""
from pathlib import Path
import sys,hashlib
HERE=Path(__file__).resolve().parent
def load(file,digest):
    raw=(HERE/file).read_text('ascii')
    if hashlib.sha256(raw.encode('ascii')).hexdigest()!=digest:raise ValueError('identity '+file)
    return raw
def emit():
    orig=load('basis_host.in','828ce7d5e6968737142533016be59b99ac3815a1491c119f869ad4f207ac562e')
    source=load('guard_trace.cu','a1e38ac042b18901de77a965d6d241c85fadbbb3e106f15fe3f2ccc35e01127a')
    base=orig[:orig.index('/* INSERT */')]
    files=orig[orig.index('static void get(FILE'):orig.index('int main()')]
    body=source.split('unsigned slots){',1)[1]
    asm='asm volatile("mov.u32 %0, %%smid; mov.u64 %1, %%globaltimer;" : "=r"(sm),"=l"(g) :: "memory");'
    if body.count(asm)!=2 or body.count('marks[j]=mark;')!=2:raise ValueError('markers')
    for j in range(2):
        body=body.replace(asm,'sm=place(blockIdx.x);g=clock_at(blockIdx.x*8+threadIdx.x/32,'+str(j)+');',1)
    body=body.replace('marks[j]=mark;','capture(marks,j,mark);')
    if 'asm' in body or body.count('k<65536u')!=1:raise ValueError('body')
    body=body.replace('k<65536u','k<2u')
    body='static void run_trace(const Q *panels,const u *desc,Out out,u n,uint4 *marks,u control,u slots){'+body
    tpl=(HERE/'guard_host.in').read_text('ascii')
    if tpl.count('/* PROGRAM */')!=1 or tpl.count('/* READ */')!=1:raise ValueError('template')
    return (base+tpl.replace('/* PROGRAM */',body).replace('/* READ */',files)).encode('ascii')
def transcript():
    lines=['17 rejected']
    for j in range(2):
        for n in [1,32768]:
            for code in [4,32768,65532]:
                for mode in range(4):
                    lines.append(f'{j} {n} {code+mode} 4177920 {8160*mode.bit_count()}')
    return '\n'.join(lines+['HOST ONLY PASS'])+'\n'
def verify(path):
    if Path(path).read_text('ascii')!=transcript():raise ValueError('host records')
if __name__=='__main__':
    data=emit()
    file=Path(sys.argv[1])
    if not file.exists():
        with file.open('xb') as f:f.write(data)
    if data!=file.read_bytes():raise ValueError('existing source differs')
    if len(sys.argv)>2:verify(sys.argv[2])
    print('Host source SHA-256',hashlib.sha256(data).hexdigest())
