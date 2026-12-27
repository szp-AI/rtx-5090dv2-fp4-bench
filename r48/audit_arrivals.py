"""Independent numerical audit of nominal arrivals, actual release, work and close times."""
from pathlib import Path
from collections import Counter,defaultdict,deque
from itertools import chain
import struct,json,gzip,hashlib,sys,re,base64,statistics,math
here=Path(__file__).resolve().parent
base=here.parent/'r40'
sys.path.insert(0,str(base))
from frames import I,L,N,B,check,plan_context,sha,batch
from audit_host import content,KEYS,distribution
T=1800000000000
DELAY=12000000
OPS=510*128*64*2*128*65536
TARGET=3352*1000
LIMIT=OPS*L//TARGET
EXTRA=LIMIT-T
def nominal(i):
    check(type(i) is int and -1<=i<L,'index')
    return -(-T*(i+1)//L)
def digest(f):return sha(f.read_bytes()).hex()
def js(f):
    raw=(here/f).read_bytes()
    return json.loads(gzip.decompress(raw) if f.endswith('.gz') else raw)
def sig(value):return isinstance(value,str) and bool(re.fullmatch('[a-f0-9]{64}',value))
def match(x,y):
    return json.dumps(x,separators=(',',':'),sort_keys=True,allow_nan=False)==json.dumps(y,separators=(',',':'),sort_keys=True,allow_nan=False)
def manifest():
    names=set('README.md LICENSE .gitattributes prepare48.py drain48.py audit_arrivals.py test_arrivals.py scheme.json pilot.json.gz plan.json lock.json run.json condition.json summary.json.gz'.split())
    names.update('short%d.json.gz'%i for i in range(4))
    seen=set()
    for line in (here/'SHA256SUMS').read_text('ascii').splitlines():
        h,f=line.split('  ')
        check(f in names and f not in seen and not (here/f).is_symlink() and digest(here/f)==h,'manifest')
        seen.add(f)
    check(seen==names,'incomplete')
def scheme(s):
    check(digest(here/'scheme.json')=='04b494d6e27bb79dc9139690cb9dd34ebf07f294c3326b81a04adffec203419e'
        and match(s,js('scheme.json')),'version')
    check(OPS==70093866270720 and LIMIT==1800023868909 and LIMIT*TARGET<=L*OPS<(LIMIT+1)*TARGET,'exact limit')
    check(s['scope']=='CPU conditional arrivals only' and s['device_pass'] is None and s['pcie_pass'] is None and
          s['external_witness'] is False and s['postfinish_budget_ns']==EXTRA and s['count']==L and s['ring']==4 and
          s['workers']==7 and s['release_delay_ns']==DELAY and s['modeled_ns']==T,'scope')
    files={k:base for k in 'preseal.py pipeline.py engine.py host.c frames.py audit_host.py'.split()}
    files.update({'trial44.py':base.parent/'r44','pacer.py':base.parent/'r43','jitter.c':base.parent/'r43',
        'drain48.py':here,'prepare48.py':here})
    check(set(files)|{'host.dll','jitter.dll'}==set(s['source']),'file list')
    for k,p in files.items():check(s['source'][k]==digest(p/k),'drift '+k)
    old=js('../r44/scheme.json')['source']
    for k in ('host.dll','jitter.dll'):check(sig(s['source'][k]) and s['source'][k]==old[k],'native hash')
def plan(p,src):
    check(p['scope']=='synthetic-host-arrival/1' and p['device_pass'] is None and p['external_reviewer'] is False
           and p['mode']=='complete outputs with 12ms after scheduled finish','plan')
    check(p['wire']=='R36 sparse FP4 three-plane panels then LE descriptors' and sig(p['id']),'inputs')
    check(match([p[k] for k in ('shots','group','input_bytes','words','period_ns','model_delay_ns')],
                [L,16,12552120,4177920,[T,L],DELAY]),'size')
    check(type(p['seed']) is int and 0<=p['seed']<2**31 and type(p['nonce']) is int and 0<=p['nonce']<2**26,'random')
    for k,f in [('native_source','host.c'),('host_source','engine.py'),('framing_source','frames.py'),
                ('preseal_source','prepare48.py'),('native_binary','host.dll')]:
        check(p[k]==src[f],'source '+f)
def endpoints(z,last,total):
    check(set(z)==set('workers alive drained_ns requested_ns closed_ns checked_ns'.split())
          and all(type(x) is int for x in [*z.values(),last,total]),'endpoints')
    check((z['workers'],z['alive'])==(7,0),'liveness')
    d,r,c,x=[z[k] for k in ('drained_ns','requested_ns','closed_ns','checked_ns')]
    check(0<last<=d<=r<=c<=x==total and d<c,'exit times')
    return dict(commit_to_drained_ns=d-last,request_ns=r-d,blocking_ns=c-r,
                exit_check_ns=x-c,total_close_ns=x-d)
def row_check(i,y,last,prior):
    check(len(y)==18 and all(type(v) is int for v in y),'shape')
    a,en,ref,em,release,c0,c1=y[:7];end=y[-1]
    tick=nominal(i)
    check(0<=a<en<ref<em and em>=last[3] and a>=last[3] and a>=prior,'prep and slot')
    check(max(tick,em)+DELAY<=release<=c0<c1<=end and release>=last[6] and end>=last[-1],'return')
    for j,after in [(7,en),(9,ref),(11,ref),(13,release),(15,release)]:
        check(max(after,last[j+1])<=y[j]<y[j+1]<=end,'reader')
    return (tick,release-max(tick,em)-DELAY, end-tick-EXTRA,en-nominal(i-1),em-tick)
def verify(meta,segments,raw,src):
    n=meta['samples'];p=meta['plan']
    plan(p,src)
    check(n in (64,L) and type(n) is int and meta['fields']==KEYS and meta['ring']==4 and
          meta['controls']==13 and meta['chunk']==0 and meta['source']==src['drain48.py'],'capture')
    check(meta['scope']=='CPU conditional arrivals only' and meta['device_pass'] is None and
          meta['commands_gpu'] is False and meta['measured_pcie'] is False,'claims')
    check(sha(raw).hex()==meta['lock'] and len(raw)==(n+n//N)*64,'precommit')
    sizes={'samples':144*n,'receipts':96*n,'finals':128*(n//N)}
    check(set(segments)==set(sizes),'members')
    for k,v in sizes.items():
        check(len(segments[k])==v and sha(segments[k]).hex()==meta['columns' if k=='samples' else k],'array '+k)
    ctx=plan_context(p)
    last=[0]*18
    ds=defaultdict(list)
    tiles=[];group=[];old=deque();seen=[set(),set()];pending=deque();peak=0
    worst=[];batch_ends=[];per16_late=0
    col=segments['receipts'];batches=segments['finals']
    for i,y in enumerate(struct.iter_unpack('<18q',segments['samples'])):
        prior=old.popleft() if len(old)==4 else 0
        t,late,margin,issue,em=row_check(i,y,last,prior)
        a,en,ref,emulated,release,c0,c1=y[:7];end=y[-1]
        while pending and pending[0]<=a:pending.popleft()
        pending.append(end);peak=max(peak,len(pending));old.append(end)
        if i%64==0:first_start=a
        for k,v in [('encode',en-a),('reference',ref-en),('emulation',emulated-ref),
           ('input_after_nominal_start',issue),('emulation_after_tick',em),('return_jitter',late),
           ('compare',c1-c0),('output_shot',y[14]-y[13]),('output_batch',y[16]-y[15]),
           ('reference_shot',y[10]-y[9]),('reference_batch',y[12]-y[11]),
           ('release_to_commit',end-release),('commit_cost',end-max(y[6:17:2])),
           ('finish_to_commit',end-t),('over_terminal_allowance',margin)]:
            ds[k].append(v)
        if i>=4:ds['slot_reuse_margin'].append(a-prior)
        if margin>0:worst.append([margin,i,late,end-release,em])
        if i%16==15:
            batch_ends.append(end-t)
            if margin>0:per16_late+=1
        if i%64==63:
            block=ds['over_terminal_allowance'][-64:]
            starts=ds['input_after_nominal_start'][-64:]
            arrivals=ds['emulation_after_tick'][-64:]
            tiles.append([i-63,first_start,end,max(block),sum(x>0 for x in block),
                         max(starts),sum(x>0 for x in starts),max(arrivals),sum(x>0 for x in arrivals)])
        last=y
        u=i*96;j=i//N
        x,got,gold=col[u:u+32],col[u+32:u+64],col[u+64:u+96]
        off=(i+j)*64
        check(raw[off:off+64]==x+got and got==gold,'leaf')
        seen[0].add(x);seen[1].add(got);group.append((i,x,got))
        if len(group)==N:
            exp=raw[off+64:off+128]
            check(batch(ctx,j,group)==exp[32:] and batches[j*128:j*128+128]==exp[:32]*2+exp[32:]*2,'N16')
            group.clear()
    check(len(seen[0])==len(seen[1])==n and not group and peak<=4,'uniqueness')
    elapsed=meta['elapsed_ns']
    close=endpoints(meta['endpoints'],last[-1],elapsed)
    check(type(meta['process_ns']) is int and 0<meta['process_ns']<elapsed*16,'process')
    t=nominal(n-1);debt=max(0,max(ds['input_after_nominal_start']))
    record=dict(manifest=meta['lock'],context=ctx.hex(),elapsed_ns=elapsed,exits=meta['endpoints'],
        due_ns=t,postfinish_ns=elapsed-t,margin_ns=t+EXTRA-elapsed,verified=n,process_ns=meta['process_ns'],
        evidence={k:meta[k] for k in ('columns','receipts','finals')})
    return dict(record=record,scope=meta['scope'],device_pass=None,pcie_pass=None,
        words=n*B//4,batches=n//N,peak_open=peak,tiles=tiles,last=list(last),first_encoded=ds['input_after_nominal_start'][0],close=close,
        late_at_batch=per16_late,batch_ends=distribution(batch_ends),
        late_if_final=len(worst),worst=sorted(worst,reverse=True)[:8],
        unfinished_by_tick=sum(x>0 for x in ds['emulation_after_tick']),
        input_after_start=sum(x>0 for x in ds['input_after_nominal_start']),input_debt_ns=debt,
        statistics_ns={k:distribution(v) for k,v in ds.items()})
def pilots(spec):
    h=sha(gzip.decompress((here/'pilot.json.gz').read_bytes())).hex()
    note=js('pilot.json.gz')
    check(h=='320a0a17fd3ccff00490b586ccaa598bb765ab9a92491d004cf0c5c81be52c9a' and
         note['scheme']==digest(here/'scheme.json'),'pilot version')
    rows=[]
    for i in range(4):
        data=js(f'short{i}.json.gz')
        check(len(data)==4,'trial count')
        for a in data:
            vals={k:base64.b64decode(v,validate=True) for k,v in a['arrays'].items()}
            x=verify(a['meta'],vals,base64.b64decode(a['expected'],validate=True),spec['source'])
            check(x['record']['verified']==64 and match(x['record'],note['entries'][len(rows)]),'trial summary')
            rows.append(x)
    fit=sum(x['record']['margin_ns']>=0 for x in rows)
    check(fit==note['fit'] and fit>8 and len(note['entries'])==16 and
        all(len({x['record'][k] for x in rows})==16 for k in ['context','manifest']),'pilot conditions')
    return dict(trials=len(rows),fit=fit,verified=sum(x['record']['verified'] for x in rows),
        margin_ns=distribution([x['record']['margin_ns'] for x in rows]),
        input_after_start=sum(x['input_after_start'] for x in rows),late_if_final=sum(x['late_if_final'] for x in rows))
def final_check(d,p,k,r,s,c):
    plan(p,s['source'])
    check(match(d['record'],r) and match(p,js('plan.json')) and match(k,js('lock.json')),'bindings')
    check(d['scope']==s['scope'] and d['device_pass'] is None and d['pcie_pass'] is None,'model')
    check(c==dict(scheme=digest(here/'scheme.json'),pilot=sha(gzip.decompress((here/'pilot.json.gz').read_bytes())).hex(),
          lock=digest(here/'lock.json'),target_ns=T,tail_ns=EXTRA),'condition')
    check(k['precommitted_local_only'] is True and k['plan']==digest(here/'plan.json') and
          k['size']==(L+L//N)*64 and type(k['elapsed_ns']) is int and k['elapsed_ns']>0 and
          k['unique_inputs']==k['unique_outputs']==L and k['context']==plan_context(p).hex()==r['context']
          and sig(r['manifest']) and r['manifest']==k['manifest'],'plan/lock')
    previous=[js('../'+x+'/lock.json') for x in ('r40','r43','r44')]+js('pilot.json.gz')['entries']
    check(all(r['context']!=v['context'] and r['manifest']!=v['manifest'] for v in previous),'independent')
    check(set(r['evidence'])=={'columns','receipts','finals'} and all(sig(t) for t in r['evidence'].values()),'labels')
    check(r['due_ns']==T and r['verified']==L and d['words']==359635353600 and d['batches']==5380 and
          0<d['peak_open']<=4 and 0<r['process_ns']<16*r['elapsed_ns'],'sizes')
    check(r['postfinish_ns']==r['elapsed_ns']-T>=DELAY and r['margin_ns']==LIMIT-r['elapsed_ns'],'tail')
    last=d['last']
    row_check(L-1,last,[0]*18,0)
    check(match(endpoints(r['exits'],last[-1],r['elapsed_ns']),d['close']),'clock')
    tiles=d['tiles']
    check(len(tiles)==L//64,'tiles')
    prev_start=prev_end=-1
    counts=[0,0,0];mx=[-T,-T,-T]
    for i,row in enumerate(tiles):
        check(len(row)==9 and all(type(v) is int for v in row),'tile')
        j,a,b,w,late,started,nstart,em,nem=row
        check(j==i*64 and prev_start<a<b and prev_end<b and b>=nominal(j+63)+DELAY,'bounds')
        check(b-nominal(j+63)-EXTRA<=w<=b-nominal(j)-EXTRA,'worst bounds')
        check(started>a-nominal(j-1) and em>a-nominal(j) and started<=b-nominal(j-1)
              and em<=b-DELAY-nominal(j),'preparation')
        for h,(peak,n) in enumerate([(w,late),(started,nstart),(em,nem)]):
            check((peak>0)==(n>0) and 0<=n<=64,'counts')
            counts[h]+=n
            mx[h]=max(mx[h],peak)
        prev_start=a;prev_end=b
    check(prev_end==last[-1] and counts==[d['late_if_final'],d['input_after_start'],d['unfinished_by_tick']]
        and counts[1]>=1 and d['input_debt_ns']==mx[1],'final counts')
    stats=d['statistics_ns']
    for f,rec in stats.items():
        check(set(rec)=={'min','median','p95','p99','max','mean'} and
              all(type(v) in (int,float) and math.isfinite(v) for v in rec.values()) and
              rec['min']<=rec['median']<=rec['p95']<=rec['p99']<=rec['max'] and
              rec['min']<=rec['mean']<=rec['max'],'stats')
        if f not in ('over_terminal_allowance','input_after_nominal_start','emulation_after_tick'):
            check(rec['min']>=0,'duration')
    check(mx==[stats[f]['max'] for f in ('over_terminal_allowance','input_after_nominal_start','emulation_after_tick')],'max')
    check(stats['finish_to_commit']['max']==mx[0]+EXTRA and stats['finish_to_commit']['min']>=DELAY,'time base')
    b=d['batch_ends']
    check(0<=d['late_at_batch']<=min(counts[0],L//16) and (b['max']>EXTRA)==(d['late_at_batch']>0)
        and stats['finish_to_commit']['min']<=b['min']<=b['median']<=b['p95']<=b['p99']<=b['max']<=stats['finish_to_commit']['max']
        and b['min']<=b['mean']<=b['max'] and 0<d['first_encoded']<=d['input_debt_ns'],'batch ends')
    check(len(d['worst'])==min(counts[0],8) and d['worst']==sorted(d['worst'],reverse=True),'ranking')
    if d['worst']:check(d['worst'][0][0]==mx[0],'tails')
    for lag,i,late,work,em in d['worst']:
        check(0<=i<L and 0<lag<=tiles[i//64][3] and min(late,work)>=0 and
              lag==max(0,em)+DELAY+late+work-EXTRA,'terminal equation')
    return dict(verified=r['verified'],end_ns=r['elapsed_ns'],postfinish_ns=r['postfinish_ns'],
        margin_ns=r['margin_ns'],over_if_final=counts[0],late_inputs=counts[1],late_emulations=counts[2],
        input_debt_ns=mx[1],worst_commit_lag_ns=mx[0],peak_open=d['peak_open'],exit_ns=d['close']['total_close_ns'],
        late_at_batch=d['late_at_batch'],first_encoded=d['first_encoded'])
def main(local=None):
    manifest()
    s=js('scheme.json')
    scheme(s)
    baseline=pilots(s)
    summary=js('summary.json.gz')
    result=final_check(summary,js('plan.json'),js('lock.json'),js('run.json'),s,js('condition.json'))
    checked=0
    if local is not None:
        m,arrays=content(local/'complete.npz')
        replay=verify(m,arrays,(local/'expected.bin').read_bytes(),s['source'])
        check(match(summary,replay) and match(m['plan'],js('plan.json')),'raw recomputation')
        checked=L
    return dict(probes=baseline,arrival=result,local_receipts=checked,device_pass=None,pcie_pass=None)
if __name__=='__main__':
    print(json.dumps(main(Path(sys.argv[1]) if len(sys.argv)>1 else None),indent=2,allow_nan=False))
