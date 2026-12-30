"""Run the sealed R103 measurement, then check both clock brackets."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from audit110 import ROOT,need,enc,verify
import measure103
if __name__=='__main__':
    need(len(sys.argv) in (6,7) and (sys.argv[5:]==['--host'] or
         len(sys.argv)==7 and sys.argv[5]=='--device'),'four host dependencies and mode')
    measure103.main()
    if sys.argv[5]=='--device':
        out=verify(Path(sys.argv[6]).read_bytes())['result']
        print('CLOCK REVIEW',out['preserved_events'],out['permitted_pm'],out['robust'],out['timing_usable'],flush=True)
        print(enc(out['by_tag']).decode(),flush=True)
