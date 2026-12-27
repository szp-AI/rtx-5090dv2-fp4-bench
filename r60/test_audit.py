"""Host-only failure controls without compiler or numerical dependencies."""
import sys,json,copy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit as a
from audit import need
def rejected(f,*args):
    try:f(*args)
    except ValueError:return 1
    raise AssertionError('fault was accepted')
def tests():
    total=0
    pairs=a.get('issue.json.gz')
    for i,j,v in [(0,0,-1),(1,0,0.5),(2,1,999),(3,1,None)]:
        p=copy.deepcopy(pairs);p[i][0][j]=v;total+=rejected(a.issue.aggregate,p)
    total+=rejected(a.issue.aggregate,pairs[:-1])
    doc=a.get('host.json.gz')
    for k,st in [('TR',1),('EATY',2),('IY',2),('EAVR',1)]:
        d=copy.deepcopy(doc);d['extra'][k][1][0]=st;total+=rejected(a.hostplan.verify,d)
    d=copy.deepcopy(doc);d['device_run']=True;total+=rejected(a.hostplan.verify,d)
    d=copy.deepcopy(doc);d['pairs']['R'].pop();total+=rejected(a.hostplan.verify,d)
    g=a.rebuild.recorded()
    keep=a.retained(g[-1],True)
    for key,val in [('registers',41),('stack',1),('loads',1),('stores',1),('case',[4,32,'0000'])]:
        p=copy.deepcopy(keep);p[0][key]=val;total+=rejected(a.retained,p,True)
    for key,val in [('destinations',[1,1,1,1]),('pads',2),('mma',0),('other',10)]:
        p=copy.deepcopy(keep);p[0]['loops'][0][key]=val;total+=rejected(a.retained,p,True)
    total+=rejected(a.retained,keep[:-1]+[keep[0]],True)
    for p in [[4,0,8,'unknown','0132'],[4,0,32,'paired','0211'],[8,12,32,'fixed','0213']]:
        total+=rejected(a.four60.four,*p)
    for key,val in [('errors',1),('words',0),('rounds',1234)]:
        x=a.get('ref510.json');x['samples'][1][key]=val;total+=rejected(a.cpu,x,510,5)
    v=a.study()
    need(total==27 and v['study']['candidate_device_runs']==0,'tests')
    print(json.dumps(dict(rejected=total,device_run=False)))
if __name__=='__main__':tests()
