"""CPU exercise of the scheduling and PM association code using in-memory mock callbacks."""
from pathlib import Path
import sys,math,contextlib,io
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan103 as p,measure103 as m
from plan103 import need
class Mock:
    def __init__(self,fault=None,cap=1536):
        self.events=[]
        self.fault=fault
        self.cap=cap
        self.sequence=[]
        self.calls=0
        self.active=False
    def batch(self,*row,before=None,after=None):
        need(not self.active,'previous profile still running')
        if before:before()
        need(self.active==(row[0]=='pm'),'unpaired pm')
        self.sequence.append(list(row))
        if after:after()
        return dict(event_ns=122924001+len(self.sequence))
    def verify_inputs(self):
        need(not self.active,'after final')
        return ['test']
    def begin(self):
        need(not self.active,'started twice')
        self.events.append(('start',len(self.sequence)))
        self.active=True
    def end(self):
        need(self.active,'not started')
        self.events.append(('end',len(self.sequence)))
        self.active=False
    def sample_pm(self,api,host,arr,config,execute,item,period,duration):
        self.calls+=1
        cap=self.cap
        target=max(p.PERIOD,math.ceil((duration*1.2+1.5)*1e6/(cap-4)/8000)*8000)
        resize='PM resize '+str(target)
        if period<target:raise RuntimeError(resize)
        need(period==target,'period')
        f=self.fault
        if f=='another' and self.calls==2:raise RuntimeError('PM resize 200000')
        if f=='mode':item=(item[0],4080,4)
        if f=='driver':raise RuntimeError('read failure')
        ms,a,b=execute(*item,self.begin,self.end)
        if f=='late':raise RuntimeError('PM resize 200000')
        if f=='twice':execute(*item,self.begin,self.end)
        n=math.ceil(ms*1e6/period)
        data=[[0,-period,0,0,0,0]]
        for i in range(n):
            mass=(i+1)*p.TOTAL//n-i*p.TOTAL//n
            data.append([(i-1)*period,i*period,74000000,71360000,mass*1.0,mass+1])
        raw=dict(tag=item[0],period=period,grid=4080,warps=2,ms=ms,marker=a,marker_offset=b,pm=data,
            capacity=cap,bytes_asked={cap:69747712},completed=len(data),populated=len(data),overflow=0,reason=2)
        if f=='gap':data[2][0]+=1
        if f=='start':data[0][4]=1
        if f=='drop':data[3][4]-=1
        if f=='wrong':raw['tag']='invalid'
        if f=='ms':raw['ms']+=0.000001
        if f=='flag':raw['overflow']=1
        if f=='partial':raw['completed']-=1
        if f=='timer':raw['marker_offset']=0
        return raw
def suite(fault=None,cap=1536):
    mck=Mock(fault,cap)
    recipe=p.plan()
    doc=dict(rows=[],profiles=[])
    with contextlib.redirect_stdout(io.StringIO()):
        m.sequence(mck,doc,recipe,mck,None,(None,None,None))
    need(doc['final_inputs']==['test'] and len(doc['profiles'])==96,'mock')
    need(recipe['schedule']==mck.sequence,'double execution')
    want=[]
    for i,s in enumerate(doc['profiles']):
        ordinal=9+3*i
        want.extend([('start',ordinal),('end',ordinal+1)])
        need(s['ordinal']==ordinal and s['event_ns']==doc['rows'][ordinal]['event_ns'] and s['reversed'],'key')
    need(want==mck.events and mck.calls==96+(cap!=1536),'pairs')
if __name__=='__main__':
    for cap in (1536,1152,896,768,640,512):suite(cap=cap)
    faults=['another','late','twice','mode','driver','gap','start','drop','wrong','ms','flag','partial','timer']
    for f in faults+[None]:
        try:suite(f,1536 if f else 384)
        except (RuntimeError,ValueError):continue
        raise AssertionError(f)
    print('CPU-only mock. Six usable capacities, 576 profiles, 14 expected failures.')