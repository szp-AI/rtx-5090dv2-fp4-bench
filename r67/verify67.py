"""Independent replay of the predeclared test and the post hoc threshold."""
from pathlib import Path
from statistics import median
import json,gzip,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import check67 as ck
from design67 import HOME,encoded,digest,need,pin,LABELS

def checkseal():
    files=set()
    for line in (HOME/'SHA256SUMS').read_text('ascii').splitlines():
        sha,f=line.split('  ')
        need(f==Path(f).name and f not in files,'path')
        pin(HOME/f,sha);files.add(f)
    need(files=={p.name for p in HOME.iterdir() if p.is_file()}-{'SHA256SUMS'},'missing file')
def span(series):
    if not series:return None
    return [len(series),min(series),int(median(series)*2),max(series),sum(series)]
def split(d):
    label=127000000
    probes=[];data=[]
    for j,r in enumerate(d['rows']):
        pre=post=flag=elapsed=retry=0
        for poll in d['samples']:
            if poll['start_ns']<r['include_start'] or poll['sample_ns']>r['checked_ns']:continue
            pre+=poll['sample_ns']<=r['begin_ns']
            post+=poll['start_ns']>=r['end_ns']
            flag+=bool(poll['flags']&4)
            elapsed+=poll['sample_ns']-poll['start_ns']
            retry+=bool(poll['retry_bad'])
        probes.append([pre+post,flag])
        if j>=8:
            data.append(dict(r,pre=pre,post=post,cap=flag,poll=pre+post,elapsed=elapsed,retry=retry,
                prev=probes[j-1],idle=r['begin_ns']-d['rows'][j-1]['end_ns']))
    need(sum(x[0] for x in probes)==len(d['samples'])-15,'placement')
    def pop(items):
        stats=dict(n=len(items),forward=sum(not t['side'] for t in items),
            input=[sum(q['index']==k for q in items) for k in range(2,8)],
            long_event=sum(t['event_ns']>label for t in items),long_wall=sum(t['wall_ns']>label for t in items),
            disagree=sum((t['event_ns']>label)!=(t['wall_ns']>label) for t in items),
            preceded_poll=sum(bool(t['prev'][0]) for t in items),preceding_cap=sum(t['prev'][1] for t in items))
        for k in ('wall','event','idle'):
            stats[k]=span([r[k+('_ns' if k!='idle' else '')] for r in items])
        for src,out in zip('pre post poll cap elapsed retry'.split(),'pre post reads cap poll_ns retry'.split()):
            stats[out]=sum(q[src] for q in items)
        return stats
    arms={};strata={}
    for t in LABELS:
        subset=[q for q in data if q['tag']==t]
        arms[t]=pop(subset)
        strata[t]=[pop([q for q in subset if sum(q['prev'])==k]) for k in (0,1,2)]
    groups=[{},{}];parts=[[],[]];contrasts=[]
    for x in data:
        if x['tag'] in ('grid','single'):
            key=(x['side'],x['pos']//4)
            pair=groups[int(x['tag']=='single')]
            need(key not in pair,'duplicate quartet')
            pair[key]=x
    need(len(groups[0])==len(groups[1])==48,'pairing')
    for key,x in groups[0].items():
        y=groups[1][key]
        need(x['index']==y['index'],'same inputs')
        parts[int(x['wall_ns']>label)].append((x,y))
    for group in parts:
        contrasts.append(dict(grid=pop([x for x,y in group]),
            paired_wall=span([x['wall_ns']-y['wall_ns'] for x,y in group]),
            paired_event=span([x['event_ns']-y['event_ns'] for x,y in group])))
    diff=[];peaks=[]
    for k in ('wall_ns','event_ns'):
        means=-(-sum(x[k] for x,y in parts[0])//len(parts[0]))
        diff.append(sum(x[k]-means for x,y in parts[1]))
        peaks.append(max(x[k] for x in data if x['tag']!='grid'))
    return dict(post_hoc=True,affects_decision=False,threshold_ns=label,arms=arms,preceding_strata=strata,
        contrasts=contrasts,grid_reduction_ns=diff,max_other=peaks,power_bits=sum(x['cap']>0 for x in data),
        observed_retry_indices=[r[0] for r in d['rechecks']])
def main():
    checkseal()
    blob=(HOME/'capture67.json.gz').read_bytes();raw=gzip.decompress(blob)
    d=json.loads(raw);need(encoded(d)==raw,'encoding')
    out=ck.review(d);out['capture']=digest(blob)
    need(encoded(out)==(HOME/'analysis67.json').read_bytes().strip(),'timing or comparison')
    additional=split(d);additional['sha256']=digest(blob)
    need(encoded(additional)==encoded(json.loads((HOME/'split67.json').read_bytes())),'post hoc comparison')
    need(out['timing_eligible'] and out['duration_verdict'] is None and out['nominated']==[],'scope')
    print('R67',out['launches'],out['words'],additional['arms']['grid']['long_wall'])
if __name__=='__main__':main()
