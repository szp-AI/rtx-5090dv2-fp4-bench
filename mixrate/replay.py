"""Offline R38 comparison by workload and measurement mode."""
from pathlib import Path
from fractions import Fraction as F
from hashlib import sha256
from collections import defaultdict
import argparse,json,gzip,runpy,sys

SM=170
OPS=70093866270720
EQ=OPS//32768
ARMS=('q0','q5','q16')
RATE=F(415,1000)
PINS={
'wave01/waves.json.gz':'d815c0bb6d2d1b80a157363a758f90e1ac6c5cc8e3bccc19bf61dfe40936324c',
'wave01/watch.json':'52530da6b4fc55f59cd8b73980476e200282d966a7881e0d38ea01d6f43be3ef',
'wave_audit.py':'b100b6a5aae3ba6e52984a17640db0aa35934df9e8942aaf3a4511a2cc2af065',
'r36/raw/q.json.gz':'4381c73e56b81deb160fb9591846a7c8080ba0fc13d9b528052fab862c1e995d',
'r36/raw/long_0_q0.json.gz':'abed41127b8bac0bc4e5d34d379a083bb4729dcb7037329de2f4cfd13cd8ec19',
'r36/raw/long_0_q16.json.gz':'614f9651678a77d883dadf606aa4b23fba4ec805dc162b32c6e898f61f8ce4f2',
'r36/raw/long_0_q5.json.gz':'ea603c8282397ff0ad3b51aa2675427560ad45c59bb87d78968a3c7ecd1841fb',
'r36/raw/long_1_q0.json.gz':'7ca02dc749d14ff48fe9dbde26c0cc1ff9995b4fcc50c15ce223930fbb01bb2e',
'r36/raw/long_1_q16.json.gz':'b16fbf9270efb33f231a076032aa9745ace4c90914889167a349160b2436675f',
'r36/raw/long_1_q5.json.gz':'7f4b82a816209427253c86ce59f381dd4999b4a7d67eaa12d799632f83197450'}


def need(v,msg):
    if not v: raise ValueError(msg)


def read(root):
    g=root/'r38/g1'
    data={}
    for name,h in PINS.items():
        b=(g/name).read_bytes()
        need(sha256(b).hexdigest()==h,name)
        if name.endswith('.py'):continue
        data[Path(name).name.split('.')[0]]=json.loads(gzip.decompress(b) if name.endswith('.gz') else b)
    audit=runpy.run_path(str(g/'wave_audit.py'))
    check=audit['replay'](data['waves'],data['watch'])
    need(check['counter_match']==34 and check['screen_launches']==272,'control')
    return data


def identify(a,w):
    k=a['tag']
    n=int(k[1:])
    need(k in ARMS and a['n']==32768 and a['cubin']==w['images'][k]['cubin_sha256'],'image')
    need(a['work']==dict(ops=OPS,words=4177920,omma=EQ*(16-n)//16,qmma=EQ*2*n//16),'work')


def segments(doc,w,binding,side):
    identify(doc,w)
    a=doc['blocks']
    j=doc['warm_batches']
    n=doc['launches']
    need(doc['side']==side and doc['j']==side+12 and doc['status']=='complete' and
         doc['binding_sha256']==binding['binding_sha256'] and doc['batch']==4 and
         0<n==4*(len(a)-j)<=doc['timed_slots']==1024 and 0<j*4<=doc['warm_slots']==80 and
         doc['remaining_bytes']>=4*2**30,'window')
    rb=doc['readback']
    need(rb['ok'] and rb['expected']==binding['output'] and rb['errors']==[0]*(len(a)*4) and
         rb['canary_pairs']==len(a)*4 and rb['words']==len(a)*4*4177920,'verification')
    need(all(0<s<e and 0<t for s,e,t in a) and all(x[1]<=y[0] for x,y in zip(a,a[1:])) and
         a[j-1][1]-a[0][0]>=1500000000 and doc['begin_ns']==a[j][0] and doc['end_ns']==a[-1][1],
         'brackets')
    # Each following gap belongs to the completed batch. Every ns is counted once.
    rows=[(4,(a[i+1][0] if i+1<len(a) else a[i][1])-a[i][0],a[i][2]) for i in range(j,len(a))]
    need(sum(x[1] for x in rows)==doc['wall_ns']==doc['end_ns']-doc['begin_ns']>=21000000000 and
         sum(x[2] for x in rows)==doc['event_ns'],'duration')
    return rows


def group(data):
    q,w=data['q'],data['waves']
    p=q['plan']
    need(q['completed'] and q['layout_pass'] and q['device']['sm']==SM and q['device']['limit']==400 and
         len(p['orders'])==12 and len(p['bindings'])==14 and all(a==b[::-1] and set(a)==set(ARMS)
            and len(a)==3 for a,b in p['orders']+[p['steady']]),'coverage')
    for k in ARMS:
        need(q['images'][k]['cubin_sha256']==w['images'][k]['cubin_sha256'],'common binary')
    groups={s:defaultdict(list) for s in ['joint','wave','long']}
    seq=[(j,i,k) for j,both in enumerate(p['orders']) for i,order in enumerate(both) for k in order]
    for (j,i,k),r in zip(seq,q['rows'],strict=True):
        identify(r,w)
        b=p['bindings'][j]
        need(r['phase']=='joint' and (r['j'],r['side'],r['tag'])==(j,i,k) and r['launches']==1 and
             r['ok'] and not r['errors'] and r['words']==4177920 and r['canaries'] and
             r['got']==[b['output']]==[r['expected']] and b['binding_sha256']==r['binding_sha256'] and
             r['inputs']==b['inputs'] and 0<r['wall_ns']==r['end_ns']-r['begin_ns'] and r['event_ns']>0,'joint')
        groups['joint'][k].append((1,r['wall_ns'],r['event_ns']))
    for r in w['rows']:
        if r['phase']=='screen' and r['tag'] in ARMS:
            groups['wave'][r['tag']].append((r['count'],r['wall_ns'],r['event_ns']))
    last=0
    for side,order in enumerate(p['steady']):
        for k in order:
            z=data[f'long_{side}_{k}']
            need(z['tag']==k and last<=z['blocks'][0][0],'steady sequence')
            last=z['end_ns']
            groups['long'][k]+=segments(z,w,p['bindings'][12+side],side)
    return groups


def characterize(total,rows):
    n=sum(k for k,_ in rows)
    ns=sum(t for _,t in rows)
    over=lambda a:sum(a*k>RATE*SM*t for k,t in rows)
    return dict(blocks=len(rows),launches=n,ns=ns,raw_gt_415=over(total),norm_gt_415=over(EQ),
                raw_rate=total*n/(ns*SM),norm_rate=EQ*n/(ns*SM),tops=OPS*n/(ns*1000))


def stats(cases,clock):
    a,b,c=ARMS
    out={}
    times={}
    for tag in ARMS:
        rows=[(row[0],row[clock]) for row in cases[tag]]
        out[tag]=characterize(EQ*(16+int(tag[1:]))//16,rows)
        times[tag]=[F(t,k) for k,t in rows]
    def saved(x,y,z):
        return float(100*(1-16*y/(11*x+5*z)))
    out['serial_saved_pct']=saved(*(F(out[t]['ns'],out[t]['launches']) for t in ARMS))
    out['fast_pure_margin_pct']=saved(min(times[a]),max(times[b]),min(times[c]))
    return out


def mix(w,phase,clock):
    tables=defaultdict(dict)
    for row in w['rows']:
        if row['phase']!=phase:continue
        key=(row['key'][0],row['side'])
        tables[row['tag']][key]=F(row[clock+'_ns'],row['count'])
    keys=sorted(tables['q0'])
    need(len(keys)==(4 if phase=='screen' else 2) and
         all(sorted(t)==keys for t in tables.values()),'matched inputs and sides')
    result={}
    for tag,base,half,num in [('q5','q0','q16',5),('M16b4','O16','Q16',4),('M8w4','O8r','Q8',4),
                              ('M8w8','O8r','Q8',2),('M4b8','O4','Q4',2)]:
        p=F(num,16)
        b=tables[base]
        x=tables[tag]
        serial={i:(1-p)*b[i]+p*tables[half][i] for i in keys}
        t=sum(x.values())/len(keys)
        result[tag]=dict(controls=[base,half],pairs=len(keys),shorter=sum(x[i]<serial[i] for i in keys),
            time_vs_serial_pct=float(100*(sum(x.values())/sum(serial.values())-1)),
            speed_vs_k128_pct=float(100*(sum(b.values())/sum(x.values())-1)),
            raw_rate=float(EQ*(1+p)/(t*SM)),norm_rate=float(EQ/(t*SM)),tops=float(OPS/(1000*t)))
    t0,t1,t2=[tables[k] for k in ('O8r','M8w8','M8w4')]
    c=[float((t2[i]-2*t1[i]+t0[i])/1000000) for i in keys]
    result['curvature_ms']=dict(paired=c,
        conservative_min=float((min(t2.values())-2*max(t1.values())+min(t0.values()))/1000000))
    return result


def measured(w):
    # Only the tensor group has a same-launch count. Never pair its numerator
    # with the four-shot screen, or with the occupancy range.
    rows=[z for z in w['rows'] if z['phase']=='tensor']
    capture=w['ranges']['tensor']
    need(capture['metrics'][-1]=='sm__inst_executed_pipe_tensor.sum','counter name')
    out=defaultdict(list)
    for i,(z,r) in enumerate(zip(rows,capture['raw'],strict=True)):
        k=z['tag']
        y=w['images'][k]['layout']
        total=r['counters'][-1]
        need(r['name']==f"x{i:02}_{k}_{y['grid']}_{y['nt']//32}" and z['count']==1 and
             total==y['qmma']+y['omma'] and y['qmma']+2*y['omma']==EQ*2,'tensor receipt')
        out[k].append({c:total/(SM*z[c+'_ns']) for c in ('wall','event')})
    need(len(out)==17 and all(len(l)==2 for l in out.values()),'tensor pairs')
    return [dict(tag=k,samples=v) for k,v in out.items()]


def report(data):
    groups=group(data)
    summary={s:{key:stats(c,i) for i,key in enumerate(('wall','event'),1)} for s,c in groups.items()}
    w=data['waves']
    return dict(summary=summary,mixed={p:{c:mix(w,p,c) for c in ('wall','event')}
                                  for p in ('screen','occupancy','tensor')},
                counted=measured(w),qualification=None)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    a=cli.parse_args()
    print(json.dumps(report(read(a.root.resolve())),indent=2,allow_nan=False))
