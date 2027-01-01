"""Build a verifier for sm_120a offline, return the cubin and its static checks."""
from pathlib import Path
import ctypes as c,os,tempfile,re,sys,json,subprocess,argparse
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parent))
from model127 import need,sha,enc,ROOT,HERE,policy
def build(folder):
    import screen60
    folder=folder.resolve(strict=True)
    need(screen60.base==ROOT/'r60','builder')
    compile_only=screen60.setup(folder)
    src=(HERE/'verify127.cu').read_bytes().decode('ascii')
    meta={}
    old=os.environ.get('PATH','')
    try:
        os.environ['PATH']=str(folder)+os.pathsep+old
        with os.add_dll_directory(str(folder)):
            lib=c.CDLL(str(folder/'nvrtc64_130_0.dll'),winmode=0x100|0x400|0x800)
            code,log=compile_only(lib,src,'-O3',record=meta)
    finally:os.environ['PATH']=old
    def num(k):return int(re.search(r'(\d+) '+k,log)[1])
    reg=num('registers')
    need(not any(num('bytes '+k) for k in ('stack frame','spill stores','spill loads')),'spill')
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'verify127.cubin'
        path.write_bytes(code)
        asm=subprocess.check_output([str(folder/'cuobjdump.exe'),'--dump-sass',str(path)],timeout=30).decode('ascii')
    instr=[s.strip() for s in re.findall(r'/\*[\da-fA-F]+\*/\s+([^;/]+);',asm)]
    ops=Counter(re.sub(r'^@!?P[0-9]+\s+','',s).split()[0] for s in instr if 'LDG.' in s or 'STG.' in s or 'BAR.' in s)
    need(re.findall(r'Function\s*:\s*(\S+)',asm)==['verify127'],'entry')
    need(len(instr)>50 and not re.search(r'\b(?:[A-Z]*MMA|LDL|STL)\.',asm),'unscored verifier')
    need(any('STG.' in x for x in instr) and any('BAR.' in x for x in instr),'vote')
    contract=policy()
    need(meta['unit_sha256']==contract['code'] and meta['cubin_sha256']==sha(code),'identity')
    return dict(plan=contract,compiler=meta,reg=reg,stack=0,spill=0,static_ops=dict(ops),instructions=len(instr),
                assembly=sha(('\n'.join(instr)).encode('ascii'))),code
def checked(folder):
    record,code=build(folder)
    need(enc(record)+b'\n'==(HERE/'image127.json').read_bytes(),'offline image')
    return code
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('compiler',type=Path)
    p.add_argument('--emit',action='store_true')
    a=p.parse_args()
    if a.emit:
        v,b=build(a.compiler)
        with (HERE/'image127.json').open('xb') as w:w.write(enc(v)+b'\n')
        print('offline',v['reg'],v['instructions'],v['static_ops'],len(b))
    else:print('repeated',sha(checked(a.compiler)))
