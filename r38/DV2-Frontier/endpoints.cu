// Preserve both endpoint samples from every warp of every launch for host validation.
// Poison the slots so a missed store is detected. No benchmark work credited here.
extern "C" __global__ void endpoints(uint4 *trace, uint4 *dst, unsigned n) {
    unsigned w = blockIdx.x * blockDim.x + threadIdx.x;
    if (w < n) {
        uint4 *p = trace + 129*w;
        dst[2*w] = p[0];
        dst[2*w+1] = p[128];
        p[0] = p[128] = make_uint4(~0u,~0u,~0u,~0u);
    }
}
