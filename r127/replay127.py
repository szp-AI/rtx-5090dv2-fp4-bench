"""Check a newly built local harness. The input stream contains public synthetic references only."""
from pathlib import Path
import argparse,subprocess,sys,json,hashlib
sys.path.insert(0,str(Path(__file__).resolve().parent))
import model127 as m
from model127 import need,sha,enc,ROOT,HERE
def inspect(exe,source):
    import prefix112
    import numpy as np
    need(prefix112.HERE==ROOT/'r112','reference')
    raw=subprocess.check_output([str(exe)],timeout=30).decode('ascii').split()
    need(raw==['4064224','2032112','6588','126976','16777216','19444','6'],'unit tests')
    reference=json.loads((ROOT/'r112/prefix112.json').read_bytes())['results']
    ranges=[]
    with subprocess.Popen([str(exe),'8'],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as client:
        try:
            for index,a,x,desc,y in prefix112.records(source):
                unit,bound=prefix112.decode(a,x,desc,y)
                row=reference[index-1]
                low=int(unit.min());high=int(unit.max())
                need(max(abs(low),abs(high))<=m.BOUND and bound==row['bound'],'unit range')
                need(len(row['prefix'])==31,'prefix count')
                for j,p in enumerate(m.P):
                    want=(unit*p).astype('<f4')
                    need(sha(memoryview(want))==row['prefix'][j],'exact bits')
                ranges.append([index,low,high])
                need(client.stdin.write(memoryview(y).cast('B'))==m.SIZE,'complete fixture')
            client.stdin.close()
            need(client.wait(timeout=75)==0,'harness')
            counts=list(map(int,client.stdout.read().decode('ascii').split()))
        finally:
            if client.poll() is None:client.kill()
    need(len(ranges)==8 and counts==[8,8*31*m.N,8*31*m.WIDTH],'total')
    return dict(compiler_model='CPU scalar CTA, descending lanes',gpu=False,ranges=ranges,body_words=counts[1],
        tickets=counts[2],coordinate_failures=int(raw[5]),rejected_shapes=int(raw[6]),bit_flips=int(raw[0]),
        changed_units=int(raw[1]),local_aliases=int(raw[2]),nonzero_opposite=int(raw[3]),job_test=int(raw[4]),
        reference=sha((ROOT/'r112/prefix112.json').read_bytes()),source=sha((HERE/'test127.cpp').read_bytes()),
        model=sha((HERE/'verify127.cu').read_bytes()))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('executable',type=Path);p.add_argument('fixtures',type=Path)
    p.add_argument('--emit',action='store_true')
    args=p.parse_args();r=inspect(args.executable.resolve(strict=True),args.fixtures.resolve(strict=True))
    evidence=HERE/'replay127.json'
    if args.emit:
        with evidence.open('xb') as out:out.write(enc(r)+b'\n')
    need(enc(r)+b'\n'==evidence.read_bytes(),'locked result')
    print('CPU only',r['body_words'],r['tickets'],r['ranges'])
