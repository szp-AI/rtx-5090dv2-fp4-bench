"""Positive controls from 12 previously public measurements. Only relative times."""
from pathlib import Path
import sys,gzip,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from span108 import ROOT,HERE,need,sha,enc,minimum,band,seal
H57='d3094041419684018e02147de3d9a2a49eee0812015cde9c0e9046ce6eb4c63e'
ARCHIVE='a08bd42d20b4420ac121307f65f6a2d072649026dfcda6d503ca56ffe114febd'
seal(57,H57)
sys.path.insert(0,str(ROOT/'r57'))
import bounds as b,extract
def original(path):
    need(extract.parent_hash==ARCHIVE,'archive version')
    doc=extract.read(path)['count']
    need(doc['metrics'][-1]=='sm__inst_executed_pipe_tensor.sum','signal')
    result=[]
    for tag in extract.tags:
        data=b.load(tag)['count']
        runs=sorted((r for r in doc['rows'] if r['tag']==tag),key=lambda r:r['rep'])
        need([q['rep'] for q in runs]==[0,1,2] and len(data)==3,'repetitions')
        for q,(steps,marks) in zip(runs,data,strict=True):
            need(extract.one(q)==[steps,marks],'linked parent')
            result.append(round(q['ms']*10**6))
    return result
def replay(events):
    need(len(events)==12,'events')
    controls=[]
    for j,tag in enumerate(extract.tags):
        for i,(bins,marks) in enumerate(b.load(tag)['count']):
            b.check(bins,marks,'count')
            span=max(map(sum,marks))*32
            bound=minimum([v[0] for v in bins],[v[3] for v in bins])
            floor=bound['required_ns'];evt=events[3*j+i]
            need(band(floor,span)==band(floor,evt)=='inside' and span<=evt,'timing')
            controls.append(dict(algorithm=tag,repetition=i,event_ns=evt,marker_ns=span,bounds=bound,
                event_margin_ns=evt-floor,marker_margin_ns=span-floor))
    return dict(parent=ARCHIVE,r57=H57,existing_events=controls,added_device_runs=0)
if __name__=='__main__':
    dest=HERE/'history108.json'
    if len(sys.argv)==3 and sys.argv[1]=='--write':
        events=original(Path(sys.argv[2]))
        with dest.open('xb') as f:f.write(enc(replay(events))+b'\n')
    elif sys.argv[1:]==['--verify']:
        events=[q['event_ns'] for q in json.loads(dest.read_bytes())['existing_events']]
    elif len(sys.argv)==3 and sys.argv[1]=='--original':events=original(Path(sys.argv[2]))
    else:raise ValueError('historical mode')
    d=replay(events)
    need(enc(d)+b'\n'==dest.read_bytes(),'control bytes')
    checks=d['existing_events']
    print('Archived controls',len(checks),'minimum event and marker margins',
        min(z['event_margin_ns'] for z in checks),min(z['marker_margin_ns'] for z in checks))
