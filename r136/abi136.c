/* Host-only layout check against the public CUDA driver declarations. No driver library needed. */
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <cuda.h>
#define AS_NAME_(x) #x
#define AS_NAME(x) AS_NAME_(x)
#define FIELD(f,b) _Static_assert(offsetof(CUDA_KERNEL_NODE_PARAMS,f)==(b),#f)
#define NAME(f,s) do{if(strcmp(AS_NAME(f),s)!=0) return 2;}while(0)
_Static_assert(CUDA_VERSION==13020,"CUDA 13.2");
_Static_assert(sizeof(CUDA_KERNEL_NODE_PARAMS)==72,"kernel struct");
_Static_assert(sizeof(CUgraph)==8 && sizeof(CUgraphExec)==8 && sizeof(CUgraphNode)==8,"handles");
_Static_assert(sizeof(size_t)==8 && sizeof(CUdeviceptr)==8 && sizeof(unsigned)==4,"word sizes");
_Static_assert(CU_GRAPH_NODE_TYPE_KERNEL==0,"node type");
FIELD(func,0);
FIELD(gridDimX,8);
FIELD(gridDimY,12);
FIELD(gridDimZ,16);
FIELD(blockDimX,20);
FIELD(blockDimY,24);
FIELD(blockDimZ,28);
FIELD(sharedMemBytes,32);
FIELD(kernelParams,40);
FIELD(extra,48);
FIELD(kern,56);
FIELD(ctx,64);
int main(void) {
    NAME(cuGraphCreate,"cuGraphCreate");
    NAME(cuFuncGetParamInfo,"cuFuncGetParamInfo");
    NAME(cuGraphAddKernelNode,"cuGraphAddKernelNode_v2");
    NAME(cuGraphKernelNodeGetParams,"cuGraphKernelNodeGetParams_v2");
    NAME(cuGraphGetNodes,"cuGraphGetNodes");
    NAME(cuGraphGetEdges,"cuGraphGetEdges_v2");
    NAME(cuGraphNodeGetType,"cuGraphNodeGetType");
    NAME(cuGraphInstantiate,"cuGraphInstantiateWithFlags");
    NAME(cuGraphExecGetFlags,"cuGraphExecGetFlags");
    NAME(cuGraphNodeGetEnabled,"cuGraphNodeGetEnabled");
    NAME(cuGraphUpload,"cuGraphUpload");
    NAME(cuGraphLaunch,"cuGraphLaunch");
    NAME(cuGraphExecDestroy,"cuGraphExecDestroy");
    NAME(cuGraphDestroy,"cuGraphDestroy");
    puts("CPU only. CUDA 13.2 graph struct 72 bytes, 12 offsets and 14 names match.");
    return 0;
}
