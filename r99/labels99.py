"""Test a fixed miswiring of the FP32 partials. Uses two 16-bit groups at most."""
from pathlib import Path
from math import comb
import sys,json,struct,hashlib
sys.path.insert(0,str(Path(__file__).resolve().parent))
from split99 import HERE,ROOT,pin,need,sha,enc,WORDS,STEPS
PARTS=(1,2,4,8,16,32)
MASK=(4,8,12,9,13,14)
def markers(n):
    need(type(n) is int and n in PARTS,'partials')
    return [32768,32769]+([32770] if n==32 else [])
def weights(n,t):
    need(type(t) is int and t in markers(n),'parameter')
    return [1<<((b%16)+(b//16)) if t==32769+b//16 else 0 for b in range(n)]
def codebook(n):
    ws=[weights(n,t) for t in markers(n)]
    h=STEPS//n
    need(all(max(v)+h<=131072 for v in ws),'exact')
    totals=[sum(v)+STEPS for v in ws]
    need(totals==[65536,65536+(1<<min(n,16))-1]+([196606] if n==32 else []),'totals')
    # For exactly n leaves, summing to the all-ones marker targets
    # needs at least n set bits across the columns. So no carry can occur.
    need(sum((x-STEPS).bit_count() for x in totals)==n and
         all(sum(z.bit_count() for z in col)==1 for col in zip(*ws)),'popcount')
    distinct=set(tuple(v) for v in zip(*ws));need(len(distinct)==n,'columns')
    forced=0
    for i in range(n):
        for j in range(n):
            if i==j:continue
            wrong=[t+v[i]-v[j] for t,v in zip(totals,ws)]
            need(wrong[0]==totals[0] and wrong[1:]!=totals[1:],'duplicated and missing')
            forced+=1
    need(len(set(totals))==len(totals),'distinguishable parameter values')
    # In the upper half all markers and the target are doubled. After
    # dividing that column by two the same carry recurrence applies.
    # Independently count multisets whose power-of-two sum has m consecutive ones.
    # k incoming carries and c copies of bit j must give an odd digit.
    def distribution(m):
        states={(0,0):1}
        for j in range(m):
            nxt={}
            for (carry,used),number in states.items():
                for c in range((1-carry)%2,n-used+1,2):
                    key=((carry+c)//2,used+c)
                    nxt[key]=nxt.get(key,0)+number
            states=nxt
        return [states.get((0,k),0) for k in range(n+1)]
    counts=distribution(min(n,16))
    if n>16:
        d=distribution(16)
        passes=sum(counts[k]*d[n-k] for k in range(n+1))
    else:passes=counts[n]
    need(passes==1,'one multiset')
    return dict(parts=n,params=markers(n),targets=totals,
                output_digests=[sha(struct.pack('<f',u)*WORDS) for u in totals],
                duplicates=forced,unchanged_ordinary=forced,missed_tagged=0,
                same_length_multisets=str(comb(2*n-1,n)),passing_multisets=passes)
def wire():
    # A and B are +1/2. Both have UE8M0 scale 2^-2. At the active
    # positions each product is 1/64, giving 1 per K128 update.
    panels=(b'\x11'*(16*32*4*4)+bytes(2*16*32*4*4))*510
    meta=b''.join(struct.pack('<9I',*[MASK[(i+j)%6]*0x11111111 for j in range(8)],0x7d7d7d7d) for i in range(510))
    need(len(panels)==12533760 and len(meta)==18360,'wire')
    return panels,meta
def witness(n,t):
    import numpy as np
    p,d=wire()
    x=np.frombuffer(p,'<u4').reshape(510,3,16,32,4)
    desc=np.frombuffer(d,'<u4').reshape(510,9)
    y=np.full((510,128,64),STEPS+sum(weights(n,t)),'<f4')
    y.flags.writeable=False
    return (x,desc),y,t
def book():
    return dict(device=False,score_credit=0,inputs=list(map(sha,wire())),rows=[codebook(n) for n in PARTS])
if __name__=='__main__':
    sheet=book();p=HERE/'labels99.json'
    if sys.argv[1:]==['--create']:
        with p.open('xb') as dest:dest.write(enc(sheet)+b'\n')
    else:need(len(sys.argv)==1,'usage')
    need(sheet==json.loads(p.read_bytes()),'replay')
    print('Bank counts',len(sheet['rows']),'single errors',sum(r['duplicates'] for r in sheet['rows']))
