"""Relabel intermediate FP4 read groups without increasing transfer volume.
Use a single plan consistently from submission through CPU verification.
"""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
ROOT=HERE if (HERE/'tap_phase.py').is_file() else HERE.parent/'public'
sys.path[:0]=[str(HERE),str(ROOT)]
import tap_phase as prior
from tap_phase import FOLDS,UNIT,PAD,BODY,PERIOD,require,digest,dump,addresses,layout
OFFSETS={**prior.OFFSETS,'three':(0,23,21,14,18,12,15,9,6,0,3,27)}
# ORDER lists residue labels by *physical group position*, not the reverse.
ORDER={
 'first180':(0,1,16,2,17,3,18,4,19,5,20,21,6,22,7,23,8,24,9,25,10,11,26,12,27,13,28,14,29,15),
 'tight31':(0,1,16,2,17,3,18,19,4,20,5,21,6,7,22,8,23,9,24,25,10,26,11,27,12,13,28,14,29,15),
 'three':(0,1,6,7,2,3,8,9,4,5)}
def lookup(name):
    if name=='six':return tuple(7*i%30 for i in range(30))
    row=ORDER[name]
    q=30//FOLDS[name]
    require(sorted(row)==list(range(q)),'cycle')
    # 13 inverts 7 mod 30. Keep all q-sized copies distinct.
    policy=tuple((13*(i//q*q+row.index(i%q)))%30 for i in range(30))
    require(len(set(policy))==30,'permutation')
    return policy
TABLE={k:lookup(k) for k in OFFSETS}
def stamp(name,i):
    require(type(name)is str and name in TABLE and type(i)is int and 0<=i<2**53,'name or position')
    k,h=divmod(i,12)
    return i,i%6,TABLE[name][(k+OFFSETS[name][h])%30],150 if h<6 else 105
class Book(prior.Book):
    """Preserve the original slot, fill pattern, address ranges and failure latch."""
    def issue(self,i,s,token):
        self.start()
        key=stamp(self.name,i)
        require(type(s)is int and type(token)is int and (i,s,token)==(self.sent,key[1],key[3])
                and self.keys[s] is None,'wrong slot, marker or submission order')
        self.keys[s]=key;self.sent+=1
        record=self.by_pair[s,key[2]]
        self.failed=False
        return key,record
    def compare(self,key,host,consumer):
        self.start()
        expected=stamp(self.name,self.done);s=expected[1]
        require(type(key)is tuple and all(type(x)is int for x in key) and key==expected==self.keys[s]
                and type(host)is int and host==self.host[s],'stale, foreign or out of order')
        require(consumer(self.m,key[2],key[3]) is True,'incomplete verification')
        self.keys[s]=None;self.done+=1;self.failed=False
