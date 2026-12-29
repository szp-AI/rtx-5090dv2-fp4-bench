"""Tied arrivals, left-open boundaries, no-work days and forecasts."""
import unittest,sys,json,random
from pathlib import Path
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parent))
from window_counts import histogram,stats
def cases():
    r=random.Random(3837)
    for count in range(101):
        l=r.randint(-15,1);h=r.randint(5,55)
        seq=[r.randint(l-5,h+5) for _ in range(count)]
        for w in (1,2,h-l,r.randint(1,h-l)):
            q=Counter(sum(x-w<t<=x for t in seq) for x in range(l+w,h+1))
            yield seq,l,h,w,[min(q),[q[i] for i in range(min(q),max(q)+1)]]
class Distribution(unittest.TestCase):
    def test_combined(self):
        for seq,a,b,w,v in cases():
            x=histogram(seq,a,b,w)
            self.assertEqual(x,v)
            self.assertEqual(stats(x)['windows'],b-a-w+1)
        self.assertEqual(histogram([0,1,1,5,6],0,5,5),[3,[1]])
    def test_units(self):
        for n in (0,3836,3837,10000):
            self.assertEqual(stats([n,[15]])['pass_count'],15*int(n>=3837))
        for x in ([0,[]],[True,[1]],[1,[0,1]],[2,[3,0]],[2,[True]]):
            self.assertRaises(ValueError,stats,x)
if __name__=='__main__':
    if sys.argv[1:]==['--fixtures']:print(json.dumps(list(cases()),separators=(',',':')))
    else:unittest.main()

