"""Separate -O1 traversal sweep matched to the -O3 sources."""
from pathlib import Path
import sys,itertools,gzip
from collections import Counter
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base))
import six_study as s
from stream_protocol import read,need,sha,encode
RAW=base/'six_compare.json.gz'
def signature(row):return [len(set(k)) for k in zip(*[r[:4] for r in row])]
def matched(items,baseline):
    primary=baseline['details']
    keys=[k for k in primary if not k.startswith('control_')]
    need(len(items)==len(keys)==540 and sorted(keys)==sorted(items),'same traversals')
    def hist(vals):return [list(z) for z in sorted(Counter(vals).items())]
    summary=[]
    for layout,u in itertools.product('hv',(16,32,64)):
        use=[k for k in keys if k.startswith(layout+'_') and k.endswith('_'+str(u))]
        need(len(use)==90,'family size')
        rows=[items[k] for k in use]
        for k in use:
            a=items[k];b=primary[k]
            need(len(a)==18 and a[:2]==b[:2] and a[2:4]!=b[2:4],'same source and PTX, changed result')
            need(a[9]==b[9]==6*u and a[12]==6 and a[5:8]==[0,0,0] and a[11]==3+a[14],'loaded chains')
            need(sum(n for k1,n in a[15])==u*6 and sum(k1*n for k1,n in a[15])==u*36,'cyclic count')
        summary.append(dict(layout=layout,unroll=u,unique=signature(rows),loops=len(set(r[13] for r in rows)),
            fit=sum(r[4]<=64 for r in rows),registers=hist(r[4] for r in rows),
            minimum=hist(r[15][0][0] for r in rows),balanced=sum(r[15]==[[6,6*u]] for r in rows),
            moves=hist(r[14] for r in rows),pads=hist(r[10] for r in rows),
            extras=hist(items[k][10]+items[k][11]-primary[k][10]-primary[k][11] for k in use)))
    return dict(format='six-optimization-1',same=sha(encode(baseline)),summary=summary,details=items,
        actual_runs=0,selection=None,accepted=None)
def compile_data(cache,release):
    cases=s.sb.cases();keys=[k for k in cases if not k.startswith('control_')]
    q=s.sb.bind(release)[1]
    result={}
    for i in range(0,len(keys),12):
        batch=read(cache/('batch-%03d.json.gz'%i))
        need(sorted(batch)==sorted(keys[i:i+12]),'selection')
        for k,d in batch.items():result[k]=s.analyze(k,cases[k],d,q)
    return result
def main():
    baseline=read(s.FROZEN)
    need(s.proof(baseline['details'])==baseline,'baseline')
    if len(sys.argv)>1:
        items=compile_data(Path(sys.argv[1]),Path(sys.argv[2]))
        doc=matched(items,baseline)
        if '--write' in sys.argv:
            with RAW.open('xb') as f:f.write(gzip.compress(encode(doc),mtime=0))
    else:doc=matched(read(RAW)['details'],baseline)
    need(doc==read(RAW),'reproduced')
    print('Compared',len(doc['details']),'binaries with the same source and PTX. Host only.')
if __name__=='__main__':main()
