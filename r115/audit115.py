"""Attach joint event feasibility and, when selected, the timed receiver to the frozen R107 accounting."""
from pathlib import Path
import sys,json,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
import route115 as g,order115 as order,bridge115 as bridge
from route115 import need,enc,sha,a,f,HERE,ROOT
CODE=['route115.py','order115.py','bridge115.py','audit115.py','run115.py']
def policy():
    reference=(HERE/'order115.json').read_bytes()
    need(sha(reference)=='f7a8771a835bf539a4a60711003d7638f7dedcfde5ca83b0e047bfcf0bd734b9','order example')
    return dict(prior=a.load_policy(),locks=g.LOCKS,
        sources={k:sha((HERE/k).read_bytes()) for k in CODE},joint=dict(permille=1,pad_ps=2000000,regression=sha(reference)),
        family=g.family(),returns=[g.describe(tag) for tag in g.p.NEW],domain=g.checks.a.validate(),
        ring=f.D,rotation=30,required=True,rank='worst total, wall, launches, study, label',shared_pilot_limit=1)
def load():
    data=(HERE/'policy115.json').read_bytes()
    need(enc(policy())+b'\n'==data,'published policy')
    return sha(data)
def match(proof,expected,rows):
    if expected is None:
        need(proof is None,'unexpected readings')
        return None
    need(set(proof)=={'description','marks'} and enc(proof['description'])==enc(expected) and
         enc(g.describe(expected['label']))==enc(expected),'reader')
    marks=proof['marks'];n=len(rows);amount=expected['bytes'];count=expected['copies']
    need(type(marks) is list and len(marks)==n,'receipt count')
    total=0;last=0
    for i,(row,mark) in enumerate(zip(rows,marks,strict=True)):
        need(len(mark)==7 and all(type(x) is int and 0<=x<2**53 for x in mark)
           and mark[:5]==[i,i%30,bridge.marker(i),count,amount],'chronological record')
        lo,hi=mark[5:]
        need(max(row[6],last)<=lo<hi<=row[7],'ordered writer timing')
        total+=hi-lo;last=row[7]
    return dict(label=expected['label'],copies=count*n,checked_bytes=n*amount,check_ns=total,records=n,
          marks=sha(enc(marks)),rotation_count=min(n,30))
def check(doc,records,decision,key,previous=None,simulated=False):
    body=doc.copy();proof=body.pop('prefix');host=body['mode']=='rehearsal'
    bounded=None if host else decision['selected']
    if host:
        need(decision is None and proof is not None,'host demonstration')
        expected=g.describe(proof['description']['label'])
    else:
        need(bounded is not None and bounded==decision['ranked'][0],'selected')
        expected=bounded['prefix']
        if expected is not None:
            need(enc(bounded['executable'])==enc(g.r.identity(106,'c31')) and
                 bounded['rank'][3:]==[113,expected['label']],'evidence type')
    result=a.check(body,records,decision,key,previous,simulated)
    rows=body['segment']['rows']
    result['prefix']=match(proof,expected,rows)
    result['joint']=None if host else order.require(rows,body['segment']['decisions'][-1])
    return result
def evaluate(blob,plans,raw,decision,key,prior=None):
    buf=gzip.decompress(blob)
    doc=json.loads(buf)
    need(enc(doc)==buf,'canonical bytes')
    _,_,records=f.assemble(plans,raw,doc['mode'])
    verdict=check(doc,records,decision,key,prior)
    verdict['source']=sha(blob)
    return verdict
if __name__=='__main__':
    need(sys.argv[1:] in (['--write'],['--verify']),'mode')
    if sys.argv[1]=='--write':
        with (HERE/'policy115.json').open('xb') as out:out.write(enc(policy())+b'\n')
    print('R115 review',load())
