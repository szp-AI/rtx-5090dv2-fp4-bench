"""Rebuild CPU references and NVRTC images without opening a CUDA context."""
from pathlib import Path
import sys,os,ctypes as c,re,argparse,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from design67 import HOME,ROOT,WORDS,protocol,encoded,need,digest,programs

def bind(path,content):
    data=encoded(content)+b'\n'
    if path.exists():
        need(data==path.read_bytes(),'different frozen result '+path.name)
    else:
        with path.open('xb') as stream:stream.write(data)
    return digest(data)

def references(folder,config):
    import verify510
    import numpy as np
    info=[];groups=[[] for _ in range(8)]
    for ids in config['trials']:
        snapshot,trial=verify510.prepare(folder,ids)
        info.append(dict(seeds=ids,samples=snapshot['samples']))
        for i,((ab,meta),gold,n) in enumerate(trial):
            need(ab.shape==(510,3,16,32,4) and meta.shape==(510,9)
                and (ab.nbytes,meta.nbytes,gold.nbytes)==(12533760,18360,4*WORDS)
                and n==(1 if i==0 else 32768),'argument dimensions')
            groups[i].append((ab,meta,gold))
    need(len({v['output_sha256'] for t in info for v in t['samples']})==32,'distinct outputs')
    need(len({tuple(v['input_sha256']) for t in info for v in t['samples']})==32,'distinct inputs')
    arrays=[];packed=[]
    for i,group in enumerate(groups):
        merged=[np.concatenate(z) for z in zip(*group,strict=True)]
        for v in merged:v.flags.writeable=False
        need(all(x.flags.c_contiguous for x in merged) and len(group)==4,'packed')
        packed.append([digest(x) for x in merged])
        arrays.append(merged)
        group.clear()
    return dict(original=info,packed=packed,words=32*WORDS,device_run=False),arrays

def builds(folder,config,analyze):
    import screen60
    only=screen60.setup(folder)
    env=os.environ.get('PATH','')
    images={};details={};loops={}
    try:
        os.environ['PATH']=str(folder)+os.pathsep+env
        with os.add_dll_directory(str(folder)):
            lib=c.CDLL(str(folder/'nvrtc64_130_0.dll'),winmode=0x100|0x400|0x800)
            for key,text in programs().items():
                meta={}
                binary,log=only(lib,text,'-O3',record=meta)
                value=lambda tag:int(re.search(r'(\d+) '+tag,log)[1])
                need(not any(value('bytes '+s) for s in ('stack frame','spill loads','spill stores')),'stack')
                reg=value('registers')
                need(reg<=170 and config['sources'][key]==meta['unit_sha256'] and
                     digest(binary)==meta['cubin_sha256'],'build result')
                if analyze:
                    from flow67 import disassemble,project,verify
                    assembly=disassemble(binary,folder)
                    trace=project(assembly,reg)
                    info=verify(trace)
                    loops[key]=dict(trace=trace,flow=info)
                details[key]=dict(reg=reg,nt=128,source=meta['unit_sha256'],image=meta['cubin_sha256'],
                                  ptx=meta['ptx_sha256'],bytes=len(binary))
                images[key]=binary
    finally:os.environ['PATH']=env
    q=json.loads((ROOT/'r61/host.json').read_bytes())['arms']['q0']
    need(all(details['q0'][k]==q[k] for k in ('image','source','ptx','reg','nt')),'q0 reproducibility')
    need(len(set(digest(z) for z in images.values()))==3,'distinct programs')
    return dict(images=details,backedges=loops,device_run=False),images

def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('output',type=Path)
    a.add_argument('--reference',type=Path)
    a.add_argument('--nvrtc',type=Path)
    x=a.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode and x.output.is_dir(),'isolated mode and output directory')
    p=protocol()
    print('Recipe',bind(x.output/'protocol67.json',p),flush=True)
    if x.reference:
        record,_=references(x.reference.resolve(strict=True),p)
        print('CPU',record['words'],bind(x.output/'inputs67.json',record),flush=True)
    if x.nvrtc:
        record,_=builds(x.nvrtc.resolve(strict=True),p,True)
        print('Build',bind(x.output/'images67.json',record),flush=True)
        for k,v in record['images'].items():
            print(k,v['reg'],v['bytes'],record['backedges'][k]['flow'])
if __name__=='__main__':main()
