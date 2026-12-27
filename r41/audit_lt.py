"""Offline reconstruction of the cuSPARSELt experiment. Uses the standard library only."""
from pathlib import Path
import gzip,json,math,sys,hashlib,statistics,re

HERE=Path(__file__).resolve().parent
SHAPES={'smoke':(512,768,1024),'balanced':(4352,5120,32768),
        'square':(8192,8192,32768),'longk':(4352,5120,131072)}
CASES=list(SHAPES)[1:]
SCALES=[[56,56],[48,56],[56,64],[56,48]]
SEEDS=[12671331,17829457,64082117,25147063]
NS=10**9
TARGET=3352
LIMIT=2311.7824
MASKS={'fixture.py','lt_api.py','lt_runner.py'}
def need(ok,why):
    if not ok:raise ValueError(why)
def hash_ok(x):return isinstance(x,str) and re.fullmatch('[a-f0-9]{64}',x)
def digest(x):
    with x.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def manifest():
    seen=set()
    for line in (HERE/'SHA256SUMS').read_text('ascii').splitlines():
        h,name=line.split('  ')
        need(name not in seen and re.fullmatch(r'[-.a-zA-Z0-9_]+',name),'manifest path')
        need(hash_ok(h) and h==digest(HERE/name),'modified '+name)
        seen.add(name)
    need(seen>=MASKS|{'measurements.json.gz','audit_lt.py','test_lt.py','README.md'},'coverage')
def read(path):return json.loads(gzip.decompress(path.read_bytes()))
def integer(x):return type(x) is int and x>=0
def number(x):return type(x) in (float,int) and math.isfinite(x)
def check_input(meta,kind,i):
    m,n,k=SHAPES[kind]
    need([meta[q] for q in ('kind','seed','m','n','k','scale')]==[kind,SEEDS[i],m,n,k,SCALES[i]],'shape or scale')
    need(meta['ops']==2*m*n*k and meta['nonzero_ops']==m*n*k and meta['words']==m*n,'work')
    need(meta['lengths']==[m*k//2,n*k//2,m*k//16,n*k//16,m*n*4],'lengths')
    masks=meta['mask_counts']
    need(len(masks)==6 and all(integer(x) and x>0 for x in masks) and sum(masks)==m*k//8,'pairs')
    hashes=meta['sha256']
    need(len(hashes)==5 and all(map(hash_ok,hashes)) and len(set(hashes))>=4,'data hashes')
    need(integer(meta['zero_words']) and 0<meta['zero_words']<m*n and meta['int64_checks']==667,'CPU checks')
    return meta
def controls(doc):
    fixtures={}
    order=[('smoke',i) for i in range(4)]+[(k,i) for k in ('longk','square','balanced') for i in range(3)]
    need(len(doc['inputs'])==len(order),'count')
    for v,(k,i) in zip(doc['inputs'],order):fixtures[k,i]=check_input(v,k,i)
    for j in (0,1,4):
        need(len({m['sha256'][j] for m in fixtures.values()})==len(order),'reused operand or gold')
    need(doc['controls']==SEEDS,'comparator coverage')
    need(doc['complete'] is True and doc['scored'] is False and doc['seen'] is True and
         doc['version']==1000 and 'reason' not in doc,'scope or failure')
    need((doc['group'],doc['pad'],doc['algorithm_budget'])==(4,4096,12),'plan')
    need(doc['library']=='77b6dbbca40530e62ef776e09aba81319d22d74503a5f392136a3294a9b74361' and
         doc['checker']=='181a1e3d2902e2ff1106ff926219beb20506dbe438b5b81104858cd16d134ed6' and
         doc['nvrtc']=='d9adefe6df8a585ddbfabeab4a3a374d7601faf32d31316df933be71bcb14240','pinned prerequisites')
    need(doc['code']=={k:digest(HERE/k) for k in MASKS},'runner identity')
    layouts=['NT-R','TN-C','NN-R','NT-C','TN-R','NN-C']
    der=doc['skipped']
    need(len(der)<len(layouts) and [s['layout'] for s in der]==layouts[:len(der)] and
         doc['layout']==layouts[len(der)] and all(s['code'] in (3,8,10) and s['op'] not in
         ('Matmul','SpMMACompress','SpMMAPruneCheck') for s in der),'layout search')
    return fixtures
def sample(z):
    need(integer(z['C']) and z['C']<63 and z['limit']==400 and integer(z['flags']) and
         not z['flags']&232 and number(z['W']) and 0<z['W']<800 and
         integer(z['util']) and z['util']<=100 and integer(z['clock']) and z['clock']>0,'telemetry')
def observer(doc):
    rows=doc['samples']
    need(len(rows)>12,'monitor length')
    prev=-1
    for i,(t,z) in enumerate(rows):
        sample(z)
        need(integer(t) and t>prev and 0<=z['other_engines']<35 and
             0<=z['other_compute']<.5 and integer(z['new_mixed']),'background load')
        if i<12:need(z['W']<170 and z['C']<60 and z['util']<25,'initial idle')
        if i>=4:need(min(q[1]['other_engines'] for q in rows[i-4:i+1])<15,'lasting background')
        prev=t
    for r in doc['rechecks']:
        need(0<=r['sample']<len(rows) and r['new_noncompute_rows']>=1 and
             0<r['wait_ns']<350000000 and 0<=r['valid_load_before']<35 and
             0<=r['valid_load_after']<35 and 0<=r['compute_before']<.5 and
             0<=r['compute_after']<.5,'PDH recheck')
def captured_observer(doc):
    # The archived runner started its observer before the idle checks, using
    # a different API and origin from the window clock. Seal the actual series
    # without inventing an offset or asserting continuous coverage.
    raw=json.dumps(doc['samples'],separators=(',',':'),allow_nan=False).encode()
    need(len(doc['samples'])==141 and not doc['rechecks'] and
        hashlib.sha256(raw).hexdigest()=='079a2b53169ca16b035b402d93c57733ecdd67b5be33b42a316efa3218637236',
        'archived observer changed')
def power(rec,lo,hi):
    readings=rec['meter']
    a,b=readings[0],readings[-1]
    need(len(readings)>=2 and a[1]<=lo<hi<=b[0],'power bracket')
    prev=energy=-1
    for j,(t,u,x,z) in enumerate(readings):
        need(all(integer(v) for v in (t,u,x)) and prev<t<=u and energy<=x,'meter order')
        sample(z)
        if 0<j<len(readings)-1:need(lo+j*NS<=t<=u<=hi,'meter sampling')
        prev,energy=u,x
    need(a[2]==0,'public energy origin')
    delta=(b[0]+b[1]-a[0]-a[1])/2
    gap=max((q[1]-p[0]) for p,q in zip(readings,readings[1:]))
    return dict(samples=len(readings),average_W=(b[2]-a[2])*1e6/delta,max_gap_ms=gap*1e-6,
                max_C=max(z[3]['C'] for z in readings),coverage=(hi-lo)/delta)

class Replay:
    def __init__(self,d):
        self.d=d
        self.inputs=controls(d)
        observer(d)
        self.ck=0;self.win=0
        self.words=0;self.launches=0;self.end=0;self.event=0;self.batches=0
        self.readbacks=[]
        self.results=[]
    def pin(self,k,i,role,cfg=None,count=None):
        doc=self.d
        need(self.ck<len(doc['checks']),'missing host readback')
        a=doc['checks'][self.ck];self.ck+=1
        self.meta=r=self.inputs[k,i]
        need([a[x] for x in ('kind','seed','role','layout','words')]==
             [k,r['seed'],role,doc['layout'],r['words']],'host binding')
        need(hash_ok(a['sha256']),'digest')
        if a['layout'][-1]=='R':need(a['sha256']==r['sha256'][-1],'gold digest')
        p=a['plan']
        need(all(integer(p[x]) for x in ('index','count','packed','scratch','workspace',
             'plan_ns','compression_ns')),'integer plan')
        need(0<=p['index']<p['count']<=8192 and 0<p['packed']<3*(1<<30)
             and max(p['workspace'],p['scratch'])<3*(1<<30) and p['plan_ns']>0
             and p['compression_ns']>0,'plan')
        if cfg is not None:need(p['index']==cfg and p['count']==count,'algorithm selection')
        self.cfg=p['index']
        self.launches+=1
        self.words+=a['words']
        tag=[k,r['seed']]
        if tag not in self.readbacks:self.readbacks.append(tag)
        return p
    def take(self,role,span=0,groups=0):
        need(self.win<len(self.d['windows']),'missing window')
        rec=self.d['windows'][self.win];self.win+=1
        m=self.meta
        need([rec[x] for x in ('role','kind','seed','index','requested_ns','groups')]==
           [role,m['kind'],m['seed'],self.cfg,span,groups],'window identity')
        lo,hi=rec['start'],rec['end']
        need(integer(lo) and integer(hi) and self.end<lo<hi<=165*NS,'clock')
        stats=power(rec,lo,hi)
        need(self.end<rec['meter'][0][0],'overlap')
        prev=lo;self.end=rec['meter'][-1][1]
        event=0;curve=[];rate=[]
        bulk=rec['batches']
        need(bulk and (not groups or len(bulk)==groups),'count')
        for a,b,t,g in bulk:
            need(all(integer(x) for x in (a,b,t,g)) and prev<=a<b<=hi and
                b-a<NS and 0<t<min(800000000,b-a+100000) and g==4,'batch timing')
            if span:need(prev-lo<span,'extra batches')
            curve.append(4*m['ops']/(1000*t))
            rate.append(4*m['ops']/(1000*(b-prev)))
            prev=b;event+=t
        need(prev-lo>=span,'short window')
        group=len(bulk);count=group*4
        self.words+=count*m['words'];self.launches+=count
        self.event+=event;self.batches+=group
        wall=count*m['ops']/(1000*(hi-lo))
        ev=count*m['ops']/(1000*event)
        need(rec['event_tops']==ev and rec['wall_tops']==wall,'rate')
        out=dict(kind=m['kind'],role=role,index=self.cfg,seed=m['seed'],count=count,wall_ns=hi-lo,
            event_ns=event,event=ev,wall=wall,observed_event_max=max(curve),
            observed_wall_max=max(rate),event_median=statistics.median(curve),
            nonzero_event=ev/2,nonzero_wall=wall/2,words=count*m['words'],meter=stats)
        self.results.append(out)
        return out
    def replay(self):
        for i in range(4):
            self.pin('smoke',i,'smoke')
            self.take('smoke',groups=1)
        search={};chosen={};sizes={}
        for k in CASES:
            search[k]=[]
            p=self.pin(k,0,'search')
            best,n=p['index'],p['count'];sizes[k]=n
            ids=[j for j in range(n) if j!=best]
            if n>12:ids=[ids[j*(n-2)//10] for j in range(11)]
            for j,x in enumerate([best]+ids):
                if j:self.pin(k,0,'search',x,n)
                self.take('prime',groups=1)
                search[k].append(self.take('search',groups=5))
            chosen[k]=max(search[k],key=lambda x:x['event'])['index']
        need(self.d['selection']==chosen,'tuning mismatch')
        ranks=[]
        for k in reversed(CASES):
            self.pin(k,1,'rank',chosen[k],sizes[k])
            self.take('rank-warm',span=200000000)
            ranks.append(self.take('rank',span=NS))
        k=max(ranks,key=lambda x:x['event'])['kind']
        need(k==self.d['choice'],'shape selection')
        self.pin(k,2,'holdout',chosen[k],sizes[k])
        self.take('warm',span=1500000000)
        last=self.take('holdout',span=21*NS)
        d=self.d
        need(self.ck==len(d['checks']) and self.win==len(d['windows']) and
             self.readbacks==d['readbacks'],'unclaimed records')
        need(self.end<165*NS,'time budget')
        return dict(launches=self.launches,words=self.words,host_checks=self.ck,
            input_count=len(self.readbacks),batches=self.batches,windows=self.win,
            search={k:[[r['index'],r['event'],r['wall']] for r in v] for k,v in search.items()},
            selected=chosen,sizes=sizes,ranks=ranks,holdout=last,
            peak_event_batch=max(x['observed_event_max'] for x in self.results),
            peak_wall_batch=max(x['observed_wall_max'] for x in self.results),
            absolute_screen_wall=last['wall']>LIMIT,absolute_screen_event=last['event']>LIMIT,
            ratio_needed=TARGET/last['wall'],continuous_1800s_pass=False,
            observer_coverage=None,observer_note='different origins, common epoch not recorded')

def audit(doc,archived=True):
    result=Replay(doc).replay()
    if archived:captured_observer(doc)
    return result
def initial(doc):
    d=read(HERE/'initial.json.gz')
    need(d['complete'] is d['scored'] is False and d['version']==1000 and d['library']==doc['library']
       and d['reason']=='MatmulDescGetAttribute returned 7' and d['controls']==SEEDS[:1]
       and d['checks']==d['windows']==d['readbacks']==[] and d['inputs']==doc['inputs']
       and d['code']['fixture.py']==doc['code']['fixture.py'] and d['code']['lt_api.py']!=doc['code']['lt_api.py'],
       'initial measurement')
    observer(d)
if __name__=='__main__':
    if len(sys.argv)==1:
        manifest();initial(read(HERE/'measurements.json.gz'))
    print(json.dumps(audit(read(Path(sys.argv[1]) if len(sys.argv)>1 else
          HERE/'measurements.json.gz'),archived=len(sys.argv)==1),allow_nan=False,indent=2))
