"""Exhaustive tiny clocks. Includes ties, empty seconds and nonmonotone widths."""
from pathlib import Path
import sys,itertools,copy
sys.path.insert(0,str(Path(__file__).resolve().parent))
import day_replacement as d
def exhaustive():
    rows=0
    for size in range(1,7):
        for seconds in itertools.product(range(3),repeat=size):
            spans=[(j-i,sum(seconds[i:j])) for j in range(1,size+1)for i in range(j)]
            for rate in (4,7,19):
                costs=[rate-x*17 for x in seconds]
                score=[(0,0)]+[(w,w*rate-m*17)for w,m in spans]
                for threshold in [0,1,2,4,9]:
                    raw=[w for w,x in score if x>=threshold*17]
                    width=min(raw)if raw else None
                    prev=max(x//17 for w,x in score if width is None or w<width)if width!=0 else None
                    best=None if width is None else max(x//17 for w,x in score if w<=width)
                    d.need(d.bracket(costs,threshold*17,17)==[width,prev,best],'all widths')
                    rows+=1
    d.need(rows==16380,'tiny size')
    return rows
def corruption(q):
    changed=[]
    def fail(key,fun):
        x=copy.deepcopy(q)
        fun(x,x['rows']['fixed'],x['results'][0])
        try:d.verify(x)
        except ValueError:changed.append(key)
        else:raise AssertionError(key)
    for k,v in [('unit',2**53+1),('goal',3836),('live_changes',1),('settlement',True)]:
        fail(k,lambda x,r,s:x.update({k:v}))
    for k in ['confirmed','accepted','meter_seconds','area_tenths']:
        fail(k,lambda x,r,s:r.update({k:0}))
    fail('smaller width',lambda x,r,s:s['times'][1].__setitem__(2,1))
    fail('incorrect rates',lambda x,r,s:s['replace'][1].__setitem__(3,0))
    fail('dropped low',lambda x,r,s:r['both'].__setitem__(3,0))
    fail('omitted interval',lambda x,r,s:r['caps'][1][0].__setitem__(1,1204))
    # Changing both the raw aggregate and summary must still fail when
    # inconsistent with the fixed-width witnesses.
    def tamper(x,r,s):
        r['caps'][2][0]=[86400,12,1204];x['results']=d.summary(x['rows'])
    fail('coordinated',tamper)
    return len(changed)
if __name__=='__main__':
    data=d.read(Path(sys.argv[1])if len(sys.argv)>1 else d.F)
    d.verify(data)
    print('Small exhaustive cases',exhaustive(),'modified aggregates rejected',corruption(data))
