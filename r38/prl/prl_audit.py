"""Read a single PeakMiner PRL transcript and export anonymized statistics.
Only numeric GPU readings, timestamps and share outcomes are retained.
This file has no GPU, pool, miner-control or network code.
"""
from pathlib import Path
import argparse, re, math, json, csv, hashlib, statistics, collections
from datetime import datetime,timedelta,timezone
DAY=86400
DIFF=2097152
TH=DIFF*(2**32)/10**12
ROW=re.compile(r'^\s*0\s+RTX 5090 D v2\s+([0-9.]+) TH/s\s+(\d+)\s*/\s*(\d+)\s+(\d+)°C\s+(\d+)%\s+(\d+)W\s+[\d.]+ GH/W\s+(\d+)MHz\s+(\d+)MHz\s+(\d+)mV')
def need(ok,why):
    if not ok: raise ValueError(why)
def stamp(s):return int(datetime.fromisoformat(s[:19]).replace(tzinfo=timezone.utc).timestamp())
def utc(t):return datetime.fromtimestamp(t,timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
def sha(b):return hashlib.sha256(b).hexdigest()
def parse(source):
    raw=Path(source).read_bytes()
    lines=raw.decode('utf-8-sig').splitlines()
    tables=[];events=[];jobs=[];power=None;versions=[]
    pos=-1
    for i,line in enumerate(lines):
        if re.match(r'^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d',line):
            t=stamp(line);rest=line[19:].strip()
            if rest.startswith('───'):pos=i;clock=t
            elif rest.startswith('INFO new job '):jobs.append(int(rest.split('_')[-1]))
            elif rest.startswith(('stale ','accepted ','invalid ','rejected ','reject ','ERROR ')):
                e=rest.split()[0]
                if e=='accepted':need('GPU 0' in rest and 'diff 9.01 PH' in rest,'unknown share or hardware')
                events.append((t,('error' if e=='ERROR' else 'invalid' if e in ('invalid','rejected','reject') else e)))
        if line.startswith('───') and 'peakminer:' in line:versions.append(line.split('peakminer:')[-1])
        m=ROW.match(line)
        if m:
            need(1<=i-pos<=10,'missing header')
            tables.append([clock,float(m[1])]+list(map(int,m.groups()[1:])))
    need(len(tables)==len(versions)>1 and len(set(versions))==1,'version/report scope')
    need(len(jobs)>0 and set(jobs)=={DIFF},'unexpected difficulty')
    need(all(0<r[0]-l[0]<=70 and r[2]>=l[2] and r[3]>=l[3] for l,r in zip(tables,tables[1:])),'time/counter gap')
    need(sum(1 for t,e in events if tables[0][0]<t<=tables[-1][0] and e=='accepted')==tables[-1][2]-tables[0][2],'accepted count mismatch')
    return tables,events,dict(version=versions[0],source_sha256=sha(raw),source_bytes=len(raw),job_count=len(jobs),difficulty=DIFF,
                              reports=len(tables),first_utc=utc(tables[0][0]),last_utc=utc(tables[-1][0]),
                              seconds=tables[-1][0]-tables[0][0],max_gap_s=max(b[0]-a[0] for a,b in zip(tables,tables[1:])))
def poisson_cdf(k,m):
    # Sum backwards from k to avoid exp(-m) underflow on multihour samples.
    if k<0:return 0.
    if m==0:return 1.
    term=math.exp(k*math.log(m)-m-math.lgamma(k+1))
    total=term
    for j in range(k,0,-1):
        term*=j/m
        total+=term
        if j<m and term<total*1.e-16:break
    return total
def poisson95(n):
    def quant(k,p):
        lo,hi=max(0,k-14*math.sqrt(k+1)),k+14*math.sqrt(k+1)+20
        for _ in range(70):
            mid=(lo+hi)*0.5
            if poisson_cdf(k,mid)>p:lo=mid
            else:hi=mid
        return (lo+hi)/2
    return [quant(n-1,.975) if n else 0.,quant(n,.025)]
def window(tables,events,start,end):
    need(tables[0][0]<=start<end<=tables[-1][0],'no data')
    parts=[(min(b[0],end)-max(a[0],start),b) for a,b in zip(tables,tables[1:]) if a[0]<end and b[0]>start]
    span=end-start
    need(sum(n for n,b in parts)==span,'incomplete coverage')
    def mean(i):return sum(n*b[i] for n,b in parts)/span
    def bounds(i):return [min(b[i] for n,b in parts),max(b[i] for n,b in parts)]
    c=collections.Counter(e for t,e in events if start<t<=end)
    n=c['accepted']
    return dict(start=utc(start),end=utc(end),seconds=span,reported_THS=mean(1),range_THS=bounds(1),mean_reported_W=mean(6),
              range_W=bounds(6),range_C=bounds(4),sm_MHz=bounds(8),mem_MHz=bounds(7),accepted=n,stale=c['stale'],
              invalid=c['invalid'],log_errors=c['error'],accepted_THS=n*TH/span,expected_shares_400=400*span/TH,
              optimistic_THS_including_stale=(n+c['stale'])*TH/span,reported_change_required_pct=100*(400/mean(1)-1),
              accepted_change_required_pct=100*(400*span/(n*TH)-1) if n else None)
def dump(out,rows,fields):
    with out.open('w',encoding='utf-8-sig',newline='') as f:
        wr=csv.writer(f);wr.writerow(fields);wr.writerows(rows)
def audit(source,out):
    out=Path(out);out.mkdir(exist_ok=True,parents=True)
    tables,events,meta=parse(source)
    end=tables[-1][0];start=end-DAY;first=tables[0][0]
    doc=dict(log=meta,definition='(start,end] with last complete report fixed as end. Each printed rate covers its preceding interval; scale partial boundary intervals by time. No smoothing or outlier removal. Local accepted lines only, not independent pool accounting.',
             pool_unit_hashes=DIFF*2**32,last24=window(tables,events,start,end),first24=window(tables,events,first,first+DAY),
             full_reports=window(tables,events,first,end))
    for k in ('last24','first24','full_reports'):
        r=doc[k];r['conditional_poisson95_THS']=[v*TH/r['seconds'] for v in poisson95(r['accepted'])]
    hours=[window(tables,events,t,t+3600) for t in range(start,end,3600)]
    for k in ('accepted','stale','invalid','log_errors'):need(sum(r[k] for r in hours)==doc['last24'][k],'hourly reconciliation')
    need(abs(statistics.mean(r['reported_THS'] for r in hours)-doc['last24']['reported_THS'])<1e-8,'mean')
    doc['last24']['hourly_reported_range_THS']=[min(r['reported_THS'] for r in hours),max(r['reported_THS'] for r in hours)]
    doc['last24']['hours_reported_400']=sum(r['reported_THS']>=400 for r in hours)
    doc['last24']['hours_accepted_400']=sum(r['accepted_THS']>=400 for r in hours)
    keys=['start','end','seconds','reported_THS','accepted_THS','accepted','stale','invalid','log_errors','mean_reported_W']
    dump(out/'hourly.csv',[[h[k] for k in keys] for h in hours],keys)
    dump(out/'reports.csv',[[utc(r[0])]+r[1:] for r in tables],['time_utc','THS','ok_total','invalid_total','temp_C','fan_pct','power_W','memory_MHz','core_MHz','voltage_mV'])
    dump(out/'events.csv',[(utc(t),e) for t,e in events],['time_utc','type'])
    (out/'prl.json').write_text(json.dumps(doc,indent=2),encoding='utf-8')
    return doc
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('log');p.add_argument('output')
    a=p.parse_args()
    print(json.dumps(audit(a.log,a.output),indent=2))
