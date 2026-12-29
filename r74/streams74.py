"""Offline supplementary test for all six ordered events on three serial streams."""
from pathlib import Path
from hashlib import sha256
from struct import pack
import sys,json,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
from plan74 import need,HERE,enc
import parts74 as pieces

def minimum(dt,anchor,scale,pad):
    # Times in picoseconds. Edge u -> v with label t means X[v] >= X[u] + t.
    ll=[max(0,(1000-scale)*q-pad) for q in dt]
    uu=[(1000+scale)*q+pad for q in dt]
    if sum(ll[:5])>uu[5] or sum(uu[:5])<ll[5]:return None
    x=[anchor[0],0,anchor[1],0,anchor[2],0]
    for _ in range(6):
        last=x.copy()
        for k in range(5):x[k+1]=max(x[k+1],x[k]+ll[k])
        x[5]=max(x[5],x[0]+ll[5])
        for k in range(4,-1,-1):x[k]=max(x[k],x[k+1]-uu[k])
        x[0]=max(x[0],x[5]-uu[5])
        if last==x:break
    else:raise ValueError('fixed point')
    need(all(a<=t<=b for t,a,b in zip([y-z for z,y in zip(x,x[1:])]+[x[5]-x[0]],ll,uu,strict=True)),
         'inconsistent assignment')
    return x

def fit(rows,rate,pad):
    witness=sha256();prev=[0]*3;slack=[]
    for k,v in enumerate(rows):
        after=rows[k+1][2] if k+1<len(rows) else v[3]
        anchor=[max(prev[0],1000*v[1]),prev[1],max(prev[2],1000*after)]
        x=minimum(v[8:14],anchor,rate,pad)
        if x is None:return dict(feasible=False,cycle=k)
        need(all(x[2*j]>=anchor[j] for j in range(3)) and x[-1]<2**53,'stream order')
        witness.update(pack('<6q',*x))
        left=v[5]*1000-x[-1]
        if left<0:return dict(feasible=False,deadline=k,miss_ps=-left)
        slack.append(left)
        prev=x[1::2]
    v=min(slack)
    return dict(feasible=True,witness=witness.hexdigest(),tightest_ps=v,position=slack.index(v))

def summary(doc):
    s=doc['segment'];rows=s['rows'];n=len(rows)
    t=(s['end_ns']-s['start_ns'])*1000
    need(n==s['units'] and 0<t<2**53,'duration')
    ans=[]
    for rate in (0,1,5,10):
        pad=2_000_000
        result=fit(rows,rate,pad)
        if result['feasible']:
            lo=sum(max(0,(1000-rate)*v[10]-pad) for v in rows)
            hi=sum((1000+rate)*v[10]+pad for v in rows)
            result['outside_ps']=[max(0,t-hi),t-lo]
            need(0<=result['outside_ps'][0]<=result['outside_ps'][1]<=t,'outside duration')
        ans.append(dict(permille=rate,pad_ps=pad,**result))
    need([a['feasible'] for a in ans]==sorted(a['feasible'] for a in ans),'monotone')
    return dict(shots=n,span_ps=t,trial=ans)

def calculate():
    q=json.loads((HERE/'catalog74.json').read_bytes())
    out={}
    for m in ('pilot','duration'):
        b=pieces.unpack(q[m],m)
        out[m]=dict(source=sha256(b).hexdigest(),**summary(pieces.unpack_data(b)))
    return out

def tests():
    # All rows separately fit within their host deadlines. The compute stream
    # across the row boundary prevents the second launch from finishing in time.
    a=[0,0,0,0,0,12,0,0,1,0,10,0,1,12]
    b=[1,1,1,1,0,13,0,0,1,0,10,0,1,12]
    need(all(fit([v],0,0)['feasible'] for v in [a,b]),'standalone')
    need(fit([a,b],0,0)==dict(feasible=False,deadline=1,miss_ps=9000),'stream overlap')
    b[5]=22
    need(fit([a,b],0,0)['feasible'],'equality')
    b[2]=12
    need(fit([a,b],0,0)['deadline']==0,'late submission')
    b[2]=1;b[13]=9
    need(fit([a,b],0,0)==dict(feasible=False,cycle=1),'impossible span')
    b[13]=12
    # The whole span may tighten both anchors even when each adjacent edge can vary.
    need(minimum([1,2,3,4,5,15],[0,30,15600],0,100)==[5400,6300,8400,11500,15600,20500],'upper bounds')
    print('Whole stream test cases verified')

if __name__=='__main__':
    if sys.argv[1:]==['--test']:tests()
    elif sys.argv[1:]==['--verify']:
        x=calculate()
        need(enc(x)==(HERE/'streams74.json').read_bytes().strip(),'recorded witness')
        print('R74 ordered streams',[(k,[s['feasible'] for s in v['trial']]) for k,v in x.items()])
    elif len(sys.argv)==1:print(enc(calculate()).decode())
    else:raise ValueError('arguments')
