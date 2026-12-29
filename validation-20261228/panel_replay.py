"""Pure re-creation of selected synthetic inputs. No CUDA, host DLL or original generator.
The default check works without NumPy. --replay also compares 48 full matrix products.
"""
import argparse,hashlib,os,random,sys,re
from pathlib import Path
for var in ('MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','OMP_NUM_THREADS'):
    os.environ[var]='1'
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import need,sha,h,encode,read,save,M,N,EPOCH,I,B,WORDS,OPS,number
# The two pseudo-random fixtures are local synthetic tensors, independent of PRL.
PARAMETERS=[(53776192,741130240),(27552821,617404485)]
CODES=[4,8,12,9,13,14]
K=128
Q0='3966b6d90dfb73cfc9e13bb72b591bf194e87da048c22e621e614cb7be2fecf3'
def weights(seed):
    rng=random.Random(seed)
    w=[[(-2,-1,1,2)[int(4*rng.random())] for i in range(64)] for a in range(2)]
    for row in w:
        if not sum(abs(v)==2 for v in row)%2:row[-1]=1 if abs(row[-1])==2 else -2
    return w

def columns(q):
    a,b=q&3,q>>2
    need(0<=a<b<4,'pair metadata')
    return [2*a,2*a+1,2*b,2*b+1]

def operation_count():
    need(set(CODES)=={a+4*b for a in range(4) for b in range(a+1,4)},'legal codes')
    for q,r in zip(CODES,CODES[::-1]):
        need(sorted(columns(q)+columns(r))==list(range(8)),'complement')
    warp_ops=510*(128//32)*(4*4)*(2*32768)
    logical=warp_ops*(16*8*128)*2
    need(logical==OPS==WORDS*2**24,'sparse count')
    return dict(warp_matrix_operations=warp_ops,logical_ops=logical,
                retained_fma=logical//4,retained_ops=logical//2,
                repetitions=65536,output_words=WORDS,exact_fp32=True)

def selected(n):
    need(number(n) and 3*N<=n<=2*EPOCH and n%N==0,'sample count')
    total=n//N
    return [0,(total-1)//2,total-1]

def sign_bits(tag,domain):
    # Expand into coordinates in ascending order, skipping fixed positions.
    mask=(1<<26)-1
    u=(tag*(2*domain+3)+153973*domain)&mask
    v=((u^0x2345678)*0x183def1+domain)&mask
    bits=[(u>>j)&1 for j in range(26)]+[(v>>j)&1 for j in range(26)]
    bits.extend(((u>>k)&63).bit_count()%2 for k in (0,6,12))
    cur=iter(bits)
    return [int(i==5) if i in (0,1,2,3,4,5,8,16,32) else next(cur) for i in range(64)]

def compose(shot,epoch,blocks=M):
    """Build signed integer matrices in half units and the GPU's three packed planes."""
    import numpy as np
    need(0<=shot<EPOCH and 1<=blocks<=M and epoch in (0,1),'sample position')
    nonce,seed=PARAMETERS[epoch]
    g=np.array(weights(seed),dtype=np.int16)
    tags=[((shot*M+j)*0x15739b1+nonce)%(1<<26) for j in range(blocks)]
    def sg(domain):
        return np.array([sign_bits(z,domain) for z in tags],dtype=np.uint8)
    chi=np.array([[(a&b).bit_count()%2 for a in range(64)] for b in range(64)],dtype=np.uint8)
    tile=np.zeros((blocks,128,K),np.uint8)
    compressed=np.zeros((blocks,128,64),np.uint8)
    dense=np.zeros((blocks,64,K),np.uint8)
    masks=np.zeros((blocks,9),'<u4');masks[:,8]=0x7f7f7f7f
    col=sg(3)
    for t in [0,1]:
        part=slice(t*64,(t+1)*64)
        x=sg(1+t)
        row=sg(4+t)
        y=x^(g[t]<0)^chi[[(z>>(6*t))&63 for z in tags]]
        compressed[:,part,:]=1+8*(x[:,None,:]^row[:,:,None]^chi)
        c=col.copy()
        if t:c[:,3::4]^=1
        bb=(abs(g[t])+8*(y[:,None,:]^c[:,:,None]^chi)).astype(np.uint8)
        for r in range(6):
            q=CODES[(r+shot)%6] if t==0 else CODES[5-(r+shot)%6]
            masks[r::6,t*4:t*4+4]=q*0x11111111
            for i,j in enumerate(columns(q)):
                tile[r::6,part,j::8]=compressed[r::6,part,i::4]
                dense[r::6,:,j::8]=bb[r::6,:,i::4]
    need(np.isin(compressed,[1,9]).all() and np.isin(dense,[1,2,9,10]).all(),'nonzero magnitudes')
    need((np.count_nonzero(tile.reshape(-1,8),axis=1)==4).all(),'sparsity')
    def pack(array):
        a=array[...,::2]+(array[...,1::2]<<4)
        return np.ascontiguousarray(a).view('<u4')
    aa=pack(compressed).reshape(blocks,8,2,8,2,4).transpose(0,1,3,5,4,2)
    bb=pack(dense).reshape(blocks,64,4,4).transpose(0,1,3,2)
    chunks=np.empty((blocks,3,8192),np.uint8)
    chunks[:,0,:4096]=aa.reshape(blocks,-1).view('u1')
    chunks[:,0,4096:]=bb.reshape(blocks,-1).view('u1')
    # Each byte in the two auxiliary K64 planes carries one nibble shifted left by two.
    ax=compressed.reshape(blocks,8,2,8,2,2,2,2,2,2)
    ax=ax.transpose(0,4,1,3,6,7,5,2,9,8)
    bx=dense.reshape(blocks,64,2,4,2,4,2).transpose(0,2,1,4,6,3,5)
    chunks[:,1:,:4096]=ax.reshape(blocks,2,-1)*4
    chunks[:,1:,4096:]=bx.reshape(blocks,2,-1)*4
    physical=chunks.tobytes()+masks.tobytes()
    def half_units(a):
        return np.where(a<8,1,-1).astype(np.float32)*(a%8)
    # Every product is an integer of magnitude <=2 in quarter units.
    # At every repetition the absolute sum is bounded by 128*65536 < 2**24.
    full=half_units(tile)@half_units(dense).transpose(0,2,1)
    need(full.dtype==np.float32 and np.all((np.abs(full)<=128)&(full!=0)),'exact sum')
    result=(full*16384).astype('<f4').tobytes()
    need(len(physical)*M==I*blocks and len(result)*M==B*blocks,'byte count')
    return physical,result

def batch(g):
    epoch,start=divmod(g*N,EPOCH)
    inputs,outputs,block=hashlib.sha256(),hashlib.sha256(),hashlib.sha256()
    for i in range(start,start+N):
        data,out=compose(i,epoch)
        inputs.update(h(data));outputs.update(h(out));block.update(out)
    return dict(batch=g,input_leaves=inputs.hexdigest(),output_leaves=outputs.hexdigest(),batch_output=block.hexdigest())

def inspect_receipts(raw,g):
    w=N*96+128
    buf=raw[g*w:g*w+w]
    need(len(buf)==w,'batch absent')
    def run(lane):
        return b''.join(buf[i*96+lane:i*96+lane+32] for i in range(N))
    need(run(32)==run(64) and buf[-128:-96]==buf[-96:-64] and buf[-64:-32]==buf[-32:],'receipt copies')
    return dict(batch=g,input_leaves=sha(run(0)),output_leaves=sha(run(32)),batch_output=buf[-128:-96].hex())

def extract(run,folder):
    raw=(folder/'receipts.bin').read_bytes()
    need(len(raw)==104*run['n'] and sha(raw)==run['receipts'],'whole receipt')
    d=dict(schema='independent-R36-sample/1',tag='q0',source=Q0,artifact=run['artifact'],receipts=sha(raw),
           counts=operation_count(),samples=[inspect_receipts(raw,g) for g in selected(run['n'])])
    verify(d,run)
    return d

def verify(d,run,replay=False):
    arm=read(root/'stream_plan.json')['arms']['q0']
    need(arm['source']==Q0==d['source'] and run['image']==arm['image'] and d['tag']==run['tag']=='q0'
         and run['mode']=='duration' and d['artifact']==run['artifact'] and d['receipts']==run['receipts']
         and d['schema']=='independent-R36-sample/1' and encode(d['counts'])==encode(operation_count()),'binding')
    need([r['batch'] for r in d['samples']]==selected(run['n']),'selected batches')
    for r in d['samples']:
        need(set(r)=={'batch','input_leaves','output_leaves','batch_output'} and number(r['batch']) and
             all(re.fullmatch('[0-9a-f]{64}',r[k]) for k in r if k!='batch'),'sample shape')
        if replay:need(batch(r['batch'])==r,'matrix reconstruction '+str(r['batch']))
    return dict(audited_if_replayed=len(d['samples'])*N,words_if_replayed=len(d['samples'])*N*WORDS,
                performed_now=replay,**operation_count())

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path)
    p.add_argument('--replay',action='store_true')
    p.add_argument('--precommit',nargs=2,type=Path)
    args=p.parse_args()
    if args.precommit:
        plan=read(root/'stream_plan.json')
        for epoch,folder in enumerate(args.precommit):
            expected=(folder/'expected.bin').read_bytes()
            need(sha(expected)==plan['main_manifests'][epoch],'precommit')
            for i in (0,1,16,32767,EPOCH-1):
                offset=(i+i//16)*64
                data,out=compose(i,epoch)
                need(h(data)==expected[offset:offset+32],'input '+str(i))
                need(h(out)==expected[offset+32:offset+64],'output '+str(i))
        print('Verified 10 synthetic input and output pairs against the two fixed plans')
    else:
        target=root/'panel_sample.json'
        run=read(root/'gpu_run.json')
        if args.source:
            d=extract(run,args.source)
            print(verify(d,run,True))
            if not target.exists():save(target,d,False)
            need(encode(read(target))==encode(d),'existing data')
        else:print(verify(read(target),run,args.replay))

