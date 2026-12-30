"""Offline comparison of scale encodings for the same K128 work."""
from pathlib import Path
from hashlib import sha256
import ctypes as c,os,re,sys,subprocess,tempfile,json
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r82').is_dir() else HERE.parent/'release'
R82='9811f531c3bcf55bcc598275cff0cb149de147f17198dfa851412577a1677c3f'
def need(x,msg):
    if not x:raise ValueError(msg)
def sha(b):return sha256(b).hexdigest()
def pin(f,h):
    need(f.is_file() and not f.is_symlink(),'file')
    b=f.read_bytes();need(sha(b)==h,'digest '+f.name)
    return b
for row in pin(ROOT/'r82/SHA256SUMS',R82).decode('ascii').splitlines():
    h,k=row.split('  ')
    need(k==Path(k).name,'path')
    pin(ROOT/'r82'/k,h)
sys.path.insert(0,str(ROOT/'r82'))
import tile82 as t
from tile82 import enc
LABELS=['base','mx2','nv2','nv4']
SPECS={'base':('mxf4nvf4',4,'ue8m0'),'mx2':('mxf4',2,'ue8m0'),
       'nv2':('mxf4nvf4',2,'ue8m0'),'nv4':('mxf4nvf4',4,'ue4m3')}
def op(label):
    kind,width,fmt=SPECS[label]
    head=t.OP.replace('kind::mxf4nvf4.',f'kind::{kind}.').replace('vec::4X',f'vec::{width}X').replace('ue8m0',fmt)
    need(head.count('mma.sp::ordered_metadata.')==1,'operation')
    return head
def unit(label,unroll=16):
    need(label in LABELS and unroll in (1,2,4,8,16,32,64),'settings')
    text=t.BASE.replace(t.OP,op(label))
    need(text.count('#pragma unroll 16')==1 and text.count('s=desc[8]')==1,'q0 source')
    # The descriptor holds the representation of the same numerical
    # scale in the requested data type. No scale conversion in the loop.
    return text.replace('#pragma unroll 16',f'#pragma unroll {unroll}')
def scan(code,label):
    ops={int(k,16):s.strip() for k,s in re.findall(r'/\*([\da-fA-F]+)\*/\s+([^;/]+);',code)}
    need(list(ops)==list(range(0,len(ops)*16,16)),'instructions')
    loops=t.screen60.inspect(code)
    need(loops,'loop')
    suffix=dict(base='E8.4X',mx2='E8',nv2='E8',nv4='UE4M3.4X')[label]
    pattern='OMMA.SF.SP.168128.F32.E2M1.E2M1.'+suffix
    # Only the scale type and scale vector suffix are removed.
    canon=[];sites=[];dest=[]
    for off,line in ops.items():
        if 'OMMA.' in line:
            need(line.startswith(pattern+' '),'unexpected tensor instruction')
            parts=line[len(pattern)+1:].split(', ')
            need(len(parts)==8 and parts[6:]==['URZ','0x0'] and all(re.fullmatch(r'R[0-9]+(?:\.reuse)?',k) for k in parts[:6]),'registers')
            sites.append(off//16)
            dest.append(int(parts[0][1:]))
            line='OMMA.SF.SP.168128.F32.E2M1.E2M1.* '+line[len(pattern)+1:]
        canon.append(line)
    cover=[];spans=[]
    for loop in loops:
        a,b=loop['start']//16,loop['end']//16
        loc=[j for j,r in enumerate(sites) if a<=r<=b]
        cover.extend(loc)
        need(len(loc)==loop['mma'],'instruction count')
        counts=[sum(dest[j]==k for j in loc) for k in loop['destinations']]
        rows=canon[a:b+1]
        spans.append(dict(loop,updates=counts,
            normalized=sha(('\n'.join(rows)).encode('ascii')),
            transfers=sum(bool(re.search(r'\b(LD[A-Z]*|ST[A-Z]*|MOV)[. ]',s)) for s in rows),
            branches=sum('BRA' in s for s in rows)))
    need(sorted(cover)==list(range(len(sites))),'coverage')
    return dict(loops=spans,scale=suffix,slots=len(ops),sites=len(sites),locations=sha(enc(sites)),
        local=sum(('LDL.' in v or 'STL.' in v) for v in ops.values()),
        body=sha('\n'.join(ops.values()).encode('ascii')),normalized=sha('\n'.join(canon).encode('ascii'))),canon
def cases():
    return [(tag,u,opt) for opt in ('-O1','-O2','-O3') for u in (1,2,4,8,16,32,64) for tag in LABELS]
def compile_set(folder,cases):
    folder=folder.resolve(strict=True)
    need(os.name=='nt' and sys.flags.isolated and sys.dont_write_bytecode,'isolated Windows')
    make=t.screen60.setup(folder)
    old=os.environ.get('PATH','')
    try:
        os.environ['PATH']=str(folder)+os.pathsep+old
        with os.add_dll_directory(str(folder)),tempfile.TemporaryDirectory(dir=HERE) as tmp:
            lib=c.CDLL(str(folder/'nvrtc64_130_0.dll'),winmode=0x100|0x800)
            for label,u,opt in cases:
                text=unit(label,u)
                rec=dict(label=label,unroll=u,opt=opt)
                blob,log=make(lib,text,opt,record=rec)
                for k,a in [('reg','registers'),('loads','bytes spill loads'),('stores','bytes spill stores'),('stack','bytes stack frame')]:
                    rec[k]=int(re.search(r'(\d+) '+a,log)[1])
                f=Path(tmp)/'scale.cubin';f.write_bytes(blob)
                dump=subprocess.check_output([str(folder/'cuobjdump.exe'),'--dump-sass',str(f)],timeout=45).decode('ascii')
                info,inst=scan(dump,label)
                rec.update(info)
                need(sha(text.encode('ascii'))==rec['unit_sha256'] and sha(blob)==rec['cubin_sha256'],'compiler')
                yield rec,blob,inst
    finally:os.environ['PATH']=old
