"""Compile a second A scale word outside the six-fragment loop. Host only."""
from pathlib import Path
import sys,base64,gzip,gc
sys.path.insert(0,str(Path(__file__).resolve().parent))
import six_build as sb
from stream_protocol import need,read,encode

TRICKS={
    'prmt':'prmt.b32 %0,%1,%1,0x7654;',
    'xor':'lop3.b32 %0,%1,%1,%1,0x96;',
    'mov':'mov.b32 %0, %1;',
}
def plans():
    return {t+'_'+key:plan for t in TRICKS for key,plan in sb.cases().items()
            if not key.startswith('control_') and (t=='prmt' or plan['o']=='012345')}

def transform(src,key):
    kind,m,_,_=key.split('_')
    extra=''
    for p in range(1 if m=='h' else 2):
        scale,copy=f's{p}',f'dup{p}'
        extra+=f'    u {copy}; asm volatile("{TRICKS[kind]}" : "=r"({copy}) : "r"({scale}));\n'
        before=f'm{p}[1],{scale},{scale});'
        need(src.count(before)==(6 if p==0 else 3),'A scale')
        src=src.replace(before,f'm{p}[1],{copy},{scale});')
    branch='    if(n==1){'
    need(src.count(branch)==1,'uniform branch')
    return src.replace(branch,extra+branch)

def record(release,nv,cache):
    need(not cache.is_symlink() and cache.resolve() not in (nv.resolve(),release.resolve()),'separate cache')
    cache.mkdir(exist_ok=True)
    cat=plans();keys=list(cat)
    need(len(keys)==552,'test family')
    for i in range(0,len(keys),12):
        group=keys[i:i+12]
        dest=cache/('batch-%03d.json.gz'%i)
        if dest.exists():
            need(set(read(dest))==set(group),'cached batch keys')
            continue
        rows,dumps=sb.compile_cases(release,nv,{k:cat[k] for k in group},True,'-O3',transform)
        store={k:[rows[k],base64.b64encode(dumps[k][1]).decode('ascii'),dumps[k][2].replace('\r\n','\n')] for k in group}
        with dest.open('xb') as f:f.write(gzip.compress(encode(store),mtime=0))
        print('compiled',i+len(group),'of',len(keys),flush=True)
        gc.collect()
if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser(description=__doc__)
    for arg in ('release','tools','cache'):ap.add_argument(arg,type=Path)
    args=ap.parse_args()
    record(args.release,args.tools,args.cache)
