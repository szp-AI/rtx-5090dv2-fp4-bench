"""Boundary arithmetic and corruption controls for the conditional-arrival replay."""
from pathlib import Path
import copy,sys,base64,struct,itertools
sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit_arrivals as a
s=a.js('scheme.json')
a.scheme(s)
n=0
def ok(v):
    global n
    if not v:raise AssertionError('positive control')
    n+=1
def bad(f,*args):
    global n
    try:f(*args)
    except (ValueError,IndexError,KeyError,TypeError):n+=1;return
    raise AssertionError('corrupt state accepted')
def edit(x,path,v):
    out=copy.deepcopy(x)
    z=out
    for k in path[:-1]:z=z[k]
    z[path[-1]]=v
    return out
ok(a.nominal(-1)==0 and a.nominal(a.L-1)==a.T)
ok(all((a.nominal(i)-1)*a.L<(i+1)*a.T<=a.nominal(i)*a.L for i in range(a.L)))
ok({a.nominal(i)-a.nominal(i-1) for i in range(a.L)}=={20910780,20910781})
ok(a.EXTRA==23868909 and a.LIMIT*a.TARGET<=a.OPS*a.L<(a.LIMIT+1)*a.TARGET)
for i in [-2,1.0,True,a.L]:bad(a.nominal,i)
for k,v in [('workers',6),('device_pass',True),('ring',3),('release_delay_ns',1),
            ('modeled_ns',1),('postfinish_budget_ns',0),('external_witness',True)]:
    bad(a.scheme,edit(s,[k],v))
fixture=a.js('short0.json.gz')[0]
meta=fixture['meta']
raw=base64.b64decode(fixture['expected'])
arrays={k:base64.b64decode(x) for k,x in fixture['arrays'].items()}
record=a.verify(meta,arrays,raw,s['source'])
ok(record['record']==a.js('pilot.json.gz')['entries'][0])
ok(record['record']['exits']['alive']==0 and record['input_after_start']>=1)
for path,v in [
    (['device_pass'],True),(['measured_pcie'],True),(['commands_gpu'],True),(['scope'],'device'),
    (['ring'],2),(['controls'],0),(['samples'],32),(['chunk'],1024),(['fields'],[]),(['source'],'0'*64),
    (['endpoints','workers'],6),(['endpoints','alive'],1),(['endpoints','alive'],False),
    (['endpoints','requested_ns'],0),(['endpoints','closed_ns'],0),(['endpoints','drained_ns'],0),
    (['endpoints','checked_ns'],1),(['elapsed_ns'],meta['endpoints']['drained_ns']),(['process_ns'],0),
    (['plan','external_reviewer'],True),(['plan','mode'],'early'),(['plan','scope'],'host'),
    (['plan','nonce'],-1),(['plan','seed'],2**31),(['plan','period_ns'],20889600),
    (['plan','model_delay_ns'],0),(['plan','words'],1),(['plan','wire'],'test'),
    (['plan','group'],4),(['plan','native_binary'],'0'*64),(['plan','input_bytes'],1),(['plan','id'],'1'*64)]:
    bad(a.verify,edit(meta,path,v),arrays,raw,s['source'])
def corrupt(name,j,number=None):
    part=copy.deepcopy(arrays)
    buf=bytearray(part[name])
    if number is None:buf[j]^=1
    else:struct.pack_into('<q',buf,j*8,number)
    part[name]=bytes(buf)
    # Recompute the matching outer hash; exercise semantic rejection.
    m=edit(meta,[name if name!='samples' else 'columns'],a.sha(buf).hex())
    bad(a.verify,m,part,raw,s['source'])
for name,offsets in [('receipts',[0,32,64,-1]),('finals',[0,32,64,96,-1])]:
    for j in offsets:corrupt(name,j)
for i in [0,15,63]:
    corrupt('samples',18*i+4,a.nominal(i)+a.DELAY-1)
    corrupt('samples',18*i+5,a.nominal(i)+a.DELAY-1)
    corrupt('samples',18*i+17,a.nominal(i)+a.DELAY-1)
    for k in (7,9,11,13,15):corrupt('samples',18*i+k,0)
rows=list(struct.iter_unpack('<18q',arrays['samples']))
for i in (4,18,62):
    corrupt('samples',18*i,rows[i-4][-1]-1)
u=list(rows[0])
u[4]=a.nominal(0)+a.DELAY
ok(a.row_check(0,u,[0]*18,0)[1]==0)
u[4]-=1
bad(a.row_check,0,u,[0]*18,0)
for j in (0,31,32,63,64*16,64*16+32,-1):
    q=bytearray(raw);q[j]^=1
    bad(a.verify,edit(meta,['lock'],a.sha(q).hex()),arrays,bytes(q),s['source'])
if (a.here/'summary.json.gz').exists():
    sample=[a.js(k) for k in ('summary.json.gz','plan.json','lock.json','run.json','scheme.json','condition.json')]
    a.final_check(*sample)
    for path,val in [
        ([0,'words'],3),([0,'scope'],'device'),([0,'device_pass'],False),([0,'pcie_pass'],True),
        ([0,'batches'],0),([0,'peak_open'],5),([0,'input_after_start'],0),([0,'late_at_batch'],-1),
        ([0,'close','total_close_ns'],-1),([0,'tiles',0,0],1),([0,'tiles',0,4],66),
        ([0,'tiles',1,1],0),([0,'tiles',1344,2],0),([0,'tiles',125,8],-1),
        ([0,'last',4],a.T+a.DELAY-1),([0,'last',17],0),([0,'first_encoded'],0),
        ([0,'statistics_ns','return_jitter','min'],-1),([0,'batch_ends','max'],0),
        ([1,'period_ns'],1),([1,'id'],'0'*64),([2,'unique_inputs'],1),([2,'precommitted_local_only'],False),
        ([3,'end_ns'],0),([3,'margin_ns'],-1),([3,'exits','alive'],1),([5,'target_ns'],0),([5,'tail_ns'],0)]:
        bad(a.final_check,*edit(sample,path,val))
print('PASS controls',n)
