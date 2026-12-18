# Task 101 step 3: duration directional on 20 seeds, the owner's (a3)

decisions/0072 (a3); arithmetic against (a2) (t >= 2, gap >= 0.10) and (b1) (<= 10%) only, no acceptance (the owner's). Planted data, the decisions/0070 defaults, h 13, `IC_prior` x1. Pooled: task 94's duration rows (`A-20261114-030208`, seeds 0 to 4, every IC), task 99's (`A-20261115-105504`, IC 0, seeds 5 to 14) and this task's grid (`A-20261218-033306`); each excess is the live net IR minus its own twin's, inside its run. Task 94's rows ran before task 97's forced leg (decisions/0075 calls them pre-97); they are pooled as the task says. 200 runs, 100 live/twin pairs. Lookahead passed on every run: yes.

| source | pairs | seeds |
|---|---|---|
| `A-20261114-030208` | 25 | 0 to 4 |
| `A-20261115-105504` | 10 | 5 to 14 |
| `A-20261218-033306` | 65 | 5 to 19 |

## Per planted IC

| IC | quantity | n | mean | SD | min | max |
|---|---|---|---|---|---|---|
| 0.00 | net IR | 20 | +0.2957 | 0.2252 | -0.2137 | +0.6850 |
| 0.00 | net_ir_excess | 20 | +0.0089 | 0.0931 | -0.2488 | +0.1561 |
| 0.00 | realised IC, live | 20 | -0.0000 | 0.0000 | -0.0000 | +0.0000 |
| 0.00 | realised IC, twin | 20 | +0.0010 | 0.1039 | -0.1361 | +0.2682 |
| 0.05 | net IR | 20 | +0.2963 | 0.2121 | -0.1813 | +0.7118 |
| 0.05 | net_ir_excess | 20 | +0.0089 | 0.0620 | -0.1380 | +0.1074 |
| 0.05 | realised IC, live | 20 | +0.0500 | 0.0000 | +0.0500 | +0.0500 |
| 0.05 | realised IC, twin | 20 | +0.0010 | 0.1034 | -0.1361 | +0.2675 |
| 0.10 | net IR | 20 | +0.3190 | 0.2061 | -0.1292 | +0.7265 |
| 0.10 | net_ir_excess | 20 | +0.0536 | 0.0746 | -0.0672 | +0.2067 |
| 0.10 | realised IC, live | 20 | +0.1000 | 0.0000 | +0.1000 | +0.1000 |
| 0.10 | realised IC, twin | 20 | +0.0010 | 0.1029 | -0.1358 | +0.2662 |
| 0.20 | net IR | 20 | +0.3233 | 0.2368 | -0.2694 | +0.6471 |
| 0.20 | net_ir_excess | 20 | +0.0355 | 0.0927 | -0.0885 | +0.2897 |
| 0.20 | realised IC, live | 20 | +0.2000 | 0.0000 | +0.2000 | +0.2000 |
| 0.20 | realised IC, twin | 20 | +0.0010 | 0.1016 | -0.1454 | +0.2614 |
| 0.35 | net IR | 20 | +0.3425 | 0.1999 | -0.2112 | +0.6549 |
| 0.35 | net_ir_excess | 20 | +0.0791 | 0.1155 | -0.1495 | +0.2912 |
| 0.35 | realised IC, live | 20 | +0.3500 | 0.0000 | +0.3500 | +0.3500 |
| 0.35 | realised IC, twin | 20 | +0.0009 | 0.0996 | -0.1604 | +0.2487 |

## The bars, as arithmetic

- OLS slope of excess on planted IC over the 100 pairs: 0.1890 (SE 0.0718), t 2.632. (a2) t >= 2: meets.
- Gap, mean excess at IC 0.35 minus at IC 0: +0.0702. (a2) gap >= 0.10: does not meet.
- IC 0 pairs with net IR >= 0.30 and excess > 0: 8 of 20 (40.0%). (b1) <= 10%: does not meet.
- Baseline twins with net IR >= 0.30: 41.0% of 100.

