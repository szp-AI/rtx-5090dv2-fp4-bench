"""Offline compiler study for 2 by 2 fragments. Does not use a GPU."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from screen60 import *
def four(w=4,cap=0,un=32,form='orig',seq='0213'):
    need(w in (4,8,16) and cap in (0,48//w) and un in (8,16,32,64,128),'bounds')
    src=exact(base/'O4.cu','193a4fef3fa671648e05726fcc84f30a6bc038e60a6a55689a670416f4f0ca2b').decode('ascii')
    need(sorted(seq)==list('0123'),'permutation')
    rows={x.split('acc[')[1][0]:x for x in src.splitlines() if ' op(acc[' in x}
    src=src.replace('\n'.join(rows.values()),'\n'.join(rows[k] for k in seq))
    bound=str(32*w)+(','+str(cap) if cap else '')
    src=src.replace('__launch_bounds__(128)','__launch_bounds__('+bound+')').replace('blockDim.x!=128',f'blockDim.x!={w*32}').replace(
        'gridDim.x!=8160',f'gridDim.x!={2040*16//w}').replace('blockIdx.x/4',f'blockIdx.x/{16//w}').replace(
        '(blockIdx.x%4)*4+w',f'(blockIdx.x%{16//w})*{w}+w').replace('unroll 32','unroll '+str(un))
    if form in ('paired','fixed'):
        src=src.replace('k<2u*n','k<16384u')
        if form=='fixed':src=src.replace('(n!=1 && n!=8192)','n!=8192')
        else:
            start=src.index('        #pragma unroll '+str(un))
            stop=src.index('\n\n    #pragma unroll',start)
            src=src[:start]+'        if(n==1){\n'+('\n'.join(rows[k] for k in seq)+'\n')*2+'        }else{\n'+src[start:stop]+'\n        }'+src[stop:]
    else:need(form=='orig','form')
    return src
def build_set(folder,cases):
    only=setup(folder)
    env=os.environ.get('PATH','')
    try:
        os.environ['PATH']=str(folder)+os.pathsep+env
        with os.add_dll_directory(str(folder)):
            lib=c.CDLL(str(folder/'nvrtc64_130_0.dll'),winmode=0x100|0x400|0x800)
            for case in cases:
                src=four(*case[:-1])
                record=compile_one(only,lib,folder,src,case[-1])
                if case==[4,0,32,'orig','0213','-O1']:
                    need(record['cubin_sha256']=='18c271da6abc742be19b03f4020961d9510422f791a126f3c7ac8726df76a916','old image')
                yield dict(case=case,**record)
    finally:os.environ['PATH']=env
def first():
    return [[4,b,32,fl,order,opt] for b in (0,12) for fl in ('orig','fixed','paired')
                for order in ('0213','0123','0132','0321') for opt in ('-O1','-O3')]
def test(fs):
    folder=Path(sys.argv[1]).resolve();target=Path(sys.argv[2])
    with target.open('x',encoding='ascii') as w:
        for r in build_set(folder,fs):
            w.write(json.dumps(r,separators=(',',':'))+'\n');w.flush()
    print(len(fs),'compiler checks; no device run')
if __name__=='__main__':test(first())
