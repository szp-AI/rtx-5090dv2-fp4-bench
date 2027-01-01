"""Use the released review and decision functions without importing any local results."""
from pathlib import Path
from hashlib import sha256
import sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r131').is_dir() else HERE.parent/'release'
SEAL='47f418becbb0a30174889ba93202e5a1e488eb8ace916cd39eada768d4fd4c42'
def need(test,why):
    if not test:raise ValueError(why)
def seal():
    d=ROOT/'r131'
    f=d/'SHA256SUMS'
    need(not d.is_symlink() and not f.is_symlink() and sha256(f.read_bytes()).hexdigest()==SEAL,'R131 manifest')
    for s in f.read_text('ascii').splitlines():
        h,name=s.split('  ')
        need(Path(name).name==name and not (d/name).is_symlink() and sha256((d/name).read_bytes()).hexdigest()==h,'parent')
seal()
sys.path.insert(0,str(ROOT/'r131'))
import review131 as window
from parents131 import large,split,gate130,check,sha,enc,a,b
import effects106,assess113,effects101
need(window.HERE==ROOT/'r131' and a.ROOT==b.ROOT==ROOT and
     all(Path(x.__file__).resolve().parent==ROOT/('r'+str(j)) for j,x in
          [(106,effects106),(113,assess113),(101,effects101)]),'release roots')
def tested():
    seal();check()
    return {f:sha((HERE/f).read_bytes()) for f in ('parents132.py','timing132.py','project132.py','review132.py')}
