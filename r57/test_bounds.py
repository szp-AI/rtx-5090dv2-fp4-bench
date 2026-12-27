"""Brute force small timing problems and malformed observations with no device access."""
from pathlib import Path
import sys,random,copy,json,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
import bounds as b
def slow(parts,a,z,common,slack):
    low=[];high=[]
    for x in range(-2*common,2*common+1):
        d=x/2
        low.append(sum(a<=s+d-slack and e+d+slack<=z for s,e in parts))
        high.append(sum(a<e+d+slack and s+d-slack<z for s,e in parts))
    return [min(low)*b.unit,max(high)*b.unit]
def run():
    rng=random.Random(5768);cases=0
    for n in range(1,7):
        for trial in range(10):
            parts=[]
            for i in range(n):
                a=rng.randrange(-7,12)
                parts.append((a,a+rng.randrange(1,20)))
            for w in (1,2,5,12):
                for c in (0,1,2,5):
                    for e in (0,1,3,7):
                        want=slow(parts,1,1+w,c,e)
                        b.need(want==b.envelope(parts,1,1+w,c,e),'small sweep')
                        cases+=1
    b.need(b.envelope([(-5,0),(0,10),(10,12),(-5,13)],0,10,0,0)==[b.unit,2*b.unit],'edge equality')
    b.need(b.envelope([(0,1)],0,1,3,0)==[0,b.unit],'uncovered offset')
    d=b.load('fp4')
    sample=d['count'][0]
    edits=[([0,0,0],15999),([0,0,0],16034),([0,0,1],0),([0,0,2],2**31),
           ([0,0,3],1),([0,2,3],-1),([0,3,1],True),([0,4,1],1.25),
           ([1,0,0],-1),([1,0,1],0),([1,0,2],500000),([1,1,2],1.0),
           ([1,2],[]),([0,1],[]),([1],[]),([0],[])]
    for seq,x in edits:
        bad=copy.deepcopy(sample)
        v=bad
        for k in seq[:-1]:v=v[k]
        v[seq[-1]]=x
        try:b.check(*bad,'count')
        except ValueError:continue
        raise RuntimeError(str(seq))
    # Even a correct final total is insufficient if the order violates causality.
    test=b.prefix_check([(0,10),(100,110)],[0,1,2],[0,0,b.unit*2])
    b.need(test[0]>test[1],'inconsistent time axis')
    return dict(sweeps=cases,edits=len(edits))
if __name__=='__main__':
    print(run())
    d=b.run()
    record=b.base/'analysis.json.gz'
    stream=json.dumps(d,separators=(',',':')).encode()
    if len(sys.argv)>1:
        b.need(sys.argv[1:]==['--write'],'option')
        if not record.exists():
            with record.open('xb') as f:f.write(gzip.compress(stream,mtime=0))
    b.need(stream==gzip.decompress(record.read_bytes()),'retained analysis')
    print('Checked',len(d['rows']),'launches and',len(d['windows'])*len(d['rows'])*len(d['settings']),'endpoint bounds')
