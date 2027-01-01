"""Replay only. Exercises every panel, single-row faults, and the assignment lock without a GPU."""
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import ExitStack
from types import SimpleNamespace as Bag
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from fixture137 import fixture,p,check,c,a,need,enc,sha,deepcopy
from view137 import project
import measure137 as m,base137 as b,session137 as session,profile130 as ctrl,ms137
def reject(fn,*args):
    try:fn(*args)
    except ValueError:return 1
    raise ValueError('accepted altered '+fn.__name__)
def replay(pipe):
    outputs=[[],['g31'],['g24'],[],[],[],['g31','g24'],[]]
    case=None
    for k,tags in enumerate(outputs):
        z=fixture(k)
        result=check.audit(z,deepcopy(z['previous']))
        v=result['results']
        need(v['qualified']==tags and result['timing_usable'] and result['duration_result'] is None and
             v['continuous_result'] is None and result['words']==7795998720,'screen outcome')
        if pipe:print(enc(project(z,result,'synthetic',None)).decode())
        if k==1:
            case=z
            s=v['panels'][0]['measures']['paired']
            need(s['g31']==dict(direct='c31',saving_ns=[76800000,76800000,76800008],host_issue_reduction_ns=11520000,
                 observed_saving_ns=76800000,batches_to_offset_all_setup=[3]*3),'setup and submission')
            need(s['g64']['batches_to_offset_all_setup']==[None]*3 and
                 s['g64']['host_issue_reduction_ns']>0,'submission alone does not pay setup')
        if k==4:
            h=v['panels'][0]['all_controls']
            need(h['fixed'] and not h['random'],'unseen controls')
    need(case is not None,'stimulus')
    return case
def alter(z):
    q=p.verify();total=0
    def edit(fn,ref,key,value):
        orig=ref[key];ref[key]=value
        try:return reject(fn,z)
        finally:ref[key]=orig
    def clocks(d):check.clocks(d,q)
    def setup(d):check.setup(d,q)
    def profile(d):check.profile(d,q)
    rows=z['rows'];build=z['setup'];changes=[
      (setup,build,'nodes',1351),(setup,build,'edges',1297),(setup,build,'sync',build['upload']-1),
      (setup,build['build'][4],1,'c32'),(setup,build['build'][2],2,24),
      (setup,build['build'][47],3,build['start']+1),(setup,build,'end',13000000000),
      (clocks,z['draws'][0],0,z['nominated'][0]),(clocks,z['draws'][863],1,2),
      (clocks,z['draws'][31],1,1-z['draws'][31][1]),(clocks,z['nominated'][1],0,'g64'),
      (clocks,rows[0],'phase','warm'),(clocks,rows[14],'event_ns',30500001),(clocks,rows[2],'boundaries',1),(clocks,rows[45],'tag','unknown'),
      (clocks,rows[1760],'slot',4),(clocks,rows[15],'words',p.WORDS-1),
      (clocks,rows[18],'checked_ns',rows[19]['include_start']),(clocks,rows[129],'errors',1),
      (clocks,rows[1500],'inside_ns',4),(clocks,rows[-1],'submitted_ns',rows[-1]['submit_ns']),
      (profile,z['groups'][4],'dropped',1),(profile,z['groups'][0],'passes',2),
      (profile,z['groups'][8]['raw'][0]['counters'],2,q['instructions']-1),
      (profile,z['groups'][10]['raw'][0]['counters'],3,1.25),
      (profile,z['groups'][5]['event_ns'],15,0),
      (profile,z['groups'][2]['raw'][1],'name',z['groups'][2]['raw'][0]['name']),
      (check.audit,z,'verified_inputs',16),(check.audit,z['transfers'],'seeded',1854),
      (check.audit,z['board'],'management',1),(check.audit,z['code'],'measure137.py','f'*64),
      (check.audit,z['device_capacity'],'carry',3),(check.audit,z['paired_queries'][4],0,66),
      (check.audit,z['samples'][9],'limit',399),(check.audit,z,'complete',False)]
    for v in changes:total+=edit(*v)
    for t in p.TAGS:
        r=next(x for x in rows if x['index']==6 and x['tag']==t)
        for k in ['graph_index','launches','submissions','grid','nt','wall_ns','event_ns']:
            total+=edit(clocks,r,k,False if k=='event_ns' else r[k]+1)
    prior=deepcopy(z['previous'])
    prior['stages'][-1][1]='a'*64
    total+=reject(check.audit,z,prior)
    # A single short event violation cannot be cancelled by a slower wall reading elsewhere.
    points=[0,19,510,p.DRAW+600,p.PROFILE+23]
    for i in points:
        row=rows[i];ancient=row['event_ns']
        row['event_ns']=ms137.from_float(row['wall_ns']+100000)
        if i>=p.PROFILE:
            j,k=divmod(i-p.PROFILE,16)
            z['groups'][j]['event_ns'][k]=row['event_ns']
        data=check.clocks(z,q)
        need(data['over']=={row['phase']:1} and data['excess']==1,'timing safety net')
        if i==0:
            result=check.audit(z)
            need(not result['timing_usable'] and not result['results']['qualified'],'no success on bad clock')
        if i>=p.PROFILE:z['groups'][j]['event_ns'][k]=ancient
        row['event_ns']=ancient
    return total,len(points)
def control(z,fault=None):
    fake=ctrl.Fake(z,fault)
    d=dict(code=b.sources(),proof_capacity=z['proof_capacity'],rows=[],groups=[],draws=[],previous=z['previous'],plan=z['plan'])
    data=dict(spec=p.verify(),profiler=(fake,fake.api,{}),images={},inputs=[])
    watch=Bag(q=Bag(SYS=Path('.'),),guard=lambda x:None,t0=0)
    def prepare(es,w,doc):
        w.watch=watch
        fake.timing(w,doc)
        doc['rows'].clear()
    def emit(w,doc,phase,index,slot,tag,push=None,pop=None):
        if push:return fake.launch(w,doc,phase,index,slot,tag,push,pop)
        r=z['rows'][len(doc['rows'])]
        need((phase,index,slot,tag)==tuple(r[x] for x in ('phase','index','slot','tag')),'timed sequence')
        doc['rows'].append(r)
    bits=iter(v[1] for v in z['draws'])
    def bit(k):
        need(k==1 and len(d['rows'])==p.DRAW+len(d['draws']),'late assignment')
        return next(bits)
    with TemporaryDirectory() as local:
        path=Path(local)/'used.lock'
        try:
            with ExitStack() as es:
                for n,v in [('ct',fake),('Receiver',fake.receiver),('programs',prepare),('launch',emit),
                            ('secrets',Bag(randbits=bit)),('print',lambda *a,**kw:None)]:
                    es.enter_context(patch.object(m,n,v,create=True))
                out=m.profile(es,watch,None,d,data,path)
        finally:need(fake.events and fake.events[-1]=='ProfilerDeInitialize','profiler release')
        need(d['nominated'][1]==z['nominated'][1] and path.exists() and next(bits,None) is None,'assignment file')
        try:m.reserve(path,d)
        except FileExistsError:pass
        else:raise ValueError('repeat draw')
    need(out=='returned' and fake.ranges==192 and fake.groups==12 and d['rows']==z['rows'] and
         d['groups']==z['groups'],'all assignments')
def main():
    modules=[]
    for q in sys.modules.copy().values():
        s=getattr(q,'__file__',None)
        if s and any(Path(s).resolve().is_relative_to(k) for k in (b.HERE,b.ROOT)):modules.append(q)
    need(not ctrl.unresolved(modules),'unresolved names')
    pipe=sys.argv[1:]==['--pipe']
    need(pipe or len(sys.argv)==1,'test mode')
    z=replay(pipe)
    n,e=alter(z)
    control(z)
    for fault in ('config','context','size','counter'):n+=reject(control,z,fault)
    summary=['CPU synthetic cases',8,'rejected',n,'clock anomalies',e,'ranges',192,'modules',len(modules)]
    if pipe:print(enc(summary).decode())
    else:print(*summary)
if __name__=='__main__':main()
