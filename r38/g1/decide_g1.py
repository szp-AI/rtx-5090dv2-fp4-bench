"""Re-derive decisions from the original gzip files, with rational arithmetic."""
from fractions import Fraction as F
from k780_audit36 import audit,read,check,D,OPS,Q,measure
from observed_run import sha
import sys,json
def main():
    root=D/(sys.argv[1] if len(sys.argv)>1 else 'raw')
    full='--full' in sys.argv
    z=audit(root,rebuild=full)
    check(z.get('status')!='capture_incomplete','incomplete capture')
    d=read(root/'q.json.gz')
    w=json.loads(root.with_suffix('.watch.json').read_bytes())
    check(w['completed'] and not w['fault'] and max(x[1] for x in w['samples'])==0 and any(x[-1] for x in w['samples']),'observer')
    check(set(d['images'])==set(Q) and len({d['images'][t]['cubin_sha256'] for t in Q})==3,'images')
    first=read(D/'attempt1'/'q.json.gz')
    check(not set(d['plan']['seeds']) & set(first['plan']['seeds']),'independent samples')
    rows=[]
    for duration in ['short','steady']:
        for side in [0,1]:
            items=([v for v in d['rows'] if v['side']==side] if duration=='short' else
                   [read(root/f'long_{side}_{tag}.json.gz') for tag in Q])
            for timer in ['wall_ns','event_ns']:
                rates={}
                for tag in Q:
                    measurements=[x for x in items if x['tag']==tag]
                    check(len(measurements)==(12 if duration=='short' else 1),'measurement count')
                    rates[tag]=F(OPS*sum(v['launches'] for v in measurements),1000*sum(v[timer] for v in measurements))
                ratio=rates['q5']/rates['q0']
                rows.append(dict(period=duration,side=side,timer=timer,TOPS={k:float(v) for k,v in rates.items()},
                           ratio=float(ratio),relative=ratio>F(25561,25000),
                           abs_2=[t for t in Q if rates[t]>F('2311.78')],
                           abs_4=[t for t in Q if rates[t]>F('2311.7824')]))
    ok=all(x['power']['consistent'] and abs(x['power']['endpoint_W']/x['power']['trailing_W']-1)<=0.05 for x in z['windows'])
    negative=all(not r['relative'] and not r['abs_2'] and not r['abs_4'] for r in rows)
    result=dict(native=z['assessed'],all_below=negative,power_both_agree=ok,words=z['words'],errors=z['word_errors'],
                trials=rows,telemetry_samples=len(w['samples']),new_mixed_max=max(x[3] for x in w['samples']),
                compute_only_competitors_max=max(x[1] for x in w['samples']),source_hashes=z['raw_sha256'],observer_sha=sha(root.with_suffix('.watch.json')),
                rebuilt=full)
    if full:
        (D/(root.name+'.audit.json')).write_text(json.dumps(z,indent=2),encoding='utf8')
        (D/(root.name+'.decision.json')).write_text(json.dumps(result,indent=2),encoding='utf8')
    print('native',z['assessed'],'below all lines',negative,'power',ok,'checked words',z['words'],'errors',z['word_errors'],'rebuilt',full)
    print('continuous',[(t,round(z['continuous'][t]['wall_TOPS'],3)) for t in Q])
    print('observer',len(w['samples']),result['new_mixed_max'])
    for x in z['windows']:
        print(x['tag'],x['side'],round(x['wall_TOPS'],3),round(x['event_TOPS'],3),round(x['power']['integral_W'],2),x['power']['consistent'])
    if not (negative and ok and z['assessed']=='stop_implementation'):raise SystemExit(4)
if __name__=='__main__': main()
