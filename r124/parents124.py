"""Additional receiver and monitor checks for the previously fixed score and selection policy."""
from pathlib import Path
import sys,hashlib,json
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r119').is_dir() else HERE.parent/'release'
LOCKS={"115":"36324962df60c8fc9571820bc4e73b9a1b818bb8c77fa7c6e34c78634a3b35b1","117":"ae72420fac6bd2a277e9f3b2aa0056f56b76d31978c3e7fc1e51e8897a81ff63","118":"2e7bcedf8515e1a8df5697f40c7c74e2a35520b9047dbbaf2b4e85130838cccc","119":"ca8c99baf151a2ad6cb0ad7204416a170ecfc2ef5fb2a65f0d15cfdb71fdc209","120":"d27e89160471afce6f4d0e3fe8ed93235ee7a12a698a3f7586ec4ef8b5e9a510","122":"752f17403b38315e7a41d8c695c62dbddd373d5d0e844f0299bcc299f812dd64","123":"c060bc390e6eaa0fa9c71204b17cb82dc2e075f202df87b9566bfaeb244deffc"}
def require(x,msg):
    if not x:raise ValueError(msg)
def pin(k):
    directory=ROOT/('r'+k)
    manifest=directory/'SHA256SUMS'
    require(not manifest.is_symlink() and hashlib.sha256(manifest.read_bytes()).hexdigest()==LOCKS[k],'manifest')
    for row in manifest.read_text(encoding='ascii').splitlines():
        h,name=row.split('  ')
        target=directory/name
        require(Path(name).name==name and not target.is_symlink() and hashlib.sha256(target.read_bytes()).hexdigest()==h,'file')
for key in LOCKS:pin(key)
sys.path[:0]=[str(ROOT/('r'+i)) for i in LOCKS]
import review118 as control,bind117,epoch117,perm123 as rotor,range122 as counts
import audit115 as prior,run115 as runner
from audit115 import g,order,a,f,need,sha,enc
from run115 import prior_runner,dr,t
need(prior.HERE==ROOT/'r115' and control.HERE==ROOT/'r118' and rotor.HERE==ROOT/'r123' and counts.HERE==ROOT/'r122' and
    bind117.HERE==ROOT/'r117','parent paths')
