"""Build an isolated working directory using the parent checkout and this additive release.
No downloads, GPU, compiler, git writes or process control. A new destination is mandatory.
"""
import sys,shutil,hashlib
from pathlib import Path
package=Path(__file__).resolve().parent
parent=package.parent
def prepare(out):
    if out.exists():raise FileExistsError(out)
    if parent in out.parents:raise ValueError('use a destination outside the checkout')
    for p in ['k780_build36.py','k780_run36.py','k780_audit36.py','probe.py',
              'r36/s2/q36.py','r35/s2/cu/q0.cu','r36/s2/s3pins.json']:
        if not (parent/p).is_file():raise ValueError('missing parent checkout file '+p)
    out.mkdir(parents=True)
    for p in parent.iterdir():
        if p.is_file() and p.suffix in ['.py','.json','.patch','.cuh']:
            shutil.copyfile(p,out/p.name)
    for name in ['r32','r34','r35','r36']:
        shutil.copytree(parent/name,out/name,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    for p in (package/'g1').rglob('*'):
        if p.is_file() and p.suffix not in ['.pyc']:
            target=out/p.relative_to(package/'g1')
            target.parent.mkdir(parents=True,exist_ok=True)
            if target.exists() and target.name not in ['k780_run36.py','k780_audit36.py']:
                raise ValueError('unexpected overlay '+str(target.relative_to(out)))
            shutil.copyfile(p,target)
    print('Prepared working directory',out)
if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit('prepare_lab.py NEW_EXTERNAL_DIRECTORY')
    prepare(Path(sys.argv[1]).resolve())
