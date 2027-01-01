"""Exploratory grouping of a single R78 allocation. All repetitions including uninstrumented ones."""
from pathlib import Path
from fractions import Fraction as F
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import core142 as c
from basis142 import historical,need,enc,HERE,plan
def part(rows):
    n=len(rows)
    e,a,t,r,w=[sum(z) for z in zip(*(v[1] for v in rows),strict=True)]
    span=sum(s for s,_ in rows)
    active=sum(F(s*x[1],x[0]) for s,x in rows)
    return dict(n=n,ns=span,weighted_active_floor_ns=int(active/n),
        weighted_remaining_floor_ns=int((span-active)/n),
        ratios_ppb=[x*10**9//y for x,y in [(a,e),(r,e),(r,a),(r,w),(t,a)]])
def analyze():
    data,h=historical(78)
    source=c.extract(78,data,h)
    rows=data['rows'][12:]
    need(len(rows)==2304,'all repetitions')
    groups=plan(78)['groups']
    pattern=[];items=[];tags=[]
    for j,(at,num,i,width,sequence) in enumerate(groups):
        need(num==j and at in (2*j,2*j+1) and not width,'matched turns')
        both=[4*j+1-at,at]
        for slot,t in enumerate(sequence):
            block=[rows[48*n+16*r+slot] for n in both for r in range(3)]
            for col,q in enumerate(block):
                need((q['index'],q['slot'],q['tag'],q['phase'])==
                    (i,slot,t,'profiled' if col==4 else 'plain'),'same input, turn and position')
            if t!='half':continue
            classes=[[q[key]<35000000 for q in block] for key in ('event_ns','inside_ns','wall_ns')]
            need(classes[0]==classes[1]==classes[2],'three clocks')
            pattern.append(classes[0])
            z=16*j+slot
            need(block[4]['event_ns']==source['events'][z],'profiled clock')
            tags.append(j)
            items.append((block[4]['event_ns'],source['counts'][z]))
    need(len(items)==96,'input groups')
    mixes=[row[:4]+row[5:] for row in pattern]
    fast=[x for x in items if x[0]<35000000]
    slow=[x for x in items if x[0]>=35000000]
    pair=[(a,b) for i,(ta,a) in zip(tags,items) for j,(tb,b) in zip(tags,items)
          if i==j and ta<35000000<=tb]
    return dict(source=h,cut_ns=35000000,fast=part(fast),slow=part(slow),
        by_position=list(map(sum,zip(*pattern,strict=True))),
        mixed_plain=sum(any(m) and not all(m) for m in mixes),
        mixed_all=sum(any(m) and not all(m) for m in pattern),
        flips=sum(m[3]==m[5]!=m[4] for m in pattern),
        pairs=len(pair),slow_lower=[sum(a[x]*b[y]>b[x]*a[y] for a,b in pair)
          for x,y in [(1,0),(3,0),(3,1),(3,4),(2,1)]])
if __name__=='__main__':
    info=enc(analyze())+b'\n'
    f=HERE/'bands142.json'
    if sys.argv[1:]==['--freeze']:
        with f.open('xb') as file:file.write(info)
    need(info==f.read_bytes(),'repeat analysis')
    print(info.decode().strip())
