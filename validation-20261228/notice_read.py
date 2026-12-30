"""Classify only receipt warnings and connection errors in authorized local PRL logs.
No paths, account strings, pool names, endpoints or free text in the output.
Numeric event stream is private and is never a public report.
"""
from pathlib import Path
import sys,re
HERE=Path(__file__).resolve().parent
ROOT=HERE
sys.path.insert(0,str(ROOT))
from stream_protocol import sha,encode,read,need,number
import prl_capture as pc
WARN=re.compile(r'WARN pool session ended with ([0-9]+) submit\(s\) unresolved: ([0-9]+) awaiting ACK, ([0-9]+) awaiting writer notice; outcomes may be unknown, no replay')
def parse(z):
    if z.startswith('WARN '):
        m=WARN.fullmatch(z)
        if m is not None:
            n,a,w=map(int,m.groups())
            need(n==a+w and n>0,'notice terms')
            return ['unknown',a,w]
        need('unresolved' not in z.lower() and 'awaiting ack'not in z.lower(),'changed notice format')
        return ['warning',0,0]
    if not z.startswith('ERROR '):return None
    text=z.lower()
    closed='connection'in text and 'closed'in text
    auth='authorize failed'in text
    timeout=auth and 'timed out waiting for response'in text
    need(not(timeout and closed),'incompatible categories')
    tag=('auth_closed'if auth else 'closed')if closed else('auth_timeout'if timeout else 'other')
    return [tag,0,0]
def collect(folder,snapshot,epoch,fixed,recovery):
    doc=read(snapshot/'mining.json.gz');p=read(snapshot/'plan.json')
    end=read(snapshot/'endpoint.json')
    stop=epoch+doc['parts'][-1]['last']
    need(stop>=end['utc'] and pc.parse(folder,epoch,stop)==doc,'source parity')
    limits={v['first']:v['last'] for v in doc['parts']}
    need(len(limits)==len(doc['parts']),'session starts')
    blocks={}
    for path in folder.glob('*pearlhash*'):
        if path.is_symlink()or not path.is_file():continue
        payload=path.read_bytes()
        if not payload.endswith(b'\n'):payload=payload.rpartition(b'\n')[0]
        text=payload.decode('utf-8-sig').splitlines()
        origin=next((pc.stamp(z)-epoch for z in text if pc.DATE.match(z)),None)
        if origin not in limits:continue
        need(origin not in blocks,'two sessions with same start')
        events=[]
        for z in text:
            if not pc.DATE.match(z):continue
            t=pc.stamp(z)-epoch
            if t>limits[origin]:break
            entry=parse(z[19:].strip())
            if entry:events.append([t,*entry])
        blocks[origin]=events
    need(set(blocks)==set(limits),'session coverage')
    result=dict(schema='unresolved-v1',source=sha(encode(doc)),epoch=epoch,
                fixed=fixed-epoch,recovery=recovery-epoch,version=p['epoch']-epoch,
                meter=p['meter_begin']-epoch,right=end['utc']-epoch,
                hours=end['hours'],parts=[blocks[t]for t in sorted(blocks)])
    check(result,doc)
    return result
def check(d,doc):
    need(d['schema']=='unresolved-v1'and d['source']==sha(encode(doc))and doc['unit']==2**53,'source')
    need(all(number(d[k])for k in ('epoch','fixed','recovery','version','meter','right','hours')),'time terms')
    need(d['fixed']+86400<=d['recovery']<d['version']<d['recovery']+86400<=d['right'] and
         d['meter']+d['hours']*3600<=d['right']<d['meter']+(d['hours']+1)*3600,'exposures')
    need(len(doc['parts'])==len(d['parts']),'process count')
    for records,v in zip(d['parts'],doc['parts']):
        last=v['first'];seen=[]
        for t,k,a,w in records:
            need(all(number(x)for x in (t,a,w))and last<=t<=v['last'],'time and count')
            need(k in ('unknown','warning','auth_closed','closed','auth_timeout','other') and
                 (a+w>0)==(k=='unknown'),'classification')
            if k not in ('unknown','warning'):
                seen.append((t,'closed' if k in ('closed','auth_closed')else 'error'))
            last=t
        need(seen==[(t,label)for t,label,*rest in v['outcomes']if label in ('closed','error')],'error join')
    return [row for part in d['parts']for row in part]
