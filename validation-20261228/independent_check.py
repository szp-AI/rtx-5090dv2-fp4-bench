"""Exact integer checks for independent draws and fixed 192/576 looks. Host only."""
from pathlib import Path
import base64,sys,math,gzip,json,hashlib
sys.path.insert(0,str(Path(__file__).resolve().parent))
import independent_draws as d
N=d.FIRST;F=d.FINAL
EARLY,LATE=d.GATE
# A changed time can change its own vote and the next one.
A=EARLY-2*d.LIMIT
B=LATE-2*d.LIMIT
MULTIPLE=6*3*2*3
WIDTH=2*N+1
MOD=(1<<WIDTH)-1
INJECT=[0,2244,2300,2500,2750,3000,3500,5000]
FILE=Path(__file__).with_name('independent_counts.json')
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def tail(n,k):return sum(math.comb(n,i) for i in range(max(0,k),n+1))
def crossing(first,final,a,b):
    p=tail(first,a)<<(final-first)
    q=sum(math.comb(first,i)*tail(final-first,b-i) for i in range(a))
    return [str(p),str(q),str(p+q)]
def fixed():
    need((N,F,A,B,EARLY,LATE,MULTIPLE)==(192,576,125,334,129,338,108),'design')
    need((d.START,d.BASE,d.CUT,d.CHUNK)==((30500000,30490000,30480000),100000,102244,32),'units')
    clean=crossing(N,F,A,B)
    need(int(clean[2])*100*MULTIPLE<1<<F,'error budget')
    # Relax either boundary by one while keeping the other fixed.
    low=[crossing(N,F,A-1,B)[2],crossing(N,F,A,B-1)[2]]
    need(all(int(x)*100*MULTIPLE>1<<F for x in low),'one-vote checks')
    fresh=crossing(N,F,EARLY,LATE)
    forced=crossing(N//2,F//2,EARLY-N//2,LATE-F//2)
    return dict(clean=clean,fresh=fresh,forced=forced,relax=low)

def experiment():
    # Equal current outcomes, with one fixed lag on the second trial of each pair.
    # For the three clocks the small fixed offsets are subtracted throughout.
    ctr=d.reset()
    def obs(label,i,last):
        dt=0 if i%2==0 else (1000000 if last else -1000000)
        return tuple(x+dt for x in d.START)
    for last in [False,True]:
        for prior in [False,True]:
            x,_=d.step(ctr,prior,obs(prior,1,last))
            for prev in [ctr,x]:
                counts=[]
                for first in [False,True]:
                    cur,w=d.step(prev,first,obs(first,2,prior))
                    counts.append(w)
                    for choice in [False,True]:
                        _,z=d.step(cur,choice,obs(choice,3,first))
                        need(z==(int(choice!=first),)*3,'opposite choice predictability')
                need(sorted(counts)==[(0,)*3,(1,)*3],'fair at first draw')
    return fixed()

def frozen(folder):
    index=(folder/'catalog74.json').read_bytes()
    need(sha(index)=='0bcd6e4c17a0ed5d344ccb013fa7eb390f82c5304d7eafdd3cd4b9a47ba89b31','catalog')
    q=json.loads(index)['duration'];parts=[];offset=0
    for i,p in enumerate(q['parts']):
        name='duration%02d.json.gz'%i
        raw=(folder/name).read_bytes()
        need(name==p['name'] and sha(raw)==p['stored'],'chunk')
        msg=json.loads(gzip.decompress(raw));b=base64.b64decode(msg['bytes'],validate=True)
        need((msg['offset'],msg['sequence'],msg['mode'])==(offset,i,'duration'),'location')
        need(sha(b)==p['raw'] and len(b)==p['length'],'data')
        offset+=len(b);parts.append(b)
    data=b''.join(parts)
    need(offset==q['size'] and sha(data)==q['capture'],'capture')
    s=gzip.decompress(data)
    need(sha(s)==q['logical'],'uncompressed')
    return json.loads(s)

def block(x,gain):
    # Probability generating function on a fixed profile. Paths with the same
    # last assignment and vote count merge. Coefficients stored in disjoint
    # WIDTH-bit fields, large enough for the product of any two blocks.
    need(len(x)==N,'block length')
    b=1;a=0
    for i,y in enumerate(x):
        c,r=y*d.CUT,y*(d.BASE+gain)
        if i%d.CHUNK==0:u=v=d.START[2]*(d.BASE+gain)
        else:u,v=pc,pr
        a,b=((a<<(WIDTH*(c<u)))+(b<<(WIDTH*(c<v))),
             (a<<(WIDTH*(r>=u)))+(b<<(WIDTH*(r>=v))))
        pc,pr=c,r
    need((a+b)%MOD==1<<N,'path count')
    return a+b
def tail_c(z,k):return (z>>(WIDTH*k))%MOD

def both(x,y,z):
    t=y*z
    need(t%MOD==1<<(2*N),'last two blocks')
    early=tail_c(x,EARLY)<<(2*N)
    late=sum(((x>>(i*WIDTH))&MOD)*tail_c(t,LATE-i) for i in range(EARLY))
    return early,late

def replay(folder):
    doc=frozen(folder);v=doc['segment']
    x=[r[10]for r in v['rows']]
    need(v['guards'] is True and v['errors']==0 and v['units']==len(x)==58944 and
         v['end_ns']-v['start_ns']==1800457028700 and sum(x)==1799066084303,'duration profile')
    need(all(type(t)is int and t>0 for t in x),'event series')
    trials=len(x)//F
    result=[]
    for g in INJECT:
        e=l=0
        for start in range(0,trials*F,F):
            r,s=both(*(block(x[i:i+N],g) for i in range(start,start+F,N)))
            e+=r;l+=s
        result.append([g,str(e),str(l),str(e+l)])
    return result

def proof(profile):
    exact=experiment()
    need(len(profile)==len(INJECT) and [x[0]for x in profile]==INJECT,'injections')
    need(all(str(int(v))==v for r in profile for v in r[1:]),'canonical counts')
    for _,e,l,t in profile:
        need(0<=int(e)<=int(t)<=102<<F and int(e)+int(l)==int(t) and int(e)%(1<<(F-N))==0,'paths')
    need([int(t)*102 for t in exact['fresh']]==list(map(int,profile[1][1:])),'sharp boundary')
    return dict(format='independent-pairs-1',gpu_runs=0,qualified=None,
        caps=[MULTIPLE,1,100,d.LIMIT],first=N,last=F,clean=[A,B],rule=[EARLY,LATE],
        starts=d.START,scale=[d.CUT,d.BASE],period=d.CHUNK,
        exact=exact,denominators=[str(1<<F),str(1<<(F//2)),str(102<<F)],
        stress=dict(source='328f6fe939cef4c3fce1adac4468399f8ab931471636492d1257acd2bba51b69',
                    trials=102,excluded=192,scale_ppm=10,paths=profile))

def main():
    if len(sys.argv)>1:
        data=proof(replay(Path(sys.argv[1])))
        if '--write' in sys.argv:
            with FILE.open('x',encoding='ascii',newline='\n') as f:
                json.dump(data,f,indent=1,sort_keys=True);f.write('\n')
    else:
        data=proof(json.loads(FILE.read_text())['stress']['paths'])
    need(json.loads(json.dumps(data))==json.loads(FILE.read_text()),'published results')
    print('Two-look check, three clocks, 108 tests. No hardware or timing decision.')
if __name__=='__main__':main()
