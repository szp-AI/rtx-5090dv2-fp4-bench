"""First observed exits within the earlier R75 endpoint brackets. No device API."""
from pathlib import Path
from collections import Counter,defaultdict
import sys,gzip
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
import marker_order as marks
from stream_protocol import need,read,encode
FILE=ROOT/'front_cycles.json.gz'
S=10**6
TAGS=('t2','t4','b2','b4')
def unite(items):
    # Alternating lower and upper endpoints.
    return [min(v) if j%2==0 else max(v) for j,v in enumerate(zip(*items,strict=True))]
def bounds(pts):
    need(pts,'nonempty SM')
    last=min(v[3]for v in pts)
    x=[]
    for a,b,c,d,e,f,g,h in pts:
        need(0<=a<=b<c<=d and 0<=e<=f<g<=h and not((a|b|c|d)&31),'ordered brackets')
        if c<=last:
            x.append([c-b,d-a,g-f,h-e,(g-f)*S//(d-a),-(-(h-e)*S//(c-b))])
    return len(x),unite(x),last
def single(r):
    tag=r['tag'];w=r['warps']
    need(tag in TAGS and w==int(tag[1]) and r['phase']=='measure' and
        r['mode']==(2 if tag[0]=='t'else 3),'test type')
    labels,points=marks.records(r['markers'],w)
    warps=defaultdict(list);cta=defaultdict(list)
    first=min(v[2] for v in points)
    for i,sm in enumerate(labels):
        block=points[w*i:w*i+w]
        need(len(block)==w and min(v[4]for v in block)==0,'block local origin')
        warps[sm].extend(block)
        cta[sm].append((min(v[2]for v in block),max(v[3]for v in block)))
        need(all(v[1]<first for v in block)or all(v[0]>first for v in block),'initial cohort')
    fixed=[];last=[];candidates=0;early=[];late=[];rank=[]
    for k,pts in warps.items():
        before=[v[1]for v in pts if v[1]<first];after=[v[0]for v in pts if v[0]>first]
        need(len(before)==12 and len(before)+len(after)==len(pts),'12 initially observed warps')
        count,summary,t=bounds(pts);last.append(t);fixed.append(summary);candidates+=count
        need(all(v[1]<first for v in pts if v[2]<=t),'all candidates from initial cohort')
        early.append(max(before));late.append(min(after))
        if len(pts)==48 and tag=='t2':
            lo,hi=zip(*cta[k])
            rank.append([v for pair in zip(sorted(lo),sorted(hi))for v in pair])
    normal=sum(len(pts)==48 for pts in warps.values())
    need(len(warps)==170 and ((r['wall_ns']>127000000)==(normal<170)),'group')
    return dict(index=r['index'],normal=normal,wall=r['wall_ns'],candidate=candidates,range=unite(fixed),
             entry=max(early),following=min(late),first=first,last=max(last),
             ranks=unite(rank) if tag=='t2' and normal in (166,170)else [])
def hinges(ref,y):
    # k-th exit bounds, k = 2, 6, 24. Test non-negative uniform scale
    # and an unrestricted intercept. No cross-run SM matching.
    x=unite(ref)
    u=y[10]-y[3];v=x[11]-x[2]
    m=y[47]-y[10];n=x[46]-x[11]
    need(min(u,v,m,n)>0,'rank separation')
    # If each input endpoint can shift in either direction, the smallest
    # slope and largest slope meet when (u-2d)/(v+2d)=(m+2d)/(n-2d).
    return [u,v,m,n,(u*n-m*v)//(2*(u+v+m+n))]
def assess(groups):
    for tag,series in groups.items():
        need(len(series)==48 and Counter(r['index']for r in series)==Counter({j:8 for j in range(2,8)}),'inputs')
        for r in series:
            need(0<=r['entry']<r['first']<r['following'] and r['first']<=r['last'] and
                 r['candidate']>=170 and len(r['range'])==6,'front')
            need(r['range'][0]>=r['first']-r['entry'],'time lower')
            for data in [r['range'],r['ranks']]:
                need(all(0<a<=b for a,b in zip(data[::2],data[1::2],strict=True)),'bound')
            conditions=tag=='t2' and r['normal']in (166,170)
            need(len(r['ranks'])==(48 if conditions else 0),'front order')
            need(all(v==sorted(v)for v in [r['ranks'][::2],r['ranks'][1::2]]),'order envelope')
    allrows=sum(groups.values(),[])
    x=groups['t2']
    selected,=[t for t in x if t['wall']==139817500]
    controls=[t for t in x if t is not selected]
    same=[t for t in controls if t['index']==selected['index']]
    balanced=[t for t in same if t['normal']==170]
    need(len(same)==7 and len(balanced)==6 and selected['normal']==166 and selected['index']==3,'old exception')
    def roll(rows):
        return dict(batches=len(rows),candidates=sum(r['candidate']for r in rows),
             range=unite([r['range']for r in rows]),first=min(r['first']for r in rows),
             last=max(r['last']for r in rows),entry=max(r['entry']for r in rows),following=min(r['following']for r in rows))
    rest=roll([t for t in allrows if t is not selected])
    need(selected['first']>rest['last'],'earliest extreme')
    cases=[];profiles=[t['ranks']for t in balanced]
    for k in range(2,8):
        ss=[t['ranks']for t in x if t['index']==k and t['normal']==170]
        gaps=[hinges(ss[:i]+ss[i+1:],y) for i,y in enumerate(ss)]
        cases.append([k,len(ss),sum(u*n>v*m for u,v,m,n,_ in gaps)])
    v=hinges(profiles,selected['ranks'])
    return dict(example=roll([selected]),matched=roll(same),balanced=roll(balanced),other=roll(controls),
                rest=rest,early=roll(allrows),old=unite(profiles),slow=selected['ranks'],inequality=v,leave=cases)
def generate(folder):
    doc,meta=marks.source.extract(Path(folder))
    need(meta['source']==marks.source.SOURCE and len(doc['rows'])==600 and doc['complete'],'source')
    data={t:[]for t in TAGS}
    for r in doc['rows'][24:]:
        if r['tag'] in TAGS:data[r['tag']].append(single(r))
    for seq in data.values():seq.sort(key=lambda r:(r['index'],r['wall']))
    return dict(format='r75-front-1',source=meta['source'],groups=data,result=assess(data),new_runs=0,qualified=None)
def verify(q):
    need(q['format']=='r75-front-1' and q['new_runs']==0 and q['qualified']is None and
         q['source']==marks.source.SOURCE and set(q['groups'])==set(TAGS),'origin')
    r=assess(q['groups']);need(r==q['result'],'raw brackets')
    need(r['example']['range'][:4]==[26703392,27098944,77111238,78354698] and
        r['other']['range'][:4]==[19473024,20312224,56327764,58631985],'elapsed cycles')
    need(r['inequality']==[23921888,23581440,78541760,78338464,53517] and
         sum(z[2]for z in r['leave'])==3 and sum(z[1]for z in r['leave'])==40,'fit and controls')
    need(r['slow'][-2:]==read(ROOT/'placement_tail.json')['exceptions'][0]['normal'][1:],'last mark')
    return r
if __name__=='__main__':
    q=generate(sys.argv[1]) if len(sys.argv)>1 else read(FILE)
    r=verify(q)
    if '--write'in sys.argv:
        with FILE.open('xb')as f:f.write(gzip.compress(encode(q),mtime=0))
    need(read(FILE)==q,'published data')
    print('192 batches, 32640 SM groups.',r['early'],r['leave'])
