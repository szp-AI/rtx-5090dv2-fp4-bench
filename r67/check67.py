"""Offline preflight and exact comparison for four independent workloads per batch."""
from pathlib import Path
from fractions import Fraction
from collections import Counter
from statistics import median
import json,sys,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
from design67 import (HOME,ROOT,CENSUS,protocol,LABELS,METRICS,LOGICAL,WORDS,SHOTS,
                      config,pin,encoded,digest,need)
import flow67
PINS={
 'images67.json':'800c1dbffb9048901ff54ead647ae565d8339314c0b8662300c8715376d2328f',
 'inputs67.json':'ebb2e7b14008c2b7a23d1a19df32e1c06f2a9533755cc495a11340c0acded332',
 'protocol67.json':'536edbedf1604ecf9dc77e3d18e99a993f86a5995ec4db12b17f35f11f537f5c'}
def program():
    return {name:digest((HOME/name).read_bytes()) for name in
        ('design67.py','form67.py','flow67.py','trial67.py','check67.py')}
def controls():
    p=protocol()
    refs={name:json.loads(pin(HOME/name,sha)) for name,sha in PINS.items()}
    need(p==refs['protocol67.json'],'schedule or kernel')
    c=refs['inputs67.json'];b=refs['images67.json']
    need(len(c['packed'])==8 and len(c['original'])==4 and c['words']==32*WORDS and
         c['device_run'] is b['device_run'] is False,'CPU')
    for i,part in enumerate(c['original']):
        need(len(part['samples'])==8 and part['seeds']==p['trials'][i],'seeds')
        for j,v in enumerate(part['samples']):
            need(v['words']==WORDS and v['rounds']==(1 if not j else 32768) and not v['errors'],'reference')
    todo=[r for col in c['original'] for r in col['samples']]
    need(len({r['output_sha256'] for r in todo})==len({tuple(r['input_sha256']) for r in todo})==32,'inputs')
    for key,arm in b['images'].items():
        z=b['backedges'][key];result=flow67.verify(z['trace'])
        need(result==z['flow'] and z['trace']['registers']==arm['reg'] and arm['nt']==128
            and p['sources'][key]==arm['source'],'machine check')
    pin(CENSUS/'clients.py','385467b2cd15d38b593f7d06c08b040405c686e6358b9ebfca21977e10100f73')
    pin(CENSUS/'design.py','0b5ceedd8f8c48d7ecbcbe9b38ab436ce136bf10e61f2b026b808748cf3aba5b')
    pin(ROOT/'r64/power_interval.py','194d398170336292bae73f7e7b29e56d32fc6be0e77d3cc31d678f1f00f6c7e5')
    sys.path[:0]=[str(CENSUS),str(ROOT/'r64')]
    return p,c,b['images']
def caps(record,images):
    need(set(record)==set(images),'device images')
    for key,n in record.items():
        need(type(n) is int and n>=3 and n*128<=1536 and images[key]['reg']*128*n<=65536,'capacity')
def validate_rows(rows,p):
    need(len(rows)==200,'batch count')
    last=0;launches=0
    for j,(r,label) in enumerate(zip(rows,p['schedule'],strict=True)):
        need(set(r)==set('phase index side pos tag count launches grid trips include_start begin_ns end_ns checked_ns event_ns wall_ns with_checks_ns words errors boundaries'.split()),'fields')
        need(all(type(v) is int and -1<=v<2**53 for k,v in r.items() if k not in ('tag','phase','boundaries')),'field type')
        need([r[k] for k in ('phase','index','side','pos','tag')]==label,'assignment')
        fn,n,g,t=config(r['tag'])
        need([r['launches'],r['grid'],r['trips']]==[n,g,t] and n*g*t==2040 and r['count']==SHOTS,'grid')
        a,b,c,d=[r[k] for k in ('include_start','begin_ns','end_ns','checked_ns')]
        need(last<a<b<c<d<100*10**9 and c-b==r['wall_ns']<1400*10**6 and d-a==r['with_checks_ns'] and
            0<r['event_ns']<1200*10**6 and 999*r['event_ns']<=1000*(c-b)+2000000,'time')
        need(r['boundaries'] is True and r['words']==SHOTS*WORDS and r['errors']==0,'comparison')
        launches+=n;last=d
    need(launches==500,'work')
    return launches
def speed(rows):
    q=rows[8:]
    def time(group,tag,m):
        return sum(z[m] for z in group if z['tag']==tag)
    def rate(group,tag,m):
        return Fraction(sum(z['tag']==tag for z in group)*LOGICAL*SHOTS,1000*time(group,tag,m))
    def part(group,t,m):
        ns=time(group,t,m)
        levels={}
        for other in ('q0','single'):
            both=Fraction(time(group,other,m),ns)
            a=[Fraction(time(h,other,m),time(h,t,m)) for h in
               [[z for z in group if z['index']==j] for j in range(2,8)]]
            drop=[Fraction(time(group,other,m)-time(h,other,m),ns-time(h,t,m)) for h in
               [[z for z in group if z['index']==j] for j in range(2,8)]]
            nominated=(both>1 and (rate(group,t,m)>Fraction('2311.7824') or both>Fraction('1.02244'))
                  and sum(v>1 for v in a)>=5 and min(drop)>1)
            levels[other]=dict(ratio=float(both),wins=sum(v>1 for v in a),median=float(median(a)),
                input_ratio=list(map(float,a)),leave_one_out=[float(min(drop)),float(max(drop))],nominated=nominated)
        return dict(ns=ns,TOPS=float(rate(group,t,m)),versus=levels)
    out={};nominees=[]
    for tag in LABELS:
        out[tag]={m:[part(group,tag,m) for group in (q,q[:96],q[96:])] for m in METRICS}
        opponents=('q0','single') if tag=='grid' else ('q0',)
        nominate=tag not in ('q0','single') and all(z['versus'][other]['nominated']
                 for m in METRICS[:2] for z in out[tag][m] for other in opponents)
        if nominate:nominees.append(tag)
    return out,nominees
def review(doc):
    p,c,b=controls()
    import review as sensor,clients,power_interval
    need(set(doc)==set('program references complete device_capacity uploads final_inputs rows samples checkpoints rechecks seen final_check after_release end_ns client_checks'.split()),'device record')
    need(doc['complete'] is True and doc['program']==program() and doc['references']==PINS,'program')
    need(doc['uploads']==doc['final_inputs']==[v[:2] for v in c['packed']],'GPU inputs')
    caps(doc['device_capacity'],b)
    rows=doc['rows'];launches=validate_rows(rows,p)
    coverage=sensor.meter(doc,rows,first=8,required=('measure',))
    pairs=clients.sequence(doc)
    need(all(z['W']>0 for j in doc['rechecks'] for z in j[3:]),'power recheck')
    electrical=power_interval.compare(doc['samples'],rows[8]['include_start'],rows[-1]['checked_ns'])
    scores,nominated=speed(rows)
    return dict(timed_batches=192,batches=len(rows),launches=launches,
        timed_launches=sum(v['launches'] for v in rows[8:]),words=SHOTS*WORDS*len(rows),
        samples=coverage,paired_censuses=pairs,power=electrical,
        scores=scores,nominated=nominated,timing_eligible=electrical['consistent'] is True and electrical['enough_coverage'],
        whole_segment_TOPS=LOGICAL*4*192/(1000*(rows[-1]['checked_ns']-rows[8]['include_start'])),
        duration_verdict=None)
def main():
    if not sys.argv[1:]:
        p,inputs,images=controls()
        print('OFFLINE',len(p['schedule']),inputs['words'],sorted(images))
        return
    need(len(sys.argv)==2,'one record')
    blob=Path(sys.argv[1]).read_bytes();raw=gzip.decompress(blob)
    d=json.loads(raw)
    need(encoded(d)==raw,'encoding')
    result=review(d);result['capture']=digest(blob)
    print(encoded(result).decode('ascii'))
if __name__=='__main__':main()
