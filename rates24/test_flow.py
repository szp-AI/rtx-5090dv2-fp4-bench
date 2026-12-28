"""Mutate transient disassembly text after byte checks. Never patch a cubin."""
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import flow
from flow import check
import trace25 as tr


def change(lines,pc,before,after):
    result=lines.copy()
    check(result[pc].count(before)==1,'unexpected fixture')
    result[pc]=result[pc].replace(before,after)
    return result


def trace(lines,probe=None,carry=True):
    f=tr.Trace(np.arange(256,dtype='uint64'),64,carry)
    f.paths(tr.decode(lines))
    return f.mapping(probe)


def reject(lines,reference,probe=None):
    try:
        got=trace(lines,probe)
    except ValueError:
        return
    check(not np.array_equal(got,reference),'mutation escaped canonical address check')


def run(root,nv):
    count=0
    for probe,_,both in flow.builds(root,nv):
        for style,lines in both.items():
            actual=trace(lines,probe)
            if probe is not None:
                # Each probe is a valid diagnostic and an invalid baseline.
                reject(lines,actual,None)
                reject(lines,actual,1-probe)
                count+=2
                continue
            if style=='row':
                reference=actual
            check(np.array_equal(actual,reference),'first group differs')
            check(np.array_equal(trace(lines,None,False),reference),'carry case differs')
            # Swap B columns and substitute a scale without changing the loop.
            swap=change(lines,49,'0x100','0x120')
            swap=change(swap,50,'0x120','0x100')
            cases=[swap,change(lines,71,'0x20','0x44'),
                   change(lines,75,'+0x4','+0x0'),change(lines,713,'0x800','0x804'),
                   change(lines,709,'R117','R118'),change(lines,616,'UR5','RZ'),
                   change(lines,216,'R3','R135'),change(lines,129,'R132','R136'),
                   change(lines,220,'0x10','0x8'),change(lines,112,'0xa70','0xa80')]
            # First group has multiple CTAs for the chosen block size.
            for bad in cases:
                reject(bad,reference)
                count+=1
            # The preceding chain-only test intentionally ignores addresses.
            import compile24 as cc
            chain=cc.chains(lines[216:608],16,'even')
            for bad in cases[:5]:
                check(cc.chains(bad[216:608],16,'even')==chain,'changed loop')
            invalid=dict(both)
            invalid[style]=cases[4]
            r=subprocess.run(['node',HERE/'reverse.cjs'],input=json.dumps(invalid).encode(),
                             capture_output=True,timeout=30)
            check(r.returncode==1 and b'reverse:' in r.stderr,'reverse duplication')
    check(count==28,'mutation count')
    print('Rejected',count,'route/control mutations or incorrect probe labels.')


if __name__=='__main__':
    check(sys.flags.isolated and sys.dont_write_bytecode and len(sys.argv)==3,
          'use python -I -B test_flow.py ROOT TOOLS')
    run(*[Path(p).resolve() for p in sys.argv[1:]])
