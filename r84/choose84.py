"""Freeze an ordered, pre-device numerical screening rule."""
from pathlib import Path
import sys,re,gzip,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import scan84 as scan
from build84 import HERE,enc,need,digest
ARMS=[('classic',2),('classic',1),('running',1),('temporary',1)]
GROUPS=ARMS+[('temporary',2)]
CAT=HERE/'catalog84.json.gz'
SEL=HERE/'selection84.json'
FIELDS=set('spec unit_sha256 cubin_sha256 ptx_sha256 cubin_bytes options reg stack loads stores edges sites expanded mma local load64 load128 slots stationary text loop'.split())
def hex64(x):
    return type(x) is str and re.fullmatch(r'[0-9a-f]{64}',x) is not None
def validate(q,spec):
    fam,order,u,bound,flag=spec
    need(set(q)==FIELDS and enc(q['spec'])==enc(spec),'record')
    for name in ['unit_sha256','cubin_sha256','ptx_sha256','text','loop']:
        need(hex64(q[name]),name)
    need(q['unit_sha256']==digest(scan.source(spec).encode('ascii')),'generated code')
    need(q['options']==['--gpu-architecture=sm_120a','--std=c++20','--ptxas-options=-v','--ptxas-options='+flag,'-no-cache'],'invocation')
    for k in 'reg stack loads stores sites expanded local load64 load128 slots cubin_bytes'.split():
        need(type(q[k]) is int and q[k]>=0,k)
    need(1<=q['reg']<=min(255,256//bound) and q['cubin_bytes']>=16*q['slots'],'size')
    need(type(q['stationary']) is bool and q['stationary']==(q['stack']+q['local']+q['loads']+q['stores']==0),'register state')
    edges=q['edges']
    need(len(edges)==3-u,'number of loops')
    a,b=edges[0]
    for c,d in edges:
        need(all(type(i) is int and i%16==0 for i in [c,d]) and 0<=a<=c<d<=b<16*q['slots'],'interval')
    need(q['sites']==1+(b-a)//16 and q['expanded']==sum(1+(d-c)//16 for c,d in edges),'expansion')
    mma={'IMMA.16832.U8.U8':80} if fam=='classic' else {
        'IMMA.16832.U8.U8':30,'IMMA.16832.U8.S8':20,'IMMA.16832.S8.U8':20}
    need(enc(q['mma'])==enc(mma) and q['expanded']>=sum(mma.values())+48,'multiplications')
def fits(q,fam,bound):
    return (q['spec'][0]==fam and q['spec'][3]==bound and q['stationary']
        and q['load64']==40 and q['load128']==8 and (q['reg']>128)==(bound==1))
def order(row):
    i,q=row
    return (q['expanded'],q['slots'],q['reg'],i)
def freeze(rows):
    expected=list(scan.cases())
    need(len(rows)==len(expected)==760,'catalog length')
    for q,spec in zip(rows,expected,strict=True):validate(q,spec)
    need(len(set(x['unit_sha256'] for x in rows))==380,'distinct sources')
    groups=[]
    for family,cap in GROUPS:
        subset=[x for x in rows if x['spec'][0]==family and x['spec'][3]==cap]
        regs=[x['reg'] for x in subset]
        groups.append(dict(family=family,bound=cap,entries=len(subset),registers=[min(regs),max(regs)],
            stationary=sum(x['stationary'] for x in subset),eligible=sum(fits(x,family,cap) for x in subset),
            loops=len(set(x['loop'] for x in subset)),images=len(set(x['cubin_sha256'] for x in subset)),
            matched_loads=sum(x['load64']==40 and x['load128']==8 for x in subset)))
    entries=[]
    for fam,cap in ARMS:
        pool=[v for v in enumerate(rows) if fits(v[1],fam,cap)]
        need(pool,'empty stratum')
        i,q=min(pool,key=order)
        n=sum(q['mma'].values())*512*340*8
        need(n*4096==456340275200*(8 if fam=='classic' else 7)//8,'work')
        entries.append(dict(index=i,score=list(order((i,q))),image=q['cubin_sha256'],
            warp_mma=n,integer_mac=n*4096,conventional_mac=456340275200))
    need(len(set(v['image'] for v in entries))==4,'duplicate')
    files=['panel84.cuh','build84.py','scan84.py','matrix84.py','data84.py','cases84.json','witness84.json',
           'proof84.py','proof84.cjs','choose84.py']
    return dict(groups=groups,chosen=entries,device=False,entries=len(rows),
        catalog_sha256=digest(enc(rows)),files={f:digest((HERE/f).read_bytes()) for f in files})
def save(home):
    rows=[]
    for i in range(38):
        f=home/('group%02d.json'%i)
        need(f.is_file() and not f.is_symlink(),'chunk')
        r=f.read_bytes();batch=json.loads(r)
        need(len(batch)==20 and enc(batch)==r,'canonical chunk')
        rows.extend(batch)
    doc=freeze(rows)
    for f,data in [(CAT,gzip.compress(enc(rows),compresslevel=9,mtime=0)),(SEL,enc(doc)+b'\n')]:
        if not f.exists():
            with f.open('xb') as h:h.write(data)
        need(f.read_bytes()==data,'different '+f.name)
def select():
    raw=gzip.decompress(CAT.read_bytes())
    rows=json.loads(raw)
    need(raw==enc(rows),'catalog encoding')
    note=freeze(rows)
    need(SEL.read_bytes()==enc(note)+b'\n','selection')
    return note,[rows[x['index']] for x in note['chosen']]
def rebuild(folder,all_rows=False):
    note,rows=select()
    if all_rows:rows=json.loads(gzip.decompress(CAT.read_bytes()))
    specs=[r['spec'] for r in rows]
    matched=[]
    for i in range(0,len(specs),20):
        generated,bins=scan.build(folder,specs[i:i+20])
        need(enc(generated)==enc(rows[i:i+20]),'recompile')
        for b,r in zip(bins,generated,strict=True):
            need(digest(b)==r['cubin_sha256'] and len(b)==r['cubin_bytes'],'bytes')
        matched.extend(bins)
        if all_rows:print('rebuilt',len(matched),flush=True)
    return matched
if __name__=='__main__':
    need(sys.flags.isolated and sys.dont_write_bytecode,'isolation')
    if len(sys.argv)==3 and sys.argv[1]=='--collect':save(Path(sys.argv[2]))
    elif len(sys.argv)==3 and sys.argv[1] in ['--rebuild','--full']:
        print('matched',len(rebuild(Path(sys.argv[2]).resolve(strict=True),sys.argv[1]=='--full')))
    else:need(sys.argv[1:]==['--verify'],'mode')
    note,chosen=select()
    print('pre-device',note['entries'],[x['score'] for x in note['chosen']])
    for g in note['groups']:print(g)
