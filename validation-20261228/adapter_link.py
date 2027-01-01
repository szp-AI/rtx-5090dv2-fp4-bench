"""Optional equality check. Receive transient DXGI adapter through a pipe, no identifier output."""
from pathlib import Path
import sys,re
sys.path.insert(0,str(Path(__file__).resolve().parent))
import adapter_match as am
from card_scope import require,physical
def compare(binding,inventory,target,direct):
    require(re.fullmatch('[0-9a-f]{8}_[0-9a-f]{8}',direct),'DXGI format')
    identity=int(direct.replace('_',''),16)
    require(identity==binding[0]==am.choose(target,inventory) and binding[1]==frozenset(inventory),
            'Different adapter selections')
    return any(k!=identity and v[1][3:]==target[3:] for k,v in inventory.items())
if __name__=='__main__':
    require(sys.flags.isolated and sys.dont_write_bytecode and len(sys.argv)==2 and
            not sys.stdin.isatty(),'isolated, input pipe and private anchor required')
    value=sys.stdin.read(32).rstrip('\r\n')
    with physical() as read:
        before=read()
        spec=am.vendor_info()
        inv=am.wddm()
        bound=am.bind(Path(sys.argv[1]))
        ambiguous=compare(bound,inv,spec,value)
        require(read()==before and am.vendor_info()==spec,'changed during check')
    print('MATCH-NONUNIQUE' if ambiguous else 'MATCH-UNIQUE')
