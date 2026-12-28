"""In-memory unit tests using synthetic clocks. No driver, device data or files written."""
from pathlib import Path
import sys,io,json,copy,ctypes,contextlib,unittest.mock,math
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import protocol as p,device as dv,observer as ob,review as r
from protocol import need
class Script:
    def __init__(self,ns):
        self.i=0;self.ns=ns
    def run(self,phase,index,side,tag,count):
        t=14_000_000_000+self.i*185_000_000
        self.i+=1
        elapsed=self.ns(phase,index,side,tag)*count
        begin=t+10_000
        return dict(phase=phase,index=index,side=side,tag=tag,count=count,words=p.WORDS*count,errors=0,
            boundaries=True,include_start=t,begin_ns=begin,end_ns=begin+elapsed,checked_ns=begin+elapsed+1_000_000,
            wall_ns=elapsed,event_ns=elapsed-100)
def synthetic(plan,ns):
    m=[]
    cp=[]
    def checkpoint(t,force=False):
        if not force and t-m[-1]['start_ns']<205_000_000:
            cp.append([t,-1]);return
        cp.append([t,len(m)])
        idle=len(m)<12
        m.append(dict(start_ns=t,e0_ns=t,e1_ns=t+100,sample_ns=t+500,C=49,W=70 if idle else 399,
            util=0 if idle else 100,clock=2800,flags=0,limit=400,enforced=400,external=0,compute=0,
            new_mixed=0,retry_bad=0,delta_mJ=(t-10**9)*399//10**6))
    for i in range(1,14):checkpoint(i*10**9,True)
    doc=dict(complete=True,seen=True,final_check=True,after_release=True,end_ns=36*10**9,rechecks=[],
        device_capacity={k:x['blocks'] for k,x in plan['arms'].items()},rows=[],samples=m,
        input_contract=p.RECEIPT,code={k:p.sha((root/k).read_bytes()) for k in
        ['protocol.py','preflight.py','observer.py','device.py']})
    with contextlib.redirect_stdout(io.StringIO()):
        dv.protocol(plan,Script(ns),doc)
    for row in doc['rows']:
        checkpoint(row['include_start']+5_000)
        checkpoint(row['end_ns']+10_000)
    checkpoint(34*10**9,True)
    checkpoint(35*10**9,True)
    doc['checkpoints']=cp
    return doc
def invalid(fn,*args):
    try:fn(*args)
    except (ValueError,KeyError,IndexError,TypeError):return 1
    raise AssertionError('missing rejection')
def damaged(plan,doc):
    n=0
    def change(*path):
        nonlocal n
        d=copy.deepcopy(doc)
        loc=d
        for k in path[:-2]:loc=loc[k]
        loc[path[-2]]=path[-1]
        n+=invalid(r.validate,plan,d)
    for k,v in [('complete',False),('seen',False),('final_check',False),('after_release',False),
                ('end_ns',1),('winner','q0'),('input_contract',''),('note','extra field'),
                ('rechecks',[[1,123,1]]),('rechecks',[[3,90000000,1],[3,90000000,1]])]:change(k,v)
    for k,v in [('count',3),('errors',1),('words',7),('boundaries',False),('side',2),('index',0),
                ('phase','warm'),('tag','bad'),('include_start',0),('wall_ns',1234),('event_ns',0),
                ('checked_ns',1),('begin_ns',1),('end_ns',0),('event_ns',1.2),('extra',0)]:change('rows',60,k,v)
    for k,v in [('C',63),('W',math.inf),('clock',-1),('external',35),('compute',.5),('util',101),
                ('delta_mJ',0),('flags',8),('enforced',399),('limit',401),('start_ns',2),
                ('sample_ns',2),('new_mixed',-1),('e1_ns',7),('extra',0)]:change('samples',15,k,v)
    for k,v in [('W',170),('C',60),('util',25)]:change('samples',10,k,v)
    change('summary','qualification',True)
    change('summary','words',0)
    change('code','protocol.py','unrecognized')
    change('device_capacity','q0',13)
    for i in range(100):
        d=copy.deepcopy(doc)
        del d['rows'][i]
        n+=invalid(r.validate,plan,d)
        change('rows',i,doc['rows'][i-1])
    d=copy.deepcopy(doc)
    for z in d['samples'][20:25]:z['external']=16
    n+=invalid(r.validate,plan,d)
    d=copy.deepcopy(doc);del d['samples'][-3:]
    n+=invalid(r.validate,plan,d)
    d=copy.deepcopy(doc)
    inject_retry(d)
    v=r.validate(plan,d)['coverage']
    need(v['rechecks']==1 and v['peak_software']==432.25 and v['peak_temp']==54 and
         v['max_new_mixed']==3 and v['max_external']==1.2 and v['max_compute']==.2 and
         v['power_readings']==len(d['samples'])+1,'valid recheck')
    for edit in ['lost','wrong','load','first','key','delay','heat','clock','who','flag','power','repeat']:
        w=copy.deepcopy(d)
        t=w['samples'][-1];q=w['rechecks'][0]
        if edit=='lost':w['rechecks']=[]
        elif edit=='wrong':t['retry_bad']=0
        elif edit=='load':t['external']=.5
        elif edit=='first':q[3]['flags']=64
        elif edit=='key':del q[4]['W']
        elif edit=='delay':q[1]=220_000_000
        elif edit=='heat':q[3]['C']=63
        elif edit=='clock':q[4]['census0_ns']-=50_000_000
        elif edit=='who':t['new_mixed']=1
        elif edit=='flag':q[4]['flags']=4
        elif edit=='power':q[4]['W']=350
        elif edit=='repeat':w['rechecks'].append(q)
        n+=invalid(r.validate,plan,w)
    d=copy.deepcopy(doc)
    d['samples']=d['samples'][:13]+d['samples'][-2:]
    n+=invalid(r.validate,plan,d)
    for i in range(len(doc['checkpoints'])):
        change('checkpoints',i,[-1,-1])
        change('checkpoints',i,0,doc['checkpoints'][i][0]+2_000_000)
        change('checkpoints',i,1,-2)
    for i in range(len(doc['samples'])):
        d=copy.deepcopy(doc)
        del d['samples'][i]
        n+=invalid(r.validate,plan,d)
    return n
def inject_retry(doc):
    t=doc['samples'][-1]
    start=t['start_ns'];ts=start+92_000_000
    t.update(retry_bad=1,e0_ns=ts,e1_ns=ts+1000,sample_ns=ts+4000,external=1.2,compute=.2,new_mixed=3)
    base={k:t[k] for k in 'limit enforced clock flags util C W'.split()}
    pre=dict(base,W=432.25,C=54,census0_ns=start,census1_ns=start+1000,power0_ns=start+1500,
            power1_ns=start+2000,external=1.2,compute=.1,new_mixed=1)
    post=dict(base,census0_ns=ts-2000,census1_ns=ts-1000,power0_ns=ts+2000,
             power1_ns=ts+3000,external=.4,compute=.2,new_mixed=3)
    doc['rechecks']=[[len(doc['samples'])-1,90_000_000,1,pre,post]]
def position_artifact(plan):
    # Artificially favour only the sixth slot of eleven-way screening.
    def bias(mode,i,side,t):
        if mode!='screen':return 31_000_000
        row=[s[3] for s in plan['schedule'] if s[:3]==[mode,i,side]]
        return 30_000_000 if row.index(t)==5 else 31_000_000
    test=synthetic(plan,bias)
    result=r.validate(plan,test)
    q=result['result']
    need(q['selected']=='c8x128' and q['screen_signal'] and not q['heldout_signal'],'position test')
    need(all(z['picked_ratio']==31/30 and z['repeat_ratio']==1 for z in q['scores']['screen']['wall_ns']),'sixth slot')
    need(all(z['picked_ratio']==z['repeat_ratio']==1 for v in result['positions'].values() for z in v.values()),'no advantage')
def engines():
    bad=0xc0000bba
    old={'copy'}
    first={'copy':(0,.1)}
    still={**first,'render':(bad,0)}
    need(ob.classify(still,old)==(1,.1,0),'new graphics instance')
    need(ob.classify({**first,'cuda':(1,.2)},old)==(0,.1+.2,.2),'mixed idle')
    cases=[({},old),(still,set()),(still,set(still)),({'copy':(bad,0)},old),
           ({**first,'compute':(bad,0)},old),({**first,'cuda':(bad,0)},old),
           ({**first,'gfx':(bad+1,0)},old),({'copy':(0,-1)},old),({'copy':(1,math.nan)},old),
           ({'copy':(0,35)},old),({'compute':(0,.5)},old)]
    return sum(invalid(ob.classify,a,b) for a,b in cases)
def live_decisions():
    # Exercise the actual Monitor.guard boundary without loading a driver.
    m=object.__new__(ob.Monitor)
    m.t0=0;m.old=set();m.last=None;m.doc=dict(samples=[],rechecks=[],checkpoints=[])
    counts=iter([0,0,1,2,0])
    m.census=lambda:next(counts)
    m.power=lambda:dict(W=75,limit=400,enforced=400,C=50,util=0,clock=2800,flags=0)
    m.value=lambda name,kind:700
    ordinary={'copy':(0,.1)}
    extra={**ordinary,'render':(0xc0000bba,0)}
    calls=iter([ordinary,ordinary,extra,ordinary,ordinary])
    m.poll=lambda:next(calls)
    t=[1_000_000_000]
    def now():
        t[0]+=100
        return t[0]
    def wait(s):t[0]+=round(s*10**9)
    patch=unittest.mock.patch
    with patch.object(ob,'clock',now),patch.object(ob,'sleep',wait):
        m.guard(True);a=m.last
        t[0]=a+205_000_000-101
        m.guard()
        t[0]=a+205_000_000-100
        m.guard()
        t[0]=m.last+205_000_000
        m.guard()
        m.guard(True)
    need([x[1] for x in m.doc['checkpoints']]==[0,-1,1,2,3] and
         m.doc['checkpoints'][2][0]-a==205_000_000 and len(m.doc['samples'])==4 and
         m.doc['rechecks'][0][:3]==[2,90_000_100,1] and m.doc['samples'][2]['new_mixed']==2,'actual guard threshold')
    need(len(r.retries(m.doc['samples'],m.doc['rechecks']))==5,'both physical readings')
def faults(plan):
    seq=[]
    class Watch:
        def __init__(self,es,doc,*args):
            self.t0=dv.clock()
            doc['seen']=True;es.callback(seq.append,'done')
        def ready(self):seq.append('ready')
        def guard(self,force):need(force,'force');seq.append('guard')
    class Job:
        def __init__(self,es,*args):
            es.callback(seq.append,'release')
        def run(self,*args):
            seq.append('run')
            raise ValueError('injected')
    doc={'rows':[]}
    patch=unittest.mock.patch
    with patch.object(dv,'Work',Job),patch.object(ob,'Monitor',Watch):
        invalid(dv.run_measured,plan,None,None,doc,None,None)
    need(seq==['ready','run','guard','release','guard','done'] and
         doc['final_check'] and doc['after_release'] and not doc.get('complete'),'finally checks')
def main():
    plan=r.frozen();arms=plan['arms']
    need(ctypes.sizeof(dv.P)==ctypes.sizeof(dv.U)==8 and ctypes.sizeof(dv.J)==4 and
         ctypes.sizeof(ob.Client)==24 and dv.PAD==16384 and dv.STRIDE==16744448,'ABI')
    doc=synthetic(plan,lambda *args:31_000_000)
    out=r.validate(plan,doc)
    best=min(set(arms)-{'q0'})
    need(out['result']['selected']==best and not out['result']['heldout_signal']
         and out['result']['A_A_max_ratio_deviation']==0,'tie')
    corrupt=damaged(plan,doc)
    winner='c8x64'
    for i,case in enumerate([
        lambda a,b,s,t:30_000_000 if t==winner else 31_000_000,
        lambda a,b,s,t:29_000_000 if t==winner and a=='screen' else 31_000_000,
        lambda a,b,s,t:19_000_000 if t==winner else 31_000_000,
        lambda a,b,s,t:31_000_000 if t==winner else 33_000_000,
        lambda a,b,s,t:30_000_000 if t==winner and s==0 else 31_000_000 if t==winner else 31_500_000,
        lambda a,b,s,t:29_000_000 if t=='q0_repeat' else 31_000_000]):
        d=synthetic(plan,case);z=r.validate(plan,d)['result']
        need(z['selected']==(best if i==5 else winner) and not z['qualification'],'winner')
        need(z['heldout_signal']==(i not in (1,5)) and z['target_all']==(i==2)
             and z['both_directions']==(i in (0,2,3)),'strict tests')
    # A single extraordinary side cannot overrule a poor opposite direction.
    t=synthetic(plan,lambda a,b,s,t:(24_000_000,32_000_000)[s] if t==best else 31_000_000)
    need(r.validate(plan,t)['result']['selected']!=best,'minimax')
    faults(plan);position_artifact(plan);live_decisions()
    print(json.dumps(dict(mock_only=True,device_run=False,rejected=corrupt,engine_refusals=engines(),
        decisions=8,guards_on_failure=2,checkpoint_count=215,seat_control=True,abi=True)))
if __name__=='__main__':main()
