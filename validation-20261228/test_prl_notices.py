"""No calls to a miner or pool. Check parser and left-open window semantics."""
from pathlib import Path
import copy,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import prl_notices as n
from stream_protocol import read,need
def reject(fn,*args):
    try:fn(*args)
    except (ValueError,TypeError,KeyError,IndexError):return 1
    raise AssertionError('accepted invalid report')
def tests():
    text='WARN pool session ended with {} submit(s) unresolved: {} awaiting ACK, {} awaiting writer notice; outcomes may be unknown, no replay'
    total=0
    for x in range(11):
        for y in range(11):
            if x+y:need(n.nr.parse(text.format(x+y,x,y))==['unknown',x,y],'warning')
            total+=reject(n.nr.parse,text.format(1+x+y,x,y))
    total+=reject(n.nr.parse,text.format(0,0,0))
    total+=reject(n.nr.parse,text.format(1,0,1).replace('no replay','different'))
    for t,k in [('authorize failed: timed out waiting for response','auth_timeout'),
                ('authorize failed: connection closed','auth_closed'),('pool closed connection','closed'),
                ('socket error','other')]:
        need(n.nr.parse('ERROR '+t)==[k,0,0],'error class')
    need(n.nr.parse('WARN other')==['warning',0,0] and n.nr.parse('INFO unrelated')is None,'unrelated')
    class Empty:
        def interval(self,u,v):
            return dict.fromkeys(['accepted','confirmed','errors','closed','stale','invalid'],0)
    allrows=[[t,'unknown',t%2,1]for t in range(10)]
    for left in range(9):
        for right in range(left+1,10):
            z=n.account(Empty(),allrows,left,right)
            count=right-left
            odd=(right+1)//2-(left+1)//2
            need(z['writer']==z['unknown']==count and z['ack']==odd and z['optimistic']==count+odd
                 and z['accepted']==z['confirmed']==0,'left-open unknowns')
    for t in range(1,86401):
        v=n.target(t)
        need((v-1)*n.UNIT<n.LIMIT*t<=v*n.UNIT,'integer minimum')
    baseline=read(n.FILE)
    for keys,bad in [(('settlement',),True),(('unit',),10**12),(('rows','sample3','optimistic'),353),
            (('rows','fixed','confirmed'),2634),(('rows','recovery','need'),3836),
            (('rows','recovery','writer'),0),(('rows','sample3','auth_timeout'),4),
            (('incident','profile',1,4),5),(('incident','resolution_seconds',),0),
            (('incident','thresholds',3,1),0),(('incident','low_samples'),1)]:
        d=copy.deepcopy(baseline);p=d
        for key in keys[:-1]:p=p[key]
        p[keys[-1]]=bad
        total+=reject(n.verify,d)
    return [86400,45,total]
if __name__=='__main__':print('Thresholds, boundary cases, invalid inputs:',tests())
