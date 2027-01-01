"""Fixed sources for R132 scoring. This module does not install changes in any previous version."""
from pathlib import Path
from hashlib import sha256
import sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r132').is_dir() else HERE.parent/'release'
SHA='5f5fe3f0fd574d8fb8322d261bbd9ef96445e37f53a2ac68960f5ce7ce1066e2'
def need(ok,msg):
    if not ok:raise ValueError(msg)
def pin():
    d=ROOT/'r132'
    f=d/'SHA256SUMS'
    need(not d.is_symlink() and not f.is_symlink() and sha256(f.read_bytes()).hexdigest()==SHA,'R132 manifest')
    for s in f.read_text('ascii').splitlines():
        h,n=s.split('  ')
        need(n==Path(n).name and not (d/n).is_symlink() and sha256((d/n).read_bytes()).hexdigest()==h,'parent content')
pin()
sys.path.insert(0,str(ROOT/'r132'))
import review132 as prior,project132 as p
from parents132 import ROOT as upstream,sha,enc,large,split,window,a,b,tested
need(upstream==ROOT and Path(p.__file__).resolve().parent==ROOT/'r132' and
     Path(prior.__file__).resolve().parent==ROOT/'r132','source locations')
def sources():
    pin()
    return dict(previous=tested(),seal=SHA,current={n:sha((HERE/n).read_bytes()) for n in
                ('base134.py','events134.py','export134.py')})
