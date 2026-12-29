"""Synthetic checks for held-out groups and calibration. No benchmark evidence."""
from pathlib import Path
from copy import deepcopy
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan73 as h,review73 as a
from plan73 import encode,need,HERE,W,N,s
def make(j):
    key=h.SETS[j];order=h.schema()['groups'][key]
    _,logs=h.fixture(h.fixture_bytes()[j],j)
    doc=dict(kind='device',series=key,complete=True,negative=13,sources=h.sources(),
        fixed=h.hexof((HERE/'fixed73.json').read_bytes()),segments=[],samples=[],checkpoints=[],rechecks=[],client_checks=[],
        after_release=True,final_check=True,seen=True)
    m=doc['samples'];cp=doc['checkpoints']
    def checkpoint(t,force=False):
        if not force and t-m[-1]['start_ns']<205000000:
            cp.append([t,-1]);return
        k=len(m)
        doc['client_checks'].extend([[k,0],[k,1]])
        cp.append([t,k])
        m.append(dict(start_ns=t,e0_ns=t+5,e1_ns=t+25,sample_ns=t+500,
            C=52,util=100 if k>=12 else 1,clock=2600,flags=4 if k>=12 else 0,
            delta_mJ=(t-10**9)*365//10**6,limit=400,enforced=400,W=365 if k>=12 else 32,
            external=1,compute=0,new_mixed=0,retry_bad=0))
    for j in range(12):checkpoint((1+j)*10**9,True)
    t=13*10**9
    for item in order:
        phase,side,pos,tag,first,n=item
        late=tag in ('late','both')
        dt={'base':32000000,'late':31100000,'aa':32050000,'both':31050000}[tag]
        checkpoint(t,True)
        log=s.hexof(b''.join(logs[first//N:(first+n)//N]))
        q=dict(run=item,start_ns=t+1000,boot_ns=t+5000,rows=[],guards=True,errors=0,
            units=n,words=n*W,record_hash=log)
        for i in range(n):
            x=t+30000+i*dt
            checkpoint(x-(18000000 if i>=s.FLIGHT else 20000))
            arrival=x+2*dt+18000000
            post=x+3020000 if late and i==n-1 else x+2100000+(dt if late else 0)
            q['rows'].append([x,x+1500000,x+2000000,x+3000000,post,arrival,arrival+2100000,arrival+7100000,
                300000,4500000,30000000,1000000,550000,36350000])
        t=arrival+8000000
        q.update(drain_ns=t,close_ns=t+500,end_ns=t+2000)
        checkpoint(t+1000,True)
        doc['segments'].append(q)
        t+=10**6
    checkpoint(t,True);checkpoint(t+10000000,True);doc['end_ns']=t+11000000

    return doc
def main():
    sets=[make(j) for j in range(2)]
    for j,d in enumerate(sets):need(a.check(d,j)['eligible'],'sample energy')
    paired=[d['segments'][4:] for d in sets]
    summary=a.compare(paired,True)
    need(summary['control_ok'] and summary['chosen']=='late' and summary['eligible']==['late','both'],'tie rule')
    if sys.argv[1:]==['--pipe']:
        print(encode(dict(synthetic=True,sets=sets,summary=summary)).decode());return
    need(a.compare(paired,False)['chosen'] is None,'power')
    for tag,bump,choice in [('aa',150000000,None),('late',95000000,'both'),('both',50000000,'late'),('both',-50000000,'both')]:
        q=deepcopy(paired)
        for v in q:
            for seg in v:
                if seg['run'][3]==tag:seg['end_ns']+=bump
        need(a.compare(q,True)['chosen']==choice,'scenario '+tag)
    count=0
    def reject(q,key,new,check):
        nonlocal count
        old=q[key]
        try:
            q[key]=new
            try:check()
            except (KeyError,ValueError,IndexError,TypeError,AssertionError):count+=1
            else:raise RuntimeError('missed fault '+str(key))
        finally:q[key]=old
    for j,d in enumerate(sets):
        def full():a.check(d,j)
        for name,repl in [('fixed',''),('negative',12),('series',h.SETS[1-j]),('complete',False),
          ('seen',False),('after_release',False),('final_check',False),('sources',{}),('kind','host'),
          ('samples',d['samples'][:-1]),('checkpoints',d['checkpoints'][:-1]),('client_checks',[]),
          ('segments',d['segments'][1:]),('segments',d['segments'][:-1])]:
            reject(d,name,repl,full)
        for item in d['segments']:
            reject(item,'record_hash','0'*64,full)
            reject(item,'words',1,full)
            reject(item,'guards',False,full)
            reject(item,'errors',1,full)
            reject(item['run'],4,item['run'][4]+N,full)
            reject(item['run'],3,'duplicate',full)
            st=[item[k+'_ns'] for k in ('start','boot','drain','close','end')]
            def timeline():a.audit.validate(item['rows'],st,item['run'][3] in ('both','late'),False)
            for index in (0,1,2,3,6,len(item['rows'])-1):
                row=item['rows'][index]
                for i in range(14):reject(row,i,0 if i not in (9,11) else row[i]+10**6,timeline)
    need(count==2*(14+20*(6+6*14)),'coverage')
    print('Simulated faults',count,'selection controls',5)
if __name__=='__main__':main()
