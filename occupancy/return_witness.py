"""Optional host instrumentation prototype for one residency.one call.

No entry point or device setup. Tested only with a CPU substitute. Preserve
the original row, store a separate record, and always restore both objects.
"""
from time import perf_counter_ns


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def validate(row, stamp, post_exit, next_start):
    need(type(stamp) is list and len(stamp)==5 and all(type(t) is int for t in stamp),
         'return stamp')
    a,b,c,d,e = stamp
    need(row['end_ns'] <= post_exit <= a <= b <= c <= d <= row['checked_ns'] <= e
         <= next_start and post_exit < row['checked_ns'], 'return ordering')
    return dict(copy_call_ns=b-a,after_copy_ns=c-b,comparison_ns=d-c,
                checked_range_ns=[max(post_exit+1,d),e])


def observe(trial, work, entry):
    """Use only within an already guarded one-launch call. No session management."""
    origin = work.watch.t0
    driver, arrays = work.cu, work.np
    index = entry[1]
    marks = []
    pad = 16384
    size = trial.WORDS*4 + 2*pad

    def wrapped(name,*args):
        if name != 'cuMemcpyDtoH_v2':
            return driver(name,*args)
        need(not marks and len(args)==3 and args[0].value==work.host.ctypes.data and
             args[1].value==work.out.value and args[2].value==size, 'one full readback')
        marks.append(perf_counter_ns()-origin)
        result = driver(name,*args)
        marks.append(perf_counter_ns()-origin)
        return result

    class Compare:
        @staticmethod
        def array_equal(x,y):
            need(len(marks)==2 and x.ctypes.data==work.host.ctypes.data+pad and
                 x.dtype==y.dtype==arrays.dtype('<u4') and x.size==trial.WORDS and
                 x.shape==y.shape and x.flags.c_contiguous and y is work.gold[index],
                 'one complete FP32 comparison')
            marks.append(perf_counter_ns()-origin)
            result = arrays.array_equal(x,y)
            marks.append(perf_counter_ns()-origin)
            return result

    try:
        work.cu, work.np = wrapped, Compare
        row = trial.one(work,entry)
        marks.append(perf_counter_ns()-origin)
        validate(row,marks,row['end_ns'],marks[-1])
        return row,marks
    finally:
        work.cu, work.np = driver, arrays
