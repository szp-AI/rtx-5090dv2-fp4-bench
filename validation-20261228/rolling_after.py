"""Use a verified common suffix to extend all complete PRL windows.
No records are concatenated by simply matching counts. No personal times in output.
"""
import argparse,sys,json
from pathlib import Path
HERE=Path(__file__).resolve().parent
LIB=HERE if (HERE/'window_counts.py').exists() else HERE/'public'
sys.path.insert(0,str(LIB))
import prl_review as pr,prl_span as span,window_counts as day,session_extension as extension
from stream_protocol import need,number,sha,read,encode,save,NS
WIDTHS=[1800,3600,21600,43200,64800,86400]
FIELDS=['seconds','accepted','confirmed','stale','invalid','session_gap_s','unpaired_s','meter_seconds','area_tenths']
UNIT=2**53
def adjust(s,delta):
    out=dict(s,first=s['first']+delta,last=s['last']+delta,jobs=[t+delta for t in s['jobs']])
    for name in ('reports','outcomes'):
        out[name]=[[t+delta,*rest] for t,*rest in s[name]]
    return out
def stitch(sessions,input_parts,delta):
    need(delta>0 and len(input_parts)>=2,'overlap')
    def meaningful(seq):
        for i,q in enumerate(seq):
            if q['jobs']:yield adjust(q,delta);continue
            t=q['first']
            need(0<i<len(seq)-1 and seq[i-1]['last']<=t<=seq[i+1]['first'] and
                 q==dict(first=t,last=t,jobs=[],reports=[],outcomes=[],version=None),'startup event')
    start=next((i for i,q in enumerate(sessions) if q['first']==delta),None)
    need(start is not None and start>0,'shared start')
    fresh=list(meaningful(input_parts));n=len(sessions)-start
    need(len(fresh)>n and sessions[start:]==fresh[:n],'changed overlapping records')
    return sessions+fresh[n:]
def sources(folder,n):
    directory=Path(folder);f=directory/'follow'
    oldfile=directory/'mining.json.gz'
    if not oldfile.is_file():oldfile=directory/'histextra.json.gz'
    original,end=read(oldfile),read(directory/'session_end.json.gz')
    need(end['original']==sha(encode(original)),'earlier capture')
    recent=read(f/f'trailing-{n}.json.gz')
    need(recent['unit']==original['unit']==UNIT and recent['schema']==original['schema'],'units')
    stamp=read(f/'meter/method.json')['utc_origin_ns']
    start=(stamp+NS-1)//NS+5-original['binding']['epoch']
    need(number(n) and 1<=n<=read(f/'plan.json')['hours']==19,'scope')
    return original,end['tail'],recent['parts'],start,n
def prior():
    return read(LIB/'session_extension.json'),read(LIB/'window_counts.json')
def generate(original,tail,parts,start,hours):
    prior_doc,first=prior()
    need(extension.derive(original,tail)==prior_doc,'same history')
    completed=original['parts'][:-1]+[tail]
    previous=tail['reports'][-1][0]
    ref=max(q['first'] for q in original['parts'] if q['first']<=start-pr.DAY)
    log=pr.Log(dict(schema=original['schema'],unit=UNIT,parts=stitch(completed,parts,ref)))
    left=log.left;stop=start+hours*3600
    need(left+pr.DAY<=previous<start<stop<=log.right,'counter endpoints')
    rs=dict(confirmed=[r[0] for p in log.supported for r in p['outcomes']],
        accepted=[r[0] for r in log.events if r[1]=='ok'],
        all_replies=[r[0] for r in log.events if r[1] in ('ok','stale','invalid')])
    groups={};longest={}
    for key,times in rs.items():
        extra=day.histogram(times,previous+1-pr.DAY,stop,pr.DAY)
        then=extension.union(first['groups'][key],prior_doc['groups'][key])
        need(day.histogram(times,left,stop,pr.DAY)==extension.union(then,extra),'all second offsets')
        groups[key]=extra
        if key!='confirmed':continue
        for k,t in [('whole',left),('observation',start)]:
            longest[k]=span.summary([v-t for v in times if t<v<=stop],stop-t,WIDTHS)
    def values(a,b):
        v=log.interval(a,b)
        return [v[k] for k in FIELDS]
    return dict(schema='prl-return-windows-1',unit=UNIT,before=sha(encode(prior_doc)),hours=hours,groups=groups,
          spans=longest,columns=FIELDS,added=values(previous,stop),removed=values(previous-pr.DAY,stop-pr.DAY),
          prior_day=values(previous-pr.DAY,previous),last=values(stop-pr.DAY,stop),
          observation=values(start,stop),pool=None,day_energy=None)
def verify(d):
    prior_doc,first=prior()
    need(d['schema']=='prl-return-windows-1' and d['pool'] is None and d['day_energy'] is None and
         d['unit']==UNIT and d['columns']==FIELDS and d['before']==sha(encode(prior_doc)),'identity')
    h=d['hours'];need(number(h) and 0<h<=19,'hours')
    a,b,c,l,y=[d[key] for key in ('added','removed','prior_day','last','observation')]
    need(b[0]==a[0] and a[0]>3600*h==y[0] and c[0]==l[0]==pr.DAY and
         prior_doc['recent']==c[:5] and all(v==x+z-u for v,x,z,u in zip(l,c,a,b,strict=True)),'daily shift')
    for row in (a,b,c,l,y):
        need(len(row)==len(FIELDS) and all(map(number,row)) and row[0]==sum(row[5:8]) and
             row[1]>=row[2] and row[8]<=row[7]*50000,'receipt and coverage fields')
    out={};last=None
    for key,j in zip(day.KINDS,(l[2],l[1],l[1]+l[3]+l[4])):
        new=d['groups'][key];early=extension.union(first['groups'][key],prior_doc['groups'][key])
        newstats=day.stats(new);allstats=day.stats(extension.union(early,new))
        k,f=new
        need(newstats['windows']==a[0] and k<=j<k+len(f) and f[j-k]>0,'last endpoint')
        if last:
            u,v=last
            def cumulative(z,w,p):return sum(w[:max(0,p-z+1)])
            need(all(cumulative(u,v,p)>=cumulative(k,f,p) for p in range(min(k,u),max(k+len(f),u+len(v)))),'order')
        last=new
        out[key]=dict(extra=newstats,whole=allstats)
    info=out['confirmed']['whole']
    for kind,q in d['spans'].items():
        size=q['seconds'];m=q['longest']
        need(number(m) and number(q['credits']) and 0<=m<=size and size==(info['windows']+pr.DAY-1
             if kind=='whole' else h*3600),'duration')
        if kind=='observation':need(q['credits']==y[2],'observation')
        widths=sorted(x for x in set([m,m+1]+WIDTHS) if 0<x<=size)
        for w,row in zip(widths,q['rows'],strict=True):
            n,t,count,hits,top=row
            need(n==w and t==span.limit(w) and count==size-w+1 and all(map(number,row))
                 and hits<=count and top<=q['credits'] and (hits>0)==(top>=t) and
                 (not hits or n<=m) and (n!=m or hits>0),'duration test')
            if n==pr.DAY:need((top,hits)==(info['maximum'],info['pass_count']),'day tally')
    need(set(d['spans'])=={'whole','observation'} and d['spans']['whole']['longest']>=d['spans']['observation']['longest'],'history')
    return out
def replay(folder,hours):
    data=generate(*sources(folder,hours))
    return dict(data=data,frequencies=verify(data))
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--records',type=Path);parser.add_argument('--hours',type=int,default=19)
    parser.add_argument('--save',action='store_true')
    args=parser.parse_args();file=HERE/'rolling_after.json'
    if args.records:
        value=generate(*sources(args.records,args.hours))
        verify(value)
        if args.save:
            need(args.hours==19,'only final aggregates')
            save(file,value,False)
        if file.exists():need(encode(value)==encode(read(file)),'stored aggregate')
    else:value=read(file)
    print(json.dumps(verify(value)['confirmed']))
    print('Longest interval in seconds',[(k,v['longest']) for k,v in value['spans'].items()])
