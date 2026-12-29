"""A separate device observation policy, version 2.

Keep the original exclusive mutex, 12 idle readings, NVML, per-engine PDH,
power, temperature, checkpoint, and timing checks. During acquisition a second
Python interpreter is distinguished from a GPU task by three independent
client lists. A graphics context alone or a zero-utilization PDH GPU engine
also disqualifies that interpreter. No process is stopped. No PID is saved.
"""
import os,sys,re,ctypes as c
from pathlib import Path
from stream_protocol import number,need,sha
POLICY='nvml-compute-graphics-and-pdh/2'
BLOCKED=('miner','ncu.exe','nsys','llama','nvcc','furmark','occt','comfyui','ollama','kombustor','unigine','gpustress')
PREFIX=('t-rex','rigel','hashcat','bpm.exe','cuda','blender','torch','benchmark','3dmark')
def identity():
    return sha(Path(__file__).read_bytes())
def role(name):
    n=name.lower()
    if any(part in n for part in BLOCKED) or n.startswith(PREFIX):return 'blocked'
    if n.startswith('python'):return 'interpreter'
    return 'other'
def inventory(q):
    handle=q.K.CreateToolhelp32Snapshot(2,0)
    need(handle not in (q.P(-1).value,None),'no process inventory')
    try:
        row=q.Proc();row.size=c.sizeof(row)
        ok=q.K.Process32FirstW(q.P(handle),q.ref(row))
        need(ok,'process list unreadable')
        hosts=set()
        while ok:
            if row.pid!=os.getpid():
                kind=role(row.exe)
                need(kind!='blocked','conflicting workload')
                if kind=='interpreter':hosts.add(row.pid)
            ok=q.K.Process32NextW(q.P(handle),q.ref(row))
        need(c.get_last_error()==18,'truncated process inventory')
        return hosts
    finally:q.K.CloseHandle(q.P(handle))
def check_clients(interpreters,compute,graphics,engine):
    need(not compute-graphics,'other compute context')
    need(not interpreters.intersection(compute|graphics|engine),'interpreter with device context')
def engine_clients(values):
    out=set()
    for key in values:
        pid=re.match(r'pid_(\d+)_',key)
        need(pid,'unknown engine')
        out.add(int(pid[1]))
    need(out,'empty engine census')
    return out
def monitor(parent,stack,doc,q,eng):
    class Observation(parent.Monitor):
        def __init__(self):
            super().__init__(stack,doc,q,eng)
            self.witness=doc['gpu_clients']=dict(policy=POLICY,source=identity(),records=[])
            self.interpreters=set()
            self.engines=set()
            self.observed_gpu=set()
            self.calls=0
            self.reads=0
            self.present=False
            self.maximum=0
            self.pdh=self.poll
            self.poll=self.device_engines
        def census(self):
            other=inventory(q)
            me=os.getpid()
            participants=self.clients('Compute')
            compute=participants-{me}
            graphics=self.clients('Graphics')-{me}
            self.observed_gpu.update(compute|graphics)
            self.interpreters.update(other)
            check_clients(self.interpreters,compute,graphics,self.observed_gpu|self.engines)
            self.calls+=1
            self.present|=me in participants
            self.maximum=max(self.maximum,len(other))
            self.doc['seen']|=me in participants
            if self.external is None:self.external=compute
            return len(compute-self.external)
        def device_engines(self):
            result=self.pdh()
            self.reads+=1
            self.engines.update(engine_clients(result))
            check_clients(self.interpreters,set(),set(),self.engines|self.observed_gpu)
            return result
        def guard(self,force=False):
            self.calls=self.reads=self.maximum=0
            self.present=False
            count=len(doc['samples'])
            result=super().guard(force)
            if len(doc['samples'])!=count:
                n=1+int(doc['samples'][-1]['retry_bad']>0)
                need(self.calls==self.reads==n,'census count')
                need(not self.interpreters.intersection(self.observed_gpu|self.engines),'interpreter on GPU')
                self.witness['records'].append([count,self.calls,self.reads,self.maximum,
                    len(self.interpreters),int(self.present),len(self.engines),0])
            else:need(self.calls==self.reads==0,'unexpected poll')
            return result
    return Observation()
def audit(doc,source=None):
    policy=doc.get('gpu_clients')
    expected=source or identity()
    need(type(policy) is dict and set(policy)=={'policy','source','records'} and
         policy['policy']==POLICY and policy['source']==expected,'GPU observer identity')
    samples=doc['samples'];rows=policy['records']
    need(len(rows)==len(samples)>12,'client evidence length')
    seen=known=engines=busy=0
    for i,(s,r) in enumerate(zip(samples,rows)):
        need(len(r)==8 and all(number(k) for k in r),'client fields')
        ix,probes,polls,j,total,own,eng,hits=r
        need(ix==i and polls==probes==1+int(s['retry_bad']>0) and hits==0 and
             engines<=eng and eng>0 and own<=1 and max(j,known)<=total<=known+j*probes,'client evidence')
        engines=eng;known=total;seen+=own;busy+=j>0
    need(seen>0,'missing GPU context')
    return dict(method=POLICY,checks=len(rows),observed_interpreters=known,
        samples_with_background_interpreter=busy,interpreter_gpu_hits=0)
