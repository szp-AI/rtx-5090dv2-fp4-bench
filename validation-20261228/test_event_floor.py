"""Synthetic arithmetic and admission tests with no access to a device."""
from fractions import Fraction
import sys,json,copy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import event_floor as e
from itertools import product
def block(q,*a):
    try:q(*a)
    except ValueError:return 1
    raise ValueError('accepted counterexample')
def trial():
    total=0;bad=0
    op=2*4177920*8388608
    for w in [*range(1,4097),65536,137968]:
        for i,b in enumerate(e.caps(w)):
            for u in range(-2,3):
                rate=Fraction(w*op,1000*(b+u))
                ok=rate>Fraction('2311.7824') if i==0 else rate>=3352
                e.need(ok==(u<=0),'rational boundary')
                total+=1
    for w in (1,4):
        for i,z in product(range(2),range(6)):
            b=e.caps(w)[i]+e.OFFSETS[z]
            for u in range(-2,3):
                e.need(e.counts([b+u],w)[i][z]==int(u<=0),'offset')
                total+=1
    for cases in [[],[False],[1.0e8],[0],[50000],[1400000000],[10000000,-1]]:
        bad+=block(e.counts,cases,1)
    for w in [-1,0,1.,True]:bad+=block(e.caps,w)
    row=dict(include_start=2,begin_ns=3,end_ns=5,checked_ns=6,wall_ns=2,errors=0,guard=True,
             phase='measure',words=e.WORDS,index=1,tag='stub',event_ns=30335648)
    # Structural callback only. These small host timestamps are placeholders.
    sample=dict(limit=400,enforced=400,C=54)
    doc=dict(seen=True,after_release=True,complete=True,final_check=True,end_ns=7,samples=[sample]*15,rows=[row])
    e.need(e.regular(doc,1,['measure'],1)==[('stub',30335648)],'fixture')
    for k,v in dict(include_start=3,begin_ns=2,end_ns=4,checked_ns=7,wall_ns=1,errors=1,
                    guard=False,phase='warm',index=0,words=e.WORDS+1).items():
        bad+=block(e.regular,dict(doc,rows=[dict(row,**{k:v})]),1,['measure'],1)
    for k in ['seen','after_release','complete','final_check']:bad+=block(e.device,dict(doc,**{k:False}))
    bad+=block(e.device,dict(doc,samples=[]))
    for k,v in [('enforced',399),('limit',401),('C',63)]:
        bad+=block(e.device,dict(doc,samples=[dict(sample,**{k:v})]*15))
    seg=dict(start_ns=2,end_ns=6,errors=0,guards=True,words=e.WORDS,
             rows=[[0]*8+[1,2,30335648,3,4,30335658]])
    e.need(e.stream(dict(doc,segment=seg),1)==[('q0',30335648)],'fixture')
    for k,v in dict(start_ns=0,end_ns=8,errors=1,guards=False,words=e.WORDS-1,rows=[],
                    run=['other']).items():
        bad+=block(e.stream,dict(doc,segment=dict(seg,**{k:v})),1)
    for delta in [6001,-6001]:
        alt=copy.deepcopy(seg);alt['rows'][0][-1]+=delta
        bad+=block(e.stream,dict(doc,segment=alt),1)
    return total,bad
if __name__=='__main__':print('Arithmetic and structural negatives',trial())
