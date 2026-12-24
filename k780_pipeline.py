"""Compile-only SM120a matrix-loop experiment. No kernel launches or miner.
The CLI disables the NVRTC cache. Default caching can initialize the CUDA driver.
The generated candidate source is separate from temporary diagnostic objects.
The transform expects pristine upstream source, never a running miner directory.
"""
import argparse
import ctypes as C
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

# Portions adapted from pushsoftnow/blackwell_pearl_miner, kernels/kernel780.cu
# ISC License
# 
# Copyright (c) 2026 blackwell_pearl_miner contributors
# 
# Permission to use, copy, modify, and/or distribute this software for any
# purpose with or without fee is hereby granted, provided that the above
# copyright notice and this permission notice appear in all copies.
# 
# THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
# WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
# MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
# ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
# WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
# ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
# OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.
UPSTREAM = "fd42725368988a4674278f2d8bfb3ea4f3cb4eb3"
SOURCE_SHA256 = "2cc564315d2387ea75825a3e897749e2b4224b909edc4869f00c6bdf064ab86b"

def specialize(text, depth):
    """Change only prefetch distance, peel the last lookahead, keep stage buffers."""
    if depth==0:
        return text
    if depth != 3:
        raise ValueError(depth)
    def sub(old,new):
        nonlocal text
        if text.count(old)!=1: raise ValueError(old)
        text=text.replace(old,new)
    sub('[&]<int PAR, int FOLD', '[&]<int PAR, bool FETCH, int FOLD')
    sub('if (pp == PL) prL = ldp((s + 4) & (S - 1));', 'if constexpr (FETCH) { if (pp == PL) prL = ldp(s + 3); }')
    sub('step.template operator()<(k & 1),', 'step.template operator()<(k & 1), (FIRST || MID || k == 0),')
    sub('prNN = __ldg(pbase + ((S > 3 ? 96 : 0) + lane)), prL = prNN;', 'prL = prN;')
    sub('prN = prNN;\n      prNN = prL;', 'prN = prL;')
    return text

def transform(src, depth, remat, pl):
    if not 0 <= pl < 35:
        raise ValueError("PL must be in 0..34")
    src = specialize(src,depth)
    if remat:
        key = 'return ldpair(pbase + idx * 32 + lane);'
        if src.count(key)!=1:
            raise ValueError(key)
        src = src.replace(key, '''unsigned ix;
    asm volatile("mad.lo.u32 %0, %1, 32, %2;" : "=r"(ix) : "r"(idx), "r"(lane));
    return ldpair(pbase + ix);''')
    return src.replace('#define K780_PL 20','#define K780_PL '+str(pl))

# Stand-ins only for the four-way compile-time expansion and the rotate helper.
# Preserve the main-loop instructions. Omit external headers, host and final verifier.
preamble="""using uint32_t=unsigned; using uint8_t=unsigned char; using int32_t=int;
namespace std {
template <typename T, T... I> struct integer_sequence {};
template <typename T, int N> using make_integer_sequence = integer_sequence<T,0,1,2,3>;
}
namespace pearl {
template<int N> __device__ __forceinline__ unsigned rotl_xor(unsigned v, unsigned x) {
unsigned rot;
asm("shf.l.wrap.b32 %0, %1, %1, %2;" : "=r"(rot) : "r"(v), "n"(N));
return rot ^ x;
}
}
"""
def isolate(src,sink):
    a=src.index('// Placement knobs')
    b=src.index('    {\n      auto msg = cute::')
    if sink=="consume":
        return preamble+src[a:b]+"""    #pragma unroll
    for (int j=0; j<16; j++) asm volatile("" :: "r"(trace[j*NT + threadIdx.x]) : "memory");
  }
}
}
"""
    # Compiler-only observation sink. p.ids would require 16*NT words per tile.
    # Never launch this extraction with real miner arguments.
    return preamble+src[a:b]+"""    #pragma unroll
    for (int j=0; j<16; j++) p.ids[(tile*16+j)*NT + threadIdx.x] = trace[j*NT + threadIdx.x];
  }
}
}
"""

def compile_only(lib, source, opt="-O1", *, record=None, ptx_only=False, preserve_device_flags=False):
    """Return the original (binary, log) pair. Static scans disable the cache.
    Device measurements can record the same metadata while retaining their previous flags.
    """
    if ptx_only and record is None:
        raise ValueError("PTX-only mode requires a metadata dictionary")
    ptr, sz, string = C.c_void_p, C.c_size_t, C.c_char_p
    def call(name, sig, *args):
        fn = getattr(lib, 'nvrtc' + name)
        fn.argtypes = sig
        fn.restype = C.c_int
        return fn(*args)
    def check(code):
        if code: raise RuntimeError('NVRTC code ' + str(code))
    prog = ptr()
    check(call('CreateProgram', [C.POINTER(ptr),string,string,C.c_int,ptr,ptr],
               C.byref(prog), source.encode(), b'isolated.cu', 0, None, None))
    try:
        target='compute_120a' if ptx_only else 'sm_120a'
        flags=['--gpu-architecture='+target,'--std=c++20','--ptxas-options=-v','--ptxas-options='+opt]
        if record is not None and (ptx_only or not preserve_device_flags): flags.append('-no-cache')
        opts=(string*len(flags))(*(x.encode() for x in flags))
        rc = call('CompileProgram', [ptr,C.c_int,C.POINTER(string)], prog, len(opts), opts)
        def get(label):
            n = sz()
            check(call('Get'+label+'Size', [ptr,C.POINTER(sz)], prog, C.byref(n)))
            buf = C.create_string_buffer(n.value)
            check(call('Get'+label, [ptr,ptr], prog, buf))
            return buf.raw
        log = (get('ProgramLog').rstrip(b'\0').decode(errors='replace'))
        if rc: raise RuntimeError(log)
        if ptx_only:
            n=sz()
            check(call('GetCUBINSize',[ptr,C.POINTER(sz)],prog,C.byref(n)))
            if n.value: raise RuntimeError('Unexpected binary with virtual target')
            cub=b''
        else:
            cub=get('CUBIN')
        if record is not None:
            ptx=get('PTX').removesuffix(b'\0')
            if not ptx: raise ValueError('Missing PTX')
            record.update(options=flags,unit_sha256=hashlib.sha256(source.encode()).hexdigest(),
                          ptx_sha256=hashlib.sha256(ptx).hexdigest(),cubin_bytes=len(cub),
                          cubin_sha256=hashlib.sha256(cub).hexdigest() if cub else None)
        return cub,log
    finally:
        check(call('DestroyProgram', [C.POINTER(ptr)], C.byref(prog)))


def readloop(sass):
    inst={}
    for line in sass.splitlines():
        m=re.search(r'/\*([0-9a-fA-F]+)\*/\s+(?:(@!?U?P(?:T|\d+))\s+)?(\w[\w.]*)\s*([^;]*);',line)
        if m: inst[int(m[1],16)]=('OFF' if m[2] in ('@!UPT','@!PT') else m[3].split('.')[0],m[4])
    loops=[]
    for pc,(op,args) in inst.items():
        if op!='BRA': continue
        target=re.search(r'0x([\da-f]+)\s*$',args)
        if not target: continue
        lo=int(target[1],16)
        if lo>=pc:continue
        block=[(ip,v) for ip,v in inst.items() if lo<=ip<=pc]
        if sum(op=='IMMA' for _,(op,_) in block)==160:
            loops.append((lo,pc,block))
    if len(loops)!=1:raise ValueError('Expected one complete K128 loop, found '+str(len(loops)))
    lo,pc,blk=loops[0]
    from collections import Counter
    c=Counter(op for _,(op,_) in blk)
    return (lo,pc,c,blk)

def spans(blk):
    gaps=[]
    for i,(_, (op,a)) in enumerate(blk):
        if op!='LDG':continue
        base=int(re.match(r'R(\d+)',a)[1])
        for j in range(1,len(blk)+1):
            pc,(cmd,arg)=blk[(i+j)%len(blk)]
            if re.search(r'\bR(?:%d|%d)\b'%(base,base+1),arg):
                gaps.append((i,j,cmd,arg))
                break
    return gaps


def measure(lib, inspector, src, sink, opt):
    audit={}
    cub,log=compile_only(lib,isolate(src,sink),opt,record=audit)
    with tempfile.TemporaryDirectory() as tmp:
        f=Path(tmp)/'compile_only.cubin'
        f.write_bytes(cub)
        sass=subprocess.check_output([str(inspector),'-sass',str(f)], text=True)
    lo,pc,c,blk=readloop(sass)
    if (pc-lo)//16+1 != len(blk):
        raise ValueError('Incomplete disassembly')
    def val(label):
        return int(re.search(r'(\d+) '+label,log)[1])
    # Static cyclic slot distance to first later occurrence of a loaded register.
    # Report the consuming opcode to make destination-only matches auditable.
    use=spans(blk)
    return dict(**audit,registers=val('registers'), spill_stores_B=val('bytes spill stores'),
                spill_loads_B=val('bytes spill loads'), loop_start=hex(lo), loop_end=hex(pc),
                slots=len(blk), counts={k:c[k] for k in ('IMMA','LDG','LDSM','LDS','STS','BAR',
                'LDL','STL','LDC','BRA','WARPSYNC','NOP','OFF')},
                ldg_next_mention=[(i,j,op,arg.strip()) for i,j,op,arg in use],
                warnings=sorted(set(re.findall(r'warning #(\d+)',log))))

def plan():
    for label,d,r,pl in [('upstream',0,False,20),('distance_only',3,False,20),
                        ('index_only',0,True,20),('both_original_slot',3,True,20),
                        ('candidate',3,True,14)]:
        for sink in ['write','consume']:
            for opt in (['-O1','-O2','-O3'] if label in ('upstream','candidate') else ['-O1']):
                yield label,d,r,pl,sink,opt
    for pl in range(35):
        yield 'placement',3,True,pl,'write','-O1'

def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('upstream',type=Path)
    a.add_argument('out',type=Path,help='A fresh output directory')
    a.add_argument('--nvrtc',type=Path,help='Local, trusted NVRTC library')
    a.add_argument('--cuobjdump',type=Path,help='Local, trusted cuobjdump')
    a.add_argument('--placement-runs',type=int,default=1,help='Repeat the entire 35-position scan')
    args=a.parse_args()
    if args.placement_runs<1 or (args.placement_runs>1 and not args.nvrtc):
        a.error('Use a positive run count and supply both tools to repeat the scan')
    if bool(args.nvrtc)!=bool(args.cuobjdump):
        a.error('Provide both compiler paths or neither')
    src=args.upstream.read_bytes().replace(b'\r\n',b'\n')
    if hashlib.sha256(src).hexdigest()!=SOURCE_SHA256:
        raise ValueError('Wrong source revision. Expected '+UPSTREAM)
    src=src.decode('utf-8')
    patched=transform(src,3,True,14)
    diff=''.join(difflib.unified_diff(src.splitlines(True),patched.splitlines(True),
                    fromfile='a/kernels/kernel780.cu',tofile='b/kernels/kernel780.cu'))
    args.out.mkdir(exist_ok=False,parents=True)
    (args.out/'kernel780.cu').write_bytes(patched.encode())
    # Keep the source's complete ISC notice alongside redistributed diff context.
    script=Path(__file__).read_text(encoding='utf-8')
    notice=script[script.index('# Portions adapted'):script.index('UPSTREAM = "')].rstrip()
    (args.out/'k780_pipeline.patch').write_bytes((notice+'\n\n'+diff).encode())
    if not args.nvrtc:
        return
    dll=args.nvrtc.resolve(strict=True)
    inspector=args.cuobjdump.resolve(strict=True)
    if os.name=='nt':
        handle=os.add_dll_directory(str(dll.parent))
        os.environ['PATH']=str(dll.parent)+os.pathsep+os.environ.get('PATH','')
    lib=C.CDLL(str(dll))
    major,minor=C.c_int(),C.c_int()
    if lib.nvrtcVersion(C.byref(major),C.byref(minor))!=0:
        raise RuntimeError('nvrtcVersion failed')
    metadata={'source':UPSTREAM,'target':'sm_120a','dialect':'C++20',
              'nvrtc':f'{major.value}.{minor.value}',
              'cuobjdump':subprocess.check_output([str(inspector),'--version'],text=True).strip().splitlines()[-1],
              'launches':0,'measured_TH_s':None,'measured_TOPS':None}
    metadata.update(placement_runs=args.placement_runs,
                    nvrtc_sha256=hashlib.sha256(dll.read_bytes()).hexdigest(),
                    cuobjdump_sha256=hashlib.sha256(inspector.read_bytes()).hexdigest())
    results=[]
    for run in range(1,args.placement_runs+1):
      for name,depth,remat,pl,sink,opt in plan():
        if run>1 and name!='placement':continue
        stats=measure(lib,inspector,transform(src,depth,remat,pl),sink,opt)
        results.append(dict(name=name,depth=depth or 4,index_mad=remat,pl=pl,sink=sink,
                            ptxas=opt,scan=run,**stats))
        print(name,pl,sink,opt,stats['slots'],stats['spill_stores_B'],stats['spill_loads_B'],flush=True)
    unique={}
    for pl in range(35):
        subset=[r for r in results if r['name']=='placement' and r['pl']==pl]
        if len(subset)!=args.placement_runs or len({r['unit_sha256'] for r in subset})!=1:
            raise RuntimeError('Incomplete scan or mismatched compiler input')
        unique[pl]={field:len({r[field] for r in subset}) for field in ['ptx_sha256','cubin_sha256']}
    payload=dict(metadata=metadata,rows=results,placement_unique_counts=unique)
    (args.out/'k780_sass.json').write_bytes((json.dumps(payload,indent=2)+'\n').encode())
    if os.name=='nt':
        handle.close()

if __name__=='__main__':
    main()
