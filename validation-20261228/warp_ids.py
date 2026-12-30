"""One additional normal-valued K128 fixture for the q0 input routes."""
from pathlib import Path
import sys,json,os,itertools
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from stream_protocol import need,sha,read
import place99,scale_bytes,lane_build,warp_trace

V=(-4,-3,-2,-1,1,2,3,4)
M=(4,8,9,12,13,14)
PAIR=((-3,-2),(-2,-2),(-2,-1),(-1,-1),(1,-2),(1,-1),(2,-1),(1,1))
HEX={1:2,2:4,3:5,4:6}
STEPS=(2,32768,65536)
W=4177920
def unit(a,b,m):
    return 48*V[a]+6*b+M.index(m)-25

def proof():
    weights=[2,3,4,6]
    results=[]
    for i,j,mask in itertools.product(range(8),range(8),M):
        actual=48*V[i]+6*sum(PAIR[j])+weights[mask&3]+weights[mask>>2]
        need(actual==unit(i,j,mask),'unit')
        results.append(actual)
    need(len(set(results))==384 and sorted(results)==list(range(-217,-25))+list(range(23,215)),'injective')
    need(217*65536+64*16 < 2**24,'whole and in-step bound')
    return dict(values=len(results),ranges=[[-217,-26],[23,214]],max_prefix=217*65536+64*16)

def cpu():
    return place99.cpu()

def fixture():
    np=cpu()
    # Values within a 16-row A fragment and within an 8-column B fragment are identical.
    # The descriptor selects two of four adjacent pairs each time.
    x=np.zeros((510,3,8192),dtype='u1')
    d=np.zeros((510,9),dtype='<u4')
    d[:,8]=0x7f7f7f7f
    def quad(v):
        return HEX[abs(v)]|(8 if v<0 else 0)
    def pack(seq):
        return [quad(a)+16*quad(b)for a,b in zip(seq[::2],seq[1::2])]
    for p in range(510):
        for t in range(8):
            a=V[(p+t)%8]
            lo,hi=PAIR[(3*p+t)%8]
            d[p,t]=M[(p+t)%6]*0x11111111
            left=pack([1]*4+[a]*48+[1]*12)
            right=pack([1,1,1,2,2,2,3,3]+[1]*96+[lo,hi]*12)
            for u in range(4):
                z=16*u
                va=[]
                vb=[]
                for k in range(4):
                    la=4*u+16*(k//2)
                    lb=4*u+16*k
                    va+=left[la:la+4]
                    vb+=right[lb:lb+4]
                x[p,0,512*t:512*(t+1)].reshape(8,64)[:,z:z+16]=va
                x[p,0,4096+512*t:4096+512*(t+1)].reshape(8,64)[:,z:z+16]=vb
    return x.tobytes()+d.tobytes()

def address(raw,reader=None):
    np=cpu()
    x,d=place99.view(raw)
    need(np.all(x[:,1:]==0) and np.all(d[:,8]==0x7f7f7f7f),'scope')
    mask=(d[:,:8]&15)
    panel=np.arange(510)[:,None]
    need(np.all(mask==np.asarray(M)[(panel+np.arange(8))%6]) and
         np.array_equal(mask*0x11111111,d[:,:8]),'metadata')
    planes=[]
    for rows in (128,64):
        i,k=np.ogrid[:rows,:8192//rows]
        label=i//16 if rows==128 else 8+i//8
        lane=4*(i%8)+(k//8)%4
        reg=2*(k//32)+(i//8)%2 if rows==128 else k//32
        nib=((x[:,0,label,lane,reg]>>(4*(k%8)))&15).astype('u1')
        need(np.isin(nib&7,[2,4,5,6]).all(),'normal integer format')
        if rows==128:
            a=np.zeros((510,128,128),dtype='u1')
            sel=(mask[:,i//16]>>(2*((k//2)%2)))&3
            positions=8*(k//4)+2*sel+k%2
            np.put_along_axis(a,positions,nib,axis=2)
            nib=a
        planes.append(nib)
    a,b=planes
    if reader:
        left,right=reader(x,mask,0)
        need(np.array_equal(left,a) and np.array_equal(right,b),'published layout')
    lut=np.array([0,.5,1,1.5,2,3,4,6,0,-.5,-1,-1.5,-2,-3,-4,-6],dtype='<f4')
    y=lut[a]@lut[b].transpose(0,2,1)
    z=np.array([[[unit((p+r)%8,(3*p+c)%8,M[(p+r)%6])for c in range(8)]
                  for r in range(8)]for p in range(510)],dtype='<f4')
    need(np.array_equal(y,np.repeat(np.repeat(z,16,axis=1),8,axis=2)),'full decode')
    return y

def witness():
    blob=fixture()
    y=address(blob)*65536
    y.flags.writeable=False
    return place99.view(blob),y,32768

def previous():
    old=read(lane_build.ROOT/'scale_bytes.json')['sets']
    names=read(lane_build.ROOT/'column_marks.json')['files']
    for i in range(2):
        names[f'set{i}.bin']=old[i]['input']
        names[f'set{i}-65536.f32']=old[i]['outputs']['65536']
    return {k:v for k,v in names.items()if k.endswith(('.bin','-65536.f32'))}

def create(directory,reader=None):
    raw=fixture()
    y=address(raw,reader)
    entries={}
    def emit(name,data):
        dest=Path(directory)/name
        if not dest.exists():
            with dest.open('xb')as f:
                f.write(data)
        need(not dest.is_symlink() and dest.read_bytes()==data,'file differs')
        entries[name]=sha(data)
    emit('set3.bin',raw)
    for steps in STEPS:
        emit(f'set3-{steps}.f32',(y*steps).astype('<f4').tobytes())
    return entries

def count_old(blob,y):
    np=cpu()
    # The eight-by-eight groups use one global scale word. Each K32 slice
    # of B at fixed column is constant. A change to ordered metadata within
    # K32 leaves the dot product unchanged, even if the A source changes.
    x,_=place99.view(blob)
    vectors=x[:,0,8:,:,:].reshape(510,64,4,4)
    need(np.isin(vectors,[0x11111111,0x99999999]).all() and
         np.all(vectors==vectors[:,:,:1,:]),'old columns')
    need(np.array_equal(x[:,0,[0,4]],x[:,0,[3,7]]),'same A at row + 48')
    sf,portions=scale_bytes.dots(blob)
    z=scale_bytes.sum_groups(portions,sf,sf)
    expect=np.ldexp(z.astype('<f4'),8)
    need(np.array_equal(expect.view('<u4'),np.frombuffer(y,'<u4').reshape(510,128,64)),'old output')
    ar=z.reshape(510,2,4,16,2,4,8).transpose(0,1,4,2,5,3,6)
    count=[[0]*5 for i in range(8)]
    for dr,dc in itertools.product(range(4),repeat=2):
        alt=np.roll(ar,(-dr,-dc),axis=(3,4))
        diff=(alt!=ar).sum(axis=(-2,-1))
        totals=[diff.size,int((diff==0).sum()),int(((diff>0)&(diff<128)).sum()),
                int((diff==128).sum()),int(diff.sum())]
        for em in range(2):
            idx=int(dr!=0)+2*em+4*int(dc!=0)
            mult=3 if em else 1
            count[idx]=[v+mult*z for v,z in zip(count[idx],totals)]
    return count[1:]

def count_new():
    # All 4 row fragments and all 4 B fragments are distinct within a warp.
    # Its four metadata sources have distinct masks, independently of the input.
    n=510*4*16
    for p in range(510):
        for off in (0,4):
            need(len({V[(p+r)%8]for r in range(off,off+4)})==4 and
                 len({(3*p+r)%8 for r in range(off,off+4)})==4 and
                 len({M[(p+r)%6]for r in range(off,off+4)})==4,'warp')
    amounts=[n*3**i.bit_count()for i in range(1,8)]
    return [[v,0,0,v,128*v]for v in amounts]

def report(folder,transcript,reader=None):
    folder=Path(folder)
    for name,digest in previous().items():
        need(sha((folder/name).read_bytes())==digest,'legacy inputs')
    files=create(folder,reader)
    counts=[count_old((folder/f'set{i}.bin').read_bytes(),(folder/f'set{i}-65536.f32').read_bytes()) for i in range(3)]
    counts.append(count_new())
    host=warp_trace.verify(transcript)
    programs=lane_build.programs()
    sources={k:sha(v.encode('ascii')) for k,v in programs.items()}
    obj=dict(version=1,device=False,qualification=None,domain=proof(),files=files,host=host,
             programs=sources,cols=['tests','silent','partial','all','words'],counts=counts)
    verify(obj)
    return obj

def verify(doc):
    need(doc['version']==1 and doc['device'] is False and doc['qualification'] is None,'scope')
    need(doc['domain']==proof() and doc['host']==warp_trace.verify(warp_trace.transcript()),'proof')
    need(doc['cols']==['tests','silent','partial','all','words'],'columns')
    programs=read(lane_build.ROOT/'lane_order.json')['programs']
    need(doc['programs']=={k:v['source'] for k,v in programs.items()} and len(programs)==32,'programs')
    need(set(doc['files'])=={'set3.bin',*[f'set3-{n}.f32'for n in STEPS]} and
         all(len(v)==64 and bytes.fromhex(v) for v in doc['files'].values()),'fixture names')
    groups=doc['counts']
    need(len(groups)==4 and groups[0]==groups[1] and groups[-1]==count_new(),'group totals')
    sums=[]
    for g in groups:
        need(len(g)==7,'classes')
        for case in range(1,8):
            a,b,c,d,e=g[case-1]
            need(a==32640*3**case.bit_count()==b+c+d and 0<=b<=a and 0<=c<=a and
                 0<=d<=a and d*128+c<=e<=d*128+c*127,'counts')
        sums.append([sum(t) for t in zip(*g)])
    need([t[0]for t in sums]==[2056320]*4 and [t[1]for t in sums]==[750720,750720,163200,0],'silent')
    # One pair of opposite misroutes could cancel in two different updates.
    need(unit(1,0,M[3])+unit(1,2,M[3])==2*unit(1,1,M[3]),'two-step cancellation')
    return dict(total=sums,domain=doc['domain'],host=doc['host'])

if __name__=='__main__':
    d=read(HERE/'warp_ids.json')
    if sys.argv[1:2]==['--prepare'] and len(sys.argv)==3:
        import column_marks
        dst=Path(sys.argv[2])
        need(not dst.exists(),'use a new directory')
        need(scale_bytes.generate(dst)==read(HERE/'scale_bytes.json'),'legacy scales')
        need(column_marks.compute(dst)==read(HERE/'column_marks.json'),'legacy B')
        need(create(dst)==d['files'],'synthetic inputs')
    elif len(sys.argv)==3:
        actual=report(Path(sys.argv[1]),Path(sys.argv[2]).read_text('ascii'))
        need(d==actual,'report')
    elif len(sys.argv)>1:
        raise SystemExit('Use --prepare NEW_DIR, or pass FIXTURES and TRANSCRIPT.')
    print(json.dumps(verify(d)['total']))
