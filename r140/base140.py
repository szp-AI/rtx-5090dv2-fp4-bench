"""Reuse frozen review rules and import only directory-verified sources."""
from pathlib import Path
from hashlib import sha256
import sys,json
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r137').is_dir() else HERE.parent/'release'
SEAL={"61":"1f6572af49f9d1623940b876f91f8c223c70d161529998b28cef5b6375e68542","64":"72ef3dd81c6180e9549dca62c6369bfb0e586dfc76b16a21dd08ab5a9a5a7f98","134":"a1dadd09fc6b9325080cbb1798a5b07d428053fb208ff1af476e1174caf74fcf","137":"87f5ba6fa1d23758289d90a5acde214abc1eb480adc5095e2fe52b2392cd5e6c"}
def need(v,name):
    if not v:raise ValueError(name)
def sha(b):return sha256(b).hexdigest()
def parents():
    for k,expect in SEAL.items():
        f=ROOT/('r'+k);m=f/'SHA256SUMS'
        need(not f.is_symlink() and not m.is_symlink() and sha(m.read_bytes())==expect,'locked parent')
        for line in m.read_text('ascii').splitlines():
            h,name=line.split('  ')
            need(Path(name).name==name and not (f/name).is_symlink() and sha((f/name).read_bytes())==h,'original file')
parents()
sys.path.insert(0,str(ROOT/'r137'))
import view137 as graph,base137 as ref,ms137,review137
from base137 import a,enc,large,split,verified
sys.path[:0]=[str(ROOT/'r61'),str(ROOT/'r64')]
import review,power_interval as energy
need(all(Path(x.__file__).resolve().parent==ROOT/('r'+str(k)) for x,k in
         [(graph,137),(verified,134),(ref,137),(energy,64),(review,61)]),'review module')
def source():
    parents()
    return {s:sha((HERE/s).read_bytes()) for s in ('base140.py','meter140.py','view140.py','check140.cjs')}
SAMPLE='start_ns e0_ns e1_ns sample_ns delta_mJ W limit enforced C util clock flags external compute new_mixed retry_bad'.split()
RETRY='census0_ns census1_ns power0_ns power1_ns W limit enforced C util clock flags external compute new_mixed'.split()
CORE=('include_start','begin_ns','end_ns','checked_ns','event_ns')
# Each row set has its own original entry point for the electrical integral.
CUT={106:30,'trial':0,113:24,137:42,96:0,83:0,'matched':0,'drawn':0}
FIRST={106:30,'trial':24,113:24,137:42,96:24,83:72,'matched':72,'drawn':72}
LENGTH={106:1854,'trial':2232,113:1080,137:1866,96:2520,83:1512,'matched':2664,'drawn':2664}
def phases(k):
    if k in (106,113,'trial'):return verified.ev.phases(k)
    if k==96:return ['layout']*8+['warm']*16+(['plain']*64+['draw']*336)*6+['profiled']*96
    if k==137:return ['layout']*14+['warm']*28+['plain']*768+['draw']*864+['profiled']*192
    head=['layout']*24+['warm']*48
    if k==83:return head+['plain']*1152+['profiled']*288
    need(k in ('matched','drawn'),'stage')
    return head+[k]*2592
