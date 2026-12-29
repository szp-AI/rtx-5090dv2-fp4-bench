import sys,unittest,copy
from random import Random
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import session_extension as e
class Extension(unittest.TestCase):
    def test_histograms(self):
        rng=Random(42817)
        def bins(a):
            return [min(a),[a.count(i) for i in range(min(a),max(a)+1)]]
        for i in range(140):
            a=[rng.randrange(0,21) for _ in range(1+i%43)]
            b=[rng.randrange(11,50) for _ in range(i%23+1)]
            self.assertEqual(e.union(bins(a),bins(b)),bins(b+a))
    def test_data(self):
        x=e.read(e.root/'session_extension.json')
        y=e.verify(x)
        self.assertEqual(y['confirmed']['total']['windows'],585979)
        self.assertEqual(y['all_replies']['extra']['maximum'],2708)
        for label in ('earlier','recent','added','dropped'):
            for i in range(5):
                damaged=copy.deepcopy(x);damaged[label][i]+=1
                self.assertRaises(ValueError,e.verify,damaged)
        for tag in e.KINDS:
            z=copy.deepcopy(x);z['groups'][tag][1][0]+=1
            self.assertRaises(ValueError,e.verify,z)
if __name__=='__main__':unittest.main()

