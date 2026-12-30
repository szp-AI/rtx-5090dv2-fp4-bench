"""Optional export of synthetic packed operands for independent numerical checks."""
from pathlib import Path
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import inputs93 as a
def main():
    a.need(len(sys.argv)==3,'REFERENCE_DIR NEW_DIR')
    folder=Path(sys.argv[1]);base=Path(sys.argv[2])
    plan=json.loads(a.pin(a.HERE/'hold93.json','fa7f1130c63119508d50ef5f7942ce3e07ba10b54e1e12df6804ce5edc15d68a'))
    a.verify(plan)
    base.mkdir(exist_ok=False)
    for stage in a.STAGES:
        d=plan[stage]
        z,arrays=a.build(folder,d['data']['seeds'])
        a.need(d==z,'different data')
        for k,((x,m),_,_) in enumerate(arrays):
            with (base/(stage+str(k)+'.bin')).open('xb') as stream:
                stream.write(x.tobytes());stream.write(m.tobytes())
        del arrays,z
        print(stage,len(d['cases']),flush=True)
if __name__=='__main__':main()
