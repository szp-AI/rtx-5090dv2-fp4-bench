"""Exhaustive small clocks and independent checks of the arbitrary-window bound."""
from pathlib import Path
from itertools import combinations_with_replacement,product
import sys,unittest,random,subprocess,json
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import work_envelope as w
def brute(rows,pad,work,rate):
    count=0;diff=[]
    for i,(_,e) in enumerate(rows):
        for j,(a,_) in enumerate(rows[i:],i):
            k=j-i+1
            d=(a-e-2*pad)*rate-k*work
            diff.append((d,k))
            if d<=0:count=max(count,k)
    tail=[d for d,k in diff if k>count]
    return dict(max_possible_launches=count,excluded_from_ns=count*work//rate+1,
        min_deficit_ops_for_larger_counts=str(min(tail)) if tail else None)
def check_width(rows,pad,width):
    total=max(x[1] for x in rows)+width
    return max(sum(a-pad<=y+width and b+pad>=y for a,b in rows) for y in range(total-width+1))
class TestBound(unittest.TestCase):
    def test_small(self):
        count=0
        for a,b in product(combinations_with_replacement(range(5),3),repeat=2):
            rows=list(zip(a,b))
            if any(x>y for x,y in rows):continue
            for p in (0,1):
                for width in (1,2,3):
                    self.assertEqual(w.bounds(a,b,width,p),check_width(rows,p,width))
                for work,rate in ((1,3),(2,3),(7,5)):
                    self.assertEqual(w.longest(a,b,p,work,rate),brute(rows,p,work,rate))
                    count+=1
        self.assertGreater(count,1000)
        print('Exhaustive integer envelopes',count)
    def test_independent(self):
        r=random.Random(98351)
        cases=[]
        for _ in range(600):
            n=r.randint(4,64);pad=r.randint(0,8)
            a=sorted(r.sample(range(n*16),n));b=sorted(t+r.randint(0,34) for t in a)
            rate=r.randint(1,2**22);work=r.randint(1,24*rate)
            rows=list(zip(a,b))
            out=w.longest(a,b,pad,work,rate)
            self.assertEqual(out,brute(rows,pad,work,rate))
            cases.append([rows,pad,work,rate,out])
        subprocess.run(['node','--permission','--allow-fs-read='+str(root),str(root/'work_envelope.cjs'),'--cases'],
                       input=json.dumps(cases).encode(),check=True)
    def test_tie(self):
        self.assertEqual(w.longest([0,10],[0,10],0,5,1)['excluded_from_ns'],11)
        self.assertEqual(w.longest([0,11],[0,11],0,5,1)['excluded_from_ns'],6)
        for a,b in (([1,0],[2,3]),([1,2],[4,2]),([2],[1]),([False],[1])):
            self.assertRaises(ValueError,w.longest,a,b,0,1,1)
if __name__=='__main__':unittest.main()

