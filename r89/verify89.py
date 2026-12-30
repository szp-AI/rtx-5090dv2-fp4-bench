"""Validate published numeric records using only the Python standard library."""
from pathlib import Path
import json,sys,gzip,re
sys.path.insert(0,str(Path(__file__).resolve().parent))
from scale89 import sha,pin,enc,need,HERE,LABELS,R82,cases,unit
import previous89 as h,formats89 as f
CAT='de1a8aab01183125efc25f34916acdf9bc01e601634fc71cef43116fd431badb'
HIST='14cff0df587c2acf624388f9fcd7a7569bee3eaffba2814a170edd367abfe225'
NUM='9ee7331ed04c0bae73ca7458695bfeee77c66b1ef6a83754ee38eb9837cae668'
def valid(x):return type(x) is str and re.fullmatch('[a-f0-9]{64}',x) is not None
def catalog():
    raw=gzip.decompress((HERE/'catalog89.json.gz').read_bytes())
    rows=json.loads(raw)
    need(enc(rows)==raw and sha(raw)==CAT,'catalog')
    return rows
def compare(rows):
    fields='label unroll opt options unit_sha256 cubin_sha256 ptx_sha256 cubin_bytes reg loads stores stack loops scale slots sites locations local body normalized differences chains non_matrix section'
    settings=cases()
    need(len(rows)==len(settings)==84,'programs')
    for q,(tag,u,opt) in zip(rows,settings,strict=True):
        need(set(q)==set(fields.split()) and (q['label'],q['unroll'],q['opt'])==(tag,u,opt),'settings')
        need(q['unit_sha256']==sha(unit(tag,u).encode('ascii')),'source')
        need(q['options']==['--gpu-architecture=sm_120a','--std=c++20','--ptxas-options=-v','--ptxas-options='+opt,'-no-cache'],'options')
        need(all(valid(q[k]) for k in 'ptx_sha256 cubin_sha256 body normalized section locations non_matrix'.split()),'hashes')
        need(q['scale']==dict(base='E8.4X',mx2='E8',nv2='E8',nv4='UE4M3.4X')[tag],'format')
        need(q['reg']==(112 if opt=='-O1' else 134) and all(q[k]==0 for k in ('stack','local','loads','stores')),'register data')
        loops=q['loops'];chains=q['chains']
        sizes=[16*u]+([16] if u>=4 else [])
        need(len(loops)==len(chains)==len(sizes) and q['sites']==sum(sizes),'loops')
        need(q['cubin_bytes']>q['slots']*16 and q['differences']==(0 if tag=='base' else sum(sizes)),'instruction differences')
        prior=-1
        for g,c,n in zip(loops,chains,sizes,strict=True):
            need(set(g)==set('branches count destinations end mma normalized other pads start transfers updates'.split()),'loop fields')
            need(set(c)==set('distances fragments renamed scalar_chains trace updates'.split()),'chain fields')
            need(valid(c['trace']) and valid(g['normalized']) and prior<g['start']<g['end']<q['slots']*16,'boundaries')
            need(g['end']%16==g['start']%16==0 and g['count']*16==g['end']-g['start']+16,'site alignment')
            need(g['mma']==n and g['count']==n+g['pads']+g['other'] and g['branches']==1,'site count')
            need(g['destinations']==sorted(set(g['destinations'])) and len(g['updates'])==len(g['destinations']) and sum(g['updates'])==n,'destination counts')
            need(all(j%4==0 and j+4<=q['reg'] for j in g['destinations']) and g['other']>=g['transfers']>=0,'registers')
            need(c['fragments']==16 and c['scalar_chains']==64 and c['updates']*16==n and 0<=c['renamed']<=n,'values')
            d=c['distances']
            need(len(dict(d))==len(d) and d==sorted(d) and all(v>0 and k>0 for k,v in d) and
                 sum(v for k,v in d)==n and sum(k*v for k,v in d)==n*16,'update counts')
            prior=g['end']
    for i in range(0,84,4):
        g=rows[i:i+4]
        for k in 'chains locations loops normalized non_matrix slots reg'.split():
            need(all(q[k]==g[0][k] for q in g),'common '+k)
        for k in 'body section cubin_sha256'.split():
            need(len({q[k] for q in g})==3 and g[1][k]==g[2][k],'two-scale identity')
        need(len({q['ptx_sha256'] for q in g})==4,'PTX identity')
    need(all(a['section']==b['section'] for a,b in zip(rows[28:56],rows[56:],strict=True)),'O2/O3')
    need(rows[72]['cubin_sha256']=='65bf366cb274aedc80b4b7b8f6f62bcff6f2bbea27cff1831dff7c6a8e651f30','original q0')
    stats={k:len({q[k] for q in rows}) for k in ['unit_sha256','ptx_sha256','body','section','cubin_sha256','normalized']}
    return dict(catalog=CAT,variants=stats,groups=len(rows)//4,programs=len(rows),slots=sum(q['slots'] for q in rows),
          sites=sum(q['sites'] for q in rows),changed=sum(q['differences'] for q in rows),
          chains=sum(len(q['chains'])*16 for q in rows),renamed=sum(x['renamed'] for q in rows for x in q['chains']),
          reference_indices=[72,73,75])
def numerical(doc):
    need(set(doc)==set('cases inputs layouts measured words reconstructions formats'.split()),'numerical fields')
    need(doc['words']==37601280 and doc['reconstructions']==27 and doc['formats']==['ue8m0_4','ue8m0_2','ue4m3_4'],'groups')
    need(doc['inputs']==f.INPUT and doc['layouts']==f.R86 and doc['measured'] is False,'origin')
    spec=f.inputs();bins=[0,0]
    for i,(a,b) in enumerate(zip(doc['cases'],spec['samples'],strict=True)):
        need(set(a)==set('converted counts grouped index masks meta out panel partial rounds words'.split()),'case keys')
        need(a['index']==i and a['words']==b['words']==4177920 and a['rounds']==b['rounds']==(32768 if i else 1),'case')
        need(a['out']==b['output_sha256'] and [a['panel'],a['meta']]==b['input_sha256'] and b['errors']==0,'data')
        need(a['converted']!=a['meta'] and valid(a['converted']) and valid(a['masks']) and
             len(a['partial'])==4 and all(map(valid,a['partial'])),'identity')
        need(a['grouped']==510*128*16 and sum(a['counts'])==510 and min(a['counts'])>=0,'shape')
        bins=[x+y for x,y in zip(bins,a['counts'],strict=True)]
    need(bins==[4338,252],'scale distribution')
    return dict(scales=bins,logical_words=doc['words'],representation_checks=doc['words']*3,source=NUM)
def results():
    pin(HERE/'history89.json',HIST)
    info=compare(catalog())
    data=numerical(json.loads(pin(HERE/'formats89.json',NUM)))
    return dict(programs=info,numeric=data,history=h.audit(),prior=HIST,r82=R82,new_device_test=False,
        duration_result=None,sources={name:sha((HERE/name).read_bytes()) for name in
        ['scale89.py','scan89.py','fresh89.py','formats89.py','previous89.py']})
def main():
    result=results();payload=enc(result)+b'\n'
    path=HERE/'analysis89.json'
    if sys.argv[1:]==['--create']:
        with path.open('xb') as f:f.write(payload)
    else:need(len(sys.argv)==1,'option')
    need(path.read_bytes()==payload,'different report')
    print('Verified',sha(payload),result['programs'],result['numeric'])
if __name__=='__main__':main()
