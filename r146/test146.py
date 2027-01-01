"""An R144 mutation must not qualify a dual-stream candidate for further device work."""
from pathlib import Path
from base64 import b64encode
from copy import deepcopy
import sys,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
from base146 import inside,enc,need,p,version,select
import fixture144,review144
def edge_case(name):
    d=fixture144.payload(name)
    for row in d['rows']:
        if row['index'] in (3,4) and row['phase']=='fixed':
            if row['tag']=='Q':
                # Legitimate wall and event advantage at both inputs. At the
                # interior boundary the advantage is only 2.55 ms.
                total=112625000
                row['event_ns']=total;row['wall_ns']=total+20000
                row['begin_ns']=row['end_ns']-row['wall_ns']
                row['submit_ns']=row['begin_ns']+78000
                row['submitted_ns']=row['begin_ns']+1300000
                row['inside_ns']=row['end_ns']-row['submit_ns']
                row['spans']=[[total*i//4,total*(i+1)//4,total//4,total*(3-i)//4] for i in range(4)]
            elif row['tag']=='P/'+name:
                row['submitted_ns']=row['begin_ns']+1300000
    return d
def shift(d,delta=800000):
    row=d['rows'][132]
    need(row['tag']=='P/'+d['decision'] and row['index']==3,'test position')
    row['submit_ns']+=delta;row['inside_ns']-=delta
def rejects(fn):
    try:fn()
    except ValueError:return
    raise RuntimeError('expected rejection')
def boundaries(d):
    n=0
    for row in d['rows']:
        rr=row.copy()
        left=inside.minimum(rr)
        lo=(999*max(left[1:9:2])+999)//1000
        rr['submit_ns']=rr['end_ns']-lo
        rr['inside_ns']=lo
        rr['submitted_ns']=max(rr['submitted_ns'],rr['submit_ns']+1)
        need(rr['begin_ns']<rr['submit_ns']<rr['submitted_ns']<rr['end_ns'],'test order')
        need(0<=min(inside.checks(rr)[1:])<1000,'earliest possible')
        rr['submit_ns']+=1;rr['inside_ns']-=1
        need(min(inside.checks(rr)[1:])<0,'one ns short')
        n+=1
    return n
def main():
    need(sys.argv[1:] in ([],['--pipe']),'test mode')
    values=[]
    for key in p.HIGH:
        d=edge_case(key)
        initial=review144.review(d,d['witness'])
        need(not initial['score']['eligible'] and initial['score']['common']==[5,6,7,8],'reference result')
        rejects(lambda:select(initial['score'],d['device_capacity'],{}))
        bounds=inside.verify(d['rows'])
        count=boundaries(d)
        baseline=gzip.compress(enc(d),mtime=0,compresslevel=1)
        shift(d)
        second=review144.review(d,d['witness'])
        need(second['score']['eligible'] and second['score']['common']==[3,5,6,7,8],'original timing sensitivity')
        margins=inside.checks(d['rows'][132])
        need(margins[0]>0 and min(margins)<0,'post-submit constraint')
        rejects(lambda:inside.verify(d['rows']))
        values.append([key,b64encode(baseline).decode(),bounds,margins,count])
    if len(sys.argv)>1:print(enc(['synthetic only',version(),values]).decode())
    else:print('Independent schedules',len(values),'deadline crossings',sum(v[-1] for v in values),'deficits ps',[-min(v[-2]) for v in values])
if __name__=='__main__':main()
