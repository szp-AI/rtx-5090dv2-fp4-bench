"""Finite preflight only. Cannot authorize an acquisition on its own.
All runs must also pass client_watch and the 12-point idle test under mutex.
"""
from time import perf_counter_ns as clock,sleep
from stream_protocol import need,NS
from client_watch import inventory
def wait_idle(q,seconds):
    need(0<=seconds<=240,'finite wait')
    until=clock()+seconds*NS
    print('WAIT FOR EXCLUSIVE GPU',seconds,flush=True)
    while True:
        try:
            inventory(q)
            if q.no_compute():break
        except ValueError as exc:
            if str(exc)!='conflicting workload':raise
        need(clock()<until,'occupied device during wait')
        sleep(.5)
    # The independent idle guard still has to acquire the lock and check
    # every compute, graphics and engine client before loading any kernel.
    sleep(4)
    inventory(q)
    need(q.no_compute(),'device became busy')

