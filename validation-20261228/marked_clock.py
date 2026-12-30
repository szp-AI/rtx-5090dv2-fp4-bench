"""Additional clock screen for an ALREADY dual-audited R103 and R108 trace.
Never invokes GPU code or declares a qualification. Times are in ns.
"""
from pathlib import Path
import base64,gzip,hashlib,json,struct,sys,zlib
from itertools import accumulate
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parent))
from shift_set import offsets,integer,require
UNIT=1<<20
W=8160
GRID=160000
MASS=W*UNIT
R103='3b181551c89442ae626978392a3c231d878f7ca546f8771e0824d1c5dee49d05'
MODES={'u2':0,'s2':1,'t2':2,'b2':3}

def digest(b):return hashlib.sha256(b).hexdigest()
def enc(obj):return json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')
def series(n):
    require(n in (768,804),'sample count')
    v=[0]+[(j+1)*MASS//n-j*MASS//n for j in range(n)]+[0]
    return list(range(0,GRID*(len(v)+1),GRID)),v

def markers(d):
    n=W//2+W*32
    require(type(d['size']) is int and d['size']==n and 0<len(d['data'])<2*n,'size')
    stream=base64.b64decode(d['data'],validate=True)
    uz=zlib.decompressobj()
    body=uz.decompress(stream,n+1)
    require(uz.eof and not uz.unused_data and len(body)==n and digest(body)==d['sha'],'marker payload')
    buf=bytearray(16*W)
    for i in range(16):
        j=W//2+i*W
        buf[i::16]=body[j:j+W]
    rows=list(struct.iter_unpack('<4I',buf))
    require(min(t[0] for t in rows)==0 and max(t[3] for t in rows)==d['span_ns'],'span')
    return rows

def inversions(times):
    result=[]
    for k in (0,2):
        diffs=[]
        for j in range(0,len(times),2):
            x,y=times[j],times[j+1]
            diffs.append(max(x[k],y[k])-min(x[k+1],y[k+1]))
        result.append(dict(worst_ns=max(0,max(diffs)),above32=sum(x>32 for x in diffs)))
    return result

def relaxation(times,t,v,sync,inner,limit):
    # Smallest integer radius permitting exact order and some common offset.
    # Expand readings independently. Do not interpret the answer as actual error.
    parts=[]
    low=0
    for j in range(0,len(times),2):
        pair=times[j:j+2]
        if sync:
            a=max(x[0] for x in pair)
            b=min(x[3] for x in pair)
            low=max(low,(a-min(x[1] for x in pair)+1)//2,(max(x[2] for x in pair)-b+1)//2)
        for x in pair:
            s,e=(max(a,x[1]),min(b,x[2])) if sync else x[1:3]
            low=max(low,(s-e)//2+1)
            parts.append((s,e))
    out=dict(order_only_ns=low,joint_ns=None)
    if low==0 and inner['ranges']:return dict(out,joint_ns=0)
    def test(p):
        fits=offsets([(s-p,e+p) for s,e in parts],t,v,UNIT,limit)['ranges']
        if fits is None:return None
        return bool(fits)
    # Even the prefix must be open. Both endpoints relax by exactly p.
    left,right=inner['prefix']
    start=max(low,(left-right)//2+1)
    good=test(start)
    if good is None:return out
    if good:return dict(out,joint_ns=start)
    # One radius larger than the entire trace covers all occupied bins.
    l=start
    h=max(t[-1],max(x[3] for x in times))+1
    if not test(h):return out
    while l+1<h:
        m=(l+h)//2
        good=test(m)
        if good is None:return out
        if good:h=m
        else:l=m
    return dict(out,joint_ns=h)

def screen(tag,times,t,v,prior=True,limit=8191):
    require(tag in ('t2','b2') and type(prior) is bool,'mode')
    require(len(times)==W and all(len(r)==4 and all(map(integer,r))
             and 0<=r[0]<=r[1]<r[2]<=r[3] for r in times),'four markers')
    require(min(r[0] for r in times)==0 and t[0]==0,'origin')
    check=inversions(times) if tag=='b2' else None
    outside=offsets([(x[0],x[3]) for x in times],t,v,UNIT,limit)
    inside=offsets([(x[1],x[2]) for x in times],t,v,UNIT,limit)
    # One inner allocation is also an outer allocation, at the SAME offset.
    if inside['ranges'] and outside['ranges'] is not None:
        require(all(any(a<=x<y<=b for a,b in outside['ranges'])
                for x,y in inside['ranges']),'nested time supports')
    blocked=[]
    if not prior:blocked.append('previous_screen')
    if check and any(m['above32'] for m in check):blocked.append('barrier_order')
    possible=False if blocked else (None if inside['ranges'] is None else bool(inside['ranges']))
    repair=relaxation(times,t,v,tag=='b2',inside,limit)
    for k,q in [('outer',outside),('inner',inside)]:
        if not q['single_map']:blocked.append(k+'_'+q['state'])
    return dict(barrier=check,outer=outside,inner=inside,withhold=blocked,
                joint_possible=possible,relaxation=repair,fixed_map_eligible=not blocked)

def counter(v):
    require(type(v) in (int,float) and 0<=v<=MASS and int(v)==v,'integer work')
    return int(v)

def audit(blob,record,fixture):
    # First apply the unmodified parent validators. This is NOT an alternative
    # to checking their complete reports and device conditions.
    raw=gzip.decompress(blob)
    q=json.loads(raw)
    require(enc(q)==raw and q['complete'] is True,'trace format')
    require((q.get('fixture') is True) if fixture else ('fixture' not in q),'source class')
    old=record['legacy'];rev=record['revised']
    require(rev['parent']==R103 and rev['source']==old['sha256']==digest(blob)
            and rev['legacy_digest']==old['summary_hash']==digest(enc(old['series'])),'parent link')
    require(type(old['timing_usable']) is bool and old['timing_usable'] is rev['timing_usable'],'flags')
    rows=q['rows'];profiles=q['profiles']
    require(len(rows)==rev['preserved_events']==296 and len(profiles)==len(old['series'])==
        len(rev['checks'])==old['verified_pm']==96 and old['marked']==48,'coverage')
    require(Counter(p['tag'] for p in profiles)=={k:24 for k in MODES},'sample arms')
    require(all(integer(r['event_ns']) and r['event_ns']>0 and r['errors']==0 and
                r['boundaries'] is True for r in rows),'event rows')
    audits=[];pm=eligible=0
    for idx,(z,x,a) in enumerate(zip(profiles,old['series'],rev['checks'],strict=True)):
        i=9+idx*3;r=rows[i];tag=r['tag']
        require(r['phase']=='pm' and integer(z['ordinal']) and i==z['ordinal']==a['ordinal']
            and tag==z['tag']==a['tag']==x['tag']==rows[i-1]['tag']==rows[i+1]['tag']
            and r['event_ns']==z['event_ns']==a['event_ns']==x['event_ns']
            and r['mode']==MODES[tag] and r['warps']==2,'sample link')
        g=z['grid']
        require(63<=len(g)<1536 and counter(z['initial'][2])==0 and z['overflow']==0 and
            z['reason']==2 and integer(z['period']) and GRID<=z['period']<=512000 and
            all(len(w)==5 and integer(w[0]) and abs(w[0]-z['period'])<=128 for w in g),'grid')
        v=[counter(w[3]) for w in g]
        t=list(accumulate((w[0] for w in g),initial=0))
        require(sum(v)==MASS and x['exact'] is True and x['total'][2]==MASS and
                x['elapsed']==t[-1] and x['bins']==len(v),'counter sum')
        hit=[k for k,u in enumerate(v) if u]
        duration=t[hit[-1]]-t[hit[0]+1]
        d=r['markers']
        marked=tag in ('t2','b2')
        require((d is not None)==marked==(x['alignment'] is not None),'marker arm')
        allowed=duration<=min(r['event_ns'],r['wall_ns']) and (not marked or duration<=d['span_ns'])
        previous=marked and allowed and x['alignment']['allocation'] is not None
        require(len(hit)>1 and duration==a['bounds']['required_ns'] and allowed is a['pm_usable'] and
                previous is a['marker_usable'],'unchanged duration screen')
        pm+=allowed
        if not marked:continue
        info=screen(tag,markers(d),t,v,previous)
        align=x['alignment']
        require(info['outer']['prefix']==align['open_ns'] and
                info['outer']['single_map'] is (align['allocation'] is not None),'original outer result')
        eligible+=info['fixed_map_eligible']
        audits.append(dict(ordinal=i,tag=tag,event_ns=r['event_ns'],previous=previous,**info))
    require(pm==rev['permitted_pm'] and len(audits)==48,'decisions')
    return dict(schema='marked-clock-audit-1',fixture=fixture,parent=digest(blob),
        events=len(rows),events_ns=sum(r['event_ns'] for r in rows),pm_unchanged=pm,
        joint_possible=sum(r['joint_possible'] is True for r in audits),
        undecided=sum(r['joint_possible'] is None for r in audits),
        previous=sum(r['previous'] for r in audits),fixed_map_eligible=eligible,marked=audits,
        parent_timing_usable=old['timing_usable'],throughput=None,qualified=False)

def compare_r110(info,latest):
    if latest is None:return
    require(latest['parent']=='08dfefbbfe8d6b6b816b7ae94f7fdca0f4e29a6ee539fd939726ebeccda28841','R108 index')
    require(latest['source']==info['parent'] and latest['preserved_events']==info['events'] and
        latest['permitted_pm']==info['pm_unchanged'] and len(latest['checks'])==148,'R110 link')
    selected=[x for x in latest['checks'] if x['phase']=='pm']
    for x,y in zip(info['marked'],selected,strict=True):
        require(x['tag']==y['tag'] and x['ordinal']==y['ordinal'] and
                x['previous'] is y['prior'],'R110 pairing')
        inversion=None if x['barrier'] is None else any(k['above32'] for k in x['barrier'])
        require(inversion is y['reversal'],'R110 order')
        for key in ['outer','inner']:
            before=y['shifts'][key];result=x[key]
            require(result['prefix']==before['prefix_ns'],'R110 prefix')
            if result['ranges'] is not None:
                require(result['ranges']==before['open_ns'] and
                    sum(b-a for a,b in result['ranges'])==before['width_ns'],'R110 possible offsets')
        if x['joint_possible'] is not None:
            require(x['joint_possible'] is y['joint_eligible'],'R110 joint decision')

def main(args):
    require(args==['--fixture'] or (len(args)==2 and args[0]=='--trace'),'mode')
    fixture=args[0]=='--fixture'
    record=json.load(sys.stdin.buffer)
    if fixture:
        require(record.get('fixture') is True,'fixture only')
        blob=base64.b64decode(record['source'],validate=True)
    else:
        require(set(record) in ({'legacy','revised'},{'legacy','revised','result'}),'parent reports')
        blob=Path(args[1]).read_bytes()
    answer=audit(blob,record,fixture)
    if 'result' in record:require(type(record['result']) is dict,'R110 revision')
    compare_r110(answer,record.get('result'))
    if fixture and 'small' in record:
        require(len(record['small'])==3396,'R110 suite')
        for jobs,t,v,unit,want in record['small']:
            out=offsets(jobs,t,v,unit)
            require(out['ranges']==want['open_ns'] and out['prefix']==want['prefix_ns'] and
                    sum(b-a for a,b in out['ranges'])==want['width_ns'],'R110 oracle')
        answer['parent_cases']=len(record['small'])
    print(enc(answer).decode())
if __name__=='__main__':main(sys.argv[1:])
