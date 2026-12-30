"""Run the frozen procedure with numerical and timing records bound in sequence."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import link93 as g,run93
from link93 import need,digest,enc
def main():
    if len(sys.argv)==5 and sys.argv[-1]=='--host':
        run93.main()
        return
    stage=sys.argv[3];draw=stage=='drawn'
    need(stage in g.p.STAGES and len(sys.argv)==10+2*draw,'phase')
    args=['--proof','--screen']+(['--matched'] if draw else [])+['--device']
    need(sys.argv[4::2]==args,'arguments')
    first,second,*rest,out=[Path(x) for x in sys.argv[5::2]]
    prior=[f.read_bytes() for f in [first,second,*rest]]
    a,b,*v=prior
    review=g.audit(a,b,v)
    if draw:need(review['confirmation']['stages'][0]['passes'] is True,'matched must pass')
    print('PRECEDING EVIDENCE',review['verdict']['nominee'],[digest(x) for x in prior],flush=True)
    del sys.argv[4:6]
    run93.main()
    result=g.audit(a,b,v+[out.read_bytes()])
    print('REVIEW',enc(result['verdict']).decode(),flush=True)
if __name__=='__main__':main()
