---
title: A stability experiment ranks our decoders the way a memory experiment does
author: "@MathysRennela"
---

# A stability experiment ranks our decoders the way a memory experiment does

Every ranked task of the challenge is a memory experiment: it asks whether a stored logical qubit
survives. A stability experiment asks something else: can the decoder tell the value of a product of
checks, when any check can be misread? Lattice surgery depends on this
([Gidney, arXiv:2204.13834](https://arxiv.org/abs/2204.13834)). In
[#281](https://github.com/unitaryfoundation/decoder-challenge/issues/281) we asked whether such a
task would separate decoders differently, so I built one on the surface code and compared five decoders.

- It mostly does not. Next to serial BP+LSD-0, each decoder did about as well on stability as on memory.
- EBP + PyMatching failed least often in all four experiments, and PyMatching most often.
- One gap out of eight stands out: fast Relay-BP did about 11% better on the smaller stability
  experiment than its memory result suggests. With eight comparisons, that can be chance.

These are local draft measurements, not official results.

## The experiment

The patch is a square of data qubits with the same type of check on all four sides. It stores no
logical qubit. Instead, the checks of that type always multiply to +1, and the decoder must recover
that product. Misreading one check in every round flips the answer unseen. So the distance is the
number of rounds, not the width of the patch.

I paired each stability experiment with a memory experiment under the same noise, the challenge's
uniform noise at p = 0.003. The sizes were chosen, with PyMatching alone, to have about as many
detectors and failures. The two parts of a pair have different distances.

| Pair | Experiment | Distance | Detectors | Shots |
| --- | --- | ---: | ---: | ---: |
| Larger | Stability, 8 by 8 qubits, 5 rounds | 5 | 310 | 8,000 |
| Larger | Memory, `[[49,1,7]]`, 7 rounds | 7 | 336 | 8,000 |
| Smaller | Stability, 6 by 6 qubits, 4 rounds | 4 | 137 | 20,000 |
| Smaller | Memory, `[[25,1,5]]`, 5 rounds | 5 | 120 | 20,000 |

Readout and reset errors do matter more here. Without them, PyMatching's failure rate falls by about
two thirds on stability, and by about a quarter on memory. They are not the only cause: removing
gate errors or idling errors alone also cuts the stability failures by 61% to 78%.

## Results

Within an experiment, every decoder saw the same shots, half in each basis. "Fast Relay-BP" is
`relay_nconv1` in `baselines/baselines.py`. Each cell gives the failure rate and its 95% interval.

| Decoder | Stability, larger | Memory, larger | Stability, smaller | Memory, smaller |
| --- | --- | --- | --- | --- |
| EBP + PyMatching | 1.55% (1.30 to 1.84) | 1.76% (1.50 to 2.07) | 2.10% (1.92 to 2.31) | 2.57% (2.36 to 2.80) |
| BeliefMatching | 1.94% (1.66 to 2.26) | 2.04% (1.75 to 2.37) | 2.33% (2.13 to 2.55) | 2.86% (2.64 to 3.10) |
| Fast Relay-BP | 2.34% (2.03 to 2.69) | 2.54% (2.22 to 2.91) | 2.50% (2.29 to 2.72) | 3.31% (3.07 to 3.57) |
| BP+LSD-0, serial | 2.38% (2.06 to 2.73) | 2.51% (2.19 to 2.88) | 2.67% (2.46 to 2.91) | 3.16% (2.92 to 3.41) |
| PyMatching | 2.74% (2.40 to 3.12) | 3.26% (2.90 to 3.67) | 3.16% (2.93 to 3.41) | 3.94% (3.68 to 4.22) |

The rates themselves differ between experiments, so the fair comparison is each decoder's failures
divided by BP+LSD-0's on the same shots. The last column divides the stability figure by the memory
one: 1 means that the two experiments separate the decoder from BP+LSD-0 equally.

| Pair | Decoder | Stability | Memory | Stability over memory |
| --- | --- | ---: | ---: | --- |
| Larger | EBP + PyMatching | 0.65 | 0.70 | 0.93 (0.76 to 1.13) |
| Larger | BeliefMatching | 0.82 | 0.81 | 1.01 (0.84 to 1.21) |
| Larger | Fast Relay-BP | 0.98 | 1.01 | 0.97 (0.80 to 1.18) |
| Larger | PyMatching | 1.15 | 1.30 | 0.89 (0.73 to 1.08) |
| Smaller | EBP + PyMatching | 0.79 | 0.81 | 0.97 (0.88 to 1.06) |
| Smaller | BeliefMatching | 0.87 | 0.91 | 0.96 (0.88 to 1.05) |
| Smaller | Fast Relay-BP | 0.93 | 1.05 | 0.89 (0.81 to 0.98) |
| Smaller | PyMatching | 1.18 | 1.25 | 0.95 (0.86 to 1.04) |

These intervals rule out large differences only. A shift of 10% on the smaller pair, or 20% on the
larger one, could still be there.

## What this means for the challenge

- **There is no strong case for a ranked stability task** on the surface code with this noise. It
  would mostly repeat what `surface-memory.49-1-7` already measures, and EBP + PyMatching, which
  holds the record there, leads here too.
- **It could still be a reported-only task**, to show that a decoder can handle an experiment that is
  not a memory. That needs no change to the evaluator's scoring.

## Not tested

Noise with much worse readout, such as SI1000, is the most likely place to see a difference. I also
did not test more rounds, codes other than the surface code, slower Relay-BP settings, or timing in
the worker container.

The circuits, the test of their distance, the seeds and every failed shot are in `scouting/stability`.
