"""Integer, independent decimal and streamed Node boundary controls."""
import sys,json
from pathlib import Path
from decimal import Decimal as D,localcontext,ROUND_CEILING
sys.path.insert(0,str(Path(__file__).resolve().parent))
import prl_expect as e
def cases():
    with localcontext()as ctx:
        ctx.prec=89
        rows=[]
        tilt=D(400)/283
        L=tilt.ln();unit=D(10).ln()
        for step in range(1,20):
            duration=step*D(3590)
            target=duration*400*10**12/2**53
            for c in (1,2,4,8):
                edge=e.boundary(step,c)
                counts={0,1,2,10,100,10**6,step*112,step*160,step*400,step*2000}
                counts.update(range(edge-8,edge+9))
                counts.update((k*1299827+step*139+c*211)%4000 for k in range(43))
                for n in sorted(counts):
                    seen=e.evaluate(step,c,n)
                    m=(1-1/tilt)*target
                    evidence=(m-L*n)/c
                    high=(D(100).ln()*c+n*L)*40000/m
                    e.need(seen['upper_centi_th']==int(high.to_integral_value(rounding=ROUND_CEILING)) and
                      seen['crossed']==(evidence>=D(100).ln()) and
                      seen['log10_floor']==max(0,int(evidence/unit)),'decimal check')
                    rows.append([step,c,n,seen])
        return rows
def prefixes():
    count=0
    for i in range(20):
        for r in ([100,0,0,0],[112,3,1,1],[139,1,2,1],[0,0,0,0]):
            doc=e.series([r]*i)
            for j,v in enumerate(doc['history'],1):
                e.need(v['step']==j and v['accepted']==r[0]*j and v['credited']==sum(r)*j,'prefix')
                count+=1
            for c in e.CLASSES:
                rhs=next((j for j in range(1,i+1)if sum(r)*j<=e.boundary(j,c)),None)
                e.need(doc['first_crossing'][str(c)]==rhs,'stopping time')
            if i<19:
                t=e.series([r]*i+[None])
                e.need(t==dict(doc,stopped_before=i+1),'no restart')
    return count
if __name__=='__main__':
    n=prefixes()
    table=cases()
    if sys.argv[1:]==['--pipe']:print(e.encode(table).decode('ascii'))
    else:print('Boundary points and prefixes',len(table),n)
