"""Independent local reader for a q0 continuous trial or its matching pilot.
Requires two private, precomputed manifests. Exposes no raw record or identity.
"""
from pathlib import Path
from hashlib import sha256
from struct import pack,unpack_from
from bisect import bisect_right
import json,math,sys,gzip
HERE=Path(__file__).resolve().parent
LOCKS=[
 ('c585d433925eaec9f9ebceab7ff2794aa3464a754e402427f5d0cf83c51f1f70',
  'f261658574d89569f1da88e3dc94a2ed90aea4a45bef56168f05e0fa4d082344'),
 ('a4aa1915d23843739a3eabecc8842fc403fbb62a59f041b4acbc64284bf9fb20',
  '0fad038244540010589cc32f3c7e6511112baef706eaf1a3dec37a84390e2f39')]
PINS={
 'client_watch.py':'a7f7d251ae8322fb61f8d1a6daf05f7f74d4e2c0717104982384d53aaaab266c',
 'fp4_choices.py':'8793ee6b9d9ae992611476813e2ec4ccea95be07cb8c886a2e6635fffa085c06',
 'fp4_registry.py':'51c07dd94e7fd0678e04daedba867fe0068ae8d5416206c6f392b5ae81e3f3d4',
 'stream_device.py':'04257594687e98035e9efb0f2eea631e5694ebaae081fac65235b438004d5b25',
 'stream_protocol.py':'0edc7c22ea894cdb7cde072197cb12044198cbf5d8f3dd69102bdc0815bb70d3',
 'stream_run.py':'45a973f383e9bca9026b2761355698ad1782a33d00f2f7ae292fdae6a98fbb0d'}
PAIRED=dict(PINS,**{
 'stream_run.py':'5606c992adb69bb2f020ae79fa803b9ed3dfd8a4dd9d4c9a7b13ec5b727d6df0',
 'pdh_pair.py':'1867b71b65607d7933334df275df8eedc647f1703f2bc590edc46211afc1288a',
 'precheck.py':'9ef5c79869d34c32ad41dfd336d2a09c14526e68b91bd5e8603e7dd0b8912fa5'})
COUNTERS=dict(PAIRED,**{
 'nvml_observe.py':'e8ff2b96aa69f6765651378983805fb358351a941c5f0cffec41da8a72dfd143',
 'policy_probe.py':'688b7c9c1a66026c1f6fa35ec8ac76cde2b584327db50f6a6dbe2c681885919d',
 'policy_meter.py':'c4fcaf955f7df10b29149e4c630e9101ea3892d16495781038eafdabe9f1bd84',
 'stream_run.py':'ec47aa84b34c2f3c60c8bc4dd20e0b133798fd720266c62a6d760d4b7f22e80e'})
SPACED=dict(COUNTERS,**{
 'stream_run.py':'5e5325ed3b615aafbb1419e0e8c7a6937dc29b01c022d88e1ee6fcf7ece9111c',
 'pdh_spacing.py':'d241d8dde531a8399900cf282e69cd1b0c300a4bb63e8476502fe23363ce5af0'})
ARM={'tag':'q0','image':'65bf366cb274aedc80b4b7b8f6f62bcff6f2bbea27cff1831dff7c6a8e651f30'}
TASK='logical-sparse-FMA2/monotonic-host-all-in/16-per-batch/five-readers/v1'
TYPE='structured-R36/E2M1-UE8M0-4X/ordered-sparse-2of4/v1'
NS=10**9
E=86080
IN=12552120
WORDS=510*128*64
OUT=WORDS*4
UNIT=WORDS*2*128*65536
def require(v,msg):
    if not v:raise ValueError(msg)
def is_u(x):return type(x) is int and 0<=x<2**53
def dump(x):return json.dumps(x,separators=(',',':'),sort_keys=True,allow_nan=False).encode('ascii')
def load(p):
    v=gzip.decompress(p.read_bytes())
    o=json.loads(v)
    require(dump(o)==v,'noncanonical record')
    return o
def context(p,mode):
    tags=[p['id'],'RTX 5090 D v2, SM120a, 170 SM, 400 W setting',ARM,
        [p['seed'],p['nonce'],IN,p['wire']],
        [p['host_source'],p['native_source'],'transform-v1',WORDS],
        [E,mode,3,6,16,1800*NS],[TYPE,'RAW53_FP32_LE/1','SHOTLIST55_SHA256/1',TASK]]
    h=sha256(b'CTX55/1\x00')
    for tag in tags:h.update(sha256(dump(tag)).digest())
    h.update(E.to_bytes(8,'little')+(16).to_bytes(4,'little'))
    return h.digest()
def check_receipts(d,blob,dirs):
    n=d['shots_saved']
    require(len(blob)==104*n and d['receipts_sha256']==sha256(blob).hexdigest(),'receipt length or binding')
    require(len(d['epochs'])==len(dirs)==2 and d['negative_controls']==26,'manifests')
    seen_in=set();seen_out=set()
    for epoch,(directory,(plan_hash,manifest_hash),item) in enumerate(zip(dirs,LOCKS,d['epochs'],strict=True)):
        plan_bytes=(directory/'plan.json').read_bytes()
        p=json.loads(plan_bytes)
        lock=json.loads((directory/'lock.json').read_bytes())
        expected=(directory/'expected.bin').read_bytes()
        require(sha256(plan_bytes).hexdigest()==lock['plan']==plan_hash and p==item['plan'],'plan')
        require(sha256(expected).hexdigest()==lock['manifest']==manifest_hash and lock==item['lock'],'seal')
        require(p['shots']==E and p['group']==16 and p['input_bytes']==IN and p['words']==WORDS,'fixture')
        require(len(expected)==lock['size']==E*68,'manifest size')
        original=bytes.fromhex(lock['context'])
        real=context(p,d['mode'])
        require(len(original)==32 and real.hex()==item['context'],'domain')
        all_index=sha256()
        for j in range(E//16):
            before=sha256(b'SHOTLIST55_SHA256/1\x00'+original)
            after=sha256(b'SHOTLIST55_SHA256/1\x00'+real)
            body=bytearray(pack('<QQIQ',j,16*j,16,16*OUT))
            left=1088*j
            pos=104*(epoch*E+16*j)
            present=pos<len(blob)
            for k in range(16):
                w,g=unpack_from('32s32s',expected,left+64*k)
                seen_in.add(w);seen_out.add(g)
                body+=pack('<QQ32sQ32s',16*j+k,IN,w,OUT,g)
                if present:
                    require(blob[pos+96*k:pos+96*(k+1)]==w+g+g,'input or output digest')
            raw,index=unpack_from('32s32s',expected,left+1024)
            before.update(body);after.update(body)
            require(before.digest()==index,'manifest frame')
            idx=after.digest()
            all_index.update(idx)
            if present:
                require(blob[pos+1536:pos+1664]==raw*2+idx*2,'batch digest')
        require(all_index.hexdigest()==item['expected_index_sha256'],'registered list')
    require(len(seen_in)==len(seen_out)==2*E,'duplicate material')
    return dict(unique_inputs=n,unique_outputs=n,matched_shot_pairs=n,matched_batches=n//16,
                checked_words=n*WORDS,precommitted=2*E,controls_separate=True)
def check_clock(d,rows):
    duration=d['elapsed_ns'];n=len(rows);mode=d['mode']
    require(mode in ('pilot','duration') and d['format']=='dv2-contiguous-1' and d['complete'] is True
        and d['attempted_gpu'] is True and 'exception_type' not in d,'unfinished or unrelated trial')
    previous=(mode=='pilot' and d['sources']==PINS and
        sha256(dump(d)).hexdigest()=='59804845395f86f7b3bbe35bd54fb2ca2c2dbf21a285889dc9df418a0d259cd8')
    require((previous or (mode=='pilot' and d['sources'] in (PAIRED,COUNTERS)) or d['sources']==SPACED) and d['fixture']==TYPE and d['rule']==TASK and d['contract']==ARM,'program')
    require(d['capacity']==3 and d['flight']==3 and d['ring']==6,'configuration')
    require(d['columns']=='packed_start encoded enqueued expected_ready received compared signed prep_ns kernel_ns read_ns'.split(),'schema')
    require(d['lanes']=='physical_input ref_shot ref_batch gpu_shot gpu_batch'.split(),'readers')
    require(d['times_sha256']==sha256(dump(rows)).hexdigest() and is_u(duration) and 0<duration<=1900*NS,'time binding')
    require(n==d['shots_saved'] and n%16==0 and 16<=n<=d['limit']<=2*E and
        (mode=='pilot' and n==d['limit']<=4096 or mode=='duration' and duration>=1800*NS and d['limit']==2*E),'scope')
    if mode=='duration':
        # Before submission i a completed download of row i-4 has been seen.
        require(n==2*E or rows[-4][4]>=1800*NS,'early stop')
        require(n==16 or rows[-20][4]<1800*NS,'extra complete batch')
    send=finish=download=0
    for i,q in enumerate(rows):
        require(len(q)==10 and all(is_u(x) and x<=duration for x in q),'time type')
        a,b,c,r,s,t,y,u,v,w=q
        require(a<b<=c<=r<=s<=t<=y and 0<min(u,v,w) and max(u,v,w)<NS and v<=s-b+10**6,'shot times')
        require(not i or rows[i-1][3]<=a and rows[i-1][5]<=s and rows[i-1][6]<=y,'host order')
        require((i<6 or rows[i-6][6]<=a) and (i<3 or rows[i-3][5]<=a),'buffer ownership')
        require(rows[min(n-1,i+2)][3]<=s,'producer lead')
        # Dispatch and copy streams are ordered. Only a lower bound is used for each service.
        send=max(send,b*1000)+max(u*999-2*10**6,0)
        finish=max(finish,send)+max(v*999-2*10**6,0)
        finish=max(finish,download-w*1001-2*10**6)
        download=max(download,finish+max(w*999-2*10**6,0))
        require(download<=s*1000+10**9,'unrealizable stream')
    require(rows[-1][6]<=d['before_join_ns']<=d['after_join_ns']<=duration,'closure')
    score=d['score'];events=sum(q[8] for q in rows)
    for key,val in dict(shots=n,batches=n//16,words=WORDS*n,logical_ops=UNIT*n,
        monotonic_ns=duration,aggregate_event_ns=events,mode=mode,checked_input_bytes=n*IN,
        checked_output_bytes=n*OUT,four_raw_hash_bytes=4*n*OUT,physical_input_hash_bytes=n*IN,
        first_receipt_ns=rows[0][6],last_receive_ns=rows[-1][4],last_verified_ns=rows[-1][6],
        join_and_guard_ns=duration-rows[-1][6],rate_threshold=(n*UNIT>=3352*1000*duration)).items():
        require(type(score[key]) is type(val) and val==score[key],'score '+key)
    require(score['full_rate']==n*UNIT/(duration*1000) and score['event_rate']==n*UNIT/(events*1000),'averages')
    if mode=='duration':
        sign=[q[6] for q in rows]
        ends=[bisect_right(sign,60*j*NS) for j in range(31)]
        require(score['after_1800_shots']==n-ends[-1] and score['minute_shots']==[b-a for a,b in zip(ends,ends[1:])],'minutes')
def controls(d,spans,n):
    ctrl=d['controls'];records=ctrl['samples']
    require(len(records)==len(set(ctrl['seeds']))==9 and ctrl['device_run'] is False,'control seeds')
    require(len({v['output_sha256'] for v in records})==len({tuple(v['input_sha256']) for v in records})==9,'controls')
    for offset,key,order in [(13,'before',[0,1,2,3,4]),(n+20,'after',[5,6,7,8,0])]:
        require(len(d[key])==5,'control count')
        for ix,(a,b,c,e,t) in enumerate(d[key],offset):
            item=records[a]
            require([a,b]==[order[ix-offset],32768 if a else 1] and item['rounds']==b and item['input_sha256']==c
                 and item['output_sha256']==e and item['words']==WORDS and item['errors']==0,'control value')
            require(is_u(t) and 0<t<NS and t*999-2*10**6<=(spans[ix+1][0]-spans[ix][1]+10**6)*1000,'control clock')
def spacing(d):
    if d['sources']!=SPACED:
        require('pdh_spacing' not in d,'unregistered spacing')
        return None
    info=d['pdh_spacing']
    require(set(info)=={'source','schema','delays'} and info['schema']=='continuous-second-reader/1' and
        info['source']==SPACED['pdh_spacing.py'] and type(info['delays']) is list,'reader metadata')
    prev=3;held=0;delays=iter(info['delays']);records=[]
    for pos,(_,a,b,_,ns) in enumerate(d['pdh_pair']['reads']):
        mask=int(a>0)+2*int(b>0)
        require(prev&mask,'no common reader')
        if mask!=3:
            delay=0
            if not a:
                k,delay=next(delays,(-1,-1))
                require(is_u(k) and is_u(delay) and k==pos and 90000000<=delay<ns,'missed standby window')
                held+=delay
            records.append([pos,mask,delay,ns])
        prev=mask
    require(next(delays,False) is False and len(info['delays'])==sum(r[1]==2 for r in records),'extra delay')
    return dict(delayed_ns=held,exceptions=records,continuous=True)
def reader_pair(d):
    if d['sources']==PINS:
        require(d['mode']=='pilot' and 'pdh_pair' not in d,'old run')
        return None
    header=d['pdh_pair']
    require(set(header)=={'schema','source','reads'} and header['schema']=='paired-pdh/1'
        and header['source']==PAIRED['pdh_pair.py'],'PDH format')
    series=header['reads'];j=one=two=0
    for idx,r in enumerate(d['samples']):
        duration=0
        for step in range(1+(r['retry_bad']>0)):
            entry=series[j]
            i,a,b,both,elapsed=entry
            require(all(is_u(x) for x in entry) and i==idx and 0<max(a,b)<=both<=a+b and both<10**6
                and 0<elapsed<250*10**6,'PDH coverage')
            one+=a==0;two+=b==0;j+=1;duration+=elapsed
        require(duration<=r['sample_ns']-r['start_ns'],'query span')
    require(j==len(series),'unused counter observation')
    return dict(reads=j,first_missing=one,second_missing=two,both_missing=0,max_ns=max(y[-1] for y in series))
def policy_series(source,windows):
    require(set(source)=={'sw_power','sw_thermal'} and len(windows)==4 and
            all(type(x) is list and len(x)==2 and all(is_u(v) for v in x) for x in windows),'clock fields')
    line=[v for interval in windows for v in interval]
    require(line==sorted(line),'host ordering')
    result={}
    for name,x in source.items():
        require(set(x) in ({'types','rc'},{'types','rc','ns','us'}) and len(x['types'])==len(x['rc'])==4 and
            all(is_u(v) for v in x['rc']) and all(v is None or is_u(v) for v in x['types']),'status')
        if 'us' not in x:
            result[name]=dict(status='unavailable')
            continue
        require(all(v in {3,4} for v in x['types']) and x['rc']==[0]*4 and
            len(x['ns'])==len(x['us'])==4 and x['ns'][0]==x['us'][0]==0 and
            all(type(v) is int and abs(v)<2**53 for v in x['ns']+x['us']),'clock data')
        valid=True
        residual=0
        for j,(lo,hi) in enumerate(windows):
            for i in range(j):
                elapsed=(x['us'][j]-x['us'][i])*1000
                change=x['ns'][j]-x['ns'][i]
                mn,mx=lo-windows[i][1],hi-windows[i][0]
                residual=max(residual,mn-elapsed,elapsed-mx)
                if elapsed<0 or change<0 or change>elapsed+1000000:valid=False
        if not valid or residual>1000000:
            result[name]=dict(status='inconsistent')
            continue
        result[name]=dict(status='reported',outer_ns=x['ns'][3],inner_ns=x['ns'][2]-x['ns'][1],
            outer_us=x['us'][3],inner_us=x['us'][2]-x['us'][1],max_interval_residual_ns=residual)
    return result

def clocks(d,spans,last):
    require('unreadable' not in d,'unreadable counter')
    if d['sources']==PINS or d['sources']==PAIRED:
        require('clock_events' not in d,'unexpected readings')
        return None
    packet=d['clock_events'];t=packet['times']
    require(set(packet)=={'times','version','values'} and packet['version']=='clock-field-bracket/1','fields')
    summary=policy_series(packet['values'],t)
    left=d['origin_ns'];right=left+d['elapsed_ns']
    require(spans[18][1]<=t[0][0]<=t[0][1]<=left<=t[1][0]<=t[1][1]<=spans[19][0] and
        spans[last][1]<=t[2][0]<=t[2][1]<=right<=t[3][0]<=t[3][1]<=spans[last+1][0],'policy bracket')
    return dict(outer_extra_ns=t[3][1]-t[0][0]-d['elapsed_ns'],
        inner_excluded_ns=d['elapsed_ns']-(t[2][0]-t[1][1]),reported=summary,record=packet)

def meters(d,rows):
    m=d['samples'];cp=d['checkpoints'];n=len(rows)
    last=n+19
    require(d['seen'] is d['after_release'] is d['final_check'] is True and len(cp)==n+27,'guard count')
    require(len(m)>15 and m[0]['delta_mJ']==0 and m[-1]['sample_ns']<=d['end_ns']<2200*NS,'bounds')
    witnesses=d['gpu_clients']
    require(witnesses['policy']=='nvml-compute-graphics-and-pdh/2' and witnesses['source']==PINS['client_watch.py']
        and len(witnesses['records'])==len(m),'census identity')
    fixed='W limit enforced C util clock flags'.split()
    load_keys='external compute new_mixed'.split()
    def check(r,keys,j):
        require(set(r)==set(fixed+load_keys+keys) and all(type(x) in (int,float) and math.isfinite(x) and x>=0 for x in r.values()),'power row')
        require(all(is_u(r[k]) for k in keys+['C','flags','clock','util','new_mixed']),'meter type')
        require(r['limit']==r['enforced']==400 and r['C']<63 and 0<r['W']<2000 and r['util']<=100 and
            not r['flags']&232 and r['compute']<=r['external']<35 and r['compute']<.5,'guard')
        if j<12:require(r['C']<60 and r['W']<170 and r['util']<25,'idle')
        marks=[r[k] for k in keys[:4]]
        require(marks==sorted(marks),'subsample order')
    seen=prev=active=0
    for j,r in enumerate(m):
        check(r,'start_ns e0_ns e1_ns sample_ns delta_mJ retry_bad'.split(),j)
        rec=witnesses['records'][j]
        k,u,v,h,total,own,eng,collision=rec
        require(all(is_u(z) for z in rec) and j==k and u==v==1+int(r['retry_bad']>0) and not collision and
             0<=own<=1 and max(1,prev)<=eng and max(h,seen)<=total<=seen+h*u,'client counter')
        active+=own;seen=total;prev=eng
        if j:
            require(r['start_ns']>m[j-1]['sample_ns'] and r['delta_mJ']>=m[j-1]['delta_mJ'],'meter order')
            if j<12:require(r['start_ns']-m[j-1]['sample_ns']>=990*10**6,'idle time')
        if j>=4:require(min(x['external'] for x in m[j-4:j+1])<15,'persistent load')
    require(active and m[11]['start_ns']>=11900*10**6,'coverage')
    require([r[0] for r in d['rechecks']]==[i for i,y in enumerate(m) if y['retry_bad']],'retry match')
    for j,delay,num,a,b in d['rechecks']:
        r=m[j]
        for v in [a,b]:check(v,'census0_ns census1_ns power0_ns power1_ns'.split(),j)
        require(j>0 and 88*10**6<=delay<350*10**6 and num==r['retry_bad'] and r['start_ns']==a['census0_ns']
            and a['power1_ns']+delay<=b['census0_ns'] and b['census1_ns']<=r['e0_ns'] and
            r['e1_ns']<=b['power0_ns']<=b['power1_ns']<=r['sample_ns'],'retry order')
        require(all(r[k]==b[k] for k in fixed) and all(r[k]==max(a[k],b[k]) for k in load_keys),'retry aggregate')
    before=0;latest=-NS;used=0;spans=[]
    for j,(t,pos) in enumerate(cp):
        require(is_u(t) and before<=t and type(pos) is int,'guard sequence')
        must=j<13 or j in [18,last,last+6,last+7] or t-latest>=205*10**6
        require(pos==(used if must else -1),'guard decision')
        if must:
            require(m[used]['start_ns']==t,'meter alignment')
            before=m[used]['sample_ns'];latest=t;used+=1
        else:before=t
        spans.append([t,before])
    require(used==len(m),'samples')
    origin=d['origin_ns'];end=origin+d['elapsed_ns']
    require(spans[18][1]<=origin<=origin+d['after_join_ns']<=spans[last][0]<=spans[last][1]<=end<=spans[last+1][0],'trial bracket')
    for j,r in enumerate(rows):
        left=rows[j-1][3] if j else 0
        require(origin+left<=spans[19+j][0]<=spans[j+19][1]<=origin+r[0],'guard origin')
        if j>=3:require(origin+rows[j-3][4]>=spans[19+j][1],'host order')
    controls(d,spans,n)
    first=cp[18][1];final=cp[last][1]
    a=m[first:final+1]
    span=sum(a[-1][k]-a[0][k] for k in ('e0_ns','e1_ns'))
    energy=a[-1]['delta_mJ']-a[0]['delta_mJ']
    gap=max([end-a[-1]['start_ns']]+[v['sample_ns']-u['start_ns'] for u,v in zip(a,a[1:])])
    # Longest observed equal-energy plateau, also pad by both neighboring reads.
    left=0;plateau=padded=0
    for idx,v in enumerate(a):
        if idx and v['delta_mJ']!=a[idx-1]['delta_mJ']:left=idx
        plateau=max(plateau,v['e1_ns']-a[left]['e0_ns'])
        padded=max(padded,a[min(len(a)-1,idx+1)]['e1_ns']-a[max(0,left-1)]['e0_ns'])
    require(energy>0 and span>0,'no energy')
    path=HERE.parent/('r64' if (HERE.parent/'r64').is_dir() else 'release/r64')
    require(sha256((path/'power_interval.py').read_bytes()).hexdigest()=='194d398170336292bae73f7e7b29e56d32fc6be0e77d3cc31d678f1f00f6c7e5','power reader')
    sys.path.insert(0,str(path))
    from power_interval import compare
    outer=compare(m,origin,end)
    inside=[v for v in a if origin<=v['start_ns']<=v['sample_ns']<=end]
    return dict(clocks=clocks(d,spans,last),interior=len(inside),software_flag=sum(bool(v['flags']&4) for v in inside),
        flagged_lower=sum(bool(v['flags']&4) and v['W']<400 for v in inside),
        paired_queries=reader_pair(d),spacing=spacing(d),samples=len(a),checkpoints=len(cp),rechecks=len(d['rechecks']),energy_mJ=energy,
        energy_span_twice_ns=span,bracket_W=energy*2e6/span,max_sample_gap_ns=gap,
        equal_mJ_span_ns=plateau,equal_mJ_padded_ns=padded,reported_limit_W=400,
        peak_C=max(v['C'] for v in a),lowest_C=min(v['C'] for v in a),
        min_W=min(v['W'] for v in a),max_W=max(v['W'] for v in a),over_400=sum(v['W']>400 for v in a),
        inner_clock_MHz=[min(v['clock'] for v in a[1:-1]),max(v['clock'] for v in a[1:-1])],
        guards_observed=gap<=NS and padded<60*NS,outer=outer)
def audit(path,locks):
    d=load(path/'run.json.gz');rows=load(path/'times.json.gz')
    check_clock(d,rows)
    receipts=check_receipts(d,(path/'receipts.bin').read_bytes(),locks)
    monitor=meters(d,rows)
    return d,rows,dict(mode=d['mode'],receipts=receipts,monitor=monitor,control_words=WORDS*10,
        device_logs_certified=False,receipt_sha256=d['receipts_sha256'],timings_sha256=d['times_sha256'])
if __name__=='__main__':
    require(len(sys.argv)==4,'provide trial and two precomputed reference folders')
    _,_,info=audit(Path(sys.argv[1]),[Path(x) for x in sys.argv[2:]])
    print(dump(info).decode())
