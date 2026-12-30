"""Recompute the historical five-arm comparison from ordered elapsed times."""
from pathlib import Path
from itertools import combinations
from fractions import Fraction as F
from math import comb
import json,gzip,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from scale89 import enc,HERE,need,pin,sha
FP=['f4','f8','f2','f82','f42']
RAW={'manifest':'fc92063babcc4f9ba08720a0eb247de37cf8db0c2ae617e6c74002e3b5affba5',
     'steady':'7a8f650d163b6a3995d21c541901c7a6ea5221016655e9b2707f64b742170db2',
     'formats':'e689f750c5556b413de18246ae4b800cb4b5507affa08b187469369a8b325882'}
COMMIT='2bede6a9fb6907dce28ef5f8b74fc3cf1e3d4ce4'
def ops(n):return 510*128*64*128*2*(n*2)
def extract(folder):
    docs={k:json.loads(gzip.decompress(pin(folder/(k+'.json.gz'),h))) for k,h in RAW.items()}
    m=docs['manifest']
    ledger={}
    for k in ('formats','steady'):
        rows=[];previous=0
        for r in docs[k]['rows']:
            seed,n,tag=r['key'].split('_')
            j=int(seed[1:]);n=int(n)
            desc=m['inputs'][r['key']];arm=m['images'][tag]
            need(tag==r['tag'] and tag in FP and seed.startswith('e'),'arm')
            need([arm[a] for a in ('nt','registers','resident_ctas','loads','stores','sites')][:5]==[128,160,3,0,0],'program')
            need(arm['sites']['OMMA']==544 and r['cubin']==arm['cubin_sha256'] and r['smem']==arm['smem'],'image')
            need(desc['ops']==ops(n) and desc['rounds']==n and desc['grid']==[510,1],'work')
            need(desc['outputs']==m['inputs'][seed+'_'+str(n)+'_f4']['outputs'] and
                [v[1] for v in desc['outputs']]==r['got'],'outputs')
            need(len(desc['outputs'])==1 and desc['outputs'][0][0]==16711680,'size')
            need(r['safe'][1]['limit']==400 and previous<r['start']<r['end'],'monitor')
            if k=='steady':need(r['samples'] and all(x[1]['limit']==400 for x in r['samples']),'limit')
            previous=r['end']
            events=r['events']
            need(len(events)==(55 if k=='steady' else 1) and all(type(t) is int and t>0 for t in events),'events')
            rows.append([j,n,tag,r['depth'],r['end']-r['start'],sum(events)])
        ledger[k]=rows
    return dict(records=ledger,source=COMMIT,files=RAW)
def check(doc):
    need(set(doc)=={'records','source','files'} and doc['source']==COMMIT and doc['files']==RAW,'origin')
    d=doc['records'];need(set(d)=={'formats','steady'} and len(d['formats'])==240 and len(d['steady'])==10,'counts')
    for k,rows in d.items():
        for j in range(0,len(rows),10):
            g=rows[j:j+10];tags=[r[2] for r in g]
            need(len(g)==10 and sorted(tags[:5])==sorted(FP) and tags==tags[::-1],'reversal')
            need(len({(r[0],r[1]) for r in g})==1,'same input and length')
        for i,r in enumerate(rows):
            seed,n,tag,depth,wall,event=r
            need(all(type(x) is int and 0<=x<2**53 for j,x in enumerate(r) if j!=2),'timings')
            need(0<event<wall,'event')
            if k=='formats':
                need(seed==i//20 and n in (16384,32768) and depth*n==131072,'short')
            else:need(seed==12 and n==16384 and depth==12 and wall>=10**10,'long')
    for j in range(12):
        need({r[1] for r in d['formats'][20*j:20*j+20]}=={16384,32768},'both lengths')
    return d
def pvalue(a,b):
    n=a+b
    return min(F(1),F(2*sum(comb(n,k) for k in range(min(a,b)+1)),1<<n))
def summary(doc):
    d=check(doc)
    out={}
    for k,g in d.items():
        cells={}
        multiplier=55 if k=='steady' else 1
        for tag in FP:
            cell=[r for r in g if r[2]==tag]
            ns=sum(r[4] for r in cell);ev=sum(r[5] for r in cell)
            work=sum(ops(r[1])*r[3]*multiplier for r in cell)
            need(len({ops(r[1])*r[3] for r in cell})==1,'equal work')
            peak=min(r[4] for r in cell)
            cells[tag]=dict(ns=ns,event_ns=ev,work=str(work),windows=len(cell),
                wall_TOPS=work/(ns*1000),event_TOPS=work/(ev*1000),
                peak_TOPS=work/(peak*len(cell)*1000))
        out[k]=cells
    pairs={}
    def blocks(seed,tag,col):
        group=d['formats'][seed*20:seed*20+20]
        return sum(r[col] for r in group if r[2]==tag)
    for a,b in combinations(FP,2):
        options={}
        for k,col in [('wall',4),('event',5)]:
            u=[blocks(j,a,col) for j in range(12)]
            v=[blocks(j,b,col) for j in range(12)]
            obs=[F(y,x) for x,y in zip(u,v,strict=True)]
            wins=sum(x>1 for x in obs);losses=sum(x<1 for x in obs)
            rem=[F(sum(v)-sum(v[i] for i in drop),sum(u)-sum(u[i] for i in drop))
                 for n in (0,1,2) for drop in combinations(range(12),n)]
            need(len(rem)==79,'omissions')
            options[k]=dict(wins=wins,losses=losses,raw_p=float(pvalue(wins,losses)),
                input_span=list(map(float,(min(obs),max(obs)))),
                pooled_span=list(map(float,(min(rem),max(rem)))))
        pairs[a+'_'+b]=options
    for clock in ('wall','event'):
        seen=0
        for i,row in enumerate(sorted(pairs.values(),key=lambda q:q[clock]['raw_p'])):
            seen=max(seen,min(1,(10-i)*row[clock]['raw_p']))
            row[clock]['holm']=seen
    times=[q['ns'] for q in out['steady'].values()]
    return dict(compared=out,pairs=pairs,omit_per_pair=79,spread=max(times)/min(times)-1,
        long_inputs=1,short_inputs=12,independent_measurement=False)
def audit():
    f=HERE/'history89.json'
    raw=f.read_bytes();doc=json.loads(raw)
    need(enc(doc)+b'\n'==raw,'canonical')
    return summary(doc)
def main():
    if len(sys.argv)==3:
        f=HERE/'history89.json';raw=enc(extract(Path(sys.argv[2])))+b'\n'
        if sys.argv[1]=='--create':
            with f.open('xb') as out:out.write(raw)
        else:need(sys.argv[1]=='--compare','option')
        need(f.read_bytes()==raw,'evidence')
    else:need(len(sys.argv)==1,'arguments')
    result=audit()
    print('Earlier long series',[(k,round(q['wall_TOPS'],5)) for k,q in result['compared']['steady'].items()])
    for k in ['wall','event']:
        rows=[r[k] for r in result['pairs'].values()]
        print(k,'smallest adjusted p',min(q['holm'] for q in rows),
          'max pair spread, dropping 0-2 seeds',max(max(q['pooled_span'][1],1/q['pooled_span'][0])-1 for q in rows))
if __name__=='__main__':main()
