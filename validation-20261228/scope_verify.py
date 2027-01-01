"""CPU-only controls. No real device, no UUID, no private anchor and no calls into Windows."""
from pathlib import Path
import sys,json,itertools
sys.path.insert(0,str(Path(__file__).resolve().parent))
import adapter_match as am,card_scope as cs,engine_scope as e,adapter_link as link
from card_scope import require
def main():
    rejected=0
    def no(fn,*args):
        nonlocal rejected
        try:fn(*args)
        except ValueError:rejected+=1;return
        raise ValueError('unexpected acceptance')
    key=bytes(range(32));good=bytes(range(16));wrong=good[::-1]
    uid=good.hex()
    typed=b'GPU-'+b'-'.join(uid[a:b].encode() for a,b in [(0,8),(8,12),(12,16),(16,20),(20,32)])
    tag=cs.private_code(key,good)
    require(cs.normal(typed)==good==cs.normal(typed.upper()),'normalization')
    cs.pair(key,tag,good,good)
    for u in [typed[:-1],typed+b' ',typed+b'\0',typed[4:],b'MIG-'+typed[4:],typed.decode(),b'',typed.lower()]:no(cs.normal,u)
    for val in [good[:8],good+b'\0',bytearray(good),bytes(16)]:no(cs.binary,val)
    no(cs.pair,key,tag,wrong,good)
    no(cs.pair,key,tag,wrong,wrong)
    no(cs.pair,key[::-1],tag,good,good)
    no(cs.pair,key,tag[:-1],good,good)
    target=0xfeed000000000012
    other=0x1200000012
    binding=target,frozenset((target,other))
    device=(1,2,3,0x10de,5)
    catalog={target:(1,device),other:(1,(1,2,4,0x10de,5))}
    coded=lambda n:'%08x_%08x'%(n>>32,n%2**32)
    require(link.compare(binding,catalog,device,coded(target)),'two of the same product')
    no(link.compare,binding,catalog,device,coded(other))
    no(link.compare,binding,catalog,device,coded(target).upper())
    no(link.compare,binding,{target:catalog[target]},device,coded(target))
    for invalid in [{},{target:(2,device)},{target:(1,device),other:(1,device)},{other:catalog[other]}]:
        no(am.choose,device,invalid)
    def name(pid=1,gpu=target,phys=0,index=2,t='3D'):
        return 'pid_%d_luid_0x%08X_0x%08X_phys_%d_eng_%d_engtype_%s'%(pid,gpu>>32,gpu%2**32,phys,index,t)
    k=name();f=name(gpu=other,t='Compute 0');b=name(pid=2);c=name(pid=3)
    require(e.instance(k)==(1,target,0,2,'3d'),'high bits and case')
    for bad in [k+'#1','0'+k,k[:-2],name(t=' '),name(0),name(2**32),name(gpu=0),name(index=2**32),
                name(phys=32),k.replace('1_','01_',1),k.replace('0x',''),k+'\n',k+' ',k+'×',k.encode(),k+'-']:
        no(e.instance,bad)
    valid={k:(0,35.),f:(1,0.)}
    witness,flags=e.compare(valid,{k.lower():(1,99.),f:(0,0.)},binding,clients={1})
    require(set(flags.values())=={1} and len(witness)==1,'label-free load')
    for reading in [(True,1),(0,False),(1,-.1),(2,0.),(0xc0000bba,0.),(1,float('nan')),(1,float('inf'))]:
        no(e.check,{k:reading},binding)
    for invalid in [{},{f:(0,0.)},{name(phys=1):(0,0.)},{name(gpu=5):(0,0.)},
                    {k:(1,0.),k.lower():(0,0.)},{k:(0,0.),name(t='copy'):(1,1.)}]:
        no(e.check,invalid,binding)
    no(e.check,valid,binding,1)
    plain=lambda s:{a:(0,0.) for a in s}
    no(e.compare,plain([k]),plain([b]),binding)
    no(e.compare,plain([k,f]),plain([b,f]),binding)
    no(e.compare,plain([k,b]),plain([b,c]),binding,2)
    guard=e.Continuity(binding)
    require(guard.observe(plain([k]),plain([k]))==1,'expected witness')
    no(guard.observe,plain([b]),plain([b]))
    no(guard.observe,plain([k]),plain([k]))
    # Exhaust all nonempty pairs over three rows on the target, one elsewhere.
    def subset(mask):return plain(r for i,r in enumerate([k,b,c,f]) if mask&(1<<i))
    allowed=denied=0
    for i,j in itertools.product(range(1,16),repeat=2):
        a1,a2=subset(i),subset(j)
        n=(i&j&7).bit_count()
        if n:
            require(len(e.compare(a1,a2,binding)[0])==n,'set intersection')
            allowed+=1
        else:
            no(e.compare,a1,a2,binding);denied+=1
    require((allowed,denied)==(148,77),'exhaustive two-reader coverage')
    return dict(allowed=allowed,denied=denied,rejections=rejected,hardware=False)
if __name__=='__main__':print(json.dumps(main(),sort_keys=True))
