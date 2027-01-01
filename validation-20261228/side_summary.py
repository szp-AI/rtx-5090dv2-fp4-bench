"""Check coarse group summaries. This never reclassifies the missing readings."""
from pathlib import Path
import json,sys
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from side_pairs import GROUPS,need
def summarize(doc):
    need(doc['closed'] and len(doc['series'])==3)
    items=[]
    for i,v in enumerate(doc['series']):
        study=v['study'];diag=v['diagnostic'];res=v['residual']
        need(v['complete']==(i==2) and not v['can_compare']and not v['api_inconsistent'] and res['comparison']is None)
        counts={name:[study[name][k]['periods']for k in GROUPS]for name in ('A','B')}
        record=dict(complete=v['complete'],accepted_periods=study['valid'],boundaries=diag['boundaries'],
            count=counts,disagree=study['disagree'],faults=diag['invalid'])
        if i==2:
            record.update(periods=study['periods'],removed=study['rejected'],available=res['eligible'],
              missing_only_counters=res['missing'],invalid_masks=diag['mask_counts'],issues=diag['reasons'],
              affected_main=diag['main_affected'],
              blocks={t:[study[t][k]['stable']for k in GROUPS]for t in 'AB'},
              other={t:[study[t][k]['other']for k in GROUPS]for t in 'AB'})
        items.append(record)
    return dict(format='passive-3d-groups-1',segments=items,unit='millionths of one percent',
        threshold=10,comparison=None,settled_work=None)
def audit(doc):
    need(doc['format']=='passive-3d-groups-1'and doc['threshold']==10 and doc['comparison']==doc['settled_work']==None)
    need(len(doc['segments'])==3)
    for j,v in enumerate(doc['segments']):
        need(v['complete']==(j==2)and 0<=v['accepted_periods']<=(v['boundaries']-1)//6)
        for t in 'AB':need(sum(v['count'][t])==v['accepted_periods']and min(v['count'][t])>=0)
        need(not v['disagree']and v['count']['A']==v['count']['B'])
    z=doc['segments'][-1]
    need(6*z['periods']+1==z['boundaries'] and z['periods']==240)
    need(sum(z['invalid_masks'])==z['boundaries'] and sum(z['invalid_masks'][1:])==z['faults'])
    for codes in z['issues']:
        need(len(codes)==8 and sum(codes[:4])==sum(codes[5:])and codes[4]<=sum(codes[:4]))
    need(z['affected_main']==[0,0]and not any(x[5]for x in z['issues']))
    bad=z['removed']
    need(z['accepted_periods']+sum(bad.values())==z['periods'])
    need(z['missing_only_counters']==bad['counters']==z['available']-z['accepted_periods'])
    totals=[]
    for side in 'AB':
        l,m,h=z['count'][side]
        a,b,c=z['other'][side]
        need(0<a<=6_000_000*l and 6_000_000*m<b<18_000_000*m and h==c==0)
        need(all(0<=bl*4<=k for bl,k in zip(z['blocks'][side],(l,m,h),strict=True)))
        totals.append(h+z['missing_only_counters'])
    need(max(totals)<doc['threshold'])
    return dict(max_high=totals,minimum=doc['threshold'],comparison=None)
if __name__=='__main__':
    path=root/'side_intervals.json'
    if len(sys.argv)==2:
        data=summarize(json.loads(Path(sys.argv[1]).read_bytes()))
        audit(data)
        raw=(json.dumps(data,sort_keys=True,separators=(',',':'))+'\n').encode()
        if not path.exists():
            with path.open('xb') as f:f.write(raw)
        need(path.read_bytes()==raw)
    print('Complete paired observation',audit(json.loads(path.read_bytes())))
