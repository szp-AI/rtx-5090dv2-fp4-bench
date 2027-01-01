"""Projection from a numeric live snapshot and two existing instrument series.
This converter drops absolute time, header text and nonnumeric status columns.
Only the local verifier requires this projection. Publish aggregates separately.
"""
from pathlib import Path
import json,sys,csv,io,gzip,hashlib
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
DAY=86400
CUT=30687
END=DAY+CUT
NS=10**9
SPAN=14400
WARM=60
REF='e8ff2b96aa69f6765651378983805fb358351a941c5f0cffec41da8a72dfd143'
POWER='index enter_ns energy_ns exit_ns delta_mJ limit_mW enforced_mW avg_mW instant_mW usage_mW C util sm_mhz mem_mhz flags wall_delta_ns'.split()
API='n mono_ns finished_ns utc_ns ok uptime accepted invalid hps share_work eta_ms effort_bp fee_bp power_w temp_C util core_mhz mem_mhz ping_ms pool_online last_share_utc'.split()
TYPES=['accepted','stale','invalid','ERROR']
def need(c,why):
    if not c:raise ValueError(why)
def enc(d):return json.dumps(d,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def integer(v):return type(v) is int and abs(v)<2**53
def count_target(s):return (s*400*10**12+(1<<53)-1)//(1<<53)
def check_csv(f,cols):
    b=f.read_bytes()
    lines=csv.reader(io.StringIO(b[:b.rindex(b'\n')+1].decode('ascii')))
    need(next(lines)==cols,'known instrument export')
    for row in lines:
        need(len(row)==len(cols),'column count')
        yield [int(x) if x else None for x in row]
def sessions(d,through):
    rows=d['add'][1:];start=d['check']['from_resume']['start']
    need(rows[0]['a']==start and rows[0]['z']==rows[1]['a']==start+CUT and
         d['check']['change']==start+CUT and d['check']['independent_pool'] is False,'boundary')
    out=[]
    for k,p in enumerate(rows):
        need(p['miner_version']==('v2.23.0' if not k else 'v2.24.0'),'session version')
        codes=iter(p['latency_ms'])
        events=[[t-start,TYPES.index(name),next(codes) if name!='ERROR' else None] for t,name in p['events']]
        need(next(codes,False) is False,'latency count')
        report=[]
        for n,(t,y,*other) in zip(p['report_prefix'],p['reports'],strict=True):
            need(y is None or abs(y*10-round(y*10))<1e-8,'resolution')
            report.append([n,t-start,None if y is None else round(y*10),*other])
        j=next((i for i,r in enumerate(report) if r[1]>through),None)
        stop=(p['z']-start if j is None else report[j][1])
        if j is not None:
            events=events[:report[j][0]]
            report=report[:j+1]
        out.append(dict(version=223 if not k else 224,start=p['a']-start,stop=stop,events=events,report=report))
        if j is not None:break
    need(out[-1]['report'][-1][1]>through,'a subsequent report is required')
    return out
def instrument(folder,api,start,available):
    meta=json.loads((folder/'method.json').read_bytes())
    need(meta['reader_sha256']==REF and meta['step_ns']==NS,'reader and period')
    delta=meta['utc_origin_ns']-start*NS
    first=((WARM*NS-delta)+NS//2)//NS
    length=min(SPAN,available-WARM)
    need(length>=30,'choose a completed sample interval')
    # Use the same consecutive nominal slot labels in each run. Keep a
    # small margin to examine the instrument wall-clock end points too.
    power=[]
    for row in check_csv(folder/'power.csv',POWER):
        j=row[0]-first
        if j < -4:continue
        if j>length+4:break
        power.append([j,*row[1:-1],delta+row[-1]])
    need(power and power[0][0]==-4 and power[-1][0]==length+4,'instrument margins')
    statuses=[]
    for n,mono,finish,utc,ok,uptime,accepted,bad,hps,unit,eta,bp,fee,w,c,u,sm,mem,ping,online,last in check_csv(api,API):
        t=utc-start*NS
        if t<=WARM*NS or t>(WARM+length)*NS:continue
        need(ok in (0,1,2) and (not ok or unit==1<<53),'reported work')
        statuses.append([n,t,finish-mono,ok,uptime,accepted,bad,hps,fee,w,c,u,sm,mem,ping,online,
            last-start if last else None])
    return dict(phase_ns=delta+(first-WARM)*NS,seconds=length,power=power,status=statuses)
def convert(d,through,where=None):
    need(CUT<through<=END,'range')
    p=sessions(d,through)
    inst=[]
    if where:
        for i,(folder,api) in enumerate(where):
            start=d['check']['from_resume']['start']+DAY*i
            inst.append(instrument(folder,api,start,min(CUT,through-i*DAY)))
        need(len(inst)==2,'instruments')
    return dict(sessions=p,instruments=inst,through_s=through)
if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('snapshot',type=Path);ap.add_argument('dest',type=Path)
    ap.add_argument('--through',type=int,default=END)
    ap.add_argument('--meters',nargs=4,type=Path,metavar=('DIR_A','STATUS_A','DIR_B','STATUS_B'))
    a=ap.parse_args()
    pairs=[a.meters[:2],a.meters[2:]] if a.meters else None
    dataset=convert(json.loads(gzip.decompress(a.snapshot.read_bytes())),a.through,pairs)
    b=gzip.compress(enc(dataset),mtime=0)
    need(a.dest.name.endswith('.json.gz'),'type')
    with a.dest.open('xb') as f:f.write(b)
    need(gzip.decompress(a.dest.read_bytes())==enc(dataset),'read back')
    print('Local numeric projection',a.through,sha(b))
