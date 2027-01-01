"""Independent output slots and simultaneous power surveillance for the frozen R143 comparison."""
from contextlib import ExitStack
from pathlib import Path
from time import perf_counter_ns as now,sleep
import secrets,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from base144 import need,sha,enc,t,rx,p,score,sub,BOARD,PLAN,NAMES,expected_counts,design
P=sub.P;U=sub.U
class Receipts:
    def __init__(self,np,call,alloc,stream,refs,masks):
        self.np=np;self.call=call;self.stream=stream
        self.stats=dict.fromkeys(expected_counts(),0)
        self.base=alloc(4*sub.STRIDE)
        self.starts=[U(self.base.value+j*sub.STRIDE) for j in range(4)]
        self.body=[U(a.value+sub.PAD) for a in self.starts]
        self.host=np.empty((4,sub.STRIDE),dtype=np.uint8)
        self.refs=refs
        self.gold=[];self.items=[];self.prepared=None
        need(set(masks)=={(i,32768 if i else 1) for i in range(9)} and set(masks.values())=={123},'input markers')
        for i,(xy,y,n) in enumerate(refs):
            need(len(xy)==2 and n==(32768 if i else 1) and y.nbytes==sub.BODY and
                 sha(memoryview(y))==p.plan()['inputs'][i] and not np.any(t.fast.flat(y)==123),'frozen result')
            self.gold.append(t.fast.flat(y))
            addrs=[]
            for x in xy:
                z=alloc(x.nbytes)
                call('cuMemcpyHtoD_v2',z,P(x.ctypes.data),U(x.nbytes));self.stats['uploads']+=1
                rx.verify(np,call,z,x);self.stats['verified']+=1
                addrs.append(z)
            self.items.append(addrs)
        need(len(self.items)==9,'reference count')
        self.args=[sub.arguments(self.items,self.base,i) for i in range(9)]
    def clear(self,row):
        need(self.prepared is None and self.stats['batches']==row['slot'],'batch order')
        for slot,guard in enumerate(row['guards']):
            self.call('cuMemsetD8Async',self.starts[slot],guard,U(sub.STRIDE),self.stream)
            self.stats['guard_fills']+=1
            self.call('cuMemsetD8Async',self.body[slot],123,U(sub.BODY),self.stream)
            self.stats['body_fills']+=1
        self.call('cuStreamSynchronize',self.stream)
        self.prepared=row
        return self.args[row['index']]
    def accept(self,row):
        need(self.prepared is row,'cleared batch')
        np=self.np
        for lane,idx in enumerate(row['bundle']):
            t.fast.prefill(np,self.host[lane],self.gold[idx])
        n=self.host.nbytes
        need(n==sub.STRIDE*4,'four outputs')
        self.call('cuMemcpyDtoH_v2',P(self.host.ctypes.data),self.base,U(n))
        self.stats['returned']+=n
        for a,idx,guard in zip(self.host,row['bundle'],row['guards'],strict=True):
            need(bool((a[:sub.PAD]==guard).all() and (a[-sub.PAD:]==guard).all()),'slot boundaries')
            need(np.array_equal(a[sub.PAD:-sub.PAD],self.gold[idx]),'FP32 word mismatch')
            self.stats['results']+=1;self.stats['words']+=p.WORDS
        self.stats['batches']+=1
        self.prepared=None
    def finish(self):
        need(self.prepared is None,'unverified output')
        for xs,(xy,_,_) in zip(self.items,self.refs,strict=True):
            for z,x in zip(xs,xy,strict=True):
                rx.verify(self.np,self.call,z,x);self.stats['verified']+=1
        need(self.stats==expected_counts(),'transfer totals')
        return self.stats.copy()
def single(watch,doc,w,phase,i,tag):
    row=design(len(doc['rows']),phase,i,tag)
    row['include_start']=now()-watch.t0
    need(row['include_start']<111000000000,'run budget')
    watch.guard()
    args=w['memory'].clear(row)
    record=sub.execute(*w['commands'],args,tag,watch.t0)
    watch.guard()
    w['memory'].accept(row)
    row.update(record,checked_ns=now()-watch.t0,words=4*p.WORDS,boundaries=True,errors=0)
    sub.consistency(tag,row['event_ns'],row['spans'])
    doc['rows'].append(row)
def measured(watch,doc,send,reserve):
    for entry in p.initial():send(*entry)
    chosen,_=score.shortlist(score.score_rows(doc['rows']))
    doc['decision']=chosen
    for entry in p.fixed(chosen):send(*entry)
    reserve()
    for ref in p.votes(chosen):
        a=now()-watch.t0
        bit=secrets.randbits(1)
        doc['draws'].append([a,now()-watch.t0,bit])
        send(*p.choose(ref,bit))
    need(len(doc['rows'])==610,'population')
def phase(stack,watch,epoch,doc,data,reserve):
    import numpy as np
    call,root,start,stop,functions,caps,alloc=t.u.card(stack,p.plan()['arms'],data['images'],watch.q.SYS)
    need(caps==doc['witness']['capacity'],'different occupancy')
    doc['device_capacity']=caps
    epoch.mark(False)
    streams,pairs=sub.attach(stack,call)
    memory=Receipts(np,call,alloc,root,data['refs'],data['masks'])
    stack.callback(call,'cuCtxSynchronize')
    w=dict(commands=(call,root,start,stop,streams,pairs,functions),memory=memory)
    watch.guard(True)
    measured(watch,doc,lambda *entry:single(watch,doc,w,*entry),reserve)
    doc['transfers']=memory.finish()
def acquire(doc,data,binding,reserve):
    import observer
    t.clients.snapshot(data['quiet']);sleep(1.5)
    epoch=BOARD.Epoch(binding,data['eng'])
    with ExitStack() as monitor:
        readers=t.paired78.Readers(epoch.source,doc)
        watch=t.clients.install(observer)(monitor,doc,data['quiet'],readers)
        readers.origin=watch.t0
        epoch.bind(watch)
        try:
            watch.ready()
            try:
                with ExitStack() as gpu:
                    try:
                        phase(gpu,watch,epoch,doc,data,reserve)
                        epoch.mark(True)
                    finally:
                        watch.guard(True)
                        doc['final_check']=True
                need(doc['seen'],'device context not visible')
            finally:
                watch.guard(True)
                doc['after_release']=True
        finally:doc['end_ns']=now()-watch.t0
    doc['identity']=epoch.finish()
    return epoch.bound
