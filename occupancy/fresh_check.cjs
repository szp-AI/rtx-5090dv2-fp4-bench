'use strict';
// Offline comparison of synthetic FP32 reference bytes. One skipped DtoH is
// a hypothetical fault, with a single host buffer and a valid prior transfer.
const fs = require('node:fs');
const N = 9, WORDS = 4177920, BYTES = WORDS * 4;
const BLOCK = 4096, CHUNK = BLOCK * 64;

function need(value, why) {
  if (!value) throw new Error(why);
}

function matrix(diagonal) {
  return Array.from({length: N}, (_,i) =>
    Array.from({length: N}, (_,j) => i === j ? diagonal : 0));
}

function readPart(src, length, present, result, i) {
  const {fd, bytes, words} = src;
  for (let offset = 0; offset < length;) {
    const n = fs.readSync(fd, bytes, offset, length-offset, null);
    need(n > 0, 'short input');
    offset += n;
  }
  let fill = 0, full = 0;
  for (let j = 0; j < length; ++j) {
    present[bytes[j]] = 1;
    if (bytes[j] === 0x96) ++fill;
  }
  for (let j = 0; j < length/4; ++j) if (words[j] === 0x96969696) ++full;
  result.fill_bytes[i] += fill;
  result.fill_words[i] += full;
}

function compare(a, b, length, state) {
  let {run, longest, bytes, words, blocks} = state;
  // Equality of raw four-byte groups is endian independent. Partial groups
  // are visited in file order, including the low and high bytes of each word.
  for (let base = 0; base < length/4; base += BLOCK/4) {
    for (let j = base; j < base+BLOCK/4; ++j) {
      if (a.words[j] === b.words[j]) {
        ++words;
        bytes += 4;
        run += 4;
      } else {
        for (let k = 4*j; k < 4*j+4; ++k) {
          if (a.bytes[k] === b.bytes[k]) {
            ++bytes;
            ++run;
          } else {
            if (run > longest) longest = run;
            run = 0;
          }
        }
      }
    }
    // The current page ends here. Preserve the run across pages and reads.
    if (run >= BLOCK) ++blocks;
  }
  Object.assign(state, {run, longest: Math.max(run,longest), bytes, words, blocks});
}

function references(paths) {
  need(Array.isArray(paths) && paths.length === N, 'nine references required');
  const result = {equal_words: matrix(WORDS), equal_bytes: matrix(BYTES),
    longest_bytes: matrix(BYTES), equal_blocks: matrix(BYTES/BLOCK),
    fill_bytes: Array(N).fill(0), fill_words: Array(N).fill(0)};
  const present = new Uint8Array(256), files = [], pairs = [];
  try {
    for (const name of paths) {
      need(typeof name === 'string' && name.length && !/^[\\/]{2}/.test(name), 'local file');
      const stat = fs.statSync(name);
      need(stat.isFile() && stat.size === BYTES, 'reference length');
      const bytes = Buffer.alloc(CHUNK);
      const words = new Uint32Array(bytes.buffer, bytes.byteOffset, CHUNK/4);
      files.push({fd: fs.openSync(name,'r'), bytes, words});
    }
    for (let i = 0; i < N; ++i) for (let j = i+1; j < N; ++j)
      pairs.push({i,j,run:0,longest:0,bytes:0,words:0,blocks:0});
    for (let off = 0; off < BYTES; off += CHUNK) {
      const len = Math.min(CHUNK, BYTES-off);
      files.forEach((src,i) => readPart(src,len,present,result,i));
      for (const p of pairs) compare(files[p.i],files[p.j],len,p);
    }
    for (const {fd} of files) need(fs.fstatSync(fd).size === BYTES, 'length changed');
  } finally {
    for (const {fd} of files) fs.closeSync(fd);
  }
  for (const {i,j,words,bytes,longest,blocks} of pairs) {
    need(bytes < BYTES, 'duplicate reference');
    result.equal_words[i][j] = result.equal_words[j][i] = words;
    result.equal_bytes[i][j] = result.equal_bytes[j][i] = bytes;
    result.longest_bytes[i][j] = result.longest_bytes[j][i] = longest;
    result.equal_blocks[i][j] = result.equal_blocks[j][i] = blocks;
  }
  result.absent_bytes = Array.from(present.keys()).filter(b => !present[b]);
  return result;
}

function summarize(rows, equal) {
  need(Array.isArray(rows) && rows.length, 'empty plan');
  let prev = null, launches = 0, repeats = 0, stale_pass = 0;
  for (const row of rows) {
    need(Array.isArray(row) && row.length === 2 && row.every(Number.isSafeInteger),
         'expected an input and a batch size');
    const [i,count] = row;
    need(i >= 0 && i < N && count > 0 && Number.isSafeInteger(launches+count), 'plan bounds');
    launches += count;
    // No known predecessor for the first launch of an independent plan.
    repeats += count-1 + Number(prev === i);
    if (prev !== null && equal[prev][i] === BYTES) ++stale_pass;
    if (equal[i][i] === BYTES) stale_pass += count-1;
    prev = i;
  }
  return {batches: rows.length, launches, repeats, stale_pass};
}

try {
  const {plans, reference} = JSON.parse(fs.readFileSync(0, 'utf8'));
  need(plans && typeof plans === 'object' && !Array.isArray(plans) &&
       Object.keys(plans).length, 'plans required');
  const result = references(reference);
  result.plans = Object.create(null);
  for (const [name,rows] of Object.entries(plans))
    result.plans[name] = summarize(rows,result.equal_bytes);
  process.stdout.write(JSON.stringify(result)+'\n');
} catch (err) {
  // File system errors and JSON parse errors may contain private path names.
  process.stderr.write('fresh_check: invalid input or reference data\n');
  process.exitCode = 1;
}
