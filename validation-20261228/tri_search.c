/* CPU-only enumeration of projections of a three-strip FP4 readback.
   Group numbers are reduced modulo ten. Search the six slot columns in
   order 0, 5, 4, 3, 2, 1. A visit to a slot advances the column by one. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint16_t M;
#define FULL 1023u
#define CAP 20000
static M words[CAP][20],used[7][CAP],member[20],ok[1024],opts[1024];
static const int order[6]={0,5,4,3,2,1};
static int n,pick[6],dist[121],count,solutions;
static unsigned char answer[24][120];
static int num(unsigned int x){return __builtin_popcount(x);}
static int shift(int x){return ((x<<1)&FULL)|(x>>9);}
static int digit(M x){return __builtin_ctz((unsigned)x);}
static int label(M set,int group){return !!(set&(1u<<group));}
static void register_column(void){
 for(int first=0;first<10;first++){
    int found[2],k=0;
    for(int i=0;i<20;i++)if(label(member[i],first))found[k++]=i;
    if(k!=2||found[1]-found[0]<7||found[1]-found[0]>13)return;
 }
 for(int start=0;start<20;start++)for(int s=1;s<=2;s++){
    M q=0;
    for(int j=0;j<6;j++)q|=member[(start+j*s)%20];
    if(!ok[q])return;
 }
 for(int step=0;step<10;step++){
    if(n>=CAP)exit(2);
    for(int i=0;i<20;i++)words[n][i]=(M)(1u<<((digit(member[i])+step)%10));
    n++;
 }
}
static void columns(int j,M a,M b){
 if(j==20){register_column();return;}
 M allowed=a;
 for(int s=1;s<=2;s++)if(j>=s*5){
   M v=0;for(int l=1;l<=5;l++)v|=member[j-s*l];
   if(num(v)!=5)return;
   allowed&=opts[v];
 }
 while(allowed){
   M t=allowed&-allowed;allowed^=t;
   member[j]=t;columns(j+1,b,a^t);
 }
}
static void complete(void){
 int last[10],gap=0;unsigned char r[120];
 for(int i=0;i<10;i++)last[i]=-200;
 for(int t=0;t<240;t++){
   int x=digit(words[pick[t%6]][(t/6)%20]);
   if(t>=120&&t-last[x]>gap)gap=t-last[x];
   last[x]=t;r[t%120]=(unsigned char)x;
 }
 if(gap>120)exit(3);
 count++;dist[gap]++;
 if(gap<=13){
    if(solutions>=24)exit(4);
    memcpy(answer[solutions++],r,sizeof r);
 }
}
static void place(int level,int length){
 if(level==6){complete();return;}
 int index=order[level];M can[20];
 for(int r=0;r<20;r++){
    M bits=FULL;
    /* For this visit, all six intervals of length six containing it. */
    for(int before=0;before<6;before++){
       M cover=0;
       for(int k=0;k<level;k++){
           int j=order[k],dx=j-index;
           int w=(r+(dx< -before)-(dx>5-before)+20)%20;
           cover|=words[pick[j]][w];
       }
       bits&=opts[cover];
       if(!bits)return;
    }
    can[r]=bits;
 }
 /* All unassigned positions form one consecutive block. Any of them
    has the same relative order to all placed positions, so this condition
    can only get stronger when a new column is placed. */
 int next=0;
 for(int i=0;i<length;i++){
    int k=used[level][i],j=0;
    while(j<20&&(words[k][j]&can[j]))j++;
    if(j==20)used[level+1][next++]=(M)k;
 }
 for(int i=0;i<next;i++){
    int k=used[level+1][i];
    if(!level&&words[k][0]!=1)continue;
    pick[index]=k;place(level+1,next);
 }
}
static int compare(const void *x,const void *y){return memcmp(x,y,120);}
int main(int argc,char **argv){
 for(int t=1023;t>0;t--){
   if(num(t)==6&&num(t|shift(t))>=9)ok[t]=1;
   if(ok[t]||opts[t])for(int k=0;k<10;k++)if(label((M)t,k))opts[t^(1<<k)]|=(M)(1<<k);
 }
 member[0]=1;columns(1,FULL,FULL^1);
 if(n!=19560)return 5;
 for(int i=0;i<n;i++)used[0][i]=(M)i;
 place(0,n);
 if(solutions!=24||count!=816)return 6;
 qsort(answer,24,120,compare);
 if(argc==1){
   printf("Columns %d compatible orders %d with gap at most 13 count %d\n",n,count,solutions);
   for(int i=0;i<=120;i++)if(dist[i])printf("gap %d count %d\n",i,dist[i]);
 }else if(argc==2&&!strcmp(argv[1],"--rows")){
   for(int i=0;i<solutions;i++){
      if(i&&compare(answer[i-1],answer[i])>=0)return 7;
      for(int j=0;j<120;j++)putchar('0'+answer[i][j]);
      putchar('\n');
   }
 }else return 8;
 return 0;
}
