"""Pure arithmetic and metadata tests. No device, filesystem records or calibration."""
from copy import deepcopy
from pathlib import Path
import unittest
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import verify_run as v


def sample():
    contract=dict(tag='linear',image='1'*64)
    p=dict(mode='pilot',screen_file='2'*64,contract=contract)
    h=v.sha(v.encode(p))
    seal=dict(screen_file=p['screen_file'],pilot_artifact=h,contract=contract)
    d=dict(mode='duration',**seal)
    audit=dict(needs_screen_and_pilot=True,device_pass=None,
               rate=dict(mode='duration',monotonic_ns=v.DURATION+23_868_909,shots=86080),
               telemetry=dict(max_gap_ns=v.NS))
    return audit,d,p,seal


class Link(unittest.TestCase):
    def test_threshold(self):
        x=sample()
        self.assertTrue(v.verdict(*x))
        x[0]['rate']['monotonic_ns']+=1
        self.assertFalse(v.verdict(*x))

    def test_evidence(self):
        for j,key,wrong in [(1,'mode','host'),(1,'screen_file','3'*64),
                            (2,'screen_file','3'*64),(2,'mode','duration'),
                            (3,'contract',{}),(3,'pilot_artifact','4'*64),
                            (1,'pilot_artifact','4'*64),(0,'device_pass',True)]:
            x=deepcopy(sample())
            x[j][key]=wrong
            with self.subTest(j=j,key=key):
                self.assertRaises(ValueError,v.verdict,*x)

    def test_coverage(self):
        x=sample()
        x[0]['telemetry']['max_gap_ns']+=1
        self.assertRaises(ValueError,v.verdict,*x)
        x=sample()
        x[0]['rate']['monotonic_ns']=v.DURATION-1
        self.assertRaises(ValueError,v.verdict,*x)


if __name__=='__main__':
    unittest.main()
