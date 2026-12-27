"""Local pre/post markers versus the actual final interval on the whole device. Replays R46."""
from pathlib import Path
from bisect import bisect_left,bisect_right
from itertools import chain
from statistics import median
import sys,json,hashlib
root=Path(__file__).resolve().parent
prior=root.parent/'r46'
def need(q,msg):
    if not q:raise ValueError(msg)
def pin(path,hexdigest):
    need(not path.is_symlink() and hashlib.sha256(path.read_bytes()).hexdigest()==hexdigest,path.name)
pin(prior/'markers.py','a77722b639ca4bcbcf3b5fb58ba436973a3f89659f3fa9e71549450d889e4b7d')
sys.path.insert(0,str(prior))
import markers as m
def manifest():
    want={'README.md','end_effect.py','test_end.py','independent.cjs','effects.json.gz','.gitattributes','LICENSE'}
    for line in (root/'SHA256SUMS').read_text('ascii').splitlines():
        h,k=line.split('  ')
        need(k in want,'unsafe or repeated path');want.remove(k);pin(root/k,h)
    need(not want,'incomplete set')
def cutoff(group,k,allow_tie=False):
    a=min(v[k] for v in group[:4])
    b=max(v[k] for v in group[:4])
    s=max(v[0] for v in group[4:])
    c=max(v[k] for v in group[4:])
    need(0<k<=128 and s<a<=b<c and all(v[k]>b for v in group[4:]),'split order')
    before=after=0;windows=[]
    for v in group[4:]:
        lo=bisect_right(v,a)-1
        hi=bisect_right(v,b)-1
        need(0<=lo<=hi<k,'crossing')
        before+=lo;after+=hi
        j=bisect_left(v,b) if allow_tie else hi+1
        # Last complete segment ending by a. First complete segment
        # starting strictly after b, not extending beyond the cut k.
        if lo<1 or j+1>k:windows.append(None)
        else:windows.append((v[lo]-v[lo-1],v[j+1]-v[j],lo,j+1))
    slope=(4*k-after-4)*(a-s)>(before+4)*(c-b)
    return slope,windows
def measure(rows):
    if not rows:return [0,None,None,0,0,0,0]
    return [len(rows),int(2*median(t[0] for t in rows)),int(2*median(t[1] for t in rows)),
        sum(a>b for a,b,*_ in rows),sum(a-b>64 for a,b,*_ in rows),
        sum(a-b>320 for a,b,*_ in rows),sum(a-b>5000 for a,b,*_ in rows)]
def compare(left,right):
    pairs=[(x,y) for x,y in zip(left,right,strict=True) if x and y]
    short=[(x,y) for x,y in pairs if max(x[:2]+y[:2])<150000]
    def result(q):
        steps=[[x[0]-x[1]>64,y[0]-y[1]>64] for x,y in q]
        joint=[sum(2*u+v==k for u,v in steps) for k in range(4)]
        return [measure([x for x,y in q]),measure([y for x,y in q]),joint]
    return dict(all=result(pairs),short=result(short))
def cuts(grid):
    curves={}
    for k in range(120,129):
        answers=[cutoff(g,k) for g in grid]
        curves[k]=[list(a) for a in zip(*answers,strict=True)]
    main=curves[128][0]
    by=[]
    for k in range(120,129):
        flags,windows=curves[k]
        sample=[v for row in windows for v in row if v is not None]
        by.append([k,sum(flags),sum(a and b for a,b in zip(flags,main)),measure(sample),
                   sum(v[3]==k for v in sample)])
    def take(k):return list(chain.from_iterable(curves[k][1]))
    ties=compare(*[[x for g in grid for x in cutoff(g,k,True)[1]] for k in (126,128)])
    triple=[q for q in zip(take(126),take(127),take(128),strict=True) if all(q)]
    def combined(items):
        return dict(steps=[measure(col) for col in zip(*items,strict=True)],
                    falling=sum(x[1]>y[1]>z[1] for x,y,z in items))
    positions=[]
    for k in (126,127,128):
        sides=[0]*4
        for g,line in zip(grid,curves[k][1]):
            a=min(v[-1] for v in g[:4]);b=max(v[-1] for v in g[:4])
            for v,r in zip(g[4:],line):
                if r is None:continue
                j=r[3];start=v[j-1];end=v[j]
                t=0 if end<a else 1 if start<a and end>b else 2 if start>b else 3
                sides[t]+=1
        positions.append(sides)
    return dict(trace=by,matched=compare(take(126),take(128)),allow_tie=ties,position=positions,
                triple=combined(triple),short_triple=combined([q for q in triple if all(max(t[:2])<150000 for t in q)]))
def dual(x,delay):
    # Twice the predicted duration. No measurements of the target stage
    # or the stage following it enter this function.
    need(x>0,'duration')
    return x+min(x,max(0,delay))
def transition(g):
    # All four later warps, selected before agreement checks, use relative
    # delays at the same lane index. No tracking a group between records.
    need(len(g)==170,'control ring')
    delays=[[max(q[-1] for q in seq[:4])-v[126] for v in seq[4:]] for seq in g]
    all_errors=[]
    for j,seq in enumerate(g):
        for k,v in enumerate(seq[4:]):
            x=v[126]-v[125];y=v[127]-v[126];z=v[128]-v[127]
            values=[4*x,3*x]+[2*dual(x,delays[(j+d*77)%170][k]) for d in (0,1,-1,53,-53)]
            all_errors.append([max(x,y,z),*[abs(4*y-u) for u in values]])
    return all_errors
def fit(rows):
    def stats(items):
        return [len(items),[[int(median(col)*2),sum(x<=4000 for x in col)] for col in list(zip(*items,strict=True))[1:]]]
    return dict(all=stats(rows),short=stats([v for v in rows if v[0]<150000]))
def same_step(grid):
    out=[]
    for first in [0,4]:
        q=[(v[127]-v[126],v[128]-v[127]) for g in grid for v in g[first:first+4]]
        out.append([measure(q),measure([t for t in q if max(t)<150000])])
    return out
def final_interval(grid,r):
    # A single global boundary in each run. Do not add per-group tails.
    a=max(v[-1] for g in grid for v in g[:4])
    b=max(v[-1] for g in grid for v in g[4:])
    wall=r['wall_ns'];ops=r['ops']
    need(0<a<b<=wall and r['requested']>1 and r['phase']!='small','last timestamps')
    elapsed=wall-(b-a)
    num=ops*10**6
    result=dict(wall_ns=wall,ops=ops,first_end=a,last_end=b,suffix_ns=b-a,
        raw_ntops=num//wall,erase_ntops=num//elapsed,extra_ppm=(b-a)*10**6//elapsed)
    if r['phase']=='observed':
        pending=[len(v)-bisect_right(v,a) for g in grid for v in g]
        n=1360*128
        low=sum(pending)
        high=sum(max(0,u-1) for u in pending)
        need(0<low<=680*128 and 0<=high<low and low-high<=680 and ops%n==0,'unmarked work')
        result.update(missing=low,strict_missing=high,active=low-high,
                      credited_ntops=[num*(n-s)//(n*elapsed) for s in [low,high]])
    return result
def run():
    m.manifest()
    old=root.parent/'r52/tails.json.gz'
    pin(old,'4e4794f5df8f6a9c36fa481c415690c31016c01380ef5ad06379f359c0601aae')
    earlier=m.load(old)['summary']
    doc,ix=m.open_run()
    rows=[];samples={}
    for i,r,grid in m.expand(doc['runs'],ix):
        if r['phase']=='small':continue
        one=r['requested']==1
        if one and r['phase']!='observed':continue
        row=dict(run=i,kind=r['kind'],phase=r['phase'],blocks=r['requested'])
        if not one:row['end']=final_interval(grid,r)
        if r['phase']=='observed':
            samples[i]=grid
            row['same_step']=same_step(grid)
            if not one:row['cuts']=cuts(grid)
            if not one and r['kind']=='fp4':row['transition']=fit(transition(grid))
        rows.append(row)
    need(len(rows)==40 and len(samples)==16,'coverage')
    summary={}
    for k in ('int8','fp4'):
        own=[t for t in rows if t['kind']==k]
        multi=[t['end'] for t in own if 'end' in t]
        dense=[t for t in multi if 'missing' in t]
        flat=lambda single:[g for t in own if t['phase']=='observed' and (t['blocks']==1)==single for g in samples[t['run']]]
        grid=flat(False)
        main=cuts(grid)
        need(len(own)==20 and len(multi)==18 and len(dense)==6 and len(grid)==1020,'kind')
        need(main['trace'][-1][1]==earlier[k]['progress']['faster'],'terminal test')
        peak=lambda field:max(t[field] for t in multi)
        summary[k]=dict(cuts=main,single=same_step(flat(True)),multi=same_step(grid),
            suffix_ns=[min(t['suffix_ns'] for t in multi),peak('suffix_ns')],
            peak_actual=peak('raw_ntops'),peak_erased=peak('erase_ntops'),max_extra_ppm=peak('extra_ppm'),
            missing=[min(t['missing'] for t in dense),max(t['missing'] for t in dense)],
            dense_erased=max(t['erase_ntops'] for t in dense),
            dense_credited=[max(t['credited_ntops'][i] for t in dense) for i in [0,1]])
        if k=='fp4':
            summary[k]['transition']=fit([z for t in own if 'cuts' in t for z in transition(samples[t['run']])])
    return dict(runs=rows,summary=summary)
if __name__=='__main__':
    manifest()
    out=run()
    need(m.compact(out)==m.compact(m.load(root/'effects.json.gz')),'replay')
    print(json.dumps(out['summary']))
