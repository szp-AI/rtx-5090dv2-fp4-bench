"""Foreground preparation and a single manually started comparison. Never controls another application."""
from pathlib import Path
from contextlib import ExitStack
import os,sys,argparse,ctypes
sys.path.insert(0,str(Path(__file__).resolve().parent))
from parents131 import need,enc,check,large,split,a,b,fresh
from inputs131 import preflight
import review131 as r
def state():return (check(),r.sources())
def new(dest):
    need(not dest.is_symlink() and not dest.exists() and dest.parent.is_dir(),'fresh destination')
    return dest.resolve()
def compare(d,e,base,alternate,binding,before):
    normal={};extra={};done={};active=[]
    base.mkdir()
    while (k:=r.check_next(active,done)) is not None:
        if type(k) is int:
            z=large.run(d,k,base,binding,normal)
            need(b.paired.gate(*normal[k],large.r.unpack)==z['board'],'joint name counts')
        else:
            if k=='basis':alternate.mkdir()
            z=split.run(e,k,alternate,binding,extra)
        done[k]=z;active.append(k)
    need(state()==before,'source drift')
    predicted=r.summary(active,done,{**normal,**extra})
    actual=r.post(base,alternate,binding,d['scope'])
    need(enc(predicted)==enc(actual) and state()==before,'postflight drift')
    large.write(base/'window131.json',enc(actual)+b'\n')
    print('DONE',active,'PROMOTION',actual['selected_stage'],flush=True)
def cli():
    ap=argparse.ArgumentParser(description=__doc__)
    for k in ('compiler','reference','cupti','range_file'):ap.add_argument(k,type=Path)
    z=ap.add_mutually_exclusive_group(required=True)
    z.add_argument('--prepare',action='store_true')
    z.add_argument('--device',nargs=2,type=Path,metavar=('STANDARD','SPLIT'))
    ap.add_argument('--binding',type=Path)
    args=ap.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode and os.name=='nt' and ctypes.sizeof(ctypes.c_void_p)==8,
         'isolated Windows x64')
    if args.device:
        need(sys.stdin.isatty() and args.binding,'foreground and local binding')
        base,alternate=map(new,args.device)
        need(base!=alternate,'separate destinations')
        fresh()
    before=state()
    with ExitStack() as stack:
        d,e=preflight(args,stack)
        if args.binding:
            scope=a.bind117.Scope(args.binding)
            scope.final()
            d['scope']=e['scope']=scope
        need(state()==before,'preflight drift')
        if args.prepare:
            print('CPU preparation complete. No measurement.',flush=True)
            return
        print('READY. Only after normal pause and idle checks, enter GO. Any other input exits.',flush=True)
        if input()!='GO':return
        fresh()
        need(state()==before and list(map(new,args.device))==[base,alternate],'preconditions')
        scope.final()
        compare(d,e,base,alternate,args.binding,before)
if __name__=='__main__':cli()
