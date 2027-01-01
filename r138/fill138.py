"""Set every host bit to the complement of the corresponding expected bit before readback."""
PAD=16384
BODY=16711680
STRIDE=BODY+PAD*2
def flat(a):
    if not a.flags.c_contiguous or a.dtype.hasobject:raise ValueError('contiguous numeric bytes')
    return a.reshape(-1).view('u1')
def surfaces(np,host,expected,pad):
    if type(pad) is not int or pad<0:raise ValueError('padding')
    x=flat(host)
    y=flat(expected)
    if not x.flags.writeable or x.size!=2*pad+y.size or np.shares_memory(x,y):
        raise ValueError('disjoint return')
    end=pad+y.size
    x[:pad].fill(0x69)
    x[end:].fill(0x69)
    return x[pad:end],y
def prefill(np,host,expected,pad=PAD):
    x,y=surfaces(np,host,expected,pad)
    n=y.size//8*8
    if n:
        word=y[:n].view('<u8')
        dst=x[:n].view('<u8')
        np.bitwise_xor(word,np.uint64(0xffffffffffffffff),out=dst)
    if n<y.size:np.bitwise_not(y[n:],out=x[n:])
def invert(np,host,expected,pad=PAD):
    x,y=surfaces(np,host,expected,pad)
    n=y.size//8*8
    if n:np.bitwise_not(y[:n].view('<u8'),out=x[:n].view('<u8'))
    if n<y.size:np.bitwise_not(y[n:],out=x[n:])
