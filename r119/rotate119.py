"""Rotation tables for a six-slot return queue. Only whole jobs advance the phase."""
from pathlib import Path
import sys,hashlib,json
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r115').is_dir() else HERE.parent/'release'
LOCKS={"112":"17ca4e0cc840baaf00e33891dc7e24463c1488f9f589e503bb14a22f3b8ec883","113":"9e03c4baf2e0bbf501d1b747ba3abe1b1ffa247523b1028bdc424659a63d225a","115":"36324962df60c8fc9571820bc4e73b9a1b818bb8c77fa7c6e34c78634a3b35b1"}
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(buf):return hashlib.sha256(buf).hexdigest()
def enc(z):return json.dumps(z,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')
def check():
    for n,expected in LOCKS.items():
        folder=ROOT/('r'+n)
        manifest=folder/'SHA256SUMS'
        need(not manifest.is_symlink() and sha(manifest.read_bytes())==expected,'layout manifest')
        for line in manifest.read_text(encoding='ascii').splitlines():
            digest,part=line.split('  ')
            f=folder/part
            need(Path(part).name==part and not f.is_symlink() and sha(f.read_bytes())==digest,'layout file')
check()
sys.path[:0]=[str(ROOT/('r'+n)) for n in LOCKS]
import taps112 as layout,return113 as copies,bridge115 as bridge
Q={1:[0,25,20,3,28,23,15,10,5,18,13,8],
   3:[0,8,3,14,29,7,16,25,20,28,13,22],
   6:[0,3,6,9,12,15,13,16,19,22,25,28]}
def rotation(m,i):
    need(type(i) is int and 0<=i<2**53 and type(m) is int and m in (0,1,3,6),'rotation input')
    return (Q[m][i%12]+i//12)%30 if m else i%30
def coordinates(m,i):
    return i%6,rotation(m,i)
def build(slots,pages,fold):
    need(len(slots)==len(pages)==6,'six slots')
    host_bytes=layout.size(fold)+2*layout.PAD
    need(all(p.nbytes==host_bytes for p in pages),'page size')
    for ptrs,n in [(sorted(s.dst.value for s in slots),layout.B+2*layout.PAD),
                   (sorted(p.ctypes.data for p in pages),host_bytes)]:
        need(all(type(a) is int and 0<a<2**63-n and a%16==0 for a in ptrs) and
            all(z-a>=n for a,z in zip(ptrs,ptrs[1:])),'storage intervals')
    return {(k,r):copies.bindings(pages[k].ctypes.data,slots[k].dst.value,fold,r)
        for k in range(6) for r in range(30)}
