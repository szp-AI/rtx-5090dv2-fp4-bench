"""All admissible physical relabelings under two existing schedules.
Deduplicate reflection and global physical shift. Never deduplicate starting times.
"""
from pathlib import Path
import sys
from collections import Counter
from functools import lru_cache
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE if (HERE/'burst_opt.py').is_file() else HERE.parent/'public'))
from burst_opt import b,require,curve,score,dump,incidence
def restricted(name):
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
    rows=Counter()
    def words(step):
        c=b.OFFSETS[name]
        return sorted({tuple(sorted((j//12+c[j%12])%30 for j in range(i,i+6*step,step)))for i in range(360)})
    fixed,marked=map(words,(6,12))
    @lru_cache(None)
    def cost(mask):
        return score(curve(1,[13*i for i in range(30)if mask>>i&1]))
    def bottom(ws,w):
        return min(cost(w[a]|w[b]|w[c]|w[d]|w[e]|w[f])for a,b,c,d,e,f in ws)
    answer=dict(geometry=0,admissible=0)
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
            if not r:return
            if r<low:low=r
        answer['admissible']+=1
        rows[bottom(fixed,where),bottom(marked,where)]+=1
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
    answer['histogram']=sorted([i,j,n]for (i,j),n in rows.items())
    require(answer['admissible']==answer['geometry']==32768,'bounds')
    return answer

if __name__=='__main__':
    rows={k:restricted(k)for k in ('first180','tight31')}
    raw=dump(rows)+b'\n'
    path=HERE/'reuse_bounds.json'
    if sys.argv[1:]==['--write']:
        with path.open('xb')as f:f.write(raw)
    else:require(len(sys.argv)==1,'arguments')
    require(path.read_bytes()==raw,'independent count')
    print(rows)
