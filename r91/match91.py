"""Offline checks for matched launches under a declared finite-history model."""
from pathlib import Path
from itertools import combinations,permutations
from fractions import Fraction as F
from math import prod,ceil
import json,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from fault91 import TAGS,ORDER,trace,plan,sign,need,sha,enc,HERE,NOM,AMPLITUDES,CLOCKS
COEF=(-3,11,-33,25)
SLOTS=(12,17,22,23)
def rule():
    # 2*(x-17)^2/25 - 1 is bounded by 1 on [12,22]. Its value at
    # 23 is 47/25. Any linear contrast normalized at 23 and canceling
    # quadratic drift therefore has L1 norm at least 1 + 47/25.
    g=lambda j:2*(j-17)**2-25
    need(max(abs(g(j)) for j in range(12,23))==25 and g(23)==47,'dual')
    need([j for j in range(12,23) if abs(g(j))==25]==[12,17,22],'contact points')
    need(all(sum(w*j**d for w,j in zip(COEF,SLOTS))==0 for d in range(3)),'moments')
    need(sum(map(abs,COEF))==25+g(23) and COEF[-1]==25,'norm')
    candidates=[]
    for pts in combinations(range(12,23),3):
        w=[-prod(F(23-i,j-i) for i in pts if i!=j) for j in pts]+[F(1)]
        candidates.append((sum(map(abs,w)),pts,w))
    candidates.sort()
    need(candidates[0]==(F(72,25),SLOTS[:3],[F(z,25) for z in COEF]) and candidates[1][0]>F(72,25),'solution')
    return dict(weights=list(COEF),slots=list(SLOTS),denominator=25,triples=len(candidates),lag=12,
         pair_gain=[144,25],threshold_ns=650000,first_bounded_error_ns=ceil(F(650000*25,144)))
def positions(tag,nt):
    # Same input, same 23 labels and same launch sizes in each triple.
    # Every measured arm is last once per row. All six probe orders appear.
    need(tag in range(2,8) and nt in (64,128,256),'target')
    orders=list(permutations((0,1,tag)))
    for i in range(6):
        for r in range(6):
            phase=(i+3*r+nt//64)%8
            step=(1,3,5,7)[(r+i+tag)%4]
            seq=[(phase+(p+ORDER[k])*step)%8 for p in range(3) for k in range(8)][:23]
            for rep,probe in enumerate(orders[(r+i)%6]):
                for j,x in enumerate(seq+[probe]):
                    yield (i,r,rep,j,x)
def contrast(times):
    need(len(times)==24 and all(type(v) is int and 0<v<2000000000 for v in times),'durations')
    return sum(w*times[k] for w,k in zip(COEF,SLOTS))
def limits(diffs):
    # Each contrast is 25 times the effect in nanoseconds. Removing the
    # largest one or two values gives the minimum retained unweighted mean.
    need(len(diffs)==6 and all(type(v) is int for v in diffs),'paired data')
    x=sorted(diffs)
    return [sum(x[:6-u])//((6-u)*25) for u in range(3)]
def parity(amp):
    src=trace('forward',amp);matches=0
    branch=[trace(k,amp) for k in ('even','odd')]
    for j in range(0,1152,8):
        alt=branch[(j//8)%2]
        u=src[j:j+8];v=alt[j:j+8]
        need([q['label'] for q in v]==[u[h]['label'] for h in (0,6,2,3,4,5,1,7)],'swap')
        for k in (0,1,6):
            need(u[k]['past']==v[k]['past'],'history')
            matches+=1
        for costs in ([0]*8,[60117*h-13000*(h%3) for h in range(8)]):
            def drift(k):return ((j//8)%5-2)*15000+((j*31)%4001-2000)*k
            delta={k:u[k]['wall_ns']-v[k]['wall_ns']+costs[u[k]['label']]-costs[v[k]['label']]+drift(k) for k in (0,1,6)}
            need(6*delta[1]-delta[6]-5*delta[0]==7*(costs[u[1]['label']]-costs[u[6]['label']]),'affine cancellation')
    return dict(matched=matches,rows=144,synthetic_cases=36)
def demo(tag,nt,amp,benefit):
    seq=list(positions(tag,nt));used=0;paired=0
    need(len(seq)==2592,'launch count')
    for t in range(0,len(seq),72):
        common=seq[t:t+23]
        i,r=seq[t][:2]
        z={}
        for rep in range(3):
            q=t+rep*24;s=seq[q:q+24]
            probe=s[-1][-1]
            need(probe not in z and [a[-1] for a in s[:-1]]==[a[-1] for a in common],'paired prefix')
            clocks=[]
            for clk in range(3):
                times=[]
                for a,b,c,j,x in s:
                    need((a,b,c)==(i,r,rep),'row position')
                    prev=[v[-1] for v in seq[max(0,q+j-12):q+j]]
                    if j in SLOTS:
                        need(len(prev)==12 and prev==[v[-1] for v in common[j-12:j]],'lag 12')
                        used+=1
                    tail=([0,1,2,3]+prev)[-4:]
                    bias=amp*sign(tail)
                    # Same function at the matched positions. Other terms
                    # can depend on input, row, slot and full lag-12 history.
                    arbitrary=(sum((k+5)*(u+1)**2 for k,u in enumerate(prev))*(j+13)+31*i+19*r)%97013-48000
                    drift=(rep-1)*(100000+3100*j-170*j*j)+(r+i)*3100+clk*500
                    times.append(NOM-10000*clk-((x==tag)*benefit)+bias+arbitrary+drift)
                clocks.append(contrast(times))
            z[probe]=clocks
        need(set(z)=={0,1,tag},'probes')
        for b in (0,1):
            for j in range(3):
                need(z[b][j]-z[tag][j]==benefit*25,'direct contrast')
                paired+=1
    return used,paired
def generate():
    cases=[];checks=0
    for tag in range(2,8):
        for nt in (64,128,256):
            order=list(positions(tag,nt))
            for i in range(6):
                block=order[432*i:432*(i+1)]
                probe=[v[-1] for v in block if v[-2]==23]
                need(sorted(tuple(probe[j:j+3]) for j in range(0,18,3))==list(permutations((0,1,tag))),'orders')
            sizes=[demo(tag,nt,amp,b) for amp in AMPLITUDES for b in (0,650000,800123)]
            checks+=sum(x[1] for x in sizes)
            cases.append(dict(tag=TAGS[tag],nt=nt,launches=len(order),plan=sha(enc(order)),
                    matched_positions=sum(x[0] for x in sizes),contrasts=sum(x[1] for x in sizes)))
    need(checks==23328,'sweep')
    return dict(device=False,assumed_history=12,measured_error_bound_ns=None,contrast=rule(),
        original_columns=[parity(amp) for amp in AMPLITUDES],designs=cases,checked=checks)
def main():
    raw=enc(generate())+b'\n';path=HERE/'match91.json'
    if sys.argv[1:]==['--record']:
        with path.open('xb') as f:f.write(raw)
    else:need(not sys.argv[1:],'mode')
    need(raw==path.read_bytes(),'frozen')
    print('Schedules',18,'direct synthetic contrasts',23328,'threshold sensitivity',rule()['first_bounded_error_ns'])
if __name__=='__main__':main()
