# The long run before v0.2: tuning, confirming and timing the baselines

**Status, 28 December 2026:** the four codes are tuned ([51689233132](https://github.com/unitaryfoundation/decoder-challenge/actions/runs/51689233132)) and today's baselines are timed on them ([51689243096](https://github.com/unitaryfoundation/decoder-challenge/actions/runs/51689243096)). No job failed. The results and picks are in [RANKED.md](RANKED.md). The confirm run of the four codes is skipped, by a maintainer's decision: their picks are used as they are. The v0.1 tasks are timed ([52141916220](https://github.com/unitaryfoundation/decoder-challenge/actions/runs/52141916220)). The color code is tuned on a local machine, its confirm run is skipped too, and it is timed ([52270339855](https://github.com/unitaryfoundation/decoder-challenge/actions/runs/52270339855), [COLOR.md](COLOR.md)). No run is left.

These runs decide two things for each new ranked task of v0.2: which decoder holds the first record, and how many shots an official run decodes. `suite/suite.json` already holds the results for the four codes, and the 1x budgets of the v0.1 tasks from the official v0.1 runs ([#274](https://github.com/unitaryfoundation/decoder-challenge/pull/274)). It also holds those of the color code ([COLOR.md](COLOR.md)). This plan joins the runs of [RANKED.md](RANKED.md) (four codes, [#215](https://github.com/unitaryfoundation/decoder-challenge/issues/215)) and [COLOR.md](COLOR.md) (the color code, [#181](https://github.com/unitaryfoundation/decoder-challenge/issues/181)), and where the order differs, this file holds. The two sets share no code, so joining them saves no decoding. It gives one place to approve them, and each chosen decoder is timed once.

| Step | What runs | Jobs | Core-hours | Status |
| --- | --- | ---: | ---: | --- |
| 1. Tune (`scout`) | 10 to 18 decoders per code, on 1,000 shots per basis | 100 | 94, up to about 140 | done: four codes on GitHub (75 core-hours), the color code locally |
| 2. Confirm (`confirm`) | the picks of step 1, on 2,000 fresh shots per basis | 100 | 46, up to about 65 | skipped, by a maintainer's decision |
| 3. Time (`timing`) | the reference and the confirmed picks in the worker container, and the v0.1 tasks for the 1x category ([#240](https://github.com/unitaryfoundation/decoder-challenge/issues/240)) | 25, and 15 for the v0.1 tasks | about 30, up to 45 | four codes done with today's baselines; v0.1 tasks and color code done |

About 170 core-hours in all, and up to 250. The figures come from the two reports, except the v0.1 part of step 3: about 6 core-hours, at 10 minutes per decoder and job. At most 20 jobs of a run go at once, so step 1 takes at least five hours. Pull-request checks and official runs may have to wait for a runner meanwhile, so do not start a step while an official run is waiting.

## Step 1: tune

Done.

Runs on one branch go one at a time. Do not start another on a branch where one is already waiting: GitHub would cancel the waiting one.

## Step 2: confirm

Skipped for every code. The official baseline runs measure the picks on fresh shots anyway.

## Step 3: time

The finished timing covers the four codes with the reference, `relay_nconv1` and `relaybp` (not on `[[104,30,8]]`), so only other picks need timing there.

1. Put the confirmed picks under `timing.decoders` in both files.
2. Start the runs with `-f stage=timing`.

The v0.1 tasks need no picks. `freeze/scout_v01.json` times `relay_nconv5` on the three qLDPC tasks, and also the faster `relay_n3_g035_bb` on `[[48,4,7]]`, five times each. The surface task is left out: its candidate, `ebp_pymatching`, took about a tenth of the reference's time in every official v0.1 run.

The run of 27 December 2026, five jobs per task (`results/v01-timing-summary.json`). The ratio is to serial BP+LSD-0 in the same job:

| Task | Decoder | Time ratio, median (range) | Failure rate |
| --- | --- | ---: | ---: |
| `[[72,12,6]]` | `relay_nconv5` | 0.55 (0.49 to 0.59) | 3.06% |
| `[[56,6,7]]` | `relay_nconv5` | 0.49 (0.44 to 0.53) | 1.05% |
| `[[48,4,7]]` | `relay_nconv5` | 0.88 (0.84 to 0.98) | 1.21% |
| `[[48,4,7]]` | `relay_n3_g035_bb` | 0.54 (0.53 to 0.62) | 1.16% |

All keep to the 1x limit. On `[[48,4,7]]` the faster `relay_n3_g035_bb` takes the first 1x record, because it fails no more often and is further from the limit (decided on 28 December 2026).

## Afterwards

- Record the results here and in the two reports.
- Add the baseline entries that the picks need ([#241](https://github.com/unitaryfoundation/decoder-challenge/issues/241)).
