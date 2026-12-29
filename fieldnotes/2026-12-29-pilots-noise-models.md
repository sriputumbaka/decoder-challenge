---
title: Small test runs on erasure, SI1000 and biased noise
author: "@MathysRennela"
---

# Small test runs on erasure, SI1000 and biased noise

All ranked tasks use the same uniform noise. Issues
[#282](https://github.com/unitaryfoundation/decoder-challenge/issues/282) and
[#287](https://github.com/unitaryfoundation/decoder-challenge/issues/287) propose ranking tasks with
other noise models. A ranked task must tell decoders apart, so I ran the baselines on each
proposal and compared their failure rates.

- **Ready for the next step:** erasure on the `[[49,1,7]]` surface code, and SI1000 noise on `[[30,4,6]]`.
- **Useful for slower decoders only, so far:** biased noise on `[[48,4,7]]`.
- **Works at a higher rate:** erasure on `[[30,4,6]]` at p = 0.01, tested after the first version of this note.
- **No answer yet:** the XZZX surface code. The noise was so low that almost nothing failed.

These are small local runs, not official results. Times are relative to serial BP+LSD-0, measured
on a shared laptop, so they only suggest which time category a decoder fits. In v0.2, "1x" is for
decoders about as fast as BP+LSD-0 and "10x" for those up to ten times slower.

## Erasure on the surface code

In this model, most errors on two-qubit gates are erasures: the hardware reports where they
happened, and the decoder can use that. `[[49,1,7]]`, p = 0.02, 800 shots:

| Decoder | Failures | Failure rate (95% interval) | Relative time |
| --- | ---: | --- | ---: |
| EBP+PyMatching | 27 | 3.4% (2.3% to 4.9%) | 0.10 |
| BeliefMatching | 57 | 7.1% (5.5% to 9.1%) | 0.33 |
| BP+OSD-0 | 82 | 10.3% (8.3% to 12.6%) | 0.96 |
| BP+LSD-0 | 86 | 10.8% (8.8% to 13.1%) | 1 |
| PyMatching | 313 | 39.1% (35.8% to 42.6%) | 0.0005 |

The best and worst decoders are more than ten times apart, the widest spread in these runs.
EBP+PyMatching clearly leads and fits both time categories. Only these five decoders were tested,
and none was built for erasure.

## SI1000 noise

SI1000 imitates superconducting hardware, where measurements fail more often than gates.
`[[30,4,6]]`, p = 0.0025, 800 shots. The first two rows are the same method with a long and a short search:

| Decoder | Failures | Failure rate (95% interval) | Relative time |
| --- | ---: | --- | ---: |
| Relay-BP, pinned baseline (`relaybp`) | 35 | 4.4% (3.2% to 6.0%) | 3.5 |
| Relay-BP, fast (`relay_nconv1`) | 58 | 7.3% (5.7% to 9.3%) | 0.28 |
| BP+LSD-0 | 90 | 11.3% (9.2% to 13.6%) | 1 |

Each step in this table is larger than chance would explain (p below 0.001). There is a clear
leader in each time category. An even shorter Relay-BP search (`relay_n1_g035_sf`) failed on 9.3%,
in a third of the time of the fast one.

## Biased noise

Here phase errors are ten times as likely as the others. `[[48,4,7]]`, p = 0.003, 400 shots,
in the X memory basis only, the one those errors affect:

| Decoder | Failures | Failure rate (95% interval) | Relative time |
| --- | ---: | --- | ---: |
| Relay-BP, pinned baseline (`relaybp`) | 16 | 4.0% (2.5% to 6.4%) | 3.7 |
| Relay-BP, fast (`relay_nconv1`) | 32 | 8.0% (5.7% to 11.1%) | 0.11 |
| BP+LSD-0 | 39 | 9.8% (7.2% to 13.1%) | 1 |

The pinned baseline clearly leads. The fast decoders cannot be told apart from BP+LSD-0 in 400 shots.
That includes an even shorter search (`relay_n1_g035_sf`, 8.3%). So it is not known which should hold a first record at 1x.

## Erasure on a qLDPC code

At p = 0.003 no decoder failed more than once in 400 shots, on `[[30,4,6]]` or `[[48,4,7]]`. So I ran
`[[30,4,6]]` again at p = 0.01, 2,400 shots:

| Decoder | Failures | Failure rate (95% interval) | Relative time |
| --- | ---: | --- | ---: |
| Relay-BP, fast (`relay_nconv1`) | 101 | 4.2% (3.5% to 5.1%) | 0.25 |
| Relay-BP, faster (`relay_n1_g035_sf`) | 161 | 6.7% (5.8% to 7.8%) | 0.16 |
| BP+LSD-0 | 242 | 10.1% (8.9% to 11.4%) | 1 |

Every pair is clearly separated on the same shots, so `relay_nconv1` is a natural first record at 1x. With the laptop's
times scaled to a GitHub runner, an improvement of about 6% should be detectable there. That is an estimate.
Slower decoders, for the 10x category, have not been tried at this rate.

Fast Relay-BP failed on 35 of the first 1,200 shots and 66 of the last 1,200. I found no repeated shots and
no change of setup between them, so I take it for chance. The order of the decoders is the same in both halves.

## A run that needs more noise

- **The XZZX surface code** (distance 7, p = 0.003, bias 10 and 100): no decoder failed in 400 shots at
  either bias. A larger check with PyMatching suggests that p between 0.005 and 0.007 is about right.

## What I would do next

1. Time the erasure and SI1000 tasks in the worker container on a GitHub runner. This sets how
   many shots an official run can decode, and so how small an improvement it can detect.
2. Test slower decoders on the qLDPC erasure task, and repeat the XZZX runs at the higher rates above.
3. Run more shots of the biased task before choosing its 1x record.
