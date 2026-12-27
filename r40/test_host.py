"""Tamper checks on the released 64-shot pilot records. Standard library only."""
from pathlib import Path
import sys,json,unittest,copy,struct
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from audit_host import *
def inputs():
    data=root/'pilot02'
    if data.is_dir():
        return (*content(data/'paced0.npz'),(data/'expected0.bin').read_bytes())
    import base64
    doc=json.loads(gzip.decompress((root/'pilot.json.gz').read_bytes()))
    v=doc['runs']['paced0']
    return v['meta'],{k:base64.b64decode(x) for k,x in v['buffers'].items()},base64.b64decode(doc['expected'][0])
class Tests(unittest.TestCase):
    def test_positive(self):
        fixtures()
        m,a,e=inputs()
        d=verify(m,a,e)
        self.assertEqual((d['shots'],d['words'],d['batches']),(64,267386880,4))
        self.assertEqual(d['service_over_period'],0)
    def test_plan(self):
        m,a,e=inputs()
        m['plan']['seed']^=1
        with self.assertRaises(ValueError):verify(m,a,e)
    def test_lock(self):
        m,a,e=inputs()
        new=e[:43]+bytes([e[43]^1])+e[44:]
        m['lock']=sha(new).hex()
        with self.assertRaises(ValueError):verify(m,a,new)
def mutation(field,value):
    def test(self):
        m,a,e=inputs()
        check(m[field]!=value,'unchanged mutation')
        m[field]=value
        with self.assertRaises(ValueError):verify(m,a,e)
    return test
for key,value in [('device_pass',True),('measured_pcie',True),('commands_gpu',True),('ring',6),
        ('controls',3),('scope','gpu'),('fields',[]),('samples',86080),('pace_ns',20889599),
        ('model_delay_ns',12000001),('elapsed_ns',1),('columns','0'*64),('lock','1'*64)]:
    setattr(Tests,'test_'+key,mutation(key,value))
def corrupt(key,pos):
    def test(self):
        m,a,e=inputs()
        data=bytearray(a[key]);data[pos]^=1
        a[key]=bytes(data);m[key]=sha(data).hex()
        with self.assertRaises(ValueError):verify(m,a,e)
    return test
for k in ('receipts','finals'):
    for i in [0,35,73,-1]:
        setattr(Tests,'test_'+k+str(i),corrupt(k,i))
def bad_time(j,field,value):
    def test(self):
        m,a,e=inputs()
        raw=bytearray(a['samples'])
        struct.pack_into('<q',raw,8*(j*len(KEYS)+KEYS.index(field)),value)
        a['samples']=bytes(raw);m['columns']=sha(raw).hex()
        with self.assertRaises(ValueError):verify(m,a,e)
    return test
for j,name in enumerate(KEYS):
    setattr(Tests,'test_timing_'+name,bad_time(10+j,name,0))
if __name__=='__main__':unittest.main()
