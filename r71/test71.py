"""Read the labelled synthetic stream produced by synthetic71.cjs only."""
from pathlib import Path
import json,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan71 as p,study71 as a
from plan71 import need,d
def check(v):
    need(set(v)=={'synthetic','fixture'} and v['synthetic'] is True,'test only')
    doc=v['fixture']
    out=a.review_run(doc)
    need(out['continuous_verdict'] is None and out['timing_usable'] and out['range_count']==480,'nominal')
    rejects=0
    def fault(obj,key,invalid,fn):
        nonlocal rejects
        keep=obj[key]
        try:
            obj[key]=invalid
            try:fn()
            except (KeyError,ValueError,IndexError,TypeError,AssertionError):rejects+=1
            else:raise RuntimeError('accepted corrupted '+str(key))
        finally:obj[key]=keep
    plan=p.schema()
    for j,g in enumerate(plan['order']):
        cap=doc['groups'][j]
        if cap is None:continue
        chunk=doc['rows'][28+48*j:44+48*j]
        def verify():a.counters(g,cap,chunk)
        for row in cap['raw']:
            if g['mode']=='E':
                fault(row['counters'],0,-1,verify)
                fault(row,'counters',[],verify)
            else:
                fault(row['counters'],2,d.INST+1,verify)
                fault(row['counters'],1,0,verify)
            fault(row['counters'],0,float('inf'),verify)
        fault(cap,'passes',2,verify)
        fault(cap,'dropped',True,verify)
        fault(cap,'manual',1,verify)
        fault(cap['raw'][1],'name',cap['raw'][0]['name'],verify)
        fault(cap,'event_ns',cap['event_ns'][1:],verify)
        fault(cap['metrics'],-1,'other.sum',verify)
    need(rejects==1620,'group faults')
    def review():a.review_run(doc)
    def capacity():d.capacity(plan,doc['device_capacity'])
    for k,n in doc['device_capacity'].items():
        for val in (n-1,n+1,True):fault(doc['device_capacity'],k,val,capacity)
    for k,val in [('complete',False),('seen',False),('after_release',False),('rows',doc['rows'][:-1]),
            ('checkpoints',doc['checkpoints'][:-1]),('plan','0'*64),('availability_bytes',0),
            ('groups',doc['groups'][:-1])]:fault(doc,k,val,review)
    for r in [doc['rows'][0],doc['rows'][257],doc['rows'][-1]]:
        for k,val in [('slot',16),('errors',1),('words',0),('boundaries',False),('end_ns',0),
            ('event_ns',0),('wall_ns',1),('tag','bad')]:fault(r,k,val,review)
    for field,val in [('C',63),('flags',8),('enforced',401),('compute',1),('limit',399),
                      ('retry_bad',1),('W',float('nan'))]:fault(doc['samples'][19],field,val,review)
    need(rejects==1671,'negative controls')
    import clients
    fault(doc,'client_checks',doc['client_checks'][1:],review)
    fault(doc['client_checks'][3],1,True,review)
    fault(doc['samples'][21],'W',0,review)
    class Mock:
        def __init__(self):
            self.h='opaque meter handle'
            self.doc={'samples':[]}
            self.poll=lambda:{'pid_4_unit':(0,0)}
    class Stub:
        Monitor=Mock
    guard=clients.install(Stub)()
    need(guard.h=='opaque meter handle' and guard.poll() and guard.doc['client_checks']==[[0,1]],'meter handle')
    h=clients.History()
    h.observe([1,2],[8,9]);h.engines(['pid_7_3d'])
    need(clients.kind('python3.12.EXE')=='check' and clients.kind('python-v2.exe')=='stop'
         and clients.kind('DemoMiner.EXE')=='stop' and clients.kind('TorchApp')=='stop'
         and clients.kind('ordinary')=='other','process classes')
    for action in [lambda:h.observe([7],()),lambda:h.observe([],[1]),lambda:h.engines(['pid_2_x']),
                   lambda:h.engines(['bad']),lambda:h.engines([])]:
        h=clients.History();h.observe([1,2],[8,9]);h.engines(['pid_7_3d'])
        try:action()
        except ValueError:rejects+=1
        else:raise RuntimeError('accepted overlap or unrecognized entry')
    need(rejects==1679,'new controls')
    for j in (0,4,8):
        r=doc['rows'][j];old=r['event_ns'];r['event_ns']=r['wall_ns']+10**6
        t=a.review_run(doc)
        need(t['event_excess']==1 and not t['timing_usable'],'early event inconsistency')
        r['event_ns']=old
    r=doc['rows'][12]
    need(r['phase']=='plain','first phase')
    r['event_ns']=r['wall_ns']+10**6
    t=a.review_run(doc)
    need(t['event_excess']==1 and not t['timing_usable'],'event inconsistency')
    print('Synthetic checks only.',rejects,'rejected, overstated plain time flagged.')
if __name__=='__main__':check(json.load(sys.stdin))
