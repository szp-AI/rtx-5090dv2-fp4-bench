from pathlib import Path
import sys,json,unittest,random,itertools
sys.path.insert(0,str(Path(__file__).resolve().parent))
import flag_windows as f
def fixtures():
    rng=random.Random(30209)
    for flags in itertools.product([0,1],repeat=7):
        s=10**9
        elapsed=8*s
        data=[]
        for i in range(80):
            a=i*s//10
            data.append([a,a+8*10**7,a+9*10**7,rng.randrange(60*10**6,80*10**6)])
        samples=[]
        for i,b in enumerate(flags):
            lo=(i+1)*s-rng.choice([0,10**7])
            hi=(i+1)*s+rng.choice([0,10**7])
            samples.append([lo,hi,b,2900-i,40+i])
        yield data,samples,elapsed,[1,2,3,4,6],f.scan(data,samples,elapsed,[1,2,3,4,6])
class Test(unittest.TestCase):
    def test_direct(self):
        for rows,s,elapsed,widths,d in fixtures():
            self.assertEqual(sum(d['clear_runs']),len(s)-d['set_count'])
            self.assertEqual(sum(x[2] for x in s),d['set_count'])
            self.assertEqual(d['initial_clear'],next((j for j,r in enumerate(s) if r[2]),len(s)))
            for w,r in zip(widths,d['windows']):
                counts=dict.fromkeys(f.LABELS,0)
                for j in range(elapsed//f.NS-w+1):
                    a=j*f.NS;b=a+w*f.NS
                    before=[k for k,x in enumerate(s) if x[1]<=a]
                    after=[k for k,x in enumerate(s) if x[0]>=b]
                    if not before or not after:counts['uncovered']+=1;continue
                    flags={x[2] for x in s[max(before):min(after)+1]}
                    counts['set' if flags=={1} else 'clear' if flags=={0} else 'mixed']+=1
                self.assertEqual(counts,r['counts'])
    def test_bad(self):
        a,s,t,w,_=next(fixtures())
        for x in [s[::-1],s[:2]+s[1:],[[0,0,2,0,0]]]:
            with self.assertRaises(ValueError):f.scan(a,x,t,w)
if __name__=='__main__':
    if '--fixtures' in sys.argv:print(json.dumps(list(fixtures()),separators=(',',':')))
    else:unittest.main()

