"""Offline reproduction. Use -I -B and Node 24. The compiler is optional."""
from pathlib import Path
import argparse
import json
import subprocess
import sys

BASE=Path(__file__).resolve().parent


def need(ok,why):
    if not ok:
        raise ValueError(why)


def frozen(filename):
    return json.loads((BASE/filename).read_bytes())


def run(root,tools):
    ref=root/'r36/s2'
    def python(name,*args):
        return [sys.executable,'-I','-B',BASE/name,*args]
    def fetch(cmd):
        return json.loads(subprocess.check_output(cmd,timeout=420))
    geom=fetch(['node',BASE/'index_check.cjs',root])
    need(geom['mutations_rejected']==20 and geom['device_run'] is False,'layout')
    if tools:
        for name,doc in [('probe_acc.py','signatures.json'),('split_build.py','builds.json')]:
            subprocess.run(python(name,root,tools,'--check',BASE/doc),check=True,timeout=180)
    probes=frozen('signatures.json')['probes']
    accepts={(p['kind'],p['d'],p['c']) for p in probes if p['accepted']}
    kinds={'k128_4','k128_2','k64_1','k64_plain'}
    need(len(probes)==36 and accepts=={(k,'f32','f32') for k in kinds} |
         {('k64_plain','f16','f16')},'probes')
    builds=frozen('builds.json')['arms']
    need(len({a['cubin_sha256'] for a in builds})==4,'distinct cubins')
    for arm in builds:
        need(geom['qmma']==arm['qmma'] and geom['ops']==arm['operations'] and
             arm['chains']*arm['chain_depth']*arm['chunks']*geom['grid']*(geom['nt']//32)
             ==geom['qmma'],'work mismatch')
    print('CPU layout, 20 mutations and four work counts checked.',flush=True)
    doc=fetch(python('half_oracle.py',root,ref))
    need(doc==frozen('precision.json'),'K64 or rounding model drift')
    print('Reproduced binary16 casts, integer rounding and staged FP32 updates.',flush=True)
    other=fetch(python('plane_cross.py',root,ref))
    need(other==frozen('planes.json'),'K128 decomposition drift')
    for j,(row,second) in enumerate(zip(doc['inputs'],other,strict=True)):
        need(j==row['index']==second['index'] and second['words']==geom['words'],'input')
        for section in ('short','double'):
            d=second[section]
            pos=doc['chunk_k128'].index(d['pairs'])
            need(d['xy']['bad_words']==geom['words']-row['chunks'][pos],'plane order')
        need(row['staged_word_errors']==[0,0] and not second['independent']['merged_bad_words'],
             'FP32 totals')
    need(sum(d['words'] for d in other)==37_601_280,'total')
    print('K128 and K64 CPU checks agree on 37,601,280 output words. No device execution.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=BASE.parent)
    p.add_argument('--tools',type=Path)
    args=p.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode,'python -I -B')
    run(args.root.resolve(),args.tools)
