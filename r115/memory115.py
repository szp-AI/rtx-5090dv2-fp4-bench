"""CPU-only tests for omissions from the final two reads. No GPU or adapter query."""
from pathlib import Path
import sys,json,argparse
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import bridge115 as b
from route115 import need,f,enc,sha,HERE
from bridge115 import I,B,PAD,prepare_final
def rejected(fn):
    try:fn()
    except (ValueError,TypeError,AssertionError,RuntimeError):return 1
    raise RuntimeError('not rejected')
def typed():
    from ctypes import memmove
    slot=b.tr.Slot(lambda n:np.empty(n,'u1'))
    slot.data[:]=np.arange(I,dtype='u1')
    slot.ref.view('u1')[:]=np.arange(B,dtype='u1')
    slot.events=list(range(6));neg=0
    expected=np.empty_like(slot.result)
    dev=b.Device.__new__(b.Device);dev.down=7
    def copy(op,*args):
        if op=='cuMemcpyDtoHAsync_v2':
            h,d,cap,stream=args
            need(stream==7 and cap.value in (len(expected),len(slot.packet)),'final copy')
            src=expected if d==1 else slot.packet
            dst=slot.result if d==1 else slot.back
            need(h.value==dst.ctypes.data and len(src)==cap.value,'host pointer')
            need(not (dst==src).any(),'every destination byte differs')
            if d==miss:
                memmove(h.value,src.ctypes.data,lo)
                memmove(h.value+hi,src.ctypes.data+hi,cap.value-hi)
            else:memmove(h.value,src.ctypes.data,cap.value)
        else:need(op in ('cuEventRecord','cuStreamWaitEvent'),'mock only')
    dev.cu=copy;slot.src=2;slot.dst=1
    def check():
        slot.compare()
        need(np.array_equal(slot.test,slot.ref),'final bits')
    for j in [0,6]:
        slot.prepare(j)
        expected.fill(slot.token);expected[PAD:-PAD]=slot.ref.view('u1')
        neg+=rejected(lambda:prepare_final(slot))
        for miss,body in ((1,B),(2,I)):
            cases=[(0,1),(PAD-1,PAD),(PAD,PAD+1),(PAD,PAD+body),
                (PAD+body-1,PAD+body),(PAD+body,PAD+body+1),(body+2*PAD-1,body+2*PAD)]
            cases+=([(PAD+5503220,PAD+5503246)] if miss==1 else [(PAD+I-18360,PAD+I)])
            for lo,hi in cases:
                slot.back[:]=slot.packet;slot.result[:]=expected
                slot.pending=True;dev.download(slot)
                neg+=rejected(check)
        miss=0;slot.pending=True;dev.download(slot);check()
    need(neg==34,'omissions')
    return neg
def actual(paths,folder):
    import run107
    plans,raw=f.load_decks(paths)
    jobs,books,records=f.assemble(plans,raw,'rehearsal')
    engines,_=run107.components(folder.resolve(strict=True),plans)
    slots=[b.tr.Slot(lambda n:np.empty(n,'u1')) for _ in range(6)]
    tally=0;stale=0;total=0;seen=[]
    for i,(d,index) in enumerate(jobs):
        eng=engines[d];s=slots[i%6]
        s.prepare(i);eng.encode(index,s);eng.reference(index,s)
        ref=s.ref.view('u1')
        need(bytes.fromhex(sha(memoryview(s.data))+sha(memoryview(ref)))==books[d]['pairs'][index],'commitments')
        if i>=6:
            stale+=int(np.array_equal(s.echo[-18360:],s.data[-18360:]))
            common=s.test.view('u1')==ref
            # Vector masks for all runs of length 26 and 27, including across word boundaries.
            for k in (1,2,4,8):common=common[:-k]&common[k:]
            same=common[:-10]&common[10:]
            need(not (same[1:]&same[:-1]).any(),'run > 26')
            seen.extend([[i-6,i,int(z)] for z in np.flatnonzero(same)])
            tally+=1
        s.pending=True;prepare_final(s)
        need(not (s.packet==s.back).any() and not (ref==s.test.view('u1')).any(),'fill')
        need(not (s.result[:PAD]==s.token).any() and not (s.result[-PAD:]==s.token).any(),'guards')
        s.pending=False;s.back[:]=s.packet;s.result.fill(s.token);s.test[:]=s.ref
        s.compare();eng.compare(s)
        total+=I+B+4*PAD
    need(len(jobs)==64 and len(records)==4 and tally==58 and stale==46 and len(seen)==6 and
        len({q[0] for q in seen})==5 and [1,7,5503220] in seen,'reuse cases')
    return dict(pairs=tally,old_descriptor_equal=stale,output_windows_26=seen,
         verified=64,compared_bytes=total,unchanged_after_complement=0,hardware=False)
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--actual',nargs=3,type=Path)
    ap.add_argument('--write',action='store_true')
    x=ap.parse_args()
    need(not x.write or x.actual,'measurement')
    print('Synthetic omissions and invalid states rejected',typed())
    dest=HERE/'memory115.json'
    if x.actual:
        q=actual(x.actual[:2],x.actual[2])
        if x.write:
            with dest.open('xb') as out:out.write(enc(q)+b'\n')
        need(enc(q)+b'\n'==dest.read_bytes(),'measured host results')
        print(enc(q).decode())
if __name__=='__main__':main()
