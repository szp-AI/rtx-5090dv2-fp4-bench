"""Check the exact metric names in the built-in single-pass sets. No device calls."""
from pathlib import Path
import sys,os,json,ctypes as c
sys.path.insert(0,str(Path(__file__).resolve().parent))
from plan import layout,param,metrics,chip,libs,need,sha,here,S,U,P,I
labels=layout('labels',S,U,c.POINTER(S))
members=layout('members',S,S,U,U,c.POINTER(U),P)
def examine(lib):
    def call(name,x):
        fn=getattr(lib,'cuptiProfilerHost'+name)
        fn.argtypes=[c.POINTER(type(x))];fn.restype=I
        ret=fn(c.byref(x))
        need(ret==0,name+str(ret))
        return x
    device=chip.encode('ascii')
    n=call('GetSinglePassSets',param(labels,device)).x1
    need(0<n<1000,'presets')
    names=(S*n)()
    v=call('GetSinglePassSets',param(labels,device,n,names))
    need(v.x1==n and set(names) and len(set(names))==n,'names')
    out=[]
    for name in names:
        need(name,'empty')
        t=call('GetMetricsInSinglePassSet',param(members,device,name))
        need(0<t.x2<=100000 and 0<t.x3<16777216,'buffers')
        indices=(U*t.x2)()
        b=c.create_string_buffer(t.x3)
        data=call('GetMetricsInSinglePassSet',param(members,device,name,t.x2,t.x3,indices,c.cast(b,P)))
        need(data.x2==t.x2 and data.x3==t.x3,'size change')
        raw=b.raw
        need(all(0<=ofs<len(raw) for ofs in indices),'offset')
        q=[raw[ofs:raw.index(0,ofs)].decode('ascii') for ofs in indices]
        need(all(q),'name')
        hits=[k for k,m in metrics.items() if any(m in z.split('.') for z in q)]
        out.append(dict(n=len(q),unique=len(set(q)),exact=hits,mentions_tensor=sum('tensor' in z for z in q)))
    return out
if __name__=='__main__':
    need(sys.platform=='win32' and c.sizeof(P)==8 and len(sys.argv)==2,'trusted local CUPTI directory')
    folder=Path(sys.argv[1]).resolve()
    for name,h in libs.items():need(sha(folder/name)==h,'library '+name)
    with os.add_dll_directory(str(folder)):
        rows=examine(c.WinDLL(str(folder/next(iter(libs)))))
    print(json.dumps(rows,indent=2))
