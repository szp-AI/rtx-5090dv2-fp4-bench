"""Endpoint-only adjacent-group contrasts and timing controls on the existing R46 records."""
from pathlib import Path
from itertools import pairwise
from bisect import bisect_left
import hashlib,sys,json
root=Path(__file__).resolve().parent
base=root.parent
def need(v,why):
    if not v:raise ValueError(why)
def fingerprint(path,sha):
    need(not path.is_symlink() and hashlib.sha256(path.read_bytes()).hexdigest()==sha,'hash '+path.name)
fingerprint(base/'r46/markers.py','a77722b639ca4bcbcf3b5fb58ba436973a3f89659f3fa9e71549450d889e4b7d')
sys.path.insert(0,str(base/'r46'))
import markers as m
G=170
SPACES=(1,2,53)
ODD=(1,53)
def manifest():
    expected={'neighbors.py','test_neighbors.py','verify.cjs','summary.json.gz','README.md','LICENSE','.gitattributes'}
    for line in (root/'SHA256SUMS').read_text('ascii').splitlines():
        h,f=line.split('  ')
        need(f in expected,'unknown or repeated file')
        fingerprint(root/f,h)
        expected.remove(f)
    need(not expected,'incomplete list')
def sign(n):return int(n>0)-int(n<0)
def med2(values):
    v=sorted(values)
    need(len(v)==8,'group width')
    return v[3]+v[4]
def endpoints(grid):
    need(len(grid)==G and all(x[-1]>x[0] for g in grid for x in g),'endpoint order')
    return [[med2(v[0] for v in g) for g in grid],
            [med2(v[-1]-v[0] for v in g) for g in grid],
            [med2(v[-1] for v in g) for g in grid]]
def edges(values,step):
    # Each directed edge appears once. For step=85 the undirected edges
    # repeat, leaving the same number of terms in all 85 mean differences.
    span=values[step:]+values[:step]
    delta=[b-a for a,b in zip(values,span,strict=True)]
    need(sum(delta)==0,'cycle')
    return [sum(map(abs,delta[::2])),sum(map(abs,delta[1::2])),
            sum(q>0 for q in delta),sum(q<0 for q in delta)]
def signature(values):
    need(len(values)==G,'group count')
    rows=[edges(values,k) for k in range(1,86)]
    totals=[x[0]+x[1] for x in rows]
    ranks=[1+sum(x<totals[0] for x in totals),sum(x<=totals[0] for x in totals)]
    return dict(d=[rows[k-1] for k in SPACES],rank=ranks,all85=m.sha(m.compact(rows)))
def divide(shift):
    # Each set uses five disjoint 17-group blocks. Discard connecting edges.
    tr=[];te=[]
    for j in range(G):
        block,index=divmod((j-shift)%G,17)
        if index==16:continue
        (te if block%2 else tr).append(j)
    def nodes(q):return {v for j in q for v in (j,(j+1)%G)}
    need(len(nodes(tr))==len(nodes(te))==85 and not nodes(tr)&nodes(te),'no shared groups')
    need(all(len(q)==80 and sum(i%2 for i in q)==40 for q in (tr,te)),'balanced folds')
    return tr,te
FOLDS=[divide(t) for t in range(34)]
def differences(v):
    return [abs(v[i]-v[(i+1)%G])*(1-2*(i%2)) for i in range(G)]
def hold(start,span):
    train=differences(start);test=differences(span)
    contrast=[]
    for tr,te in FOLDS:
        a=sum(train[x] for x in tr);b=sum(test[x] for x in te)
        # zero sign means no start preference; keep test ties separate.
        contrast.append([abs(a),abs(b),sign(a)*sign(b)])
    return sorted(contrast)
def best(starts,k):
    a,b,_,_=edges(starts,k)
    return 0 if a<b else 1 if b<a else None
def pool(grid,ops,k):
    # If each fixed pair moved as one, from its earliest start to its
    # latest end. Exact floor per term, nanounits of TOPS.
    need(k in ODD and ops>0,'pair scheme')
    ranges=[(min(v[0] for v in g),max(v[-1] for v in g)) for g in grid]
    answer=[]
    for p in (0,1):
        total=0
        for i in range(p,G,2):
            a,b=ranges[i];c,d=ranges[(i+k)%G]
            total+=ops*10**6//(85*(max(b,d)-min(a,c)))
        answer.append(total)
    return answer
def hit(group,skip,L,R,med):
    # Return two booleans ordered as seven peers, then all eight.
    extra=False
    for j,v in enumerate(group):
        for t in range(bisect_left(v,L),len(v)-1):
            if v[t+1]>R:break
            if 2*(v[t+1]-v[t])>3*med:continue
            if j!=skip:return 1,1
            extra=True
            break
    return 0,int(extra)
def central(grid,old,prior):
    lo,hi=old['first_ns'],old['last_ns']
    need(lo==max(v[0] for g in grid for v in g) and hi==min(v[-1] for g in grid for v in g),'span')
    gaps=[(a['left_ns'],a['right_ns']) for a in old['gaps']]
    med=old['median_ns']
    # direction is +/- in original sorted cyclic order, independent of
    # the arbitrary origin in each anonymous record.
    zero=lambda:[0,0]
    dirs=[[zero(),zero()] for _ in SPACES]
    by=[[[zero(),zero()] for _ in range(3)] for _ in ODD]
    counts=[0,0,0]
    for src,group in enumerate(grid):
        for skip,v in enumerate(group):
            for a,b in pairwise(v):
                if b-a<150000 or a<lo or b>hi or any(a<=x and y<=b for x,y in gaps):continue
                half=1 if 2*b<=lo+hi else 2 if 2*a>=lo+hi else 0
                counts[0]+=1
                if half:counts[half]+=1
                L=a+(b-a+3)//4;R=b-(b-a+3)//4
                for d,k in enumerate(SPACES):
                    for side,dist in enumerate([k,-k]):
                        dest=(src+dist)%G
                        y=hit(grid[dest],skip,L,R,med)
                        start=src if not side else dest
                        for j,h in enumerate(y):
                            dirs[d][side][j]+=h
                            if k in ODD:
                                f=by[ODD.index(k)]
                                f[0][start%2][j]+=h
                                if half:f[half][start%2][j]+=h
    need(counts==[prior[x] for x in ('common','early','late')],'anchor totals')
    for k,duo in zip(SPACES,dirs):
        for step,seen in zip((k,-k),duo):
            need(prior['strict'][step*77%G]==seen[0]<=seen[1]<=counts[0],'directed count')
        if k in ODD:
            b=by[ODD.index(k)]
            for q in (0,1):
                need(sum(w[q] for w in b[0])==sum(w[q] for w in duo),'pairing partition')
                need(all(v[q]<=counts[j] for j,t in enumerate(b) for v in t),'pairing bounds')
    return dict(count=counts,direction=dirs,pairing=by)
def inspect(i,r,g,old,prior):
    grid=[g[j*77%G] for j in range(G)]
    values=endpoints(grid)
    s,t,e=map(signature,values)
    row=dict(run=i,kind=r['kind'],blocks=r['requested'],phase=r['phase'],start=s,span=t,end=e,
             cv=hold(*values[:2]),chosen=[best(values[0],d) for d in ODD])
    if r['phase']!='small':
        need(r['ops']==G*8*128*2048*(32768 if r['kind']=='fp4' else 8192),'work')
        row['model']=[pool(grid,r['ops'],k) for k in ODD]
    if r['phase']=='observed':
        row['markers']=central(grid,old[i],prior[i])
    return row
def run():
    m.manifest()
    fingerprint(base/'r49/gaps.json.gz','a33ad22c196ea5ef1ae31fae4186ddcf83477c8c6001c544a9444bc3ec344223')
    fingerprint(base/'r50/offsets.json.gz','f4cd55e4b2a1de874b33d6a2a8dc97675daf26eca10671cc4fc2b560be6c4cd1')
    old={r['run']:r for r in m.load(base/'r49/gaps.json.gz')['records']}
    prior={r['run']:r for r in m.load(base/'r50/offsets.json.gz')['runs']}
    doc,ix=m.open_run()
    rows=[inspect(i,r,g,old,prior) for i,r,g in m.expand(doc['runs'],ix)]
    return rows
def total(rows):
    def sign_counts(v):return [v.count(x) for x in (1,0,-1)]
    def grouped(data):
        z={}
        z['n']=len(data)
        for k in ('start','span','end'):
            sums=[sum(sum(r[k]['d'][j][:2]) for r in data) for j in range(3)]
            better=sign_counts([sign(sum(r[k]['d'][2][:2])-sum(r[k]['d'][0][:2])) for r in data])
            ranked=[r[k]['rank'][1] for r in data]
            direct=sign_counts([sign(r[k]['d'][0][2]-r[k]['d'][0][3]) for r in data])
            z[k]=dict(sums=sums,closer=better,positive=direct,unique_first=ranked.count(1),
                      last_rank=max(ranked))
        def compare(k,j,d):
            selected=[r for r in data if r['chosen'][j] is not None]
            value=[r[k]['d'][d][1-r['chosen'][j]]-r[k]['d'][d][r['chosen'][j]] for r in selected]
            return dict(missing=len(data)-len(selected),effect=sum(value),outcomes=sign_counts([sign(x) for x in value]))
        z['paired']={k:[compare(k,0,0),compare(k,1,2)] for k in ('span','end')}
        z['cv']=sign_counts([t[2] for r in data for t in r['cv']])
        z['all_folds']=sum(all(t[2]>0 for t in r['cv']) for r in data)
        z['majority']=sum(sum(t[2]>0 for t in r['cv'])>17 for r in data)
        z['train_ties']=sum(a==0 for r in data for a,b,c in r['cv'])
        if all('model' in r for r in data):
            chosen=[r['model'][0][r['chosen'][0]] for r in data if r['chosen'][0]!=None]
            z['pair_model_peak']=max(chosen) if chosen else None
        return z
    def alternate(data,mode):
        d=[r['markers'] for r in data]
        matrix=[[sum(r['direction'][i][j][mode] for r in d) for j in [0,1]] for i in range(3)]
        def outcomes(index,selector):
            den=win=rest=0
            signs=[];flips=[];ties=[];missing=[]
            for r in data:
                panel=r['markers']['pairing'][index]
                if selector=='start':
                    chosen=r['chosen'][index];sample=0
                else:
                    p,q=(v[mode] for v in panel[1])
                    chosen=None if p==q else int(p>q)
                    sample=2
                if chosen is None:
                    missing.append(r['run']);continue
                a=panel[sample][chosen][mode];b=panel[sample][1-chosen][mode]
                win+=a;rest+=b
                den+=r['markers']['count'][sample]
                signs.append(sign(b-a))
                if a>b:flips.append(r['run'])
                if a==b:ties.append(r['run'])
            return dict(hits=[win,rest,den],outcomes=sign_counts(signs),flips=flips,ties=ties,unselected=missing)
        return dict(anchors=sum(x['count'][0] for x in d),directions=matrix,
            order=sign_counts([sign(x['direction'][0][1][mode]-x['direction'][0][0][mode]) for x in d]),
            closer=sign_counts([sign(sum(a[mode] for a in x['direction'][2])-
                   sum(a[mode] for a in x['direction'][0])) for x in d]),
            by_first=[outcomes(i,'first') for i in range(2)],by_start=[outcomes(i,'start') for i in range(2)])
    result={}
    for k in ('int8','fp4'):
        own=[q for q in rows if q['kind']==k]
        one=[r for r in own if r['phase']=='small']
        full=[r for r in own if r['phase'] in ('forward','reverse')]
        seen=[r for r in own if r['phase']=='observed']
        need((len(one),len(full),len(seen))==(8,16,8),'partition')
        result[k]=dict(small=grouped(one),endpoints=grouped(full),observed=grouped(seen),
                       seven=alternate(seen,0),eight=alternate(seen,1))
    return result
if __name__=='__main__':
    manifest()
    rows=run()
    report=dict(runs=rows,summary=total(rows))
    need(m.compact(report)==m.compact(m.load(root/'summary.json.gz')),'reproduction')
    print(json.dumps(report['summary']))
