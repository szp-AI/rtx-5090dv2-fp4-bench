"""Recompute the new public configurations and compare two anonymous multisets.
Only numeric tables stored by the operator are used. No network or miner access.
"""
from collections import Counter
from pathlib import Path
import json,sys,re
HERE=Path(__file__).resolve().parent
REF=HERE if (HERE/'scaling.py').is_file()else HERE.parent/'public'
sys.path.insert(0,str(REF))
import scaling as s
from scaling import ok,wire

TAGS=['dv2','std']
BASE='https://oc.peakminer.org/browse?gpuModel=RTX+5090'
def imported(path):
    data=s.load(path)
    pages={}
    for tag in TAGS:
        doc=json.loads((path/('market_'+tag+'.json')).read_bytes())
        source=BASE+('+D+V2' if tag=='dv2' else '&wattMin=400&wattMax=400')+'&version=any'
        ok(doc['source']==source,'public selection')
        seen=0
        for p in doc['pages']:
            ok(p['url']==source+('&offset='+str(seen) if seen else '') and
              type(p['count'])is int and 0<p['count']<=50 and
              re.fullmatch(r'[0-9a-f]{64}',p['digest']),'public pagination')
            seen+=p['count']
        ok(seen==len(data[tag]),'total')
        pages[tag]=len(doc['pages'])
    return data,pages
def delta(a,b):
    left=Counter(map(wire,a));right=Counter(map(wire,b))
    return [sum((left&right).values()),sum((left-right).values()),sum((right-left).values())]

def companion(rows):
    triples=[]
    for v in rows:
        if v[0]!='2.24.0' or not s.locked(v):continue
        same=[u for u in rows if u[1]==v[1] and s.key(u)==s.key(v)]
        def family(version):return sorted([x for x in same if x[0].startswith(version)])
        x,y,z=family('2.22.'),family('2.23.'),family('2.24.')
        if all(len(w)==1 for w in (x,y,z)):
            triples.append([v[1],[x[0][:1]+x[0][2:5],y[0][:1]+y[0][2:5],z[0][:1]+z[0][2:5]]])
    return sorted(triples)
def collect(old_dir,now_dir):
    old,op=imported(old_dir);cur,cp=imported(now_dir)
    baseline=json.loads((REF/'scaling.json').read_bytes())
    ok(wire(s.make(s.extract(old)))==wire(baseline),'December controls')
    result=s.make(s.extract(cur))
    details={}
    for tag in TAGS:
        src=cur[tag]
        def at400(v):return [r for r in v if r[1]==400]
        y=at400(src);current=[r for r in y if r[0]=='2.24.0']
        details[tag]=dict(all=delta(old[tag],src),limit=delta(at400(old[tag]),y),
             pl400_224=s.summary(current),pl400_223=s.summary([r for r in y if r[0].startswith('2.23.')]),
             pl400_close=s.summary([r for r in y if 398<=r[2]<=402]),
             close=s.summary([r for r in src if 398<=r[2]<=402]),
             exact=s.summary([r for r in src if r[2]==400]),
             rows224=sorted([r[2:5] for r in current]))
    return dict(schema='anonymous-profile-refresh-1',prior=baseline['source']['digest'],pages=[op,cp],
           details=details,common=companion(cur['dv2']),updated=result,local_acceptance=None)
def check(d):
    prior=json.loads((REF/'scaling.json').read_bytes())['source']
    q=d['updated'];x=q['source']
    ok(d['schema']=='anonymous-profile-refresh-1' and d['local_acceptance'] is None and
        d['prior']==prior['digest'] and wire(s.make(x))==wire(q),'summary and low-limit analysis')
    for tag in TAGS:
        extra=d['details'][tag];card=x['cards'][tag]
        for col,which in [('all','all'),('limit','pl400')]:
            a,b,c=extra[col]
            ok(a+b==prior['cards'][tag][which]['n'] and a+c==card[which]['n'] and
               all(type(i)is int and i>=0 for i in (a,b,c)),'multiset balance')
        rs=extra['rows224']
        ok(rs==sorted(rs) and extra['pl400_224']==s.summary([['2.24.0',400,*r]for r in rs]) and
            len(rs)==card['b224']['pl400'] and extra['pl400_223']['n']==card['b223']['pl400'],'version subset')
        ok(extra['pl400_close']['n']<=card['pl400']['n'] and extra['pl400_close']['n']==extra['close']['pl400']
           and extra['exact']['n']<=extra['close']['n'],'power selections')
        ok(x['digest'][tag]!=d['prior'][tag],'identical snapshots')
    return [d['details'][tag]['limit'] for tag in TAGS]
if __name__=='__main__':
    path=HERE/'profile_shift.json'
    if sys.argv[1:]:
        report=collect(Path(sys.argv[1]),Path(sys.argv[2]));check(report)
        if sys.argv[3:]==['--write']:
            with path.open('xb') as f:f.write(wire(report)+b'\n')
        ok(wire(report)+b'\n'==path.read_bytes(),'fresh summary')
    print('400 W matched / older only / later only',check(json.loads(path.read_bytes())))
