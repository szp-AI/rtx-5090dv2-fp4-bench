"""Small static interpreter for the pinned even/16 disassemblies only.

Integer addresses are uint64 vectors. Register data are LOAD provenance,
zero or a history of OMMA producers. No emulation of FP or GPU timing.
"""
from collections import Counter, defaultdict
from hashlib import sha256
import re

import numpy as np

U=np.uint64
MASK=U(0xffffffff)
ZERO=U(0)
N=43520
MMA='OMMA.SF.SP.168128.F32.E2M1.E2M1.E8.4X'
GUARD='90b9121709905c9f848ee5a7a5936771555cf56fce38bc7f244209fb5c3fdc5c'


def check(ok,msg):
    if not ok:
        raise ValueError(msg)


def nth(r,h):
    key='UR' if r.startswith('UR') else 'R'
    return key+str(int(r[len(key):])+h)


def decode(lines):
    check(sha256('\n'.join(lines[:26]).encode('ascii')).hexdigest()==GUARD,'entry guard')
    begin=next(i for i,s in enumerate(lines) if s.startswith('BRA.U '))
    check(begin in (607,608),'unexpected backedge')
    loop=begin-391
    init=loop-49
    check(lines[42]=='ISETP.NE.U32.AND P0, PT, R76, 0x1, PT' and
          lines[112]==f'@P0 BRA {hex(init*16)}' and
          lines[init-1]==f'BRA {hex((begin+1)*16)}' and
          lines[loop-1]=='UMOV UR4, URZ' and
          lines[begin]==f'BRA.U UP0, {hex(loop*16)}','control flow')
    control=[x for x in lines[loop:begin] if not x.startswith((MMA+' ','MOV '))]
    pad='@!UPT UIADD3 URZ, UPT, UPT, URZ, URZ, URZ'
    check(control==['UIADD3 UR4, UPT, UPT, UR4, 0x10, URZ',
                    'UISETP.NE.U32.AND UP0, UPT, UR4, 0x10000, UPT',pad,pad],
          'counter')
    check(lines[init-3:init-1]==[pad,pad] and
          all(re.fullmatch(r'CS2R R\d+, SRZ',s) for s in lines[init:loop-1]),'zero path')
    end=lines.index('EXIT',begin+1)
    ins=[]
    for pc,s in enumerate(lines):
        op,_,tail=s.replace('.reuse','').partition(' ')
        ins.append((pc,op,tail.split(', ')))
    return (ins[26:112],ins[113:init-3],ins[init:loop-1],
            ins[loop:begin],ins[begin+1:end])


class Trace:
    def __init__(self,thread,block,carry):
        self.thread=thread
        self.block=U(block)
        self.reg={'RZ':ZERO,'URZ':ZERO,'R3':self.block}
        self.load={}
        self.store=[]
        lo=0xffffff00 if carry else 0x20000
        self.base={k:U(v+lo) for k,v in
                   [(0x380,0x1100000000),(0x388,0x2700000000),(0x390,0x3b00000000)]}

    def read(self,r):
        if r.startswith(('0x','-0x')):
            return U(int(r,16)&0xffffffff)
        v=self.reg[r]
        check(not isinstance(v,tuple),'address read from data')
        return v

    def wide(self,r):
        if r=='RZ':
            return ZERO
        return self.read(r)|(self.read(nth(r,1))<<U(32))

    def put64(self,d,x):
        self.reg[d]=x&MASK
        self.reg[nth(d,1)]=x>>U(32)

    def address(self,operand,key):
        m=re.fullmatch(r'desc\[UR6\]\[(R\d+)\.64(?:\+(0x[0-9a-f]+))?\]',operand)
        check(m and self.reg.get('UR6')==('descriptor',),'memory form')
        addr=self.wide(m[1])+U(int(m[2] or '0',16))
        delta=addr-self.base[key]
        limit={0x380:510*48*32*16,0x388:510*9*4,0x390:510*8192*4}[key]
        align=16 if key==0x380 else 4
        check(np.all((delta<limit)&((delta%U(align))==0)),'address range/alignment')
        return delta.astype('<u4')

    def integer(self,seq):
        reg=self.reg
        get=self.read
        for pc,op,args in seq:
            d,*a=args
            if op=='S2R' and a==['SR_TID.X']:
                reg[d]=self.thread%self.block
            elif op=='S2UR' and a==['SR_CTAID.X']:
                reg[d]=self.thread//self.block
            elif op=='LDC' and a==['c[0x0][0x360]']:
                reg[d]=self.block
            elif op in ('LDC.64','LDCU.64'):
                m=re.fullmatch(r'c\[0x0\]\[(0x[0-9a-f]+)\]',a[0])
                check(m,'constant')
                loc=int(m[1],16)
                if loc==0x358:
                    reg[d]=('descriptor',)
                    reg[nth(d,1)]=('descriptor_high',)
                else:
                    self.put64(d,self.base[loc])
            elif op=='ISETP.NE.U32.AND' and pc==42:
                continue  # Branch chosen by the caller after checking both paths.
            elif op=='MOV':
                reg[d]=reg[a[0]]
            elif op in ('IMAD','IMAD.SHL.U32'):
                reg[d]=(get(a[0])*get(a[1])+get(a[2]))&MASK
            elif op=='IMAD.WIDE.U32':
                self.put64(d,get(a[0])*get(a[1])+self.wide(a[2]))
            elif op=='IADD':
                reg[d]=(get(a[0])+get(a[1]))&MASK
            elif op=='IADD.64':
                self.put64(d,self.wide(a[0])+self.wide(a[1]))
            elif op=='LOP3.LUT':
                x,y,z=map(get,a[:3])
                check(a[4]=='!PT' and a[3] in ('0xf8','0xfc','0xc0'),'LUT')
                reg[d]=x|(y&z) if a[3]=='0xf8' else (x|y if a[3]=='0xfc' else x&y)
            elif op=='SHF.R.U32.HI' and a[0]=='RZ':
                reg[d]=get(a[2])>>get(a[1])
            elif op=='LEA':
                check(a[3]=='0x2','LEA shift')
                low=((get(a[1])<<U(2))&MASK)+get(a[2])
                reg[d]=low&MASK
                reg[a[0]]=low>>U(32)
            elif op in ('LEA.HI','LEA.HI.X'):
                shift=get(a[3])
                upper=(get(a[0])>>(U(32)-shift))|(get(a[2])<<shift)
                carry=get(a[4]) if op.endswith('.X') else ZERO
                reg[d]=(upper+get(a[1])+carry)&MASK
            elif op in ('LDG.E.128.CONSTANT','LDG.E.CONSTANT'):
                vector=op=='LDG.E.128.CONSTANT'
                self.load[pc]=self.address(a[0],0x380 if vector else 0x388)
                for h in range(4 if vector else 1):
                    reg[nth(d,h)]=('load',pc,h,vector)
            elif op=='STG.E':
                addr=self.address(d,0x390)
                v=reg[a[0]]
                check(isinstance(v,tuple) and v[0]=='chain','store source')
                self.store.append((addr,v[1],v[2]))
            else:
                raise ValueError('unsupported address instruction')

    def origin(self,r,vec):
        v=self.reg[r]
        check(isinstance(v,tuple) and v==('load',v[1],0,vec),'wrong load type')
        if vec:
            for h in range(1,4):
                check(self.reg[nth(r,h)]==('load',v[1],h,True),'split vector')
        return v[1]

    def matrix(self,seq):
        for pc,op,args in seq:
            if op=='MOV':
                self.reg[args[0]]=self.reg[args[1]]
            elif op=='CS2R':
                self.reg[args[0]]=self.reg[nth(args[0],1)]=ZERO
            elif op==MMA:
                d,a,b,c,m,s,z,k=args
                check(z=='URZ' and k=='0x0' and int(m[1:])%2==0,'OMMA selectors')
                inputs=(self.origin(a,True),self.origin(b,True),self.origin(m,False),
                        self.origin(nth(m,1),False),self.origin(s,False))
                group=[self.reg[nth(c,h)] for h in range(4)] if c!='RZ' else [ZERO]*4
                if isinstance(group[0],tuple):
                    hist=group[0][2]
                    check(hist[0][1:]==inputs and
                          all(v==('chain',h,hist) for h,v in enumerate(group)),
                          'changed operand or mixed partial sum')
                else:
                    check(all(isinstance(v,U) and v==0 for v in group),'nonzero seed')
                    hist=()
                history=((pc,*inputs),)+hist
                for h in range(4):
                    self.reg[nth(d,h)]=('chain',h,history)
            else:
                check(op in ('UIADD3','UISETP.NE.U32.AND','@!UPT'),'unknown producer')

    def provenance(self,rounds):
        counts=Counter(pc for _,_,hist in self.store for pc,*_ in hist)
        check(len(self.load)==27 and len(self.store)==96 and
              all(len(h)==rounds for _,_,h in self.store) and
              len(counts)==(384 if rounds==32 else 48) and
              set(counts.values())=={8 if rounds==32 else 4},'producer coverage')
        return [[h,[list(row) for row in hist]] for _,h,hist in self.store]

    def mapping(self,probe):
        # Canonical representation shared with the independent output-first walk.
        # The probe operands must be checked separately BEFORE normalisation.
        data=np.empty((len(self.thread),96,6),dtype='<u4')
        for j,(out,h,hist) in enumerate(self.store):
            a,b,m,sa,sb=(self.load[p] for p in hist[0][1:])
            panel=m//36
            scale=panel*36+32
            other=(panel//3*3+(panel+1)%3)*36+32
            check(np.array_equal(sa,other if probe==0 else scale) and
                  np.array_equal(sb,other if probe==1 else scale),'wrong scale route')
            data[:,j,:]=np.column_stack((a,b,m,scale,out,np.full(len(out),h,dtype='<u4')))
        order=np.argsort(data[:,:,4],axis=1)
        return np.take_along_axis(data,order[:,:,None],axis=1)

    def paths(self,parts):
        pre,short,seed,loop,tail=parts
        self.integer(pre)
        before=self.reg.copy()
        self.matrix(short)
        self.integer(tail)
        small=self.provenance(2)
        short_result=[(out,h,hist[0][1:]) for out,h,hist in self.store]
        self.store=[]
        self.reg=before
        self.matrix(seed)
        self.matrix(loop)
        self.matrix(loop)
        self.integer(tail)
        full=self.provenance(32)
        check(all(h==w and hist[0][1:]==origin and np.array_equal(out,addr)
                  for (out,h,hist),(addr,w,origin) in zip(self.store,short_result)),
              'layout/main routing disagreement')
        return dict(layout=small,main=full)


def schedule(lines,trace):
    by_source=defaultdict(list)
    by_pc={}
    hot=[]
    other_max=0
    b_flags=0
    locations={}
    for addr,h,hist in trace.store:
        if h==0:
            pos=int(addr[0])//4%24576
            locations[hist[0][1:]]=8*(pos//8192)+4*(pos//1024%2)+(pos%64)//8
            for pc,*key in hist[:16]:
                check(pc not in by_pc,'repeated PC')
                by_pc[pc]=tuple(key)
    check(len(by_pc)==384,'missing OMMA')
    flags=[]
    operands=[]
    for i,pc in enumerate(sorted(by_pc)):
        key=by_pc[pc]
        by_source[key].append(i)
        operands.append(key)
        parts=lines[pc].split(', ')
        check(all('.reuse' not in x for i,x in enumerate(parts) if i not in (2,5)),'unexpected hint')
        flags.append('.reuse' in parts[5])
        b_flags+=int('.reuse' in parts[2])
    check(len(by_source)==24 and all(len(v)==16 for v in by_source.values()),'fragment count')
    gaps=[]
    for key,seq in by_source.items():
        g=[y-x for x,y in zip(seq,seq[1:]+[seq[0]+384])]
        panel=int(trace.load[key[2]][0])//36%3
        short=sum(d<=4 for d in g)
        gaps.append((panel,min(g),max(g),short))
        if short:
            hot.append([locations[key],short,max(g)])
        else:
            other_max=max(other_max,max(g))
    check(list(locations.values())==list(range(24)),'fragment locations')
    same=[sum(row[j]==operands[(i+1)%384][j] for i,row in enumerate(operands))
          for j in range(5)]
    check(same[2]==same[0] and same[3]==same[4],'panel identity')
    return dict(scale_reuse_flags=sum(flags),B_reuse_flags=b_flags,
                adjacent_same_A_B_meta_sa_sb=same,
                fragment_short_count_max=sorted(hot),max_other=other_max,
                flagged_same_next=sum(flag and operands[i][4]==operands[(i+1)%384][4]
                                      for i,flag in enumerate(flags)),
                panels=[dict(short_edges=sum(v[3] for v in gaps if v[0]==p),
                             affected_chains=sum(v[3]>0 for v in gaps if v[0]==p),
                             longest=max(v[2] for v in gaps if v[0]==p)) for p in range(3)])
