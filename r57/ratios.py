"""Convert integer bounds to descriptive within-launch ratios."""
from pathlib import Path
import sys,gzip,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from bounds import need,base
def analyze(d,key=(32000,4000),end=1):
    k=d['settings'].index(list(key))
    out=[]
    for r in d['rows']:
        if r['tag']!='fp4':continue
        results=[]
        for window in (0,end):
            c=r['periods'][window]
            left,right=c['edges']
            lower,upper=c['limits'][k]
            need(0<lower<=upper and left<right,'range')
            budget=3352000*(right-left)
            results.append(dict(T_A=[lower/c['active'],upper/c['active']],
               counter_A=c['counter']/c['active'],
               counter_T=[c['counter']/upper,c['counter']/lower],
               logical_TOPS=[lower*32768/(1000*(right-left)),upper*32768/(1000*(right-left))],
               floor_meets=lower*32768>=budget,below=upper*32768<budget))
        x,y=results
        out.append(dict(metric=r['metric'],rep=r['rep'],early=x,late=y,
            min_decline=100*(1-y['T_A'][1]/x['T_A'][0]),
            counter_decline=100*(1-y['counter_A']/x['counter_A']),
            counter_per_T_min_change=100*(y['counter_T'][0]/x['counter_T'][1]-1),
            overlap=max(x['counter_T'][0],y['counter_T'][0])<=min(x['counter_T'][1],y['counter_T'][1])))
    return out
def run():
    d=json.loads(gzip.decompress((base/'analysis.json.gz').read_bytes()))
    rows=analyze(d)
    need(len(rows)==9 and min(r['min_decline'] for r in rows)>20.25,'FP4 intervals')
    need(sum(r['early']['floor_meets'] for r in rows)==7 and all(r['late']['below'] for r in rows),'logical windows')
    need(all(not r['overlap'] and r['counter_per_T_min_change']>24 for r in rows if r['metric']=='pipe'),'pipe')
    need(all(r['overlap'] for r in rows if r['metric']=='eligible'),'eligible')
    return rows
if __name__=='__main__':print(json.dumps(run(),separators=(',',':')))
