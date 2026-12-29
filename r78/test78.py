"""Offline controls. Deliberate time and counter differences with no hardware activity."""
from pathlib import Path
import sys
from copy import deepcopy
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan78 as p,study78 as s
from plan78 import need,enc,d
def make(case):
    q=p.schema();rows=[];groups=[]
    for j,(phase,index,slot,tag) in enumerate(p.schedule(q)):
        a=31500000+slot*125000+index*4000
        if phase=='profiled':a+=300000
        if case==1 and tag=='level':a-=2500000
        if case==2 and tag=='half' and phase=='profiled':a-=2500000
        if case==3 and tag=='half' and index==6:a-=8000000
        rows.append(dict(phase=phase,index=index,slot=slot,tag=tag,shared=p.SETTINGS[tag],event_ns=a,
             wall_ns=a+7200,inside_ns=a+2000))
    for j,g in enumerate(q['order']):
        if g['mode']=='off':groups.append(None);continue
        m=rows[28+48*j:44+48*j]
        names=['x%02d_%s_%d_%d'%(i,r['tag'],r['index'],i) for i,r in enumerate(m)]
        raw=[]
        for r,n in zip(m,names,strict=True):
            active=13250000000;w=p.LIMITS[r['tag']]*(4 if r['tag']=='q0' else 8)
            raw.append(dict(name=n,counters=[13900000000,active,d.INST,active*3,active*w]))
        groups.append(dict(manual=True,metrics=p.columns('EATRW'),dropped=0,passes=1,
            planned=names,event_ns=[x['event_ns'] for x in m],raw=raw[::-1]))
    return q,groups,rows
def main():
    conf=p.manifest()
    need(conf['launches']==2316 and conf['profiles']==384,'manifest')
    out=[]
    for i in range(4):
        q,groups,rows=make(i)
        r=s.analyse(q,groups,rows,True)
        need(r['candidates']==(['level'] if i==1 else []),'selection')
        need(s.analyse(q,groups,rows,False)['candidates']==[],'blocked')
        need(r['observed']['free']['W_A']==2*r['observed']['half']['W_A']==48,'count')
        out.append(r)
    item=next(x for x in groups if x)
    def reject(t,k,v):
        old=t[k];t[k]=v
        try:s.analyse(q,groups,rows,True)
        except ValueError:pass
        else:raise AssertionError('bad data')
        finally:t[k]=old
    reject(item,'passes',2);reject(item,'dropped',1)
    reject(item,'planned',item['planned'][::-1])
    reject(item['raw'][2]['counters'],2,0)
    reject(item['raw'][1],'name',item['raw'][0]['name'])
    reject(item['event_ns'],4,1)
    need(s.check_caps(dict(capacity=p.LIMITS,device_capacity={'q0':3,'c8x64':6}))['half']==24,'capacity')
    if sys.argv[1:]==['--pipe']:print(enc(out).decode())
    else:print('Four generated comparisons and six counter mutations verified')
if __name__=='__main__':main()
