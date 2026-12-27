/* A short, bounded final wait for the host-only experiment. No timer-mode,
   affinity, process priority, power or hardware setting is changed here. */
#include <stdint.h>
#include <immintrin.h>
typedef int64_t ticks;
__declspec(dllimport) int __stdcall QueryPerformanceCounter(ticks *value);
__declspec(dllimport) int __stdcall QueryPerformanceFrequency(ticks *value);
__declspec(dllexport) int await_ns(uint32_t ns){
    ticks t0,now,hz;
    if(ns>2500000u||!QueryPerformanceFrequency(&hz)||hz<1||hz>100000000000ll)return 0;
    if(!QueryPerformanceCounter(&t0))return 0;
    ticks dt=((ticks)ns*hz+999999999ll)/1000000000ll;
    for(unsigned j=0;j<3000000u;j++){
        _mm_pause();
        if(!QueryPerformanceCounter(&now)||now<t0)return 0;
        if(now-t0>=dt)return 1;
    }
    return 0;
}
