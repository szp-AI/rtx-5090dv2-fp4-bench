"""Known-answer synthetic A/B fixtures, never pool work. Host reference uses
the standard blake3 package in keyed mode, on the exact 64-byte K780 messages.
"""
from pathlib import Path
import sys,hashlib,time,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import full
import dense_fresh
from full import root,check,inputs,np
sys.path.insert(0,str(root/'lib'))
import blake3
check(blake3.__version__=='1.0.12','reference library')
SEEDS=dense_fresh.SEEDS
TILES=2720
WORDS=TILES*256
MACS=TILES*160*256*65536
CAP=4096
TAGS=['upstream','r26p4','r26v4','r29ahead','r29both','r32packet','r32map']
def sha(v):return hashlib.sha256(v).hexdigest()

def select(digests,groups,target):
    # Compare little-endian integers under the upstream inclusive rule.
    eq=np.ones(len(groups),dtype=bool)
    less=np.zeros_like(eq)
    for j in range(7,-1,-1):
        less |= eq & (digests[:,j]<target[j])
        eq &= digests[:,j]==target[j]
    return np.sort(groups[less|eq])
def compare(stored,expected):
    check(len(stored)==len(expected) and np.array_equal(np.sort(stored),expected),'group list')
def generate(index):
    seed=SEEDS[index]
    lo=index*TILES
    planes,matrix,m=dense_fresh.load_cached(index)
    check(m['m']==m['n']==32768 and m['k']==65536 and m['hi']-lo==TILES and
          m['ops']==2*MACS and m['imma']*4096==MACS,'dense geometry')
    q=matrix.transpose(0,2,1).copy().reshape(WORDS,16)
    check(q.dtype==np.dtype('<u4') and q.flags.c_contiguous,'input words')
    # Public numerical fixtures. No credentials, live jobs, shares or wallet information.
    key=hashlib.sha256(('offline-dv2-example-'+str(seed)).encode('ascii')).digest()
    kt=np.frombuffer(key,'<u4').copy()
    target=np.full(8,0xffffffff,'<u4')
    target[7]=0xffff
    blob=q.tobytes()
    f=blake3.blake3
    raw=b''.join(f(blob[i:i+64],key=key).digest() for i in range(0,len(blob),64))
    digests=np.frombuffer(raw,'<u4').reshape(WORDS,8)
    wg=np.arange(256,dtype='<u4')[None,:]
    tile=np.arange(lo,lo+TILES,dtype='<u4')[:,None]
    groups=(((tile//128*2+wg//128)*512+tile%128*4+(wg//32)%4)*32+wg%32).reshape(-1)
    check(len(np.unique(groups))==WORDS and groups.dtype==np.dtype('<u4'),'group enumeration')
    expected=select(digests,groups,target)
    check(0<len(expected)<CAP and len(np.unique(expected))==len(expected),'fixture size')
    # Independent Python integer comparison for all selected lanes and a regular sample.
    truth=int.from_bytes(target.tobytes(),'little')
    subset=set(expected.tolist())
    for i in np.unique(np.r_[np.flatnonzero(np.isin(groups,expected)),np.arange(0,WORDS,107)]):
        a=int(i)
        check((int.from_bytes(raw[a*32:a*32+32],'little')<=truth)==(int(groups[a]) in subset),'target')
    compare(expected[::-1],expected)
    for bad in (expected[:-1],np.r_[expected,expected[:1]],expected^np.uint32(0x80000000)):
        try:compare(bad,expected)
        except ValueError:continue
        raise ValueError('negative control')
    host=(*planes,kt,target)
    for x in [*host,digests,expected]:x.flags.writeable=False
    meta=dict(**m,inputs=[sha(x) for x in host],messages=sha(q),digests=sha(digests),
            selected=sha(expected),selections=len(expected),checked=WORDS)
    print('CPU',index,seed,lo,m['hi'],len(expected),meta['digests'][:16],flush=True)
    return host,digests,expected,meta
def build_data():
    vals=[generate(j) for j in range(4)]
    for k in ['messages','digests','selected']:
        check(len({r[-1][k] for r in vals})==4,'fresh inputs')
    return vals
if __name__=='__main__':
    data=build_data()
    print('Checked',WORDS*4,'CPU digest outputs on independent synthetic histories')
