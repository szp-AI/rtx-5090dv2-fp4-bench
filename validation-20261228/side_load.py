"""Passive measurements on one verified adapter. No GPU workload or idle permission.
The caller supplies a verified binding. Discard the instance list immediately after
each sample. Keys, device identifiers and process metadata must remain in memory.
"""
from contextlib import ExitStack,contextmanager
import os,time,math,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import engine_scope as es
from card_scope import require

def same(rows,binding,clients):
    target=es.check(rows,binding)[0]
    engines={row[3] for row in target if row[4]=='3d'}
    require(len(engines)==1,'3D engine not unique')
    group=engines.pop()
    require(all(row[3]!=group or row[4]=='3d' for row in target),'engine alias')
    # The selection is independent of the utilization readings, including zero.
    main=[];rest=[]
    for key,(_,value) in rows.items():
        pid,adapter,physical,index,label=es.instance(key)
        if adapter==binding[0] and index==group:
            (main if pid in clients else rest).append(value)
    require(main and rest,'missing application or comparison rows')
    a,b=(round(math.fsum(values)*10**6) for values in (main,rest))
    require(0<=a<10**11 and 0<=b<10**11,'counter outside supported range')
    return group,a,b

@contextmanager
def reader(anchor):
    binding=es.am.bind(anchor)
    clients=es.clients()
    require(clients,'running application required')
    group=None
    with ExitStack() as stack:
        first=es.query(stack);second=es.query(stack)
        chain=es.Continuity(binding)
        def read():
            nonlocal group
            require(es.clients()==clients,'process group changed')
            now=time.time_ns(); tick=time.perf_counter_ns()
            x=first();y=second()
            end=time.perf_counter_ns()
            require(es.clients()==clients,'process group changed')
            chain.observe(x,y,os.getpid())
            a=same(x,binding,clients);b=same(y,binding,clients)
            if group is None:group=a[0]
            require(group==a[0]==b[0],'3D engine changed')
            return now,tick,end,*a[1:],*b[1:]
        def check():
            require(es.am.bind(anchor)==binding,'adapter changed')
        yield read,check
        check()
