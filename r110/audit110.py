"""Audit clock brackets independently of complete event and PM-only timings."""
from pathlib import Path
import sys,gzip,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from solve110 import ROOT,HERE,R108,shifts,subset,need,span
import record75 as rec,archive75
from plan103 import enc,digest,PER,WARPS,R75
THRESHOLDS=[0,32,64,128,1024,32768,131072]
def sign(a):return (a>0)-(a<0)
def margins(rows,roles,w):
    need(len(rows)==WARPS==w*len(roles) and w in (2,4),'blocks')
    out=[]
    for i in (0,2):
        m=[];c=[];concordance=[0]*9
        for j,key in enumerate(roles):
            group=rows[j*w:(j+1)*w]
            a=min(t[i+1] for t in group)-max(t[i] for t in group)
            m.append(a)
            if key!=255:
                b=min(t[i+5] for t in group)-max(t[i+4] for t in group)
                c.append(b);concordance[3*(sign(a)+1)+sign(b)+1]+=1
        out.append(dict(min_ns=min(m),below=[sum(t < -x for t in m) for x in THRESHOLDS],
                        min_cycles=min(c,default=None),paired_signs=concordance))
    return out
def barrier(m):
    return any(z['below'][1] for z in m)
def meta():
    s=json.loads((ROOT/'r75'/'images75.json').read_bytes())
    g=s['proof'];times=g['locations']['SR_GLOBALTIMERLO'];bars=g['locations']['BAR.SYNC']
    bounds=[[t[k] for k in ('start','end','mma')] for t in g['loops']]
    need(times==[848,944,12016,12112] and bars==[928,1456,12096,12448] and
         bounds==[[2752,6960,256],[7104,7472,16]],'static brackets')
    return dict(image=s['images']['paired']['image'],globaltimer=times,barriers=bars,loop_bounds=bounds)
def history():
    data=archive75.unpack(json.loads((ROOT/'r75'/'catalog75.json').read_bytes()))
    src=json.loads(gzip.decompress(data))
    out={}
    for tag in ['b2','b4','t2','t4']:
        w=int(tag[-1]);a=[]
        for r in src['rows']:
            if r['phase']!='measure' or r['tag']!=tag:continue
            roles,items=rec.decode(r['markers'],w)
            a.append(margins(items,roles,w))
        need(len(a)==48,'history')
        phases=[]
        for i in (0,1):
            cases=[v[i] for v in a]
            cnt=list(zip(*(g['below'] for g in cases),strict=True))
            times=[g['min_cycles'] for g in cases if g['min_cycles'] is not None]
            phases.append(dict(min_ns=min(v['min_ns'] for v in cases),
                affected_blocks=list(map(sum,cnt)),affected_launches=[sum(k>0 for k in v) for v in cnt],
                min_cycles=min(times,default=None),
                paired_signs=[sum(v) for v in zip(*(g['paired_signs'] for g in cases),strict=True)]))
        out[tag]=dict(launches=len(a),blocks=len(a)*(WARPS//w),
            either=sum(map(barrier,a)),both=sum(all(v['below'][1] for v in u) for u in a),
            per_launch_sha256=digest(enc(a)),entry=phases[0],exit=phases[1])
    return dict(parent=R75,source=digest(data),hardware_capture=True,device_run=False,
                sensitivity_ns=THRESHOLDS,static=meta(),by_tag=out)
def paired(row,grid,old,items):
    _,prefix,_=span.old.grid(grid,row['tag'])
    edges=prefix[0];values=[int(x[3]) for x in grid['grid']]
    outer=shifts([(t[0],t[3]) for t in items],edges,values,PER)
    inner=shifts([(t[1],t[2]) for t in items],edges,values,PER)
    need(outer['prefix_ns']==old['open_ns'] and subset(inner['open_ns'],outer['open_ns']),'nesting')
    if old['allocation'] is not None:need(outer['open_ns']==[old['open_ns']],'old allocation')
    # Every inner allocation serves the outer windows without any reassignment.
    return dict(outer=outer,inner=inner)
def process(source,d,legacy,revised):
    checks=[]
    prof={q['ordinal']:(q,a,b) for q,a,b in zip(d['profiles'],legacy['series'],revised['checks'],strict=True)}
    for k,r in enumerate(d['rows']):
        if r['markers'] is None:continue
        roles,items=rec.decode(r['markers'],2)
        m=margins(items,roles,2)
        flag=barrier(m) if r['mode']==3 else None
        v=dict(ordinal=k,tag=r['tag'],phase=r['phase'],margins=m,reversal=flag,
               shifts=None,prior=None,joint_eligible=None)
        if k in prof:
            q,old,screen=prof[k]
            t=paired(r,q,old['alignment'],items)
            prior=screen['marker_usable']
            v.update(shifts=t,prior=prior,joint_eligible=prior and not flag and bool(t['inner']['open_ns']))
        checks.append(v)
    need(len(checks)==148,'marked samples')
    grouped={}
    for tag in ['t2','b2']:
        a=[t for t in checks if t['tag']==tag]
        b=[t for t in a if t['phase']=='pm']
        need(len(a)==74 and len(b)==24,'marked coverage')
        grouped[tag]=dict(marked=len(a),pm=len(b),reversals=sum(x['reversal'] is True for x in a) if tag=='b2' else None,
            pm_reversals=sum(x['reversal'] is True for x in b) if tag=='b2' else None,
            prior=sum(x['prior'] for x in b),outer_empty=sum(not x['shifts']['outer']['open_ns'] for x in b),
            inner_empty=sum(not x['shifts']['inner']['open_ns'] for x in b),
            joint_eligible=sum(x['joint_eligible'] for x in b))
    return dict(parent=R108,source=digest(source),sensitivity_ns=THRESHOLDS,by_tag=grouped,checks=checks,
        preserved_events=revised['preserved_events'],timing_usable=revised['timing_usable'],
        permitted_pm=revised['permitted_pm'],robust=revised['robust'],throughput=None,causality=False)
def verify(blob):
    revised,legacy=span.verify(blob)
    result=process(blob,json.loads(gzip.decompress(blob)),legacy,revised)
    return dict(legacy=legacy,revised=revised,result=result)
if __name__=='__main__':
    if sys.argv[1:] in (['--write'],['--history']):
        q=history();buf=enc(q)+b'\n'
        if sys.argv[1]=='--write':
            with (HERE/'history110.json').open('xb') as f:f.write(buf)
        need((HERE/'history110.json').read_bytes()==buf,'historical replay')
        for k,d in q['by_tag'].items():
            print(k,d['blocks'],d['either'],*[d[a]['affected_blocks'][1] for a in ['entry','exit']])
    else:
        need(len(sys.argv)==3 and sys.argv[1]=='--verify','usage')
        print(enc(verify(Path(sys.argv[2]).read_bytes())).decode())
