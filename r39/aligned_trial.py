"""Optional wrapper for new R39 runs. Same inputs and GPU code, aligned observer.
This cannot supply missing timing for a previous run. No device use by default.
"""
from pathlib import Path
import time,sys,hashlib
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import intervals

class Stamp:
    def __init__(self):
        self.zero=time.perf_counter_ns()
        self.trace=dict(basis='perf_counter_ns',spans=[],idle_done_ns=None,origin_ns=None,
               script=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    def now(self):return time.perf_counter_ns()-self.zero
    def call(self,rows,guard,force):
        n=len(rows)
        a=self.now()
        value=guard(force=force)
        b=self.now()
        if len(rows)==n:
            if value is not None:raise ValueError('unreported sample')
        else:
            if len(rows)!=n+1 or value is None or b<=a:raise ValueError('guard capture')
            self.trace['spans'].append([a,b])
        return value
    def attach(self,d):
        t=self.trace
        d['clock_trace']=t
        if d.get('complete'):
            t['receipt']=intervals.trace_hash(d,t)
            intervals.inspect(d)
def main():
    import full_trial as trial
    original=trial.record
    state=[]
    class Watch(trial.Monitor):
        def __init__(self,es):
            self.stamp=Stamp()
            state.append(self.stamp)
            super().__init__(es)
        def guard(self,force=False):
            return self.stamp.call(self.all,super().guard,force)
        def ready(self):
            super().ready()
            self.stamp.trace['idle_done_ns']=self.stamp.now()
    class Benchmark(trial.Benchmark):
        def __init__(self,es,watch,bins,doc):
            super().__init__(es,watch,bins,doc)
            if trial.CLOCK is not time.perf_counter_ns:raise ValueError('different clock')
            watch.stamp.trace['origin_ns']=self.t0-watch.stamp.zero
    def record(path,d):
        if len(state)!=1:raise ValueError('observer count')
        try:state[0].attach(d)
        except Exception:
            d.update(complete=False,reason='aligned observation failed')
            original(path,d)
            raise
        original(path,d)
    trial.Monitor=Watch
    trial.Benchmark=Benchmark
    trial.record=record
    trial.main()
if __name__=='__main__':main()
