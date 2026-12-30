"""Mutate the offline evidence; never create, load or launch device code."""
from pathlib import Path
import copy,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import lane_order as study
from stream_protocol import need,read
def reject(f,*args):
    try:f(*args)
    except (ValueError,KeyError,TypeError,IndexError):return 1
    raise AssertionError('accepted bad data')
def tiny():
    q=read(study.FILE);n=0
    for bad in (list(range(15)),[0]*16,list(range(1,17)),[False]+list(range(1,16))):
        n+=reject(study.lb.unit,bad)
    for size in [2,4]:
        a=[sum(study.mark(size,f'{b:04b}',u)for u in range(256))for b in range(16)]
        need(a==a[::-1] and set(a)==set(range(0,169 if size==4 else 113,56)),'label count')
    for keys,val in [(['programs','2_0011','hints'],2),(['families','4','pairs',0,0],'1111'),
                    (['programs','4_1111','spacing',0,0],0),(['marks'],'0'*64),
                    (['programs','4_0000','source'],'f'*64),(['host','changed'],0),
                    (['families','2','neighbors',1],56),(['ops'],1),(['device_runs'],1),
                    (['qualified'],True)]:
        obj=copy.deepcopy(q);p=obj
        for t in keys[:-1]:p=p[t]
        p[keys[-1]]=val
        n+=reject(study.verify,obj)
    t=study.lane_host.expected()
    n+=reject(study.lane_host.check,t.replace('522240','0'))
    n+=reject(study.lane_host.check,t.replace(' 32768 0',' 1 0'))
    return n
def cache(path):
    rows=read(path);n=0
    for key,row in rows.items():
        parts=list(row)
        mask=parts[3].splitlines()
        # Change exactly one printed annotation without changing its instruction bytes.
        i=next(j for j,z in enumerate(mask)if 'OMMA.'in z and '.reuse'in z)
        mask[i]=mask[i].replace('.reuse','',1)
        parts[3]='\n'.join(mask)+'\n'
        n+=reject(study.one,key,parts)
    return n
if __name__=='__main__':
    print('Rejected record changes',tiny(),cache(Path(sys.argv[1])) if len(sys.argv)>1 else 0)
