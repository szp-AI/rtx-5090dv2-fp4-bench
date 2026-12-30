'use strict';
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {verify}=require('./scaling.cjs');
const q=JSON.parse(fs.readFileSync(path.join(__dirname,'scaling.json')));
const dir=process.argv[2];
verify(q,dir);
const cases=[
 z=>z.format='other',z=>z.accepted=true,z=>z.device_test=0,z=>z.source.groups.reverse(),
 z=>z.source.groups[0][0][0]=0,z=>z.source.groups[0].shift(),z=>z.source.groups[1][0][2]=-1,
 z=>z.result.all.limit.excess++,z=>z.result.all.efficient_drawn.certain++,
 z=>z.result.extremes.drawn.mad_scaled.reverse(),z=>z.result.extremes.limit.unchanged_better--,
 z=>z.result.all.limit.equal++,z=>z.result.all.drawn.high++
];
if(dir)cases.push(z=>z.source.cards.dv2.pl400.hi++,z=>z.source.digest.std='bad',
  z=>z.source.cross[1]++,z=>z.source.overlap['222'][0][2]++,z=>z.source.below[4]++,z=>z.source.claimed224++);
for(const change of cases){const x=structuredClone(q);change(x);assert.notDeepEqual(x,q);assert.throws(()=>verify(x,dir));}
console.log('Rejected',cases.length,'modified calculations');
