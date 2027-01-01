"""Supplemental FP4 comparison. Host preparation alone never requests a device."""
from contextlib import ExitStack
from pathlib import Path
from time import perf_counter_ns as now
import argparse,ctypes as ct,os,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import base139 as t,inputs139 as ins,control139,review139 as review
from base139 import HERE,ROOT,a,need,sha,enc,A,B,C,D,TAGS,large
def new(path):
    need(not path.is_symlink() and not path.exists() and path.parent.is_dir(),'new path and existing parent')
def preflight(x,stack):
    begin=now()
    for attr in ('compiler','reference','cupti','range_file'):
        setattr(x,attr,getattr(x,attr).resolve(strict=True))
    plans=t.plans()
    images,witness,quiet,eng=t.numeric.prepare(x.compiler,plans[97])
    buffers={};masks={}
    for k in TAGS:
        rows=witness if k==97 else ins.build(k,x.reference,plans)
        masks[k]=ins.verify(plans,k,rows)
        buffers[k]=rows
        print('Reference',k,len(masks[k]),flush=True)
    p=a.profiler(x,stack)
    need(p[2]==t.draw.plans(*p[:2],None)==t.screen.plans(*p[:2],None) and set(p[2])=={'EATRW'}
         and p[2]['EATRW']>0,'host counter configuration')
    print('Host ready',len(images),sum(map(len,masks.values())),p[2],round((now()-begin)/1e9,3),flush=True)
    return dict(plans=plans,images=images,buffers=buffers,masks=masks,quiet=quiet,eng=eng,profiler=p)
def create(k,data,files,reports):
    need(review.next_stage(list(files),reports)==k,'conditional phase')
    d=dict(plan=sha(enc(data['plans'][k])),complete=False,rows=[])
    if k==97:
        d.update(code=A.sources(),input_readback=[])
    elif k in (96,83):
        d.update(code=B.source() if k==96 else C.sources(),host_sizes=data['profiler'][2],groups=[])
        if k==96:d.update(draws=[])
    else:
        arm,width=D.rank(reports[83])[0]
        d.update(code=D.identity(),stage=k,arm=arm,width=width,screen=sha(files[83][0]),
                 previous=None if k=='matched' else sha(files['matched'][0]),draws=[])
    return d
def start(x,data,scope,code):
    new(x.device);new(t.locks(96))
    need(review.sources()==code and ins.compact(data['plans'])==ins.load()['plans'],'source drift')
    scope.final()
    x.device.mkdir()
    files={};results={};stats={}
    while (k:=review.next_stage(list(files),results)) is not None:
        doc=create(k,data,files,results)
        ps=review.paths(x.device,k)
        if k=='drawn':new(t.locks(k,doc['arm'],doc['width']))
        try:
            print('START',k,flush=True)
            board,enrolled,counts=control139.acquire(doc,data,k,x.binding)
            doc['complete']=True
            raw=large.pack(doc)
            meta=review.header(k,code,raw,files,board,counts)
            pair=[raw,large.pack(meta)]
            need(review.sources()==code,'code drift')
            for path,payload in zip(ps[:2],pair,strict=True):large.write(path,payload)
            a.guard.link(enrolled,ps[2],'R139/'+str(k),pair)
            fresh=[path.read_bytes() for path in ps[:2]]
            a.guard.verify(scope,ps[2],'R139/'+str(k),fresh)
            result,board_stats=review.analyze(k,fresh,files,results,code)
            files[k]=fresh;results[k]=result;stats[k]=board_stats
            scope.final()
            print('CHECKED',k,result['words'],round(doc['end_ns']/1e9,4),review.next_stage(list(files),results),flush=True)
        except BaseException as exc:
            doc.update(complete=False,exception_type=type(exc).__name__)
            large.write(x.device/('incomplete-'+str(k)+'.json.gz'),large.pack(doc))
            print('INCOMPLETE',k,len(doc['rows']),type(exc).__name__,flush=True)
            raise
    value=review.decide(files,results,stats,code)
    saved=review.verify(x.device,x.binding,existing=False)
    need(enc(value)==enc(saved),'saved record')
    large.write(x.device/'stages139.json',enc(value)+b'\n')
    print('DONE',value['order'],value['selected_stage'],value['selection'],'No duration result',flush=True)
def cli():
    ap=argparse.ArgumentParser(description=__doc__)
    for k in ('compiler','reference','cupti','range_file'):ap.add_argument(k,type=Path)
    z=ap.add_mutually_exclusive_group(required=True)
    z.add_argument('--prepare',action='store_true')
    z.add_argument('--device',type=Path)
    ap.add_argument('--binding',type=Path)
    x=ap.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode and os.name=='nt' and ct.sizeof(ct.c_void_p)==8,'isolated Windows x64')
    if x.device:
        need(x.binding and sys.stdin.isatty() and ROOT==HERE.parent/'release' and HERE.name=='tiles139',
             'working folder and foreground')
        new(x.device);new(t.locks(96))
    else:need(not x.binding,'CPU preparation only')
    code=review.sources()
    with ExitStack() as stack:
        data=preflight(x,stack)
        if x.prepare:
            need(code==review.sources(),'source drift')
            print('Host preparation complete. No device measurement.')
            return
        scope=a.bind117.Scope(x.binding)
        print('READY. Enter GO only with the card idle and the normal load paused.',flush=True)
        if input()=='GO':start(x,data,scope,code)
if __name__=='__main__':cli()
