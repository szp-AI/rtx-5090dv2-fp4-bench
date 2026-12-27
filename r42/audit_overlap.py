"""Replay the anonymized timing evidence against the R38 summaries. Standard library only."""
import json,gzip,hashlib,statistics,re,sys
from pathlib import Path
from collections import Counter
root=Path(__file__).resolve().parent
old=root.parent/'r38'/'DV2-Frontier'
def check(v,why):
    if not v:raise ValueError(why)
def load(f):return json.loads(gzip.decompress(f.read_bytes()))
def sig(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def check_files():
    seen=set()
    for line in (root/'SHA256SUMS').read_text('ascii').splitlines():
        h,f=line.split('  ')
        check(re.fullmatch('[-A-Za-z0-9._]+',f) and f not in seen and sig(root/f)==h,'file '+f)
        seen.add(f)
    check({'locality_audit.py','audit_overlap.py','test_overlap.py','offsets.json.gz'}<=seen,'coverage')
def old_data():
    manifest={name:h for h,name in [s.split('  ') for s in (old.parent/'SHA256SUMS').read_text('ascii').splitlines()]}
    name='partition01.json.gz'
    check(sig(old/name)==manifest['DV2-Frontier/'+name],'R38 record')
    return load(old/name)
def replay(x,d):
    refs={(a['kind'],a['seed'],a['requested'],a['phase']):a for a in d['runs']}
    ids={(a,b,c) for a in ['int8','fp4'] for b in [748731,297208] for c in (1,2,4,8)}
    check(len(refs)==64 and d['complete'] is True and len(x['detail'])==len(x['controls'])==16,'schedule')
    points={};controls={}
    for r in x['controls']:
        key=r['kind'],r['seed'],r['blocks']
        check(key in ids and key not in controls,'control')
        controls[key]=r
        for phase in ['observed','forward','reverse']:
            z=refs[(*key,phase)]
            check(z['placement']==dict(moved=0,sms=170,coincident=170,eligible=True),'placement')
            check((r['ops'],r['gold'],r[phase])==(z['ops'],z['output'],z['wall_ns']),'same work')
    for r in x['detail']:
        key=r['kind'],r['seed'],r['blocks']
        check(key in ids and key not in points,'detail')
        points[key]=r
        ref=refs[(*key,'observed')]['overlap']
        med=r['median_ns'];n=r['valid'];p=key[2]
        check((med,r['anchors'],n)==(ref['median_ns'],ref['all_anchors'],ref['comparable']),'denominator')
        cut=max(150000,3*med)
        check(r['cut_ns']==cut and r['total_duration_ns']>=cut*n and n>0,'duration')
        keys=set(ref)-{'median_ns','all_anchors','comparable'}
        check(set(r['counts'])==keys,'comparison groups')
        for name in keys:
            a=r['counts'][name]
            check(all(type(v) is int and v>=0 for v in a.values()),'counts')
            check(all(a[k]==v for k,v in ref[name].items()) and a['same_long_ns']<=r['total_duration_ns'],'R38 totals')
            check(a['margin_two']<=a['margin_one']<=a['margin_half']<=a['at_least_one']<=n and
                a['middle']<=a['at_least_one'],'support')
        details=r['witnesses']
        check(details==sorted(details),'canonical order')
        dist=[];metrics=Counter()
        for length,shared,hits in details:
            check(type(length) is type(shared) is int and length>=cut and 0<=shared<=length and hits,'anchor')
            last=0
            for left,duration,right in hits:
                check(all(type(v) is int for v in (left,duration,right)) and 0<=last<=left and
                    0<2*duration<=3*med and right>=0 and left+duration+right==length,'relative interval')
                last=left+duration
                dist.append(min(left,right))
            check(sum(b for a,b,c in hits)<=length-shared,'long overlap')
            metrics['at_least_one']+=1;metrics['at_least_two']+=len(hits)>=2
            metrics['completed']+=len(hits)
            margin=max(min(a,c) for a,b,c in hits)
            metrics['middle']+=4*margin>=length
            metrics['margin_half']+=2*margin>=med
            metrics['margin_one']+=margin>=med
            metrics['margin_two']+=margin>=2*med
        check(r['max_margin']==max(dist,default=None),'distance')
        if p==1:check(not details,'other CTA absent')
        else:
            other=r['counts']['other_cta_same_sm']
            check(all(metrics[k]==v for k,v in other.items() if k!='same_long_ns'),'geometry')
            u=sum(a[0] for a in details);v=sum(a[1] for a in details)
            check(0<=other['same_long_ns']-v<=r['total_duration_ns']-u,'residual coverage')
        allp=r['all_peers']
        if p==2:
            check(all(type(z) is int and z>=0 for z in allp.values()),'peer counts')
            check(0<=allp['all']<=allp['any']<=allp['n']<=n and
               allp['any_margin_one']<=allp['any_margin_half']<=allp['any'] and
               allp['any_middle']<=allp['any'] and allp['any_two']<=allp['any'],'peer bounds')
            check(allp['all']<=len(details)<=allp['any']+n-allp['n'],'common domain')
        else:check(not allp,'scope')
    check(ids==set(points)==set(controls),'missing data')
    ans={}
    for kind in ['int8','fp4']:
        rows=[r for k,r in points.items() if k[0]==kind and k[2]==2]
        totals=lambda name:sum((Counter(r['counts'][name]) for r in rows),Counter())
        more={k:sum(r['all_peers'][k] for r in rows) for k in rows[0]['all_peers']}
        hits=[(d,c,a,b,z) for r in rows for d,c,h in r['witnesses'] for a,b,z in h]
        ranges=[min(a,z) for d,c,a,b,z in hits]
        delays=[controls[(kind,r['seed'],2)] for r in rows]
        m=totals('other_cta_same_sm')
        t=dict(anchors=sum(r['anchors'] for r in rows),valid=sum(r['valid'] for r in rows),
          hits=len(hits),multiple=m['at_least_two'],within=totals('within_cta')['at_least_one'],
          half=m['margin_half'],one=m['margin_one'],middle=m['middle'],control=totals('different_sm')['at_least_one'],
          all_peers=more,overlap_fraction=m['same_long_ns']/sum(r['total_duration_ns'] for r in rows),
          duration_change_percent=100*(2*sum(r['observed'] for r in delays)/sum(r['forward']+r['reverse'] for r in delays)-1))
        if hits:
            t.update(near_start=sum(a<z for d,c,a,b,z in hits),near_end=sum(z<a for d,c,a,b,z in hits),
                median_edge_ns=statistics.median(ranges),maximum_edge_ns=max(ranges),
                median_length_ns=statistics.median(d for d,*_ in hits),
                median_completed_ns=statistics.median(b for d,c,a,b,z in hits),
                max_edge_ratio=max(min(a,z)/d for d,c,a,b,z in hits),
                hit_weighted_long_overlap=sum(c for d,c,*_ in hits)/sum(d for d,c,*_ in hits))
        ans[kind]=t
    return ans
if __name__=='__main__':
    check_files()
    print(json.dumps(replay(load(root/'offsets.json.gz'),old_data()),indent=2))
