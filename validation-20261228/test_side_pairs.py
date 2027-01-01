"""Synthetic controls. pipe --cases into node test_side_pairs.cjs for parity."""
from pathlib import Path
from copy import deepcopy
import json,sys,random
sys.path.insert(0,str(Path(__file__).resolve().parent))
from side_pairs import study,NS
def controls():
    n=40
    r=[dict(n=i+3,utc_ns=(9+i*30)*NS,mono_ns=i*30*NS,finished_ns=i*30*NS+1,ok=1,
        uptime=i*30,share_work=2**53,hps=284*10**12+i,accepted=i//2,invalid=0,pool_online=1)
        for i in range(n+1)]
    m=[[i,0,i*5*NS,10,89_000_000,10**6,87_000_000,10**6]for i in range(n*6+1)]
    for i in range(121,len(m)):m[i][5]=m[i][7]=3*10**6
    m[0][5]=90*10**6
    def run(observations=m,status=r):
        return study(observations,status,begin=9,first=3,periods=n)
    p=run()
    assert p['valid']==n and p['A']['low']['periods']==p['A']['high']['periods']==20 and p['enough']
    assert p['A']['high']['stable']==5 and p['B']['high']['stable']==5
    assert int(p['B']['low']['stable_hps'])==5*284*10**12+60
    assert sum(v['accepted']for v in p['A'].values())==20
    def packet(a=m,b=r):
        return dict(samples=a,status=b,expected=run(a,b))
    yield packet()
    for row in (0,1,5,6,239,240):
        count=2 if row==6 else 1
        a=m[:row]+m[row+1:]
        assert run(a)['rejected']['counters']==count
        yield packet(a)
    for key,delta in [('utc_ns',-1),('utc_ns',1),('mono_ns',1),('mono_ns',-1)]:
        for extra in (0,1):
            b=deepcopy(r)
            b[5][key]+=delta*(NS//20+extra)
            if key=='mono_ns':b[5]['finished_ns']=b[5]['mono_ns']
            assert run(m,b)['rejected']['status']==extra*2
            yield packet(m,b)
    for z in (0,1):
        b=deepcopy(r);b[23]['finished_ns']=b[23]['mono_ns']+NS//2+z
        assert run(m,b)['rejected']['status']==2*z
        yield packet(m,b)
        a=deepcopy(m);a[6][3]=NS//10+z
        assert run(a)['rejected']['counters']==2*z
        yield packet(a)
        a=deepcopy(m);a[1][2]+=NS//5+z;a[1][1]+=NS//5+z
        assert run(a)['valid']==n-z
        yield packet(a)
    a=deepcopy(m);a[6][5]+=1;a[121][7]-=1
    p=run(a)
    assert p['disagree']==2 and p['A']['middle']['periods']==p['B']['middle']['periods']==1
    assert p['A']['low']['stable']==4 and p['B']['high']['stable']==4
    yield packet(a)
    for field in ('ok','pool_online','uptime','accepted'):
        b=deepcopy(r);b[20][field]=0
        assert run(m,b)['valid']==n-(2 if field in ('ok','pool_online')else 1)
        yield packet(m,b)
    for k in range(120):
        rnd=random.Random(4405+k)
        a=deepcopy(m);b=deepcopy(r)
        for i,row in enumerate(a):
            lo=rnd.choice([10**6,2*10**6,3*10**6,rnd.randrange(6_000_000)])
            row[5]=lo;row[7]=lo+rnd.choice([-1,0,1]) if lo>0 else 0
            if rnd.randrange(91)==0:row[1]=50_000_001
        for i,q in enumerate(b):
            if rnd.randrange(34)==0:q['ok']=0
            if rnd.randrange(13)==0:q['pool_online']=0
        a=[row for row in a if rnd.randrange(74)>0];b=[row for row in b if rnd.randrange(19)>0]
        yield packet(a,b)
    for bad in ([m[0]]+m,[m[2],m[1]],[[0,0,0,-1,0,0,0,0]],[[0,0,0,1,-1,0,0,0]],[[0,0,0,1,0,0,0,10**11]]):
        try:run(bad)
        except ValueError:pass
        else:raise AssertionError('corrupt stream')
if __name__=='__main__':
    assert sys.flags.optimize==0
    for total,t in enumerate(controls(),1):
        if sys.argv[1:]==['--cases']:print(json.dumps(t,separators=(',',':')))
    if len(sys.argv)==1:print('Synthetic cases',total,'malformed samples rejected',5)
