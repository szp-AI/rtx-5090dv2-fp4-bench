"""Empirical minimum event time, from specified public FP4 observations.
No hardware ceiling is inferred. No samples are spliced into a duration score.
"""
from pathlib import Path
from collections import defaultdict
import json,sys,gzip,hashlib,base64
HERE=Path(__file__).resolve().parent
OPS=70093866270720
WORDS=4177920
GATE=23117824
GOAL=3352
OFFSETS=(0,500,1000,10000,20000,50000)
def need(x,why):
    if not x:raise ValueError(why)
def sha(x):return hashlib.sha256(x).hexdigest()
def pins():
    b=(HERE/'event_sources.json').read_bytes()
    need(sha(b)=='6c792b2a2caae6839a29e799f74b490859a74de7d109756e70fdf81a2e305bd6','pins')
    return {int(k):v for k,v in json.loads(b).items()}
class Archive:
    def __init__(self,root):
        self.root=root
        self.files={};self.used=set()
        for n,digest in pins().items():
            k=f'r{n}/SHA256SUMS'
            raw=(root/k).read_bytes()
            need(sha(raw)==digest,'original release '+str(n))
            self.used.add(k)
            for t in raw.decode('ascii').splitlines():
                h,f=t.split('  ')
                need(Path(f).name==f and (n,f)not in self.files,'name')
                self.files[n,f]=h
    def get(self,n,name):
        k=f'r{n}/{name}'
        raw=(self.root/k).read_bytes()
        self.used.add(k)
        need(sha(raw)==self.files[n,name],'payload '+k)
        return json.loads(gzip.decompress(raw) if name.endswith('.gz')else raw)
    def join(self,n,tag):
        q=self.get(n,f'catalog{n}.json')
        if n==74:q=q[tag]
        b=bytearray()
        for i,t in enumerate(q['parts']):
            name=(f'{tag}{i:02d}'if n==74 else f'part{i:03d}')+'.json.gz'
            need(name==t['name'] and self.files[n,name]==t['stored'],'index')
            v=self.get(n,name)
            if n==74:
                need(v['mode']==tag,'stream')
                j,off,piece,digest,size=v['sequence'],v['offset'],v['bytes'],t['raw'],t['length']
            else:j,off,piece,digest,size=v['i'],v['left'],v['b'],t['sha'],t['size']
            data=base64.b64decode(piece,validate=True)
            need(i==j and off==len(b) and sha(data)==digest and size==len(data),'reassembly')
            b.extend(data)
        need(sha(b)==q.get('capture',q.get('sha')) and len(b)==q['size'],'original file')
        raw=gzip.decompress(b)
        need(sha(raw)==q['logical'],'original content')
        return json.loads(raw)
def device(d):
    need(all(d[k]is True for k in ('complete','final_check','after_release','seen')),'completion')
    need(len(d['samples'])>=15 and all(r['limit']==r['enforced']==400 and 0<r['C']<63 for r in d['samples']),'settings')
def regular(d,width,phases,n):
    device(d)
    times=[];last=0
    for row in d['rows']:
        i,b,e,t=[row[k]for k in ('include_start','begin_ns','end_ns','checked_ns')]
        need(last<=i<b<e<t<d['end_ns'] and row['wall_ns']==e-b,'wall')
        need(row['errors']==0 and row.get('guard',row.get('boundaries')) is True,'answer')
        last=t
        if row['phase']in {'layout','prime','primer','warm'}:continue
        need(row['phase'] in phases and row['words']==width*WORDS and row['index']>0,'work')
        times.append((row['tag'],row['event_ns']))
    need(len(times)==n and set(x['phase']for x in d['rows'])>=set(phases),'trial size')
    return times
def stream(d,n):
    device(d)
    parts=[d['segment']]if 'segment'in d else d['segments']
    out=[];end=0
    for z in parts:
        need(z['errors']==0 and z['guards'] is True and z['words']==len(z['rows'])*WORDS and
             end<z['start_ns']<z['end_ns']<=d['end_ns'],'segment')
        end=z['end_ns']
        if 'run'in z:
            if z['run'][0]=='warm':continue
            need(z['run'][0]=='paired','paired segments')
            key=z['run'][3]
        else:key='q0'
        for v in z['rows']:
            need(len(v)==14 and 0<v[10]<10**9 and abs(sum(v[8:13])-v[13])<=6000,'event order')
            out.append((key,v[10]))
    need(len(out)==n,'stream volume')
    return out
def series(a):
    for i,k in enumerate(['measured','paired','panel12','panel24']):
        d=a.get(64,k+'.json.gz')
        yield '64-'+k,4,regular(d,4,['paired'] if i==1 else ['screen','holdout'],[80,64,180,180][i])
    for r,w,n,phases in [(65,1,576,['plain','profiled']),(67,4,192,['measure']),(69,4,432,['measure']),
                         (71,1,1728,['plain','profiled']),(72,1,588,['score']),(75,4,576,['measure']),
                         (78,1,2304,['plain','profiled'])]:
        name='capture.json.gz'if r==65 else f'capture{r}.json.gz'
        d=a.join(75,'')if r==75 else a.get(r,name)
        yield str(r),w,regular(d,w,phases,n)
    yield '72-series',1,regular(a.get(72,'series72.json.gz'),1,['score'],1764)
    for n,k,c in [(70,'capture70',1536),(73,'first73',2048),(73,'second73',2048)]:
        yield k,1,stream(a.get(n,k+'.json.gz'),c)
    data=a.get(66,'summary.json');stats=a.get(66,'steady.json')
    times=[r[3]for i in range(8)for r in a.get(66,f'bands{i:02d}.json.gz')]
    rec=data['receipts'];mon=data['monitor']
    need(data['mode']=='duration' and rec['checked_words']==len(times)*WORDS and rec['controls_separate'] is True
         and mon['guards_observed'] is True and mon['reported_limit_W']==400 and 0<mon['peak_C']<63 and
         len(times)==57568==stats['complete']==rec['matched_shot_pairs']==rec['unique_outputs'] and
         rec['matched_batches']*16==len(times) and sum(times)==stats['event_ns'],'immediate')
    yield '66',1,[('q0',t)for t in times]
    for tag,n in [('pilot',2048),('duration',58944)]:
        d=a.join(74,tag)
        note=a.get(74,'analysis74.json')[tag]
        values=stream(d,n)
        need(d['mode']==tag and note['ready'] and sum(v for k,v in values)==note['event_ns'],'R74')
        yield '74-'+tag,1,values
def caps(w):
    need(type(w)is int and w>0,'positive work')
    return [(10*OPS*w-1)//GATE,OPS*w//(1000*GOAL)]
def counts(xs,w):
    need(len(xs)>0 and all(type(t)is int and max(OFFSETS)<t<1400000000 for t in xs),'times')
    limits=caps(w)
    return [[sum(t-z<=bound for t in xs)for z in OFFSETS]for bound in limits]
def scan(archive):
    results={};groups=defaultdict(list);rolls=[]
    scores={48:[],2048:[]}
    for tag,width,data in series(archive):
        values=[v for _,v in data]
        need(tag not in results and width in (1,4),'types')
        totals=counts(values,width)
        results[tag]=dict(batch=width,samples=len(values),smallest_ns=min(values),sum_ns=sum(values),sensitivity=totals)
        for label,v in data:groups[tag,width,label].append(v)
        if tag in ('66','74-duration','74-pilot'):
            stage=2048
            prefix=[0]
            for t in values:prefix.append(prefix[-1]+t)
            windows=[b-a for a,b in zip(prefix,prefix[stage:])]
            rolls.append([tag,len(windows),min(windows),sum(t<=caps(stage)[0]for t in windows)])
    for (tag,w,label),values in groups.items():
        for count,items in scores.items():
            size=count//w
            if len(values)>=size:
                items.append([sum(sorted(values)[:size]),tag,label])
    pairs={str(k):[len(g),*min(g)] for k,g in scores.items()}
    sizes=[]
    for w in [1,4]:
        parts={k:r for k,r in results.items() if r['batch']==w}
        first=min((r['smallest_ns'],k) for k,r in parts.items())
        total=sum(r['samples']for r in parts.values())
        stats=[[sum(v['sensitivity'][i][j]for v in parts.values())for j in range(len(OFFSETS))]for i in range(2)]
        sizes.append(dict(batch=w,rows=total,jobs=total*w,gate_goal_ns=caps(w),min_ns=first[0],
                  archive=first[1],sensitivity=stats))
    return dict(schema='fp4-event-replay-1',series=results,unit_ops=OPS,gate_1e4=GATE,target=GOAL,
        groups=len(groups),best=pairs,duration_checks=rolls,offset_ns=list(OFFSETS),widths=sizes,
        events=sum(x['rows']for x in sizes),jobs=sum(x['jobs']for x in sizes),
        words=str(sum(x['jobs']for x in sizes)*WORDS),qualification=None)
if __name__=='__main__':
    need(len(sys.argv)in (2,3)and sys.argv[2:]in([],['--write']),'release root')
    archive=Archive(Path(sys.argv[1]))
    doc=scan(archive)
    b=(json.dumps(doc,sort_keys=True,separators=(',',':'))+'\n').encode()
    dst=HERE/'event_floor.json'
    if sys.argv[2:]:
        with dst.open('xb') as f:f.write(b)
    need(dst.read_bytes()==b,'frozen event results')
    print(len(archive.used),len(doc['series']),doc['events'],doc['jobs'],doc['best'])
