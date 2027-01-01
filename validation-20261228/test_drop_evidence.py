"""All gap patterns over thirteen consecutive 5-second boundaries. No sensor access."""
from pathlib import Path
import sys,json,hashlib
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
import drop_evidence as e,side_pairs as sp
def frame(mask):
    rows=[]
    for i in range(25):
        charges=[0]*16
        if (mask>>i)&1:
            for a in range(2):
                if (1+(i%3))&(1<<a):
                    k=8*a
                    charges[k+i%4]=3
                    charges[k+4]=int(i>0)
                    charges[k+5+i%3]=3
            fields=[None]*4
        else:fields=[91000000,1000000]*2
        rows.append([i,0,i*5000000000,1000]+fields+charges)
    return rows
def check():
    h=hashlib.sha256()
    for mask in range(8192):
        clean,q=e.decode(frame(mask),25,True)
        assert q['invalid']==mask.bit_count()
        available=sp.boundaries(clean,4)
        blocks=[int(sp.usable([available.get(j)for j in range(i,i+7)]))for i in range(0,24,6)]
        assert q['periods_touched']==4-sum(blocks)
        code=[mask,blocks,q['mask_counts'],q['longest'],q['reasons'],q['main_affected']]
        h.update(json.dumps(code,separators=(',',':')).encode('ascii')+b'\n')
    tests=0
    def fail(mask,r,i,x):
        nonlocal tests
        rows=frame(mask);rows[r][i]=x
        try:e.decode(rows,25,True)
        except ValueError:tests+=1;return
        raise AssertionError((mask,r,i))
    for i in range(4,8):
        fail(0,5,i,None);fail(1<<5,5,i,0);fail(0,0,i,10**11);fail(0,24,i,-1)
    for i in range(8,24):
        fail(1<<5,5,i,-1);fail(0,2,i,None);fail(0,23,i,1)
    for r,i,x in [(0,0,11),(1,2,1000),(0,12,1),(3,3,-1),(5,1,5*10**9),(0,2,1)]:
        fail(1,r,i,x)
    return [h.hexdigest(),8192,tests]
if __name__=='__main__':print(json.dumps(check()))
