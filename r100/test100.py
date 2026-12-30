"""Small exhaustive checks of rank bounds with ties, crossings and unequal lengths."""
from itertools import combinations_with_replacement,product
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from first100 import need,runbounds,contrast,enc
def cases():
    boxes=list(combinations_with_replacement(range(4),2))
    n=0
    for trio in product(boxes,repeat=3):
        q=[sorted(v) for v in product(*(range(a,b+1) for a,b in trio))]
        need([sorted(x) for x in zip(*trio)]==[list(map(fn,zip(*q))) for fn in [min,max]],'attainable bounds')
        n+=1
    fixed=[]
    for gap in product([-1,0,1,4,5],repeat=5):
        seq=runbounds(gap);positive=set()
        for a,b,m,t,y in seq:
            need(m==min(gap[a-1:b])==gap[t-1] and 4*y<m<=4*(y+1),'strict order')
            positive.update(range(a,b+1))
        need(positive=={i+1 for i,h in enumerate(gap) if h>0},'zero or negative')
        fixed.append([gap,seq])
    def fake(a,b):
        return {k:[a,b] for k in ['exits','starts','global_exits']}|{'cycles':[4,8]}
    r=contrast(fake([4,6,7],[5,8,10]),[fake([1,1],[3,5]),fake([0,4,4],[2,6,6])])
    need(r['exits']['bounds']==[[4,3],[6,6]] and r['exits']['positive']==[[1,1,1,1,0]],'shortest')
    if sys.argv[1:]==['--pipe']:print(enc(fixed).decode())
    else:print('Interval boxes',n,'gap tests',len(fixed))
if __name__=='__main__':cases()
