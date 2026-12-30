"""Read only publicly displayed measurements. Skip usernames, links to miners and unrelated models."""
from __future__ import annotations
import re,html,statistics as st,time,json,datetime as dt,hashlib
from urllib.request import urlopen,Request
from urllib.parse import urljoin,urlparse,parse_qs
from pathlib import Path
root=Path(__file__).resolve().parent
def clean(s):
    return html.unescape(re.sub(r'<[^>]+>','',s)).strip()
# Two versions of the public browse page exist. Older rows had a field
# between PCI device id and state. Never infer speed from a neighbouring column.
MODELS={
    'dv2':('https://oc.peakminer.org/browse?gpuModel=RTX+5090+D+V2&version=any','10de:2b8c'),
    'std':('https://oc.peakminer.org/browse?gpuModel=RTX+5090&wattMin=400&wattMax=400&version=any','10de:2b85')}
HEADER=['Id','Card','Device id','State','Core ±','Core lock','Mem ±','Mem lock','mV','W limit','W drawn',
    'TH/s','GH/W','GH/W real','Version','By','Added']
def need(flag,reason):
    if not flag:raise ValueError(reason)
def normalize(header):
    labels=[re.sub(r'\s+',' ',s).strip(' ↑↓') for s in header]
    if len(labels)==18 and labels[3] in ('Mode','Preset',''):del labels[3]
    need(labels==HEADER,'unexpected header or unit')
def parse(doc):
    nxt=[html.unescape(x) for x in re.findall(r'href="([^"]*)"',doc) if x.startswith('/browse?') and 'offset=' in x]
    header=[clean(t) for t in re.findall(r'<th\b[^>]*>(.*?)</th>',doc,re.S)]
    normalize(header)
    allrows=[]
    for t in re.findall(r'<tr[ >][\s\S]*?</tr>',doc):
        fields=re.findall(r'<td\b[^>]*>(.*?)</td>',t,re.S)
        if not fields:continue
        need(len(fields)==len(header),'column count')
        if len(fields)==18:del fields[3]
        # Ignore the contributor and publication date. Keep the compact
        # profile label in memory only for detecting duplicates across pages.
        allrows.append([clean(s) for s in fields[:15]])
    return nxt,allrows
def num(x):
    if x in ('n/a','auto','-','—',''):return None
    val=x.replace(',','').strip().replace('−','-')
    need(re.fullmatch(r'[+-]?[0-9]+(?:\.[0-9]+)?',val),'unexpected numeric field')
    return float(val)
def entry(row):
    r=row
    need(re.fullmatch(r'\d+\.\d+\.\d+(?:rc\d+)?',r[14]),'build label')
    result=dict(limit=num(r[9]),watts=num(r[10]),speed=num(r[11]),core=num(r[5]),mem=num(r[7]),version=r[14],
        marked_verified='verified' in r[3].lower() and 'unverified' not in r[3].lower(),
        core_offset=num(r[4]),mem_offset=num(r[6]),mV=num(r[8]))
    need(0<(result['speed'] or 0)<10000 and 0<(result['limit'] or 0)<5000,'profile speed or power')
    return result
def collect(url,pci,pages=16,*,audit=None):
    need((url,pci) in MODELS.values(),'only published per-model lists with explicit version scope')
    out=[];meta=[];ids=set();offset=0;start=url;expected=None
    while True:
        if len(meta)>=pages:raise ValueError('too many pages')
        if meta:time.sleep(1.25)
        need(url==start+('&offset='+str(offset) if offset else ''),'unexpected pagination')
        from urllib.error import HTTPError
        for j in range(3):
            try:
                with urlopen(Request(url,headers={'User-Agent':'Mozilla/5.0 (aggregate hardware benchmark review)'}),timeout=22) as r:
                    need(r.geturl()==url,'url mismatch')
                    raw=r.read()
                break
            except HTTPError as exc:
                if j==2 or exc.code<500:raise
                time.sleep(4+3*j)
            except (OSError,TimeoutError):
                if j==2:raise
                time.sleep(4+3*j)
        doc=raw.decode('utf-8')
        need('Pearl Mining Overclock' in doc,'wrong algorithm')
        nxt,rows=parse(doc)
        numbers={int(n.replace(',','')) for n in re.findall(r'(\d[\d,]*) profiles?, by vendor',clean(doc))}
        need(len(numbers)==1,'profile count')
        total=numbers.pop()
        if expected is None:expected=total
        need(expected==total and len(ids)==offset and 0<len(rows)<=total-offset,'table changed')
        batch=[]
        for row in rows:
            need(row[0] and row[0] not in ids,'duplicate or missing profile label')
            ids.add(row[0])
            if row[2].lower()!=pci:continue
            batch.append(entry(row))
        if audit:audit(doc,batch,pci)
        meta.append(dict(url=url,when=dt.datetime.now(dt.UTC).isoformat(timespec='seconds'),count=len(rows),
                         digest=hashlib.sha256(raw).hexdigest()))
        out.extend(batch)
        print(pci,offset,len(rows),len(out),flush=True)
        candidates={urljoin(start,t) for t in nxt if int(parse_qs(urlparse(t).query).get('offset',['0'])[0])>offset}
        if not candidates:break
        need(len(candidates)==1,'next pagination')
        offset+=len(rows)
        url=candidates.pop()
    need(len(ids)==expected,'incomplete list')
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
       'v224':[x for x in a if x['version']=='2.24.0'],
       'v223400':[x for x in a if x['version'].startswith('2.23.') and x['limit']==400]}
    report={k:summary(v) for k,v in s.items()}
    print(report)
    return report
if __name__=='__main__':
    import sys
    sys.path.insert(0,str(root))
    from check_market import verify
    for name,(url,pci) in MODELS.items():
        data=collect(url,pci,audit=verify)
        data['summary']=stats(data)
        (root/f'market_{name}.json').write_text(json.dumps(data,indent=1),'utf8')
