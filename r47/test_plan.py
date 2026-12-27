"""Checks on the host result, independent of the vendor runtime."""
from pathlib import Path
import sys,copy
sys.path.insert(0,str(Path(__file__).resolve().parent))
from audit import source,table
x=source()
result=table(x)
n=0
def reject(*parts):
    global n
    trial=copy.deepcopy(x)
    k=trial
    for path in parts[:-2]:k=k[path]
    if parts[-1] is None:del k[parts[-2]]
    else:k[parts[-2]]=parts[-1]
    try:table(trial)
    except (TypeError,ValueError,IndexError,KeyError):
        n+=1
        return
    raise AssertionError(parts)
for name,value in [('device_capture',True),('availability_image',True),('availability_image',0),
    ('chip','other'),('source','0'*64),('library','0'*64),('extra',True),('metrics',{})]:reject(name,value)
reject('metrics','R',x['metrics']['T'])
reject('metrics','B',x['metrics']['X'])
for mode in x['plans']:
    reject('plans',mode,None)
    reject('plans',mode,'info','R',None)
    reject('plans',mode,'info','B',4,['warp sync'])
    reject('plans',mode,'info','T',1,'gpc_cycle')
    reject('plans',mode,'info','F',4,['cta barrier'])
    reject('plans',mode,'info','X',4,['cta barrier'])
    reject('plans',mode,'info','V',0,'sm')
    reject('plans',mode,'info','I',2,True)
    for key,val in [('EATRB',None),('EATRB',[True,1]),('EATRB',[3,True]),('EATRB',[2,512]),
                    ('BTRAE',[4,2000]),('EATRB',[0,1776]),('EATM',[-1,1776]),
                    ('EATRPWI',[1,500]),('EATRILM',[1,2200]),('MLIRTAE',[1,2000]),
                    ('EATRL',[1,2400]),('EATRP',[1.0,2222]),('EVRAB',[3,-1]),('EA',[1,2,3]),
                    ('EARPWI',[7,2000]),('EATP',[2,0]),('EATRBPWI',[1,1000])]:
        reject('plans',mode,'rows',key,val)
print('PASS rejected',n)
