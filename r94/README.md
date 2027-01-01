# R94 · Two overlapping receipt days on one D v2

The first full day after resumption averaged 276.679477 TH/s on 2,654 confirmed receipts. The first full day of the subsequent miner version averaged 285.332226 TH/s on 2,737. The latter fell 1,100 receipts short of the 3,837 needed for 400 TH/s. These are local work-credit observations. There is no independent settlement record here.

## Same-duration comparison

Both days contain the same 55,713 seconds and the same 1,730 receipts. Subtracting cancels that part exactly. Only the two 30,687-second tails, one civil day apart, contribute to the difference.

| Interval | Seconds | Confirmed | Stale | Invalid | Errors | Credited TH/s |
|---|---:|---:|---:|---:|---:|---:|
| Earlier exclusive interval | 30,687 | 924 | 2 | 0 | 0 | 271.211005 |
| Shared part | 55,713 | 1,730 | 4 | 0 | 1 | 279.691539 |
| Later exclusive interval | 30,687 | 1,007 | 7 | 0 | 4 | 295.573033 |
| Full resumption day | 86,400 | 2,654 | 6 | 0 | 1 | 276.679477 |
| First full updated day | 86,400 | 2,737 | 11 | 0 | 5 | 285.332226 |

The difference of 83 receipts is 8.652749 TH/s spread over a day. The conditional two-sided probability for the unequal split of 1,931 arrivals is 0.062006737 under independent equal-rate Poisson arrivals. That assumption might fail. These observations do not establish a causal speedup.

The displayed rates on 30,539 mutually covered seconds were 284.653067 and 285.980788 TH/s, a much smaller difference. All these paired seconds reported 14,001 versus 13,801 MHz memory clocks. The comparison did not change the power limit or clocks. Displayed rates are kept separate from confirmed work. Gaps and unmatched display intervals never shorten a day.

## Scope of the additional measurements

Each instrument series covers the same four hours starting one minute after the corresponding exclusive interval begins. Each has 14,401 samples at a 400 W limit. Integrated energy divided by the monotonic time bracket gives about 399.632 W and 397.920 W. The earlier wall clock stepped backwards once. The two local status streams contained 480 and 478 successful reads and 0 and 2 unsuccessful reads in that span. These instruments make no day-long power claim.

The aggregate uses relative positions, statistics and a digest. Log text, identities, absolute clock origins, per-event projections and the local five-minute incident record are excluded. The public replay checks identities, integer work accounting, exact conditional probabilities, and generated fault cases. Reconstructing the measured counts from source requires the local numeric projection.

```
python -I -B -S r94/audit94.py
node --permission --allow-fs-read=. r94/check94.cjs
python -I -B -S r94/test94.py
python -I -B -S r94/test94.py --pipe | node --permission --allow-fs-read=. r94/test94.cjs
```

For a local source replay, provide `--records FILE` to each audit command. The two implementations independently recompute the full 117,087-second union of the days, including the disjoint endpoints, partially covered display intervals, instrument timing and conditional test.
