# Extracted from the local matched harness and the pinned K780 experiment at ee8d64c (ISC).
import ctypes as C,os,hashlib
from pathlib import Path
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
