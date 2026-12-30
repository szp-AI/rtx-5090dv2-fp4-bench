"""Recover per-launch counters and their predetermined timing comparisons."""
import gzip,sys,json,hashlib
from collections import Counter
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r65').is_dir() else HERE.parent/'release'
DIGEST={
 65:'5097b6a87f9207c34cb76446c5610d157c88c1980c410434d5cdefd69fe5163c',
 71:'287f117a0387f84a983e52d8f1ce74b092722f57f6e125f8ef6731ed3e0e42dc',
 78:'0019ef1502dc99a1f16958bd91635b84a9773325a95421985c6ac487bf700a31'}
NAMES=['sm__cycles_elapsed.sum','sm__cycles_active.sum','sm__inst_executed_pipe_tensor.sum']
T=2139095040
OPS=T*32768
SM=170
TARGET=3352
CLOCKS=['event_ns','wall_ns']
def enc(x):return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')
def sha(b):return hashlib.sha256(b).hexdigest()
def need(ok,msg):
    if not ok:raise ValueError(msg)
def nat(v):return type(v) is int and 0<=v<2**53
def capture(n):
    file=ROOT/('r'+str(n))/('capture'+('' if n==65 else str(n))+'.json.gz')
    b=file.read_bytes()
    need(sha(b)==DIGEST[n],'source')
    return json.loads(gzip.decompress(b))
def recover(n,d):
    rows=d['rows'][12:];groups=d['groups']
    width=1 if n==65 else 3
    tags=set(('q0 free half level' if n==78 else 'q0 c8x64 p16t0321u32 xv32O3').split())
    need(all(d[k] is True for k in ['complete','final_check','after_release']),'run')
    need(len(groups)==(48 if n==78 else 36) and len(rows)==len(groups)*width*16,'schedule')
    full=[];skipped=[];plain={};prev=0
    for z,row in enumerate(rows):
        k,b=divmod(z,16)
        g,h=divmod(k,width)
        r=groups[g]
        prof=r is not None and h==width//2
        need(row['phase']==('profiled' if prof else 'plain'),'mode')
        need(row['tag'] in tags and nat(row['index']) and row['index'] in range(3,9) and
             nat(row['slot']) and row['slot']==b,'cell')
        need(row['errors']==0 and row['boundaries'] is True and row['words']==4177920,'result')
        times=[row[k] for k in ['include_start','begin_ns','end_ns','checked_ns']]
        need(all(map(nat,times)) and prev<=times[0]<=times[1]<times[2]<=times[3],'order')
        prev=times[3]
        w,t=row['wall_ns'],row['event_ns']
        need(nat(w) and nat(t) and times[2]-times[1]==w>=t>0,'timing')
        if n==65 and not prof:
            key=row['index'],b
            need(key not in plain,'duplicate')
            plain[key]=row
    for g,r in enumerate(groups):
        if r is None:continue
        need(r['dropped']==0 and r['manual'] is True and r['passes']==1 and
             len(r['raw'])==len(r['planned'])==len(r['event_ns'])==16,'coverage')
        l=len(r['metrics'])
        need(l in (1,3,5) and r['metrics'][:3]==NAMES[:l] and (l!=1 or n==71),'metrics')
        for slot,x in enumerate(r['raw']):
            z=(width*g+width//2)*16+slot
            y=rows[z];name=y['tag'];i=y['index']
            label=f'x{slot:02}_{name}_{i}_{slot}'
            need(x['name']==r['planned'][slot]==label and y['event_ns']==r['event_ns'][slot],'binding')
            m=x['counters']
            need(l==len(m) and all(type(k) in (int,float) and 0<=k<2**53 for k in m) and
                 all(k==int(k) for k in m[:3]),'count')
            adj=[plain[i,slot]] if n==65 else [rows[z-16],rows[z+16]]
            need(all(q['phase']=='plain' and all(q[t]==y[t] for t in ('slot','index','tag')) for q in adj),'neighbor')
            times=[[y[clock],*[v[clock] for v in adj]] for clock in CLOCKS]
            entry=[[n,g,slot,i,name],list(map(int,m[:3])),times]
            if l==1:
                need(m[0]>0,'elapsed')
                skipped.append(entry);continue
            e,a,t=m[:3]
            need(0<a<=e and t==T,'EAT')
            full.append(entry)
    size=480 if n==65 else 384
    need(len(full)==size and len(skipped)==(96 if n==71 else 0),'split')
    need(Counter(r[0][4] for r in full)=={tag:size//4 for tag in tags} and
         Counter(r[0][3] for r in full)=={i:size//6 for i in range(3,9)},'strata')
    return full,skipped
def data():
    full=[];skip=[]
    for n in DIGEST:
        f,s=recover(n,capture(n))
        full+=f;skip+=s
    need(len(full)==1248 and len(skip)==96,'counts')
    return full,skip
if __name__=='__main__':
    full,skip=data()
    print('EAT + durations',len(full),'E only',len(skip),sha(enc([full,skip])))
