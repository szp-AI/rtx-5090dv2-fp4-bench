"""Arithmetic K780 transfer experiment. Only --device starts synthetic kernels.
The opt-in patch for the upstream build is generated separately. No mining or clock control here.
"""
from contextlib import ExitStack
from pathlib import Path
import ctypes as C
import os,random,tempfile,time,re
import numpy as np
import k780_issue as issue
import k780_tile25 as tile
from k780_issue import r,d,N,digest,check,guard

TAGS=('base','vector','p1','p2','p4','v1','v2','v4')
PILOT=(81131,261953,261983,261997)
HOLD=(262007,262019,262027,262049,262051,262079,262111,262121)
K=16384
OPS=N*160*256*K*2

DEFS=r'''
#ifndef K780_AP
#define K780_AP 0
#endif
#ifndef K780_VEC
#define K780_VEC 0
#endif
static_assert(K780_AP==0 || K780_AP==1 || K780_AP==2 || K780_AP==4);
static_assert(K780_VEC==0 || K780_VEC==1);
'''
VECTOR=r'''#if K780_VEC
    // 256 threads x (5 + 8) aligned 16 B copies. The baseline TMA path is preserved.
    #pragma unroll
    for(int z=0;z<13;++z){
      const unsigned off=16u*(tidv+256u*z);
      const uint8_t *from=z<5 ? p.basA+size_t(row/16)*2048+off :
                             p.basB+size_t((bn*BN)/16)*2048+(off-BASA);
      asm volatile("cp.async.cg.shared.global [%0], [%1], 16;"::"r"(sa(sm+off)),"l"(from):"memory");
    }
    asm volatile("cp.async.commit_group;":::"memory");
    asm volatile("cp.async.wait_group 0;":::"memory");
    __syncthreads();
#else
'''
INDEX=r'''#if K780_AP
    // Two pages of AP K32 pair lists. S>=8 and S%4==0 in the supported host contract.
    // Use subtraction, not a power-of-two mask, for the producer wrap.
    const unsigned pair_shared=sa(sm+OFF_BAR+16);
    auto stage_pairs = [&](int next,int page) {
      const int from=next>=S ? next-S : next;
      if(tidv<16u*K780_AP){
        asm volatile("cp.async.cg.shared.global [%0], [%1], 16;" ::
            "r"(pair_shared+page*(256*K780_AP)+16u*tidv),
            "l"(pbase+from*32+2*tidv) : "memory");
      }
      asm volatile("cp.async.commit_group;":::"memory");
    };
    stage_pairs(4,0);
#endif
'''
PAIR=r'''#if K780_AP
        if (pp == P0 && !(s & (K780_AP-1)))
          stage_pairs(s+4+K780_AP,((s/K780_AP)&1)^1);
        if (pp == PL) {
          const unsigned addr=pair_shared+256u*(s&(2*K780_AP-1))+8u*lane;
          asm volatile("ld.shared.v2.u32 {%0,%1}, [%2];" : "=r"(prL.x),"=r"(prL.y) : "r"(addr) : "memory");
        }
#else
'''
WAIT='#if K780_AP\n    asm volatile("cp.async.wait_group 0;":::"memory");\n#endif\n'


def patch(text):
    def change(a,b):
        nonlocal text
        check(text.count(a)==1,a)
        text=text.replace(a,b)
    anchor='namespace K780_NS {'
    text=text.replace(anchor,DEFS+anchor,1)
    change('constexpr int SHARED = OFF_BAR + 16;','constexpr int SHARED = OFF_BAR + 16 + 512*K780_AP;')
    change('__device__ Pair g_pairs[65536];','''#if K780_AP
__device__ __align__(16) Pair g_pairs[65536];
#else
__device__ Pair g_pairs[65536];
#endif''')
    a=text.index('    if (threadIdx.x == 0) issue(tile);')
    b=text.index('    const bool hasNonce',a)
    change(text[a:b],VECTOR+text[a:b]+'#endif\n'+INDEX)
    bar='    asm volatile("bar.sync 0;" ::: "memory");'
    change('prL = prNN;\n'+bar,'prL = prNN;\n'+WAIT+bar)
    pair='        if (pp == PL) prL = ldp((s + 4) & (S - 1));'
    change(pair,PAIR+pair+'\n#endif')
    old='      prNN = prL;\n  '+bar
    new='''      prNN = prL;
#if K780_AP
      if((s&(K780_AP-1))==K780_AP-1)
        asm volatile("cp.async.wait_group 0;":::"memory");
#endif
  '''+bar
    change(old,new)
    return text


def settings(name):
    return (int(name.startswith('v')),int(name[1]) if len(name)==2 else 0)


def code(src,name):
    v,ap=settings(name)
    q,nt,sh=d.render(src if name=='base' else patch(src),'upstream',None)
    if name!='base':q=f'#define K780_VEC {v}\n#define K780_AP {ap}\n'+q
    return q,nt,sh+512*ap


def build(lib,args,tmp):
    src=d.upstream(args.source)
    bins={}
    for tag in TAGS:
        cub,m=r.build_one(lib,*code(src,tag),no_cache=True)
        ops=issue.sass(args,cub,tmp)
        m['sites']={key:sum(bool(re.search(r'\b'+key+r'\b',s)) for s in ops)
                    for key in ('IMMA','LDGSTS','LDSM','LDS','STS','BAR','LDG','LDL','STL')}
        check(m['sites']['IMMA']==480 and m['smem']<=100352,'geometry')
        if tag!='base':check(m['sites']['LDGSTS']>0,'missing async copy')
        print(tag,m['regs'],m['smem'],m['stores'],m['loads'],m['sites']['LDGSTS'],flush=True)
        bins[tag]=cub,m
    return bins


def order(seed,tags):
    rng=random.Random(seed+26005)
    names=list(tags)
    for i in range(2):
        rng.shuffle(names)
        for j,seq in enumerate((names,names[::-1])):
            for key in seq:yield 2*i+j,key


def collect(args,bins):
    with ExitStack() as es:
        dev,meter,out=issue.enter(es,args)
        tile.device_free()
        loops={k:d.Loop(dev,es,*v) for k,v in bins.items()}
        check(all(x.blocks==N for x in loops.values()),'occupancy')
        out.update(images={k:v[1] for k,v in bins.items()},pilot=[],hold=[],refs=[],ops=OPS)
        def case(seed,ntiles,phase,tags,depth):
            guard()
            with ExitStack() as ss:
                data=d.Data(dev,ss,ntiles,K,seed,'greedy')
                check((data.p.pairs|data.p.a|data.p.b)%16==0,'alignment')
                verify=r.verify_guards(dev,ss,data)
                dev.call('cuCtxSynchronize')
                data.clear()
                loops['base'].run(data)
                expected=verify().copy()
                if seed==r.BASE and ntiles==N:check(digest(expected)==r.EXPECTED,'pinned CPU comparison')
                out['refs'].append([seed,ntiles,digest(expected)])
                for tag in tags:
                    data.clear()
                    loops[tag].run(data)
                    verify(expected)
                if phase=='edge':
                    data.p.tile0=11
                    data.p.tile1=ntiles-13
                    expect=expected.copy()
                    expect[:11]=0xa5a5a5a5
                    expect[-13:]=0xa5a5a5a5
                    for tag in tags:
                        data.clear()
                        loops[tag].run(data)
                        verify(expect)
                    dev.call('cuMemsetD8_v2',d.u64(data.p.ctrl),1,C.c_size_t(4))
                    dev.call('cuCtxSynchronize')
                    expect[:]=0xa5a5a5a5
                    for tag in tags:
                        data.clear()
                        loops[tag].run(data)
                        verify(expect)
                    print('Multi-tile, range and stop controls passed',flush=True)
                    return
                for j,(batch,tag) in enumerate(order(seed,tags)):
                    if j%4==0:guard()
                    data.clear()
                    t=time.perf_counter_ns()
                    ms=loops[tag].run(data,depth)
                    wall=time.perf_counter_ns()-t
                    met=meter.sample()
                    verify(expected)
                    out[phase].append(dict(seed=seed,batch=batch,key=tag,n=depth,tiles=ntiles,
                        ns=round(ms*1e6),wall=wall,meter=met))
                print(phase,seed,ntiles,met['limit'],met['C'],flush=True)
        case(261917,340,'edge',TAGS,0)
        for seed in PILOT:case(seed,N,'pilot',TAGS,80)
        times=lambda t:sum(q['ns'] for q in out['pilot'] if q['key']==t)
        out['chosen']=chosen=min(TAGS[1:],key=times)
        print('Fresh comparison',chosen,flush=True)
        for seed in HOLD:case(seed,340,'hold',('base',chosen),96)
        guard()
        tile.device_free()
        r.write_new(args.device,out)


if __name__=='__main__':
    args=r.parse(__doc__)
    with os.add_dll_directory(str(args.nvrtc.resolve().parent)),tempfile.TemporaryDirectory() as tmp:
        bins=build(issue.tools(args),args,tmp)
    if args.device:collect(args,bins)
