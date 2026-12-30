"""Local negative controls. No original measurements or external programs."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import gap_meter as g


def sample(i):
    t=i*g.N
    return [i,t,t+2,t+4,i*100000,400000,400000,0,t+8]


def rejected(rows):
    try:
        g.verify_local(rows,9)
    except ValueError:
        return
    raise AssertionError('bad sample accepted')


if __name__=='__main__':
    rows=[sample(k) for k in range(10)]
    g.verify_local(rows,9)
    for col,bad in [(0,6),(1,0),(2,0),(4,1),(5,399000),(6,399000),
                    (8,0),(8,3*g.N+60_000_000)]:
        changed=[r.copy() for r in rows]
        changed[3][col]=bad
        rejected(changed)
    # Left open, right closed. Counter difference uses only observed endpoints.
    a=g.inside(rows,0,8,8*g.N+8,0)
    b=g.inside(rows,0,8,8*g.N+8,1)
    g.need(a==[8,700000,14*g.N] and b==[6,500000,10*g.N],'boundary')
    g.need(g.deficit(a[1:])==4200*g.N,'units')
    g.need(g.deficit([401000,2*g.N])==-2*g.N,'negative contributions')
    print('Gap meter synthetic controls passed')
