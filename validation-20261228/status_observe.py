"""Finite read-only sanity trace, for a single locally configured PeakMiner.
No telemetry leaves this machine. Never store pool or worker identifiers.
"""
from http.client import HTTPConnection
from time import perf_counter_ns as monotime,time_ns,sleep
from pathlib import Path
import hashlib,sys,csv,json,math,argparse,datetime
fields=['n','mono_ns','finished_ns','utc_ns','ok','uptime','accepted','invalid','hps','share_work','eta_ms','effort_bp','fee_bp','power_w','temp_C','util','core_mhz','mem_mhz','ping_ms','pool_online','last_share_utc']
def need(v,t):
    if not v:raise ValueError(t)
def read():
    c=HTTPConnection('127.0.0.1',12001,timeout=2.8)
    try:
        c.request('GET','/summary',headers={'Accept':'application/json','Connection':'close'})
        r=c.getresponse()
        need(r.status==200,'status')
        b=r.read(49152)
        need(len(b)<49152,'body')
        d=json.loads(b)
        need(d['version']=='2.23.0' and d['algo']=='pearl' and len(d['gpus'])==1,'workload changed')
        g=d['gpus'][0];p=d['pool']
        need(p['difficulty']==2**53 and g['id']==0 and '5090 D v2' in g['name'],'difficulty/GPU')
        need(type(p['connected'])==bool,'online')
        values=[d['uptime'],d['accepted_shares'],d['invalid_shares'],d['hashrate'],p['difficulty'],d['eta_share_secs'],d['effort_pct'],d['dev_fee_percent'],d['power_w'],g['temperature_c'],g['utilization_pct'],g['core_clock_mhz'],g['mem_clock_mhz'],p['ping_ms'],int(p['connected']),d['last_share_at']]
        need(all(type(x) in (float,int) and math.isfinite(x) and x>=0 for x in values),'fields')
        need(g['accepted_shares']==d['accepted_shares'] and g['invalid_shares']==d['invalid_shares'] and g['hashrate']==d['hashrate'],'counters')
        need(0<d['hashrate'] and abs(d['hashrate']*d['eta_share_secs']/p['difficulty']-1)<0.002,'ETA')
        return [round(a*b) for a,b in zip(values,[1]*5+[1000,100,100]+[1]*8,strict=True)]
    finally:c.close()
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--trace',type=Path);p.add_argument('--seconds',type=int,default=0)
    a=p.parse_args()
    if a.trace is None:print(dict(zip(fields[5:],read(),strict=True)));return
    need(5<=a.seconds<=60000 and not a.trace.exists(),'bounded interval and new file')
    t0=monotime();wall=time_ns()
    print('Read-only start',datetime.datetime.fromtimestamp(wall/1e9,datetime.UTC).isoformat(),a.seconds,'seconds',flush=True)
    prev=None;bad=0;total=0;n=0
    with a.trace.open('x',encoding='ascii',newline='') as out:
        w=csv.writer(out,lineterminator='\n')
        w.writerow(fields)
        while n*5<=a.seconds:
            wait=t0+n*5000000000-monotime()
            if wait>0:sleep(wait*1e-9)
            a0=monotime();ts=time_ns()
            try:
                row=read();ok=1
                if prev is not None and any(row[j]<prev[j] for j in range(3)):print('Session changed, trace stopped',flush=True);break
                prev=row;bad=0
            except Exception as exc:
                row=[None]*(len(fields)-5);bad+=1;ok=0
                if bad==1:print('Unreadable sample',n,type(exc).__name__,flush=True)
            w.writerow([n,a0-t0,monotime()-t0,ts,ok]+row)
            out.flush();total+=1
            if bad>=6:print('Six consecutive failed requests, stopping',flush=True);break
            n=max(n+1,(monotime()-t0)//5000000000+1)
    print('Stopped',total,'samples',flush=True)
if __name__=='__main__':main()
