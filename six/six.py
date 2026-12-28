"""Six sparse K128 accumulator fragments per warp. No device execution."""
from pathlib import Path
from hashlib import sha256
from itertools import product
import argparse
import ctypes as ct
import json
import os
import re
import subprocess
import sys
import tempfile

BASE = Path(__file__).resolve().parent
PIN = '1f6572af49f9d1623940b876f91f8c223c70d161529998b28cef5b6375e68542'
OPS = 70_093_866_270_720
WORDS = 510*128*64
ORDERS = ('012345', '031425', '014325', '032154')


def need(ok, why):
    if not ok:
        raise ValueError(why)


def sha(b):
    return sha256(b).hexdigest()


def attach(root):
    r = root.resolve() / 'r61'
    manifest = (r / 'SHA256SUMS').read_bytes()
    need(sha(manifest) == PIN, 'R61 version')
    for line in manifest.decode('ascii').splitlines():
        h, n = line.split('  ')
        need(Path(n).name == n and sha((r/n).read_bytes()) == h, 'pin '+n)
    sys.path.insert(0, str(r))
    import protocol
    standard = protocol.prepared()
    import screen60
    return (r / 'q0.cu').read_text('ascii').split('__device__ __forceinline__ void qop')[0], screen60, standard


def generate(prefix, w, un, order, cap, form='carry'):
    need(w in (4,8,16) and un in (8,16,32,64) and order in ORDERS and cap in (0,32), 'configuration')
    bounds = str(32*w) + (','+str(cap//w) if cap else '')
    lines = []
    for j in map(int,order):
        row, col = divmod(j,2)
        bank = int(row==2)
        lines.append(f'        op(acc[{j}],a{row},b{col+2*bank},m{row},s{bank},s{bank});')
    calls = '\n'.join(lines)
    need(form in ('carry','reread','linear'), 'output index policy')
    src = prefix + f'''
// Three physical panels form one 32-warp group, with no padding.
// Warps 0..15 / 16..31 take 2 x 2 from panels 0 / 1 respectively.
// All 32 warps also take 1 x 2 from panel 2. No cross-panel product.
extern "C" __global__ __launch_bounds__({bounds}) void orbit(
    const Q *__restrict__ panels, const u *__restrict__ desc,
    float *__restrict__ out, unsigned n) {{
    if (blockDim.x != {32*w} || blockDim.y != 1 || blockDim.z != 1 ||
        gridDim.x != {5440//w} || gridDim.y != 1 || gridDim.z != 1 ||
        (n != 1 && n != 32768)) return;
    const unsigned wi = blockIdx.x * {w} + (threadIdx.x >> 5);
    const unsigned l = threadIdx.x & 31;
    const unsigned base = 3 * (wi >> 5);
    const unsigned p = base + ((wi >> 4) & 1), t = base + 2;
    const unsigned row = (wi >> 1) & 6, tail = (wi >> 2) & 7, col = (wi & 3) * 2;
    const Q *main = panels + p*1536 + l, *extra = panels + t*1536 + l;
    const Q a0 = main[32*row], a1 = main[32*(row+1)], a2 = extra[32*tail];
    const Q b0 = main[32*(8+col)], b1 = main[32*(9+col)];
    const Q b2 = extra[32*(8+col)], b3 = extra[32*(9+col)];
    const u m0 = desc[9*p+row], m1 = desc[9*p+row+1], m2 = desc[9*t+tail];
    const u s0 = desc[9*p+8], s1 = desc[9*t+8];
    float acc[6][4] = {{}};
    if (n == 1) {{
{calls}
{calls}
    }} else {{
        #pragma unroll {un}
        for (unsigned k=0; k<65536; ++k) {{
{calls}
        }}
    }}
    #pragma unroll
    for (int j=0; j<6; ++j) {{
        unsigned tile = j<4 ? p : t;
        unsigned r = 16*(j<4 ? row+j/2 : tail) + l/4;
        unsigned c = 8*(col+j%2) + 2*(l%4);
        #pragma unroll
        for (int h=0; h<4; ++h)
            out[tile*8192 + (r+8*(h/2))*64 + c + h%2] = acc[j][h];
    }}
}}
'''
    if form == 'carry':
        return src
    before, finish = src.split('    #pragma unroll\n    for (int j=0;',1)
    # Keep the output-address calculation out of the matrix loop's live set.
    if form == 'reread':
        recalc = f"""
    u bx, tx;
    asm volatile("mov.u32 %0, %%ctaid.x;" : "=r"(bx));
    asm volatile("mov.u32 %0, %%tid.x;" : "=r"(tx));
    const u flat = bx*{32*w} + tx;
"""
    else:
        recalc = f"""
    u flat;
    asm volatile("mov.u32 %0, %1;" : "=r"(flat) : "r"(blockIdx.x*{32*w}+threadIdx.x));
"""
    return before + recalc + """
    const u warp = flat >> 5, lane = flat & 31;
    const u first = 3*(warp >> 5);
    const u p2 = first + ((warp >> 4) & 1), t2 = first + 2;
    const u r2 = (warp >> 1) & 6, tail2 = (warp >> 2) & 7, col2 = (warp & 3)*2;
    #pragma unroll
    for (int j=0;""" + finish.replace('p : t','p2 : t2').replace('row+j/2 : tail','r2+j/2 : tail2').replace('l/4','lane/4').replace('col+j','col2+j').replace('l%4','lane%4')


def compile_one(compiler, lib, nv, scanner, prefix, spec):
    w, un, order, cap = spec[:4]
    src = generate(prefix, *spec)
    m = {}
    cubin, log = compiler(lib,src,'-O3',record=m)
    need(sha(cubin)==m['cubin_sha256'] and sha(src.encode('ascii'))==m['unit_sha256'],'compiler receipts')
    with tempfile.TemporaryDirectory() as t:
        f = Path(t)/'six.cubin'
        f.write_bytes(cubin)
        listing = subprocess.check_output([str(nv/'cuobjdump.exe'),'--dump-sass',str(f)],timeout=45).decode('ascii')
    loops = scanner.inspect(listing)
    need(len(loops)==1 and loops[0]['mma']>0, 'unexpected loop')
    loop = loops[0]
    def metric(name):
        return int(re.search(r'(\d+) '+name,log)[1])
    stats = dict(spec=list(spec), grid=5440//w, nt=32*w,
                 reg=metric('registers'), loads=metric('bytes spill loads'),
                 stores=metric('bytes spill stores'), stack=metric('bytes stack frame'),
                 loop=loop, image=sha(cubin), ptx=m['ptx_sha256'], source=sha(src.encode('ascii')),
                 listing=sha(listing.encode('ascii')))
    stats['eligible'] = (stats['reg']<=64 and stats['loads']==stats['stores']==stats['stack']==0
                         and loop['mma']==6*un and len(loop['destinations'])==6)
    return stats, cubin


def build(root, nv, specs):
    prefix, scanner, _ = attach(root)
    compiler = scanner.setup(nv)
    prior = os.environ.get('PATH','')
    try:
        os.environ['PATH'] = str(nv)+os.pathsep+prior
        with os.add_dll_directory(str(nv)):
            lib = ct.CDLL(str(nv/'nvrtc64_130_0.dll'),winmode=0x100|0x400|0x800)
            for spec in specs:
                yield compile_one(compiler, lib, nv, scanner, prefix, spec)
    finally:
        os.environ['PATH'] = prior


def cases():
    return list(product((4,8,16),(16,32,64),ORDERS,(0,32),('carry','reread','linear')))


def summarize(rows):
    need([tuple(r['spec']) for r in rows]==cases(), 'incomplete compile matrix')
    for r in rows:
        w,un,_,_,_=r['spec']
        loop=r['loop']
        need(r['grid']*w==5440 and r['nt']==32*w and
             loop['mma']==un*6 and len(set(loop['destinations']))==6, 'loop geometry')
        need(all(type(r[f]) is int and r[f]>=0 for f in ('reg','stack','loads','stores'))
             and r['reg']>0, 'resources')
        expect=r['reg']<=64 and r['stack']==r['loads']==r['stores']==0
        need(r['eligible'] is expect, 'eligibility')
    def unique(seq):
        return len({r['image'] for r in seq})
    report={}
    for key in ('carry','reread','linear','total'):
        group=[r for r in rows if key=='total' or key==r['spec'][-1]]
        selected=[r for r in group if r['eligible']]
        report[key]=[len(group),unique(group),len(selected),unique(selected)]
    return report


def main():
    arg=argparse.ArgumentParser(description=__doc__)
    arg.add_argument('root',type=Path)
    arg.add_argument('compiler',type=Path)
    arg.add_argument('--record',type=Path)
    a=arg.parse_args()
    rows=[]
    for rec,_ in build(a.root,a.compiler.resolve(),cases()):
        rows.append(rec)
        if len(rows)%12==0:
            print(len(rows), 'compiled;',sum(r['eligible'] for r in rows),'eligible',flush=True)
    print('Cases, distinct images, selected cases, distinct selected images:', summarize(rows))
    if a.record:
        with a.record.open('x',encoding='ascii',newline='\n') as f:
            f.write(json.dumps(rows,sort_keys=True,separators=(',',':'))+'\n')
    else:
        need(rows==json.loads((BASE/'matrix.json').read_bytes()),'rebuild')
        print('Offline compilation verified')


if __name__=='__main__':
    main()
