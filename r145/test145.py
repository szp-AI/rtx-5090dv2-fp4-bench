"""Five explicitly synthetic documents. No GPU initialization or storage of device credentials."""
from pathlib import Path
from base64 import b64encode
from copy import deepcopy
import gzip,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from base145 import f,old,p,a,profile,sha,enc,load,need
from fixture145 import KEY,prepare,read,cases,ns,audit,clock
def reject(fn):
    try:fn()
    except (ValueError,AssertionError,IndexError,KeyError,TypeError):return 1
    raise RuntimeError('accepted an altered observation')
def cross(doc):
    # Two individually valid packets. The first join leaves too little time for row four.
    s=doc['segment'];r=deepcopy(s['rows'][:8]);data=deepcopy(doc['packets'][:2])
    data[0][0]=ns(data[0][0]+36000000)
    for x in data[0][1]:x[3]=ns(x[3]+36000000)
    r[4][5]=r[4][0]+66000000
    return r,data
def faults(doc,logs,q):
    s=doc['segment'];v=s['rows'];d=doc['packets']
    stamp=[s[k+'_ns'] for k in ('start','boot','drain','close','end')]
    stop=s['decisions'][-1];name=q['profile']['candidate']
    n=0
    def damage(record,k,value,check):
        nonlocal n
        old=record[k];record[k]=value
        try:n+=reject(check)
        finally:record[k]=old
    for i in [0,4,8,12,1024,2044]:
        rows=v[i:i+4];packet=d[i//4]
        run=lambda:clock.fit(rows,rows[3][3],[packet],name)
        run()
        for row in rows:
            for k in range(8,14):damage(row,k,row[k]+1000000,run)
        damage(packet,0,packet[0]+1000000,run)
        for w in packet[1]:
            for k in range(4):damage(w,k,w[k]+1000000,run)
        damage(rows[0],5,rows[0][1]+1,run)
        damage(packet[1],2,packet[1][0],run)
        damage(packet,0,True,run)
        damage(packet[1][1],0,-1,run)
        for row in rows:
            for k in range(8):
                damage(row,k,-1,lambda:clock.ordered(v,stamp,False))
    r,packets=cross(doc)
    changed=r+v[8:]
    clock.ordered(changed,stamp,False)
    for k in (0,4):clock.fit(r[k:k+4],r[k+3][3],[packets[k//4]],name)
    n+=reject(lambda:clock.fit(r,r[-1][3],packets,name))
    n+=reject(lambda:clock.fit(v,stop,d[:-1],name))
    n+=reject(lambda:clock.fit(v,stop,d,'q0'))
    n+=reject(lambda:clock.fit(v,v[-1][4]+1,d,name))
    run=lambda:read(doc,logs,q)
    for key,val in dict(series='unrelated',tag='both',kind='device',complete=False,negative=25,
         blocks={'a60':1,'q0':2},launches=2047,pilot='extra',identity=None,selection=None).items():damage(doc,key,val,run)
    for key,val in dict(words=1,units=1,guards=1,record_hash='00',errors=1,page_hashes=[]).items():damage(s,key,val,run)
    damage(s['decisions'],-1,v[-1][3]-1,run)
    damage(doc['identity'],'management',1,run)
    damage(doc['samples'][0],'limit',435,run)
    n+=reject(lambda:audit.check(doc,logs,q,KEY))
    n+=reject(lambda:read(doc,logs[::-1],q))
    return n,[r,packets]
def main():
    need(sys.argv[1:] in ([],['--pipe']),'arguments')
    key=load()
    vals=[]
    for i,(doc,fake,q,result) in enumerate(cases()):
        if not i:count,counterexample=faults(doc,fake,q);pilot=result
        if i>=3:
            want=i==4
            tab=result['windows'][-1]
            need(result['duration_pass'] is result['all_1800s'] is want and tab['required']==86079
                 and tab['smallest']==(86093 if want else 86077) and tab['origins']==(60446992 if want else 60444110),
                 'simulation edge')
            count+=reject(lambda:read(doc,fake,q,dict(pilot,source='00')))
            count+=reject(lambda:read(doc,fake,q,dict(pilot,qualified=False)))
        if len(sys.argv)>1:
            data=gzip.compress(enc(doc),compresslevel=1,mtime=0)
            vals.append([b64encode(data).decode(),q,result])
    if len(sys.argv)>1:print(enc(['simulated only',key,KEY,count,counterexample,vals]).decode())
    else:print('Synthetic pilot x3 and duration x2. Rejected',count,'mutations')
if __name__=='__main__':main()
