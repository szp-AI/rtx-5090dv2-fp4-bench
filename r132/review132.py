"""Local R131 export after full review, or an offline re-score of the clock projection."""
from pathlib import Path
import sys,json,argparse,os
sys.path.insert(0,str(Path(__file__).resolve().parent))
from parents132 import need,sha,enc,tested,window,large,split,a,b
import project132 as p
import timing132 as m
def pack(entries):
    return dict(schema=132,kind='short screens',programs=tested(),records=entries,timing_digest=sha(enc(entries)))
def read(data):
    need(type(data) is dict and type(data.get('records')) is list and
         enc(data)==enc(pack(data['records'])),'projection integrity')
    reports=[];done={};active=[]
    for v in data['records']:
        k=window.check_next(active,done)
        need(k is not None and v['stage']==k,'premature or extra score')
        r=p.summarize(v)
        if k in p.ACTIVE:
            done[k]=dict(policy=dict(results=dict(candidates=r['candidates']),timing_usable=r['usable']))
        else:done[k]=None
        reports.append(r);active.append(k)
    need(window.check_next(active,done) is None,'incomplete screens')
    choice=active[-1] if window.selected(active[-1],done[active[-1]]) else None
    return dict(order=active,selected_stage=choice,screens=reports,continuous_result=None)
def local(base,other,binding):
    need(sys.flags.isolated and sys.dont_write_bytecode and os.name=='nt' and
         base.is_dir() and not base.is_symlink() and not other.is_symlink() and base.resolve()!=other.resolve(),
         'local evidence folders')
    origin=base/'window131.json'
    need(origin.is_file() and not origin.is_symlink(),'completed joint run required')
    frozen=origin.read_bytes()
    before=tested()
    scope=a.bind117.Scope(binding)
    receipt=window.post(base,other,binding,scope)
    need(frozen==enc(receipt)+b'\n','joint receipt')
    stages=receipt['order']
    normal=large.r.files(base)
    z=large.r.verify_all(normal)
    for k,pair in normal.items():
        large.r.same(scope,base,k,pair)
        need(b.paired.gate(*pair,large.r.unpack)==z[k]['board'],'paired observations')
    if 'basis' in stages:
        y,extra=split.r.audit(other,scope)
        normal.update(y);z.update(extra)
    need(enc(window.summary(stages,z,normal))==enc(receipt),'captured pairs')
    entries=[p.compare(k,normal[k],z[k],large.r.unpack if type(k) is int else split.r.unpack) for k in stages]
    data=pack(entries)
    summary=read(data)
    need(summary['selected_stage']==receipt['selected_stage'] and summary['order']==stages,'joint selection')
    scope.final()
    need(before==tested() and origin.read_bytes()==frozen,'changed data or source')
    return data,summary
def display(report):
    for stage in report['screens']:
        k=stage['stage']
        print('Stage',k,'checked words',stage['word_count'])
        if 'panels' not in stage:continue
        print('Timing usable',stage['usable'],'advance',stage['candidates'])
        if not stage['usable']:continue
        print('panel tag | wall | submit-to-sync | event | include-to-check | above budget in ms per job')
        for i,q in enumerate(stage['panels']):
            for t,v in q.items():
                rates=[v['logical_operations']/(1000*d) for d in v['clocks_ns']+[v['observed_ns']]]
                print(i,t,*[round(y,3) for y in rates],round(v['excess_ns']/(v['jobs']*1e6),6))
    print('Selected stage',report['selected_stage'],'No duration awarded')
def panel_rows(data,report):
    buf=[]
    fields='index slot tag include_start begin_ns submit_ns end_ns checked_ns event_ns'.split()
    for v,z in zip(data['records'],report['screens'],strict=True):
        if 'panels' not in z:continue
        rows,_=p.recover(z['stage'],v)
        raw=[[r[f] for f in fields] for r in rows if r['phase']=='plain']
        buf.append([z['stage'],raw,z['panels']])
    return dict(kind='screen projection',panels=buf)
def cli():
    ap=argparse.ArgumentParser(description=__doc__)
    z=ap.add_mutually_exclusive_group(required=True)
    z.add_argument('--local',type=Path,nargs=2,metavar=('STANDARD','SPLIT'))
    z.add_argument('--read',type=Path)
    ap.add_argument('--binding',type=Path)
    ap.add_argument('--save',type=Path)
    display_as=ap.add_mutually_exclusive_group()
    display_as.add_argument('--json',action='store_true')
    display_as.add_argument('--panels',action='store_true')
    args=ap.parse_args()
    if args.local:
        need(args.binding and args.save,'local mode')
        data,summary=local(*args.local,args.binding)
        large.write(args.save,enc(data)+b'\n')
        need(enc(read(json.loads(args.save.read_bytes())))==enc(summary),'export readback')
    else:
        need(not args.binding and not args.save,'offline mode')
        raw=args.read.read_bytes()
        d=json.loads(raw)
        need(enc(d)+b'\n'==raw,'canonical bytes')
        data=d;summary=read(data)
    if args.panels:print(enc(panel_rows(data,summary)).decode())
    elif args.json:print(enc(summary).decode())
    else:display(summary)
if __name__=='__main__':cli()
