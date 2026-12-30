"""Paired CPU-only check and reset timings, using only the 64 R107 rehearsal indices."""
from pathlib import Path
from time import perf_counter_ns as now
import sys,json,argparse
sys.path.insert(0,str(Path(__file__).resolve().parent))
import verify114 as v
from verify114 import a,need,t,PAD
from alphabet114 import enc,sha,HERE,ROOT,FOLDS
import run107
NAMES=('vector_ns','numpy_ns')
def order(i):
    return [FOLDS[(i+j)%4] for j in (0,1,3,2)]
def take(paths):
    plans,data=a.f.load_decks(paths)
    jobs,books,receipts=a.f.assemble(plans,data,'rehearsal')
    need(len(jobs)==64 and len(receipts)==4,'rehearsal')
    return plans,jobs,books
def trial(paths,folder,library):
    from decode107 import priority
    import numpy as np,prefix112
    priority()
    plans,jobs,books=take(paths)
    check=v.Consumer(library)
    engines,_=run107.components(folder.resolve(strict=True),plans)
    import engine
    for q,z in zip(plans,engines,strict=True):
        need(z.w.tolist()==a.weights(q['seed']),'weight generation')
    slot=engine.Slot()
    pages={m:np.empty(2*PAD+t.size(m),'u1') for m in FOLDS}
    for m,page in pages.items():v.initialize(page,m)
    rows=[];readers=(check.consume,v.verify_numpy)
    domains=a.universe()
    for i,(side,index) in enumerate(jobs):
        work=engines[side]
        work.encode(index,slot);work.emulate(slot)
        work.reference(index,slot);work.compare(slot)
        x,y=books[side]['pairs'][index][:32],books[side]['pairs'][index][32:]
        need(sha(memoryview(slot.data))==x.hex() and sha(memoryview(slot.ref))==sha(memoryview(slot.test))==y.hex(),'verified input')
        absolute=np.unique(np.abs(slot.ref.view('<f4'))).tolist()
        need(absolute==[n*16384 for n in domains[side]['absolute']],'all magnitudes')
        rot=i%30;marker=(0x96,0x69)[(i//6)%2]
        trials=[]
        for m in order(i):
            page=pages[m]
            gold=prefix112.expected(slot.ref,m,rot,marker)
            need(not (gold==a.TOKEN).any(),'reserved byte')
            entry=dict(m=m,sha256=sha(memoryview(gold)))
            for k in (i//4%2,1-i//4%2):
                need(v.preamble(page),'previous reset')
                page[PAD:-PAD]=gold
                start=now()
                readers[k](page,slot.ref,m,rot,marker)
                entry[NAMES[k]]=now()-start
                need(v.preamble(page),'whole area reset')
            trials.append(entry)
        rows.append(dict(side=side,index=index,rotation=rot,marker=marker,first=i//4%2,
                         final=y.hex(),input=x.hex(),samples=trials))
        if len(rows)%16==0:print('Rehearsal results',len(rows),flush=True)
    return dict(scope='cpu_check_and_reset',device=False,reference=a.validate(),binary=v.FROZEN,
        sources={k:sha((HERE/k).read_bytes()) for k in ('bench114.py','verify114.py','alphabet114.py','consume114.c')},rows=rows)
def summary(data,paths=None):
    need(data['device'] is False and data['scope']=='cpu_check_and_reset' and data['reference']==a.validate()
        and data['binary']==v.FROZEN and len(data['rows'])==64,'trace')
    need(data['sources']=={k:sha((HERE/k).read_bytes()) for k in ('bench114.py','verify114.py','alphabet114.py','consume114.c')},'source')
    if paths:plans,jobs,books=take(paths)
    stats={m:[] for m in FOLDS}
    for i,r in enumerate(data['rows']):
        s,j=a.f.positions('rehearsal')[i]
        need(set(r)==set('side index rotation marker first input final samples'.split()) and
          [r['side'],r['index'],r['rotation'],r['marker'],r['first']]==[s,j,i%30,(0x96,0x69)[(i//6)%2],i//4%2],'order')
        need([q['m'] for q in r['samples']]==order(i),'balance')
        if paths:need(bytes.fromhex(r['input']+r['final'])==books[s]['pairs'][j],'commitments')
        for q in r['samples']:
            need(set(q)=={'m','sha256',*NAMES} and all(type(q[t]) is int and 0<q[t]<2**53 for t in NAMES)
                and len(bytes.fromhex(q['sha256']))==32,'timing')
            stats[q['m']].append((q[NAMES[0]],q[NAMES[1]]))
    def group(w):
        s=sorted(w)
        return dict(count=len(s),total=sum(s),low=s[0],median_twice=s[31]+s[32],p95=s[60],high=s[-1])
    table={}
    for m,x in stats.items():
        y,z=zip(*x)
        table[str(m)]=dict(vector=group(y),numpy=group(z),bytes=t.size(m),
                           faster=sum(i<j for i,j in x),pairs=len(x))
    return dict(verified=64,source=sha(enc(data)+b'\n'),results=table,bytes_per_method=sum(t.size(m)*64 for m in FOLDS),
        words=64*4177920,device=False,speed_credit=None)
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    mode=ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--verify',action='store_true')
    mode.add_argument('--write',nargs=2,type=Path,metavar=('ENGINE','LIBRARY'))
    ap.add_argument('--decks',nargs=2,type=Path)
    q=ap.parse_args();path=HERE/'timing114.json';book=HERE/'bench114.json'
    if q.write:
        need(q.decks and not path.exists() and not book.exists(),'new output only')
        data=trial(q.decks,*q.write)
        s=summary(data,q.decks)
        with path.open('xb') as f:f.write(enc(data)+b'\n')
        with book.open('xb') as f:f.write(enc(s)+b'\n')
    data=json.loads(path.read_bytes());s=summary(data,q.decks)
    need(path.read_bytes()==enc(data)+b'\n' and book.read_bytes()==enc(s)+b'\n','published aggregate')
    print('Verified 64 CPU-only pairs per mode',s['bytes_per_method'],s['source'])
if __name__=='__main__':main()
