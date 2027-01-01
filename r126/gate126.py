"""Require all three original acquisitions and their local board bindings before use."""
from pathlib import Path
import sys,argparse
sys.path.insert(0,str(Path(__file__).resolve().parent))
from parents126 import need,sha,enc,paired
import review126 as check
def accepted(folder,binding):
    scope=paired.epoch.Scope(binding)
    scope.final()
    raw,results=check.audit(folder,scope)
    z=results['trial']['policy']
    need(z['timing_usable'] is True and z['results']['candidates'],'no qualified R101 candidate')
    need(z['validation']['source_sha256']==sha(raw['basis'][0]),'basis association')
    scope.final()
    record=check.paths(folder,'trial')[0]
    need(record.read_bytes()==raw['trial'][0],'record changed')
    return raw['trial'][0],dict(candidates=z['results']['candidates'],
        receipts={k:[sha(v) for v in pair] for k,pair in raw.items()})
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    p.add_argument('--binding',type=Path,required=True)
    a=p.parse_args()
    print(enc(accepted(a.folder,a.binding)[1]).decode())
