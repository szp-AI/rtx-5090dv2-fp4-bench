"""Offline R38 shape reproduction and one-mask FP4 comparison."""
from pathlib import Path
from hashlib import sha256
import argparse,ctypes as ct,os,json,sys,subprocess,tempfile,runpy,re,gzip

HERE=Path(__file__).resolve().parent
ROOT_DIGEST='3b9e8c9d06a3dbdd12646a7be743d323635cc2eac69b46f439201fb9754cf8b8'
Q='3966b6d90dfb73cfc9e13bb72b591bf194e87da048c22e621e614cb7be2fecf3'
TOOLS='92e6ef2a1a7afb466ee2238d12653c776ae80f79c9a91341799c0dc7f00fdcbd'
ONLY='012df55ec9b4d3bdc85140db407805dd4aa379c03d35405433be9e8b4ea838cf'
WAVES='d815c0bb6d2d1b80a157363a758f90e1ac6c5cc8e3bccc19bf61dfe40936324c'
OPS=70093866270720
WORDS=2040*128*64
MASKS=(0,1,16,17,32,33)
CONTROL=('O8r','Q8','M8w8','M8w4')


def need(v,why):
    if not v: raise ValueError(why)


def sha(b):
    return sha256(b).hexdigest()


def fixed(path,h):
    b=path.read_bytes()
    need(sha(b)==h,path.name)
    return b


def owned(w,swap):
    return w^int(swap and w in (4,5))


def verify_mapping():
    # Each lane writes two columns on each of two rows. Check all 8192 positions.
    for swap in (0,1):
        for mask in MASKS:
            owner={}
            for w in range(8):
                slot=owned(w,swap)
                for j in range(8):
                    for l in range(32):
                        for h in range(4):
                            row=16*(4*(slot//4)+j//2)+l//4+8*(h//2)
                            col=8*(2*(slot%4)+j%2)+2*(l%4)+h%2
                            need((row,col) not in owner,'duplicate')
                            owner[row,col]=(w,(mask>>w)&1)
            need(len(owner)==8192,'width')
            for r in range(128):
                for c in range(64):
                    physical=owned(4*(r//64)+c//16,swap)
                    need(owner[r,c]==(physical,(mask>>physical)&1),'tile routing')
            q=sum(half for _,half in owner.values())
            need(q==1024*mask.bit_count(),'K64 coverage')
            need(2040*(8192-q)*16384*128*2 + 2040*q*32768*64*2==OPS,'work')


def sources(root):
    import numpy as np
    old=fixed(root/'r38/g1/wave_build.py',ROOT_DIGEST).decode('ascii')
    q0=fixed(root/'r61/q0.cu',Q).decode('ascii')
    # Load just the frozen generator. No execution harness or runtime imports.
    chunk=old[old.index('CONFIG={'):old.index('def build(')]
    arg="(S/'cu'/'q0.cu').read_text(encoding='ascii')"
    need(chunk.count(arg)==1,'q0 source site')
    env=dict(GRID=2040,ROUNDS=8192,WORK=OPS,check=need,np=np,base_q=q0)
    exec(compile(chunk.replace(arg,'base_q'),'<R38 generator>','exec'),env)
    result={k:env['source'](k) for k in CONTROL}
    src=result['M8w8']
    need(src.replace('(w%8)','(w%4)')==result['M8w4'],'original selectors')
    for old,new in [('out, unsigned n){','out, unsigned n, unsigned mask, unsigned swap){'),
                    ('const int wi=(blockIdx.x%1)*8+w;',
                     'const int wi=(swap && (w==4 || w==5)) ? (w^1) : w;'),
                    ('if((w%8)==0){','if((mask>>w)&1u){')]:
        need(src.count(old)==1,'patch '+old)
        src=src.replace(old,new)
    result['selector']=src
    return result


def compile_set(root,nv):
    verify_mapping()
    src=sources(root)
    pins=json.loads(gzip.decompress(fixed(root/'r38/g1/wave01/waves.json.gz',WAVES)))['images']
    meta=json.loads(fixed(root/'r38/DV2-Frontier/images.json',TOOLS))
    for k,h in meta['tools'].items():
        fixed(nv/k,h)
    fn=root/'r38/DV2-Run/compile_nvrtc.py'
    fixed(fn,ONLY)
    only=runpy.run_path(str(fn))['compile_only']
    old=os.environ['PATH']
    rows={}
    try:
        os.environ['PATH']=str(nv)+os.pathsep+old
        with os.add_dll_directory(str(nv)),tempfile.TemporaryDirectory() as d:
            lib=ct.CDLL(str(nv/'nvrtc64_130_0.dll'),winmode=0x100|0x400|0x800)
            for k,s in src.items():
                rec={}
                blob,log=only(lib,s,'-O1',record=rec)
                need(sha(s.encode())==rec['unit_sha256'] and sha(blob)==rec['cubin_sha256'],'compiler binding')
                path=Path(d)/'test.cubin'
                path.write_bytes(blob)
                dump=subprocess.check_output([str(nv/'cuobjdump.exe'),'--dump-sass',str(path)],timeout=45).decode('ascii')
                metric=lambda field:int(re.search(r'(\d+) '+field,log)[1])
                m=dict(source=sha(s.encode()),image=sha(blob),ptx=rec['ptx_sha256'],nt=256,grid=2040,
                       reg=metric('registers'),stack=metric('bytes stack frame'),
                       loads=metric('bytes spill loads'),stores=metric('bytes spill stores'),
                       OMMA=dump.count(' OMMA.'),QMMA=dump.count(' QMMA.'))
                need(m['stack']==m['stores']==m['loads']==0,'spill')
                if k in CONTROL:
                    p=pins[k]
                    need(all(rec[key]==p[key] for key in ('ptx_sha256','unit_sha256','cubin_sha256')) and
                         m['reg']==p['registers'] and all(m[a]==p['sites'].get(a,0) for a in ['OMMA','QMMA']),'legacy '+k)
                else:
                    ops={int(h,16):s.strip() for h,s in re.findall(r'/\*([\da-fA-F]+)\*/\s+([^;/]+);',dump)}
                    loops=[]
                    for end,op in ops.items():
                        if 'BRA' not in op:continue
                        start=int(op.split()[-1],16)
                        if start>=end:continue
                        block=[ops[p] for p in range(start,end+16,16)]
                        loops.append([len(block),sum(s.startswith('OMMA.') for s in block),
                                      sum(s.startswith('QMMA.') for s in block)])
                    need(loops==[[137,0,128],[25,0,16],[137,128,0],[17,8,0]],'branches')
                    m['loops']=loops
                rows[k]=m
    finally:
        os.environ['PATH']=old
    # Branch layout changes cleanup code. Compare static totals with the
    # control that uses the same cleanup structure for that instruction.
    need(rows['selector']['OMMA']==rows['O8r']['OMMA']==136 and
         rows['selector']['QMMA']==rows['Q8']['QMMA']==144,'static counts')
    return rows,blob


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('compiler',type=Path)
    cli.add_argument('--record',type=Path)
    a=cli.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode,'python -I -B')
    root=a.root.resolve()
    rows,_=compile_set(root,a.compiler.resolve())
    if a.record:
        with a.record.open('xb') as f:
            f.write((json.dumps(rows,indent=2,sort_keys=True)+'\n').encode('ascii'))
    else:
        need(rows==json.loads((HERE/'images.json').read_bytes()),'image mismatch')
    for k,v in rows.items(): print(k,v['reg'],v['OMMA'],v['QMMA'],v['image'][:12])
