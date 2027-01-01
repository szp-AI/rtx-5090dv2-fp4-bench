"""Exercise the three real profile controllers together without opening a GPU context."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from parents131 import check,large,split,a,b,need,P,ROOT
import profile130 as fixture
def loaded():
    paths=[ROOT]+list(P.values())+[Path(__file__).resolve().parent]
    modules=[]
    for mod in sys.modules.copy().values():
        f=getattr(mod,'__file__',None)
        if f and any(Path(f).resolve().is_relative_to(p) for p in paths):modules.append(mod)
    return modules
def test():
    before=check()
    need(Path(fixture.__file__).resolve()==P[130]/'profile130.py','test location')
    modules=loaded()
    need(not fixture.unresolved(modules),'unresolved globals')
    import test118,test130
    groups=[]
    for k,core,runner,program in [(106,large.core,a.s,test118.test106),('trial',split.core,b.runner,test130.trials),
                                  (113,large.core,a.t,test118.test113)]:
        z=program.full()
        groups.append(fixture.verify(core,runner,k,z))
    need(groups==[192,96,96] and before==check(),'joint controllers')
    print('CPU only. Static modules',len(modules),'ranges',groups,'four injected failures per controller')
if __name__=='__main__':test()
