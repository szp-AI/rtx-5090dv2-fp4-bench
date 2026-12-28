"""Cross-branch SM120a loop comparison. Offline NVRTC, no device calls."""
from pathlib import Path
import argparse
import ast
import ctypes
import hashlib
import itertools
import json
import os
import re
import struct
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from probe_acc import need, tools

PINS={
    'triple.py':'b09527aa82ce82b1c3f9488dbc9282e6eabb5823a71557b80599c2bacf10b10b',
    'compilations.json':'7e7a1838c266c684ab990fbae19b3226fd695ae3af7674a027a2e86d5b8fbd38',
    'targets.json':'36ea5dcbfd24406162c7a721f0c6d2248d7357beec8a7c4c3f9078d59db5a567',
    'twelve_build.py':'94d512008c8e331bd168a399265d3a845806fce60b89d065a07c56e2b024bf1c',
    'twelve_build.json':'29b4f71c0069994f9a51357493db61c67693fa5cc74fbfbd29125cdebd9ae99a',
    'q0.cu':'3966b6d90dfb73cfc9e13bb72b591bf194e87da048c22e621e614cb7be2fecf3'
}


def sha(s):
    return hashlib.sha256(s).hexdigest()


def read(path):
    raw=path.read_bytes()
    need(not path.is_symlink() and sha(raw)==PINS[path.name],'source '+path.name)
    return raw


def extracts(path,names,**kwargs):
    # Load only the fixed source generators, never their device entry points.
    defs=[f for f in ast.parse(read(path)).body if isinstance(f,ast.FunctionDef) and f.name in names]
    need([f.name for f in defs]==names,'definition order')
    env=dict(need=need,**kwargs)
    exec(compile(ast.Module(defs,[]),path.name,'exec'),env)
    return env[names[-1]]


def configs(root,left,right):
    q=read(root/'r61/q0.cu').decode('ascii')
    gen=extracts(left/'triple.py',['cases','order','code'],product=itertools.product,Q=q)
    targets=json.loads(read(left/'targets.json'))['arms']
    for row in json.loads(read(left/'compilations.json')):
        w,mode,order,u=row['case']
        tag=f'p{w}{mode[0]}{order}u{u}'
        if tag in targets:
            need(targets[tag]['image']==row['cubin_sha256'],'selection')
        yield tag,w,u,tag in targets,gen(row['case']),row['unit_sha256'],row['ptx_sha256'],row['cubin_sha256'],None,row['loops'][0]
    gen=extracts(right/'twelve_build.py',['tiles','indices','source'],LAYOUT=('h','v','s'),
                 ORDERS=('g','z','i'),BLOCKS=(4,8,16),UNROLL=(16,32,64))
    doc=json.loads(read(right/'twelve_build.json'))
    for tag,row in doc['cases'].items():
        plan=row['plan']
        yield tag,plan['w'],plan['u'],tag in doc['selected'],gen(q,**plan),row['source'],row['ptx'],row['image'],row['text'],row['loop']


def section(blob):
    need(blob[:6]==b'\x7fELF\x02\x01','ELF64')
    hdr=struct.unpack_from('<16sHHIQQQIHHHHHH',blob)
    offset,size,count,index=hdr[6],hdr[-3],hdr[-2],hdr[-1]
    need(0<index<count and size==64 and offset+size*count<=len(blob),'section headers')
    secs=list(struct.iter_unpack('<IIQQQQIIQQ',blob[offset:offset+size*count]))
    def area(s):
        pos,length=s[4:6]
        need(pos+length<=len(blob),'section bounds')
        return blob[pos:pos+length]
    names=area(secs[index])
    text=[area(s) for s in secs if names[s[0]:].split(b'\0',1)[0]==b'.text.orbit']
    need(len(text)==1 and len(text[0])%16==0,'entry point')
    return text[0]


def inspect(blob,listing,loop,u):
    text=section(blob)
    pattern=r'/\*([0-9a-f]+)\*/\s+([^;]+?)\s*;\s*/\* 0x([\da-f]{16}) \*/\s*/\* 0x([\da-f]{16}) \*/'
    lines=re.findall(pattern,listing)
    ins={}
    for pos,op,a,b in lines:
        pc=int(pos,16)
        need(pc==len(ins)*16 and struct.pack('<QQ',int(a,16),int(b,16))==text[pc:pc+16],
             'disassembly bytes or address')
        ins[pc]=op.strip()
    need(len(ins)*16==len(text),'instruction coverage')
    spans=[]
    for pc,s in ins.items():
        v=re.search(r'\bBRA(?:\.U)?.*0x([a-f0-9]+)',s)
        if v and int(v[1],16)<pc:
            spans.append((int(v[1],16),pc))
    need(spans==[(loop['start'],loop['end'])],'formal backedge')
    start,end=spans[0]
    seq=[ins[pc] for pc in range(start,end+1,16)]
    mma=[i for i,s in enumerate(seq) if s.startswith('OMMA.')]
    need(len(seq)==loop['count'] and len(mma)==12*u==loop['mma'],'loop volume')
    need(len(mma)*(65536//u)*2720*32768==70_093_866_270_720,'work')
    destinations=[int(seq[i].split(' R')[1].split(',')[0]) for i in mma]
    need(sorted(set(destinations))==loop['destinations'] and len(set(destinations))==12 and
         all(destinations.count(d)==u for d in set(destinations)),'destination balance')
    body=text[start:end+16]
    matrix=b''.join(body[i*16:(i+1)*16] for i in mma)
    need(len(matrix)==12*16*u,'matrix span')
    return dict(text=sha(text),loop=sha(body),matrix=sha(matrix),start=start,
                slots=len(seq),context=sha(text[:start]+text[end+16:]))


def run(root,left,right,nv):
    compiler=tools(root,nv)
    previous=os.environ['PATH']
    results={}
    formal={}
    traces={}
    try:
        os.environ['PATH']=str(nv)+os.pathsep+previous
        with os.add_dll_directory(str(nv)),tempfile.TemporaryDirectory() as t:
            lib=ctypes.CDLL(str(nv/'nvrtc64_130_0.dll'),winmode=0x100|0x400|0x800)
            f=Path(t)/'case.cubin'
            for tag,w,u,selected,src,unit,ptx,cubin,entry,loop in configs(root,left,right):
                need(tag not in results and sha(src.encode())==unit,'source '+tag)
                record={}
                blob,log=compiler(lib,src,'-O3',record=record)
                need(record['ptx_sha256']==ptx and sha(blob)==cubin,'build '+tag)
                f.write_bytes(blob)
                listing=subprocess.check_output([nv/'cuobjdump.exe','--dump-sass',f],cwd=t,timeout=30)
                dump=listing.decode('ascii')
                details=inspect(blob,dump,loop,u)
                if selected and tag.startswith('p'):
                    # Include even unused instructions outside the skipped
                    # layout block. Node independently checks the actual path.
                    traces[tag]=dump
                    text=section(blob)
                    need(all(k in dump for k in ('@P0 BRA 0x720','BRA 0x2130','R57, 0x8000, PT')),
                         'expected scalar dispatch')
                    formal[tag]=text[:0x540]+text[0x720:]
                    if '0321' in tag:
                        pair=tag.replace('0321','0132')
                        need(formal[pair]==formal[tag],'formal code differs')
                need(entry is None or entry==details['text'],'text '+tag)
                results[tag]=dict(w=w,u=u,selected=selected,**details)
    finally:
        os.environ['PATH']=previous
    need(len(results)==129 and sum(r['selected'] for r in results.values())==39,'scope')
    need(len(traces)==12 and len(set(formal.values()))==6,'formal alias count')
    check=json.loads(subprocess.check_output(['node',HERE/'path_check.cjs'],
                         input=json.dumps(traces).encode(),timeout=60))
    need(check['pairs']==check['formal']==6 and check['layouts']==12,'path replay')
    return summarize(results,check)


def summarize(rows,check):
    def stats(items):
        return dict(labels=len(items),**{k:len({r[k] for r in items.values()})
                    for k in ('text','loop','matrix','context')})
    def groups(key):
        out={}
        for tag,row in rows.items():
            out.setdefault(row[key],[]).append(tag)
        return {k:sorted(v) for k,v in out.items()}
    loops=groups('loop')
    need(sorted(loops.values())==sorted(groups('matrix').values()),'matrix partition')
    selected={k:r for k,r in rows.items() if r['selected']}
    info={}
    for name,records in [('full',rows),('selected',selected)]:
        info[name]={kind:stats({k:r for k,r in records.items() if k.startswith(prefix)})
                    for kind,prefix in [('r62','p'),('twelve','t'),('joint','')]}
    need(info['full']['joint']['loop']==33 and info['selected']['joint']['loop']==11,
         'partition')
    raw=json.dumps(rows,separators=(',',':'),sort_keys=True).encode()
    return dict(device_run=False,records_sha256=sha(raw),stats=info,path=check,
                loops=loops,selected=sorted(selected))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('root','r62','validation','tools'):
        parser.add_argument(name,type=Path)
    parser.add_argument('--check',type=Path)
    a=parser.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode,'use -I -B')
    d=run(a.root.resolve(),a.r62.resolve(),a.validation.resolve(),a.tools.resolve())
    if a.check:
        need(d==json.loads(a.check.read_bytes()),'rebuild')
        print('129 compiler records and formal-loop byte ranges agree. No device execution.')
    else:
        print(json.dumps(d,indent=2,sort_keys=True))
