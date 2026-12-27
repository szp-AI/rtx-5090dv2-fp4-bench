"""Standard-library replay. Verify CPU-only timing, order, byte digests and batches."""
from pathlib import Path
import sys,struct,ast,zipfile,json,gzip,collections,statistics,math
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from frames import *
KEYS=['start','encoded','ref_ready','emulated','released','cmp_begin','cmp_done',
      'in_start','in_end','rs_start','rs_end','rb_start','rb_end',
      'ts_start','ts_end','tb_start','tb_end','verified']
def content(path):
    check(path.stat().st_size<40*1024**2,'archive limit')
    pieces={}
    with zipfile.ZipFile(path,'r') as z:
        check(sorted(z.namelist())==['finals.npy','metadata.npy','receipts.npy','samples.npy'],'files')
        for f in z.infolist():
            check(0<f.file_size<20*1024**2,'member limit')
            b=z.read(f)
            check(b[:8]==b'\x93NUMPY\x01\x00','npy type')
            k=int.from_bytes(b[8:10],'little')
            check(0<k<8192 and 10+k<len(b),'array size')
            a=ast.literal_eval(b[10:10+k].decode('ascii'))
            check(a['fortran_order'] is False,'storage order')
            pieces[f.filename[:-4]]=a['descr'],a['shape'],b[10+k:]
    dtype,shape,raw=pieces.pop('metadata')
    check(not shape and len(raw)<64000 and dtype=='<U'+str(len(raw)//4),'metadata')
    m=json.loads(raw.decode('utf-32le'))
    n=m['samples']
    check(type(n) is int and n in (64,L),'count')
    for key,t,s in [('samples','<i8',(n,len(KEYS))),('receipts','|u1',(n,96)),('finals','|u1',(n//N,128))]:
        dtype,shape,raw=pieces[key]
        check(dtype==t and shape==s and len(raw)==math.prod(s)*int(t[-1]),'shape '+key)
        pieces[key]=raw
    return m,pieces
def distribution(a):
    b=sorted(a)
    return dict(min=b[0],median=statistics.median(b),p95=b[math.ceil(len(b)*.95)-1],
            p99=b[math.ceil(len(b)*.99)-1],max=b[-1],mean=statistics.mean(b))
def verify(m,parts,expect):
    check(m['device_pass'] is None and m['measured_pcie'] is False and m['commands_gpu'] is False
        and m['scope']=='CPU synthetic only','device claim')
    p=m['plan']
    check(p['shots']==L and p['period_ns']==PERIOD and p['model_delay_ns']==12000000 and
          p['words']*4==B and p['input_bytes']==I and p['group']==N and p['external_reviewer'] is False
          and p['device_pass'] is None and p['mode']=='raw complete shot readers','plan')
    check(m['fields']==KEYS and m['ring']==4 and m['controls']==13,'layout')
    n=m['samples'];pace=m['pace_ns'];delay=m['model_delay_ns']
    check((n==L and m['flag']=='heldout' and m['chunk']==0 and pace==PERIOD and delay==12000000) or
          (n==64 and ((pace==delay==0 and m['chunk'] in [0,65536]) or
             (pace==PERIOD and delay==12000000 and m['chunk']==0))),'schedule')
    check(sha(expect).hex()==m['lock'] and len(expect)==64*(n+n//N),'lock')
    for k,buf in parts.items():check(sha(buf).hex()==m['columns' if k=='samples' else k],'file '+k)
    ctx=plan_context(p)
    times=parts['samples']
    shots=parts['receipts']
    batches=parts['finals']
    pending=collections.deque()
    group=[]
    distinct=[set(),set()]
    members=collections.defaultdict(list)
    tiles=[]
    last=[0]*len(KEYS)
    for i,x in enumerate(struct.iter_unpack('<18q',times)):
        start,enc,ref,emul,release,c0,c1=x[:7];end=x[-1]
        check(i*pace<=start<enc<ref<emul<=release<=c0<c1<=end<=m['elapsed_ns'],'work order')
        check(release-start>=delay and start>=last[6] and end>=last[-1],'release order')
        if len(pending)==m['ring']:check(start>=pending.popleft(),'slot overwritten')
        pending.append(end)
        for at,prior,key in [(7,enc,'input'),(9,ref,'reference_shot'),(11,ref,'reference_batch'),
                             (13,release,'simulated_shot'),(15,release,'simulated_batch')]:
            check(prior<=x[at]<x[at+1]<=end and x[at]>=last[at+1],'reader '+key)
            members[key].append(x[at+1]-x[at])
        last=x
        k=96*i
        a,got,gold=shots[k:k+32],shots[k+32:k+64],shots[k+64:k+96]
        j=i//N;off=(i+j)*64
        check(a+got==expect[off:off+64] and got==gold,'wrong shot')
        distinct[0].add(a);distinct[1].add(got);group.append((i,a,got))
        if len(group)==N:
            e=expect[off+64:off+128]
            check(e[32:]==batch(ctx,j,group) and batches[128*j:128*(j+1)]==e[:32]*2+e[32:]*2,'batch receipt')
            group.clear()
        for key,value in [('pack',enc-start),('oracle',ref-enc),('decode',emul-ref),('compare',c1-c0),
            ('commit',end-max(x[6:17:2])),('release_to_end',end-release),('service',end-start),
            ('start_lag',start-i*pace),('due_lag',end-(i+1)*pace)]:
            members[key].append(value)
        if i%64==0:first=start
        if i%64==63:
            block=members['service'][-64:];lag=members['due_lag'][-64:]
            tiles.append([i-63,first,end,sum(v>PERIOD for v in block),max(block),
                  sum(v>0 for v in lag) if pace else 0,max(lag) if pace else 0])
    check(len(distinct[0])==len(distinct[1])==n and not group and len(tiles)*64==n,'uniqueness')
    elapsed=m['elapsed_ns']
    check(0<=elapsed-end<100000000,'finalization')
    if not pace:
        del members['start_lag'],members['due_lag']
    return dict(scope='synthetic CPU only',device_pass=None,pcie_pass=None,shots=n,lock=m['lock'],
                context=ctx.hex(),mode=m['flag'],chunk=m['chunk'],pace_ns=pace,
                model_delay_ns=delay,elapsed_ns=elapsed,stats_ns={k:distribution(v) for k,v in members.items()},
                words=n*(B//4),input_bytes=n*I,hashed_raw_output_bytes=n*B*4,batches=n//N,
                service_over_period=sum(t[3] for t in tiles),after_due=sum(t[5] for t in tiles) if pace else None,
                final_tail_ns=elapsed-last[0],last_commit_ns=last[-1],
                over_64_span=sum(t[2]-t[1]>64*PERIOD for t in tiles),
                budget_margin_ns=n*PERIOD-elapsed,checked_blocks=tiles)
def audit(path,lock):
    m,parts=content(path)
    return verify(m,parts,lock.read_bytes())
def emit(dest,doc):
    raw=json.dumps(doc,separators=(',',':'),allow_nan=False).encode()
    with dest.open('xb') as f:f.write(gzip.compress(raw,mtime=0))
    check(json.loads(gzip.decompress(dest.read_bytes()))==doc,'readback')
if __name__=='__main__':
    if len(sys.argv) not in (3,4):raise SystemExit('full.npz expected.bin [new.json.gz]')
    d=audit(Path(sys.argv[1]),Path(sys.argv[2]))
    if len(sys.argv)==4:emit(Path(sys.argv[3]),d)
    print(json.dumps({k:v for k,v in d.items() if k!='checked_blocks'},indent=2))
