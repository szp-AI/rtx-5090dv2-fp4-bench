"""CPU-only byte-domain audit. Optional pinned native host oracle. No GPU context."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
import subprocess
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[key]='1'
from prime26 import check,prime_structured,I,B,PAD
import numpy as np

HOST='dc976d13db1e333ba7ba6e00bd2673f94f360c93a80032ce00aca626dcc1207c'
PINS={'stream_device.py':'04257594687e98035e9efb0f2eea631e5694ebaae081fac65235b438004d5b25',
      'stream_protocol.py':'bb60b1f6ee5c6b8955e02e80b1dfa157ba25af164ebe75295c42ee00d6bbb006',
      'stream_run.py':'58f794673abf8a30a03be6a4e77efa496ae1bfe9db0077563f2a6fba514a01a9'}


def domain():
    # R40 K128 contains two signed nibbles. K64 expands each to a byte.
    nib=(1,2,9,10)
    wire={lo+16*hi for lo in nib for hi in nib}|{x*4 for x in nib}
    wire.update(17*x for x in (4,8,12,9,13,14))
    wire.add(127)
    # Include zero and both signs conservatively. The transform is bounded
    # by the sum of absolute weights, at most 128, followed by a fixed scale.
    result=set(b''.join(struct.pack('<f',x*16384) for x in range(-128,129)))
    possible=set(range(256))-wire-result-{0x96}
    other=json.loads(subprocess.check_output(['node',HERE/'domain26.cjs'],timeout=30))
    check(other==dict(wire=sorted(wire),result=sorted(result),possible_fill=sorted(possible)),
          'domain mismatch')
    check(0xa5 in possible and 0x96 in result,'fill choice')
    return wire,result,dict(wire_bytes=len(wire),result_bytes=len(result),safe_fills=len(possible),
          selected=0xa5,additional_bytes_written_per_shot=I+B,
          bytes_at_exactly_86080_shots=(I+B)*86080)


def transfer(dst,src,omit):
    if omit=='all':
        return
    if omit!='prefix':
        dst[:PAD].fill(0x96)
    if omit!='suffix':
        dst[-PAD:].fill(0x96)
    out=dst[PAD:-PAD]
    if omit is None or omit in ('prefix','suffix'):
        out[:]=src
    elif type(omit) is int:
        check(0<=omit<len(src),'byte offset')
        out[:omit]=src[:omit]
        out[omit+1:]=src[omit+1:]
    else:
        raise ValueError('unexpected fault')


def native(root,folder,wire,result):
    base=root/'validation-20261228'
    for name,digest in PINS.items():
        check(sha256((base/name).read_bytes()).hexdigest()==digest,'stream pin')
    sys.path.insert(0,str(base))
    import stream_device as sd
    sd.verify_sources(root/'r61',folder)
    check(sd.LEGACY['host.c']==HOST and (sd.I,sd.B,sd.PAD,sd.RING)==(I,B,PAD,6),'wire pin')
    sys.path.insert(0,str(folder))
    import engine
    check(Path(engine.__file__).resolve()==folder/'engine.py','native host module')
    e=engine.Engine(35722001,engine.weights(2032701))
    # Separate work buffers for the CPU decoder and the real Slot checks.
    src=engine.Slot()
    slot=sd.Slot(lambda n:np.empty(n,'u1'))
    def make(j):
        e.encode(j,src)
        e.emulate(src)
        e.reference(j,src)
        e.compare(src)
        x,y=src.data.view('u1'),src.test.view('u1')
        check(set(np.unique(x))<=wire and set(np.unique(y))<=result,'domain drift')
        return x.copy(),y.copy()
    old,old_y=make(0)
    new,new_y=make(sd.RING)
    check(not np.array_equal(old,new) and not np.array_equal(old_y,new_y),'distinct shots')
    def same(a,b):
        pos=int(np.argmax(a==b))
        check(a[pos]==b[pos],'no common byte')
        return pos
    unchanged=[same(old,new),same(old_y,new_y)]
    cases=[('complete',None,None)]
    for which in (0,1):
        for key,op in [('all','all'),('prefix','prefix'),('suffix','suffix'),
                       ('one_equal_byte',unchanged[which])]:
            cases.append((('echo' if which==0 else 'output')+'_'+key,
                          op if which==0 else None,op if which else None))
    outcomes={}
    for kind in ('guards','full'):
        rows={}
        for name,left,right in cases:
            # A completed earlier use of this slot. The current oracle is
            # intentionally unavailable to the preparation step.
            slot.data[:]=old
            slot.echo[:]=old
            slot.test.view('u1')[:]=old_y
            slot.ref.view('u1')[:]=old_y
            slot.echo_all[:PAD].fill(0x96)
            slot.echo_all[-PAD:].fill(0x96)
            slot.result_all[:PAD].fill(0x96)
            slot.result_all[-PAD:].fill(0x96)
            slot.check()
            e.compare(slot)
            if kind=='guards':
                slot.poison()
            else:
                prime_structured(slot)
            e.encode(sd.RING,slot)
            check(np.array_equal(new,slot.data),'re-encode')
            transfer(slot.echo_all,new,left)
            transfer(slot.result_all,new_y,right)
            e.reference(sd.RING,slot)
            check(np.array_equal(new_y,slot.ref.view('u1')),'new oracle')
            status='accepted'
            try:
                slot.check()
                e.compare(slot)
            except ValueError as exc:
                status=str(exc)
            if name=='complete' or (kind=='guards' and name.endswith('one_equal_byte')):
                expected='accepted'
            elif name.endswith('one_equal_byte'):
                expected='GPU input readback' if left is not None else 'compare'
            else:
                expected='input/output boundary'
            check(status==expected,'unexpected omission status')
            rows[name]=status
        outcomes[kind]=rows
    return dict(model='offline CPU decoder and Slot checks',ring=sd.RING,
                distinct_ids=[0,sd.RING],outcomes=outcomes)


def run(root,source,folder=None):
    check(sha256((source/'host.c').read_bytes()).hexdigest()==HOST,'R40 host source')
    wire,result,summary=domain()
    record=native(root,folder,wire,result) if folder else None
    return dict(device_run=False,qualification=None,domain=summary,native=record)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('r40',type=Path)
    cli.add_argument('--native',type=Path)
    cli.add_argument('--check',type=Path)
    a=cli.parse_args()
    check(sys.flags.isolated and sys.dont_write_bytecode,'use python -I -B')
    data=run(a.root.resolve(),a.r40.resolve(),a.native.resolve() if a.native else None)
    if a.check:
        expected=json.loads(a.check.read_bytes())
        if not a.native:
            expected['native']=None
        check(data==expected,'unexpected result')
        print('Matched byte sets and native CPU cases.' if a.native else 'Matched byte sets only.')
    else:
        print(json.dumps(data,indent=2))
