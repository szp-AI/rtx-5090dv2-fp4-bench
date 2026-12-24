"""CPU replay of the named CUPTI ranges and K780 bank-layout comparison."""
from pathlib import Path
from statistics import median
from collections import Counter
import hashlib,gzip,json,math,random,sys
from k780_cap_audit import load,need,audit,ROOT

KOPS=2*5440*10240*65536
NAMES=['raw','greedy','xor15','swap64']
CASES=[('upstream',g,8) for g in (34,85,170)]+[
    (tag,170,8) for tag in ['int8','fp4','h16','h32','scalar']]+[
    ('int8',170,2),('int8',170,4),('fp4',170,4)]


def inst(q):
    tag,g,w=q
    if tag=='upstream':return KOPS//8192
    if tag=='scalar':return 0
    return g*w*128*64*32


def ops(q):
    tag,g,w=q
    if tag=='upstream':return KOPS
    return g*w*128*64*32*dict(int8=8192,fp4=32768,h16=4096,h32=4096,scalar=1024)[tag]


def identity(row):return row['tag'],row['grid'],row['warps']


def ranges():
    early=load('range_initial')
    r=load('range_named')
    old=json.load(gzip.open(ROOT/'k780_bridgeA.json.gz'))
    need(early['inputs']==r['inputs'] and r['expected']==old['trace']==early['expected'],'image identity')
    need(r['cupti']==early['cupti']==load('cap_device')['dll_sha256'],'CUPTI image')
    for tag in {q[0] for q in CASES}:
        need(r['inputs'][tag+'.cubin']==old['profiles'][tag]['module_input_sha256'],'matched CUBIN')
    need(early['error']=='no completed capture' and not early['captures'] and
         list(early['skipped'].values())==['range count 42']*4,'first capture excluded')
    need(not r['skipped'] and not r.get('error') and r['availability_bytes']==9232,'session')
    need(set(r['captures'])=={'joint','tensor','imma','issue','auto_tensor'},'capture groups')
    for obj in (early,r):
        need(len(obj['controls'])==33 and obj['idle']['util']<25,'control count')
        for x in obj['controls']+[obj['idle'],obj['last']]:
            need(x['limit']==400 and x['C']<70 and 0<x.get('ms',1)<550,'telemetry')
    order=CASES.copy()
    rng=random.Random(42271)
    def three():
        batch=[]
        for i in range(3):
            rng.shuffle(order)
            batch+=order
        return batch
    controls=three()
    for obj in (early,r):need([identity(x) for x in obj['controls']]==controls,'control order')
    by_group={}
    for name,v in r['captures'].items():
        seq=three()
        expected=['x%02d_%s_%d_%d'%((i,)+key) for i,key in enumerate(seq)]
        need(v['planned']==expected and v['dropped']==0 and v['passes']==1,'planned')
        need(len(v['ms'])==33 and all(0<x<550 for x in v['ms']),'events')
        rows=v['raw']
        for x in rows:
            need('error' not in x and len(x['counters'])==len(v['metrics']) and
                 all(math.isfinite(k) and k>=0 for k in x['counters']),'metrics')
        if not v['manual']:
            need(name=='auto_tensor' and len(rows)==42,'automatic ranges')
            # Positional sanity test only. Never feed these rows into the named ratios.
            i=0
            extras=[]
            for q in seq:
                if q[0]=='upstream':
                    extra=rows[i]['counters']
                    need(extra[-1]==extra[-2]==0,'unexpected Tensor work')
                    extras.append(extra[1])
                    i+=1
                need(rows[i]['counters'][-1]==inst(q),'automatic position diagnostic')
                i+=1
            need(i==len(rows) and len(extras)==9,'automatic extras')
            print('auto excluded',len(rows),'nine extra intervals, active cycles',min(extras),max(extras))
            continue
        need([x['name'] for x in rows]==expected,'range names and order')
        records=by_group[name]={}
        for q in CASES:
            a=[z['counters'] for z,key in zip(rows,seq) if key==q]
            need(len(a)==3,'rep count')
            if name=='tensor':need(all(x[-1]==inst(q) for x in a),'dynamic Tensor count')
            records[q]=dict(zip(v['metrics'],[sum(col)/3 for col in zip(*a)]))
    print('case, non-profiled TOPS, tensor instructions, SM active cycles/inst, Tensor cycle count/inst,',
          'eligible/active warp count %, shared load conflicts')
    for q in CASES:
        t=by_group['tensor'][q]
        j=by_group['joint'][q]
        ctrls=[x['ms'] for x in r['controls'] if identity(x)==q]
        n=inst(q)
        ratio=lambda k:round(t[k+'.sum']/n,5) if n else None
        conflicts=j['l1tex__data_bank_conflicts_pipe_lsu_mem_shared_op_ld.sum']
        if q[0]!='upstream':need(conflicts==0,'unexpected shared load conflicts')
        print(q,round(ops(q)*3/1e9/sum(ctrls),3),n,ratio('sm__cycles_active'),
              ratio('sm__pipe_tensor_cycles_active'),
              round(100*j['smsp__warps_eligible.sum']/j['smsp__warps_active.sum'],3),round(conflicts))
    print('upper budget at 2850 MHz',170*2850e6*8192/800e12)


def banks(full):
    b=json.load(gzip.open(ROOT/'k780_banks.json.gz'))
    c=load('range_named')
    need(b['profile']['module_input_sha256']==c['inputs']['upstream.cubin'],'bank image')
    trials=b['tests']
    need([t['seed'] for t in trials]==[81131,90101,90103,90107,90113,90121],'input seeds')
    need(trials[0]['reference']==c['expected'],'baseline output')
    need(len({t['reference'] for t in trials})==6,'distinct outputs')
    for t in trials:
        need(t['ops']==KOPS and len(t['rows'])==32 and set(t['inputs'])==set(NAMES),'bank test design')
        seq=[[v['name'] for v in t['rows'] if v['rep']==rep] for rep in range(8)]
        need(all(sorted(x)==sorted(NAMES) for x in seq),'order')
        need(all(Counter(col)==Counter(NAMES*2) for col in zip(*seq)),'position balance')
        for v in t['rows']:
            need(v['n']==3 and 0<v['ms']<550 and v['limit']==400 and v['C']<70,'bank telemetry')
        if full:
            from k780_banks import build
            computed=build(t['seed'])
        for name,z in t['inputs'].items():
            need(len(z['per_block'])==512 and sum(z['per_block'])==z['cost'],'cost')
            if full:
                for k in ('cost','per_block','pairs_sha256'):
                    need(z[k]==computed[name][1][k],'layout mismatch')
    def rate(name,tests):
        rows=[x for t in tests for x in t['rows'] if x['name']==name]
        return KOPS*sum(v['n'] for v in rows)/sum(v['ms'] for v in rows)/1e9
    def cost(name):return sum(t['inputs'][name]['cost'] for t in trials)
    for name in NAMES:
        def delta(g):return 100*(rate(name,g)/rate('greedy',g)-1)
        per=[delta([x]) for x in trials]
        t=median(x['inputs'][name]['cpu_ms'] for x in trials)
        print(name,'model',cost(name),'%+.4f%%'%(100*(cost(name)/cost('greedy')-1)),
              'event %.4f, change %+.5f%%, per-seed [%+.4f,%+.4f], wins %d, cpu %.4f ms'%(
                  rate(name,trials),delta(trials),min(per),max(per),sum(x>0 for x in per),t))


if __name__=='__main__':
    audit()
    ranges()
    banks('--full' in sys.argv)
