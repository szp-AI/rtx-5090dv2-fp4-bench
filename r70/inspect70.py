"""Independently replay release times, readback order, monitor coverage and throughput."""
from pathlib import Path
from fractions import Fraction
from statistics import median
import gzip,json,sys,math
sys.path.insert(0,str(Path(__file__).resolve().parent))
import scheme70 as d
from scheme70 import HOME,OPS,N,D,FLIGHT,W,TAGS,encode,need,hexof
NS=10**9
def nat(x):return type(x) is int and 0<=x<2**53
def fixtures():
    return json.loads(d.locked(HOME/'fixtures70.json','54de3ad02d948972b5385f2003881ca1483426d488ad8ad04ec1a7dca256c24a'))
def expected(test,ctx):
    import frames
    need(len(test['rows'])==len(test['pages'])==25,'frame count')
    wires=set();golds=set();receipts=[]
    for j,entry in enumerate(test['rows']):
        b=bytes.fromhex(entry);log=bytearray()
        need(len(b)==1088 and hexof(b)==test['pages'][j],'frame digest')
        parts=[]
        for h in range(N):
            wire=b[64*h:64*h+32];gold=b[64*h+32:64*h+64]
            wires.add(wire);golds.add(gold)
            parts.append((j*N+h,wire,gold));log.extend(wire+gold+gold)
        index=frames.batch(ctx,j,parts)
        need(index==b[-32:],'indexed receipt')
        log.extend(2*b[-64:-32]+2*index)
        need(len(log)==104*N,'receipt size')
        receipts.append(bytes(log))
    need(len(wires)==len(golds)==400,'distinct')
    return receipts
def validate(rows,stamps,late,host):
    begin,boot,drain,close,end=stamps
    need(all(nat(t) for t in stamps) and 0<begin<boot<drain<=close<=end<120*NS,'work scope')
    old=boot;download=boot;receive=boot;compare=boot;signed=boot
    fence=[0,0,0]
    for i,row in enumerate(rows):
        need(len(row)==14 and all(nat(x) for x in row),'values')
        a,b,c,r,z,h,y,j,u,p,v,t,w,span=row
        need(old<=a<b<=c<=r<=h<=y<=j<=drain and c<=z<=h,'clock order')
        need(download<=z and compare<=h and signed<=j,'reader order')
        if i>=D:need(rows[i-D][7]<=a,'overwrite')
        if i>=FLIGHT:need(rows[i-FLIGHT][6]<=a,'download cap')
        if i+FLIGHT<=len(rows):need(rows[i+FLIGHT-1][3]<=h,'queue depth')
        if late:
            if i+1<len(rows):need(rows[i+1][2]<=z<=rows[i+1][3],'postponed')
            else:need(r<=z<=rows[max(0,i-2)][5],'tail read')
        else:need(z<=r,'immediate')
        if host:
            need(not any(row[8:]),'host-only')
        else:
            need(min(u,v,w)>0 and 0<span<NS and max(u,p,v,t,w)<NS,'event duration')
            need(abs(u+p+v+t+w-span)<=6000 and span*999<=1000*(h-b)+2*10**6,'clock spread')
            for q,dt in enumerate((u,v,w)):
                ready=b*1000 if not q else fence[q-1]
                fence[q]=max(ready,fence[q])+max(0,999*dt-2*10**6)
            need(fence[2]<=1000*h,'overlap')
        old=r;download=z;receive=h;compare=y;signed=j
    need(rows[-1][7]<=drain and receive<close,'final receipt')
def check_parts(parts,orders,plan,receipts,host):
    need(len(parts)==len(orders),'group count')
    prev=0
    for item,expected_job in zip(parts,orders,strict=True):
        need(set(item)==set('run start_ns boot_ns drain_ns close_ns end_ns units words errors guards record_hash rows'.split()),'fields')
        need(encode(item['run'])==encode(expected_job),'assignment')
        phase,side,index,k,start,n=expected_job
        need(item['units']==len(item['rows'])==n and item['words']==n*W and
            type(item['errors']) is int and item['errors']==0 and item['guards'] is True,'results')
        raw=b''.join(receipts[start//N:(start+n)//N])
        need(hexof(raw)==item['record_hash'],'receipt')
        stamps=[item[x+'_ns'] for x in ('start','boot','drain','close','end')]
        validate(item['rows'],stamps,k in plan['deferred'],host)
        need(stamps[0]>prev,'scope order')
        prev=stamps[-1]
def monitors(doc,parts):
    import review as r,clients,power_interval as pi
    from observer import verify_sample
    m=doc['samples'];cp=doc['checkpoints']
    need(doc['seen'] is doc['final_check'] is doc['after_release'] is True and
        m[0]['delta_mJ']==0 and m[-1]['sample_ns']<=doc['end_ns']<120*NS,'guard span')
    need(len(cp)==12+2+sum(2+q['units'] for q in parts),'checkpoint count')
    for k,v in enumerate(m):
        need(set(v)==set('start_ns e0_ns e1_ns sample_ns delta_mJ W limit enforced C clock util flags compute external new_mixed retry_bad'.split()),'sample')
        need(all(type(x) in (float,int) and math.isfinite(x) and x>=0 for x in v.values()),'values')
        need(all(nat(v[h]) for h in 'start_ns e0_ns e1_ns sample_ns delta_mJ C clock util flags new_mixed retry_bad'.split()),'type')
        verify_sample(v)
        need(v['compute']<=v['external'] and v['util']<=100 and v['W']>0,'measurement')
        if k<12:
            need(v['W']<170 and v['util']<25 and v['C']<60,'idle')
            if k:need(v['start_ns']>=m[k-1]['sample_ns']+990000000,'idle time')
        if k>=4:need(min(t['external'] for t in m[k-4:k+1])<15,'external load')
    need(m[11]['start_ns']>=11900000000,'idle length')
    checks=clients.sequence(doc)
    values=r.retries(m,doc['rechecks'])
    need(all(x['W']>0 for x in values),'power')
    point=cursor=prior=0;last=-NS
    def step(force,left,right):
        nonlocal point,cursor,prior,last
        lo,ix=cp[point];point+=1
        need(nat(lo) and type(ix) is int and prior<=lo,'checkpoint')
        due=force or lo-last>=205000000
        need(ix==(cursor if due else -1),'due')
        if due:
            row=m[cursor];cursor+=1
            need(row['start_ns']==lo,'monitor timestamp')
            prior=row['sample_ns'];last=lo
        else:prior=lo
        need(left<=lo<=prior<=right,'placement')
    for i in range(12):step(True,0,parts[0]['start_ns'])
    first=0
    for part in parts:
        step(True,first,part['start_ns'])
        a=part['boot_ns']
        for j,row in enumerate(part['rows']):
            step(False,a,row[0])
            if j>=FLIGHT:need(prior<=part['rows'][j-FLIGHT][5],'monitor before receive')
            a=row[3]
        step(True,part['close_ns'],part['end_ns'])
        first=part['end_ns']
    for i in range(2):step(True,first,doc['end_ns'])
    need(cursor==len(m) and point==len(cp),'coverage')
    a=parts[4]['start_ns'];z=parts[-1]['end_ns']
    power=pi.compare(m,a,z)
    live=[x for x in m if a<=x['start_ns'] and x['sample_ns']<=z]
    return dict(primary=len(m),pairs=checks,within=len(live),bit4=sum(bool(x['flags']&4) for x in live),
        peak_C=max(z['C'] for z in values),max_W=max(z['W'] for z in values),rechecks=len(doc['rechecks']),
        max_external=max(x['external'] for x in m),max_compute=max(x['compute'] for x in m),energy=power)
def stats(xs):
    return [len(xs),min(xs),int(2*median(xs)),max(xs),sum(xs)]
def analyze(segments,p):
    groups={tag:[q for q in segments if q['run'][3]==tag] for tag in TAGS}
    need(all(len(v)==8 and sum(x['units'] for x in v)==384 for v in groups.values()),'volume')
    def metrics(parts):
        span=sum(q['end_ns']-q['start_ns'] for q in parts)
        allrows=[v for q in parts for v in q['rows']]
        core=sum(t[10] for t in allrows)
        extra=[q['rows'][i][5]-q['rows'][i-1][5]-q['rows'][i][10] for q in parts for i in range(1,q['units'])]
        steady=sum(q['rows'][-1][5]-q['rows'][0][5] for q in parts)
        need(steady>0,'arrival range')
        return dict(shots=len(allrows),wall_ns=span,core_ns=core,arrival_ns=steady,
            wall_TOPS=len(allrows)*OPS/(1000*span),event_TOPS=len(allrows)*OPS/(1000*core),
            operations_per_arrival_interval_TOPS=len(extra)*OPS/(1000*steady),
            gaps=stats(extra),stages=[stats([z[k] for z in allrows]) for k in range(8,14)],
            startup=stats([q['boot_ns']-q['start_ns'] for q in parts]),
            close=stats([q['end_ns']-q['rows'][-1][5] for q in parts]))
    scores={};shortlist=[]
    for tag,v in groups.items():
        result=metrics(v)
        ref=groups['base']
        def times(q):return [z['end_ns']-z['start_ns'] for z in q]
        t=times(v);base=times(ref)
        need([q['run'][4] for q in v]==[q['run'][4] for q in ref],'input')
        gains=[Fraction(sum(base[i:j]),sum(t[i:j])) for i,j in [(0,8),(0,4),(4,8)]]
        wins=sum(a>b for a,b in zip(base,t))
        loo=min(Fraction(sum(base)-a,sum(t)-b) for a,b in zip(base,t))
        cutoff=Fraction(10000+p['gain_basis_points'],10000)
        any_better=all(q>cutoff for q in gains) and wins>=p['min_wins'] and loo>1
        if tag!='base' and any_better:shortlist.append(tag)
        result.update(segments=t,ratios=[float(x) for x in gains],faster=wins,leave_min=float(loo))
        scores[tag]=result
    return dict(scores=scores,eligible=shortlist,complete_segments=len(segments),
        active_elapsed_ns=segments[-1]['end_ns']-segments[0]['start_ns'])
def assess(doc):
    p=d.recipe();_,key,_=d.imports()
    test=fixtures();book=expected(test,bytes.fromhex(key['context']))
    need((HOME/'method70.json').read_bytes()==encode(p)+b'\n','policy')
    host=doc['kind']=='host'
    base=set('kind method sources fixtures complete negative segments'.split())
    if not host:base.update('samples checkpoints rechecks client_checks seen final_check after_release end_ns'.split())
    need(set(doc)==base and doc['kind'] in ('device','host') and doc['complete'] is True and doc['negative']==13,'scope')
    need(doc['method']==hexof(encode(p)) and doc['sources']==d.identity() and doc['fixtures']==hexof(encode(test)),'code')
    parts=doc['segments']
    check_parts(parts,p['orders'][:4] if host else p['orders'],p,book,host)
    n=sum(z['units'] for z in parts)
    result=dict(validated_words=n*W,shots=n,trial=doc['kind'],duration_result=None)
    if not host:
        monitors_result=monitors(doc,parts)
        score=analyze(parts[4:],p)
        power=monitors_result['energy']
        valid=power['consistent'] is True and power['enough_coverage'] is True
        result.update(monitor=monitors_result,stats=score,power_pass=valid,
            follow_up=score['eligible'] if valid else [])
    return result
def main():
    need(len(sys.argv)==2,'one file')
    raw=Path(sys.argv[1]).read_bytes();s=gzip.decompress(raw)
    d=json.loads(s);need(encode(d)==s,'encoding')
    score=assess(d);score['source']=hexof(raw)
    print(encode(score).decode('ascii'))
if __name__=='__main__':main()
