"""Two DV2-Next families. Default runs CPU integrity checks only. No miners or settings.
Each explicit stage requires an already idle single D v2 and a clear desktop.
The numerical throughput includes the on-device comparator and host verification.
"""
from pathlib import Path
from contextlib import ExitStack
import ctypes as c,os,sys,hashlib,json,gzip,time,random,struct,math
D=Path(__file__).resolve().parent
def need(v,msg):
    if not v:raise ValueError(msg)
def sha(v):return hashlib.sha256(v).hexdigest()
need(sys.flags.isolated and sys.dont_write_bytecode,'python -I -B')
ME=sha(Path(__file__).read_bytes())
SPEC='f49a16f7744c5471a9468a296da0af28a4c370377836bfe8a30fded8184e60f1'
b=(D/'pair_refs.json').read_bytes()
need(sha(b)==SPEC,'manifest')
REF=json.loads(b)
need(sha((D/'pair_cases.py').read_bytes())==REF['source'],'oracle')
need(sha((D/'quiet.py').read_bytes())=='4124dd80ea17d6979c215d07575a11b26e77ffeff533cd5e44d5bbc54dd63fc2','idle guard')
sys.path.insert(0,str(D))
import pair_cases as pc
from pair_cases import old,np,LIST,SEEDS,BASE,geometry
from core import P,J,I,U,S,ref,check,SYS
PAD=8192
STAGES=['validate','screen','steady','confirm','qualify']
def path(kind,stage):return D/('next-'+kind+'-'+stage+'.json.gz')
def hold(kind):return D/('next-'+kind+'-review.json')
def batches(kind):return 2 if kind=='integer' else 16
def order(kind,stage,seed,best=None):
    if stage=='validate':return [LIST[kind][:]]
    if stage=='screen':
        names=LIST[kind][:]
        random.Random(seed).shuffle(names)
        return [names,names[::-1]]
    if stage=='qualify':
        need(kind=='sparse' and best in LIST[kind],'FP4 only')
        return [[best]]
    need(best in LIST[kind] and best!=BASE[kind],'selection')
    lst=[best,BASE[kind]]
    return [lst if stage=='steady' else lst[::-1]]
def starts(stage):
    return {'validate':SEEDS[:3],'screen':SEEDS[1:3],'steady':SEEDS[3:4],'confirm':SEEDS[4:],
            'qualify':SEEDS[4:]}[stage]
def timed_minimum(stage):
    return (1800 if stage=='qualify' else 60)*10**9
def expect(kind,stage,winner):
    return [(s,n) for s in starts(stage) for group in order(kind,stage,s,winner) for n in group]
def analyze(doc):
    kind,stage=doc['kind'],doc['stage']
    want=expect(kind,stage,doc['selected'])
    need(want==[(r['seed'],r['name']) for r in doc['rows']],'trial order')
    need(doc['script']==ME and doc['manifest']==SPEC and doc['images']==REF['images'][kind],'image')
    elapsed={};ops={};last=0
    for r in doc['rows']:
        key=r['name'];seed=r['seed']
        g=REF['cases'][kind+str(seed)]
        need(r['reference']==r['observed']==g['expected'] and r['raw_verified']==g['words'] and r['fault_rejected'],'output')
        if stage=='validate':continue
        ends=r['batch_end_ns']
        need(last<=r['start_ns']<r['stop_ns'] and r['stop_ns']-r['start_ns']==r['wall_ns'],'interval order')
        last=r['stop_ns']
        need(len(ends)>0 and 0<ends[0] and all(i<j for i,j in zip(ends,ends[1:])) and ends[-1]<=r['wall_ns'],'wall')
        if stage=='screen':need(len(ends)==1,'screen length')
        else:need(len(ends)>1 and ends[-2]<timed_minimum(stage)<=ends[-1],'continuity')
        need(r['launches']==len(ends)*batches(kind) and r['operations']==g['ops']*r['launches'],'work')
        need(r['all_checked']==r['launches'] and r['wall_ns']-ends[-1]<100000000,'completion')
        need(max(j-i for i,j in zip([0]+ends,ends))<10**9,'gap or suspended process')
        if stage!='screen':
            times=[i for i,_ in r['telemetry']]
            need(times and max(v-u for u,v in zip([0]+times,times+[r['wall_ns']]))<1500000000,'monitor gap')
            need(all(t['limit']==400 and t['C']<65 and not t['flags']&(8|32|64|128) for _,t in r['telemetry']),'device conditions')
        elapsed[key]=elapsed.get(key,0)+r['wall_ns']
        ops[key]=ops.get(key,0)+r['operations']
    if stage=='validate':return {'validated_outputs':sum(x['raw_verified'] for x in doc['rows'])}
    if stage=='screen':need(len(set(ops.values()))==1,'unmatched work')
    rates={k:ops[k]/(1000*elapsed[k]) for k in elapsed}
    if stage=='qualify':
        arm=doc['selected']
        return dict(kernel=arm,wall_ns=elapsed[arm],correct_logical_ops=ops[arm],
             fp4_equivalent_TOPS=rates[arm],meets_numeric_threshold=ops[arm]>=3352*1000*elapsed[arm])
    best=max((k for k in rates if k!=BASE[kind]),key=lambda k:rates[k])
    return dict(candidate=best,baseline=BASE[kind],synthetic_TOPS=rates,
       change_pct=100*(rates[best]/rates[BASE[kind]]-1),
       single_contiguous_window_per_arm=stage in ('steady','confirm'))
def prior(kind,stage):
    win=None;held=[]
    for step in STAGES[:STAGES.index(stage)]:
        record=json.loads(gzip.decompress(path(kind,step).read_bytes()))
        need(record['complete'] and record['kind']==kind and record['stage']==step and record['selected']==win,'prior step')
        need(analyze(record)==record['summary'],'prior audit')
        if step=='screen':win=record['summary']['candidate']
        if step in ('steady','confirm'):held.append(record['summary']['synthetic_TOPS'])
    if stage=='qualify':
        need(kind=='sparse' and len(held)==2,'FP4 qualification')
        win=max((win,BASE[kind]),key=lambda n:min(o[n] for o in held))
        need(min(o[win] for o in held)>=3352,'No confirmed short run near the target')
    return win
def checks():
    pc.coverage()
    for kind in LIST:
        need({n:sha(b) for n,b in pc.images(kind).items()}==REF['images'][kind],'image')
        for seed in SEEDS:
            g=geometry(kind,seed)
            refcase=REF['cases'][kind+str(seed)]
            need(all(refcase[k]==v for k,v in g.items()),'input size drift')
            need(0<pc.blocks(g['words'])<=680,'grid')
        for s in SEEDS[1:3]:
            a,b=order(kind,'screen',s)
            need(a==b[::-1] and set(a)==set(LIST[kind]),'order')
        need(len(set(REF['images'][kind].values()))==len(LIST[kind]),'duplicate')
        need(len(expect(kind,'validate',None))==len(LIST[kind])*3,'trial count')
        need(len(expect(kind,'screen',None))==len(LIST[kind])*4,'repeat count')
        a=LIST[kind][1]
        need(order(kind,'steady',SEEDS[3],a)[0]==order(kind,'confirm',SEEDS[4],a)[0][::-1],'crossover')
        need(not (pc.OLD/(kind+'-screen.json')).exists() or path(kind,'screen').exists(),'check prior screen')
def context(es,kind,watch,names,g4=None):
    dll=c.WinDLL(str(SYS/'nvcuda.dll'))
    def cu(n,*args):check(dll,n,*args)
    watch.guard()
    cu('cuInit',0)
    n=I();cu('cuDeviceGetCount',ref(n))
    need(n.value==1,'GPU count')
    for key,want in [(16,170),(75,12),(76,0)]:
        cu('cuDeviceGetAttribute',ref(n),key,0)
        need(n.value==want,'architecture')
    ctx=P();cu('cuDevicePrimaryCtxRetain',ref(ctx),0)
    es.callback(cu,'cuDevicePrimaryCtxRelease_v2',0)
    cu('cuCtxSetCurrent',ctx);es.callback(cu,'cuCtxSetCurrent',P())
    def module(blob,fn):
        m,h=P(),P()
        cu('cuModuleLoadData',ref(m),S(blob))
        es.callback(cu,'cuModuleUnload',m)
        cu('cuModuleGetFunction',ref(h),m,fn)
        return h
    functions={}
    registry=pc.images(kind) if g4 is None else g4.images()
    need(names<=set(registry),'unknown image')
    for name,img in registry.items():
        if name not in names:continue
        fn=module(img,b'basis' if kind=='integer' else b'dual')
        if g4 is not None:
            need(kind=='integer','G4 only supports INT8')
            t,h=g4.resources(name)
        else:
            m=old.build['records'][name]
            t,h=m['threads'],m['dynamic']
        if h>49152:cu('cuFuncSetAttribute',fn,8,h)
        cu('cuOccupancyMaxActiveBlocksPerMultiprocessor',ref(n),fn,t,U(h))
        need(1<=n.value<=4,'occupancy')
        functions[name]=fn,t,h
    verifier=module(pc.CHECKER,b'all_words')
    stream=P()
    cu('cuStreamCreate',ref(stream),1)
    es.callback(cu,'cuStreamDestroy_v2',stream)
    return cu,stream,functions,verifier
def phase(es,kind,seed,doc,watch,state,limit,fixed=None):
    cu,stream,functions,verify=state
    def sync():cu('cuStreamSynchronize',stream)
    stage=doc['stage'];count=batches(kind)
    def check_load():
        need(time.monotonic()<limit,'stage budget')
        return watch.guard()
    check_load()
    if fixed is None:
        arr,expected,facts=pc.dataset(kind,seed)
        need(facts==REF['cases'][kind+str(seed)],'CPU data changed')
    else:
        need(kind=='integer' and stage in ('validate','fixed'),'fixed mode')
        arr,expected,facts=fixed.dataset(seed)
        need(stage=='validate' or fixed.launches>0 and fixed.launches%count==0,'fixed batch')
    size=facts['bytes'];gcount=pc.blocks(facts['words']);lanes=gcount*256
    def mem(n):
        need(0<n<=320*1024**2,'size')
        p=U()
        cu('cuMemAlloc_v2',ref(p),U(n))
        es.callback(cu,'cuMemFree_v2',p)
        return p
    def upload(a):
        check_load()
        p=mem(a.nbytes)
        cu('cuMemcpyHtoD_v2',p,P(a.ctypes.data),U(a.nbytes))
        return p
    def read(p,n):
        buf=c.create_string_buffer(n)
        cu('cuMemcpyDtoH_v2',buf,p,U(n))
        return buf.raw
    inputs=[upload(x) for x in arr]
    gold=upload(expected)
    buf=mem(size+2*PAD)
    dst=U(buf.value+PAD)
    endpad=U(dst.value+size)
    scores=mem(count*4)
    es.callback(sync)
    def edge():
        need(read(buf,PAD)==read(endpad,PAD)==b'\xa5'*PAD,'memory boundary')
    def fill(p,n,value):
        cu('cuMemsetD8Async',p,value,U(n),stream)
    def args(a):return (P*len(a))(*(c.addressof(x) for x in a))
    main=inputs+[dst,J(facts['k'])]
    av=args(main)
    # Keep argument storage alive through the calls.
    tests=[[dst,gold,J(facts['words']//4),U(scores.value+i*4)] for i in range(count)]
    testargs=[args(v) for v in tests]
    def compare(i):cu('cuLaunchKernel',verify,gcount,1,1,256,1,1,0,stream,testargs[i],None)
    def scores_are(n,value):
        need(struct.unpack('<'+str(n)+'I',read(scores,n*4))==(value,)*n,'comparator mismatch')
    def check_full(p,poison=False):
        expected_bytes=memoryview(expected).cast('B')
        actual_digest=hashlib.sha256()
        chunk=8*1024**2
        for off in range(0,size,chunk):
            check_load()
            length=min(chunk,size-off)
            actual=read(U(p.value+off),length)
            actual_digest.update(actual)
            if poison:need(actual==b'\xff'*length,'comparator missed an element')
            else:need(actual==expected_bytes[off:off+length],'full output mismatch')
        found=actual_digest.hexdigest()
        if not poison:need(found==facts['expected'],'observed output digest')
        return found
    fill(buf,size+2*PAD,0xa5);sync()
    check_full(gold)
    # Seed faults at the two extrema in separate comparisons. Correct count drops by
    # exactly one lane. The checker must also overwrite every vector after reading it.
    doc['in_progress']={'seed':seed,'name':'all_words','part':'negative'}
    for off in (0,size-4):
        check_load()
        cu('cuMemcpyDtoDAsync_v2',dst,gold,U(size),stream)
        fill(U(dst.value+off),4,0xff)
        fill(scores,count*4,0)
        compare(0);sync();scores_are(1,lanes-1)
    edge()
    if stage=='validate' or fixed is not None:check_full(dst,True)
    def launch(key):
        fun,threads,shared=functions[key]
        if fixed is None:
            grid,ops,stride=old.specs(key,facts['z'],facts['k'])
        else:
            grid,ops,stride=fixed.shape(key,threads,shared)
        need(ops==facts['ops'] and stride*facts['z']==size,'shape')
        cu('cuLaunchKernel',fun,*grid,threads,1,1,shared,stream,av,None)
    # Validate each actual binary, including on every held-out seed, before timing.
    groups=order(kind,stage,seed,doc['selected']) if fixed is None else [fixed.sequence]
    observed={}
    for key in dict.fromkeys(groups[0]):
        doc['in_progress']={'seed':seed,'name':key,'part':'raw'}
        check_load()
        fill(dst,size,0xff)
        launch(key);sync()
        observed[key]=check_full(dst);edge()
        fill(scores,count*4,0)
        compare(0);sync();scores_are(1,lanes)
        if fixed is not None:
            check_full(dst,True);edge()
            fixed.receipt(key,facts,observed[key],lanes)
        if stage=='validate':
            doc['rows'].append(dict(seed=seed,name=key,raw_verified=facts['words'],
              reference=facts['expected'],observed=observed[key],fault_rejected=True))
    if stage=='validate':return
    for order_in_round in groups:
        for key in order_in_round:
            doc['in_progress']={'seed':seed,'name':key,'part':'checked_batches'}
            check_load()
            ends=[]; observations=[]
            begin=time.perf_counter_ns()
            while fixed is None or len(ends)*count<fixed.launches:
                sample=check_load()
                if sample is not None:observations.append([time.perf_counter_ns()-begin,sample])
                start=time.perf_counter_ns()
                fill(scores,count*4,0)
                for i in range(count):
                    launch(key);compare(i)
                sync()
                scores_are(count,lanes)
                edge()
                finish=time.perf_counter_ns()
                need(0<finish-start<500000000,'batch duration')
                ends.append(finish-begin)
                if fixed is None and (stage=='screen' or ends[-1]>=timed_minimum(stage)):break
            final=time.perf_counter_ns()
            duration=final-begin
            if fixed is not None:
                need(count*len(ends)==fixed.launches and ends[-1]>=fixed.min_ns,'fixed work or duration insufficient')
            doc['rows'].append(dict(seed=seed,name=key,raw_verified=facts['words'],reference=facts['expected'],
                observed=observed[key],fault_rejected=True,wall_ns=duration,batch_end_ns=ends,launches=count*len(ends),
                start_ns=begin-doc['origin'],stop_ns=final-doc['origin'],
                all_checked=count*len(ends),operations=facts['ops']*count*len(ends),telemetry=observations))
    check_full(gold)
def run(kind,stage):
    import quiet
    dest=path(kind,stage)
    need(not hold(kind).exists(),'review the prior numerical failure first')
    need(not dest.exists(),'completed stage')
    win=prior(kind,stage)
    if quiet.competing() or not quiet.untouched():
        print('Busy, no CUDA run.')
        return
    doc=dict(scope=('single contiguous sparse FP4 run' if stage=='qualify' else 'synthetic screen or control only'),kind=kind,stage=stage,
             images=REF['images'][kind],manifest=SPEC,script=ME,selected=win,complete=False,rows=[])
    with ExitStack() as es:
        watch=quiet.Watch(es)
        doc['device']=watch.card
        doc['start_utc_s']=int(time.time())
        doc['origin']=time.perf_counter_ns()
        limit=time.monotonic()+(1860 if stage=='qualify' else 90 if stage in ('validate','screen') else 180)
        dev=context(es,kind,watch,{n for _,n in expect(kind,stage,win)})
        for seed in starts(stage):
            try:
                with ExitStack() as s:phase(s,kind,seed,doc,watch,dev,limit)
            except ValueError as e:
                if str(e) in ('full output mismatch','memory boundary','comparator missed an element',
                              'comparator mismatch','observed output digest','CPU data changed'):
                    info=dict(kind=kind,stage=stage,complete=False,manifest=SPEC,script=ME,
                              at=doc.get('in_progress'),error=str(e),finished_rows=len(doc['rows']))
                    with hold(kind).open('x',encoding='ascii') as f:json.dump(info,f,indent=1)
                raise
        doc.pop('in_progress',None)
        doc.pop('origin')
        time.sleep(.16)
        watch.guard(force=True)
        need(not quiet.competing() and quiet.untouched() and quiet.health()==watch.card,'setup changed')
        doc['summary']=analyze(doc)
    doc['complete']=True
    b=json.dumps(doc,separators=(',',':'),allow_nan=False).encode('ascii')
    with dest.open('xb') as f:f.write(gzip.compress(b,compresslevel=3,mtime=0))
    need(json.loads(gzip.decompress(dest.read_bytes()))==doc,'output integrity')
    print(kind,stage,doc['summary'])
if __name__=='__main__':
    checks()
    if sys.argv[1:2]==['g4']:
        sys.path.insert(0,str(D.parent/'DV2-Mix8'))
        import fixed13
        fixed13.main(sys.modules[__name__],sys.argv[2:])
    elif len(sys.argv)==1:print('CPU only. All image, geometry, ordering and coverage checks passed.')
    elif len(sys.argv)==3 and sys.argv[1] in LIST and sys.argv[2] in STAGES:run(*sys.argv[1:])
    else:raise ValueError('Use integer or sparse, then validate, screen, steady, confirm, or qualify (FP4 only).')

