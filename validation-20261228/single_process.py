"""Complete PRL days wholly inside one run with reported speeds throughout.
Only publish histograms and extrema. Never publish events or the position of a window.
"""
from pathlib import Path
import sys,json,bisect,argparse
from collections import Counter,defaultdict
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from stream_protocol import read,save,sha,encode,need,number
import prl_review as pr
from window_counts import histogram,stats
import session_extension as ext
DAY=86400
MODES=('reported','no_error')
def pieces(reports,events,strict):
    """Contiguous unions of (left,right] seconds with a valid report at right.
    Exclude the complete second of any ERROR message in the strict variant.
    """
    errors=sorted({x[0] for x in events if x[1] in ('error','closed')}) if strict else []
    runs=[]
    for prev,cur in zip(reports,reports[1:]):
        l=prev[0];u=cur[0]
        if cur[1] is None:continue
        j=bisect.bisect_right(errors,l)
        for t in errors[j:bisect.bisect_right(errors,u)]+[u+1]:
            if t>l+1:
                if runs and l==runs[-1][1]:runs[-1][1]=t-1
                else:runs.append([l,t-1])
            l=t
    return runs
def speed_limits(rows,runs,width):
    # Sliding integral of a step function is affine between report boundaries
    # and copies of those boundaries shifted by width. Check all vertices.
    ts=[x[0] for x in rows]
    sums=[0]
    for p,q in zip(rows,rows[1:]):sums.append(sums[-1]+(q[0]-p[0])*(q[1] or 0))
    def total(t):
        i=bisect.bisect_left(ts,t)
        return sums[i]-(ts[i]-t)*(rows[i][1] or 0)
    for left,right in runs:
        if right-left<width:continue
        start=left+width
        ends={start,right}
        for t in ts:
            if start<t<right:ends.add(t)
            if start<t+width<right:ends.add(t+width)
        for t in ends:yield total(t)-total(t-width)
def distribution(v):
    lo,hi=min(v),max(v)
    return [lo,[v[i] for i in range(lo,hi+1)]]
def scan(parts,width=DAY):
    need(number(width) and width>0,'width')
    by=defaultdict(list)
    for p in parts:
        if p['reports']:by[p['version']].append(p)
    out={}
    for version,ps in by.items():
        out[version]={}
        for mode in MODES:
            confirmed=Counter();all_replies=Counter();speed=[];longest=full=0
            for p in ps:
                events=p['outcomes'];rows=p['reports']
                times=[r[0] for r in events if r[1]=='ok'][:rows[-1][2]]
                all_times=[r[0] for r in events if r[1] in ('ok','stale','invalid')]
                spans=pieces(rows,events,mode=='no_error')
                full+=any(b-a>=width for a,b in spans)
                longest=max(longest,max((b-a for a,b in spans),default=0))
                speed.extend(speed_limits(rows,spans,width))
                for a,b in spans:
                    if b-a<width:continue
                    for timeset,dest in ((times,confirmed),(all_times,all_replies)):
                        low,cells=histogram(timeset,a,b,width)
                        dest.update({low+i:n for i,n in enumerate(cells) if n})
            item=dict(runs=len(ps),eligible=full,longest_s=longest,confirmed=None,all_replies=None,area=None)
            if full:
                item.update(confirmed=distribution(confirmed),all_replies=distribution(all_replies),area=[min(speed),max(speed)])
            out[version][mode]=item
    return out

def derive(original,close):
    need(close['original']==sha(encode(original)),'prior source')
    extension=read(HERE/'session_extension.json')
    need(ext.derive(original,close['tail'])==extension,'same source and extension')
    grouped=scan(original['parts'][:-1]+[close['tail']])
    return dict(schema='single-process-days-1',prior=sha(encode(extension)),versions=grouped,settlement=None,power=None)
def group_hist(f):
    lo,dist=f
    need(number(lo) and dist and all(number(n) for n in dist) and dist[0] and dist[-1],'histogram')
    return Counter({lo+i:k for i,k in enumerate(dist) if k})
def verify(doc):
    joined=read(HERE/'session_extension.json')
    first=read(HERE/'window_counts.json')
    need(doc['schema']=='single-process-days-1' and sha(encode(joined))==doc['prior'] and
         doc['settlement'] is None and doc['power'] is None,'source')
    bags={k:group_hist(first['groups'][k])+group_hist(joined['groups'][k]) for k in ['confirmed','all_replies']}
    need(set(doc['versions'])=={'2.22.7','2.23.0'},'versions')
    values={}
    for ver,cells in doc['versions'].items():
        need(set(cells)==set(MODES),'comparisons')
        ref=cells['reported'];nested=cells['no_error']
        need(ref['runs']==nested['runs'] and ref['eligible']>=nested['eligible'] and
             ref['longest_s']>=nested['longest_s'],'subset size')
        result=values[ver]={}
        for mode in MODES:
            cell=cells[mode]
            need(all(number(cell[k]) for k in ('runs','eligible','longest_s')) and cell['runs']>=cell['eligible']
                 and (cell['eligible']>0)==(cell['longest_s']>=DAY),'session counts')
            info=result[mode]={k:cell[k] for k in ('runs','eligible','longest_s')}
            if not cell['eligible']:
                need(all(cell[k] is None for k in ('area','confirmed','all_replies')),'empty day')
                info.update(windows=0);continue
            low,high=cell['area']
            need(number(low) and number(high) and low<=high<50000*DAY and
                 ref['area'][0]<=low<=high<=ref['area'][1],'integrated display')
            for key in bags:
                q=group_hist(cell[key])
                if mode=='reported':
                    need(q<=bags[key],'shared coverage');bags[key]-=q
                else:need(q<=group_hist(ref[key]),'nested coverage')
            x,y=map(group_hist,[cell['confirmed'],cell['all_replies']])
            total=sum(x.values())
            need(total==sum(y.values()) and total>=cell['longest_s']-DAY+cell['eligible'],'window totals')
            balance=0
            for k in sorted(x.keys()|y.keys()):
                balance+=x[k]-y[k]
                need(balance>=0,'reply counts')
            info.update(windows=total,display_min_th=low/(10*DAY),display_max_th=high/(10*DAY),
                        confirmed=stats(cell['confirmed']),all_replies=stats(cell['all_replies']))
    return values
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--source',nargs=2,type=Path)
    opt=a.parse_args()
    target=HERE/'single_process.json'
    if opt.source:
        doc=derive(*map(read,opt.source))
        verify(doc)
        if not target.exists():save(target,doc,False)
        need(doc==read(target),'saved aggregate')
    print(json.dumps(verify(read(target)),sort_keys=True))
