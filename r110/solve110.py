"""All real common clock shifts in the positive-overlap, integer-mass model."""
from pathlib import Path
from collections import Counter
from heapq import heappush,heappop
from hashlib import sha256
import sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r108').is_dir() else HERE.parent/'release'
R108='08dfefbbfe8d6b6b816b7ae94f7fdca0f4e29a6ee539fd939726ebeccda28841'
def need(t,s):
    if not t:raise ValueError(s)
def pin():
    d=ROOT/'r108';buf=(d/'SHA256SUMS').read_bytes()
    need(sha256(buf).hexdigest()==R108,'index')
    for line in buf.decode('ascii').splitlines():
        h,name=line.split('  ')
        q=d/name
        need(name==q.name and q.is_file() and not q.is_symlink() and
             sha256(q.read_bytes()).hexdigest()==h,'parent')
pin()
sys.path[:0]=[str(HERE),str(ROOT/'r108')]
import span108 as span
from plan103 import match102
def possible(jobs,edges,values,early,late):
    """Accept (job,bin) if bin_left <= end+early and bin_right >= start+late."""
    heap=[];j=0
    for i,v in enumerate(values):
        while j<len(jobs) and jobs[j][0]+late<=edges[i+1]:
            _,e,w=jobs[j];heappush(heap,(e+early,w));j+=1
        while v:
            if not heap:return False
            deadline,w=heappop(heap)
            if deadline<edges[i]:return False
            if w>v:heappush(heap,(deadline,w-v))
            v=max(0,v-w)
    return j==len(jobs) and not heap
def shifts(parts,edges,values,unit):
    hull=match102.prefix(parts,edges,values,unit)['open_ns']
    jobs=sorted((s,e,n*unit) for (s,e),n in Counter(parts).items())
    found=[]
    def fits(a,b):return possible(jobs,edges,values,a,b)
    def walk(l,h):
        if l>=h:return
        if fits(l,h):
            if found and found[-1][1]==l and fits(l-1,l+1):
                found[-1][1]=h
            else:found.append([l,h])
            return
        # All strict inequalities change only at integer endpoints.
        # An allocation at any real d inside gives a feasible relaxed graph.
        if h-l==1 or not fits(h-1,l+1):return
        m=(l+h)//2
        walk(l,m);walk(m,h)
    walk(*hull)
    return dict(prefix_ns=hull,open_ns=found,width_ns=sum(b-a for a,b in found))
def subset(inside,outside):
    j=0
    for a,b in inside:
        while j<len(outside) and outside[j][1]<=a:j+=1
        if j==len(outside) or outside[j][0]>a or outside[j][1]<b:return False
    return True
