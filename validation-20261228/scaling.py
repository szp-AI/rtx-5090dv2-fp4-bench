"""Matched Pearl telemetry. Extrapolation checks only, with no device or miner access."""
from collections import defaultdict
from fractions import Fraction as Q
from itertools import combinations
from pathlib import Path
from statistics import median
import argparse,hashlib,json,re

ROOT=Path(__file__).resolve().parent
KEYS='core core_offset mem mem_offset mV'.split()
def ok(q,n):
    if not q:raise ValueError(n)
def wire(v):
    return json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')
def load(folder):
    result={}
    for label,pci in [('dv2','10de:2b8c'),('std','10de:2b85')]:
        doc=json.loads((Path(folder)/('market_'+label+'.json')).read_bytes())
        ok(doc['pci']==pci and '&version=any' in doc['source'],'model and version filter')
        rows=doc['numeric']
        ok(len(rows)==doc['rows']==sum(x['count'] for x in doc['pages'])>0,'page counts')
        clean=[]
        for r in rows:
            ok(set(r)==set(KEYS+['limit','watts','speed','version','marked_verified']),'measurement schema')
            def integer(x):
                ok(type(x) in (int,float) and int(x)==x,'resolution')
                return int(x)
            settings=[integer(r[k]) if r[k] is not None else None for k in KEYS]
            l,w,h=[integer(x) for x in [r['limit'],r['watts'],r['speed']*10]]
            ok((label=='dv2' or l==400) and min(l,w,h)>0 and type(r['marked_verified']) is bool,'units')
            ok(re.fullmatch(r'\d+\.\d+\.\d+(?:rc\d+)?',r['version']),'version')
            clean.append([r['version'],l,w,h,int(r['marked_verified']),*settings])
        result[label]=sorted(clean,key=wire)
    return result
def locked(r):return bool(r[5] and r[7])
def key(r):return tuple(r[5:])
def summary(rows):
    if not rows:return dict(n=0)
    rates=[x[3] for x in rows]
    marked=[x[3] for x in rows if x[4]]
    return dict(n=len(rows),lo=min(rates),hi=max(rates),mid20=int(median(rates)*2),ge400=sum(h>=4000 for h in rates),
                verified=len(marked),verified_ge400=sum(h>=4000 for h in marked),verified_hi=max(marked,default=None),
                pl400=sum(x[1]==400 for x in rows))
def extract(d):
    dv=d['dv2'];pl={k:[r for r in v if r[1]==400] for k,v in d.items()}
    def at(v,p):return [r for r in v if r[0].startswith(p)]
    latest=[r for r in dv if r[0]=='2.24.0']
    os={}
    for label,old in [('223',at(dv,'2.23.')),('222',at(dv,'2.22.')),('other',[r for r in dv if r[0]!='2.24.0'])]:
        matched=[]
        for a in latest:
            if not locked(a):continue
            candidates=[b for b in old if b[1]==a[1] and key(a)==key(b)]
            if not candidates:continue
            mh=median(b[3] for b in candidates)
            mw=median(b[2] for b in candidates)
            matched.append([a[1],len(candidates),int((a[3]-mh)*2),int((a[2]-mw)*2)])
        os[label]=sorted(matched)
    cross=[]
    for version in (False,True):
        sets=[{key(x)+(x[0],) if version else key(x) for x in v if locked(x)} for v in pl.values()]
        cross.append(len(sets[0]&sets[1]))
    low=[x for x in dv if x[1]<400]
    groups=defaultdict(list)
    for row in low:
        if locked(row):groups[(row[0],key(row))].append(row[1:4])
    shared=[]
    for records in groups.values():
        ok(len(records)==len({v[0] for v in records}),'multiple profiles in one cell, define aggregation first')
        if len(records)>=2:shared.append(sorted(records))
    lowkeys={(r[0],key(r)) for r in low if locked(r)}
    highkeys={(r[0],key(r)) for r in pl['dv2'] if locked(r)}
    return dict(digest={k:hashlib.sha256(wire(v)).hexdigest() for k,v in d.items()},
        cards={k:dict(all=summary(v),pl400=summary(pl[k]),b223=summary(at(v,'2.23.')),
                        b224=summary([r for r in v if r[0]=='2.24.0'])) for k,v in d.items()},
        overlap=os,cross=cross,below=[len(low),sum(locked(x) for x in low),sum(x[3]>=10*x[1] for x in low),
            sum(x[3]>=10*x[2] for x in low),len(lowkeys&highkeys)],
        claimed224=sum(v[3]>=10*v[1] for v in latest if v[1]<400),
        groups=sorted(shared))
def frac(v):
    return [v.numerator,v.denominator]
def study(pairs,drawn,economy):
    k=int(drawn)
    keep=[(a,b) for a,b in pairs if a[k]<b[k] and (not economy or a[2]>=10*a[k])]
    stats=[]
    for a,b in keep:
        gap=Q(a[2]*b[k]-b[2]*a[k],10*a[k])
        error=Q(abs(a[2]-b[2]),10)
        # Even under rounding to nearest 0.1 TH/s and (for measured power)
        # 1 watt, is the scaled prediction always higher?
        certain=(2*a[2]-1)*(2*b[k]-k)>(2*b[2]+1)*(2*a[k]+k)
        stats.append((gap,error,certain))
    if not stats:return dict(n=0)
    return dict(n=len(stats),excess=sum(v>0 for v,_,_ in stats),certain=sum(x for _,_,x in stats),
        unchanged_better=sum(u<abs(v) for v,u,_ in stats),equal=sum(u==abs(v) for v,u,_ in stats),
        mad_unchanged=frac(median(u for _,u,_ in stats)),mad_scaled=frac(median(abs(v) for v,_,_ in stats)),
        low=min(a[0] for a,b in keep),high=max(b[0] for a,b in keep))
def tests(raw):
    groups=raw['groups'];ok(groups and groups==sorted(groups),'sorted controls')
    for g in groups:
        ok(len(g)>=2 and [t[0] for t in g]==sorted(set(t[0] for t in g)),'ordered limits')
        for row in g:
            ok(len(row)==3 and all(type(x) is int and x>0 for x in row) and row[0]<400,'units and power domain')
    parts={'extremes':[(g[0],g[-1]) for g in groups],
           'all':[p for g in groups for p in combinations(g,2)]}
    return {k:{w:study(rows,d,e) for w,d,e in [('limit',0,0),('efficient_limit',0,1),('drawn',1,0),('efficient_drawn',1,1)]}
        for k,rows in parts.items()}
def make(raw):
    return dict(format='prl-public-scaling-1',source=raw,result=tests(raw),device_test=None,accepted=None)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path,nargs='?')
    p.add_argument('--print-json',action='store_true')
    args=p.parse_args()
    if args.folder:
        report=make(extract(load(args.folder)))
        if args.print_json:
            print(wire(report).decode());return
    else:report=make(json.loads((ROOT/'scaling.json').read_bytes())['source'])
    ok(wire(report)+b'\n'==(ROOT/'scaling.json').read_bytes(),'version or summary mismatch')
    print('Checked public matched controls',len(report['source']['groups']),'groups,',
        report['result']['all']['limit']['n'],'pairs. No long-run claims.')
if __name__=='__main__':main()
