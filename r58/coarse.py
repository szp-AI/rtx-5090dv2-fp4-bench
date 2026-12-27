"""Two mathematical allocations of old counts. Neither is a hardware trace."""
from pathlib import Path
from itertools import accumulate
from heapq import heappush,heappop
from hashlib import sha256
import json,sys,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
from windows import base,goal,need,original,locked
period=1000000
unit=32768
segment=16384
def problem():
    pm,sets=original()['count'][1]
    raw=locked(base.parent/'r55/fp4_bins.json.gz','2bc53b3efac297ef0a18d775307b4e90c1e8e6a87712da0ce084be5c62bbb8d6')
    v=json.loads(gzip.decompress(raw))[1]
    need(v==[[b[0],b[3]] for b in pm] and len(v)==300,'same sample')
    ends=list(accumulate((r[0] for r in v),initial=0))
    cnt=[r[1] for r in v]
    index=next(i for i,r in enumerate(pm) if r[2]*100>=r[1]*99)
    delta=round(ends[index]-sum(x[0]*x[2]/x[1] for x in pm[max(0,index-2):index]))
    need(delta==40524,'time hypothesis')
    rows=[list(accumulate((x*32 for x in current),initial=delta)) for current in sets]
    intervals=[(l,r) for row in rows for l,r in zip(row[1:],row[2:])]
    # The first value in a row is a relative start, not a time increment
    # belonging to segment zero. Only the following 128 differences do work.
    need(len(intervals)==21760 and sum(cnt)==len(intervals)*segment,'counts')
    return ends,cnt,intervals
def pairs(t,c):
    keep=[];total=list(accumulate(c,initial=0))
    for i in range(len(c)):
        for j in range(i,len(c)):
            if t[j]-t[i+1]<period<=t[j+1]-t[i] and (total[j+1]-total[i])*unit>=goal*period:
                keep.append((i,j))
    return keep
def assign(parts,bins):
    # Split an integer number of instructions between a segment and a bin
    # only if the two have a positive-length intersection. Use earliest end
    # first. A full assignment itself proves feasibility in this relaxation.
    order=sorted(range(len(parts)),key=lambda i:parts[i][0])
    next_index=0;pending=[];edges=[]
    for b,(L,R,count) in enumerate(bins):
        need(type(count) is int and count>=0 and L<R,'bin')
        while next_index<len(parts) and parts[order[next_index]][0]<R:
            k=order[next_index]
            heappush(pending,(parts[k][1],k,segment));next_index+=1
        while count:
            need(pending,'unavailable work')
            end,k,unplaced=heappop(pending)
            need(end>L,'too late')
            sent=min(count,unplaced)
            edges.append((k,b,sent));count-=sent
            if unplaced>sent:heappush(pending,(end,k,unplaced-sent))
        need(not pending or pending[0][0]>R,'missed deadline')
    need(not pending and next_index==len(parts),'incomplete')
    return edges
def check(parts,bins,allocation):
    a=[0]*len(parts);b=[0]*len(bins)
    for i,j,w in allocation:
        need(0<=i<len(parts) and 0<=j<len(bins) and type(w) is int and w>0,'assignment')
        s,e=parts[i];l,r,_=bins[j]
        need(max(s,l)<min(e,r),'positive intersection')
        a[i]+=w;b[j]+=w
    need(a==[segment]*len(parts) and b==[x[2] for x in bins],'both margins')
    return len(allocation)
def split(t,c,over):
    out=[]
    # Select a 1 ms window or force a minimal shortfall before all contenders.
    for j,n in enumerate(c):
        l,r=t[j:j+2]
        if over and j==3:row=[(l,59385,0),(59385,r,n)]
        elif over and j==66:row=[(l,1059385,n),(1059385,r,0)]
        elif not over and j==3:row=[(l,56663,16116),(56663,r,n-16116)]
        else:row=[(l,r,n)]
        need(sum(x[2] for x in row)==n and row[0][0]==l and row[-1][1]==r,'coarse bin')
        out.extend(row)
    need(all(x[1]==y[0] for x,y in zip(out,out[1:])),'continuity')
    return out
def run():
    t,c,p=problem()
    need(pairs(t,c)==[(3,66)] and t[66]-period==56663,'unique surviving pair')
    aim=(period*goal+unit-1)//unit
    top=sum(c[3:67])
    need(top-aim==16115 and t[4]-t[66]+period==7372,'edge budget')
    examples=[]
    for over in [True,False]:
        bins=split(t,c,over)
        allocation=assign(p,bins)
        n=check(p,bins,allocation)
        if over:
            amount=sum(x for l,r,x in bins if 59385<=l and r<=1059385)
            need(amount==top and amount*unit>=goal*period,'above-threshold allocation')
        else:
            need((top-16116)*unit<goal*period,'all survivors excluded')
        examples.append(dict(over_in_relaxation=over,pieces=n))
    return dict(threshold=aim,total=top,other_total_bound_for_pair=top-16116,
        interior=sum(c[4:66]),edge_ns=7372,required_edge=aim-sum(c[4:66]),examples=examples)
if __name__=='__main__':print(json.dumps(run(),separators=(',',':')))
