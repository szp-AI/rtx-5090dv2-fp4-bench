/* Offline FP4 coverage cross-check. Enumerate valid 30-visit halves,
   pair their complementary marker sets, then check the two joins directly.
   C11, 64-bit target. Maximum allocation under 200 MiB. */
#include <stdint.h>
#include <stdio.h>
#include <inttypes.h>
#include <stdlib.h>
#include <string.h>
typedef uint32_t U;
typedef uint64_t Wide;
/* Deterministic normalized rows. Default output is a short count. --rows
   emits one line per valid word. A size or duplicate error is fatal. */
static unsigned char saved[4000][60];
static int size;
static int compare_rows(const void *a,const void *b){return memcmp(a,b,60);}
static int output(int argc,char **argv){
 if(size!=3231)return 7;
 qsort(saved,(size_t)size,60,compare_rows);
 for(int i=1;i<size;i++)if(compare_rows(saved[i-1],saved[i])==0)return 8;
 if(argc==1){printf("Complete normalized rows %d\n",size);return 0;}
 if(argc!=2||strcmp(argv[1],"--rows"))return 9;
 for(int i=0;i<size;i++){
    for(int j=0;j<60;j++)putchar('A'+saved[i][j]%26+((saved[i][j]>=26)?32:0));
    putchar('\n');
 }
 return ferror(stdout)?10:0;
}
#define FULL 1073741823u
#define H 524288u
#define CAP 4000000u
static U key[H],step1[H],step2[H];
static int profile[2][8]={{6,10,14,18,22,26,29,30},{6,12,16,20,24,27,30,30}};
static inline int indexbit(U v){return __builtin_ctz(v);}
static inline U one(U word){return word&-word;}
static inline U shift(U word){return (word>>29)|((word*2)&FULL);}
static inline U place(U five){
 U where=(five*2654435761u)>>(32-19);
 while(key[where]&&key[where]!=five)where=(where+1)&(H-1);
 return where;
}
static int valid(U six,int k){
 for(int d=0;d<8;d++){
    if(__builtin_popcount(six)<profile[k][d])return 0;
    six|=shift(six);
 }
 return 1;
}
static int totalsets[2];
static void combinations(int j,int h,U v){
 if(!h){
   for(int k=0;k<2;k++)if(valid(v,k)){
     totalsets[k]++;
     for(U r=v;r;r^=one(r)){
       U i=one(r),f=v^i,pos=place(f);
       key[pos]=f;(k?step2:step1)[pos]|=i;
     }
   }
   return;
 }
 for(int i=j;i<=30-h;i++)combinations(i+1,h-1,v|(1u<<i));
}
static inline U allowed(U five,int k){
 U i=place(five);return key[i]==five?(k?step2:step1)[i]:0;
}
/* Build lists using the 15 even entries in a half as the lookup key.
   Physical group names are normalized by translation and optional reflection. */
#define BUCKETS 4194304
typedef struct { U even,next; uint8_t col[30]; } Word;
static Word *pool;
static U first[BUCKETS],count;
static U bucket(U x){return (x*2654435761u)>>(32-22);}
static U column[30];
static void collect(U even){
 if(++count>=CAP){fputs("Increase CAP\n",stderr);exit(2);}
 U p=bucket(even);
 Word *w=pool+count;w->next=first[p];first[p]=count;w->even=even;
 for(int i=0;i<30;i++)w->col[i]=(uint8_t)indexbit(column[i]);
}
static void extend(int j,U unused,U even,U last,U color,U other){
 if(j==30){collect(even);return;}
 U available=unused;
 if(j==1)available&=(1u<<16)-1u;
 if(j>=10){
    available&=allowed(color,1);
    color^=column[j-10];
 }else{
    available&=~shift(color);
    available&=~((color>>1)|((color&1)<<29));
 }
 if(j>=5){
    available&=allowed(last,0);
    last^=column[j-5];
 }
 while(available){
    U x=one(available);available^=x;column[j]=x;
    extend(j+1,unused^x,j%2?even:even|x,last|x,other,color|x);
 }
}
static Wide found,joined,maxother,bygap[60],bydelta[61],second[16];
static U names[60][30];
static int group[60];
static int gaplimit;
static void record(void){
 int where[30],gap=0;U far=0;
 const U ordinary=(1u<<6)|(1u<<8)|(1u<<15)|(1u<<22)|(1u<<24);
 for(int i=0;i<60;i++){
    int x=group[i];
    if(i<30)where[x]=i;
    else {
       int d=30+abs(i-30-where[x]);if(d>gap)gap=d;
    }
    if(((1u<<((x+30-group[(i+59)%60])%30))&ordinary)==0)far++;
 }
 if(size>=4000)exit(4);
 for(int i=0;i<60;i++)saved[size][i]=(unsigned char)group[i];
 size++;
 found++;bygap[gap]++;bydelta[far]++;second[group[1]]++;
 if(far>maxother)maxother=far;
 if(gap>gaplimit)gaplimit=gap;
}
static int seam(int a,int b){
 for(int s=2;s>0;s--){
   for(int k=1;k<=5;k++)for(int j=0;j<s;j++){
     U v=0;for(int l=0;l<6;l++)v|=1u<<group[l<k?a+30+(l-k)*s+j:b+(l-k)*s+j];
     if(!valid(v,s-1))return 0;
   }
 }
 return 1;
}
static void match(const Word *x){
 U endA=0,endB=0;
 for(int i=0;i<30;i++)group[i]=x->col[i];
 for(int i=0;i<5;i++){
    endA|=1u<<x->col[25+i];
    endB|=1u<<x->col[20+2*i];
 }
 U opts=allowed(endA,0)&allowed(endB,1)&(FULL^x->even);
 for(;opts;opts^=one(opts)){
   int zero=indexbit(opts);
   for(int m=0;m<2;m++){
      int rot=zero+30*m;
      U ev=0;
      for(U bits=FULL^x->even;bits;bits^=one(bits)){
        int j=indexbit(bits);
        ev|=1u<<(m?(zero+30-j)%30:(j+30-zero)%30);
      }
      for(U n=first[bucket(ev)];n;n=pool[n].next){
         const Word *y=pool+n;
         if(y->even!=ev||(m&&y->col[1]==15))continue;
         joined++;
         for(int i=0;i<30;i++)group[30+i]=(int)names[rot][y->col[i]];
         if(seam(0,30)&&seam(30,0))record();
      }
   }
 }
}
int main(int argc,char **argv){
 pool=(Word*)calloc(CAP,sizeof(Word));
 if(!pool)return 3;
 for(int i=0;i<60;i++)for(int j=0;j<30;j++)names[i][j]=(i+(i>=30?30-j:j))%30;
 combinations(0,6,0);
 if(totalsets[0]!=63280||totalsets[1]!=17155)return 4;
 column[0]=1;
 extend(1,FULL^1,1,1,0,1);
 if(count!=3639338)return 5;
 if(argc==1){printf("Halves %u\n",count);fflush(stdout);}
 for(U n=1;n<=count;n++)match(pool+n);
 free(pool);
 if(maxother!=6||gaplimit!=37||joined!=3913214266ull||found!=3231)return 6;
 if(argc==1){
 printf("Paired %" PRIu64 " valid %" PRIu64 " maxGap %d maxOutside %" PRIu64 "\n",joined,found,gaplimit,maxother);
 for(int i=0;i<60;i++)if(bygap[i])printf("gap %d %" PRIu64 "\n",i,bygap[i]);
 for(int i=0;i<61;i++)if(bydelta[i])printf("other %d %" PRIu64 "\n",i,bydelta[i]);
 for(int i=1;i<=15;i++)if(second[i])printf("second %d %" PRIu64 "\n",i,second[i]);
 }
 return output(argc,argv);
}
