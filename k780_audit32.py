"""CPU-only independent recount of released R32 windows. Add --inputs to redo CPU checks."""
import sys,gzip,json,hashlib
from pathlib import Path
from k780_run32 import KINDS,SEEDS,DEPTH,REPEAT,SM,check,schedule,make
from k780_build32 import MAN
import numpy as np

def rates(doc,tag,j=None,order=None):
    a=[r for r in doc['rows'] if r['tag']==tag and (j is None or r['j']==j) and (order is None or r['flip']==order)]
    work=mma=wall=events=mj=0
    powers=[];clocks=[];cap=[]
    for r in a:
        data=doc['inputs'][r['kind']+str(r['j'])]
        work+=data['ops']*r['launches']
        mma+=data.get('imma',data.get('omma'))*r['launches']
        wall+=r['wall_ns']
        mj+=r['energy_mJ']
        for ns,t,s in r['samples']:
            events+=ns
            powers.append(s['W'])
            clocks.append(s['clock'])
            cap.append(bool(s['reasons']&4))
    return dict(wall=wall/1e9,ev=work/events/1e3,tops=work/wall/1e3,rate=mma/(wall*SM),joules=mj/1000,
                watts=mj*1e6/wall,snap=np.mean(powers),clock=np.mean(clocks),count=len(cap),limit=sum(cap))

def validate(doc,redo=False):
    check(doc['schema']==32 and doc['gpu']=='NVIDIA GeForce RTX 5090 D v2' and doc['driver']=='595.79','run ID')
    check(doc['idle']['limit']==doc['last']['limit']==400,'power endpoints')
    check(sum(x['wall_ns'] for x in doc['rows'])<=doc['session_ns'],'time budget')
    check(doc['sm']==SM==170 and doc['limit']==400 and not doc['rejected'],'metadata')
    check(doc['full_miner'] is False and doc['continuous'] is False,'scope')
    tags=set(t for b in KINDS.values() for t in b)
    check(set(doc['images'])==tags,'arms')
    for name in ('text_sha256','cubin_sha256'):
        values=[a[name] for a in doc['images'].values()]
        check(len(set(values))==len(tags) and all(len(bytes.fromhex(v))==32 for v in values),name)
    for k,m in doc['images'].items():
        check(k in KINDS[m['kind']] and m['sites']['OMMA' if m['kind']=='fp' else 'IMMA']>0,'kernel class')
        check(MAN[k]['cuda']==m['unit_sha256'] and MAN[k]['cubin']==m['cubin_sha256'],'image')
    inputs=doc['inputs']
    check(len(inputs)==len(SEEDS)*3==len({i['seed'] for i in inputs.values()}),'independent seeds')
    for k in KINDS:
        for j,seed in enumerate(SEEDS):
            v=inputs[k+str(j)]
            check(v['seed']==seed+{'k':0,'mix':100000,'fp':200000}[k] and v['kind']==k,'new inputs')
            if k=='fp':
                check(v['grid']==[1020,1] and v['rounds']==1024 and v['ops']==4380866641920 and v['omma']*32768==v['ops'],'FP4 work')
            else:
                n=2720 if k=='k' else 170
                check(v['hi']-v['lo']==n and v['k']==65536 and v['ops']==n*160*256*65536*2,'INT8 work')
                check(v['imma']*8192*10==v['ops']*(10 if k=='k' else 7),'Tensor-only numerator')
            if redo:check(v==json.loads(json.dumps(make(k,j)[1])),'CPU mismatch')
    check(len(doc['controls'])==48 and {(x['j'],x['tag']) for x in doc['controls']}=={(j,t) for t in tags for j in range(4)},'validation coverage')
    for x in doc['controls']:
        k=doc['images'][x['tag']]['kind']
        check(x['ok'] and x['got']==[h for n,h in inputs[k+str(x['j'])]['outputs']],'validation')
        check(x['stop_checked']==(k=='k' and x['j']==0),'stop')
    check([(x['j'],x['kind'],x['flip'],x['tag']) for x in doc['rows']]==list(schedule()),'schedule')
    for x in doc['rows']:
        k=x['kind'];t=x['tag'];samples=x['samples'];j=x['j']
        check(t in KINDS[k] and x['cubin']==doc['images'][t]['cubin_sha256'],'binding')
        check(x['launches']==DEPTH[k]*REPEAT[k] and len(samples)==REPEAT[k],'work')
        check(0<x['energy_mJ'] and 0<sum(q[0] for q in samples)<=x['wall_ns'],'duration')
        check(len(x['endpoint_call_ns'])==2 and all(0<v<x['wall_ns'] for v in x['endpoint_call_ns']),'energy endpoints')
        last=0
        for event,ts,s in samples:
            check(0<event<770000000 and last<ts<x['wall_ns'] and s['limit']==400 and s['C']<70 and not s['reasons']&232,'samples')
            last=ts
        check(x['checked']==[h for n,h in inputs[k+str(j)]['outputs']],'end output')

def compare(doc,ref,test):
    a,b=[np.array([rates(doc,k,j)['wall'] for j in range(4)]) for k in (ref,test)]
    by_order=[100*(rates(doc,ref,order=x)['wall']/rates(doc,test,order=x)['wall']-1) for x in (0,1)]
    return 100*(a.sum()/b.sum()-1),int(sum(a>b)),np.round(100*(a/b-1),3),np.round(by_order,3)


def summary(doc):
    threshold=0.415
    result=dict(schema=32,gpu=doc['gpu'],driver=doc['driver'],power_limit_W=doc['limit'],
        threshold_instr_ns_SM=threshold,threshold_INT8_TOPS=threshold*SM*8192/1000,
        threshold_sparse_FP4_equiv_TOPS=threshold*SM*32768/1000,full_miner=False,continuous=False,
        timed_launches=sum(x['launches'] for x in doc['rows']),timed_windows=len(doc['rows']),
        wall_seconds=sum(x['wall_ns'] for x in doc['rows'])/1e9,
        samples=sum(len(x['samples']) for x in doc['rows']),images={})
    for kind,tags in KINDS.items():
        for tag in tags:
            img=doc['images'][tag]
            w=rates(doc,tag)
            rows=[x for x in doc['rows'] if x['tag']==tag]
            wr=[];er=[];power=[]
            for x in rows:
                v=doc['inputs'][kind+str(x['j'])]
                mma=v.get('imma',v.get('omma'))
                wr.append(mma*x['launches']/(x['wall_ns']*SM))
                er.extend(mma*DEPTH[kind]/(ns*SM) for ns,_,_ in x['samples'])
                power.append(x['energy_mJ']*1e6/x['wall_ns'])
            delta,wins,byseed,orders=compare(doc,tags[0],tag)
            m=dict(kind=kind,cubin_sha256=img['cubin_sha256'],text_sha256=img['text_sha256'],
                registers=img['registers'],spill_load_B=img['loads'],spill_store_B=img['stores'],
                resident_ctas=img['resident_ctas'],windows=len(wr),wall_seconds=w['wall'],
                wall_TOPS=w['tops'],event_TOPS=w['ev'],wall_Tensor_instr_ns_SM=w['rate'],
                peak_window_instr_ns_SM=max(wr),peak_event_batch_instr_ns_SM=max(er),
                windows_above_threshold=sum(x>threshold for x in wr),batches_above_threshold=sum(x>threshold for x in er),
                energy_J=w['joules'],energy_over_time_W=w['watts'],window_energy_over_time_range_W=[min(power),max(power)],
                mean_snapshot_W=float(w['snap']),mean_SM_MHz=float(w['clock']),snapshots=w['count'],sw_power_cap_snapshots=w['limit'])
            if tag!=tags[0]:
                m.update(reference=tags[0],delta_pct=float(delta),seed_wins=wins,
                         seed_delta_pct=byseed.tolist(),forward_reverse_delta_pct=orders.tolist())
            result['images'][tag]=m
    return result


def report(doc):
    print('launches',sum(x['launches'] for x in doc['rows']),'samples',sum(len(x['samples']) for x in doc['rows']))
    print('tag    wall seconds, event TOPS, wall TOPS, Tensor instr/ns/SM, joules, energy W, sampled W, SM MHz, samples, SW limit')
    for k,arms in KINDS.items():
        for t in arms: print(t,' '.join(f'{v:.6f}' for v in rates(doc,t).values()))
        for t in arms[1:]:print(arms[0],t,*compare(doc,arms[0],t))
    for a,b in [('ahead','packet'),('compact','spread'),('packet','map'),('tight8','wide8')]:
        print(a,b,*compare(doc,a,b))
    print('PASS')


if __name__=='__main__':
    path=Path(__file__).with_name('k780_measure32.json.gz')
    check(hashlib.sha256(path.read_bytes()).hexdigest()=='68d2b49313f80848e9c0eac2d19d491a03022f36b7dc25c90b9299053403b005','published archive')
    with gzip.open(path) as f:doc=json.load(f)
    validate(doc,'--inputs' in sys.argv)
    if '--json' in sys.argv:print(json.dumps(summary(doc),indent=2,allow_nan=False))
    else:report(doc)
