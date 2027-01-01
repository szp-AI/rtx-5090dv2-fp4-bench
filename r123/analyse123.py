"""Measure all six-job windows on the actual host pointer plan under synthetic base addresses."""
import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import perm123 as p,inspect119 as a
from perm123 import HERE,need,enc,sha
BASE={1:11815,3:13503,6:13950}
def bursts(seq,data):
    # bit j of a mask labels physical group j, not its table index or address.
    masks=[[sum(1<<g for g in row) for row in data[i%6,t]] for i,t in enumerate(seq)]
    masks+=masks[:5];rows=[];totals=[]
    for start in range(360):
        x0,x1,x2,x3,x4,x5=masks[start:start+6]
        hits=[w|x|y|z|v|u for w,x,y,z,v,u in zip(x0,x1,x2,x3,x4,x5,strict=True)]
        freq=[0]*30
        for i in range(30):
            active=0
            for j in range(i,30):
                active|=hits[j]
                freq[j-i]+=active.bit_count()
        rows.append(freq);totals.append(sum(freq))
    return dict(lo=min(totals),hi=max(totals),total=sum(totals),first=totals.index(min(totals)),counts=totals,
        by_length=[list(map(fn,zip(*rows))) for fn in (min,max,sum)],digest=sha(enc(rows)))
def schedule(seq,m,data):
    need(len(seq)==360 and all(type(t) is int and 0<=t<30 for t in seq),'commands')
    timeline=a.agenda(seq,m)
    need(timeline['first180']==a.explicit(m,seq,data,180,6),'slot exposure')
    for c,x in zip((1,6,12),timeline['strip'],strict=True):
        need(x['missing']==a.explicit(m,seq,data,360,c),'physical group')
    return dict(agenda=timeline,bursts=bursts(seq,data))
def gate(m,seq,data,base,prior):
    z=schedule(seq,m,data)
    row=z['agenda']
    need(row['six']==[min(m*6,30)]*2 and row['first180']==0,'initial coverage')
    need(len(set((i%12,t) for i,t in enumerate(seq)))==360,'marker identities')
    for field in ['strip','ordinal']:
        for new,old in zip(row[field],prior['agenda'][field],strict=True):
            need(new['missing']==0 and new['hi']<=old['hi'] and
                new['min_hits']==new['max_hits']==old['max_hits'],'return time')
    need(z['bursts']['lo']>=BASE[m],'burst count')
    want=base['bursts']['by_length'][0]
    need(all(x>=y for x,y in zip(z['bursts']['by_length'][0],want,strict=True)),'duration regression')
    return z
def analyze():
    modes={}
    for m in (0,1,3,6):
        plan,data=a.transfer(m)
        seq=[p.rotation(m,i) for i in range(360)]
        for i in range(1800):
            need(p.coordinates(m,i)==(i%6,seq[i%360]) and
                 p.r.bridge.marker(i)==(150 if i%12<6 else 105),'cycle')
        item=dict(plan=plan,cycle=seq)
        if m:
            orig=a.modes(m)
            base=schedule(orig['fixed'][:360],m,data)
            prior=schedule(orig['balanced'][:360],m,data)
            need(base['bursts']['lo']==base['bursts']['hi']==BASE[m],'R112')
            new=gate(m,seq,data,base,prior)
            item.update(baseline=base,previous=prior,selected=new)
        else:need(seq==list(range(30))*12 and not plan['body'],'unchanged guard')
        modes[str(m)]=item
    return dict(offsets=p.OFFSETS,phase={str(k):v for k,v in p.Q.items()},modes=modes,hardware=False,
        starts=360,intervals=13950,commands=sum(x['plan']['reads'] for x in modes.values()))
if __name__=='__main__':
    f=HERE/'cases123.json'
    need(sys.argv[1:] in (['--write'],['--verify']),'command')
    u=analyze();buf=enc(u)+b'\n'
    if sys.argv[1]=='--write':
        with f.open('xb') as z:z.write(buf)
    need(f.read_bytes()==buf,'agreement')
    for m,t in u['modes'].items():
        if m=='0':continue
        for v in ['baseline','previous','selected']:
            x=t[v]['bursts'];y=t[v]['agenda']
            print(m,v,x['lo'],x['hi'],x['total'],[k['hi'] for k in y['strip']],[k['hi'] for k in y['ordinal']])
    print('Plan commands',u['commands'],sha(buf))
