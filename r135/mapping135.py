"""Build a frozen per-case choice from reference identities. No device state is inspected."""
from pathlib import Path
import sys
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parent))
from scan135 import anchors,need,wire,digest
import mask135 as m
def lookup():
    data,domain=m.source()
    plan=m.validate()
    primary,alternate=plan['primary'],plan['secondary']
    identities={k:{h:alternate if h in plan['exceptions'] else primary for h,n in items}
                for k,items in data['uses'].items()}
    def pick(stage,h,state):
        if state in ('keep','plus','minus'):
            need(stage in ('105','116'),'nonempty C')
            return None
        need(state in ('clear','full') and stage in identities and h in identities[stage],'unknown target')
        return identities[stage][h]
    return pick
def ordered():
    pick=lookup()
    src,ip,model=anchors()
    pl=src.split.plan.axes()
    rows={k:[(r[-1],r[6]) for r in s] for k,s in [('105',src.a.p.schema()['cases']),('116',src.a.aux.frozen()['rows'])]}
    for k in ('basis','partial'):rows[k]=[(r[-1],'clear') for r in pl[k]['order']]
    rows['profile']=[(h,'clear') for h in pl['trial']['outputs']]
    x,_=m.source()
    need(len(rows['profile'])==9 and
          list(pl['trial']['outputs'])==src.a.s.p.schema()['outputs']==src.a.t.p.schema()['outputs'],'screen set')
    results={}
    for k,items in rows.items():
        valid=Counter(h for h,s in items if s in ('clear','full'))
        need(valid==dict(x['uses'][k]),'fixed references')
        results[k]=[pick(k,h,s) for h,s in items]
    return results
def test():
    table=ordered()
    values=Counter(z for k,v in table.items() if k!='profile' for z in v)
    need(values=={123:1583,118:66,None:1170} and table['profile']==[123]*9,'schedule')
    pick=lookup()
    for args in [('105','0'*64,'clear'),('profile','0'*64,'full'),('basis',None,'keep'),('other','',None)]:
        try:pick(*args)
        except ValueError:continue
        raise AssertionError('invalid case')
    data,_=m.source()
    outcomes=0
    for stage,rows in data['uses'].items():
        for h,n in rows:
            token=pick(stage,h,'clear')
            for j,values in enumerate(data['outputs'][h]):
                for byte,count in values:
                    # Correct byte, stale device byte, missing host byte, then both absent.
                    for leave_device in (False,True):
                        device=token if leave_device else byte
                        for leave_host in (False,True):
                            host=byte^255 if leave_host else device
                            need((host==byte)==(not leave_device and not leave_host),'return model')
                            outcomes+=1
    return digest(wire(table)),outcomes
if __name__=='__main__':print('CPU mapping',*test())
