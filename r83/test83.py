"""Manufactured counter and timing records. No device work."""
from pathlib import Path
import sys
from copy import deepcopy
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan83 as p,study83 as s
from plan83 import need,enc,d
def make(case,q):
    rows=[];groups=[]
    for j,(phase,index,width,slot,tag) in enumerate(p.schedule(q)):
        base=31100000+12500*slot+4800*index+7*width
        if phase=='profiled':base+=300000
        if case==1 and tag=='m2e' and width==128:base-=2500000
        if case==2 and tag=='m2l' and phase=='profiled':base-=2500000
        if case==3 and tag=='m4h' and index==6:base-=8000000
        if case==4 and tag=='m4e' and slot%8==6:base-=12000000
        if case==5 and tag in ('m2h','c8x64'):base-=2500000
        if case==6 and tag=='m4l' and width==64:base-=2000000
        grid,nt=p.shape(tag,width)
        wall=base+7200
        if case==6 and tag=='m4l' and width==64:wall+=2500000
        rows.append(dict(phase=phase,index=index,width=width,slot=slot,tag=tag,grid=grid,nt=nt,event_ns=base,
             wall_ns=wall,inside_ns=base+2000))
    for j,g in enumerate(q['order'][18:]):
        m=rows[1224+16*j:1240+16*j]
        names=['x%02d_%s_%d_%d'%(i,r['tag'],r['index'],i) for i,r in enumerate(m)]
        raw=[]
        for r,n in zip(m,names,strict=True):
            active=13250000000;w=12 if r['tag']=='q0' else 48 if r['tag']=='c8x64' else 24
            raw.append(dict(name=n,counters=[13900000000,active,d.INST,active*3,active*w]))
        groups.append(dict(manual=True,metrics=p.columns('EATRW'),dropped=0,passes=1,
            planned=names,event_ns=[x['event_ns'] for x in m],raw=raw[::-1]))
    return groups,rows
def invalid(fn):
    try:fn()
    except ValueError:return
    raise AssertionError('accepted mutation')
def fake_caps():
    caps={}
    for w in p.SIZES:
        caps[str(w)]={k:p.shape(k,w)[0]//170 for k in p.TAGS}
    return dict(capacity=caps,device_capacity=dict(caps['256']))
def main():
    conf=p.manifest()
    need(conf['launches']==1512 and conf['profile_ranges']==288,'manifest')
    q=p.schema()
    out=[]
    for i in range(7):
        groups,rows=make(i,q)
        r=s.analyse(q,groups,rows,True)
        need(r['candidates']==([['m2e',128]] if i==1 else []),'selection '+str(i))
        need(s.analyse(q,groups,rows,False)['candidates']==[],'blocked')
        need(r['counters']['64']['c8x64']['W_A']==2*r['counters']['64']['m4e']['W_A']==48,'count')
        out.append(r)
    item=groups[0]
    def reject(t,k,v):
        old=t[k];t[k]=v
        try:invalid(lambda:s.analyse(q,groups,rows,True))
        finally:t[k]=old
    reject(item,'passes',2);reject(item,'dropped',1)
    reject(item,'planned',item['planned'][::-1])
    reject(item['raw'][2]['counters'],2,0)
    reject(item['raw'][1],'name',item['raw'][0]['name'])
    reject(item['event_ns'],4,1)
    spec=fake_caps()
    need(s.check_caps(spec,q)['128']['m4h']==24,'capacity')
    for val in (0,11,13,True):
        x=deepcopy(spec);x['capacity']['64']['m4h']=val
        invalid(lambda:s.check_caps(x,q))
    for w in (0,6,18):
        a=deepcopy(q['order']);a[w]['tags'][0]=a[w]['tags'][1]
        invalid(lambda:p.check(a))
    if sys.argv[1:]==['--pipe']:print(enc(out).decode())
    else:print('Seven generated comparisons, six counter mutations and seven capacity/order mutations verified')
if __name__=='__main__':main()
