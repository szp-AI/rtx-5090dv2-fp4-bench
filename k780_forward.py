"""Test the K780 isolated stage. Move independent column-7 MMAs across the CTA
barrier and shorten the lifetimes of forwarded operands. No mining or device settings.
"""
from k780_scope import (d, C, os, Path, check, digest, np, gzip, json, random, argparse,
                        ExitStack, build_one, validate, verify_guards, balanced)
import time

VARIANTS = {
    'upstream': ('upstream',0,''),
    'early2': ('upstream',2,''),
    'early5': ('upstream',5,''),
    'readB': ('upstream',0,'B'),
    'readB2': ('upstream',2,'B'),
    'readAB': ('upstream',0,'AB'),
    'readAB2': ('upstream',2,'AB'),
    'PL30': ('PL30',0,''),
    'early2_pl': ('PL30',2,''),
    'readB_pl': ('PL30',0,'B'),
    'readAB_pl': ('PL30',0,'AB'),
}


def render(src,name):
    base,early,move=VARIANTS[name]
    code,nt,sh=d.render(src,base,None)
    if name in ('upstream','PL30'):
        return code,nt,sh
    def sub(old,new):
        nonlocal code
        check(code.count(old)==1,'source mismatch '+old[:50])
        code=code.replace(old,new)
    # q0 and q3 supply the local A entries. q1 and q2 already store the B
    # registers in the order expected by LDS4. No barriers are removed.
    reloads=[]
    if 'A' in move:
        for j in ('0','MI - 1'):
            sub(''.join(f' af[O][{j}][{k}] = ov[{k}];' for k in range(4)),'')
        reloads.append('LDS4(nxt + aoff[0], af[O][0][0], af[O][0][1], af[O][0][2], af[O][0][3]);')
        pos=code.index('            if (k == MI - 1) PLDS4(nxq, nxt')
        end=code.index('else LDS4(nxt + aoff[k]',pos)
        sub(code[pos:end+5],'            ')
    if 'B' in move:
        for j in (0,2):
            sub(''.join(f' bf[{j+k//2}][{k%2}] = ov[{v}];' for k,v in enumerate([0,2,1,3])),'')
            reloads.append(f'LDS4(nxt + BO({j//2}), bf[{j}][0], bf[{j}][1], bf[{j+1}][0], bf[{j+1}][1]);')
    anchor='      // Deferred column 7 with the current A set; loads of the next stage.'
    if reloads:
        sub(anchor,anchor+'\n      if (doLoad) {\n        '+'\n        '.join(reloads)+'\n      }')
    if early:
        p=code.index('        if (FZ) hacc ^= uint32_t(acc[i][NJ - 1]')
        q=code.index('        if (doLoad) {',p)
        mma=code[p:q]
        sub(mma,'        if (i >= '+str(early)+') {\n'+mma+'        }\n')
        point='      prC = prN;'
        sub(point,'#pragma unroll\n      for (int i=0; i<'+str(early)+'; ++i) {\n'+mma+'      }\n'+point)
    return code,nt,sh


def build(path,dll):
    src=d.upstream(path)
    dll=dll.resolve(strict=True)
    os.environ['PATH']=str(dll.parent)+os.pathsep+os.environ['PATH']
    fixed=json.load(gzip.open(Path(__file__).with_name('k780_bridgeA.json.gz')))
    obj={}
    with os.add_dll_directory(str(dll.parent)):
        lib=C.CDLL(str(dll))
        for name in VARIANTS:
            cub,m=build_one(lib,*render(src,name))
            if name=='upstream':
                check(digest(cub)==fixed['profiles']['upstream']['module_input_sha256'],'baseline hash')
            obj[name]=cub,m
            print(name,m['regs'],m['stores'],m['loads'],m['text_bytes'],m['text_sha256'][:12],flush=True)
    return obj


def bench(obj,seed):
    info=d.gpu()
    out=dict(gpu=info['gpu'],driver=info['driver'],profiles={k:m for k,(_,m) in obj.items()},seed=seed)
    with ExitStack() as es:
        dev=d.Device(es)
        check(dev.nsm==170,'device')
        meter=d.Meter(es)
        out['idle']=d.wait_idle(meter,60)
        loops={k:d.Loop(dev,es,*entry) for k,entry in obj.items()}
        out['checks']=validate(dev,meter,loops)
        out['tests']=[]
        rng=random.Random(seed)
        def trial(data_seed,names,cycles,launches):
            with ExitStack() as sub:
                data=d.Data(dev,sub,1360,65536,data_seed,'greedy')
                verify=verify_guards(dev,sub,data)
                data.clear()
                loops['upstream'].run(data)
                expected=verify().copy()
                ref=digest(expected)
                if data_seed==81131:
                    fixed=json.load(gzip.open(Path(__file__).with_name('k780_bridgeA.json.gz')))
                    check(ref==fixed['trace'],'trace')
                for name in names:
                    data.clear()
                    loops[name].run(data)
                    verify(expected)
                    meter.sample()
                orders=sum([balanced(rng,names) for _ in range(cycles)],[])
                record=dict(data_seed=data_seed,names=names,reference=ref,ops=data.ops,rows=[])
                for i,order in enumerate(orders):
                    for name in order:
                        data.clear()
                        elapsed=loops[name].run(data,launches)
                        if i==0 or i==len(orders)-1:
                            verify(expected)
                        record['rows'].append(dict(name=name,rep=i,ms=elapsed,n=launches,**meter.sample()))
                out['tests'].append(record)
                elapsed={name:sum(r['ms'] for r in record['rows'] if r['name']==name) for name in names}
                rates={name:data.ops*launches*len(orders)/v/1e9 for name,v in elapsed.items()}
                print('K780',data_seed,{k:round(v,2) for k,v in rates.items()},flush=True)
                return rates
        # No holdout seed is used to choose the winner.
        screen=trial(81131,list(obj),1,2)
        win=max((n for n in obj if n not in ('upstream','PL30')),key=screen.get)
        out['winner']=win
        for data_seed in (151103,151121,151133,151141,151153,151157):
            trial(data_seed,['upstream','PL30',win],2,4)
        out['final']=meter.sample()
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('nvrtc',type=Path)
    p.add_argument('--device',type=Path)
    p.add_argument('--seed',type=int,default=195320)
    a=p.parse_args()
    obj=build(a.source,a.nvrtc)
    if not a.device:return
    check(not a.device.exists(),'new output required')
    r=bench(obj,a.seed)
    with a.device.open('xb') as f:
        f.write(gzip.compress(json.dumps(r,separators=(',',':'),allow_nan=False).encode(),mtime=0))
    print('STAGES DONE',flush=True)


if __name__=='__main__':main()
