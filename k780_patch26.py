"""Emit a checked opt-in patch against blackwell_pearl_miner fd42725. Does not alter the source checkout."""
from pathlib import Path
import argparse,difflib,gzip,json,subprocess,tempfile
import k780_port26 as p
from k780_port26 import digest,check

FILES={
  'build.rs':'a9507c339da05b263b8a990eb46d468f8acd48387bd51c48a758591363a9ca54',
  'kernels/variants.txt':'11f285e39c8c1cbae818648e2583f533e9f2b4452c8a9258e129f64c7785b7b7',
  'kernels/kernel780.cu':'2cc564315d2387ea75825a3e897749e2b4224b909edc4869f00c6bdf064ab86b'}
VARIANTS={'r26-p4':'p4','r26-v4':'v4'}


def make(root):
    before={k:(root/k).read_text(encoding='utf-8') for k in FILES}
    for k,text in before.items():check(digest(text.encode())==FILES[k],k)
    after=before.copy()
    after['build.rs']=before['build.rs'].replace('KNOBS: [&str; 10]','KNOBS: [&str; 12]').replace(
        '"PL", "MID"];','"PL", "MID", "VEC", "AP"];').replace('PL, MID)','PL, MID, VEC, AP)')
    check('"VEC", "AP"];' in after['build.rs'],'build knobs')
    for name,tag in VARIANTS.items():
        vec,ap=p.settings(tag)
        after['kernels/variants.txt']+=f'{name} -O1 VEC={vec} AP={ap}\n'
    src='kernels/kernel780.cu'
    after[src]=p.patch(before[src])
    # Use the full upstream translation unit including all original host wrappers.
    tail='      auto msg = cute::'
    check(after[src].split(tail,1)[1]==before[src].split(tail,1)[1],'verifier or wrapper edits')
    with gzip.open(Path(__file__).with_name('k780_port26.json.gz'),'rt') as f:images=json.load(f)['images']
    for tag in p.TAGS:
        text,nt,sh=p.code(before[src],tag)
        check(digest(text.encode())==images[tag]['code_sha256'],'unit fingerprint')
        check(sh==images[tag]['smem'] and nt==256,tag)
        if tag in VARIANTS.values():
            v,a=p.settings(tag)
            generated=p.d.render(after[src],'upstream',None)[0]
            check(f'#define K780_VEC {v}\n#define K780_AP {a}\n'+generated==text,'isolation')
    lines=[]
    for k in before:
        lines.extend(difflib.unified_diff(before[k].splitlines(True),after[k].splitlines(True),'a/'+k,'b/'+k))
    diff=''.join('\n' if l==' \n' else l for l in lines).encode()
    with tempfile.TemporaryDirectory() as td:
        scratch=Path(td)
        for k,s in before.items():
            (scratch/k).parent.mkdir(exist_ok=True,parents=True)
            (scratch/k).write_bytes(s.encode())
        for opts in (['--check'],[],['--reverse','--check']):
            subprocess.run(['git','-c','core.autocrlf=false','apply',*opts,'-'],input=diff,check=True,cwd=td)
        for k,s in after.items():check((scratch/k).read_bytes()==s.encode(),'patch contents')
    return diff


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('checkout',type=Path)
    parser.add_argument('--write',type=Path,help='create a new patch file using LF line endings')
    args=parser.parse_args()
    diff=make(args.checkout)
    if args.write:
        with args.write.open('xb') as f:f.write(diff)
    else:
        check(Path(__file__).with_name('k780_port26.patch').read_bytes().replace(b'\r\n',b'\n')==diff,'published patch')
    print('PASS: forward and reverse checks, exact full-file comparison, 8 isolated sources',digest(diff))
