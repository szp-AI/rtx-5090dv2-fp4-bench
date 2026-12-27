"""Mutation checks on a copy of the sanitized evidence. No device or DLL access."""
from pathlib import Path
import sys,copy
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from audit_lt import read,audit,manifest,need,NS
def main():
    manifest()
    d=read(root/'measurements.json.gz')
    summary=audit(d)
    need(not summary['continuous_1800s_pass'],'no long trial')
    errors=[]
    def reject(label,fn):
        q=copy.deepcopy(d);fn(q)
        try:audit(q)
        except (ValueError,IndexError,TypeError,KeyError):errors.append(label);return
        raise AssertionError('accepted bad evidence '+label)
    for name,v in [('version',1100),('complete',False),('scored',True),('seen',False),
              ('library','0'*64),('checker','0'*64),('nvrtc','0'*64),('group',1),
              ('algorithm_budget',0),('reason','interrupted'),('choice','smoke'),('layout','xx')]:
        reject(name,lambda q:q.update({name:v}))
    for key in ['checks','readbacks','controls','windows','inputs','samples']:
        if key!='samples':reject('drop '+key,lambda q:q[key].pop())
        reject('swap '+key,lambda q:q[key].reverse())
    reject('trim sensors',lambda q:q.update(samples=q['samples'][:11]))
    reject('drop last sensor',lambda q:q['samples'].pop())
    reject('remove 38 final sensors',lambda q:q.update(samples=q['samples'][:-38]))
    reject('plausible power substitution',lambda q:q['samples'][-2][1].update(W=333.888))
    need(summary['observer_coverage'] is None,'coverage overclaim')
    reject('pick',lambda q:q['selection'].update(square=-1))
    reject('different source',lambda q:q['code'].update({'fixture.py':'a'*64}))
    reject('poison',lambda q:q['checks'][-1].update(words=1))
    reject('index',lambda q:q['checks'][-1]['plan'].update(index=-1))
    reject('compressed size',lambda q:q['checks'][0]['plan'].update(packed=0))
    reject('extra record',lambda q:q['windows'].append(q['windows'][-1]))
    reject('missed control',lambda q:q['controls'].clear())
    for key,v in [('words',0),('ops',1),('nonzero_ops',0),('n',128),('scale',[0,0]),
                  ('lengths',[0]*5),('mask_counts',[0]*6),('zero_words',0),
                  ('int64_checks',0),('sha256',['x']*5),('seed',0)]:
        reject('wrong '+key,lambda q:q['inputs'][0].update({key:v}))
    reject('repeated output',lambda q:q['inputs'][1]['sha256'].__setitem__(4,q['inputs'][0]['sha256'][4]))
    reject('missing first group',lambda q:q['windows'][0]['batches'].pop())
    reject('short window',lambda q:q['windows'][-1]['batches'].pop())
    for key,v in [('role','prime'),('kind','smoke'),('seed',0),('start',0),('end',166*NS),
                  ('requested_ns',NS),('groups',30),('event_tops',0),('wall_tops',0)]:
        reject(key,lambda q:q['windows'][-1].update({key:v}))
    for j in range(4):
        reject('batch '+str(j),lambda q:q['windows'][-1]['batches'][0].__setitem__(j,0))
    reject('energy',lambda q:q['windows'][-1]['meter'][0].__setitem__(2,1))
    reject('meter gap',lambda q:q['windows'][-1]['meter'].pop())
    reject('meter ordering',lambda q:q['windows'][-1]['meter'].reverse())
    for k,v in [('W',-1),('limit',450),('C',68),('flags',8),('clock',0),('util',110)]:
        reject('meter '+k,lambda q:q['windows'][-1]['meter'][1][3].update({k:v}))
    for k,v in [('other_engines',36),('other_compute',2),('util',50),('C',62),('W',171)]:
        reject('initial '+k,lambda q:q['samples'][0][1].update({k:v}))
    need(len(errors)==len(set(errors)) and audit(d)==summary,'regression isolation')
    print('PASS',len(errors)+1,'including',len(errors),'rejected mutations')
if __name__=='__main__':main()
