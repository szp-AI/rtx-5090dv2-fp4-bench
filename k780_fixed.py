"""Image-bound K780 ablation. Only --device launches the isolated matrix kernels.
No device settings, miner controls, network, imported CUBINs or proof generation.
"""
from pathlib import Path
import os,ctypes as C,struct,hashlib,random,statistics as st,json,time,itertools,argparse
from contextlib import ExitStack
import numpy as np
import k780_device as d
from k780_device import check,save

SPLIT='M80N128_p4s2r1i0_two'
FULL='M160N256_p1s2r0i4'
def digest(b):return hashlib.sha256(b).hexdigest()

def executable(cub):
    """Hash the ELF .text.probe bytes in addition to the entire module image."""
    check(cub[:6]==b'\x7fELF\x02\x01','expected little endian ELF64')
    off,=struct.unpack_from('<Q',cub,40)
    size,num,index=struct.unpack_from('<HHH',cub,58)
    check(size>=64 and index<num and off+size*num<=len(cub),'section table')
    def section(j):
        p=off+size*j
        start,n=struct.unpack_from('<QQ',cub,p+24)
        return cub[start:start+n]
    table=section(index)
    text=[]
    for j in range(num):
        start,=struct.unpack_from('<I',cub,off+size*j)
        if table[start:].split(b'\0',1)[0]==b'.text.probe':text.append(section(j))
    check(len(text)==1 and len(text[0])>0,'probe section not unique')
    return digest(text[0]),len(text[0])

def build(src,dll,runs):
    os.environ['PATH']=str(dll.parent)+os.pathsep+os.environ.get('PATH','')
    specs=dict(d.configs(True,extended=True))
    names=['upstream','PL30','PL33','PL14','M160N128_p2s2r1i2','M80N128_p4s2r1i0']
    names+=[n for n in specs if n.startswith(('M160N256_p1s','direct'))]
    objects,observations={},[]
    with os.add_dll_directory(str(dll.parent)):
        lib=C.CDLL(str(dll))
        for name in names+[SPLIT]*runs:
            cub,info=d.compile_one(lib,src,name,specs[name],'-O1',no_cache=(name==SPLIT))
            txt,nb=executable(cub)
            info.update(text_sha256=txt,text_bytes=nb,profile=name)
            tag=name+'_'+txt[:12] if name==SPLIT else name
            observations.append([tag,info['compile_audit']])
            if tag in objects:
                check(objects[tag][1]['text_sha256']==txt,'tag collision')
                continue
            objects[tag]=(cub,info)
            print('compiled',tag,info['regs'],info['stores'],info['loads'],nb,flush=True)
    return objects,observations

def verify_guards(dev,es,data):
    # Extra allocation with sentinels. No supplied mining addresses or pooled inputs.
    guard=16384
    data.raw=d.memory(dev,es,data.buf.nbytes+2*guard)
    data.out=d.u64(data.raw.value+guard)
    data.p.ids=data.out.value
    dev.call('cuMemsetD8_v2',data.raw,0x6d,C.c_size_t(data.buf.nbytes+2*guard))
    def verify(expected=None):
        host=data.read()
        if expected is not None:check(np.array_equal(host,expected),'trace mismatch')
        else:check(np.array_equal(host[0,:,0,:],data.reference()),'reference mismatch')
        values=np.empty(guard,np.uint8)
        for p in [data.raw.value,data.out.value+data.buf.nbytes]:
            dev.call('cuMemcpyDtoH_v2',d.ptr(values.ctypes.data),d.u64(p),C.c_size_t(guard))
            check(np.all(values==0x6d),'sentinel changed')
        return host
    return verify

def series(loops,data,verify,meter,names,orders,launches):
    data.clear()
    loops['upstream'].run(data)
    expected=verify().copy()
    log=[]
    for rep,order in enumerate(orders):
        check(sorted(order)==sorted(names),'wrong order')
        for name in order:
            data.clear()
            ms=loops[name].run(data,launches)
            if rep==0 or rep==len(orders)-1: verify(expected)
            m=meter.sample()
            log.append([rep,name,ms,launches,m['clock'],m['C'],m['W'],m['reasons'],m['limit']])
    return dict(trace=digest(expected),ops=data.ops,rows=log)

def byrate(trial):
    rows=trial['rows']
    v=[]
    for n in set(x[1] for x in rows):
        rate=trial['ops']*sum(x[3] for x in rows if x[1]==n)/(1e9*sum(x[2] for x in rows if x[1]==n))
        v.append((round(rate,4),n))
    return sorted(v,reverse=True)

def balanced(rng,group):
    if len(group)<=3:
        orders=list(itertools.permutations(group))
    else:
        seq=list(group)
        rng.shuffle(seq)
        orders=[seq[i:]+seq[:i] for i in range(len(group))]
        orders+=list(map(lambda x:x[::-1],orders))
    rng.shuffle(orders)
    return orders

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('nvrtc',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--device',action='store_true')
    p.add_argument('--wait-idle',type=int,default=0)
    p.add_argument('--runs',type=int,default=48)
    a=p.parse_args()
    check(not a.output.exists() and not a.output.with_suffix('.partial').exists(),'fresh output required')
    check(1<=a.runs<=150 and 0<=a.wait_idle<=900,'argument range')
    dll=a.nvrtc.resolve(strict=True)
    objects,history=build(d.upstream(a.source),dll,a.runs)
    result=dict(upstream=d.base.UPSTREAM,nvrtc=digest(dll.read_bytes()),builds=history,
                profiles={n:v[1] for n,v in objects.items()},columns=['order','image','event_ms','launches','MHz','C','W','flags','limit_W'])
    save(a.output,result)
    if not a.device:return
    with ExitStack() as es:
        info=d.gpu()
        dev=d.Device(es)
        check(dev.nsm==170,'target-specific sample count')
        meter=d.Meter(es)
        print('preflight',meter.sample(),flush=True)
        result.update(gpu=info['gpu'],driver=info['driver'],SMs=dev.nsm)
        cub,stats=objects['upstream']
        # Negative control: no call to the driver may be reached with mismatched bytes.
        try:d.Loop(None,None,cub[:-1],stats)
        except ValueError as e:check(str(e)=='image changed before loading','negative control')
        else:raise RuntimeError('truncated image accepted')
        result['negative_control']=True
        loops={k:d.Loop(dev,es,c,s) for k,(c,s) in objects.items()}
        result['verify']=d.verify(dev,loops,meter)
        save(a.output,result)
        if not a.wait_idle:return
        rng=random.Random(9829)
        tests={}
        for seed in [74017,74023,74039,74047,74051,74059,74083]:
            data=d.Data(dev,es,1360,65536,seed,'greedy')
            tests[seed]=data,verify_guards(dev,es,data)
        result['idle']=d.wait_idle(meter,a.wait_idle)
        result['screen']={}
        names=list(loops)
        for seed in list(tests)[:2]:
            orders=balanced(rng,names)
            r=series(loops,*tests[seed],meter,names,orders,1)
            result['screen'][seed]=r
            print('screen',seed,byrate(r)[:6],flush=True)
            save(a.output,result)
        both=dict(rows=sum([x['rows'] for x in result['screen'].values()],[]),ops=data.ops)
        ranks=byrate(both)
        full=next(n for _,n in ranks if n.startswith(('direct','M160N256_p1s')))
        others=[n for _,n in ranks if n.startswith(SPLIT+'_')]
        groups=[['upstream','PL30','PL33'],list(dict.fromkeys(['upstream',FULL,full]))]
        if len(others)>1:groups.append(list(dict.fromkeys(['upstream',others[0],others[-1]])))
        result['groups']=groups
        result['holdout']=[]
        print('groups',groups,flush=True)
        for seed in list(tests)[2:]:
            for names in groups:
                orders=balanced(rng,names)*2
                r=series(loops,*tests[seed],meter,names,orders,3)
                result['holdout'].append(dict(seed=seed,**r))
                print(seed,byrate(r),flush=True)
        result['final']=meter.sample()
        save(a.output,result)
if __name__=='__main__':main()
