"""Offline summary of historical 24 h windows without identifiable timestamps."""
import bisect,sys,json
from collections import Counter
from pathlib import Path
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base))
from prl_review import DAY,WORK,Log,read,rate,rolling,TARGET,require
def summary(bundle):
    log=Log(bundle)
    ps=log.parts
    data=dict(scope='historical PRL log estimates',sessions=len(ps),shares_per_day=TARGET,unit=WORK,
              reports=sum(len(p['reports']) for p in ps),groups={})
    for key in ['pooled']+sorted({p['version'] for p in ps if p['version']}):
        v=ps if key=='pooled' else [p for p in ps if p['version']==key]
        a=v[0]['reports'][0][0];b=v[-1]['reports'][-1][0]
        if b-a<DAY:continue
        if key!='pooled':
            require(all(not p['outcomes'] or p['version']==key for p in ps if p['first']<b and p['last']>a),'version change')
        events=[r[0] for r in log.events if r[1]=='ok']
        freq=Counter(bisect.bisect_right(events,t)-bisect.bisect_right(events,t-DAY) for t in range(a+DAY,b+1))
        best=rolling(v,a,b)
        require(max(freq)==best['maximum'] and min(freq)==best['minimum'] and sum(freq.values())==best['windows'],'dual scan')
        group=log.interval(a,b)
        out={f:group[f] for f in ['seconds','accepted','invalid','stale','errors','meter_seconds','area_tenths']}
        out['count_histogram']=[[k,n] for k,n in sorted(freq.items())]
        data['groups'][key]=out
    return data
def validate(d):
    require((d['shares_per_day'],d['unit'])==(TARGET,WORK),'difficulty')
    result={}
    for key,row in d['groups'].items():
        pairs=row['count_histogram']
        require(all(type(x)==int and x>=0 and type(y)==int and y>0 for x,y in pairs)
              and all(a[0]<b[0] for a,b in zip(pairs,pairs[1:])),'frequencies')
        seconds=row['seconds'];num=seconds-DAY+1;first=pairs[0][0];last=pairs[-1][0]
        require(len(pairs)>0 and 0<num==sum(v for k,v in pairs) and row['accepted']>=last,'identity')
        require(0<row['meter_seconds']<=seconds and row['area_tenths']>0,'meter exposure')
        tally=0
        for k,w in pairs:
            tally+=w
            if 2*tally>=num:
                median=k;break
        result[key]=dict(windows=num,minimum=first,median=median,maximum=last,
            maximum_th=rate(last),goal_hits=sum(w for k,w in pairs if k>=TARGET),
            wall_th=rate(row['accepted'],seconds),
            meter_th=row['area_tenths']/(10*row['meter_seconds']))
    require('pooled' in result and result['pooled']['maximum']>=max(v['maximum'] for v in result.values()),'pooled coverage')
    return result
if __name__=='__main__':
    if len(sys.argv)==3:
        d=summary(read(sys.argv[1]));validate(d)
        with Path(sys.argv[2]).open('xb') as f:f.write((json.dumps(d,separators=(',',':'))+'\n').encode('ascii'))
    else:d=json.loads((base/'prl_history.json').read_bytes())
    print('sessions',d['sessions'],'reports',d['reports'])
    for k,v in validate(d).items():print(k,v)
