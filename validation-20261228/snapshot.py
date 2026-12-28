"""Summarize only anonymized public hardware statistics. No private miner data."""
from pathlib import Path
import sys,statistics as st,json
from collections import Counter
root=Path(__file__).resolve().parent
def need(x,k):
    if not x:raise ValueError(k)
def describe(data):
    parts={}
    same=[];both=[]
    for name,pci in [('dv2','10de:2b8c'),('std','10de:2b85')]:
        d=data[name]
        need(d['pci']==pci and d['numeric'],'source')
        rows=d['numeric']
        need(len(rows)==d['rows']==sum(x['count'] for x in d['pages']),'all numerical rows and unique short identifiers')
        need(all(isinstance(x['speed'],float) and x['speed']>0 and isinstance(x['marked_verified'],bool) for x in rows),'rates and status')
        pl=[x for x in rows if x['limit']==400]
        if name=='std':need(len(pl)==len(rows),'400 W filter')
        speed=[x['speed'] for x in pl]
        verified=[x['speed'] for x in pl if x['marked_verified']]
        need(speed and verified,'PL 400 data')
        same.append({(x['version'],x['core'],x['mem']) for x in pl if x['core'] and x['mem']})
        both.append({(x['core'],x['mem']) for x in pl if x['core'] and x['mem']})
        parts[name]=dict(source=d['source'],pages=len(d['pages']),from_utc=d['pages'][0]['when'],until_utc=d['pages'][-1]['when'],
            scanned=len(rows),best_in_scan=max(x['speed'] for x in rows),limit400=len(pl),median=st.median(speed),best=max(speed),
            ge400=sum(t>=400 for t in speed),marked_verified=len(verified),marked_best=max(verified),marked_ge400=sum(t>=400 for t in verified),
            # Sorted value counts (integer tenths), without identifiers or profiles.
            rate_tenths=[[k,n] for k,n in sorted(Counter(round(x*10) for x in speed).items())],
            verified_tenths=[[k,n] for k,n in sorted(Counter(round(x*10) for x in verified).items())])
    parts['same_locked_clocks_version']=len(same[0]&same[1])
    parts['same_locked_clocks_ignore_version']=len(both[0]&both[1])
    return parts
def verify(doc):
    for k in ('dv2','std'):
        s=doc[k]
        def unpack(key):
            p=s[key]
            need(all(type(a)==type(n)==int and a>0 and n>0 for a,n in p),'invalid table')
            need([a for a,_ in p]==sorted(set(a for a,_ in p)),'duplicate or unsorted rates')
            return [a for a,n in p for _ in range(n)]
        rates=unpack('rate_tenths');v=unpack('verified_tenths')
        need(len(rates)==s['limit400']<=s['scanned'] and rates[-1]/10==s['best']<=s['best_in_scan'],'total')
        need(st.median(rates)/10==s['median'] and sum(t>=4000 for t in rates)==s['ge400'],'count/median')
        need(len(v)==s['marked_verified'] and not (Counter(v)-Counter(rates)),'verified group')
        need(max(v)/10==s['marked_best'] and sum(t>=4000 for t in v)==s['marked_ge400'],'marked results')
if __name__=='__main__':
    if len(sys.argv)==2:
        p=Path(sys.argv[1])
        doc=describe({k:json.loads((p/f'market_{k}.json').read_bytes()) for k in ('std','dv2')})
        verify(doc)
        print(json.dumps(doc,sort_keys=True,separators=(',',':')))
    elif len(sys.argv)==1:
        doc=json.loads((root/'snapshot.json').read_bytes())
        verify(doc)
        for k in ('dv2','std'):
            s=doc[k]
            print(k,s['limit400'],'profiles, median',s['median'],'max',s['best'],'at least 400',s['ge400'],'marked at least 400',s['marked_ge400'])
    else:raise SystemExit('snapshot.py [FOLDER_WITH_PUBLIC_NUMERIC_TABLES]')
