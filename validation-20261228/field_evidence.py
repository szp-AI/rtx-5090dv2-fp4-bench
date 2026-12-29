"""Offline evidence from an interrupted power trace and complete FP4 tournament.
Keep clocks relative. No process, pool, driver or account access.
"""
from pathlib import Path
import sys,json,argparse
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import encode,read,need,number,OPS,WORDS,least_ps,save
import prl_day,prl_review as prl,fp4_trial as trial,fp4_registry as reg,matched
FIELDS='samples missing limit_deviations max_gap_ns min_C max_C other_flags_232 energy_mJ duration_ns_x2'.split()

def board(part):
    q=part['scope'];s=q['utc_window']
    need('elapsed_day' not in q and part['daily_board_kWh'] is None and part['daily_pass'] is None,'no daily power')
    return dict(coverage='incomplete',times_s=part['primary_missing']+[part['seconds']],
                accepted=part['accepted'],confirmed=part['confirmed'],
                duration_ns=s['elapsed_ns'],board_mJ=s['energy_mJ'],overlap_constraints=q['calibration']['calibration_used'],
                channels=[{k:item[k] for k in FIELDS} for item in q['whole']])
def check_board(q,fixed):
    lead,tail,t=q['times_s']
    need(q['coverage']=='incomplete' and all(number(x) and x for x in (lead,tail,t)) and
         lead==2355 and t%600==0 and sum(q['times_s'])==prl.DAY,'interrupted prefix')
    accepted,confirmed=q['accepted'],q['confirmed']
    need(number(accepted) and number(confirmed) and 0<confirmed<=accepted<=fixed['accepted']
         and confirmed<=fixed['confirmed'] and accepted-confirmed<=fixed['unconfirmed'],'subset')
    c=q['channels']
    need(len(c)==2 and number(q['overlap_constraints']) and 32<=q['overlap_constraints']<=min(a['samples'] for a in c),'calibration')
    for a in c:
        need(set(a)==set(FIELDS) and all(number(v) for v in a.values()) and a['min_C']<=a['max_C']<150 and
             a['samples']>2 and a['duration_ns_x2']>0 and 0<a['max_gap_ns']<a['duration_ns_x2'] and
             a['energy_mJ']>0 and max(a['limit_deviations'],a['other_flags_232'])<=a['samples'],'observations')
    e0,e1=q['board_mJ'];s0,s1=q['duration_ns']
    need(all(number(x) for x in [e0,e1,s0,s1]) and 0<e0<=e1<=sum(a['energy_mJ'] for a in c)
         and 0<s0<=s1<=sum(a['duration_ns_x2'] for a in c)//2,'shared span')
    return dict(observed_utc_seconds=t,excluded_primary_seconds=lead+tail,reported=accepted,confirmed=confirmed,
                accepted_th=prl.rate(accepted,t),confirmed_th=prl.rate(confirmed,t),
                board_kWh=[v/3.6e9 for v in (e0,e1)],mean_W=[e0*1e6/s1,e1*1e6/s0],
                board_J_per_confirmed_TH=[v*prl.SCALE/(1000*confirmed*prl.WORK) for v in (e0,e1)],
                daily_power_check=None,day_kWh=None)

def trimmed(folder):
    tournament=trial.audit(folder)
    results={}
    for tag in trial.STAGES:
        d=read(folder/(tag+'.json.gz'))
        rows=[[q['wall_ns'],q['event_ns']] for q in d['rows'] if q['phase'] in ['screen','paired']]
        results[tag]=dict(label=d['pick'],timed_batches=rows,capacity=d['device_capacity'],
                launches=tournament[tag]['launches'],checked_words=tournament[tag]['words'])
    return results
def replay(trials):
    need(set(trials)==set(trial.STAGES),'tournament')
    decision={};pairs={};picks={};total=0
    for phase in trial.STAGES:
        d=trials[phase];p=d['label']
        if phase=='r61':need(p in trial.RULES['arms'] and trial.RULES['arms'][p].get('case') and p!='q0','R61 finalist')
        elif phase!='screen':need(p==picks[phase],'finalist')
        else:need(p is None,'screen')
        plan=list(trial.checks(phase,p))
        tags={x[3] for x in plan}
        need(set(d['capacity'])==tags,'functions')
        for k in tags:
            arm=trial.RULES['arms'][k]
            trial.require_capacity(d['capacity'][k],arm['nt'],arm['reg'])
        launches=sum(t[-1] for t in plan)
        need(launches==d['launches'] and d['checked_words']==launches*WORDS,'total work')
        total+=launches
        timings=d['timed_batches']
        rows=[]
        for (name,i,side,tag,n),(wall,event) in zip([t for t in plan if t[0] in ('screen','paired')],timings,strict=True):
            need(number(wall) and number(event) and 0<wall<1400000000 and 0<event<1200000000
                 and least_ps(event)<=(wall+1000000)*1000,'batch clock')
            rows.append(dict(index=i,side=side,tag=tag,count=n,wall_ns=wall,event_ns=event))
        if phase=='screen':
            spec=trial.RULES['screen'];args=(reg.pool(),'q0',spec['inputs'],spec['salt'])
            score=trial.attach(rows,matched.screen(*args))
            order,_=matched.rank(score,*args,OPS)
            cases=reg.cases()
            picks=dict(eight=next(v for v in order if cases[v]['plan']['base']=='eight'),
                       scale=next(v for v in order if cases[v]['plan']['scale']!='e8x4'))
        else:
            args=('q0',p,list(range(1,9)))
            comp=matched.contrast(trial.attach(rows,matched.schedule(*args)),*args)
            decision[phase]=dict(paired=comp)
            pairs[phase]=dict(arm=p,eligible=comp['eligible_for_duration'],
                clocks={k:dict(base=q['pooled']['baseline'],probe=q['pooled']['candidate'],
                    pct=q['pooled']['percent'],sides=[v['percent'] for v in q['sides']]) for k,q in comp['clocks'].items()})
    return dict(tag=trial.nominate(decision),launches=total,checked_words=total*WORDS,comparisons=pairs)
def validate(q):
    need(q['version']==1 and q['source']=='private-local-aggregate' and q['pool_settlement'] is None,'scope')
    days=read(root/'production_days.json')
    primary=prl_day.get(days['fixed']['outcomes']);v=prl_day.verify(days)
    first=v['fixed']
    board_summary=check_board(q['meter'],dict(primary,confirmed=first['confirmed']))
    short=replay(q['fp4'])
    need(short['tag']==q['nominated'] and short['launches']==2900,'selection')
    counts=first['count_target']-first['confirmed']
    return dict(confirmed_th=first['confirmed_th'],shortfall=counts,
            complete_fixed_log=True,passed_local=first['passed_day'],energy=board_summary,short_trials=short)
def derive(folder,partial):
    q=dict(version=1,source='private-local-aggregate',pool_settlement=None,meter=board(partial),
       fp4=trimmed(folder),nominated=read(folder/'result.json')['duration_choice'])
    v=validate(q)
    reference=read(folder/'result.json')
    for phase,report in v['short_trials']['comparisons'].items():
        for c,row in report['clocks'].items():
            need(row['pct']==reference[phase]['paired']['clocks'][c]['pooled']['percent'],'ranking')
    return q
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--build',nargs=2,type=Path,metavar=('FP4','PARTIAL'))
    args=a.parse_args()
    dest=root/'field_summary.json'
    if args.build:
        group,obs=args.build
        q=derive(group,read(obs))
        if not dest.is_file():save(dest,q,False)
        need(encode(q)==encode(read(dest)),'published result')
    print(json.dumps(validate(read(dest)),indent=2,allow_nan=False))
