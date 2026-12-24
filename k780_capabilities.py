"""Check CUPTI support and availability on Windows, no profiling sessions or kernels.
Use a trusted NVIDIA x64 CUPTI 13.2/13.3 DLL. Run once per process/version.
"""
import argparse, ctypes as c, hashlib, json, os, subprocess
from pathlib import Path

U,P,I=c.c_size_t,c.c_void_p,c.c_int
base=[('size',U),('priv',P)]
fields='isSupported architecture sli vGpu confidentialCompute cmp wsl api sku'.split()
levels=['unknown','unsupported','disabled','supported','limited_support']
apis=['range','pc_sampling','sass_metrics','pm_sampling']


class Init(c.Structure):
    _fields_=base


class Support(c.Structure):
    _fields_=base+[('dev',I)]+[(k,I) for k in fields]


class Range(c.Structure):
    _fields_=base+[('ctx',P),('length',U),('buf',P),('allow_device',c.c_ubyte)]


class Pm(c.Structure):
    _fields_=base+[('index',U),('length',U),('buf',P)]


def params(kind):
    p=kind()
    key,typ=kind._fields_[-1]
    p.size=getattr(kind,key).offset+c.sizeof(typ)
    return p


class Chip(c.Structure):
    _fields_=base+[('index',U),('chip',c.c_char_p)]


class Host(c.Structure):
    _fields_=base+[('kind',I),('chip',c.c_char_p),('image',P),('obj',P),('singlepass',c.c_char_p)]


class HostClose(c.Structure):
    _fields_=base+[('obj',P)]


class Metrics(c.Structure):
    _fields_=base+[('obj',P),('kind',I),('names',c.POINTER(c.c_char_p)),('count',U)]


class Add(c.Structure):
    _fields_=base+[('obj',P),('names',c.POINTER(c.c_char_p)),('count',U)]


class ConfigSize(c.Structure):
    _fields_=base+[('obj',P),('length',U)]


class Config(c.Structure):
    _fields_=base+[('obj',P),('length',U),('buffer',P)]


def try_metric(status,chip,kind,buf,metric):
    # Only construct a configuration in host memory. Never apply it.
    h=params(Host)
    h.chip=chip
    h.kind=kind
    if buf is not None:h.image=c.cast(buf,P)
    rc=status('cuptiProfilerHostInitialize',h)
    if rc['code']:return rc['detail']
    try:
        a=params(Add)
        a.obj=h.obj
        a.count=1
        a.names=(c.c_char_p*1)(metric.encode('ascii'))
        rc=status('cuptiProfilerHostConfigAddMetrics',a)
        if rc['code']:return rc['detail']
        z=params(ConfigSize)
        z.obj=h.obj
        rc=status('cuptiProfilerHostGetConfigImageSize',z)
        if rc['code']:return rc['detail']
        if not 0<z.length<16*1024*1024:return 'invalid config size'
        cfg=params(Config)
        cfg.obj=h.obj
        cfg.length=z.length
        raw=c.create_string_buffer(z.length)
        cfg.buffer=c.cast(raw,P)
        rc=status('cuptiProfilerHostGetConfigImage',cfg)
        return rc['detail'] if rc['code'] else z.length
    finally:
        x=params(HostClose)
        x.obj=h.obj
        status('cuptiProfilerHostDeinitialize',x)


def catalog(status,chip,kind,buf):
    h=params(Host)
    h.chip=chip
    h.kind=kind
    if buf is not None:h.image=c.cast(buf,P)
    entry=status('cuptiProfilerHostInitialize',h)
    if entry['code']:return entry
    try:
        m=params(Metrics)
        m.obj=h.obj
        entry['list']=status('cuptiProfilerHostGetBaseMetrics',m)
        if not entry['list']['code']:
            names=sorted(m.names[j].decode('ascii') for j in range(m.count))
            entry['count']=len(names)
            entry['candidate_names']=[n for n in names if n.startswith(('sm__','smsp__','gpu__','dram__','l1tex__'))
                and any(w in n for w in ('tensor','cycles_elapsed','cycles_active','warps_eligible',
                    'inst_issued','warps_active','issue_active','long_scoreboard','short_scoreboard',
                    'math_pipe_throttle','barrier','bank_conflicts','dram__bytes','gpu__time_duration'))]
    finally:
        x=params(HostClose)
        x.obj=h.obj
        entry['close']=status('cuptiProfilerHostDeinitialize',x)
    wanted=['sm__cycles_active','sm__cycles_elapsed','sm__inst_executed_pipe_tensor',
            'sm__pipe_tensor_cycles_active','sm__pipe_tensor_subpipe_imma_cycles_active',
            'sm__pipe_tensor_subpipe_imma_cycles_active_realtime','sm__ops_path_tensor_src_int8',
            'sm__ops_path_tensor_src_fp4_dst_fp32_sparsity_on','sm__issue_active',
            'smsp__warps_eligible','smsp__warps_active','sm__inst_issued',
            'l1tex__data_bank_conflicts_pipe_lsu_mem_shared_op_ld','dram__bytes_read']
    entry['candidate_config_bytes']={k+'.sum':try_metric(status,chip,kind,buf,k+'.sum')
        for k in wanted if k in entry.get('candidate_names',[])}
    return entry


def query(path,check_availability,with_catalog=False):
    if with_catalog:
        expected={
            'cupti64_2026.2.0.dll':'b9801f0da0c72d794c73468cfa7faa567b1c3ff6d64359b050d0bea3d45cad46',
            'nvperf_host.dll':'a4bc193c57361dd7efc5249c87f04c21bfec095903c50b2ac5a4e25fa60d1fea',
            'nvperf_target.dll':'795c9594835abf39f0930fa03b3ce04428e32df6a757c68401c8b075da44e610',
            'pcsamplingutil.dll':'a387aba4be91d8f12c6f712b5a10b8a68110a5c6fbb6f41c925b1eab09ebc2c3',
            'checkpoint.dll':'aea4aad74a06031d4a1c87bb7e9c08e522d1d5a45b592f369dd85328ee8fd2b0'}
        actual={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in path.parent.glob('*.dll')}
        if path.name!='cupti64_2026.2.0.dll' or actual!=expected:
            raise RuntimeError('catalog requires unmodified 13.3.35 DLL set')
    sys=Path(os.environ['SystemRoot'])/'System32'
    desc=subprocess.check_output([str(sys/'nvidia-smi.exe'),
         '--query-gpu=name,pci.device_id,driver_version,driver_model.current,power.limit',
         '--format=csv,noheader,nounits'],text=True,timeout=8).strip().splitlines()
    if len(desc)!=1 or c.sizeof(P)!=8:raise RuntimeError('one physical GPU, Windows x64')
    driver=c.WinDLL(str(sys/'nvcuda.dll'))
    def cu(fn,*args):
        status=getattr(driver,fn)(*args)
        if status:raise RuntimeError((fn,status))
    cu('cuInit',0)
    device=I()
    cu('cuDeviceGet',c.byref(device),0)
    out={'target':desc[0],'dll':path.name,'dll_sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
    with os.add_dll_directory(str(path.parent)):
        lib=c.WinDLL(str(path))
        def status(api,p):
            code=getattr(lib,api)(c.byref(p))
            msg=c.c_char_p()
            lib.cuptiGetResultString(code,c.byref(msg))
            return dict(code=code,detail=(msg.value or b'').decode(errors='replace'))
        version=c.c_uint()
        if lib.cuptiGetVersion(c.byref(version)):raise RuntimeError('CUPTI version')
        out['api_version']=version.value
        if with_catalog and version.value!=130300:raise RuntimeError('catalog requires CUPTI 13.3')
        out['init']=status('cuptiProfilerInitialize',params(Init))
        if out['init']['code']:return out
        try:
            out['support']={}
            for i,name in enumerate(apis):
                q=params(Support)
                q.dev=device.value
                q.api=i
                item=status('cuptiProfilerDeviceSupported',q)
                if item['code']==0:
                    item.update({k:levels[getattr(q,k)] for k in fields if k!='api'})
                out['support'][name]=item
            if with_catalog:
                chip=params(Chip)
                resp=status('cuptiDeviceGetChipName',chip)
                if resp['code']:raise RuntimeError(resp)
                out['chip']=chip.chip.decode('ascii')
                out['unfiltered_host_catalog']={name:catalog(status,chip.chip,k,None)
                    for k,name in enumerate(['range','pm_sampling'])}
            if check_availability:
                ctx=P()
                cu('cuDevicePrimaryCtxRetain',c.byref(ctx),device)
                try:
                    cu('cuCtxSetCurrent',ctx)
                    out['availability']={}
                    for name,kind,fn in [('range',Range,'cuptiProfilerGetCounterAvailability'),
                                         ('pm_sampling',Pm,'cuptiPmSamplingGetCounterAvailability')]:
                        if out['support'][name].get('isSupported')!='supported':continue
                        q=params(kind)
                        if kind is Range:q.ctx=ctx
                        entry=status(fn,q)
                        entry['size']=q.length
                        if entry['code']==0 and 0<q.length<16*1024*1024:
                            b=c.create_string_buffer(q.length)
                            q.buf=c.cast(b,P)
                            entry['read']=status(fn,q)
                            if entry['read']['code']==0:
                                entry['bytes']=q.length
                                if with_catalog:
                                    entry['filtered_host_catalog']=catalog(status,chip.chip,int(kind is Pm),b)
                        out['availability'][name]=entry
                finally:
                    cu('cuCtxSetCurrent',P())
                    cu('cuDevicePrimaryCtxRelease_v2',device)
        finally:out['deinit']=status('cuptiProfilerDeInitialize',params(Init))
    return out


if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('dll',type=Path)
    a.add_argument('output',type=Path)
    a.add_argument('--availability',action='store_true',help='also query availability in a private CUDA context')
    a.add_argument('--catalog',action='store_true',help='list host base metric candidates with CUDA 13.3')
    p=a.parse_args()
    if p.output.exists():raise FileExistsError(p.output)
    r=query(p.dll.resolve(strict=True),p.availability,p.catalog)
    with p.output.open('x',encoding='ascii',newline='\n') as f:
        f.write(json.dumps(r,indent=2)+'\n')
    print(r['dll'],r['init'],[(k,v.get('isSupported'),v.get('sku'),v['code']) for k,v in r.get('support',{}).items()])
    for n,v in r.get('availability',{}).items():
        print(n,v.get('read',v).get('detail'),v.get('filtered_host_catalog',{}).get('count'))
