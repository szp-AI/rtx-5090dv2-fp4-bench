"""Offline exhaustive checks and archived occupancy replay."""
from itertools import combinations_with_replacement
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from warp_bounds import H, READY, minimum, witness, all_high, report, need


def small():
    # Brute-force each possible multiset on a deliberately tiny model.
    # Compute the answer by counting qualifying cycles in every multiset,
    # independently of the aggregate algorithm.
    cap, tested = 5, 0
    states = [(w,r) for w in range(1,cap+1) for r in range(w+1)]
    for count in range(1,5):
        oracle = {}
        for seq in combinations_with_replacement(states,count):
            w = sum(k for k,_ in seq)
            r = sum(l for _,l in seq)
            for h in range(2,cap+1):
                for e in (*range(h),cap):
                    x = sum(u>=h and v<=e for u,v in seq)
                    key = (count,w,r,h,e,cap)
                    oracle[key] = min(x,oracle.get(key,count))
        for key,expected in oracle.items():
            measured,cert = minimum(*key)
            need(expected==measured==witness(cert,*key),'brute-force discrepancy')
            tested += 1
    print('brute force count/threshold cases:',tested)


def checks(root):
    rows = report(root)
    need(len(rows)==34,'range count')
    examples = {(d['tag'],d['side']) for d in rows if d['lower'][0][-1]}
    need(examples=={(tag,i) for tag in ('O2','O4','Q4','M4b8') for i in (0,1)},'above 24')
    for d in rows:
        low = d['lower']
        for col in zip(*low,strict=True):
            need(sorted(col,reverse=True)==list(col),'active threshold order')
        for row in low:
            need(row==sorted(row),'eligible threshold order')
        if d['tag']!='O2':
            continue
        a,w,r = d['A'],d['W'],d['R']
        args = (a,w,r,41,2,48)
        x,m = minimum(*args)
        need(x==low[H.index(41)][READY.index(2)]==(2049591978,2134321741)[d['side']], 'O2')
        need(witness(m,*args)==x and witness(all_high(*args),*args)==a, 'both witnesses')
        # Sensitivity only. Independently decrease W and increase R by
        # one percent, rounded against the bound, with A kept fixed.
        changed,_ = minimum(a,w*99//100,(101*r+99)//100,41,2)
        print('O2 side',d['side'],'min',x,'max',a,'adverse one percent',changed,
              'certificate',dict(m))
    for bad in ((0,0,0,41,2),(1,49,1,41,2),(1,20,21,41,2),(5,40.5,10,41,2),
                (True,3,2,41,2),(5,40,10,41,42)):
        try:
            minimum(*bad)
        except ValueError:
            continue
        raise AssertionError(bad)
    print('34 ranges x 20 cells, two alternate histograms per O2 range, six invalid inputs')


if __name__=='__main__':
    need(len(sys.argv)==2,'python -I -B test_warp.py RELEASE')
    small()
    checks(Path(sys.argv[1]).resolve())
