"""Complete enumeration of four-arm rank reversals and corrupted summaries."""
from pathlib import Path
from itertools import permutations
import copy,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import choose_cycles as cc
def tiny():
    # Keep active counts and elapsed counts aligned, but allow every possible
    # ordering of active counters and timings. Independent inversion count.
    n=0
    for t in permutations(range(4)):
        for r in permutations(range(4)):
            z=[[100+j,210+j,100+t[i],200+t[i],100+t[i],200+t[i],None]for i,j in enumerate(r)]
            q=cc.rank({m:([z]if m=='I' else [])for m in cc.MODES},'minA')
            w=r.index(0)
            x=[r[t.index(i)]for i in range(4)]
            inv=sum(sum(y<v for y in x[i+1:])for i,v in enumerate(x))
            cc.need(q['choice']==[w] and q['places'][0][t[w]]==1 and
                    q['thresholds']['0']==[inv,6-inv,inv,inv,6-inv] and
                    q['totals'][0]==[100+t[w],100],'rank enumeration')
            n+=1
    return n
def negatives(doc):
    edits=[(['version'],2),(['qualification'],True),(['tensor_per_arm'],0),(['arms',1],'unknown'),
        (['matrix','I',0,0,0],False),(['matrix','P',1,1,6],None),(['matrix','S',1,2,6],5),
        (['matrix','M',1,0,4],2),(['matrix','M',0,1,3],500),(['matrix','W',0,0,0],2**53),
        (['matrix','M',1,1,0],doc['matrix']['M'][1][0][0]),
        (['study','rank','minA','places',0,0],1),(['study','rank','maxA','choice',3],88),
        (['study','holdout','minE','totals',1,0],0),(['study','rank','minP','by_input',1],999),
        (['study','rank','minA','thresholds','0',0],999),(['study','rank','minE','reverse',0],0),
        (['study','plain',0,0],0)]
    n=0
    for path,value in edits:
        q=copy.deepcopy(doc);d=q
        for v in path[:-1]:d=d[v]
        d[path[-1]]=value
        try:cc.verify(q)
        except ValueError:n+=1
        else:raise AssertionError(path)
    return n
if __name__=='__main__':print('Four-arm enumerations and corruptions',tiny(),negatives(cc.read(cc.FILE)))
