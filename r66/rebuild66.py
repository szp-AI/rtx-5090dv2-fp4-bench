"""Rebuild the complete expected receipt stream from the two CPU manifests."""
from pathlib import Path
from hashlib import sha256
import sys,json
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from q0proof import require,context,LOCKS,E,WORDS
BASE=HERE.parent if (HERE.parent/'r40').is_dir() else HERE.parent/'release'
def sha(b):return sha256(b).hexdigest()
def rebuild(summary,paths):
    table=summary['receipts']
    n=table['matched_shot_pairs']
    require(type(n) is int and 16<=n<=2*E and n%16==0 and summary['mode'] in ('pilot','duration'),'scope')
    require(table==dict(checked_words=WORDS*n,matched_batches=n//16,matched_shot_pairs=n,unique_inputs=n,
            unique_outputs=n,controls_separate=True,precommitted=2*E),'receipt totals')
    frame_file=BASE/'r40/frames.py'
    require(sha(frame_file.read_bytes())=='f1146da6103b4c4afc4b8a5003c54c608706f97ea20e3fe1273aa3715eafed17','reference framing')
    sys.path.insert(0,str(BASE/'r40'))
    import frames
    frames.fixtures()
    plans=[HERE/'plan0.json',BASE/'r40/plan.json']
    signed=sha256();seen=set();actual=set();committed=0
    for order,(a,b,checks) in enumerate(zip(plans,paths,LOCKS,strict=True)):
        spec=a.read_bytes();raw=b.read_bytes()
        require((sha(spec),sha(raw))==checks and len(raw)==68*E,'manifest binding')
        p=json.loads(spec);ci=frames.plan_context(p);ct=context(p,summary['mode'])
        for j in range(E//16):
            block=raw[1088*j:1088*j+1088];items=[];out=bytearray()
            for k in range(16):
                prefix=block[64*k:64*k+64];x=prefix[:32];y=prefix[32:]
                seen.add(x);actual.add(y);items.append((j*16+k,x,y))
                out.extend(prefix+y)
            require(frames.batch(ci,j,items)==block[-32:],'frame')
            if j*16+order*E<n:
                tail=frames.batch(ct,j,items)
                out.extend(2*block[-64:-32]+2*tail)
                require(len(out)==16*104,'length')
                signed.update(out);committed+=16
    require(len(seen)==len(actual)==2*E and committed==n,'unique records')
    require(signed.hexdigest()==summary['receipt_sha256'],'different receipts')
    return dict(matched=n,frames=n//16,recreated_bytes=n*104,sha256=signed.hexdigest(),device_certified=False)
if __name__=='__main__':
    require(len(sys.argv)==4,'SUMMARY FIRST_EXPECTED_BIN SECOND_EXPECTED_BIN')
    summary=json.loads(Path(sys.argv[1]).read_bytes())
    print(json.dumps(rebuild(summary,[Path(k) for k in sys.argv[2:]]),sort_keys=True))
