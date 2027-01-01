"""One whole 360-job cycle, reusing only the 64 synthetic R107 host rehearsal inputs."""
from pathlib import Path
from time import perf_counter_ns as now
import argparse,sys,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import consume128 as c
from consume128 import need,a,PAD,B,UNIT,PAGE,offsets,marker,size,sha
from reads128 import HERE,enc
def sources():
    return {n:sha((HERE/n).read_bytes()) for n in
            ('reads128.py','cover128.py','consume128.c','consume128.py','memory128.py')}
def run(paths,home,library):
    import numpy as np
    import run107
    plans,raw=a.f.load_decks(paths)
    jobs,books,receipts=a.f.assemble(plans,raw,'rehearsal')
    need(len(jobs)==64 and len(receipts)==4,'rehearsal only')
    check=c.Consumer(library)
    drivers,_=run107.components(home.resolve(strict=True),plans)
    import engine
    slot=engine.Slot()
    page=np.empty(PAGE,dtype='u1')
    c.initialize(page)
    rows=[]
    for i in range(360):
        s,j=jobs[i%64]
        w=drivers[s]
        w.encode(j,slot);w.emulate(slot)
        w.reference(j,slot);w.compare(slot)
        ref=slot.ref
        x,y=books[s]['pairs'][j][:32],books[s]['pairs'][j][32:]
        need(sha(memoryview(slot.data))==x.hex() and sha(memoryview(ref))==sha(memoryview(slot.test))==y.hex(),'input and result')
        c.materialize(page,ref,i)
        used=size(i)
        original=page[PAD:PAD+used].copy()
        pairs=[0,0]
        # One of each order over the two occurrences of each 24-job schedule in a 48-job block.
        first=(i//24+i%6)%2
        for k in [first,1-first]:
            need(k==first or c.preamble(page),'fresh slot')
            page[PAD:PAD+used]=original
            f=(check.consume,c.consume_numpy)[k]
            token=marker(i)
            start=now()
            f(page,ref,i,token)
            pairs[k]=now()-start
            need(c.preamble(page),'output and unused suffix reset')
        rows.append([i,s,j,*offsets(i),-1,first,used,marker(i),sha(memoryview(original)),*pairs])
        if i%60==59:print('CPU only',i+1,flush=True)
    return dict(source=sources(),binary=c.FROZEN,scope='CPU rehearsal repeated',gpu=False,rows=rows)
def summary(r):
    need(r['source']==sources() and r['binary']==c.FROZEN and r['scope']=='CPU rehearsal repeated' and
         r['gpu'] is False and len(r['rows'])==360,'scope')
    jobs=a.f.positions('rehearsal')
    times=[[],[]];total=0
    for i,row in enumerate(r['rows']):
        s,j=jobs[i%64];x,y=row[-2:]
        need(row[:-3]==[i,s,j,*offsets(i),-1,(i//24+i%6)%2,size(i),marker(i)] and
             len(bytes.fromhex(row[-3]))==32 and all(type(z) is int and 0<z<2**53 for z in (x,y)),'row')
        times[0].append(x);times[1].append(y);total+=size(i)
    return dict(cycle=360,distinct=64,bytes_per_path=total,vector_ns=sum(times[0]),numpy_ns=sum(times[1]),
                faster=sum(x<y for x,y in zip(*times)),median_twice=[sum(sorted(z)[179:181]) for z in times],
                score=0,device=False)
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--write',nargs=4,type=Path,metavar=('DECK_A','DECK_B','ENGINE','LIBRARY'))
    ap.add_argument('--verify',action='store_true')
    z=ap.parse_args()
    need(bool(z.write)!=z.verify,'choose one')
    dest=HERE/'replay128.json'
    if z.write:
        result=run(z.write[:2],*z.write[2:])
        summary(result)
        with dest.open('xb') as f:f.write(enc(result)+b'\n')
    print(enc(summary(json.loads(dest.read_bytes()))).decode())
