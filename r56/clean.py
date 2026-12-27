"""Reconstruct the stopped calibration transcript using a numerical allowlist."""
from pathlib import Path
import json,sys,gzip,hashlib,math
base=Path(__file__).resolve().parent
def need(v,why):
    if not v:raise ValueError(why)
def body(v):return json.dumps(v,allow_nan=False,separators=(',',':'),sort_keys=True).encode()
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def number(v):
    need(type(v) in (int,float) and 0<=v<10**12 and math.isfinite(v),'numeric value')
    return int(v) if int(v)==v else v
def power(r):return [number(r[k]) for k in ('limit','C','W','clock','util','flags')]
def make(q):
    need(not q['complete'] and q['seen'] and not q['skipped'] and not q['rechecks'],'scope')
    need(q['error']=='subpipe instruction total fp4 (356515276.0, 0.0)','stopping reason')
    need(q['source']==digest(base/'acquire.py') and len(q['rows'])==1,'program')
    schedule=json.loads(gzip.decompress((base.parent/'r55/plan.json.gz').read_bytes()))
    need(set(q['configs'])==set('TRMBXSD'),'config set')
    lengths={}
    for k,(names,size) in q['configs'].items():
        need(names==[schedule['info'][t][0] for t in 'EAHJQGhj'+k],'config order')
        lengths[k]=number(size)
    checks=[[number(t),power(z),*[number(z[k]) for k in ['other_engines','other_compute','new_mixed']]] for t,z in q['samples']]
    v=q['rows'][0];r=v['pm']
    need(v['stage']==0 and v['key']=='T' and v['case']==['fp4',0,0,0] and
        v['tag']=='fp4' and v['grid']==170 and v['warps']==8,'trial')
    need(r[0][0]==0 and r[0][1]<0 and all(b[0]==a[1] for a,b in zip(r,r[1:])),'clock order')
    need(all(len(z)==11 for z in r),'arity')
    bins=[[number(z[1]-z[0]),*[number(c) for c in z[2:]]] for z in r[1:]]
    first=[number(t) for t in r[0][2:]]
    meta={k:number(v[k]) for k in ['period','capacity','populated','completed','reason','overflow','ms']}
    warms=[]
    for (kind,seed,blocks,detail),elapsed in q['warms']:
        need(kind in ('fp4','int8','h32','scalar'),'workload')
        warms.append([kind,number(seed),number(blocks),number(detail),number(elapsed)])
    return dict(complete=False,stopped='H_total',program=q['source'],checks=checks,shared=number(q['shared']),
        configs=lengths,sequence='EAHJQGhjT',case='fp4',first_inverted=True,first=first,bins=bins,
        pre=power(v['pre']),post=power(v['post']),warm=warms,
        buffer_bytes=number(v['bytes_asked'][str(v['capacity'])]),**meta)
if __name__=='__main__':
    need(len(sys.argv)==2,'clean.py LOCAL_STOPPED_CAPTURE.json.gz')
    data=body(make(json.loads(gzip.decompress(Path(sys.argv[1]).read_bytes()))))
    p=base/'calibration.json.gz'
    if not p.exists():
        with p.open('xb') as f:f.write(gzip.compress(data,mtime=0))
    need(gzip.decompress(p.read_bytes())==data,'transcript bytes')
    print('Checked numerical export',digest(p))
