"""Replay the finite slot certificate and test six consecutive replacements.
Use the optional arguments to compare freshly enumerated rows from both C11 paths.
This audit issues no GPU instructions.
"""
import sys
from collections import Counter
from itertools import combinations
from pathlib import Path
import gzip,hashlib
HERE=Path(__file__).resolve().parent
alphabet='ABCDEFGHIJKLMNOPQRSTUVWXYZabcd'
D=(6,8,15,22,24)
A=(6,12,16,20,24,27,30)
B=(6,10,14,18,22,26,29,30)
def check(x):
    if not x:raise ValueError('certificate')
def legal(t,floor):
    v=sorted(set(t))
    if len(v)!=6:return False
    d=[y-x for x,y in zip(v,v[1:]+[v[0]+30])]
    return all(sum(min(g,j) for g in d)>=n for j,n in enumerate(floor,1))
def slot(data):
    check(len(data)==3231 and data==sorted(set(data)))
    gaps=Counter();exceptions=Counter();first=Counter()
    all30=set(range(30))
    for line in data:
        x=[alphabet.index(k)for k in line]
        check(len(x)==60 and x[0]==0 and 1<=x[1]<=15)
        check(all(set(t)==all30 for t in (x[:30],x[30:],x[::2],x[1::2])))
        u=x+x[:10]
        for step,minimum in ((1,B),(2,A)):
            for i in range(60):check(legal(u[i:i+6*step:step],minimum))
        gaps[max(30+abs(i-x[:30].index(y)) for i,y in enumerate(x[30:]))]+=1
        exceptions[sum((x[i]-x[i-1])%30 not in D for i in range(60))]+=1
        first[x[1]]+=1
    check(gaps=={31:2,33:1844,35:1133,37:252} and first=={1:33,6:3,8:333,15:2862})
    check([exceptions[j] for j in range(7)]==[2,51,437,1373,1193,170,5])
    return max(exceptions)
def chain(S,unmoved,hist):
    # At the first substitution, normalize the moving member itself to zero.
    level=6-len(unmoved);hist[level]+=1
    for x in (unmoved if level else {0}):
        for d in D:
            other=S-{x}|{(x+d)%30}
            if legal(other,A):chain(other,unmoved-{x},hist)
def bridge():
    hist=[0]*7
    for rest in combinations(range(2,29),5):
        initial={0,*rest}
        if legal(initial,A):chain(initial,initial,hist)
    check(hist==[3431,1030,702,258,56,8,0])
    return hist
def main():
    raw=gzip.decompress((HERE/'slot_words.txt.gz').read_bytes())
    check(hashlib.sha256(raw).hexdigest()=='a4870478daf25199fd520da8fd896a663d782de178a11f54141181b0c750f68d')
    lines=raw.decode('ascii').splitlines()
    for name in sys.argv[1:]:check(Path(name).read_text('ascii').splitlines()==lines)
    high=slot(lines)
    result=bridge()
    check(high*6<60 and result[-1]==0)
    print('Slots, replacements, capacity and requirement',len(lines),result,high*6,60)
if __name__=='__main__':main()
