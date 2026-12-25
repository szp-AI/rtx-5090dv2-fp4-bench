"""Arithmetic-only K780 stage. Test live-range shortening and XOR dependencies.
No controller, no mining protocol, no waiting kernels. Compile-only unless --device is supplied.
"""
import ctypes as C
from contextlib import ExitStack
from pathlib import Path
import os, random, re, tempfile, time
import numpy as np
import k780_issue as issue
from k780_issue import d, r, check, digest, N, guard

K=16384
OPS=2*N*160*256*K
PILOT=(r.BASE,251591,251597,251609)
HOLD=tuple(range(261571,261583))
SHAPES=('base','split2','split4','split8','lead2','lead4','lead8','lead12','split4lead4',
        'stripe','turn1','turn2','turn3','reverse','endearly','split4endearly')


def variant(text,name):
    # All changes are inside the isolated matrix stage. Read all four lanes of each
    # old accumulator before its next write. Keep the deferred column across the barrier.
    if name=='base':return text
    if name=='stripe':
        change_src='uint32_t hacc = 0;'
        text=text.replace(change_src,'uint32_t h0=0,h1=0,h2=0,h3=0;')
        for col in ('j','NJ - 1'):
            old=next(l for l in text.splitlines() if f'if (FZ) hacc ^= uint32_t(acc[i][{col}]' in l)
            new='        if(FZ){ '+' '.join(f'h{k}^=uint32_t(acc[i][{col}][{k}]);' for k in range(4))+' }'
            text=text.replace(old,new)
        p='        trace[slot * NT + threadIdx.x] = stp < 16 ? hacc'
        return text.replace(p,'        const uint32_t hacc=h0^h1^h2^h3;\n'+p).replace('        hacc = 0;','        h0=h1=h2=h3=0;')
    main=next(l for l in text.splitlines() if 'if (FZ) hacc ^=' in l and '[j]' in l)
    end=next(l for l in text.splitlines() if 'if (FZ) hacc ^=' in l and '[NJ - 1]' in l)
    def change(src,dst):
        nonlocal text
        check(text.count(src)==1,src)
        text=text.replace(src,dst)
    if 'split' in name:
        q=int(name[5])
        change('uint32_t hacc = 0;',f'uint32_t partial[{q}] = {{}};')
        a=main.replace('hacc',f'partial[pp % {q}]')
        b=end.replace('hacc',f'partial[(35+i) % {q}]')
        change(main,a);change(end,b)
        main,end=a,b
        p='        trace[slot * NT + threadIdx.x] = stp < 16 ? hacc'
        change(p,'        const uint32_t hacc = '+' ^ '.join(f'partial[{j}]' for j in range(q))+';\n'+p)
        change('        hacc = 0;','        '+' '.join(f'partial[{j}]=0;' for j in range(q)))
    if 'lead' in name:
        lag=int(name.split('lead')[-1])
        def expr(pos):
            return main.replace('partial[pp',f'partial[{pos}').replace('[i][j]',f'[{pos%5}][{pos//5}]')
        lo='      for (int pp = 0; pp < (NJ - 1) * MI; ++pp) {'
        change('#pragma unroll\n'+lo,'\n'.join(expr(i) for i in range(lag))+'\n#pragma unroll\n'+lo)
        change(main,main.replace('if (FZ)',f'if (FZ && pp < {35-lag})').replace('[i][j]',f'[(pp+{lag})%5][(pp+{lag})/5]').replace('partial[pp','partial[(pp+'+str(lag)+')'))
    if name.endswith('endearly'):
        change(end,'')
        at='      prC = prN;'
        change(at,'#pragma unroll\n      for(int i=0;i<MI;++i){\n'+end+'\n      }\n'+at)
    if name.startswith('turn') or name=='reverse':
        row='4 - pp % MI' if name=='reverse' else f'(pp % MI + j * {name[-1]}) % MI'
        change('const int j = pp / MI, i = pp % MI;',f'const int j = pp / MI, i = {row};')
    return text


def build(lib,args,tmp):
    text,nt,smem=d.render(d.upstream(args.source),'upstream',None)
    bins={}
    for name in SHAPES:
        cub,m=r.build_one(lib,variant(text,name),nt,smem,no_cache=True)
        ops=issue.sass(args,cub,tmp)
        m['sites']={key:sum(bool(re.search(r'\b'+key+r'\b',s)) for s in ops)
                    for key in ('IMMA','LOP3','LDSM','LDS','STS','BAR','NOP')}
        m['selected']=(name=='base' or not (m['stores'] or m['loads'])) and not any(m['text_sha256']==z[1]['text_sha256'] for z in bins.values())
        check(m['sites']['IMMA']==480,(name,m['sites']))
        print(name,m['regs'],m['stores'],len(ops),m['sites']['LOP3'],m['selected'],m['text_sha256'][:10],flush=True)
        bins[name]=(cub,m)
    return bins


def schedule(seed,names):
    gen=random.Random(seed^242533)
    order=list(names)
    for i in range(2):
        gen.shuffle(order)
        for j,seq in enumerate((order,order[::-1])):
            for name in seq:yield 2*i+j,name


def collect(args,bins):
    with ExitStack() as es:
        dev,meter,out=issue.enter(es,args)
        loops={k:d.Loop(dev,es,*v) for k,v in bins.items() if v[1]['selected']}
        check('base' in loops and len(loops)>1 and all(v.blocks==N for v in loops.values()),'launch geometry')
        out.update(images={k:v[1] for k,v in bins.items()},refs={},pilot=[],hold=[],ops=OPS)
        def part(seed,names,n,where):
            guard()
            with ExitStack() as part_es:
                data=d.Data(dev,part_es,N,K,seed,'greedy')
                verify=r.verify_guards(dev,part_es,data)
                dev.call('cuCtxSynchronize')
                data.clear()
                loops['base'].run(data)
                target=verify().copy()
                out['refs'][seed]=digest(target)
                if seed==r.BASE:check(digest(target)==r.EXPECTED,'full pinned CPU output')
                for name in names:
                    data.clear()
                    loops[name].run(data)
                    verify(target)
                for j,(idx,name) in enumerate(schedule(seed,names)):
                    if j%5==0:guard()
                    data.clear()
                    t=time.perf_counter_ns()
                    ms=loops[name].run(data,n)
                    wall=time.perf_counter_ns()-t
                    met=meter.sample()
                    verify(target)
                    out[where].append(dict(seed=seed,key=name,batch=idx,n=n,ns=round(ms*1e6),wall=wall,meter=met))
                print(where,seed,met,flush=True)
        for seed in PILOT:part(seed,list(loops),96,'pilot')
        scores={name:sum(x['ns'] for x in out['pilot'] if x['key']==name) for name in loops}
        out['chosen']=chosen=min((name for name in loops if name!='base'),key=scores.get)
        print('Holdout',chosen,{k:round(scores['base']/v,4) for k,v in scores.items()},flush=True)
        for seed in HOLD:part(seed,['base',chosen],192,'hold')
        guard()
        r.write_new(args.device,out)


if __name__=='__main__':
    args=r.parse(__doc__)
    with os.add_dll_directory(str(args.nvrtc.resolve().parent)),tempfile.TemporaryDirectory() as tmp:
        bins=build(issue.tools(args),args,tmp)
    if args.device:collect(args,bins)
