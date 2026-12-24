"""CUPTI 13.3.35 host-only metric planning. No cuInit, GPU profiling or kernel launches.
The generic, unfiltered GB202 catalog cannot establish per-SKU counter access.
"""
from k780_capabilities import (U,P,c,base,Host,HostClose,Add,Config,ConfigSize,
    params,argparse,Path,json,hashlib,os)


class Passes(c.Structure):
    _fields_=base+[('length',U),('buffer',P),('passes',U)]


def schedule(lib,mode,metrics):
    def call(target,q):
        code=getattr(lib,'cuptiProfilerHost'+target)(c.byref(q))
        if code:raise RuntimeError(target+' failed with '+str(code))
    h=params(Host)
    h.chip=b'GB202'
    h.kind=mode
    call('Initialize',h)
    try:
        a=params(Add)
        a.obj=h.obj
        a.count=len(metrics)
        a.names=(c.c_char_p*len(metrics))(*(n.encode('ascii') for n in metrics))
        call('ConfigAddMetrics',a)
        z=params(ConfigSize)
        z.obj=h.obj
        call('GetConfigImageSize',z)
        if not 0<z.length<16*1024*1024:raise ValueError('config buffer')
        cfg=params(Config)
        cfg.obj=h.obj
        cfg.length=z.length
        raw=c.create_string_buffer(z.length)
        cfg.buffer=c.cast(raw,P)
        call('GetConfigImage',cfg)
        p=params(Passes)
        p.length=z.length
        p.buffer=cfg.buffer
        call('GetNumOfPasses',p)
        return dict(metrics=metrics,passes=p.passes,config_bytes=z.length)
    finally:
        x=params(HostClose)
        x.obj=h.obj
        call('Deinitialize',x)


def plan(dll):
    cap=json.loads(Path(__file__).with_name('k780_cap_host.json').read_bytes())
    if hashlib.sha256(dll.read_bytes()).hexdigest()!=cap['dll_sha256']:raise ValueError('DLL version mismatch')
    out=dict(chip='GB202',filtered=False,dll_sha256=cap['dll_sha256'],schedules={})
    with os.add_dll_directory(str(dll.parent)):
        lib=c.WinDLL(str(dll))
        for kind,api in enumerate(('range','pm_sampling')):
            pool=cap['unfiltered_host_catalog'][api]['candidate_config_bytes']
            names=[k for k,v in pool.items() if isinstance(v,int) and v>0]
            common=['sm__cycles_elapsed.sum','sm__cycles_active.sum']
            groups={
                'tensor':common+['sm__pipe_tensor_cycles_active.sum','sm__inst_executed_pipe_tensor.sum'],
                'issue':common+['sm__issue_active.sum','smsp__warps_eligible.sum','smsp__warps_active.sum'],
                'shared':common+['l1tex__data_bank_conflicts_pipe_lsu_mem_shared_op_ld.sum'],
                'all':names}
            if kind==0:
                groups['precision']=common+['sm__ops_path_tensor_src_int8.sum',
                                      'sm__ops_path_tensor_src_fp4_dst_fp32_sparsity_on.sum']
                groups['joint']=groups['issue']+['sm__pipe_tensor_cycles_active.sum',groups['shared'][-1]]
            else:
                keep=groups['shared']+['sm__pipe_tensor_subpipe_imma_cycles_active_realtime.sum']
                groups['pm_tensor']=keep+['sm__pipe_tensor_cycles_active.sum']
                groups['pm_total']=keep+['sm__inst_executed_pipe_tensor.sum']
                groups['pm_eligible']=keep+['smsp__warps_eligible.sum']
                groups['pm_issue']=keep+['sm__issue_active.sum','sm__inst_issued.sum']
                groups['pm_resident']=keep+['smsp__warps_active.sum']
            plans=out['schedules'][api]={}
            for name,items in groups.items():
                if not set(items)<=set(names):raise ValueError('unknown metric')
                plans[name]=schedule(lib,kind,items)
                print(api,name,len(items),plans[name]['passes'])
    return out


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('dll',type=Path)
    p.add_argument('output',type=Path)
    a=p.parse_args()
    report=plan(a.dll.resolve(strict=True))
    with a.output.open('x',encoding='ascii',newline='\n') as f:f.write(json.dumps(report,indent=2)+'\n')
