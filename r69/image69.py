"""Offline generation. Compile and disassemble the probe and three fixed controls."""
from pathlib import Path
import argparse,os,sys,ctypes as c,re
sys.path.insert(0,str(Path(__file__).resolve().parent))
import shapes69 as a,form67,flow67
from shapes69 import need,encoded,digest

def marked_projection(data,reg):
    records=[];others=[]
    for j,s in enumerate(data['text']):
        if s.startswith('OMMA.'):
            head,tail=s.split(' ',1)
            need(head=='OMMA.SF.SP.168128.F32.E2M1.E2M1.E8.4X','wrong multiply')
            parts=tail.split(', ')
            need(parts[6:]==['URZ','0x0'],'lane')
            fields=[]
            for v in parts[:6]:
                m=re.fullmatch(r'R(\d+)(?:\.reuse)?',v)
                need(m,'register')
                fields.append(int(m[1]))
            records.append([j,*fields])
        elif s.startswith('MOV '):
            m=re.fullmatch(r'MOV R(\d+), R(\d+)(?:\.reuse)?',s)
            need(m,'copy')
            records.append([j,int(m[1]),int(m[2])])
        elif s.startswith('IADD '):
            m=re.fullmatch(r'IADD R(\d+), R(\d+), 0x10',s)
            need(m and m[1]==m[2],'loop count')
            records.append([j,int(m[1])])
        else:others.append([j,s])
    base=data['loops'][0]
    idx=[x[1] for x in records if len(x)==2]
    need(len(idx)==1 and len(others)==4 and len(data['text'])==264 and data['stores']>=66,'body shape')
    need([q for _,q in others]==[f'ISETP.NE.U32.AND P0, PT, R{idx[0]}, RZ, PT',
        '@!UPT UIADD3 URZ, UPT, UPT, URZ, URZ, URZ','@!UPT UIADD3 URZ, UPT, UPT, URZ, URZ, URZ',
        '@P0 BRA '+hex(base['start'])],'predicate')
    return dict(registers=reg,controls=[j for j,_ in others],steps=records,
        body=digest('\n'.join(data['text']).encode('ascii')),branch=base['start'])
def hot(blob,folder,reg):
    x=flow67.disassemble(blob,folder)
    need([g['mma'] for g in x['loops']]==[256,16] and x['stores']==66,'hot and remainder')
    # n=1 uses the remainder. n=32768 is an exact multiple of the unroll.
    import tempfile,subprocess
    with tempfile.TemporaryDirectory() as t:
        path=Path(t)/'check.cubin'
        path.write_bytes(blob)
        dump=subprocess.check_output([str(folder/'cuobjdump.exe'),'--dump-sass',str(path)],timeout=35).decode('ascii')
    ops=[(int(k,16),s.strip()) for k,s in re.findall(r'/\*([\da-fA-F]+)\*/\s+([^;/]+);',dump)]
    locations={s:[off for off,op in ops if s in op] for s in ('SR_GLOBALTIMERLO','SR_VIRTUALSMID','STG.E.128','BAR.SYNC')}
    need(all(len(v)==2 and v[0]<x['loops'][0]['start'] and v[1]>x['loops'][1]['end']
        for v in locations.values()),'two diagnostic triplets')
    need(sum('STG.E ' in op for off,op in ops)==64,'scalar stores')
    record=marked_projection(x,reg)
    return dict(backedge=x['loops'][0],remainder=x['loops'][1],locations=locations,stores=x['stores'],record=record,verified=flow67.verify(record))
def compile_all(folder,recipe):
    p,inputs,details=a.prior.controls()
    import screen60
    check,binary=form67.builds(folder,p,False)
    need(details==check['images'],'control cubins')
    source=a.dynamic()
    metadata={}
    only=screen60.setup(folder)
    env=os.environ.get('PATH','')
    try:
        os.environ['PATH']=str(folder)+os.pathsep+env
        with os.add_dll_directory(str(folder)):
            lib=c.CDLL(str(folder/'nvrtc64_130_0.dll'),winmode=0x100|0x400|0x800)
            blob,log=only(lib,source,'-O3',record=metadata)
    finally:os.environ['PATH']=env
    number=lambda field:int(re.search(r'(\d+) '+field,log)[1])
    need(not any(number('bytes '+s) for s in ('stack frame','spill loads','spill stores')),'stack')
    reg=number('registers')
    need(0<reg<=168 and metadata['unit_sha256']==recipe['image_source']==digest(source.encode('ascii'))
        and metadata['cubin_sha256']==digest(blob),'image')
    details['dynamic']=dict(reg=reg,nt=128,source=metadata['unit_sha256'],image=digest(blob),
        ptx=metadata['ptx_sha256'],bytes=len(blob))
    binary['dynamic']=blob
    need(len(set(digest(z) for z in binary.values()))==4,'controls')
    proof=hot(blob,folder,reg)
    return dict(images=details,machine=proof,device_run=False),binary
def main():
    arg=argparse.ArgumentParser(description=__doc__)
    arg.add_argument('output',type=Path)
    arg.add_argument('--nvrtc',type=Path)
    x=arg.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode and x.output.is_dir(),'offline output')
    p=a.protocol()
    print('plan',form67.bind(x.output/'plan69.json',p),flush=True)
    if x.nvrtc:
        snap,_=compile_all(x.nvrtc.resolve(strict=True),p)
        print('machine',snap['images']['dynamic'],snap['machine']['verified'],snap['machine']['stores'])
        print('images',form67.bind(x.output/'images69.json',snap))
if __name__=='__main__':main()
