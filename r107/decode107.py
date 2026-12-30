"""Rebuild each synthetic deck from the packed FP4 operand bytes before any timing."""
from pathlib import Path
from types import SimpleNamespace
from time import perf_counter
from hashlib import sha256
import os,sys,ctypes as c,json,argparse
sys.path.insert(0,str(Path(__file__).resolve().parent))
from fresh107 import need,sha,enc,pin,validate_plan,pairs,L,N,old,R88,ROOT,HERE,frames,seal
import replay88 as r
DECODER='362f07a91724934e0bd10850dc8b3d1ed35eee729efb3f87a265739d4adbac2d'
ENCODER=old.PLANS[0]['native_binary']
def priority():
    if os.name=='nt':
        lib=c.WinDLL('kernel32')
        lib.GetCurrentProcess.restype=c.c_void_p
        need(lib.SetPriorityClass(c.c_void_p(lib.GetCurrentProcess()),0x4000)==1,'priority')
def reader(plan,host,lane,dec):
    validate_plan(plan)
    obj=r.Reader(SimpleNamespace(host=host,encoder_sha=ENCODER,lane=lane,decoder_sha=dec))
    table=c.create_string_buffer(obj.host.table_bytes())
    weights=r.weights(plan['seed'])
    need(obj.host.prepare(table,plan['nonce'],weights)==1,'tables')
    obj.tables=[table]
    return obj
def certify(a,plan,data,short):
    ctx=validate_plan(plan)
    tests=a.faults()
    need(tests==499,'fault paths')
    direct=[0,31,32,1055,1056,43039,L-1]
    for q in direct:
        a.setup(0,q);a.multiply();a.cross()
    if short:return dict(in_memory_only=True,faults=tests,direct=direct)
    record=sha256();count=0
    for first in range(0,L,N):
        block,inp=pairs(data,first)
        need(frames.batch(ctx,first//N,inp)==block[-32:],'index')
        raw=sha256();group=bytearray()
        for i,x,y in inp:
            a.setup(0,i)
            need(sha256(a.x).digest()==x,'wire')
            a.multiply()
            need(sha256(a.y).digest()==y,'wire dot')
            raw.update(a.y)
            group.extend(x+y);count+=1
        group.extend(raw.digest()+block[-32:])
        need(group==block,'full group')
        record.update(group)
        if count%4096==0 or count==L:print('CPU packed replay',count,L,flush=True)
    need(count==L and record.hexdigest()==sha(data),'whole deck')
    return dict(scope='synthetic_cpu_only',r88=R88,reader=sha(Path(__file__).read_bytes()),
        encoder=ENCODER,manifest=sha(data),context=ctx.hex(),
        faults=tests,direct=direct,shots=L,words=L*r.WORDS,terms=L*r.WORDS*128,
        groups=L//16,panels=L*r.M,mask_count_each=L*r.M*128*16//6,device=False)
def run():
    ap=argparse.ArgumentParser()
    ap.add_argument('folder',type=Path);ap.add_argument('host',type=Path);ap.add_argument('lane',type=Path)
    ap.add_argument('--decoder',default=DECODER)
    modes=ap.add_mutually_exclusive_group(required=True)
    modes.add_argument('--smoke',action='store_true');modes.add_argument('--write',type=Path);modes.add_argument('--verify',type=Path)
    a=ap.parse_args()
    priority()
    plan=json.loads((a.folder/'plan.json').read_bytes())
    data=None if a.smoke else (a.folder/'expected.bin').read_bytes()
    obj=reader(plan,a.host,a.lane,a.decoder)
    report=certify(obj,plan,data,a.smoke)
    if a.smoke:print(report);return
    if a.write:
        need(a.decoder==DECODER,'only publish the frozen decoder build')
        with a.write.open('xb') as f:f.write(enc(report)+b'\n')
    wanted=json.loads((a.write or a.verify).read_bytes())
    need(enc(wanted)==enc(report),'proof')
    print('Packed FP4, exact comparison',report['shots'],report['words'],report['manifest'])
if __name__=='__main__':run()
