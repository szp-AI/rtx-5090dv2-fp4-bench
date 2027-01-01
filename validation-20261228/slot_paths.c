/* Exhaustive chronological search over 60-visit repeated FP4 readback
   words. No device or filesystem operations. C11 with popcount and ctz. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <inttypes.h>
#include <string.h>

typedef uint32_t M;
typedef uint64_t T;
static const int limits[2][8]={{6,10,14,18,22,26,29,30},{6,12,16,20,24,27,30,30}};
#define N 30
#define ALL ((1u<<N)-1u)
static M extend[2][6][142506];
static int sets[2];
static M coeff[31][7],offset[1<<15],high[6][1<<15];
static unsigned char bits[1<<15];
static int num(M t){return __builtin_popcount(t);}
static int number(M x){return __builtin_ctz(x);}
static M low(M x){return x&-x;}
static M rankset(M x){return offset[x&32767]+high[bits[x&32767]][x>>15];}

static void indexer(void){
 for(int i=0;i<=30;i++){
   coeff[i][0]=1;
   for(int k=1;k<=6;k++)coeff[i][k]=i?coeff[i-1][k]+coeff[i-1][k-1]:0;
 }
 for(M t=0;t<32768;t++){
   int n=num(t);bits[t]=n;
   if(n>5)continue;
   int h=0;
   for(M q=t;q;q^=low(q)){
     int i=number(q);h++;
     offset[t]+=coeff[i][h];
     for(int k=0;k<=5-n;k++)high[k][t]+=coeff[i+15][k+h];
   }
 }
}
static int good(int which,M x){
 for(int i=0;i<8;i++){
  if(num(x)<limits[which][i])return 0;
  x|=((x<<1)&ALL)|(x>>29);
 }
 return x==ALL;
}
static void table(void){
 indexer();
 for(M m=63;m<=ALL;){
  for(int k=0;k<2;k++)if(good(k,m)){
    sets[k]++;
    for(M w=m;w;w^=low(w)){
      M t=low(w);
      extend[k][5][rankset(m^t)]|=t;
    }
  }
  M plus=m+low(m);
  m=plus | (((plus^m)>>2)/low(m));
 }
 for(int k=0;k<2;k++){
   for(int n=5;n>0;n--){
     for(M t=(1u<<n)-1;t<=ALL;){
       if(extend[k][n][rankset(t)]){
         for(M w=t;w;w^=low(w))extend[k][n-1][rankset(t^low(w))]|=low(w);
       }
       M plus=t+low(t);t=plus|(((t^plus)>>2)/low(t));
     }
   }
 }
}

static M entries[60];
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
static T halves;
static void finish(void){
   for(int j=0;j<60;j++){
      for(int step=1;step<=2;step++){
         if(j+step*5<60)continue;
         M seq=0;for(int k=0;k<=5;k++)seq|=entries[(j+k*step)%60];
         if(!good(step-1,seq))return;
      }
   }
   if(size>=4000)exit(5);
   for(int j=0;j<60;j++)saved[size][j]=(unsigned char)number(entries[j]);
   size++;
}
/* Visits 30..59 must complete the opposite marker's permutation.
   row, u, v contain the five most recent values globally and per marker. */
static void back(int t,M free,M row,M u,M v,M avail){
  if(t==60){finish();return;}
  M opt=avail&free&extend[1][5][rankset(u)]&extend[0][5][rankset(row)];
  if(t>=50){
    // Prune when any wrap window can no longer be completed.
    for(int stride=1;stride<=2;stride++){
       for(int pos=t;pos>=t-5*stride&&pos+5*stride>=60;pos-=stride){
           M members=0;int k=0;
           for(int j=pos;j<=pos+5*stride;j+=stride)if(j<t||j>=60){members|=entries[j%60];k++;}
           if(num(members)!=k)return;
           opt&=extend[stride-1][k][rankset(members)];
       }
    }
  }
  while(opt){
    M x=low(opt);opt-=x;
    entries[t]=x;
    back(t+1,free^x,(row^entries[t-5])|x,v,(u^entries[t-10])|x,ALL^avail);
  }
}
static void dfs(int t,M free,M row,M u,M v){
 if(t==30){halves++;M odds=0;for(int j=1;j<30;j+=2)odds|=entries[j];back(t,ALL,row,u,v,odds);return;}

 M options=free&extend[1][t>=10?5:t/2][rankset(u)]&extend[0][t>=5?5:t][rankset(row)];
 if(t>=10)u^=entries[t-10];
 if(t>=5)row^=entries[t-5];
 while(options){
   M x=low(options);options-=x;
   entries[t]=x;
   dfs(t+1,free^x,row|x,v,u|x);
 }
}
int main(int argc,char **argv){
 table();
 if(sets[0]!=63280||sets[1]!=17155)return 1;
 entries[0]=1;
 for(int i=1;i<=15;i++){
   entries[1]=1u<<i;
   dfs(2,ALL^(1u|entries[1]),1u|entries[1],1,entries[1]);
 }
 if(halves!=3639338)return 4;
 if(argc==1)printf("Valid halves %" PRIu64 "\n",halves);
 return output(argc,argv);
}
