# Original player, cold client scaling

The local screening runs use a licensed engine installation and isolated, individually supervised Windows replicas. No player assets, save data, experimental seeds or weights are included. This is engineering evidence. The prior outcome evaluation and controller remain separately registered.

## Offline verification

```
python -B field_scaling.py field-results/actual_width26.json
python -B -m unittest -q test_field_scaling test_real_capacity
```

The first check uses the standard library. The second needs the lab's Python dependencies. Full local inspection also needs the private receipt library. Use `real_capacity_review.py <name> <unused-output>` in the matching checkout with the lab environment set. It reads the fixed protocol and each preflight, verifies the reserve and admission history, reopens all clients, then compares reconstructed summary objects with the original receipts. The public aggregate alone cannot attest the original game sessions.

## What ran

All clients executed the same 6,000 pre-recorded inputs, every Unity tick and native callback in the short original boss fight. The controller still observed and proposed actions. Actual inputs came from the tape. Two cold groups per width plus a closing single reference, across 43 process starts and 258,000 applied controls. The process group clock spans the earliest first request to latest reply. Inclusive time also includes title startup, reset, exit and controller teardown. It excludes host admission surveys and offline checks. Each rate uses total control count divided by the sum of the relevant group durations.

| Clients | Active controls/s | Including cold starts/s | Efficiency vs one active | Peak observed private sum MiB | CPU s per 10k | Full overlap |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 841 | 393 | 100% | 760 | 13.06 | 100% |
| 2 | 1610 | 569 | 95.7% | 1492 | 13.39 | 99.6% |
| 3 | 2216 | 653 | 87.8% | 2253 | 14.61 | 97.3% |
| 4 | 2545 | 687 | 75.7% | 2941 | 16.98 | 95.9% |
| 5 | 3113 | 740 | 74.0% | 3719 | 17.15 | 97.9% |
| 6 | 3217 | 758 | 63.8% | 4431 | 19.63 | 91.0% |

The sixth increased measured aggregate active rate by 3.35% and inclusive rate by 2.42% over five. CPU cost per input rose 14.47%. The observed group ranges overlap. These data alone cannot establish the fastest width for a long autonomous game.

The same observable core projection matched for all 43 runs. Internal repeat flags differed in 1,425 observations and double-press flags in two. Keep those fields visible. Periodic heap samples and aggregate working sets are separate from individual process high-water marks. Private reserve was independently established for this one short workload from 18 sessions, rounded up to 1,088 MiB per client, with earlier retirement than the general default. No wider budget is assigned to a different scenario, program or collector mode. Minimum observed commit headroom was 8,951 MiB with no growth of the page file. General Memory and disk safety floors stay in effect.

Only real terminal outcomes under the intended policy qualify for completion-time evaluation. Natural early deaths, cold startup and unequal episode lengths must be accounted for separately.
