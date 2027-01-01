"""Verify published arithmetic or reconstruct the full comparison locally."""
from pathlib import Path
import sys,json,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
from project94 import HERE,need,enc,sha,integer,count_target,DAY,CUT,END,SPAN,WARM
from split94 import decompose,rate,exact,shift,fields
from meter94 import paired
def aggregate(q):return dict(decompose(q),instruments=paired(q))
def checkrow(w):
    fields(w,'span counts firm required micro_THS gap unpaired display latency')
    n=w['span'];k=w['firm'];a=w['counts'];s=w['display'];l=w['latency']
    need(all(integer(v) and v>=0 for v in (n,k,*a,w['gap'],w['unpaired'])) and
         n>0 and len(a)==4 and k<=a[0] and rate(k,n)==w['micro_THS'] and
         count_target(n)==w['required'],'counts')
    need(n==s['seconds']+w['gap']+w['unpaired'] and s['seconds']>=0,'duration')
    need(len(s['weighted'])==6 and len(s['ranges'])==(6 if s['seconds'] else 0),'display')
    for i,value in enumerate(s['weighted']):
        lo,hi=s['ranges'][i] if s['seconds'] else (0,0)
        need(0<=lo*s['seconds']<=value<=hi*s['seconds'],'mean')
    need(integer(l['n']) and l['n']==a[0] and integer(l['total']) and
         ((not l['n'] and not l['p50_p95_max_ms'] and not l['total']) or
         (l['n']>0 and len(l['p50_p95_max_ms'])==3 and all(integer(x) and x>=0 for x in l['p50_p95_max_ms']) and sorted(l['p50_p95_max_ms'])==l['p50_p95_max_ms'] and
          l['p50_p95_max_ms'][2]*l['n']>=l['total']>=l['p50_p95_max_ms'][2])),'latency')
def equals(w,lst):
    for k in ['span','firm','gap','unpaired']:need(w[k]==sum(x[k] for x in lst),'sum '+k)
    for i in range(4):need(w['counts'][i]==sum(x['counts'][i] for x in lst),'responses')
    for j in range(6):need(w['display']['weighted'][j]==sum(x['display']['weighted'][j] for x in lst),'display sum')
    for k in ['n','total']:need(w['latency'][k]==sum(x['latency'][k] for x in lst),'latency sum')
def summary(r):
    need(r['end_s']==END and r['seconds_per_day']==DAY and r['shared_s']==DAY-CUT,'window lengths')
    need(r['independent_settlement'] is None and r['proof_of_improvement'] is False and
         r['manual_frequency_intervention'] is False,'scope')
    w=r['windows'];h=w['head'];t=w['tail'];a=w['resumed'];b=w['updated'];s=w['shared']
    fields(w,'head shared tail resumed updated')
    for k,m in w.items():
        checkrow(m)
        need(r['sensitivity'][k]==shift(m['firm'],m['span']),'sensitivity')
    need(h==r['earlier_matched'] and h['span']==t['span']==CUT and s['span']==DAY-CUT,'split')
    equals(a,[h,s]);equals(b,[s,t])
    need(a['required']==b['required']==3837 and len(r['hours'])==9,'full days')
    for i,(x,y) in enumerate(r['hours']):
        checkrow(x);checkrow(y)
        need(x['span']==y['span']==min(3600,CUT-3600*i),'matched blocks')
    for k,v in enumerate([h,t]):equals(v,[pair[k] for pair in r['hours']])
    diff=b['firm']-a['firm'];d=r['difference']
    need(diff==d['extra']==t['firm']-h['firm'] and rate(diff,DAY)==d['day_effect_micro_THS']
      and rate(diff,CUT)==d['difference_micro_THS'] and d['conditional']==exact(h['firm'],t['firm']),'delta')
    v=r['paired_display'];sec=v['before']['seconds'];ps=v['memory_pairs']
    need(len(v['delta_sign_s'])==3 and all(integer(x) and x>=0 for x in v['delta_sign_s']) and 0<=sec==v['after']['seconds']==sum(v['delta_sign_s'])==sum(c for a,b,c in ps)
         and sec<=min(h['display']['seconds'],t['display']['seconds']),'intersection')
    need([sum(c*k for k,c in ((row[j],row[2]) for row in ps)) for j in range(2)]==
         [v[k]['weighted'][3] for k in ['before','after']],'memory values')
    inst=r['instruments']
    need(inst['start_s']==WARM and inst['matching_length'] is True and len(inst['arms'])==2
        and inst['continuous_power_day'] is False,'two partial meter intervals')
    for arm in inst['arms']:
        x=arm['production'];checkrow(x);q=arm['power'];z=arm['local']
        need(x['span']==arm['seconds']==SPAN and q['samples']+q['lost']==SPAN+1 and q['limit_mW']==400000,'fixed 4 hours')
        lo,hi=q['elapsed_ns'];e=q['energy_mJ']*10**12
        need(lo>0 and hi>=lo and e>0 and q['monotone_micro_W']==[e//hi,(e+lo-1)//lo],'mean power')
        need(z['read']+z['failed']==z['rows'] and z['read']==sum(z[k] for k in ['unassigned','conflict','same_s','by_finish']),'API totals')
    return r
def calculate(b):
    raw=gzip.decompress(b);q=json.loads(raw);need(raw==enc(q),'projection encoding')
    return summary(dict(aggregate(q),projection_sha256=sha(b)))
def main():
    args=sys.argv[1:];dest=HERE/'aggregate94.json'
    if args and args[0]=='--write':
        need(len(args)==2,'numeric projection')
        doc=calculate(Path(args[1]).read_bytes())
        with dest.open('xb') as f:f.write(enc(doc)+b'\n')
    else:
        doc=summary(json.loads(dest.read_bytes()))
        need(len(doc['projection_sha256'])==64 and all(c in '0123456789abcdef' for c in doc['projection_sha256']),'digest')
        if args:
            need(len(args)==2 and args[0]=='--records','--records numeric projection')
            need(doc==calculate(Path(args[1]).read_bytes()),'projection result')
    w=doc['windows']
    print('Two days',w['resumed']['firm'],w['updated']['firm'],'paired difference',doc['difference']['extra'])
if __name__=='__main__':main()
