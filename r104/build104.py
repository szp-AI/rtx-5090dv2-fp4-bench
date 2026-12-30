"""Compile the planned image and original control without running kernels."""
from pathlib import Path
import sys,os,json,re,ctypes as c,subprocess,tempfile
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parent))
from design104 import source,digest,need,design,ROOT,HERE,enc
# The R67 projection also covers paired 64-bit writes, which halve the store count.
def project(data,reg,writes):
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
    need(len(idx)==1 and len(others)==4 and len(data['text'])==264 and data['stores']==writes,'body shape')
    need([q for _,q in others]==[f'ISETP.NE.U32.AND P0, PT, R{idx[0]}, RZ, PT',
        '@!UPT UIADD3 URZ, UPT, UPT, URZ, URZ, URZ','@!UPT UIADD3 URZ, UPT, UPT, URZ, URZ, URZ',
        '@P0 BRA '+hex(base['start'])],'predicate')
    return dict(registers=reg,controls=[j for j,_ in others],steps=records,
        body=digest('\n'.join(data['text']).encode('ascii')),branch=base['start'])
def inventory(folder,image,trace,key):
    import screen60
    with tempfile.TemporaryDirectory() as tmp:
        f=Path(tmp)/'module.cubin'
        f.write_bytes(image)
        raw=subprocess.check_output([str(folder/'cuobjdump.exe'),'--dump-sass',str(f)],timeout=35).decode('ascii')
    loops=screen60.inspect(raw)
    need([q['mma'] for q in loops]==[256,16],'unroll and remainder')
    text=[s.strip() for _,s in re.findall(r'/\*([\da-fA-F]+)\*/\s+([^;/]+);',raw)]
    code=re.findall(r'/\* 0x([0-9a-f]{16}) \*/',raw)
    need(len(code)==2*len(text),'instruction encodings')
    start=loops[0]['start']//16;end=loops[0]['end']//16+1
    need(start*16==trace['branch'] and end-start==264,'loop')
    body=b''.join(int(v,16).to_bytes(8,'little') for v in code[2*start:2*end])
    need(len(body)==264*16 and digest('\n'.join(text[start:end]).encode('ascii'))==trace['body'],'main loop')
    cnt=Counter(v.split()[0] for v in text if 'LDG.' in v or 'STG.' in v)
    width=2 if key=='carry' else 1
    suffix='.64' if width==2 else ''
    loads=0 if key=='q0' else 64//width
    stores=64//width
    need(cnt==Counter({'LDG.E.128.CONSTANT':8,'LDG.E.CONSTANT':5,'LDG.E'+suffix:loads,'STG.E'+suffix:stores}),'memory opcodes')
    reads=[i for i,v in enumerate(text) if v.startswith('LDG.E'+suffix+' ')]
    writes=[i for i,v in enumerate(text) if v.startswith('STG.E'+suffix+' ')]
    need(len(reads)==loads and len(writes)==stores and max(reads,default=-1)<start<end<min(writes),'placement')
    need(sum('OMMA.' in v for v in text)==272 and all('LDL.' not in s and 'STL.' not in s for s in text),'static instructions')
    return dict(words_per_access=width,reloads=reads,writes=writes,loops=loops,encoded_loop=digest(body),
        loop_bytes=len(body),instructions=len(text),stack=0,spill_loads=0,spill_stores=0)
def build(folder):
    import screen60
    config=design()
    only=screen60.setup(folder)
    env=os.environ.get('PATH','')
    images={};details={};loops={}
    try:
        os.environ['PATH']=str(folder)+os.pathsep+env
        with os.add_dll_directory(str(folder)):
            lib=c.CDLL(str(folder/'nvrtc64_130_0.dll'),winmode=0x100|0x400|0x800)
            for key,text in source().items():
                meta={}
                binary,log=only(lib,text,'-O3',record=meta)
                value=lambda tag:int(re.search(r'(\d+) '+tag,log)[1])
                need(not any(value('bytes '+s) for s in ('stack frame','spill loads','spill stores')),'stack')
                reg=value('registers')
                need(reg<=170 and config['sources'][key]==meta['unit_sha256'] and
                     digest(binary)==meta['cubin_sha256'],'build result')
                from flow67 import disassemble,verify
                assembly=disassemble(binary,folder)
                trace=project(assembly,reg,32 if key=='carry' else 64)
                info=verify(trace)
                loops[key]=dict(trace=trace,flow=info,inventory=inventory(folder,binary,trace,key))
                details[key]=dict(reg=reg,nt=128,source=meta['unit_sha256'],image=meta['cubin_sha256'],
                                  ptx=meta['ptx_sha256'],bytes=len(binary))
                images[key]=binary
    finally:os.environ['PATH']=env
    q=json.loads((ROOT/'r61/host.json').read_bytes())['arms']['q0']
    need(all(details['q0'][k]==q[k] for k in ('image','source','ptx','reg','nt')),'q0 reproducibility')
    need(len(set(digest(z) for z in images.values()))==3,'distinct programs')
    x,y=loops['carry'],loops['scalar']
    need(x['inventory']['encoded_loop']==y['inventory']['encoded_loop'] and x['trace']['steps']==y['trace']['steps'],'same hot loop')
    need(details['carry']['reg']<details['scalar']['reg'],'registers')
    return dict(images=details,backedges=loops,device_run=False),images


def bind(k,b,write=False):
    dest=HERE/k
    if write and not dest.exists():
        with dest.open('xb') as f:f.write(b)
    need(not dest.is_symlink() and dest.read_bytes()==b,'drift '+k)
    return digest(b)
if __name__=='__main__':
    need(len(sys.argv) in [2,3] and sys.argv[2:] in [[],['--write']],'compiler directory and optional --write')
    write=len(sys.argv)==3
    w,_=build(Path(sys.argv[1]).resolve(strict=True))
    print([(k,v['reg']) for k,v in w['images'].items()])
    for k,v in source().items():
        if k!='q0':bind(k+'104.cu',v.encode('ascii'),write)
    print('loop',w['backedges']['carry']['inventory']['encoded_loop'])
    print('images',bind('images104.json',enc(w)+b'\n',write))
    print('plan',bind('design104.json',enc(design())+b'\n',write))