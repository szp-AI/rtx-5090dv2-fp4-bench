"""Audit paired launches, warmups and complete 21 s windows, offline."""
from build_or4 import PAIR,TAG,or_work,binding,fixture,QSEEDS
from k780_audit36 import split_valid,measure,read,D,check,OPS,WORDS,N,IM,wire
from observed_run import sha
import json,math,sys,hashlib
from fractions import Fraction as F
from collections import Counter
def audit_pair(name='or4',rebuild=True):
    root=D/name
    w=json.loads(root.with_suffix('.watch.json').read_bytes())
    check(w['completed'] and not w['fault'] and all(row[1]==0 for row in w['samples']) and
          any(row[-1] for row in w['samples']),'observer')
    end=read(root/'end.json.gz')
    check(end['all_done'] and end['status']=='complete','incomplete')
    z=read(root/'q.json.gz')
    old=read(root/'manifest.json.gz')
    check(all(old[k]==z[k] for k in ['images','plan','device','contracts','queue','pins']),'manifest')
    check(z['completed'] and z['layout_pass'] and set(z['images'])==set(PAIR),'status')
    check(z['device']['limit']==400 and z['device']['sm']==170,'card')
    pins={'q0':IM['q0']['cubin_sha256'],TAG:'6ee2a9d3573eda757ad2d01a3c148b1b690f45ae8cef15c7e3ec102a1723f649'}
    check(all(z['images'][t]['cubin_sha256']==pins[t] and
              z['images'][t]['resident_ctas']==(3 if t=='q0' else 4) for t in PAIR),'image')
    p=z['plan']
    prev=[read(D/r/'q.json.gz')['plan'] for r in ['raw','attempt1']]
    check(len(p['seeds'])==len(set(p['seeds']))==len(p['bindings'])==14 and
          all(not set(r['seeds']) & set(p['seeds']) for r in prev),'repeat')
    check(len(p['orders'])==12 and all(r==s[::-1] and tuple(r) in (PAIR,PAIR[::-1]) for r,s in p['orders'])
          and Counter(s[0][0] for s in p['orders'])=={k:6 for k in PAIR},'short balance')
    check(p['steady']==[list(PAIR),list(PAIR[::-1])],'ABBA')
    binding()
    if rebuild:
        for s,x in zip([None]+list(map(int,p['seeds'])),[p['layout']]+p['bindings'],strict=True):
            check(fixture(s)[0][1]['wire36']==x,'host reconstruction')
    spec=[('layout',None,None,t) for t in PAIR]
    spec+=[('full' if j<12 else 'steady_input',j,None,t) for j in range(14) for t in p['orders'][j%12][0]]
    spec+=[('joint',j,side,t) for j,pair in enumerate(p['orders']) for side,seq in enumerate(pair) for t in seq]
    check(len(z['checks'])==30 and len(z['rows'])==48,'coverage')
    last=0
    for v,(phase,j,side,tag) in zip(z['checks']+z['rows'],spec,strict=True):
        check((v['phase'],v['j'],v['side'],v['tag'])==(phase,j,side,tag),'order')
        b=p['layout'] if j is None else p['bindings'][j]
        n=1 if j is None else N
        wire.verify_record(b,v['inputs'],v['expected'],n)
        check(v['binding_sha256']==b['binding_sha256'] and v['cubin']==pins[tag] and v['work']==or_work(tag,n)
              and v['launches']==1 and v['n']==n and v['ok'] and v['canaries'] and v['errors']==0
              and v['words']==WORDS and v['got']==[b['output']],'integrity')
        check(all(v[k]['limit']==400 and v[k]['C']<70 and not v[k]['reasons']&232 for k in ['telemetry_before','telemetry_after']),'safety')
        if side is not None:
            check(last<v['begin_ns'] and v['end_ns']-v['begin_ns']==v['wall_ns'] and min(v['event_ns'],v['wall_ns'])>=10**7,'short time')
            last=v['end_ns']
    rows=[]
    words=78*WORDS
    for i,seq in enumerate(p['steady']):
        for t in seq:
            v=read(root/f'long_{i}_{t}.json.gz')
            split_valid(v)
            b=p['bindings'][12+i]
            check(v['tag']==t and v['side']==i and v['j']==12+i and v['cubin']==pins[t] and v['n']==N and
                  v['binding_sha256']==b['binding_sha256'] and v['work']==or_work(t,N),'long binding')
            blocks=v['blocks']; warm=v['warm_batches']; count=len(blocks)*4
            check(v['batch']==4 and v['stride']==WORDS*4+32768 and blocks[0][0]>last and
                  blocks[warm-1][1]-blocks[0][0]>=1500000000 and v['launches']==(len(blocks)-warm)*4 and
                  all(s<e and dt>0 for s,e,dt in blocks) and all(y[0]>=x[1] for x,y in zip(blocks,blocks[1:])),'blocks')
            last=blocks[-1][1]
            check(blocks[warm][0]==v['begin_ns'] and last==v['end_ns'] and last-v['begin_ns']==v['wall_ns']>=20*10**9
                  and sum(x[2] for x in blocks[warm:])==v['event_ns'],'timestamps')
            ck=v['readback']
            check(ck['ok'] and ck['errors']==[0]*count and ck['words']==count*WORDS and
                  ck['canary_pairs']==count and ck['expected']==b['output'],'readback')
            words+=count*WORDS
            a=measure(v['meter'])
            check(abs(v['meter']['a']-v['begin_ns'])<50*10**6 and -10**7<=last-v['meter']['b']<1200000000,'meter')
            a['agree']=bool(a['consistent'] and abs(a['endpoint_W']/a['trailing_W']-1)<=.05)
            rows.append(dict(tag=t,side=i,wall_ns=v['wall_ns'],event_ns=v['event_ns'],launches=v['launches'],
                       warm_launches=warm*4,power=a,wall_TOPS=v['launches']*OPS/v['wall_ns']/1000,
                       event_TOPS=v['launches']*OPS/v['event_ns']/1000))
    check(last<end['finish'] and end['safety']['limit']==400,'end')
    score=[]
    for label,d in [('short',z['rows']),('steady',rows)]:
        for side in (0,1,None):
            for clock in ['wall_ns','event_ns']:
                ratios={}
                for t in PAIR:
                    a=[r for r in d if r['tag']==t and (side is None or r['side']==side)]
                    ratios[t]=F(OPS*sum(x['launches'] for x in a),sum(x[clock] for x in a)*1000)
                gain=ratios[TAG]/ratios['q0']-1
                score.append(dict(period=label,side=side,clock=clock,TOPS={k:float(x) for k,x in ratios.items()},
                            gain_pct=float(100*gain),above_target=ratios[TAG]>=3352,above_screen=ratios[TAG]>F('2311.78'),
                            gain_above_screen=gain>F('0.02244')))
    return dict(windows=rows,scores=score,readbacks=words//WORDS,words=words,word_errors=0,rebuilt=rebuild,
                samples=len(w['samples']),new_mixed=max(x[3] for x in w['samples']),elapsed_s=end['finish']/1e9,
                raw_sha256={x.name:sha(x) for x in root.glob('*.gz')},watch_sha256=sha(root.with_suffix('.watch.json')))
if __name__=='__main__':
    doc=audit_pair(rebuild='--quick' not in sys.argv)
    if doc['rebuilt']:(D/'or4.audit.json').write_text(json.dumps(doc,indent=2),encoding='utf8')
    print('verified',doc['words'],'errors',doc['word_errors'],'observer',doc['samples'],doc['new_mixed'])
    for x in doc['windows']:print(x['side'],x['tag'],round(x['wall_TOPS'],4),x['power']['agree'])
    for x in doc['scores']:
        if x['side']==None:print(x['period'],x['clock'],x['TOPS'],x['gain_pct'])
