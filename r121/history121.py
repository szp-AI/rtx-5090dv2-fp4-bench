"""Whole-day wall clock intervals, overlapping and disjoint. No timestamps in the public aggregate."""
from pathlib import Path
from collections import Counter
from bisect import bisect_right
import sys,json,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
import join121 as j,band121
from join121 import a,need,enc,sha,DAY,RESUME,END,UNIT,RATE,target
STUDY=['confirmed','accepted','all_replies']
def count(v,l,r):return bisect_right(v,r)-bisect_right(v,l)
def earlier():
    raw=(j.ROOT/'r90/aggregate90.json').read_bytes()
    need(sha(raw)==a.PUBLIC,'early evidence')
    return json.loads(raw)
def distribution(h):
    n=sum(h.values())
    def quantile(q):
        need(1<=q<=100 and n>0,'quantile')
        nb=0
        for k in sorted(h):
            nb+=h[k]
            if 100*nb>=q*n:return k
        raise ValueError('empty')
    return dict(count=n,low=min(h),p05=quantile(5),median=quantile(50),p95=quantile(95),high=max(h),
        at_target=sum(v for k,v in h.items() if k*UNIT>=RATE*DAY))
def cut(end):
    return dict(continued=(a.END+1,end),local=(a.LOCAL+DAY,end),all=(DAY,end),resumed=(RESUME+DAY,end))
def segments(end):
    periods={k:(x,x+DAY) for k,x in [('test_day',a.FIXED),('new_version',j.REVISION)]}
    periods.update(whole=(0,end),resumed=(RESUME,end),recent=(end-DAY,end))
    for i in range((end-RESUME)//DAY):
        periods['d'+str(i+1)]=(RESUME+i*DAY,RESUME+(i+1)*DAY)
    return periods
def witness(p,s,left,end,d):
    if not d:return None
    hits=s['confirmed']
    h=a.histogram(hits,left+d,end,d)
    peak=max(h)
    # Search the earliest maximizing endpoint without a binary search in the interval length.
    stops=[left+d]+[t for t in hits if left+d<t<=end]
    t=next(t for t in stops if count(hits,t-d,t)==peak)
    sample=a.interval(p,s,t-d,t)
    reports=[row[5] for part in p for row in part['reports'] if t-d<row[0]<=t and row[5] is not None]
    need(peak==sample[2] and peak>=target(d),'longest witness')
    above=sum(n for k,n in h.items() if k>=target(d))
    return dict(seconds=d,peak=peak,windows=above,row=sample,report_tenths=max(reports) if reports else None)
def generated(prior,private,end=END):
    parts=j.merge(prior,private,end)
    s=a.sources(parts)
    hist={k:{kind:a.pack(a.histogram(z,l,r,DAY)) for kind,z in s.items()} for k,(l,r) in cut(end).items()}
    stats={k:{kind:distribution(a.unpack(row,hi-lo+1)) for kind,row in hist[k].items()} for k,(lo,hi) in cut(end).items()}
    secs={}
    for k,(l,r) in segments(end).items():
        errors=sum(e==3 for v in parts for t,e in v['events'] if l<t<=r)
        secs[k]=a.interval(parts,s,l,r)+[errors]
    series={k:a.spans(s['confirmed'],l,end) for k,l in [('all',0),('resumed',RESUME)]}
    for key,lo in [('all',0),('resumed',RESUME)]:
        series[key]['witness']=witness(parts,s,lo,end,series[key]['longest'])
    x=stats['all']['all_replies']
    return dict(schema='rolling-121',whole_seconds=end,spans=series,intervals=secs,hist=hist,summary=stats,
        benchmark=dict(TH=400,day=target(DAY),unit=str(UNIT)),
        conditional=band121.band(x['high'],x['count']),pool_settlement=None)
def validate(doc,end=END):
    need(type(doc) is dict and set(doc)==set('schema whole_seconds spans intervals hist summary benchmark conditional pool_settlement'.split()),
        'fields')
    need(doc['schema']=='rolling-121' and doc['whole_seconds']==end and type(doc['whole_seconds']) is int
        and doc['pool_settlement'] is None and enc(doc['benchmark'])==enc(dict(TH=400,day=3837,unit=str(UNIT))),'scope')
    ref=earlier()
    h=doc['hist'];z=doc['summary']
    need(set(h)==set(z)==set(cut(end)),'regions')
    full={}
    for k,(lo,hi) in cut(end).items():
        need(set(h[k])==set(z[k])==set(STUDY),'sources')
        group=full[k]={}
        for key in STUDY:
            v=group[key]=a.unpack(h[k][key],hi-lo+1)
            need(enc(distribution(v))==enc(z[k][key]) and enc(a.pack(v))==enc(h[k][key]),'histogram')
        cumulative=[0,0,0]
        for x in sorted(set().union(*[set(t) for t in group.values()]),reverse=True):
            for i,t in enumerate(STUDY):cumulative[i]+=group[t][x]
            need(cumulative==sorted(cumulative),'ordered receipts')
    for key in STUDY:
        early=a.unpack(ref['hist']['earlier'][key],a.LOCAL)
        common=a.unpack(ref['hist']['common'][key],a.END-a.LOCAL-DAY+1)
        need(early+full['local'][key]==full['all'][key] and
             common+full['continued'][key]==full['local'][key],'disjoint extension')
        need(all(n<=full['all'][key][i] for i,n in full['resumed'][key].items()),'subhistory')
    sec=doc['intervals']
    need(set(sec)==set(segments(end)),'subperiods')
    for k,(left,right) in segments(end).items():
        vals=sec[k]
        need(len(vals)==10 and a.integers(*vals) and min(vals)>=0,'row')
        span,raw,firm,stale,bad,down,hidden,coverage,area,errors=vals
        need(span==right-left==down+hidden+coverage and raw>=firm and area<=coverage*100000,'wall clock')
        if span==DAY:
            for tag,n in zip(STUDY,[firm,raw,raw+stale+bad]):
                need(full['all'][tag][n]>0,'day membership')
                if left>=RESUME:need(full['resumed'][tag][n]>0,'resumed day')
    need(sec['test_day'][:9]==ref['intervals']['fixed'],'original fixed day')
    need(sec['d1'][2]==2654 and sec['new_version'][2]==2737,'overlap anchors')
    if end==END:
        need(sec['d3']==sec['recent'] and
            [sum(v) for v in zip(sec['d1'],sec['d2'],sec['d3'])]==sec['resumed'],'three disjoint days')
    need(set(doc['spans'])=={'all','resumed'},'length regions')
    for name,k in [('all','whole'),('resumed','resumed')]:
        v=doc['spans'][name]
        need(set(v)=={'seconds','credits','longest','rows','witness'} and a.integers(v['seconds'],v['credits'],v['longest']) and
            (v['seconds'],v['credits'])==(sec[k][0],sec[k][2]),'span')
        need(0<=v['longest']<=v['seconds'] and [z[0] for z in v['rows']]==list(a.DURATIONS),'durations')
        for n,gate,trials,qual,peak in v['rows']:
            need(a.integers(n,gate,trials,qual,peak) and gate==target(n) and trials==v['seconds']-n+1 and
                0<=qual<=trials and (qual>0)==(peak>=gate) and (not qual or v['longest']>=n),'duration check')
        w=v['witness']
        need(set(w)=={'seconds','peak','windows','row','report_tenths'} and w['seconds']==v['longest'] and
            a.integers(w['peak'],w['windows'],w['seconds'],*w['row']) and w['windows']>0 and
            0<w['seconds']==w['row'][0]==sum(w['row'][5:8]) and w['row'][2]==w['peak']>=target(w['seconds']) and
            w['seconds']==min(v['seconds'],w['peak']*UNIT//RATE) and len(w['row'])==9 and
            (w['report_tenths'] is None or a.integers(w['report_tenths']) and w['report_tenths']>=0),'witness')
        row=z[name]['confirmed']
        need(v['rows'][-1]==[DAY,target(DAY),row['count'],row['at_target'],row['high']],'longest day range')
    x=z['all']['all_replies']
    need(enc(doc['conditional'])==enc(band121.band(x['high'],x['count'])),'conditional band')
def main():
    dest=j.HERE/'history121.json'
    need(sys.argv[1:] in ([],['--check']) or len(sys.argv)==4 and sys.argv[1] in ('--records','--write'),'command')
    if len(sys.argv)==4:
        generated_data=generated(*(j.decode(Path(k).read_bytes()) for k in sys.argv[2:]))
        validate(generated_data)
        if sys.argv[1]=='--write':
            with dest.open('xb') as fp:fp.write(enc(generated_data)+b'\n')
        need(enc(generated_data)+b'\n'==dest.read_bytes(),'source replay')
    blob=dest.read_bytes();doc=json.loads(blob)
    need(enc(doc)+b'\n'==blob,'encoding')
    validate(doc)
    print('All endpoints',doc['summary']['all']['confirmed'],sha(blob))
if __name__=='__main__':main()
