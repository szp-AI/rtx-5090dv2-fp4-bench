"""An offline timing counterexample. No programs, timing logs or GPU required."""
from pathlib import Path
from hashlib import sha256
from fractions import Fraction as F
from itertools import permutations
import sys,json
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r87').is_dir() else HERE.parent/'release'
R87='4ae69a796e84bd3af0519590e45281be66b340d6f895448f9ade60b14c2a18be'
FIXED='843ba6f3c1f461f98d04ffe8b1fff7115b075adc7cb0abef877db9a32370c4d1'
def need(x,t):
    if not x:raise ValueError(t)
def enc(d):return json.dumps(d,separators=(',',':'),allow_nan=False,sort_keys=True).encode()
def sha(x):return sha256(x).hexdigest()
def pin(p,h):
    raw=p.read_bytes();need(sha(raw)==h,'frozen '+p.name);return raw
for line in pin(ROOT/'r87/SHA256SUMS',R87).decode().splitlines():
    h,name=line.split('  ')
    need(Path(name).name==name,'name')
    pin(ROOT/'r87'/name,h)
sys.path.insert(0,str(ROOT/'r87'))
import score87 as score,stress87
from score87 import CLOCKS,TAGS,ORDER
AMPLITUDES=(650000,700000)
ALT=(0,7,3,4,5,2,1,6)
NOM=30500000
def sign_table():
    d=json.loads(pin(HERE/'sign91.json',FIXED))
    keys=d.pop('positive')
    need(len(keys)==366 and all(type(k) is int and 0<=k<4096 for k in keys)
         and keys==sorted(set(keys)),'history keys')
    need(enc(d)==enc(dict(schema='synthetic_4',default=-1,depth=4,device=False,nominal_ns=NOM,target=7)),'fixed table')
    return frozenset(keys)
KEYS=sign_table()
def sign(history):
    a,b,c,d=history
    return 1 if 512*a+64*b+8*c+d in KEYS else -1
def palette(i,h,style):
    if style=='paired':
        perm=[0,1,2,4,3,7,5,6]
        board=[(perm[q^i^[0,4,2][h]]+[0,4,0][h])%8 for q in range(8)]
        return [board.index(j) for j in range(8)]
    step=2*((i+h)%4)+1
    if style=='reverse':step=-step
    return [(i+3*h+j*step)%8 for j in range(8)]
def plan(style):
    need(style in ('forward','reverse','paired','swap3','even','odd'),'plan')
    seq=[0,1,2,3]
    out=[]
    for i,widths in enumerate(permutations(range(3))):
        for rank,h in enumerate(widths):
            p=palette(i,h,style)
            for r in range(8):
                jumps=list(ALT if style=='swap3' else ORDER)
                if (style=='even' and r%2==0) or (style=='odd' and r%2==1):
                    jumps[1],jumps[6]=jumps[6],jumps[1]
                for j,step in enumerate(jumps):
                    v=p[(r+step)%8]
                    out.append(dict(index=i+3,width=64<<h,rank=rank,row=r,column=j,slot=r*8+j,phase='plain',
                        label=v,tag=TAGS[v],past=tuple(seq[-4:])))
                    seq.append(v)
    need(len(out)==1152,'schedule')
    return out
def trace(style,amp):
    series=plan(style)
    for s in series:
        y=NOM+amp*sign(s['past'])
        s.update(wall_ns=y,inside_ns=y-10000,event_ns=y-20000)
    return series
def score_schedule(style,amp):
    series=trace(style,amp)
    result=[]
    for nt in [64,128,256]:
        rows=[r for r in series if r['width']==nt]
        a=score.check(rows)
        k='m4e'
        old=[stress87.raw(rows,k,control,t) for control in TAGS[:2] for t in CLOCKS]
        ratios=[q[1] for q in old]
        estimates=[b[t][k+'_'+control] for b in a['blocks'] for t in CLOCKS for control in TAGS[:2]]
        need(len(old)==6 and all(u for u,r in old) and k in a['eligible'] and len(a['passing'][k])==6,'numeric screen')
        lower=[min(x[i] for x in estimates) for i in range(3)]
        need(min(lower)>0 and lower[0]>=650000,'deletions')
        worst=min(ratios)
        result.append(dict(style=style,width=nt,raw=6,passing=a['passing'][k],ratio=[worst.numerator,worst.denominator],
                           min_ns=lower,all_inputs=6))
    return result
def old_edges(amp):
    before=trace('forward',amp);after=trace('swap3',amp)
    zeros=0;edges=0;common=0;different=0;cycles=0
    for i in range(0,len(before),64):
        total=0
        for r in range(i,i+64,8):
            u,v=r+1,r+5
            a,b=before[u]['label'],before[v]['label']
            need(after[u]['label']==b and after[v]['label']==a,'swap')
            for t in (u,v):
                x,y=before[t]['past'],after[t]['past']
                need(x[-3:]==y[-3:],'three')
                common+=int(x==y);different+=int(x!=y)
            d1=before[u]['wall_ns']-after[u]['wall_ns']
            d5=before[v]['wall_ns']-after[v]['wall_ns']
            delta=amp*(int(b==7)-int(a==7))
            need(d1-d5==2*delta,'edge differences')
            edges+=1;zeros+=int(delta==0);total+=delta
        need(total==0,'cycle')
        cycles+=1
    need((common,different,zeros,edges,cycles)==(1,287,108,144,18),'inventory')
    # The first pair is labels 2 and 7. At column 1 all four previous
    # labels agree. To forge this specific edge the other difference has
    # magnitude 2*amp. That is tight for the prescribed eight-label pattern.
    need(before[1]['past']==after[1]['past'] and before[1]['label']==2 and before[5]['label']==7
        and abs(before[5]['wall_ns']-after[5]['wall_ns'])==2*amp,'edge witness')
    return dict(cycles=cycles,edges=edges,unchanged_four=common,changed_four=different,
                forged_ns=amp,nonzero_edges=edges-zeros)
def generate():
    scenarios=[]
    for amp in AMPLITUDES:
        rows=[q for style in ('forward','reverse','paired') for q in score_schedule(style,amp)]
        scenarios.append(dict(amplitude_ns=amp,screen=rows,pair_test=old_edges(amp),
                              passes=len(rows),raw_tests=sum(q['raw'] for q in rows)))
    return dict(device=False,observed=False,equal_speed=True,target='m4e',table=FIXED,source=R87,scenarios=scenarios)
def main():
    raw=enc(generate())+b'\n';f=HERE/'counter91.json'
    if sys.argv[1:]==['--record']:
        with f.open('xb') as z:z.write(raw)
    else:need(not sys.argv[1:],'mode')
    need(raw==f.read_bytes(),'summary')
    for row in json.loads(raw)['scenarios']:
        speed=min(F(*q['ratio']) for q in row['screen'])
        print(row['amplitude_ns'],row['passes'],float((speed-1)*100),
              min(q['min_ns'][2] for q in row['screen']),row['pair_test']['cycles'])
if __name__=='__main__':main()
