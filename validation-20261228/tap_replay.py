"""Bounded CPU-only rehearsal. No device commands, context, miner or network.
Reads the public R112-R115 source checkout, the two R107 host rehearsal
manifests, and pinned CPU implementations of the generator and consumer.
Never reads any held-out reference value beyond the rehearsal via the engine.
"""
from pathlib import Path
import json,sys,argparse,hashlib
sys.path.insert(0,str(Path(__file__).resolve().parent))
import tap_phase as phase
from tap_phase import require,dump,digest,stamp,Book,UNIT,BODY,PAD,PERIOD
LOCKED={
'r112':'17ca4e0cc840baaf00e33891dc7e24463c1488f9f589e503bb14a22f3b8ec883',
'r113':'9e03c4baf2e0bbf501d1b747ba3abe1b1ffa247523b1028bdc424659a63d225a',
'r114':'13f9cefd7e71b4c51c81faa479d92ce2f7dd01aa6014eeccabaccd7edeea93e5',
'r115':'36324962df60c8fc9571820bc4e73b9a1b818bb8c77fa7c6e34c78634a3b35b1'}
def source(root):
    for name,key in LOCKED.items():
        folder=root/name
        def content(k,v):
            f=folder/k
            require(Path(k).name==k and f.is_file() and not f.is_symlink() and digest(f.read_bytes())==v,'pinned source')
            return f.read_bytes()
        for row in content('SHA256SUMS',key).decode('ascii').splitlines():
            h,k=row.split('  ');content(k,h)
    doc=json.loads((root/'r115/host115.json').read_bytes())
    require(doc['hardware'] is False and doc['extra_ops']==0,'prior scope')
    for j,m in enumerate([0,1,3,6]):
        d=doc['rehearsal'][j]
        require(d['segment']['units']==64==len(d['prefix']['marks']) and d['kind']=='host','64 rehearsal jobs')
        for i,v in enumerate(d['prefix']['marks']):
            require(v[:5]==[i,i%30,150 if i%12<6 else 105,60+30*m,983040+m*BODY],'original marker')
    return 256
def reject(f):
    try:f()
    except (ValueError,TypeError,RuntimeError):return 1
    raise ValueError('negative case accepted')
def errors():
    x=[(i+1)<<34 for i in range(6)];y=[v+(1<<30)for v in x]
    n=0
    for name in phase.OFFSETS:
        make=lambda:Book(name,x,y)
        n+=reject(lambda:Book(name,[0]*6,y))
        n+=reject(lambda:Book(name,x,y[:5]+y[:1]))
        n+=reject(lambda:Book(name,x,[v+1 for v in y]))
        for q in [-1,True,0.,2**53]:n+=reject(lambda:stamp(name,q))
        for args in [(0,1,150),(1,1,150),(0,0,105),(False,0,150),(0,False,150)]:
            b=make();n+=reject(lambda:b.issue(*args))
            n+=reject(lambda:b.issue(0,0,150))
        for mode in range(8):
            b=make();key,steps=b.issue(0,0,150)
            for i in range(1,6):b.issue(i,i,150)
            if mode==0:n+=reject(lambda:b.issue(6,0,105))
            elif mode==1:n+=reject(lambda:b.finish(6))
            else:
                k=key if mode<=4 else (0,0,int(mode==5),105 if mode==6 else 150) if mode!=7 else (0,0,False,150)
                n+=reject(lambda:b.compare(k,x[int(mode==2)],lambda m,r,t:False if mode==3 else 1 if mode==4 else True))
            n+=reject(lambda:b.compare(key,x[0],lambda *args:True))
        b=make();keys=[]
        for i in range(6):keys.append(b.issue(i,i,150)[0])
        for i,k in enumerate(keys):b.compare(k,x[i],lambda *args:True)
        b.finish(6);n+=reject(lambda:b.issue(6,0,105))
    return n
def prevent(event,args):
    if event=='ctypes.dlopen':
        require(not any(k in str(args[0]).lower() for k in ['cuda','nvml','nvrtc']),'host mode')
def bases(block):
    return [int(p.ctypes.data) for p in block]
def weight_deck(f,run,b,np,manifests,host):
    plans,raw=f.load_decks(manifests)
    jobs,books,records=f.assemble(plans,raw,'rehearsal')
    require(len(jobs)==64 and len(records)==4 and all(i<32 for side,i in jobs),'rehearsal positions')
    engines,_=run.components(host,plans)
    slot=b.tr.Slot(lambda n:np.empty(n,'u1'));out=[]
    for job,(side,row) in enumerate(jobs):
        slot.prepare(job);engine=engines[side]
        engine.encode(row,slot);engine.reference(row,slot)
        require(bytes.fromhex(digest(memoryview(slot.data))+digest(memoryview(slot.ref.view('u1'))))==
                books[side]['pairs'][row],'fresh pair')
        final=slot.ref.view('<f4').copy()
        check=(final/16384).astype('<i4')
        require(np.all(check%2) and np.max(np.abs(check))<=41 and
                np.array_equal((check*16384).astype('<f4').view('u4'),slot.ref),'integer reconstruction')
        out.append(final)
    return out
def literal_plan(plan):
    return tuple(tuple(tuple(x.value for x in row) for row in step) for step in plan)
def bind(name,pages,out,b):
    queue=Book(name,bases(pages),bases(out))
    for (s,r),v in queue.by_pair.items():
        original=b.copies.bindings(queue.host[s],queue.output[s],queue.m,r)
        require(literal_plan(original)==v,'R113 address spans')
    return queue
def verify(name,deck,consumer,b,np,run=PERIOD):
    m=phase.FOLDS[name];amount=60*PAD+BODY*m
    pages=[np.empty(2*PAD+amount,'u1')for _ in range(6)]
    out=[np.empty(2*PAD+BODY,'u1')for _ in range(6)]
    for page in pages:b.checks.initialize(page,m)
    queue=bind(name,pages,out,b)
    def write(page,src,plan,r,token,final):
        coefficients=(final/16384).astype('<i4').reshape(30,UNIT//4)
        dest=page.ctypes.data;base=src.ctypes.data
        src[:PAD].fill(token);src[-PAD:].fill(token)
        # Materialize only the requested groups. Rebuild FP32 from signed integer
        # coefficients rather than evaluating the consumer's floating scale.
        count=0
        for j,step in enumerate(plan):
            if j==30:require(not step,'final is separate');break
            require(len(step)==m+2,'copy count')
            for k,(to,xy,n) in enumerate(step):
                pos=to-dest;off=xy-base
                require(pos==PAD+count and pos+n<=page.size-PAD and 0<=off<off+n<=src.size,'slot bounds')
                if k<2:
                    require(n==PAD and off==(0 if k==0 else PAD+BODY),'guard')
                    page[pos:pos+n]=src[off:off+n]
                else:
                    g=(off-PAD)//UNIT
                    require(0<=g<30 and n==UNIT and off==PAD+UNIT*g and
                         (g-j-7*r)%30==(k-2)*(30//m),'strip coordinates')
                    np.multiply(coefficients[g],4*((j+1)*4096//31),out=page[pos:pos+n].view('<f4'),
                                dtype=np.int32,casting='unsafe')
                count+=n
        require(count==amount,'byte total')
    visits=set();observed=set();faults=0
    for i in range(run):
        s=i%6;token=b.marker(i);page=pages[s];final=deck[i%64]
        key,plan=queue.issue(i,s,token)
        _,_,r,_=key
        require(r==plan_index(name,i),'phase reconstruction')
        visits.add((s,r));observed.add((s,token,r))
        require(b.checks.preamble(page),'previous read not cleared')
        write(page,out[s],plan,r,token,final)
        def take(fold,rotation,mark):
            consumer.consume(page,final,fold,rotation,mark)
            return True
        queue.compare(key,page.ctypes.data,take)
    queue.finish(run)
    require(all(b.checks.preamble(page)for page in pages),'final reuse')
    if run==PERIOD:
        require((len(visits),len(observed))==(180,360),'joint positions')
    # Negative control on a separate fresh page. For each slot and alternating
    # marker use a position absent from the original exact-copy sequence.
    neg=np.empty_like(pages[0]);traces=[]
    for h in range(12):
        i=next(n for n in range(h,PERIOD,12) if stamp(name,n)[2]%6!=n%6)
        _,s,r,tok=stamp(name,i);final=deck[i%64]
        trace=[s,tok,r,(7*r)%30]
        require(all((7*k)%30!=trace[-1] for k in range(h,60,12)),'old first-copy witness')
        traces.append(trace)
        for where in (2*PAD,2*PAD+UNIT-4):
            # Skip one full FP32 result, leaving the prefill value behind.
            b.checks.initialize(neg,m)
            steps=phase.addresses(int(neg.ctypes.data),int(out[s].ctypes.data),m,r)
            write(neg,out[s],steps,r,tok,final)
            neg[PAD+where:PAD+where+4].fill(b.checks.TOKEN)
            faults+=reject(lambda:consumer.consume(neg,final,m,r,tok))
    require(faults==24,'omissions')
    return dict(name=name,m=m,jobs=run,address_plans=180,slot_rotations=len(visits),joint=len(observed),
         checked_bytes=run*amount,checked_words=run*m*4177920,copies=run*(60+30*m),
         omitted_words_rejected=faults,first_copy_witnesses=traces)
def plan_index(name,i):
    step=7 if name=='six' else 1
    j=i%12
    return ((i-j)//12*step+phase.OFFSETS[name][j]*step)%30
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--host',nargs=5,type=Path,metavar=('RELEASE','MANIFEST_A','MANIFEST_B','HOST_FOLDER','CONSUMER_DLL'))
    ap.add_argument('--write',type=Path)
    x=ap.parse_args()
    neg=errors()
    print('Rejected',neg,'state and index cases',flush=True)
    if not x.host:
        require(not x.write,'need host measurements')
        return
    require(sys.flags.isolated and sys.dont_write_bytecode,'isolated CPU mode')
    sys.addaudithook(prevent)
    root,one,two,host,dll=[v.resolve(strict=True) for v in x.host]
    rows=source(root)
    sys.path.insert(0,str(root/'r115'))
    import bridge115 as b,route115 as p,run107,verify114 as c,numpy as np
    check=c.Consumer(dll)
    deck=weight_deck(p.f,run107,b,np,[one,two],host)
    out=[]
    for name in phase.OFFSETS:
        r=verify(name,deck,check,b,np);out.append(r)
        print('Host comparisons',name,r['checked_bytes'],r['omitted_words_rejected'],flush=True)
    result=dict(mode='CPU-only',device=False,credited_operations=0,negative_states=neg,
        source_row_count=rows,reference_count=len(deck),policies=out,locks=LOCKED,
        consumer=c.FROZEN,phase=digest((phase.HERE/'tap_phase.py').read_bytes()),code=digest(Path(__file__).read_bytes()))
    if x.write:
        with x.write.open('xb')as f:f.write(dump(result)+b'\n')
    else:require((phase.HERE/'tap_host.json').read_bytes()==dump(result)+b'\n','stored rehearsal')
if __name__=='__main__':main()
