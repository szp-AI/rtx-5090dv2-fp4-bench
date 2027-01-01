"""One range at a time. Totals are computed after validation, never as the admission test."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from basis142 import need,plan,identity,sha,enc,METRICS,HISTORY,historical,HERE,check_basis
def positive(x):return type(x) is int and 0<x<2**53
def checked(row,capacity):
    need(type(row) is list and len(row)==5 and all(map(positive,row)),'integer counts')
    e,a,t,r,w=row
    need(0<a<=e and t==2139095040 and r<=w,'active clocks, tensor instructions or eligible warps')
    need(w<=48*e,'device warps per elapsed SM cycle')
    need(w<=capacity*e,'kernel warps per elapsed SM cycle')
    need(w<=capacity*a,'kernel warps per active SM cycle')
def capacity(p,blocks):
    need(type(blocks) is dict and set(blocks)=={x[0] for x in p['slots'].values()},'capacity bindings')
    out={}
    for label,(arm,grid,nt) in p['slots'].items():
        b=blocks[arm]
        need(positive(b) and b<=32,'blocks per SM')
        k=b*(nt//32)
        need(k<=48,'capacity limit')
        out[label]=k
    return out
def labels(p):
    return [identity(width,t) for _,_,_,width,tags in p['groups'] for t in tags]
def summarize(k,blocks,values):
    p=plan(k);upper=capacity(p,blocks)
    sequence=labels(p)
    need(type(values) is list and len(values)==len(sequence),'range population')
    result={}
    for i,(tag,counts) in enumerate(zip(sequence,values,strict=True)):
        limit=upper[tag]
        checked(counts,limit)
        item=result.setdefault(tag,dict(ranges=0,warps=limit,totals=[0]*5,peak_E=i,peak_A=i,minimum_slack=i))
        item['ranges']+=1
        for j,v in enumerate(counts):
            item['totals'][j]+=v
            need(positive(item['totals'][j]),'representable totals')
        for metric,j in [('peak_E',0),('peak_A',1)]:
            old=values[item[metric]]
            if counts[4]*old[j]>old[4]*counts[j]:item[metric]=i
        old=values[item['minimum_slack']]
        if limit*counts[1]-counts[4]<limit*old[1]-old[4]:item['minimum_slack']=i
    return result
def block_map(k,d):
    if k==83:
        return {identity(int(n),t):v for n,tab in d['capacity'].items() for t,v in tab.items()}
    if k==78:return d['capacity']
    table=d['device_capacity']
    return {a:table[a] for a,_,_ in plan(k)['slots'].values()}
def extract(k,d,commit):
    p=plan(k)
    blocks=block_map(k,d)
    groups=d['groups']
    need(type(groups) is list and len(groups)==p['records'] and
         [j for j,v in enumerate(groups) if v is not None]==p['profiles'],'profile order')
    rows=[v for v in d['rows'] if v['phase']=='profiled']
    need(len(rows)==16*len(p['profiles']),'profiled rows')
    output=[];events=[]
    for at,pos,index,width,tags in p['groups']:
        g=groups[at]
        need(type(g) is dict and set(g)==set('metrics raw dropped passes planned event_ns manual'.split())
             and g['metrics']==METRICS and g['manual'] is True and type(g['dropped']) is type(g['passes']) is int
             and g['dropped']==0 and g['passes']==1,'unmixed one-pass metrics')
        names=['x%02d_%s_%d_%d'%(j,t,index,j) for j,t in enumerate(tags)]
        need(g['planned']==names and type(g['raw']) is list and len(g['raw'])==16,'planned ranges')
        raw={r['name']:r['counters'] for r in g['raw'] if set(r)=={'name','counters'}}
        need(set(raw)==set(names),'range bijection')
        segment=rows[pos*16:pos*16+16]
        need(g['event_ns']==[r['event_ns'] for r in segment] and all(map(positive,g['event_ns'])),'event link')
        events.extend(g['event_ns'])
        for j,(name,t,r) in enumerate(zip(names,tags,segment,strict=True)):
            need(r['tag']==t and type(r['index']) is type(r['slot']) is int and
                 (r['index'],r['slot'])==(index,j),'tag, input and slot')
            if k not in HISTORY:
                _,grid,nt=p['slots'][identity(width,t)]
                need((r['grid'],r['nt'],r.get('width',0))==(grid,nt,width),'launch shape')
            cc=raw[name]
            need(type(cc) is list and len(cc)==5 and all(positive(x) or type(x) is float and
                 0<x<2**53 and x.is_integer() for x in cc),'original numbers')
            output.append([int(x) for x in cc])
    return dict(stage=k,source=commit,blocks=blocks,counts=output,events=events,summary=summarize(k,blocks,output))
def history():
    results=[extract(k,*historical(k)) for k in HISTORY]
    need(sum(len(v['counts']) for v in results)==576,'historical samples')
    return dict(version=142,basis=check_basis(),records=results,duration=None)
def verify(item):
    k=item['stage']
    need(type(item['events']) is list and all(map(positive,item['events'])) and
         len(item['events'])==len(item['counts']),'events')
    need(enc(item['summary'])==enc(summarize(k,item['blocks'],item['counts'])),'per-range summary')
if __name__=='__main__':
    args=sys.argv[1:];need(args in (['--freeze'],['--history']),'history mode')
    out=history()
    for item in out['records']:verify(item)
    path=HERE/'history142.json'
    raw=enc(out)+b'\n'
    if args==['--freeze']:
        with path.open('xb') as f:f.write(raw)
    need(raw==path.read_bytes(),'history bytes')
    print('576 profiled ranges, 3 historical captures',sha(raw))
