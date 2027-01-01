"""Synthetic PDH failures. Every invalid reading suppresses both load measurements."""
from pathlib import Path
import sys,os
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent/'public')]
from side_interval import Pair,require
def row(pid,d=7,entry=1,tag='3d'):
    return f'pid_{pid}_luid_0x00000000_0x{d:08x}_phys_0_eng_{entry}_engtype_{tag}'
def test():
    a,b=9001,9002
    if os.getpid() in (a,b):a+=10000;b+=10000
    def new():return Pair((7,{7,8}),{a})
    clean={row(a):(0,92.125),row(b):(1,1.125),row(9030,8):(1,6.5)}
    proper=[92125000,1125000]*2;old=new()
    require(old.add(clean,clean)==(proper,[0]*16),'start')
    tests=0
    fails=[(0xc0000bba,0),(0x800007d1,0),(1,float('nan')),(0,-.1)]
    for code in range(4):
        for group in range(3):
            for arm in (1,2,3):
                for fresh in (False,True):
                    name=[row(a),row(b),row(9030,8)][group]
                    q=new();v=dict(clean)
                    if fresh:
                        alt=[row(a,7,3,'copy'),row(9011),row(9031,8)][group]
                        actual_group=2 if group==0 else group
                        name=alt
                    else:actual_group=group
                    q.add(clean,clean);v[name]=fails[code]
                    data,loss=q.add(v if arm&1 else clean,v if arm&2 else clean)
                    expected=[0]*16
                    for i,m in enumerate([1,2]):
                        if arm&m:
                            expected[8*i+code]=1;expected[8*i+4]=int(fresh);expected[8*i+5+actual_group]=1
                    require(data is None and loss==expected and q.chain is None,'drop both')
                    require(q.add(clean,clean)==(proper,[0]*16),'new baseline')
                    tests+=1
    for c in [{row(a):(0,10)},dict(clean,**{row(9005,9):(1,.1)}),
              dict(clean,**{row(9003,7,2):(1,80)}),dict(clean,**{row(9004,7,1,'compute'):(0,0)}),
              dict(clean,**{'unknown':(1,0)})]:
        try:new().add(clean,c)
        except ValueError:continue
        raise ValueError('identity or schema')
    return tests
if __name__=='__main__':print(test(),'suppressed paired readings and five structural stops')
