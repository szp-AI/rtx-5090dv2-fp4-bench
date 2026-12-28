"""Offline NVRTC and SASS verification of the eight-warp layouts. No CUDA context."""
import argparse
from collections import Counter
import ctypes as ct
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import layout24 as layout
from layout24 import need

MMA='OMMA.SF.SP.168128.F32.E2M1.E2M1.E8.4X'
PINS={'mixrate/loop_compare.py':'ff01210add48b9be43430060ac17639c45c9954efc421fc3cf1d9ffcc9b5ba35',
      'mixrate/probe_acc.py':'345fa4de2642a9918a9f3458da532a578bf55bba4b906ec1b8010c76e650566f',
      'r60/screen60.py':'db9526d0c1a8bf6a1c027faf9a0ba4d0e7db168287b7ea5911ab64aa9f438d51'}


def digest(b):
    return sha256(b).hexdigest()


def dependencies(root):
    for path,h in PINS.items():
        need(digest((root/path).read_bytes())==h,'expected '+path)
    sys.path[:0]=[str(root/'mixrate'),str(root/'r60')]
    import loop_compare, screen60
    return loop_compare,screen60


def chains(body,depth,kind):
    """Track the live accumulator values across register moves implicit in OMMA."""
    active={}
    touched=set()
    moves=set()
    operations=[]
    for line in body:
        if line.startswith('MOV '):
            need(re.fullmatch(r'MOV R\d+, R\d+(?:\.reuse)?',line),'unexpected move')
            moves.update(map(int,re.findall(r'\bR(\d+)',line)))
        elif line.startswith(MMA+' '):
            args=line.split(' ',1)[1].replace('.reuse','').split(', ')
            need(len(args)==8 and all(re.fullmatch(r'R\d+',v) for v in args[:4]),'OMMA')
            d,a,b,c=[int(v[1:]) for v in args[:4]]
            need(all(v%4==0 for v in (d,a,b,c)),'unaligned register')
            operations.append((d,a,b,c))
        else:
            need(line.split()[0] in {'UIADD3','UISETP.NE.U32.AND','@!UPT','BRA.U'}
                 and not re.search(r'\bR\d+',line),'unaccounted instructions')
    n=len(operations)
    need(n==24*depth,'iteration size')
    regs={d+k for d,a,b,c in operations for k in range(4)}
    operands={v+k for d,a,b,c in operations for k in range(4) for v in (a,b)}
    need(not regs.intersection(moves|operands),'aliased accumulator')
    for i,(d,a,b,c) in enumerate(operations):
        if c not in active:
            need(c not in touched,'read of consumed value')
            active[c]=(c,(a,b),[])
        initial,pair,indices=active.pop(c)
        touched.add(c)
        need(pair==(a,b) and d not in active,'changed input or clobbered chain')
        indices.append(i)
        active[d]=(initial,pair,indices)
    need(len(active)==24 and len({v[1] for v in active.values()})==24,'chain count')
    gaps=Counter()
    for final,(first,pair,indices) in active.items():
        need(first==final and len(indices)==depth,'chain closure')
        gaps.update(y-x for x,y in zip(indices,indices[1:]+[indices[0]+n]))
    need(sum(gaps.values())==n and sum(k*v for k,v in gaps.items())==24*n,'cyclic spacing')
    result=dict(chains=len(active),ab=len({(a,b) for d,a,b,c in operations}),
                distinct_d=len(regs)//4,renamed=sum(d!=c for d,a,b,c in operations),
                gaps=[list(z) for z in sorted(gaps.items())])
    payload=dict(kind=kind,depth=depth,body=body)
    js=json.loads(subprocess.check_output(['node',HERE/'chain_check.cjs'],
                  input=json.dumps(payload).encode(),timeout=30))
    need(result==js,'cyclic producer mismatch')
    return result


def inspect(elf,scanner,case,unit,record,cub,log,listing):
    kind,style,depth=case
    text=elf.section(cub)
    pat=r'/\*([0-9a-f]+)\*/\s+([^;]+?)\s*;\s*/\* 0x([\da-f]{16}) \*/\s*/\* 0x([\da-f]{16}) \*/'
    code=[]
    for loc,line,low,high in re.findall(pat,listing):
        pc=int(loc,16)
        need(pc==len(code)*16 and text[pc:pc+16]==struct.pack('<QQ',int(low,16),int(high,16)),
             'instruction bytes')
        code.append(line.strip())
    need(len(code)*16==len(text),'function size')
    loop,=scanner.inspect(listing)
    start,end=loop['start'],loop['end']
    body=code[start//16:end//16+1]
    need(body[-1]==f'BRA.U UP0, {hex(start)}' and
         f'UIADD3 UR4, UPT, UPT, UR4, {hex(depth)}, URZ' in body and
         'UISETP.NE.U32.AND UP0, UPT, UR4, 0x10000, UPT' in body and
         'UMOV UR4, URZ' in code[:start//16],'unexpected loop counter')
    need(sum(line.startswith(MMA+' ') for line in code)==48+depth*24 and
         loop['mma']==24*depth and (65536//depth)*loop['mma']*1360*32768==layout.OPS,
         'matrix count')
    info=chains(body,depth,kind)
    def number(label):
        return int(re.search(r'(\d+) '+label,log)[1])
    resource=[number(k) for k in ('bytes stack frame','bytes spill stores','bytes spill loads','barriers')]
    need(resource==[0]*4,'stack, spill or barrier')
    reg=number('registers')
    need(reg<=255 and digest(cub)==record['cubin_sha256'] and
         digest(unit.encode('ascii'))==record['unit_sha256'],'image identity')
    return dict(case=list(case),reg=reg,stack_stores_loads_barriers=resource,
                slots=len(body),mma=loop['mma'],padding=loop['pads'],
                source=record['unit_sha256'],ptx=record['ptx_sha256'],image=digest(cub),
                text=digest(text),loop=digest(text[start:end+16]),
                register_only_block_bounds=[65536//(reg*nt) for _,nt in layout.SHAPES],**info)


def build(root,nv,cases):
    elf,scanner=dependencies(root)
    compiler=elf.tools(root,nv)
    head=layout.prefix(root)
    prior=os.environ['PATH']
    try:
        os.environ['PATH']=str(nv)+os.pathsep+prior
        with os.add_dll_directory(str(nv)), tempfile.TemporaryDirectory() as t:
            dll=ct.CDLL(str(nv/'nvrtc64_130_0.dll'),winmode=0x100|0x400|0x800)
            f=Path(t)/'study.cubin'
            for case in cases:
                unit=layout.source(head,*case)
                record={}
                cub,log=compiler(dll,unit,'-O3',record=record)
                f.write_bytes(cub)
                dump=subprocess.check_output([nv/'cuobjdump.exe','--dump-sass',f],cwd=t,timeout=30)
                yield inspect(elf,scanner,case,unit,record,cub,log,dump.decode('ascii'))
    finally:
        os.environ['PATH']=prior


def run(root,nv):
    coverage=layout.check()
    rows=list(build(root,nv,layout.cases()))
    return dict(device_run=False,qualification=None,addresses=coverage,rows=rows)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('tools',type=Path)
    cli.add_argument('--check',type=Path)
    a=cli.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode,'use python -I -B')
    data=run(a.root.resolve(),a.tools.resolve())
    if a.check:
        need(data==json.loads(a.check.read_bytes()),'rebuild mismatch')
        print('Matched',len(data['rows']),'offline builds. No device measurements.')
    else:
        print(json.dumps(data,indent=2))
