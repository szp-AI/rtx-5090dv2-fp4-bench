/* CPU-only test of data transport and exact verification on synthetic FP4 panels.
   Build as a local DLL with Clang on x86-64 (BMI2 and POPCNT). No CUDA calls.
   Each output is a little-endian FP32 word. Dimensions are fixed by the harness.
*/
#include <stdint.h>
#include <string.h>
#include <immintrin.h>
typedef uint32_t U;
typedef uint64_t Q;
#define API __declspec(dllexport)
enum { M=510, WORDS=M*8192, PANEL=6144, MASK=(1u<<26)-1u, L=86080 };
static const U code[6]={4,8,12,9,13,14};
typedef struct {
    Q chi[64], negative[2], twice[2];
    U spectrum[2][64], sa[256], vb[6][16][256];
    U nonce;
} Tables;
static inline U tag(const Tables *t,U id,U m) {
    return ((id*M+m)*0x15739b1u+t->nonce)&MASK;
}
static inline U fp(int x){
    float f=(float)x*16384.f;U word;
    memcpy(&word,&f,4);return word;
}
static inline Q signs(U z,U dom) {
    U a=(z*(2*dom+3)+dom*153973u)&MASK;
    U b=((a^0x2345678u)*0x183def1u+dom)&MASK;
    /* Fixed sign on coordinate 5. Six reserved Walsh indices plus the anchor
       make the remaining sign bits injective on this 26-bit domain. */
    Q ac=~(63ULL|256ULL|65536ULL|(1ULL<<32));
    Q tmp=(Q)a|((Q)b<<26);
    for (U j=0;j<3;++j)tmp|=(Q)(__builtin_popcount((a>>(6*j))&63)&1)<<(52+j);
    return _pdep_u64(tmp,ac)|(1u<<5);
}
API U table_bytes(void){return sizeof(Tables);}
API U prepare(Tables *t,U nonce,const int32_t *weights){
    if(nonce>MASK)return 0;
    memset(t,0,sizeof(*t));t->nonce=nonce;
    for(U u=0;u<64;++u)for(U v=0;v<64;++v)
        t->chi[u]|=(Q)(__builtin_popcount(u&v)&1)<<v;
    for(U b=0;b<2;++b){
        int f[64];
        for(U v=0;v<64;++v){
            int k=weights[b*64+v];
            if(!k||k<-2||k>2)return 0;
            t->negative[b]|=(Q)(k<0)<<v;
            t->twice[b]|=(Q)(k==2||k==-2)<<v;
            f[v]=k;
        }
        for(U d=1;d<64;d*=2)for(U i=0;i<64;i+=2*d)for(U j=i;j<i+d;++j){
            int a=f[j],b0=f[j+d];f[j]=a+b0;f[j+d]=a-b0;
        }
        for(U u=0;u<64;++u){
            if(!f[u])return 0;
            t->spectrum[b][u]=fp(f[u]);
        }
    }
    for(U i=0;i<256;++i)t->sa[i]=0x11111111u|_pdep_u32(i,0x88888888u);
    for(U h=0;h<6;++h){
        U order[8];
        for(U j=0;j<4;++j){
            U a=(code[h]>>(2*(j>>1)))&3,b=(code[5-h]>>(2*(j>>1)))&3;
            if(a==b)return 0;
            order[j]=4*(a*2+j%2);
            order[j+4]=4*(b*2+j%2);
        }
        for(U s=0;s<16;++s){
            U mag=((t->twice[0]>>(4*s))&15)|(((t->twice[1]>>(4*s))&15)<<4);
            U base=0;
            for(U v=0;v<8;++v)base|=(1+((mag>>v)&1))<<order[v];
            for(U i=0;i<256;++i){
                U z=base;
                for(U v=0;v<8;++v)z|=((i>>v)&1)<<(3+order[v]);
                t->vb[h][s][i]=z;
            }
        }
    }
    return 1;
}
/* Two precomputed spectra. This oracle neither reads the encoded panels nor
   executes dot products. All nonzero results are exactly representable. */
API U reference(const Tables *t,U id,U *restrict out){
    if(id>=L)return 0;
    for(U m=0;m<M;++m){
        U z=tag(t,id,m);
        Q base=signs(z,3);
        for(U a=0;a<2;++a){
            Q row=signs(z,4+a),col=base^(a?0x8888888888888888ULL:0);
            U shift=(z>>(6*a))&63,tmp[64],flip[64];
            for(U i=0;i<64;++i){
                tmp[i]=t->spectrum[a][i^shift];
                flip[i]=(U)(col>>i)<<31;
            }
            for(U u=0;u<64;++u){
                U r=(U)(row>>u)<<31;
                for(U v=0;v<64;++v)out[64*u+v]=tmp[u^v]^r^flip[v];
            }
            out+=4096;
        }
    }
    return 1;
}
static inline U a64(U v){
    return ((v&15)<<2)|(((v>>8)&15)<<10)|(((v>>4)&15)<<18)|(((v>>12)&15)<<26);
}
static inline U b64(U v){return (v&0x0f0f0f0fu)<<2;}
static inline U offa(U r,U j){return r/16*128+16*(r&7)+4*(j&3)+(r>>3&1)+2*(j>>2);}
static inline U offb(U v,U j){return 1024+16*v+4*(j&3)+(j>>2);}
static inline U suba(U r,U j){return (1+(j>>2))*2048+r/16*128+16*(r&7)+8*(j&1)+(r>>3&1)+(j&2);}
static inline U subb(U v,U j){return (1+(j>>3))*2048+1024+16*v+8*(j&1)+((j&7)>>1);}
/* Physical R36 wire layout. Disjoint two-pair masks place independent signed
   basis vectors into each half's positions of the common B operand. */
API U encode(const Tables *t,U id,U *restrict buf){
    if(id>=L)return 0;
    for(U m=0;m<M;++m){
        U z=tag(t,id,m),h=(m+id)%6;
        U *p=buf+m*PANEL,*desc=buf+M*PANEL+9*m;
        Q col=signs(z,3),bs[2];
        for(U a=0;a<2;++a){
            Q x=signs(z,1+a),row=signs(z,4+a);
            bs[a]=x^t->negative[a]^t->chi[(z>>(6*a))&63];
            for(U j=0;j<4;++j)desc[4*a+j]=code[a?5-h:h]*0x11111111u;
            for(U u=0;u<64;++u){
                Q val=x^t->chi[u]^-(Q)((row>>u)&1);
                U r=a*64+u;
                for(U j=0;j<8;++j){
                    U w=t->sa[(val>>(8*j))&255];
                    p[offa(r,j)]=w;
                    p[suba(r,j)]=a64(w);
                    p[suba(r,j)+4]=a64(w>>16);
                }
            }
        }
        desc[8]=0x7f7f7f7fu;
        for(U v=0;v<64;++v){
            Q both=t->chi[v]^-(Q)((col>>v)&1);
            Q top=both^bs[0],bot=both^bs[1]^-(Q)((v&3)==3);
            for(U j=0;j<16;++j){
                U sign=((top>>(4*j))&15)|(((bot>>(4*j))&15)<<4);
                U w=t->vb[h][j][sign];
                p[offb(v,j)]=w;
                p[subb(v,j)]=b64(w);
                p[subb(v,j)+4]=b64(w>>4);
            }
        }
    }
    return 1;
}
/* Generic dot products for this input family. Decode K128 from the physical
   lane words. No access to transform tables, shot number, seed, or reference.
   Validate the two K64 copies too. Family uses identical metadata per 64 rows.
*/
API U emulate(const U *restrict buf,U *restrict out){
    U errors=0;
    for(U m=0;m<M;++m){
        const U *p=buf+m*PANEL,*d=buf+M*PANEL+9*m;
        errors|=d[8]^0x7f7f7f7fu;
        Q a[128],b[2][64],twice[2][64];
        U masks[2];
        for(U t=0;t<2;++t){
            U q=d[t*4]&15,lo=q&3,hi=q>>2;
            if(lo>=hi)return 0;
            masks[t]=(0x11u<<(8*lo))|(0x11u<<(8*hi));
            for(U j=0;j<4;++j)errors|=d[4*t+j]^(q*0x11111111u);
        }
        if((masks[0]|masks[1])!=0x11111111u)return 0;
        for(U r=0;r<128;++r){
            Q signs=0;
            for(U j=0;j<8;++j){
                U w=p[offa(r,j)];
                errors|=(w&0x77777777u)^0x11111111u;
                signs|=(Q)_pext_u32(w,0x88888888u)<<(8*j);
                errors|=p[suba(r,j)]^a64(w);
                errors|=p[suba(r,j)+4]^a64(w>>16);
            }
            a[r]=signs;
        }
        for(U v=0;v<64;++v){
            Q sa=0,sb=0,da=0,db=0;
            for(U j=0;j<16;++j){
                U w=p[offb(v,j)];
                errors|=(w&0x44444444u)|(((w^(w>>1))&0x11111111u)^0x11111111u);
                errors|=p[subb(v,j)]^b64(w);
                errors|=p[subb(v,j)+4]^b64(w>>4);
                sa|=(Q)_pext_u32(w>>3,masks[0])<<(4*j);
                sb|=(Q)_pext_u32(w>>3,masks[1])<<(4*j);
                da|=(Q)_pext_u32(w>>1,masks[0])<<(4*j);
                db|=(Q)_pext_u32(w>>1,masks[1])<<(4*j);
            }
            b[0][v]=sa;b[1][v]=sb;twice[0][v]=da;twice[1][v]=db;
        }
        for(U r=0;r<128;++r){
            U t=r>>6;
            for(U v=0;v<64;++v){
                Q diff=a[r]^b[t][v],dbl=twice[t][v];
                int dot=64+__builtin_popcountll(dbl)-2*(__builtin_popcountll(diff)+__builtin_popcountll(diff&dbl));
                out[64*r+v]=fp(dot);
            }
        }
        out+=8192;
    }
    return errors==0;
}
API U compare(const U *restrict x,const U *restrict y){
    U diff=0;
    for(U i=0;i<WORDS;++i)diff|=x[i]^y[i];
    return diff==0;
}
