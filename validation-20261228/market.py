"""Read only publicly displayed measurements. Skip usernames, links to miners and unrelated models."""
from __future__ import annotations
import re,html,statistics as st,time,json,datetime as dt,hashlib
from urllib.request import urlopen,Request
from urllib.parse import urljoin,urlparse,parse_qs
from pathlib import Path
root=Path(__file__).resolve().parent
def clean(s):
    return html.unescape(re.sub(r'<[^>]+>','',s)).strip()
def parse(doc):
    nxt=[html.unescape(x) for x in re.findall(r'href="([^"]*)"',doc) if x.startswith('/browse?') and 'offset=' in x]
    allrows=[]
    for t in re.findall(r'<tr[ >][\s\S]*?</tr>',doc):
        r=[clean(s) for s in re.findall(r'<td\b[^>]*>(.*?)</td>',t,re.S)]
        if not r:continue
        if len(r)!=18:raise ValueError(('column count',len(r)))
        allrows.append(r)
    return nxt,allrows
def num(x):
    if x in ('n/a','auto','-','—',''):return None
    try:return float(x.replace(',','').strip().replace('−','-'))
    except ValueError:return None
def collect(url,pci,pages=16):
    out=[];meta=[];ids=set();offset=0;start=url
    while True:
        if len(meta)>=pages:raise ValueError('too many pages')
        if meta:time.sleep(1.25)
        if urlparse(url).netloc!='oc.peakminer.org' or not url.startswith('https://oc.peakminer.org/browse?'):raise ValueError('source')
        for j in range(3):
            try:
                with urlopen(Request(url,headers={'User-Agent':'Mozilla/5.0 (aggregate hardware benchmark review)'}),timeout=22) as r:
                    if r.geturl()!=url:raise ValueError('url mismatch')
                    raw=r.read()
                break
            except Exception:
                if j==2:raise
                time.sleep(4+3*j)
        doc=raw.decode()
        if 'Pearl Mining Overclock' not in doc:raise ValueError('wrong algorithm')
        nxt,rows=parse(doc)
        meta.append(dict(url=url,when=dt.datetime.now(dt.UTC).isoformat(timespec='seconds'),count=len(rows),digest=hashlib.sha256(raw).hexdigest()))
        for r in rows:
            if r[0] in ids:continue
            ids.add(r[0])
            if r[2].lower()!=pci:continue
            entry=dict(limit=num(r[10]),watts=num(r[11]),speed=num(r[12]),core=num(r[6]),mem=num(r[8]),version=r[15],marked_verified='verified' in r[4].lower() and 'unverified' not in r[4].lower(),date=r[17])
            if entry['speed'] and entry['speed']>0:out.append(entry)
        candidates=[urljoin(start,t) for t in nxt if int(parse_qs(urlparse(t).query).get('offset',['0'])[0])>offset]
        print(pci,offset,len(rows),len(out),flush=True)
        if not candidates:break
        if len(candidates)!=1:raise ValueError('next')
        url=candidates[0];offset=int(parse_qs(urlparse(url).query)['offset'][0])
    return dict(pci=pci,source=start,pages=meta,rows=len(ids),numeric=out)
def summary(z):
    t=[x['speed'] for x in z]
    if not t:return {'count':0}
    return dict(count=len(t),median=st.median(t),low=min(t),high=max(t),at_least_400=sum(x>=400 for x in t),verified=sum(x['marked_verified'] for x in z))
def stats(data):
    a=data['numeric']
    s={'all':a,'limit400':[x for x in a if x['limit']==400],
       'limit_le400':[x for x in a if x['limit'] and x['limit']<=400],
       'drawn_390_410':[x for x in a if x['watts'] and 390<=x['watts']<=410],
       'limit400_drawn390_410':[x for x in a if x['limit']==400 and x['watts'] and 390<=x['watts']<=410],
       'v223':[x for x in a if x['version'].startswith('2.23.')],
       'v223400':[x for x in a if x['version'].startswith('2.23.') and x['limit']==400]}
    report={k:summary(v) for k,v in s.items()}
    print(report)
    return report
if __name__=='__main__':
    for name,url,pci in [('dv2','https://oc.peakminer.org/browse?gpuModel=RTX+5090+D+V2','10de:2b8c'),('std','https://oc.peakminer.org/browse?gpuModel=RTX+5090&wattMin=400&wattMax=400','10de:2b85')]:
        data=collect(url,pci)
        data['summary']=stats(data)
        (root/f'market_{name}.json').write_text(json.dumps(data,indent=1),'utf8')

