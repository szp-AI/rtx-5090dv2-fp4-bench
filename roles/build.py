"""Offline SM120a builds for the R38 INT8 warp partition test."""
from pathlib import Path
from hashlib import sha256
import argparse,ctypes as ct,os,json,re,runpy,sys,subprocess,tempfile

HERE=Path(__file__).resolve().parent
TAGS=('eq','t8','d8','t9','d9','t10','d10','v0','u8','u9','u10')
TOOLS='92e6ef2a1a7afb466ee2238d12653c776ae80f79c9a91341799c0dc7f00fdcbd'
ONLY='012df55ec9b4d3bdc85140db407805dd4aa379c03d35405433be9e8b4ea838cf'
FIX='2f3426f72b3e7d267891273d90d601f8a6c4c1050de98086b92c5b3c9a9941e7'
OPS=340*128*64*64*8192*2
WORDS=340*128*64


def need(v,why):
    if not v: raise ValueError(why)


def sha(b):
    return sha256(b).hexdigest()


def fixed(path,h):
    b=path.read_bytes()
    need(sha(b)==h,path.name)
    return b


def source(k):
    need(k in TAGS,'tag')
    d=0 if k=='eq' else int(k[1:])
    mix=int(k[0] in 'du')
    body=(HERE/'split.cu').read_bytes().decode('ascii')
    if k[0] in 'vu':
        body=body[:body.index('template<int H')]+(HERE/'columns.cu').read_bytes().decode('ascii')
    return f'#define D {d}\n#define MIX {mix}\n'+body


def inspect(tag,cub,log,rec,text):
    body=[s.strip() for h,s in re.findall(r'/\*([\da-fA-F]+)\*/\s+([^;/]+);',text)]
    metric=lambda field:int(re.search(r'(\d+) '+field,log)[1])
    count=lambda s:sum(z.startswith(s) for z in body)
    m=dict(image=sha(cub),ptx=rec['ptx_sha256'],source=rec['unit_sha256'],
           reg=metric('registers'),stack=metric('bytes stack frame'),
           loads=metric('bytes spill loads'),stores=metric('bytes spill stores'),
           imma=count('IMMA.'),dp4a=count('IDP.4A'),slots=len(body))
    need(m['image']==rec['cubin_sha256'] and m['source']==sha(source(tag).encode()),'binding')
    return m


def compile_set(root,nv,selected=TAGS,diagnose=None):
    front=root/'r38/DV2-Frontier'
    spec=json.loads(fixed(front/'images.json',TOOLS))
    for name,h in spec['tools'].items():
        fixed(nv/name,h)
    file=front.parent/'DV2-Run/compile_nvrtc.py'
    fixed(file,ONLY)
    only=runpy.run_path(str(file))['compile_only']
    old=os.environ['PATH']
    try:
        os.environ['PATH']=str(nv)+os.pathsep+old
        with os.add_dll_directory(str(nv)), tempfile.TemporaryDirectory() as temp:
            lib=ct.CDLL(str(nv/'nvrtc64_130_0.dll'),winmode=0x100|0x400|0x800)
            f=Path(temp)/'offline.cubin'
            for k in selected:
                rec={}
                blob,log=only(lib,source(k),'-O3',record=rec)
                f.write_bytes(blob)
                text=subprocess.check_output([str(nv/'cuobjdump.exe'),'--dump-sass',str(f)],timeout=50).decode('ascii')
                if diagnose:
                    (diagnose/(k+'.sass')).write_bytes(text.encode('ascii'))
                m=inspect(k,blob,log,rec,text)
                yield k,m,blob
    finally:
        os.environ['PATH']=old


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('release',type=Path)
    cli.add_argument('nvrtc',type=Path)
    cli.add_argument('--record',type=Path)
    cli.add_argument('--diagnose',type=Path)
    a=cli.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode,'python -I -B')
    rows={}
    for k,m,_ in compile_set(a.release.resolve(),a.nvrtc.resolve(),diagnose=a.diagnose):
        rows[k]=m
        print(k,*[m[t] for t in ['reg','stack','loads','stores','imma','dp4a','slots']],m['image'][:10],flush=True)
    if a.record:
        with a.record.open('xb') as f:
            f.write((json.dumps(rows,sort_keys=True,indent=2)+'\n').encode('ascii'))
    else:
        need(rows==json.loads((HERE/'build.json').read_bytes()),'changed build')


if __name__=='__main__':
    main()
