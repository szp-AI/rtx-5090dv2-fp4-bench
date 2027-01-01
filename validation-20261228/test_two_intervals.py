"""Independent small integer oracle, R143 mock packet check and compatibility controls."""
import itertools,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import two_intervals as t
from two_intervals import need,encode,sha,TOL,ROW
FROZEN=HERE/'two_ranges.json'
def literal(dual,total,rows,e):
    # No distance graph. Enumerate all legal integer timestamps directly.
    out={k:[10**12,-1]for k in ROW};n=0
    def values(k):return range(max(0,k-e),k+e+1)
    for stop in values(total):
        choices=[]
        for a,b,c,d in rows:
            choices.append([(x,y)for x in values(a)for y in values(b)
                   if y<=stop and x<=y and abs(y-x-c)<=e and abs(stop-y-d)<=e])
        for (a,b),(c,d),(f,g),(h,i) in itertools.product(*choices):
            if b>f or g>h or (not dual and (b>c or d>f)):continue
            l=set(range(a,b))|set(range(f,g))|set(range(h,i))
            r=set(range(c,d))
            n+=1
            for key,v in zip(ROW,(len(l&r),len(l|r),stop-len(l|r),len(l),len(r),stop)):
                out[key]=[min(out[key][0],v),max(out[key][1],v)]
    need(n>0,'literal clock grid')
    return n,out
def canonical(dual,total,spans,tol,brute):
    v=t.solve(dual,total,spans,tol)
    if brute:
        n,trial=literal(dual,total,spans,tol)
        need(trial==v['bounds'],'small integer truth')
    else:n=0
    return [dual,total,spans,tol,v,n]
def fixtures():
    # Synthetic wrapper only. No observations.
    q=t.threshold()
    d=q['best_one_ns']
    data=dict(mock=[0,0,10_000_000,0,11_000_000,10_000_000,22_000_000,22_000_000,35_000_000,35_000_000],
        carried=[0,0,d,0,d,d,2*d,2*d,3*d,3*d],
        edge=[0,0,28_000_000,10_000_000,75_000_000,28_000_000,56_000_000,56_000_000,83_650_000,83_650_000])
    tests={k:canonical(True,*t.sample(v),TOL,False)for k,v in data.items()}
    need(tests['mock'][4]['bounds']['overlap']==[10994000,11002000],'known exercise')
    u=tests['edge'][4]['bounds']
    need(max(u['left'][0],u['right'][0])<=t.BUDGET<u['union'][0],'near target')
    return dict(schema='joint-event-regions-1',gpu_runs=0,hardware=None,tolerance_ns=TOL,
       conditional=q,illustrations=tests,qualification=None)
def cases():
    data=[]
    for dual in (False,True):
        for positions in t.orders(dual):
            for mode in (0,1,2):
                trend=[0]
                for k in range(1,10):
                    step=(1_000_000 if mode==0 else 1 if mode==1 else 4100 if k%2 else 800)
                    trend.append(trend[-1]+step)
                table=[trend[positions.index(i)]for i in range(10)]
                item=canonical(dual,*t.sample(table),TOL if mode!=1 else 1,mode==1)
                if mode==0:need(item[4]['orders']==1,'strict ordering')
                data.append(item)
    for exact in (
        [0,0,1,0,1,1,2,2,3,3],
        [0,0,2,2,4,2,3,3,4,4],
        [0,1,3,1,7,4,6,7,8,9],
        [0,0,1,1,2,1,2,2,3,3],
        [0,1,2,3,4,5,6,6,8,8],
        [0,1,2,2,4,2,4,4,5,5]):
        data.append(canonical(True,*t.sample(exact),1,True))
        data.append(canonical(True,*t.sample(exact),0,True))
    # With tiny positive recorded durations, the closed uncertainty model
    # also admits equal event times and hence all 28 tie orders.
    data.append(canonical(True,1,[[0,1,1,0]for _ in range(4)],1,True))
    need(data[-1][4]['orders']==28,'all orders')
    return data
def bad_controls():
    _,total,spans,_,_,_=fixtures()['illustrations']['mock']
    rows=[]
    for i in range(17):
        st=total;v=[r[:]for r in spans]
        if i==16:st+=100000
        else:v[i//4][i%4]+=100000
        rows.append([True,st,v,TOL])
    rows.append([False,total,spans,TOL])
    for k in (-1,True,0,1_200_000_000,35_000_001):rows.append([True,k,spans,TOL])
    for k in (-1,True,2001):rows.append([True,total,spans,k])
    for j in range(4):
        for k in range(4):
            v=[r[:]for r in spans];v[j][k]=-1;rows.append([True,total,v,TOL])
    for x in rows:
        try:t.solve(*x)
        except ValueError:pass
        else:raise ValueError('bad field or timeline accepted')
    return rows
def reference(root,data):
    folder=root/'r143'
    need(sha((folder/'plan143.json').read_bytes())=='f5c841c4922aca5f77d121d2b2b0158430afa5c05997598067c422fa8e5009ef','plan')
    sys.path.insert(0,str(folder))
    import submit143 as origin
    n=0
    for dual,total,spans,tol,q,_ in data:
        if tol==2000:
            need(origin.consistency('P/a60'if dual else 'Q',total,spans)==q['original'],'R143 paired result')
            n+=1
    print('R143 reproduced',n)
    return n
if __name__=='__main__':
    doc=fixtures()
    args=sys.argv[1:]
    if args==['--freeze']:
        with FROZEN.open('xb')as f:f.write(encode(doc))
    need(encode(doc)==FROZEN.read_bytes(),'examples')
    good=cases();bad=bad_controls()
    if args==['--pipe']:print(encode([good,bad]).decode())
    elif args[:1]==['--reference']:reference(Path(args[1]),good+list(doc['illustrations'].values()))
    else:
        need(args in ([],['--freeze']),'mode')
        print('CPU cases',len(good),len(bad),sum(bool(x[-1])for x in good),sum(x[-1]for x in good))
        for k,a in doc['illustrations'].items():print(k,a[4]['original'],a[4]['bounds'])
