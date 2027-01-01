"""Fault injection on CPU reference values, with no device timing or claimed hardware failure."""
from pathlib import Path
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import probe116 as e
from probe116 import HERE,require,digest,enc,p,WORDS
def inject(rows,inputs):
    import proof105,numpy as np
    words=4*WORDS
    tiny,large=[np.frombuffer(bytes([b])*4,'<f4')[0] for b in (0x96,0x70)]
    labels=inputs[2];prior=None;stale=initial=0
    clears=[];row_stats=[];earlier=None;worst=(0,0)
    for pos,r in enumerate(rows):
        _,i,j,k,_,n,state,h=r
        want=proof105.reference(r,inputs,prior).reshape(-1).view('<f4')
        require(digest(memoryview(want))==h,'reference')
        live=want.view('u1')
        if state in ('plus','minus'):
            tag=labels[1 if state=='plus' else -1].view('u1')
            require(earlier is not None,'preceding result')
            a=int((tag==earlier).sum());b=int((tag==live).sum())
            worst=(max(worst[0],a),max(worst[1],b))
            row_stats.append([pos,a,b])
            initial+=a==words
            earlier=tag
        if earlier is not None:stale+=int((earlier==live).all())
        if k in p.NEW and state in ('clear','full'):
            # Model one extra retained offset with a round-to-nearest FP32 add.
            # This is a fault model. It does not assume the GPU's internal summation order.
            a=(want+tiny).view('<u4');b=(want+large).view('<u4')
            good=want.view('<u4')
            clears.append([pos,int((a==good).sum()),int((b==good).sum())])
        prior=want;earlier=live
    require(all(y==0 for _,x,y in clears),'large finite seed')
    return dict(results=len(rows),output_bytes=words*len(rows),signed=len(row_stats),
        signed_byte_matches=row_stats,worst_per_read=list(worst),initial_full_repeat=initial,final_full_repeat=stale,
        clears=clears,zero_trials=len(clears),small_full_repeat=sum(x==WORDS for i,x,y in clears),
        large_full_repeat=sum(y==WORDS for i,x,y in clears),possible_repeat_after_complement=0)
def build():
    import proof105
    q=p.schema();inputs=proof105.inputs_for(q)
    a=inject(q['cases'],inputs)
    more=e.frozen();b=inject(more['rows'],e.extend(inputs,more))
    require([a['results'],a['signed'],a['zero_trials'],a['final_full_repeat']]==[1543,672,502,232],'legacy trials')
    require([b['results'],b['signed'],b['zero_trials']]==[535,112,118],'supplement')
    require(all(i!=(i^255) for i in range(256)),'every byte')
    return dict(previous=a,supplement=b,hardware=False,metric=None,comparison='one FP32 offset, round to nearest',
                words=WORDS,body_byte=112,guard_byte=150)
if __name__=='__main__':
    require(sys.argv[1:] in (['--write'],['--verify']),'action')
    out=build();raw=enc(out)+b'\n'
    dest=HERE/'seed116.json'
    if sys.argv[1]=='--write':
        with dest.open('xb') as f:f.write(raw)
    require(dest.read_bytes()==raw,'replay')
    print('R116 finite seeds',[(s['zero_trials'],s['small_full_repeat'],s['large_full_repeat'],s['worst_per_read']) for s in
        (out['previous'],out['supplement'])],digest(raw))
