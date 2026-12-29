"""Replay only a sealed evidence set. No driver or measurement APIs are used."""
from pathlib import Path
from hashlib import sha256
import json,gzip,sys
folder=Path(__file__).resolve().parent
sys.path.insert(0,str(folder))
def check(x,m):
    if not x:raise ValueError(m)
def seal():
    files=set()
    for line in (folder/'SHA256SUMS').read_text('ascii').splitlines():
        desired,name=line.split('  ')
        f=folder/name
        check(name==Path(name).name and name not in files and f.is_file() and not f.is_symlink(),'name')
        check(sha256(f.read_bytes()).hexdigest()==desired,'file digest '+name)
        files.add(name)
    check(files=={p.name for p in folder.iterdir() if p.is_file()}-{'SHA256SUMS'},'coverage')
def main():
    check(len(sys.argv) in (1,3),'use zero or two original numeric manifests')
    seal()
    import plan74 as p,review74 as a,parts74 as transport
    index=json.loads((folder/'catalog74.json').read_bytes())
    output=json.loads((folder/'analysis74.json').read_bytes())
    check(set(output)==set(index)==set(transport.TAGS),'both captures')
    policy=p.rule(p.choose())
    check((folder/'policy74.json').read_bytes()==p.enc(policy)+b'\n','policy')
    refs=p.manifests(sys.argv[1:]) if len(sys.argv)>1 else None
    for k in transport.TAGS:
        b=transport.unpack(index[k],k)
        doc=transport.unpack_data(b);v=doc['segment']
        result=output[k];shots=v['units'];dt=v['end_ns']-v['start_ns'];timed=k=='duration'
        check(doc['series']==p.hexof(p.enc(policy)) and result['source']==p.hexof(b),'hashes')
        check(v['guards'] and v['errors']==0 and v['words']==shots*p.W and len(v['rows'])==shots,'numerical records')
        check(len(v['page_hashes'])*16==shots,'receipt coverage')
        times=[v[x+'_ns'] for x in ['start','boot','drain','close','end']]
        a.validate(v['rows'],times,True,False)
        a.boundaries(v,k)
        monitor=a.guard(doc,v)
        q=monitor['energy']
        eligible=q['consistent'] is True and q['enough_coverage'] is True and monitor['max_gap_ns']<=p.NS
        check(result['monitor']==monitor and result['ready']==eligible and eligible,'meter')
        event=sum(row[10] for row in v['rows'])
        check(result['event_ns']==event and result['ns']==dt and
            result['wall_TOPS']==a.rate(shots,dt) and result['kernel_TOPS']==a.rate(shots,event),'rates')
        check(result['shots']==shots and result['words']==shots*p.W and result['record']==v['record_hash'] and
            result['groups']==shots//16 and result['required']==a.floor_req(dt),'work')
        if timed:
            check(doc['pilot']==output['pilot']['source'] and result['pilot']==doc['pilot'],'qualification')
            positions=[row[7]-times[0] for row in v['rows']]
            check(result['windows']==[a.window(positions,dt,n) for n in policy['windows_ms']],'sliding windows')
            check(result['duration_pass']==(eligible and shots*p.OPS>=dt*1000*p.TARGET),'elapsed verdict')
        else:check(result['duration_pass'] is None and result['pilot'] is None,'pilot')
        if refs is not None:check(p.enc(a.evaluate(b,refs))==p.enc(result),'manifest reconstruction')
        print('R74',k,shots,dt,result['wall_TOPS'],result['duration_pass'])
    print('Original synthetic receipt reconstruction complete.' if refs else
        'Timing, ordering, sensor and record checks only. Original numerical manifests were not supplied.')
if __name__=='__main__':main()
