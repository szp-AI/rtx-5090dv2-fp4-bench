"""CPU fault injections, limited to the address-label model."""
from pathlib import Path
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import labels82 as lab


def rejected(check,what):
    try:
        check()
    except ValueError as err:
        if what in str(err):
            return
        raise
    raise AssertionError('accepted corrupted packet')


def main(root):
    bits,q,_=lab.attach(root)
    import numpy as np
    # The first example has four nonzeros and passes 2:4 on
    # consecutive quartets but splits all four physical pairs.
    rejected(lambda:lab.paired_counts(np.array([1,0,1,0,1,0,1,0])),'K128 split pair')
    rejected(lambda:lab.paired_counts(np.array([1,1,0,0,0,0,0,0])),'K128 pair count')
    lab.need(lab.paired_counts(np.array([1,1,1,1,0,0,0,0])).tolist()==[1,0,0,0,1],'legal 4:8')
    x,y,_=lab.fixture(q,False)
    _,z,_=lab.fixture(q,True)
    p,d=x
    q.case(x,y,1)
    bits.check((x,y,1))
    p[0,1,0,0,0]^=4
    rejected(lambda:q.case(x,y,1),'K128/K64 byte mismatch')
    p[0,1,0,0,0]^=4
    # Substitute a legal but incorrect mask. Wire format alone accepts it.
    d[[0,1]]=d[[1,0]]
    q.case(x,y,1)
    rejected(lambda:bits.check((x,y,1)),'oracle mismatch')
    d[[0,1]]=d[[1,0]]
    for fault in ['zero','fragment','tile','stale']:
        damaged=y.copy()
        if fault=='zero':
            damaged[0,0,0]=0
        if fault=='fragment':
            damaged[0,:16,:8]=y[0,:16,8:16]
        if fault=='tile':
            damaged[1]=y[0]
        if fault=='stale':
            damaged[1]=z[1]
        rejected(lambda:bits.check((x,damaged,1)),'oracle mismatch')
    # Swap two addresses which are indistinguishable on input one.
    lab.need(y[0,0,0]==y[1,0,1],'first mask')
    z[0,0,0],z[1,0,1]=z[1,0,1],z[0,0,0]
    wire=bytes(3*y.nbytes)+y.tobytes()+z.tobytes()
    run=subprocess.run(['node',Path(lab.__file__).with_suffix('.cjs')],input=wire,capture_output=True,timeout=90)
    lab.need(run.returncode!=0 and b'Error: address' in run.stderr,'joint swap')
    print('Seven packet/output controls and two support errors rejected')


if __name__=='__main__':
    main(Path(sys.argv[1]).resolve())
