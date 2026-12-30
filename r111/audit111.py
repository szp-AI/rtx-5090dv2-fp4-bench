"""Reconstruct anonymous, within-launch marker overlap. No location identifiers are output."""
from pathlib import Path
from hashlib import sha256
import sys,json,gzip
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r75').is_dir() else HERE.parent/'release'
sys.path.insert(0,str(HERE))
from interval111 import need,describe,aggregate,METRICS,total
R75='4796013704d116eb441b8f6b32b885bd5958770a400c1ce4a114e577c9b49821'
def enc(t):return json.dumps(t,separators=(',',':'),sort_keys=True,allow_nan=False).encode('ascii')
def digest(t):return sha256(t).hexdigest()
def seal():
    folder=ROOT/'r75';b=(folder/'SHA256SUMS').read_bytes()
    need(digest(b)==R75,'index')
    for line in b.decode('ascii').splitlines():
        h,name=line.split('  ')
        f=folder/name
        need(name==f.name and not f.is_symlink() and f.is_file() and digest(f.read_bytes())==h,'archive')
seal()
sys.path.insert(0,str(ROOT/'r75'))
import record75,archive75
def measure(mark,w,capacity):
    roles,warps=record75.decode(mark,w)
    need(len(warps)==8160 and all(t[0]<=t[1]<t[2]<=t[3] for t in warps),'marker order')
    if 255 in roles:return None
    idx={}
    for i,u in enumerate(roles):idx.setdefault(u,[]).append(i*w)
    stats=dict(labeled_groups=len(idx),unbalanced=max(map(len,idx.values()))>len(roles)//170,
        minimum_inner_ns=min(t[2]-t[1] for t in warps),first_exit_ns=min(t[2] for t in warps))
    for j,name in enumerate(('outer','inner')):
        groups=[]
        for a in idx.values():
            blocks=[[(t[j],t[3-j]) for t in warps[i:i+w]] for i in a]
            groups.append(describe(blocks,capacity))
        report=aggregate(groups)
        hull=report['metrics']['envelope']
        need(stats['minimum_inner_ns']>hull['longest_ns'],'contraction preserves order')
        stats[name]=report
    return stats
def sum_tag(items,cap,side):
    rows=[u[side] for u in items]
    v={}
    for name in METRICS:
        a=[u['metrics'][name] for u in rows]
        v[name]=dict(peak=max(t['peak'] for t in a),groups_above=sum(t['groups_above'] for t in a),
             launches_above=sum(t['groups_above']>0 for t in a),longest_ns=max(t['longest_ns'] for t in a),
             excess_slot_ns=sum(t['excess_slot_ns'] for t in a))
    f=[r['simultaneous_start'] for r in rows]
    fail=sum(t['infeasible_starts'] for t in f)
    flex=dict(peak=max(t['peak'] for t in f),missing=max(t['missing'] for t in f),
         pressure_starts=sum(t['pressure_starts'] for t in f),infeasible_starts=fail,
         latest_grace_ns=None if fail else total(t['latest_grace_ns'] for t in f),
         earliest_required_ns=None if fail else max(t['earliest_required_ns'] for t in f))
    slow=[0]*4;uneven=[0]*4;leads=[];active=[]
    for row,info in zip(items,rows,strict=True):
        hull=info['metrics']['envelope'];over=hull['groups_above']>0
        slow[2*int(over)+int(row['wall_ns']>127000000)]+=1
        uneven[2*int(over)+int(row['unbalanced'])]+=1
        if over:
            leads.append(hull['first_ns']-row['first_exit_ns'])
            z=info['simultaneous_start']
            active.append([row['ordinal'],hull['peak'],hull['groups_above'],hull['longest_ns'],
                hull['excess_slot_ns'],leads[-1],z['latest_grace_ns'],z['earliest_required_ns']])
    return dict(metrics=v,simultaneous_start=flex,slow=slow,uneven=uneven,conflicts=active,
       earliest_after_exit_ns=min(leads,default=None))
def run():
    q=ROOT/'r75'
    b=archive75.unpack(json.loads((q/'catalog75.json').read_bytes()))
    d=json.loads(gzip.decompress(b));caps=d['probe_capacity']['paired']
    need(caps=={'2':6,'4':3} and d['complete'] and len(d['rows'])==600,'R75')
    by={k:[] for k in ['t2','t4','b2','b4']}
    examples=[]
    for i,r in enumerate(d['rows']):
        tag=r['tag']
        if tag not in by or r['phase']!='measure':continue
        w=r['warps'];cap=caps[str(w)]
        need(w==int(tag[1]) and r['mode']==(3 if tag[0]=='b' else 2),'tag')
        s=measure(r['markers'],w,cap)
        need(s and s['labeled_groups']==170,'coverage')
        s.update(ordinal=i,tag=tag,wall_ns=r['wall_ns'])
        by[tag].append(s)
        if i in (254,305):examples.append(s)
    out={}
    for tag,v in by.items():
        w=int(tag[1]);cap=caps[str(w)]
        need(len(v)==48 and w*cap==12,'design')
        out[tag]=dict(blocks_per_SM=cap,warps_per_block=w,rows=len(v),groups=len(v)*170,
            min_inner_ns=min(t['minimum_inner_ns'] for t in v),records_sha256=digest(enc(v)),
            outer=sum_tag(v,cap,'outer'),inner=sum_tag(v,cap,'inner'))
    return dict(source=digest(b),parent=R75,by_tag=out,examples=examples,warps=192*8160,
        official_occupancy_trace=False,additional_device_runs=0,performance_claim=None)
if __name__=='__main__':
    need(sys.argv[1:] in (['--write'],['--verify']),'mode')
    s=run();raw=enc(s)+b'\n';f=HERE/'overlap111.json'
    if sys.argv[1]=='--write':
        with f.open('xb') as p:p.write(raw)
    need(f.read_bytes()==raw,'replay')
    for k,t in s['by_tag'].items():
        u=t['outer']
        print(k,u['slow'],u['metrics']['envelope'],u['simultaneous_start'])
    print('Verified',s['warps'],digest(raw))
