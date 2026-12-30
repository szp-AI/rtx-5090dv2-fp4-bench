"""Authenticated R74 captures and numerical work expected in each run."""
from pathlib import Path
from hashlib import sha256
from struct import pack
from collections import Counter
import sys,os,json
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r74').is_dir() else HERE.parent/'release'
R74='9ffbc8146b8a79843f636ed21815ddb94ecd09c0450cf0610118b144bb07f7b2'
def need(x,msg):
    if not x:raise ValueError(msg)
def enc(x):return json.dumps(x,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')
def sha(b):return sha256(b).hexdigest()
def pinned(path,h):
    need(path.is_file() and not path.is_symlink(),'file')
    raw=path.read_bytes();need(sha(raw)==h,'bytes '+path.name)
    return raw
def seal(directory,h):
    obj=ROOT/directory
    for ln in pinned(obj/'SHA256SUMS',h).decode('ascii').splitlines():
        h,k=ln.split('  ')
        need(k==Path(k).name,'path')
        pinned(obj/k,h)
seal('r74',R74)
sys.path.insert(0,str(ROOT/'r74'))
import plan74 as p,parts74
M=510
SIZE_IN=12552120
WORDS=4177920
MASKS=[4,8,12,9,13,14]
MODES=('pilot','duration')
SHOTS={'pilot':2048,'duration':58944}
def positions(mode):
    need(mode in MODES,'mode')
    seq=([(0,i) for i in range(2048,3072)]+[(1,i) for i in range(58000,59024)]
         if mode=='pilot' else [(0,i) for i in range(4096,63040)])
    need(p.positions(mode)[:len(seq)]==seq and len(seq)==len(set(seq))==SHOTS[mode],'coordinates')
    return seq
def segments():
    policy=p.rule(p.choose())
    catalog=json.loads((ROOT/'r74/catalog74.json').read_bytes())
    analysis=json.loads((ROOT/'r74/analysis74.json').read_bytes())
    out={}
    for mode in MODES:
        buf=parts74.unpack(catalog[mode],mode)
        doc=parts74.unpack_data(buf)
        v=doc['segment'];old=analysis[mode]
        jobs=positions(mode)
        need(doc['mode']==mode and doc['series']==sha(enc(policy)) and sha(buf)==old['source'],'source')
        need(len(jobs)==old['shots']==v['units']==len(v['rows']) and v['guards'] and v['errors']==0,'volume')
        need(len(v['page_hashes'])==len(jobs)//16 and v['record_hash']==old['record'],'receipt')
        need(old['words']==v['words']==WORDS*len(jobs) and v['end_ns']-v['start_ns']==old['ns'],'work')
        out[mode]=dict(pages=v['page_hashes'],record=old['record'],capture=old['source'])
    need(set(positions('pilot')).isdisjoint(positions('duration')),'runs overlap')
    return out
def packet(plan,first,leaves,whole):
    need(len(leaves)==16 and first%16==0 and len(whole)==32,'complete group')
    ctx=p.frames.plan_context(plan)
    frame=bytearray(b'SHOTLIST55_SHA256/1\0'+ctx+pack('<QQIQ',first//16,first,16,16*WORDS*4))
    receipt=bytearray()
    for j,(x,y) in enumerate(leaves):
        need(len(x)==len(y)==32,'hash length')
        frame.extend(pack('<QQ32sQ32s',first+j,SIZE_IN,x,WORDS*4,y))
        receipt.extend(x+y+y)
    tail=sha256(frame).digest()
    receipt.extend(whole+whole+tail+tail)
    need(len(frame)==1488 and len(receipt)==1664,'packet length')
    return bytes(receipt)
def sources():
    return {n:sha((HERE/n).read_bytes()) for n in ('lane88.c','bind88.py','replay88.py')}
def derived(n):
    t=M*n
    q=t*128*16
    out=t*8192
    wrong=q*2//3
    return dict(shots=n,tiles=t,paired_groups=q,each_mask=q//6,permuted_groups=2*q,
        physical_quartets=[wrong//2,0,2*q-wrong,0,wrong//2],
        inputs=n*SIZE_IN,results=out,exact_dot_terms=out*128,
        output_bytes=4*out,retained_terms=out*64,
        max_abs_quarter_prefix=64*2*65536,conventional_ops=str(out*128*65536*2))
def proof(mode,original):
    n=SHOTS[mode]
    pages=original['pages']
    runs=Counter(a for a,i in positions(mode))
    need(len(pages)==n//16 and len(set(pages))==len(pages),'unique captures')
    return dict(derived(n),groups=n//16,decks=[runs[i] for i in range(2)],
         pages_digest=sha(b''.join(bytes.fromhex(h) for h in pages)),
         record=original['record'],capture=original['capture'],mode=mode)
if __name__=='__main__':
    for k,v in segments().items():print(enc(proof(k,v)).decode())
