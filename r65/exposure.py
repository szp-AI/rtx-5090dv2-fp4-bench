"""Post-measurement audit of sampling locations. Uses whole observed batches only."""
from pathlib import Path
from collections import Counter
import sys,json,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
from design import TAGS,need,OPS,enc,digest
import analyse
def mark(d):
    rows=d['rows'];m=d['samples'];v=[]
    for j,r in enumerate(rows):
        k=13+2*j
        region=d['checkpoints'][k:k+2]
        before,after=[s for _,s in region]
        seen=[t for t in (before,after) if t>=0]
        hits=[m[t] for t in seen]
        total=sum(s['sample_ns']-s['start_ns'] for s in hits)
        need(all(r['include_start']<=s['start_ns']<=s['sample_ns']<=r['checked_ns'] and
                 (s['sample_ns']<=r['begin_ns'] or s['start_ns']>=r['end_ns']) for s in hits),'clock region')
        v.append(dict(data=r,previous_gap_ns=r['begin_ns']-rows[j-1]['end_ns'] if j else None,
            before=int(before>=0),after=int(after>=0),poll_ns=total,
            capped=sum(int(bool(s['flags']&4)) for s in hits),reads=len(hits)))
    need(sum(x['reads'] for x in v)==len(m)-15,'all primary samples')
    return v
def subtotal(data):
    need(data,'no data')
    count=len(data)
    n=sum(v['reads'] for v in data)
    poll=sum(v['poll_ns'] for v in data)
    wall=sum(v['data']['wall_ns'] for v in data)
    event=sum(v['data']['event_ns'] for v in data)
    whole=sum(v['data']['checked_ns']-v['data']['include_start'] for v in data)
    need(0<wall+poll<whole,'partition')
    return dict(count=count,reads=n,capped=sum(v['capped'] for v in data),
             pre=sum(v['before'] for v in data),post=sum(v['after'] for v in data),
             host_ns=whole,wall_ns=wall,poll_ns=poll,other_ns=whole-poll-wall,
             full_TOPS=OPS*count/(1000*whole),wall_TOPS=OPS*count/(1000*wall),event_TOPS=OPS*count/(1000*event),
             prior_gap_ns=sum(v['previous_gap_ns'] for v in data))
def stratify(d):
    out=analyse.review_run(d)
    need(out['timing_usable'],'timing review')
    data=mark(d)
    items=[v for v in data if v['data']['phase']=='plain']
    need(len(items)==96,'unprofiled sample')
    groups=[items[k:k+4] for k in range(0,len(items),4)]
    off=[]
    for g in groups:
        need(set(x['data']['tag'] for x in g)==set(TAGS) and len({x['data']['index'] for x in g})==1,'quartet')
        if not any(x['reads'] for x in g):off.extend(g)
    def per_tag(v):
        return {t:subtotal([x for x in v if x['data']['tag']==t]) for t in TAGS} if v else None
    flagged=[s for s in d['samples'][13:-2] if s['flags']&4]
    return dict(plain=per_tag(items),all_unpolled_quartets=per_tag(off),
        quartet_inputs=[x['data']['index'] for x in off[::4]],
        quartet_slots=[x['data']['slot']//4 for x in off[::4]],total_quartets=len(groups),
        primary=sum(v['reads'] for v in data),before=sum(v['before'] for v in data),
        after=sum(v['after'] for v in data),software_flag=len(flagged),
        flagged_below_400=sum(s['W']<400 for s in flagged),outside_kernel_timing=True,
        diagnostic_only=True,selection='post hoc',causal_claim=False)
def run(file):
    raw=file.read_bytes()
    out=stratify(json.loads(gzip.decompress(raw)))
    out['source_sha256']=digest(raw)
    return out
if __name__=='__main__':
    need(len(sys.argv)==2,'one gzipped R65 capture')
    print(enc(run(Path(sys.argv[1]))).decode('ascii'))
