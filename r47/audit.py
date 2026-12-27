"""Replay host planning evidence without loading a profiling library."""
import sys,json,gzip,hashlib,re
from collections import Counter
from itertools import permutations
from pathlib import Path
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import plan as p
from plan import need
def files():
    names=set()
    for line in (root/'SHA256SUMS').read_text('ascii').splitlines():
        h,name=line.split('  ')
        need(re.fullmatch(r'[-a-zA-Z0-9._]+',name) and name not in names and
             not (root/name).is_symlink() and p.sha(root/name)==h,'file')
        names.add(name)
    need(names=={'README.md','plan.py','presets.py','presets.json','audit.py','test_plan.py','.gitattributes','LICENSE','schedule.json.gz'},'contents')
def source():
    raw=gzip.decompress((root/'schedule.json.gz').read_bytes())
    need(hashlib.sha256(raw).hexdigest()=='cd410ef51d8cee734c18a72a9c1699d3be28211bd40c1f4433fdc47931ad574d','frozen schedule')
    return json.loads(raw)
def table(x):
    need(set(x)=={'chip','device_capture','availability_image','library','source','metrics','plans'},'fields')
    need(x['device_capture'] is False and x['availability_image'] is False and x['chip']=='GB202','scope')
    need(x['source']==p.sha(root/'plan.py') and x['library']==p.libs['cupti64_2026.2.0.dll'],'code')
    need(x['metrics']=={k:v+'.sum' for k,v in p.metrics.items()} and len(set(x['metrics'].values()))==17,'metrics')
    need(list(x['plans'])==['range','pm_sampling'],'kinds')
    result={}
    for kind,meta in x['plans'].items():
        need(set(meta)=={'info','rows'} and set(meta['info'])==set(p.metrics),'metadata')
        scope=0 if kind=='range' else 1
        for k,v in meta['info'].items():
            hw='sm' if k in 'EATPI' else 'smsp'
            unit='instruction' if k in 'TV' else ('gpc_cycle' if k in 'EAPI' else 'gpc_cyclewarp')
            terms={'T':['tensor pipe'],'V':['tensor pipe'],'R':['eligible to issue'],'B':['cta barrier'],
                'P':['tensor pipe'],'M':['execution pipe'],'F':['memory barrier'],'X':['fixed latency']}
            need(p.serial(v)==p.serial([hw,unit,0,scope,terms.get(k,[])]),'units')
        rows=meta['rows']
        need(len(rows)==958 and list(rows)==p.trials(),'orders')
        for k,v in rows.items():
            need(len(k)==len(set(k)) and set(k)<=p.metrics.keys() and type(v) is list and len(v)==2 and
                 all(type(q) is int and 0<q for q in v) and v[0]<=9 and 0<v[1]<65536,'tuple')
        first='TRBPWILMS'
        keys=['EA'+''.join(t for j,t in enumerate(first) if (i>>j)&1) for i in range(512)]
        need(set(list(rows)[:512])==set(keys),'factorial')
        matches=[k for k in keys if set('TR')<=set(k)]
        counts=[rows[''.join(a)][0] for a in permutations('EATRB')]
        need(len(matches)==128 and len(counts)==120 and set(counts)=={1 if kind=='range' else 3},'permute')
        ones=[k for k in keys if rows[k][0]==1]
        selected=sorted(k for k in matches if rows[k][0]==1)
        differences=[(k,rows[k][0],rows[k[::-1]][0]) for k in matches if rows[k][0]!=rows[k[::-1]][0]]
        need(len(ones)==(104 if kind=='range' else 10),'single-pass count')
        need(selected==(sorted(['EATR'+s for s in ['','B','P','W','I','M','S']]) if kind=='range' else []),'joint options')
        need(len(differences)==(9 if kind=='range' else 0) and all(aa==bb+1 and bb>=2 for k,aa,bb in differences),'direction')
        need(all(rows['EA'+i+'R'+k][0]==(2 if k=='L' else 1)+(2 if scope else 0)
                 for i in 'TV' for k in 'BLMSFXDCN'),'stall groups')
        need(all(rows['EA'+i+'R'+'B'+k][0]>1 for i in 'TV' for k in 'PWI'),'resource checks')
        old={'EARPWI':1,'EATP':1,'EATRPWI':2,'EATRBPWI':2,'EATRBPWILMS':4}
        if kind=='range':need(all(rows[k][0]==expected for k,expected in old.items()),'legacy layouts')
        summary=Counter(v[0] for v in rows.values())
        expected={1:317,2:423,3:205,4:13} if not scope else {1:26,2:79,3:266,4:199,5:154,6:124,7:76,8:29,9:5}
        need(summary==expected,'distribution')
        result[kind]=dict(schedules=len(rows),grid=len(keys),single_pass=len(ones),with_tensor_and_eligible=selected,
            core_orders=len(counts),core_passes=counts[0],direction_changes=len(differences),core_bytes=rows['EATRB'][1])
    return result
def replay():
    files()
    x=source()
    result=table(x)
    raw=json.loads(gzip.decompress((root.parent/'r38/g1/wave01/waves.json.gz').read_bytes()))
    for phase,keys in [('occupancy','EARPWI'),('tensor','EATP')]:
        r=raw['ranges'][phase]
        need(set(r['metrics'])=={x['metrics'][k] for k in keys} and r['passes']==1 and len(r['raw'])==34,'R38 prior')
    presets=json.loads((root/'presets.json').read_bytes())
    need(presets==[dict(n=n,unique=u,exact=[],mentions_tensor=t) for n,u,t in ((246,244,5),(205,205,1),(367,367,3))],'sets')
    return dict(results=result,presets=len(presets),device_capture=False,availability_image=False,new_tops=None)
if __name__=='__main__':print(json.dumps(replay(),indent=2))
