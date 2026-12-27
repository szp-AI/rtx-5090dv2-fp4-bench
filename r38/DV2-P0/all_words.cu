// A synthetic output check. Each lane covers a disjoint arithmetic progression.
// All expected words are either nonnegative int32 values or finite floats.
// 0xffffffff is forbidden. Overwrite validated data so an omitted next store fails.
extern "C" __global__ void all_words(uint4 *out, const uint4 *expected, unsigned n, unsigned *passed) {
    unsigned stride = blockDim.x * gridDim.x;
    unsigned i = blockIdx.x * blockDim.x + threadIdx.x;
    unsigned error = (i >= n);
    for (; i < n; i += stride) {
        uint4 a=out[i], b=expected[i];
        error |= (a.x ^ b.x) | (a.y ^ b.y) | (a.z ^ b.z) | (a.w ^ b.w);
        out[i]=make_uint4(~0u,~0u,~0u,~0u);
    }
    unsigned valid=__syncthreads_count(error==0);
    if (threadIdx.x==0) atomicAdd(passed,valid);
}

