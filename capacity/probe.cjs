// Appended only to a temporary copy of each locked Node reviewer.
// The normal no-argument plan check runs first. Nothing is written by Node.
{
  const input = JSON.parse(require('node:fs').readFileSync(0,'utf8'));
  const {doc, rev, fixed, extra} = input;
  const run = () => rev === 'r61' ? replay(doc) : review(doc);
  const check = require('node:assert/strict');
  const result = run();
  if(rev !== 'r61') check(result.eligible && result.signal && result.qualification === null);
  const accept = (fn) => {
    try { fn(); return true; }
    catch(e) { if(e.code !== 'ERR_ASSERTION') throw e; return false; }
  };
  const seen = [];
  for(const [tag, a] of Object.entries(plan.arms)){
    const saved = doc.device_capacity[tag];
    // Enumerate by whole warps. Consume a register budget block by block.
    let free = 65536;
    for(let n=1; n*(a.nt/32)<=48; n++){
      free -= a.nt*a.reg;
      doc.device_capacity[tag] = n;
      const ok = accept(run);
      check.equal(ok,!fixed || free>=0);
      seen.push([tag,n,ok]);
    }
    doc.device_capacity[tag] = saved;
  }
  const missing = doc.device_capacity;
  delete doc.device_capacity;
  if(!fixed && rev==='r61') run();
  else check.throws(run, e=>e instanceof TypeError || e.code==='ERR_ASSERTION');
  doc.device_capacity = missing;
  if(extra){
    const paired = () => require('./balanced.cjs').verify(doc,extra.link,extra.second);
    paired();
    doc.device_capacity.q0=extra.second.device_capacity.q0=4;
    check.equal(accept(paired),!fixed);
    doc.device_capacity.q0=extra.second.device_capacity.q0=3;
    extra.second.device_capacity.unexpected=1;
    check.equal(accept(paired),!fixed);
  }
  console.log(JSON.stringify(seen));
}
