"""Bind the published relative schedule to private clock evidence.
The random pad is retained with the private samples only. A checksum
detects mixups, not a forged acquisition, and is not a signature.
"""
from pathlib import Path
import hashlib,json,re
PRIMARY=563925
ADDITIONAL=566280
DAY=86400
TOKEN='7f96227d9cf98be616329cccef5378c3dbaa399feb22d7238a3a6dae7597849f'
OFFSETS=[PRIMARY,ADDITIONAL]
def need(val,tag):
    if not val:raise ValueError(tag)
def proof(epoch,salt):
    need(type(epoch) is int and epoch>0 and type(salt) is str and re.fullmatch('[0-9a-f]{64}',salt),'UTC origin')
    return hashlib.sha256(b'prl-epoch-v1\0'+bytes.fromhex(salt)+f'|{epoch}|{PRIMARY}|{ADDITIONAL}|{DAY}'.encode()).hexdigest()
def bind(source,epoch,salt):
    token=proof(epoch,salt)
    raw=json.dumps([source['schema'],source['unit'],source['parts'],epoch,salt],sort_keys=True,separators=(',',':'),
          ensure_ascii=True,allow_nan=False).encode('ascii')
    return dict(epoch=epoch,salt=salt,plan=token,source_hash=hashlib.sha256(raw).hexdigest())
def verify(source,mandatory=False):
    v=source.get('binding')
    if v is None and not mandatory:return None
    need(type(v) is dict and 'epoch' in v and 'salt' in v and v==bind(source,v['epoch'],v['salt']),'clock/source binding')
    return v
def require_plan(binding,epoch,primary,extra,demo=False):
    need(type(primary) is type(extra) is type(epoch) is int and binding is not None and
         binding['epoch']==epoch and (binding['plan']==TOKEN) is (not demo),'clock identity')
    need(primary==PRIMARY and extra==ADDITIONAL and extra-primary==2355,'scheduled day')
    return binding['plan']
def plan_fields(token=TOKEN):
    return dict(id=token,fixed=PRIMARY,additional=ADDITIONAL,width=DAY)

