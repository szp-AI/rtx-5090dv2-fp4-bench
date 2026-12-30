"""Warp ownership for 3 x 8 x 8 independent K128 sparse FP4 fragments."""
from pathlib import Path
from itertools import product
from hashlib import sha256
import json,sys
HERE=Path(__file__).resolve().parent
ARMS=('a60','a61','a64','a69')
BASE=('xh','xv')
OPS=70093866270720
COUNT=4177920
def enc(o):return json.dumps(o,sort_keys=True,allow_nan=False,separators=(',',':')).encode('ascii')
def need(c,s):
    if not c:raise ValueError(s)
def sha(x):return sha256(x).hexdigest()
def rect(panel,row,col,m,n):
    return [(panel,row+i,col+j) for i in range(m) for j in range(n)]
def piece(k,w):
    need(k in BASE+ARMS and type(w) is int and 0<=w<8,'address')
    half=w%2
    if k in BASE:
        a=rect(w//4,w//2%2*4,half*4,4,4)
        return a+(rect(2,w//2*2,half*4,2,4) if k=='xh' else rect(2,w//4*4,w%4*2,4,2))
    if k in ('a60','a61'):
        if w<2:return rect(w,0,0,8,3) if k=='a60' else rect(w,0,0,3,8)
        if w<4:return rect(2,half*4,0,4,6)
        p=(w-4)//2
        a=rect(p,half*4,3,4,5) if k=='a60' else rect(p,3,half*4,5,4)
        return a+rect(2,(w-4)*2,6,2,2)
    if w>=6:
        p=w-6
        a=rect(p,4,4,4,4) if k=='a64' else rect(p,3,5,5,3)+[(p,7,4)]
        return a+rect(2,6,4*p,2,4)
    if k=='a64':
        if w<2:return rect(2,0,4*half,6,4)
        if w<4:return rect(w-2,2,0,6,4)
        return rect(w-4,0,0,2,8)+rect(w-4,2,4,2,4)
    if w<2:return rect(w,0,0,3,8)
    if w<4:return rect(2,0,4*half,6,4)
    return rect(w-4,3,0,5,5)[:-1]
def inputs(piece):
    row=len({(p,r) for p,r,c in piece})
    col=len({(p,c) for p,r,c in piece})
    n=len({p for p,r,c in piece})
    return [row,col,n,row+col,5*row+4*col+n,128*(row+col)+row+n]
def coverage(owners):
    need(len(owners)==8 and all(len(s)==24 for s in owners),'equal work')
    need(sorted(p for area in owners for p in area)==list(product(range(3),range(8),range(8))),'exact fragments')
    states=bytearray(3*8192)
    for area in owners:
        for panel,r,c in area:
            for lane in range(32):
                for h in range(4):
                    row=r*16+lane//4+(h//2)*8
                    col=c*8+2*(lane%4)+h%2
                    off=panel*8192+row*64+col
                    need(not states[off],'overlap')
                    states[off]=1
    need(sum(states)==24576 and len(states)*170==COUNT,'outputs')
    rows=[inputs(s) for s in owners]
    total=list(map(sum,zip(*rows)))
    need(total[-2]==total[3]*4+total[0]+total[2],'words')
    return dict(per_warp=rows,total=total,peak=max(v[4] for v in rows),layout=sha(enc(owners)))
def document():
    data={k:coverage([piece(k,w) for w in range(8)]) for k in BASE+ARMS}
    need([data[k]['peak'] for k in ARMS]==[60,61,64,69],'maxima')
    need([data[k]['total'][3:5] for k in ARMS]==[[94,436],[94,430],[92,422],[92,420]],'totals')
    need([data[k]['total'][3:5] for k in BASE]==[[112,512],[112,528]],'references')
    need(COUNT*65536*128*2==170*8*24*65536*32768==OPS,'accounting')
    return dict(device=False,new_timing=None,groups=170,warps=1360,fragments=32640,rounds=65536,
        words=COUNT,ops=OPS,columns=['row','column','panels','vectors','scalar_per_lane','unique_per_warp'],
        arms=data)
if __name__=='__main__':
    x=document()
    print([(k,v['total'],v['peak']) for k,v in x['arms'].items()])
