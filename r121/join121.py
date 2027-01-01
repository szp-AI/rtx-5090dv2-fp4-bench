"""Join a later numeric receipt history to an earlier capture, checking the entire overlap."""
from pathlib import Path
from bisect import bisect_right
import gzip,json,sys,hashlib
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r90').is_dir() else HERE.parent/'release'
ORIGINAL='c84f9def11bb5548e0e50e68318a3a367dac105e8214d651cc9c208c46491094'
CLOSED='bde7fab23e10f5221aeadbbc28f63525ece204135b3b7a6a53144d49e9146d67'
def sha(b):return hashlib.sha256(b).hexdigest()
def need(ok,msg):
    if not ok:raise ValueError(msg)
def check():
    folder=ROOT/'r90'
    manifest=folder/'SHA256SUMS'
    need(sha(manifest.read_bytes())==ORIGINAL,'previous program')
    for s in manifest.read_text(encoding='ascii').splitlines():
        h,k=s.split('  ')
        need(Path(k).name==k and sha((folder/k).read_bytes())==h,'original file')
check()
sys.path.insert(0,str(ROOT/'r90'))
import audit90 as a
from audit90 import DAY,UNIT,RATE,enc,integers,target,interval
RESUME=687464
REVISION=a.CHANGE
END=RESUME+3*DAY
HORIZONS=[END,REVISION+3*DAY,1025717]
EVENTS=['accepted','stale','invalid','ERROR']
def older(d):
    need(sha(enc(d))==a.SNAPSHOT,'old projection')
    x=a.validate(d)
    need(x[53]['a']==RESUME and x[54]['a']==REVISION and len(x)==55,'join positions')
    return x
def translate(x,zero):
    events=[[t-zero,EVENTS.index(k)] for t,k in x['events']]
    reports=[]
    for n,(t,y,c,b,*_) in zip(x['report_prefix'],x['reports'],strict=True):
        need(y is None or abs(y*10-round(y*10))<1e-7,'display precision')
        reports.append([t-zero,n,n,c,b,None if y is None else round(y*10)])
    return dict(a=x['a']-zero,z=x['z']-zero,jobs=x['jobs'],v=x.get('miner_version','v2.23.0'),
        events=events,reports=reports)
def decode(b):return json.loads(gzip.decompress(b))
def project(history,base,current,through=END):
    data=decode(history)
    old=older(data)
    need(sha(base)==CLOSED,'closed projection')
    live=decode(current)
    left=json.loads(base)
    need(len(left)==13 and live['check']['base']==CLOSED and live['check']['after']==sha(enc(live['add'])),
         'follow-up source')
    need(live['check']['independent_pool'] is False,'coverage statement')
    zero=left[0]['reports'][0][0]-a.LOCAL
    need(zero+RESUME==live['check']['from_resume']['start'] and
         zero+REVISION==live['check']['change'],'offsets')
    parts=left+live['add']
    need(len(parts)>=16,'sessions')
    tail=[translate(s,zero) for s in parts]
    need(tail[:15]==old[39:54],'earlier overlap')
    # Session 54 is present in both captures. Keep exactly one copy.
    oldend=old[-1];fresh=tail[15]
    need(fresh['events'][:len(oldend['events'])]==oldend['events'] and
        fresh['reports'][:len(oldend['reports'])]==oldend['reports'] and
        all(fresh[k]==oldend[k] for k in ['a','v']),'running session overlap')
    trim=[]
    for item,source in zip(tail[15:],parts[15:],strict=True):
        if item['a']>through:break
        need(item['v']=='v2.24.0' and len(source['markers'])==item['jobs'],'job count or revision')
        i=next((i for i,row in enumerate(item['reports']) if row[0]>through),None)
        if i is not None:
            last=item['reports'][i]
            trim.append(dict(a=item['a'],z=last[0],v=item['v'],
                jobs=sum(t-zero<=last[0] for t,_ in source['markers']),
                events=item['events'][:last[2]],reports=item['reports'][:i+1]))
            break
        trim.append(item)
    obj=dict(schema='local-numeric-121',end=through,tail=trim)
    merge(data,obj,through)
    return obj
def verify_one(x,lo):
    need(type(x) is dict and set(x)=={'v','a','z','jobs','reports','events'} and x['v']=='v2.24.0',
        'continuation format')
    need(integers(x['a'],x['z'],x['jobs']) and lo<x['a']<x['z'] and x['jobs']>0,'duration')
    e=x['events'];r=x['reports']
    prev=x['a'];acc=[(0,0)]
    for at,kind in e:
        need(integers(at,kind) and prev<=at<=x['z'] and 0<=kind<=3,'receipt')
        n,m=acc[-1]
        acc.append((n+int(kind==0),m+int(kind==2)))
        prev=at
    prev=x['a'];last=0
    for at,start,stop,credit,invalid,rate in r:
        need(integers(at,start,stop,credit,invalid) and prev<at<=x['z'] and at-prev<=70 and
            (rate is None or integers(rate) and 0<=rate<=100000),'reading')
        need(last<=start==stop<=len(e) and (not stop or e[stop-1][0]<=at) and
            (stop==len(e) or e[stop][0]>=at) and (credit,invalid)==acc[stop],'event prefix')
        last=stop;prev=at
    need(r,'no reports')
def merge(prior,private,through=END):
    old=older(prior)
    need(type(private) is dict and set(private)=={'schema','end','tail'} and
        private['schema']=='local-numeric-121' and type(through) is int and private['end']==through and
        through>=a.END,'cut')
    extra=private['tail']
    need(type(extra) is list and extra and extra[0]['a']==a.CHANGE,'tail')
    last=a.CHANGE-1
    for s in extra:
        verify_one(s,last)
        last=s['z']
    prev=old[-1];t=extra[0]
    need(prev['v']==t['v'] and prev['events']==t['events'][:len(prev['events'])] and
        prev['reports']==t['reports'][:len(prev['reports'])] and t['jobs']>=prev['jobs'],'all overlapping rows')
    r=extra[-1]['reports']
    need(len(r)>1 and r[-2][0]<=through<r[-1][0]==last and r[-1][2]==len(extra[-1]['events']),'first later report')
    result=old[:-1]+extra
    events=a.sources(result)
    prefix=a.sources(old)
    for k,z in prefix.items():
        need(events[k][:bisect_right(events[k],a.END)]==z[:bisect_right(z,a.END)],'frozen coverage changed')
    return result
if __name__=='__main__':
    args=sys.argv[1:]
    check_only=args[:1]==['--verify']
    if check_only:args=args[1:]
    need(len(args)==4,'earlier numeric data, series, snapshot, private path')
    x=project(*(Path(z).read_bytes() for z in args[:3]))
    b=enc(x)
    if check_only:
        need(gzip.decompress(Path(args[3]).read_bytes())==b,'frozen projection')
    else:
        with Path(args[3]).open('xb') as fp:fp.write(gzip.compress(b,mtime=0))
    print('Numerical tail',len(x['tail']),len(b),sha(b))
