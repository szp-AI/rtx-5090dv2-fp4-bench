"""Recompute work from aggregate hourly counts. No account, individual job or wall-clock time."""
from pathlib import Path
import sys,json,hashlib
here=Path(__file__).resolve().parent
UNIT=2097152*2**32
DAY=24*3600
TARGET=400*10**12
def need(q,m):
    if not q:raise ValueError(m)
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':')).encode('ascii')).hexdigest()
def calculate(v):
    need(set(v)=={'hours','sha256','difficulty','unit','reported_work_available','pool_reconciled','meter_calibrated'},'keys')
    need(v['difficulty']==2**21 and v['unit']==str(UNIT),'unit')
    need(v['reported_work_available'] is v['pool_reconciled'] is v['meter_calibrated'] is False,'external evidence')
    a=v['hours']
    need(len(a)==24 and v['sha256']==digest(a),'24 buckets')
    cols=set(('hour','accepted','supported','stale','invalid','errors','covered_s','logged_gap_s','unpaired_s',
              'reported_tenths_s','reported_W_s','power_samples','cap_changes','clock_excluded'))
    for i,x in enumerate(a):
        need(set(x)==cols and all(type(z) is int and z>=0 for z in x.values()),'hour format')
        need(x['hour']==i and x['covered_s']+x['logged_gap_s']+x['unpaired_s']==3600,'hour coverage')
        need(x['supported']<=x['accepted'],'counter evidence')
        need(x['cap_changes']<=x['power_samples'],'limits')
        need(x['clock_excluded'] in (0,1) and not (x['clock_excluded'] and x['power_samples']),'clock')
        need(x['covered_s']>0 or x['reported_tenths_s']==x['reported_W_s']==0,'empty display')
    t={k:sum(x[k] for x in a) for k in cols if k!='hour'}
    ns=t['covered_s']
    need(ns>0,'no displayed intervals')
    work=UNIT*t['accepted'];required=(TARGET*DAY+UNIT-1)//UNIT
    need(required==3837 and UNIT*(required-1)<TARGET*DAY<=UNIT*required,'threshold')
    verified=UNIT*t['supported']
    return dict(total=t,need_count=required,work_hashes=str(work),work_bits=work.bit_length(),
        supported_hashes=str(verified),supported_TH_s=verified/DAY/1e12,tail=t['accepted']-t['supported'],
        supported_by_count=verified>=TARGET*DAY,shortfall=max(0,required-t['supported']),
        unobserved_hours=sum(not r['power_samples'] and not r['clock_excluded'] for r in a),
        accepted_TH_s=work/DAY/1e12,reported_TH_s=t['reported_tenths_s']/(10*ns),
        display_W=t['reported_W_s']/ns,by_count=work>=TARGET*DAY,
        including_stale_TH_s=UNIT*(t['accepted']+t['stale'])/DAY/1e12,
        pool_verified=False,calibrated=False,device_pass=None)
if __name__=='__main__':
    print(json.dumps(calculate(json.loads((here/'day.json').read_bytes())),sort_keys=True,allow_nan=False))
