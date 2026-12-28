// CPU only. Read nine histograms of integer half-unit dot products from stdin.
// This checks representability, not instruction support or hardware rounding.
'use strict';
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const sizes = [1, 2, 4, 8, 16, 32, 64, 128, 256];

// All denominators are powers of two <= 16, so nonzero values are normal.
// Removing powers of two leaves exactly the significant integer bits.
function fits(value, bits) {
  let t = Math.abs(value);
  if (t < 2 ** bits) return true;
  while (t % 2 === 0) t /= 2;
  return t < 2 ** bits;
}

function halfQuarter(v) {
  return Math.abs(v) <= 4 * 65504 && fits(v, 11);
}

// Integer quantization of quarter units. A full group repeated a power
// of two times stays under 2^24 quarter units for these samples.
function quantize(v, truncate) {
  const mag = Math.abs(v);
  if (mag <= 2048) return v;
  const spacing = 2 ** (21 - Math.clz32(mag));
  const q = Math.floor(mag / spacing);
  const r = 2 * (mag % spacing);
  const up = !truncate && (r > spacing || (r === spacing && q % 2 === 1));
  return Math.sign(v) * spacing * (q + Number(up));
}

function check({n, bins}, index) {
  assert.equal(n, index === 0 ? 1 : 32768);
  assert(Array.isArray(bins));
  const chunks = sizes.map(() => 0);
  const double_serial_model_errors = {rne:[0,0], rtz:[0,0]};
  let total = 0, nonzero = 0, half_exact = 0, bf_exact = 0;
  for (const row of bins) {
    assert(Array.isArray(row) && row.length === 4 && row.every(Number.isSafeInteger));
    const [x, y, s, count] = row;
    assert((s === 1 || s === 2) && count > 0);
    total += count;
    assert(total <= 4177920);
    const limit = Math.min(2 * n, sizes.at(-1));
    assert(Number.isSafeInteger((Math.abs(x) + Math.abs(y)) * limit));
    const sum = x + y, numerator = sum * 2 * n * s * s;
    assert(Number.isSafeInteger(numerator)); // Also well inside the BF16 exponent range.
    if (numerator !== 0) nonzero += count;
    if (Math.abs(numerator) <= 16 * 65504 && fits(numerator, 11)) half_exact += count;
    if (fits(numerator, 8)) bf_exact += count;

    const length = n===1 ? 2 : 32;
    for (const tag of ['rne','rtz']) {
      for (let rev=0; rev<=1; ++rev) {
        let u=0;
        for (let j=0;j<length;++j) {
          u=quantize(u+(rev ? y : x),tag==='rtz');
          u=quantize(u+(rev ? x : y),tag==='rtz');
        }
        assert(Math.abs(u)*(2*n/length)<=2**24 && Math.abs(u)<=4*65504);
        if (u!==length*sum) double_serial_model_errors[tag][rev]+=count;
      }
    }
    // Each chunk starts at zero. A failed intermediate disqualifies all longer
    // chunks, even if the very next K64 addition would restore an exact sum.
    let completed = 0, q = 0;
    while (completed < limit) {
      q += x;
      if (!halfQuarter(q)) break;
      q += y;
      if (!halfQuarter(q)) break;
      ++completed;
    }
    for (let i = 0; i < sizes.length; ++i) {
      if (Math.min(sizes[i], 2 * n) > completed) break;
      chunks[i] += count;
    }
  }
  assert.equal(total, 4177920);
  return {nonzero, half_exact, bf_exact, chunks, double_serial_model_errors};
}

try {
  const docs = JSON.parse(readFileSync(0, 'utf8'));
  assert(Array.isArray(docs) && docs.length === 9);
  console.log(JSON.stringify(docs.map(check)));
} catch {
  console.error('Invalid FP4 dot-product histograms.');
  process.exitCode = 1;
}
