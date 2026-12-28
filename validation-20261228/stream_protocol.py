"""Evidence protocol for a single sparse FP4 stream. Standard library only.
CPU rehearsals and short GPU pilots have no qualification status.
"""
from pathlib import Path
import collections,gzip,hashlib,json,math,struct
from statistics import median
NS=10**9
DURATION=1800*NS
N=16
EPOCH=86_080
I=12_552_120
B=16_711_680
WORDS=4_177_920
M=510
PAD=16_384
OPS=M*128*64*2*128*32_768*2
GOAL=3352
RING=6
FLIGHT=3
COLUMNS='packed_start encoded enqueued expected_ready received compared signed prep_ns kernel_ns read_ns'.split()
LANES='physical_input ref_shot ref_batch gpu_shot gpu_batch'.split()
MODE='structured-R36/E2M1-UE8M0-4X/ordered-sparse-2of4/v1'
DEVICE='RTX 5090 D v2, SM120a, 170 SM, 400 W setting'
HOST='CPU-only transport rehearsal'
RULE='logical-sparse-FMA2/monotonic-host-all-in/16-per-batch/five-readers/v1'
def need(x,msg):
    if not x:raise ValueError(msg)
def h(data):return hashlib.sha256(data).digest()
def sha(data):return h(data).hex()
def encode(obj):return json.dumps(obj,sort_keys=True,allow_nan=False,separators=(',',':')).encode('ascii')
def number(x):return type(x) is int and x>=0
def bound_integer(x,maxv=10**18):return number(x) and x<=maxv
def cut(path):
    b=Path(path).read_bytes()
    return gzip.decompress(b) if b[:2]==b'\x1f\x8b' else b
def read(path):return json.loads(cut(path))
def save(path,x,compress=True):
    b=encode(x)
    with path.open('xb') as f:f.write(gzip.compress(b,compresslevel=4,mtime=0) if compress else b)
    need(cut(path)==b,'readback failure')
    return sha(b)
def image_contract(name,addr):
    need(type(name) is str and name and type(addr) is str and len(bytes.fromhex(addr))==32,'image id')
    return dict(tag=name,image=addr)
def ctx(epoch,contract,mode):
    # Same 7-field frame layout as R40. Actual device and execution policy
    # replace the CPU-only identifiers. Never borrow the host replay token.
    plan=epoch['plan']
    fields=[plan['id'],DEVICE if mode!='host' else HOST,contract,
            [plan['seed'],plan['nonce'],I,plan['wire']],
            [plan['host_source'],plan['native_source'],'transform-v1',WORDS],
            [EPOCH,mode,FLIGHT,RING,N,DURATION],
            [MODE,'RAW53_FP32_LE/1','SHOTLIST55_SHA256/1',RULE]]
    body=b'CTX55/1\0'+b''.join(h(encode(v)) for v in fields)+struct.pack('<QI',EPOCH,N)
    need(len(body)==244,'context length')
    return h(body)
def index_digest(context,batch,records):
    need(len(context)==32 and 0<=batch<EPOCH//N and len(records)==N,'index')
    buf=bytearray(b'SHOTLIST55_SHA256/1\0'+context+struct.pack('<QQIQ',batch,batch*N,N,N*B))
    for i,(v,wire,digest) in enumerate(records):
        need(v==batch*N+i and len(wire)==len(digest)==32,'batch order')
        buf.extend(struct.pack('<QQ32sQ32s',v,I,wire,B,digest))
    need(len(buf)==1488,'index size')
    return h(buf)
def locks(items,contract,mode):
    seen=[set(),set()];leaves=[];roots=[];info=[]
    for folder in items:
        p=read(folder/'plan.json');lock=read(folder/'lock.json');raw=(folder/'expected.bin').read_bytes()
        need(lock['manifest']==sha(raw) and len(raw)==lock['size']==(EPOCH+EPOCH//N)*64,'expected digest file')
        need(lock['plan']==sha((folder/'plan.json').read_bytes()) and p['shots']==EPOCH and
             (p['words'],p['input_bytes'],p['group'])==(WORDS,I,N),'plan')
        item=dict(plan=p,lock=lock)
        live=ctx(item,contract,mode);origin=bytes.fromhex(lock['context'])
        item.update(context=live.hex());info.append(item)
        for j in range(EPOCH//N):
            off=j*(N+1)*64;seq=[]
            for k in range(N):
                pair=(raw[off:off+32],raw[off+32:off+64]);off+=64
                for q,value in zip(seen,pair):
                    need(value not in q,'repeated input or output');q.add(value)
                leaves.append(pair);seq.append((j*N+k,*pair))
            need(raw[off+32:off+64]==index_digest(origin,j,seq),'pre-sealed batch')
            roots.append((raw[off:off+32],index_digest(live,j,seq)))
        item['expected_index_sha256']=sha(b''.join(v[1] for v in roots[-EPOCH//N:]))
    return info,leaves,roots
def tops(n,t):
    need(number(n) and number(t) and t>0,'integer work')
    return n*OPS/(t*1000)
def threshold(n,t):
    need(number(n) and number(t) and t>0,'integer threshold')
    return n*OPS>=GOAL*1000*t
def stats(q):
    a=sorted(q)
    return dict(n=len(a),minimum=a[0],p01=a[(len(a)-1)//100],median=median(a),
                mean=sum(a)/len(a),p95=a[math.ceil(.95*len(a))-1],p99=a[math.ceil(.99*len(a))-1],maximum=a[-1])
# Each event spans an asynchronous interval. Test a one-sided lower
# duration with 1,000 ppm + 2 us per measurement and a fixed 1 ms
# cross-clock allowance at a host boundary. These are audit tolerances.
def least_ps(ns):
    return max(0,ns*999-2_000_000)
def serial_possible(total,shots,elapsed):
    return all(number(v) for v in (total,shots,elapsed)) and total*999-2_000_000*shots<=1000*(elapsed+1_000_000)
def rows_ok(data,mode,elapsed):
    need(data and len(data)%N==0 and number(elapsed) and elapsed and elapsed<=1900*NS,'length')
    prev_ready=prev_recv=prev_sig=0
    compute=upload=event_sum=0
    for j,row in enumerate(data):
        need(len(row)==len(COLUMNS) and all(bound_integer(x,elapsed) for x in row),'timestamp')
        a,b,c,d,e,f,g,u,v,w=row
        need(prev_ready<=a<b<=c<=d<=e<=f<=g<=elapsed,'time order')
        need(e>=prev_recv and g>=prev_sig,'commit order')
        if j>=RING:need(a>=data[j-RING][6],'slot reused too early')
        if j>=FLIGHT:need(a>=data[j-FLIGHT][5],'queue depth')
        if j+FLIGHT<len(data):need(e<=data[j+FLIGHT][0],'retirement')
        if mode=='host':need(u==v==w==0,'no GPU timing')
        else:
            need(0<u<NS and 0<v<NS and 0<w<NS and v<=e-b+1_000_000,'event span')
            # A single upload and a single compute stream execute in order.
            # The read spans from compute end to read completion. It can
            # overlap *other* shots, so add it only at the current endpoint.
            upload=max(b*1000,upload)+least_ps(u)
            compute=max(compute,upload)+least_ps(v)
            need(compute+least_ps(w)<=(e+1_000_000)*1000,'serial event path')
            event_sum+=v
        prev_ready=d;prev_recv=e;prev_sig=g
    need(serial_possible(event_sum,len(data),elapsed),'event sum exceeds wall interval')
    if mode=='duration':
        # Stop after the first complete group whose newest received record
        # at the submission boundary already covers the fixed exposure.
        need(data[-FLIGHT-1][4]>=DURATION and elapsed>=DURATION,'short exposure')
        if len(data)>N:need(data[-FLIGHT-1-N][4]<DURATION,'late continuation')
    else:need(mode in ('pilot','host'),'mode')
def receipts_ok(raw,epochs,expected,roots,n):
    need(len(raw)==n*96+(n//N)*128 and n<=len(expected) and n%N==0 and n,'receipts')
    off=0;observed=[];ref=[]
    for i in range(n):
        x,y,z=(raw[off+j:off+j+32] for j in (0,32,64));off+=96
        need((x,y)==expected[i] and y==z,'shot digest')
        local=i%EPOCH
        observed.append((local,x,y));ref.append((local,x,z))
        if (i+1)%N==0:
            a,b,c,d=(raw[off+j:off+j+32] for j in (0,32,64,96));off+=128
            context=bytes.fromhex(epochs[i//EPOCH]['context'])
            need(a==b and (a,c)==roots[i//N] and c==d and
                 c==index_digest(context,local//N,observed) and d==index_digest(context,local//N,ref),'batch receipt')
            observed.clear();ref.clear()
    need(off==len(raw) and not observed and not ref,'receipt tail')
def summary(data,mode,elapsed):
    rows_ok(data,mode,elapsed)
    n=len(data);times=[r[6] for r in data]
    evt=sum(t[8] for t in data)
    m=dict(shots=n,batches=n//N,words=n*WORDS,logical_ops=n*OPS if mode!='host' else 0,monotonic_ns=elapsed,mode=mode,
       checked_input_bytes=n*I,checked_output_bytes=n*B,four_raw_hash_bytes=4*n*B,physical_input_hash_bytes=n*I,
       first_receipt_ns=times[0],last_receive_ns=data[-1][4],last_verified_ns=times[-1],
       join_and_guard_ns=elapsed-times[-1],full_rate=None,qualified=None,event_rate=None)
    if mode=='host':return m
    total=tops(n,elapsed);ee=tops(n,evt)
    m.update(full_rate=total,event_rate=ee,nonzero_equivalent_rate=total/2,
             goal_ratio=total/GOAL,aggregate_event_ns=evt,headroom_needed_percent=(GOAL/total-1)*100,
             rate_threshold=threshold(n,elapsed),qualified=None,
             required_shots=(elapsed*1000*GOAL+OPS-1)//OPS,
             pcie_prep_ns=stats([x[7] for x in data]),kernel_ns=stats([x[8] for x in data]),
             read_after_event_ns=stats([x[9] for x in data]),signed_latency_ns=stats([x[6]-x[0] for x in data]))
    if mode=='duration':
        import bisect
        a=0;full=[]
        for j in range(1,31):
            b=bisect.bisect_right(times,j*60*NS)
            full.append(b-a);a=b
        m.update(minute_shots=full,minute_rate=stats([tops(k,60*NS) for k in full]),
              after_1800_shots=n-a,first5=tops(sum(full[:5]),300*NS),last5=tops(sum(full[-5:]),300*NS))
    return m
