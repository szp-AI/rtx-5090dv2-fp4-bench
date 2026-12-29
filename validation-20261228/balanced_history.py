"""Two-treatment crossover with five joint and twenty marginal lags.
No timing inputs enter the run order. Independently enumerate every condition.
"""
from collections import Counter
from stream_protocol import need
DEPTH=5
LAGS=20
WARM=LAGS-DEPTH
COLUMNS=(63,21,9,27,1,3,40,7,11,26,60,23,31)
CONTEXTS=tuple(format(i,'05b') for i in range(32))
def cycles():
    taken=set();parts=[]
    for first in range(64):
        if first in taken:continue
        s=[];i=first
        while i not in taken:
            taken.add(i);s.append(i)
            i=((i*2%64)|(i>>5))^1
        need(i==first,'cycle')
        parts.append(s)
    need(sorted(map(len,parts))==[4]+[12]*5,'factor order')
    return parts
def length(size):
    return len(cycles())*WARM+64*(DEPTH+size)
def section(size,side,reverse):
    """The second visit reverses the order of blocks, preserving each physical history."""
    need(size in (3,8) and side in (0,1) and reverse in (0,1),'layout')
    def block(label):
        raw=''.join(str(((label&mask).bit_count()&1)^side) for mask in COLUMNS[:DEPTH+size])
        for j,b in enumerate(raw):
            yield dict(block=label,position=j-DEPTH,bit=int(b),
                       history=raw[j-DEPTH:j] if j>=DEPTH else None)
    result=[]
    for orbit in cycles()[::-1 if side^reverse else 1]:
        body=[row for code in orbit[::-1 if side^reverse else 1] for row in block(code)]
        result.extend(dict(q,position=i-WARM-DEPTH,history=None) for i,q in enumerate(body[-WARM:]))
        result.extend(body)
    audit(result,size)
    return result
def audit(rows,size):
    need(len(rows)==length(size),'section length')
    bits=''.join(str(q['bit']) for q in rows)
    need(len(bits)==len(rows) and set(bits)==set('01'),'binary arms')
    for j in range(size):
        samples=[i for i,r in enumerate(rows) if r['position']==j]
        need(len(samples)==64 and min(samples)>=LAGS,'physical history missing')
        need(all(rows[i]['history']==bits[i-DEPTH:i] for i in samples),'incorrect history label')
        need(len({bits[i-DEPTH:i+1] for i in samples})==64,'history and current treatment')
        for k in range(1,LAGS+1):
            x=Counter(bits[i-k]+bits[i] for i in samples)
            need(len(x)==4 and set(x.values())=={16},'imbalanced single lag')
    return True
def require_mirrors(a,b,size):
    for z in [a,b]:audit(z,size)
    for j in range(size):
        bybit=[{r['block']:i for i,r in enumerate(z) if r['position']==j} for z in [a,b]]
        need(all(set(p)==set(range(64)) for p in bybit),'factor coverage')
        need(len({sum(p[t] for p in bybit) for t in range(64)})==1,'mirror slope')
        need(all(a[bybit[0][i]]['bit']==b[bybit[1][i]]['bit'] for i in range(64)),'mirror identity')
