"""Conservative per-adapter interpretation of one Windows GPU Engine census.
This diagnostic never supplies an idle verdict or launches work. Keep all old
all-adapter tests. Preserve the complete row dictionary for those tests.
"""
from pathlib import Path
from contextlib import ExitStack
import ctypes as ct,os,math,re,sys,time,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import adapter_match as am
import card_scope as cs
from card_scope import U,P,I,ref,require
# Empirical Windows naming convention, not part of the PDH ABI. Reject changes.
ROW=re.compile(r'pid_([0-9]+)_luid_0x([0-9a-f]{8})_0x([0-9a-f]{8})_phys_([0-9]+)_eng_([0-9]+)_engtype_([a-z0-9_ ]+)')
def instance(key):
    require(type(key) is str and key.isascii() and 0<len(key)<=512,'instance format')
    m=ROW.fullmatch(key.lower())
    require(m is not None,'unknown instance convention')
    pid,physical,engine=map(int,(m[1],m[4],m[5]))
    require(0<pid<2**32 and 0<=physical<32 and 0<=engine<2**32 and
            all(str(x)==s for x,s in zip((pid,physical,engine),(m[1],m[4],m[5]))),'instance index')
    luid=int(m[2]+m[3],16)
    require(luid and m[6].strip()==m[6] and m[6].strip('_ '),'instance label')
    return pid,luid,physical,engine,m[6]
class Value(ct.Structure):
    _fields_=[('status',U),('usage',ct.c_double)]
class Item(ct.Structure):
    _fields_=[('key',P),('value',Value)]
def function(lib,name,*args):
    call=getattr(lib,name);call.argtypes=list(args);call.restype=U
    return call
def query(stack):
    """Prime one independent PDH query. Count and validate before building a dictionary."""
    require(ct.sizeof(Item)==24 and ct.sizeof(Value)==16,'PDH ABI')
    lib=cs.load('pdh.dll')
    q=P();counter=P()
    openq=cs.fn(lib,'PdhOpenQueryW',P,ct.c_size_t,ct.POINTER(P))
    add=cs.fn(lib,'PdhAddEnglishCounterW',P,ct.c_wchar_p,ct.c_size_t,ct.POINTER(P))
    sample=cs.fn(lib,'PdhCollectQueryData',P)
    values=function(lib,'PdhGetFormattedCounterArrayW',P,U,ct.POINTER(U),ct.POINTER(U),P)
    openq(None,0,ref(q));stack.callback(cs.fn(lib,'PdhCloseQuery',P),q)
    add(q,r'\GPU Engine(*)\Utilization Percentage',0,ref(counter))
    sample(q)
    def read():
        sample(q)
        count=U();size=U()
        require(values(counter,0x8200,ref(size),ref(count),None)==0x800007d2 and
                0<size.value<=16*1024**2,'counter size')
        size.value+=1024**2
        blob=ct.create_string_buffer(size.value)
        require(values(counter,0x8200,ref(size),ref(count),blob)==0 and
                0<count.value<=size.value//24 and size.value<=len(blob),'invalid counter array')
        items=ct.cast(blob,ct.POINTER(Item));out={}
        a=ct.addressof(blob);end=a+size.value
        for i in range(count.value):
            r=items[i];addr=r.key
            require(addr and a+24*count.value<=addr<end-1 and addr%2==0,'counter name bounds')
            n=min((end-addr)//2,513)
            raw=ct.wstring_at(addr,n)
            require('\x00' in raw,'counter name length')
            name=raw.split('\x00',1)[0].lower()
            require(name not in out,'duplicate instance')
            out[name]=(r.value.status,r.value.usage)
        return out
    return read
def check(rows,binding,own=None):
    target,known=binding
    require(target in known and type(rows) is dict and rows,'empty or unknown adapter')
    keys=set();witness=set();other=set();labels=0;foreign_labels=0;hot=set();untagged=set()
    for key,(code,x) in rows.items():
        pid,luid,phys,eng,label=instance(key)
        require(luid in known and (luid!=target or phys==0),'adapter or node mismatch')
        k=pid,luid,phys,eng
        require(k not in keys,'ambiguous engine')
        keys.add(k)
        # A more restrictive diagnostic. Even a bad noncompute row invalidates this reading.
        require(type(code) is int and code in (0,1) and type(x) in (float,int) and
                math.isfinite(x) and x>=0,'bad PDH value')
        if pid==own:continue
        tagged='cuda' in label or 'compute' in label
        if luid!=target:
            other.add(k+(label,));foreign_labels+=tagged;continue
        full=k+(label,)
        witness.add(full);labels+=tagged
        if x>=35:
            hot.add(full)
            if not tagged:untagged.add(full)
    require(witness,'no valid target engines')
    return witness,other,labels,foreign_labels,hot,untagged
def compare(a,b,binding,own=None,clients=frozenset()):
    """Intersections refer to actual normalized rows, never just their counts."""
    x=check(a,binding,own);y=check(b,binding,own)
    overlap=x[0]&y[0]
    require(overlap,'no common target engine')
    high=x[4]&y[4]
    same=x[5]&y[5]
    return overlap,dict(target=1,foreign=int(bool(x[1]&y[1])),
          neither_label=int(x[2]==y[2]==0),foreign_label=int(min(x[3],y[3])>0),
          busy=int(bool(high)),busy_without_label=int(bool(same)),
          mining_3d=int(any(k[0] in clients and k[4]=='3d' for k in same)))
class Continuity:
    """Optional additional veto. The existing global external-engine limits still apply."""
    def __init__(self,binding):
        self.binding=binding;self.prev=None;self.failed=True
    def observe(self,a,b,own=None):
        require(self.prev is None or not self.failed,'discontinuous series')
        self.failed=True
        try:
            overlap,_=compare(a,b,self.binding,own)
            require(self.prev is None or overlap&self.prev,'no continuing witness')
        except Exception:
            self.prev=frozenset()
            raise
        self.prev=overlap
        self.failed=False
        return min(len(overlap),2**31-1)
class Process(ct.Structure):
    _fields_=[('size',U),('use',U),('pid',U),('heap',ct.c_size_t),('module',U),
              ('threads',U),('parent',U),('priority',I),('flags',U),('name',ct.c_wchar*260)]
def clients():
    lib=cs.load('kernel32.dll')
    take=lib.CreateToolhelp32Snapshot;take.argtypes=[U,U];take.restype=P
    first=function(lib,'Process32FirstW',P,ct.POINTER(Process))
    more=function(lib,'Process32NextW',P,ct.POINTER(Process))
    handle=take(2,0)
    require(handle and handle!=P(-1).value,'task list')
    try:
        p=Process();p.size=ct.sizeof(Process);found=set()
        require(first(handle,ref(p)),'task list')
        while True:
            if p.name.lower()=='kryptex_peakminer.exe':found.add(p.pid)
            if not more(handle,ref(p)):
                require(ct.GetLastError()==18,'task enumeration')
                break
        return found
    finally:require(function(lib,'CloseHandle',P)(handle),'snapshot cleanup')
def passive(local):
    # Fixed finite observation of an existing workload. Neither creates nor controls it.
    binding=am.bind(local)
    series=Continuity(binding);totals={};previous=None;changes=0
    with ExitStack() as stack:
        q1=query(stack);q2=query(stack)
        for j in range(120):
            time.sleep(.25)
            before=clients()
            a=q1();b=q2()
            common=before&clients()
            overlap,metrics=compare(a,b,binding,os.getpid(),common)
            series.observe(a,b,os.getpid())
            for k,v in metrics.items():totals[k]=totals.get(k,0)+v
            if previous is not None:changes+=overlap!=previous
            previous=overlap
            if j%20==19:require(am.bind(local)==binding,'adapter changed')
    return dict(pairs=120,counts=totals,common_row_continuity=119,row_set_changed=changes>0)
if __name__=='__main__':
    require(sys.flags.isolated and sys.dont_write_bytecode and len(sys.argv)==3 and sys.argv[1]=='--observe','observation only')
    print(json.dumps(passive(Path(sys.argv[2])),sort_keys=True))
