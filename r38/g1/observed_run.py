"""Observe the unchanged R37 test from the outside. Does not control mining, clocks or power."""
import ctypes as C
from contextlib import ExitStack, contextmanager
from datetime import datetime, timezone
import hashlib, json, os, sys, threading, time
from pathlib import Path
import k780_run36 as runner

class Proc(C.Structure):
    _fields_ = [('pid',C.c_uint32), ('used',C.c_uint64), ('gid',C.c_uint32), ('cid',C.c_uint32)]

def utc():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

class Watch:
    def __init__(self, path):
        self.path=Path(path)
        self.data={'start_utc':utc(),'interval_s':0.25,'samples':[],
                   'schema':['elapsed_ms','compute_only_other','compute_and_graphics_other',
                             'new_mixed_since_start','self_has_compute_context'],
                   'scope':'NVML compute minus graphics, WDDM desktop retained. Sampling is not proof of uninterrupted hardware exclusivity.'}
        self.start=time.monotonic()
        self.thread=None
        self.halt=threading.Event()
        self.fault=None
        self.init_mixed=None
        self.h=C.c_void_p()
        self.lib=C.WinDLL(str(Path(os.environ['SystemRoot'])/'System32'/'nvml.dll'))
    @staticmethod
    def need(rc):
        if rc: raise RuntimeError('NVML process census returned '+str(rc))
    def query(self,kind):
        a=(Proc*512)()
        n=C.c_uint(len(a))
        fn=getattr(self.lib,'nvmlDeviceGet'+kind+'RunningProcesses_v3')
        self.need(fn(self.h,C.byref(n),a))
        return {p.pid for p in a[:n.value]}
    def sample(self):
        comp=self.query('Compute')
        gfx=self.query('Graphics')
        other=comp-{os.getpid()}
        only=other-gfx
        if only:
            # A new desktop window can appear between NVML queries.
            only=only & self.query('Compute')-self.query('Graphics')
        mixed=other & gfx
        if self.init_mixed is None:self.init_mixed=mixed
        self.data['samples'].append([round((time.monotonic()-self.start)*1000),len(only),
                                    len(mixed),len(mixed-self.init_mixed),int(os.getpid() in comp)])
        if only: raise RuntimeError('other compute-only context, stopping this trial')
    def run(self):
        try:
            while not self.halt.wait(.25): self.sample()
        except Exception as e: self.fault=str(e)
    def check(self):
        if self.fault:raise RuntimeError(self.fault)
    @contextmanager
    def observe(self):
        self.need(self.lib.nvmlInit_v2())
        try:
            self.need(self.lib.nvmlDeviceGetHandleByIndex_v2(0,C.byref(self.h)))
            self.sample()
            self.thread=threading.Thread(target=self.run,daemon=True)
            self.thread.start()
            yield self
            self.check()
            self.data['completed']=True
        except BaseException as e:
            self.data['completed']=False
            self.data['error']=str(e)
            raise
        finally:
            self.halt.set()
            if self.thread:self.thread.join(4)
            self.lib.nvmlShutdown()
            self.data.update(end_utc=utc(),fault=self.fault)
            with self.path.open('x',encoding='utf-8') as f:json.dump(self.data,f,indent=1)
            self.check()

def main():
    args=runner.r.parse(__doc__)
    if not args.device: raise ValueError('please provide a fresh destination with --device')
    watchfile=args.device.with_suffix('.watch.json')
    if watchfile.exists():raise FileExistsError(watchfile)
    bins=runner.compile36(args)
    spec, layout, cases=runner.prepare()
    print('PREPARED, waiting for miner pause',utc(),flush=True)
    runner.wait_ready()
    watch=Watch(watchfile)
    watch.data['source_SHA256']={f.name:sha(f) for f in sorted(Path(__file__).parent.glob('*.py')) if f.stem in sys.modules or f.stem=='observed_run'}
    class Trial(runner.Trial):
        def guard(self):
            watch.check()
            return super().guard()
        def block(self,*p,**k):
            watch.check()
            return super().block(*p,**k)
    try:
        with watch.observe(), ExitStack() as stack:
            trial=Trial(args,stack,bins,spec)
            trial.check_all(layout,cases)
            trial.matched(cases)
            trial.steady(cases)
    finally:
        print('DEVICE RELEASED',utc(),flush=True)

if __name__=='__main__':main()
