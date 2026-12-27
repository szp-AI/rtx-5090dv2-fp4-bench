"""Little-endian transport tests for synthetic numerical fixtures, standard library only."""
import hashlib,struct,json
L,I,B,N=86080,12552120,16711680,16
PERIOD=20889600
TAG=b'SHOTLIST55_SHA256/1\0'
TYPES=('run','device','image','inputs','reference','schedule','protocol')
def check(c,why):
    if not c:raise ValueError(why)
def sha(buf):return hashlib.sha256(buf).digest()
def context(ids,n=N):
    check(len(ids)==7 and all(len(v)==32 for v in ids) and n in [4,8,16],'context fields')
    body=b'CTX55/1\0'+b''.join(ids)+struct.pack('<QI',L,n)
    check(len(body)==244,'context bytes')
    return sha(body)
def batch(ctx,idx,records,n=N):
    check(type(idx) is int and 0<=idx<L//n and len(records)==n and len(ctx)==32,'batch')
    raw=TAG+ctx+struct.pack('<QQIQ',idx,idx*n,n,n*B)
    for k,(i,a,b) in enumerate(records):
        check(i==idx*n+k and len(a)==len(b)==32,'input or output digest')
        raw+=struct.pack('<QQ32sQ32s',i,I,a,B,b)
    check(len(raw)==80+88*n,'frame bytes')
    return sha(raw)
def fixtures():
    ctx=context([bytes([i])*32 for i in range(1,8)],4)
    check(ctx.hex()=='e36ba3aa432dd0c9131b566a2a0ed4a6c5c96d52dc9447fc26ee7770b6ae0f64','context witness')
    q=[(0,sha(b'x'),sha(b'y'))]+[(i,sha(bytes([i])),sha(bytes([i+1]))) for i in range(1,N)]
    correct=batch(ctx,0,q)
    for bad in [q[:-1],q[::-1],q[:15]+q[:1],[(0,b'',q[0][2])]+q[1:]]:
        try:batch(ctx,0,bad)
        except ValueError:continue
        raise ValueError('control')
    check(batch(ctx,0,[(0,sha(b'z'),q[0][2])]+q[1:])!=correct,'binding')
def plan_context(p):
    items=[p['id'], 'NO_GPU_SYNTHETIC_HOST_ONLY', p['native_source'],
        [p['seed'],p['nonce'],p['input_bytes'],p['wire']],
        [p['host_source'],'transform-v1',p['words']],
        [p['shots'],p['period_ns'],p['model_delay_ns'],p['mode']],
        [p['scope'],'RAW53_FP32_LE/1','SHOTLIST55_SHA256/1','local-host-test/1']]
    return context([sha(json.dumps(y,separators=(',',':')).encode('ascii')) for y in items])
