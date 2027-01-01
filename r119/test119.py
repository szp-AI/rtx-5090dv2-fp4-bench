"""Perturb individual transfer descriptors without loading a device."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import inspect119 as a,rotate119 as r
from rotate119 import need
def reject(f,*args):
    try:f(*args)
    except ValueError:return 1
    raise ValueError('missing rejection')
def run():
    total=0
    for m in (0,1,3,6):
        src,pages=a.fake(m)
        plans=r.build(src,pages,m)
        for i in range(360):
            k,t=r.coordinates(m,i)
            q=plans[k,t]
            need(a.decode(src[k],pages[k],q,m,t) is not None,'job')
            total+=reject(a.decode,src[(k+1)%6],pages[k],q,m,t)
            total+=reject(a.decode,src[k],pages[(k+1)%6],q,m,t)
            if m:total+=reject(a.decode,src[k],pages[k],q,m,(t+1)%30)
        for step in range(30):
            s,t=step%6,(17*step)%30
            q=plans[s,t]
            for item in q[step]:
                for field in item:
                    save=field.value
                    for delta in (-1,1):
                        field.value=save+delta
                        total+=reject(a.decode,src[s],pages[s],q,m,t)
                    field.value=save
            need(a.decode(src[s],pages[s],q,m,t) is not None,'restore')
            shifted=list(q)
            shifted[step]=shifted[step][:-1]
            total+=reject(a.decode,src[s],pages[s],shifted,m,t)
        for i in [-1,False,1.5,2**53]:total+=reject(r.rotation,m,i)
        pages[3].ctypes.data=pages[2].ctypes.data+16
        total+=reject(r.build,src,pages,m)
        src,pages=a.fake(m)
        src[3].dst.value=src[2].dst.value+16
        total+=reject(r.build,src,pages,m)
    for fold in [-1,2,4,5,True]:total+=reject(r.rotation,fold,0)
    print('Four layouts and 1440 job positions, rejected',total,'changes.')
if __name__=='__main__':run()
