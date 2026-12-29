"""Counter samples immediately before, within, and after a timed interval.

Read clock-event fields in one NVML call. Only relative times and counter
differences leave memory. Keep unavailable or inconsistent fields explicitly
separate from a zero delta. This auxiliary evidence cannot improve a rate.
"""
import ctypes as c
from time import perf_counter_ns as clock
from policy_probe import Field,unpack,I,P
from stream_protocol import need,number
NAMES=('sw_power','sw_thermal')
FORMAT='clock-field-bracket/1'
FILES=['nvml_observe.py','policy_probe.py','policy_meter.py']
class Capture:
    def __init__(self,watch):
        self.start=watch.t0
        self.handle=watch.h
        self.fn=watch.dll.nvmlDeviceGetFieldValues
        self.fn.argtypes=[P,I,c.POINTER(Field)]
        self.fn.restype=I
        self.times=[]
        self.fields=[[],[]]
    def sample(self):
        x=(Field*2)()
        for i,v in enumerate(x):v.fieldId=74+i
        a=clock()
        rc=self.fn(self.handle,2,x)
        b=clock()
        self.times.append([a-self.start,b-self.start])
        for i,f in enumerate(x):
            self.fields[i].append(dict(rc=rc) if rc else unpack(f,74+i))
    def finish(self):
        return relative(self.times,self.fields)
def relative(times,observed):
    need(len(times)==4 and len(observed)==2,'observations')
    out={}
    for role,seq in zip(NAMES,observed):
        need(len(seq)==4,'counter group')
        x=out[role]={'rc':[r['rc'] for r in seq],'types':[r.get('kind') for r in seq]}
        if all('ns' in r and 'us' in r and r['us']>0 for r in seq):
            x['us']=[r['us']-seq[0]['us'] for r in seq]
            x['ns']=[r['ns']-seq[0]['ns'] for r in seq]
    return dict(version=FORMAT,times=times,values=out)
def audit(meta):
    data=meta['clock_events']
    start=meta['origin_ns'];stop=start+meta['elapsed_ns']
    need(data['version']==FORMAT and set(data)=={'times','values','version'} and set(data['values'])==set(NAMES),'policy fields')
    q=data['times']
    need(len(q)==4 and all(len(r)==2 and all(number(x) for x in r) and r[0]<=r[1] for r in q),'host readings')
    (a,b),(p,r),(s,t),(u,v)=q
    need(0<=a<=b<=start<=p<=r<=s<=t<=stop<=u<=v<=meta['end_ns'],'counter placement')
    if 'checkpoints' in meta:
        cp=meta['checkpoints'];end=19+meta['shots_saved']
        need(meta['samples'][cp[18][1]]['sample_ns']<=a and r<=cp[19][0] and
             meta['samples'][cp[end][1]]['sample_ns']<=s and v<=cp[end+1][0],'inside guard bracket')
    out={}
    for name,x in data['values'].items():
        need(len(x['rc'])==len(x['types'])==4 and all(number(z) for z in x['rc']) and
            all(z is None or number(z) for z in x['types']),'counter status')
        if 'ns' not in x:
            need(set(x)=={'rc','types'},'missing field')
            out[name]=dict(state='unavailable')
            continue
        need(set(x)=={'rc','types','us','ns'} and x['rc']==[0]*4 and all(z in (3,4) for z in x['types']),'counter type')
        us=x['us'];ns=x['ns']
        need(len(us)==len(ns)==4 and all(type(z) is int and abs(z)<2**53 for z in us+ns)
             and us[0]==ns[0]==0,'counter origins')
        ok=all(l<=h for l,h in zip(us,us[1:])) and all(l<=h for l,h in zip(ns,ns[1:]))
        # Host/device timestamp agreement within one millisecond for every pair.
        # Reported deltas stay diagnostic, never replace the host clock.
        for i in range(4):
            for j in range(i+1,4):
                dt=(us[j]-us[i])*1000
                ok &= q[j][0]-q[i][1]-10**6<=dt<=q[j][1]-q[i][0]+10**6
        ok &= ns[3]<=us[3]*1000+10**6 and ns[2]-ns[1]<=(us[2]-us[1])*1000+10**6
        if not ok:out[name]=dict(state='inconsistent')
        else:out[name]=dict(state='reported',inner_ns=ns[2]-ns[1],outer_ns=ns[3],
            inner_reference_us=us[2]-us[1],outer_reference_us=us[3])
    return dict(fields=out,extra_ns=v-a-(stop-start),omitted_ns=stop-start-(s-r))
class Trace:
    """Persist only the cause category of any unreadable PDH entry."""
    def __init__(self,eng,meta):
        self.eng=eng;self.meta=meta
    def reader(self,stack):
        raw=self.eng.reader(stack)
        def poll():
            table=raw()
            bad={}
            for name,(state,_) in table.items():
                if state in (0,1):continue
                kind='compute' if 'compute' in name or 'cuda' in name else 'other'
                if state!=0xc0000bba or kind=='compute':
                    label=kind+'_'+hex(state)
                    bad[label]=bad.get(label,0)+1
            if bad:self.meta.setdefault('unreadable',[]).append(bad)
            return table
        return poll

