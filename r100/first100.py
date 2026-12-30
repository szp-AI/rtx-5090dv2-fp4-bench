"""Order-statistic checks on all marked R75 grids. Host side only."""
from pathlib import Path
from collections import Counter
from itertools import groupby
import json,hashlib,sys,gzip
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r75').is_dir() else HERE.parent/'release'
R=ROOT/'r75'
PIN='4796013704d116eb441b8f6b32b885bd5958770a400c1ce4a114e577c9b49821'
DATA='820b8792484156726399c938911d33f6de54924b1c120462461ead4588cc90ad'
TAG=('t2','b2','t4','b4')
def need(c,why):
    if not c:raise ValueError(why)
def sha(b):return hashlib.sha256(b).hexdigest()
def enc(d):return json.dumps(d,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def load():
    seal=(R/'SHA256SUMS').read_bytes()
    need(sha(seal)==PIN,'source')
    for line in seal.decode('ascii').splitlines():
        h,k=line.split('  ')
        need(Path(k).name==k and not (R/k).is_symlink() and sha((R/k).read_bytes())==h,'input '+k)
    sys.path.insert(0,str(R))
    import archive75
    buf=archive75.unpack(json.loads((R/'catalog75.json').read_bytes()))
    need(sha(buf)==DATA,'capture')
    return json.loads(gzip.decompress(buf))
def ordered(r,raw,roles,w):
    need(len(raw)==8160 and w in (2,4) and len(roles)*w==8160 and set(roles)==set(range(170)),'coverage')
    groups=[[] for _ in range(170)]
    for j,t in enumerate(raw):
        need(len(t)==8 and all(type(x) is int and 0<=x<1<<32 for x in t),'record')
        a,b,c,d,u,v,y,z=t
        need(a<=b<c<=d and u<=v<y<=z,'ordered endpoints')
        groups[roles[j//w]].append(t)
    need(min(x[0] for x in raw)==0 and max(x[3] for x in raw)==r['markers']['span_ns'],'origin')
    def born(g):
        first=min(t[3] for t in g)
        return [t for t in g if t[2]<=first]
    candidates=[t for v in groups for t in born(v)]
    def curve(col,op):
        # Bounds on each kth mark for anonymously paired processing units.
        return list(map(op,zip(*(sorted(t[col] for t in g) for g in groups))))
    lower=curve(2,min);upper=curve(3,max)
    width=len(lower)
    need(width>=20 and len(upper)==width and all(x<=y for x,y in zip(lower,upper)),'rank limits')
    return dict(first=[lower[0],upper[0]],cycles=[min(t[6]-t[5] for t in candidates),max(t[7]-t[4] for t in candidates)],
        candidates=len(candidates),start12=curve(1,max)[11],start13=curve(0,min)[12],
        allocation=sorted(map(list,Counter(map(len,groups)).items())),
        exits=[lower,upper],starts=[curve(0,min),curve(1,max)],
        global_exits=[sorted(t[2] for t in raw),sorted(t[3] for t in raw)])
def runbounds(gap):
    need(gap and all(type(t) is int for t in gap),'gaps')
    out=[];a=0
    for valid,block in groupby(gap,key=lambda x:x>0):
        items=list(block);b=a+len(items)
        if valid:
            m=min(items)
            out.append([a+1,b,m,a+1+items.index(m),(m-1)//4])
        a=b
    return out
def contrast(row,peers):
    need(peers,'comparators')
    q={}
    for key in ('exits','starts','global_exits'):
        lo=row[key][0];high=[d[key][1] for d in peers]
        alt=[max(v) for v in zip(*high)]
        gap=[u-v for u,v in zip(lo,alt)]
        q[key]=dict(rank_count=len(gap),positive=runbounds(gap),full_sha256=sha(enc(gap)))
        if key=='exits':
            q[key]['bounds']=[[u,v] for u,v in zip(lo,alt)]
            q[key]['bounds']=q[key]['bounds'][:len(gap)]
    q['count']=len(peers)
    q['cycles_margin']=row['cycles'][0]-max(d['cycles'][1] for d in peers)
    return q
def measure(d,group,n):
    r=d['rows'][n]
    s=r['begin_ns'];e=r['end_ns']
    samples=d['samples'];dual=d['paired_queries']
    need(all(v['limit']==v['enforced']==400 for v in samples),'power limit')
    before=max(t['sample_ns'] for t in samples if t['sample_ns']<=s)
    after=min(t['start_ns'] for t in samples if t['start_ns']>=e)
    return dict(row=n,side=r['side'],position=r['pos'],wall_ns=e-s,event_ns=r['event_ns'],
      first=group['first'],cycles=group['cycles'],candidates=group['candidates'],
      first12_end_ns=group['start12'],thirteenth_start_ns=group['start13'],allocation=group['allocation'],
      power_overlaps=sum(t['sample_ns']>s and t['start_ns']<e for t in samples),
      gpu_query_overlaps=sum(t[5]>s and t[2]<e for t in dual),
      power_separation_ns=[s-before,after-e])
def compute():
    d=load()
    import record75
    rows=d['rows']
    need(d['complete'] and len(rows)==600 and all(t['phase']=='measure' and t['boundaries'] and t['errors']==0
        and t['wall_ns']==t['end_ns']-t['begin_ns'] and t['words']==16711680 for t in rows[24:]),'schedule')
    focus=max(range(24,len(rows)),key=lambda i:rows[i]['wall_ns']);ref=rows[focus]
    need((focus,ref['tag'],ref['index'])==(305,'t2',3),'retrospective selection')
    tab={}
    for i in range(24,len(rows)):
        r=rows[i]
        if r['tag'] not in TAG:continue
        w=r['warps'];roles,raw=record75.decode(r['markers'],w)
        tab[i]=ordered(r,raw,roles,w)
    need(len(tab)==192,'grids')
    matched=[i for i in tab if rows[i]['tag']=='t2' and rows[i]['index']==3]
    need(len(matched)==8,'same input')
    scope={}
    for k in ('same','setting','input','all'):
        ids=[i for i in tab if i!=focus and (k in ('all','input') or rows[i]['tag']=='t2')
             and (k in ('all','setting') or rows[i]['index']==3)]
        scope[k]=contrast(tab[focus],[tab[i] for i in ids])
    selected=[measure(d,tab[i],i) for i in matched]
    plain={}
    for tag in ('u2','s2','t2','b2'):
        cells=[(i,t) for i,t in enumerate(rows) if i>=24 and t['index']==3 and t['tag']==tag]
        need(len(cells)==8 and all(t['warps']==2 for _,t in cells),'related controls')
        plain[tag]=dict(wall_ns=[[i,t['wall_ns']] for i,t in cells],
            slow=sum(t['wall_ns']>127000000 for _,t in cells),event_ns=[t['event_ns'] for _,t in cells])
    return dict(source=DATA,focus=focus,index=3,tag='t2',labelled=len(tab),warps=len(tab)*8160,same=selected,
        controls=plain,scope=scope,causal=False,new_device_result=False,synchronous_counters=False)
if __name__=='__main__':
    args=sys.argv[1:];file=HERE/'early100.json'
    doc=compute();raw=enc(doc)+b'\n'
    if args==['--create']:
        with file.open('xb') as f:f.write(raw)
    else:need(not args,'options')
    need(file.read_bytes()==raw,'replay')
    print('R75 exit brackets',doc['warps'],doc['scope']['same']['global_exits']['positive'][0])
