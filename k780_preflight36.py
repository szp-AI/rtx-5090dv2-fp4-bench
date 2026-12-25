"""Rebuild the R36 images and CPU witnesses only. This does not run a CUDA kernel."""
from k780_build36 import *
import sys,subprocess,unittest,io
import k780_test36

def main():
    args=r.parse(__doc__)
    check(not args.device,'no GPU work in preflight')
    images=compile36(args)
    witnesses=q.test()
    # Different set from the trial. A preflight is not a readback.
    seeds=random.Random(361750127).sample(range(1<<60),14)
    seeds=[s+(1<<63) for s in seeds]
    for seed in seeds:check(seed not in QSEEDS,'old seed')
    cases=[fixture(seed)[0][1]['wire36'] for seed in seeds]
    check(len(set(x['binding_sha256'] for x in cases))==14,'inputs')
    check(all(IM[t]['loads']==IM[t]['stores']==0 for t in Q),'spill')
    suite=unittest.defaultTestLoader.loadTestsFromModule(k780_test36)
    results=unittest.TextTestRunner(stream=io.StringIO()).run(suite)
    check(results.wasSuccessful() and results.testsRun>=6,'regressions')
    pc=subprocess.run([sys.executable,'-I','-S','-B',str(BASE/'k780_occ36.py'),'--check'],
                      check=True,capture_output=True,text=True)
    check('Host configuration, one pass' in pc.stdout,'counter config')
    doc=dict(scope='R36 offline preflight only',archive_sha256=SUB['sha256'],
             queue_sha256=SUB['subset']['queue36.json'],images={k:m for k,(cub,m) in images.items()},
             seeds=[str(s) for s in seeds],bindings=[x['binding_sha256'] for x in cases],
             CPU_check_words=sum(x['bytes'][-1]//4 for x in cases)+witnesses['words'],
             negative_layout_cases=witnesses['negative_tests'],tests=results.testsRun,
             host_counter_config=pc.stdout.strip(),device_launches=0,q5_TOPS=None,
             device_readback_errors=None,decision=None,energy_consistency=None)
    out=D/'preflight.json'
    if out.exists():check(json.loads(out.read_bytes())==doc,'preflight mismatch')
    else:
        with out.open('x',encoding='utf8',newline='\n') as f:
            json.dump(doc,f,indent=2,allow_nan=False)
            f.write('\n')
    print('PASS',doc['tests'],doc['CPU_check_words'],'CPU words, 0 device launches')
if __name__=='__main__':main()
