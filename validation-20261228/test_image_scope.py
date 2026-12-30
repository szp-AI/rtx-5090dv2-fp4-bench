"""Public structural regression checks. With three paths, also test both
independent readers on private, locally compiled data and tamper fixtures."""
from pathlib import Path
import json,itertools,gzip,sys,copy,tempfile,subprocess,base64
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import cube82 as cube,image_scope as scope
from image_scope import need,encode

def structural(s,c):
    need(s['device_run'] is s['throughput'] is c['device_run'] is c['throughput'] is None,'no measurements')
    need(c['catalog']==s['source']==scope.PATHS and c['extra']==cube.INDEX,'input seal')
    rows=s['groups']
    need(len(rows)==321 and sum(r[1] for r in rows)==1680 and
         [len({v[k] for v in rows}) for k in range(2,7)]==[232,232,232,191,310],'code partitions')
    for p,q in [('0-2','21-23'),('0-21','2-23')]:
        need(s['pairs'][p]==s['pairs'][q],'repeated contrasts')
    need(s['pairs']['0-2']['counts']==dict(layout=4,loop=64,main_init=4,other_section=80,write=8),'B changes outside loop')
    need(len(s['matching']['pairs'])==12 and sum(1 for i,j,l,h,*_ in s['matching']['pairs'] if abs(l-h)==62)==3,'matched profiles')
    r=c['rows'];z=c['contrasts']
    need([v[:2] for v in r]==[[k,n] for k,n in enumerate([0,2,21,23,150,462,332,830])],'choices')
    need(len({v[6] for v in r})==len({v[7] for v in r})==8 and all(sorted(v[2])==list('01234567') for v in r),'images')
    ext=[v[-1] for v in r];labels=[ext.index(v) for v in ext]
    need(labels==z['exterior_labels']==[0,1,2,3,2,3,0,1],'exterior allocation')
    need(z['matched']==[[k,k^6,254,95] for k in range(4)],'matched diagonals')
    need((z['union_bytes'],z['union_slots'])==(318,159),'matrix span')
    for i,axis in enumerate(z['axes']):
        need(axis['name']=='UHD'[i] and axis['edges']==[[k,k^(1<<i)] for k in range(8) if not k&(1<<i)],'edge set')
        need(axis['loop']['bytes']==[64,126,128][i] and axis['loop']['slots']==[64,95,64][i],'signed changes')
    # For each contrast, test every possible additive exterior-class offset.
    # A perfect zero here is cancellation of a nuisance term, not causality.
    zero=[]
    for mask in range(1,8):
        totals=[sum((-1)**((k&mask).bit_count()) for k,x in enumerate(labels) if x==group) for group in range(4)]
        if totals==[0]*4:zero.append(mask)
    need(zero==[2,3,4,5],'exterior cancellation')
    for k in ('matrix_gap_counts','instruction_gap_counts'):
        need(sum(n for _,n in c['common'][k])==256,'gap totals')
    return True

def full(source,all_cache,cube_cache,s,c):
    need(scope.compute(source,all_cache)==s,'full image replay')
    need(cube.summary(source,cube_cache)==c,'eight image replay')
    def node(name,path):
        command=['node','--permission',*[f'--allow-fs-read={v}' for v in (HERE,source,path)],
            str(HERE/(name+'.cjs')),str(source),str(path)]
        return subprocess.run(command,capture_output=True,timeout=90).returncode
    need(not node('image_scope',all_cache) and not node('cube82',cube_cache),'Node baseline')
    packets=json.loads(gzip.decompress(cube_cache.read_bytes()))
    count=0
    with tempfile.TemporaryDirectory() as folder:
        temp=Path(folder)/'trial.gz'
        def fail(x):
            nonlocal count
            temp.write_bytes(gzip.compress(encode(x),compresslevel=1,mtime=0))
            try:cube.summary(source,temp)
            except (ValueError,TypeError,IndexError):pass
            else:raise ValueError('corrupt cache accepted')
            need(node('cube82',temp)!=0,'Node corrupt cache accepted')
            count+=1
        fail(packets[:-1])
        for j in range(8):
            z=copy.deepcopy(packets)
            z[j]=packets[(j+1)%8];fail(z)
            z=copy.deepcopy(packets)
            data=bytearray(base64.b64decode(z[j][0]));data[len(data)//2]^=1
            z[j][0]=base64.b64encode(data).decode('ascii');fail(z)
            z=copy.deepcopy(packets)
            old=base64.b64decode(z[j][1])
            new=old.replace(b'OMMA.',b'XOMA.',1)
            need(old!=new,'listing mutation')
            z[j][1]=base64.b64encode(new).decode('ascii');fail(z)
    need(count==25,'tamper tests')
    print('OK Python and Node, two full replays and',count,'adversarial changes')

def main():
    s,c=[json.loads((HERE/(p+'.json')).read_bytes()) for p in ('image_scope','cube82')]
    structural(s,c)
    for field,value in [('throughput',1),('device_run',True)]:
        try:structural(s,dict(c,**{field:value}))
        except ValueError:pass
        else:raise ValueError('invented device claim')
    print('OK R82 published counts, allocations and exterior cancellation')
    need(len(sys.argv) in (1,4),'optional paths: catalog all_cache cube_cache')
    if len(sys.argv)==4:full(*[Path(p).resolve() for p in sys.argv[1:]],s,c)
if __name__=='__main__':main()
