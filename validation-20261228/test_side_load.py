"""CPU-only controls for same-engine row grouping. Synthetic example names only."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import side_load as sl

def key(proc,adapter=99,group=0,label='3d',node=0):
    return f'pid_{proc}_luid_0x00000000_0x{adapter:08x}_phys_{node}_eng_{group}_engtype_{label}'
def run():
    bind=99,{1,99}
    rows={key(110):(0,90.125),key(111):(0,1.25),key(112):(1,0.125),
          key(113):(0,0.5),key(110,1):(1,98),key(115,99,1,'copy'):(0,12.5),
          key(202,1,0,'compute'):(0,60)}
    def check(x,peers={110,111}):return sl.same(x,bind,peers)
    assert check(rows)==(0,91375000,625000)
    assert check(dict(reversed(list(rows.items()))))==check(rows)
    assert check(rows,{110})==(0,90125000,1875000)
    assert check({**rows,key(110):(0,0),key(111):(1,0)})==(0,0,625000)
    tests=[(rows,set()),(rows,{110,111,112,113}),({},set()),
           ({key(110,1):(0,4)}, {110}), ({key(100,99,0,'copy'):(0,4)}, {100})]
    for name,value in [(key(110,1,1,'3d'),(0,-1)),(key(321),(2,3)),(key(113),(0,float('nan'))),
           (key(119,99,1),(1,3)),(key(111,99,0,'compute'),(1,1)),(key(114,99,0,'copy'),(0,1)),
           (key(190,7),(0,10)),(key(211,99,0,'3d',1),(0,0)),(key(112),(0,1e5)),('unknown',(1,1))]:
        tests.append(({**rows,name:value},{110,111}))
    for d,p in tests:
        try:check(d,p)
        except (RuntimeError,ValueError,AssertionError):pass
        else:raise AssertionError('bad row set accepted')
    print('Synthetic grouping controls 4 /',len(tests))
if __name__=='__main__':run()
