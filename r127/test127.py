"""Negative tests and a recorder for CUDA argument lists. No CUDA calls."""
from pathlib import Path
from contextlib import ExitStack
import sys,ctypes as c,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import model127 as m,submit127 as w
from submit127 import U,P,J,need,arrange
SOURCE=(0x10000000,0x20000000)
OUT,CA,TG=0x30000000,0x40000000,0x50000000
def parameters():
    rows=[]
    for n,r in m.taps.ARGS:
        a=[U(SOURCE[0]),U(SOURCE[1]),U(OUT+m.PAD),J(n),J(r)]
        rows.append((a,w.args(a)))
    return rows
def mocks(code):
    need(type(code) is bytes and m.sha(code)==json.loads((m.HERE/'image127.json').read_bytes())['compiler']['cubin_sha256'],'verified cubin')
    return record(code)
def record(code=None):
    log=[]
    expect=None
    def call(name,*args):
        log.append(name)
        if name in ('cuModuleLoadData','cuModuleGetFunction','cuFuncGetAttribute','cuOccupancyMaxActiveBlocksPerMultiprocessor'):
            args[0]._obj.value={'cuModuleLoadData':10,'cuModuleGetFunction':11,'cuFuncGetAttribute':40,
                               'cuOccupancyMaxActiveBlocksPerMultiprocessor':4}[name]
        elif name=='cuLaunchKernel':
            f,g,yi,zi,b,y,z,s,stream,ptr,extra=args
            need(y==z==yi==zi==1 and s==0 and stream.value==12 and extra is None,'launch')
            verify=f.value==11
            values=tuple((U if i<3 else J).from_address(addr).value for i,addr in enumerate(ptr))
            seen.append((f.value,g,b,values))
            need(verify==(len(seen)%2==0),'call order')
        elif name=='cuMemsetD8Async':
            fill.append((args[0].value,args[1],args[2].value,args[3].value))
        elif name=='cuMemcpyDtoH_v2':
            dst,src,count=args
            need(src.value==TG and count.value==len(expect) and c.string_at(dst,count.value)==bytes(count.value),'host prefill')
            c.memmove(dst,expect,count.value)
        else:need(name in ('cuStreamSynchronize','cuModuleUnload'),'function')
    def alloc(n):
        return {m.CACHE+2*m.PAD:U(CA),m.TAGS+2*m.PAD:U(TG)}[n]
    class Recording(w.Tape):
        pass
    with ExitStack() as es:
        if code is None:
            obj=Recording.__new__(Recording)
            obj.cu=call;obj.stream=P(12);obj.out=OUT;obj.next=0;obj.pending=None;obj.fn=P(11)
            obj.cache=U(CA);obj.tags=U(TG);obj.host=(c.c_ubyte*(m.TAGS+2*m.PAD))()
        else:
            obj=Recording(es,call,alloc,P(12),code,U(OUT))
        reject(obj.finish)
        for job in range(32):
            seen=[];fill=[]
            g=(150,105)[job%2]
            av=parameters()
            invoke=lambda:obj.submit(job,g,P(13),SOURCE,av)
            invoke()
            reject(invoke)
            need(fill==[(CA,255-g,m.CACHE+2*m.PAD,12),(TG,g,m.TAGS+2*m.PAD,12),(TG+m.PAD,0,m.TAGS,12)],'device prefill')
            baseline=[]
            for j,(n,r) in enumerate(m.taps.ARGS):
                baseline.append((13,510,128,(*SOURCE,OUT+16384,n,r)))
                baseline.append((11,1020,256,(OUT,CA,TG+16384,job,j,0x01010101*g)))
            need(seen==baseline,'actual fields')
            pad=bytes([g])*m.PAD
            expect=pad+m.expected(job)+pad
            need(obj.finish()==m.sha(expect),'record')
            reject(invoke)
        seen=[];fill=[]
        obj.submit(32,150,P(13),SOURCE,parameters())
        # Stale job 30 with the correct guard.
        pad=bytes([150])*m.PAD
        expect=pad+m.expected(30)+pad
        reject(obj.finish);reject(lambda:obj.submit(33,105,P(13),SOURCE,parameters()))
    need(log.count('cuLaunchKernel')==2046 and log.count('cuMemcpyDtoH_v2')==33,'recorder totals')
    return len(log)
failures=0
def reject(f):
    global failures
    try:f()
    except ValueError:failures+=1;return
    raise AssertionError('accepted mutation')
def review():
    q=json.loads((m.HERE/'image127.json').read_bytes())
    need(m.enc(q['plan'])==m.enc(m.policy()) and q['reg']==40 and q['stack']==q['spill']==0,'metadata')
    r=json.loads((m.HERE/'replay127.json').read_bytes())
    need(r['body_words']==m.N*31*8 and r['tickets']==m.WIDTH*31*8 and r['model']==q['plan']['code'] and
         r['source']==m.sha((m.HERE/'test127.cpp').read_bytes()),'replay')
    av=parameters()
    def test(job=0,guard=150,out=OUT,cache=CA,tags=TG,src=SOURCE,argv=av):arrange(job,guard,out,cache,tags,src,argv)
    for f in (lambda:test(job=-1),lambda:test(job=2**21),lambda:test(job=True),lambda:test(guard=0),
              lambda:test(out=OUT+1),lambda:test(cache=OUT+1024),lambda:test(cache=TG+4096),lambda:test(tags=CA),
              lambda:test(src=(CA,SOURCE[1])),lambda:test(src=(SOURCE[0],SOURCE[0])),lambda:test(argv=av[:-1])):
        reject(f)
    for j in range(m.STAGES):
        for k in range(5):
            obj=av[j][0][k]
            old=obj.value;obj.value^=1;reject(test);obj.value=old
            pp=av[j][1];saved=pp[k];pp[k]=c.addressof(obj)+1;reject(test);pp[k]=saved
    test()
    for job in (0,1,127,128,16383,16384,2097151):
        g=150;pad=bytes([g])*m.PAD
        raw=bytearray(pad+m.expected(job)+pad)
        m.check_tickets(job,g,raw)
        reject(lambda:m.check_tickets(job^1,g,raw))
        reject(lambda:m.check_tickets(job,g,raw[:-1]))
        reject(lambda:m.check_tickets(job,105,raw))
        for j in (0,1,15,30):
            for b in (0,127,128,1019):
                pos=m.PAD+8*(1020*j+b)
                need(raw[pos:pos+8]==m.ticket(job,j,b),'index')
                for i in range(pos,pos+8):
                    x=raw[i];raw[i]=0;reject(lambda:m.check_tickets(job,g,raw));raw[i]=x
        for i in (0,m.PAD-1,-m.PAD,-1):
            raw[i]^=1;reject(lambda:m.check_tickets(job,g,raw));raw[i]^=1
    print('CPU negatives and launch record',record(),failures)
if __name__=='__main__':review()
