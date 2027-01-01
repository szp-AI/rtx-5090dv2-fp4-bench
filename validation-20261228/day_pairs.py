"""Keep three distinct daily comparisons separate. Numeric journal only."""
from pathlib import Path
from bisect import bisect_right
import sys,json
HERE=Path(__file__).resolve().parent
PUBLIC=HERE if (HERE/'day_replacement.json').is_file() else HERE.parent/'public'
sys.path[:0]=[str(HERE),str(PUBLIC),str(PUBLIC.parent)]
from stream_protocol import read,need,encode
import transition224 as t
DAY=86400
R94={"windows":{"head":[30687,924,2,0,0],"resumed":[86400,2654,6,0,1],"shared":[55713,1730,4,0,1],"tail":[30687,1007,7,0,4],"updated":[86400,2737,11,0,5]},"hours":[[[3600,97,1],[3600,121,0]],[[3600,107,1],[3600,115,0]],[[3600,101,0],[3600,114,0]],[[3600,104,0],[3600,125,1]],[[3600,132,0],[3600,124,1]],[[3600,109,0],[3600,138,1]],[[3600,104,0],[3600,105,0]],[[3600,111,0],[3600,117,4]],[[1887,59,0],[1887,48,0]]]}
def totals(original,tail):
    # Starting at the left boundary of a bin, lose older receipts and gain newer ones.
    regular=original[1];stale=original[1]+original[2]
    best=cap=regular;allcap=stale
    for old,new in tail:
        need(old[0]==new[0]>1,'bin')
        cap=max(cap,regular+new[1]);allcap=max(allcap,stale+new[1]+new[2])
        regular+=new[1]-old[1];stale+=new[1]+new[2]-old[1]-old[2]
        best=max(best,regular)
    return [best,cap,allcap]
def calculate(base):
    f=base/'after224/closed'
    first,earlier,ref=t.origins(base)
    plan=read(f/'plan.json');raw=read(f/'mining.json.gz')
    log=t.rb.validate_prior(earlier,raw,ref,first)
    v=plan['epoch'];h=plan['until']-DAY
    prev=[x for x in raw['parts']if x['jobs']and x['last']==v-ref]
    need(len(prev)==1 and prev[0]['version']=='2.23.0','preceding process')
    boot=prev[0]['first']+ref
    need(first<boot<v<h<v+DAY,'anchors')
    receipts=sorted(e[0]+ref for s in log.supported for e in s['outcomes'])
    def number(a,b):return bisect_right(receipts,b)-bisect_right(receipts,a)
    def row(a,b):
        z=t.metrics(log,a-ref,b-ref)
        need(z['confirmed']==number(a,b)==z['accepted'] and not z['invalid'],'journal')
        return [z[k]for k in ('seconds','confirmed','stale','invalid','errors')]
    def pair(x,y):
        left=row(x,x+DAY);right=row(y,y+DAY)
        a=row(x,y);b=row(y,x+DAY);c=row(x+DAY,y+DAY);u=row(x,y+DAY)
        for r,s,w in ((a,b,left),(b,c,right),(left,c,u),(a,right,u)):
            need([i+j for i,j in zip(r,s)]==w,'partition')
        slots=[[row(k,min(k+3600,y))[:3],row(k+DAY,min(k+3600,y)+DAY)[:3]]for k in range(x,y,3600)]
        peak=totals(left,slots)
        bins=[number(k,k+DAY)for k in range(x,y+1)]
        need(bins[0]==left[1] and bins[-1]==right[1] and peak[0]<=max(bins)<=peak[1]<=peak[2],'bound')
        days=dict(resumed=left,updated=right,head=a,tail=c,shared=b)
        if x==boot:need(dict(windows=days,hours=slots)==R94,'R94 windows and hourly bins')
        return dict(windows=days,union=u,delta=right[1]-left[1],possible_starts=len(bins),
             lowest=min(bins),highest=max(bins),at_peak=bins.count(max(bins)),passes=sum(v>=3837 for v in bins),
             bin_limits=peak)
    result=[pair(first,v),pair(boot,v),pair(v,h)]
    x,y,z=result
    need(x['windows']['updated']==y['windows']['updated']==z['windows']['resumed'],'one common day')
    closed=read(f/'check.json')
    for k,m in [('overlap',z['windows']['shared']),('combined',z['union'])]:
        need(m==[closed[k][s] for s in ('seconds','confirmed','stale','invalid','errors')],'earlier local replay')
    prior=read(PUBLIC/'day_replacement.json')['rows']
    for i,k in enumerate(('recovery','version','last')):
        data=prior[k]
        need([data['confirmed'],data['stale'],data['invalid']]==
             [x['windows']['resumed'],y['windows']['updated'],z['windows']['updated']][i][1:4],'published anchors')
    return dict(schema='comparison-index-1',work=2**53,threshold=3837,pool=None,offset_difference=boot-first,comparisons=result)
if __name__=='__main__':
    d=calculate(Path(sys.argv[1]))
    for a in d['comparisons']:print(a['windows']['shared'],a['delta'],a['highest'],a['bin_limits'])
    dest=HERE/'day_pairs.json'
    if sys.argv[2:]==['--write']:
        with dest.open('xb')as f:f.write(encode(d)+b'\n')
    need(dest.read_bytes()==encode(d)+b'\n','public replay')
