"""Synthetic inventories and evidence only. Never reads a real process."""
import sys,unittest,subprocess,json,copy
from pathlib import Path
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import client_watch as m
def fake():
    q=dict(policy=m.POLICY,source=m.identity(),records=[])
    doc=dict(sources={'client_watch.py':m.identity()},gpu_clients=q,samples=[])
    for i in range(20):
        n=1+int(i==14)
        q['records'].append([i,n,n,int(i in [15,16]),int(i>=15),int(i>=13),3,0])
        doc['samples'].append(dict(retry_bad=int(n==2)))
    return doc
class Guard(unittest.TestCase):
    def test_population(self):
        for name in ['peakminer.exe','otherMiner','pythonMiner.exe','cuda.exe','ncu.exe','Ollama.exe','nsys-ui.exe','gpuStress64']:
            self.assertEqual(m.role(name),'blocked')
        for name in ['python.exe','Python3.14.exe','pythonw.exe']:self.assertEqual(m.role(name),'interpreter')
        self.assertEqual(m.role('editor.exe'),'other')
        self.assertEqual(m.engine_clients({'pid_12_xyz':None,'pid_7_abc':None}),{7,12})
        self.assertRaises(ValueError,m.engine_clients,{'missing':None})
        self.assertRaises(ValueError,m.engine_clients,{})
    def test_contexts(self):
        m.check_clients({7},{11},{11},{29,11})
        for a,b,c in [({7},{7},set()),(set(),{7},set()),(set(),set(),{7}),({16},set(),set())]:
            self.assertRaises(ValueError,m.check_clients,{7},a,b,c)
    def test_logs(self):
        d=fake()
        self.assertEqual(m.audit(d)['samples_with_background_interpreter'],2)
        cases=[]
        for j in range(8):
            z=copy.deepcopy(d)
            z['gpu_clients']['records'][14][j]=[5,1,1,2,3,2,0,1][j]
            cases.append(z)
        z=copy.deepcopy(d);z['gpu_clients']['records'].pop();cases.append(z)
        for z in cases:self.assertRaises(ValueError,m.audit,z)
        code="""
const assert=require('node:assert/strict');
const [valid,examples]=JSON.parse(require('node:fs').readFileSync(0)),q=require('./stream_exact.cjs');
q.clientEvidence(valid);
for(const x of examples)assert.throws(()=>q.clientEvidence(x))
"""
        subprocess.run(['node','--permission','--allow-fs-read='+str(root),'-e',code],input=json.dumps([d,cases]).encode(),check=True,cwd=root)
if __name__=='__main__':unittest.main()
