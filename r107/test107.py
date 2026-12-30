"""In-memory fixtures only. Every exported input is explicitly marked as artificial."""
from pathlib import Path
from collections import Counter
from base64 import b64encode,b64decode
import sys,json,random,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
import route107 as r,audit107 as a,fresh107 as f
from fresh107 import NS,SECONDS,sha as hexof,enc,need,N,W
import test106,test101,test97,test96
KEY=hexof(b'synthetic_timing_only')
def reject(fn):
    try:fn()
    except (ValueError,AssertionError,IndexError,KeyError,TypeError):return 1
    raise RuntimeError('mutation accepted')
def pack(doc):return gzip.compress(enc(doc),mtime=0,compresslevel=1)
def b64(b):return b64encode(b).decode()
def chain93():
    import testlink93
    files,review=testlink93.build()
    # Feed the unmodified reader in memory. Rebind all three links. No export here.
    clean=[]
    for i,b in enumerate(files):
        v=json.loads(gzip.decompress(b))
        need(v.pop('fixture') is True,'simulation source')
        if i>=2:v.update(screen=hexof(clean[1]),previous=hexof(clean[2]) if i==3 else None)
        clean.append(pack(v))
    plain,proof=r.assess({97:clean[0],93:clean[1:]})
    need(plain['selected']['executable']['tag']=='m2e-128' and len(plain['ranked'])==1,'holdout')
    reject(lambda:r.assess({97:files[0],93:files[1:]}))
    reject(lambda:r.assess({93:clean[1:]}))
    reject(lambda:r.assess({97:clean[0],93:clean[1:3]}))
    reject(lambda:r.assess({97:clean[0],93:clean[3:0:-1]}))
    reject(lambda:r.assess({97:clean[0],83:clean[1]}))
    need([v['rank'] for v in r.advance93(review)]==[plain['selected']['rank']],'same rank')
    return files,review
def fake_sources():
    src={106:test106,101:test101,97:test97,96:test96}
    tmp={n:g.full() for n,g in src.items()}
    orig,reports=r.assess({k:pack(x) for k,x in tmp.items()})
    marked={}
    for n,v in tmp.items():
        if 'validation' in v:
            sub=json.loads(gzip.decompress(b64decode(v['validation'])))
            sub['fixture']=True
            new=pack(sub)
            reports[str(n)]['validation']['source_sha256']=hexof(new)
            v['validation']=b64(new)
        marked[n]=pack(dict(v,fixture=True))
        reports[str(n)]['source_sha256']=hexof(marked[n])
        reject(lambda:r.assess({n:marked[n],**({97:marked[97]} if n==96 else {})}))
    ranked=sorted([item for k in r.SOURCES for item in r.choices(k,reports[str(k)])],key=lambda w:w['rank'])
    need([z['rank'] for z in orig['ranked']]==[z['rank'] for z in ranked],'ranking changed')
    need([z['executable']['tag'] for z in ranked]==['a61','s08','c31'],'tie')
    more,holdout=chain93()
    need(json.loads(gzip.decompress(marked[97]))==json.loads(gzip.decompress(more[0])),'shared R97')
    marked[97]=more[0];reports['97']=holdout['base']['witness']
    marked[93]=more[1:];reports['93']=holdout
    ranked.extend(r.advance93(holdout));ranked.sort(key=lambda w:w['rank'])
    choice=dict(bounds=r.bounds(),ranked=ranked,selected=ranked[0],
        sources={str(n):[hexof(item) for item in v] if n==93 else hexof(v) for n,v in marked.items()})
    need(len(ranked)==4 and any(x['executable']['tag']=='m2e-128' for x in ranked),'extra option')
    return choice,reports,marked
# The simulated queue layout is derived from the R74 chronological tests.
def make(n,choice,slow=False,link=None):
    need(n in (2048,59200,86080,86096),'synthetic case')
    mode='pilot' if n==2048 else 'duration'
    period=(31000000 if slow else 30000000) if n==2048 else (NS*SECONDS-3000000+n-2)//(n-1)
    # Exercise the parser with invented values. The placeholder records do not match any input table.
    fake=[bytes([j%251])*1664 for j in range(n//N)]
    guards=[];points=[];clients=[];paired=[]
    def checkpoint(t,force=False):
        if not force and t-guards[-1]['start_ns']<205000000:
            points.append([t,-1]);return
        k=len(guards)
        clients.extend([[k,0],[k,1]]);points.append([t,k])
        paired.append([k,3,t+1,t+2,t+3,t+4,3,3,3,0])
        guards.append(dict(start_ns=t,e0_ns=t+5,e1_ns=t+25,sample_ns=t+500,
            C=50,util=100 if k>=12 else 1,clock=2600,flags=4 if k>=12 else 0,
            delta_mJ=(t-NS)*365//10**6,limit=400,enforced=400,W=365 if k>=12 else 32,
            external=1,compute=0,new_mixed=0,retry_bad=0))
    for j in range(13):checkpoint((1+j)*NS,True)
    left=13*NS+1000
    rows=[];decisions=[];event=period-100000
    for i in range(n):
        x=left+200000+i*period
        t=x-10000 if not i else x-period+5000000
        if i%N==0:decisions.append(t-1000)
        checkpoint(t)
        z=x+3300000 if i==n-1 else x+period+2100000
        h=x+period*2+14000000
        rows.append([x,x+1500000,x+2000000,x+3000000,z,h,h+2100000,h+7100000,
           300000,400000,event,200000,550000,event+1450000])
    decisions.append(x+3100000)
    drain=h+7300000;right=drain+100000
    checkpoint(drain+5000,True);checkpoint(right+2000,True);checkpoint(right+1000000,True)
    seg=dict(rows=rows,start_ns=left,end_ns=right,boot_ns=left+5000,decisions=decisions,
      close_ns=drain+1000,drain_ns=drain,errors=0,guards=True,units=n,words=n*W,
      record_hash=hexof(b''.join(fake)),page_hashes=[hexof(b) for b in fake])
    item=choice['selected']
    doc=dict(kind='synthetic_timing',mode=mode,tag='late',blocks=item['blocks'],complete=True,negative=26,
       series=KEY,pilot=link,launches=n*len(item['executable']['args']),selection=choice,
       seen=True,final_check=True,after_release=True,segment=seg,client_checks=clients,paired_queries=paired,
       rechecks=[],checkpoints=points,samples=guards,end_ns=right+1040000)
    return doc,fake
def exhaustive():
    rng=random.Random(107);count=0
    for length in range(1,48):
        for w in range(1,length+1):
            times=sorted(rng.randrange(length) for _ in range(rng.randint(1,33)))
            vec=[sum(start<=t<start+w for t in times) for start in range(length-w+1)]
            got=a.windows(times,length,w)
            need(got['distribution']==[list(x) for x in sorted(Counter(vec).items())] and
                got['first_min_ns']==vec.index(min(vec)) and got['first_max_ns']==vec.index(max(vec))
                and got['at_goal']==sum(q>=a.floor_req(w) for q in vec),'all origins')
            count+=1
    return count
def faults(doc,records,d,pilot=None):
    def check():return a.check(doc,records,d,KEY,pilot,True)
    def change(obj,key,value):
        keep=obj[key];obj[key]=value
        try:return reject(check)
        finally:obj[key]=keep
    total=0
    for key,value in [('series',''),('kind','device'),('complete',1),('negative',True),('selection',None),
       ('tag','base'),('blocks',99),('launches',doc['launches']-1),('pilot','0'*64),('seen',False),('end_ns',0),
       ('client_checks',[]),('rechecks',[[]]),('checkpoints',[]),('paired_queries',[]),('final_check',False)]:
        total+=change(doc,key,value)
    for key,value in [('units',15),('words',1),('errors',False),('guards',1),('page_hashes',[]),('decisions',[]),
       ('record_hash','0'*64),('boot_ns',0),('start_ns',0),('end_ns',1),('drain_ns',0)]:
        total+=change(doc['segment'],key,value)
    for key,value in [('limit',401),('enforced',399),('W',0),('flags',8),('C',63),('external',55),('util',101),('compute',2)]:
        total+=change(doc['samples'][19],key,value)
    v=doc['segment']
    for k in range(14):
        total+=change(v['rows'][8],k,-1)
    total+=change(v['rows'][6],5,v['rows'][4][1])
    total+=change(v['rows'][1],4,v['rows'][1][2])
    total+=change(v['rows'][7],12,1)
    total+=change(records,1,b'a'*1664)
    total+=reject(lambda:a.check(doc,records,d,KEY,pilot))
    if pilot:
        for key,value in [('kind','device'),('series',''),('qualified',False),('mode','duration'),('selection','bad'),('source','bad')]:
            total+=change(pilot,key,value)
    return total
def simulated(pipe=False):
    d,detail,marked=fake_sources()
    first,records=make(2048,d)
    report=a.check(first,records,d,KEY,None,True)
    need(report['qualified'] and report['duration_pass'] is None,'fast pilot')
    slow,other=make(2048,d,True)
    need(a.check(slow,other,d,KEY,None,True)['qualified'] is False,'slow pilot')
    b=pack(first);report['source']=hexof(b)
    failures=0 if pipe else faults(first,records,d)
    examples=[]
    for n in (86080,86096):
        v,records=make(n,d,link=hexof(b))
        out=a.check(v,records,d,KEY,report,True)
        need(out['duration_pass']==(n==86096),'full interval threshold')
        if not pipe:failures+=faults(v,records,d,report)
        else:
            raw=pack(v)
            examples.append([b64(raw),dict(out,source=hexof(raw))])
        del v,records
    if pipe:
        payload=dict(synthetic_only=True,selection=d,checks=detail,mock={str(k):[b64(u) for u in v] if k==93 else b64(v) for k,v in marked.items()},
             first=b64(b),pilot=report,long=examples)
        print(enc(payload).decode())
    else:print('Synthetic-only durations, failures detected',failures,'direct window checks',exhaustive())
if __name__=='__main__':
    need(sys.argv[1:] in ([],['--pipe']),'fixture mode')
    simulated(bool(sys.argv[1:]))
