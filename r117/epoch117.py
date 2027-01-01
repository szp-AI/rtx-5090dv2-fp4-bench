"""Supervise one monitored acquisition and keep the local board seal separate from the data."""
from pathlib import Path
import hmac
from bind117 import Scope,require,sha,enc
from engine117 import Source,review
def evidence(data,target,management,current):
    checks=review(target,data['paired_queries'])
    require(type(management) is int and management==len(data['samples'])+5 and
        type(current) is int and current==2,'identity check count')
    return dict(management=management,context=current,observations=target,summary=checks)
def audit(info,data):
    require(type(info) is dict and set(info)=={'observations','summary','management','context'},'scope fields')
    want=evidence(data,info['observations'],info['management'],info['context'])
    require(enc(want)==enc(info),'scope verification')
    return want['summary']
class Epoch:
    def __init__(self,path,eng):
        self.bound=Scope(path)
        self.source=Source(eng,self.bound)
        self.watch=None
        self.ended=False
    def bind(self,watch):
        require(self.watch is None and self.bound.management_checks==1 and not watch.doc['samples'],'bind order')
        self.watch=watch
        self.bound.check(watch.dll,watch.h)
        guard=watch.guard
        def checked(force=False):
            z=guard(force)
            if z is not None:self.bound.check(watch.dll,watch.h)
            return z
        watch.guard=checked
    def mark(self,last):
        w=self.watch
        require(type(last) is bool and not self.ended and len(w.doc['samples'])>=12 and
            not w.doc['final_check'] and not w.doc['after_release'],'outside context interval')
        require(self.bound.passes==int(last) and bool(w.doc['rows'])==last,'context boundary')
        self.bound.current(w)
        if last:self.ended=True
    def finish(self):
        require(self.ended and self.watch.doc['after_release'] and self.watch.doc['final_check'] and
            self.watch.doc['seen'] and self.bound.passes==2,'incomplete interval')
        self.source.finish(self.watch.doc)
        self.bound.final()
        return evidence(self.watch.doc,self.source.rows,self.bound.management_checks,self.bound.passes)
def note(scope,kind,sources):
    require(type(kind) is str and kind and type(sources) is list and sources and
            all(type(z) is bytes and z for z in sources),'seal input')
    return scope.stamp(enc(dict(kind=kind,parts=[sha(z) for z in sources])))
def local_file(path):
    f=Path(path)
    require(f.name.endswith('.private') and f.parent.is_dir() and not f.is_symlink(),'local destination')
    return f
def link(scope,path,kind,sources):
    h=note(scope,kind,sources)
    with local_file(path).open('xb') as fp:fp.write(h)
    verify(scope,path,kind,sources)
def verify(scope,path,kind,sources):
    f=local_file(path)
    require(f.stat().st_size==32 and hmac.compare_digest(f.read_bytes(),note(scope,kind,sources)),'local binding differs')
