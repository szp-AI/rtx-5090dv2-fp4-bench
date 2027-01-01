"""Conditional maximin search over physical relabelings of fixed twelve-offset plans.
All labels are slots in a host readback plan, with no device access.
"""
from functools import lru_cache
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from burst_audit import b,require,curve,score,dump

def incidence(c,q):
    answer=[]
    for i in range(12*q):
        r=[(j//12+c[j%12])%q for j in range(i,i+6)]
        require(len(set(r))==6,'distinct labels')
        answer.append(tuple(sorted(r)))
    return sorted(set(answer))
def large(name,target):
    windows=incidence(b.OFFSETS[name],30)
    full=(1<<30)-1
    win=[sum(1<<r for r in s)for s in windows]
    co=[full]*30
    for v,w in zip(windows,win):
        for k in v:co[k]&=~w
    @lru_cache(None)
    def allowed(mask):
        out=full
        for w in win:
            if not w&mask:
                out&=w
                if not out:return 0
        return out
    ref=curve(1,range(6))
    @lru_cache(None)
    def rate(mask):
        g=curve(1,[k*13 for k in range(30) if mask>>k&1])
        return score(g) if all(x>=y for x,y in zip(g,ref)) else 0
    answer=dict(geometry=0,at_least=0,better=0,threshold=target,distinct_sets=len(windows))
    def grade(row):
        if row[1]>row[-1]:return
        test=row[-6:]
        mask=sum(1<<r for r in test)
        for idx,t in enumerate(row[:6]):
            if not allowed(mask)&(1<<t):return
            mask^=(1<<test[idx])|(1<<t)
        answer['geometry']+=1
        where=[0]*30
        for i,k in enumerate(row):where[k]=1<<i
        low=13950
        for u,v,w,x,y,z in windows:
            r=rate(where[u]|where[v]|where[w]|where[x]|where[y]|where[z])
            if r<target:return
            if r<low:low=r
        answer['at_least']+=1
        answer['better']+=int(low>target)
    def dfs(row,mask,last):
        length=len(row)
        if length==30:
            if co[row[-1]]&1:grade(row)
            return
        available=co[row[-1]]&~mask
        if length>=6:
            available&=allowed(last)
            last^=1<<row[-6]
        while available:
            bit=available&-available;available^=bit
            row.append(bit.bit_length()-1)
            dfs(row,mask^bit,last^bit)
            row.pop()
    dfs([0],1,1)
    require(answer['at_least'] and not answer['better'],'threshold')
    return answer
def small():
    name='three';windows=incidence(b.OFFSETS[name],10)
    # Every rotation must give at least 27 of 30 groups for two adjacent ends.
    # Thus each six-label set can miss at most one edge of the 10-cycle.
    lost=[sum(1<<i for i,v in enumerate(windows)if j not in v) for j in range(10)]
    count=dict(geometry=0,at_least=0,better=0,threshold=13503,distinct_sets=len(windows))
    def rec(seq,free,m):
        if not free:
            if seq[1]>seq[-1]:return
            edge=lost[0]&lost[seq[-1]]
            if edge&m:return
            count['geometry']+=1
            count['at_least']+=1
            count['better']+=int((m|edge)==0)
            return
        for j in free:
            edge=lost[j]&lost[seq[-1]]
            if not edge&m:rec(seq+[j],free-{j},m|edge)
    rec([0],set(range(1,10)),0)
    require(count['at_least'] and not count['better'],'three group bound')
    return count
def results():
    return dict(first180=large('first180',12027),tight31=large('tight31',12054),three=small())
if __name__=='__main__':
    out=results();print(out)
    file=b.HERE/'burst_opt.json'
    if sys.argv[1:]==['--write']:
        with file.open('xb') as f:f.write(dump(out)+b'\n')
    require(file.read_bytes()==dump(out)+b'\n','search totals')
