"""Checks for the descriptive memory-clock summaries only."""
import sys,unittest,copy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import memory_profiles as m
class Examples(unittest.TestCase):
    def test_summary(self):
        d=m.verify(m.read(m.base/'memory_profiles.json'))
        self.assertEqual(d['history']['total'],9138)
        self.assertEqual(sum(p['n'] for p in d['online'][0]['dv2'].values()),428)
        for place in range(4):
            x=copy.deepcopy(d)
            if place==0:x['online'][1]['state']['std']['digest']='bad'
            if place==1:x['history']['matches'][0]['median_diff_th']=0
            if place==2:x['history']['matches'][0]['cells_twentieths'][0][0]+=2
            if place==3:
                for z in x['online']:z['dv2']['low']['rates'][0][1]+=2
            self.assertRaises(ValueError,m.verify,x)
    def test_common_support(self):
        def row(i,mem,temp,r,version='a',power=400):return (i,version,[0,r,0,0,temp,0,power,mem,2800])
        y=[row(0,13801,46,2820),row(0,14001,46,2800),row(1,14001,50,2850),
           row(4,14001,47,2860),row(1,14001,46,None),row(0,14001,46,2980,'b'),row(0,14001,46,3100,power=405)]
        self.assertEqual(m.compare(y,False,False)['median_diff_th'],3)
        self.assertEqual(m.compare(y,True,False)['median_diff_th'],-2)
        self.assertEqual(m.compare(y,False,True)['median_diff_th'],-2)
        self.assertIsNone(m.compare(y[1:],False,False)['median_diff_th'])
if __name__=='__main__':unittest.main()
