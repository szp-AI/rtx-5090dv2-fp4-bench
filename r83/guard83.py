"""The independent long-loop numerical checks must pass before timing."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import link83 as gate,run83
from link83 import need,enc,digest
if __name__=='__main__':
    if len(sys.argv)==6 and sys.argv[-1]=='--host':
        run83.main()
    else:
        need(len(sys.argv)==9 and sys.argv[5]=='--proof' and sys.argv[7]=='--device','arguments')
        proof=Path(sys.argv[6]).read_bytes();dest=Path(sys.argv[8])
        a,limits=gate.witness(proof)
        print('NUMERICAL PROOF',a['source_sha256'],a['words'],flush=True)
        del sys.argv[5:7]
        run83.main()
        report=gate.together(proof,dest.read_bytes())
        need(report['witness']==a and report['matched']==limits,'review')
        q=report['screen']
        print('LINK',q['source_sha256'],q['timing_usable'],q['results']['candidates'],flush=True)
