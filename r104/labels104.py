"""Signed, nonzero and injective C tags in units of one quarter."""
from pathlib import Path
import os,sys,json
for k in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS'):os.environ[k]='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
import design104 as d
from design104 import need,enc,digest,ROOT,HERE,WORDS
from build104 import bind
R101='cb8fbf1e0ee78cc6a218abcfdaa533d4f1072dcae44145c6829d819aab5db28e'
R86='db9e8f612469d50590c413b0f6f9cd87aff5e71ad55c6138fd146225eea7f3e0'
d.seal('r101',R101);d.seal('r86',R86)
sys.path.insert(0,str(ROOT/'r101'))
import route101
ROUTE=json.loads((ROOT/'r101/route101.json').read_bytes())
SIGN=(0,1,-1)
HALF=WORDS//2
BOUND=ROUTE['proof']['abs_bound']*65536+HALF
def sizes():
    q=d.schedule()
    def params(t):return sorted({n[0] for k,v in q.items() if d.function(k)==t for n in v}|{1})
    return {t:params(t) for t in ('carry','scalar')}
def make_c():
    import numpy as np
    direct=np.arange(-HALF,HALF,dtype='<i4')
    direct[HALF:]+=1
    need(direct[0]==-HALF and direct[-1]==HALF and np.all(direct!=0) and np.all(np.diff(direct)>0),'unique')
    a=direct.astype('<f4')*np.float32(.25)
    need(a.size==WORDS and BOUND<2**24 and np.array_equal(4*a,direct),'precise')
    x={1:a,-1:-a}
    for m in x.values():m.flags.writeable=False
    return x
def ref(short,n,sign,labels):
    import numpy as np
    need(type(n) is int and 0<n<=32768 and type(sign) is int and sign in SIGN,'case')
    z=short.reshape(-1)*np.float32(n)
    if sign:z+=labels[sign]
    need(z.size==WORDS and z.dtype==np.dtype('<f4') and z.flags.c_contiguous,'FP32')
    return z
def acquire(v):
    j,k=v['segment'],v['index']
    (x,y),short,long=route101.make(j,k)
    need([digest(memoryview(r)) for r in [x,y,short,long]]==v['hashes'],'route reference')
    return (x,y),short,long
def tests():
    import numpy as np
    args=sizes();lengths=sorted(set().union(*args.values()))
    need(set(args['scalar']).issubset(args['carry']),'subset')
    labels=make_c();samples=[];checked=0
    for v in ROUTE['samples']:
        _,short,long=acquire(v)
        # Compute integer quarter units independently of all additions.
        units=np.rint(short.reshape(-1)*2).astype('<i4')
        need(np.all(units!=0) and np.max(np.abs(units))<209,'signal')
        outcomes=[]
        for n in lengths:
            base=units*(2*n)
            tests=[ref(short,n,s,labels) for s in SIGN]
            if n==32768:need(np.array_equal(tests[0].view('<u4'),long.reshape(-1).view('<u4')),'original')
            a,b,c=tests
            need(np.array_equal(base,4*a) and np.array_equal(b+c,2*a) and np.array_equal(b-c,2*labels[1]),'separation')
            need(np.all(b!=c) and np.all(a!=b) and np.all(a!=c),'distinct')
            need(all(not np.any(t.view('<u4')==0x80000000) for t in tests),'positive zero')
            outcomes.append([digest(memoryview(t)) for t in tests])
            checked+=WORDS*3
        samples.append([v['segment'],v['index'],outcomes])
    need(len(samples)==28,'coverage')
    return dict(device_run=False,credit=0,sizes=args,signs=list(SIGN),lengths=lengths,
        input_digests=[digest(memoryview(labels[k])) for k in SIGN[1:]],max_quarter_units=BOUND,
        coordinates=samples,reference_words=checked,code_range=[-HALF,HALF],zero_excluded=True)
if __name__=='__main__':
    need(sys.argv[1:] in [[],['--write']],'argument')
    result=tests()
    print('Validation words',result['reference_words'],result['sizes'])
    print('labels',bind('labels104.json',enc(result)+b'\n',len(sys.argv)>1))