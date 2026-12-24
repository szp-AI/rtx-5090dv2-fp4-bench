"""Record or compare standard RTX 5090 PM captures. No settings changes or uploads.
Only --collect launches the existing benchmark. --identity reads NVIDIA-SMI.
CPU-only: --prepare, --compare, --self-test. See K780-PEER.md for the protocol.
"""
from pathlib import Path
import argparse
import gzip
import hashlib
import json
import os
import subprocess
import sys

ROOT=Path(__file__).resolve().parent
COLLECTOR='d8bec627d1a8b796e13dce4bda5fe8e45094c4005df1f56372c2ee5550f2b52e'
REFERENCE='a08bd42d20b4420ac121307f65f6a2d072649026dfcda6d503ca56ffe114febd'
STANDARD='0x2B8510DE'
MODEL='NVIDIA GeForce RTX 5090'


def need(ok,msg):
    if not ok:raise ValueError(msg)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def identity():
    exe=Path(os.environ['SystemRoot'])/'System32'/'nvidia-smi.exe'
    data=subprocess.check_output([str(exe),'--query-gpu=name,pci.device_id,driver_version,power.limit,driver_model.current',
                                  '--format=csv,noheader,nounits'],timeout=8,text=True).strip().splitlines()
    need(len(data)==1,'requires one physical GPU')
    name,pci,driver,cap,model=map(str.strip,data[0].split(','))
    return dict(name=name,pci=f'0x{int(pci,16):08X}',driver=driver,cap=float(cap),model=model)


def guard(info):
    need(info.get('name')==MODEL and info.get('pci')==STANDARD,'requires a standard RTX 5090 (2B85)')
    need(info.get('model')=='WDDM' and info.get('cap')==400,'requires WDDM and an existing 400 W limit')
    driver=info.get('driver','')
    need(isinstance(driver,str) and 4<=len(driver)<=10 and driver.replace('.','').isdigit(),'driver')
    need(set(info)=={'name','pci','driver','cap','model'},'unexpected identity fields')


def collect(tools,out):
    need(sys.flags.isolated and sys.flags.no_site,'use -I -S when collecting')
    before=identity()
    guard(before)
    path=ROOT/'k780_pm_bounded.py'
    need(sha(path)==COLLECTOR,'collector hash, check file line endings and source')
    meta=Path(str(out)+'.meta.json')
    need(not out.exists() and not meta.exists(),'new local output needed')
    subprocess.run([sys.executable,'-I','-S','-B',str(path),str(tools),'--device',str(out)],check=True)
    after=identity()
    need(after==before,'configuration changed')
    with meta.open('x',encoding='utf8') as f:
        json.dump(dict(before=before,after=after,collector=COLLECTOR,local_sha256=sha(out)),f)


def load(path):
    # Do not execute downloaded code when comparing third-party results.
    with gzip.open(path) as f:
        raw=f.read(64*1024*1024+1)
    need(len(raw)<=64*1024*1024,'archive too large')
    return json.loads(raw)


def comparable(ref,payload):
    import k780_pm_audit as audit
    for k in ('inputs','cupti','expected','schema'):
        need(ref[k]==payload[k],'different '+k)
    audit.check(payload)
    def plan(o):
        return {key:[(x['rep'],x['tag'],x['grid'],x['warps'],x['period']) for x in group['rows']]
                for key,group in o['captures'].items()}
    need(plan(ref)==plan(payload),'launch order, grid size, warps or requested periods differ')


def prepare(ref,raw_file,out):
    import k780_pm_audit as audit
    meta=json.loads(Path(str(raw_file)+'.meta.json').read_text('utf8'))
    guard(meta['before'])
    need(meta['after']==meta['before'] and meta['collector']==COLLECTOR and
         meta['local_sha256']==sha(raw_file),'local metadata mismatch')
    # Strict replay only. A different first timestamp convention needs manual review.
    payload=audit.normalize(load(raw_file))
    comparable(ref,payload)
    data=dict(identity=meta['before'],collector=COLLECTOR,payload=payload)
    with out.open('xb') as f:
        f.write(gzip.compress(json.dumps(data,allow_nan=False,separators=(',',':')).encode(),mtime=0))
    print('Derived local file only. Review before sharing.',sha(out))


def pairs(payload):
    import k780_pm_audit as audit
    import numpy as np
    out={}
    for tag in ('upstream','watch16','int8','fp4','h16','h32'):
        rows=[x for x in payload['captures']['count']['rows'] if x['grid']==170 and x['tag']==tag]
        e,l=np.median([audit.metrics(x,'count')[0] for x in rows],axis=0)
        need(e>0 and l>0,'missing signal')
        out[tag]=(e,l,100*(1-l/e))
    return out


def compare(ref,peer):
    info=peer['identity']
    guard(info)
    need(peer['collector']==COLLECTOR,'collector mismatch')
    comparable(ref,peer['payload'])
    if info['driver']!='595.79':
        print('DRIVER MISMATCH. Exploratory only, no matched-driver comparison.',info['driver'])
    else:
        print('Reported driver matches. File checks are not hardware attestation.')
    dev=pairs(ref)
    std=pairs(peer['payload'])
    print('Per tag: D v2 early / late / drop%, then standard early / late / drop%, delta of drops (pp)')
    for k in dev:
        print(k,*(round(float(z),6) for z in (*dev[k],*std[k],dev[k][-1]-std[k][-1])))


def selftest(ref):
    comparable(ref,ref)
    print('D v2 reference only',pairs(ref))
    def rejected(fn):
        try:fn()
        except (ValueError,KeyError):return
        raise ValueError('negative case accepted')
    rejected(lambda:guard(dict(pci='0x2B8C10DE',name='NVIDIA GeForce RTX 5090 D v2')))
    rejected(lambda:guard(dict(pci=STANDARD,name=MODEL,driver='595.79',model='WDDM',cap=575)))
    rejected(lambda:comparable(ref,dict(ref,inputs={})))
    row=ref['captures']['count']['rows'][0]
    for field,val in (('limit',401),('period',80000),('completed',1),('overflow',1)):
        old=row[field]
        try:
            row[field]=val
            rejected(lambda:comparable(ref,ref))
        finally:row[field]=old
    print('D v2 replay and rejection tests passed. No standard-card results generated.')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    a=p.add_mutually_exclusive_group(required=True)
    a.add_argument('--identity',action='store_true')
    a.add_argument('--collect',nargs=2,type=Path,metavar=('TOOLS','RAW'))
    a.add_argument('--prepare',nargs=2,type=Path,metavar=('RAW','PEER'))
    a.add_argument('--compare',type=Path)
    a.add_argument('--self-test',action='store_true')
    opts=p.parse_args()
    if opts.identity:
        print(identity())
        return
    if opts.collect:
        collect(*opts.collect)
        return
    path=ROOT/'k780_pm.json.gz'
    need(sha(path)==REFERENCE,'unexpected reference')
    ref=load(path)
    if opts.prepare:prepare(ref,*opts.prepare)
    elif opts.compare:compare(ref,load(opts.compare))
    else:selftest(ref)


if __name__=='__main__':main()
