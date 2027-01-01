'use strict'
const fs=require('node:fs'),crypto=require('node:crypto'),a=require('node:assert/strict')
const width=510*128*64*4,pad=16384
const expected=Buffer.alloc(width+pad*2,0x96^255)
for(let i=0;i<width;i++)expected[i+pad]=~(37*i+13)&255
const hash=crypto.createHash('sha256').update(expected).digest('hex')
const input=JSON.parse(fs.readFileSync(0,'utf8'))
a.deepEqual(input,{cases:64,bytes:64*expected.length,expected:hash,rejected:11,device_runs:0})
console.log('CPU return pattern and two guards',input)
