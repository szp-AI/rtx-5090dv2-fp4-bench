"""Offline replay with Python 3.12 standard library. Never imports the live GPU entry points as programs."""
from pathlib import Path
import hashlib,json,sys,subprocess,re,gzip
here=Path(__file__).resolve().parent
base=here.parent if (here.parent/'r61').is_dir() else here.parent/'release'
sys.path.insert(0,str(here))
def need(q,m):
    if not q:raise ValueError(m)
def load(name):return json.loads((here/name).read_bytes())
def child(name,*args):
    v=subprocess.run([sys.executable,'-I','-B',str(here/name),*map(str,args)],capture_output=True,timeout=90)
    if v.returncode:raise RuntimeError(name+' '+v.stderr.decode(errors='replace')[-500:])
    return json.loads(v.stdout)
def seal():
    manifest=(here/'SHA256SUMS').read_text('ascii')
    names=set()
    for line in manifest.splitlines():
        h,k=line.split('  ')
        need(re.fullmatch(r'[a-zA-Z0-9_.-]+',k) and k not in names and
             not (here/k).is_symlink() and hashlib.sha256((here/k).read_bytes()).hexdigest()==h,'file '+k)
        names.add(k)
    need({k.name for k in here.iterdir() if k.is_file()}==names|{'SHA256SUMS'},'file scope')
    return len(names)+1
def replay():
    import overview
    count=seal()
    summary=child('overview.py')
    data=load('overview.json')
    need({k:v for k,v in data.items() if k!='trials'}==summary,'full summary')
    outputs=['analysis.json','analysis12.json','analysis24.json','electrical.json','timing.json']
    results=[]
    for name,file in zip(['evaluate.py','panel_post.py','wide_post.py','power_interval.py','timing_window.py'],outputs,strict=True):
        r=child(name)
        need(r==load(file),file)
        results.append(r)
    a,b,c,e,t=results
    need(not a['result']['heldout_signal'] and not a['confirmation']['summary']['signal'],'R61 signals')
    need(all(x['eligible'] and not x['signal'] and not x['qualification'] for x in (b,c)),'new signals')
    f=data['trials']
    for i,k in enumerate(['wall_ns','event_ns']):
        first=a['result']['scores']['holdout'][k][-1]['rate']
        second=a['confirmation']['summary']['timers'][k][-1]['all']
        expected=[(first['q0'],first[f[0]['pick']]),(second['control'],second['picked'])]+[
           (v['aggregate'][k]['baseline'],v['aggregate'][k]['candidate']) for v in (b,c)]
        metric=['wall_TOPS','event_TOPS'][i]
        for test,(q,arm) in zip(f,expected,strict=True):
            calc=test['combined']
            overview.near([calc['base'][metric],calc['candidate'][metric]],[q,arm])
    need([len(x) for x in e]==[1]*4 and [x[0]['consistent'] for x in e]==[None,None,True,True],'power scope')
    counts=child('day.py')
    envelope=child('envelope.py')
    periods=child('periods.py')
    need(counts['total']['accepted']==2634 and counts['total']['supported']==2633 and counts['shortfall']==1204,'primary')
    need(envelope['windows']==202243 and envelope['peak']==2717 and envelope['count_met']==0,'all windows')
    p=periods['nvml']
    need(p['n']==72355 and not p['finished'] and p['missed']==0 and p['not_recorded_after_end']==12246 and
         p['periods']==40 and p['partial_seconds']==354 and p['complete_sum'],'power segments')
    need(child('test_evaluate.py')['rejected']==108 and child('test_periods.py')['windows']==180130 and
         child('test_timing_window.py')['rejected']==10,'negative controls')
    return dict(files=count,**summary,count_met=envelope['count_met'],supported=counts['total']['supported'],
           rolling_windows=envelope['windows'],meter_complete=p['finished'],pool_settled=False)
if __name__=='__main__':
    need(len(sys.argv)==1,'no parameters')
    print(json.dumps(replay(),sort_keys=True))
