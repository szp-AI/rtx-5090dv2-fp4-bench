"""Slot-aware schedule with per-length guarantees for R112 repeated bursts."""
from pathlib import Path
import sys,hashlib
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r119').is_dir() else HERE.parent/'release'
SEAL='ca8c99baf151a2ad6cb0ad7204416a170ecfc2ef5fb2a65f0d15cfdb71fdc209'
def require(x,s):
    if not x:raise ValueError(s)
def pin():
    d=ROOT/'r119'
    m=d/'SHA256SUMS'
    require(not d.is_symlink() and not m.is_symlink() and hashlib.sha256(m.read_bytes()).hexdigest()==SEAL,'R119 manifest')
    for line in m.read_text(encoding='ascii').splitlines():
        h,f=line.split('  ')
        require(Path(f).name==f and not (d/f).is_symlink() and
            hashlib.sha256((d/f).read_bytes()).hexdigest()==h,'R119 file')
pin()
sys.path.insert(0,str(ROOT/'r119'))
import rotate119 as r
from rotate119 import build,enc,need,sha
need(r.HERE==ROOT/'r119','parent source')
Q={1:[0,25,20,3,28,23,15,10,5,18,13,8],3:[0,16,3,22,8,27,14,0,19,6,25,12],
   6:[0,3,6,9,12,15,13,16,19,22,25,28]}
# These are physical group offsets. Convert to the table index via 7^{-1} = 13 modulo 30.
OFFSETS=[0,1,3,6,7,9,12,14,15,18,20,21,23,26,27,29,2,4,5,8,10,11,13,16,17,19,22,24,25,28]
need(sorted(OFFSETS)==list(range(30)),'permutation')
ORDER=tuple(13*x%30 for x in OFFSETS)
def rotation(m,i):
    need(type(i) is int and 0<=i<2**53 and type(m) is int and m in (0,1,3,6),'rotation input')
    if not m:return i%30
    h=(Q[m][i%12]+i//12)%30
    return ORDER[h] if m==1 else h
def coordinates(m,i):
    return i%6,rotation(m,i)
