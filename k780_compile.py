"""Offline-only extract/compile. No driver, context, launch, network or miner."""
import argparse
import ctypes as C
import hashlib
import os
from pathlib import Path
import re
import subprocess

HEADER = Path(__file__).with_name('k780_reorder.cuh')
SHA = '2cc564315d2387ea75825a3e897749e2b4224b909edc4869f00c6bdf064ab86b'

def parts(source):
    b = Path(source).read_bytes().replace(b'\r\n', b'\n')
    if hashlib.sha256(b).hexdigest() != SHA:
        raise ValueError('Need unmodified kernels/kernel780.cu at fd42725368988a4674278f2d8bfb3ea4f3cb4eb3')
    text = b.decode('utf-8')
    a = text.index('__device__ __forceinline__ unsigned maxnib(')
    i = text.index('__global__ __launch_bounds__(128) void reorder_pairs(', a)
    j = text.index('} // namespace K780_NS', i)
    return text[:a], text[a:i], text[i:j], text[j:]

def compile_only(lib, source):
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
        opts = (string*3)(b'--gpu-architecture=sm_120', b'--std=c++17', b'--ptxas-options=-v')
        rc = call('CompileProgram', [ptr,C.c_int,C.POINTER(string)], prog, len(opts), opts)
        def get(label):
            n = sz()
            check(call('Get'+label+'Size', [ptr,C.POINTER(sz)], prog, C.byref(n)))
            buf = C.create_string_buffer(n.value)
            check(call('Get'+label, [ptr,ptr], prog, buf))
            return buf.raw
        print(get('ProgramLog').rstrip(b'\0').decode(errors='replace'))
        check(rc)
        return get('CUBIN')
    finally:
        check(call('DestroyProgram', [C.POINTER(ptr)], C.byref(prog)))

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('source', type=Path)
    ap.add_argument('output', type=Path, help='new directory, no overwrites')
    ap.add_argument('--nvrtc', type=Path, help='absolute path to trusted NVRTC library')
    ap.add_argument('--cuobjdump', type=Path, help='optional CUDA binary inspector')
    args = ap.parse_args()
    pre, mx, orig, end = parts(args.source)
    hdr = HEADER.read_text(encoding='utf-8')
    args.output.mkdir(parents=True, exist_ok=False)
    # Copy only, leaving the upstream tree and any installed miner untouched.
    (args.output/'kernel780.cu').write_text(pre + mx + hdr + '\n' + end, encoding='utf-8')
    if not args.nvrtc:
        return
    dll = args.nvrtc.resolve(strict=True)
    if os.name == 'nt':
        handle = os.add_dll_directory(str(dll.parent))
        os.environ['PATH'] = str(dll.parent) + os.pathsep + os.environ.get('PATH', '')
    lib = C.CDLL(str(dll))
    preamble = 'using uint32_t = unsigned; using uint8_t = unsigned char; using Pair = uint2;\n'
    for mode in ('upstream', '0', '4', '8', '15'):
        print('---', mode)
        body = orig if mode == 'upstream' else '#define K780_EXCHANGES '+mode+'\n'+hdr
        image = compile_only(lib, preamble + mx + body)
        out = args.output/(mode + '.cubin')
        out.write_bytes(image)
        if args.cuobjdump:
            inspector = str(args.cuobjdump.resolve(strict=True))
            print(subprocess.check_output([inspector,'-res-usage',str(out)], text=True).strip())
            sass = subprocess.check_output([inspector,'-sass',str(out)], text=True)
            slots = re.findall(r'/\*[0-9a-fA-F]{4,}\*/[ \t]+([^/\n]+?);', sass)
            print('Static slots', len(slots), 'including NOP', sum(x.strip()=='NOP' for x in slots))
    if os.name == 'nt':
        handle.close()

if __name__ == '__main__':
    main()
