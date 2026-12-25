"""Prepare a separate complete source tree. No downloads, tool installs, GPU calls or connections to a pool."""
from pathlib import Path
import argparse,subprocess,shutil
from k780_build32 import files,digest,check
PEARL=Path('third_party/pearl')
CUT=PEARL/'miner/pearl-gemm/third_party/cutlass'
PINS={Path('.'):'fd42725368988a4674278f2d8bfb3ea4f3cb4eb3',PEARL:'82e6eee7076aafe10123e08db78f100d270c0582',CUT:'291300ffffa3533a78ee104f08a8490a29ce9ccb'}


def stage(src,out):
    src=src.resolve(strict=True)
    out=out.resolve()
    check(not out.exists() and src not in out.parents,'use a new sibling path')
    for sub,h in PINS.items():
        cmd=['git','-C',str(src/sub)]
        check(subprocess.check_output(cmd+['rev-parse','HEAD'],text=True).strip()==h,'revision '+str(sub))
        check(not subprocess.check_output(cmd+['status','--porcelain','-uno']).strip(),'tracked edits')
    for f in (Path('Cargo.toml'),Path('Cargo.lock'),Path('src/main.rs'),PEARL/'zk-pow/Cargo.toml',
              PEARL/'pearl-blake3/Cargo.toml',CUT/'include/cutlass/cutlass.h'):
        check((src/f).is_file(),str(f))
    original,_,post=files(src)
    # Only tracked files. Respect CUTLASS sparse checkouts containing include/.
    out.mkdir()
    for sub in PINS:
        path=src/sub
        keys=subprocess.check_output(['git','-C',str(path),'ls-files','-z']).decode('utf8').split('\0')
        for key in keys:
            if not key:continue
            f=path/key
            if sub==CUT and not key.startswith('include/'):continue
            if f.is_dir():continue
            check(f.is_file() and not f.is_symlink() and src in f.resolve().parents,'unexpected file '+key)
            dest=out/sub/key
            dest.parent.mkdir(exist_ok=True,parents=True)
            data=post[key].encode() if sub==Path('.') and key in post else f.read_bytes()
            with dest.open('xb') as stream:stream.write(data)
            check(dest.read_bytes()==data,'staged bytes')
    for key,s in post.items():
        check((src/key).read_text('utf-8')==original[key] and (out/key).read_bytes()==s.encode(),'stage mismatch')
        print(key,digest(original[key].encode()),digest(s.encode()))
    print('Prepared source only. No build or miner execution.')


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('source',type=Path)
    cli.add_argument('out',type=Path)
    a=cli.parse_args()
    stage(a.source,a.out)
