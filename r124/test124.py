"""Synthetic inputs only. No screen, pilot or duration result from this module can be used for admission."""
from pathlib import Path
from copy import deepcopy
import json,gzip,sys,base64
sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit124 as a,queue124 as bridge
from parents124 import g,rotor,epoch117
from route115 import enc,sha,need
import test107 as old,test113
from test107 import pack,b64,reject
def sources():
    raw=test113.full()
    other=old.test106.full()
    data={113:pack(raw),106:pack(other)}
    d,views=g.assess(data)
    need(len(d['ranked'])==2 and d['selected']['rank'][3]==106 and
         d['ranked'][0]['rank'][:3]==d['ranked'][1]['rank'][:3],'tie')
    solo=g.assess({113:data[113]})[0]
    need(solo['selected']==d['ranked'][1],'one study')
    prior=g.assess({106:data[106]})[0]
    need(prior['selected']==d['selected'],'existing option')
    base,review,marked=old.fake_sources()
    payload=json.loads(gzip.decompress(marked[106]))
    changed=base64.b64decode(payload['validation'])
    sub=json.loads(gzip.decompress(changed))
    need(sub.pop('fixture') is True and sub==json.loads(gzip.decompress(base64.b64decode(raw['validation']))),'same validation')
    output=views['113']
    output['validation']['source_sha256']=sha(changed)
    raw.update(fixture=True,validation=payload['validation'])
    marked[113]=pack(raw);output['source_sha256']=sha(marked[113])
    reject(lambda:g.assess({113:marked[113]}))
    review['113']=output
    selections=[g.join(None,output),g.join(base,output)]
    need(selections[0]['selected']['prefix']['fold']==1 and len(selections[1]['ranked'])==5 and
         selections[1]['selected']['prefix'] is None,'selections')
    alternative=deepcopy(output);alternative['results'].update(advance=False,candidates=[])
    need(g.join(None,alternative)['selected'] is None,'none')
    return marked,review,selections
def trial(n,d,key,prior=None,slow=False):
    doc,records=old.make(n,d,slow,None if prior is None else prior['source'])
    sources={k:[h,sha(enc(['test',k]))] for k,h in d['sources'].items() if k in ('106','113')}
    sources.update({k:[sha(enc(['example',k])),sha(enc(['fixture',k]))] for k in ('105','116')})
    q=doc['paired_queries']
    counts=[[min(w[6],1),min(w[7],1),min(w[6],1),min(w[7],1),int(w[1]==3),int(w[1]==3)] for w in q]
    identity=epoch117.evidence(doc,counts,len(doc['samples'])+5,2)
    doc.update(series=key,prefix=None,identity=identity,screen_records=sources)
    w=d['selected']['prefix']
    if w:
        marks=[[i,rotor.rotation(w["fold"],i),bridge.marker(i),w['copies'],w['bytes'],r[6]+100,r[7]-500]
               for i,r in enumerate(doc['segment']['rows'])]
        doc['prefix']=dict(description=deepcopy(w),marks=marks)
    report=a.check(doc,records,d,key,sources,prior,True)
    need(report['joint']['feasible'] is True and report['kind']=='synthetic_timing','synthetic scope')
    reject(lambda:a.check(doc,records,d,key,sources,prior,False))
    blob=pack(doc)
    report['source']=sha(blob)
    return doc,records,report,b64(blob)
def negative(doc,records,decision,key):
    count=0
    def checked(v):return a.check(v,records,decision,key,doc['screen_records'],None,True)
    def test(v):
        nonlocal count
        count+=reject(lambda:checked(v))
    for i in [0,5,6,11,12,29,30,179,180,359,360,2047]:
        for col in range(7):
            v=deepcopy(doc)
            v['prefix']['marks'][i][col]+=(100000000 if col>4 else 1)
            test(v)
    for name in doc['prefix']['description']:
        v=deepcopy(doc)
        v['prefix']['description'][name]='other'
        test(v)
    for i in [0,1,6,30,2047]:
        v=deepcopy(doc);v['prefix']['marks'].pop(i);test(v)
        v=deepcopy(doc);rows=v['prefix']['marks'];rows[i]=rows[i-1];test(v)
    v=deepcopy(doc);del v['prefix'];test(v)
    v=deepcopy(doc);v['prefix']=None;test(v)
    v=deepcopy(doc);v['prefix']['marks'][3][5]=v['segment']['rows'][3][6]-1;test(v)
    v=deepcopy(doc);v['prefix']['marks'][3][6]=v['prefix']['marks'][3][5];test(v)
    v=deepcopy(doc);v['selection']['selected']['rank'][3]=106;test(v)
    v=deepcopy(doc);v['series']='old';test(v)
    # In this pilot the period is 30 ms. A 41 ms queue delay still fits
    # individual deadlines but cannot be interleaved as below.
    v=deepcopy(doc)
    for row in v['segment']['rows'][0:6:2]:
        row[9]=41000000;row[13]=sum(row[8:13])
    body=v.copy();body.pop('prefix');body.pop('screen_records');body.pop('identity')
    need(g.a.check(body,records,decision,key,None,True)['qualified'] is True,'legacy pilot')
    test(v)
    v=deepcopy(doc);v['identity']['management']-=1;test(v)
    v=deepcopy(doc);v['identity']['observations'][-1][5]=0;test(v)
    v=deepcopy(doc);v['screen_records'].pop('105');test(v)
    v=deepcopy(doc)
    for i,w in enumerate(v['prefix']['marks']):w[1]=rotor.r.rotation(1,i)
    test(v)
    v=deepcopy(doc)
    for i,w in enumerate(v['prefix']['marks']):w[1]=i%30
    test(v)
    return count
def main(pipe):
    key=a.load()
    files,reports,options=sources()
    outcomes=[];failed=0
    for i,choice in enumerate(options):
        doc,logs,first,b=trial(2048,choice,key)
        need(first['qualified'] is True,'pilot')
        if not i and not pipe:failed+=negative(doc,logs,choice,key)
        _,_,slow,_=trial(2048,choice,key,slow=True)
        need(slow['qualified'] is False,'slow')
        long=None
        if i==0:
            doc,logs,second,src=trial(86096,choice,key,first)
            need(second['duration_pass'] and second['all_1800s'],'synthetic complete')
            long=[src,second]
            failed+=reject(lambda:a.check(doc,logs,choice,key,doc['screen_records'],slow,True))
            failed+=reject(lambda:a.check(doc,logs,choice,key,doc['screen_records'],dict(first,source='mismatch'),True))
        outcomes.append(dict(selection=choice,prior=[b,first],duration=long))
    if pipe:
        streams={str(n):[b64(b) for b in v] if n==93 else b64(v) for n,v in files.items()}
        print(enc(dict(test_only=True,files=streams,checks=reports,cases=outcomes)).decode())
    else:print('R124 simulated only. Two fast and two slow pilots, one duration. Rejected',failed)
if __name__=='__main__':
    need(sys.argv[1:] in ([],['--pipe']),'test command')
    main(bool(sys.argv[1:]))
