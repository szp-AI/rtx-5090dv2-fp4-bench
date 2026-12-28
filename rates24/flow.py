"""Rebuild baseline and diagnostic cubins offline. Compare forward and reverse traces."""
import argparse
import ctypes as ct
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import trace25 as tr
from trace25 import check

PIN='df112dfe445abf8c525a7fcd2f206691bf9a22b28e3d3fb87fc73eec474908e3'
STYLES=('row','weave')
PROBES={None:'baseline',0:'rotate_A_only',1:'rotate_B_only'}


def node(name,payload=None):
    data=None if payload is None else json.dumps(payload).encode()
    return json.loads(subprocess.check_output(['node',HERE/name],input=data,timeout=60))


def rotate(unit,probe):
    if probe is not None:
        for p in range(3):
            scales=[f's{p}',f's{p}']
            marker=','+','.join(scales)+');'
            check(unit.count(marker)==24,'scale call count')
            scales[probe]=f's{(p+1)%3}'
            unit=unit.replace(marker,','+','.join(scales)+');')
    return unit


def builds(root,nv,variants=None):
    path=root/'rates24'
    sys.path.insert(0,str(path))
    import compile24 as cc
    raw=(path/'compiled.json').read_bytes()
    check(sha256(raw).hexdigest()==PIN,'original records')
    rows=json.loads(raw)['rows']
    elf,scanner=cc.dependencies(root)
    compiler=elf.tools(root,nv)
    head=cc.layout.prefix(root)
    prior=os.environ['PATH']
    try:
        os.environ['PATH']=str(nv)+os.pathsep+prior
        with os.add_dll_directory(str(nv)), tempfile.TemporaryDirectory() as t:
            dll=ct.CDLL(str(nv/'nvrtc64_130_0.dll'),winmode=0x100|0x400|0x800)
            f=Path(t)/'trace.cubin'
            for probe in PROBES if variants is None else (None,):
                images={}
                code={}
                for style in STYLES if variants is None else variants:
                    case=('even',style if variants is None else 'weave',16)
                    unit=rotate(cc.layout.source(head,*case),probe)
                    if variants is not None:
                        unit=variants[style](unit)
                    record={}
                    cub,log=compiler(dll,unit,'-O3',record=record)
                    f.write_bytes(cub)
                    dump=subprocess.check_output([nv/'cuobjdump.exe','--dump-sass',f],
                                                 cwd=t,timeout=30).decode('ascii')
                    result=cc.inspect(elf,scanner,case,unit,record,cub,log,dump)
                    if probe is None and variants is None:
                        expected,=[v for v in rows if v['case']==list(case)]
                        check(expected==result,'baseline identity')
                    images[style]={k:result[k] for k in ('source','image','text','loop','reg','mma','slots')}
                    if variants is not None:
                        for k in ('renamed','gaps','distinct_d','chains'):
                            images[style][k]=result[k]
                    code[style]=[s.strip() for s in re.findall(r'/\*[\da-f]+\*/\s+([^;/]+);',dump)]
                yield probe,images,code
    finally:
        os.environ['PATH']=prior


def verify(lines,reverse,probe,expected,block,carry):
    parts=tr.decode(lines)
    digest=sha256()
    batch=4352
    for start in range(0,tr.N,batch):
        tid=np.arange(start,min(start+batch,tr.N),dtype='uint64')
        trace=tr.Trace(tid,block,carry)
        origins=trace.paths(parts)
        check(origins==reverse,'forward/backward producer disagreement')
        if start==0:
            profile=tr.schedule(lines,trace)
        digest.update(trace.mapping(probe))
    check(digest.hexdigest()==expected,'address-to-input mapping')
    return profile


def run(root,nv):
    ref=node('index_check.cjs')
    check([ref[k] for k in ('threads','per_thread','words','bytes')]==
          [43520,96,4177920,100270080],'canonical map size')
    expected=ref['sha256']['even']
    profiles={}
    records={}
    for probe,images,code in builds(root,nv):
        reverse=node('reverse.cjs',code)
        for style in STYLES:
            back=reverse[style].pop('profile')
            for block in (64,128,256):
                for carry in (False,True):
                    p=verify(code[style],reverse[style],probe,expected,block,carry)
                    check(p==back==profiles.setdefault(style,p),'schedule summary changed')
            raw=json.dumps(reverse[style],sort_keys=True,separators=(',',':')).encode()
            images[style]['producer_sha256']=sha256(raw).hexdigest()
        records[PROBES[probe]]=images
    check(len({r['image'] for pair in records.values() for r in pair.values()})==6,'distinct probes')
    return dict(device_run=False,qualification=None,threads=tr.N,block_sizes=[64,128,256],
                base_cases=['low','carry'],output_words=ref['words'],
                main_body_passes_traced=2,layout_updates=2,main_updates_traced=32,
                normalized_routes_sha256=expected,profiles=profiles,images=records)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('tools',type=Path)
    cli.add_argument('--check',type=Path)
    a=cli.parse_args()
    check(sys.flags.isolated and sys.dont_write_bytecode,'use python -I -B')
    result=run(a.root.resolve(),a.tools.resolve())
    if a.check:
        check(json.loads(a.check.read_bytes())==result,'unexpected trace results')
        print('Matched six offline images and both paths for all shapes and bases.')
    else:
        print(json.dumps(result,indent=2))
