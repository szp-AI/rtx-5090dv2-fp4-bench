"""Negative controls. All mutations are in memory. No GPU or writes."""
import unittest,sys,copy,math,json
from pathlib import Path
from unittest.mock import patch
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import replay as r

class ReplayTests(unittest.TestCase):
    def tamper(self,method,rel,key,value):
        actual=r.read
        def loader(p):
            d=actual(p)
            if p==root/rel:
                x=d
                for i in key[:-1]:x=x[i]
                x[key[-1]]=value
            return d
        with patch.object(r,'read',side_effect=loader):
            with self.assertRaises(ValueError):method()
    def original(self,key,value,filename='long_0_q0'):
        self.tamper(lambda:r.original('raw'),'g1/r36/raw/'+filename+'.json.gz',key,value)
    def test_good(self):
        self.assertEqual(r.replay()['prl']['minimum_shares'],3837)
    def test_warmup_error(self):self.original(['readback','errors',0],1)
    def test_last_output_error(self):self.original(['readback','errors',-1],1)
    def test_counter_inflation(self):self.original(['launches'],1008)
    def test_missed_batch(self):self.original(['blocks',3,0],0)
    def test_timing_too_short(self):self.original(['wall_ns'],20999999999)
    def test_missing_reserve(self):self.original(['remaining_bytes'],4294967295)
    def test_hook_skew(self):self.original(['meter','samples',4,'at_ns'],0)
    def test_energy_change(self):self.original(['meter','mJ',1],1000000)
    def test_safety(self):self.original(['meter','samples',14,'limit'],401)
    def test_early_finish(self):self.original(['all_done'],False,'end')
    def test_missing_side(self):self.original(['rows',3,'side'],0,'q')
    def test_canary(self):self.original(['checks',3,'canaries'],False,'q')
    def test_prl_miscount(self):self.tamper(r.prl,'prl/rolling.json',['last_hourly',0,'accepted'],3837)
    def test_prl_missing_hour(self):self.tamper(r.prl,'prl/rolling.json',['last_hourly',4,'hour'],6)
    def test_prl_share_unit(self):self.tamper(r.prl,'prl/rolling.json',['share_hashes'],2**54)
    def wave(self,key,value):
        z,w=r.wave_audit.load(root/'g1'/'wave01')
        v=z
        for i in key[:-1]:v=v[i]
        v[key[-1]]=value
        with self.assertRaises(ValueError):r.wave_audit.replay(z,w)
    def test_wrong_range(self):self.wave(['ranges','tensor','raw',1,'name'],'r0')
    def test_wrong_counter(self):self.wave(['ranges','tensor','raw',1,'counters',-1],1)
    def test_dropped(self):self.wave(['ranges','occupancy','dropped'],1)
    def test_bad_metadata(self):self.wave(['images','O16','layout','ops'],1000)
    def test_invalid_wall(self):self.wave(['rows',40,'wall_ns'],0)
    def slow(self,key,value):
        a=r.read(root/'DV2-Frontier'/'holdout01.json.gz')
        v=a
        for i in key[:-1]:v=v[i]
        v[key[-1]]=value
        with self.assertRaises(ValueError):r.partition_audit.holdout(a)
    def test_bad_work(self):self.slow(['rows',2,'ops'],1)
    def test_interleaved(self):self.slow(['rows',2,'start_ns'],0)
    def test_missing_clock(self):self.slow(['rows',0,'timed','batches',0,2],0)
    def test_fault_injection(self):self.slow(['rows',7,'faults'],1)
    def test_busy_monitor(self):self.slow(['samples',12,1,'other_compute'],45)
    def pair(self,key,value):
        dr=root/'DV2-P0'
        target=dr/'batch03'/'sparse-confirm.json.gz'
        actual=Path.read_bytes
        def modified(self):
            b=actual(self)
            if self==target:
                d=json.loads(r.gzip.decompress(b))
                v=d
                for i in key[:-1]:v=v[i]
                v[key[-1]]=value
                return r.gzip.compress(json.dumps(d).encode())
            return b
        with patch.object(Path,'read_bytes',modified):
            with self.assertRaises(ValueError):r.replay_pair.replay(dr/'batch01',dr/'batch03')
    def test_pair_order(self):self.pair(['rows',1,'name'],'rows4')
    def test_pair_missing_check(self):self.pair(['rows',0,'all_checked'],0)
    def test_pair_partial(self):self.pair(['complete'],False)
    def test_pair_unverified(self):self.pair(['rows',1,'observed'],'0'*64)
    def test_pair_cut(self):self.pair(['rows',1,'batch_end_ns',-1],59999999999)
if __name__=='__main__':unittest.main()
