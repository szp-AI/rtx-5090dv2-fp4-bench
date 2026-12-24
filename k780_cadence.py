"""CPU-only description of slow intervals. Times are recorded in ns by the device.
List thresholds a priori for the second acquisition. Do not infer a vendor timer.
"""
from k780_windows_audit import load,need,ops,rates
import statistics as st
from collections import Counter
from itertools import product
import sys

def timing(rows,factor):
    raw=[line for row in rows for line in row['ns']]
    lengths=[b-a for line in raw for a,b in zip(line,line[1:])]
    typical=st.median(lengths)
    slow=[x for x in lengths if x>typical*factor]
    gaps,episodes=[],[]
    for line in raw:
        groups=[]
        for j,(a,b) in enumerate(zip(line,line[1:])):
            if b-a<=typical*factor:continue
            if groups and groups[-1][1]==j:groups[-1][1]+=1
            else:groups.append([j,j+1])
        centers=[]
        for i,j in groups:
            episodes.append(line[j]-line[i]-(j-i)*typical)
            centers.append((line[j]+line[i])/2)
        gaps.extend(y-x for x,y in zip(centers,centers[1:]))
    def quant(a):
        if len(a)<4:return []
        return [round(x/1e3,3) for x in st.quantiles(a,n=4,method='inclusive')]
    return dict(n=len(lengths),step_us=typical/1000,slow=len(slow),
                excess_pct=round(sum(x-typical for x in slow)/sum(lengths)*100,3),
                runs=len(episodes),excess_us=quant(episodes),pairs=len(gaps),interval_us=quant(gaps),
                near_1ms=round(sum(900000<=x<=1100000 for x in gaps)/len(gaps)*100,2) if gaps else None)

def report(obj,parts,repeat=False):
    need(obj['mode']=='idle','requires idle test')
    rows=[q for q in obj['rows'] if q['parts']==parts]
    keys=list(product(rates,[256,512],range(9)))
    need(Counter((a['mode'],a['nt'],a['rep']) for a in rows)==Counter(keys),'control coverage')
    for q in rows:
        scale=4 if repeat and q['mode']=='ffma' else 1
        need(q['ops_block']==scale*ops(q['mode'],q['nt']) and 0<q['event_ms']<550,'work or time')
        need(len(q['ns'])==len(q['ids'])==len(set(q['ids']))==170 and q['moved']==0,'SM map')
        need(all(len(v)==parts+1 and all(x<y for x,y in zip(v,v[1:])) for v in q['ns']),'non-monotone')
        need(min(a[-1] for a in q['ns'])>max(a[0] for a in q['ns']),'no common overlap')
    for mode,nt in product(rates,[256,512]):
        g=[q for q in rows if (q['mode'],q['nt'])==(mode,nt)]
        for factor in ([1.25,1.5,2] if '--sensitivity' in sys.argv else [1.5]):
            print(parts,mode,nt,factor,timing(g,factor))

if __name__=='__main__':
    report(load('idle_windows.json'),32)
    repeat=load('idle_repeat.json.gz')
    for p in (16,64):report(repeat,p,True)
