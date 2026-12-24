"""Recompute the published K780 tests on a CPU. No third party libraries or CUDA."""
from collections import Counter,defaultdict
from itertools import permutations
from pathlib import Path
import json,statistics as st, re, math

HERE=Path(__file__).resolve().parent
OPS=2*5440*10240*65536
SPLIT='M80N128_p4s2r1i0_two'

def need(x,why):
    if not x: raise ValueError(why)

def sha(x):
    need(re.fullmatch('[0-9a-f]{64}',x),'invalid SHA-256')

def reference(r):
    names=set(r['images'])
    need(names=={'PL30','PL33','upstream'} and OPS==r['ops_per_launch'] and r['launches_per_batch']==5,'workload')
    need(len(r['blocks'])==160 and len({(s,b) for s,b,_ in r['blocks']})==160,'duplicate or missing blocks')
    need(set(Counter(s for s,b,_ in r['blocks']).values())=={20},'incomplete inputs')
    need(len(r['rebuilds'])==7 and sum(x[-1] for x in r['rebuilds'])==128,'rebuild coverage')
    ref=defaultdict(list)
    for s,b,orders in r['blocks']:
        need(len(orders)==6 and {tuple(x[0] for x in o) for o in orders}==set(permutations(names)),'unbalanced positions')
        for o in orders:
            for label,ms,wall in o:
                need(0<ms<100 and 0<wall<1,'bad batch')
                ref[label].append((s,ms,wall))
    def rate(n):
        a=ref[n]
        return OPS*len(a)/sum(x[1] for x in a)/1e9
    for n in sorted(names):
        wall=OPS*5*len(ref[n])/sum(x[2] for x in ref[n])/1e12
        print('reference',n,'launches',len(ref[n])*5,'event %.6f  host %.6f  delta %+.5f%%'%(rate(n),wall,100*(rate(n)/rate('upstream')-1)))

def images(r,ref):
    b=r['profiles']
    need({m['K'] for m in r['verify']}=={8192,16384,32768,65536},'K coverage')
    for x in r['verify']:
        need(x['range_ok'] and x['stop_ok'] and x['profiles']==len(b) and x['all_words']==16384 and x['cpu_words']==512,'correctness record')
        sha(x['digest'])
    splits=[n for n in b if n.startswith(SPLIT+'_')]
    hashes={n:[a for label,a in r['builds'] if label==n] for n in b}
    need(sum(map(len,hashes.values()))==len(r['builds']),'unknown build')
    for n,m in b.items():
        a=m['compile_audit']
        for key in ('unit_sha256','ptx_sha256','cubin_sha256'):sha(a[key])
        sha(m['text_sha256'])
        need(hashes[n][0]==a and a['unit_sha256']==m['code_sha256'] and m['module_input_sha256']==a['cubin_sha256'],'image binding')
        need(m['warps']*32==m['active']*m['nt'],'residency')
        if n in splits:
            need(n.endswith(m['text_sha256'][:12]),'function identifier')
            need(all('-no-cache' in h['options'] and h['unit_sha256']==a['unit_sha256'] for h in hashes[n]),'split options')
    need(len({b[n]['code_sha256'] for n in splits})==1,'split inputs')
    same=sorted(n for n,h in ref['images'].items() if b[n]['module_input_sha256']==h)
    print('verified records',len(b),'same binaries as reviewed input',same)
    for n in splits:
        m=b[n]
        key=[m['regs'],m['code_sha256'],m['compile_audit']['ptx_sha256'],m['text_sha256'],m['text_bytes']]
        print('variant',n[-12:],'regs',m['regs'],'builds',len(hashes[n]),'seen in review',key in [e[:-1] for e in ref['rebuilds']])
    if r.get('mode')!='shared':need(r['negative_control'],'truncation test')

def compare(tests,profiles):
    table=defaultdict(list)
    for trial in tests:
        sha(trial['trace'])
        need(trial['ops']==OPS,'wrong operation count')
        orders=defaultdict(list)
        for i,n,ms,num,clk,temp,w,reason,cap in trial['rows']:
            need(0<ms<550 and cap==400 and temp<70 and n in profiles and num in [1,2,3],'event or telemetry')
            orders[i].append(n)
        names=tuple(sorted(orders[0]))
        need(len(set(names))==len(names) and all(sorted(o)==list(names) for o in orders.values()),'permutation')
        need(all(len(set(Counter(col).values()))==1 and len(set(col))==len(names) for col in zip(*orders.values())),'position bias')
        if len(names)<=3:
            freq=Counter(tuple(o) for o in orders.values())
            need(len(freq)==math.factorial(len(names)) and len(set(freq.values()))==1,'missing permutation')
        table[names].append(trial)
    for names,group in table.items():
        labels=list(names)
        if 'upstream' in labels:
            labels.remove('upstream')
            labels.insert(0,'upstream')
        def speed(tests,n):
            rows=[x for t in tests for x in t['rows'] if x[1]==n]
            return OPS*sum(x[3] for x in rows)/sum(x[2] for x in rows)/1e9
        print('inputs',len(group),'launches',sum(x[3] for t in group for x in t['rows']))
        for n in labels:
            delta=lambda g: 100*(speed(g,n)/speed(g,labels[0])-1)
            v=[delta([u]) for u in group]
            print(n,'event %.4f  pooled delta %+.4f%%  input range [%+.3f, %+.3f] %%'%(speed(group,n),delta(group),min(v),max(v)))

def arithmetic(data):
    need(data['lane_checks'] and data['N']==2048 and data['blocks']==1360 and data['threads']==128,'control coverage')
    rate={}
    def ops(m):
        fp=m['inst'] in ('mx4','nv4','ue8')
        pure=m['inst']=='dp4a'
        step=128 if fp else 16 if m['inst']=='u8k16' else 32
        dot=1 if pure else m['dp_per_mma']
        need(m['counts'].get('IDP',0)==32*dot and m['counts'].get('OMMA' if fp else 'IMMA',0)==(0 if pure else 32),'static counts')
        need(m['mat_ops_per_warp']==(0 if pure else 2*16*8*step*2048*32) and m['dot_ops_per_warp']==dot*256*2048*32,'operation accounting')
        return 5440*(m['mat_ops_per_warp']+m['dot_ops_per_warp'])
    for n,m in data['profiles'].items():
        sha(m['cubin_sha256'])
        need(m['module_input_sha256']==m['cubin_sha256'],'module digest')
        v=[x for x in data['trials'] if x['label']==n]
        need(sorted(x['rep'] for x in v)==list(range(12 if 'holds' in data else 6)),'missing controls')
        need(all(0<x['event_ms']<550 and x['limit']==400 and x['C']<70 for x in v),'control readings')
        rate[n]=ops(m)*sum(x['launches'] for x in v)/sum(x['event_ms'] for x in v)/1e9
        print('control',n,'total %.3f matrix %.3f'%(rate[n],rate[n]*m['mat_ops_per_warp']*5440/ops(m)))
    for h in data.get('holds',[]):
        n=h['label']
        m=data['profiles'][n]
        v=h['windows']
        need(h['per_launch_ops']==ops(m) and all(x['limit']==400 and x['C']<70 for x in v),'hold readings')
        seconds=sum(x['elapsed'] for x in v)
        work=ops(m)*sum(x['launches'] for x in v)
        event=work/1e9/sum(x['event_ms'] for x in v)
        print('continuous',n,'s %.3f event %.3f wall %.3f matrix event %.3f'%(seconds,event,work/1e12/seconds,event*m['mat_ops_per_warp']*5440/ops(m)))

def alias(r,screen):
    need('final' in r and r['aliases']=={'A2':'upstream'},'alias or incomplete')
    need(len(r['tests'])==8 and len(set(t['seed'] for t in r['tests']))==8,'holdout')
    need(not {t['seed'] for t in r['tests']}.intersection(t['seed'] for t in screen['paired']),'reused input')
    profiles=dict(r['profiles'])
    for n,m in profiles.items():
        need(m['module_input_sha256']==screen['profiles'][n]['module_input_sha256']==m['compile_audit']['cubin_sha256'],'changed test image')
    profiles['A2']=profiles['upstream']
    for t in r['tests']:
        a=defaultdict(list)
        for row in t['rows']:
            a[row[0]].append(row[1])
            need(row[3]==r['batch'],'wrong batch size')
        need(len(a)==24 and set(map(tuple,a.values()))==set(permutations(profiles)),'A/A permutation')
    compare(r['tests'],profiles)
    def duration(data,*keys):
        v=[x[2]/x[3] for t in data for x in t['rows'] if x[1] in keys]
        return st.mean(v)
    def lift(data,labels,test):
        return 100*(duration(data,*labels)/duration(data,test)-1)
    for ctrl,test in [(('upstream',),'A2'),(('upstream','A2'),'direct4'),
                      (('upstream','A2'),'M160N256_p1s2r0i4'),(('M160N256_p1s2r0i4',),'direct4')]:
        z=[lift([q],ctrl,test) for q in r['tests']]
        print('vs',ctrl,test,'pooled %+.4f%% wins %d/8 median %+.3f%%'%(lift(r['tests'],ctrl,test),sum(x>0 for x in z),st.median(z)),[round(x,3) for x in z])

def main():
    load=lambda s:json.loads((HERE/s).read_text('utf-8'))
    ref=load('k780_reference.json')
    reference(ref)
    for path in ('k780_fixed.json','k780_shared.json'):
        if not (HERE/path).exists():continue
        r=load(path)
        print(path, r.get('mode','idle' if 'final' in r else 'preflight only'))
        images(r,ref)
        if 'screen' in r:compare(r['screen'].values(),r['profiles'])
        if 'holdout' in r:compare(r['holdout'],r['profiles'])
        if 'paired' in r:
            need(len(r['paired'])==4*len(r['groups']),'partial data')
            compare(r['paired'],r['profiles'])
            arithmetic(r['arithmetic'])
    if (HERE/'k780_mix.json').exists():arithmetic(load('k780_mix.json'))
    if (HERE/'k780_alias.json').exists():alias(load('k780_alias.json'),load('k780_shared.json'))
    if (HERE/'k780_idle_fixed.json').exists():
        print('idle holdout and controls')
        alias(load('k780_idle_alias.json'),load('k780_shared.json'))
        r=load('k780_idle_fixed.json')
        need('final' in r and r['idle']['W']<170 and r['idle']['util']<25,'idle state')
        images(r,ref)
        need(len(r['screen'])==2 and len(r['holdout'])==5*len(r['groups']),'fixed design')
        compare(r['screen'].values(),r['profiles'])
        compare(r['holdout'],r['profiles'])
        mix=load('k780_idle_mix.json')
        need(len(mix['holds'])==3 and all(h['windows'][-1]['t']>=45 for h in mix['holds']),'continuous holds')
        arithmetic(mix)
if __name__=='__main__': main()
