'use strict';
// Supplemental check after the acquisition-specific replay. No device access.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const zlib = require('node:zlib');
const path = require('node:path');
const integer = x => Number.isSafeInteger(x) && x >= 0;
const four = (a, fn) => Array.isArray(a) && a.length === 4 && a.every(fn);

function field(x) {
  assert(four(x.rc, integer) && four(x.types, t => t === null || integer(t)));
  if (!('ns' in x)) {
    assert.deepEqual(Object.keys(x).sort(), ['rc', 'types']);
    return 'unavailable';
  }
  assert.deepEqual(Object.keys(x).sort(), ['ns', 'rc', 'types', 'us']);
  assert(x.rc.every(t => t === 0) && x.types.every(t => t === 3 || t === 4));
  assert(four(x.ns, Number.isSafeInteger) && four(x.us, Number.isSafeInteger));
  assert(x.ns[0] === 0 && x.us[0] === 0);
  // Apply one tolerance to every interval, including the two crossing intervals.
  const t = x.us.map(u => BigInt(u) * 1000n);
  const v = x.ns.map(n => BigInt(n));
  for (let end = 1; end < 4; end++) {
    for (let begin = 0; begin < end; begin++) {
      const dt = t[end] - t[begin], dv = v[end] - v[begin];
      if (dt < 0n || dv < 0n || dv > dt + 1000000n) return 'inconsistent';
    }
  }
  return 'within_pair_bounds';
}

function supplement(d) {
  assert.equal(d.format, 'dv2-contiguous-1');
  assert(['duration', 'pilot'].includes(d.mode));
  assert(d.complete === true && d.attempted_gpu === true);
  for (const k of ['exception_type', 'synthetic', 'unreadable']) assert(!(k in d));
  assert(integer(d.shots_saved) && d.shots_saved > 0 && d.shots_saved % 16 === 0);
  const clock = d.clock_events;
  assert.equal(clock.version, 'clock-field-bracket/1');
  assert.deepEqual(Object.keys(clock.values).sort(), ['sw_power', 'sw_thermal']);
  const result = {pair_bounds_only: true, qualification: null};
  for (const k of ['sw_power', 'sw_thermal']) result[k] = field(clock.values[k]);
  return result;
}

if (require.main === module) {
  try {
    const raw = fs.readFileSync(path.join(process.argv[2], 'run.json.gz'));
    const out = supplement(JSON.parse(zlib.gunzipSync(raw)));
    console.log(JSON.stringify(out));
    if (out.sw_power !== 'within_pair_bounds' || out.sw_thermal !== 'within_pair_bounds')
      process.exitCode = 2;
  } catch {
    console.error('No usable four-read device record.');
    process.exitCode = 1;
  }
}
module.exports = {field, supplement};
