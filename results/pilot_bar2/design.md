# The (b1) measurement under the full bar 2: the design (HANDOFF task 102)

Part 1 of the owner's (b1)-under-the-full-bar-2 measurement (`decisions/0072`, owner rulings of
2026-11-17, option 2). It is read from the code and from SUBSTRATE §3, §9 and §10,
`decisions/0036` §3, §4 and §6, `0041`, `0043` and `0045`. Planted data only. It records no
verdict and writes nothing to the leaderboard store. The measurement itself is task 103. The
timing probe is `make pilot-bar2` (`scripts/pilot_bar2.py`), and its report is `probe.md` beside
this file.

**What is measured.** Take one IC 0 duration directional run: planted IC 0, h 13, `IC_prior`
x1, the `0070` defaults, seed s (0 to 14). It is a **false pass under the full bar 2 and bar 1**
when all three of these hold:

- (1) net IR >= `audit.target_net_ir` (0.30);
- (2) `net_ir_excess` > 0;
- (3) `stats.multiple_testing.gate` rejects its null.

The rate is the share of the 15 runs that are false passes, set against (b1)'s 10%. (b1) as
ruled reads (1) and (2). This measurement adds (3).

## (i) The statistic and its null rows

**The statistic.** `t_s = net_ir(live_s) - net_ir(twin_s)`. This is the `net_ir_excess` of
`pilot.with_excess`, so it is the number (b1) already reads. `twin_s` is the grid's own
baseline: `plant_axis_signal(..., baseline=True)` with `baseline_rng(s)`.

**One null draw.** Draw `d` (0 to k-1) is the same run as the twin, with one change: its block
shuffle of the truth comes from `pilot.null_shuffle_rng(s, d)`, not `baseline_rng(s)`. That
means the same seed's noise (`default_rng(s)`), the same block (`BASELINE_BLOCK`, 52), the same
book, costs, rule and engine, and only another permutation. The stream is
`[s, BASELINE_STREAM, d + 1]`, which never equals the twin's `[s, BASELINE_STREAM]` (the
`+ 1` is there because `SeedSequence` drops trailing zero words). So the twin is not one of the
draws, and the draws are distinct from each other.

**One null row.** Row d is `T0[d, s] = net_ir(draw_{s,d}) - net_ir(twin_s)`: the excess of a
shuffled draw over the grid's twin. The rows are **not** one shuffled draw's excess over
another. The basis:

1. SUBSTRATE §9 and `decisions/0041` item 1 say a null is "the same book on the same history
   with only the signal's alignment to future returns destroyed". The statistic is
   live minus twin. Its null is the same statistic with the signal (the live score) replaced
   by a shuffled one. The twin is the statistic's fixed reference point (`0036` §3: one
   baseline per (ic, horizon, seed), "matched"), not a second signal. So it stays fixed.
2. In a row, the twin is a constant of column s. The gate standardises each column over the
   pooled `t_s` and `T0[:, s]` (`0041`'s implementation note, `_standardise_columns`). A
   constant shift cancels in that transform. So the gate's decision depends only on where
   `net_ir(live_s)` ranks among the `net_ir(draw_{s,d})`, which is the permutation
   (Westfall-Young) test `0041` names. The twin enters only through (2), `t_s > 0`. With
   draw minus draw, the twin would be replaced by a second random term, which widens the
   null for no reason the records give.
3. At k = 100, m = 1 and g = 1 (see (ii)), the gate rejects when
   `p = (1 + #{d : T0[d] >= t}) / 101 <= 0.05`, that is, when at most 4 of the 100 draws
   reach the live run's net IR.

*Recorded, not ruled:* at IC 0 every score is `1 x noise`, so the live run, the twin and every
draw carry the same noise draw. They differ only in what the noise is projected off: the real
truth for the live run, a shuffled truth for the twin and the draws (`plant_axis_signal`,
design (k) of `0072`'s addendum). So the null is narrow, and the draws scatter about the twin.
The live run is the one member whose score is exactly orthogonal to the real truth.
`decisions/0073` measured the scatter of the draws' realised IC (about 0.01 a draw). The probe
reports the scatter of their net IR.

## (ii) m: fifteen one-test searches, at g = 1

The owner's question is a false-pass rate per IC 0 run, set against (b1)'s 10%. The 15 seeds
are 15 independent replays of one test, each on its own noise history. They are not 15
hypotheses tested together on one history. A search in SUBSTRATE §9 is the second kind: one
permutation is shared by every hypothesis in a draw, and its error rate is about the search
(`0043`: P(two or more false passes in a search)). So each IC 0 run is **its own one-test
search, m = 1**. `gate` then runs at `small_search_g` = 1 (`decisions/0045` item 1; ordinary
Romano-Wolf FWER at 5%, which is a single block-shuffle test at 5%), with
`min_shuffles` = 100 draws. The false-pass rate is then a per-run rate, the quantity (b1)'s 10%
is set against.

One search of 15 at g = 2 answers a different question: whether two or more of the 15 pass.
Its per-run rate is pushed down by the multiplicity charge (`0045`'s table: about 0.03 per
null hypothesis at m = 12). Such a search would also need one permutation shared across the
15 columns, and `null_shuffle_rng(s, d)` is per seed. Task 103 may report it beside the answer,
labelled as not the answer, at no extra solve cost. The m = 1 rate is the answer.

## (iii) Whether a shuffled draw needs a full solve: yes

Read from `audit/pilot.py::run_pilot_cell` and the engine:

- **Computed once per process, shared by every run:**
  - `build_inputs`: the universe and its covariance cache, the exposure map and the rowed sets,
    the factors, `sigma` and the overlay;
  - the loaded params.
- **Cheap per run:** the plant (`plant_axis_signal`: a shuffle, one AR(1) draw and a
  projection per column); the realised IC; the reports; the lookahead check.
- **Dependent on the scores, so needing a full run:** the views and alphas (z-scores of the
  score), and therefore every rebalance's solve. The solves are also path-dependent. Each
  date's solve starts from the drifted book the previous solve left, and the `0040` shadow
  reads the trailing turnover those solves created. A draw whose scores differ from the
  twin's on one date therefore differs on every later date. No solve can be shared between
  draws, and none can be computed once per seed.

So, without changing what is measured, **no per-draw saving exists**: one draw is one full
pilot run. The probe times the seconds inside the solver (`portfolio.rebalance.solve`, wrapped
from outside `src/` as task 95's probe did) and the seconds outside it, to show where a run's
time goes. The saving that remains is wall time, not work:

- running several draws at once in separate one-thread processes (each process makes its
  numbers at one thread, `decisions/0048`);
- splitting the 15 seeds across nights.

Both are task 103's to size and are not chosen here. A smaller k is not proposed:
`min_shuffles` is the owner's (`0069` item 2).

## (iv) Where the wiring goes: `scripts/`, for the pilot only

The draw loop and the call of `gate` live in `scripts/pilot_bar2.py`. There is no `src/`
change. Basis:

1. The pilot is planted data with no verdict and no store row (`0059` addendum of 2026-11-10,
   point 5). A function that calls the gate for the pilot only is a measurement device, like
   `scripts/pilot_null_probe.py`. It is not the harness's bar-2 path.
2. Everything that makes a number is `src/` code, already tested and called unchanged:
   - `run_pilot_cell`;
   - `plant_axis_signal` with its `shuffle_rng` (task 98);
   - `null_shuffle_rng`;
   - `stats.multiple_testing.gate` with params' `vetoes.multiple_testing`.

   The script hands `run_pilot_cell` a draw's permutation stream. For the length of one run, it
   wraps `pilot.plant_axis_signal` so that a baseline plant receives
   `shuffle_rng = null_shuffle_rng(s, d)`. The wrapper calls the original and passes everything
   else through, the method task 95's probe used to instrument the solve. With no draw, the run
   is the twin's own, bit for bit, and the probe checks that against task 94.
3. A `src/` home (a `shuffle_rng` argument on `run_pilot_cell`, or a phase-2 bar-2 function in
   `audit/`) is the change a real search would need. It is number-making and needs a reviewer
   (`0069` item 4). It is not needed to answer a pilot question, and this task allows no `src/`
   change. If task 103 or M7 wants it there, its step 1 is the reviewer.

So task 103 needs **no reviewer step for the wiring**. It runs `scripts/pilot_bar2.py`'s
measurement part, which is written from this design and the probe's timing.

## Inputs task 103 also needs

- **The live runs' `t_s`** come from net IRs already recorded: seeds 0 to 4 in task 94
  (`A-20261114-030208`), seeds 5 to 14 in task 99 (`A-20261115-105504`, the null grid, run after task 97). Task 97
  (2026-11-14, the `0040` addendum: the shadow window records the forced leg) changed the
  solve *after* task 94 ran. Whether task 94's numbers still reproduce on the current code is
  what the probe's twin check tests. If they do not, the live and twin runs for seeds 0 to 4
  must be re-run with the draws (10 runs), so that `t` and `T0` come from one code. Seeds 5 to 14
  ran after task 97, on the code the draws will run on.
- **The reproduction reference is a post-97 run** (`decisions/0075`, delegated ruling of
  2026-11-29): seed 5's twin against task 99's `A-20261115-105504`, and seed 0's twin against
  the stopped probe's +0.488827034701 (determinism); task 94's seed 0 value is pre-97 and is
  reported beside, not compared. Seeds 0 to 4 are re-run in task 103.
