"""Supplement the original receipt checks with a read-only resource bound."""
import argparse
import gzip
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from prepare import ORIGINAL, digest, load, need

SPECS = {
    'r61':('host.json','protocol.py preflight.py observer.py device.py'),
    'r62':('targets.json','triple.py plan12.py trial12.py audit12.py'),
    'r63':('targets24.json','wide.py chains.py plan24.py trial24.py audit24.py'),
}


def unique(items):
    d = dict(items)
    need(len(d)==len(items),'duplicate key')
    return d


def decode(raw):
    return json.loads(gzip.decompress(raw),object_pairs_hook=unique)


def bounds(arms, caps):
    need(type(caps) is dict and caps.keys()==arms.keys(),'capacity keys')
    below=0
    for tag,a in arms.items():
        n=caps[tag]
        need(type(n) is int and n>0,'capacity type')
        limit=min(1536//a['nt'],65536//(a['nt']*a['reg']))
        need(n<=limit,'resource overflow')
        below+=int(n<limit)
    return below


def inspect(root,rev,raw,secondary=None):
    contract,code=SPECS[rev]
    manifest=load(root/rev/'SHA256SUMS',ORIGINAL[rev])
    pins={name:h for h,name in (ln.split('  ') for ln in manifest.decode('ascii').splitlines())}
    arms=json.loads(load(root/rev/contract,pins[contract]))['arms']
    doc=decode(raw)

    def bind(record,plan,names):
        need(record['input_contract']==pins[plan] and record['complete'] is True,'contract')
        need(record['code']=={k:pins[k] for k in names.split()},'source pins')

    bind(doc,contract,code)
    caps=doc['device_capacity']
    below=bounds(arms,caps)
    if secondary is not None:
        need(rev=='r61','paired scope')
        other=decode(secondary)
        bind(other,'paired_host.json',code+' balance.py paired_device.py')
        pick=doc['winner']
        need(pick in arms and pick!='q0' and other['pick']==pick and
             other['screen_sha256']==digest(raw),'linkage')
        subset={k:arms[k] for k in ('q0',pick)}
        bounds(subset,other['device_capacity'])
        need(all(caps[k]==other['device_capacity'][k] for k in subset),'paired capacity')
    return dict(resource_bound_only=True,arms=len(arms),below_bound=below,
                paired=secondary is not None,qualified=None)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('release',type=Path)
    cli.add_argument('revision',choices=SPECS)
    cli.add_argument('record',type=Path)
    cli.add_argument('--paired',type=Path)
    args=cli.parse_args()
    try:
        report=inspect(args.release,args.revision,args.record.read_bytes(),
                       args.paired.read_bytes() if args.paired else None)
    except Exception:
        raise SystemExit('Resource check failed. Inspect the original files locally.') from None
    print(json.dumps(report))
