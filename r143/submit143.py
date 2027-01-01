"""Shared event bracket, two work streams, and four disjoint output regions per packet."""
from pathlib import Path
from time import perf_counter_ns
import ctypes as c,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from plan143 import need,plan,jobs,bundle,original
P=c.c_void_p
U=c.c_size_t
J=c.c_uint
F=c.c_float
PAD=16384
BODY=16711680
STRIDE=BODY+2*PAD
def attach(stack,call):
    flag=c.c_int()
    call('cuDeviceGetAttribute',c.byref(flag),31,0)
    need(flag.value==1,'concurrent kernel capability')
    streams=[P(),P()]
    for s in streams:
        call('cuStreamCreate',c.byref(s),1)
        stack.callback(call,'cuStreamDestroy_v2',s)
    pairs=[(P(),P()) for _ in range(4)]
    for a,b in pairs:
        for ev in (a,b):
            call('cuEventCreate',c.byref(ev),0)
            stack.callback(call,'cuEventDestroy_v2',ev)
    return streams,pairs
def arguments(inputs,out,index):
    args=[]
    for slot,i in enumerate(bundle(index)):
        n=32768 if i else 1
        panel,desc=inputs[i]
        addr=out.value+slot*STRIDE+PAD
        need(type(panel) is U and type(desc) is U and
             panel.value%16==desc.value%4==addr%16==0,'pointer alignment')
        cells=(panel,desc,U(addr),J(n))
        # Keep cells alive as long as the address array is in use.
        args.append((cells,(P*4)(*(c.addressof(v) for v in cells))))
    return args
def execute(call,root,first,last,streams,pairs,functions,entries,tag,origin,clock=perf_counter_ns):
    left,right=streams
    arms=plan()['arms']
    labels=jobs(tag)
    dual=tag.startswith('P/')
    need(len(pairs)==len(entries)==4 and len({x.value for x in (left,right,root)})==3,'geometry')
    begin=clock()-origin
    call('cuEventRecord',first,root)
    submitted=clock()-origin
    for j,t in enumerate(labels):
        stream=right if j==1 else left
        if j<3:
            dependency=first if j==0 or dual else pairs[j-1][1]
            call('cuStreamWaitEvent',stream,dependency,0)
        enter,exit_event=pairs[j]
        call('cuEventRecord',enter,stream)
        arg=entries[j][1]
        g=arms[t]
        call('cuLaunchKernel',functions[t],g['grid'],1,1,g['nt'],1,1,0,stream,arg,None)
        call('cuEventRecord',exit_event,stream)
    for j in (1,3):call('cuStreamWaitEvent',root,pairs[j][1],0)
    enqueued=clock()-origin
    call('cuEventRecord',last,root)
    call('cuStreamSynchronize',root)
    end=clock()-origin
    def ns(a,b):
        val=F()
        call('cuEventElapsedTime',c.byref(val),a,b)
        return round(val.value*1000000)
    common=ns(first,last)
    detail=[[ns(first,x),ns(first,y),ns(x,y),ns(y,last)] for x,y in pairs]
    return dict(begin_ns=begin,submit_ns=submitted,submitted_ns=enqueued,end_ns=end,
                event_ns=common,wall_ns=end-begin,inside_ns=end-submitted,spans=detail)
def consistency(tag,total,spans):
    # Ten event positions. Edges encode t_b - t_a <= upper. Test all intervals simultaneously.
    need(original.ms137.possible(total) and type(spans) is list and len(spans)==4,'common duration')
    m=[[0 if a==b else 10**15 for b in range(10)] for a in range(10)]
    def before(a,b):m[b][a]=min(m[b][a],0)
    def span(a,b,t):
        need(type(t) is int and (t==0 or original.ms137.possible(t)),'event conversion')
        m[a][b]=min(m[a][b],t+2000)
        m[b][a]=min(m[b][a],0,2000-t)
    span(0,9,total)
    for j,v in enumerate(spans):
        need(type(v) is list and len(v)==4 and v[2]>0,'range extent')
        x=2*j+1;y=x+1
        span(0,x,v[0]);span(0,y,v[1]);span(x,y,v[2]);span(y,9,v[3])
    before(2,5);before(6,7)
    dual=tag.startswith('P/')
    if not dual:before(2,3);before(4,5)
    for via in range(10):
        for a in range(10):
            d=m[a][via]
            for b in range(10):
                if d+m[via][b]<m[a][b]:m[a][b]=d+m[via][b]
    need(all(m[i][i]==0 for i in range(10)),'incompatible event order')
    # Only event envelopes. Their intersection does not establish simultaneous instruction issue.
    if not dual:return [0,0]
    lo=hi=0
    for a in (1,5,7):
        lo+=max(0,min(-m[4][0],-m[a+1][0])-max(m[0][3],m[0][a]))
        hi+=max(0,min(m[0][4],m[0][a+1])-max(-m[3][0],-m[a][0]))
    need(0<=lo<=min(hi,m[3][4]),'overlap bound')
    return [lo,min(hi,m[3][4])]
