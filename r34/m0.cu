// R33 fixed work. Register throughput diagnostic, no production code.
using u=unsigned;
extern "C" __global__ __launch_bounds__(256) void hetero(
 const u* __restrict__ a,const u* __restrict__ b,u* __restrict__ out,u n){
 if (blockDim.x!=256 || gridDim.x!=170 || gridDim.y!=1 || gridDim.z!=1 ||
     blockDim.y!=1 || blockDim.z!=1 || (n!=16384 && n!=32768)) return;
 const int wid=blockIdx.x*8+threadIdx.x/32,g=(threadIdx.x%32)/4,t=threadIdx.x%4;
 a+=wid*32*8; b+=wid*40*8; out+=wid*32*40;
 u v[40]={};
 const u x00=a[(0+g)*8+t+0];
 const u x01=a[(8+g)*8+t+0];
 const u x02=a[(0+g)*8+t+4];
 const u x03=a[(8+g)*8+t+4];
 const u x10=a[(16+g)*8+t+0];
 const u x11=a[(24+g)*8+t+0];
 const u x12=a[(16+g)*8+t+4];
 const u x13=a[(24+g)*8+t+4];
 const u y00=b[(0+g)*8+t+0];
 const u y01=b[(0+g)*8+t+4];
 const u y10=b[(8+g)*8+t+0];
 const u y11=b[(8+g)*8+t+4];
 const u y20=b[(16+g)*8+t+0];
 const u y21=b[(16+g)*8+t+4];
 const u y30=b[(24+g)*8+t+0];
 const u y31=b[(24+g)*8+t+4];
 const u y40=b[(32+g)*8+t+0];
 const u y41=b[(32+g)*8+t+4];
 #pragma unroll 1
 for(u r=0;r<n;r++){
 // IMMA output 0
 asm volatile("mma.sync.aligned.m16n8k32.row.col.s32.u8.u8.s32 {%0,%1,%2,%3},{%4,%5,%6,%7},{%8,%9},{%0,%1,%2,%3};":"+r"(v[0]),"+r"(v[1]),"+r"(v[2]),"+r"(v[3]):"r"(x00),"r"(x01),"r"(x02),"r"(x03),"r"(y00),"r"(y01));
 // IMMA output 6
 asm volatile("mma.sync.aligned.m16n8k32.row.col.s32.u8.u8.s32 {%0,%1,%2,%3},{%4,%5,%6,%7},{%8,%9},{%0,%1,%2,%3};":"+r"(v[24]),"+r"(v[25]),"+r"(v[26]),"+r"(v[27]):"r"(x10),"r"(x11),"r"(x12),"r"(x13),"r"(y10),"r"(y11));
 // IMMA output 2
 asm volatile("mma.sync.aligned.m16n8k32.row.col.s32.u8.u8.s32 {%0,%1,%2,%3},{%4,%5,%6,%7},{%8,%9},{%0,%1,%2,%3};":"+r"(v[8]),"+r"(v[9]),"+r"(v[10]),"+r"(v[11]):"r"(x00),"r"(x01),"r"(x02),"r"(x03),"r"(y20),"r"(y21));
 // IMMA output 8
 asm volatile("mma.sync.aligned.m16n8k32.row.col.s32.u8.u8.s32 {%0,%1,%2,%3},{%4,%5,%6,%7},{%8,%9},{%0,%1,%2,%3};":"+r"(v[32]),"+r"(v[33]),"+r"(v[34]),"+r"(v[35]):"r"(x10),"r"(x11),"r"(x12),"r"(x13),"r"(y30),"r"(y31));
 // IMMA output 4
 asm volatile("mma.sync.aligned.m16n8k32.row.col.s32.u8.u8.s32 {%0,%1,%2,%3},{%4,%5,%6,%7},{%8,%9},{%0,%1,%2,%3};":"+r"(v[16]),"+r"(v[17]),"+r"(v[18]),"+r"(v[19]):"r"(x00),"r"(x01),"r"(x02),"r"(x03),"r"(y40),"r"(y41));
 // IMMA output 5
 asm volatile("mma.sync.aligned.m16n8k32.row.col.s32.u8.u8.s32 {%0,%1,%2,%3},{%4,%5,%6,%7},{%8,%9},{%0,%1,%2,%3};":"+r"(v[20]),"+r"(v[21]),"+r"(v[22]),"+r"(v[23]):"r"(x10),"r"(x11),"r"(x12),"r"(x13),"r"(y00),"r"(y01));
 // IMMA output 1
 asm volatile("mma.sync.aligned.m16n8k32.row.col.s32.u8.u8.s32 {%0,%1,%2,%3},{%4,%5,%6,%7},{%8,%9},{%0,%1,%2,%3};":"+r"(v[4]),"+r"(v[5]),"+r"(v[6]),"+r"(v[7]):"r"(x00),"r"(x01),"r"(x02),"r"(x03),"r"(y10),"r"(y11));
 // IMMA output 7
 asm volatile("mma.sync.aligned.m16n8k32.row.col.s32.u8.u8.s32 {%0,%1,%2,%3},{%4,%5,%6,%7},{%8,%9},{%0,%1,%2,%3};":"+r"(v[28]),"+r"(v[29]),"+r"(v[30]),"+r"(v[31]):"r"(x10),"r"(x11),"r"(x12),"r"(x13),"r"(y20),"r"(y21));
 // IMMA output 3
 asm volatile("mma.sync.aligned.m16n8k32.row.col.s32.u8.u8.s32 {%0,%1,%2,%3},{%4,%5,%6,%7},{%8,%9},{%0,%1,%2,%3};":"+r"(v[12]),"+r"(v[13]),"+r"(v[14]),"+r"(v[15]):"r"(x00),"r"(x01),"r"(x02),"r"(x03),"r"(y30),"r"(y31));
 // IMMA output 9
 asm volatile("mma.sync.aligned.m16n8k32.row.col.s32.u8.u8.s32 {%0,%1,%2,%3},{%4,%5,%6,%7},{%8,%9},{%0,%1,%2,%3};":"+r"(v[36]),"+r"(v[37]),"+r"(v[38]),"+r"(v[39]):"r"(x10),"r"(x11),"r"(x12),"r"(x13),"r"(y40),"r"(y41));
 }
 #pragma unroll
 for(int p=0;p<10;p++){
   #pragma unroll
   for(int h=0;h<4;h++)out[(16*(p/5)+g+8*(h/2))*40+(p%5)*8+2*t+h%2]=v[4*p+h];
 }
}
