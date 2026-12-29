"""One active client policy. Identifiers never leave these local sets."""
from __future__ import annotations
import ctypes as c
import os,re
from design import need

def kind(executable):
    s=executable.casefold()
    if re.fullmatch(r'python(?:w)?(?:\d+(?:\.\d+)?)?\.exe',s):
        return 'check'
    if any(t in s for t in ('miner','ncu.exe','nsys','llama','nvcc','furmark',
           'occt','comfyui','ollama','kombustor','unigine','gpustress')) or s.startswith(
           ('python','t-rex','rigel','hashcat','bpm.exe','cuda','blender','torch','benchmark','3dmark')):
        return 'stop'
    return 'other'

def snapshot(q):
    """Retain numbers of interpreter processes only in memory for conflict checks."""
    k=q.K
    h=k.CreateToolhelp32Snapshot(2,0)
    need(h not in (q.P(-1).value,None),'task list')
    checked=set()
    try:
        p=q.Proc()
        p.size=c.sizeof(p)
        ok=k.Process32FirstW(q.P(h),q.ref(p))
        need(ok,'list empty')
        while ok:
            if p.pid!=os.getpid():
                decision=kind(p.exe)
                need(decision!='stop','another workload')
                if decision=='check':
                    checked.add(p.pid)
            ok=k.Process32NextW(q.P(h),q.ref(p))
        need(c.get_last_error()==18,'partial task list')
    finally:
        k.CloseHandle(q.P(h))
    return checked

class History:
    def __init__(self):
        self.interpreters=set()
        self.device=set()
    def observe(self,interpreters,device):
        self.interpreters.update(interpreters)
        self.device.update(device)
        need(self.interpreters.isdisjoint(self.device),'interpreter seen by GPU')
    def engines(self,instances):
        visible=set()
        for key in instances:
            m=re.match(r'pid_([0-9]+)_',key)
            need(m,'counter name')
            visible.add(int(m[1]))
        need(visible,'no engine clients')
        self.observe((),visible)

def install(observer):
    class ActiveCheck(observer.Monitor):
        def __init__(self,*args):
            super().__init__(*args)
            self.overlap_history=History()
            self.doc['client_checks']=[]
            original=self.poll
            def engines():
                values=original()
                self.overlap_history.engines(values)
                self.doc['client_checks'].append([len(self.doc['samples']),1])
                return values
            self.poll=engines
        def census(self):
            interpreters=snapshot(self.q)
            me=os.getpid()
            compute=self.clients('Compute')
            graphics=self.clients('Graphics')
            ext=compute-{me}
            self.overlap_history.observe(interpreters,ext|(graphics-{me}))
            self.doc['seen']|=me in compute
            need(not ext-graphics,'external compute')
            if self.external is None:self.external=ext
            self.doc['client_checks'].append([len(self.doc['samples']),0])
            return len(ext-self.external)
    return ActiveCheck

def sequence(doc):
    checks=doc['client_checks']
    expected=[]
    for i,s in enumerate(doc['samples']):
        expected.extend([[i,0],[i,1]])
        if s['retry_bad']:
            expected.extend([[i,1],[i,0]])
    need(all(type(r) is list and all(type(x) is int for x in r) for r in checks)
         and expected==checks,'incomplete censuses')
    return len(checks)//2
