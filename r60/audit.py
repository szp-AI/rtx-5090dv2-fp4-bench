"""Check certificates offline. No vendor library, third party package or GPU."""
from pathlib import Path
import sys,json,gzip,hashlib
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base))
from screen60 import exact,need,sha,generate
import rebuild,issue,hostplan,single,four60
digests={'issue.json.gz':'e230a854cd6f1dad06279a7cdabe242ec256a1fbc0a1aa1e936e4537abe3871a',
 'host.json.gz':'7555d8be6084bdda300de1222c3253495a5443959c7a8b3c2a7003317b77ba12',
 'compiled.json.gz':'5ea6ffbd4664b0abc3db116f4ade3ed19acf20347f4fa1cc0e4ec44d0d85e886',
 'oracle.json':'2371922506a45f1651e3f747526d0a6f84b915a6d3b55051646a6d7a45f30326',
 'ref510.json':'4d9dd0738bfd4984601fe19629d224e516c8902cf0f667f3f7a7f09b16c98304'}
def get(n):
    b=exact(base/n,digests[n])
    return json.loads(gzip.decompress(b) if n.endswith('.gz') else b)
def waves():
    return json.loads(gzip.decompress(exact(base.parent/'r38/g1/wave01/waves.json.gz',
        'd815c0bb6d2d1b80a157363a758f90e1ac6c5cc8e3bccc19bf61dfe40936324c')))
def old(w,tag,record):
    entry=w['images'][tag]
    need(all(record[k]==entry[k] for k in ('registers','unit_sha256','ptx_sha256','cubin_sha256','loads','stores','stack')),'old image')
    layout=entry['layout']
    body=record['loops'][0];warps=layout['grid']*layout['nt']//32
    total=layout['omma'];units=total//body['mma'];per=units//warps
    need(0==layout['qmma'] and per*warps*body['mma']==total==2139095040 and total*32768==layout['ops'],'old volume')
    need(body['mma']==128 and body['pads']==(65 if tag=='O2' else 2),'predication')
    plan=[r for r in w['rows'] if r['phase']=='occupancy']
    proxy=[]
    for i,row in enumerate(plan):
        if row['tag']!=tag:continue
        n4=w['ranges']['occupancy']['raw'][i]['counters'][4]*4
        need(int(n4)==n4 and n4>total,'activity')
        proxy.append(int(n4))
    rows=[r for r in w['rows'] if r['phase']=='screen' and r['tag']==tag]
    need(len(proxy)==2 and len(rows)==4 and all(x['errors']==0 and x['canaries'] and x['count']==4 for x in rows),'old screen')
    ns=sum(x['wall_ns'] for x in rows)
    return dict(warps=warps,loop_iterations=per,tensor=total,model_sites=units*body['count'],
        model_dummy=units*body['pads'],model_other=units*body['other'],four_I=proxy,
        timing_keys=[r['key'] for r in rows],ns=ns,measured_TOPS=16*layout['ops']/(ns*1000))
def eligible(r):
    return r['registers']<=40 and all(r[k]==0 for k in ('loads','stores','stack'))
def retained(rows,small):
    keep=[r for r in rows if eligible(r)]
    expect=set()
    for r in keep:
        item=r['case']
        w,u,s=item if small else (item[0],item[2],item[4])
        if not small:need(item==[w,48//w,u,'paired',s,'-O3'],'large candidate')
        need(r['registers']==40 and w in (4,8,16) and u in (32,64,128) and s==('0132' if w==4 else '0321'),'selection')
        need(len(r['loops'])==1,'single loop')
        body=r['loops'][0]
        need((body['mma'],body['other'],body['pads'],len(set(body['destinations'])))==(4*u,4,3,4),'main loop')
        expect.add((w,u))
        grid=(510 if small else 2040)*16//w
        rounds=32768 if small else 8192
        need(grid*w*rounds*8==2139095040 and grid*w==170*48*(1 if small else 4),'geometry')
    need(len(expect)==len(keep)==9,'qualified shape count')
    return keep
def cpu(check,n,seeds):
    gold=check['samples'] if n==510 else check['runs']
    need(check['device_run'] is False and len(check['seeds'])==seeds,'CPU only')
    need([r['rounds'] for r in gold]==([1,32768,32768,32768,32768] if n==510 else [1,8192,8192]),'rounds')
    need(all(x['errors']==0 and x['words']==n*8192 for x in gold),'output count')
    need(len({g['output_sha256'] for g in gold})==len(gold),'output repeats')
    for f in check['ownership']:need(f['copies_per_word']==1 and f['words']==n*8192==f['blocks']*f['warps']*512,'write coverage')
    return sum(g['words'] for g in gold)
def study():
    issue_info=issue.aggregate(get('issue.json.gz'))
    plan=hostplan.verify(get('host.json.gz'))
    groups=rebuild.recorded()
    need(get('compiled.json.gz')==groups,'transcripts')
    all_rows=[]
    for j,group in enumerate(groups):
        for r in group:
            c=r['case']
            source=(generate(*c[:-1]) if j==0 else single.small(*c) if j==3 else four60.four(*c[:-1]))
            need(sha(source.encode('ascii'))==r['unit_sha256'],'source identity')
            for b in r['loops']:
                need((b['end']-b['start'])==16*(b['count']-1) and b['mma']+b['pads']+b['other']==b['count'],'bounds')
            all_rows.append(r)
    large=retained(groups[1]+groups[2],False);small=retained(groups[3],True)
    w=waves()
    prev=[old(w,k,r) for k,r in [('O2',groups[0][6]),('O4',groups[1][0])]]
    need(prev[0]['timing_keys']==prev[1]['timing_keys']==['11','11','21','21'],'matched timing')
    a,b=get('oracle.json'),get('ref510.json')
    need(len(set(a['seeds']+b['seeds']))==17,'seed uniqueness')
    info=dict(compile_cases=len(all_rows),sources=len({r['unit_sha256'] for r in all_rows}),
        binaries=len({r['cubin_sha256'] for r in all_rows}),spill_or_stack=sum(any(r[k] for k in ('stores','loads','stack')) for r in all_rows),
        large=len(large),small=len(small),cpu_words=[cpu(a,2040,12),cpu(b,510,5)],candidate_device_runs=0)
    need(info==dict(compile_cases=240,sources=136,binaries=217,spill_or_stack=154,large=9,small=9,
        cpu_words=[50135040,20889600],candidate_device_runs=0),'scope')
    return dict(issue=issue_info,host=plan,controls=prev,study=info)
if __name__=='__main__':print(json.dumps(study(),separators=(',',':')))
