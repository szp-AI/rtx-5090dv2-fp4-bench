"""Prespecified probe protocol and score. No device interaction in this file."""
from pathlib import Path
from collections import Counter
from math import comb
from hashlib import sha256
import sys,json
HERE=Path(__file__).resolve().parent
TAGS=('q0','c8x64','m2l','m2h','m2e','m4l','m4h','m4e')
WIDTHS=(64,128,256)
TIMES=('wall_ns','inside_ns','event_ns')
N=144
FAMILY=6*3*2*3
REPETITIONS=24
def need(c,x):
    if not c:raise ValueError(x)
def enc(x):return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def digest(s):return sha256(s).hexdigest()
def integer(x):return type(x) is int and abs(x)<2**53
def tail(n,hits):
    need(integer(n) and integer(hits) and 0<=hits<=n<=144,'count')
    return sum(comb(n,k) for k in range(hits,n+1))
def sufficient(k):
    return FAMILY*100*tail(N,k)<=1<<N
def blocks(arm,width):
    """Each input contains 24 probes against each baseline. Assignment is
    deliberately absent. It must be made after verifying all eight controls.
    """
    need(arm in TAGS[2:] and integer(width) and width in WIDTHS,'choice')
    for i in range(6):
        for rep in range(REPETITIONS):
            for flip in (0,1):
                base=(i+rep+flip)&1
                phase=(rep+i//2+base)&1
                pair=[TAGS[base],arm]
                prefix=[pair[(j.bit_count()+phase)%2] for j in range(8)]
                yield (3+i,width,9*(rep*2+flip),pair,prefix)
def proof():
    plans=[]
    for arm in TAGS[2:]:
        for width in WIDTHS:
            z=list(blocks(arm,width))
            need(len(z)==2*N,'probe count')
            seen=Counter()
            for i,n,j,pair,prefix in z:
                need(n==width and pair[1]==arm and j%9==0 and 0<=j<432,'block')
                for power in (0,1,2):
                    a,b=[sum(m**power for m in range(8) if prefix[m]==tag) for tag in pair]
                    need(a==b,'matched moments')
                seen[i,pair[0],prefix[0]==arm]+=1
            need(len(seen)==24 and set(seen.values())=={12},'prefix balance')
            plans.append(dict(arm=arm,width=width,prefixes=digest(enc(z))))
    good=[k for k in range(N+1) if sufficient(k)]
    need(good==list(range(95,145)),'integer critical value')
    return dict(device=False,schemes=plans,n=N,first_pass=good[0],family=FAMILY,denominator=str(1<<N),
                numerator={str(k):str(tail(N,k)) for k in (94,95)},alpha=[1,100],
                draws=N*2,launches=N*18,conditions=['no anticipation','fresh fair assignment','complete probes'],
                decision='all six pass',direct_effect_size_ns=None)
def evaluate(arm,width,rows,bits):
    """Rows are the 2592 post-warm-up records of one fresh trial.

    Do not infer causal effects from a file alone. The caller must independently
    validate the source, input assignment, timing and generation of the labels.
    """
    need(len(rows)==18*N and len(bits)==2*N and all(integer(x) and x in (0,1) for x in bits),'volume')
    result={}
    for b in TAGS[:2]:
        result[b]=dict(choices=[0,0],times={t:dict(wins=[0]*6,ties=0,signed_sum_eighths=0) for t in TIMES})
    for ix,(index,nt,offset,pair,prefix) in enumerate(blocks(arm,width)):
        group=rows[ix*9:ix*9+9];flag=bits[ix];base=pair[0]
        d=result[base];d['choices'][flag]+=1
        for j,(r,expected) in enumerate(zip(group,prefix+[pair[flag]],strict=True)):
            need(all(integer(r[k]) for k in ('index','width','slot')) and
                 (r['index'],r['width'],r['slot'],r['tag'])==(index,nt,offset+j,expected),'schedule or draw')
            need(all(integer(r[k]) and 0<r[k]<2_000_000_000 for k in TIMES),'clock values')
        for k in TIMES:
            # All eight reference timings precede the random probe.
            u=8*group[8][k]-sum(row[k] for row in group[:8])
            delta=-u if flag else u
            q=d['times'][k]
            q['wins'][index-3]+=int(delta>0)
            q['ties']+=int(delta==0)
            q['signed_sum_eighths']+=delta
    for d in result.values():
        need(sum(d['choices'])==N,'baseline allocation')
        for q in d['times'].values():
            count=sum(q['wins'])
            q.update(total=count,upper_numerator=str(tail(N,count)),passes=sufficient(count))
    ok=all(q['passes'] for d in result.values() for q in d['times'].values())
    return dict(arm=arm,width=width,comparison=result,passes=ok)
def main():
    f=HERE/'design92.json';raw=enc(proof())+b'\n'
    if sys.argv[1:]==['--record']:
        with f.open('xb') as out:out.write(raw)
    else:need(len(sys.argv)==1,'mode')
    need(f.read_bytes()==raw,'frozen protocol')
    print('No device data. Critical count 95 of',N,'with',FAMILY,'comparisons, exact fractions checked.')
if __name__=='__main__':main()
