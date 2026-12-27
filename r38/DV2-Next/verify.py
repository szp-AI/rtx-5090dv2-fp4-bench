"""Independent CPU models and negative controls. No GPU interface."""
from pathlib import Path
import argparse,sys,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import operands as f
from operands import np
from prepare import INT,FP,M,N,R,check,sha,digest,render,plan,HERE
def clean(z):
    return digest(np.ascontiguousarray(z).tobytes())
def layout(cfg,z,k):
    m,n,r,g,p,x=cfg
    nw=8//r
    ah=m//(16*r)
    bw=n//(16*nw)
    # Explicit final stores by warp, lane, fragment and register.
    w,l,i,j,h,t=np.indices((8,32,ah,bw,2,4))
    row=16*((w^i) if x else (w//nw*ah+i))+l//4+8*(t//2)
    col=16*(w%nw*bw+j)+8*h+2*(l%4)+(t%2)
    check(np.all(np.bincount((row*n+col).ravel(),minlength=m*n)==1),'overlap')
    for span in [M*R,N*R,k*4,M*N*4]:
        starts=np.arange(z,dtype=np.int64)*span
        check(starts[0]==0 and np.all(starts[1:]==starts[:-1]+span)
              and starts[-1]+span==z*span<2**31,'slice overflow')
    # Barriers induce epochs. Writes precede the post-fill barrier, reads follow.
    # Check each page even with maximum cross-warp skew.
    end=[-1]*p
    order=[]
    for step in range(k//(g*32)):
        a=step%p
        phase=step*(2 if p==1 else 1)
        check(end[a]<phase,'race on shared A')
        end[a]=phase+1
        order.extend((step*g+j,a,j) for j in range(g))
    check([q for q,a,j in order]==list(range(k//32)),'K group gap')
    return order
def expand(tiles,idx,tile,span):
    # Reconstruct memory as addressed by the CUDA staging stores. Then model
    # x2 transpose and four independent unsigned-byte differences in each word.
    nstrips=tile//16
    groups=len(tiles)//nstrips
    q=tiles.reshape(groups,nstrips,R,16)
    dest=np.empty((groups,nstrips*R,16),np.uint8)
    i=np.arange(nstrips*R)
    dst=(i//R//span*R+i%R)*span+(i//R)%span
    check(len(np.unique(dst))==len(i),'bad staging store')
    dest[:,dst]=q.reshape(groups,-1,16)
    si=np.arange(nstrips)[:,None]
    def word(p):
        v=dest[:,(si//span*R+p)*span+si%span].reshape(groups,nstrips,-1,4,16)
        return np.ascontiguousarray(v.transpose(0,1,4,2,3)).view('<u4')[...,0]
    packed=word(idx[:,0])+np.uint32(0x40404040)-word(idx[:,1])
    return packed.copy(order='C').view(np.uint8).reshape(-1,len(idx)).astype(np.float64)
def scalar(a,b,ix,x,y):
    s=0
    for p,q,r,t in ix.tolist():
        s+=(64+int(a[x,p])-int(a[x,q]))*(64+int(b[y,r])-int(b[y,t]))
    return s
def int_checks(previous=None):
    cases=[]
    for cfg in INT.values():layout(cfg,170,65536)
    for seed,z,k,edge in [(64021,2,128,False),(64039,3,384,True)]:
        a,b,ix=f.basis(seed,z,k,edge)
        aa,bb=f.strips(a),f.strips(b)
        for batch in range(z):
            i=ix[batch]
            ref=f.matrix_ref(a[batch],b[batch],i)
            pa,pb,pr,ps=i.astype(np.int64).T
            x0=a[batch].astype(np.int64)
            y0=b[batch].astype(np.int64)
            x0=64+x0[:,pa]-x0[:,pb]
            y0=64+y0[:,pr]-y0[:,ps]
            check(np.array_equal(ref,x0.astype(float)@y0.astype(float).T),'all integer reference')
            check(not np.array_equal(ref[:2,:2],(x0[:2]-1)@(y0[:2]-1).T),'wrong bias')
            for name,cfg in INT.items():
                if previous and not name.startswith('planar'):continue
                m,n,wr,g,p,x=cfg
                seq=layout(cfg,z,k)
                a1=expand(aa[batch],i[:,:2],m,1)
                b1=expand(bb[batch],i[:,2:],n,1 if name.startswith('planar') else n//(8//wr)//16)
                check(np.array_equal(a1,x0) and np.array_equal(b1,y0),'packed gather')
                y=np.empty_like(ref)
                for r0 in range(0,M,m):
                    for c0 in range(0,N,n):
                        # When own-first, the strip computed in slot j depends on warp id.
                        if x:
                            for w in range(8):
                                start=c0+w*(n//8)
                                end=start+n//8
                                rows=r0+((w^np.arange(8))[:,None]*16+np.arange(16)).ravel()
                                y[rows,start:end]=a1[rows]@b1[start:end].T
                        else:
                            y[r0:r0+m,c0:c0+n]=a1[r0:r0+m]@b1[c0:c0+n].T
                check(np.array_equal(y,ref),name+' int')
                cases.append([seed,batch,k,name,clean(y),len(seq)])
    if previous:
        check(len(cases)==20 and len(previous['cases'])==35,'coverage')
        for seed,batch,k,name,result,_ in cases:
            old={row[4] for row in previous['cases'] if row[:3]==[seed,batch,k]}
            check(old=={result},'cross-generation integer agreement')
        return dict(cases=previous['cases']+cases,full_k_reference=previous['full_k_reference'],
            full_k_spots=previous['full_k_spots'],elements=(len(cases)+35)*M*N,batch_layout_max=170)
    # Full logical K at extreme values, independent scalar spot-checks.
    a,b,ix=f.basis(91271,1,65536,True)
    full=f.matrix_ref(a[0],b[0],ix[0])
    for x,y in [(0,0),(1,3),(639,767),(127,383),(128,384),(516,107)]:
        check(full[x,y]==scalar(a[0],b[0],ix[0],x,y),'full K scalar')
    check(127**2*65536<2**31,'int32 range')
    return dict(cases=cases,full_k_reference=clean(full),full_k_spots=6,
                elements=len(cases)*M*N,batch_layout_max=170)
def decode_fp(tile,desc):
    # Reverse the register/lane layouts with independently computed addresses.
    def unpack(words):
        sign=np.where(words&8,-1.,1.)
        val=np.array([0.,.5,1.,1.5,2.,3.,4.,6.])[words&7]
        return sign*val
    r,j=np.indices((16,64))
    lr=(r%8)*4+(j%32)//8
    ra=(j//32)*2+r//8
    aq=unpack((tile[:,:8,lr,ra]>>(4*(j%8)))&15)
    r,k=np.indices((8,128))
    b=unpack((tile[:,8:,r*4+(k//8)%4,k//32]>>(4*(k%8)))&15)
    a=np.zeros((2,8,16,128),float)
    for panel in range(2):
        for h in range(8):
            for j in range(16):
                bits=(int(desc[panel,h])>>(4*(j%8)))&15
                p,q=bits&3,bits>>2
                check(p<q,'bad ordered mask')
                for z,idx in enumerate([p,q]):
                    a[panel,h,:,8*j+2*idx:8*j+2*idx+2]=aq[panel,h,:,4*j+2*z:4*j+2*z+2]
        for x,u in [(a,8),(b,9)]:
            byte=int(desc[panel,u])&255
            check(byte in (48,56),'scale')
            x[panel]*=2.**((byte>>3)-7)*(1+(byte&7)/8.)
    return a,b
def warp_result(frag,h,order,reps):
    a,b=frag
    w=16//h
    tiles=np.zeros((128,64),np.float32)
    marks=np.zeros_like(tiles,dtype=np.int32)
    lane,reg=np.indices((32,4))
    row=lane//4+8*(reg//2)
    col=lane%4*2+reg%2
    for warp in range(4):
        m=warp//(8//w)*h
        n=warp%(8//w)*w
        d=np.zeros((h,w,16,8),np.float32)
        for panel,i,j in plan(h,order):
            d[i,j]+=a[panel,m+i]@b[panel,n+j].T
        # Repeat exactly representable additions by scaling the two-panel result.
        d*=reps
        for i in range(h):
            for j in range(w):
                xi=(m+i)*16+row
                yi=(n+j)*8+col
                np.add.at(marks,(xi,yi),1)
                tiles[xi,yi]=d[i,j,row,col]
    check(np.all(marks==1),'fp4 lane cover')
    return tiles
def fp_checks():
    cases=[]
    for seed,n in [(3748,2),(8419,3)]:
        raw=f.sparse(seed,n)
        t,d=f.encode_fp(raw)
        check(len(set(d[:,:,:8].ravel()))==6,'pair coverage')
        for reps in [1,17,1024]:
            refs=f.fp_ref(raw,reps)
            for b in range(n):
                frag=decode_fp(t[b],d[b])
                for name,(h,order) in FP.items():
                    out=warp_result(frag,h,order,reps)
                    check(np.array_equal(out,refs[b]),name+' output')
                    cases.append([seed,b,reps,name,clean(out)])
        ref=refs[0]
        def rejects(tile,desc,rounds):
            return not np.array_equal(warp_result(decode_fp(tile,desc),4,'rows',rounds),ref)
        altered=d[0].copy()
        altered[0,0]=0x44444444 if altered[0,0]!=0x44444444 else 0xeeeeeeee
        check(rejects(t[0],altered,1024),'mask')
        altered=d[0].copy()
        altered[1,8]=0x38383838
        check(rejects(t[0],altered,1024),'scale')
        check(rejects(t[0],d[0],1023),'round count')
        corrupted=t[0].copy()
        corrupted[0,0,0,0]^=8
        check(rejects(corrupted,d[0],1024),'FP sign')
    return dict(cases=cases,elements=len(cases)*128*64,negative_controls=8)
def static_check():
    x=json.loads((HERE/'build2.json').read_text())
    check(set(x['records'])==set(INT)|set(FP),'all variants')
    for p,h in x['files'].items():check(sha(HERE/p)==h,'source mismatch')
    for name,r in x['records'].items():
        code,spec=render(name)
        check(r['unit_sha256']==digest(code.encode()) and r['reverse_match'],'rebuild')
        check(sha(HERE/'bin'/(name+'.cubin'))==r['cubin_sha256'],'image')
        for k,val in spec.items():check(r[k]==val,'spec')
        if name in FP:
            check(r['opsites']['OMMA']==32 and r['work_per_cta_round']==4*32*2*16*8*128,'FP work')
        else:
            m,n,wr,g,p,own=INT[name]
            check(r['opsites']['IMMA']*8*16*8==m*n*g,'int8 work')
            check(r['opsites']['BAR']==2+(p==1),'barrier')
    return {k:v['cubin_sha256'] for k,v in x['records'].items() if v['no_spill'] and v.get('space_for_16KiB',True)}
if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('--result',type=Path)
    a.add_argument('--reuse',type=Path)
    opt=a.parse_args()
    record=dict(scope='CPU arithmetic and layout checks only, GPU required for device validation',eligible=static_check())
    old={}
    if opt.reuse:
        check(sha(opt.reuse)=='29b7cd92c690090254bb9d0977196a84ea5c8c51ef332609e6c2777c3a7a7314','earlier CPU cases')
        old=json.loads(opt.reuse.read_text())
        check(sha(HERE/'operands.py')==old['scripts']['operands.py'],'operand change')
        check(all(record['eligible'][n]==h for n,h in old['eligible'].items()),'binary change')
    record.update(integer=int_checks(old.get('integer')),sparse=old['sparse'] if old else fp_checks(),
        scripts={q:sha(HERE/q) for q in ['verify.py','operands.py']})
    record['integer']['cases'].sort()
    print('CPU matches',[(x,len(record[x]['cases']),record[x]['elements']) for x in ('integer','sparse')])
    print('No static spill + fits scratch budget',list(record['eligible']))
    if opt.result:
        with opt.result.open('x') as w:json.dump(record,w,indent=1)

