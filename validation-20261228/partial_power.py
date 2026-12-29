"""Use only the observed prefix of two interrupted board traces.
Reconcile against the same UTC interval of the precommitted PRL log.
This path supplies no daily energy value or successful daily power gate.
"""
from pathlib import Path
import sys,json,argparse
sys.path.insert(0,str(Path(__file__).resolve().parent))
import power_window as p, prl_review as m, fixed_time
B=p.B
STEP=600
def portion(start,end):
    seconds=(end-start-4*B)//(B*STEP)*STEP
    p.require(0<seconds<p.DAY,'incomplete prefix expected')
    return seconds
def summarize(obs,first,extra,s):
    window=obs['utc_window']
    duration=window['utc_seconds']
    p.require('elapsed_day' not in obs and not obs['all_limits_sampled_400'] and
        0<duration<p.DAY and s['seconds']==duration and s['left']==extra and
        s['right']==extra+duration and extra>first and s['right']<=first+p.DAY,'prefix inside both days')
    p.require(0<s['confirmed']<=s['accepted'],'counts')
    return dict(version=1,coverage='interrupted',daily_board_kWh=None,daily_pass=None,
        primary_missing=[extra-first,first+p.DAY-s['right']],supplemental_missing=p.DAY-duration,
        accepted=s['accepted'],confirmed=s['confirmed'],seconds=duration,scope=obs,
        confirmed_th=s['confirmed']*m.WORK/(duration*m.SCALE),
        joule_per_confirmed_th=[v*m.SCALE/(1000*s['confirmed']*m.WORK) for v in window['energy_mJ']])
def build(log,main,second):
    import prl_overlap as r
    first,extra=fixed_time.OFFSETS
    p.require(log.binding is not None,'precommitted trace')
    epoch=log.binding['epoch']
    fixed_time.require_plan(log.binding,epoch,first,extra)
    start=(epoch+extra)*B
    p.require(log.right>=extra+p.DAY,'full PRL records required')
    data=[];ts=[]
    for path,step in zip((main,second),p.STEPS):
        z=r.table(path/'power.csv',r.NVML);meta=json.loads((path/'method.json').read_bytes())
        p.guard(z,meta,step,False)
        p.require(z[-1][0]<meta['duration'],'only interrupted traces')
        data.append(z);ts.append(p.walls(z,meta))
    duration=portion(start,ts[-1][-1])
    scope=p.calculate(*data,*ts,start,duration)
    return summarize(scope,first,extra,log.interval(extra,extra+duration))
def derive(source,main,second):
    return build(m.Log(m.read(source)),main,second)
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    for k in ('source','main','second','out'):a.add_argument(k,type=Path)
    args=a.parse_args()
    doc=derive(args.source,args.main,args.second)
    if not args.out.exists():
        with args.out.open('xb') as f:f.write(json.dumps(doc,sort_keys=True,separators=(',',':'),allow_nan=False).encode())
    p.require(doc==json.loads(args.out.read_bytes()),'different stored result')
    print('Prefix seconds, confirmed shares',doc['seconds'],doc['confirmed'])
    print('Observed board kWh',doc['scope']['utc_window']['board_kWh'],'J/TH',doc['joule_per_confirmed_th'])
    print('Unmeasured primary seconds',doc['primary_missing'],'No daily energy inference')
