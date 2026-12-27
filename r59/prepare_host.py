"""Reproduce the byte inputs for the R56 host check. Never runs a device trial.
No writes by default. --stage creates new local copies. --host optionally runs
the original offline compilation steps and the unmodified --check path.
"""
from pathlib import Path
import json,sys,subprocess,hashlib,ast,argparse,re,os
base=Path(__file__).resolve().parent
root=base.parent
helper='k780_pm_bounded.py'
lf='d8bec627d1a8b796e13dce4bda5fe8e45094c4005df1f56372c2ee5550f2b52e'
crlf='c25cfdaef50dd9ab09154fc9fdb043c949699497debcaf1807f7c08c99c9c6f9'
pins={
 'r38/SHA256SUMS':'a99f7cf57cf4ba1693507e53193fd23e020ad4f7db57d8fd34ad814fecc18180',
 'r47/plan.py':'5bde9820f94691d4ac5cf8b7bac4631e977ba9e8691b5ffefa22e65df369d72e',
 'r55/joint.py':'b7bbdacd1bbceec0f8aef183596d171f8a38c881f3534fa5cf6fb438f65a4eeb',
 'r56/acquire.py':'143e8eb4814cea03220d19d916c522dce51e57945a8229cc8fb053d879894273',
 'r56/protocol.json':'dceca9e43e3454c89e6d8bab22974dfcfd3cf43415830cdc7e6532a7cc0856a3'}
def need(ok,s):
    if not ok:raise ValueError(s)
def sha(s):return hashlib.sha256(s).hexdigest()
def exact(f,h):
    need(f.is_file() and not f.is_symlink(),'missing or linked '+f.name)
    b=f.read_bytes()
    need(sha(b)==h,'byte mismatch '+f.name)
    return b
def prepare_bytes(src):
    h=sha(src)
    need(h in (lf,crlf),'unknown helper, refusing conversion')
    unix=src if h==lf else src.replace(b'\r\n',b'\n')
    dos=unix.replace(b'\n',b'\r\n')
    need(sha(unix)==lf and sha(dos)==crlf and len(unix)==18712 and len(dos)==19158 and
         unix.count(b'\n')==446 and b'\r' not in unix,'line endings')
    return dos
def files(path):
    need(path.is_file() and not path.is_symlink(),'supply the baseline helper file')
    prepared={helper:prepare_bytes(path.read_bytes())}
    for name,digest in pins.items():prepared[name]=exact(root/name,digest)
    for line in prepared['r38/SHA256SUMS'].decode('ascii').splitlines():
        h,name=line.split('  ')
        if not re.fullmatch(r'DV2-(?:P0|Frontier|Next|Run)/[a-zA-Z0-9_-]+\.(?:py|cu|json)',name):continue
        key='r38/'+name
        need(key not in prepared,'duplicate')
        prepared[key]=exact(root/key,h)
    need(sum(k.startswith('r38/DV2-') for k in prepared)==32,'fixture coverage')
    need(crlf.encode() in prepared['r56/acquire.py'] and
        json.loads(prepared['r56/protocol.json'])['acquire_sha256']==pins['r56/acquire.py'],'parent pins')
    return prepared
def stage(target,prepared):
    # mkdir excludes existing files, directories and links, including dangling links.
    target.mkdir()
    for name,b in prepared.items():
        f=target/name
        f.parent.mkdir(parents=True,exist_ok=True)
        with f.open('xb') as out:out.write(b)
        exact(f,sha(b))
def prerequisites(prepared,compiler,profiler):
    header=json.loads(prepared['r38/DV2-Frontier/images.json'])
    for name,h in header['tools'].items():exact(compiler/name,h)
    deps={}
    for line in ast.parse(prepared[helper]).body:
        if isinstance(line,ast.Assign) and len(line.targets)==1 and isinstance(line.targets[0],ast.Name):
            name=line.targets[0].id
            if name in ('DLL','INPUT'):deps[name]=ast.literal_eval(line.value)
    need(len(deps['DLL'])==5 and len(deps['INPUT'])==10,'CUPTI and control manifests')
    need({f.name for f in (profiler/'13.3.35').glob('*.dll')}==set(deps['DLL']),'CUPTI directory')
    for key,folder in [('DLL','13.3.35'),('INPUT','inputs')]:
        for name,h in deps[key].items():exact(profiler/folder/name,h)
def host(target,compiler,profiler,prepared):
    def call(*args):
        env=os.environ.copy();env['OPENBLAS_NUM_THREADS']='1'
        res=subprocess.run([sys.executable,'-I','-B',*args],cwd=target,env=env,timeout=300,
                           stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        if res.returncode:
            sys.stderr.buffer.write(res.stderr)
            raise RuntimeError('failed '+str(args[0]))
        return res.stdout.decode('ascii').splitlines()
    l=call('r38/DV2-P0/rebuild_pair.py',compiler,'--save')
    need('15/15 kernel and checker images reproduced. Saved: True' in l,'pair compilation')
    l=call('r38/DV2-Frontier/partition_trial.py','--rebuild',compiler,'--save')
    need('Reproduced both SM120a images' in l,'partition compilation')
    pair=json.loads(prepared['r38/DV2-P0/pair_refs.json'])
    rebuilt={'DV2-P0/all_words.cubin':pair['checker']}
    for group in pair['images'].values():
        for key,h in group.items():rebuilt['DV2-Next/bin/'+key+'.cubin']=h
    for key,item in json.loads(prepared['r38/DV2-Frontier/images.json'])['records'].items():
        rebuilt['DV2-Frontier/'+key+'.cubin']=item['cubin_sha256']
    need(len(rebuilt)==17,'expected images')
    for f,h in rebuilt.items():exact(target/'r38'/f,h)
    # These named inputs are local compiler artifacts or prior control files.
    # Only --check is passed. No --device, workload launch or measurement.
    logs=call('r56/acquire.py','r55/joint.py',helper,'r38',profiler,'--check')
    need(logs[:2]==['CPU inputs, masks, partial accumulators and complete reference digests verified',
                   'bounded planning checks OK'],'host verification')
    expected=['HOST '+k+(' 2424' if k=='T' else ' 2472') for k in 'TRMBXSD']
    need(logs[2:]==expected,'host plans')
    for name,data in prepared.items():exact(target/name,sha(data))
    return dict(compiled=len(rebuilt),source_files=len(prepared),host_configs=logs[2:],
        input_bytes_same=True,device_run=False,elapsed_measurement=False)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--helper',type=Path,default=root.parent/helper)
    p.add_argument('--stage',type=Path,help='new directory, created only if requested')
    p.add_argument('--host',nargs=2,type=Path,metavar=('NVRTC_DIRECTORY','CUPTI_AND_INPUTS'))
    args=p.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode,'run with python -I -B')
    prepared=files(args.helper)
    if args.host:
        need(args.stage and sys.platform=='win32','--host requires --stage and Windows x64')
        compiler,profiler=[p.resolve(strict=True) for p in args.host]
        prerequisites(prepared,compiler,profiler)
    if args.stage:
        target=args.stage.absolute()
        stage(target,prepared)
    if args.host:print(json.dumps(host(target,compiler,profiler,prepared),sort_keys=True))
    else:print(json.dumps(dict(input_sha256=sha(args.helper.read_bytes()),prepared_sha256=sha(prepared[helper]),
                   files=len(prepared),wrote_stage=bool(args.stage),compiled=0,device_run=False),sort_keys=True))
if __name__=='__main__':main()
