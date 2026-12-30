"""Offline comparison of a preselected local log gap and two software samplers."""
from pathlib import Path
from hashlib import sha256
import gzip
import json
import subprocess
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import clock_tail as ct
from receipt_tail import need,upstream,DEFAULT

N=10**9
COLS=('index enter_ns energy_ns exit_ns delta_mJ limit_mW enforced_mW avg_mW '
      'instant_mW usage_mW C util sm_mhz mem_mhz flags wall_delta_ns').split()
READER='e8ff2b96aa69f6765651378983805fb358351a941c5f0cffec41da8a72dfd143'
PERIODS='2174ef86617d853238a003a3ecd85c06385e8f790a1ea8c78ecddd11df8fb57e'
MARGINS=(0,1,5,60)


def read(path):
    def unique(items):
        need(len(items)==len(dict(items)),'duplicate key')
        return dict(items)
    raw=path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix=='.gz' else raw,object_pairs_hook=unique)


def signal(a,b):
    return [b[4]-a[4],(b[1]+b[2])-(a[1]+a[2])]


def deficit(pair):
    # In units of half a nanojoule, retaining intervals above the reference.
    energy,span=pair
    return 400*span-2000000*energy


def verify_primary(rows,power):
    need(len(rows)==72001 and all(len(r)==16 and r[0]==i for i,r in enumerate(rows)),'40 complete intervals')
    for j in range(40):
        a=1800*j
        block=rows[a+1:a+1801]
        counts=[len(block),sum(v[5:7]!=[400000,400000] for v in block),
                sum(v[11]<90 for v in block),sum(bool(v[14]&4) for v in block),
                sum(bool(v[14]&232) for v in block)]
        need(counts[1]==0 and [counts,signal(rows[a],block[-1])]==power[j],'period mismatch')


def verify_local(rows,width):
    need(len(rows)>2 and all(len(r)==width and all(type(x) is int for x in r)
         and r[1]<=r[2]<=r[3] and r[5:7]==[400000,400000] for r in rows),'sample')
    for x,y in zip(rows,rows[1:]):
        need(y[0]==x[0]+1 and y[1]>x[3] and y[4]>=x[4] and y[-1]>x[-1],'local continuity')
        # Local sanity cut, not an error bound on the device meter.
        need(y[-1]-x[-1]<2*N and abs(y[-1]-x[-1]-y[3]+x[3])<50_000_000,'local clock jump')


def inside(rows,origin,lo,hi,margin):
    part=[r for r in rows if lo+margin*N < origin+r[-1] <= hi-margin*N]
    need(len(part)>2 and origin+part[0][-1]<=lo+(margin+2)*N and
         origin+part[-1][-1]>hi-(margin+2)*N,'edge coverage')
    return [len(part),*signal(part[0],part[-1])]


def check(folder,periods,archive,summary,anchor,validation):
    meta=read(folder/'monitor_method.json')
    stats=read(folder/'monitor_stats.json')
    series=read(folder/'series.json')
    clock=read(folder/'clock_steps.json')
    doc=read(archive)
    source=read(summary)
    epoch=doc['binding']['epoch']
    fixed=source['fixed']
    need(source['fixed_complete'] is True and source['source_hash']==doc['binding']['source_hash']
         and fixed['left']+epoch==anchor and fixed['right']+epoch==anchor+86400,'preselected day')
    result=ct.compare(doc,epoch,series,clock,anchor,86400,upstream(validation))
    need(result['sessions']==2 and result['gap_s']==897 and result['supported']==fixed['confirmed']
         and result['accepted']==fixed['accepted'],'fixed receipt mismatch')
    first,last=[w for w in series if w['a']<=anchor+86400 and w['z']>anchor]
    lo,hi=first['z']*N,last['a']*N
    need(hi-lo==897*N,'process boundary')
    need(sha256(periods.read_bytes()).hexdigest()==PERIODS,'R64 periods')
    need(meta['reader_sha256']==READER and meta['duration']==84600 and meta['step_ns']==N and
         stats['reader']==READER and stats['finished'] is False,'partial primary archive')
    origin=meta['utc_origin_ns']
    need(type(origin) is int,'origin')
    raw=gzip.decompress((folder/'monitor.csv.gz').read_bytes())
    need(sha256(raw).hexdigest()==stats['raw_hash'],'raw hash')
    lines=raw.decode('ascii').splitlines()
    need(lines[0].split(',')==COLS and len(lines)-1==stats['n'],'header or size')
    rows=[list(map(int,line.split(','))) for line in lines[1:72002]]
    verify_primary(rows,read(periods)['power']['half_hours'])
    need(all(anchor*N<origin+r[-1]<=(anchor+86400)*N for r in rows),'outside fixed day')
    local=rows[59400:63001]
    verify_local(local,16)
    left,middle,right=[origin+local[k][-1] for k in (0,1800,3600)]
    need(left<lo<middle<hi<right,'different alignment')
    zero=series[0]['reports'][0][0]*N
    for x,y in clock['steps']:
        if x!=y:
            need(zero+100*max(x,y)<left-N or zero+100*min(x,y)>right+N,'clock step')
    joint=read(folder/'joint_energy.json')
    need(joint['primary_sha']==stats['raw_hash'] and joint['secondary_sha']==
         sha256(gzip.decompress((folder/'coenergy.json.gz').read_bytes())).hexdigest()
         and joint['calibrated'] is False,'paired archive')
    other=read(folder/'coenergy.json.gz')
    need(other['step_ns']==999713000 and other['duration']==54809
         and type(other['origin_delta_ns']) is int,'secondary method')
    second=origin+other['origin_delta_ns']
    nearby=[r for r in other['rows'] if lo-60*N<second+r[-1]<hi+60*N]
    verify_local(nearby,9)
    need(second+nearby[0][-1]<lo-55*N and second+nearby[-1][-1]>hi+55*N,'secondary coverage')
    pairs=[signal(rows[0],rows[-1]),signal(local[0],local[-1])]
    need(all(deficit(z)>0 for z in pairs),'reference denominator')
    comparisons=[[inside(local,origin,lo,hi,m),inside(nearby,second,lo,hi,m)] for m in MARGINS]
    low=sum(1 for r in local if lo<origin+r[-1]<=hi and r[11]<90)
    # Independent parser, monotonic increments, BigInt arithmetic, no receipt labels exported.
    cmd=['node','--permission','--allow-fs-read='+str(folder.resolve()),
         '--allow-fs-read='+str(HERE),str(HERE/'gap_meter.cjs'),str(folder)]
    replay=json.loads(subprocess.check_output(cmd,timeout=60,stderr=subprocess.DEVNULL))
    need(replay==[pairs,comparisons,low],'independent meter replay')
    def describe(v):
        n,e,dt=v
        return [n,round(2000000*e/dt,2),round(deficit([e,dt])/2e12,3)]
    return dict(scope='partial_meter_only',pool_verified=None,reference_W=400,
                complete_hours=20,low_utilization_samples=low,
                net_kJ=[round(deficit(z)/2e12,3) for z in pairs],
                margins=[dict(seconds_per_side=m,primary=describe(a),secondary=describe(b),
                         primary_share_pct=[round(100*deficit(a[1:])/deficit(z),2) for z in pairs])
                         for m,(a,b) in zip(MARGINS,comparisons,strict=True)])


if __name__=='__main__':
    try:
        need(len(sys.argv) in (6,7),'arguments')
        out=check(*map(Path,sys.argv[1:5]),int(sys.argv[5]),Path(sys.argv[6]) if len(sys.argv)==7 else DEFAULT)
    except Exception:
        sys.exit('No result: check original inputs, clocks, continuity and both replays.')
    print(json.dumps(out,indent=2))
