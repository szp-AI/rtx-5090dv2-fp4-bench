"""Portable meter ledger for an isolated continuous experiment. No live queries."""
from pathlib import Path
from hashlib import sha256
import gzip,json,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from q0proof import policy_series,require,dump,is_u,NS
R64=HERE.parent/('r64' if (HERE.parent/'r64').is_dir() else 'release/r64')
require(sha256((R64/'power_interval.py').read_bytes()).hexdigest()=='194d398170336292bae73f7e7b29e56d32fc6be0e77d3cc31d678f1f00f6c7e5','shared reader')
sys.path.insert(0,str(R64))
import power_interval as pi
KEYS='delta_mJ C clock util flags retry_bad limit enforced'.split()
def portable(m):
    prior=0;rows=[]
    for r in m:
        require(r['limit']==r['enforced']==400,'power fields')
        first=r['start_ns']
        rows.append([first-prior,r['e0_ns']-first,r['e1_ns']-r['e0_ns'],r['sample_ns']-r['e1_ns'],
                     pi.milli(r['W']),*[int(r[k]) if k in ('limit','enforced') else r[k] for k in KEYS]])
        prior=first
    return rows
def decode(rows):
    t=0;values=[]
    for row in rows:
        require(len(row)==5+len(KEYS) and all(is_u(x) for x in row),'meter row')
        dt,l,w,r,p,*fields=row
        t+=dt
        sample=dict(start_ns=t,e0_ns=t+l,e1_ns=t+l+w,sample_ns=t+l+w+r,W=p/1000,**dict(zip(KEYS,fields,strict=True)))
        require(sample['util']<=100 and sample['clock']<=10000,'sensor bounds')
        values.append(sample)
    pi.validate(values)
    require(portable(values)==rows and values[0]['delta_mJ']==0,'meter encoding')
    return values
def summarize(samples,start,duration,first,final):
    stop=start+duration
    require(12<=first<final<len(samples)-1 and samples[first]['sample_ns']<=start and
             samples[final]['sample_ns']<=stop<samples[final+1]['start_ns'],'placement')
    series=samples[first:final+1]
    before,after=series[0],series[-1]
    span=after['e1_ns']-before['e1_ns']+after['e0_ns']-before['e0_ns']
    energy=after['delta_mJ']-before['delta_mJ']
    inside=[r for r in samples if start<=r['start_ns'] and r['sample_ns']<=stop]
    require(inside==series[1:],'interior')
    nominal=0;covered=0
    eq={};stats=[]
    for j,r in enumerate(series):
        lo,hi=eq.setdefault(r['delta_mJ'],[j,j])
        eq[r['delta_mJ']][1]=j
        nominal=max(nominal,r['e1_ns']-series[lo]['e0_ns'])
        covered=max(covered,series[min(j+1,len(series)-1)]['e1_ns']-series[max(0,lo-1)]['e0_ns'])
    gap=max([stop-after['start_ns']]+[b['sample_ns']-a['start_ns'] for a,b in zip(series,series[1:])])
    flagged=lambda a:sum(bool(x['flags']&4) for x in a)
    lower=lambda a:sum(bool(x['flags']&4) and x['W']<400 for x in a)
    for offset in range(0,duration,60*NS):
        a=start+offset;b=min(stop,a+60*NS)
        group=[r for r in inside if a<=r['start_ns']<b]
        def band(vals):return [min(vals),max(vals)] if vals else None
        energy_uW=None
        if b-a==60*NS:
            bracket=pi.compare(samples,a,b)
            energy_uW=bracket['wall_uW_if_monotone']
        stats.append(dict(length_ns=b-a,n=len(group),flagged=flagged(group),flagged_lower=lower(group),
            temperature_C=band([r['C'] for r in group]),clock_MHz=band([r['clock'] for r in group]),
            mW=band([pi.milli(r['W']) for r in group]),uW_if_monotone=energy_uW))
    require(sum(x['n'] for x in stats)==len(inside),'partition')
    recomputed=dict(samples=len(series),interior=len(inside),software_flag=flagged(inside),flagged_lower=lower(inside),
        rechecks=sum(r['retry_bad']>0 for r in samples),energy_mJ=energy,energy_span_twice_ns=span,
        bracket_W=energy*2e6/span,max_sample_gap_ns=gap,equal_mJ_span_ns=nominal,equal_mJ_padded_ns=covered,
        reported_limit_W=400,peak_C=max(r['C'] for r in series),lowest_C=min(r['C'] for r in series),
        min_W=min(r['W'] for r in series),max_W=max(r['W'] for r in series),over_400=sum(r['W']>400 for r in series),
        inner_clock_MHz=[min(r['clock'] for r in series[1:-1]),max(r['clock'] for r in series[1:-1])],
        guards_observed=gap<=NS and covered<60*NS,outer=pi.compare(samples,start,stop))
    return recomputed,stats
def validate_spacing(rec,pair):
    require(set(rec)=={'delayed_ns','exceptions','continuous'} and rec['continuous'] is True and
        is_u(rec['delayed_ns']) and type(rec['exceptions']) is list,'delay summary')
    old=-2;previous=3;one=two=total=0
    for row in rec['exceptions']:
        require(type(row) is list and len(row)==4 and all(is_u(x) for x in row),'delay row')
        pos,mask,delay,elapsed=row
        require(old<pos<pair['reads'] and mask in (1,2) and
            (pos!=old+1 or previous==mask) and 0<elapsed<=pair['max_ns'],'adjacent observations')
        if mask==1:
            require(delay==0,'primary valid');two+=1
        else:
            require(90000000<=delay<elapsed,'delayed backup')
            one+=1;total+=delay
        previous=mask;old=pos
    require((one,two,total)==(pair['first_missing'],pair['second_missing'],rec['delayed_ns']),'hold summary')
def validate(rows,meta,summary,rate):
    require(set(meta)=={'pieces','first','final','start','end','minutes'} and
             all(is_u(meta[k]) for k in ['first','final','start','end']),'metadata')
    values=decode(rows)
    left=meta['start'];right=meta['end']
    require(rate['elapsed_ns']==right-left,'timing')
    first=meta['first'];final=meta['final']
    check,stats=summarize(values,left,right-left,first,final)
    require(meta['minutes']==stats and [x['length_ns'] for x in stats]==[q[0] for q in rate['minute_floor']],'time bins')
    m=summary['monitor']
    require(all(m[k]==v for k,v in check.items()),'meter statistics')
    if m['paired_queries'] is not None:
        q=m['paired_queries']
        require(q['reads']==len(rows)+check['rechecks'] and q['both_missing']==0 and
            0<q['max_ns']<250000000 and 0<=q['first_missing']+q['second_missing']<=q['reads'],'paired observations')
    if rate['mode']=='duration':require(m['spacing'] is not None and m['paired_queries'] is not None,'continuity proof')
    if m['spacing'] is not None:validate_spacing(m['spacing'],m['paired_queries'])
    if m['clocks'] is not None:
        c=m['clocks'];data=c['record'];t=data['times']
        require(data['version']=='clock-field-bracket/1' and policy_series(data['values'],t)==c['reported'],'field statistics')
        require(c['outer_extra_ns']==t[-1][-1]-t[0][0]-(right-left) and
            c['inner_excluded_ns']==right-left-(t[2][0]-t[1][1]),'counter costs')
        require(values[first]['sample_ns']<=t[0][0] and t[0][1]<=left<=t[1][0] and t[1][1]<=values[first+1]['start_ns']
            and values[final]['sample_ns']<=t[2][0] and t[2][1]<=right<=t[3][0]
            and t[3][1]<=values[final+1]['start_ns'],'counter endpoints')
    return check
def write(destination,d,summary,rate):
    rows=portable(d['samples'])
    first=d['checkpoints'][18][1];final=d['checkpoints'][19+d['shots_saved']][1]
    start=d['origin_ns'];end=start+d['elapsed_ns']
    _,stats=summarize(d['samples'],start,end-start,first,final)
    obj=dict(first=first,final=final,start=start,end=end,minutes=stats,pieces=[])
    validate(rows,obj,summary,rate)
    for i in range(0,len(rows),2048):
        name='meter%02d.json.gz'%(i//2048)
        blob=gzip.compress(dump(rows[i:i+2048]),mtime=0)
        with (destination/name).open('xb') as o:o.write(blob)
        obj['pieces'].append(dict(name=name,sha256=sha256(blob).hexdigest()))
    with (destination/'energy.json').open('xb') as o:o.write(dump(obj)+b'\n')
    return replay(destination,summary,rate)
def replay(folder,summary,rate):
    meta=json.loads((folder/'energy.json').read_bytes())
    rows=[]
    require(0<len(meta['pieces'])<=32,'parts')
    for i,q in enumerate(meta['pieces']):
        require(q['name']=='meter%02d.json.gz'%i and len(rows)==2048*i,'piece order')
        blob=(folder/q['name']).read_bytes()
        require(q['sha256']==sha256(blob).hexdigest(),'meter digest')
        part=gzip.decompress(blob);vals=json.loads(part)
        require(0<len(vals)<=2048 and part==dump(vals),'meter data')
        rows.extend(vals)
    return validate(rows,meta,summary,rate)
