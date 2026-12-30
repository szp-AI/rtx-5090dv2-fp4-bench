"""Two-look supplementary timing check. No GPU calls, files, keys or saved seeds.
A clock flag cannot replace correctness, safety, absolute throughput or a long run.
"""
from dataclasses import dataclass
import secrets

CLOCKS=('wall_ns','inside_ns','event_ns')
START=(30_500_000,30_490_000,30_480_000)
CHUNK=32
FIRST,FINAL=192,576
GATE=(129,338)
BASE,CUT=100_000,102_244
LIMIT=2

@dataclass(frozen=True)
class Assignment:
    index:int
    input_index:int
    candidate:bool

def step(previous,candidate,times):
    if type(candidate) is not bool or type(times) is not tuple or len(times)!=3:
        raise ValueError('one choice and three times')
    if any(type(t) is not int or t<=0 for t in times):
        raise ValueError('positive integer nanoseconds')
    scaled=tuple(t*(CUT if candidate else BASE) for t in times)
    votes=tuple(int((y<q)==candidate) for y,q in zip(scaled,previous,strict=True))
    return scaled,votes

def reset():
    return tuple(x*BASE for x in START)

class Trial:
    """One candidate, one control and one fixed width. Use after a frozen plan.
    Prepare both choices before issue(). Finish and check this row before the
    next issue(). A failed row terminates the comparison. Never replace draws.
    An external record of the plan and all assignments is still necessary.
    """
    def __init__(self):
        self._index=0
        self._pending=None
        self._closed=False
        self._previous=reset()
        self._wins=(0,0,0)
        self._seen=0
        self._covered=True

    def abort(self):
        self._pending=None
        self._closed=True

    def issue(self):
        if self._closed or self._pending is not None:
            self.abort()
            raise RuntimeError('closed or unresolved draw')
        if self._index%CHUNK==0:self._previous=reset()
        self._closed=True
        self._pending=Assignment(self._index,(self._index//CHUNK)%6,bool(secrets.randbits(1)))
        self._closed=False
        return self._pending

    def receive(self,assignment,times,*,valid):
        if self._closed or self._pending is None or assignment is not self._pending or valid is not True:
            self.abort()
            raise ValueError('invalid, unchecked or out-of-order receipt')
        self._closed=True
        self._previous,inc=step(self._previous,assignment.candidate,times)
        self._wins=tuple(a+b for a,b in zip(self._wins,inc))
        self._pending=None
        self._seen|=1<<assignment.candidate
        self._index+=1
        if self._index%CHUNK==0:
            self._covered=self._covered and self._seen==3
            self._seen=0
        if self._index in (FIRST,FINAL):
            threshold=GATE[self._index==FINAL]
            flag=min(self._wins)>=threshold
            if flag or self._index==FINAL:
                return dict(n=self._index,wins=self._wins,crossed=flag,coverage=self._covered,
                            supplementary_flag=flag and self._covered)
        self._closed=False
        return None

