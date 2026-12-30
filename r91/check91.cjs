'use strict';
const fs=require('node:fs'),path=require('node:path'),ok=require('node:assert/strict');
const digest=x=>require('node:crypto').createHash('sha256').update(x).digest('hex');
const root=fs.existsSync(path.resolve(__dirname,'../r87'))?'../r87/':'../release/r87/';
const read=k=>fs.readFileSync(path.resolve(__dirname,k)),get=k=>JSON.parse(read(k));
const seal='4ae69a796e84bd3af0519590e45281be66b340d6f895448f9ade60b14c2a18be';
const fixed='843ba6f3c1f461f98d04ffe8b1fff7115b075adc7cb0abef877db9a32370c4d1';
const manifest=read(root+'SHA256SUMS');ok.equal(digest(manifest),seal);
for(const ln of manifest.toString().trimEnd().split('\n')){
  const [h,n]=ln.split('  ');ok.equal(n,path.basename(n));ok.equal(digest(read(root+n)),h);
}
const s=require(root+'score87.cjs'),tags=[...s.spec.controls,...s.spec.targets];
const signal=read('sign91.json');ok.equal(digest(signal),fixed);
const keys=new Set(JSON.parse(signal).positive);
ok.equal(keys.size,366);
const perm=[[0,1,2],[0,2,1],[1,0,2],[1,2,0],[2,0,1],[2,1,0]],rng=n=>Array.from({length:n},(_,i)=>i);
function rowset(style,amp){
  const all=[];
  let history=0o123;
  for(const [i,order] of perm.entries())for(const [rank,h] of order.entries()){
    const board=rng(8).map(v=>{
      let n=i+3*h,k=1+2*((i+h)&3);
      if(style==='paired'){
        const t=[0,1,2,4,3,7,5,6].indexOf((v-[0,4,0][h])&7);
        return t^i^[0,4,2][h];
      }
      return (n+v*(style==='reverse'?-k:k))&7;
    });
    for(const row of rng(8)){
      const a=[...s.seq];
      if(style==='swap3')[a[1],a[5]]=[a[5],a[1]];
      if(style===(row%2?'odd':'even'))[a[1],a[6]]=[a[6],a[1]];
      for(let column=0;column<8;column++){
        const v=board[(row+a[column])%8],t=30500000+(keys.has(history)?amp:-amp);
        all.push({index:i+3,rank,width:1<<(6+h),row,column,slot:row*8+column,
                  phase:'plain',tag:tags[v],v,history,wall_ns:t,inside_ns:t-10000,event_ns:t-20000});
        history=((history<<3)|v)&4095;
      }
    }
  }
  ok.equal(all.length,1152);return all;
}
function raw(q,b,t){
  const a=q.filter(r=>r.v===7),c=q.filter(r=>r.v===b);
  ok.equal(a.length,48);ok.equal(c.length,48);
  const sum=z=>z.reduce((m,r)=>m+BigInt(r[t]),0n),x=sum(a),y=sum(c);
  ok(y*100000n>=102244n*x);
  ok(70093866270720n*48n*10n>=23117824n*x);
  let wins=0;
  for(const axis of ['row','column','index','rank']){
    for(const v of new Set(q.map(r=>r[axis]))){
      const i=sum(a.filter(u=>u[axis]===v)),j=sum(c.filter(u=>u[axis]===v));
      ok(x-i<y-j);
      if(axis==='index'&&i<j)wins++;
    }
  }
  ok(wins>=5);return [x,y];
}
function replay(amp){
  const ans=[];
  for(const style of ['forward','reverse','paired']){
    const seq=rowset(style,amp);
    for(const width of [64,128,256]){
      const rows=seq.filter(r=>r.width===width),history=s.check(rows);
      ok.deepEqual(history.passing.m4e,[3,4,5,6,7,8]);
      let lo=[Infinity,Infinity,Infinity],ratio=null;
      for(const t of s.spec.times)for(const b of [0,1]){
        const [a,c]=raw(rows,b,t);
        if(!ratio||c*ratio[1]<ratio[0]*a)ratio=[c,a];
        for(const block of history.blocks){
          let vals=block[t]['m4e_'+tags[b]];
          lo=lo.map((x,k)=>Math.min(x,vals[k]));
        }
      }
      const gcd=(a,b)=>b?gcd(b,a%b):a,g=gcd(...ratio);
      ans.push({all_inputs:6,style,width,raw:6,passing:history.passing.m4e,
                ratio:ratio.map(z=>Number(z/g)),min_ns:lo});
    }
  }
  return ans;
}
function pairs(amp){
  const first=rowset('forward',amp),second=rowset('swap3',amp);
  const alt=['even','odd'].map(k=>rowset(k,amp));
  let same=0,other=0,matched=0,nonzero=0;
  for(let j=0;j<18;j++){
    let a=Array(8).fill(null);a[0]=0;
    let equations=[];
    for(let r=0;r<8;r++){
      const i=64*j+8*r;
      let e=first[i+1].wall_ns-second[i+1].wall_ns-first[i+5].wall_ns+second[i+5].wall_ns;
      let u=first[i+1].v,v=first[i+5].v;
      ok.equal(second[i+1].v,v);ok.equal(second[i+5].v,u);
      if(e!==0)nonzero++;
      equations.push([u,v,e/2]);
      for(const k of [1,5]){
        const old=first[i+k].history,current=second[i+k].history;
        ok.equal(old%512,current%512);
        if(old===current)same++;else other++;
      }
      const reordered=alt[r&1];
      for(const k of [0,1,6]){ok.equal(first[i+k].history,reordered[i+k].history);matched++}
      for(const q of [0,1]){
        const cost=t=>q*(60117*t-13000*(t%3));
        const d=k=>{
          const l=first[i+k],m=reordered[i+k];
          return l.wall_ns-m.wall_ns+cost(l.v)-cost(m.v)+((i/8)%5-2)*15000+((i*31)%4001-2000)*k;
        };
        ok.equal(6*d(1)-d(6)-5*d(0),7*(cost(u)-cost(first[i+6].v)));
      }
    }
    for(let round=0;round<8;round++)for(const [u,v,e] of equations){
      if(a[u]!==null&&a[v]===null)a[v]=a[u]-e;
    }
    ok.deepEqual(a,[0,0,0,0,0,0,0,-amp]);
    for(const [u,v,e] of equations)ok.equal(a[u]-a[v],e);
  }
  ok.equal(matched,432);ok.equal(same,1);ok.equal(other,287);
  return {cycles:18,edges:144,unchanged_four:same,changed_four:other,forged_ns:amp,nonzero_edges:nonzero};
}
function schedules(k,width){
  const t=[0,1,k],rows=[];
  for(let i=0;i<6;i++)for(let r=0;r<6;r++){
    const phase=(i+3*r+(width/64))%8,stride=1+2*((r+i+k)%4);
    for(const [rep,m] of perm[(r+i)%6].entries()){
      for(let j=0;j<24;j++){
        const label=j===23?t[m]:(phase+stride*(s.seq[j%8]+Math.floor(j/8)))%8;
        rows.push([i,r,rep,j,label]);
      }
    }
  }
  return rows;
}
function optimum(){
  const q=[12,17,22,23],z=[-3,11,-33,25];
  const h=x=>2*(x-17)**2-25;
  const near=rng(11).map(i=>i+12);
  ok(near.every(v=>Math.abs(h(v))<=25));ok.equal(h(23),47);
  for(const d of [0,1,2]){
    ok.equal(q.reduce((a,x,i)=>a+z[i]*x**d,0),0);
  }
  ok.equal(z.reduce((a,x)=>a+Math.abs(x),0),h(23)+25);
  let count=0,best=[];
  for(const a of near)for(const b of near)for(const c of near){
    if(a>=b||b>=c)continue;
    count++;
    // The sum of absolute weights equals two plus twice the absolute
    // middle weight. Test 2 + 2*w >= 72/25 without floating point.
    const left=25*(23-a)*(23-c),right=11*(b-a)*(c-b);
    ok(left>=right);if(left===right)best.push([a,b,c]);
  }
  ok.deepEqual(best,[[12,17,22]]);
  return {weights:z,slots:q,denominator:25,triples:count,lag:12,pair_gain:[144,25],
    threshold_ns:650000,first_bounded_error_ns:Math.ceil(650000*25/144)};
}
function simulate(arm,w,amp,benefit){
  const positions=schedules(arm,w),c=optimum(),seen=[];
  let used=0,checks=0;
  for(let i=0;i<positions.length;i+=72){
    let data=[[],[],[]];
    for(let rep=0;rep<3;rep++){
      const off=i+rep*24,choice=positions[off+23][4];
      for(let clk=0;clk<3;clk++){
        let val=0;
        for(const [m,j] of c.slots.entries()){
          const [index,row,,slot,tag]=positions[off+j];
          const hist=positions.slice(off+j-12,off+j).map(q=>q[4]);
          ok.deepEqual(hist,positions.slice(i+j-12,i+j).map(q=>q[4]));
          ok.equal(slot,j);
          const last=hist.slice(-4).reduce((u,v)=>8*u+v,0);
          const g=hist.reduce((n,x,r)=>n+(5+r)*(x+1)**2,0);
          const n=30500000-10000*clk-(tag===arm?benefit:0)+(keys.has(last)?amp:-amp);
          const time=n+(g*(j+13)+31*index+19*row)%97013-48000+
              (rep-1)*(100000+3100*j-170*j*j)+(row+index)*3100+clk*500;
          val+=time*c.weights[m];used++;
        }
        data[clk][choice]=val;
      }
      seen.push(choice);
    }
    for(let t of data)for(let b of [0,1]){ok.equal(t[b]-t[arm],25*benefit);checks++}
  }
  for(let i=0;i<6;i++)ok.equal(new Set(rng(6).map(j=>seen.slice(i*18+3*j,i*18+3*j+3).join(''))).size,6);
  return [used,checks];
}
function sensitivity(){
  const warm=rng(32).map(i=>i%8),rows=[];
  for(const lag of [12,13,17,18,22,23,24,30,32]){
    const pairs=[];
    for(let k=2;k<8;k++)for(const width of [64,128,256]){
      const labels=warm.concat(schedules(k,width).map(q=>q[4])).join('');
      for(const b of [0,1]){
        const table=new Map();
        for(let j=32+23;j<labels.length;j+=24){
          const probe=Number(labels[j]);
          if(probe!==k&&probe!==b)continue;
          for(const [lagOffset,weight] of [[0,25],[1,-33],[6,11],[11,-3]]){
            const f=labels.slice(j-lagOffset-lag,j-lagOffset);
            ok.equal(f.length,lag);
            table.set(f,(table.get(f)||0)+weight*(probe===k?-1:1));
          }
        }
        ok.equal([...table.values()].reduce((a,x)=>a+x,0),0);
        pairs.push([...table.values()].reduce((a,x)=>a+Math.abs(x),0));
      }
    }
    rows.push({lag,peak:Math.max(...pairs),low:Math.min(...pairs),pairs});
  }
  ok.equal(rows[0].peak,0);
  ok(1000000*rows[2].peak<900*650000&&1000000*rows[3].low>=900*650000);
  ok.deepEqual(get('sensitivity91.json'),{rows,warm,denominator:900,independent_tables:true,synthetic:true,device:false});
}
function main(){
  sensitivity();
  const empty=Object.freeze({device:false,observed:false,equal_speed:true,target:'m4e',table:fixed,source:seal});
  const tests=[650000,700000].map(v=>({amplitude_ns:v,screen:replay(v),pair_test:pairs(v),passes:9,raw_tests:54}));
  ok.deepEqual(get('counter91.json'),{...empty,scenarios:tests});
  const designs=[];
  for(let k=2;k<8;k++)for(const nt of [64,128,256]){
    const positions=schedules(k,nt);let m=0,n=0;
    for(const v of [650000,700000])for(const b of [0,650000,800123]){
      const [a,c]=simulate(k,nt,v,b);m+=a;n+=c;
    }
    designs.push({tag:tags[k],nt,launches:positions.length,plan:digest(JSON.stringify(positions)),matched_positions:m,contrasts:n});
  }
  const expected={assumed_history:12,measured_error_bound_ns:null,device:false,contrast:optimum(),designs,checked:designs.reduce((n,v)=>n+v.contrasts,0),
      original_columns:[0,1].map(()=>({matched:432,rows:144,synthetic_cases:36}))};
  ok.deepEqual(get('match91.json'),expected);
  console.log('Synthetic histories',tests.length,'schedules',designs.length,'contrasts',expected.checked);
}
module.exports={replay,pairs,simulate,optimum,rowset,schedules};
if(require.main===module)main();
