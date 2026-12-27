"""Standard-library validation of anonymized host schedules and PM bounds."""
from pathlib import Path
from itertools import combinations,permutations
import json,re,hashlib,gzip,sys
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base))
from joint import plan,need,sha,keys,main,modes,extra
from intervals import run as intervals
def manifest():
    seen=set()
    for line in (base/'SHA256SUMS').read_text('ascii').splitlines():
        h,k=line.split('  ')
        need(re.fullmatch(r'[a-zA-Z0-9_.-]+',k) and k not in seen and k not in ('.','..'),'manifest name')
        p=base/k
        need(not p.is_symlink() and sha(p)==h,'manifest digest '+k)
        seen.add(k)
    need(seen=={'.gitattributes','LICENSE','README.md','audit.py','intervals.py','joint.py',
                'plan.json.gz','fp4_bins.json.gz','test_joint.py','crosscheck.cjs'},'manifest membership')
def plan_check(d):
    need(d['chip']=='GB202' and d['mode']=='pm_sampling' and d['device_capture'] is False
         and d['filtered'] is False,'profile scope')
    need(d['library']==next(iter(plan.libs.values())) and d['source']==sha(base/'joint.py'),'inputs')
    need(set(d['info'])==set(plan.metrics) and all(d['info'][k][0]==v+'.sum' for k,v in plan.metrics.items()),'names')
    need(d['info']['H'][1:3]==['sm','instruction'] and {'hmma','qmma','omma'}<=set(d['info']['H'][3])
         and 'imma' in d['info']['J'][3] and d['info']['R'][1:3]==['smsp','gpc_cyclewarp'],'units')
    rows=d['rows']
    need(len(rows)==2336 and list(rows)==keys(),'schedules')
    need(all(len(pair)==2 and all(type(v) is int and v>0 for v in pair) for pair in rows.values()),'shape')
    old=Path(plan.__file__).with_name('schedule.json.gz')
    need(sha(old)=='13effe00afb8270cbc0691219783e6a83725628d140934e4104175e0c260222a','R47 archive')
    earlier=json.loads(gzip.decompress(old.read_bytes()))['plans']['pm_sampling']['rows']
    shared=sorted(rows.keys() & earlier.keys())
    need('EATRB' in shared and all(earlier[k]==rows[k] for k in shared),'R47 consistency')
    orders=[''.join(p) for p in permutations('EAHJQR')]
    need(len(set(orders))==720 and all(rows[t]==[1,2368] for t in orders),'order sweep')
    subsets=['EA'+''.join(z) for n in range(7) for z in combinations('HJQGhj',n)]
    results={s:[rows[k+s][0] for k in subsets] for s in modes}
    need(len(subsets)==64 and len(results)==22,'coverage')
    for k,v in results.items():
        need(set(v)==({2} if k in ('L','TR','RB','YR','PT') else {1}),'pass counts '+k)
    need(all(rows[main+x+'R'][0]==2 for x in ['U','u']),'active warps')
    return dict(records=len(rows),shared=len(shared),orders=len(orders),subsets=len(subsets),
        versions=len(results),calibrate=rows[main+'T'],eligible=rows[main+'R'],barrier=rows[main+'B'],
        direct=rows['EATR'],joint=rows[main+'RB'],device_capture=False)
def run():
    manifest()
    x=plan_check(json.loads(gzip.decompress((base/'plan.json.gz').read_bytes())))
    y=intervals()
    need([r['longest_aligned_ns'] for r in y]==[928593,944593,912559],'observed durations')
    need([r['pairs'] for r in y]==[475,475,507],'window pairs')
    need(sum([r['survivors'] for r in y],[])==[[3,66,7372,3084412,99210510,102311037]],'boundary remainder')
    need(max(r['outer_numerator'] for r in y)==3390229938176 and
         max(r['conditional_bounds'][1] for r in y)==3344464510976,'conditional envelope')
    return dict(planning=x,traces=y)
if __name__=='__main__':print(json.dumps(run()))
