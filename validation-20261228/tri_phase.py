"""R124 three-copy readback plan. Keep physical slot and marker unshifted.
Only the rotation schedule is rephased. Host rehearsal, not a device runner.
"""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
ROOT=HERE if (HERE/'tap_phase.py').is_file() else HERE.parent/'public'
sys.path[:0]=[str(HERE),str(ROOT)]
import tap_phase as prior
from tap_phase import UNIT,PAD,BODY,PERIOD,require,digest,dump,addresses
SOURCE=(0,16,3,22,8,27,14,0,19,6,25,12)
ADVANCE={'front72':10,'prefix64':8}
FOLDS={k:3 for k in ADVANCE}
OFFSETS={'front72':(0,17,6,22,9,28,14,3,20,6,25,12),
         'prefix64':(0,17,6,23,12,28,15,4,20,9,26,12)}
def stamp(name,i):
    require(type(name)is str and name in OFFSETS and type(i)is int and 0<=i<2**53,'name or position')
    k,h=divmod(i,12)
    return i,i%6,(k+OFFSETS[name][h])%30,150 if h<6 else 105
class Book(prior.Book):
    """Six slots. Never use the shifted rotation index as the actual job ID."""
    def __init__(self,name,host,output):
        stamp(name,0)
        super().__init__('three',host,output)
        self.name=name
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
