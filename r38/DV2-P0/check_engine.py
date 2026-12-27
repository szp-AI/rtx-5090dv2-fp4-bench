"""Read only Windows GPU usage counters. Do not store or print process details."""
import sys,time,math,ctypes as c,os,re,json
from collections import Counter
from pathlib import Path
from contextlib import ExitStack
sys.path.insert(0,str(Path(__file__).resolve().parent))
from quiet import SYS,U,J,P,ref,need,Item

def reader(es):
    pdh=c.WinDLL(str(SYS/'pdh.dll'))
    q=P();counter=P()
    need(pdh.PdhOpenQueryW(None,U(0),ref(q))==0,'open')
    es.callback(pdh.PdhCloseQuery,q)
    need(pdh.PdhAddEnglishCounterW(q,r'\GPU Engine(*)\Utilization Percentage',U(0),ref(counter))==0,'counter')
    def sample():
        need(pdh.PdhCollectQueryData(q)==0,'sample')
        length,n=J(),J()
        fn=pdh.PdhGetFormattedCounterArrayW
        fmt=0x8200
        need(fn(counter,fmt,ref(length),ref(n),None)&0xffffffff==0x800007d2 and
             0<length.value<16*1024*1024,'size')
        length.value+=1024*1024
        buf=c.create_string_buffer(length.value)
        rc=fn(counter,fmt,ref(length),ref(n),buf)&0xffffffff
        need(rc==0 and 0<n.value<=len(buf)//c.sizeof(Item),'read '+hex(rc)+' rows '+str(n.value))
        rows=c.cast(buf,c.POINTER(Item))
        result={}
        for i in range(n.value):
            r=rows[i]
            key=r.name.lower()
            m=re.match(r'pid_(\d+)_',key)
            need(m,'engine')
            if int(m[1])==os.getpid():continue
            result[key]=(r.val.status,r.val.v)
        return result
    need(pdh.PdhCollectQueryData(q)==0,'priming')
    return sample

def main():
    history={}
    last_bad=set()
    verdict=Counter()
    begin=time.monotonic()
    with ExitStack() as es:
        poll=reader(es)
        for n in range(800):
            time.sleep(.22)
            try:now=poll()
            except RuntimeError as ex:
                print('PDH',round(time.monotonic()-begin,2),str(ex),flush=True)
                continue
            bad=set()
            delta=Counter()
            for k,(status,v) in now.items():
                if status not in (0,1) or not math.isfinite(v) or v<0:
                    why=(hex(status),'new' if k not in history else 'repeat' if k in last_bad else 'existing',
                         'compute' if ('compute' in k or 'cuda' in k) else 'other',
                         'finite' if math.isfinite(v) else 'nonfinite','negative' if v<0 else 'nonnegative')
                    bad.add(k)
                    delta[why]+=1
            verdict.update(delta)
            if delta:print('exception',round(time.monotonic()-begin,2),list(delta.items()),flush=True)
            if last_bad:print('next',len(last_bad&bad),len(last_bad-set(now)),len(last_bad&set(now)-bad),flush=True)
            history=now
            last_bad=bad
    print('800 attempts',round(time.monotonic()-begin,2),list(verdict.items()),flush=True)
if __name__=='__main__':main()
