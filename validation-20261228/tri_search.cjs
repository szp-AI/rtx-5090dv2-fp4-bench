'use strict';
// Exhaustive start-normalized three-strip layouts. CPU integer sets only.
const a=require('node:assert/strict');
function columns(){
 const out=[],m=1023;
 function pop(w){let n=0;while(w){w&=w-1;n++}return n}
 const ok=Array.from({length:1024},(_,t)=>pop(t)===6&&pop(t|((t<<1)&m)|(t>>9))>=9)
 let states=Array(21).fill(0)
 function test(t,x,s){
     if(t.length<5*s)return true
     let w=1<<x;
     for(let j=1;j<=5;j++)w|=1<<t[t.length-j*s];
     return ok[w]
 }
 function dfs(t,a,b){
   let n=t.length;states[n]++;
   if(n===20){
     let q=t.slice();for(let i=0;i<10;i++){
       if(!test(q,t[i],1)||!test(q,t[i],2))return;
       q.push(t[i])
     }
     out.push(t);return
   }
   for(let u=a;u;u&=u-1){
      let g=u&-u,x=31-Math.clz32(g),prev=t.indexOf(x);
      if(prev>=0&&(n-prev<7||n-prev>13))continue;
      if(!test(t,x,1)||!test(t,x,2))continue;
      dfs(t.concat(x),b,a^g)
   }
 }
 dfs([0],m,m-1)
 return [out,states]
}
function assemble(data){
 const U=1023,N=20,d=data.length;
 const pop=w=>{let v=0;while(w){v++;w&=w-1}return v};
 const ok=Array(1024).fill(false),add=new Uint16Array(1024)
 for(let j=1023;j>=0;j--){
    if(pop(j)===6&&pop(j|((j<<1)&U)|(j>>9))>=9)ok[j]=true;
    if(ok[j])for(let s=j;s;s&=s-1){let h=s&-s;ok[j^h]=true;add[j^h]|=h}
 }
 const opts=data.flatMap(row=>Array.from({length:10},(_,z)=>Uint16Array.from(row,k=>1<<((k+z)%10))));
 const log=t=>31-Math.clz32(t);
 let nodes=Array(7).fill(0),ex=[];const dist=Array(121).fill(0)
 const y=Array.from({length:7},()=>new Int32Array(10*d)),m=Array.from({length:7},()=>new Uint16Array(20)),s=Array(6);
 for(let k=0;k<d*10;k++)y[0][k]=k;
 function dfs(i,size){
    
    nodes[i]++
    if(i===6){
       let win=0;
       let last=Array(10).fill(-180)
       for(let t=0;t<240;t++){
          let v=log(opts[s[t%6]][Math.floor(t/6)%20]);
          if(t>=120)win=Math.max(win,t-last[v]);last[v]=t;
       }
       dist[win]++;
       if(win<=13)ex.push(s.slice());
       return
    }
    // Every contiguous cut through the selected slots must extend to a
    // six-element set touching nine residues after a second segment.
    let eligible=m[i]
    for(let r=0;r<N;r++){
       let mask=0;
       for(let j=0;j<i;j++)mask|=opts[s[j]][r]
       let can=add[mask];
       for(let c=0;c<i;c++){
          mask^=opts[s[c]][r]|opts[s[c]][(r+1)%20];
          can&=add[mask];
       }
       if(!can)return;
       eligible[r]=can;
    }
    let count=0;
    outer:for(let f=0;f<size;f++){
       let p=y[i][f],w=opts[p];
       for(let t=0;t<N;t++)if(!(w[t]&eligible[t]))continue outer;
       y[i+1][count++]=p
    }
    for(let j=0;j<count;j++){s[i]=y[i+1][j];dfs(i+1,count)}
 }
 for(let col=0;col<d;col++){
   s[0]=10*col;
   for(let k=0;k<d*10;k++)y[1][k]=k;
   dfs(1,d*10)
 }
 return {nodes,ex,dist:dist.map((x,i)=>[i,x]).filter(r=>r[1])}
}
const [library]=columns();a.equal(library.length,1956);
const {nodes,ex,dist}=assemble(library);
a.equal(nodes[6],816);a.equal(ex.length,24);
a.deepEqual(dist,[[13,24],[14,168],[15,96],[16,144],[21,72],[26,96],[27,96],[28,48],[29,48],[43,24]]);
const rows=ex.map(p=>Array.from({length:120},(_,i)=>{
 const c=p[i%6];
 return (library[Math.floor(c/10)][Math.floor(i/6)]+c%10)%10;
}).join('')).sort();
a.equal(new Set(rows).size,24);
if(process.argv[2]==='--rows')console.log(rows.join('\n'));
else {a.equal(process.argv.length,2);console.log('Projection counts by maximum gap',dist)}
