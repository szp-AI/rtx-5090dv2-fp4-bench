"""Bound the worst gap for the family of additive twelve-phase schedules used here."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from rotate119 import Q,need
def positions(d,phase):
    return [s+12*((-k)%d) for s,k in enumerate(phase)]
def solve(d,maximum,bound):
    # A single residue is visited once in every phase modulo 12.
    # Adding a constant to all phases only changes the name of that residue.
    length=d*12
    target=[-1]*12;target[0]=0
    found=[]
    def walk(step,last):
        if step==12:
            if not 6<=length-last<=maximum:return
            if d==30 and any((target[k+6]-target[k])%length!=186 for k in range(6)):return
            offsets=[(-(a//12))%d for a in target]
            need(positions(d,offsets)==target,'inverse')
            found.append(offsets)
            return
        remaining=12-step
        low=max(last+6,length-maximum*remaining)
        high=min(last+maximum,length-6*remaining)
        for a in range(low,high+1):
            s=a%12
            if target[s]>=0:continue
            peer=(s+6)%12
            prior=target[peer]
            if prior<0 and length-a<6*(d-bound):continue
            if prior>=0 and abs(a-prior-6*d)>6*bound:continue
            target[s]=a
            walk(step+1,a)
            target[s]=-1
    walk(1,0)
    return found
def run():
    for m,trial,limit,count in [(1,33,1,3),(3,13,3,60)]:
        d=30//m
        need(not solve(d,trial-1,limit),'tighter bound')
        best=solve(d,trial,limit)
        need(len(best)==count and [z%d for z in Q[m]] in best,'selected schedule')
        print('tap'+str(m),'maximum gap',trial,'feasible normalized tables',len(best))
    need(all(Q[6][i]%5==(3*i)%5 for i in range(12)),'all five residues')
    need(all((i//12+Q[6][i%12])%5==(3*i)%5 for i in range(360)),'uniform tap6')
if __name__=='__main__':run()
