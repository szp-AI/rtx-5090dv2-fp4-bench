"""Supplemental local check of the FP4 stream producer's event conversion.

No timer can authenticate an execution. This only rejects integer durations
outside the image of the recorded binary32 milliseconds -> integer ns rule.
The host emulator is excluded. No output includes timestamps or identifiers.
"""
from functools import lru_cache
from pathlib import Path
import argparse
import gzip
import json
import struct
import subprocess


def possible(ns):
    if type(ns) is not int or not 0 < ns < 1_000_000_000:
        return False
    return _near(ns)


@lru_cache(65536)
def _near(ns):
    index, = struct.unpack('<I',struct.pack('<f',ns/1_000_000))
    # Test both neighbours too. Multiplication by 10^6 of binary32 in
    # binary64 is exact here. round uses ties to even as in GPU.received.
    for i in (index,index-1,index+1):
        ms, = struct.unpack('<f',struct.pack('<I',i))
        if 0 < ms < 1000 and round(ms*1_000_000)==ns:
            return True
    return False


def events(rows, controls):
    if not rows or len(controls)!=10:
        raise ValueError('event count')
    for row in rows:
        if len(row)!=10:
            raise ValueError('stream row')
        yield from row[7:]
    for row in controls:
        if len(row)!=5:
            raise ValueError('control row')
        yield row[4]


def check(rows,controls):
    if not all(map(possible,events(rows,controls))):
        raise ValueError('unreachable device event')
    return 3*len(rows)+10


def independent(values):
    cmd = ['node',Path(__file__).with_name('event_grid.cjs')]
    v = list(values)
    data = json.dumps(v,separators=(',',':'),allow_nan=False).encode()
    result = json.loads(subprocess.check_output(cmd,input=data,timeout=60))
    if result != list(map(possible,v)):
        raise ValueError('event grid mismatch')


def audit(folder):
    # Verify the saved time rows against the same compact encoding as the producer.
    from hashlib import sha256
    d = json.loads(gzip.decompress((folder/'run.json.gz').read_bytes()))
    rows = json.loads(gzip.decompress((folder/'times.json.gz').read_bytes()))
    columns='packed_start encoded enqueued expected_ready received compared signed prep_ns kernel_ns read_ns'.split()
    if (d['columns']!=columns or type(d['shots_saved']) is not int or
        d['format'] not in ('dv2-six-1','dv2-residency-1','dv2-contiguous-1') or
        d['mode'] not in ('pilot','duration') or d['attempted_gpu'] is not True or
        d['complete'] is not True or 'exception_type' in d or 'synthetic' in d or
        d['shots_saved']!=len(rows) or len(d['before'])!=5 or len(d['after'])!=5 or
        sha256(json.dumps(rows,separators=(',',':'),allow_nan=False).encode()).hexdigest()
            != d['times_sha256']):
        raise ValueError('device evidence required')
    controls = d['before']+d['after']
    n = check(rows,controls)
    independent(set(events(rows,controls)))
    return dict(event_grid_only=True,checked=n,qualification=None)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    try:
        print(json.dumps(audit(parser.parse_args().folder)))
    except (OSError,EOFError,ValueError,KeyError,TypeError,IndexError,subprocess.SubprocessError):
        raise SystemExit('No usable device event grid. Check original receipts locally.') from None
