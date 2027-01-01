"""Integer inverse of the recorded CUDA event conversion for 0 < t < 1200 ms."""
from struct import pack,unpack
def from_float(n):
    # Forward model, for validation and the construction of synthetic timing fixtures only.
    return round(unpack('<f',pack('<f',n/1000000))[0]*1000000)
def possible(n):
    if type(n) is not int or not 0<n<1200000000:return False
    # n / 10^6 is normal binary32. Let e be the exponent for its containing interval.
    e=n.bit_length()-20
    if (n<<max(0,-e))<(1000000<<max(0,e)):e-=1
    # A value in this bin is m * 2**(e-23) milliseconds. The upper endpoint
    # belongs to the next bin and is exactly representable in both forms.
    # Rounding to the even integer includes both half-edges for even n only.
    den=1<<(23-e)
    a=(2*n-1)*den+(n&1)
    b=(2*n+1)*den-(n&1)
    lo=max(1<<23,(a+1999999)//2000000)
    hi=min(1<<24,b//2000000)
    return lo<=hi
def verify(series):
    count=0
    for n in series:
        if not possible(n):raise ValueError('impossible binary32 millisecond event')
        count+=1
    if not count:raise ValueError('empty event list')
    return count
def screen(data):
    if type(data) is not dict or data.get('schema')!=134:raise ValueError('R134 input')
    return [[r['stage'],verify(v[4] for v in r['vectors'])] for r in data['records']
            if r['stage'] in (106,'trial',113)]
