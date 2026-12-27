"""Cross-check the native host experiment against two existing, unchanged decoders."""
import sys,json,time
from pathlib import Path
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from engine import *
def validate(folder,checkpoint=None):
    sys.path.insert(0,str(folder.resolve()))
    import reference36 as ref,wire36
    s=Slot()
    report=[]
    if checkpoint:
        legacy=json.loads(checkpoint.read_bytes())['family']
        e=Engine(legacy['nonce_fixture'],np.asarray(legacy['weight_tables'],dtype='<i4'))
        pts=legacy['checkpoints_for_debug_only']
        for case in pts['samples']:
            i=case['launch_id'];e.encode(i,s);e.reference(i,s);e.emulate(s);e.compare(s)
            check([f'{x:08x}' for x in s.test[pts['offsets_words']]]==case['u32_hex'],'old vector')
        print('Matched legacy word checkpoints',len(pts['samples'])*len(pts['offsets_words']))
    e=Engine(35722001,weights(2032701))
    order=np.arange(128).reshape(16,8)[:,[0,2,4,6,1,3,5,7]].ravel()
    for i in [0,1,14001,86079]:
        e.encode(i,s);e.reference(i,s);e.emulate(s);e.compare(s)
        panel,desc=s.planes()
        wire36.check_cross(panel,desc)
        check((desc[:,8]==0x7f7f7f7f).all(),'scale')
        truth=s.test.view('<f4').reshape(510,128,64)
        for first in range(0,510,30):
            sl=slice(first,first+30)
            a,b=ref.decode(panel[sl,0],desc[sl,:8],4)
            exact=a.astype('f8')@b.astype('f8').swapaxes(1,2)
            total=np.zeros_like(exact)
            for j in range(2):
                x,y=ref.decode(panel[sl,j+1],desc[sl,:8],8)
                k=order[j*64:j*64+64]
                check(np.array_equal(x,a[:,:,k]) and np.array_equal(y,b[:,:,k]),'wire')
                total+=x.astype('f8')@y.astype('f8').swapaxes(1,2)
            check(np.array_equal(exact,total),'split')
            check((exact*16384).astype('<f4').tobytes()==truth[sl].tobytes(),'physical dot')
        report.append(dict(index=i,wire=sha(s.data),output=sha(s.test),words=WORDS))
        print('Physical cross-check',i,WORDS,sha(s.test)[:16],flush=True)
    return report
def unstructured(folder):
    sys.path.insert(0,str(folder.resolve()))
    import reference36 as ref,wire36
    s=Slot();e=Engine(35722001,weights(2032701))
    planes,d=s.planes()
    pos=np.arange(128).reshape(16,8)[:,[0,2,4,6,1,3,5,7]].ravel()
    m=np.array([4,8,12,9,13,14],dtype='<u4')*0x11111111
    rows=[]
    for seed in (2032807,2032811,2032823,2032829):
        rng=np.random.default_rng(seed)
        gold=np.empty((510,128,64),'<f4')
        for b0 in range(0,M,30):
            b=slice(b0,b0+30)
            x=rng.choice(np.array([1,9],'u1'),(30,128,64))
            y=rng.choice(np.array([1,2,9,10],'u1'),(30,64,128))
            h=rng.integers(0,6,(30,1))
            d[b,:4]=m[h];d[b,4:8]=m[5-h];d[b,8]=0x7f7f7f7f
            planes[b,0]=ref.encode(x,y,4)
            ax=x.reshape(30,128,16,2,2).swapaxes(3,4).reshape(30,128,64)
            reg=d[b,:8]
            a,bm=ref.decode(planes[b,0],reg,4)
            actual=a.astype('f8')@bm.astype('f8').swapaxes(1,2)
            mixed=np.zeros_like(actual)
            for j in range(2):
                k=pos[64*j:64*j+64]
                planes[b,j+1]=ref.encode(ax[:,:,32*j:32*j+32],y[:,:,k],8)
                aa,bb=ref.decode(planes[b,j+1],reg,8)
                mixed+=aa.astype('f8')@bb.astype('f8').swapaxes(1,2)
            check(np.array_equal(actual,mixed),'unstructured K64')
            gold[b]=actual*16384
        wire36.check_cross(planes,d)
        e.emulate(s)
        check(s.test.tobytes()==gold.tobytes(),'unstructured CPU bit plane')
        e.reference(0,s)
        check(not e.lib.compare(s.b,s.r),'structured shortcut not applicable')
        rows.append(dict(seed=seed,wire=sha(s.data),output=sha(gold),words=WORDS,
                         zeros=int(np.count_nonzero(gold==0))))
        print('Unstructured CPU cross-check',seed,WORDS,sha(gold)[:16],flush=True)
    return rows
if __name__=='__main__':
    print(json.dumps(dict(structured=validate(*map(Path,sys.argv[1:])),
             unstructured=unstructured(Path(sys.argv[1]))),indent=2))
