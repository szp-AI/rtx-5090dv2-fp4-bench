"""Bound a five-stream schedule against upload, return, wait and joined-packet clocks."""
from pathlib import Path
from hashlib import sha256
from struct import pack
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from base145 import need,sub,nat,t,f,p,old
S,J=24,25
PAD=2000000
def ordered(rows,stamps,host):
    # R74 host discipline. The single compute-stream fence is replaced by fit().
    begin,boot,drain,close,end=stamps
    need(all(nat(tick) for tick in stamps) and 0<begin<boot<drain<=close<=end<(f.SECONDS+40)*f.NS,'work scope')
    prev=download=compare=signed=boot
    n=len(rows)
    for i,row in enumerate(rows):
        need(type(row) is list and len(row)==14 and all(nat(x) for x in row),'clock values')
        a,b,c,r,z,h,y,j,u,q,v,d,w,duration=row
        need(prev<=a<b<=c<=r<=h<=y<=j<=drain and c<=z<=h,'host order')
        need(download<=z and compare<=h and signed<=j,'reader order')
        if i>=f.D:need(rows[i-f.D][7]<=a,'overwrite')
        if i>=f.FLIGHT:need(rows[i-f.FLIGHT][6]<=a,'flight limit')
        if i+f.FLIGHT<=n:need(rows[i+f.FLIGHT-1][3]<=h,'queue depth')
        if i+1<n:need(rows[i+1][2]<=z<=rows[i+1][3],'deferred return')
        else:need(r<=z<=rows[i-2][5],'tail return')
        if host:need(not any(row[8:]),'host-only')
        else:
            need(min(u,v,w)>0 and 0<duration<f.NS and max(u,q,v,d,w)<f.NS,'device span')
            need(abs(u+q+v+d+w-duration)<=6000 and duration*999<=1000*(h-b)+PAD,'clock spread')
            need(all(not x or t.ms137.possible(x) for x in row[8:]),'event representation')
        prev,download,compare,signed=r,z,y,j
    need(rows[-1][7]<=drain and rows[-1][5]<close,'final receipt')
def edges(rows,i,total,spans):
    # Six consecutive positions per lane (upload, computation, return), followed by S,J.
    d=[(S,J,total)]
    order=[(1,S),(3,14),(15,20),(9,J),(21,J)]
    for j,v in enumerate(spans):
        x=j*6
        dt=rows[i+j][8:]
        need(v[2]==dt[2],'same computation')
        d.extend((x+k,x+k+1,dt[k]) for k in range(5))
        d.extend(((x,x+5,dt[5]),(S,x+2,v[0]),(S,x+3,v[1]),(x+2,x+3,v[2]),(x+3,J,v[3])))
        if j:order.extend(((x-5,x),(x-1,x+4)))
    need(len(d)==41,'interval count')
    return d,order
def earliest(x,d,order,rate):
    # Each edge is a lower bound on a difference in integer picoseconds.
    arcs=[]
    for j,k,v in d:
        arcs.append((j,k,max(0,(1000-rate)*v-PAD)))
        arcs.append((k,j,-(1000+rate)*v-PAD))
    arcs.extend((j,k,0) for j,k in order)
    for _ in range(26):
        changed=False
        for j,k,offset in arcs:
            candidate=x[j]+offset
            if candidate>x[k]:x[k]=candidate;changed=True
        if not changed:return x
    raise ValueError('incompatible interval cycle')
def fit(rows,stop,packets,tag):
    need(tag in p.HIGH and type(packets) is list and len(rows)==4*len(packets)>0,'packets')
    need(nat(stop) and rows[-1][3]<=stop<=rows[-1][4],'last decision')
    prior=[0,0,0]
    fingerprint=sha256()
    gaps=[];low=high=duration=0
    for m,packet in enumerate(packets):
        i=4*m
        need(type(packet) is list and len(packet)==2,'packet')
        total,spans=packet
        bounds=sub.consistency('P/'+tag,total,spans)
        low+=bounds[0];high+=bounds[1];duration+=total
        d,order=edges(rows,i,total,spans)
        # All elapsed times arise on the device. First require a common local
        # clock without a rate allowance, including both copy streams.
        earliest([0]*26,d,order,0)
        x=[0]*26
        for j in range(4):
            k=i+j
            x[6*j]=rows[k][1]*1000
            x[6*j+4]=(rows[k+1][2] if k+1<len(rows) else stop)*1000
        for j,q in zip((0,4,S),prior):x[j]=max(x[j],q)
        # Only forward edges cross packet boundaries. The componentwise earliest
        # assignment minimizes every deadline and every carry into the next packet.
        earliest(x,d,order,1)
        for j in range(4):
            final=x[6*j+5]
            if j==3:final=max(final,x[J])
            slack=rows[i+j][5]*1000-final
            need(slack>=0,'host wait deadline')
            gaps.append(slack)
        need(all(nat(q) for q in x),'exact integer range')
        fingerprint.update(pack('<26q',*x))
        prior=x[19],x[23],x[J]
    least=min(gaps)
    return dict(packets=len(packets),intervals=41*len(packets),witness=fingerprint.hexdigest(),
                tightest_ps=least,position=gaps.index(least),joined_ns=duration,envelope_bounds_ns=[low,high])
