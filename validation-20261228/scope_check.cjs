// Verify the released aggregate relations and the synthetic design only.
// The original PDH rows and local machine binding are intentionally not published.
const fs=require("node:fs"),path=require("node:path"),a=require("node:assert/strict");
const s=JSON.parse(fs.readFileSync(path.join(__dirname,"engine_scope.json"),"utf8"));
a.deepEqual(Object.keys(s).sort(),["association","design","paired","separate"]);
a.deepEqual(s.association,{linked:true,model_ambiguous:true,vendor_product_ambiguous:true});
const cases=[[],["a"],["b"],["c"],["d"]];
for(let i=2;i<=4;i++)for(const v of cases.filter(v=>v.length===i-1)){
  for(const item of "abcd") if(item>v.at(-1))cases.push([...v,item]);
}
a.equal(cases.length,16);
let eligible=0,denied=0;
for(const first of cases.slice(1))for(const second of cases.slice(1)){
  if(first.some(x=>x!=="d"&&second.includes(x)))eligible++;else denied++;
}
a.equal(eligible,4*(4**3-3**3));
a.deepEqual(s.design,{allowed:eligible,denied,rejections:135,hardware:false});
function read(v,n) {
  a.deepEqual(Object.keys(v).sort(),["busy","busy_without_label","foreign","foreign_label","mining_3d","neither_label","target"]);
  for(let x of Object.values(v))a(Number.isSafeInteger(x)&&x>=0&&x<=n);
  a.equal(v.target,n);a.equal(v.foreign,n);a.equal(v.neither_label,n);a.equal(v.foreign_label,n);
  a.equal(v.busy_without_label,v.busy);a.equal(v.busy,v.mining_3d);a.equal(v.busy,n-1);
}
a.equal(s.paired.pairs,120);
a.equal(s.paired.common_row_continuity,119);
a.equal(typeof s.paired.row_set_changed,"boolean");
a.equal(s.separate.model_ambiguous,true);
a.equal(s.separate.samples,12);
read(s.paired.counts,120);read(s.separate.counts,12);
console.log("Paired 119/120, separate 11/12, host controls",eligible,denied,"no device attestation");
