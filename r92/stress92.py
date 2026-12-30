"""Synthetic challenges for probe assignment and the fixed stopping rule."""
import json,sys
from pathlib import Path
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parent))
import probe92 as p
from probe92 import N,TAGS,HERE,TIMES,digest,enc,need
R91='eb5e1503538ebb447914cfff5e1712af300bede14f4d4d1373fd7baed237a626'
def sign_table():
    d=HERE.parent/'r91' if (HERE.parent/'r91').is_dir() else HERE.parent/'release/r91'
    need(digest((d/'SHA256SUMS').read_bytes())==R91,'finite order proof')
    raw=(d/'sign91.json').read_bytes()
    need(digest(raw)=='843ba6f3c1f461f98d04ffe8b1fff7115b075adc7cb0abef877db9a32370c4d1','table')
    return set(json.loads(raw)['positive'])
KEYS=sign_table()
KINDS=('equal','constant_gap','under','edge','last_clock','second_control','history4','visible','lagged')
def bit(j):
    # A fixed synthetic fixture chosen for replay, not a source of live draws.
    return ((j*j+5*j+11)^(j*3571+901)).bit_count()&1
def fixture(arm,width,kind):
    need(kind in KINDS,'case')
    records=[];flags=[];seen=Counter()
    hist=0o123
    for j,(i,w,offset,pair,prefix) in enumerate(p.blocks(arm,width)):
        b=pair[0]
        index=seen[b]
        seen[b]+=1
        x=bit(j);flags.append(x)
        for k,label in enumerate(prefix+[pair[x]]):
            row=dict(index=i,width=w,slot=offset+k,tag=label)
            for u,t in enumerate(TIMES):
                value=30500000-u*30000
                if kind=='constant_gap':
                    value-=650000*int(label==arm)
                elif kind=='history4':
                    value+=700000*(1 if hist in KEYS else -1)
                elif k==8:
                    # These examples stress arithmetic, not a claim that the
                    # actual null permits inspection of the next random draw.
                    if kind=='visible':value+=50000*(1-2*x)
                    elif kind=='lagged':value+=50000*(1-2*(flags[-2] if j else 0))
                    elif kind in ('edge','under','last_clock','second_control'):
                        critical=94 if (kind=='under' or kind=='last_clock' and u==2 or
                                      kind=='second_control' and b==TAGS[1]) else 95
                        value+=(1 if index<critical else -1)*(1-2*x)*5000
                row[t]=value
            records.append(row)
            hist=(8*hist+TAGS.index(label))%4096
    return records,flags
def upper_bound():
    # DP over all non-anticipating assignments. At most one of the two
    # possible next labels can score a strict win under the point null.
    # max() includes the tie action, under which neither label wins.
    prev=[1]+[0]*(N+1);tested=0
    for n in range(1,N+1):
        now=[1<<n]
        for k in range(1,N+2):
            now.append(max(prev[k-1]+prev[k],2*prev[k]))
            if k<=n:
                need(now[k]==p.tail(n,k),'adaptive upper bound');tested+=1
        prev=now
    return tested
def exhaustive():
    n=12
    dist=[]
    for kind in ['last','prefix','tie','anticipation']:
        hist=Counter()
        for x in range(1<<n):
            h=0;hits=0
            for step in range(n):
                bit=x>>step&1
                guess={'last':h&1,'prefix':(h*11+step).bit_count()%2,
                       'tie':-1 if h%4==0 else h.bit_count()%2,'anticipation':bit}[kind]
                hits+=guess==bit
                h=h*2+bit
            hist[hits]+=1
        counts=[hist[i] for i in range(n+1)]
        for k in range(n+1):
            if kind=='anticipation':need(sum(counts[k:])==1<<n,'visible assignments')
            elif kind=='tie':need(sum(counts[k:])<=p.tail(n,k),'ties')
            else:need(sum(counts[k:])==p.tail(n,k),'adaptive predictor')
        dist.append(dict(model=kind,counts=counts))
    return dist
def generate():
    scenarios={}
    for kind in KINDS:
        rows,log=fixture('m4e',256,kind)
        s=p.evaluate('m4e',256,rows,log)
        need(s['passes']==(kind in ('constant_gap','edge','visible')),'synthetic '+kind)
        scenarios[kind]=s
    return dict(device=False,examples=scenarios,dynamic=upper_bound(),small=exhaustive(),
                deterministic_fixture=True,fixed_history=R91)
def main():
    q=generate();b=enc(q)+b'\n'
    f=HERE/'examples92.json'
    if sys.argv[1:]==['--record']:
        with f.open('xb') as z:z.write(b)
    else:need(not sys.argv[1:],'mode')
    need(f.read_bytes()==b,'score fixtures')
    h=q['examples']['history4']['comparison']
    print('Synthetic fixtures',len(KINDS),'DP',q['dynamic'],'exhaustive paths',len(q['small'])*4096,
          'history4 totals',[r['times']['wall_ns']['total'] for r in h.values()])
if __name__=='__main__':main()
