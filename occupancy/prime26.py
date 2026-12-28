"""Pure host arrays for the offline tests. No device or production integration."""
import numpy as np

I=12_552_120
B=16_711_680
PAD=16_384


def check(ok,msg):
    if not ok:
        raise ValueError(msg)


def _buffers(rows):
    for i,(a,n) in enumerate(rows):
        check(isinstance(a,np.ndarray) and a.dtype==np.uint8 and a.shape==(n,) and
              a.flags.c_contiguous and all(not np.shares_memory(a,x) for x,_ in rows[:i]),
              'unexpected size, type or alias')


def prime_known(host,current):
    """Before EACH synchronous copy, including every shot of a batch."""
    _buffers([(host,B+2*PAD),(current,B)])
    check(host.flags.writeable,'host read only')
    host[:PAD].fill(0x69)
    host[-PAD:].fill(0x69)
    np.bitwise_not(current,out=host[PAD:-PAD])


def prime_structured(slot):
    """Before enqueue only, after joining previous readers of this slot.
    Applies exclusively to the fixed R40 full-length structured stream.
    For controls or different inputs use a separately verified rule.
    """
    _buffers([(slot.result_all,B+2*PAD),(slot.echo_all,I+2*PAD),
              (slot.data,I),(slot.ref.view('u1'),B)])
    check(slot.result_all.flags.writeable and slot.echo_all.flags.writeable,'read only')
    slot.result_all.fill(0xa5)
    slot.echo_all.fill(0xa5)
