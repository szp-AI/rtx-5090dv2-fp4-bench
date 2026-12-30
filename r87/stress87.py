"""Adversarial timing fixtures. No device launches, observations or forecasts."""
from pathlib import Path
from itertools import product,permutations
from fractions import Fraction as F
import json,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import score87 as s
from proof87 import OLD,ORDER,labels,ROOT,need,enc,solve,dot
from score87 import TAGS,CLOCKS,effects,compare
NOMINAL=30500000
BASE=70093866270720
def design(layout):
    # Last two warm launches from the planned input 2, rank 2.
    tail=[TAGS[2],TAGS[3]]
    result=[[] for _ in range(3)]
    for i,widths in enumerate(permutations(range(3))):
        for rank,h in enumerate(widths):
            ring=[TAGS[(i+3*h+(1+2*((i+h)%4))*k)%8] for k in range(8)]
            for pos,r in enumerate(labels(layout)):
                name=ring[r]
                result[h].append(dict(index=i+3,row=pos//8,column=pos%8,rank=rank,tag=name,
                    slot=pos,phase='plain',history=tuple(tail[-2:])))
                tail.append(name)
    return result
def raw(series,k,base,t):
    a=[v for v in series if v['tag']==k];b=[v for v in series if v['tag']==base]
    need(len(a)==len(b)==48,'raw')
    total=lambda group:sum(v[t] for v in group)
    A=total(a);B=total(b)
    win=True;inputs=0
    for name in ['row','column','rank','index']:
        for i in set(r[name] for r in series):
            x=total([r for r in a if r[name]==i]);y=total([r for r in b if r[name]==i])
            win=win and A-x<B-y
            if name=='index':inputs+=int(x<y)
    return (win and inputs>=5 and F(B,A)>=F('1.02244') and F(BASE*48,1000*A)>=F('2311.7824'),F(B,A))
def trial(arm,rows,depth,separate):
    context=lambda r:(r['index'] if separate else None,r['history'][-depth:])
    special={context(r) for r in rows if r['tag']==arm}
    for r in rows:
        z=NOMINAL+(-1000000 if context(r) in special else 1000000)
        r.update(wall_ns=z,inside_ns=z-10000,event_ns=z-20000)
    # The offsets are constant across tags. Test all three clocks against both controls.
    outcomes=[raw(rows,arm,b,t) for b in TAGS[:2] for t in CLOCKS]
    return all(u for u,_ in outcomes),min(v for _,v in outcomes)
def adversary(layout):
    result={}
    shapes=design(layout)
    for depth,separate in product([1,2],[False,True]):
        q=[];worst=0
        for rows in shapes:
            for k in TAGS[2:]:
                q.append(trial(k,rows,depth,separate))
                if layout==ORDER:
                    for i in range(0,len(rows),64):
                        group=rows[i:i+64]
                        ring=[group[j]['tag'] for j in range(0,64,8)]
                        y=[r['wall_ns'] for r in group if r['column']>=2]
                        score=effects(y)
                        for c in TAGS[:2]:
                            v=compare(score,ring.index(c),ring.index(k))
                            need(v==[0]*5,'synthetic history')
                            worst=max(worst,abs(v[0]))
        ratios=[v for _,v in q]
        result[str(depth)+('_input' if separate else '_common')]=dict(
            trials=len(q),raw=sum(win for win,_ in q),min_ratio=str(min(ratios)),max_ratio=str(max(ratios)),
            adjusted_max_abs_ns=worst if layout==ORDER else None)
    return result
def example(i,case):
    out=[]
    for pos,v in enumerate(labels(ORDER)):
        interval=NOMINAL+30000*(pos%8)-17000*(pos//8)+3700*i
        x,y=labels(ORDER)[(pos-2)%64],labels(ORDER)[(pos-1)%64]
        interval+=((19*x+247*y+i*x*y+113)%241-120)*7600
        if case=='signal' or (case=='four' and i<4):
            if v==5:interval-=900000
        if case=='two' and pos in (2,61):interval+=10000000 if pos==2 else -18000000
        if case=='miss' and v==5:interval-=649999
        if case=='edge' and v==5:interval-=650000
        if case=='clock' and v==5:interval-=1000000
        out.append(dict(index=3+i,phase='plain',slot=pos,tag=TAGS[v],wall_ns=interval+(1000000 if case=='clock' and v==5 else 0),
            inside_ns=interval-10000,event_ns=interval-20000))
    return out
CASES=['neutral','signal','two','four','miss','edge','clock']
def fixtures():
    for case in CASES:
        sample=s.check([q for i in range(6) for q in example(i,case)])
        need(sample['eligible']==([TAGS[5]] if case in ('signal','edge') else []),'case '+case)
        if case=='four':need(sample['passing'][TAGS[5]]==[3,4,5,6],'four of six')
        yield sample
def direct():
    # Directly refit omitted cases, without the correction formula.
    y=[NOMINAL+(((k+5)**4)%389)*1000+(1390000 if k==9 else 0) for k in range(48)]
    original,err,terms=effects(y)
    jobs=0
    for gone in [(),(0,),(24,),(31,),(0,1),(0,47),(9,37),(4,7),(13,45)]:
        keep=[i for i in range(48) if i not in gone]
        d,b=solve([s.MODEL[i] for i in keep])
        current=[F(0)]+[F(dot(row,[y[i] for i in keep]),d) for row in b[-7:]]
        for a in range(8):
            pred=F(original[a],s.D)
            if len(gone)==1:
                i=gone[0]
                pred-=F(s.W[a][i]*err[i],s.D*s.DIAG[i])
            if len(gone)==2:
                i,j=gone
                g,left,right=next((g,l,r) for k,h,g,l,r in terms if (k,h)==gone)
                pred-=F(s.W[a][i]*left+s.W[a][j]*right,s.D*g)
            need(pred==current[a],'omission prediction')
            jobs+=1
    return jobs
def one_fault():
    # Test each of the 1,152 plain positions against both controls and all candidates.
    # Adding a millisecond cannot reduce any candidate denominator. The ratio
    # test is a necessary first gate, so stop there when it already fails.
    checks=0;passed=0;worst=F(0)
    for sequence in design(OLD):
        for v in sequence:
            for arm in TAGS[2:]:
                times={k:NOMINAL*48+int(v['tag']==k)*1000000 for k in TAGS}
                ratio=min(F(times[b],times[arm]) for b in TAGS[:2])
                worst=max(worst,ratio)
                passed+=int(ratio>=F('1.02244'));checks+=1
    need(checks==6912 and passed==0 and worst==1,'single launch')
    return dict(delays=1152,checks=checks,both_ratio_pass=passed,highest_min_ratio=str(worst))
def stress():
    old=adversary(OLD);new=adversary(ORDER)
    need([t['raw'] for t in old.values()]==[0,0,5,18],'history replay')
    # A single changed launch can affect at most one of six input-specific contrasts.
    # For a pair of faults in one input at least one of the 1,128 refits is clean.
    return dict(legacy=old,current=new,examples=list(CASES),
        corrected=[t['eligible'] for t in fixtures()],refit_checks=direct(),
        one_fault_legacy=one_fault(),device=False)
if __name__=='__main__':
    if sys.argv[1:]==['--pipe']:
        print(enc(list(fixtures())).decode())
    else:
        result=stress()
        path=ROOT/'stress87.json'
        data=enc(result)+b'\n'
        if sys.argv[1:]==['--create']:
            with path.open('xb') as f:f.write(data)
        else:need(sys.argv[1:]==['--verify'],'mode')
        need(path.read_bytes()==data,'synthetic result')
        print('Raw choices out of 18',[[v['raw'] for v in result[k].values()] for k in ('legacy','current')])
        print('Refits',result['refit_checks'],'corrected fixtures',result['corrected'])
