"""Exhaustive whole-second 24-hour windows. Reads numeric CSVs only.
Outputs anonymized aggregates without exact timestamps or event sequences.
"""
import csv,json,math,sys,collections,itertools
from pathlib import Path
from datetime import datetime
from decimal import Decimal
DAY=86400
H=2097152*2**32
TARGET=400*10**12
def req(value,reason):
    if not value: raise ValueError(reason)
def stamp(text):
    d=datetime.fromisoformat(text)
    req(d.utcoffset().total_seconds()==0 and not d.microsecond,'UTC')
    return int(d.timestamp())
def rolling(folder):
    def raw(k):
        with (folder/(k+'.csv')).open(encoding='utf-8-sig',newline='') as f:
            return list(csv.DictReader(f))
    records=raw('reports')
    t=[stamp(r['time_utc']) for r in records]
    req(all(0<b-a<=70 for a,b in zip(t,t[1:])),'intervals')
    span=t[-1]-t[0]
    req(span>=DAY,'coverage')
    events=raw('events')
    bins={k:[0]*(span+1) for k in ['accepted','stale','invalid','error']}
    for row in events:
        i=stamp(row['time_utc'])-t[0]
        if 0<i<=span:bins[row['type']][i]+=1
    cum={k:list(itertools.accumulate(v)) for k,v in bins.items()}
    req(cum['accepted'][-1]==int(records[-1]['ok_total'])-int(records[0]['ok_total']),'accepted')
    deca=[0]
    forward=[0]
    power=[0]
    for i,(a,b) in enumerate(zip(t,t[1:])):
        for p,col,row,m in [(deca,'THS',i+1,10),(forward,'THS',i,10),(power,'power_W',i+1,1)]:
            n=Decimal(records[row][col])*m
            req(n==int(n) and n>0,'quantized input')
            p.extend([int(n)]*(b-a))
    for k,p in [('reported',deca),('forward',forward),('W',power)]:
        cum[k]=list(itertools.accumulate(p))
    stop=span-DAY
    def row(i):
        diff=lambda key:cum[key][i+DAY]-cum[key][i]
        a,s=diff('accepted'),diff('stale')
        return dict(accepted=a,stale=s,invalid=diff('invalid'),log_errors=diff('error'),
           accepted_THS=a*H/(DAY*10**12),including_stale_THS=(a+s)*H/(DAY*10**12),
           reported_THS=diff('reported')/(10*DAY),forward_THS=diff('forward')/(10*DAY),
           mean_W=diff('W')/DAY)
    first,last=row(0),row(stop)
    lows,highs=first.copy(),first.copy()
    good=[0,0,0]
    for i in range(stop+1):
        r=row(i)
        for k,v in r.items():
            if v>highs[k]:highs[k]=v
            if v<lows[k]:lows[k]=v
        good[0]+=int(r['accepted']*H>=DAY*TARGET)
        good[1]+=int(cum['reported'][i+DAY]-cum['reported'][i]>=DAY*4000)
        good[2]+=int((r['accepted']+r['stale'])*H>=DAY*TARGET)
    doc=json.loads((folder/'prl.json').read_bytes())
    for values,k in [(first,'first24'),(last,'last24')]:
        d=doc[k]
        for v in ['accepted','stale','invalid','log_errors','reported_THS','accepted_THS']:
            req(abs(d[v]-values[v])<1e-8,'independent match '+v)
        req(abs(values['mean_W']-d['mean_reported_W'])<1e-8,'watts')
    byhr=raw('hourly')
    hrs=[]
    for i,r in enumerate(byhr):
        start=stop+i*3600
        end=start+3600
        req(stamp(r['start'])-t[0]==start and stamp(r['end'])-t[0]==end,'hour')
        counts={k:cum[k][end]-cum[k][start] for k in bins}
        req(all(int(r[k])==counts[k] for k in ['accepted','stale','invalid']),'counts')
        m=(cum['reported'][end]-cum['reported'][start])/36000
        req(abs(m-float(r['reported_THS']))<1e-8,'rate')
        hrs.append(dict(hour=i+1,reported_THS=m,accepted_THS=counts['accepted']*H/(3600*10**12),
                   mean_W=(cum['W'][end]-cum['W'][start])/3600,**counts))
    req(len(hrs)==24,'hours')
    return dict(source='one multi-day local run, one GPU, fixed share difficulty, no independent pool statement',
           version=doc['log']['version'],seconds=span,window_seconds=DAY,share_hashes=H,
           reports=len(records),max_report_gap_s=max(b-a for a,b in zip(t,t[1:])),
           windows=stop+1,independent_windows=False,unit='TH/s except for counts, time and watts',
           target_accepted_ceiling_count=(DAY*TARGET+H-1)//H,meets=dict(accepted=good[0],reported=good[1],even_counting_stale=good[2]),
           last=last,first=first,minima=lows,maxima=highs,
           last_conditional_poisson_95=doc['last24']['conditional_poisson95_THS'],
           last_hourly=hrs)
if __name__=='__main__':
    print(json.dumps(rolling(Path(sys.argv[1])),indent=2))
