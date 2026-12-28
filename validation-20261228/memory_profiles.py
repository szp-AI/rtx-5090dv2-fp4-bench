"""Describe observations with common support, never change a clock or device."""
from pathlib import Path
from collections import defaultdict,Counter
from statistics import median
import sys,json
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base))
from stream_protocol import read,sha,encode,need,save
import snapshot,prl_review
CUT=563925
def histogram(rates):
    return [list(x) for x in sorted(Counter(rates).items())]
def public(doc):
    def key(q):
        return tuple(q[k] for k in ('version','limit','core'))
    rows=doc['numeric']
    groups=defaultdict(list)
    for r in rows:
        mhz=r['mem']
        need(mhz in [405,810,7001] or mhz>=10000,'unexpected memory region')
        groups['low' if mhz<1000 else 'half' if mhz==7001 else 'high'].append(r)
    need(len(groups)==3,'group set')
    controls={key(r) for r in groups['high'] if all(key(r))}
    out={}
    for name in ('low','half','high'):
        part=groups[name]
        rates=[round(x['speed']*10) for x in part]
        need(all(abs(x['speed']*10-t)<1.e-7 for x,t in zip(part,rates)),'display unit')
        out[name]=dict(n=len(part),median_tenths=median(rates),max_tenths=max(rates),
            limit400=sum(r['limit']==400 for r in part),rates=histogram(rates),
            observed_390_410=sum(390<=r['watts']<=410 for r in part if r['watts']),
            common_strata=len(controls & {key(r) for r in part if all(key(r))}) if name!='high' else None)
    return out
def market(path):
    doc={tag:read(path/f'market_{tag}.json') for tag in ['dv2','std']}
    proof=snapshot.describe(doc);snapshot.verify(proof)
    def signature(d):
        # No account name, device identifier, dates or profile URLs.
        return sha(encode(sorted(encode({k:v for k,v in r.items() if k!='date'}).decode('ascii')
                                 for r in d['numeric'])))
    return dict(collected=[proof['dv2']['from_utc'],proof['std']['until_utc']],
                state={tag:dict(scanned=proof[tag]['scanned'],limit400=proof[tag]['limit400'],
                        digest=signature(doc[tag])) for tag in doc},
                dv2=public(doc['dv2']))
def compare(rows,session,temp):
    data=defaultdict(lambda:[[],[]])
    for i,v,r in rows:
        if r[1] is None or r[7] not in (13801,14001) or not 398<=r[6]<=402:continue
        key=(v,r[6],r[8],i if session else None,r[4] if temp else None)
        data[key][int(r[7]==14001)].append(r[1])
    cells=sorted([len(a),len(b),round(2*(median(b)-median(a)))] for a,b in data.values() if a and b)
    return dict(one_process=session,same_temperature=temp,groups=len(cells),
          reports=[sum(x[k] for x in cells) for k in range(2)],
          median_diff_th=median(x[2] for x in cells)/20 if cells else None,cells_twentieths=cells)
def historical(log):
    need(log.right>=CUT,'history incomplete')
    rows=[(index,q['version'],r) for index,q in enumerate(log.parts) for r in q['reports'] if r[0]<CUT]
    frequencies=sorted(set(r[7] for _,_,r in rows))
    summaries=[]
    for f in frequencies:
        allrows=[x for x in rows if x[2][7]==f]
        speeds=[r[1] for _,_,r in allrows if r[1] is not None]
        summaries.append(dict(memory_mhz=f,reports=len(allrows),with_rate=len(speeds),
               median_tenths=median(speeds) if speeds else None,processes=len({i for i,_,_ in allrows})))
    return dict(total=len(rows),groups=summaries,matches=[compare(rows,s,t) for s,t in
                                           [(False,False),(True,False),(False,True),(True,True)]])
def verify(doc):
    need(doc['schema']=='memory-conditions-1' and doc['changed_settings'] is False,'method')
    early,late=doc['online']
    need(early['state']==late['state'] and early['dv2']==late['dv2'] and
         early['collected'][1]<late['collected'][0],'paired public snapshots')
    info=read(base/'snapshot.json')
    for k in ['dv2','std']:
        need(all(early['state'][k][a]==info[k][a] for a in ['scanned','limit400']),'survey count')
    need(sum(a['n'] for a in early['dv2'].values())==info['dv2']['scanned'] and
         sum(a['limit400'] for a in early['dv2'].values())==info['dv2']['limit400'],'clock groups')
    for v in early['dv2'].values():
        rates=[s for s,n in v['rates'] for _ in range(n)]
        need(histogram(rates)==v['rates'] and len(rates)==v['n'] and median(rates)==v['median_tenths']
             and max(rates)==v['max_tenths'],'rates')
    z=doc['history']
    need(sum(x['reports'] for x in z['groups'])==z['total'],'historical groups')
    for x in z['matches']:
        a=x['cells_twentieths']
        need(a and len(a)==x['groups'] and [sum(z[j] for z in a) for j in (0,1)]==x['reports'] and
             all(0<min(r[:2]) for r in a) and median(v[2] for v in a)/20==x['median_diff_th'],'comparison')
    return doc
def main(args):
    out=base/'memory_profiles.json'
    if args:
        first,second,source=map(Path,args)
        doc=verify(dict(schema='memory-conditions-1',online=[market(first),market(second)],
                 history=historical(prl_review.Log(read(source))),changed_settings=False))
        if out.exists():need(encode(read(out))==encode(doc),'observations changed')
        else:save(out,doc,False)
    d=verify(read(out))
    print([(v['n'],v['limit400'],v['common_strata']) for v in d['online'][0]['dv2'].values()])
    print(d['history']['total'],[(v['groups'],v['reports'],v['median_diff_th']) for v in d['history']['matches']])
if __name__=='__main__':main(sys.argv[1:])
