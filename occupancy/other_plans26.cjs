'use strict';
// External checkout at the R63 release. Read plans only. Never import its code.
const fs = require('node:fs'), path = require('node:path');
const {createHash} = require('node:crypto');
const assert = require('node:assert/strict');
const pins = {
  'r61/device.py': 'eab33f68c228703a31c7e54f49ab530767bbaac4d99e28779d5ec2fd23b5e852',
  'r62/trial12.py': '60ae323d5cbedcb54376a6550cb5eab598624d793f3b89cb02a0924070d8820b',
  'r63/trial24.py': '84e83de4def1a871ec4b29e5ac8c5f0dc925890763eaf4b16275167f8f5fbeec',
  'r62/targets.json': '36ea5dcbfd24406162c7a721f0c6d2248d7357beec8a7c4c3f9078d59db5a567',
  'r63/targets24.json': '31d897df10d51d44575144ae09bc6f0e20344371381ab2e694f257fc07dfad88'
};
const output = {device_run:false, qualification:null, plans:{}};
for (const [name,hash] of Object.entries(pins)) {
  const data = fs.readFileSync(path.join(process.argv[2],name));
  assert.equal(createHash('sha256').update(data).digest('hex'),hash);
  if (name.endsWith('.py')) continue;
  const plan = JSON.parse(data);
  assert.equal(plan.device_run,false);
  const labels = plan.inputs.samples.map(s => s.output_sha256);
  assert.equal(labels.length,11);
  assert.equal(new Set(labels).size,11);
  let inside = 0, between = 0, last = null;
  const used = new Set();
  for (const [,index,,,count] of plan.schedule) {
    assert([1,4].includes(count) && labels[index]);
    inside += count-1;
    between += Number(labels[index]===last);
    last = labels[index];
    used.add(last);
  }
  assert.equal(used.size,11);
  const batches = plan.schedule.length;
  assert.deepEqual([batches,inside,between],[238,636,227]);
  output.plans[name.split('/')[0]] = {batches,reads:batches+inside,inside,between,
                                     single_omission_matches:inside+between};
}
console.log(JSON.stringify(output));
