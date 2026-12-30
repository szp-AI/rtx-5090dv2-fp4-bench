"""Recompute the expected transcript, reject altered fixture and flow records."""
from pathlib import Path
import sys,json,copy,base64,re
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
import basis as b,basis_host as host
from stream_protocol import need,sha,read,WORDS

def transcript():
    lines=[]
    for i in range(2):
        for samples in [1,16384,32768]:
            for k in range(4):
                if samples==16384 and k!=0:continue
                for mode in range(3 if samples==32768 else 1):
                    widths=[128] if k==0 else [256] if k==1 or mode else [64,128,256,512]
                    errors=([3133440,2088960,1392640,2088960][k]if mode==1 else i*WORDS if mode==2 else 0)
                    for width in widths:lines.append(f'{k} {width} {samples} {mode} {errors} {errors}')
    need(len(lines)==58,'complete matrix')
    return '\n'.join(lines+['HOST ONLY PASS'])+'\n'

def receipt(data):
    need(data==transcript(),'test result')
    need(sha(data.encode('ascii'))=='84f18de019da0f7db82b938b1eaff6843bd14d8e82276c8ee2ef0d9b295d5e2f','test id')

count=0
def reject(f,*args):
    global count
    try:f(*args)
    except ValueError:count+=1
    else:raise AssertionError('accepted bad test')
def main():
    need(sha(host.emit())=='f2ddc83fab444fbc7f5d7b3be7f2c0924a5308e11c40db9b9e76f7cd5ffa6ea5','emitter identity')
    data=transcript();receipt(data)
    reject(receipt,data.replace('3133440','0',1));reject(receipt,data.split('\n',1)[1])
    reject(receipt,data.replace('128','512',1))
    for i,(f,_,_)in enumerate(host.FIXED):
        text=(ROOT/f).read_text('ascii')
        reject(host.embed,i,text.replace('0x7654','0x7655',1))
        reject(host.embed,i,text.replace('8192','8191',1))
    for n in (2,4):
        rows=[(32+4*j,4*(j//n),16+4*(j%n),32+4*j,112,113)for j in range(n*n)]
        seq=[st for _ in range(256//len(rows)) for st in rows]
        def op(r):return b.st.MMA+' '+', '.join('R'+str(x)for x in r)+', URZ, 0x0'
        v=list(map(op,seq));need(b.flow(v,n)['actual']==[[n*n,256]],'synthetic')
        reject(b.flow,['MOV R4, R1']+v,n);reject(b.flow,v[1:],n)
        reject(b.flow,[v[0].replace('R32','R36',1)]+v[1:],n)
        reject(b.flow,[v[0].replace('R112','R4',1)]+v[1:],n)
        reject(b.flow,[v[0].replace('R0,','R4,',1)]+v[1:],n)
    if len(sys.argv)>1:
        source=read(Path(sys.argv[1]))
        for key in b.CHOICES:
            d=source[key];tag=key.split('_')[0];src=source[tag+'_0_0_0'][0]
            need(b.inspect(key,d,src)==read(b.FILE)['rows'][key],'good row')
            for i,x,y in [(0,'0x7654','0x7655'),(3,'0x7654','0x7655'),(3,'OMMA.','OTHER.'),
                          (3,'STG.E ','STL.E '),(3,'LDG.E.128','LDG.E.64')]:
                z=copy.deepcopy(d);need(x in z[i],'fixture');z[i]=z[i].replace(x,y,1)
                reject(b.inspect,key,z,src)
            z=copy.deepcopy(d);t=base64.b64decode(z[2]);z[2]=base64.b64encode(t[:-1]+bytes([t[-1]^1]))
            reject(b.inspect,key,z,src)
    if len(sys.argv)>2:receipt(Path(sys.argv[2]).read_text('ascii'))
    print('Rejected',count,'changes. Host check covers 42 clean and 16 fault cases.')
if __name__=='__main__':main()
