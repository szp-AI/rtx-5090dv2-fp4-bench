"""Exhaustive coverage for errors visible at consecutive segment boundaries."""
from pathlib import Path
import sys
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parent))
import taps112 as t
from taps112 import need,enc,sha,FOLDS,UNIT,Q,B,PAD,HERE
def spans(m):
    # At each fixed strip, vary both endpoints. Mistakes repaired before the final read are included.
    base=Counter();all_inputs=Counter()
    by_input=[t.check(t.schedule(m,r),m,r) for r in range(6)]
    for band in range(Q):
        for a in range(Q):
            for stop in range(a+1,Q+1):
                discovered=sum(any(a<=k<stop for k in trial[band]) for trial in by_input)
                length=stop-a
                base[length]+=discovered
                all_inputs[length]+=int(discovered>0)
    hist=[[k,6*Q*(31-k),base[k],Q*(31-k),all_inputs[k]] for k in range(1,Q+1)]
    for k,n,seen,r,total in hist:
        need(seen==6*(31-k)*min(k*m,Q),'single appearance')
        need(total==sum(any((band-step-7*rot)%(Q//m)==0 for rot in range(6) for step in range(j,j+k))
             for band in range(Q) for j in range(31-k)) if m else total==0,'repeat')
    longest=max([k for k,n,seen,*_ in hist if n>seen]+[0])
    need(longest==(Q//m-1 if m else Q),'largest gap')
    return dict(histogram=hist,longest_missed=longest,once=sum(row[1] for row in hist),
        detected=sum(base.values()),repeated=sum(row[3] for row in hist),repeat_detected=sum(all_inputs.values()))
def byte_model(m):
    # One six-byte error pattern in a real-sized buffer. The final bytes all recover.
    src=bytearray([0x96])*(B+2*PAD);a=memoryview(src)
    dst=bytearray([0x69])*t.size(m);z=memoryview(dst)
    order=t.schedule(m,0)
    faults=[0,PAD-1,PAD+B,PAD*2+B-1,PAD,PAD+UNIT]
    for k in faults:a[k]^=1
    for step,k,d,n in order:
        if step==0:z[d:d+n]=a[k:k+n]
    for k in faults:a[k]^=1
    for step,k,d,n in order:
        if step>0:z[d:d+n]=a[k:k+n]
    need(src.count(0x96)==len(src),'restored output')
    # At step zero the first strip is captured by every non-empty scheme, its neighbor by none.
    need(dst.count(0x97)==4+int(m>0) and dst.count(0x96)+dst.count(0x97)==len(dst),'intermediate error')
    for k,d,n in [(k,d,n) for step,k,d,n in order if step==0]:
        z[d:d+n]=a[k:k+n]
    need(dst.count(0x96)==len(dst),'late collection masks failures')
    return dict(guard_positions=4,interior_positions=2,guard_hits=4,interior_hits=int(m>0),
                final_hits=0,delayed_hits=0)
def rejects():
    caught=0
    def reject(fn):
        try:fn()
        except ValueError:return 1
        raise ValueError('accepted corruption')
    for m in FOLDS:
        a=t.schedule(m,2)
        for j in [0,len(a)//2,len(a)-1]:
            for col in range(4):
                for delta in (-1,1):
                    changed=[q[:] for q in a];changed[j][col]+=delta
                    caught+=reject(lambda:t.check(changed,m,2))
        for broken in [a[:-1],a+[a[-1]],a[::-1],a[1:]+a[:1]]:
            caught+=reject(lambda:t.check(broken,m,2))
        for v in [-1,30,None,1.0,True]:
            caught+=reject(lambda:t.schedule(m,v))
    for m in [-1,2,4,5,7,30,None,False,1.0]:caught+=reject(lambda:t.schedule(m,0))
    return caught
def report():
    need(enc(t.project())+b'\n'==(HERE/'layout112.json').read_bytes(),'frozen')
    return dict(scope='synthetic_restored_faults',device=False,layout=sha((HERE/'layout112.json').read_bytes()),
       phases=Q,rotations=6,invalid_schedules=rejects(),columns=['length','trials','hits','repeated_trials','repeated_hits'],
       spans={str(m):spans(m) for m in FOLDS},memory={str(m):byte_model(m) for m in FOLDS})
if __name__=='__main__':
    need(sys.argv[1:] in (['--write'],['--verify']),'mode')
    q=report();dest=HERE/'fault112.json';b=enc(q)+b'\n'
    if sys.argv[1]=='--write':
        with dest.open('xb') as f:f.write(b)
    need(dest.read_bytes()==b,'coverage')
    print('CPU fault scopes',q['invalid_schedules'],[(v['detected'],v['once']) for v in q['spans'].values()])
