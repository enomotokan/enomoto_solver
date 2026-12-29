# 改良履歴メモ

ソースコード中にあった「改良の経緯」のコメント (試した案・計測値・Netlib での確認結果・
却下/撤回した変更・バグ調査の記録・HiGHS との比較など) を、コードから切り離して一か所に
まとめたもの。コード側には現在の動作を説明する簡潔な日本語ドキュメントだけを残している。

- 本文は元コメントの英語のまま (翻訳はしていない)。見出しは日本語。
- 各項目の行番号・識別子名は整理前 (コミット 4ab948b) のもの。整理時の主な改名は末尾の「改名一覧」を参照。
- 本メモ中の論文の節・命題番号 (§4.5, Lemma 4.1, `prop:bfrt` など) は当時の版のもの。コード側の参照は
  現行版 (`paper.tex`) の番号に更新済み。
- 閾値・許容誤差などの定数は `src/params.rs` に集約してある。各定数の値の決め方の経緯も本メモにある。
- 削除済みの古典的双対単体法 (`solve_lp_dual_on`)・BIG_M フォールバックに付いていたコメントは
  本メモには含まれない。必要ならコミット 2595475 より前の git 履歴を参照。

## 目次

- 単体法共通 (src/simplex.rs)
- 拡張双対単体法 (src/simplex/extended_dual.rs)
- 疎 LU 分解 (src/simplex/lu.rs)
- 前処理コア (presolve.rs / aggregator / redundancy / scaling / propagate / colsingleton / doubleton / freevar)
- 前処理 小規模モジュール群 (src/presolve/*.rs)
- その他のモジュール (sparse / graph / interior_point / mip / model / solver / types / lib / Python パッケージ)
- stormG2_1000 対応: 反復あたりの `O(m)` パス削減 (2026-09-25)

## 単体法共通 (src/simplex.rs)
### src/simplex.rs

コード中のコメントから移した改良・計測・却下案の経緯。本文は元の英語のまま (重複のみ整理)。

#### モジュール全体

- There is no classical dual method or `BIG_M` fallback any more: when the extended solver gives up, the solve reports `Status::NotSolved`. (The classical dual simplex was deleted; the connected-component split now runs on the extended side, in parallel.)
- Bounds: `Tableau` and the primal method still assume finite structural bounds — they only ever see a basis `extended_dual` has already brought within its true bounds. Slack columns of `<=`/`>=` rows are genuinely one-sided (`[0, inf)`), so infinite-bound handling is still alive in the ratio test/EXPAND machinery — just never for a structural variable.
- Parallelism (presolve yes, the per-iteration loop no): `crate::presolve` (scaling, redundancy, propagation, DualFix, ColSingleton) runs once per solve and is parallelized with rayon throughout. Every loop inside the dual simplex's and `run_phase`'s per-iteration bodies (chuzr, chuzc1's candidate scan, the reduced-cost/DSE/steepest-edge weight updates) is embarrassingly parallel in the same sense, but is deliberately sequential: profiling them on this crate's target problem sizes (~1000 variables, a few hundred rows) found rayon's per-call dispatch overhead alone — paid hundreds of times per solve, once per iteration — costing *more* than the rest of the dual simplex loop combined, and removing it measured roughly a 5x end-to-end speedup. A large-enough problem could tip this back in rayon's favor, but no such threshold is implemented; if this module is ever aimed at dramatically larger LPs, re-profile before reaching for `into_par_iter()` again rather than assuming it helps.

#### 関数 max_iters_for (定数 MAX_ITERS_FLOOR / MAX_ITERS_CEILING / MAX_ITERS_SCALE)

- Size-scaled replacement for a flat iteration cap on every simplex main loop (classical primal/dual and the extended-dual module).
- **Why a flat constant was wrong:** a fixed `20_000`-iteration budget is independent of problem size, so it silently starves large instances instead of scaling with the amount of work a correct solve of that size can legitimately need — confirmed directly on Netlib `dfl001` (`m=6071`/`n=12230`, presolved to `m=4554`/`n_total=9773`): the extended-dual loop needs 22,015 iterations to reach the exact HiGHS objective, ~10% over the old flat cap. Hitting that cap doesn't fail loudly — `extended_dual::solve_lp_dual_extended` returns `None` and the solve reports `Status::NotSolved` (before that status existed, the caller fell back to a classical `BIG_M`-substituted path, which returned a **wrong** objective on `dfl001`: `11264657.2` vs HiGHS's `11266396.0`, ~1.5e-4 relative error). See the `dfl001-bottleneck-max-iters-cap` memory for the full measurement.
- Bland's-rule anti-cycling already gives a textbook finite-termination guarantee independent of this cap — this function exists only to bound the practical wall time, so generous headroom is the right tradeoff over a tight one.
- `MAX_ITERS_FLOOR` (20,000): the crate's own historical fixed value, kept as a lower bound so every small/medium instance that already solved within it (the whole Netlib 73-problem `--max-vars 3000` set, per `netlib_benchmark_workflow`) sees no behavior change at all.
- `MAX_ITERS_CEILING` (2,000,000): a defensive backstop, not a value any known Netlib instance approaches (the largest, `dfl001` at `m=4554`/`n_total=9773` post-presolve, needs `MAX_ITERS_SCALE * (m+n_total) = 286,540`), so a pathological future instance can't turn an unbounded-looking cycle into a multi-hour hang.

#### 関数 update_verify (定数 UPDATE_VERIFY_TOL)

- `pub(super)`: `extended_dual::solve_lp_dual_extended` reuses this exact function and `UPDATE_VERIFY_TOL` for its own pivot element (`a_p[q]` vs `alpha_full[r]`) — the agreement this checks for has no `Affine1`-vs-`f64` dependency at all (both values are always `M`-independent structural quantities), so there is nothing for that module to generalize, only to call.
- Selection rules (`chuzr`/`chuzc`/BFRT/Harris/DSE/Devex) are never touched by this check — by the time it runs, `p`/`q`/`theta_q` are already decided.
- `UPDATE_VERIFY_TOL` (trigger (5), HiGHS `HEkkDualRow::updateVerify` equivalent): both values are exact in infinite precision; a real gap means the Forrest-Tomlin eta chain has already drifted enough to misrepresent `B^-1` by this iteration, *before* that error is baked into `x_B`/`d`. Deliberately a *different, earlier* signal than the other triggers: trigger (1) (`FT_RESIDUAL_TOL`) only re-checks `‖A_B x_B - rhs‖` every `FT_CHECK_INTERVAL * RESIDUAL_CHECK_MULTIPLIER` iterations, so a bad pivot can be committed (and compounded) for up to that many iterations before it's caught; trigger (2) (`FT_MIN_PIVOT`) only rejects a pivot small in an absolute sense, which says nothing about whether the value itself is accurate. `updateVerify` checks every pivot, immediately, using values already computed as byproducts of this iteration's BTRAN/PRICE and FTRAN — no extra BTRAN/FTRAN.
- Chosen at `1e-7`, two orders of magnitude above the `~1e-9` (`TOL`) rounding-noise floor a healthy sparse dot-product/triangular-solve pair of this size exhibits, and matching `FT_MIN_PIVOT`'s order of magnitude rather than `FT_RESIDUAL_TOL`'s much looser `1e-4` (that bounds a whole-basis aggregate residual after many updates, not one freshly computed pivot pair). Too tight: fires on ordinary floating-point noise and forces far more refactorizations than justified; too loose: never fires before trigger (1) would, making it dead code. `1e-7` is the recommended starting point from the port's own spec, not yet independently re-tuned against the Netlib set beyond the sweep recorded in this feature's commit message — re-measure with `ENOMOTO_PROF_UPDATE_VERIFY` before moving it.

#### 構造体 PrimalStallState (定数 STALL_PROGRESS_EPS)

- Bland's-rule (1977) last-resort anti-cycling fallback for the primal method — the same role `extended_dual`'s own `stall_count`/`bland_mode` locals play for the dual method, ported here once a real degenerate Netlib instance (`cycle`) showed that EXPAND alone, plus `PRIMAL_HARRIS_TOL`'s pivot-conditioning widening, still isn't always enough: a long-enough run of essentially-zero-progress pivots can still walk the basis into a state `run_phase`'s own mid-solve refactorization finds numerically singular.
- `stall_limit` is scaled to problem size the same way the dual method's own `stall_limit` is (`(5 * m).max(500)`, now `PRIMAL_STALL_LIMIT_PER_ROW`/`PRIMAL_STALL_LIMIT_MIN`). Persists across the phase-1/phase-2 boundary like `ExpandState` does: a stalling run spanning the boundary shouldn't get its counter reset back to zero for free.

#### 関数 partial_pricing_sampled (定数 PARTIAL_PRICING_THRESHOLD / PARTIAL_PRICING_GROUPS)

- A pure function of `(seed, iter, j)` rather than a `&mut` RNG threaded through the pricing loop, so the exact same call answers both "in the sample" and "in the rest" without recording which columns the first pass visited — and results stay reproducible run-to-run for the same problem, unlike a time-seeded RNG, which matters for this crate's cycling/regression tests. `seed` varies across problem instances (`n_total`-only-distinct LPs would otherwise always sample the same columns); `iter` varies pivot-to-pivot so a column that loses the draw isn't permanently excluded. splitmix64's finalizer (Steele, Lea & Flood 2014) chosen only for being cheap and adequately unbiased, not for any cryptographic property.
- Partial pricing is Dantzig/Forrest-Goldfarb-Reid-style grouping; on a wide problem most columns never come close to winning.

#### 構造体 SteepestEdgeState

- The update formula was re-derived from scratch (Sherman-Morrison applied to `B_new^-1 = E^-1 B^-1`, the same rank-one identity `sparse_lu::FtLu`'s eta updates use) rather than transcribed from a secondary source describing the Forrest-Goldfarb formula: that source rendered the update as `gamma_j + beta_j(1+gamma_t) - 2 beta_j tau_j`, but the derivation gives `beta_j` *squared* in the middle term, and this was confirmed empirically (`steepest_edge_weights_match_brute_force_recompute` compares the incremental update against `||B_new^-1 A_j||^2` computed by a fresh solve for every nonbasic column after a pivot). Unlike a wrong pivot in `sparse_lu`, an incorrect weight here could only degrade pricing quality, not correctness — but it was still worth resolving via direct evidence rather than trusting either source blindly.
- `update_after_pivot`: the per-column writes are disjoint, so safe to parallelize, but left sequential: for the column counts this crate actually sees, rayon's per-call dispatch overhead measured *larger* than the loop body itself. Fixed columns (`lb == ub`) are skipped because they never win `price_one`'s entering scan — recomputing their weight every pivot was pure waste (same reasoning as the dual method's PRICE-loop skip above `chuzc1`).

#### 構造体 StdForm / 関数 freeze_std_matrices

- `cols` exists purely so `Tableau::column`/`column_sparse` never have to scan every row looking for column `j`. Built once (`CscMat::from_rows`, a single O(nnz) counting sort) right after `rows` is finalized.
- The pair are this crate's own `CsrMat`/`CscMat` (one flat `(index, value)` buffer plus offsets each) rather than `Vec<Vec<(usize, f64)>>`: once presolve hands off the final matrix, it is read every pivot and never mutated again, so there is no reason to keep paying for one heap allocation per row/column the way a still-being-rewritten presolve pass does. Row order within each `cols.col(j)` is ascending; nothing downstream depends on it either way.
- `freeze_std_matrices`' `debug_assert` is load-bearing documentation, not paranoia: every walk that reaches the basis through the column view (`Tableau::basis_rows_sparse`, `Tableau::basis_residual_norm`, `extended_dual::refactorize`, `extended_dual::residual_norm`) visits columns in ascending index and therefore reproduces each row's entry order — and so the LU's own pivot-order tie-breaks and each residual's summation order — bit for bit, *provided* the rows were column-ascending to begin with. All three builders produce that (a presolved row's structural terms come out of an ascending faer CSR row through a monotone re-index, and its slack is appended last with the largest index).

#### 関数 build_std_form_presolved / 構造体 PresolvedForm

- Runs `presolve::run_extended` (the same shared pipeline `interior_point.rs` now also uses) rather than `colsingleton` alone: every substitution it returns is now in *scaled* coordinates (colsingleton used to run once, pre-scaling, specifically to avoid this — see `unscale_result` for how recovery order changes to match). The equality-row slack is fixed at `[0, 0]` — feasibility for it is phase 1's job or the dual-feasible crash's; this function constructs no basis. `G`'s single-variable rows are pulled back out as `lb`/`ub` (a variable's bound is represented as a bound, not as an extra slack variable).
- `pre.lb`/`pre.ub`/`pre.real_rows`/`pre.real_rhs` are reused directly instead of re-deriving them with a second `extract_bounds` call on `pre.g`/`pre.h` (which would just be undoing the row-folding `run_extended` did).
- Substituted variables fixed to 0: every variable eliminated by `doubleton`/`colsingleton` deliberately has *no* remaining bound rows of its own. But the rest of this file (the dual-feasible crash, `Tableau::new`'s nonbasic-at-lower start, the BFRT walk) assumes finite bounds — a genuinely infinite pair here is a phantom column the solver was never designed to represent, and was observed causing the dual method to report a false `Infeasible` on otherwise-feasible problems (confirmed by cross-checking against the primal method, which reached `Optimal` on the identical `StdForm`). Fixed to `0` ("finite and never read").
- Bound-shift: simplex-only (this function has no `interior_point.rs` caller — that engine keeps reading `pre.g`/`pre.h` unshifted) and done exactly once, on the fully presolved `lb`/`ub`, never re-run mid-presolve. A one-sided variable's only finite bound is exactly the one the dual-feasible crash / bound-flip logic will park it at nonbasic.
- Reflection of lower-unbounded columns (`x_j = ub[j] - y_j`): turns `(-inf, 0]` (nonbasic-at-upper, `extended_dual::delta_of` returns `delta_j = -1.0`) into the same shape as a naturally upper-unbounded column (`[0, +inf)`, nonbasic-at-lower, `delta_j = +1.0`), so every M-tracked column has the same direction and initial nonbasic value 0 — the same `sign[nj] * (x_free[nj] + shift[nj])` recovery the (former) free-column split relied on, generalized to a single reflected slot. Confirmed as a real, correctness-neutral win by a full 93-problem Netlib sweep (2026-09-21): every problem's status and objective matched the un-reflected baseline exactly, total solve time -3.75% (62.21s -> 59.88s), and the single largest problem (`dfl001`, 36s+) improved -5.3% with no large problem regressing.
- Column compaction: every `lb == ub` column (doubleton/colsingleton sentinel, or `dualfix`/forcing-row fixed value — pricing already can't tell) is dropped from the solve's column space entirely rather than kept as a slot every column-oriented loop has to check-and-skip and every row-oriented loop (the dual PRICE step) has to read-and-discard on every pivot. Its contribution is folded into the row rhs once — the same arithmetic `x_B = B^{-1}(b - N x_N)` already did, performed once instead of on every basis (re)computation. (Previously kept as an always-skipped `lb[j] == ub[j]` slot.)
- Free columns: a column still free on both sides (`presolve::freevar`'s documented residual case — a free variable appearing only in an inequality row) gets a single compacted slot — no more `x_j = x_j^+ - x_j^-` split: `extended_dual::hat_lower`/`hat_upper` track both sides symbolically (`M` on each). The one residual case — two free columns coupled only to each other — was reported as `NotSolved` at one point; now `extended_dual`'s cleanup parks one at `NbStatus::Zero`.
- Structural columns still carrying a genuine infinite bound are usually one-sided (free variables reachable through an equality row are gone by then, see `presolve::freevar`), but a free variable appearing only in inequality rows can still arrive both-sided.
- `ENOMOTO_DEBUG_PRESOLVE_SIZE`: `n_vars_out` is directly comparable to HiGHS's `getPresolvedLp` column count, not `variables.len()`.
- Rows go straight into one flat CSR buffer — the same matrices, entry for entry, that `freeze_std_matrices` builds from the equivalent `Vec<Vec<_>>`.

#### 関数 unscale_result

- Substitutions are evaluated in **reverse** discovery order and *before* `scaling::unscale_x`, not after: since every elimination now runs inside `run_extended`'s already-scaled pipeline, a substitution's `terms`/`rhs`/`coeff` are scaled-space values, so `value()` must be evaluated against the still-scaled output; the single `unscale_x` call at the end then converts the whole vector, substituted entries included.
- `shift` is added back in the same expansion step, before any `value()` call: a substitution's terms were computed in `run_extended`'s (unshifted) scaled space.
- Fixed values must already be in place: a substitution's `terms` can reference a variable that `dualfix`/a forcing row fixed outright.
- One reverse pass over the *shared* chronological log, not two per-kind passes: a `Sub` recorded before a later `ParallelCol` merge can reference the merge's own `kept` column, so that merge's `apply` must already have run (restoring `kept`'s pre-merge value) by the time the `Sub` reads it (see the parallelcols postsolve-order bug: greenbea off by 8e7).
- `n` is passed explicitly (equal to `orig_of_free.len() + fixed_values.len()`) rather than derived.

#### 構造体 Tableau とメソッド

- `basis_pos`: avoids an O(m) scan per lookup every time the sparse basis matrix or a residual is rebuilt.
- `Tableau::new` (tests only): structural variables were validated at the `model.rs` boundary to have finite bounds (historical module assumption), so every one starts nonbasic at its lower bound.
- `basis_rows_sparse`: column-driven via `std.cols`, touching only `nnz(A_B)`, where the row-driven form it replaced scanned all `nnz(A)` and discarded every nonbasic entry (on a real instance most columns are nonbasic, so that discarded work was the bulk of it). Ascending `j` keeps each row in exactly the order the row-driven scan produced, so the LU is bit-for-bit the same.
- `column` / `column_into`: both real per-iteration call sites (`run_phase`, the dual loop) go through the non-allocating `column_into`; the dual loop calls it every pivot, so a fresh `Vec` would be one more per-iteration allocation on top of the FTRAN/BTRAN ones `FtLu::solve_into`/`solve_transpose_into` already eliminate.
- `column_sparse`: those loops run once per nonbasic column every pivot; avoiding the O(m) fill turns an O(n_total * nnz) pivot into an O(nnz) one.
- `compute_rhs`: split out so the dual loop can get a ground-truth `rhs` for its periodic drift *check* without the check silently masking the drift by resyncing `x_B` first. Column-major over nonbasic columns, skipping `x[j] == 0.0`, rather than the row-major scan it replaced (one `nb_status` check per matrix entry, `O(nnz(A))` unconditionally). Nonbasic-at-0 is common (0 is the most common lower bound, and the bound-shift step widens that set further).
- `resync_basics`: the same "snap back to ground truth" refresh `d`'s `fresh_d` gets, at the same cadence (right after a refactorization).

#### 関数 perturb_costs (定数 COST_PERTURB_*)

- The dual analog of the primal method's EXPAND, but a genuinely different technique, not a direct port: confirmed against HiGHS's own source (`HEkk::initialiseCost`, `HEkk.cpp`), which perturbs costs for exactly this reason rather than using anything EXPAND-shaped for its dual simplex. EXPAND relaxes *primal* bounds because primal degeneracy (a tied ratio test) is what risks cycling there; the dual method's analogous risk is *dual* degeneracy — tied ratios in chuzc1/BFRT, already partly addressed by `HARRIS_RATIO_TOL` — but reduced costs have no bounds for an EXPAND-style relaxation to widen. Perturbing once, before any reduced cost is computed, generically avoids exact ties from the first iteration.
- Constants follow HiGHS: damp `max_abs_cost` (fourth root) if > 100, cap at 1 if fewer than 1% of columns are boxed, base `5e-7 * max_abs_cost`. Deterministic per-column hash instead of HiGHS's `numTotRandomValue_` array — this only needs "generically distinct" values, and determinism keeps a solve reproducible.

#### 関数 try_refactorize

- A basis reached by valid pivots is nonsingular in exact arithmetic, so `None` only happens once accumulated floating-point error (a run of near-`FT_MIN_PIVOT` pivots on a degenerate problem) has made it singular to working precision — historically the dual loop treated that as "this trajectory is numerically spent" and handed the problem to the primal method rather than crashing.
- `prev`'s pivot order is reused (`sparse_lu::factorize_reusing`); a reuse failing the threshold-pivoting or fill checks falls back to the full Markowitz search, so `prev` never changes which factorizations are accepted.

#### 関数 run_phase

- Returns `None` rather than treating a singular mid-solve refactorization like the iteration-cap fallback (which only means "still converging"): this can trigger after only a modest number of pivots, on a `t` whose primal feasibility may already have silently drifted — confirmed on Netlib's `cycle`, where trusting `t.x` at exactly this point produced a wildly wrong "optimal" objective instead of an honest failure.
- Work buffers hoisted out of the loop (and `Candidate` hoisted so `candidates_buf` can name it): this primal loop used to allocate a fresh `cost`/`y`/`a_enter`/`alpha`/`e_r`/`rho`/`w` `Vec` (and a fresh `candidates` vec) on *every* iteration — several m-length heap allocations per pivot (mirrors the dual loop's pre-loop buffer block).
- `ratio_pivot_tol` = `FT_MIN_PIVOT`, not `TOL`: a leaving row with `|alpha|` this small makes the new basis (nearly) singular — `try_update` rejects the update and the refactorization that follows fails, aborting this phase (Netlib `dfl001`'s cleanup handoff hit a `1.2e-9` pivot this way once the extended dual's path shifted slightly, and fell back to a from-scratch solve costing more than the whole dual run). Treating such rows as non-blocking is the usual primal ratio-test pivot tolerance (HiGHS `HEkkPrimal`'s `alpha_tol` reaches `1e-7` as well). `ENOMOTO_PRIMAL_RATIO_PIVOT_TOL_OLD` restores `TOL` (A/B only).
- Ratio-test relaxation: a row returning to feasibility gets no outward slack — EXPAND's relaxation targets rows that could newly become infeasible, which the classical (non-Phase-1) presentation of the algorithm is the only case that arises.
- In `bland_mode` the entering choice bypasses partial pricing (random sampling has no finite-termination guarantee), the same way the dual method's `bland_mode` bypasses DSE-based `chuzr`; the leaving tie-break switches to smallest basic-variable index (consistent, deterministic tie-breaking on both sides is what Bland's proof needs).

#### 定数 PRIMAL_HARRIS_TOL

- The primal analogue of `HARRIS_RATIO_TOL`: `run_phase`'s two-pass ratio test already widens its window by the EXPAND working tolerance (`expand.delta`, §4.2), but that tolerance is designed to be minuscule (order `1e-6`, per `EXPAND_DELTA_F`) — its job is proving a strictly positive step exists, not steering toward a better-conditioned pivot. When only one candidate row falls inside that razor-thin window, Pass 2's "largest pivot" tie-break must accept whatever pivot it has — confirmed on Netlib's `forplan` (unrelated to EXPAND/cycling: a perfectly ordinary non-degenerate phase-2 iteration, iteration 118, picked a pivot of `~2.4e-9`, well under `FT_MIN_PIVOT`, which made the mid-solve refactorization triggered by rejecting it find the *basis itself* singular — not a `factorize()` bug). The cost is a small bounded overshoot past the exact leaving bound, within the same "temporary infeasibility, cleaned up by `expand_reset_nonbasics`" tolerance EXPAND already accepts.

#### 定数 HARRIS_RATIO_TOL

- Huangfu & Hall §2.2.2's plain single-boundary BFRT (used until then) picks strictly the smallest-ratio candidate with no regard for its pivot `a_pj`. A near-zero pivot can make the basis numerically singular even though the LP is well-posed: confirmed on Netlib `wood1p`, where the basis `factorize()` rejected as singular had rank 242/243 with a smallest singular value at machine epsilon — not a `factorize()` bug, but a pivot the ratio test should never have accepted. The tolerance widens the window *backward* (see the BFRT loop) so a slightly smaller-ratio candidate with a much better pivot can be chosen, at the cost of bounded ratio sub-optimality (more iterations, not a feasibility violation). Inspired by HiGHS `HEkkDualRow::chooseFinal`/`chooseFinalLargeAlpha`, which can safely extend forward too, since its bookkeeping (a budget over total remaining infeasibility) isn't tied to a step-by-step walk.
- Sweep 1e-7 / 1e-5 / 1e-4 on the Netlib set was not monotonic: 1e-5 fixed `pilot.ja`, `pilotnov`, `qap8` but broke `bnl1` and added a false-infeasible on `pilot4`; 1e-4 was worse on both counts. A whack-a-mole pattern — the affected instances (`agg`, `cycle`, `degen2`, `degen3`, `maros`, `perold`, `pilotnov`, `stair`, `vtp.base`, ...) are known degenerate stress tests; the real gap was that this dual method had no anti-degeneracy mechanism of its own (EXPAND was never ported to the dual side). Kept at 1e-7 (tied for best, smallest deviation from ratio-optimality).
- **Per-row-scaled Harris (`r_i + tol/|alpha_i| >= r_stop`) implemented and reverted**: +9.7% aggregate wall time, concentrated in degenerate instances (`cycle`, `grow22`, `degen3`, `perold`, `fit1p`, `bnl1`, `pilot4`), zero instances newly fixed, and on `cycle` a silently wrong optimum. It widens admission using the *substitute* candidate's own pivot — backwards from what the safety argument needs (a bound on the *skipped* candidates' worst-case tolerance).
- **Direct port of HiGHS `chooseFinalLargeAlpha` (read from source) also tried and reverted**: absolute pivot-magnitude floor, substitution only when `stop_idx`'s pivot fails it, nearest-clearing-candidate wins. It *still* broke `cycle` (a different wrong objective). A/B isolated the fault to substitution *at all*: with pass 2 short-circuited, `cycle` solves correctly — this crate's flip/theta/dual-update accounting doesn't defend dual feasibility for the candidates skipped between a substitute and `stop_idx`, only primal non-overshoot of the flip itself; the flat window stays because it is empirically narrow enough on the full Netlib set, including `cycle`.

#### 定数 PRIMAL_FEAS_TOL

- Matches HiGHS's default `primal_feasibility_tolerance` (1e-7) rather than reusing `TOL`'s 1e-9: confirmed on Netlib `agg` (bounds/data reach the millions) that `TOL` alone is too tight for a basic variable's accumulated floating-point noise once the problem's natural scale is large — a variable sitting `-6.25e-9` off its `lb = 0` cleared the old `> TOL` threshold, was treated as a genuine infeasibility for chuzr to "fix", and sometimes left chuzc1/BFRT with no genuine way to fix it, surfacing as a false `Infeasible` report on an actually-optimal LP.

#### 定数 FT_CHECK_INTERVAL / RESIDUAL_CHECK_MULTIPLIER / FT_RESIDUAL_TOL / FT_BUMP_LIMIT_FACTOR / FT_MAX_UPDATES

- `RESIDUAL_CHECK_MULTIPLIER`: measured residuals stay around `1e-11..1e-12`, seven to eight orders of magnitude below the `1e-4` trigger, so checking much less often still catches real drift long before it matters, while no longer paying `compute_rhs`'s full-matrix cost on every one of trigger (3)'s cheap `fill_count()`-only checks. Trigger (3) still runs every `FT_CHECK_INTERVAL` iterations and still supplies `rhs` for the resync when it fires.
- `FT_RESIDUAL_TOL` (1e-4): essentially never fires (measured residuals 1e-11..1e-12, far below even the old 1e-6) — trigger (3) is what governs refactorization frequency — but it costs nothing to leave a wide safety margin.
- `FT_BUMP_LIMIT_FACTOR` (64): the trigger that actually fires repeatedly (instrumenting a 1000-variable benchmark: every refactorization past the first was this one); `fill_count()` grows *compounding*, roughly doubling the per-update fill rate every ~50 updates. A/B sweep (total wall time across 10 solves): `4` and `2` cost ~10% and ~65% *more* than `8` (refactorization has its own fixed cost — full Markowitz factorize plus fresh reduced-cost recompute); `16`/`32`/`64` measured ~5%/~12%/~15% *faster* than `8`; `128` gave no further improvement. `64` kept with margin before a large eta file's numerical safety would need re-examining. Re-benchmark if the typical problem shape changes significantly.
- `FT_MAX_UPDATES` (300): measured to be the very first refactorization in a solve (fired once, right around 100, before trigger (3) got a chance) — raising it lets a solve run further into trigger (3)'s eta-fill budget.

#### 定数 EXPAND_K

- The paper's own worked example uses 10000 for large industrial LPs, but this project's test-scale LPs warrant a much shorter cycle so resets are actually exercised.

#### 定数 RAYON_SIZE_THRESHOLD / 構造体 DseState.use_parallel

- Replaces an earlier "run both ways once, time them, keep the faster" self-calibration at all three call sites (`chuzr`'s row scan, `DseState`'s weight update, `scaling::compute`'s column-norm fold): the `#[ignore]`d microbenchmarks (`rayon_threshold_microbench`, `dse_update_rayon_threshold_microbench`, `col_norm_fold_rayon_threshold_microbench`) never found `rayon` beating a plain sequential scan at *any* size tried — not at `n`/`m` = 200,000, not even at 4,000,000 rows for the scaling fold — so the live race was pure overhead on every solve, and one more source of run-to-run nondeterminism (see the `chuzr` tie-breaking fix, prompted by exactly that). `100_000` is an order of magnitude above the largest size the microbenchmarks found rayon still losing at — a nominal safety valve, not a proven crossover point (none was found).
- Microbenchmark result recorded in the test docs: rayon was slower than a plain sequential loop for a trivial per-element workload at *every* size tried, including 200,000 elements (~2.7x slower there; ~17x slower at 10,000).

#### 定数 RUIZ_ITERS / PROPAGATION_PASSES / PRESOLVE_ROUNDS / ROWSINGLETON_COLSINGLETON_INNER_ROUNDS

- `RUIZ_ITERS` (10): the same value `interior_point.rs` used before `crate::presolve` was extracted to be shared with this module.
- `PRESOLVE_ROUNDS`: later rounds can unlock reductions an earlier round's static structure couldn't yet see; the fixpoint check stops it early, so raising it costs nothing on problems that converge early.
- `ROWSINGLETON_COLSINGLETON_INNER_ROUNDS`: the inner pair can have more to find after its first pass (e.g. colsingleton turning a row into a fresh row singleton); `doubleton` isn't part of this inner repetition (measured net regression when it was; see memory "doubleton inner-round chaining measured: 0/93").

#### 関数 connected_components_of_std_form / split_std_form / solve_std_form_decomposed (定数 PARALLEL_COMPONENT_MIN_VARS)

- Why checking once against the fully presolved `std` is enough: every stage of `presolve::run_extended` only removes rows, tightens bounds, or substitutes a variable out in terms of others already sharing its row — none can introduce new coupling. So the presolved `std` shows the same or a *more* separated structure; one check catches both "originally separable" and "presolve revealed separability".
- `has_row` lets `solve_std_form_decomposed` decide cheaply *before* calling the allocation-heavy `split_std_form`: building and then discarding hundreds of throwaway single-variable `StdForm`s (this crate's first version of this optimization) was itself a measurable regression.
- Zero-structural rows: `doubleton` can rewrite a surviving row down to only its slack (every structural coefficient cancels) while its rhs stays nonzero, deliberately kept as a Farkas infeasibility witness the *solver* is meant to catch (see `contradictory_equality_rows_detected_infeasible` and `doubleton`'s module docs). Silently omitting it from every component would erase that witness; bailing out of splitting keeps the already-correct undecomposed path.
- `split_std_form` is one combined `O(nnz)` pass — not one call per component each rescanning every row, which is `O(components * n_rows)` and was this feature's first, measured-as-a-real-regression implementation (Netlib instances routinely produce hundreds of components post-presolve, making that cost dominate the solve time it was meant to save).
- What Netlib looks like post-presolve: most instances split into **hundreds** of components (`fit1p` 628, `sctap3` 624, `ganges` 530, `modszk1` 422, …), always as one large remaining component (`fit1p`'s is 1050 of its 1677 variables) plus many singletons. No benchmark instance has two or more components clearing the `real_components` bar, so the mechanism is dormant on that set by design.
- Why *two or more* real components are required: splitting off trivial singletons buys nothing (they were static nonbasic values already) while costing (1) hundreds of throwaway `StdForm` allocations and (2) a changed pivot path: compacting global indices changes which candidate wins an exact pricing tie, and on Netlib `25fv47` that alone took iterations from 3,092 to 11,468 for the identical answer.
- `PARALLEL_COMPONENT_MIN_VARS` (200): solving a whole LP is substantial work, unlike the deliberately sequential per-iteration loops, so rayon's dispatch cost is negligible at this granularity. `200` is the size the user requesting this feature asked for directly, not independently tuned; no Netlib instance exercises the parallel path (every genuine split lands well under it).

#### 構造体 DseState

- `from_basis`: one BTRAN per row — the same kind of `O(m * nnz)` work `fresh_d` does after every refactorization, and far cheaper than the full cold restart it replaces on `forplan` (221 DSE + 245 Devex pivots). `FtLu::solve_transpose_unit_into` is only exact on a freshly-factorized `u_seq` (`update_count() == 0`); every current caller is a refactor-time refresh, but a factorization with updates falls back to the dense sweep rather than risking silent wrong weights.
- `update_after_pivot`: `wp_old` recomputed as `||rho_p||^2` rather than trusted off `self.w[p]`: because `wp_old` feeds *every other* row's update, a drifted `self.w[p]` gets re-injected into the entire vector the next time row `p` pivots, compounding with no self-correction — measured via `ENOMOTO_PROF_PHASES_EXT`'s `dse_rel_err` reaching >=100% relative error (vs. the true `||B^-T e_r||^2`) on the large majority of iterations on Netlib `fit1p`, far worse than the `degen3` case that motivated refreshing weights at `refactorize()` time — refactors alone are too infrequent (single digits per solve). `rho_p` costs nothing extra: every call site already computed it for PRICE. (Memory: fit1p iters 2614 -> 787.)
- Sequential branch: branch-free over every row including `p` so the plain zip compiles to packed SIMD — the same IEEE operations in the same order, bit-identical. Skipping `alpha[i] == 0.0` rows instead — exact too — was measured *slower* at the ~50% `alpha` densities of `dfl001`/`pilot87`: the unpredictable branch costs more than the division it saves.
- Disjoint per-row writes, so it parallelizes trivially — no fold/reduce needed, unlike `scaling::compute`'s max-accumulation.

#### 構造体 InfeasibleRows

- Eliminates the separate full `0..m` scan `chuzr` used to need every iteration; membership checks are folded into already-O(m) loops (BFRT combined-flip update, the main `alpha`-scaled primal step, the post-swap identity change). Mirrors HiGHS's `HEkkDualRHS::workCount`/`workIndex` (incrementally updated off the FTRAN indices touched each pivot, full rebuild after every basis resync/refactorization).
- `pub(super)`: `extended_dual` reuses this exact struct for its own (`Affine1`-valued) `x_B(M)` once its main loop moved to the same incremental design — the membership logic has no `f64`-vs-`Affine1` dependency, so duplicating it would only risk the copies drifting apart.

#### 関数 run_phase2_incremental

- The S4 alternative to `run_phase` for the polish -> primal handoff (`ENOMOTO_HANDOFF_INCREMENTAL=1`, default off; see `analysis/simplex_loop_20260924_113533.md` §3.2/§4 S4). `run_phase` re-derives everything every iteration: `x_B` from scratch (`compute_rhs` `O(nnz(A))` + an FTRAN), `y` by a BTRAN, every nonbasic reduced cost by a dot product, and the steepest-edge update's two BTRANs plus two dot products per nonbasic column. On Netlib `pilot87` that made one handoff pivot cost 2.3x a dual one.

#### 関数 solve_lp_dual_with

- An `Unbounded` reached by any route other than stage A (the `m == 0` shortcut, or combining independent components) is reported the same way as the trichotomy result, so the set of possible answers does not depend on which path solved the problem.

#### テスト

- `lp2_minimize_with_ge_and_eq` / `lp3_wide_bounds_dont_bind`: written when every variable needed two finite bounds (the project then did not support genuinely free/infinite-bound variables).
- `dual_bfrt_flips_multiple_variables_in_one_iteration`: by hand — chuzr always picks the only row; chuzc1 sorts x0..x4 (ratios 1..5) ahead of x5..x9; BFRT fully flips x0..x3 before x4 is left as the real (exactly bound-hitting, degenerate) entering pivot, landing on the greedy optimum in a *single* iteration. Without BFRT the classical ratio test would push x0 to 5, past its upper bound of 1 — the incorrectness BFRT exists to prevent, not merely a performance optimization.
- `freevar_residual_both_sides_infinite_only_in_inequality_rows_end_to_end`: historically this made `solve_lp_dual` report a false `Infeasible` (`extended_dual::delta_of` silently misclassified a doubly-infinite column as one-sided); first fixed by splitting into `x_j = x_j^+ - x_j^-` before this module ran, since superseded by native (unsplit) support.
- `mutually_coupled_free_variables_reach_a_correct_answer`: this shape used to bail to the classical `BIG_M` fallback; now `extended_dual`'s cleanup parks one column at `NbStatus::Zero` (its unit test `two_free_columns_tied_only_through_opposing_inequality_rows_park_one_at_zero`).
- `freevar_in_exactly_one_inequality_row_eliminated_by_presolve_end_to_end`: `presolve::freevar`'s then-new "exactly one inequality-row appearance" case substitutes x0=8-x1 and drops the row, rather than leaving it for `build_std_form_presolved`'s (former) `x_j=x_j^+-x_j^-` split.
- `freevar_eliminated_via_equality_row_folds_into_a_shared_inequality_row_end_to_end`: regression test for a real bug — `presolve::freevar`'s `A`-row elimination folded a substitution into every other `A` row but never into a `real_rows` entry it shared, silently leaving that row referencing a column pinned to `0`, corrupting Netlib `perold`, `pilot4` into a false `Infeasible`. Misreading would give a spuriously better-looking but infeasible objective of -25.
- `doubleton_chain_within_one_pass_recovers_correctly`: exercises `interior_point.rs`'s `unscale_with_substitutions` on a *chained* doubleton substitution, not just the single-substitution colsingleton case `colsingleton_substitutes_singleton_equality_and_folds_cost` checks via `solve_via_ipm`.
- `larger_lp_matches_independent_ipm_solver_and_exercises_ft_triggers`: cross-checked against `solve_via_ipm` (called directly rather than via `solver::solve_lp`, which now routes to this module) since the LP is too big to verify by hand.
- `solve_via_ipm`: `solver::solve_lp` dispatches to either engine on request (`types::RootSolver`), so this is the same dispatch `Model.solve(root_solver="interior")` uses, not a test-only shortcut.
- `steepest_edge_weights_match_brute_force_recompute`: see `SteepestEdgeState` above (secondary source vs. derivation over whether `beta_j` is squared).

## 拡張双対単体法 (src/simplex/extended_dual.rs)
`src/simplex/extended_dual.rs` と `src/params.rs` の `mod extended_dual` から取り除いた、開発経緯・計測結果・
試して不採用にした案・バグ調査の記録などのコメントを、元の英文のまま項目ごとに集めたもの。
コード中のコメントは現在の動作を説明する簡潔な日本語に置き換えてある。行番号は整理前
(コミット 4ab948b)のファイルでの位置。整理時に改名した識別子は、この記録では旧名のまま
(`sl_*` → `shortlist_*`、`_iter` → `iter_idx`、`fd_cb`/`fd_y` → `fresh_d_cb`/`fresh_d_y`、
`cm_off`/`cm_pos`/`price_cm` → `col_entry_start`/`price_pos_of_col_entry`/`col_entry_of_price`、
`drift_r0` → `drift_resid_after_refactor`、`n_zero_nb` → `n_zero_nonbasic`、関数内の `REL_TOL` → `LEX_REL_TOL` など)。

### src/simplex/extended_dual.rs

#### モジュール先頭ドキュメント

(元の位置: L1 付近)

Extended dual simplex with BFRT — the one LP engine behind
`solve_lp_dual`, for every presolved `StdForm` whether or not some
*structural* column still carries a genuine infinite bound (with none
left, the M-side bookkeeping simply stays empty). Called once per
independent connected component by `simplex::solve_std_form_decomposed`.
A `None` return (one of the "should be unreachable" bail-outs below) is
reported to the user as `Status::NotSolved`; there is no other solver to
fall back to.

### The M→∞ symbolic trick, and why no number ever stands for `M`

The paper this implements replaces a fixed numeric truncation
(`+/-M` substituted for `+/-inf`, this crate's own former `BIG_M`
sentinel, since removed for its numerical fragility) with a *symbolic* analysis:
every quantity that would depend on the truncation value is tracked as
an affine function `base + slope * M` ([`Affine1`]) instead of a plain
number, and every comparison between two such quantities is decided by
comparing `(slope, base)` lexicographically (`Affine1::cmp_lex`) rather
than by ever plugging in a concrete `M`. Since the *sign* of a
sufficiently-large-`M` comparison is exactly decided by the
leading (slope) term — falling back to the base term only when slopes
tie exactly — this reproduces precisely what running the classical
algorithm with an arbitrarily large numeric `M` would decide, without
ever risking the numerical fragility (or the "how large is large
enough?" judgment call) a concrete `M` would introduce.

`M`'s only two jobs, per the paper: (1) let every nonbasic *structural*
column be placed at *some* bound (needed so the all-slack initial basis
is dual-feasible purely from the sign of `c`, with no phase 1 —
[`crash`]) even when one side is a genuine infinity, and (2) let the
bound-flipping ratio test flip through such a column instead of
stopping dead at it. Both become well-defined once every affected
quantity is [`Affine1`] instead of `f64`.

The paper's revised §4.2 restricts `M`-tracking to the minimal set `S`
(a one-sided-unbounded column is `M`-tracked only if its cost sign
*forces* `crash` to place it on the genuinely infinite side; every
other one-sided-unbounded column's infinite side would instead be
represented as a real, unreachable infinity, `None`, never `M`-tracked
at all — see `[[extended-dual-s-restriction]]` memory for the design).
**This module currently does *not* do that restriction** — [`delta_of`]
flags every one-sided-unbounded column, matching this module's original
(pre-`S`-restriction) behavior. The `S`-restricted version was
implemented and is mathematically correct (matched HiGHS on the full
Netlib 73-problem set), but was reverted after measuring it as a net
*regression* (7.9s -> 9.6s total): excluding a column from `S` also
excludes it from `width_affine`'s BFRT-flip-eligibility, so several
degenerate instances (`pilot4`, `fit1p`, `degen2`, `degen3`) needed
substantially more real pivots in place of the cheap flips the
unrestricted flagging used to allow. See [`delta_of`]'s own docs for how
to restore the `S`-restricted form.

### Preconditions this module relies on (established by earlier stages)

- A structural column *may* now be genuinely *free* (`lb == -inf` **and**
  `ub == +inf`) — `presolve::freevar::eliminate_free_variables` still
  removes every one reachable through `A`'s own rows before this module
  ever runs, but that module's own docs name a residual case it cannot
  soundly resolve itself (a free variable that only appears in an
  inequality row); `simplex.rs::build_std_form_presolved` no longer
  splits that residual case into `x_j = x_j^+ - x_j^-` before building
  the `StdForm` this module receives — [`delta_of`]/[`hat_lower`]/
  [`hat_upper`] track *both* sides of such a column independently (see
  their own docs) instead. The paper's state `Z` (`NbStatus::Zero`,
  nonbasic at value `0`) is used exactly where the paper uses it
  (`rem:state-F`): [`crash`] places a *zero-cost* free column there, and
  the cleanup lemma's case (A) parks a free column there. A nonzero-cost
  free column starts at `-M`/`+M` by its cost sign like any other
  `M`-flagged column. A `Zero` column is always eligible (ratio `0`) in
  chuzc1 and, when present, is pivoted on directly with no BFRT walk
  (paper \S4.6); it is never flipped and never produced by a leaving
  variable. Only the legacy cleanup (`ENOMOTO_LEGACY_CLEANUP=1`) still
  bails to `None` when it would have to evict another free basic
  variable.
- Every one-sided-unbounded structural column has already been shifted
  (`simplex.rs::build_std_form_presolved`'s own shift step, unchanged
  for this path) so its *finite* side sits at exactly `0` — this module
  leans on that fact directly: [`hat_lower`]/[`hat_upper`] never need a
  variable's own `w_j` term (the paper's general
  `hat_u_j(M)-hat_l_j(M) = w_j + s_j*M` collapses to exactly `s_j*M`
  here, `w_j == 0` always).
- No slack column (a `<=`/`>=` row's own, `[0, inf)`) is ever
  M-flagged: it is one-sided by construction, not a truncated free/
  one-sided *structural* variable, and (per `simplex.rs`'s own module
  docs) the classical method already handles a slack's genuine
  infinity correctly by simply never placing it there — this module
  preserves that behavior unchanged (see [`hat_upper`]'s own docs).

### Deliberate simplifications versus the classical method

This started as a first, from-scratch implementation of the paper's
algorithm, not a symbolic-`M` retrofit of the (since removed) classical
dual method's far more elaborate machinery — but two of the three simplifications
originally listed here have since been ported over (see each item
below); only the third remains as originally written. Kept as a record
of what was deliberately deferred versus what has since caught up, not
as a current-state summary — read [`Score2`]'s and [`try_update`]'s own
call sites for what actually runs today.

1. ~~Dantzig's rule only for the leaving row~~ — **superseded**: the main
   loop now uses `super::DseState`, generalized to
   [`Score2`]'s lexicographic degree-2-in-`M` comparison exactly as the
   paper's §4.5 describes (`dse.weight(i)` feeding every [`Score2`]
   built in the main loop below). Ported once `x_B(M)`'s incremental
   maintenance (item 2 below) made the leaving row's true deviation
   available every iteration instead of only after a full recompute.
2. ~~No incremental basis update~~ — **superseded**: the main loop calls
   `FtLu::try_update` (Forrest-Tomlin eta update) every pivot, exactly
   and only falls back to a full
   [`refactorize`] on `try_update`'s own rejection, the eta-bump-count
   cap, or this module's own tightened drift check ([`XB_CHECK_INTERVAL`]/
   [`XB_DRIFT_TOL`]) — typically single digits per solve, not once per
   iteration (see `ENOMOTO_PROF_PHASES_EXT`'s own `refactor_count`
   breakdown).
3. **Anti-cycling by a raw iteration-count stall counter** (still as
   originally implemented), not the paper's own full `(M, epsilon)`-
   extended lexicographic rule (§4.7): once `stall_limit` iterations
   pass, tie-breaking permanently switches to smallest-index-first
   (`bland_mode`).

#### モジュール prof_phases(診断カウンタ)

(元の位置: L129 付近)

Per-phase wall-clock counters for the `ENOMOTO_PROF_PHASES_EXT`
diagnostic — this module's own counterpart to `simplex::prof_phases`
(see that module's own docs), answering the same "where does time in
the loop actually go" question for [`solve_lp_dual_extended`]'s own
main loop instead of the classical `solve_lp_dual_on`'s. Kept as a
separate module (and a separate env var) rather than reusing
`super::prof_phases` directly: that module's statics are private to
`simplex.rs`, and the two loops' phase boundaries don't line up
one-to-one anyway (this loop has no separate primal-update pass — the
combined-flip/entering-column steps fold that into `XB_UPDATE` below,
and there is no analogue of the classical method's own `COMPUTE_RHS_COLS_*`
skip-counting since `compute_rhs_affine` only ever runs at a resync,
not once per iteration).
FTRANs this solve dispatched to the dense path *because of the
result-density gate alone* — i.e. ones whose own right-hand side
was sparse enough that `FtLu::should_use_dense_solve`'s input test
(the only test this crate had before `sparse_lu::FtranDensity`)
would have sent them down the Gilbert-Peierls path. This is the
whole population the §2.7 change moves, so it is the number to
look at first when a problem's wall time shifts:
`density_gate_ftrans=0` means the gate never fired there and any
timing difference is noise or the nonzero-counting overhead alone.
Each tracked channel's own running-average result density at the
last iteration that updated it, in per-mille of `m` (an
`AtomicUsize` because this module's counters are all atomics; the
value is a density, not a count).
Breaks `REFACTOR_COUNT` down by *why* each refactorization fired —
added to answer "why does `25fv47` refactorize 97 times when most
problems refactorize single digits" (see `report`'s own printout):
`VERIFY` is `super::update_verify`'s own cross-check rejecting a
pivot outright (the earliest, cheapest-to-avoid trigger — this
pivot's numbers disagreed enough between PRICE and FTRAN that it
was never committed at all); `TRY_UPDATE` is `FtLu::try_update`
itself refusing a *committed* pivot for too small a resulting
diagonal (`FT_MIN_PIVOT`); `BUMP` is the eta-file-size cap
(`FT_BUMP_LIMIT_FACTOR`); `DRIFT` is this module's own tightened
`XB_DRIFT_TOL`/`XB_CHECK_INTERVAL` residual check (see that
constant's own docs — introduced to fix the `maros` regression).
`d`'s own independent drift check ([`D_DRIFT_TOL`]'s own
docs) firing — distinct from `DRIFT` above, which only ever checks
`x_B(M)`.
`pivot_grossly_inconsistent` (its own call site's docs) firing —
distinct from `VERIFY` above (the ordinary, tight-tolerance
`update_verify` check, gated by `lu.update_count() > 0`): this one
runs regardless of `update_count` but only ever fires on a
qualitatively worse PRICE/FTRAN disagreement than `VERIFY` screens
for.
Trigger (4) (`super::extended_dual::ft_max_updates`) firing — see
that function's own docs. Expected to stay at `0` on every real
instance (it is sized as a rarely-firing safety net, not a routine
lever); nonzero here is itself the signal to re-tune
`FT_MAX_UPDATES_FACTOR`.
A would-be `Infeasible` conclusion refusing to be drawn from an
updated factorization (both `Status::Infeasible` sites' own docs):
the iteration is redone from a fresh one instead. Nonzero here
means this guard actually saved (or at least delayed) an
infeasibility report — on `greenbea` it fires exactly once.
Trigger (5) ([`SYNTH_CLOCK_FACTOR`]'s own
docs) firing — the deterministic operation-count ("synthetic tick")
cost-based trigger, this module's counterpart to HiGHS's own
`kRebuildReasonSyntheticClockSaysInvert`
(`analysis/ft_refactor_trigger_20260922_040850.md` §5/§6). Distinct
from `MAX_UPDATES` above (a fixed `update_count` cap regardless of
how cheap or expensive each individual update's own solves were):
this one refactorizes once the *measured* solve-side work done
against the current factorization is estimated to already cost as
much as re-factorizing it outright would, the actual gap this
trigger's own analysis found between this crate's eta-chain length
(300-2,700 updates before refactorizing) and HiGHS's own
cost-triggered interval (50-140 updates).
Peak `lu.update_count()` observed *at any point* during the solve
(via `fetch_max`, so this is the true peak across every
refactorization interval, not just the value at solve end) — a
calibration gauge for [`FT_MAX_UPDATES_FACTOR`]
itself, printed by `ENOMOTO_PROF_PHASES_EXT` but never consulted by
any control-flow decision.
Diagnostic only (`ENOMOTO_PROF_PHASES_EXT`'s own report): sum of
`best_idx` (candidates flipped before the real pivot) across every
iteration, and how many rows were in `infeasible_rows` at the start
of chuzr each iteration — together give "average BFRT batch size"
and "average infeasible-row pool size" without needing a separate
`#[cfg(test)]`-gated counter.
M-exit-acceleration investigation (`degen3` bottleneck follow-up):
how often the entering column `q` was itself sitting on its `M`
side pre-pivot (the *only* way an `M`-flagged column ever leaves
it), how often a Harris pass-2 window contained an `M`-side
candidate at some index other than the one actually chosen (a
missed opportunity for a same-cost tie-break to prefer draining
`M`), and how often a BFRT flip moved a column *onto* its `M`
side (the mechanism that can make the `M` population grow instead
of only ever shrink).
Generic-degeneracy follow-up (once `M`-exit itself measured as a
minor slice of `degen3`'s iteration count): `DEGENERATE_PIVOTS`
counts iterations whose entering column `q` had (already, before
this pivot) an essentially-zero reduced cost — a pivot that changes
basis composition without moving the objective at all, the
standard definition of a degenerate step. `HARRIS_WINDOW_SIZE_SUM`
(divided by `ITERS` for the average) measures real tie contention
in the Harris pass-2 window regardless of `M`, i.e. how often
*any* two candidates are close enough in ratio to matter for the
tie-break, not just `M`-side ones (`HARRIS_WINDOW_M_MISS` above).
"Ripple" follow-up: does fixing one infeasible row typically leave
the *pool* of infeasible rows smaller, the same size, or larger
than it was at the start of the previous iteration? Compared
iteration-to-iteration against `INFEASIBLE_POOL`'s own per-iteration
snapshot, not within a single iteration (a single dual pivot always
drives its *own* chosen row `r` to exact feasibility — what this
counts is whether the resulting `x_B` shift pushed *other* rows
into infeasibility faster than rows get fixed, one iteration to the
next).
DSE weight quality follow-up: `rho` (this iteration's own BTRAN,
`B^-1 e_r`) is *exactly* `super::DseState`'s own target quantity
(`gamma_r = ||B^-1 e_r||^2`) for the chosen row `r` — so comparing
`dot(rho, rho)` against the incrementally-maintained
`dse.weight(r)` (read just before it, still pre-update) costs
nothing extra (no additional linear solve) and answers whether
`chuzr`'s notion of "how disruptive is pivoting on this row" has
drifted from the true value by the time it actually gets picked —
bucketed by relative error since summing an unbounded ratio in a
plain `AtomicUsize` isn't meaningful.
Per-iteration work-volume counters for the price/chuzc1/DSE
phases (summed over iterations; the report divides by `ITERS`),
only gathered under `ENOMOTO_PROF_PHASES_EXT_WORK=1`:
`rho_p` nonzeros, PRICE's inner-loop entries visited, PRICE's
touched-column count (and how many of those were nonbasic),
chuzc1 candidates, and the nonzero counts of `alpha_q` and of the
DSE `tau` FTRAN, plus the wall time of that `tau` FTRAN alone
(a sub-part of `DSE_UPDATE`).

#### 関数 Affine1::cmp_lex

(元の位置: L678 付近)

The paper's `succ` (\S4.5): compares `(slope, base)`
lexicographically — for any `M` at least as large as some
(unneeded-to-compute) threshold, `self.value(M) > other.value(M)`
iff this returns `Greater`.

Both components use a *relative* tolerance, not exact equality: two
`Affine1` values that are mathematically equal (e.g. a row's own
deviation and the BFRT walk's accumulated flip capacity, at exactly
the point capacity should just cover it) are typically computed via
entirely different paths — one through an LU solve chain
(`solve_x_b`), the other by summing per-candidate capacities
(`width_affine`/`scale`/`add`) — so they land a few ULPs apart, not
bit-for-bit identical. An exact `total_cmp` (tried first) treated
that noise as a genuine, decisive difference: confirmed directly on
Netlib `degen2` (named for exactly this kind of degeneracy) — a
slope difference of order `1e-13` on a magnitude-`~2.8` slope made
an exactly-sufficient BFRT capacity register as `Less` than the
deviation it was supposed to exactly cover, so the walk ran off the
end of the candidate list and reported a false `Infeasible`.

#### 関数 bfrt_reached

(元の位置: L749 付近)

Whether the BFRT walk's accumulated flip capacity `cum` has caught up
to (covers) the row deviation `w_r` — i.e. whether the walk should stop
*here* rather than keep consuming candidates. Same lexicographic
(slope, then base) comparison as [`Affine1::cmp_lex`], but the base
channel's tolerance is scaled by this row's own basic-value magnitude
(`x_b_base_r`), not `cmp_lex`'s bare `1e-9`-absolute floor (its
`base_scale` floors at `1.0` regardless of the magnitudes the two
`Affine1`s actually carry). That floor is fine for most rows, but this
module's own Forrest-Tomlin drift check already tolerates `x_B` error
up to `XB_DRIFT_TOL_MAX` (`1e-4`) between refactorizations — on a row
whose basic value reaches `1e5..1e8` (large-magnitude Netlib instances,
confirmed on `greenbea`: `analysis/greenbea_20260921_030127.md`), that
ordinary refactorization noise (measured there at `3.0e-7`, five orders
of magnitude above `1e-9`) reads as a genuine, unrecoverable shortfall
and the walk runs off the end reporting a false `Infeasible` — even
though a fresh factorization shows the same row's deviation is exactly
covered. Mirrors `polish_with_true_bounds`'s own `reach_tol` (its own
docs) and `PRIMAL_FEAS_TOL`'s stated purpose (a large-magnitude
row's rounding floor scales with it; a fixed absolute bar is
simultaneously too strict on large rows and too loose on tiny ones).

#### 列挙型 MSide(S 制限の撤回)

(元の位置: L861 付近)

Which side(s) of structural column `j` are `M`-tracked (paper's Lemma
4.1, generalized to a genuinely free column tracking *both*): `Lower`
if only `lb[j] == -inf` (placing it at `Lower` means `x_j = -M`),
`Upper` if only `ub[j] == +inf` (`x_j = +M` there), `Both` if genuinely
free (`lb[j] == -inf` **and** `ub[j] == +inf` — presolve's own
documented residual case, a free variable reachable only through an
inequality row; see this module's own top-of-file docs), `None`
otherwise. Always `None` for a slack column (see this module's own docs
on why a slack is never M-flagged) — [`delta_of`] itself doesn't special-
case that; every call site building the full per-column `delta` array
forces slack entries to [`MSide::None`] directly instead (`j >= n_orig`
never reaches this function at all).

REVERTED (2026-09-20) from the paper's revised §4.2 `S`-restricted form
— every one-sided-unbounded column is flagged again, regardless of cost
sign, matching this function's pre-`S`-restriction behavior bit-for-bit.
Reason: restricting to `S` is provably minimal and matches the paper,
but empirically made the 73-problem Netlib total *worse* (7.9s -> 9.6s)
— `width_affine` stops treating a non-`S` column as BFRT-flip-eligible
once it's excluded, forcing a full pivot instead of a cheap flip for
every such column, and several degenerate instances (`pilot4`, `fit1p`,
`degen2`, `degen3`) needed measurably more of those real pivots as a
result — see `[[extended-dual-s-restriction]]` memory for the full
writeup. Restoring this exact `S`-restricted version later needs a
`cost` parameter back (gating which of `Lower`/`Upper`/`Both` a column's
own cost sign actually forces `crash` onto) — removed here since it was
already fully unused in the un-restricted form this reverted to.

#### 関数 nb_value_affine

(元の位置: L964 付近)

`None` iff `j` is nonbasic at `status` with a genuinely infinite bound
there — only possible for a slack (a `<=`/`>=` row's own, per
[`hat_lower`]/[`hat_upper`]'s own docs: every structural column tracks
both sides it needs, one-sided or genuinely free alike). Should never
happen given this module's own invariants ([`crash`] and every later
pivot only ever place a column at a side [`hat_lower`]/[`hat_upper`]
resolves to `Some`), but a
violation is a signal to give up cleanly (propagated via `?` up to
[`solve_lp_dual_extended`]'s `None` return, which `solve_lp_dual`
reports as `Status::NotSolved`) rather than the outright process
abort a `.expect()`/`.unwrap()` here would cause across the PyO3
boundary — confirmed to actually occur on two real Netlib instances
(`perold`, `pilot4`) before this was a graceful `None` instead of a
panic, so this is not merely defensive.

#### 関数 refactorize

(元の位置: L991 付近)

`B^{-1}` freshly factorized from the current `basis_pos` — no
incremental (Forrest-Tomlin) update, by design; see this module's own
docs, simplification (2).

`prev` is the factorization being replaced, when there is one: its
pivot order is reused (`sparse_lu::factorize_reusing`, this crate's
counterpart to HiGHS's `HFactor::rebuild()`) rather than searched for
again, since the basis it factorized differs from the current one only
by the columns the Forrest-Tomlin updates since then replaced. The
reuse re-checks threshold pivoting and fill at every step and falls
back to the full Markowitz search by itself when either fails, so
passing `prev` never changes *whether* a usable factorization results,
only how much work finding it costs.

#### 関数 residual_norm

(元の位置: L1044 付近)

`‖A_B x_B - rhs‖`, using the *true* basis matrix (`std.rows`, filtered
to currently-basic columns via `basis_pos`) against an already-solved
`x_b` — `super::Tableau::basis_residual_norm`'s own check, adapted to
this module's `x_b` (indexed by basis *position*, not by variable)
instead of a full per-variable `x` array. Detects Forrest-Tomlin eta-
chain drift that a rejected-update/periodic-count trigger alone can
miss: `try_update` can keep *accepting* pivots whose accumulated
numerical error nonetheless makes `lu`'s own solves quietly diverge
from the true basis matrix — confirmed as a real (not hypothetical)
cause of non-termination on Netlib `agg`/`25fv47` once this module
stopped refactorizing every iteration.

#### 関数 compute_rhs_affine

(元の位置: L1201 付近)

`B x_B(M) = base + slope*M`'s own right-hand side (Lemma 4.1's `b - N
x_N`, split into its `M`-independent and `M`-coefficient parts) — an
`O(nnz(A))` pass over every nonbasic column, the same cost
`super::Tableau::compute_rhs` pays for the classical method's own
(plain-`f64`) `x_B`. Deliberately factored out from the two solves that
used to always follow it immediately (`solve_x_b`, below): the main
loop in [`solve_lp_dual_extended`] now maintains `x_B(M)` incrementally
pivot-to-pivot (see that function's own docs) and calls this — the full
recompute — only at its own periodic drift-check/resync cadence, not
every iteration; `finish` still wants the one-shot `solve_x_b` below
exactly as before.

The returned `rhs_slope` is **empty** iff no nonbasic column sits at an
artificial `M` bound any more (`delta = 0` in Lemma 4.1's own notation)
— the paper's \S4.6 closing state. Empty rather than a length-`m` block
of zeros because that block *is* the whole slope channel's content then:
leaving it unallocated both skips the allocation (this runs on the drift
check's own every-[`XB_CHECK_INTERVAL`]-iterations cadence, not just at
resyncs) and hands every consumer — [`resolve_x_b_into`],
[`residual_norm_affine`], `solve_x_b` — a one-word test for "there is no
`M` coefficient left to compute with", which is exactly the condition
the paper says to stop computing on.

#### 関数 resolve_x_b_into

(元の位置: L1256 付近)

The two FTRANs every resync site in [`solve_lp_dual_extended`] runs on
[`compute_rhs_affine`]'s output, with the paper's own \S4.6 closing
remark ("$M$ 係数計算の打ち切り") applied to the slope channel: when
`rhs_slope` is empty (no nonbasic column at an artificial `M` bound —
Proposition `prop:no-return`'s `delta = 0`), the slope right-hand side
is identically `+0.0`, so `B^-1 rhs_slope` is identically `±0.0` and
`snap_slopes` maps every entry of it to `+0.0` — bit-for-bit what
`fill(0.0)` writes. The solve is therefore pure waste and is skipped,
replaying only its synthetic-clock ticks
([`sparse_lu::FtLu::add_zero_rhs_solve_ticks`], the same mechanism the
BFRT combined-flip slope skip already uses) so the CLOCK refactorization
trigger — and with it the entire pivot path — stays unchanged. Verified
empirically, not just argued: with the skip instrumented to run the real
solve alongside it, no resync on any Netlib instance disagreed on either
the result or the tick count.

Note this is an *exact, locally recomputed* condition, not the paper's
absorbing-boundary theorem applied as a latch: it is re-derived from the
live `nb_status` at every resync, so an `M` bound reappearing (which
`prop:no-return` says cannot happen, but which no code here has to
assume) simply turns the full solve back on.

#### 構造体 RowDevCache

(元の位置: L1481 付近)

[`row_deviation`]'s own result for every row currently in
[`InfeasibleRows`], cached at the moment that row's membership was last
(re)decided — the extended counterpart of HiGHS's `work_infeasibility`
array (`HEkkDualRHS::updatePrimal`/`updateInfeasList`), which CHUZR
reads instead of re-deriving each row's primal infeasibility from
`baseValue`/`baseLower`/`baseUpper` on every scan. Every input
`row_deviation` reads (`x_b_base[i]`, `x_b_slope[i]`, `basis[i]`,
`noise_feasible[basis[i]]`) only ever changes at a site that already
re-decides row `i`'s membership (this loop's own `InfeasibleRows::set`/
`rebuild` call sites, all of which now go through [`refresh_row`]/
[`rebuild_rows`]), so for every row in the pool the cached value is
bit-for-bit what a fresh `row_deviation` call would return. Entries for
rows *not* in the pool are stale and never read.

#### 構造体 RowBounds

(元の位置: L1505 付近)

The current basic variable's cached bounds ([`ColCache`]) and
`noise_feasible` flag, indexed by basis *row* rather than by variable —
HiGHS's own `baseLower`/`baseUpper` arrays (`HEkk::info_`), kept for the
same reason: every primal-feasibility re-check after an `x_B` update
([`refresh_row`]) walks rows in ascending order, and reading bounds
through `basis[i]` turned each of those into three random accesses into
`n_total`-sized arrays (`cache.lower`/`cache.upper`/`noise_feasible`)
instead of sequential ones. Must be updated at every `basis[i]` write
([`RowBounds::assign`]) and every `noise_feasible` write for a basic
variable ([`RowBounds::mark_noise`]); [`RowBounds::deviation`] is then
bit-for-bit [`row_deviation`] (checked under `debug_assertions`).
`(lower, upper)` as plain `f64` for [`deviation_flat`]: the bound's
value when it is a real finite bound (`M`-free, slope `0`), and
`∓inf` when it is absent or an artificial `∓M` side. A `noise` row
is stored as `(-inf, +inf)`: [`deviation_flat`] then returns `None`
for it exactly as its `noise` early-out does, so the flat path reads
one 16-byte pair per row and no `noise` flag (S10).

#### 関数 row_deviation_plain

(元の位置: L1657 付近)

Plain-`f64` counterpart of [`row_deviation`]/[`compute_rhs_affine`]/
[`width_affine`], for [`polish_with_true_bounds`] — once cleanup has run,
no nonbasic column is ever `M`-flagged anymore, so this phase operates
directly on `std.lb`/`std.ub` with a single channel throughout, exactly
like `super::solve_lp_dual_on`'s own `row_infeasible`/`chuzr_scan`/
`compute_rhs`. Kept as free functions taking `basis`/`x_b` directly
(matching this module's own convention above) rather than routed through
`super::Tableau`, since `polish_with_true_bounds` — like the rest of this
module — never constructs one.

Returns `(d_dir, magnitude)`: `d_dir == 1` for a deviation *below* `lb`
(row wants to increase), `-1` for *above* `ub`. The tolerance is scaled
by the row's own computed value (`PRIMAL_FEAS_TOL * xi.abs().max(1.0)`),
not a bare `PRIMAL_FEAS_TOL`, matching this function's own long-standing
convention (a flat tolerance is simultaneously too strict on large-
magnitude rows and too loose on tiny ones — `PRIMAL_FEAS_TOL`'s own docs).

#### 関数 fresh_d_into

(元の位置: L1755 付近)

`d = c - A^T B^{-T} c_B` recomputed from scratch against the current
factorization — the extended counterpart of `super::fresh_d` (basic
columns get `0`). Called once at the start and after every
refactorization, exactly like the classical loop: the incremental
`d[j] -= theta_d * a_p[j]` update propagates any error linearly through
every later pivot (`e' = e - (e_q / alpha_q) * a_p`), and measured on
Netlib `25fv47` the maintained `d` had drifted by up to `2.4e2` from the
true reduced costs before this resync existed — with up to 543 columns
dual-infeasible under the true values while the maintained `d` reported
none — so chuzc was ranking entering columns on stale numbers.

#### 関数 crash

(元の位置: L1823 付近)

Sign-of-cost dual-feasible crash (Proposition 4.3): unlike
[`super::Tableau::crash_dual_feasible`], this never needs both of a
column's bounds to be finite — [`hat_lower`]/[`hat_upper`] are total
(module-docs) precisely because every structural column has at least
one finite side and this module represents the other symbolically.

Takes `cost` as a parameter (the *perturbed* cost, `super::perturb_costs`'
own output) rather than reading `std.c` directly — matching
`super::Tableau::crash_dual_feasible`'s own convention exactly:
perturbation is built to never flip which side of dual feasibility a
sign-based placement lands on, so this is the same placement either
way, but using the same cost vector the incremental reduced-cost
maintenance (`d`, initialized to this same `cost.clone()`) is built on
keeps the two consistent by construction rather than by coincidence.

A zero-cost genuinely free column (`lb == -inf` **and** `ub == +inf`)
goes to `Zero` (value `0`) instead — the paper's `eq:init-status` third
case: `Lower`/`Upper` would both put it at `-M`/`+M`, while `Zero` is
dual feasible (`d_j = c_j = 0` at the all-slack basis) with no `M`
dependence at all. `perturb_costs` leaves free columns unperturbed, so
`cost[j]` here is the true cost. The paper's other zero-cost tie-break
(a column with only `lb == -inf` goes to `Upper`) already falls out of
`perturb_costs`, which nudges such a column's cost negative.

#### 関数 refine_zero_cost_placement(実験的・効果なし)

(元の位置: L1861 付近)

EXPERIMENTAL crash refinement: a nonbasic column with *exactly* zero
true cost and both bounds genuinely finite (`boxed`) has reduced cost
exactly `0` at the all-slack basis (`y = 0` there, so `d[j] = c[j]`)
regardless of which bound [`crash`] parks it at — dual feasibility
never prefers `Lower` over `Upper` for such a column, so [`crash`]'s
own tie-break (`cost[j] >= -TOL`, which `perturb_costs` always nudges
positive for a zero-cost boxed column, `perturb_costs`'s own docs)
picks `Lower` unconditionally with no primal-feasibility rationale at
all — pure coincidence of the tie-break's direction, not a considered
choice. This instead sweeps those columns once, in column-index
order, and places each one at whichever side leaves less violation
(summed over the rows it touches) on the *plain* row residual
(`b` minus every nonbasic column's contribution so far) — cheap
(`O(nnz)` over just the flexible columns' own entries) since the
all-slack basis makes `x_B[i] = residual[i]` directly, no LU solve
needed yet. A column touching zero rows costs nothing either way and
is left at `Lower` (its `viol_lo`/`viol_hi` both `0`, so the
`>=`-based tie-break in the call site keeps the original placement,
matching `crash`'s own convention).

A flipped column's own entry in `active_cost` (the `perturb_costs`
output `crash` itself was built from) is negated in lockstep so the
incrementally-maintained reduced cost `d` this loop seeds from stays
consistent with the new placement (`Upper` needs `d[j] <= 0`; the
perturbation for a zero-cost boxed column is always the small
positive `xpert` `crash`'s own doc comment names, so negating it is
exactly the mirror-image nudge `perturb_costs` would have produced
had its own `pc[j] >= 0.0` branch gone the other way) — otherwise
every downstream reduced-cost-sign assumption (chuzc1's `hat_alpha`
sign convention, the stall/anti-cycling check) would see a column
sitting at `Upper` with a positive `d[j]`, a genuine dual-feasibility
violation this function must never introduce.

**Confirmed not to help (73-problem Netlib sweep, `netlib-benchmark-workflow`'s
own methodology)** — gated behind `ENOMOTO_CRASH_ZERO_COST_PLACEMENT`
(default: **off**) rather than removed outright, as a documented
negative result. Reducing the *count* of primal-infeasible rows
immediately after crash is not the same objective as reducing the
dual simplex's own total iteration count: which *specific* rows are
infeasible, and by how much, drives the whole subsequent pivot
sequence (DSE/Devex weighting, BFRT batching, tie-breaking), and a
locally-greedy placement can steer that sequence somewhere worse even
while genuinely lowering the row-violation count it was greedy over.
Measured directly: `greenbea` 7564->8705 iterations, `greenbeb`
10528->13038, `maros` 1435->1660, `nesm` 1383->1447 (all *worse*, not
better), and `perold` collapsed into a pathological pivot sequence —
0.32s at baseline to over 54s (still not done) with this enabled, the
same "discard-and-retry" failure shape `ENOMOTO_SCORE2_ADAPTIVE_MAX_TOL`'s
own docs name on `pilot4`. Left wired up only so a future, smarter
version of this idea (e.g. weighting the greedy choice by how it
affects the *specific* rows DSE/BFRT will actually pivot on next,
rather than a flat violation-count sum) has a tested starting point
to build from, not because this version is a candidate default.

#### 関数 trial_row_ratio

(元の位置: L2034 付近)

Trial BTRAN + PRICE + (BFRT-free) ratio test for a candidate leaving row
`row`, without committing any basis/nonbasic-status change — the
"greatest improvement" chuzr escalation's own building block (see that
mechanism's own docs, next to `stall_count`'s declaration). Returns the
smallest `hat_c_j / |hat_alpha_j|` ratio over row `row`'s own Eligible
set (`None` iff Eligible is empty there, mirroring the main loop's own
`Eligible = empty` case — such a row can never actually be pivoted on).
Deliberately skips the full BFRT capacity walk the real pivot commit
does: this ratio alone already lets the caller estimate
`dev_i.scale(ratio)` as this row's real (single-pivot) objective gain,
which is what picks *which* row to commit to — the chosen row's own
commit, further down in the main loop, redoes this same PRICE step
(unavoidably — this function's own scratch buffers are cleared before
returning) and always uses the *full* BFRT walk, so no result computed
here is ever reused for the actual pivot.

`lu_scratch`/`rho`/`a_p`/`touched`/`touched_cols` are the caller's own
reusable scratch buffers (the same ones the main loop's real PRICE step
uses) — guaranteed all-zero/empty on entry and restored to that state
before this function returns, so interleaving trial calls for several
candidate rows with each other, and with the main loop's own later use
of the same buffers for the row it actually commits to, is safe.

#### 構造体 ColCache

(元の位置: L2139 付近)

Per-column cache of [`hat_lower`]/[`hat_upper`]/[`width_affine`], built
once before [`solve_lp_dual_extended`]'s main loop starts and read for
the rest of that call (`finish`/`polish_with_true_bounds`'s own tail
included). All three depend only on `std.lb[j]`/`std.ub[j]` and `n_orig`,
none of which ever changes once this module's `std` is built —
critically, `nb_status[j]` (which *does* change every pivot) plays no
part in any of the three, so nothing here ever needs invalidating
mid-solve. Exists because [`row_deviation`] and the BFRT candidate walk
both re-derive these same `Affine1`s (and re-index `std.lb`/`std.ub`) on
every row/candidate they visit — real cost in the chuzr/chuzc hot paths
at scale, for a value that was already fully determined before the loop
even started.

#### 本体: スラック列のコストを摂動しない理由

(元の位置: L2223 付近)

Cost perturbation (`super::perturb_costs`), reused directly rather
than reimplemented — the same anti-degeneracy mechanism
`polish_with_true_bounds` already relies on, now applied to this
phase's own reduced-cost maintenance too (`d`, below) and its own
crash (`crash` takes this same vector, not `std.c`, for exactly the
reason its own docs give).
Slack columns keep their exact (zero) cost: `perturb_costs` nudges
every one-sided column, slacks included, which makes `y = B^-T c_B`
nonzero even at the all-slack basis — so the true reduced cost of a
structural column then differs from `active_cost[j]`, and [`crash`]
(which places by the sign of `active_cost`) starts dual-*infeasible*
(70 columns on Netlib `perold`). HiGHS perturbs logicals only at a
`1e-12` scale for the same reason. With slacks unperturbed, `y = 0`
at the start and the crash is dual feasible by construction.

#### 本体: delta と cache_orig

(元の位置: L2242 付近)

`delta[j]` (see [`delta_of`]'s own docs — currently the reverted,
un-`S`-restricted form: every one-sided-unbounded or genuinely free
structural column is flagged, regardless of `active_cost`'s sign).
`cache_orig` holds the true `M`-affine bounds (`hat_l`, `hat_u`) —
what `finish`'s cleanup and the `m == 0` shortcut need. The main loop
itself runs on `cache`, the bounds of whichever problem the current
stage solves ([`Phase`]'s own docs): the slope problem first, then the
intercept problem, swapped at the stage A -> B handoff.

#### 本体: 段階 A の省略(S15)

(元の位置: L2285 付近)

Stage A is empty when crash parks no nonbasic column on an `M` side
(`S = empty`, eq:init-status): then `x_N^1 = 0`, so the all-slack
basis has `x^1 = 0`, which is already optimal for the slope problem
(its objective `c^T x^1 = 0` and every slope deviation is `0`). Start
directly in stage B on the unmodified bounds instead of entering
stage A only to hand off on its first iteration.
(S15: `cache` is built once, here, for whichever stage the solve
actually starts in — previously the slope problem was always built
first and thrown away when stage A turned out empty.)

#### 本体: d の増分維持と fresh_d_buf

(元の位置: L2326 付近)

Reduced costs (`d`), maintained incrementally (Huangfu & Hall
§2.2.3's update-dual, `super::solve_lp_dual_on`'s own `d`) instead
of a fresh BTRAN(`c_B`) every iteration — sound here because a
column's *cost* never depends on `M` (only its *bounds* do), so `d`
is a plain `f64` array exactly like the classical method's, `M`
never entering into it at all. Correct at the all-slack start for
the same reason the classical crash's `d` is: `y = 0` there (every
slack's cost is `0`), so `d[j] = active_cost[j] - 0`.
Scratch for the `d`-drift check ([`D_DRIFT_TOL`]'s own docs) — a
fresh `d` recomputed here is thrown away once compared against the
incrementally-maintained one; the real, kept recomputation on an
actual trigger still goes through `fresh_d_into(..., &mut d)`
directly, unchanged.

#### 本体: 作業バッファ群

(元の位置: L2344 付近)

Buffer reuse: every one of these is sized once, before the loop,
and reused every iteration (`super::solve_lp_dual_on`'s own
convention — see that function's own docs on why a fresh `Vec` of
`O(m)`/`O(n_total))` size every iteration costs real time at scale).
Scratch for [`residual_norm_affine`]'s own combined drift-check pass.
Ascending nonzero-row list of `rho` for the sparse PRICE (S8), and the
previous iteration's priced-row count that predicts `rho`'s density.
Ascending nonzero-row list of `alpha_full` (plus the BFRT flip
result) for the sparse `x_B` update (see its use site).
Scratch for the DSE `tau` half of the fused entering-column/`tau`
FTRAN ([`sparse_lu::FtLu::solve_into_pair_capture`]); `lu_scratch`
serves the entering-column half, as it does for the plain dense solve.
Nonzero steps of this iteration's `rho` (recorded by its BTRAN) so the
fused `tau` FTRAN's `L` stage can take the Gilbert-Peierls path — see
[`sparse_lu::StepCapture`]. Bit-identical to the dense `L` stage.
Dedicated zero-kept scratch + touched-position lists for the pivotal-row
BTRAN — see [`sparse_lu::UnitBtranWork`]. `e_tilde_buf` must not be
written by anything else in this loop (it is not).
`ENOMOTO_FUSED_DSE_FTRAN=0` restores the two separate solves (A/B
only — the fused form is bit-identical, see its own docs).
BFRT combined-flip FTRAN (dense branch) folded into the same fused
traversal as a third vector ([`sparse_lu::FtLu::solve_into_triple_capture`]);
`ENOMOTO_FUSED_BFRT_FTRAN=0` restores the separate solve (A/B only —
bit-identical). `combined_scratch` is that third vector's scratch.
Apply the BFRT combined-flip result to `x_B(M)` inside the entering
column's own `x_B` update loop (one pass, one `refresh_row` per row)
instead of a separate `0..m` pass. `ENOMOTO_MERGE_FLIP_XB=0` restores
the separate pass (A/B only). Per-row arithmetic is unchanged; only the
order of `InfeasibleRows` membership changes can differ.
Dedicated `try_update_precomputed` capture buffers — see
`super::solve_lp_dual_on`'s own identical pair (`a_tilde_buf`/
`e_tilde_buf`) for the full reasoning: `e_tilde_buf` is filled as a
side effect of this iteration's `rho` BTRAN just below, `a_tilde_buf`
as a side effect of this same iteration's entering-column FTRAN
further down, both replacing what `try_update` used to recompute
from scratch. Kept separate from every other buffer here for the
same reason: nothing else may write through them between capture and
the `try_update_precomputed` call.
chuzc1's heap storage and the non-`bland` walk's popped prefix,
kept across iterations (this loop's preallocate-once convention)
instead of a fresh `BinaryHeap`/`Vec` allocation every pivot.
chuzc1's branch-free write-then-keep buffer (see that step's docs).

#### 本体: PRICE を非基底列だけにする分割(price_nonbasic_only)

(元の位置: L2415 付近)

**Path-changing, default on** (`ENOMOTO_PRICE_NONBASIC_ONLY=0`
restores the old every-non-fixed-column PRICE; NETLIB93 A/B against
that: -5.3% total, no problem >10% slower): HiGHS's own row-wise
PRICE matrix is *partitioned* (`HighsSparseMatrix::createRowwisePartitioned`/`update`, `p_end_`):
each row's nonbasic entries sit in `[start, p_end)`, its basic ones
after, swapped across the boundary on every basis change, so PRICE
never visits a basic column at all. This loop's PRICE used to
include basic columns deliberately (see PRICE's own comment below:
the leaving column needs its `d` update) — measured at 35-58% of all
PRICE entries on the heavy Netlib instances (`dfl001` 41%, `pilot87`
39%, `maros-r7` 58%). With the partition, the leaving column's `d` is
instead set directly the way HiGHS's `HEkkDual::updateDual` does
(`workDual[variable_in] = 0; workDual[variable_out] = -theta_dual`),
exact in infinite precision but no longer bit-identical: basic
columns stop accumulating the rounding noise their `a_p ~ 0` entries
used to feed into `d`, so the pivot path can drift.
`price_nb_end[i]` is row `i`'s partition boundary; with the flag off
it is simply the row end (every non-fixed column priced, as before).
S12: position index for the partition swaps below (HiGHS keeps no such
index and pays `O(row length)` per swapped entry, as this loop used
to). `cm_off[j]` is column `j`'s offset into `std.cols`' entry order,
`cm_pos[cm_off[j] + k]` the PRICE position of `std.cols.col(j)[k]`
(`u32::MAX` for a fixed column, never in the PRICE matrix), and
`price_cm[p]` the inverse (`std.cols` entry index of PRICE entry `p`).
Every swap keeps both in step, so the swapped positions — and hence
`price_col`/`price_val` — are exactly the ones the linear `position`
search found (one entry per (row, column) pair).

#### 本体: PRICE 専用の行優先コピー(S15)

(元の位置: L2446 付近)

PRICE's own row-major copy of `A`, built once: `std.rows` minus
every fixed column (`lb == ub`, which PRICE skips anyway), in
struct-of-arrays form with `u32` column indices. Each row keeps
`std.rows.row(i)`'s own column order (within each partition part),
so the accumulation into `a_p` (and hence every `a_p[j]` bit) is
unchanged — what it saves is the two random `std.lb[j]`/`std.ub[j]`
loads and the branch per visited entry, plus 4 bytes of index per
entry (12 vs 16 bytes). With `price_nonbasic_only` each row is
written already partitioned (nonbasic entries, then basic ones, each
in row order — S15: formerly a second pass through a temporary).

#### 本体: FTRAN 結果密度の移動平均(§2.7)

(元の位置: L2528 付近)

Per-call-site FTRAN **result**-density running averages, feeding the
dense/sparse dispatch below alongside each solve's own input
nonzero count (`sparse_lu::FtranDensity`'s own docs, and
`docs/lu_comparison_enomoto_vs_highs.md` §2.7 — the gap this closes:
an rhs that is sparse on input says nothing about how far `L`'s own
reach fans out, and that gap widens with `m`). The entering column's
FTRAN and the BFRT combined-flip FTRAN keep separate histories
because their right-hand sides (one constraint column vs. a sum over
every column flipped this iteration) fill in to genuinely different
densities. Declared out here with the buffers they parallel, so the
history survives every refactorization this loop does: it is a
property of the solve, not of any one `FtLu` (HiGHS keeps the same
averages in `HEkk`, likewise across INVERTs).
C5: result density of the fused DSE `tau` FTRAN, gating its
hyper-sparse `U` stage (`ENOMOTO_FTRAN_U_HYPER_TAU`).

#### 本体: noise_feasible

(元の位置: L2580 付近)

`super::solve_lp_dual_on`'s own `noise_feasible`, ported: a row
whose own infeasibility, at the Eligible=empty juncture below, is
proven to be within this problem's own rounding noise (scaled by
that row's own RHS magnitude, not a bare absolute constant — see
that site's own docs, and `PRIMAL_FEAS_TOL`'s own doc comment's
`agg` example: an infeasibility of `1.4e-7` on a row whose own
`rhs ~ 3.4e6` is noise, not a violated constraint) is marked here
and skipped by every later `chuzr` scan instead of being reselected
(and re-failing chuzc1 identically) every subsequent iteration.
Indexed by *variable* id (`basis[i]`), matching that classical
mechanism's own convention, since the row index `i` a variable
currently occupies can change across pivots but this fact about
the variable itself does not.

#### 本体: 最初のピボットから厳密 DSE を使う理由

(元の位置: L2618 付近)

Leaving-row weighting (paper \S4.5): `super::DseState`, reused
directly — its weights are pure, `M`-independent tableau-row
quantities (see [`Score2`]'s own docs); only the *score* they feed
into (`Score2`, generalizing plain `delta^2/w` to a degree-2
polynomial in `M`) is specific to this module.
Exact DSE from the very first pivot (a Devex-then-escalate scheme was
tried and measured slower). The all-slack `B0` is a signed identity,
so `DseState::new`'s unit weights are exact here. The earlier
"DSE from the start is a gamble" finding (`bnl1`/`perold` ~190x
slower) was not a pricing effect at all: both blow-ups were the
`update_verify` refactor-and-retry loop below firing on a freshly
factorized basis (see that check's own comment); with that fixed,
a 73-problem Netlib sweep put DSE-from-start at 8.7s total against
10.7s for Devex-start (fit1p 1.95s -> 0.49s, wood1p 0.31s -> 0.16s,
cycle 0.42s -> 0.13s), with no problem regressing by more than the
run-to-run noise except `maros` (0.15s -> 0.24s).

#### 本体: 「最大改善」chuzr エスカレーション(実験的)

(元の位置: L2636 付近)

EXPERIMENTAL "greatest improvement" chuzr escalation: once `stall_count`
(already-existing objective-progress stall signal, see its own
increment site below) crosses this threshold — well before `bland_mode`
would latch on at `stall_limit` — row selection stops trusting DSE's
cheap geometric proxy (`Score2`, \S4.5) and instead directly estimates
the *actual* dual objective gain of pivoting on each of the top
`GREATEST_IMPROVEMENT_TOP_K` DSE-ranked candidate rows (a real trial
BTRAN+PRICE+ratio-test per candidate, [`trial_row_ratio`]'s own docs),
picking whichever row's estimated gain is largest instead of whichever
has the largest DSE score. The motivation is exactly DSE's own known
gap: `Delta_i^2/gamma_i` approximates the objective gain achievable by
*some* pivot on row `i`, without the true reduced costs `d[j]` (only
the tableau geometry) ever entering the estimate — usually a good
enough proxy, but not identical, and the gap is largest on exactly the
kind of degenerate instance that stalls DSE in the first place.
Deliberately gated behind a stall signal rather than replacing DSE
outright: the per-candidate trial pricing costs roughly as much as
this iteration's *own* real PRICE step, times `GREATEST_IMPROVEMENT_TOP_K`,
so paying it every iteration on a healthy (non-stalling) solve would
only add cost for no benefit DSE wasn't already providing.

#### 本体: 実行不能行数プラトー検出の上限

(元の位置: L2664 付近)

See the infeasible-row-count plateau check's own docs (this loop's
body, next to `stall_count`'s own increment) — a much larger
threshold than `stall_limit` deliberately, to stay clear of a
healthy-but-slow solve's own normal infeasible-count fluctuation.
... but capped so the trigger can actually fire inside this loop's
own `MAX_ITERS` budget. `4 * stall_limit` alone is `20 * m`, which
for any `m > 1000` exceeds `MAX_ITERS` outright — on those problems
the plateau detector could never fire at all, however static the
infeasible set got, and the solve just spent its whole budget
before falling back (Netlib `greenbea`, `m = 2056`: limit 41,120
against a 20,000-iteration budget, with the infeasible count sitting
at a constant 302 for the last ~12,000 of them). A safety net sized
above the budget it is meant to protect is not a safety net.
Smallest infeasible-row count seen so far, *not* the previous
iteration's — see the plateau check's own docs in the loop body.

#### 本体: ドリフト許容誤差関連の状態

(元の位置: L2682 付近)

Override for A/B testing [`XB_DRIFT_TOL`] itself (the escalation
ladder's own starting point) — see that constant's own docs for the
four prior single-knob attempts this per-solve escalation replaced.
Escalation state for [`XB_DRIFT_TOL`]'s own per-solve ladder — counts
drift-triggered refactorizations *in this solve only* (reset to `0`
for every call, unlike a module-level constant); see that constant's
own docs for why counting this directly, rather than deriving a bound
from any static per-problem property, is what finally separates
"genuinely drift-heavy solve" from "fragile to any loosening at all".
Residual measured at the first drift check after a refactorization
(the factorization's own noise floor) — see the drift check below.
S2 (`ENOMOTO_XB_DRIFT_SAMPLE`, default off): rotating row-subsample
pre-check of the drift residual — see [`sampled_residual_affine`].
Fresh-residual floor (`ENOMOTO_XB_DRIFT_FRESH_FLOOR`, default off):
the residual measured right after each refactorization's resync;
when that fresh value is itself already close to the drift
tolerance (refactorizing cannot bring it lower), `factor * fresh`
becomes a floor on the tolerance until the next refactorization.
§2.4's own per-solve ladder, counted separately from
`drift_trigger_count` because it answers a different question: that
one counts only the `x_B(M)` residual trigger (whose *tolerance* it
loosens), this one counts every numerically-caused refactorization
(see [`PIVOT_ESCALATION_STEP`]) and tightens the *factorization*
instead. `0` disables the escalation entirely, which is how the A/B
behind it is produced without a rebuild.

#### 本体: d のドリフト検査の粗い周期

(元の位置: L2734 付近)

Separate, coarser cadence for the `d`-drift check below, mirroring
`RESIDUAL_CHECK_MULTIPLIER`'s own rationale for the classical
path's `since_residual_check`: this check's residual is dominated by
fixed columns (`lb == ub`) that `d` is never updated for in the first
place (PRICE skips them), so once those are excluded from the
residual (see the loop below) genuine drift stays many orders of
magnitude below `D_DRIFT_TOL` — measured on the full Netlib suite, it
fires on only one problem, and even there it's the same fixed-column
artifact, not real drift — so paying its `O(n_total)` BTRAN-based
`fresh_d_into` every `XB_CHECK_INTERVAL` iterations buys nothing.

#### 本体: 診断フラグの読み込み

(元の位置: L2745 付近)

`super::update_verify`'s own env-var escape hatch, hoisted outside
the loop for the same reason `super::solve_lp_dual_on` hoists its
own copy: a single `bool` branch per pivot, not an `env::var` call.
Hoisted for the same reason: `ENOMOTO_DEBUG_D_DRIFT_EXT` used to be
looked up with `std::env::var` (environment lock + linear scan +
`String` allocation) on *every* pivot just to guard a debug print.
`ENOMOTO_PROF_PHASES_EXT` — this module's own counterpart to
`simplex::solve_lp_dual`'s `ENOMOTO_PROF_PHASES` (see [`prof_phases`]'s
own docs). Hoisted here for the same reason: a single `bool` branch
per phase per iteration, not an `env::var` call. Only covers this
function's own main loop, not `polish_with_true_bounds`'s separate
(and typically far shorter) cleanup loop.
`ENOMOTO_PROF_PHASES_EXT_WORK=1` (on top of `ENOMOTO_PROF_PHASES_EXT`)
adds the `work/iter` volume counters (`rho_p`/`alpha`/`tau` nonzeros,
PRICE entries, touched columns, chuzc1 candidates). Separate because
gathering them costs `O(m + PRICE entries)` per iteration outside
every phase timer — enough to distort the report's own wall total.

#### 本体: delta0 診断・Devex 切り替え(不採用)・DSE 再計算(既定オフ)

(元の位置: L2770 付近)

Diagnostic only (`ENOMOTO_DEBUG_EXT_DELTA0`): the paper's own
remark (\S4.5's absorbing-boundary result, `prop:no-return`) says
that once every M-flagged structural column is off its `M` side —
basic, or nonbasic at its genuinely finite side — it never returns,
and from that iteration on this loop's own decisions coincide
exactly with the classical bounded method's. `m_flagged_cols` is
fixed for the whole solve (`delta` never changes); a column counts
as "still on the M side" iff it's nonbasic (`nb_status[j].is_some()`)
at the side whose `ColCache` value has nonzero slope — see
`hat_lower`/`hat_upper`'s own docs for why the finite side is always
slope `0`. Answers "how many of this loop's own iterations run
*after* delta=0, where the paper says nothing more distinguishes
this phase from classical dual simplex" — a question the loop
itself never otherwise answers, since reaching delta=0 mid-loop
isn't a branch this code currently acts on (see `finish`'s own docs
on `cleanup_pivots`/`polish_with_true_bounds` firing only when
delta=0 is reached by loop *exit*, not mid-loop).

**Tried and reverted: switching `weights` from exact `Dse` to cheap
`Devex` right at this point** — at delta=0 the current basis is
dual-feasible for the *true* problem with every nonbasic column at a
genuinely finite bound, precisely the state `solve_lp_dual_on` itself
starts every classical solve from in cheap Devex mode (see
`DevexState`'s own docs), so it looked like a legitimate way to stop
paying DSE's extra per-pivot FTRAN (`tau`) for whatever remains of
the solve. Implemented in full, including porting `solve_lp_dual_on`'s
own two escalation-back-to-Dse triggers (ill-conditioned single pivot,
rolling stagnation window) as a safety net. First attempt (seeding
Devex's weights from the live, exact `DseState.w` at the switch point
— reasoned to be strictly *more* accurate than Devex's own trivial
`1.0` start) produced a real, reproducible false `Infeasible` on
Netlib `pilot4` — root-caused to `DevexState::update_after_pivot`'s
pivot-row line hard-flooring at `1.0`, a floor calibrated for
`DevexState::new`'s own "every row starts at exactly `1.0`"
convention and not for raw DSE-scale values (see that constructor's
own docs for the full mechanism). Fixed by seeding fresh at `1.0`
instead (correctness restored, confirmed via the full 73-problem
sweep) — but even fixed, this was a clear net *regression*: Netlib
`fit1p`'s own main-loop iteration count alone rose from `4412`
(exact Dse throughout) to `17270` after switching to fresh Devex at
its own delta=0 point (reached at iteration `1176`), and the full
73-problem total rose from ~7.6s to ~10.4s. The reason `solve_lp_dual_on`
benefits from starting Devex cheap is specifically that it starts at
the *trivial* all-slack basis, where a fresh `1.0` approximation
costs nothing to be reasonably accurate; restarting Devex from
scratch at a basis already hundreds or thousands of pivots deep
(typical for a solve that takes this long to reach delta=0 at all)
discards far more exact geometric information (that `Dse` was
already maintaining for free via incremental updates) than the saved
FTRAN was ever going to be worth. Reverted outright rather than left
behind an env-var flag — unlike this module's other reverted
experiments, no configuration of this idea (fresh-seeded or
DSE-seeded) showed any redeeming case worth preserving a toggle for.
Always on since **validated** (`degen3` DSE-drift follow-up, full
73-problem Netlib sweep, two repeats) — `ENOMOTO_DSE_REFRESH_ON_REFACTOR=0`
to disable for A/B comparison. `DseState`'s incremental
`update_after_pivot` is exact only in infinite precision — measured
directly on `degen3` (`ENOMOTO_PROF_PHASES_EXT`'s own `dse_rel_err`
line, still wired up) drifting to >=100% relative error from the
true `||B^-T e_r||^2` on over a quarter of iterations, with only 11%
staying within 1%, and this module's own refactor cadence
(`REFACTOR_COUNT`, typically single digits per solve) never
refreshed the weights the way it already refreshes `x_B`/`d` — a
`refactorize()` already pays for a fresh `lu`, so recomputing exact
weights from it (`DseState::from_basis`, the same `O(m)`-BTRAN cost
as the `fresh_d` resync already done at the same point) is close to
free relative to the refactor itself.

**Measured**: `degen3` alone 7,915 -> 2,626 main-loop iterations
(2.79s -> 0.88s), refactor count 13 -> 4 (better-conditioned pivots
from more accurate weights need fewer drift-triggered refactors too
— not just fewer iterations from better row choices). Full
73-problem sweep: 8.91s -> 5.68s and 5.34s (two repeats, both well
clear of baseline noise), ratio-to-HiGHS 4.10x -> ~2.8x. No status
changes on any problem; the only objective mismatch either run
produces is the pre-existing `cycle` ~3e-4 relative gap
(`netlib-benchmark-workflow`'s own note, unrelated to this change).
Worst single-problem regression: `wood1p` +0.016s. Unlike the
`polish_with_true_bounds` "Exact DSE was tried here" note (a
*different* placement — adding DSE weighting to a phase that had
none — found a net regression elsewhere): this only refreshes
weights an *already-DSE-weighted* loop maintains, at points where a
refactor is happening anyway, so it carries none of that placement's
extra per-pivot FTRAN cost.

**Re-evaluated and defaulted off**: the drift this refresh was
compensating for came from `DseState::update_after_pivot`'s old
`wp_old` self-amplification bug, fixed separately since the
measurement above was taken (see that function's own `wp_old =
||rho_p||^2` docs). With that fixed, `degen3`'s `dse_rel_err`
diagnostic now reports <1% relative error on 100% of iterations
with no refresh at all — the >=100%-drifting case this refresh
exists for no longer occurs, so on the current codebase it is pure
cost: profiling `degen3` (`ENOMOTO_PROF_PHASES_EXT`) attributes 12%
of wall time to `DseState::from_basis` at each refactor (1,412
BTRANs/event on this problem), on an identical 2,163-iteration
pivot path and objective with or without it. Full 77-problem Netlib
sweep with the refresh off: -10.8% total wall time, no status or
objective changes. `ENOMOTO_DSE_REFRESH_ON_REFACTOR=1` re-enables it
for A/B comparison if a future drift regression reappears.

#### 本体: Score2 の適応的許容誤差(実験的)

(元の位置: L2889 付近)

EXPERIMENTAL (`ENOMOTO_SCORE2_ADAPTIVE_MAX_TOL`, unset = `1e-9` =
identical to the fixed-tolerance baseline): a column flagged
M (`delta[j] != 0`) only ever leaves its `M` side by being chosen as
the *entering* column `q` — never by a BFRT flip (candidates with
`s_j = 1` are provably excluded from the flip set, `prop:no-return`'s
own proof, part (ii)) — so `resolved_m`/`remaining_m_side` need only
watch `q`, not rescan every nonbasic column every iteration the way
`ENOMOTO_DEBUG_EXT_DELTA0`'s own diagnostic does. `remaining_m_side`
reaching `0` is exactly this iteration's delta=0 (see that
diagnostic's own docs for what that means). The *ratio* still
remaining drives `Score2::cmp_lex`'s tie tolerance for the leading
(`c2`, slope-driven) term: loose while many M-flagged columns are
still unresolved (so a row's *true* infeasibility can influence
which row gets fixed next, not just how many M-flagged columns feed
it), tightening back to the exact `1e-9` as `remaining_m_side` hits
`0` — i.e. by the time delta=0 actually arrives, this is bit-for-bit
the original fixed-tolerance comparison, so nothing about the
provably-classical post-delta=0 phase changes.

**Measured, not just theorized (73-problem sweep, `netlib_benchmark_workflow`'s
own methodology)**: unlike a *flat* loosened `c2` tolerance (which
regressed the full-set total outright), this adaptive version can
genuinely cut iterations on more than one pathological instance at
once — at `1e-2`, `fit1p` 4412->3997, `degen3` 7914->7638, `25fv47`
7957->6500 all improved simultaneously (a flat tolerance never
achieved that — always traded one of these off against another).

`1e-2` also used to make `pilot4` return a **wrong** `Infeasible`
(HiGHS: optimal, obj=-2581.14) — since root-caused and fixed at the
pivot-*commit* level (`pivot_grossly_inconsistent`'s own docs, an
`updateVerify` gap letting an effectively-zero-pivot commit right
after a refactor), `pilot4` no longer returns a wrong answer at any
tolerance. It does, however, still cost tens of seconds at `1e-2`:
once that fix correctly discards the pathological (`q=9`, `r=144`)
candidate, nothing stops chuzr/chuzc1 from reselecting the exact
same pair next iteration (its PRICE-computed `a_p[9]` is
recomputed fresh from the same basis and rounds to the same
spurious ~3e-9 every time) — a discard-and-retry loop that only
terminates via `MAX_ITERS`, not via any actual escape.

`stall_shrink` below exists to break exactly that loop: it tracks
how many iterations have passed since an M-flagged column last left
its `M` side (`iters_since_m_progress`) and multiplies the fraction-
based tolerance above by a factor that decays from `1.0` toward `0`
the longer that stretch runs — i.e. a stall in M-side progress pulls
`score2_c2_tol` back toward the exact, proven-safe `1e-9` regardless
of how many M-flagged columns nominally remain, since a
pathologically-repeating candidate is exactly the kind of "no real
progress" this loop can otherwise never detect on its own (unlike
`stall_count`/`bland_mode` below, which watches *objective*
progress, not M-side progress specifically — the two can diverge,
as `pilot4` demonstrates: plenty of ordinary, non-M pivots keep
firing while the *same* M-flagged row goes nowhere).

**Validated (73-problem sweep, three repeats each)**: at
`ENOMOTO_SCORE2_ADAPTIVE_MAX_TOL=1e-2` with the default
`ENOMOTO_SCORE2_STALL_HALFLIFE=50`, `pilot4` collapsed from the
~34s `MAX_ITERS` exhaustion described above back down to 803
iterations / 0.09s — *and* every one of the 73 problems stayed
correct (only the pre-existing `cycle` objective mismatch, same as
the fixed-tolerance baseline). The full-set total landed at
7.76-7.91s across three runs versus a same-binary baseline (Score2
disabled) of 7.52-7.72s — a small, roughly 3% aggregate regression,
inside this machine's own noise band but consistently on the wrong
side of it, so still not a demonstrated net win.

The mechanism is also more parameter-sensitive than it looks:
`ENOMOTO_SCORE2_STALL_HALFLIFE=20` (a *shorter*, seemingly-safer
half-life — shrinking toward `1e-9` faster) reintroduced `pilot4`'s
~34s `MAX_ITERS` exhaustion instead of fixing it, and `10` made it
worse still (73-set total 41-54s). `iters_since_m_progress` resets
on *any* M-flagged column resolving, not specifically the one stuck
in a repeating candidate — with a short half-life, some *other*
M-flagged column resolving elsewhere in the problem can hand the
stuck row a fresh grace period before its own tolerance ever
shrinks enough to change chuzr's row selection away from it, so a
shorter half-life can paradoxically make the escape *less* reliable,
not more. `50` is the only value swept that reliably escaped it.

Left wired up (default: exactly the original fixed `1e-9`, zero
behavior change) as a documented, correctness-validated research
direction, not a tuned default: it needs either a smarter stall
signal (specific to the *stuck row/candidate*, not global M
progress) or a broader sweep across more pathological instances
before its own `50`-iteration half-life could be trusted as
anything more than "the one value that happened to work here".

#### 本体: best_remaining_m_side(プラトー検出の補助指標)

(元の位置: L2983 付近)

Companion best-so-far for the infeasible-row-count plateau check
below: `remaining_m_side` only ever decreases (its one mutation
site is a plain `-= 1`, never incremented), so on a healthy solve
it is a strictly more reliable progress signal than
`infeasible_rows.rows.len()` — which measures how large the
(constantly churning) infeasible-row *set* is right now, not
whether the M-side resolution actually driving the solve forward
is stuck. Netlib `dfl001` (`analysis/dfl001_20260921_035239.md`)
is a healthy solve the plateau check otherwise mistook for
`pilot4`'s genuine stall: its infeasible-row count's own minimum
goes unbeaten for 5,000+ consecutive iterations (the set keeps
churning — 40% grow / 50% shrink — without ever posting a new
low) while `remaining_m_side` falls steadily throughout (11045 ->
4762 over the same span), which is what this tracks.

#### 本体: stuck_row ブースト(実験的・効果なし)

(元の位置: L3015 付近)

EXPERIMENTAL, **confirmed not to work** (`ENOMOTO_STUCK_ROW_BOOST_FACTOR`,
unset/`1.0` = no-op, zero behavior change either way): the idea —
rather than loosening the tie tolerance globally based on overall
M-side progress (`score2_max_tol`/`stall_shrink` above, which a
stall specific to one row can miss) — was to track the *specific*
row that `pivot_grossly_inconsistent`/`updateVerify` has just
discarded a pivot for, consecutively, and once that streak crosses
`ENOMOTO_STUCK_ROW_BOOST_THRESHOLD` (default `3`), score *that row
only* in chuzr as if its own deviation's `M`-dependence were scaled
by `ENOMOTO_STUCK_ROW_BOOST_FACTOR` (`2.0` tried, i.e. literally
substituting `2M` for `M` in `dev`'s own `base + slope*M` — only the
`slope` term changes), nudging chuzr's ranking of this one row
relative to every other currently-infeasible row.

**Tested directly on the exact `pilot4` stall this was built for
(`ENOMOTO_SCORE2_ADAPTIVE_MAX_TOL=1e-2` with `stall_shrink`
effectively disabled via a huge `ENOMOTO_SCORE2_STALL_HALFLIFE`, to
isolate this mechanism alone): factor `2.0` (boost) and `0.1`
(dampen) both still hit `MAX_ITERS` (~34s) — neither direction
escaped the loop.** The reason, on reflection, is structural: chuzr
(which this mechanism biases) only decides *which infeasible row*
gets worked on next; the actual failure lives one level down, in
chuzc1/BFRT's choice of *entering column* for whichever row wins —
`pilot4`'s own stuck candidate (`q=9`) is picked by ratio-test
ordering and Harris pass 2 (largest pivot magnitude in a flat ratio
window), neither of which reads `delta`, width, or anything this
mechanism touches. Re-scoring the row differently in chuzr does not
change what chuzc1 does once that row is selected, so — assuming
row 144 keeps winning chuzr regardless (plausible if it is the only,
or persistently the most attractive, infeasible row available) —
the exact same doomed candidate gets re-picked every time either
way. `stall_shrink` (above) worked instead precisely because it
changes the *cross-row* comparison outcome directly (which row wins
chuzr), not because it does anything smarter within a row.

Left wired up, still fully inert by default, as a documented dead
end: a real per-candidate fix would need to act at the chuzc1/BFRT
level (e.g. excluding a specifically-discarded `(q, r)` pair from
re-selection) rather than reweighting chuzr's own row scores.

#### 本体: 破棄された候補の禁止(常時オン)

(元の位置: L3063 付近)

Always on (formerly `ENOMOTO_BAN_DISCARDED_CANDIDATES`-gated and
off by default): unlike `stuck_row`/`stuck_row_streak` above (which
reweight chuzr's *row* ranking and, per that mechanism's own docs,
were confirmed *not* to change chuzc1's candidate choice within a
row), this acts directly on chuzc1 itself. The moment
`pivot_grossly_inconsistent`/`updateVerify` discards a pivot, `q` is
remembered as banned *for row `discard_row` specifically* — chuzc1's
own candidate-building loop (below) then skips it next time that
same row is selected, forcing the ratio test/Harris pass 2 to pick
among the *remaining* candidates instead of reproducing the
identical (and already-proven-untrustworthy) choice. Scoped to one
row at a time (cleared the moment a *different* row's pivot is
discarded, or `discard_row`'s own pivot finally commits, both
below): a column discarded for row `r` is not assumed bad for any
other row, and a ban is not assumed permanent once `r` itself moves
on. No streak/threshold here (unlike `stuck_row_boost`) — a single
discard is itself direct evidence this exact `(q, r)` pair is
unusable from the current basis, not merely inconvenient.

**Validated as the fix that actually works, twice over.** First
(while still experimental) isolated from `stall_shrink` via a huge
`ENOMOTO_SCORE2_STALL_HALFLIFE`, on the `pilot4` stall both
`stall_shrink` and `stuck_row_boost` were built for: it settled in
707 main-loop iterations / 0.07s — matching the unmodified
baseline's own 705 almost exactly, versus the ~34s `MAX_ITERS`
exhaustion every other mechanism left behind — confirming the
failure was never about *which row* chuzr picks, but chuzc1
mechanically re-deriving the identical doomed candidate from
unchanged inputs every retry. At the time, a full 73-problem sweep
found it statistically inert on its own (7.48-7.80s across several
configurations, all inside one noise band) *because* nothing in the
then-current default configuration ever loosened chuzr's tie-break
enough to land on a genuinely untrustworthy `(q, r)` pair in the
first place — so it stayed opt-in.

Promoted to always-on once restricting `M`-bounding to `S` (§4.2,
this module's own top-of-file docs) changed that: with only the
columns whose cost sign actually forces infinite-side placement now
`M`-tracked, `pilot4` reaches exactly this landmine *by default* —
`infeasible_rows.rows.len()` frozen at `31` for 16,000+ consecutive
iterations post-`delta=0` (`ENOMOTO_DEBUG_EXT_TRACE`'s own trace),
chuzc1 re-selecting the same discarded `(q, r)` every single time —
until `MAX_ITERS` exhausts and the whole solve falls back to the
documented-fragile classical `BIG_M` path (55s+, on a problem this
module otherwise solves in under 0.1s). Enabling this unconditionally
fixes it outright (back to ~700-800 iterations) and, per the full
73-problem sweep re-run under the `S`-restricted default (comparing
this flag on vs. off with `S` unchanged), reproduces the original
"statistically inert elsewhere" finding: every other problem's timing
stayed within normal run-to-run noise.

#### 本体: chuzr 候補短縮リスト S11(実験的)

(元の位置: L3117 付近)

S11 (EXPERIMENTAL, path-changing, default off): hyper-sparse chuzr
short list in the spirit of HiGHS `HEkkDualRHS::chooseHyperSparse`.
A full pool scan also records the `K` best rows (`sl_rows`) and the
`(K+1)`-th best score (`sl_cut`). Every row whose deviation or DSE
weight changes afterwards (the `x_B` update's row list, plus `r`) is
appended to `sl_rows`; every other pool row still scores at most
`sl_cut`. So while no full resync intervenes, the best of `sl_rows`
is the pool's best whenever it beats `sl_cut` (`cmp_lex` `Greater`);
otherwise, or once the list outgrows `4K + 64` rows, a full scan runs.
Not bit-identical: `Score2::cmp_lex`'s `1e-9` tie tolerance is not
transitive, so the scan order can change which of two near-tied rows
wins. `ENOMOTO_T_CHUZR_SHORTLIST=K` (e.g. `8`) enables it; `0` = off.

#### 本体ループ: chuzr(DSE 重み付き離基行選択)と Score2 許容誤差の補間

(元の位置: L3198 付近)

(a')(b'): primal feasibility check + leaving-row selection —
Devex/DSE-weighted (paper \S4.5's generalization, [`Score2`]'s
own docs), not plain Dantzig: `super::solve_lp_dual_on`'s own
history names Netlib `cycle` directly as an instance where pure
largest-deviation selection (even with cost perturbation active)
converges to a slightly-off vertex instead of the true optimum,
which this weighting exists to fix. Scanned over
`infeasible_rows.rows` only, not `0..m` — `x_B(M)` itself is now
maintained incrementally (every write site below calls
`infeasible_rows.set`), not recomputed from scratch here the way
it used to be, so this scan visits only the rows that can
possibly win regardless.
Linear interpolation from `score2_max_tol` (all M-flagged columns
still unresolved, `remaining_m_side == n_m_flagged`) down to the
exact `1e-9` (`remaining_m_side == 0`, i.e. delta=0 for this
iteration onward) — see `score2_max_tol`'s own docs — then pulled
further toward `1e-9` by `stall_shrink` (`iters_since_m_progress`'s
own docs) whenever M-side progress has stalled, regardless of how
much of `remaining_m_side` is nominally left. `.max(1e-9)` guards
a `score2_max_tol` set below `1e-9` from ever tightening the
comparison beyond the original baseline.

#### 本体ループ: 行方向 PRICE(基底列を含める理由の歴史)

(元の位置: L3501 付近)

Row-major sparse PRICE (Huangfu & Hall §2.2.2's "spmv",
`super::solve_lp_dual_on`'s own PRICE step): `a_p = rho^T A`,
computed by walking only `rho`'s *nonzero* rows and scanning
each one's own sparse row of `A` — not, as this function's own
first version did, a per-column dot product over *every*
nonbasic column regardless of whether `rho` even touches the
rows that column lives in. This is also what makes the
incremental `d` update below possible at all: `a_p` is exactly
the row this iteration's entering column's own reduced-cost
drop is measured against.
Only fixed columns are excluded here, matching the classical
method's own PRICE filter — a *basic* column is deliberately
NOT skipped: the column currently basic at the leaving row
needs its own `a_p` entry too (its incremental `d` update below
is what gives it a correct reduced cost the moment it becomes
nonbasic this same iteration — omitting it here left `d[j]` for
a former basic column stale, corrupting a *later* iteration's
candidate ratio the first time that column became eligible
again; confirmed as a real, not merely theoretical, bug: it
broke the objective on the large majority of real Netlib
instances, ordinary bounded ones included, once this module's
own M-bounding logic even fires for a single unbounded-above
column — routine for a plain `x_j >= 0` MPS column with no
explicit upper bound).
S9 (`price_by_column`, default off): with a dense `rho` the
row-wise scatter visits most of `A` anyway, so gather instead —
one dot product `rho^T A_j` per non-fixed (and, under the
default partition, nonbasic) column over `std.cols`, no
`touched` bookkeeping per entry (HiGHS `priceByColumn`, used
above density 0.1). Summation order changes from row order to
column order, so `a_p` rounding and hence the path can differ.

#### 本体ループ: chuzc1 の分岐なし候補フィルタ

(元の位置: L3622 付近)

Branch-free candidate filter: every touched column is
written into the next slot and the slot is kept (`k +=
keep`) only when it passes the same three tests the old
`continue`-based loop applied (nonbasic, `|alpha_j| > TOL`
in its original negated-`<=` form so a NaN is treated
identically, and the ratio-test sign condition). Those tests
are close to coin flips per column (a third of touched
columns are basic, about half fail the sign test), so the
branchy form paid a misprediction on most columns; the
arithmetic done for a rejected column is discarded. Kept
candidates carry exactly the `hat_alpha`/`ratio` the old loop
computed, in the same `touched_cols` order.
`cand_scratch` only ever grows (never cleared), so this is a
no-op after the first few iterations instead of an `O(k)`
fill every pivot.

#### 本体ループ: 停止候補による刈り込み

(元の位置: L3677 付近)

Smallest (in `Cand`'s own `(ratio, j)` order) candidate whose
width is a genuine infinity (`cache.width[j] == None`, a
one-sided row's slack): the BFRT walk below stops
unconditionally on reaching such a candidate (both the heap
and the `bland_mode` walk visit in this same order), and pass
2 / the flip loop only ever index `[0, k_star]`, so no
candidate ordered after it can influence anything. Dropping
those leaves the chosen `q`, the flip set and every
floating-point value exactly as before, while shrinking the
pool the heap has to be built from — typically from ~1000
candidates to a few dozen on the heavy Netlib instances.
(HiGHS's `HEkkDualRow::choosePossible` prunes its own
candidate pack by a ratio bound for the same reason.)

#### 本体ループ: Eligible 空での noise_feasible 再挑戦

(元の位置: L3707 付近)

`super::solve_lp_dual_on`'s own `noise_feasible` second
chance, ported (see that mechanism's own docs, and
`noise_feasible`'s own declaration above): before concluding
Proposition 4.6's genuine "Eligible = empty" case, check
whether `r`'s own deviation is actually within this row's
rounding noise rather than a real violation. Only ever
applies when `w_r.slope == 0` (within `Affine1::cmp_lex`'s
own `1e-9` floor) — a nonzero slope means the deviation is
genuinely `M`-scaled (unboundedly large in the limit this
module reasons about), which can never be noise regardless
of its `base` term, so only the plain-`f64`-equivalent case
gets this classical-style reprieve. Scaled by this row's own
RHS magnitude (`std.b[r]`), not a bare `PRIMAL_FEAS_TOL`,
for the identical reason `PRIMAL_FEAS_TOL`'s own doc comment
gives: a large-magnitude row's rounding floor scales with
it, so a fixed absolute bar is simultaneously too strict on
large rows and too loose on tiny ones.

#### 本体ループ: 更新済み分解からは Infeasible を結論しない

(元の位置: L3730 付近)

Never conclude infeasibility from an *updated* basis
factorization. `Affine1::cmp_lex`'s own `base` comparison
is absolute at `1e-9` (its `base_scale` floor of `1.0`),
while this loop knowingly tolerates `x_B` drift up to
`XB_DRIFT_TOL_MAX` (`1e-4`) between refactorizations — five
orders of magnitude of slack in which accumulated
Forrest-Tomlin error alone can make a perfectly feasible
row look like a violated one. Measured on Netlib's
`greenbea` (the instance this guard was written for): at
`update_count = 47` the deviation read `base = 3.0e-7`
against a flip capacity of exactly `0`, so the walk below
ran out of candidates and reported `Infeasible`; refactorized
at that same basis it reads exactly `-0.0` — i.e. the
capacity covers it precisely and the iteration has a pivot.
So: redo the iteration from a fresh factorization, and only
report `Infeasible` when it still holds there (the same
refactor-and-resync the `update_verify` discard path below
performs). Terminating: `refactorize` leaves
`update_count() == 0`, so a second visit with no committed
pivot in between falls straight through to the report.

#### 本体ループ: chuzc1 のヒープ化(遅延ソート)

(元の位置: L3810 付近)

chuzc1 + BFRT pass 1, combined: `bland_mode` still needs the
*whole* pool sorted by `j` (its walk has no early-exit shortcut
to lean on), but the common case's walk almost always stops
after just the first one or two candidates in ascending-`(ratio,
j)` order (measured on Netlib `greenbea`: ~521 candidates/
iteration built, but the walk below consumes ~0.5 on average) —
a full `sort_by` pays `O(k log k)` to answer a question the walk
only needed the first `w << k` of. A min-heap
(`BinaryHeap<Reverse<Cand>>`, `O(k)` to build) popped one at a
time reproduces the exact same ascending order (`Cand`'s `Ord`
impl, same formula the old `sort_by` used) but costs `O(w log
k)` instead — `crate::simplex`'s own `ChuzcCand`/`BinaryHeap`
already does this for the classical path; this mirrors it here.
`candidates.drain(..)` (not `.into_iter()`) so `candidates`
itself keeps its allocation for the next iteration's PRICE scan
to reuse, matching this function's own preallocate-once
convention for its other per-iteration buffers.

#### 本体ループ: bland_mode でも (ratio, j) 順に並べる理由

(元の位置: L3845 付近)

Same ascending `(ratio, j)` order the non-`bland` heap
path below produces (`Cand`'s own `Ord` impl) -- *not* a
plain `j` sort. `j` still breaks ties deterministically
(Bland's rule's actual anti-cycling guarantee), but the
BFRT walk just below fundamentally requires ratio-
ascending order to be a ratio test at all: sorting by `j`
alone let it walk straight past cheap, well-conditioned
candidates into whichever tiny/ill-conditioned pivot
happened to sit at a small column index, confirmed as
a contributing mechanism behind Netlib `greenbea`'s
singular-basis failure once `bland_mode` latched.

#### 本体ループ: BFRT 使い切り時の Infeasible ガード

(元の位置: L3913 付近)

Same guard as the `Eligible = empty` site above, for the
same reason (see its own docs): an `Infeasible` conclusion
drawn at `1e-9` from a factorization this loop lets drift to
`1e-4` is not a conclusion. This is the site `greenbea`
actually reached (`site=bfrt_exhausted`, iteration 4715).

#### 本体ループ: Harris 型パス 2

(元の位置: L3961 付近)

Harris-style pass 2 (`HARRIS_RATIO_TOL`'s own docs,
`super::solve_lp_dual_on`'s own BFRT): search *backward* from
`k_star` (never forward -- see that constant's own docs for why,
confirmed the hard way there) within a flat ratio-space window
for the candidate with the largest pivot magnitude, and pivot on
that one instead -- every candidate strictly before it still gets
flipped (pass 1 already proved that flipping any prefix up to
and including `k_star` never overshoots `w_r`, so a *smaller*
prefix cannot either). Confirmed empirically necessary, not
merely by analogy: without it, this phase converges to a
measurably wrong (not just imprecise) objective on Netlib
`cycle` even with Devex/DSE weighting and cost perturbation both
already active -- this crate's own `chuzc1`/BFRT history names
`cycle` directly as the reason this exact refinement exists at
all, and as the instance that broke two independently-tried,
more "faithful" alternatives (a per-row pivot-scaled window, and
a port of HiGHS's own `chooseFinalLargeAlpha`) -- this module
deliberately reuses the same flat, narrow window that one, not
either reverted alternative.

#### 本体ループ: BFRT 結合フリップ

(元の位置: L4014 付近)

BFRT combined-flip (`super::solve_lp_dual_on`'s own "apply every
flip's combined effect on the basic variables in a single extra
FTRAN" — its own docs): every candidate about to be flipped
contributes its own bound jump (`width_affine`, signed by which
way it's flipping) to one summed sparse right-hand side *per
`Affine1` channel*, solved once each (dense-or-sparse dispatched
by `lu.should_use_dense_solve`, the same choice `finish`'s own
cleanup-lemma FTRAN uses) rather than one FTRAN per flipped
column. Reads `nb_status[cand.j]` while it's still pre-flip, so
this must run *before* the flip-commit loop just below. Its
effect on `x_b_base`/`x_b_slope` is applied after the entering
column's FTRAN (`combined_pending`): by default inside the
entering step's own `x_B` update loop (`merge_flip_xb`), whose
`theta` reads row `r`'s post-flip value, so every flip this same
iteration made is reflected exactly as if applied first.

#### 本体ループ: 入る列の FTRAN

(元の位置: L4194 付近)

`alpha_full = B^-1 A_q` (FTRAN of the entering column, against
the still-pre-pivot `lu`) — needed by the weight update below,
this phase's own incremental `x_B(M)` step, and `updateVerify`
just below, so it is computed here rather than alongside
`dense_q` further down. `alpha_q` above and `alpha_full[r]` are
the *same* pivot element via two independent routes (BTRAN+dot
vs FTRAN — `e_r^T B^-1 A_q = (B^-T e_r)^T A_q`) — expected to
agree exactly in infinite precision, which is exactly what
`updateVerify` below checks rather than merely assumes.
`dense_q` (the raw column) is built on the dense branch only: it is
this FTRAN's own rhs, exactly like `super::solve_lp_dual_on`'s
own `a_enter_buf` (`try_update_precomputed` further down no
longer needs the raw column itself — see its own docs — only the
`a_tilde_buf` this same FTRAN captures below). The FTRAN itself
takes the same dense-or-sparse fork that function's own entering-column solve
does (`FtLu::should_use_dense_solve`, keyed off the column's own
nonzero count via `std.cols.col(q)`), instead of always
densifying through `solve_into`: a real LP's constraint columns
are themselves sparse, and this loop already makes the identical
choice for the BFRT combined-flip solve just above — leaving the
entering column as the one FTRAN in this loop still forced dense
was a straight port gap from the classical method, not a
deliberate simplification.
Both branches also capture `a_tilde_buf` (the post-L/R, pre-U
intermediate) for this iteration's `try_update_precomputed` call
further down — see that method's own docs.

#### 本体ループ: updateVerify と pivot_grossly_inconsistent

(元の位置: L4388 付近)

updateVerify (`super::update_verify`'s own docs, HiGHS
`HEkkDualRow::updateVerify` equivalent): cross-checks this
pivot's element between PRICE's row-direction value (`alpha_q`,
already sitting in `a_p[q]`) and FTRAN's own column-direction
value (`alpha_full[r]`, just computed above) — placed here,
before anything derived from `alpha_full` is committed (the
incremental `x_B(M)` step, the pivot commit, the dual update),
so a numerically drifted pivot is caught at the earliest
possible point, exactly like the classical method's own
placement. On failure this pivot is discarded outright:
refactorize, fully resync `x_B(M)`/`InfeasibleRows` against the
rebuilt factorization, and let the next pass re-run chuzr/chuzc
fresh. The BFRT flips already committed to `nb_status` this same
iteration (if any) are *not* rolled back — `super::solve_lp_dual_on`'s
own reasoning applies unchanged: those are independent,
already-valid degenerate steps, and the resync below recomputes
`x_B(M)` fresh against the (already-flipped) `nb_status` anyway,
so their effect is captured correctly regardless.

The `lu.update_count() > 0` gate below (unchanged from the
classical method's own copy) exists because right after a
refactorization, refusing a pivot `update_verify`'s *tight*
(`UPDATE_VERIFY_TOL`, `1e-7`) tolerance rejects just reproduces
the identical chuzr/chuzc choice next iteration — measured on
Netlib `perold` as 19,860 verify-fail refactorizations in 20,000
iterations before that gate existed. Removing the gate outright
was tried and reverted: Netlib `bnl1` has its own persistent
pivot whose two values agree to `~2.4e-7` relative — comfortably
real and well-conditioned (magnitude `~3.3e-3`, nowhere near
`FT_MIN_PIVOT`), just barely over the *tight* tolerance — and
unconditionally re-checking it every iteration reproduced
`perold`'s exact old pathology on `bnl1` instead (22s vs `bnl1`'s
normal ~0.03s, confirmed via a full 73-problem sweep).

`pivot_grossly_inconsistent` below is a *second*, much looser
check that fires regardless of `update_count`, catching only the
qualitatively different failure this module's own history
actually needs guarding against: Netlib `pilot4`
(`ENOMOTO_DEBUG_EXT_DUAL_CHECK`, under an experimental chuzr
change) hit a candidate right after a refactor where PRICE's
row-sum rounded to `alpha_q ~ 3.4e-9` while FTRAN's own value
came out `alpha_full[r] ~ 1e-21` — not "these two barely
disagree" (`bnl1`) or "these two agree well within tolerance"
(`perold`), but *aren't even the same order of magnitude*: one
is effectively exact zero, the other is noise mistaken for a
real value. `D_GROSS_MISMATCH_REL_TOL` sits far above
`UPDATE_VERIFY_TOL` specifically so it never fires on `bnl1`'s
ordinary `~2.4e-7` disagreement, confirmed via the same
full-suite sweep (identical result to the original gated
behavior on all 73 problems). Committing `basis[r] = q` on a
grossly-mismatched pivot leaves the basis matrix itself
singular, after which every subsequent `x_B(M)`/`d`
recomputation (fresh *or* incremental) is computed from a
singular `B` and is garbage regardless — this is why catching it
here, before commit, is the only point that can actually help; a
periodic drift check ([`D_DRIFT_TOL`]) or a per-column dual-side
re-verification, both tried first, cannot: both would recompute
from the same already-singular basis and simply agree with the
garbage more precisely.
Deliberately *not* `.max(FT_MIN_PIVOT)` the way
`super::update_verify`'s own `scale` is: flooring at
`FT_MIN_PIVOT` is exactly right for a tight, `~1e-7`-scale
relative tolerance (it keeps two values that both happen to be
smaller than `FT_MIN_PIVOT` from registering a huge *relative*
difference over a *tiny* *absolute* one), but it defeats this
check's whole purpose at `D_GROSS_MISMATCH_REL_TOL`'s much
looser scale: `pilot4`'s own `alpha_q ~ 3.4e-9` vs
`alpha_full[r] ~ 1e-21` divided by `FT_MIN_PIVOT` (`1e-7`) comes
out as only `~0.03` — comfortably under `0.5` — even though the
two values don't share an order of magnitude with *each other*.
A tiny fixed floor here only guards the literal `0/0` case.

#### 本体ループ: M 側解消の記録

(元の位置: L4527 付近)

`q` is the only way an M-flagged column ever leaves its `M` side
(`score2_c2_tol`'s own docs) — mark it resolved exactly once,
here (only once this pivot is confirmed to actually commit, not
at `q`'s own selection above — a pivot the guard just above
discarded never happened, and `iters_since_m_progress` below
specifically needs to *not* reset on a discarded, no-progress
iteration to do its job). A plain index into `delta` rather than
a lookup in `m_flagged_cols` since `q < n_orig` is guaranteed
whenever `delta[q].is_flagged()` (slack columns are never
M-flagged, `delta_of`'s own docs). `q` becoming basic resolves a
genuinely free (`MSide::Both`) column exactly like a one-sided
one — it stops being nonbasic-at-either-M-side at all, regardless
of which side it left from.

#### 本体ループ: 入る列による x_B(M) の増分更新

(元の位置: L4568 付近)

Entering column's own incremental `x_B(M)` step (the other half
of `super::solve_lp_dual_on`'s combined-flip/`alpha`-scaled
primal-step pair, generalized): `theta_q` is how far `q` moves
from its own pre-pivot nonbasic value to reach the leaving row's
target bound, computed from `x_b_base[r]`/`x_b_slope[r]` *after*
the BFRT combined-flip step above already applied this same
iteration's own flips to them. Reads `nb_status[q]` here, before
it's cleared at the pivot commit below. Row `r`'s own new value
is assigned directly (`nb_val_q + theta_q`) rather than trusted
from the `alpha`-loop below, for the same reason
`super::solve_lp_dual_on` does: `alpha_full[r]` lands exactly on
`target` by construction, so the direct assignment is both
simpler and exact.

#### 本体ループ: 停滞検出

(元の位置: L4778 付近)

Stall detection (`super::solve_lp_dual_on`'s own convention, its
own docs): only a pivot whose objective contribution is itself
essentially zero counts as "no real progress" — *not* every
iteration unconditionally (an earlier version of this loop did
exactly that, which latched `bland_mode` on for any sufficiently
long-running but otherwise perfectly healthy solve, e.g. Netlib
`degen2`'s ~2900 main-phase iterations, no genuine cycling
involved at all). Now the classical method's own exact check,
`(theta_q * dj_q).abs() < STALL_PROGRESS_EPS`, via
`contribution_base`/`contribution_slope` above — an earlier
version of this check used `dj_q` alone as a proxy, before this
module's own incremental `x_B(M)` step existed to compute a real
`theta_q`; see that computation's own docs for why a nonzero
slope is treated as unambiguous progress rather than folded into
the base-term comparison.

#### 本体ループ: 実行不能行数のプラトー検出

(元の位置: L4802 付近)

Secondary anti-cycling signal: a long run of pivots each reporting
*genuine* (non-stalling) objective progress by the check just
above, yet never changing which rows are infeasible at all,
still isn't converging in any way that matters — a long streak
of tiny-but-nonzero contributions that keeps `stall_count` reset
every iteration, so it alone never latches `bland_mode`.
Confirmed necessary on Netlib `pilot4` after restricting `M`-
bounding to `S` (§4.2): `infeasible_rows.rows.len()` sat at
exactly `31` for 16,000+ consecutive iterations post-`delta=0`
(`ENOMOTO_DEBUG_EXT_TRACE`'s own trace), `stall_count` never
exceeding `0`, until this loop's own `MAX_ITERS` budget was
exhausted and the whole solve fell back to the classical
`BIG_M`-substituted path (55s+, versus ~0.03s once this trigger
fires and `bland_mode` breaks the pattern). Deliberately a much
larger threshold than `stall_limit` alone, and reset on *any*
change in the infeasible set's size (not just a decrease) rather
than every iteration unconditionally: a healthy, merely slow
solve's infeasible-row count fluctuates (grows and shrinks) far
more often than this plateau tolerates, which is exactly what
distinguishes it from `pilot4`'s own multi-thousand-iteration
plateau — Netlib `degen2` (this module's own `stall_count` docs
name it directly as a false-positive risk for an eager,
every-iteration stall trigger) never comes close to a static
infeasible count for anywhere near this many consecutive
iterations across its own ~2900-iteration main phase.
Measured against the best (smallest) infeasible count seen so
far, not against the previous iteration's: an exact-equality
test is defeated by a stall that merely *oscillates*. Netlib
`greenbea` does exactly that — past iteration ~8000 its count
alternates between 248 and 249 (two variables trading places on
a single row, `analysis/greenbea_20260921_021218.md` §4), which
resets an equality-based counter every second iteration and let
the solve burn its remaining ~12,000 iterations with
`bland_mode` never latching. "No new best in
`infeasible_plateau_limit` iterations" catches both that and the
literally-static `pilot4` plateau this check was written for,
and is still reset by any genuine progress.

#### 本体ループ: remaining_m_side の進展もプラトー判定に数える

(元の位置: L4844 付近)

`remaining_m_side` progress also counts (see its own
`best_remaining_m_side` docs above) — a solve can keep steadily
resolving M-side columns while the infeasible-row *count*'s
minimum sits unbeaten simply because that set is churning
(Netlib `dfl001`), and treating that as a stall latches
`bland_mode` on a solve that was never stuck.

#### 本体ループ: PRICE 分割の入れ替え(S12)

(元の位置: L4893 付近)

`HighsSparseMatrix::update`'s own swap scheme: `q` (always
non-fixed — PRICE only ever offers those) moves from each of
its rows' nonbasic part to the basic part, the leaving
column (if non-fixed; a fixed one was never in this matrix)
the other way. Within-row order is irrelevant to `a_p`'s
values: each `a_p[j]` still accumulates over rows `i` in
ascending order, one entry per row.
Positions come from the `cm_pos` index (S12) instead of a
linear search of the row; see its own docs.

#### 本体ループ: Forrest-Tomlin 更新と再分解トリガ

(元の位置: L4989 付近)

Forrest-Tomlin incremental update instead of a fresh
refactorization every iteration — `super::solve_lp_dual_on`'s
own trigger scheme: an outright-rejected pivot always
refactorizes; otherwise, every `FT_CHECK_INTERVAL` iterations,
a cheap eta-fill check (`fill_count`) runs, and at the coarser
`FT_CHECK_INTERVAL * RESIDUAL_CHECK_MULTIPLIER` cadence a
genuine `‖A_B x_B - rhs‖` drift check ([`residual_norm`]'s own
docs) against a *freshly recomputed* right-hand side
(`compute_rhs_affine`, paid only when this coarse cadence
actually fires — `x_B(M)` is otherwise maintained incrementally
pivot-to-pivot now, see this function's own docs on why the old
"recomputed fresh every iteration" design was replaced) —
refactorizing only if one of these two actually finds a
problem, *not* unconditionally every `FT_CHECK_INTERVAL` (an
earlier version of this loop did exactly that, needlessly
discarding a healthy Forrest-Tomlin chain most of the time).
Both `Affine1` channels are checked, not just `base`: almost
every comparison in this module (`Affine1::cmp_lex`,
`Score2::cmp_lex`) decides on the *slope* term first, so a
drifted `x_b_slope` is at least as dangerous to correctness as a
drifted `x_b_base` — checking only one channel would leave the
module's single most decision-relevant quantity unguarded.
`try_update_precomputed` wants `a_tilde_buf`/`e_tilde_buf` —
already captured above as a side effect of this same iteration's
own BTRAN (`rho`, for `e_tilde_buf`) and FTRAN (`alpha_full`, for
`a_tilde_buf`); nothing between either capture point and here
writes through them, so no re-derivation is needed — see
`FtLu::try_update_precomputed`'s own docs (this used to be a
plain `try_update(r, &dense_q, ...)`, which recomputed both from
scratch every single pivot).

#### 本体ループ: delta = 0 での傾きチャネル残差の省略

(元の位置: L5083 付近)

Paper \S4.6's closing remark, applied to the slope
channel's drift check: an empty `rs` (fresh or incrementally maintained) is
[`compute_rhs_affine`]'s own `delta = 0` signal, and
Lemma 4.1 then makes `x_B(M)`'s slope part exactly
`-B^-1 A_N delta = 0`. The maintained `x_b_slope` holds
that same exact zero — not merely something close to it —
because every later update short-circuits on
`theta_slope == 0.0` and `snap_slope` has already flushed
the resolving pivot's sub-`X_B_SLOPE_NOISE` residue. So
`residual_norm_affine` below is measuring `||A_B*0 - 0||`,
a guaranteed exact `0.0`, over two `O(m)` passes and an
`O(nnz(A_B))` accumulation; it skips the whole channel
and returns that `0.0` directly. `need_refactor` is
therefore bit-for-bit what it was, decided by the base
channel (and `d`'s own check) exactly as before.

#### 本体ループ: d のドリフト検査

(元の位置: L5170 付近)

`d`'s own independent drift check ([`D_DRIFT_TOL`]'s own
docs — added after a real false `Infeasible` on Netlib
`pilot4` traced to exactly this gap): only run when the
`x_B(M)` check above didn't already decide to
refactorize, same as that check's own short-circuit
intent — no point paying for a second O(nnz) BTRAN-based
recomputation when a refactor (which calls
`fresh_d_into` on `d` directly, unconditionally) is
about to happen anyway. Gated by [`since_d_drift_check`]'s
own coarser cadence (see its declaration) — the residual
below also excludes fixed columns (`lb == ub`), which
PRICE never updates `d` for, so they'd otherwise swamp the
genuine-drift signal with a constant, non-drift offset.

#### 本体ループ: ENOMOTO_D_DRIFT_REFACTOR_ONLY

(元の位置: L5186 付近)

`ENOMOTO_D_DRIFT_REFACTOR_ONLY=1` (S18, A/B, default off)
drops this periodic check altogether and leaves `d`'s
resync to the `fresh_d_into` every refactorization already
does — measured to fire 0 times on all 93 Netlib problems
(`analysis/simplex_loop_20260924_113533.md` §4 S18), so
this only saves its BTRAN + `O(nnz(A))` every
`RESIDUAL_CHECK_MULTIPLIER` checks.

#### 関数 finish: lu を引き継ぐ理由

(元の位置: L5291 付近)

`lu` is the main loop's own last-iteration factorization (already
exact for the current basis — the main loop's own termination check
just used it), passed in rather than rebuilt here: this function
runs once per solve, so the saving is small in isolation, but there
is no reason to pay for a `refactorize` this basis already has.

#### 関数 finish: cleanup 補題

(元の位置: L5313 付近)

Cleanup lemma (\S4.5 end, `lem:cleanup`): every nonbasic column still
sitting at its own artificial `M` side is moved toward its finite
side by a *primal ratio test* over the true finite bounds of the
basic variables — case (A) no row blocks before the column reaches
its finite side (re-parked there, basis unchanged), case (B) row `r`
blocks first (the column enters, `basis[r]` leaves at the finite
bound it just reached). Unlike the arbitrary-row degenerate pivot
this replaced, every step keeps `x(M)` primal feasible under the
true bounds for all large `M` (lemma (iii)), so exactly `K` steps
leave an `M`-free optimal basic solution and `polish_with_true_bounds`
below finds nothing left to do — it stays only as the numerical
safety net and the true-cost dual check. `ENOMOTO_LEGACY_CLEANUP=1`
restores the old degenerate-pivot cleanup (A/B only).

#### 関数 finish: 旧 cleanup の超疎 FTRAN

(元の位置: L5478 付近)

Hyper-sparse FTRAN (`solve_sparse_into`/`GpScratch`, Gilbert-
Peierls): `j`'s own column is genuinely sparse, unlike `x_B`'s
own `rhs_base`/`rhs_slope` (summed contributions from every
nonbasic column, generally *not* sparse) — this is the one
place in this module a hyper-sparse solve has a natural
application without also committing to full incremental `x_B`
maintenance (see this module's own docs).

#### 関数 finish: 旧 cleanup の B^-1 A_j = 0 分岐

(元の位置: L5487 付近)

`B^{-1}A_j` is identically zero: `j` never needs to enter
the basis at all (its own module docs, and the paper's own
remark after Lemma 4.9) — its value genuinely doesn't
matter, so it is parked directly at its true finite side.
A genuinely free `j` reaching here (no finite side to park
at all) is not something `presolve::freevar` should ever
leave standing alone: every residual free variable it can't
eliminate outright is documented to appear in at least one
row (see this module's own top-of-file docs), so an
orphaned one touching zero rows is "should be unreachable"
— bail gracefully rather than park it at a side that's
still symbolically `M`.

#### 関数 finish: 旧 cleanup の自由変数追い出し

(元の位置: L5515 付近)

The variable cleanup evicts to make room for `j` needs a real
(non-`M`) nonbasic placement of its own — guaranteed to exist
for a one-sided-unbounded column (its own finite side), but not
for a genuinely free one (`MSide::Both`, both sides still
symbolically `M`): this module's termination argument for the
cleanup loop (each pivot strictly shrinks the M-flagged-nonbasic
count) is established for the one-sided case, not for evicting
*another* free variable — rather than risk an unproven
termination argument or an unsound placement, bail to `None`
(reported as `NotSolved`) exactly like this module's
other "should be unreachable" guards.

#### 関数 polish_with_true_bounds

(元の位置: L5560 付近)

Step III's own tail: a plain bounded dual simplex operating directly on
`std.lb`/`std.ub`, no `M`/`Affine1` involved anymore — but now using the
same incremental machinery [`solve_lp_dual_extended`]'s own main phase
(and, transitively, `super::solve_lp_dual_on`) already relies on:
hyper-sparse chuzr via [`InfeasibleRows`], incremental `x_B` maintenance
(seeded once, then updated pivot-to-pivot instead of recomputed from
scratch), a Harris-style BFRT pass 2, and `updateVerify` before every
pivot commit. This function used to recompute the full right-hand side
and rescan every row from scratch every single iteration — the one piece
of this module that never received the main phase's own incremental
upgrade, and (per this module's own commit history) the dominant cost on
larger Netlib instances as a result.

Deliberately **not** Devex/DSE-weighted, unlike the main phase or the
classical method: `finish`'s own `z.slope` check already proves the
objective at the basis cleanup hands off is exactly the true final
optimum, and cleanup's own Lemma 4.9 leaves it unchanged — so, staying
dual feasible throughout, every pivot this phase ever takes is
necessarily a zero-objective-contribution (degenerate) one. Devex/DSE
exist to steer toward whichever pivot advances the objective the most
per step; with no such "more attractive" pivot to steer toward here
(every pivot is equally degenerate), the weighting would only add cost
(weight maintenance, an extra FTRAN for DSE's own `tau`) for no
convergence benefit. Anti-cycling is `perturb_costs` plus the Bland
fallback below alone — already confirmed sufficient here, not merely
assumed: this function's own history names `cycle`/`degen2`/`degen3`
directly as instances that reported a false `Infeasible` without it, and
that fix long predates this incremental rewrite (weighting was never
part of it).

A column that still carries a genuine one-sided infinity here (any
nonbasic that never needed cleanup, e.g. a `<=` row's own slack) is
handled exactly like the classical method already does: its width is
simply not finite, so it is never a flip candidate, only ever a direct
pivot target.

#### 関数 polish_with_true_bounds: chuzr(DSE を試して不採用)

(元の位置: L5698 付近)

chuzr: plain largest-deviation Dantzig rule, exactly as this
function always used — *not* Devex/DSE-weighted. **Exact DSE
was tried here** (`DseState::from_basis` at entry, `mag^2/w[i]`
scoring, `update_after_pivot` after every pivot, mirroring the
main phase's own scheme) on the theory that DSE's real
justification — steering `chuzr` toward the pivot that reduces
*remaining infeasibility* fastest — is a different claim than
"every pivot here has zero objective contribution" and so isn't
actually addressed by this function's own docs above. **Measured
as a net regression on the full 73-problem Netlib set** (8.53s
baseline -> 9.00s, +5.5%; `stocfor2` alone 0.25s -> 0.36s, +46%)
and reverted — the extra `from_basis` O(m) BTRAN plus one more
FTRAN (`tau`) every pivot costs more than the weighting ever
saves in pivot count on this phase's already-small, already-
degenerate iteration counts. Scanned over `infeasible_rows.rows`
only (hyper-sparse — [`InfeasibleRows`]'s own docs), not `0..m`.

#### 関数 polish_with_true_bounds: 真のコストでの双対実行可能性チェック

(元の位置: L5765 付近)

Primal feasible against this phase's own *perturbed* costs
(`active_cost`, set at this function's entry) -- dual
feasibility held throughout by the loop invariant above, so
this point is optimal for the perturbed problem. Whether it
is *also* optimal for the true problem depends on whether
perturbation happened to mask a genuine dual infeasibility:
ported from `super::solve_lp_dual_on`'s own identical check
(that function's own docs) -- this phase never had it, and
the gap is not hypothetical: measured directly on Netlib
`greenbea`, the unperturbed check below fails and this
phase's own perturbed-optimal point is off by 92808 in
objective (0.13%) from the true optimum
(`analysis/greenbea_20260921_030127.md`, mechanism (B)).

#### 関数 polish_with_true_bounds: 固定列を双対チェックから除外

(元の位置: L5791 付近)

Fixed columns (`lb == ub`) are left out of this check: no
pivot can ever move them (PRICE above and `run_phase`'s own
`price_one` both skip them, and the main loop's `d`-drift
check excludes them too), so a "wrong-signed" reduced cost
on one is not a dual infeasibility anything could act on —
counting it only sent the whole solve through a primal
handoff that then found nothing to price
(`analysis/simplex_loop_20260924_113533.md` §3.2: 36 of the
48 Netlib handoffs were exactly that). `polish_dual_tol` is
`TOL` unless overridden (`ENOMOTO_POLISH_DUAL_TOL`, A/B).

#### 関数 polish_with_true_bounds: 固定列だけの不整合時の早期返却

(元の位置: L5816 付近)

Only a fixed-column (or, with a loosened
`ENOMOTO_POLISH_DUAL_TOL`, sub-tolerance) mismatch
remained, or none at all. In the former case the old
path handed off to `run_phase`, whose first iteration
re-derives `x_B` from scratch (`recompute_basics`) and
then stops with nothing to price — so this returns
exactly that re-derived `x_B`, bit for bit, without the
pricing/BTRAN/steepest-edge setup around it. When the
unfiltered check passes as well, `x` is returned as it
always was.

#### 関数 polish_with_true_bounds: S5 ハンドオフフリップ

(元の位置: L5842 付近)

S5 (`ENOMOTO_HANDOFF_FLIP=1`, default off;
`analysis/simplex_loop_20260924_113533.md` §4 S5): when every
true-cost dual infeasibility sits on a column whose opposite
bound is finite, flipping those columns to that bound makes
this basis dual feasible for the *true* costs (`d` itself
does not move — only which sign it needs to have), at the
price of primal infeasibility from the moved nonbasic values.
That is exactly what this dual loop repairs, so it simply
continues on the true reduced costs instead of handing off to
the (per pivot costlier) primal method. Once only: a second
failure — or any infeasibility on a free / one-sided column,
which no flip can fix — still goes to the primal handoff
below.

#### 関数 polish_with_true_bounds: 主単体法への引き継ぎ

(元の位置: L5887 付近)

Perturbation masked a genuine dual infeasibility: this basis
is primal feasible (feasibility never depended on costs) but
not dual feasible for the true costs. Finishing from here
needs the primal method's own invariant (primal feasibility
preserved, working toward dual feasibility) instead of this
phase's dual one -- exactly `super::run_phase`'s phase 2,
reused directly rather than reimplemented: every nonbasic
column here already sits at a *finite* side (the cleanup
lemma's own guarantee, `finish`'s docs above), the same
situation every `<=`-row slack is already in in the
classical path this was written for, so it needs no special
handling for this module's own genuinely-infinite bounds.
`expand`/`se` start fresh rather than mid-sequence
(unrelated quantities to this phase's own dual state;
`solve_lp_dual_on`'s own identical handoff confirms this only
costs pricing quality, not correctness).

#### 関数 polish_with_true_bounds: 引き継ぎ時の特異基底

(元の位置: L5907 付近)

A singular basis here propagates `None` (reported as
`NotSolved`): there is no from-scratch solver to restart
with, since `Tableau::new` assumes every structural column
has a finite bound, which this module exists specifically to
handle when false.

#### 関数 polish_with_true_bounds: noise_feasible の移植

(元の位置: L6002 付近)

`super::solve_lp_dual_on`'s own `noise_feasible` second
chance, ported here now that this function no longer just
re-derives a fresh (and possibly slightly different) `x_B`
next iteration regardless: before concluding genuine
infeasibility, check whether `r`'s own deviation is actually
within this row's rounding noise (scaled by its own RHS
magnitude — `PRIMAL_FEAS_TOL`'s own docs).

#### 関数 polish_with_true_bounds: bland_mode の並び順

(元の位置: L6016 付近)

Same order regardless of `bland_mode`: ascending `(ratio, j)`.
`bland_mode` sorting by `j` alone (an earlier version of this
branch) broke the ratio test the BFRT walk just below relies on
-- see the main M-tracked loop's own identical fix above for the
Netlib `greenbea` failure this caused there. `j` already breaks
ties deterministically in the one order, which is all Bland's
rule actually needs.

#### 関数 polish_with_true_bounds: 停滞検出

(元の位置: L6191 付近)

Stall detection — now the classical method's own *exact* check
(`(theta_q * dj_q).abs() < STALL_PROGRESS_EPS`), not the
`dj_q`-alone proxy the previous, non-incremental version of this
function needed for lack of a real `theta_q`: the incremental
`x_B` step just above now computes a real one.

#### テスト補助 std_form

(元の位置: L6319 付近)

Builds a `StdForm` directly from a dense list of sparse rows (each
row *already* including its own slack term), bypassing
presolve/`build_std_form_presolved` entirely — these tests exercise
[`solve_lp_dual_extended`] in isolation, independent of whatever
presolve does or doesn't eliminate for a given problem shape (see
`simplex.rs`'s own end-to-end `freevar_*`/`had_unbounded_structural_*`
tests for the presolve-integrated path).

#### テスト two_free_columns_tied_only_through_opposing_inequality_rows_park_one_at_zero

(元の位置: L6355 付近)

The exact shape this module's own top-of-file docs name as
`presolve::freevar`'s undecidable residual case: two free
columns (x0, x1) that appear only in inequality rows, never an
equality one, so nothing upstream can eliminate or bound either
in isolation. x0 - x1 + s0 = 3 (s0 >= 0, i.e. x0 - x1 <= 3) and
-x0 + x1 + s1 = 3 (s1 >= 0, i.e. x0 - x1 >= -3): min x0 - x1
drives the difference to its lower bound, -3, but x0 and x1
individually stay genuinely unbounded (only their *difference*
is pinned) — the true optimal face is a whole line, so *some*
variable must end up nonbasic with no real bound to rest at. The
main phase resolves one of the two directly, leaving the other
nonbasic at its own `M` side; cleanup's primal ratio test for
that survivor is blocked by nothing (the only row it touches has
the other free column basic there, with no finite bound), so
case (A) parks it at the paper's state `Z` (value `0`,
`rem:state-F`) — this used to bail to `None` (the `BIG_M`
fallback) for lack of that state.

#### テスト bfrt_flips_multiple_bounded_candidates_before_the_real_unbounded_pivot

(元の位置: L6502 付近)

x1 in [0,1] cost 1, x2 in [0,1] cost 2, x0 in [0,+inf) cost 100
(the real eventual entering column, deliberately the most
expensive so it sorts *last*) — x1 + x2 + x0 + s = 10, s in
[0,0]. All three start at their own lower bound (every cost is
non-negative, so `crash` places them all there — a uniform
starting side unlike `direct_pivot_resolves_unbounded_column_
into_the_basis`'s own single-candidate example, where `x0`'s
negative cost placed it at `Upper` instead and so never shared
an eligible candidate list with any bounded column at all).
Regression test for the combined-flip incremental `x_B(M)`
update (`COMBINED_FLIP_COUNT`, this module's own docs on why
none of the other hand-built tests in this file are large
enough to exercise it at all): x1 and x2's own finite widths (1
each) are far short of the row's own deviation (10), so both
get fully flipped to their own upper bound (the BFRT walk's
ascending-ratio order: cheapest cost first) before it ever
reaches `x0` as the real pivot. To *minimize* a positive-cost
equality-constrained sum, the cheapest variables should indeed
be maxed out first: x1=1, x2=1, x0 absorbs the rest (10-1-1=8).

### src/params.rs(`mod extended_dual`)

#### 定数 XB_CHECK_INTERVAL

How often (in main-loop iterations) the incremental `x_B(M)` drift
check runs, checked every time regardless of `fill_count` — *not*
gated by a further `RESIDUAL_CHECK_MULTIPLIER`-style coarser cadence
the way `super::solve_lp_dual_on`'s own plain-`f64` `x_B` drift check
is. That module's comparisons are plain Dantzig ratios; this one's
(`Affine1::cmp_lex`/`Score2::cmp_lex`) decide almost every comparison
on the *slope* term first, at a much tighter `REL_TOL` (`1e-9`) than
the classical method's own drift tolerance (`FT_RESIDUAL_TOL`,
`1e-4`) ever has to survive. Confirmed load-bearing, not merely
tighter-for-safety's-sake: Netlib `maros`, at the classical method's
own 100-iteration cadence, silently drifted its incrementally-
maintained `x_B(M)` enough (each individual step well inside a loose
tolerance, but accumulating over ~900 pivots) to flip a `cmp_lex`
decision and reach the "no eligible entering column" case on a
problem HiGHS solves — a false `Infeasible`, not a numerical no-op —
before this tighter cadence existed.

**Loosening just this interval (keeping `XB_DRIFT_TOL` itself tight)
was tried and reverted** — a bottleneck-analysis follow-up
(`ENOMOTO_DEBUG_XB_DRIFT_EXT`) found that every drift-triggered
refactor sampled across several slow Netlib instances, `maros`
included, came from the `base` channel alone (`slope` never exceeded
~1e-12, four-plus orders of magnitude below even this tight
tolerance), which made "check less often, same tolerance" look like a
safe lever: `maros` itself stayed optimal all the way out to a
(temporary, env-var-overridden) 100-iteration interval. But a full
73-problem benchmark run at interval `50` told a different story: 5
problems broke — `cycle` and `degen3` regressed to a **false
`Infeasible`** (exactly the failure mode this whole mechanism exists
to prevent, just on different instances than `maros`), and
`perold`/`pilotnov`/`wood1p` blew past a 30s timeout (a degenerate
instance's pivot sequence is sensitive to the exact floating-point
state a resync leaves behind — `25fv47`'s own iteration count swung
non-monotonically between roughly 5,000 and 20,000 across intervals
5–100 during this same sweep, confirming the effect isn't isolated to
the two infeasible cases). `maros` alone passing was not
representative of the other 72 problems' own margins — reverted back
to `FT_CHECK_INTERVAL` (`5`).

#### 定数 XB_DRIFT_TOL

The drift tolerance [`XB_CHECK_INTERVAL`]'s own check compares against
— tighter than `super::FT_RESIDUAL_TOL` for the same reason that
constant's own docs give: this module's decisions are sensitive at
`Affine1::cmp_lex`'s `1e-9` `REL_TOL`, so the drift check needs
headroom below that, not `FT_RESIDUAL_TOL`'s much looser `1e-4`.

**History — four single-knob loosening attempts tried and reverted
before landing on the per-solve escalation below:**

1. Loosening [`XB_CHECK_INTERVAL`] (keeping the tolerance itself tight)
   broke `cycle`/`degen3` into false `Infeasible`.
2. Loosening this *absolute* bound itself (`1e-8` -> `1e-7`) fixed
   `maros` but regressed `fit1p` 5.8x on a full 73-problem sweep.
3. A *relative* bound scaled by `‖fresh_base‖`/`‖fresh_slope‖` alone
   (mirroring [`D_DRIFT_TOL`]'s own `scale_d` pattern for `d`), tried at
   two values three orders of magnitude apart, regressed the
   73-problem set either way (~+8-9%) while giving big wins on
   `d2q06c`/`greenbeb`/`pilot` — the `‖x_B(M)‖`-only floor (`1.0`) never
   actually engages on real Netlib instances (every instance measured
   sits far above it), so a single multiplier just applies uniformly to
   everyone.
4. A backward-error-style scale (`‖A_B‖_max * ‖x_B(M)‖ + ‖fresh_rhs‖`,
   the standard LAPACK relative-residual formula for `Ax=b`) measured
   real per-instance scales spanning `~43` (`wood1p`) to `~3.6e6`
   (`maros`) — but `fit1p` (scale `~859`, fragile to *any* loosening per
   attempt 2) sits *above* `wood1p` (scale `~43`, which needs loosening
   just to avoid becoming *stricter* than the old absolute bound). No
   single scale-derived multiplier can loosen `wood1p` without loosening
   `fit1p` by more than its own known-fragile margin — fragility and
   problem-scale don't correlate under any norm tried.

**This version** breaks that correlation requirement entirely: instead
of predicting up front which problems need a looser bound from some
static property, it escalates *within a single solve*, based only on
how many times *this solve's own* drift check has already fired
([`XB_DRIFT_ESCALATION_STEP`]/[`XB_DRIFT_ESCALATION_FACTOR`]/
[`XB_DRIFT_TOL_MAX`]'s own docs). A problem that drift-refactors 0-9
times in its whole solve (measured: `fit1p` 5, `wood1p` 1, `cycle` 0-2,
`degen3` 0, `pilotnov` 6 — every instance any prior attempt broke or
nearly broke) never reaches the first escalation step, so it sees
*zero* behavior change from the unmodified `1e-8` this constant always
was. Only a solve that has already proven itself drift-heavy (`d2q06c`
546, `greenbeb` 236, `pilot` 88-190, `fit2p` 25, all measured at the
flat `1e-8` baseline) earns a progressively looser bound — and since
loosening it also slows the *rate* new drift triggers accumulate, this
is a self-damping control loop, not an open-loop guess: a solve
escalates only as fast as its own residual growth actually demands.

#### 定数 XB_DRIFT_ESCALATION_STEP

Every this many drift-triggered refactorizations *within the same
solve*, [`XB_DRIFT_TOL`]'s own effective bound multiplies by
[`XB_DRIFT_ESCALATION_FACTOR`] (capped at [`XB_DRIFT_TOL_MAX`]) — see
that constant's own docs for why this is a per-solve escalation rather
than a static per-problem scale. `10` keeps every instance measured at
single-digit drift-refactor counts (the ones prior attempts broke)
entirely below the first step, while still letting a genuinely
pathological solve (hundreds of triggers at the flat bound) climb
through several steps before this cap's own `1e-4` ceiling.

#### 定数 XB_DRIFT_ESCALATION_FACTOR

Multiplier applied per [`XB_DRIFT_ESCALATION_STEP`] drift triggers.
`10` mirrors the *single* absolute-loosening step attempt 2 (this
constant's own docs) already measured in isolation (`1e-8` -> `1e-7`
fixed `maros`, broke `fit1p`) — the escalation ladder repeats that same,
already-characterized step size rather than inventing a new one, but
only after `XB_DRIFT_ESCALATION_STEP` proves the *current* solve is
actually the kind that benefits from it.

#### 定数 XB_DRIFT_TOL_MAX

Ceiling on the escalated [`XB_DRIFT_TOL`] — reuses `super::FT_RESIDUAL_TOL`'s
already-proven-safe order of magnitude (the classical method's own
absolute drift bound, `1e-4`) rather than letting escalation grow
unbounded into territory no measurement has ever validated.

#### 定数 PIVOT_ESCALATION_STEP

How many *numerically-caused* refactorizations this solve has to take
before its LU pivot threshold is escalated one step
(`sparse_lu::escalate_pivot_threshold`,
`docs/lu_comparison_enomoto_vs_highs.md` §2.4) — **`0`, i.e. the
escalation is off by default**, because it was measured and lost.

HiGHS raises `info_.factor_pivot_threshold` on a numerical failure and
this crate can too, but on NETLIB93 tightening the floor costs far more
in fill-in than it saves in refactorizations: at `10` (the value
[`XB_DRIFT_ESCALATION_STEP`]'s own ladder uses, and the one measured)
the 93-problem total went **+7.4%**, with `pilot87` +29.2% (6.50s ->
8.40s, reproducible across all three runs), `brandy` +67% and
`gfrd-pnc` +12.3% — three problems past the 10%-regression bar on their
own. The escalation fired on 7 of the 10 heaviest problems, because the
`x_B(M)` drift trigger alone reaches 10 on most of them (`pilot` 21,
`dfl001` 24), so it is the *ordinary* heavy solve that gets the `0.5`
floor `sparse_lu::STABILITY`'s own docs already measured as ~4% worse.
Raising this constant until only pathological solves qualify makes it
fire nowhere on NETLIB93 at all, which is not a measurable improvement
either — hence off, rather than retuned.

The mechanism is kept (and reachable via
`ENOMOTO_PIVOT_ESCALATION_STEP`, alongside `ENOMOTO_PIVOT_THRESHOLD`
for the floor itself) so that a future attempt — a smaller step than
`sparse_lu::PIVOT_THRESHOLD_FACTOR`'s doubling, or a trouble signal
narrower than the four below — can be A/B'd without re-plumbing it.

"Numerically caused" means the four triggers that fire because the
factorization stopped agreeing with the basis it stands for — a
rejected Forrest-Tomlin update, `x_B(M)` drift, `d` drift, and a pivot
grossly inconsistent with PRICE. It deliberately excludes the
*cost*-based triggers (eta-bump fill, `ft_max_updates`, the
deterministic CLOCK): those fire on schedule even on a perfectly
conditioned problem, so counting them would escalate `dfl001`'s
hundreds of routine refactorizations into fill-in it has no numerical
reason to pay for.

#### 定数 FT_MAX_UPDATES_FACTOR

Trigger (4) for this module — `super::FT_MAX_UPDATES`'s own equivalent
(an unconditional backstop against unbounded Forrest-Tomlin eta-chain
growth, independent of the fill-based trigger (3) above and the
`XB_CHECK_INTERVAL`/`XB_DRIFT_TOL` drift check), which this module never
had at all until now — `super::FT_MAX_UPDATES` itself is only ever read
from `super::solve_lp_dual_on`/`run_phase` (`grep` confirms no reference
here), so a pathological pivot sequence whose eta fill happens to stay
under trigger (3)'s own `FT_BUMP_LIMIT_FACTOR * m` budget indefinitely
(a very sparse basis, or one where each update's own fill stays small)
could accumulate Forrest-Tomlin updates without any hard ceiling.

**Sized adaptively to `m`, not copied as `super::FT_MAX_UPDATES`'s flat
`300`** — a flat value tuned against the classical method's own problem
mix would be wrong here by construction: this module already runs
noticeably longer streaks between refactorizations, on some instances
well past `super::FT_MAX_UPDATES` itself, before this trigger existed at
all. Confirmed by adding [`prof_phases::MAX_UPDATE_STREAK`] (a
`fetch_max` gauge of `lu.update_count()`, paying nothing beyond one
atomic op per pivot) and sweeping essentially every Netlib `.mps` file
available locally — not just the 73-problem, <=3000-variable subset the
rest of this crate's own benchmark methodology otherwise targets, since
calibrating a hard safety ceiling specifically wants the *widest*
available range of `m` and pivot-sequence shapes, including the larger
instances that benchmark excludes. The worst observed ratio
(`peak_streak / m`) was **not** the largest basis in the sweep — it was
`nesm` (`m=662`, peak streak `1090`, ratio `1.647`) — ahead of `scsd6`
(`1.395`), `scsd1` (`1.338`), `adlittle` (`1.732`, but `m=56` is small
enough [`FT_MAX_UPDATES_FLOOR`]'s own floor absorbs it), and `stocfor2`
(`m=2157`, peak streak `1665`, ratio `0.772` — the instance this
constant's very first draft was calibrated against, before the fuller
sweep found worse ratios elsewhere; kept in this history as a reminder
that a handful of hand-picked instances is not a substitute for sweeping
everything available). [`ft_max_updates`] scales with `m`
([`FT_MAX_UPDATES_FACTOR`] `* m`, floored at [`FT_MAX_UPDATES_FLOOR`] so
a tiny basis still gets at least the classical method's own
already-proven `300`) — at `nesm`'s own `m=662` this gives `1986`, a
`1.82x` margin over its own observed peak, comfortably wider than the
`1.21x` a smaller factor (`2.0`) left there. Every other instance in the
sweep has a lower ratio than `nesm`'s, so this margin is the binding one
crate-wide, not merely for one instance. Generous by design — this is
meant to sit as a rarely-firing safety net (mirroring
`super::FT_MAX_UPDATES`'s own documented role once tuned high enough —
see that constant's own docs), not a routine performance lever the way
trigger (3) is; `max_updates_fired=0` across every instance in the same
sweep (see [`prof_phases::REFACTOR_CAUSE_MAX_UPDATES`]) confirms this
trigger changes nothing about the current benchmark's own behavior —
its only job is bounding the *next* pathological instance that shows up.

`3.0` carries real margin above the worst case actually measured, not an
exhaustively swept optimum the way [`super::FT_BUMP_LIMIT_FACTOR`] was —
re-tune (sweeping *at least* as wide a problem set as the survey above,
not just the 73-problem subset) if
[`prof_phases::REFACTOR_CAUSE_MAX_UPDATES`] is ever observed firing
nonzero on a real instance, which would mean either the factor needs
raising further or a genuinely pathological low-fill/long-streak
instance has been found.

#### 定数 FT_MAX_UPDATES_FLOOR

Floor for [`ft_max_updates`] — never weaker than the classical method's
own already-proven-safe flat cap, regardless of how small `m` is.

#### 定数 SYNTH_CLOCK_FACTOR

Trigger (5): the deterministic, cost-based refactorization trigger
(`analysis/ft_refactor_trigger_20260922_040850.md` §5/§6) — this
module's replacement for that analysis's wall-clock
`ENOMOTO_SYNTH_CLOCK` prototype, using [`sparse_lu::FtLu::synth_tick`]'s
deterministic operation-count accumulator instead of `Instant::now()` so
the same solve always refactorizes at the same iterations (the
analysis's own §6 explicitly calls out replacing the wall-clock stand-in
with exactly this kind of counter before shipping it, precisely to avoid
making refactorization timing — and hence the whole pivot sequence —
depend on machine load/scheduling noise).

Mirrors HiGHS's own `HEkk::updateFactor` (`HEkk.cpp:3075-3090`,
`total_synthetic_tick_ >= build_synthetic_tick_ && update_count >= 50`):
once `update_count` reaches [`SYNTH_CLOCK_MIN_UPDATES`] *and* the
accumulated solve-side tick since the last refactorization reaches
`SYNTH_CLOCK_FACTOR * lu.build_tick()`, this basis is deemed to have
already "paid for" a fresh factorization in the FTRAN/BTRAN work spent
solving against the current (eta-chain-lengthened) one — see this
trigger's own analysis file, §2.3 in particular, for why that FTRAN/BTRAN
unit cost keeps climbing with chain length (the `R`-eta stage's own
gather structure can't skip zeros, so a longer chain means literally
more nonzero-multiply-adds every single solve).

**`SYNTH_CLOCK_FACTOR` calibration**: the wall-clock prototype
(`ENOMOTO_SYNTH_CLOCK`) found 2-4x optimal in *wall-clock* units, but a
tick built from [`sparse_lu::TICK_BUILD_M_COEF`]/[`sparse_lu::TICK_BUILD_LU_COEF`]
left at HiGHS's own values is **not** the same unit as wall-clock
seconds, so that factor doesn't carry over — re-swept from scratch here,
in tick units, over the same 24-problem set the analysis itself used
(`analysis/ft_refactor_trigger_20260922_040850.md` §5's own table).

A coarse sweep (`ENOMOTO_SYNTH_CLOCK_FACTOR` in `{1, 1.5, 2, 3, 4, 6, 8,
12, 16, 20, 24, 32, 48, 64, 100}`, one full 24-problem pass per value)
found the aggregate 24-problem total *non-monotonic* — individual
instances (`pilot87` worst, occasionally `dfl001`) are sensitive to
exactly where a refactorization lands (a changed pivot sequence can
resync onto a longer or shorter path than before; §5's own note that
"反復数の変化は...丸めが変わるため" already flags this), so a single
aggregate-total-minimizing value can hide a large regression on one
instance a small improvement on many others outweighs in the sum. `12`,
for instance, is a genuine cliff (`pilot87` alone balloons from ~10s to
~70s at that exact value, not measurement noise — confirmed
reproducible bit-for-bit given [`Self::tick`]'s own determinism) that a
coarser or finer grid could easily have stepped over in either
direction. `16` was chosen instead by the same per-problem regression
budget this trigger's own verification uses (no instance may regress
>10%): every one of the 24 problems is flat-to-improved at `16` except
`pilot87` (+7-9%, confirmed stable — not a cliff — at `10`/`14`/`16`/
`18`/`20` alike) and `dfl001` (-1.6%, i.e. not a regression at all) —
the two instances with by far the largest absolute runtime, so keeping
*both* comfortably inside the regression budget outweighed chasing a
marginally lower 24-problem aggregate at `20` (which flips that
trade-off: `dfl001` +5.1%, `pilot87` ~flat) or higher. The target
instances this trigger exists for (`stocfor2` -39%, `bnl2` -27%,
`80bau3b` -31%, `greenbea` -23%, `degen3` -24%, `d2q06c` -17%) are all
comfortably at or beyond the wall-clock prototype's own §5 numbers at
this value. See this crate's commit history around this trigger's
introduction for the full sweep's raw numbers if re-calibrating.

#### 定数 SYNTH_CLOCK_MIN_UPDATES

Same role as HiGHS's own `kSyntheticTickReinversionMinUpdateCount`
(`50`, `HEkk.h`) — a floor below which this trigger never fires
regardless of `synth_tick`, so a basis that has barely been updated at
all (where a stray large tick from a single unusually dense solve could
otherwise fire this trigger prematurely) always gets at least this many
Forrest-Tomlin updates first. Kept at HiGHS's own value: nothing in this
crate's own cost structure (unlike [`SYNTH_CLOCK_FACTOR`], which *does*
need re-deriving — see that constant's own docs) gives a reason to move
off HiGHS's number here, since this floor's only job is ruling out a
noisy false-positive on the *first few* updates, independent of either
side's own per-update cost.

#### 定数 D_DRIFT_TOL

Independent drift check for the incrementally-maintained `d` (reduced
costs), checked on the same [`XB_CHECK_INTERVAL`] cadence as
[`XB_DRIFT_TOL`] but against its own residual (`‖d - fresh_d‖` scaled by
`‖fresh_d‖`, [`fresh_d_into`]'s own recomputation), not `x_B(M)`'s.

Added after tracking down a real false `Infeasible` on Netlib `pilot4`:
`d` drifted from its true (BTRAN-recomputed) value by an amount that
reached the *millions* — not noise — for over 200 nonbasic columns by
the time chuzc1 found no eligible entering column and this loop
concluded (wrongly) that the row it had just selected was a genuine
Proposition 4.6(ii) infeasibility. Before this check, `d`'s only
correction was as a *side effect* of `x_B(M)`'s own drift/refactor
triggers (`fresh_d_into` is called there anyway once a refactor already
fires) — nothing ever measured `d`'s own drift directly, so a pivot
sequence that happened to keep `x_B(M)`'s residual under [`XB_DRIFT_TOL`]
and `try_update` succeeding could let `d`'s independent error compound
unchecked for as long as that held. Confirmed present but *harmless* on
the unmodified baseline too (a genuine, moderate-magnitude violation at
one `pilot4` iteration that never compounded before the next refactor
happened to clear it) — this check does not depend on, and was not
caused by, any experimental pivot-selection change; it closes a latent
gap in this loop's own numerical safety net that any sufficiently
unlucky pivot sequence could have hit.

#### 定数 D_GROSS_MISMATCH_REL_TOL

How far apart `alpha_q` (PRICE) and `alpha_full[r]` (FTRAN) may be,
relatively, before the entering pivot counts as "grossly inconsistent"
(its own call site's docs) rather than merely the ordinary floating-
point disagreement `super::UPDATE_VERIFY_TOL` (`1e-7`) already screens
for when `lu.update_count() > 0`. Sits far above `UPDATE_VERIFY_TOL`
deliberately: `0.5` still comfortably separates Netlib `pilot4`'s
`alpha_q ~ 3.4e-9` vs `alpha_full[r] ~ 1e-21` (a relative gap of
essentially `1.0`) from `bnl1`'s persistent, perfectly legitimate
`~2.4e-7` disagreement on a normal-magnitude (`~3.3e-3`) pivot — the
two Netlib instances that pinned this threshold's lower and upper
bounds respectively (confirmed via a full 73-problem sweep both ways:
tighter reproduced `perold`'s old refactor-storm pathology on `bnl1`
instead; this value reproduces neither).

#### 定数 X_B_SLOPE_NOISE

`x_B(M)`'s `M`-coefficients are exactly zero or of order one in exact
arithmetic; anything this small is accumulated LU/update noise. Left in,
`Affine1::cmp_lex`'s slope-first order lets it override a comfortably
feasible `base` and drives two-variable cycles (Netlib `greenbea`).

#### 定数 SLOPE_TOL

Absolute tolerance on an `M`-coefficient: stage A treats a slope
deviation as positive only above it, and the stage A -> B handoff counts
a basic `x^1_j` as sitting *on* its slope bound `l^1_j`/`u^1_j` (so that
bound survives into `l^B`/`u^B`) within it. Matches
[`Affine1::gt_zero`]'s own slope threshold, so the stage split draws the
line exactly where the lexicographic comparison it replaces did.

#### 定数 Z_SLOPE_TOL

How negative `z^1` (the slope of the optimal value `z(M) = z^0 + z^1 M`)
must be to count as `z^1 < 0` (`prop:trichotomy`). A small absolute
tolerance rather than `TOL`: `z^1` is a sum of (possibly many)
reduced-cost terms, so its floor scales with the problem's own cost
magnitudes, not with `TOL`'s coefficient-level tightness — matches this
crate's own precedent of using a looser, separate tolerance for
accumulated-magnitude checks (see `simplex.rs::PRIMAL_FEAS_TOL`'s own
docs for the same reasoning). Shared by stage A's early exit and
[`finish`]'s own unboundedness test so the two can never disagree.

## 疎 LU 分解 (src/simplex/lu.rs)
コード中にあった開発経緯・測定値・撤回した試みなどのコメントを移したもの。本文は元の英語のまま (重複のみ軽く整理)。

### src/simplex/lu.rs

#### モジュール冒頭 (//!)

- Degree-list implementation history: row/column degrees live in bucket arrays with O(1) bucket moves via a parallel position index (swap-to-last-then-pop on removal — the same pattern `factorize`'s earlier `active_rows` bookkeeping used). The column-major mirror is what makes the whole scheme actually sub-`O(m)` per step rather than just relocating the same cost: "which rows does eliminating column `pj` affect" is answered by that column's own live-row list directly (cost = that column's own current degree) instead of scanning every active row to test whether it still holds `pj`, and "how many rows still touch column `j`" is that list's length (O(1)) instead of a fresh full-matrix scan. Both the submatrix and its mirror are flat arrays ([`KernelMatrix`], HiGHS's own `HFactor` `mc_*`/`mr_*` layout), not `BTreeMap`/`BTreeSet` containers.
- **Bug history**: An earlier version of this file computed row/column degrees this way but then performed the actual elimination arithmetic *directly* in `factorize`'s main loop, ahead of a separate `eliminate_column` method that was supposed to update the bucket state — since that method detected "which rows changed" via `contains_key(&pj)`, and the earlier direct arithmetic had already removed `pj` from every affected row first, `eliminate_column` always found nothing to do. Bucket degrees then stayed frozen at their *initial* values for the rest of the factorization while the underlying matrix kept changing underneath them, which didn't corrupt the arithmetic (pivot values are always read fresh from `rows`) but could starve `find_best_pivot` of a candidate it should have found, surfacing as a spurious "singular" `None` on matrices that are not actually singular (confirmed: this crate's own HiGHS cross-check benchmark, which the prior, non-bucketed `factorize` solved without issue, started panicking at `n=2000` with exactly that message). The fix: elimination is a single method (`eliminate`) that does the arithmetic *and* the degree/bucket bookkeeping together, and a row being retired as a pivot removes it from every other column's live-row list too (not just its own pivot column's), so no column's degree can drift stale by continuing to count an inactive row.
- Per-pivot cost is `O(pivot column's degree)` for the elimination itself plus `O(fill touched)` for the resulting degree/`col_max_abs` refresh — though `find_best_pivot`'s bucket scan can still fall back to examining more candidates on a poorly-conditioned or unusually dense step; not a hard worst-case guarantee, just a much smaller constant than rescanning the whole active submatrix every step.
- Only FTRAN's entering-column solve gets the full Gilbert-Peierls sparse treatment — see `LuFactors::l_solve_sparse_into`'s history for why.

#### thread_local PIVOT_THRESHOLD

Thread-local rather than a field threaded through `factorize`'s half-dozen entry points (and their callers in `simplex.rs`, `extended_dual.rs`, `mip.rs`) because it is a *solve*-scoped setting in exactly the way HiGHS's own `info_.factor_pivot_threshold` is: one value, read once per factorization, written only by the simplex loop that owns the solve. Thread-local (not a `static`) keeps concurrent solves — `mip.rs` runs LP relaxations on rayon workers — from escalating each other's thresholds, which a shared global would do while also making both solves' pivot sequences depend on the interleaving. Every solve entry point calls `reset_pivot_threshold` before its first factorization, so a thread that ran a troublesome solve does not hand the escalated value to the next solve scheduled onto it.

#### 関数 pivot_threshold_base

`ENOMOTO_PIVOT_THRESHOLD` is how the A/B behind `STABILITY`'s own value is produced without a rebuild. Read from the environment once per process, not once per solve: a solve that re-read it would pay a `std::env::var` lookup inside the very loop this section is trying to speed up.

#### 関数 pivot_threshold

Read once per factorization, never per elimination step — a factorization that read it per step could see it change underneath itself only if the simplex loop ran concurrently with its own factorization, but reading it once also keeps the whole factorization's pivot sequence a function of one scalar, which is what makes a given solve reproducible.

#### 関数 escalate_pivot_threshold

This is `docs/lu_comparison_enomoto_vs_highs.md` §2.4's "loosen/tighten the stability floor when the problem is ill-conditioned", in HiGHS's own direction: a solve that keeps *failing* numerically (Forrest-Tomlin updates rejected, `x_B(M)`/`d` drifting away from the true basis, pivots grossly inconsistent with the factorization) is one whose factorizations are too permissive, so the floor goes **up**, buying stability with fill-in. Lowering it on trouble would be the wrong sign: it is exactly the marginal pivots a lower floor admits that produce the eta chains these triggers are catching.

Monotone within a solve, like HiGHS's `info_.factor_pivot_threshold`: nothing lowers it again short of `reset_pivot_threshold`. A ratchet that also relaxed would make "how many troublesome iterations ago" part of the pivot sequence, and the extra state buys nothing measurable — the ladder is one step wide.

**Nothing calls this by default.** Wiring it to the numerical-failure triggers cost +7.4% over NETLIB93; see `PIVOT_ESCALATION_STEP` and `analysis/pivot_threshold_colfixmax_20260922_154500.md` for the measurement, and `ENOMOTO_PIVOT_ESCALATION_STEP` to re-enable it.

#### 関数 pivot_search_limit

`0` restores the unbounded scan, which is how the A/B behind the constant's own value is produced. Read once per `MarkowitzState::new` (i.e. once per factorization), never per elimination step: the read is `find_best_pivot`'s own caller-side cost otherwise, paid `m` times per factorization, and an `std::env::var` lookup there would show up in the very measurement this gate exists to make.

#### 静的変数 PROF_TOTAL_STEPS / PROF_TRIVIAL_STEPS

Measurement counters for the "should `factorize` triangularize `A_B` into a trivial part plus a smaller Markowitz bump before factoring, the way production codes like HiGHS do" question, read back by `simplex.rs`'s `ENOMOTO_PROF_TRIANGULAR`-gated diagnostic. Answered by measurement rather than by adding the pre-pass speculatively: on every Netlib instance checked (`ganges`, `ship12s`, `stocfor2`, `fit1p`), `find_best_pivot`'s bucket-based early exit already resolves 90-100% of pivots as score-0 "trivial" ones, and cumulative time inside `find_best_pivot` across the *entire* solve was under 0.2% of total solve time in every case — the pivot *search* was never the bottleneck a dedicated triangularization pre-pass would speed up, so one was not added. Kept as a live diagnostic (not deleted) in case a future problem shape changes that picture — and it did: the "under 0.2%" figure above holds only for the four small instances it was measured on. Re-measured across the whole set for `PIVOT_SEARCH_LIMIT`, `dfl001` spent 2.96s of its 22.0s solve (13%) inside `find_best_pivot`, at an average scan width of 261 candidate columns per elimination step — the search *was* a real cost there, just not on problems small enough for the original sample. A triangularization pre-pass still isn't what that calls for (the bound in `PIVOT_SEARCH_LIMIT` addresses it directly, taking the same problem's scan to 0.22s), but the 0.2% claim should not be quoted as if it covered the large instances.

#### 静的変数 PROF_BUCKET_SCAN_NS

The step/candidate counters around it are always kept, accumulated per factorization and flushed once from `MarkowitzState`'s `Drop`.

#### 静的変数 PROF_DENSE_FALLBACK_STEPS

A direct measurement of how often the dense-column-avoidance heuristic in `factorize` actually gets exercised (as opposed to every dense column simply never coming up as a candidate at all, in which case this stays at `0` and the heuristic is a no-op for that problem).

#### 静的変数 PROF_SEARCH_LIMIT_STEPS / PROF_SEARCH_CANDIDATES

`PROF_SEARCH_LIMIT_STEPS` counts early returns because of `PIVOT_SEARCH_LIMIT` (as opposed to the score-0 exit, the per-degree-level `merit_limit` exit, or a full scan) — the direct measurement of how often the bound is exercised at all, without which a flat benchmark result can't be told apart from a no-op. `PROF_SEARCH_CANDIDATES` is the quantity `PIVOT_SEARCH_LIMIT` bounds per call; read against `PROF_TOTAL_STEPS` it gives the average scan width per step, which is what the bound is supposed to move.

#### 静的変数 PROF_PIVOT_ESCALATIONS

Without this, a flat benchmark on the §2.4 escalation can't be told apart from one where the ladder never fired at all.

#### 静的変数 PROF_COLMAX_RESCAN_ENTRIES

Entries `ensure_col_max_abs` walked to un-stale the columns `find_best_pivot` actually read — the total work an incremental `colFixMax` (`docs/lu_comparison_enomoto_vs_highs.md` §2.4) could have removed, and the reason removing it lost: since §2.5's `PIVOT_SEARCH_LIMIT` bounds a single search to 8 candidate columns, this is already a small fraction of the per-entry bookkeeping such a scheme costs in `eliminate` (measured in `analysis/pivot_threshold_colfixmax_20260922_154500.md` §2). Counted per rescan, not per touched column, so it stays off the elimination loop's own path.

Since `find_best_pivot` recomputes a stale max only when some entry of the column has already passed the Markowitz-score filter (see the lazy-`col_max_abs` note there; `ENOMOTO_LU_LAZY_COLMAX=0` restores the eager rescan), this counts only the rescans that were actually needed: `pilot87` 14.2M -> 9.2M entries, `d2q06c` 258K -> 223K, same pivots.

#### 構造体 KernelMatrix

Flat, HiGHS-`HFactor`-style storage for the active submatrix that Markowitz elimination works on — the replacement for the `Vec<BTreeMap<usize, f64>>` (rows) + `Vec<BTreeSet<usize>>` (column mirror) pair `MarkowitzState` used to hold directly, and the item `docs/lu_comparison_enomoto_vs_highs.md` §3.1 flagged as the largest remaining structural gap against HiGHS's own kernel (`mc_*`/`mr_*` flat arrays with in-place insert/delete, against tree nodes scattered across the heap and an `O(log d)` traversal per element touched).

Layout mirrors HiGHS's `mc_start`/`mc_space`/`mc_count` + `mr_start`/`mr_space`/`mr_count` pattern with the two axes swapped — this crate's elimination is row-oriented (it scatters the pivot *row* into every affected row), where HiGHS's is column-oriented, so the *values* live row-major here and the index-only mirror is the column one. Column mirror indices are `u32`: two rows per cache line's worth of what `usize` would cost, and the ascending-degree bucket scan in `find_best_pivot` reads these runs end to end. The mirror only answers "which rows are live in column `j`", exactly as `col_rows` did.

Both runs are kept *sorted*, rather than taking HiGHS's cheaper swap-with-last unordered sets. That is a deliberate extra cost — a `copy_within` over a contiguous, usually single-digit-length run, still far cheaper than the tree traversal it replaces — and it buys exact behavioural equivalence with the ordered containers it replaces: `find_best_pivot` resolves Markowitz-score *and* pivot-magnitude ties by first-encountered, `eliminate` emits its `L` multipliers and refreshes touched columns in iteration order, and LP basis matrices are full of exactly-tied `±1` coefficients. An unordered mirror would therefore silently select different pivots on real Netlib instances, changing the factorization, the iteration counts, and hence what a before/after benchmark of *this* change is actually measuring.

- Field `row_idx`/`row_val`: Row runs, structure-of-arrays. Splitting the `(usize, f64)` pairs this held before means a column lookup (`row_get`, run ~12M times per `pilot87` solve by `find_best_pivot`'s lazy `col_max_abs` rescans) and the index side of `eliminate`'s scatter loop stream 4 bytes per entry instead of 16.

#### 関数 KernelMatrix::new

- Capacity, not length: the reserve (`2 * total + 64`, now `KERNEL_RESERVE_MULT`/`KERNEL_RESERVE_EXTRA`) is here so the relocations (`ensure_row_cap`'s, later) stay `resize` inside one allocation instead of repeatedly reallocating and copying the whole buffer. Nothing is *initialized* beyond what is actually written.
- Stable sort by column, then accumulate each duplicate run in input order and drop exact zeros — bit-for-bit what the `*entry(j).or_insert(0.0) += v` + `retain(|_, v| *v != 0.0)` construction this replaces produced, summation order of repeated coordinates included.
- No up-front slack (`cap == len`): a row only ever needs to grow when the merge in `eliminate` leaves it *net* longer, and the pivot column's own entry always leaves at the same time, so one fill-in still fits in place and only two or more relocate. Pre-padding every row instead cost a memset proportional to the padding on *every* refactorization, including for the many rows that never take fill at all — worst of all on a near-slack basis, where `nnz ~= m` makes a flat few-entries-per-row pad several times the size of the real data. `ensure_row_cap` doubles from here, so a row that keeps taking fill still relocates `O(log)` times, not once per insertion.

#### 関数 KernelMatrix::row_get / col_insert / col_remove

- `row_get` is the direct stand-in for `rows[i].get(&j)`.
- `col_insert`: `eliminate` walks its affected rows in ascending order, so the insertion point is typically at or near the run's tail and the shift is short.
- `col_remove` is a no-op when absent, matching `BTreeSet::remove`'s own tolerance.

#### 構造体 ElimScratch

Instead of allocating a fresh `Vec`/`BTreeSet` per step.

#### 構造体 MarkowitzState

- Field `col_max_abs_dirty` history: Most columns `eliminate` dirties get dirtied again by a later elimination step before `find_best_pivot` ever visits them (a column's bucket position, which *is* updated eagerly by `update_col_degree`, is what determines when that happens), so eagerly recomputing every dirtied column's max was mostly wasted work — up to 75% of it, measured on Netlib `greenbea`.
  Marking, rather than maintaining, is also what `docs/lu_comparison_enomoto_vs_highs.md` §2.4's incremental `colFixMax` was measured against and beat. That variant kept `col_max_abs[j]` exact through `eliminate` — raise it on a fill-in or a growing value, mark stale only when the entry that *was* the max shrank or left — which dropped the stale fraction to 0.1-6% of touched columns and left every pivot choice bit-identical. It still lost, by 2.8% over NETLIB93: since §2.5's `PIVOT_SEARCH_LIMIT` bounds one search to 8 candidate columns, the rescans it removed were already small (`pilot87`: 1.9M entries) against the per-entry bookkeeping it added in the merge loop (61.5M updates, each a scattered read-modify-write into an `m`-sized array). See `analysis/pivot_threshold_colfixmax_20260922_154500.md` §2.
- Field `initially_dense`: fixed at construction time and never updated, deliberately: a truly dense column's *current* degree keeps shrinking as unrelated rows get eliminated as pivots for *other*, sparser columns (each such row leaving the basis removes it from every column's live list, including this one's) — dropping into a low bucket only because its rows happened to get cannibalized elsewhere, not because it stopped being structurally dense. Thresholding on the live, shrinking degree would let `find_best_pivot`'s ordinary ascending-bucket scan pick such a column early anyway, right when it looks artificially sparse — exactly the case this field exists to still catch. A pivot on a column with `d` remaining active rows scatters the entire pivot row's pattern into all `d` of them in one step (`eliminate`'s `affected` list), so pivoting on a column that is dense *by original structure* — even at a reduced current degree — is still the single most expensive kind of step Markowitz pivoting can take.
- Field `search_limit`: `0` means "unbounded", the pre-§2.5 behaviour.
- Field `threshold`: this factorization's whole pivot sequence is deliberately a function of one scalar captured at its start, rather than of a value the simplex loop could raise part-way through.
- Field `prof_colmax_rescan_entries`: an `AtomicUsize::fetch_add` per rescan would be a locked read-modify-write on the factorization's own path, and would make two threads factorizing at once contend on one cache line.
- Field `row_singleton_rel` (`ENOMOTO_LU_ROW_SINGLETON`): Measured motive: numerically rejected row singletons (they fail the `0.25` threshold) persist across many steps and every search keeps paying for the columns in front of them. `rel = 0` is HiGHS's own rule (no threshold on singletons). A row singleton's pivot row has no other active entry, so it causes no fill and no update of the active submatrix; its only numerical cost is the size of the `L` multipliers `a_kj / v`. Never applied in `factorize_bordered`'s sparse phase (reset right after `MarkowitzState::new` there): there the row's border entries *are* updated, through the Schur complement, by exactly those multipliers — measured as a wrong `fit2p` objective (`-8.9e117`) when it was.
- Field `row_search` (`ENOMOTO_PIVOT_ROW_SEARCH`, B2(b)): Short rows find small Markowitz scores early, so the per-level exit `best_score <= c^2` fires sooner on matrices whose columns are short but whose rows are long (`dfl001`). A long row costs a `col_max_abs` rescan for most of its columns, which on a matrix with a dense tail (`pilot87`) outweighs what the search saves.

#### thread_local BUCKET_POOL

So a refactorization does not re-allocate `2(m+1)` bucket headers and the buckets' own buffers every time.

#### 関数 MarkowitzState::refresh_column / ensure_col_max_abs

Marks `col_max_abs[j]` stale rather than recomputing it here; see `col_max_abs_dirty`'s history for why, including why the incremental alternative (`docs/lu_comparison_enomoto_vs_highs.md` §2.4's `colFixMax`) was measured and rejected. `ensure_col_max_abs` is called from `find_best_pivot` right before it reads `col_max_abs[j]`, the one place that value's currency actually matters.

#### 関数 MarkowitzState::find_best_pivot

- Only that column's actual active rows (via the column mirror, not every row at that row-degree) are examined — this is the other half (alongside `eliminate`'s use of the same mirror) of what keeps the search from degrading into a full active-submatrix scan. The per-degree-level early exit is a standard practical relaxation (as in production Markowitz implementations): it does not guarantee the globally minimal Markowitz count, only that no further search will find something clearly better — finding the exact minimum every step is itself more expensive than the fill-in it would save.
- `skip_dense`: `factorize`'s caller tries this first and only falls back to a second, unrestricted call if it finds nothing, so a truly-required dense pivot (or a genuinely singular matrix) is still handled correctly, just not preferred.
- `PIVOT_SEARCH_LIMIT` — unlike the per-degree-level exit — can fire part-way *through* a bucket, and so is what actually bounds a single call's cost when one degree level holds hundreds of columns.
- Timing only under profiling gates: two `Instant::now()` calls per elimination step are otherwise pure overhead on the hot path.
- Row singleton path: opt-in, path-changing experiment, HiGHS `buildKernel` step 1.2-style.
- Buckets never hold a used column: `factorize` removes the pivot column from its bucket in the same step it marks it used, and `update_col_degree` refuses to re-insert one. Bucket membership only ever changes via `update_col_degree`/`remove_from_bucket_col`, never from inside `find_best_pivot`.
- Lazy `col_max_abs`: `col_max_abs[j]` is only ever read to form `min_pivot`, and `min_pivot` is only ever read for an entry that has already passed the Markowitz-score filter — so a stale max is recomputed lazily, at the first such entry, rather than up front for every column the scan visits. Most visited columns never produce one (their rows are all too long to beat `best_score`), and for those the rescan — a `row_get` per column entry — was pure waste. `min_pivot` is the same product of the same two numbers either way (HiGHS's `mc_min_pivot[j] = max_value * pivot_threshold`, §2.4), so every comparison — and hence the chosen pivot — is unchanged.
- Score filter skip: this is the vast majority on a matrix with heavy fill-in.
- The search limit is checked after this column's own scan (never before it), so the limit bounds how many columns are examined rather than cutting one short mid-way: the `best` a truncated column produced would otherwise depend on `col_rows`' iteration order in a way the unbounded scan's doesn't.
- Profiling: accumulated in plain fields and flushed to the shared atomics once per factorization (`Drop`) rather than with three or four locked read-modify-writes per elimination step.

#### 関数 MarkowitzState::eliminate

- Splitting arithmetic and bookkeeping into separate steps (as an earlier version of this file did) is unsound: bookkeeping keyed off "did this row still contain `pj`" only works if it runs *before* `pj` is actually removed.
- Each affected row is rewritten by a **single sorted merge** of its own run against `pivot_row_snapshot` (both ascending by column), rather than by one keyed lookup per pivot-row entry: with the `BTreeMap` rows this replaced, this inner loop — the hottest in the whole factorization, run once per `(affected row, pivot-row entry)` pair, every elimination step — cost `O(d_p log d_i)` tree descents into scattered heap nodes; the merge costs `O(d_i + d_p)` over two contiguous, sequentially-read runs and one sequentially-written one. That is `docs/lu_comparison_enomoto_vs_highs.md` §3.1's point (HiGHS's `mc_*`/`mr_*` flat arrays against this crate's tree nodes) applied to the one loop where it matters most.
- The common path works HiGHS-style off a dense scatter of the pivot row (`ElimScratch::wval`) instead of a two-pointer merge: with no data-dependent branch per entry — the merge mispredicted on nearly every interleaving of the two patterns. Values, row order and every degree/bucket update are exactly the merge's, so the factorization is bit-identical.
- No per-entry column "touched" bookkeeping: every column whose degree or values this step can change is a column of the pivot row (an update or a fill-in lands only there), and the pivot row is retired from all of those columns anyway, so refreshing the pivot row's columns in ascending order is exactly the sorted, deduplicated touched set the per-entry stamping used to build.

#### 構造体 GpScratch

One instance lives for as long as its caller's own dedicated sparse-solve buffer does (`solve_lp_dual_on` creates one, alongside a `z` buffer used *only* for this path — never shared with a plain `FtLu::solve_into` call's own `scratch`, per `FtLu::solve_sparse_into`'s own docs on why that separation matters — before the pivot loop starts, and reuses both every FTRAN).

`visited` history: It was a hand-rolled `Vec<u32>` plus a bare `epoch += 1` until that trick was consolidated into `crate::sparse`; the bare increment had no wraparound guard, so after 2^32 calls a stale stamp would have read as a live mark and silently truncated a reach set — i.e. produced a wrong FTRAN. `EpochMarks::begin` handles it. `stack`: iterative, not recursive — this crate's basis matrices can have `m` in the low thousands, deep enough that a recursive DFS risks a real stack overflow on a long dependency chain.

#### 構造体 LuFactors

- Field `l_col`: Stored as a `crate::sparse::CscMat` — one flat `(index, value)` buffer plus offsets, the same layout `simplex.rs`'s `StdForm` uses for the frozen coefficient matrix, on the same reasoning: `L` never changes once a refactorization builds it, and it is then read on every FTRAN/BTRAN's `L`-stage for the rest of that basis's life.
  **This is the second attempt, and the first one that measured as a win.** The first flattened a finished `Vec<Vec<(usize, f64)>>` into the compressed form as a post-pass, and a controlled A/B showed a consistent small regression on every instance that moved at all (`scsd8` +2.1%, `25fv47` +1.8%, `stocfor2` +4.0%, `fit1p` +3.2%, `degen3`/`pilotnov` flat, nothing faster). Its own post-mortem identified the reason and named the fix: the post-pass *keeps* building the `m` small per-column `Vec`s it was meant to remove and then adds an `O(nnz)` copy on top, so it paid the compressed form's cost — two offset reads per column access, against `Vec<Vec>`'s single pointer hop to an already-known `(ptr, len)` — while buying none of its benefit.
  `crate::sparse::CscBuilder` is that fix. Every one of this file's factorizations already emits `L`'s columns in ascending step order (left-looking elimination produces column `s` complete at step `s`), so the flat buffer can be appended to directly, with the column boundary recorded wherever the buffer has reached: no counting pass, no per-column `Vec`, and no copy. What is left is a strict improvement at build time (two allocations for the whole of `L` instead of `m + 1`) plus contiguous entries for `l_solve_into`'s own sequential `for s in 0..m` sweep to prefetch through.
- Field `u_row`: flattening it would cost the same construction work for no repeated-read benefit.
- Field `l_row`: This is HiGHS's own `lr_start/lr_index/lr_value` (`HFactor.h`, built by `buildFinish()` right beside the column-major `l_start/l_index/l_value`), and it exists for exactly the reason HiGHS builds it: `L^{-T}` (BTRAN's tail) is a *gather* when read through the column-major `l_col` — step `s` reads one `w[row_step]` per `l_col[s]` entry, so no single value's zero-ness makes the step skippable (Hall & McKinnon 2000 §4.4's own observation, which `l_transpose_solve_into`'s pre-`l_row` form was stuck with) — but the very same triangular solve becomes a *scatter* when read through this mirror: step `s` multiplies the single value `w[s]` into every `l_row.row(s)` entry, so `w[s] == 0.0` makes the whole step a provable no-op, exactly the skip `l_solve_into`/`u_solve_into` already have in the forward direction. Flat (`CsrMat`: two allocations, offsets + entries), built directly by `CscMat::to_csr`'s counting sort (one pass to size each row's slice, one to fill it), with no intermediate `Vec<Vec<...>>` on either side.

#### 関数 factorize_dense_faer

See `DENSE_INPUT_FRACTION`'s history for why this exists instead of running Markowitz on an already-dense matrix.

#### 関数 debug_print_block_sizes

Throwaway diagnostic, not wired into any production path: measures what block-size distribution a Dulmage-Mendelsohn SCC decomposition of *this* refactorization's basis matrix would actually have, to check a specific hypothesis about the previously-reverted block-triangularized `factorize` (see `factorize`'s history) — namely, whether the blocks it would find are mostly tiny (say <=10 or <=50 rows), which would matter for a proposal to special-case small blocks with a dense/product-form solve instead of the general sparse Forrest-Tomlin machinery.

#### 関数 detect_border_columns

The same "near-fully-dense trend/regression column" shape `MarkowitzState::initially_dense` already detects internally, exposed here as a free function so `factorize`'s routing decision can check it before paying for a `MarkowitzState` at all — this is the only extra cost non-bordered instances pay: one `O(nnz)` degree pass, measured (see `BORDER_MAX_FRACTION`'s history) to be cheap enough to run unconditionally rather than gated behind a flag.

#### 関数 factorize_diagonal

`simplex.rs`'s initial-basis call sites use this instead of paying for pivot selection, fill-in bookkeeping, and border/dense-input detection on a matrix that has nothing for any of that to do. Shape check first, with no allocation: every mid-solve refactorization tries this and almost always fails, and building `u_row` row by row until the first non-diagonal row paid one small allocation per leading diagonal row for nothing.

#### 静的変数 PROF_REBUILD_*

Read back by the `ENOMOTO_PROF_PHASES_EXT` diagnostic: a rejected attempt is pure overhead paid on top of the full Markowitz factorization that follows, so the accepted/attempted ratio is what decides whether the reuse pays for itself. `PROF_REBUILD_ROW_REPICKS` is bounded below by the number of basis columns the Forrest-Tomlin updates replaced since the order was recorded, and is the reason the row order cannot simply be replayed the way the column order can. `PROF_REBUILD_ACCEPTED_NNZ`/`PROF_FULL_NNZ`/`PROF_FULL_COUNT`: the diagnostic behind "is a reused order producing factors every later FTRAN/BTRAN then pays for".

#### 関数 reuse_fill_limit / reuse_pivot_order_enabled

`ENOMOTO_REUSE_FILL_LIMIT` lets the one number be re-tuned against the Netlib set without a rebuild — and, more to the point, flipped *within one process* for an A/B. `ENOMOTO_REUSE_PIVOT_ORDER=0` exists so an A/B of this feature can flip it *within one process* — per `analysis/ftran_density_gate_20260922_062832.md` §4.1, this box's per-problem run-to-run spread across separate processes reaches 4x, far wider than the effect being measured. Read once per refactorization (a handful of times per solve), never per iteration.

#### 関数 factorize_reusing

This is this crate's counterpart to HiGHS's `HFactor::build()` trying `rebuild()` (`util/HFactorRefactor.cpp`) before `buildSimple()` + `buildKernel()`, named as gap §2.2 in `docs/lu_comparison_enomoto_vs_highs.md`: a mid-solve refactorization factorizes a basis that differs from the last factorized one only by the columns the Forrest-Tomlin updates since then replaced, so the order Markowitz chose last time is usually still a good order — and *applying a known order* costs only the elimination's own arithmetic, with none of the search, degree bookkeeping, or active-submatrix maintenance (`MarkowitzState`'s `BTreeMap`/`BTreeSet` churn) that choosing one costs.

- Border columns/dense test computed once rather than recomputed by `wants_bordered` and again by `factorize` (each an `O(nnz)` pass).
- A dense input goes to `factorize_dense_faer` regardless of any pivot order, and the bordered path wants its own ordering — reuse targets the ordinary sparse Markowitz case, which is every mid-solve refactorization on a real Netlib basis.
- Backoff: A rejected attempt is wasted work on top of the full factorization that follows it, and rejections cluster: the basis that produced one (too much fill under the recorded column order, or a numerically spent order) is usually still producing them a few refactorizations later. So back off exponentially — 2, 4, 8, ... refactorizations left alone, capped at `REUSE_MAX_BACKOFF` — and reset to zero on the first acceptance, which is what keeps a problem where reuse *does* work paying nothing for this.

#### 関数 wants_bordered

Reuse must not take a `fit1p`/`fit2p`-shaped basis: the bordered path's whole point is to keep ~20-25 near-dense "trend" columns *out* of the sparse elimination entirely, and a plain left-looking pass over the order it produced scatters exactly those columns back through every step — measured as `fit2p` +6.4% at a 1.1 fill limit and +16.3% at 1.25, against roughly flat everywhere else, which is what sent this gate in.

#### 関数 factorize_reusing_order

- Left-looking: Nothing here searches for *sparsity*, and nothing maintains an active submatrix; per-step cost is the elimination arithmetic plus the reach-set heap, both bounded by the factors' own nonzero count.
- **Why only the column order is replayed, not the row order.** HiGHS's own `rebuild()` replays both (`refactor_info_.pivot_row` / `pivot_var`) and gives up — rank deficiency, full rebuild — the moment a recorded pivot row's entry is too small. That is affordable *there* because HiGHS only ever sets `refactor_info_.use` for a hot start (`HEkk::setNlaRefactorInfo`), i.e. when re-factorizing the very basis the order was recorded from, where the recorded rows trivially still work. Replaying both orders across a *changed* basis was implemented here first and measured: it is rejected essentially always (Netlib `25fv47` 0/26 attempts, `degen3` 0/7, `pilot` 0/30, `fit2p` 0/32, `greenbea` 1/28), and the rejections are overwhelmingly "the recorded pivot row is numerically *empty*" (`fail zero`, not `fail stability`) — which is exactly what a replaced basis column looks like: the entering column has no reason whatsoever to be nonzero at the row that was pivotal for the column that left. The column order is what Markowitz's fill-minimization actually encodes; the row assignment is a numerical choice, and re-making it per step (partial pivoting: take the largest remaining entry) costs one pass over the column that has already been computed.
- Threshold read once: this path reuses the previous factorization's *column* order but still picks each pivot row under the same threshold test, so an escalated threshold has to reach it too (a rebuild that kept the old, looser floor would quietly undo the escalation for as long as the pivot order keeps being reusable).
- Column-major copy: the same shape `CscMat::from_rows` builds, kept local because this one is indexed by *basis slot* and thrown away when the factorization is done.
- `row_remaining`: Maintained in `O(nnz)` total by decrementing a column's rows as that column is consumed, and used only to break the tie among numerically acceptable rows when the recorded one is unusable: with the column order fixed, the row choice is all that is left to keep fill down, and taking the absolutely largest entry (plain partial pivoting) ignores sparsity entirely.
- Forward solve: ascending step order is a valid topological order — the same property `l_solve_sparse_into` relies on, reached here with a heap rather than a DFS because the graph is still being built.
- Row re-pick: The recorded row is gone (a basis column the Forrest-Tomlin updates replaced leaves its old pivot row numerically empty here). The fewest-entries rule is the surviving half of a Markowitz count once the column is fixed.

#### 関数 factorize (旧 doc コメント中の履歴: Dulmage-Mendelsohn 分解の試行 2 件)

(These two paragraphs were originally attached as doc comments to `params::lu::DENSE_INPUT_FRACTION` / `BORDER_MAX_FRACTION` after the constant move, but describe `factorize`.)

**A Dulmage-Mendelsohn block-triangularized variant of this function was implemented, thoroughly validated, and measured — then reverted**: rows were partitioned into strongly-connected blocks (via bipartite matching + Tarjan SCC, `crate::graph::dulmage_mendelsohn_blocks_topological`, which remains implemented and tested for a possible future, more targeted revisit) in topological order, each factorized independently, then reassembled via the block-LU identity `U_ij = L_i^{-1} A_ij` for "spillover" entries outside a block's own matched columns (`L` itself stays exactly block-diagonal). Implementation correctness was confirmed via unit tests (including one that caught a real bug: an initial version copied spillover entries unchanged, which is only valid when the emitting block's own `L` is trivial/identity — true for singleton blocks, which is why singleton-only spillover tests passed by coincidence before the fix) and zero objective mismatches across the full 73-problem Netlib benchmark.

**But it measured as a net ~4% aggregate regression** in a controlled back-to-back A/B (same machine, same run, only the feature toggled): dramatic wins on a few instances with genuine block-angular structure (`fit1p` -44%, `wood1p` -17%, `scsd8` -10%, `sierra`/`sctap3`/`scrs8` a few percent) were outweighed by a broad ~10-25% tax on most other medium/large instances (`grow15` +25%, `bnl1` +18%, `modszk1` +17%, `perold` +16%, `25fv47` +16%, `stocfor2` +14%, `pilotnov` +13%, `ganges` +11%) — paying bipartite-matching-plus-SCC cost on *every* refactorization, whether or not it finds anything worth exploiting. Two cheap pre-gating heuristics were tried to avoid paying that cost on instances unlikely to benefit, and both failed: (1) whether `presolve::redundancy`'s own equality-row block decomposition found structure — `ganges` decomposes beautifully there (1053 blocks, a 1% bump) yet was still a net loss here, since the *basis* matrix (all rows, reshuffled by every pivot) doesn't share the *equality system*'s (static, presolve-time-only) structure; (2) the *basis* matrix's own bump size at the first real refactorization — `stocfor2` and `ganges` again showed excellent bump ratios (0.2-1.3%, as good as or better than the actual winners) yet remained net losses, showing the fixed decomposition cost itself, not just a poor decomposition outcome, was the problem. This mirrors HiGHS's own architecture: `HFactor::buildSimple()` peels off trivial (degree-1/logical) pivots via a cheap `O(nnz)` sweep with no bipartite matching at all, leaving full Markowitz elimination (`buildKernel()`) for only the remaining kernel — this file's own bucket-based `find_best_pivot` already gets that same cheap benefit for free (confirmed earlier via `PROF_TOTAL_STEPS`/`PROF_TRIVIAL_STEPS` showing 90-100% of pivots already resolve trivially), so the *additional*, much more expensive structure genuine Dulmage-Mendelsohn decomposition can find beyond that cheap peeling isn't reliably worth its own cost. Fully reverted; see the project history around this doc comment's own commit for the full numbers if revisiting.

**A second, "peel trivial pivots then Dulmage-Mendelsohn-decompose only the remaining kernel" variant of block triangularization was also implemented, tested, and measured — then reverted.** This directly followed up the first attempt, on the hypothesis that peeling first (mirroring HiGHS's own `buildSimple()`/`buildKernel()` split) would fix that attempt's "pays matching+SCC cost on every refactorization regardless of payoff" problem by shrinking the kernel matching+SCC actually runs on. It did not: full 73-problem Netlib A/B showed a **net ~37% aggregate regression** — far worse than the first attempt's ~4%, and a regression on `fit1p` specifically (+80%), the exact instance this was meant to speed up. Root cause, confirmed by direct instrumentation: `fit1p`'s kernel (post-peel) is a single irreducible ~20-row SCC block every time, so the decomposition gate *always* rejects it and falls back to a from-scratch `factorize_flat_markowitz` call — meaning the (redundant) peel work is paid twice, for zero benefit, every refactorization. Worse, the underlying premise turned out wrong: `fit1p`'s real cost was never a large interleaved non-trivial block in the first place. `eliminate`'s cost is `O(col_rows[pj].len())` (the pivot *column*'s remaining active rows) times the pivot row's own snapshot size — a pivot with Markowitz score exactly `0` (row degree `1`, the "trivial" case `PROF_TRIVIAL_STEPS` counts) is only free when its *column*'s degree is also small; a degree-1 *row* whose sole entry sits in an otherwise-still-dense "hub" column is scored as trivial yet costs `O(hub column's current degree)` to eliminate (every other row sharing that column must be updated). `fit1p`'s basis apparently has exactly this shape — many row-degree-1 pivots landing on a handful of not-yet-thinned dense columns — which no SCC/block decomposition addresses, since those rows don't form a separable block with the hub column at all. Fully reverted (including the two dedicated unit tests that validated its spillover-reassembly correctness, which was never in question — the numerics were right, just not worth what they cost). See the project history around this comment's own commit for the full A/B numbers and the `ENOMOTO_DEBUG_BLOCK_TRIANGULAR` trace output that pinned down the root cause, if revisiting; `debug_print_block_sizes` (`ENOMOTO_DEBUG_BLOCK_SIZES`) and the `ENOMOTO_DEBUG_ELIMINATE_COST` timer remain as live diagnostics either attempt's numbers came from.

#### 関数 factorize_routed

Tried *before* checking `is_dense_input`, deliberately: the measured crossover (see `BORDER_MAX_FRACTION`'s history) sits around `k/m ~= 0.5`, well past `is_dense_input`'s own 25%-of-`m^2` overall-density gate — a border-heavy input can easily cross that overall gate on the border columns' own density alone while `k/m` is still comfortably under `BORDER_MAX_FRACTION`, and in exactly that range `factorize_bordered` beats `factorize_dense_faer` too (not just plain Markowitz), so gating this attempt on `!is_dense_input` would give up a real win.

#### 関数 factorize_flat_markowitz_routed

Prefer a non-dense pivot column whenever one exists: avoiding a dense pivot column matters far more than the score it happens to carry at the moment it's chosen (see `MarkowitzState::initially_dense`). `pivot_row_snapshot` is one buffer for the whole factorization, not a fresh `Vec` per elimination step. `l_entries` is already grouped by `pivot_step` in ascending order — the elimination loop emits step `s`'s whole `L` column before moving to step `s + 1` — so `L` can be appended straight into its final compressed buffer, with no counting pass and no intermediate per-column `Vec`s.

#### 関数 factorize_bordered

**Why this exists**: `fit1p`-shaped Netlib instances have ~20-25 columns nonzero in essentially every row (see `DENSE_COL_FRACTION`'s history). The ordinary Markowitz path already defers pivoting *on* these columns as long as possible (`MarkowitzState::initially_dense`), but every ordinary elimination step whose pivot row still carries one of these columns' entries scatters them into every row `eliminate` touches anyway — measured (`ENOMOTO_DEBUG_ELIMINATE_COST`) as the actual cost driver behind `fit1p`'s refactorizations (average row fill climbing from `1.0` at the initial all-slack basis to `~10` a few refactorizations later, each one costing several milliseconds despite `m` only being in the hundreds). Excluding these columns from the sparse phase's own bookkeeping entirely (rather than merely deprioritizing them as pivot targets) removes that scatter cost outright; the algebra it defers is applied once, in bulk, via the classic bordered-block-diagonal LU identity.

`L_DS` (the sparse phase's own elimination multipliers for *every* affected row, border rows included — free, already computed as a side effect of the ordinary elimination). `U_SD` forward solve is structurally identical to `LuFactors::l_solve_into`, just against the in-progress `L_SS` rather than a finished `LuFactors`. The Schur complement reuses the exact same dense path already used for a globally-dense input, just at the `k`-sized scale this bordering was meant to shrink the problem down to. Falling back is exactly as the dense-column-avoidance fallback in `factorize_flat_markowitz` already does for its own `skip_dense` retry; the stuck case is a border column genuinely required as a pivot before all `m - k` sparse columns are resolved.

#### 関数 LuFactors::l_solve_into (旧 doc、l_solve_into_pair の上に誤って付いていた段落)

Partial FTRAN through `L` only (step-space): solves `L z = P_row rhs`. Hyper-sparse (Hall & McKinnon, *"Hyper-sparsity in the revised simplex method and how to exploit it"*, 2000, §4.2 "Hyper-sparse FTRAN", Figure 3): `l_col[s]`'s entries only ever modify `z` by adding a multiple of `z[s]` itself — if `z[s]` is exactly zero, the whole inner loop is a provable no-op (every update is `x -= mult * 0`), so it is skipped entirely rather than paying for a test-against-zero (or worse, a real floating point op) per entry. Writes the result into caller-provided `z` (length `m`) instead of allocating — `FtLu`'s hot-path `solve_into` calls this once per FTRAN, so a fresh `Vec` here would mean a fresh heap allocation on every single pivot's FTRAN/BTRAN, several times over.

`active` (for pair/triple/single): for a basis whose `L` is mostly trivial — slack-heavy — this turns an `O(m)` zero-test scan into `O(#non-trivial columns)`.

#### 関数 LuFactors::l_solve_sparse_into

A second, dense-scanning implementation (`l_solve_into`) exists rather than making this the only one because a dense `rhs` (this function's own worst case: `|reach| == m`) pays for the DFS bookkeeping (stack pushes, epoch checks) on top of the same elimination work `l_solve_into` would have done anyway with a tight double loop — this function is a net win specifically when `rhs` (and hence typically `reach`) is small relative to `m`, which is the common case for the one caller that has a genuinely sparse `rhs` on hand already (`solve_lp_dual_on`'s entering-column FTRAN: a real LP's constraint columns are themselves sparse).

Why ascending numeric order is already a valid topological order (unlike the general Gilbert & Peierls 1988 presentation for an arbitrary DAG, which needs a DFS-postorder-then-reverse): every `l_col[s]` entry's `row_step` is `> s`, by construction of the elimination itself (`factorize` only ever records a multiplier for a row not yet chosen as a pivot, which by definition gets assigned some *later* step).

Precondition rationale: `z` entirely zero on entry is *not* this function's own job to (re-)establish cheaply — its own reach set only covers what the `L`-stage itself touches, but the R-eta and `U` stages downstream (in `FtLu::solve_sparse_into`) can scatter fill well beyond that set (a long-enough eta chain can, in the worst case, touch entries across the whole vector), so knowing "the previous call's `L`-stage reach" here would not be enough to correctly re-zero what a *subsequent* stage left behind. Instead `FtLu::solve_sparse_into` unconditionally clears its own dedicated `z` buffer once, in full, right before returning — a single `O(m)` `fill(0.0)` per call, far cheaper than the branchy permute-and-scan `l_solve_into` otherwise pays, and the only `O(m)` work left in the whole sparse path.

#### 関数 LuFactors::l_transpose_solve_gather_into

Unlike `l_solve`'s forward pass, a single step `s` here can read from *several* `w[row_step]` entries (one per `l_col[s]` entry), so there is no single value whose zero-ness makes the whole step a no-op — matching Hall & McKinnon §4.4's observation that BTRAN's inner-product-shaped work has "no simple way of determining [a trivial] intersection... without a computational overhead comparable to evaluating the inner product itself". Skipping per-*entry* when that specific `w[row_step]` is zero is still safe and free, just a smaller win than `l_solve`'s whole-step skip.

(A first attempt at a fuller DFS-based hyper-sparse implementation, covering all four solve directions and mirroring `L`/`U` both column- and row-major the way HiGHS does, was tried and measured *slower* end to end: the DFS setup's own per-call cost — allocating a fresh `visited` array plus an upfront `O(m)` density scan on every single call, even ones that ended up taking the dense-style branch — outweighed the fill-skipping it bought, on the order of 15-18% slower overall. That attempt was reverted in full. A second, narrower attempt — `LuFactors::l_solve_sparse_into`, covering only this module's one genuinely straightforward GP setting (`L`'s own forward direction, already stored column-major, fed a real LP's own sparse constraint column) with a *persistent*, epoch-stamped scratch (see `GpScratch`) rather than a fresh per-call allocation — measured as a small but real net win on the full Netlib benchmark set (73 problems, aggregate wall time ~1% lower, roughly even split of individually-faster/slower instances, zero objective mismatches) once the specific cost the first attempt's own revert blamed — the allocation, not the algorithm — was actually removed. This `L^{-T}` direction (BTRAN's tail) was deliberately *not* attempted a second time: Hall & McKinnon's observation above still applies unchanged (no static column-major structure of `L` to run the same DFS over without adding a row-major mirror), and the first attempt's win was concentrated in the one direction with a genuinely sparse, already-available seed — this direction's own `w` typically isn't.) — Later superseded by the `l_row` scatter form below.

#### 関数 LuFactors::l_transpose_solve_scatter_into

The two loops compute the same `L^T w' = w` back substitution over the same nonzeros, only associating the updates differently: the gather form accumulates *into* `w[s]` one `l_col[s]` entry at a time (so `w[s]`'s own value is only known once every one of them has been read, and no prefix of them can be skipped as a group), while this form propagates *out of* `w[s]` into every `l_row.row(s)` entry at once. Because `w[s]` is the single multiplicand of that whole inner loop, `w[s] == 0.0` makes the entire step a provable no-op — the same whole-step skip `l_solve_into` and `FtLu::u_solve_into` already exploit in the forward direction, and the one Hall & McKinnon (2000) §4.4 explains the gather form *cannot* have. HiGHS reaches the same skip the same way, via its own row-major `lr_*` copy of `L` in `btranL`.

`docs/lu_comparison_enomoto_vs_highs.md` §2.6 names this as the one of HiGHS's four hyper-sparse solve directions this crate had never attempted (the *reason* being precisely that no row-major `L` existed to attempt it with — this method adds it).

Not bit-identical to the gather form: the same set of products is summed into each `w[s]` in the opposite order (descending source step here, `l_col[s]`'s own stored order there), so results can differ in the last ulp and, through the dual ratio test's tie-breaks, shift iteration counts either way on degeneracy-heavy instances. That is measured, not assumed — see this change's own analysis note for the per-problem numbers.

#### Forrest-Tomlin 更新 (セクション冒頭コメントの原文)

Following Forrest, J.J.H. and Tomlin, J.A., "Updated triangular factors of the basis to maintain sparsity in the product form simplex method", Mathematical Programming 2 (1972), 263-278, as summarized precisely with full derivations in Huangfu, Q. and Hall, J.A.J., "Novel update techniques for the revised simplex method", Technical Report ERGO-13-001, University of Edinburgh (2013) §2.1 (equations 1, 4-13).

Column replacement `B̄ = B + (a_q - B e_p) e_p^T` is rearranged via the fixed factorization `B = LU` as `L^{-1} B̄ = U + (L^{-1}a_q - U e_p) e_p^T = U + (ã_q - u_p) e_p^T = U'` replacing column `p` of `U` with the partial FTRAN result `ã_q = L^{-1} a_q`. This "spikes" column `p` of `U` (rows > p can now be nonzero, breaking triangularity). Triangularity is restored by one row transformation `R^{-1} = I - e_p r^T` that zeros row `p` across every column: `Ū = R^{-1}U'`, where `r^T = ū_p^T U^{-1}` (`ū_p` = row `p` of `U` without its diagonal) can be obtained at negligible cost from `ẽ_p^T = e_p^T U^{-1}` (a partial BTRAN already computed to derive `r`) as `r = -u_pp · ẽ_p` with the `p`-th entry forced to zero (Tomlin 1974, eq. 12 in the 2013 paper). `R^{-1}` applied to column `p` of `U'` only changes its `p`-th entry: `ã_pq := ã_pq - r·ã_q`.

`L` never changes across updates. `U` is kept as a *sequence* of per-slot column etas (pivot + off-diagonal vector), because after a replacement the slot's eta is removed from wherever it sits and *appended* to the end — this ordering, not raw slot order, is what FTRAN/BTRAN through `U` must respect once updates have happened (verified by hand against a direct dense re-solve while implementing this). Each update additionally produces one `R` row-eta, kept in its own creation-ordered list and applied between `L` and `U` per `B_k^{-1} = U_k^{-1} R_k^{-1} ... R_1^{-1} L^{-1}` (eq. 13).

An eta's off-diagonal entries were a `HybridVec`: a sparse `(row_step, value)` list while the eta is genuinely sparse, a dense length-`m` array once its fill exceeds `DENSE_ETA_FRACTION` of `m` (typical of a dense-coefficient LP, where `U`'s eta chain is already close to fully dense from the very first update). That type's docs covered the trade-off, the skipped-slot convention that lets the dense form's loops run over the whole array unconditionally, and why its two consuming operations (`dot_dense`, `axpy_into_dense`) lived there rather than being re-written as a two-armed `match` at each of this file's eight FTRAN/BTRAN call sites. (Now superseded by `EtaFile`, which reproduces `HybridVec`'s semantics exactly.)

#### 構造体 EtaFile

Instead of a `Vec` of structs each owning its own heap `Vec` of `(usize, f64)` pairs. An FTRAN `U` stage then reads 4 B per skipped eta (its `key`) and 12 B per entry, against 48 B per eta header and 16 B per entry (plus a pointer chase per eta) before. The dense form is kept exactly as `HybridVec`'s dense arm, so every loop computes precisely what the per-eta `HybridVec` computed — same entries, same order, same sparse/dense choice — and the results are bit-identical. (`dot` = `HybridVec::dot_dense` exactly; `axpy` = `HybridVec::axpy_into_dense` exactly; `remove_index` = `HybridVec::remove_index` exactly; `push_scaled_dense` = what `HybridVec::pack_scaled_dense` would build, with its own two-pass shape minus its per-eta allocation.)

Replacing a `U` eta removes its header from the parallel arrays (a `memmove` of 20 B per later header, against 48 B per `UEta` before — tombstoning instead was measured to cost more in the per-header dead test of every FTRAN/BTRAN than it saved here). `n_headers` doc said "dead ones included" (a leftover from the tombstoning variant). `span`: one load per eta.

#### 関数 expected_dense_gate

Any value `>= 1.0` disables the result-density gate outright, since no result can be denser than `m`, restoring the input-nnz-only dispatch this crate had before `FtranDensity` existed — which is exactly how the A/B runs behind the constant's own value were produced. Read once per `FtranDensity::new` — a handful of times per solve, never on the per-iteration path.

#### 関数 build_l_row

The empty case exists so that arm of the A/B is *genuinely* this crate's pre-§2.6 behaviour, construction cost included. Building `l_row` and then never reading it would leave the transpose's own `O(nnz(L))` build — paid at **every** refactorization, `dfl001` alone refactorizes ~100 times — inside both arms, hiding exactly the cost that has to be weighed against the scatter form's own win. Measuring a change against a baseline that already pays for it is how a feature gets adopted on a number that was never real. An all-empty `CscMat` transposes into a `CsrMat` with `m + 1` zero offsets and no entries, so `row(i)` stays valid (and empty) for every `i` rather than needing a separate `Option` on the hot path.

#### 関数 btran_l_scatter_gate

(Its doc comment had drifted above `tiny_drop`.) `0` disables the scatter form outright (restoring the pre-`l_row` gather-only BTRAN, which is how the A/B behind the constant's own value is produced), `1` forces it unconditionally. Read once per refactorization, never per solve, same as `expected_dense_gate`.

#### 関数 u_zero_skip_enabled

`ENOMOTO_FTRAN_U_ZERO_SKIP=0` restores the unconditional divide, which is how the A/B behind the default is produced.

#### 構造体 FtranDensity

`DENSE_RHS_FRACTION` alone judges a solve by its *input*: the reach set the Gilbert-Peierls path walks is bounded below by the rhs's own nonzeros, so a dense rhs does prove the sparse path cannot win. The converse is not true — a one-nonzero rhs can still fill in to a fully dense `B^-1 a` once `L`'s own reach fans out, and then the sparse path has paid its DFS/epoch bookkeeping on top of doing the same elimination work the flat dense scan would have done anyway. Nothing about the *input* distinguishes those two cases, and the gap widens exactly as `m` grows: the bigger the basis, the further a single column's reach can fan out relative to the fixed sparsity of the column itself.

What does distinguish them is the channel's own recent history, which is what this tracks: HiGHS solves the same problem the same way, maintaining a per-operation `expected_density` running average (`HEkk::updateOperationResultDensity`) and handing it to `ftranL`/`ftranU` so each call can decide *before* running which mode it should be in (`HFactor::ftranL`'s own `expected_density > kHyperFtranL` test). This crate's `docs/lu_comparison_enomoto_vs_highs.md` §2.7 names that as the gap this type closes.

One instance per *call site*, never one shared instance: those channels' densities genuinely differ — a BFRT combined rhs sums whole flipped columns and is routinely much denser than a single entering column — and averaging them together would smear each one's own signal. Instances live in the solve loops (`solve_lp_dual_on` and `extended_dual`'s two loops), not in `FtLu` itself, deliberately: `FtLu` is rebuilt from scratch at every refactorization, which would throw the history away precisely when the basis is at its densest, whereas HiGHS's own densities likewise live in `HEkk` and survive across INVERTs.

The measurement itself is free: every solve path already ends in an `O(m)` permutation loop over the finished result, so counting that result's nonzeros costs one branchless add per entry inside a loop that was already running — and it is the *exact* result density, not an estimate. Crucially it is also taken on **both** branches, so the gate can never latch: a channel that starts producing sparse results again is observed doing so while it is on the dense path, and returns to the sparse path on its own. Field `expected` starts at `0.0` so a fresh channel dispatches exactly as it did before this type existed until it has actually observed something.

#### 構造体 FtLu

- `u_seq`: physically stored in **creation order** — exactly as before — so `u_transpose_solve_into`/`u_solve_into` (the hot, once-*every*-iteration BTRAN/FTRAN paths, not just `try_update`) keep a plain sequential scan with no pointer-chasing indirection.
- `singles`: 42-99% of all `m` etas right after a refactorization on the heavy Netlib problems. A singleton's own division reads and writes only its own slot, and by `u_seq`'s triangular order every eta that writes into that slot (FTRAN) or reads it (BTRAN) sits *later* in the sequence, so its division can run after the whole `u_seq` pass in the `U` solves and before it in the `U^T` sweep without changing a single result bit — while the sequential loops skip visiting them at all. An eta that loses its last off-diagonal entry later just stays in `u_seq`, exact either way.
- `single_piv`: singletons are independent of each other and last in `U`'s order, so dividing each value as it is read out is bit-identical.
- `slot_pos`: kept in sync by `try_update` over exactly the range its own `Vec::remove`/`push` already touches, so this costs nothing beyond what the reordering itself already pays. Turns "find slot p's eta" from the O(m) linear scan `find_seq_pos` used to do into an O(1) index.
- `row_owners`: before this index existed, zeroing row `p` meant visiting all `m` etas in `U` and asking each "do you have an entry at `p`" (almost all answering no, but each still paying a full scan of its own off-diagonal list to say so). This answers "who has an entry at `p`" directly (combined with `slot_pos` for O(1) access to each one), so only the (typically small — a few percent of `m`, per `ENOMOTO_DEBUG_ETA_DENSITY` measurements) handful that actually do ever get touched.
- `r_etas`: flat like `u_seq`, never tombstoned.
- `scratch_a_tilde`/`scratch_e_tilde`: avoids the two per-pivot heap allocations (`ftran_through_l_and_r`'s owned result, and building `e_p` in place) that `try_update` used to pay on *every* pivot commit, the same "fresh `Vec` every iteration" cost this crate's hot dual-simplex loops elsewhere already eliminated via caller-owned buffers — `try_update` itself was the one hot-path call in this file still allocating, found via `ENOMOTO_PROF_PHASES_EXT` naming `ft_update` as 13-20% of wall time on several Netlib instances with no single other phase anywhere near as consistently large.
- `tick`: the `CLOCK` refactorization trigger (`ENOMOTO_SYNTH_CLOCK_FACTOR`'s docs at its call sites in `extended_dual.rs`). Unlike the wall-clock prototype this replaces (`analysis/ft_refactor_trigger_20260922_040850.md` §5/§6), every increment is driven only by the (already-deterministic) eta chain and right-hand-side content, never by `Instant::now()`, keeping the whole solve bit-reproducible. Stages that add to it: `ftran_through_l_and_r_into`, `solve_sparse_into[_capture]`, `u_solve_into`, `u_transpose_solve_into`, `solve_transpose_into[_capture]`. There is no explicit reset method because a fresh `FtLu` *is* the reset.
- `fill`: The refactorization trigger reads it **once per simplex iteration** (`simplex.rs`'s own trigger (3)), and re-summing meant walking all `m` entries of `u_seq` — touching every `UEta` header in the process — for a number that changes only at the handful of places an update already touches. Its own doc comment called that sum "`O(1)`-ish"; it was `O(m)`, one more full sweep of the eta file per iteration on top of the ones `u_solve_into`/`u_transpose_solve_into` genuinely need. This is that number actually being `O(1)`, with a `debug_assert` in `fill_count` that it still agrees with the sum it replaced.
- `fill_baseline`: Set in `new` to this factorization's own count, then overwritten back to the predecessor's by `factorize_reusing` whenever the factorization it just built came from a reuse, so a chain of reuses is always measured against the last order actually chosen by Markowitz.
- `build_tick`: once the *solving* work done against this factorization is estimated to cost as much as `FACTOR` fresh refactorizations of it would have — see `TICK_BUILD_M_COEF`/`TICK_BUILD_LU_COEF`'s history for where the two coefficients come from.
- `btran_l_scatter`: lives on `FtLu` rather than `LuFactors` so the factor struct stays pure data.

#### 関数 FtLu::new

- `U`'s etas straight into the flat file: exactly what the former per-slot `Vec` + `HybridVec::pack` produced, same sparse/dense choice.
- S16 flop term: Unlike `nnz(L+U)` it grows quadratically with the dense tail's size, which is where this crate's Markowitz refactor time concentrates (`dfl001`).

#### 関数 FtLu::l_transpose_solve_into

See `BTRAN_L_SCATTER_FRACTION`'s history for why both forms have to stay.

#### 関数 FtLu::should_use_dense_solve_tracked

Deliberately only ever moves calls *towards* the dense path, never away from it: a rhs with more than `DENSE_RHS_FRACTION` of `m` nonzeros bounds the Gilbert-Peierls reach set below by that same count, so no amount of "but this channel's results are usually sparse" history could make the sparse path win on such a call. (`docs/lu_comparison_enomoto_vs_highs.md` §2.7.)

#### 関数 FtLu::u_transpose_solve_into / u_transpose_solve_seeded / u_transpose_sweep

- Hyper-sparse via `row_owners`, unlike `u_solve_into` (where a GP-style DFS reach set was tried and reverted). The earlier gather form reached the same sparsity through "needed" marks (`analysis/greenbea_20260921_090812.md` §3-4), but still paid each needed eta's whole column dot product.
- `u_transpose_solve_seeded`: Seeding the "needed" set from `seed` directly was *exact*: the seeding loop marked precisely the steps where `z` is nonzero, and for a permuted unit vector that set is exactly `{seed}`. What it saves is that `O(m)` scan — and, at the call site, the `O(m)` permutation *gather* (`z[s] = rhs[col_perm[s]]`, a random-access read per step) that materialized the unit vector in the first place, which `seed_unit_rhs` replaces with a flat `fill` and one store.
- Sweep: the work is the nonzero `p`s' row lengths, not, as the gather form this replaced did, every needed eta's whole column dot product regardless of how few of that column's inputs are nonzero (26x more entries on `fit2p`, whose few dense border columns every BTRAN re-read). Changes the summation order into each `z[q]`, so the last bits — not the math — differ from the gather form.

#### 関数 FtLu::u_solve_into

(A GP-sparsified counterpart to this function — restricting the scan to a DFS-computed reach set over `u_seq`'s own dependency graph, exactly mirroring `LuFactors::l_solve_sparse_into`'s own approach for `L` — was fully implemented, proven correct (an inductive argument that every `off_diag` target always sits at a strictly *lower* `u_seq` position than its referrer, mirroring `L`'s own low-to-high property, so descending position order needs no separate topological-sort step either) and tested (multiple sequential `try_update` calls reordering `u_seq` non-trivially, checked against the dense reference after every single one). It was still reverted after measuring it on the full Netlib benchmark set: aggregate wall time **+10.4%** versus `L`-only sparsification, 52 of 73 problems slower and only 6 faster. Unlike `L` (a *static* matrix, fixed once per full refactorization, whose seed — a real LP's own sparse constraint column — is reliably sparse), `U`'s own eta chain accumulates fill from every `try_update` since the last refactorization, so its reach set is typically far less sparse in practice — the DFS/reach-tracking overhead this function's outer loop is cheap enough to not need in the first place stopped paying for itself.)

(C5, third form, opt-in: `u_solve_hyper` — gated per channel on the caller's result-density average (`ENOMOTO_FTRAN_U_HYPER`, `ENOMOTO_FTRAN_U_HYPER_TAU`), aborting to this scan past `ENOMOTO_T_U_HYPER_ABORT` of `m`, and replacing the `O(m)` output permutation with a list scatter as well — the O(m) passes, not the eta loop alone, are what a sparse FTRAN is bound by.)

- `ENOMOTO_FTRAN_U_ZERO_SKIP=0` arm is the pre-§2.6 loop exactly, so that arm of the A/B is this crate's own previous behaviour and not "previous behaviour plus one unrelated change".
- Zero test before dividing: `0.0 / pivot` is `±0.0`, so an already-zero slot's division is a no-op that still costs a division and — worse on a hyper-sparse right-hand side — a store back into a random position of `x`, dirtying a cache line per zero slot for nothing. The skipped store can leave `+0.0` where the unconditional one would have written `-0.0` (when `pivot < 0`), which is exactly the difference `u_transpose_solve_into`'s own hyper-sparse skip already accepts, on the same grounds: every consumer of this result branches on zero-ness (`permute_out`'s own `!= 0.0` count, `commit_update`'s filter, the PRICE/DSE consumers), never on the sign of a zero.

#### 関数 FtLu::u_solve_hyper

Applying the reached etas in the scan's own order keeps each entry's accumulation order (a DFS topological order alone would not). Sorting is `O(r log r)` in the reach size `r`, against the full scan's `O(m)`. A dense-arm eta's `axpy` spans all of `x`, hence the bail-out.

#### 関数 FtLu::ftran_through_l_and_r_into

The existing `R`s are already part of the "L-like" fixed factor that update `k` treats as known, since `B_{k-1} = L R_1 ... R_{k-1} U_{k-1}` (eq. 13) rather than `B_{k-1} = L U_{k-1}` once `k > 1`. The unconditional `R`-eta tick term is the very "gather-type, no zero-skip" cost the CLOCK trigger's own analysis (§2.1/§2.2) identified as the eta-chain bottleneck, so this term alone is what makes `tick` grow with chain length the way FTRAN's own measured wall time does.

#### 関数 FtLu::solve_into

`solve_lp_dual_on` calls this 2-4 times *every pivot* (BTRAN-DSE's `tau`, the entering column's `alpha`, and, when BFRT flips are pending, one more for `combined`), so the 2-3 `Vec` allocations each fresh `solve()` call used to cost here (one each in `l_solve`, `u_solve`, and the final permutation) were real, repeated per-iteration heap traffic — eliminated by having the caller own `scratch`/`out` once, outside the iteration loop, and reuse them every pivot. The returned nonzero count comes from the permutation loop that already visits every entry: one branchless add per entry, exact density rather than an estimate.

#### 関数 FtLu::solve_into_capture

See `try_update_precomputed`'s history for why this capture (a plain `copy_from_slice`) lets the caller skip `try_update`'s own redundant re-derivation of the exact same value entirely.

#### 関数 FtLu::solve_into_pair_capture (および sparse/triple 版)

The entering column's FTRAN and the DSE `tau = B^-1 rho_p` FTRAN of the same iteration, which HiGHS runs as two separate (optionally concurrent) solves (`HEkkDual::updateFtranDSE`). The synthetic tick is charged exactly as the two separate calls would charge it too, so the `CLOCK` refactorization trigger fires on exactly the same iterations. What is saved is the second pass over `L`/`R`/`U`'s own storage (memory traffic and loop overhead), which on the larger Netlib instances no longer fits in cache between the two solves.

#### 関数 FtLu::permute_out

`+= (v != 0.0) as usize` rather than a branch: the compare is a single instruction and the add is unconditional, so the count adds no branch misprediction to a loop whose scatter already dominates it.

#### 関数 FtLu::solve_sparse_into

`l_solve_into` (the dense path) starts by unconditionally overwriting every entry of `scratch` (`z[s] = rhs[row_perm[s]]` for every `s`), so it tolerates arbitrary leftover content — but `l_solve_sparse_into` requires `scratch` to *already* be all-zero on entry. The guarantee only holds if nothing else writes through the same buffer in between.

`U` stays on the plain `u_solve_into` scan — see that function's history for the *two* separate attempts at a reach-restricted counterpart (one ungated, one gated exactly the way HiGHS gates its own `ftranU`) that were both implemented, proven correct, measured over the full Netlib set, and reverted as regressions.

#### 関数 FtLu::add_zero_rhs_solve_ticks / add_zero_rhs_btran_ticks

Lets a caller skip a provably-zero FTRAN (e.g. the extended dual's BFRT slope channel when no flipped column's width carries an `M` term). For a zero rhs: the dense `L` stage costs a flat `m`, the sparse one's reach set is empty (`0`); every `R` eta is visited unconditionally; the `U` stage pays its flat `m` and no eta survives the zero skip. BTRAN: no `R` eta (each is skipped on its zero `yp`); used by the extended dual's all-slack-cost start (S14).

#### 関数 FtLu::solve_sparse_into_capture

The capture happens after the `R`-eta loop (this stage's own last write to `scratch` before `u_solve_into` takes over), so `a_tilde_out` ends up identical regardless of which of the two FTRAN paths (`should_use_dense_solve`'s dense/sparse dispatch) a given call took.

#### 関数 FtLu::solve_transpose_into / seed_unit_rhs / btran_tail_cap

- `solve_transpose_into` is `solve_lp_dual_on`'s once-per-pivot BTRAN for `rho_p`; no allocation for the same reason as `solve_into`.
- `seed_unit_rhs`: `P_col^{-1} e_i` is the unit vector at step `col_perm_inv[i]`, so the gather collapses to a flat `fill` plus a single store — no random-access read per step, and the caller never has to own (or keep re-zeroing) a length-`m` `e_i` buffer of its own.
- `btran_tail_cap` tick comment: `l_transpose_solve_into` was a dense `O(m)` reverse scan regardless of fill (see that method's history for why sparsifying it wasn't worth trying — later superseded by the `l_row` scatter form, but the tick accounting still charges a flat `m`).

#### 関数 FtLu::solve_transpose_unit

Unlike `solve_transpose_unit_into` this makes no assumption about `u_seq`'s ordering, so it is valid with Forrest-Tomlin updates applied.

#### 関数 FtLu::solve_transpose_into_capture

**No production call site left**: every `e_tilde`-capturing BTRAN in this crate has a unit-vector right-hand side and goes through `solve_transpose_unit_capture` instead. Kept, rather than deleted, because it is the general-`rhs` reference that specialization is *checked against* — `solve_transpose_unit_is_bit_identical_to_the_dense_unit_rhs_path` asserts the two agree entry for entry, and on the synthetic tick, both on a fresh factorization and after Forrest-Tomlin updates have reordered `u_seq`. Deleting it would delete the proof.

#### 関数 FtLu::solve_transpose_unit_into

Built for `DseState::from_basis`'s own `m` back-to-back unit-vector solves after every refactorization — measured as 27% of `dfl001`'s total wall time before this method existed (`dfl001-bottleneck-max-iters-cap` memory), because that call site pays `solve_transpose_into`'s full `O(m)`-per-call cost `m` times over, every refactorization.

`update_count()` is already the cheapest possible signal, so this method itself only asserts it rather than re-deriving it. The optimization exploits a structural invariant of a *freshly factorized* `u_seq` (`FtLu::new`'s own construction: `u_seq[slot]`'s `off_diag` entries only ever reference `row_step < slot`, `U`'s own upper-triangular structure) that `try_update` is free to break (its own Forrest-Tomlin bump-and-replace algorithm reorders `u_seq` and can introduce entries referencing a *later* row-step than before).

**The optimization**: permuting `e_i` (`col_perm_inv[i]`) yields a single nonzero at step `s0`; the forward recurrence can only ever produce a nonzero at slot `p` if some earlier slot `< p` it depends on is already nonzero — with nothing nonzero below `s0`, every slot `< s0` is therefore provably still `0` after the sweep, without computing a single one of their dot products. Starting the sweep at `s0` instead of `0` is exact, not approximate, and needs no DFS/epoch bookkeeping the way a full Gilbert-Peierls reach-set restriction would (see `[[dfl001-bottleneck-max-iters-cap]]`/this crate's history for why a *fuller* sparsification of the shared `u_transpose_solve_into` — applied to every per-iteration `rho_p` BTRAN, not just `from_basis`'s refactor-time calls — was tried and reverted as a net aggregate regression across the full Netlib set): that measurement's DFS/epoch overhead was paid on tens of thousands of per-iteration calls across many small problems where the skip bought little; this plain prefix skip carries no such per-call bookkeeping cost, and `from_basis`'s own access pattern (`m` calls, but only at refactor time) concentrates exactly on the large/refactor-heavy instances (`dfl001`, `pilot87`) a fuller sparsification would have helped too, without the small-problem dilution that sank the earlier attempt.

`L^{-T}` is left exactly as dense as it always was — a *second* attempt to sparsify it specifically was never worth trying (its own input is typically no longer sparse by that point, fill having already spread across `[s0, m)` during the `U^{-T}` sweep). Postcondition rationale: `L^{-T}`'s own reverse sweep can scatter fill back into positions below `s0`, so (unlike `l_solve_sparse_into`'s narrower reach-set cleanup) nothing cheaper than a full `O(m)` reset is safe here. The singleton loop's empty sum reproduces what the former `HybridVec::dot_dense` returned.

#### 関数 FtLu::try_update

FT needs only the partial FTRAN result `L^{-1}a_q` (eq. 1), unlike a product-form update which would need the full solve.

**Schork & Gondzio (2017), "Permuting Spiked Matrices to Triangular Form and its Application to the Forrest-Tomlin Update"**: tried and reverted. The idea: when the spike's own diagonal `a_tilde[p]` is nonzero and its off-diagonal support is disjoint from the structural `Reach(p)` (every slot whose value transitively depends on `p` — a single forward walk over `u_seq`, mirroring `u_transpose_solve_into`'s own traversal but following every *stored* `off_diag` edge unconditionally rather than only the ones whose *propagated* value under one unit-impulse seed happens to still be nonzero — the two differ on real, coefficient-heavy LP data via exact numerical cancellation, confirmed against real Netlib instances via a dedicated invariant cross-check during development), the spiked matrix is *already* permutable to triangular form with no elimination and no `REta` at all (their Theorem 3.1 / Lemma 3.2) — repositioning `p` and every member of `Reach(p)` to the end of `u_seq`, preserving their relative order, instead.

Implemented fully correctly (including the structural-vs-numerical reach distinction above, found and fixed via a randomized stress test plus real-Netlib debug cross-checks) and, separately, a real unrelated bug it exposed (`simplex.rs`'s `FT_MAX_UPDATES` hard refactorization cap read `update_count()`, i.e. `r_etas.len()` — which a permutation-only update never grows, so on instances where many updates resolve that way the cap could go uncrossed far longer than intended, letting numerical drift compound until a later refactorization hit a matrix too corrupted to factor; fixed by counting *every* successful update, not just row-eta ones, for that specific trigger). Even after replacing an initial `HashSet`-based reach implementation with an epoch-stamped array (the same bump-instead-of-clear trick `sparse_lu::GpScratch` already uses), full-Netlib measurement still showed a net regression — not from this function's own added cost (which the epoch-array version brought back down close to baseline), but because the permutation path's slightly different rounding characteristics than the standard row-eta path perturbed dual-simplex tie-breaks on degeneracy-heavy instances (`pilotnov` needed 3218 iterations instead of 1286 for the *same* correct answer) — a downstream effect no amount of tuning this function itself can address. See the project history around this doc comment's own commit for the full numbers if revisiting.

- Scratch reuse: the `e_tilde` zeroing is still one `O(m)` pass, exactly as `vec![0.0; m]` used to pay for its own zero-initialization — what this reuse actually saves is the allocator round-trip itself, not this fill.

#### 関数 FtLu::try_update_precomputed

**Why this exists**: a typical dual-simplex iteration already runs exactly the two solves `try_update` used to redo from scratch, for its own unrelated purposes — `rho_p = B^-T e_p` (`solve_transpose_into`, needed for PRICE) computes `U^-T e_p` as an internal step before applying the `R`-etas and `L^-T`, and the entering column's own FTRAN (`solve_into`/`solve_sparse_into`, needed for the primal update and DSE) computes `(L R_1...R_{k-1})^-1 a_q` as an internal step before applying `U^-1` — both are simply overwritten in place by the next stage rather than kept. Since `p`/`a_q_original` are identical between that earlier call and this update (same leaving row, same entering column, same iteration, `self` unchanged in between), the values are not merely *equivalent* to what `try_update` would recompute — they are bit-for-bit identical, `ftran_through_l_and_r_into`/`u_transpose_solve_into` being pure functions of `(self, input)`. Capturing them (a plain `copy_from_slice`) is far cheaper than either of the two full solves this replaces — a dense `O(m)` pass through `L` plus every accumulated `R`-eta for `a_tilde`, and an `O(nnz(U))` scan of the whole eta chain for `e_tilde`, both of which grow as updates accumulate since the last refactorization.

#### 関数 FtLu::commit_update

Pulled out into its own `&mut self` method (rather than duplicated in both callers) specifically so the intricate `row_owners`/`slot_pos`/`u_seq` bookkeeping — the part a copy-paste split would risk drifting out of sync between two copies — exists in exactly one place.

- The `R` eta is built straight out of `e_tilde` — same entries, same order, same sparse/dense choice as the `collect()`-then-`HybridVec::pack` this replaces, minus that intermediate `Vec`. The previous code likewise materialized the whole thing before testing, so a rejected update is no more expensive than it already was.
- `Vec::remove` shifts every later element down by one position — update `slot_pos` for exactly that range (elements the memmove itself already touches, so this is no extra asymptotic cost) rather than the old `find_seq_pos`'s full O(m) re-scan.
- Replacement column: built directly from `a_tilde` rather than through a throwaway pair list.

#### 関数 FtLu::fill_count

As updates accumulate, the eta file grows (each `R` and each replaced `U` slot can carry up to `m-1` entries), which is exactly the cost trigger (3) exists to bound. Counts true nonzeros (formerly via `HybridVec::nnz`), not storage length, so switching an eta to the dense representation doesn't spuriously inflate this and trip the trigger early.

#### テスト (mod tests) — 旧 doc コメント中の経緯・理由

- `factorize_diagonal_vs_markowitz_sweep`: across the `m` range this crate's Netlib benchmark actually exercises. `#[ignore]`d for the same reason as `border_crossover_sweep`: a live diagnostic, not a pass/fail correctness check.
- `factorize_dense_faer_matches_hand_verified_solve`: fed straight to `factorize_dense_faer` (not through `factorize`'s dispatch, to test this path in isolation regardless of where the threshold currently sits) and checked against a hand-verified solve, the same style `factorize_and_solve_matches_expected` uses for the Markowitz path — this is the ground truth that actually matters (not "does it match Markowitz's own answer", which would only prove the two agree with *each other*, not with reality).
- `factorize_dispatches_dense_input_to_faer`: confirms `is_dense_input` actually fires for a fully dense matrix at a size realistic for this crate's target problems, not just in the tiny fixtures the Markowitz-path tests use (which could accidentally clear a generous threshold too).
- `factorize_bordered_matches_flat_markowitz`: both must solve `Bx = rhs` correctly, not just agree with each other, so `rhs` is built from a known `x_true`.
- `border_crossover_sweep`: to find where `BORDER_MAX_FRACTION`'s (then) `0.3` cap should actually sit — that constant's docs at the time candidly noted it was never tuned against real data (Netlib's own `fit1p`/`fit2p` family only ever exercises `k/m` in the few-percent range). Kept as a live diagnostic (like `debug_print_block_sizes`) rather than deleted, since a future problem shape or a revisit of the threshold can just rerun it.
- `arrowhead_partial`: the arrowhead shape makes border columns *fully* dense (every local row touches every border column), which means `nnz` grows with `k` fast enough to trip `is_dense_input`'s own 25%-of-`m^2` gate on its own once `k/m` crosses roughly that same 25% (a border column population of `k` fully-dense columns alone already contributes `k/m` density) — so the first sweep never actually exercises `factorize_bordered` against a *genuinely sparse-overall* `flat_markowitz` at large `k/m`; `factorize`'s own `is_dense_input` check would already have routed those cases to `factorize_dense_faer`. This variant holds overall density far below that gate to see whether `k/m` still has a *genuine* independent crossover once that confound is removed.
- `border_crossover_sweep_fine`: around the `m=800` crossover found (bordered wins at `k/m=0.50`, loses at `0.60`).
- `border_crossover_sweep_scaling`: if the crossover were an *absolute-`k`* effect (the `k x k` Schur complement's own `O(k^3)` dense factorization cost), a larger `m` would cross over at a *smaller* `k/m` (same absolute `k`).

- `try_update_precomputed_matches_try_update`: Direct regression test for the whole premise behind `try_update_precomputed`/`solve_into_capture`/`solve_sparse_into_capture`/`solve_transpose_into_capture`: must produce bit-identical results — not merely close ones — since both are meant to compute exactly the same values. Runs on a state that already has two prior updates applied (non-trivial `u_seq`/`r_etas`), the realistic case, not just a freshly-refactored one. The dense path mirrors `simplex.rs`'s dense-rhs bypass branch and `rho_p` BTRAN usage; the sparse path mirrors `simplex.rs`'s sparse-rhs branch.
- `next_rand`: "Deterministic xorshift-ish LCG".
- `random_sparse_diag_dominant`: diagonal dominance guarantees `factorize` never needs a singularity fallback; unlike the crate's other, smaller hand-written fixtures.
- `l_row_is_the_exact_transpose_of_l_col`: Checked on a factorization with genuine fill (a plain diagonal basis would pass vacuously with both structures empty).
- `btran_agrees_between_scatter_and_gather_after_ft_updates`: the state every per-iteration BTRAN actually runs in, and the one where a wrong transpose would show up as a wrong `rho_p` rather than a merely differently-rounded one.
- `residual_inf`: what a factorization is actually *for*, and therefore a stronger check on a reused order than comparing its `L`/`U` against a Markowitz run's (the two legitimately differ: same matrix, two valid orders).


### src/params.rs (mod lu) — 定数ドキュメントの原文 (測定経緯)

(Phase 1 で lu.rs から移された英語 doc コメントの全文。`DENSE_INPUT_FRACTION`/`BORDER_MAX_FRACTION` の doc 先頭に紛れ込んでいた `factorize` の Dulmage-Mendelsohn 試行の段落は上の「関数 factorize」節に移した。)

#### 定数 STABILITY

Threshold-pivoting stability floor (see this module's own top docs): a
pivot candidate must be at least this fraction of its column's live max
magnitude to be eligible, regardless of Markowitz count. Raised from the
textbook-default `0.1` after measuring that `0.1` lets `factorize()` pick
pivots numerically weak enough to make the *resulting* `L`/`U` drift
faster under `extended_dual`'s `XB_DRIFT_TOL` check (see that constant's
own docs) — i.e. a chain of numerically-marginal Markowitz choices, not
any single one bad enough to fail `FT_MIN_PIVOT` outright, was forcing
extra mid-solve refactorizations well before `FT_BUMP_LIMIT_FACTOR`'s own
eta-fill trigger would have. Netlib's `pilot` (the clearest case)
dropped from 190 drift-triggered refactorizations to 88 at `0.25`
(measured twice, deterministic — refactor counts don't vary run to run,
only wall-clock does), for a ~51% wall-time cut on that instance alone;
`greenbeb`/`fit2p` improved or held flat; `d2q06c` was unchanged within
run-to-run noise (~5%, from system load, confirmed by re-running the
unchanged `0.1` baseline twice). The standard 73-problem Netlib set
(`enomoto_solver.benchmark_highs`, which skips these largest instances on
`n_vars`) is flat within the same noise band either way — this constant
only matters for problems that already refactorize dozens-to-hundreds of
times. `0.5` was tried first and rejected: fill-in from the stricter
floor made every iteration measurably more expensive (`d2q06c`,
`greenbeb`, `fit2p` all ~4% slower net, more than offsetting their own
small refactor-count drops), so `0.5` is *not* simply "more of the same
good direction" — `0.25` is a measured sweet spot, not a floor to keep
pushing from without re-benchmarking.
Since `docs/lu_comparison_enomoto_vs_highs.md` §2.4 this is the
*starting* value of a per-solve threshold that a simplex loop may
escalate ([`pivot_threshold`]) — but that escalation is off by default
(`extended_dual::PIVOT_ESCALATION_STEP`, which records what enabling it
measured), so this remains the floor every solve actually runs at, and
everything measured above still describes the default build.

#### 定数 PIVOT_THRESHOLD_MAX

Ceiling on the escalated pivot threshold ([`escalate_pivot_threshold`])
— HiGHS's own `kMaxPivotThreshold`. [`STABILITY`]'s docs record that a
*static* `0.5` costs ~4% on `d2q06c`/`greenbeb`/`fit2p` through extra
fill-in, which is exactly why this value is reachable only after the
escalation ladder below has evidence that *this* solve is paying more
for instability than it would for fill.

#### 定数 PIVOT_THRESHOLD_MIN

Floor for an operator-supplied `ENOMOTO_PIVOT_THRESHOLD` — HiGHS's own
`kMinPivotThreshold`. Nothing escalates *downwards*, so this only ever
clamps the env override.

#### 定数 PIVOT_THRESHOLD_FACTOR

Multiplier applied per [`escalate_pivot_threshold`] step. HiGHS uses
`kPivotThresholdChangeFactor = 5.0` from a `0.1` default; from this
crate's `0.25` a factor of `2.0` lands exactly on
[`PIVOT_THRESHOLD_MAX`] in one step, so the ladder here is
`0.25 -> 0.5`, and a second escalation is a no-op.

#### 定数 DENSE_COL_FRACTION

A column whose *initial* (pre-elimination) degree exceeds this fraction
of `m` is treated as "dense" by `find_best_pivot`'s dense-avoidance
pass — see `MarkowitzState::initially_dense`'s own docs for why a
column's *current* (post-elimination) degree is the wrong thing to
threshold on here. `0.5` catches the handful of near-fully-dense
"trend"/regression columns Netlib `fit1p`/`fit1d`-shaped problems are
built around (confirmed: `fit1p`'s basis has columns with degree
610-627 out of `m=627`, against a median column degree of `1`) without
also catching moderately-populated columns that pose no real fill-in
risk.

#### 定数 PIVOT_SEARCH_LIMIT

How many candidate columns a single `find_best_pivot` call may examine
before it settles for the best pivot it has already found — HiGHS's
`searchLimit = min(nwork, 8)` in `HFactor::buildKernel`
(`docs/lu_comparison_enomoto_vs_highs.md` §2.5), adapted to this file's
bucket scan.

The existing per-degree-level early exit (`best_score <= deg_col *
deg_col`, the analogue of HiGHS's `merit_limit`) only ever fires at a
*level* boundary, so a single heavily-populated bucket is scanned to
its end no matter how good the pivot found in its first few columns
was. That is the search-explosion case this bound closes: on an
ill-conditioned or fill-heavy step, the low-degree buckets hold
hundreds of columns whose rows all get walked (and whose
`ensure_col_max_abs` recomputes all get paid) to improve on a pivot
that was already acceptable.

Like HiGHS's, the bound is only honoured once a pivot *has* been found
— `find_best_pivot` never returns `None` because of it, so `factorize`'s
`skip_dense` fallback and its genuine-singularity detection are
unchanged. What it does change is *which* acceptable pivot is returned:
the Markowitz count can be worse than the unbounded scan's, so this
trades (bounded) extra fill-in for a bounded search.

**`256`, not HiGHS's `8` — measured, see
`analysis/pivot_search_limit_20260922_143000.md`.** `8` was tried first
and rejected: it is not "more of the same good direction", it is a
different intervention. At `8` the bound fires on ordinary steps and
changes the chosen pivot on **64 of the 93** Netlib problems; each such
change perturbs the factorization's last digits, which moves the dual
ratio test's tie-breaks, which moves the iteration count by an amount
whose *sign is effectively arbitrary per problem* (`greenbeb` +18%
iterations, `25fv47` −11%). Reproduced over two independent 93-problem
runs, `8` left three problems past +10% (`greenbeb` +21/+22%, `pilot`
+15/+18%, `grow22` +13/+13%) even though it cut the search everywhere,
and a sweep showed no smaller constant escapes the lottery: `16` made
`pilot87` **2.9x slower**, `64` still perturbed 26 problems.

`256` is chosen so the bound is a worst-case guard and nothing else. It
fires on 7 of 93 problems, and only one of those (`dfl001`, the single
instance where the unbounded scan is genuinely expensive: 2.96s of a
22.0s solve, averaging 261 candidate columns per elimination step)
changes materially — its scan drops to 1.54s. The other 86 problems are
bit-identical to the unbounded scan, iteration count and
refactorization count included, so the change cannot regress them at
all. Two independent 93-problem runs: −2.1% and −0.8% in total, no
problem past ±10% in either. `512` was also measured (−3.2%/−, perturbs
only 2 problems) but put `wood1p` at +10.6%, so it fails the same rule
`8` does.

#### 定数 KERNEL_LINEAR_SCAN_MAX

Rows shorter than this are searched for a column linearly rather than
by binary search ([`KernelMatrix::row_get`]). Markowitz elimination is
specifically choosing pivots to keep the active rows short, so the
linear branch is the common one: a run this size fits in one or two
cache lines and scans branch-predictably, where `binary_search` pays a
mispredict per level for the same work.

#### 定数 U_HYPER_ABORT_FRACTION

C5 hyper-sparse `U` stage: give up (and take the plain full scan) once
the DFS has reached more than this fraction of the `m` slots — past it,
sorting the reach and scattering the result by list stop paying for
themselves (HiGHS's own `kHyperFtranU` is `0.10`).

#### 定数 DENSE_INPUT_FRACTION

Input whose nonzero density exceeds this fraction of `m^2` skips
Markowitz elimination entirely in favor of [`factorize_dense_faer`]'s
dense partial-pivoting LU (via the `faer` crate). Markowitz's whole
point is to *minimize fill-in*; a matrix already this dense has none
left to save, so its bucket/degree bookkeeping ([`KernelMatrix`]'s own
row/column runs plus `col_buckets`/`row_buckets`) is pure overhead at
that point — confirmed on a synthetic dense LP
(Netlib has none dense enough to exercise this at all): `factorize`
dominated wall time (95-98%, repeated every few dozen `try_update`
calls since a dense basis's eta fill crosses `FT_BUMP_LIMIT_FACTOR *
m` almost immediately) while this file's own FTRAN-side dense
optimizations (`HybridVec`'s dense arm, `FtLu::should_use_dense_solve`)
together accounted for under 1% of the same wall time — i.e. the eta
chain was never the bottleneck for a dense basis, the cold
factorization was. `0.25` is a first-pass threshold, not yet tuned
against a real dense-problem benchmark (Netlib has none).

#### 定数 BORDER_MAX_FRACTION

`factorize`'s own gate for attempting [`factorize_bordered`] before
falling back to plain [`factorize_flat_markowitz`] — see
`factorize_bordered`'s own docs for the technique and why it exists.

This gate's own detection cost (`detect_border_columns`, one `O(nnz)`
pass) is cheap enough to run unconditionally: a controlled full-73-
problem Netlib A/B (this gate enabled vs. plain
`factorize_flat_markowitz` always) showed no measurable regression on
any instance once run-to-run subprocess scheduling noise was
controlled for (repeated head-to-head timing, not two independently-
scheduled full-batch runs — several apparent double-digit-percent
"regressions" in the first batch-vs-batch comparison, e.g.
`fffff800`/`scfxm1`/`ganges`, vanished under direct repeated
comparison), while several instances beyond `fit1p` itself improved
substantially (`scrs8` -58%, `ship04s` -57%, `shell` -52%, `maros`
-41%, `fit1p` -26%, plus a handful more in the 20-45% range) — this is
the same `k`-nonzero-columns detection [`DENSE_COL_FRACTION`] already
made cheap for `MarkowitzState::initially_dense`'s own purposes,
evidently common enough across Netlib-shaped LPs (not just the
`fit1p`/`fit2p` "trend column" family) to be worth attempting by
default rather than gating behind an opt-in flag.

**`BORDER_MAX_FRACTION` (`k / m`) is the real, measured constraint —
not an absolute `k` count.** A synthetic-`fit1p`-shaped sweep
(`border_crossover_sweep*` in this module's own tests, `#[ignore]`d,
rerun via `cargo test --release -- --ignored --nocapture border_`) at
both `m=800` and `m=2000` found `factorize_bordered` beating
whatever `factorize_flat_markowitz` would otherwise pick (plain
Markowitz below `is_dense_input`'s own 25% gate, `factorize_dense_faer`
above it — `factorize_bordered` beats *that* too, up to a point) by
**30x-600x** for `k/m` up to `0.40`, crossing over to a wash somewhere
around `k/m ~= 0.5` and a clear loss by `k/m = 0.6` — at *both* `m`
values, i.e. this is a genuine fraction effect (the `k x k` Schur
complement's own `O(k^3)` dense-factor cost, relative to the `(m-k)`-
sized sparse part it's carved out of), not an absolute-`k` one: `m=800,
k=400` and `m=2000, k=1000` (both `k/m=0.5`) landed at the same
break-even point despite `k` itself differing by 2.5x. `0.4` sits with
real margin below the measured crossover.

The *previous* version of this gate paired that fraction with a
`BORDER_MAX_COUNT` of `200` on the mistaken assumption that unbounded
`k` needed an absolute backstop the way the reverted Dulmage-Mendelsohn
attempt did — the sweep above disproves that directly (`m=2000, k=800`,
five times over `200`, still won by 603x). `BORDER_MAX_COUNT` here is
now a purely defensive sanity bound, sized so its own `O(k^3)` dense
factor stays well under this crate's stated basis-size envelope ("`m`
in the low thousands", per `GpScratch`'s own docs) rather than
something expected to actually bind — `BORDER_MAX_FRACTION` is doing
the real work.

#### 定数 BORDER_MAX_COUNT

(doc なし; 直前の定数と説明を共有)

#### 定数 REBUILD_FILL_LIMIT

A reuse is abandoned (falling back to a full Markowitz `factorize`)
once the factors it is producing exceed this multiple of the nonzero
count of the last *full* factorization's own `L`+`U`.

**`1.25` is measured, not guessed.** Fill a reuse produces is not a
one-off cost — it is paid again by every FTRAN/BTRAN for the whole life
of the resulting factorization — and a generous limit is a net *loss*
even though it accepts more reuses: over a 25-problem in-process A/B
(`analysis/` note for this change, §3) the aggregate against the
feature disabled ran `2.0` +2.7%, `1.1` +0.4%, `1.25` -1.5%, with the
`2.0` arm's worst case `greenbeb` +30%. Too *tight* loses the other
way: `1.0`/`1.05` reject nearly every attempt (the basis genuinely
densifies between refactorizations), so the backoff below stops even
trying and the feature turns into pure overhead.

The reused order was chosen by Markowitz against a *previous* basis;
the current one differs from it by however many Forrest-Tomlin updates
happened since, so the same order can be numerically fine yet produce
far more fill than a fresh Markowitz run would. Fill produced here is
not a one-off cost: it is paid again by every FTRAN/BTRAN for the whole
life of the resulting factorization, which is exactly the trade this
guard exists to cap. The baseline deliberately tracks the last *full*
factorization rather than the immediately-preceding one (see
[`FtLu::fill_baseline`]), so a long chain of reuses cannot ratchet the
limit upward one small increment at a time; a basis whose fill
genuinely grew simply fails this guard once, gets a fresh Markowitz
factorization, and the new baseline is that one's own.

#### 定数 REBUILD_MIN_PIVOT

Absolute floor on a pivot's magnitude: below this the column has
nothing usable left in the remaining submatrix at all, and the whole
attempt is abandoned rather than dividing by (almost) zero. Far below
`simplex.rs`'s own `FT_MIN_PIVOT` deliberately — this is a "there is no
pivot here" test, not a quality test, which the [`STABILITY`] check
next to it already is.

#### 定数 REUSE_BACKOFF_SHIFT_CAP

Caps on [`factorize_reusing`]'s own exponential backoff after a
rejected reuse: the streak's shift is capped first (so the shift itself
can never overflow), then the resulting skip count.

#### 定数 REUSE_MAX_BACKOFF

(doc なし; 直前の定数と説明を共有)

#### 定数 DENSE_ETA_FRACTION

A column/row whose off-diagonal fill exceeds this fraction of `m` is
stored densely (see [`HybridVec`]). Unlike [`DENSE_COL_FRACTION`] (tuned
against real Netlib data, all of it sparse), this threshold has no
dense-problem benchmark to tune against yet in this crate's own test
set — `0.4` is a first-pass value, not a measured one; re-tune once a
genuinely dense-coefficient LP is available to benchmark against.

#### 定数 DENSE_RHS_FRACTION

A caller-provided FTRAN right-hand side whose own nonzero count exceeds
this fraction of `m` is dense enough that the Gilbert-Peierls sparse
path's DFS/epoch bookkeeping (see `LuFactors::l_solve_sparse_into`'s own
docs) no longer pays for itself — its reach set is bounded below by the
rhs's own nonzero count, so a dense rhs alone already guarantees a large
reach regardless of how sparse `L` itself is. Exposed as
[`FtLu::should_use_dense_solve`] rather than a flag fixed at
construction time: an earlier version of this gate measured density
once per refactorization from the *basis*'s own `L`/`U` fill and cached
it — which reads as permanently sparse for the entire solve whenever
the crash-start basis (the slack identity, always maximally sparse)
never gets refactorized a second time, silently never firing even on a
genuinely dense-coefficient LP whose real (post-pivoting) basis is
dense throughout. Checking the actual rhs at each call site instead has
no such staleness problem and costs nothing extra (the caller already
has the sparse rhs's length on hand). Like `DENSE_ETA_FRACTION`, `0.4`
is a first-pass threshold, not one tuned against a real dense-problem
benchmark yet.

#### 定数 DENSITY_AVERAGE_MULTIPLIER

Weight given to the newest observation when folding it into an
[`FtranDensity`] running average. This is HiGHS's own
`kRunningAverageMultiplier` (`HEkk::updateOperationResultDensity`,
used there for exactly the same purpose — see that class's
`col_aq_density`/`row_ep_density` fields), kept at the same value for
the same reason: small enough that one atypical iteration cannot flip
the dense/sparse dispatch on its own, large enough that a genuine
phase change (a basis that has filled in over the last dozen pivots)
is picked up within ~20 iterations rather than being averaged away
over the whole solve.

#### 定数 EXPECTED_DENSE_FRACTION

An FTRAN call site whose recent *results* have averaged denser than
this fraction of `m` takes the dense solve regardless of how sparse
the right-hand side it is handed happens to be — see [`FtranDensity`]'s
own docs for why the input's own nonzero count
([`DENSE_RHS_FRACTION`]) is not a sufficient predictor on its own.
Overridable at run time via `ENOMOTO_EXPECTED_DENSITY_GATE` (see
[`expected_dense_gate`]) so this one number can be re-tuned against the
Netlib set without a rebuild.

`0.35` is measured, not guessed (`analysis/ftran_density_gate_20260922_062832.md`
§4.2, an A/B over the full Netlib set run *inside one process* with the
setting flipped between solves, since this box's per-problem run-to-run
spread otherwise reaches 4x): against the gate disabled, `0.35` is -3.9%
over the 14 mid-heavy instances and -1% over all 93, while `0.2` is
*worse* than no gate at all (+0.8%). The reason `0.2` loses is specific
and worth keeping: it drags the BFRT combined-flip channel onto the dense
path too (its results average 0.24-0.49 dense, against the entering
column's 0.65-0.99), and on `greenbeb` that turns a -22% win into -1%.
A threshold between the two channels' own measured densities is what the
gate wants, not the lowest one that still fires.

#### 定数 BTRAN_L_SCATTER_FRACTION

Density ceiling for BTRAN's row-major scatter form
([`LuFactors::l_transpose_solve_scatter_into`]): the `L^{-T}` stage
takes it only when under this fraction of the incoming `w` is nonzero,
and falls back to the column-major gather form
([`LuFactors::l_transpose_solve_gather_into`]) otherwise.

**A gate is needed here, not just a faster kernel.** The two forms
touch exactly the same `L` entries; what differs is the access shape.
Gather reads `w[row_step]` at random and accumulates into one place
(`w[s]`, which the compiler keeps in a register across the whole inner
loop); scatter reads one place (`w[s]`) and does a random
read-modify-write per entry. On a sparse `w` the scatter's whole-step
skip wins outright — most steps do no work at all — but on a dense `w`
nothing is skipped and the scatter is left paying random *stores*
where the gather paid random *loads*, which is strictly worse. Measured
exactly that way on the first ungated A/B of this change: `dfl001`
(whose BTRAN `w` is dense by the time `U^{-T}` and the `R` etas are
done with it) +6.5%, against wins on the sparse-`w` instances. HiGHS
gates all four of its own solve directions for the same reason
(`HFactor::btranL`'s own `sparse_solve` test, `kHyperBtranL`).

The test is an exact nonzero count of `w`, not a running-average
prediction: unlike an FTRAN's input (whose density is only knowable
from history — see [`FtranDensity`]'s own docs), `w` is right there in
a buffer that every path over it already scans at least once more
(the permutation into `y`), so one early-exiting `O(m)` sequential
pass answers the question exactly, for a fraction of the `nnz(L)`
random accesses the stage itself is about to do either way.

#### 定数 TICK_BUILD_M_COEF

Per-row-of-`U`-and-`L` coefficient for [`FtLu::build_tick`]'s `m`-only
term — HiGHS's own `buildSynthticTick` (`HFactor.cpp`) uses `80` for the
analogous term (`num_row * 80`); kept unchanged here rather than
re-derived, since this crate's `refactorize` pays the same *kind* of
fixed per-row bookkeeping (permutation arrays, `u_seq`/`row_owners`
construction in [`FtLu::new`]) HiGHS's own `buildFinish` does, just at a
different (higher, per `docs/lu_comparison_enomoto_vs_highs.md` §3.1 and
this trigger's own analysis §4) constant of proportionality that the
*other* coefficient ([`TICK_BUILD_LU_COEF`]) already carries — see
[`SYNTH_CLOCK_FACTOR`]'s own docs for why the *ratio* between the two
build-tick terms and the *solve*-side tick units is what calibration
actually tunes, not this constant in isolation.

#### 定数 TICK_BUILD_LU_COEF

Per-nonzero-of-`(L+U)` coefficient for [`FtLu::build_tick`] — HiGHS's own
`buildSynthticTick` uses `60` for `(l_nnz + u_off) * 60`. Kept at HiGHS's
own value for the same reason as [`TICK_BUILD_M_COEF`]: this crate's
Markowitz `factorize` (§4/§5 of this trigger's own analysis, measured
when the kernel still used `BTreeMap`/`BTreeSet` storage rather than
today's [`KernelMatrix`]) is 3-25x more expensive *per nonzero* than
HiGHS's `HFactor::buildKernel` — the flattening narrowed that gap but
did not close it, and it is the gap's *existence*, not its exact size,
that makes a
*higher* [`SYNTH_CLOCK_FACTOR`] (not a higher `TICK_BUILD_*_COEF`) the
right lever: raising these two coefficients would inflate `build_tick`
but leave the *solve*-side tick (driven by [`TICK_SOLVE_NNZ_COEF`]) at
the same scale, which double-counts the same "our factorization is
slower" fact the factor calibration already absorbs once.

#### 定数 TICK_BUILD_FLOP_COEF

Per-multiply-add coefficient of the elimination flop term in
[`FtLu::build_tick`] (S16, `ENOMOTO_T_TICK_BUILD_FLOP_COEF`). `0` (the
default) leaves `build_tick` exactly the HiGHS-shaped `m`/`nnz(L+U)` sum.

#### 定数 TICK_SOLVE_NNZ_COEF

Per-nonzero coefficient applied to every solve-stage tick increment
(`R`-eta nonzeros touched, `U`/`U^T`-eta nonzeros touched, `L`-stage
reach-set size) — kept at `1` (i.e. `tick` is a plain nonzero count,
unscaled) so [`SYNTH_CLOCK_FACTOR`] alone carries the crate-specific
per-nonzero cost ratio between this crate's own solves and HiGHS's; splitting that ratio across two constants
(this one and the factor) would make calibration harder to reason about
with no accuracy benefit, since both only ever appear multiplied
together in the trigger's own comparison.

#### テスト群 (solve_transpose_unit / sparse_solve / density_gate / dense-basis FT 更新) の元コメント

4ab948b 時点の `src/simplex/lu.rs` 6699 行目以降のテストに付いていたコメントをそのまま転記。

##### solve_transpose_unit_is_bit_identical_to_the_dense_unit_rhs_path

Once fresh, and again after Forrest-Tomlin updates have
reordered `u_seq` — the case `solve_transpose_unit_into`'s
own prefix-skip is *not* valid for, and the whole reason
this seeded variant exists alongside it.
The non-capturing form must agree with both.
The tick is what drives the deterministic CLOCK
refactorization trigger, so the two paths must charge
identically or the solve would take a different
trajectory (see `u_transpose_sweep`'s own note).
`solve_transpose_unit_work` (dedicated zero-kept scratch, tracked
`e_tilde` copy, bounded `L^T` gate) and the `StepCapture`-driven GP
`L` stage of the fused `tau` FTRAN must be bit-identical to the plain
paths, ticks included, fresh and after Forrest-Tomlin updates.

##### unit_btran_work_and_tau_gp_are_bit_identical

Fused tau FTRAN with and without the capture.
`solve_into_pair_capture`/`solve_sparse_into_pair_capture` must be
bit-identical to the separate single-vector solves they fuse — both
results, the `a_tilde` capture, the returned nonzero counts, and the
synthetic tick (which drives the CLOCK refactorization trigger) —
on a fresh factorization and after Forrest-Tomlin updates.

##### pair_ftran_is_bit_identical_to_two_separate_solves

`a`: a sparse column-like rhs; `b`: a dense-ish one
(the DSE `rho_p` shape), varied per variant.
Sparse-`a` form, against `solve_sparse_into_capture` + `solve_into`.

##### hyper_u_ftran_is_bit_identical

Sparser than `random_sparse_diag_dominant`: keep one
off-diagonal entry per row, so `U`'s reach from a short rhs
stays under the abort fraction.
Variant 3 gives `b` a single nonzero, so its hyper
`U` stage runs rather than aborting.
`tau` channel through a step capture (C3's GP `L`
stage for `b`), hyper-sparse `U` when requested.
Direct check that the hyper stage really ran
(rather than aborting) on some of these.

##### to_sparse

Runs `rhs` (converted to sparse form) through `solve_sparse_into`
and asserts it matches `state.solve(rhs)` (the dense reference)
exactly — both should compute the identical sequence of floating
point operations restricted to the same reach set, just reached by
different bookkeeping, so unlike `approx_vec`'s tolerance
elsewhere in this module (guarding against genuinely different
numerical paths, e.g. FT-updated vs freshly-refactored), this
checks bit-for-bit equality — any mismatch at all means the reach
set or the zero-management between calls is wrong.

##### sparse_solve_matches_dense_on_simple_case

Same 3x3 tridiagonal fixture as `factorize_and_solve_matches_expected`.

##### sparse_solve_matches_dense_with_ft_updates

Same fixture (and update sequence) as
`ft_update_chain_of_two_matches_full_refactor` — `state.r_etas`
is non-empty here, exercising the sparse path's R-eta stage
(unchanged from the dense path, but only actually run if this
wiring is correct).

##### sparse_solve_repeated_calls_reuse_scratch_correctly

A larger (6x6), more sparsely-structured matrix — enough steps
and fill-in variety that the reach set genuinely differs across
calls — solved for a long, varied sequence of sparse right-hand
sides (single nonzero, several scattered nonzeros, fully dense,
and all-zero) through the *same* `scratch`/`gp` buffers, back
to back. This is the specific scenario `l_solve_sparse_into`'s
"z must be all-zero on entry" precondition depends on
`solve_sparse_into`'s own end-of-call `fill(0.0)` to uphold —
if that cleanup were wrong or incomplete, an *earlier* call's
leftover values would corrupt a *later* call's result, so
running many varied calls in sequence and checking every one
(not just the first) is the point of this test.
The buffer must be back to exactly zero after the last call too
— not just "happened to match the expected output" — since
that's the invariant the *next* caller (whoever it is) relies on.

##### sparse_solve_matches_dense_after_reordering_u_seq

`solve_sparse_into` (sparse `L` + dense `U`) must keep matching
the dense reference through *repeated* `u_seq` reordering
(every `try_update` removes one eta from wherever it sits and
appends a fresh one at the end, shifting everything after the
removal point down by one) — a single update, as the other
FT-update tests already exercise, isn't enough to be confident
this stays right across several. Five sequential updates on a
6x6 basis, each replacing a different slot (including slots at
both ends and the middle of the current `u_seq`, so removals
happen at varied positions), checked against the dense
reference for a run of varied sparse right-hand sides after
*every single* update — not just the final one.
Updates hit slot 4 (near the end), then 0 (the start), then 5
(the new end), then 2 (the middle), then 1 — deliberately not a
monotonic sequence, so `u_seq`'s position-vs-slot relationship
is scrambled well beyond a simple "always append" pattern.

##### should_use_dense_solve_flags_dense_rhs_and_not_sparse

A rhs with 5 of 10 entries nonzero exceeds DENSE_RHS_FRACTION (0.4).
The result-density gate (`docs/lu_comparison_enomoto_vs_highs.md`
§2.7): a channel whose *results* keep coming back dense must end up
on the dense path even when every right-hand side it is handed is
sparse enough for `should_use_dense_solve` alone to say otherwise —
and must find its way back to the sparse path once the results turn
sparse again, since the average is recorded on both branches.

##### density_gate_flips_a_sparse_rhs_channel_dense_and_back

Untouched history: dispatch is exactly `should_use_dense_solve`'s.
Fully dense results, iteration after iteration: the running
average climbs past EXPECTED_DENSE_FRACTION (0.35) and the same
sparse rhs now dispatches dense.
...and back: nothing latches, because the dense branch records
its own result density too.
Every FTRAN entry point reports the nonzero count of the result it
just wrote — the measurement [`FtranDensity::record`] is fed — and
the dense and sparse paths agree on it, since they compute the
identical vector.

##### solve_paths_report_the_result_nonzero_count

Lower-bidiagonal `B`: `B^-1 e_0` fills in over *every* row, so a
one-nonzero rhs has a fully dense result — exactly the case the
input-side test alone cannot see coming.
A dense-coefficient basis (every column of `B` has all `m` entries,
well past `DENSE_ETA_FRACTION` after a couple of FT updates) run
through several `try_update` calls with equally dense entering
columns, then cross-checked against a completely independent full
refactorization of the final basis — the same style of ground truth
the sparse-fixture tests above use, just sized and shaped to
actually exercise `HybridVec`'s dense arm instead of its sparse one.

##### ft_update_matches_full_refactor_on_dense_basis

Dense entering columns (every entry nonzero), replacing a few
different slots.
`solve_sparse_into` must still agree too, even though a dense
rhs is routed around it at the `simplex.rs` call sites (see
`should_use_dense_solve`'s own docs) — it remains public API and
must stay correct regardless of caller choice.

## 前処理コア (presolve.rs / aggregator / redundancy / scaling / propagate / colsingleton / doubleton / freevar)
コード中にあった開発経緯・計測値・却下案などのコメントを移したもの (原文の英語のまま)。

### src/presolve.rs

#### モジュール冒頭 (//!) — 旧モジュール文書全文 (パイプライン構成と経緯)

Shared presolve pipeline: **the same** scaling, redundant-equality
removal, bound-propagation, and (row/column-singleton, doubleton,
dual-fixing) elimination passes feed both `simplex.rs` and
`interior_point.rs` — there is exactly one implementation of each pass,
run identically by both engines through the single [`run_extended`]
entry point, not two parallel copies (or two different pipelines) that
could drift apart.

**Shape**

Both engines want the same `A x = b`, `G x <= h` shape (variable bounds
folded into `G` as single-variable rows — see [`build_a_g`]), so the
pipeline itself is expressed purely in terms of that shape and knows
nothing about either engine's own internal representation
(`interior_point`'s KKT blocks, `simplex`'s `StdForm`):

  1. [`scaling::compute`] + [`scaling::apply`]: modified Ruiz
     equilibration, run once on the original (unscaled) `A`/`G`/`c`.
  2. [`redundancy::reduce_equalities`] + [`redundancy::reduce_inequalities`]:
     drops duplicate/linearly-dependent rows from the scaled `(A, b)`,
     and duplicate/dominated rows from the scaled `(G, h)`. Both run once
     here, before the round loop below — but [`redundancy::reduce_inequalities`]
     (a cheap O(nnz) hash pass, unlike [`redundancy::reduce_equalities`]'s
     expensive QR/Gaussian elimination) also runs again at the *end* of
     every outer round, since `doubleton`/`colsingleton` rewrite `g`'s real
     inequality rows during substitution and can turn two originally-
     distinct rows into duplicates this pre-loop call could never have
     seen (see that call site's own docs).
  3. [`run_extended`]'s own round loop: [`propagate::propagate`]
     (activity-bound constraint propagation, tightening variable bounds
     and dropping/detecting redundant/infeasible rows) →
     [`dualfix::fix_dominated_variables`] (fixes any variable whose
     objective cost prefers a direction no real row resists, straight
     off the coefficient matrix) → [`rowsingleton`], [`doubleton`], then
     an *inner* fixpoint of [`rowsingleton`] <-> [`colsingleton`] alone
     (up to `inner_rounds` times, without repaying `propagate`/
     `dualfix`'s own cost — colsingleton eliminating a variable can turn
     a row rowsingleton had no reason to touch into a fresh row
     singleton, and vice versa, so this pair alone can have more to
     find after its own first pass; `doubleton` itself isn't part of
     this inner repetition — measured to be a net *regression* when it
     was), the whole thing repeated for up to `rounds` outer passes
     since a bound `propagate` tightens can unlock a `dualfix`/
     singleton/doubleton reduction the previous outer pass couldn't yet
     see. Every stage here retries on *every* outer pass — a genuine
     fixpoint loop over the whole reduction set (the same "keep
     retrying each individual reduction until none of them find
     anything" shape HiGHS's own presolve driver uses), not a loop with
     one technique singled out for an early, hardcoded cutoff — except
     `doubleton`, which is retried every pass only *until* one of its
     own calls finds nothing, then latches off for the rest of this
     run (see [`run_extended`]'s own docs, and `doubleton_active`'s,
     for why a fixed round cap and an unconditional per-round retry
     were each measured worse than this latch on the full Netlib set).
     All of these stop early, before their own cap, once a pass changes
     neither row count nor (for the outer loop) any bound — a fixpoint:
     every stage here is a deterministic function of exactly that
     state, so a pass that changes nothing leaves nothing for a further
     pass to find either.

[`run_extended`] packages exactly this sequence into the one call site
both `simplex.rs` and `interior_point.rs` use, and returns every
eliminated variable's [`colsingleton::Substitution`] for the caller to
recover after solving (`simplex.rs`'s `unscale_result`,
`interior_point.rs`'s `unscale_with_substitutions` — same reverse-order
recovery, one implementation of the *technique*, two small call-site
adapters). An earlier version of this pipeline kept a second,
elimination-free entry point (`run`) that `interior_point.rs` used
instead, back when it had no mechanism to recover an eliminated
variable's value — removed once that mechanism was added, so every
technique ported into this pipeline (present or future) now benefits
both engines without a per-technique decision about which pipeline it
belongs in.

`simplex.rs` builds `StdForm`'s explicit `lb`/`ub` (rather than leaving
bounds as constraint rows with their own slack — a variable's bound is
represented as a bound, in both engines, not as an extra artificial/
slack variable) straight from [`ExtendedPresolveResult`]'s own `lb`/
`ub`/`real_rows`/`real_rhs` fields — the same split [`propagate::propagate`]
already computed internally, exposed here instead of `simplex.rs`
re-deriving it with its own [`propagate::extract_bounds`] call on the
just-rebuilt `g`/`h`. `interior_point.rs`, by contrast, wants bounds
folded into `G` (its central-path Newton iteration has no separate
bound-handling machinery), so it reads [`ExtendedPresolveResult`]'s
`g`/`h` fields instead — both are the same [`propagate::propagate`]
final state, just exposed in whichever shape each caller wants. The
genuinely remaining multi-variable rows (`real_rows`/`real_rhs`) become
ordinary `Eq`/`Le` rows, handled by whatever feasibility mechanism each
engine already has (interior-point's central-path Newton iteration; the
simplex method's own phase 1 / dual-feasible crash) — this pipeline
introduces no new variable of its own to either engine's standard form.

#### 構造体 ExtendedPresolveResult — 旧ドキュメント (逆順復元の理由、g/h と分離形式)

The result of running the full shared presolve pipeline once: the
scaled-and-reduced problem data, the [`Scaling`] needed to map a
solution back to the original variables (via [`scaling::unscale_x`]),
an `infeasible` flag `propagate` can raise directly (an activity bound
proving a row can never be satisfied) without either engine having to
run its own solve loop first, and every variable
[`doubleton::eliminate_doubleton_equalities`]/
[`colsingleton::eliminate_singleton_equalities`] substituted out along
the way — the caller must recover each one's true value via
[`colsingleton::Substitution::value`] *before* unscaling (these
coefficients are in [`run_extended`]'s scaled space, unlike
`colsingleton`'s old standalone, pre-scaling call site), and in
**reverse** discovery order: a later round's substitution can
reference a variable an *earlier* round already substituted out (that
variable dropped to zero remaining appearances then, so a later round
is the only one that could newly treat it as eliminable in turn),
never the other way around, so resolving latest-first is what
guarantees every `value()` call only ever reads already-known inputs.

`g`/`h` fold bounds back in as single-variable rows (what
`interior_point.rs` wants — including, for an eliminated variable, its
pinned-to-a-point `[0,0]` box-bound row, since `run_extended` already
applies that fix before deriving `g`/`h`); `lb`/`ub`/`real_rows`/
`real_rhs` are the same information already split apart (what
`simplex.rs` wants) — both are `propagate::propagate`'s own final
state, carried through here so callers needing either form never have
to re-derive it with a second `propagate::extract_bounds` call.

#### フィールド ExtendedPresolveResult::unbounded — 旧ドキュメント

`true` iff [`freevar::eliminate_free_variables`] found a free
variable that is genuinely unbounded — either no remaining
appearance anywhere (`A`'s rows or the real inequality rows) with a
nonzero objective coefficient, or exactly one inequality-row
appearance whose sign combination with that coefficient leaves it
unbounded on the objective-favored side (see that function's own
docs for both) — and `a`/`b`/`c`/`lb`/`ub`/etc. below must not be
trusted. Mutually exclusive with `infeasible` — presolve reports at
most one of the two.

#### フィールド ExtendedPresolveResult::postsolve_log — 1 本の時系列ログである理由 (greenbea のバグ)

Every eliminating step from every technique in this pipeline
(`doubleton`/`colsingleton`/`aggregator`/`freevar`'s own ordinary
[`colsingleton::Substitution`]s, and every
[`parallelcols::merge_parallel_columns`] fold), in one single
chronological log — a caller recovers every original variable's true
value by walking this log in **reverse** (see each variant's own
`value`/`apply`) — the exact reverse of the order these steps ran in
presolve.

**Must stay one interleaved log, not two separate per-kind lists
undone in two separate passes** (an earlier version of this struct
had exactly that: `substitutions: Vec<colsingleton::Substitution>`
plus a fully separate `parallel_col_substitutions`, undone as two
back-to-back loops). That earlier design's own reasoning — "a column
`parallelcols` eliminates has zero remaining row appearances the
instant it's eliminated, so no *later* round's row-based
substitution can ever reference it as a term" — is true but answers
the wrong direction: it rules out a later ordinary substitution
referencing an already-*eliminated* column, not an *earlier*
substitution referencing a column `parallelcols` merges away
*afterward*. `parallelcols` only ever removes one of a merged pair
(`eliminated`) — the other (`kept`) survives at the *same* index,
now holding a composite value, and any ordinary substitution
recorded *before* that merge whose `terms` reference `kept` is still
sitting in the (undone-first, in the old two-pass design) ordinary
list, so it read `kept`'s post-merge composite value instead of the
real pre-merge one. Confirmed as the exact mechanism behind a false
wrong-objective result on Netlib `greenbea` (see
`parallelcols-postsolve-order-bug` project memory): resolving one
chronological log in one reverse pass (`PostsolveStep` below) is the
fix — see [`PostsolveStep`]'s own docs.

#### 列挙型 PostsolveStep — 旧ドキュメント

One step of [`ExtendedPresolveResult::postsolve_log`] — either kind of
elimination this pipeline performs, kept in one shared chronological
order specifically so postsolve can undo them in a single reverse pass
(see that field's own docs for why two separate per-kind passes is
unsound). The two variants' own recovery shapes stay genuinely
different — `Sub`'s [`colsingleton::Substitution::value`] is a one-way
linear formula from already-known inputs, `ParallelCol`'s
[`parallelcols::Substitution::apply`] both reads and rewrites `kept`'s
own slot — this enum only unifies the *order* they're resolved in, not
how each one resolves.

#### 関数 run_extended — 旧ドキュメント (doubleton ラッチの経緯、colsingleton のスケール後への移動)

The shared pipeline both `simplex.rs` and `interior_point.rs` call
directly: Ruiz scaling + redundant-row removal, then up to `rounds`
outer repetitions of [`propagate::propagate`] (bound tightening) →
[`dualfix`] → row-singleton fixing ([`rowsingleton`]) →
doubleton-equality substitution ([`doubleton`], once per outer round,
until it latches off — see `doubleton_active`) → up to `inner_rounds`
*inner* repetitions of [`rowsingleton`] <-> column-singleton
substitution ([`colsingleton`]) alone, each stage able to unlock more
of the next: a bound propagate tightens can turn an infinite bound
finite (letting `dualfix` fix a previously-ineligible variable), and
either substitution pass can drop a row or zero out a variable's last
remaining appearance (letting `dualfix`'s structural lock-counts, a
later outer round, or — the inner loop's own reason to exist — the
very next rowsingleton/colsingleton pass in the *same* round find
something the one before it never would). The outer loop is a genuine
fixpoint (see `prev_signature` below): it keeps re-running this whole
stage sequence until one full round changes neither a row/column count
nor any bound — the "retry every individual reduction until none of
them find anything left" loop shape HiGHS's own `HPresolve::run` uses
(`docs/` — see the HiGHS presolve summary) — except for `doubleton`
itself, which additionally *latches off* the moment one of its own
calls finds nothing (rather than being retried every remaining round
regardless, the way `rowsingleton`/`colsingleton` are): see
`doubleton_active`'s own docs for why.

This *reworks* an earlier, narrower version of this function that
capped `doubleton` to a fixed first two outer rounds
(`doubleton_rounds = 2`) after measuring that running it every round —
this function's own original design — cost more than it returned on
several Netlib instances relative to that fixed cap (~9.6% aggregate
faster capped, 51 of 73 problems, at the time of that measurement). A
full re-measurement of the *uncapped* (every round, unconditionally)
version reproduced that regression on this codebase (+6.9% aggregate
wall-clock over 73 Netlib problems, 38 slower / 32 faster, iteration
counts essentially unchanged at -0.1% — see this crate's own benchmark
CSVs), with the worst regressions landing on problems that presolve
converges on quickly (`recipe` +332%, `israel` +315%, `cycle` +133%):
exactly the case where a fixed number of *always*-paid full-matrix
scans costs more than the reduction opportunities left to find. The
latch here is the fix for that: it keeps `doubleton`'s own scan a true
per-technique fixpoint (never capped at a fixed round count picked in
advance, unlike the reverted design) while still stopping the moment
it stops paying for itself (unlike the plain uncapped version), rather
than either. Repeating `doubleton` *inside* the inner
rowsingleton<->colsingleton loop (every inner pass, not just once per
outer round) remains a separate, still-net-negative idea (69 of 73
problems slower, +20.8% aggregate when tried) and is not what this
does — `doubleton` still runs at most once per outer round, on that
round's first inner pass.

`colsingleton` used to be the one piece of this run *before* scaling
(in original, unscaled units) as `simplex.rs`'s own separate pre-step;
folding it into this scaled pipeline instead means one consistent
coordinate system for every reduction here, and lets its own
`TOL`-based decisions benefit from scaling's numerical conditioning the
same way `dualfix`/`propagate` already do (rather than running on the
original problem's raw, possibly very large or very small, coefficient
magnitudes).

#### 関数 run_extended — ENOMOTO_PROF_PRESOLVE の導入理由

One-off, env-var-gated wall-clock breakdown of this function's own
major steps — `ENOMOTO_PROF_PHASES`'s `solve_lp_dual` timer starts
*after* this whole function returns, so it was blind to presolve's
own cost entirely; on several Netlib instances (`ganges`, `stocfor2`,
`sierra`) presolve turned out to be 75-92% of *total* solve time,
not the simplex loop `ENOMOTO_PROF_PHASES` already covers. A plain
local `Instant`/`eprintln!` here (not the atomics-based `timed!`
machinery `simplex.rs` uses) is enough since this function runs
once per solve, not once per pivot.

#### 関数 run_extended — reduce_equalities と ENOMOTO_REDEQ_MODE

Raw bounds straight off the just-scaled `g`/`h` (no propagation yet —
that only starts inside the round loop below), handed to
`reduce_equalities` purely for its own block-decomposition pre-pass's
small-coefficient edge filter (see that pre-pass's own docs on why an
unpropagated, looser bound here is safe, just more conservative, than
the fully-tightened `orig_lb`/`orig_ub` extracted again below).

`ENOMOTO_REDEQ_MODE` picks where the rank-revealing half of
`reduce_equalities` runs (analysis/presolve_pipeline_20260924_031005.md
§2.1/C1: on 89 of the 93 Netlib problems it finds nothing beyond the
exact duplicates `dedupe_rows` already drops, yet costs ~10% of the
light problems' solve time):
  0 = here, on the full scaled `A` (the historical behaviour);
  1 = (default) duplicates only, no rank detection at all;
  2 = duplicates here, rank detection once on the much smaller `A`
      left after the round loop (see below).

#### 関数 run_extended — 未接続の手法 (parallelrows/rowdominance/…) の測定

`parallelrows::merge_parallel_rows` and `rowdominance::find_dominated_rows`
(Andersen & Andersen 1995) were implemented, unit-tested, and wired in
right here for a full-Netlib A/B measurement — then removed again,
mirroring `dominatedcol`/`sparsify`'s own precedent (see either
module's own docs): both fired on **zero** of the 73 in-scope Netlib
instances (instrumented directly, not inferred from timing alone),
so wiring them in was pure candidate-search tax for no reduction
anywhere — aggregate `ours` time 3.85s unwired vs. 3.91s wired
(+1.5%), 73/73 objective values unchanged either way. Left in the
module tree, tested, for the reason each docstring gives (future
problem shapes / a relaxed finite-bounds invariant), not deleted.

Re-measured 2026-09-20 against the current pipeline (post single
dual-path unification, freevar elimination, DSE refresh-on-refactor —
all postdate the original measurement above): all six previously-
shelved reductions (`parallelrows`, `rowdominance`, `dominatedcol`,
`stuffing` here plus `sparsify` once per outer round right before
`colsingleton` and `smallcoeff` once at the very end) wired in
together, full 73-problem set, 73/73 still solved to optimality with
matching objectives either way (the `smallcoeff`-wiring `perold`
crash this module's docs warned of did *not* reproduce under the
current pipeline) — but aggregate `ours` time still regressed, 4.248s
unwired vs. 5.002s wired (+17.8%), concentrated on the same kind of
degenerate/shape-sensitive instances this crate's history keeps
finding for structural presolve changes: `cycle` +289%, `perold`
+88%, `wood1p` +55%. 10 of 73 instances improved (best: `scfxm2`
-23%), nowhere near enough to offset the losses. Conclusion
unchanged: left unwired.

#### 関数 run_extended — orig_lb/orig_ub の凍結

Frozen once, before any round's `propagate` call ever runs — see
`dualpropagate::run`'s own docs for why it needs the model's
*original* bounds specifically, not whatever `lb`/`ub` a later
round's own activity-based tightening has since narrowed them to.
(One `extract_bounds` of the pre-loop `G` serves both this and the
first round's `propagate`, see `carry` below.)

#### 関数 run_extended — doubleton_active ラッチ

Latches off permanently the first time a round's `doubleton` call
finds nothing: unlike `rowsingleton`/`colsingleton` (cheap enough to
keep re-trying every round regardless), `doubleton`'s own full-matrix
scan is exactly the cost the measurement in this function's own docs
found *not* worth paying once it stops finding anything — this stops
calling it the moment that happens, rather than either an arbitrary
fixed round cap (the earlier, narrower `doubleton_rounds` design) or
paying for the scan on every one of up to `rounds` rounds regardless
of whether a later round's `propagate`/`dualfix`/`rowsingleton`/
`colsingleton` reductions could in principle re-expose a new
doubleton-equality row (measured to be rare enough in practice that
this one-way latch is worth its own presolve-time savings).

#### 関数 run_extended — dualpropagate_active ラッチ

Same one-way latch, same reason: `dualpropagate`'s own transpose-and-
propagate call is a full-matrix pass, worth skipping once a round's
call finds neither a new implied-equality row to promote nor a new
column to fix (its two reductions — see `dualpropagate::run`'s docs).

#### 関数 run_extended — parallelcols_active ラッチ (2 ストライクの理由: ganges)

Same one-way latch, same reason again: `parallelcols`'s own
signature-grouping scan is a full-matrix pass (see its own module
docs' "Candidate search" section), worth skipping once it stops
finding anything. *Not* a simple one-strike latch like
`doubleton_active` above, though — a 2026-09-20 survey of every one
of the 73 in-scope Netlib instances found `ganges`'s own first
nonzero-elimination round is round *2*, its round 1 finding nothing
at all (only `czprob`/`greenbea` find something on round 1 itself,
then again later): a one-strike version of this latch turned off
after `ganges`'s own empty round 1, before round 2 — the one that
actually matters for it — ever ran, silently losing that instance's
entire reduction (caught by re-running this exact survey after
first writing this latch as one-strike). Requires *two consecutive*
empty rounds before disengaging instead — `ganges` alone would still
cost one avoidable extra call across its own 9 rounds, judged not
worth a third latch state to also chase down.

#### 関数 run_extended — 不動点判定 prev_signature

Fixpoint detection: a round that leaves `a`/`g`'s row counts and
every bound unchanged found nothing a further round could act on
either (every stage here is a deterministic, pure function of
exactly this state), so it's safe to stop before `rounds` even on a
round that runs the full stage sequence but accomplishes nothing —
this is what turns `rounds` from "run exactly this many times" into
"run at most this many times, fewer if convergence comes first".

#### 関数 run_extended — G の分離保持 (split_enabled)

Bounds kept apart from `G` (analysis/presolve_pipeline_20260924 C13):
whenever `G` would just be `rebuild_g_ref(cur_real_rows, cur_real_rhs,
lb, ub)` of a canonical split (`propagate::split_is_canonical`), the
CSR is not built — `g_split` is set, `g`/`h` are stale, and every
reader of `G` below takes the split form instead (`GView::Split`,
`reduce_inequality_rows`, `propagate_split`), which by construction
decides exactly what it would on the materialized matrix. Between
rounds the split travels in `carry`. `ENOMOTO_T_PRESOLVE_SPLIT_G=0`
always materializes (the previous behaviour, for A/B).

#### 関数 run_extended — cur_real_rows を内側ループで更新する理由

The inner loop below rebuilds `g` every pass (to fold in
`rowsingleton`'s freshest fixes) from *this*, kept up to date
after each pass via `extract_bounds` on the just-updated `g` —
not left as this round's own initial `propagate` snapshot, which
would silently discard every row rewrite doubleton/colsingleton
made in an earlier inner pass (see the inner loop's own docs).

#### 関数 run_extended — 等式行伝播 (eqprop) の位置と回数

Equality-row counterpart of the `propagate` call above (see
`propagate::propagate_equalities`'s own docs). Run for the first
two outer rounds — the round count that already captured every
forcing row and bound tightening in the 93-problem measurement
(analysis/greenbea_20260921_230908.md §7.1); later rounds found
nothing further but still paid for the full-matrix scan.

Tried running this pass *after* `dualpropagate`/`aggregator`/
`parallelcols` instead, so it would only bound whatever column
none of those three could already eliminate outright (they each
need a column still unbounded on their own side — see every
module's own docs). That ordering did preserve more of
`aggregator`'s reach on `stocfor2` (its own motivating instance),
but cost most of `greenbea`'s win (M-tracked columns 3,569 -> ~2k
instead of ~300, since several outer rounds' worth of `aggregator`
substitutions consume equality rows this pass would otherwise
have used) and, measured on the full 93-problem set, a *worse*
aggregate `ours` time than running here (52.1s vs 50.9s) despite
"fixing" `stocfor2` partway — `pilot87`/`d2q06c` regressed instead
under that ordering. Running here, before `dualfix`, remains the
best aggregate result found; `stocfor2`'s own regression (~+90%,
absolute ~0.13s) is this trade-off's known remaining cost — see
this function's own module docs and the loop's analysis file for
the full comparison table.

`ENOMOTO_T_EQPROP_SKIP_IDLE=1` (default 0): once a round's call
reports no forcing row, fixed column or tightened bound, skip the
remaining eqprop rounds (C20; not guaranteed identical — a later
round starts from tighter bounds and could still find something).

#### 関数 run_extended — stuffing を接続しない理由

`stuffing::fix_singleton_columns` was implemented, unit-tested,
and wired in right here for a full-Netlib A/B measurement — then
removed again, joining `dominatedcol`/`sparsify`/`parallelrows`/
`rowdominance` (see the block above and each module's own docs):
it fired on **zero** of the 73 in-scope Netlib instances
(instrumented directly), and its own timing was within this
machine's measured ~20% run-to-run noise band either way (three
repeats each, total `ours` time across 72 of the 73 problems:
3.40-4.25s unwired vs. 3.68-3.97s wired — `cycle` excluded from
this comparison since it reports a wrong objective in *both*
configurations, a pre-existing bug unrelated to this pass; see
this crate's own benchmark notes). Exactly the shape the paper
itself predicts (Gamrath et al. 2015, §6): on a generic MIPLIB-
style test set stuffing fires on well under a quarter of
instances and fixes under 1% of variables even then — the
technique is aimed at supply-chain-shaped models with many
flexible-slack singleton columns, a structure no Netlib LP here
happens to have. Left in the module tree, tested, for the same
reason as its neighbors: a future problem shape (or this crate
someday handling true MIP columns, where the paper's own
reported gains were largest) could still exercise it.

#### 関数 run_extended — dualpropagate の 2 つの縮小

Two reductions off one dual-feasibility propagation (see
`dualpropagate`'s own docs for both): promote every inequality
row it proves tight in every optimal solution into the equality
system outright — `doubleton`/`colsingleton`/`rowsingleton`
already know what to do with a true equality, so this needs no
new substitution logic of its own, just a relabeling of which
system a row lives in before those passes run below — and fix
every column whose reduced cost the same propagated dual box
proves one-signed everywhere (HiGHS's own "dominated column";
see `dualpropagate`'s own "Column fixing" docs section), applied
the same way `dualfix`'s own fixes are just above.

#### 関数 run_extended — foldfixed を毎ラウンド実行する理由

Fold every column fixed so far (by `dualfix`/`dualpropagate` just
above, by an earlier round's `rowsingleton`, or from the model's
own input bounds) straight out of `A`'s equality rows and `G`'s
real inequality rows — see `foldfixed`'s own docs for why this
needs its own pass: fixing a bound alone leaves a row's *literal*
term count unchanged, which would otherwise hide a row that just
became a genuine `rowsingleton`/`doubleton` candidate (or short
enough for `aggregator`'s implied-free gate) behind stale dead
weight until some *later* round's `extract_bounds` call happened
to notice. Run unconditionally every round rather than gated on
"did anything get fixed this round" — same reasoning as
`reduce_inequalities(round)`'s own unconditional placement
further down: an O(nnz) scan cheap enough that the bookkeeping
to skip it (correctly, across every source of a fix — including
`rowsingleton`'s own, decided later in this same round's inner
loop and easy to under-count here) isn't worth it.

Skipped (bit-identical) when it would hand its input back: every
row non-empty, no stored zero and no fixed column — then each
row survives verbatim with an untouched rhs, and `A` (canonical)
would be rebuilt into itself.

#### 関数 run_extended — 内側ループと doubleton の扱い

Inner fixpoint: rowsingleton -> colsingleton, up to `inner_rounds`
times within this same outer round (before `propagate`/`dualfix`
run again) — colsingleton eliminating a variable can turn a row
rowsingleton had no reason to touch into a fresh row singleton,
and vice versa, the same "later step unlocks an earlier one"
logic the outer round loop already relies on, just at a finer
grain and without repaying `propagate`'s own cost each time.
Stops early on the same row-count fixpoint signature the outer
loop uses (cheaper here: `lb`/`ub` aren't touched by doubleton/
colsingleton, only by `rowsingleton`'s own `fixes`, already
folded in before the signature is taken).

`doubleton` runs on every outer round's first inner pass until it
latches off (`doubleton_active`, see its own docs above) — no
longer gated by a fixed round count (see this function's own
docs for the earlier, narrower `doubleton_rounds`-capped version
this reworks). Repeating it on every one of this inner loop's
own passes (alongside rowsingleton/colsingleton) remains the
separately-measured net regression described there and is still
not done — only the *outer*-round gate was replaced with the
latch.

#### 関数 run_extended — doubleton 消去変数の即時固定

Pin every newly eliminated variable's bounds to `[0, 0]`
*now*, not deferred to this function's own end-of-run
fix-up (see that fix-up's own docs for the general reason):
this inner loop's own next iteration calls `rebuild_g`
again with these same `lb`/`ub`, and `rebuild_g` emits a
box row for *every* variable with a finite bound with no
notion of "already eliminated" — leaving a substituted
variable's original bounds live would reintroduce it as a
free column for that next `rowsingleton`/`colsingleton`
pass to see and (incorrectly) act on again.

#### 関数 run_extended — colsingleton 消去変数の箱制約行を落とす理由

Drop each eliminated variable's own (now-stale) box-bound
rows from `g` before folding in `cs.extra_g_rows` — unlike
`doubleton` (which never adds these rows back for an
eliminated variable in the first place), `colsingleton`
doesn't touch `g`'s existing rows at all, so its eliminated
variable's original bound rows would otherwise survive
untouched: a "phantom" column with zero cost and no `A`
appearances, but *still* carrying its real finite bounds, is
free to sit anywhere in that (possibly huge, post-Ruiz-
scaling) range without affecting feasibility or the
objective — harmless on its own, but exactly the kind of
leftover structure that let a *later* round's `dualfix` (see
its own module docs on this) or a subsequent chain step
reason about this variable as if it still had independent
degrees of freedom, instead of the single value its own
substitution now fully determines.

#### 関数 run_extended — 新しい G の組み立て

New `G`: every row of the current one except eliminated
variables' single-entry rows, then `cs.extra_g_rows` —
i.e. `csr_from_rows` of those rows, assembled straight
into a `CsrRowBuilder` (from the split form when `G` is
held split: its real rows, then the bound rows of the
not-eliminated columns, from the bounds *before* the
pinning below). A row the builder rejects (a repeated
column) falls back to building that row list explicitly.

#### 関数 run_extended — 内側パス後の再分解 (extract_bounds(inner))

Re-split the just-updated `g` back into its real (multi-
variable) rows for the *next* inner pass's own `rebuild_g`
call — cheap (a single scan of `g`, not a re-run of
`propagate`'s own activity-bound derivation), and necessary:
without it the next pass would silently discard every row
rewrite `doubleton`/`colsingleton` just made, reintroducing
this pass's already-eliminated variables into a stale copy
of the original row. A row that substitution collapsed from
multi-variable down to a single variable (e.g. `-a-2b<=-6`
becoming `-3a<=-6` once `b=a` is substituted in) comes back
from `extract_bounds` as a *bound*, not a row — folded into
`lb`/`ub` here (tighter of the two) rather than discarded,
since dropping it would silently lose a real constraint.

Skipped when it would be an exact round trip: `g` is still the
`rebuild_g_ref` output of this pass (no doubleton rewrite, no
colsingleton substitution since), and every real row is
already in the form `rebuild_g_ref` stores it (not a single
entry, strictly ascending columns, no stored zero) — then
`extract_bounds` would hand back `lb`/`ub` and the real rows
and rhs bit for bit.

#### 関数 run_extended — Aggregator の配置・測定・行横断版の経緯

Aggregator (HiGHS's own name; `HPresolve::aggregator`): eliminates
every column a single one of `A`'s own equality rows already
proves implied-free — its box bound already forced redundant by
that row's own activity — reachable through >= 2 such rows, with
no `colsingleton`-style bound-preservation row ever needed (see
`aggregator`'s own module docs for the full history: a first
version with no implied-free gate at all was a severe regression;
a second, cross-row-aggregate version fixed that but produced a
false `Unbounded` on `shell`, caught by this crate's own
objective-mismatch check; this row-local version is the one
that's actually correct and wired in). Placed right here,
mirroring HiGHS's own placement in `HPresolve::presolve`
(`HPresolve.cpp:5901-5917`: right after its fast singleton/
doubleton loop converges, each outer main-loop iteration) — this
crate's own outer round loop already re-enters
`rowsingleton`/`doubleton`/`colsingleton`'s inner fixpoint on the
next round whenever this call changes anything (via the
`signature` fixpoint check below), giving the same "called
repeatedly, cascading with the fast loop" behavior HiGHS's own
`problemSizeReduction() > 0.05 -> continue` re-entry achieves,
without needing a separate re-entry trigger of its own.

Measured on the full 73-problem Netlib set (`ENOMOTO_DISABLE_AGGREGATOR`
A/B, two runs each way): aggregate `ours` time is statistically
indistinguishable from unwired (4.326-4.335s wired vs.
4.215-4.343s unwired — well inside this machine's own ~3% run-to-
run spread), 73/73 objectives matching either way (`cycle`'s own
pre-existing ~3e-4 mismatch unaffected). Individual instances
move more than that noise band in both directions: `stocfor2`
(this module's own motivating instance) -34% (0.191s -> 0.126s,
iterations 1665 -> ~1550), `shell` -30%, `sc205`/`scrs8`/
`scorpion` -21% to -29%; `maros` +59% (951 -> 889 iterations, but
each one costlier — the same fill-in-vs-iteration-count tradeoff
this crate's history keeps finding on specific instances),
`recipe`/`finnis`/`capri`/`agg3`/`scagr25`/`scfxm3` +18-49% (all
small in absolute time). Net: worth keeping wired in, unlike this
module's own two earlier reverted attempts — genuine, reproducible
wins on several instances against a wash everywhere else, not a
one-sided regression.
`aggregator`'s cross-row generalization
(`eliminate_implied_free_columns_xrow`, see that function's own
docs) fixes the correctness bug that sank an *earlier* cross-row
attempt (a false `Unbounded` on `shell`, root-caused: a
candidate's justification is now recomputed from live rows with
current content immediately before elimination, never trusted
from the snapshot candidate-generation pass — see that
function's own docs for the exact mechanism and the numeric
trace on `shell`), and is available here via `ENOMOTO_XROW_AGGREGATOR`.

**Stays opt-in, row-local stays default** — a first measurement
(2026-09-22) was accidentally taken on a stale feature branch 44
commits behind `main` (missing this file's own `eqprop`
wiring above and other propagate/dualpropagate strengthening),
where `greenbea` alone was pathologically slow (3,569 structural
columns left genuinely unbounded post-presolve, ~9-11s) and
dominated the 93-problem aggregate enough to show cross-row as a
reproducible ~12% win. Re-measured on actual `main` (3 reps each,
`greenbea` correctly down to 367 unbounded columns / ~0.6s there):
row-local 54.69s/53.49s/52.02s (mean ~53.4s) vs. cross-row
56.65s/50.25s/55.99s (mean ~54.3s) — the two configs' ranges
overlap and the means are within a percent of each other, i.e. a
wash, not the clean win the stale-branch measurement showed. 0/93
objective mismatches in every rep either way. Kept opt-in rather
than flipping the default a second time on inconclusive numbers —
see `presolve-fxhash-and-rebuildg-measured` and the follow-up
memory on this specific mismeasurement for the full writeup.

#### 関数 run_extended — Aggregator v2 を既定にした経緯

Default since 2026-09-23 (analysis/stocfor2_presolve_20260923.md):
stocfor2 1652x1766 -> 950x1072 after presolve, -65% solve time.

#### 関数 run_extended — ParallelColumns の配置・測定・既定オン化・greenbea 偽 Infeasible 修正

ParallelColumns (see `parallelcols`'s own module docs): placed
right after `aggregator`, mirroring HiGHS's own log grouping of
"Aggregator" and "Parallel rows and columns" as adjacent passes
within the same outer main-loop iteration. Latched off after two
*consecutive* empty rounds (see `parallelcols_active`'s own docs
for why one strike isn't enough here, unlike
`doubleton_active`/`dualpropagate_active` above) — a 2026-09-20
survey of every one of the 73 in-scope Netlib instances found
only three (`ganges`, `czprob`, `greenbea`) with any nonzero-
elimination round after the first, so this latch skips the
(otherwise pure-overhead) repeat scan on most rounds of the
other 70.

**Measured on the full 73-problem Netlib set (2026-09-20,
`ENOMOTO_ENABLE_PARALLELCOLS` A/B, before this latch existed):
net regression, +8.6% aggregate `ours` time (4.372s -> 4.746s),
concentrated on the same kind of degenerate/shape-sensitive
instances this crate's history keeps finding for *every*
structural presolve extension tried so far** (`aggregator`'s own
two earlier reverted attempts, the 6-technique bundle,
`parallelrows`/`dominatedcol`/`rowdominance`/`sparsify`/
`stuffing` — see each module's own docs): `wood1p` +33% (0
eliminations there, every round — pure candidate-search tax,
exactly what this latch now heads off), `scfxm3` +28%, `perold`
+22%, `maros` +23%, `pilotnov` +11%, `25fv47`/`degen3`/`stocfor2`
+4-10%. A follow-up 2026-09-21 measurement (after this latch, and
after the false-`Infeasible` fix below) found the same
instances' iteration counts don't uniformly increase — on
several (`nesm`/`scfxm3`/`ganges`) they actually *decrease* while
wall time still rises, because `XB_DRIFT_REL_TOL`-triggered
refactorizations increase 2-4x (see
`parallelcols-regression-mechanism` memory) — a real but so far
unaddressed cost, not a correctness concern.

**Turned on by default anyway (2026-09-21)**, at the user's
explicit direction, to make forward progress on the actual
structural win (`standgub`'s 908 -> 830 columns, matching HiGHS's
easier exact-cost-ratio subset of its own 396-column "Parallel
rows and columns" reduction there) while leaving the refactor-
frequency regression above as deliberately deferred future work
— mirrors `aggregator`'s own `ENOMOTO_DISABLE_AGGREGATOR` opt-out
precedent instead of staying opt-in.

Before flipping the default, a separate correctness bug was
found and fixed (see `parallelcols-greenbea-false-infeasible`
memory, and the merge loop's own comment in `parallelcols.rs`):
a merge with an opposite-signed leading coefficient could turn a
`kept` column genuinely free (`lb=-inf` *and* `ub=+inf`), which
`simplex.rs`'s own `x_j = x_j^+ - x_j^-` split handles
correctly on its own, but whose two split halves are forced onto
*exactly* the same rows with opposite coefficients — degenerate
enough on a real Netlib instance (`greenbea`, 5405 columns) to
exhaust `extended_dual`'s own `MAX_ITERS` budget, falling back to
the classical `BIG_M` path (already known unreliable — see
`bigm-fallback-invalid-reference` memory), which then reported a
false `Infeasible`. Fixed by rejecting that specific fold
outright rather than by touching anything downstream.

#### 関数 run_extended — 不等式行重複削除を毎ラウンド行う理由と測定

Re-run the cheap hash-based duplicate-row pass on `(g, h)` every
outer round, not just once before this loop starts (the original
design, mirroring `reduce_equalities`'s own one-shot placement) —
unlike that rank-revealing QR/Gaussian-elimination pass (expensive,
and gated to run once for that reason, matching HiGHS's own
`removeDependentEquations`), this one is a single O(nnz) hash scan,
and `doubleton`/`colsingleton` above rewrite `g`'s real inequality
rows during substitution (see either module's own `&g`/`&h` in its
signature) — so two originally-distinct inequality rows can end up
with the same coefficient pattern only *after* a shared variable is
eliminated from both, a duplicate this function's pre-loop call (on
the original, not-yet-substituted `g`) could never have seen. Run
unconditionally rather than latched (contrast `doubleton_active`):
cheap enough every round that gating it on a prior round finding
nothing isn't worth the extra bookkeeping.

Measured directly (an `ENOMOTO_DEBUG_DEDUP_ROUND`-style row-count
counter, since removed, straight before/after this exact call) on
the full 73-problem in-scope Netlib set, A/B against this same
call sitting out here vs. only once before the round loop starts
(its pre-existing placement): this mid-loop call *does* fire —
on 44/73 instances, some substantially (`ganges` drops well over
300 rows across its own several firings within one solve,
`sierra` over 150, `stocfor2`/`cycle` over 200 each) — unlike
`parallelrows`/`rowdominance`/`dominatedcol`/`sparsify`/`stuffing`
above and below, each of which fired on *zero* of these same 73.
Most of that mid-loop churn nets out to the same *final*
`g.nrows()` this function would have reached anyway (the same
duplicate row would otherwise have been resolved some other way
by a later `propagate`/`rowsingleton`/`colsingleton` pass instead)
— pure wasted work in every one of those later passes' own
per-round scans this call now heads off instead — except on two
instances where it also survives to reduce the truly *final*
post-presolve row count: `ganges` (948 -> 936, -1.3%) and
`sierra` (1097 -> 1087, -0.9%). Aggregate wall time across all 73
was a wash either way (10081.7ms without this call vs. 10091.2ms
with it, well within run-to-run noise) — kept for the two
instances' real size reduction and the wasted-work-avoided
argument above, not for any aggregate speedup this measurement
actually showed.

#### 関数 run_extended — ENOMOTO_T_ROUND_STRUCT_STOP

`ENOMOTO_T_ROUND_STRUCT_STOP=1` (default 0 = off): stop as soon as
a whole round left the structure unchanged — `A`'s row count,
`g`'s multi-entry (real) row count, the number of fixed columns
and the postsolve log length all equal to the previous round's.
Unlike the signature check below this ignores bound values, so a
round that only keeps shaving bounds (geometric convergence) ends
the loop after one such idle round instead of running to the cap.

#### 関数 run_extended — 不動点判定の相対許容 (scagr25)

Bound changes below a relative 1e-3 do not count as progress
(`ENOMOTO_FIXPOINT_EXACT` restores the exact comparison):
propagation over a cyclic row structure — which the aggregator's
folds can create (`scagr25`) — keeps shaving ever-smaller amounts
off a bound (geometric convergence), which an exact comparison
never calls a fixpoint, burning every remaining round. The
tightened bounds themselves are still kept.

#### 関数 run_extended — 遅延階数判定 (C1 option ii)

    if redeq_mode == 2 && a.nrows() > 0 {
Deferred rank detection (C1 option ii): the round loop has
removed most rows and columns by now, so the dense-QR / sparse-
elimination cost is paid on the reduced system only. Current
bounds feed only the block decomposition's negligible-edge filter
(see `reduce_equalities`' docs).

#### 関数 run_extended — 消去変数の [0,0] 固定

Every eliminated variable's true value is recovered later purely via
`Substitution::value` (see this struct's own docs) — pinned to a
single arbitrary finite point *here*, before `g`/`h` are derived,
rather than left to each caller to notice and fix up on its own
(`simplex.rs` used to do this itself, straight on `pre.lb`/`pre.ub`,
after calling this function — still does, harmlessly redundantly,
now that it's already done here). Without this, a caller that reads
`g`/`h` directly (rather than `lb`/`ub`/`real_rows`/`real_rhs`, the
split form `simplex.rs` prefers) would see an eliminated variable as
a genuinely free, zero-cost, zero-appearance column — which is
exactly the "phantom column with independent degrees of freedom"
shape `colsingleton`'s own module docs warn a *later* presolve round
could be confused by, and which would make an interior-point
method's KKT system singular in that column outright.

#### 関数 run_extended — 自由変数消去の位置

General free-variable elimination (paper §4.1): `rowsingleton`/
`doubleton`/`colsingleton` above only ever caught a free variable
appearing in exactly one or two `A` rows; this handles any remaining
one (any number of appearances, including none at all) — see
`freevar`'s own docs. Must run *after* the pinning loop just above,
not before: an already-eliminated column's own box row is long gone
by this point, so without pinning it to `[0,0]` first it would
misread here as a genuinely fresh free variable.

#### 関数 run_extended — freevar の unbounded 判定を拒否する理由

`freevar`'s "unbounded" only proves `z^1 < 0` (an improving ray
exists); it is a true unboundedness verdict only if the rest of
the problem is feasible, which presolve never checks. A caller
that must tell infeasible from unbounded refuses the verdict:
the step is skipped and the solver decides.

### src/params.rs (presolve)

#### 定数 SUBSTITUTION_PIVOT_RATIO

- 【元: aggregator.rs】 Mirrors `colsingleton`/`freevar`'s own pivot guard exactly (same value, same purpose).
- 【元: colsingleton.rs】 Minimum `|coeff| / max|row|` for a column singleton to be substituted out — see the guard in `eliminate_singleton_equalities`.
- 【元: freevar.rs】 Minimum `|coeff| / max|row|` for either pass to actually eliminate a free variable through a given row — mirrors `colsingleton::SUBSTITUTION_PIVOT_RATIO` exactly (same value, same purpose: a pivot that is tiny only *relative to its own row* still amplifies whatever floating-point error the row already carries when every other entry gets divided by it). Confirmed load-bearing, not merely defensive: two real Netlib instances (`perold`, `pilot4`, both already flagged elsewhere in this crate as numerically difficult) were pushed to a false `Infeasible` — reproducing identically through `extended_dual` *and* the classical `BIG_M` path, and only when this module's own elimination ran at all — by a handful of sub-1%-of-row pivots this module used to accept unconditionally, before this guard existed.

#### 定数 MAX_FILLIN

Mirrors HiGHS's own `presolve_substitution_maxfillin` default (registered range `[0, 10]`, default `10`, `HighsOptions.h`): total new nonzeros a single column's elimination may introduce across every row it folds into, above which the column is left for a later call instead of risking a dense-equality-system blowup.

#### 定数 MAX_CONSECUTIVE_FILLIN_FAILURES

Mirrors HiGHS's own `nfail == 3` cutoff in `HPresolve::aggregator`: after this many *consecutive* fill-in rejections, stop trying the rest of this call's candidate list outright rather than keep paying for the fill-in check on an already-too-dense region.

#### 定数 DENSE_DENSITY_THRESHOLD

Density, not `p` or a dense-QR flop-count estimate, is what actually separates the two regimes — calibrated directly against measured Netlib instances, not derived analytically. The first cut at this dispatch rule used a pure cost estimate (`(n+1) * p^2`, dense QR's own flop order, thresholded so `wood1p`'s small `p` routed to dense): it fixed `wood1p` but *also* routed `standmps` (`p=268`, density 0.96%) and `fffff800` (`p=350`, density 1.6%) to dense even though the sparse method was already faster for both there (their low density means elimination stays close to its own nonzero count, with none of the fill-in blowup a size-based estimate implicitly worries about) — measured regressions of roughly 2-4x on both after that first cut. `wood1p` itself is the outlier that actually needs dense: 11.1% row density, roughly 7-30x denser than every other measured instance (`fffff800` 1.6%, `standmps` 0.96%, `sierra` 0.37%, `ganges` 0.31%, `modszk1` 0.28%, `stocfor2` 0.21%) — dense QR there stayed a bounded ~30ms while the sparse method's fill-in blew up to 962ms. `3%` sits with comfortable margin above every instance that must stay sparse and below `wood1p`'s own density.

#### 定数 PIVOT_STABILITY

Numerical-stability floor a candidate pivot must clear, relative to the current **global** maximum active entry anywhere in the matrix (not just its own column's) — see `drop_linearly_dependent_sparse`'s own docs for why "global" here, not "local to the column", is what makes this a correct rank-revealing criterion instead of merely a safe-enough pivot for solving. A different, narrower purpose than `DEP_TOL`: this only gates which *candidates* the fill-minimizing search is allowed to accept, the same role `simplex::lu`'s own `STABILITY` constant plays for the (unrelated) basis factorization.

#### 定数 DEP_TOL

`DEP_TOL * row_orig_norm` plays the same role here that `1e-9 * col_norm(orig)` plays against `|R[k,k]|` in `drop_linearly_dependent` (see that function's own docs for why a per-row-relative, not global, threshold matters — the same reasoning applies here). The row norm is the row's own *original* norm (computed once, before any elimination).

#### 定数 PARALLEL_DECOMPOSE_ROW_THRESHOLD

Unlike every *other* `rayon` call site in this crate (all gated by `RAYON_SIZE_THRESHOLD`-style raw *problem* size, per `simplex.rs`'s own docs on measured per-element dispatch overhead), the right threshold here is total row count *within the blocks actually being split*, since a component's own elimination is real, non-trivial work per row (unlike a cheap per-element scan) — a modest absolute row count here still comfortably pays for `rayon`'s task dispatch.

#### 定数 MIN_ROWS_FOR_BLOCK_DECOMPOSE

Skipping avoids always paying for the bipartite-matching-plus-SCC pass (and, if it does find multiple blocks, the per-block `HashMap`-based column remapping and fresh `BTreeMap`/bucket/heap scaffolding for each one). Measured directly (with the earlier, coarser connected-components version of this same decomposition, before it was replaced by the finer Dulmage-Mendelsohn one — the size/regression picture below is unaffected by that swap, since both pay similar decomposition overhead on tiny inputs): every real Netlib win from decomposition (`ship12s` `p=1045`, `ship08s` `p=698`, `ship04l`/`ship04s` `p=354`, `sierra` `p=528`) has `p` well above this; every case that regressed when decomposition ran unconditionally (`sc105` `p=45`, `scorpion` `p=280`, `sc205` `p=91`, `capri` `p=142`, `standgub`/`standata` `p=160`, `recipe` `p=67`, `bore3d` `p=214`) sits below it — all by a comfortable margin, so `300` is not a tight cutoff. Every one of those regressions was itself only a fraction of a millisecond in absolute terms (these are already sub-10ms problems), but with nothing to gain there either — the decomposition's benefit scales with how much per-row elimination work it *avoids* doing across blocks, which is negligible when the whole problem is this small to begin with.

#### 定数 RAYON_SIZE_THRESHOLD

Same constant and rationale as `simplex.rs`'s `RAYON_SIZE_THRESHOLD` (this crate's own `#[ignore]`d `col_norm_fold_rayon_threshold_microbench` never found `rayon` winning, not even at 4,000,000 rows), duplicated locally rather than shared cross-module since each of this crate's rayon-threshold constants is already tuned/re-derived independently per call site (see e.g. `interior_point.rs`'s own separate `PROPAGATION_PASSES` copy for the same "each engine keeps its own tuning constant" convention).

#### 定数 SMALLCOEFF_EPS

Analogue of this solver's own primal feasibility tolerance (`simplex.rs`'s `PRIMAL_FEAS_TOL`) — the "eps" the cumulative budget is measured against, kept as this module's own copy rather than importing `simplex`'s (this pipeline is shared with `interior_point`, which has no reason to depend on `simplex`'s own module) since both represent the same underlying concept: how much primal infeasibility this solver is willing to call negligible.

#### 定数 CUMULATIVE_FRACTION

Achterberg et al.'s own `1e-1 * eps` (see the smallcoeff module docs for why this single, looser budget suffices on its own).

#### 定数 NOISE_THRESHOLD

Achterberg et al.'s own `1e-10`, floating-point noise on any realistically scaled problem.

### src/presolve/aggregator.rs

#### モジュール冒頭 (//!)

##### Why the first version of this module was reverted, and what changed

A first version eliminated *every* non-free bounded column (any bound,
not just an implied one) appearing in >= 2 equality rows, unconditionally
emitting `colsingleton`-style bound-preservation rows. Measured on the
full 73-problem Netlib set: +162% aggregate time, and a follow-up that
added a *pivot-row-only* skip (a `row_implied_bound` helper, since
removed — its logic now lives in `row_implies_own_bound`) for those extra
rows still measured +175% (worse). Both were wrongly blamed (in an
earlier version of this doc comment, and of `presolve.rs`'s own wiring
comment) on fill-in from the elimination fold itself slowing down the
simplex loop — that was never profiled and was wrong. `ENOMOTO_PROF_PRESOLVE`
showed the real cost was this *pass's own* running time: the eligibility
test ("any non-free bounded column") let through thousands of columns
with no realistic elimination (`wood1p`: 2592 "eligible" columns, 0
actually eliminated, 3260ms spent finding that out; HiGHS's own
`isImpliedFree` gate lets through only 2 columns on that same model),
each costing a fresh full-matrix rescan.

This version fixes the *performance* defect (the eligibility test is
now `row_implies_own_bound`, gating on a real implied-bound check
rather than "any non-free bounded column" — see that function's own
docs, and `RowActivity`'s for how it stays cheap), and keeps the
*safety* condition row-local: `eliminate_implied_free_columns` only
eliminates a column via a specific row `R` when `R`'s *own* activity
(using every other column's current bound, nothing aggregated in from
any other row) already proves `x_j`'s box bound redundant. Re-validated
at *elimination* time against the pivot row's *current* content (not
just at candidate-generation time against the initial snapshot): a fold
performed earlier in this same call can rewrite a row that is also some
other column's pivot candidate, and the row-local check must hold for
whatever content that row actually has when used, not merely what it
had when candidates were first collected.

##### Cross-row aggregation (the default since 2026-09-22)

A first cross-row aggregate version (intersecting every row's own
implication for a column before checking against `[lb_j, ub_j]`,
catching a column no *single* row alone justifies but several together
do) was tried and reverted early on: it eliminated `stocfor2` correctly,
matching an ablation of HiGHS's own Aggregator to within a few percent,
but produced a false `Unbounded` on `shell` — a real correctness bug
this crate's benchmark objective-check caught before it shipped, root-
caused only much later (its exact mechanism was unknown at revert time,
and `eliminate_implied_free_columns` shipped instead as the
version already known safe).

`eliminate_implied_free_columns_xrow` is the fixed reattempt: a
justifying row for a column can be *deleted* — consumed as a *different*
column's own pivot earlier in the same call — and a justification
computed once at candidate-generation time can go stale exactly that
way (confirmed as `shell`'s own actual mechanism: two columns there
mutually justify each other through one shared row; eliminating one
consumes that row, then a stale check wrongly still treats it as
justifying the other). The fix is to always recompute a candidate's
justification from *live* rows with *current* content immediately
before that specific elimination is committed, never trusting the
snapshot.

**Stays opt-in** (`ENOMOTO_XROW_AGGREGATOR` in `presolve.rs`), row-local
stays this module's default: a first 93-problem-Netlib measurement
(2026-09-22) was accidentally taken on a stale feature branch 44 commits
behind `main`, where `greenbea` was pathologically slow for unrelated
reasons (missing this crate's own `propagate_equalities` wiring, not
anything cross-row-specific) and dominated the aggregate enough to show
a spurious ~12% win. Re-measured on actual `main` (3 reps each way,
`greenbea` corrected): row-local and cross-row land within about a
percent of each other, overlapping ranges — a wash, not a reproducible
win, on this benchmark set. `eliminate_implied_free_columns` stays the
default; `eliminate_implied_free_columns_xrow` stays available (its
own correctness fix is real and independently regression-tested) and
still shares this module's helpers (`compute_row_activity`,
`residual_range`, `implied_range`, `fillin_cost`,
`crate::sparse::axpy_row`).

##### Default since 2026-09-23: `eliminate_implied_free_columns_v2`

The paragraph above is superseded for the default path: on `stocfor2`
the row-local gate left 704 of 1652 surviving columns in exactly the
shape "one equality row + one or more inequality rows", which neither
this gate (it needs >= 2 equality rows) nor `colsingleton` (it counts
the inequality rows too) can remove — HiGHS with only its Aggregator
switched off reproduces our old 1766x1652 presolved size almost exactly.
`eliminate_implied_free_columns_v2` keeps the cross-row version's
live re-validation (the `shell` fix), additionally uses one-sided
implied bounds from real inequality rows, admits single-equality-row
columns, and uses HiGHS's net fill-in with the size-2 exemption.
`ENOMOTO_ROWLOCAL_AGGREGATOR` / `ENOMOTO_XROW_AGGREGATOR` select the older
versions. Measurements: `analysis/stocfor2_presolve_20260923.md`.

##### Candidate order and fill-in

Mirrors `HPresolve::aggregator`'s own design (`HPresolve.cpp:6688`): all
`(row, col)` candidate pairs are collected once, sorted cheapest-first
(row-length-2-or-column-length-2 pairs before anything else, then by
`rowlen * collen` ascending — the same fill-in proxy HiGHS's own
`pdqsort` comparator uses), then processed in that order with a
`SUBSTITUTION_PIVOT_RATIO` numerical guard and a `MAX_FILLIN` cap (HiGHS's
own registered default, `presolve_substitution_maxfillin = 10`) — a
candidate whose fold would exceed it is left for a later call rather than
forced through. Three consecutive fill-in failures abort the rest of this
call's candidate list outright (mirrors HiGHS's own `nfail == 3` cutoff:
"indicates the rows/columns are becoming too dense for substitutions").

##### One non-cascading call; repetition is the caller's job

Like `colsingleton`'s own single pass, this computes implied bounds and
candidates once from an input snapshot; it does not loop internally to a
fixpoint. `presolve.rs`'s own round loop is what should call this
repeatedly (HiGHS itself calls its `aggregator` once per outer main-loop
iteration, right after its fast singleton/doubleton inner loop converges,
re-entering that inner loop whenever `aggregator` shrinks the problem —
`HPresolve.cpp:5901-5917`) so that a column exposed as implied-free only
*after* an earlier fold, or after `rowsingleton`/`colsingleton` tighten a
bound, gets caught on the next call rather than never.

##### Which rows justify / get folded (row-local & xrow versions)

Only `A`'s equality rows are used both as elimination pivots *and* as
the implied-bound justification (an inequality row can't be solved for
one variable in terms of the others the same way, and `G`'s real rows
are never used to justify an elimination even indirectly — the same
staleness hazard the cross-row version's own fix above addresses for
`A`'s rows would need its own analogous argument to extend safely to
`G`, not yet made); `G`'s real rows still get folded like any other row
referencing an eliminated column, exactly as `colsingleton`/`freevar`
already do — they just never contribute to deciding *whether* to
eliminate. Like every other pass in this crate, only appearances in
`A`'s own rows (plus `G`'s real, multi-variable rows, for fold purposes
only) count — a variable's own box-bound rows in `G` never count (same
convention `dualfix`/`colsingleton`/`freevar` use). Free variables
(`lb == -inf && ub == inf`) are left to `crate::presolve::freevar`, which
needs no implied-bound justification at all since a free variable's
bound is already vacuous. (Note: v2 later relaxed the "only `A` rows
justify" rule — see `eliminate_implied_free_columns_v2` below.)

#### 構造体 RowActivity

An earlier version of this module instead recomputed each column's
residual from scratch (an `O(row_len)` activity scan over the row's
*other* terms, once per nonzero), making the caller `O(row_len^2)` per
row; on a real Netlib instance (`wood1p`, a max row length of 2592 out of
2594 columns) that cost ~225ms per call for zero eliminations, this
crate's `ENOMOTO_PROF_PRESOLVE` showed — exactly the kind of
self-inflicted cost the module docs warn a naive candidate scan can hide.
Rather than a per-column subtraction of a possibly-infinite running sum
(which risks the `inf - inf` case outright), this tracks how many terms
are unbounded on each side and, when there is exactly one, which —
mirroring HiGHS's own `getNumInfSumUpperOrig`/`getResidualSumLowerOrig`
pattern in `HPresolve.cpp` for the same reason.

#### 関数 row_implies_own_bound

See the module docs for why this stays row-local rather than aggregating
across every row `j` appears in (a cross-row aggregate version was tried
and reverted after producing a false `Unbounded` on a real Netlib
instance — see `eliminate_implied_free_columns_xrow` for the root-caused,
fixed reattempt).

#### 関数 eliminate_implied_free_columns_if_any

(本体コメント) Candidate pairs sorting mirrors HiGHS's own `pdqsort`
comparator in `HPresolve::aggregator` exactly (`HPresolve.cpp:6703`).
One `compute_row_activity` call per row (not per nonzero) keeps this
`O(nnz)` overall rather than `O(row_len)` per nonzero — see
`RowActivity`'s own docs on why that distinction matters.

(本体コメント, 再検証) The candidate re-check is done against the row's
*current* content: an earlier elimination this same call can have folded
into this row (if it was some other column's "other_a"), changing what it
implies about `j` since candidate generation ran on the initial snapshot
— this re-check, not just the generation-time one, is what soundness
actually depends on.

(本体コメント, other_a/other_g スキャン) Scanned fresh from the current
state — cheap now that `row_implies_own_bound` has already cut the
candidate set down to what HiGHS's own gate would (the reverted first
version's regression was exactly this scan running on thousands of
never-eliminable candidates; see the module-level history).

(本体コメント, 列→行インデックス) Lists are a *superset* (entries can
cancel to zero or rows get deleted); each query re-verifies membership
exactly as the plain scan did and sorts/dedups, so the resulting row
lists — and every decision downstream — are identical to the full-scan
version.

#### 関数 eliminate_implied_free_columns_xrow

Cross-row generalization of `eliminate_implied_free_columns` (this
module's `stocfor2` motivation: an earlier attempt at exactly this
matched an ablation of HiGHS's own Aggregator there to within a few
percent). Not wired into `crate::presolve::run_extended`'s default
pipeline — reachable only via `presolve.rs`'s own
`ENOMOTO_XROW_AGGREGATOR` opt-in gate, pending a full-Netlib reach/cost
measurement — because reproducing this generalization faithfully
surfaced a real, previously un-root-caused correctness bug (see below)
rather than the "aggregate the intersection once and go" shape the
module docs' own history describes; this function is the fixed
reattempt, not a resurrection of the original.

**The correctness-critical difference from the row-local version, and
from every earlier cross-row attempt**: a candidate's justification is
*recomputed from live rows only, with their current content*,
immediately before that specific elimination is committed — never
trusted from the snapshot candidate-generation pass, and never merely
re-validated against the one row chosen as pivot (contrast the row-local
version's own single `pivot_row` re-check at its own call site, sound
there only because the row-local version's pivot row *is* its sole
justification, so `row_deleted[row_idx]` alone is enough to catch a stale
candidate). A justifying row for column `j` can itself be *deleted* —
consumed as the pivot row of an *earlier* elimination within this same
call — while a snapshot-only computation still "sees" it as live and
unchanged. Confirmed as the actual mechanism behind the historical false
`Unbounded` on Netlib `shell` (root-caused directly, not inferred):
columns 32 and 52 there mutually justify each other through one shared
length-2 row (`0.236*x32 - 0.983*x52 = 0`); eliminating column 32 first
consumes that row as its own pivot, and a snapshot-only justification for
column 52 then wrongly treats its own bound as still implied by a row
that is already gone, dropping *both* variables' boxes with nothing left
to enforce either — `x52`'s own nonzero objective coefficient then drives
it to `-inf` under plain simplex, an entirely soundness bug in this
presolve reduction itself, not anything downstream. Re-scanning every
currently-live row for `j` fresh (rather than trusting the snapshot's
`col_rows[j]` list, which this function still uses for cheap candidate
*generation* and ordering only) is what closes this gap: a stale or
deleted justifying row simply no longer contributes to the recomputed
intersection, so a candidate whose justification depended on it is
correctly rejected instead of silently eliminated.

A closely related question — can a similarly-shaped bug hide even when
only a *single* row justifies a column, if that row (not just a
multi-row intersection) is the one that gets consumed by an earlier
elimination? — turns out to already be answered by the row-local
version's own design: there, the pivot row *is* the sole justifying row,
so `row_deleted[row_idx]` (checked before any re-validation even runs)
already catches exactly that case. The bug specific to a cross-row
version is a justifying row surviving deletion of some *other* row that
happened to be a *different* column's pivot while still being treated,
by a stale computation, as if it still backed `j`'s own elimination — a
distinction that only exists once more than one row can jointly justify
a single column.

(本体コメント, row_activity キャッシュ) Essential, not just an
optimization: without this, a row with many nonzeros gets its
`O(row_len)` activity recomputed once per column that references it,
both at candidate generation and again at elimination time —
`O(row_len)` per column times up to `row_len` columns sharing one row is
exactly the `O(row_len^2)` blowup `RowActivity`'s own docs describe an
*earlier* version of the row-local pass paying on Netlib `wood1p` (a
single row with 2592 of 2594 columns nonzero) — confirmed to reproduce
here too (0.13s -> 0.46s on the full Netlib set) before this cache was
added.

(本体コメント, live_rows 再計算) "The fix": recompute from *every
currently-live* row referencing `j` (not just `col_rows[j]`'s snapshot
list — a different column's own fold can have introduced a fresh `j` term
into a row that had none at snapshot time; omitting such a row here only
widens the intersection, i.e. makes this check *more* conservative, never
unsound) and with *current* row content, not the snapshot's.

#### 構造体 AggOptions

Each generalisation is an independent countermeasure (see
`analysis/stocfor2_presolve_20260923.md`) and is kept separately
switchable (the `ENOMOTO_AGG_*` opt-outs in `AggOptions::from_env`) so
each can be A/B-measured on its own.

#### 関数 eliminate_implied_free_columns_v2 / eliminate_implied_free_columns_v2_if_any

(元の doc コメントは v2 本体向けの説明と `_if_any` 向けの説明が一つの
doc ブロックに混在していた — v2 本体に doc が無く、`_if_any` の上に両方
書かれていた。)

(本体コメント, 行のソート) Rows are kept sorted by column so a
coefficient lookup is a binary search, not an O(row length) scan: dense
rows (`fit2d`: ~10^4 per row) otherwise make every
lookup-per-(column, row) pass quadratic.

(本体コメント, 列カウント先行) Column counts first, so every per-column
list is allocated once at its final size (building them by `push` alone
reallocated each one log2(count) times — ~6% of `stocfor1`'s solve).

#### テスト neither_row_alone_proving_it_leaves_the_column_un_eliminated

This module's check is deliberately row-local (see the module docs on
why a cross-row aggregate was tried and reverted), so even though a human
could intersect both rows' own true implications to a tighter [-95,-3]
(still not enough here, but illustrating the gap this design accepts),
this pass only ever asks a single row at a time and finds neither
sufficient -- x0 remains un-eliminated by this pass (though `A`'s
equality rows are equal to `x0`'s own true value regardless, so nothing
is *lost*, just not caught by this particular column-elimination
technique).

#### テスト non_implied_free_column_is_left_alone

(unlike the reverted first version, which would have eliminated it anyway
with an explicit bound row).

#### テスト xrow_rejects_a_justification_whose_shared_row_was_already_consumed

Regression test for the root-caused Netlib `shell` false-`Unbounded` bug
(see `eliminate_implied_free_columns_xrow`'s history above).

### src/presolve/redundancy.rs

#### モジュール冒頭 (//!)

Original module docs (design rationale / history portions):

- `reduce_inequalities`'s own duplicate-row pass over `(G, h)` is cheap enough (a single hash scan, no linear algebra) that `run_extended`'s own round loop calls it again at the end of every outer round, not just once here — in short: `doubleton`/`colsingleton` substitution can turn two originally-distinct inequality rows into duplicates only *after* this pre-loop call already ran.
- Rank-revealing elimination: both implementations (dense column-pivoted QR, sparse Gaussian elimination picking at each step the column carrying the most numerical weight and, within it, the largest-magnitude row as pivot, mirroring dense QR's own strategy) answer the identical question — a row whose residual after eliminating every previously-kept row's pivot is negligible relative to its own original norm is a linear combination of the others — just via different arithmetic paths, each cheap in the regime the other is expensive in.
- The Dulmage-Mendelsohn pre-pass: some real Netlib instances decompose into dozens of near-identical-size blocks this way (one per vessel/route/period in a multi-period scheduling LP), and instances that share no exploitable structure by plain column-disjointness alone still often decompose into hundreds of much smaller blocks once the matching's dependency structure is taken into account. Unlike using this same decomposition for LU factorization or solving, redundancy detection only ever asks a *local* per-row question ("is this row exactly some combination of these specific other rows?"), which holds unconditionally once verified — so every block is safe to check independently and in any order, including concurrently.
- **Parallelization**: extracting each row's coefficients out of the CSR `A`/`G` is independent per row, but runs sequentially rather than via rayon — profiling on this crate's target problem sizes found rayon's per-call dispatch overhead exceeding the cost of this simple scan (the same finding as `scaling.rs`'s and `simplex.rs`'s own per-iteration loops; see `simplex.rs`'s `solve_lp_dual_on` module docs). Step 1 (`dedupe_rows`) is a single sequential scan over a shared `HashSet` by design regardless — which duplicate of an equal pair survives depends on scan order, so parallelizing it would make that choice (immaterial to correctness) nondeterministic between runs.

#### 静的変数 PROF_TOTAL_STEPS / PROF_TRIVIAL_STEPS

Measurement counters answering "would a dedicated block-triangularization pre-pass (Dulmage-Mendelsohn / BTF, exposing structurally-forced 1x1 pivots before elimination starts, the way `simplex::lu`'s own `PROF_TOTAL_STEPS`/`PROF_TRIVIAL_STEPS` counters investigated for the basis LU) help `drop_linearly_dependent_sparse` the same way it was found *not* to help there" — see the `ENOMOTO_PROF_REDUNDANCY` diagnostic (`presolve.rs`'s `reduce_equalities` call site) for the answer. A step is "trivial" under the identical definition `simplex::lu::MarkowitzState::find_best_pivot` uses: the winning `(row_degree - 1) * (col_degree - 1)` Markowitz score is `0`, i.e. a structurally forced pivot a BTF pre-pass would also have found for free.

#### 関数 reduce_equalities

- Dispatch rule: see `DENSE_DENSITY_THRESHOLD`'s own docs for the rule and the real Netlib instances that motivated it.
- `lb`/`ub`: dropping an edge is safe regardless of how accurate `lb`/`ub` are (only costs recall, never soundness), so passing the model's raw, not-yet-propagated bounds — this runs before presolve's own bound-tightening rounds start — is fine: staler/wider bounds just make the negligibility test fire less often, i.e. a more conservative (coarser, never incorrect) split than the fully-tightened bounds would give.

#### 関数 dedupe_rows

Implementation note: same decisions as keying a `HashSet` on the normalized signature `[(j, bits(v/pivot))..., (usize::MAX, bits(rhs/pivot))]` (kept as `dedupe_rows_reference` for the equivalence test), but without materializing each signature as its own `Vec` and SipHash-ing it: the signature is hashed on the fly (the same multiplicative mix `reduce_inequalities` uses) and a hash hit is confirmed by recomputing the kept row's signature — normalization is deterministic — and comparing it entry by entry.

#### 関数 drop_linearly_dependent (dense QR)

- Why explicitly sequential QR: `ColPivQr::new` would read faer's *global* parallelism (`Rayon(0)` with the `rayon` feature on), which for the sizes seen here (at most a few thousand x a few hundred) buys nothing: on a fresh process it is what first spins up rayon's global pool (4 thread spawns + per-thread arenas, ~0.5 ms), every later call pays the hand-off to the pool, and the parallel reduction order made `wood1p`'s dropped-row set vary from run to run.
- Per-row relative rank test history: an earlier version used one global threshold, `1e-10 * max(n+1, p) * max_k |R[k,k]|` — on a problem with ~1600 columns and a large appended-rhs coordinate that came to ~1e-2 in absolute terms, and it dropped equality rows whose genuine independent component was of that size (confirmed on Netlib `modszk1`/`ganges`: the solves then ended at points *violating* the dropped rows by ~1e-2, with objectives "better" than the true optimum). A tiny absolute floor (`1e-300`) still catches exact zeros.

#### 関数 drop_linearly_dependent_sparse

- Why it exists alongside dense QR: dense QR's own docs used to assume "`p` is expected to be small relative to `n`" and had no fallback when several real Netlib instances violate that badly (`ganges`: `n=1681`, `p=1284` equality rows — almost every constraint is an equality), which paid for it directly — dense QR there measured at >99% of `ganges`'s *entire* presolve time, dwarfing every other technique in this pipeline combined. The sparse method's cost scales with actual nonzero fill rather than `n * p` — but that same fill-dependence is a liability on a matrix that isn't actually sparse (`wood1p`: only `p=243` but 11% row density, an order of magnitude denser than every other measured instance — fill-in during elimination blew up to 962ms there, while dense QR's cost bound doesn't care about density at all).
- Pivot selection history: candidates found via an ascending-Markowitz-degree bucket scan like `find_best_pivot`, but a candidate is only acceptable if its magnitude is within `PIVOT_STABILITY` of the current **global** maximum active entry — not, as an earlier version tried, relative only to its *own column's* current maximum. That earlier purely-local-threshold version is what `simplex::lu`'s own Markowitz factorization uses (appropriate for *solving*), but it does not work for *rank revelation*: a column's own max is trivially satisfied by its own max entry, so on real data (`ganges`) a low-degree column holding only small, easily-corrupted-by-cancellation entries got chosen as a pivot purely because it had few nonzeros, ahead of a column that was numerically dominant matrix-wide — three genuinely independent rows were misclassified as dependent (confirmed by direct comparison against the dense reference; raising the local threshold had *no* effect, proving the bug was about which column got selected, not how strong the pivot was). A purely global-norm-maximizing version (no degree preference, matching dense QR's strategy exactly) fixed that but gave up fill control entirely, causing severe fill-in blowups on several other real instances (`modszk1`, `standmps`, `wood1p`, `fffff800` all measured 3-10x slower). Gating the same degree-ascending search with a global acceptance threshold gets both: fill-minimizing order among numerically safe candidates, and a locally-large-but-globally-negligible candidate (the `ganges` failure mode) is skipped — worst case the column realizing the global max itself, which always trivially passes.
- Lazy heap maintenance: bit-identical to the eager version, which rescanned every touched column (the rhs column `n` and other long columns included) after every single step.
- `col_bits[j] < threshold` O(1) skip: same pivot choice, bit for bit; this is what keeps long runs of low-degree, tiny-valued columns (`dfl001`) from being rescanned on every single step.
- Retiring pivot row: `heap`/`col_bits` refresh is not done at the point the pivot row is removed from other columns, since the kept branch's own elimination pass touches the same columns' values again right after, and refreshing twice per step is a real, measured cost on matrices with high average column degree (`wood1p`: doing it unconditionally there as well as after elimination roughly doubled `reduce_equalities`' time).
- Dependent branch (historical, eager-heap era note): this branch never reached the post-elimination refresh pass, so `pi_cols` had to be refreshed there — otherwise a stale, too-high entry could survive in `heap` for a column whose recorded max came only from `pi`, wrongly gating out a genuinely valid pivot elsewhere via an inflated `gmax` on a later step. With the lazy heap, `pi_cols`' possible max decrease is already recorded via `note_change` beforehand.
- After elimination (historical): with the lazy heap every value change is recorded via `note_change`; no per-column rescan is needed there any more.

#### 関数 dulmage_mendelsohn_blocks

- Strictly finer than a plain connected-components partition — real Netlib instances that show as a single connected component by raw column-sharing alone (`shell`, `scsd8`, `fit1p`, `ganges`) decompose into hundreds of much smaller SCCs this way (`shell`: 531 blocks from 534 rows; `ganges`: 998 from 1284), most of them singletons.
- Soundness vs LU: LU needs blocks processed in dependency order because it *propagates computed values* forward (well, needs it for *solving* — see `crate::graph::dulmage_mendelsohn_blocks`'s own docs on why even LU *factorization* itself turns out not to need that ordering, since off-diagonal spillover entries are carried through unchanged). Redundancy detection asks a purely local question per row; once verified using the rows' full, untruncated content, it holds unconditionally. The only cost of independence is recall: a redundancy whose witness spans multiple blocks (possible here since an earlier block's row can reach into a later block's columns) goes undetected and that row is conservatively kept — never the reverse.
- Small-coefficient edge filter history: `smallcoeff`'s own module docs record two prior attempts at wiring its reduction into the live pipeline, each reverted after it numerically destabilized a real instance (`perold` newly crashing, `beale_cycling_example_terminates_correctly` newly failing its IPM cross-check) — both traced to the reduction *mutating* a row/rhs a later stage then solved against. Using the same negligibility test only to decide which edges feed a graph algorithm carries none of that risk.
- **Measured** (instrumented directly) against real Netlib instances: the filter is far from a no-op on some — `shell` drops 500 of 3550 structural edges (14%), `25fv47` 72 of 3609, `sierra` 40 of 3973 — but the block *count* barely moves (`shell` 529 -> 524, `sierra` 438 -> 438, `scfxm3` 326 -> 329, `25fv47` 247 -> 241): most negligible coefficients sit inside a block the matching would have kept together anyway. `25fv47` landing on *fewer* blocks is not a soundness concern — a maximum bipartite matching is generally non-unique, so removing an edge can steer the matcher to a different one with its own SCC condensation; not monotonic in count. A full-Netlib wall-clock A/B (73 in-scope instances, 3 repeats each side) showed no aggregate difference distinguishable from run-to-run noise (both sides in the same ~4.1-5.1s band).

#### 関数 drop_linearly_dependent_sparse_blocked

- Real Netlib multi-vessel/multi-period scheduling LPs (`ship12s`, `ship08s`, `ship04l`, `ship04s`, `sierra`) decompose into dozens of blocks of nearly identical size (`ship12s`: 12 blocks of exactly 78 rows each, plus 109 size-1 singletons) — one per vessel/route/period. A first version used plain connected components (disjoint column support only) and stopped there; it found those but left `shell`, `scsd8`, `fit1p`, `ganges` as a single fully-coupled component. Replacing it with the full Dulmage-Mendelsohn matching-plus-SCC decomposition finds much finer structure there too (`shell`: 531 blocks from 534 rows; `ganges`: 998 from 1284; `fit1p`: 605 from 627) — the matching exploits a *directional* dependency structure pure column-disjointness can never see. `wood1p` stays on the dense path entirely and is unaffected.
- Column remapping to `0..local_n`: without it every block's call would still pay for `aug_n`-sized scratch arrays (`col_rows`, `col_buckets`, `heap`/`col_bits`) proportional to the whole problem's `n`, defeating the point of splitting.
- rhs-augmentation edge case: `dulmage_mendelsohn_blocks` deliberately does not treat the rhs column as a graph edge, so two originally all-zero-coefficient rows with different nonzero rhs (`0 = 5`, `0 = 3`) land in separate singleton blocks, whereas the un-decomposed algorithm's shared rhs column would link them and drop one. Both outcomes are correct (each is its own infeasibility witness); this function is just more conservative. A row reducing to a pure rhs residual during elimination (general Farkas case) is still caught entirely locally within one block.
- LPT ordering: the biggest components are hardest to load-balance, so dispatching them first gives rayon's work-stealing scheduler the best chance of not stranding two large blocks on the same thread.

#### 関数 reduce_inequalities

- Implementation note: same decisions as the straightforward version (`reduce_inequalities_reference`), but without materializing every row and normalized signature as its own `Vec` and SipHash-ing it: rows read straight from CSR slices, signature hashed on the fly with a cheap multiplicative mix, hash hit confirmed by recomputing the class representative's signature (bit-for-bit the reference's key, since normalization is deterministic).
- No inequality analogue of step 2 rank-revealing QR: a positive combination of several `<=` rows can imply another one, but detecting that in general is Fourier-Motzkin elimination, well beyond a cheap presolve pass.

#### テスト dense_density_threshold_routes_known_instances_correctly

`standmps` and `fffff800` are the cases that specifically ruled out a pure size-based cost estimate in an earlier version of the dispatch rule — both have modest `p` but low density and must stay on the sparse path. Shapes: wood1p p=243 n=2594 nnz=70214 (11.1%); standmps p=268 n=1075 nnz=2776 (0.96%); fffff800 p=350 n=854 nnz=4775 (1.6%); ganges p=1284 n=1681 nnz=6612 (0.31%).

#### テスト dulmage_mendelsohn_blocks_splits_a_pure_chain_into_singletons

Mirrors the structure real instances like `fit1p`/`ganges` showed (hundreds of singleton SCCs) despite looking like one fully-coupled component by column-sharing alone.

### src/presolve/propagate.rs

#### モジュール冒頭 (//!)

Constraint propagation over inequality rows (Achterberg, Bixby, Gu,
Rothberg, Weninger, *"Presolve Reductions in Mixed Integer
Programming"*, ZIB Report 16-44, §3.1-3.2): tightens variable bounds
using row activity bounds, and detects rows that are always satisfied
(redundant, dropped) or always violated (the problem is infeasible).

For a row `sum_j a_ij x_j <= b_i`, the paper defines the minimal/maximal
*activity*

    inf{A_i. x} = sum_{a_ij>0} a_ij * lb_j + sum_{a_ij<0} a_ij * ub_j
    sup{A_i. x} = sum_{a_ij>0} a_ij * ub_j + sum_{a_ij<0} a_ij * lb_j

(§2, eq. 2.2/2.3). A row is *redundant* (always satisfied) if
`sup <= b + eps`, and the problem is *infeasible* if `inf > b + eps`
(§3.1). Otherwise, for each variable `x_k` in the row's support, the
activity bound `l_iS` of the row excluding `x_k` gives a tighter bound
on `x_k` (§3.2, eq. 3.4/3.5).

Variable bounds are not a separate vector in this codebase's `G`/`A`
representation — they are folded into `G`/`h` as single-variable rows
by `presolve::build_a_g`. So this module first pulls those out into an
explicit `lb`/`ub` pair via `extract_bounds` (which doubles as this
pass's working representation of "the bounds"), iterates §3.1/§3.2 over
the remaining multi-variable rows for `passes` rounds (each round
re-derives activities from whatever bounds were tightened so far — the
paper itself only does one round per presolve pass to keep the process
finite, see §3.2's `x1 - a*x2 = 0` example), and rebuilds `G`/`h` from
the surviving rows plus fresh bound rows for `interior_point`'s sake
(which wants bounds folded into `G` throughout). `PropagateResult`
*also* carries the already-split `lb`/`ub`/`real_rows`/`real_rhs`
directly, so `simplex.rs` (which wants bounds as `StdForm`'s own
explicit `lb`/`ub`, not folded into a row with its own slack) can use
those as-is instead of calling `extract_bounds` a second time on the
just-rebuilt `g`/`h` to undo the very folding this function just did.

**Parallelization**: `extract_bounds` is a scatter (any row can
tighten any variable's bound), so a naive per-row-parallel write would
race; a rayon fold/reduce would avoid the race (like
`scaling::compute`'s column-norm accumulation once did) but, per
profiling on this crate's target problem sizes, costs more in
dispatch overhead than this scan itself — so it runs as a single
sequential pass instead (see `simplex.rs`'s `solve_lp_dual_on` module
docs for the same finding elsewhere). The main §3.1/§3.2 pass loop in
`propagate` is sequential for an unrelated, non-negotiable reason
regardless of problem size: it is Gauss-Seidel by design (each row
reads whatever `lb`/`ub` the *previous* rows in the *same* pass already
tightened), so parallelizing across rows would change which bounds are
visible to which row and alter the pass's convergence behavior, not
just its speed.

#### 構造体 PropagateResult

- `#[allow(dead_code)] // the pipeline uses PropagateSplit; kept for tests / G-form callers`
- `lb`/`ub`: The same bounds already folded into `g`/`h` as single-variable
  rows, pulled back out — see the module docs for why this saves
  callers like `simplex.rs` a redundant `extract_bounds` call.
- `real_rows`: The final surviving multi-variable rows, *not* re-folded with the
  bound rows the way `g`/`h` are — i.e. `g`/`h` minus its
  single-variable rows, equivalently `extract_bounds(n, &g, &h)`'s
  3rd/4th return values, computed once here instead of twice.

#### 関数 bounds_inconsistent

A variable's own two folded-in bound rows can contradict each other —
e.g. a single-variable `x >= 10` constraint folding in against an
`x <= 5` box bound (both single-variable rows are indistinguishable to
`extract_bounds`, which just keeps the tighter of the two on each
side). That is a real infeasibility, not a representational quirk, and
must be caught explicitly before `lb`/`ub` are trusted for anything
else — every caller (`simplex.rs`'s `Tableau`, `interior_point`'s `G`
rows, `dualfix`'s own fixing rule) assumes every variable's bounds are
at least self-consistent, and `dualfix` in particular would otherwise
"fix" an already-inconsistent variable to one of its two contradictory
bounds, silently discarding the other and erasing the infeasibility.

#### 構造体 PropagateSplit

`propagate`'s outcome without the re-folded `g`/`h` — what every
caller inside the presolve pipeline actually reads (`run_extended`
works on the split `lb`/`ub`/real-row form, `dualpropagate` only reads
the propagated box), so building the CSR there was pure overhead.

#### 関数 propagate_split

- `ENOMOTO_T_PROP_RELTOL` (default 0 = off, the historical absolute-PROPAGATE_EPS
  rule only): HiGHS-style, a finite bound is only tightened when the
  improvement also exceeds `reltol * (1 + |bound|)` — stops the
  geometric shaving of bounds over cyclic row structures that keeps
  the outer presolve rounds from reaching a fixpoint.
  (定数 `PROP_RELTOL` に既定値を移した)
- Row activity counters: "Only 'how many' and 'which one, if exactly one' are ever
  read, so no per-row allocation is needed." (以前は `Vec` に集めていた)
- Forcing row (§3.1's sibling case to the redundant/infeasible
  checks just above, HiGHS's `HPresolve::rowPresolve` calls the
  same thing): if the row's own minimum achievable value
  already equals `b` (`true_inf` finite, `== b`), then
  `sum <= b` combined with `sum >= true_inf == b` leaves sum
  exactly one point, `b` — achievable only when every term
  sits at whichever bound produced that minimum (a positive
  coefficient at its lower bound, a negative one at its upper
  bound). That fixes every variable in the row outright, which
  in turn makes the row itself trivially satisfied — drop it,
  the same as the redundant case above, rather than running
  the (now moot) per-variable bound strengthening below on a
  row with no remaining freedom at all. `inf_unbounded.is_empty()`
  guarantees every bound this loop is about to read is finite
  (that emptiness is exactly what made `true_inf` a real
  number rather than `NEG_INFINITY` above).
  (注: `inf_unbounded` は現在 `inf_unbounded_count` カウンタ。`true_inf`/`true_sup` は
  リファクタで `min_activity`/`max_activity` に改名)
- Bound strengthening (§3.2): for each x_k in the row, l_iS is
  the row's minimal activity excluding x_k's own contribution.
  Only computable (finite) when no *other* variable is the
  source of an unbounded contribution.
- Final check: Bound strengthening above tightens `lb[k]`/`ub[k]` independently
  from each row's own activity check, so a pass can drive the two
  past each other even when no single row was individually flagged
  infeasible (e.g. two different rows each push towards the other
  side) — check once more after every pass has run.

#### 列挙型 GView

`G x <= h` as a pass reads it: either a materialized CSR, or the split
form `(rows, rhs, lb, ub)` standing for exactly
`rebuild_g_ref(rows, rhs, lb, ub)` — only used when
`split_is_canonical` holds, so that `extract_bounds` of that matrix
would hand back `lb`/`ub`/`rows`/`rhs` themselves, bit for bit, and a
pass can read the split form directly instead of building the CSR (the
"bounds as rows" round trip, analysis/presolve_pipeline_20260924 C13).

#### 関数 rebuild_g_ref / rebuild_g

(元コメントは 2 つの doc が連結されていた)

Rebuilds `G x <= h` from a set of "real" (multi-variable) rows plus a
fresh pair of single-variable bound rows per variable with a finite
bound — the inverse of `extract_bounds`. Shared by `propagate`'s
own ending and by `dualfix`, which also needs to fold freshly-fixed
bounds back into `G` the same way.

`rebuild_g` without taking ownership of (and so without the caller
having to clone) `rows`/`rhs`, and without allocating one `Vec` per
bound row: builds the CSR directly. Produces a bit-identical `(G, h)`
(see `sparse::CsrRowBuilder`); falls back to `rebuild_g` itself in
the rare case a real row holds a duplicate column index.

#### 構造体 EqPropagateResult / 関数 propagate_equalities

Activity-based propagation over the *equality* system `A x = b`, which
`propagate` above never sees (it is handed only the inequality system
`G x <= h`). Mirrors this module's own §3.1/§3.2 reductions, applied to
an equality row's two implied inequalities `A_i x <= b_i` and
`A_i x >= b_i` instead of one: forcing-row detection on *both* sides
(activity can only reach `b_i` with every term pinned at one bound) and
bound strengthening from whichever side is finite. Only `lb`/`ub` are
mutated; the rows themselves are left for `foldfixed` (fixed terms) and
the round loop's own rowsingleton/doubleton/colsingleton passes to
shrink.

Without this, a column that appears only in equality rows and has no
finite bound anywhere else reaches `extended_dual`'s dual simplex
unbounded on that side, which forces its far more expensive "M-side"
bookkeeping for every such column. On `greenbea` (92% equality rows)
that was 3,569 columns and an 11x blow-up in iteration count; running
this pass drops it to a few hundred columns and brings the iteration
count within 2-3x of HiGHS's own presolved problem. See
`analysis/greenbea_20260921_230908.md` for the full measurement.

- In-body: A finite bound is only replaced when the change exceeds `PROPAGATE_EPS`; an
  infinite bound is always replaced by a finite one.
  `ENOMOTO_T_EQPROP_RELTOL` (default 0 = off): additionally require a
  finite bound to move by more than `reltol * (1 + |old|)`. (既定値を定数 `EQPROP_RELTOL` へ移動)

#### テスト

- `forcing_row_fixes_every_variable_to_its_minimum_bound`: x0 in [1,3], x1 in [2,4] (folded in as their own box-bound
  rows), plus the real row x0 + x1 <= 3. That row's own minimum
  achievable activity (1*lb[x0] + 1*lb[x1] = 1 + 2 = 3) already
  equals its RHS, so it's a forcing row: satisfying `<= 3` at all
  requires x0=1, x1=2 exactly (either one any larger would push
  the sum past 3 with no room for the other to compensate, since
  both coefficients are positive). The forcing row itself, now trivially satisfied, is dropped.
- `forcing_row_with_mixed_signs_uses_the_matching_bound_per_term`: x0 in [0,10], x1 in [0,10], row x0 - x1 <= -4. Minimum activity:
  coefficient of x0 is positive -> use lb[x0]=0; coefficient of
  x1 is negative -> use ub[x1]=10. inf = 0 - 10 = -10 -- not equal
  to -4, so *this* row isn't forcing; instead pick bounds so the
  minimum lands exactly on the RHS: x0 in [2,10], x1 in [0,6],
  inf = 1*2 + (-1)*6 = -4 = b. Forces x0=2 (lb, positive coeff),
  x1=6 (ub, negative coeff).
- `eqprop_tests::forcing_row_fixes_every_term_at_its_matching_bound`: x0 in [0,10], x1 in [0,10], row x0 - x1 = -4. Minimum activity
  with x0 at lb=0, x1 at ub=10 is -10 (not -4, not forcing on the
  lower side); maximum activity with x0 at ub=10, x1 at lb=0 is 10
  (not -4 either). Pick bounds so the minimum lands exactly on the
  RHS instead: x0 in [2,10], x1 in [0,6], inf = 1*2 + (-1)*6 = -4 = b.

---

### src/presolve/freevar.rs

#### モジュール冒頭 (//!)

FreeVar (general free-variable elimination via equality rows): a
variable with both bounds infinite (`l=-inf`, `u=+inf` — a genuine free
variable, not a finite sentinel later clamped to a large-but-finite
substitute) is eliminated from `A x = b` by plain Gaussian elimination
through any equality row it still appears in, generalizing
`crate::presolve::colsingleton`'s "appears in exactly one row"
restriction to "appears in any number of rows": this module's pivot
search picks, for each free variable in turn, whichever of its
remaining rows has the largest-magnitude coefficient (for numerical
stability, the same reason `colsingleton` guards its own single-row
pivot with `SUBSTITUTION_PIVOT_RATIO`), solves that row for the
variable, and folds it into every *other* row (and the objective) that
still references it — exactly the fold `colsingleton` already performs
against its own single owning row, just repeated across as many rows as
the variable actually appears in, and iterated (since folding one free
variable's pivot row into the rest can drop another free variable's
last remaining appearance, exposing it as its own eliminable case) until
no free variable has any remaining `A`-row appearance left.

Unlike a finite-bound elimination (`colsingleton`, `doubleton`), a truly
free variable never needs a replacement box row on the remaining variables
to preserve its own bounds elsewhere — those bounds are already vacuous
(`-inf <= r <= +inf` constrains nothing) — so eliminating it is
unconditionally free of the "must preserve the eliminated variable's own
bounds somewhere" bookkeeping those modules carry (see `colsingleton`'s own
docs for why that bookkeeping exists at all, and why it is the reason this
module never has to emit anything analogous to its `extra_g_rows`/`extra_h`).

Like `colsingleton`'s own elimination, no constant term folded out of
the objective (`c_j * rhs_i / coeff`, the part of `c_j * x_j` that does
*not* depend on any other variable) needs to be tracked here: nothing
downstream of presolve ever trusts a reduced sub-problem's own internal
objective value directly — the true objective is always recomputed by
evaluating the *original* cost vector against the fully reconstructed
`x` (every substitution's `value()` applied, in reverse discovery
order — see `simplex.rs::unscale_result`), so a constant shift that
would apply identically to every candidate solution can simply be
dropped without changing which `x` is optimal.

##### Leftover free variables

Once every free variable with a remaining `A`-row appearance has been
eliminated, two further cases are resolved directly against
`real_rows`/`real_rhs` (the real, multi-variable inequality rows —
`G`'s own single-variable box rows are excluded, same as everywhere
else in this crate; both start out read-only inputs but this module now
*does* remove a row from them when it eliminates the one free variable
that row exists to bound, so `FreeVarResult` hands back the
post-removal versions for the caller to use from here on):

- **No remaining appearance anywhere** (never had one, or lost its last
  one to a fold above): resolved purely by objective coefficient,
  following the paper's own §4.1 case split — a nonzero one means
  moving it in the direction opposite that coefficient's sign strictly
  improves the objective without bound (the whole problem is unbounded
  — `FreeVarResult::unbounded`), a zero one means fixing it to any
  finite value costs nothing (`0`, arbitrarily).
- **Exactly one inequality-row appearance, no other row anywhere**: the
  generalization of the case above — that single row, say (after `G`'s
  own `<=` normalization) `a_j x_j + rest <= h`, is the *only* thing
  constraining `x_j`, so it can be isolated exactly the way an equality
  row already is (`x_j = (h - rest) / a_j`) *provided* moving `x_j`
  toward that boundary is what the objective wants — i.e. provided
  `a_j` and `c_j` don't share a sign (a shared sign means the row only
  bounds `x_j` on the side the objective has no interest in reaching,
  so it can be pushed the *other*, genuinely unbounded way instead,
  exactly the "no appearance at all" case above but discovered through
  one still-live row rather than zero). When eligible, the row is
  genuinely redundant once `x_j` is gone — nothing else references
  `x_j`, by this case's own "exactly one appearance" precondition, so
  unlike an `A`-row elimination there is nothing left to fold this row
  into — and is dropped from `real_rows`/`real_rhs` outright, cascading
  exactly like the `A`-row loop above (dropping one variable's own row
  can reduce a *different* free variable sharing that row down to zero
  or one appearance in turn).

A free variable that still has two or more inequality-row appearances
(and none in `A`) is left exactly as-is (still free, not resolved) — a
documented residual case for `crate::simplex`'s `x_j = x_j^+ - x_j^-`
split to handle instead (see `simplex.rs::build_std_form_presolved`'s
own docs), rather than something this module can soundly eliminate: no
single one of several rows can be isolated for `x_j` the way exactly
one can, and folding would require picking one row to solve while
leaving `x_j` live in the rest, which is exactly the "must preserve
meaning in every other row" bookkeeping this module's own docs above
note a truly free variable is supposed to be exempt from.

#### 構造体 FreeVarResult

- `fixed`: Leftover free variables resolved by objective coefficient alone —
  `(var, 0.0)` pairs, threaded through by the caller exactly like
  `dualfix`'s own `(usize, f64)` fixes (`lb[j] = ub[j] = value`).
- `unbounded`: `true` iff some leftover free variable (no remaining `A`-row
  appearance, and either no inequality-row appearance or exactly one
  whose sign combination doesn't let it be isolated — see the module
  docs' "Leftover free variables" section) has an objective
  coefficient that makes it genuinely unbounded — the problem is
  unbounded and the caller must stop immediately without trusting
  this result's other fields (`fixed`/`real_rows`/`real_rhs` are left
  at whatever partial state they reached and `a`/`b`/`c` reflect only
  the eliminations found before the unbounded variable was
  discovered, none of which the caller needs once it is reporting
  `Status::Unbounded`).
- `real_rows`/`real_rhs`: with every row this module eliminated (the
  "exactly one inequality-row appearance" case above) removed — the
  caller must use these, not its own original copies, for anything
  downstream (`propagate::rebuild_g`, and the final
  `ExtendedPresolveResult` fields `simplex.rs`/`interior_point.rs`
  both read `g_rows`/`g_rhs` from).

#### 関数 eliminate_free_variables

- accum: One sparse accumulator for every row fold this pass performs —
  see `crate::sparse::SparseAccum`'s own docs for why the merge is
  not a per-row `BTreeMap`.
- `real_rows` の書き換え (バグ経緯): Mutated by *both* passes below, not just the inequality one: a
  variable the `A`-row loop eliminates can easily also appear in a
  `real_rows` entry (nothing before this module ever removes a
  structural variable from `G`'s own multi-variable rows just because
  some *other* module eliminated it from `A`), and that appearance
  must be folded away too — left alone, it would still reference a
  column this function is about to report as eliminated, which every
  downstream reader treats as *fixed to `0`* (the pinning convention
  `presolve.rs` applies to every `Substitution::var`), silently
  replacing whatever that row's true dependence on `x_j` was with
  "`x_j` is exactly `0`" — confirmed to actually corrupt real Netlib
  instances (`perold`, `pilot4`) into a false `Infeasible` (or, at a
  looser `SUBSTITUTION_PIVOT_RATIO`, a wrong finite objective) before
  this fold existed.
- `skip_a` (リファクタで `weak_pivot_in_a` に改名): Set for a free variable whose best available `A`-row pivot still
  fails `SUBSTITUTION_PIVOT_RATIO` (see that constant's own docs) —
  excluded from the rest of *this* pass (nothing changed about its own
  candidate rows, so re-selecting it would just fail the same check
  forever) and, since it still has a live, un-eliminated `A`-row
  appearance by construction, from the inequality pass below too (that
  pass's own "zero `A`-row appearance" precondition would otherwise be
  silently violated for it) and from the final leftover resolution
  (which must not treat a variable that still owes an equation as
  "genuinely unconstrained").
- 出現行の再計算: Every remaining free variable's appearance rows, recomputed
  fresh each pass since folding one free variable's pivot row into
  the rest can drop a *different* free variable's last remaining
  appearance (never add one — a fold only ever cancels the pivot
  column, it cannot introduce a free variable where there was
  none), exposing it as its own eliminable case next pass.
- real_rows への畳み込み: Same fold, into every `real_rows` entry `j` still appears in
  (see this function's own `real_rows`/`real_rhs` docs above for
  why this is required, not optional) — `real_rows` rows are never
  removed here (only the inequality pass below ever drops a row
  outright, when eliminating the one variable that row exists to
  bound), just rewritten to no longer reference `j`.
- 不等式パス (`skip_g` → `weak_pivot_in_g` に改名): Every free variable reaching this point either has zero remaining
  `A`-row appearances, or is `skip_a`-marked (a live `A`-row appearance
  the loop above deliberately left untouched — excluded below too, see
  `skip_a`'s own docs) — so, for everything actually eligible here,
  only `real_rows` appearances matter. A variable with exactly one is
  eliminable in place, exactly like a single-row `A` equality above,
  *provided* isolating it there is what the objective actually wants
  (see the module docs) *and* the pivot clears the same
  `SUBSTITUTION_PIVOT_RATIO` guard the `A`-row loop above does,
  recorded in `skip_g` for the same reason `skip_a` exists. Cascaded
  the same way, since dropping one variable's own row can reduce a
  *different* free variable sharing that row down to zero or one
  appearance in turn.
- 符号判定: `coeff` and `cj` sharing a (strict, non-`TOL`-noise) sign means
  this row only bounds `x_j` on the side the objective has no
  interest in reaching — pushed the other way, `x_j` is genuinely
  unbounded (see the module docs' derivation). `cj` within `TOL`
  of zero never triggers this: the objective doesn't care which
  feasible value `x_j` takes, so isolating it at this row's own
  boundary below is always valid then.
- コスト畳み込み: Same cost fold as the `A`-row loop above, and for the same
  reason (see its own comment): `x_j`'s objective contribution
  `cj * x_j` becomes, after substituting `x_j = (rhs_i -
  sum(terms)) / coeff`, a constant (dropped, never tracked — see
  the module docs) plus `-factor * a_ik` folded onto each `terms`
  column's own cost. Skipped only when `cj == 0` exactly, where
  there is nothing to fold (`terms` costs are already correct).

#### テスト

- `a_row_elimination_folds_into_a_shared_real_row_too`: x0 free, x1,x2 in [0,10]. x0 == x1 (an `A` equality row -- x0's
  *only* `A`-row appearance, so it's eliminated via it), and
  separately x0 + x2 <= 5 (a `real_rows` inequality -- x0 also
  appears here). Regression test for a real bug: the `A`-row loop
  used to fold a variable's elimination into every *other* `A` row
  it appeared in, but never into a `real_rows` entry it happened
  to share -- silently leaving that row referencing a column this
  function reports as eliminated, which `presolve.rs` then pins to
  `lb[var]=ub[var]=0.0`, so the row got read downstream as if
  `x0` were fixed to `0` instead of `x1`. Confirmed to actually
  corrupt real Netlib instances (`perold`, `pilot4`) into a false
  `Infeasible` before this fold was added.
- `free_variable_in_two_inequality_rows_is_left_alone`: x0 free in two separate inequality rows -- neither alone
  determines it, and no single one can be isolated the way
  exactly one can, so it stays exactly as-is (the residual case
  `simplex.rs`'s x_j = x_j^+ - x_j^- split now handles).
- `free_variable_in_one_inequality_row_with_favorable_sign_is_substituted`: x0 free, x1 in [0,10]; single inequality row x0 + x1 <= 5, cost
  -x0 + x1 (minimizing wants x0 *large*, i.e. maximized -- the row
  caps x0 from above, exactly the direction the objective wants
  capped, so it's eligible: coeff(+1) and c[0](-1) have opposite
  signs). Substituted at the row's own boundary: x0 = 5 - x1, and
  the row itself is dropped as redundant.
- `cascading_elimination_through_shared_inequality_row`: x0, x1 free; x2 in [0,10]. Row A: x0 + x1 <= 5 (x0's *only*
  appearance; x1's first). Row B: x1 + x2 <= 3 (x1's second
  appearance; x2's only, but x2 isn't free so it never drives
  elimination itself). x1 starts at appearance count 2, so pass 1
  can only reach x0 (count 1 already): substituted (coeff(+1) vs
  c[0]=-1 opposite signs), folding c[0]'s cost onto x1's own
  (factor -1/1=-1: c[1] -= -1*1 => -2.0+1.0 = -1.0) and dropping
  Row A. That drop is what cascades: x1's appearance count falls
  to 1 (Row B only), so pass 2 reaches it in turn, using its own
  *post-fold* cost (-1.0, not the original -2.0 -- exercising that
  the fold from pass 1 is what pass 2's own sign check must see)
  against Row B's coeff(+1): opposite signs again, substitute,
  folding onto x2's cost (factor -1/1=-1: c[2] -= -1*1 =>
  0.5+1.0 = 1.5) and dropping Row B too.
- `cascading_elimination_of_two_free_variables`: x0, x1 both free. Row0: x0 + x1 = 3. Row1: x0 = 2 (i.e. x0 appears
  alone in row1 too). Eliminating x0 via row1 (larger |coeff|=1,
  tie -> first found) then folds row0 down to a singleton in x1,
  which itself has no remaining row appearance issue since x1 is
  not free. (注: 実際の係数は row1 が 2.0 なので |coeff| が大きい方として row1 が選ばれる)

#### 関連 (params.rs 側に既に記載)

`SUBSTITUTION_PIVOT_RATIO` の経緯 (perold/pilot4 の false Infeasible) は params.rs の doc に残っている。

---

### src/presolve/doubleton.rs

#### モジュール冒頭 (//!)

DoubletonEquation (Achterberg et al., "Presolve Reductions in Mixed
Integer Programming", §4.5): an equality row with exactly two nonzero
variables, `a_i*x_i + a_k*x_k = rhs`, lets one of them be substituted
out in terms of the other — `x_i = (rhs - a_k*x_k) / a_i` — the same
elimination `colsingleton` performs, generalized to a variable that may
still appear in *other* rows (a true column singleton, by definition,
never does). Which variable is eliminated is a numerical-stability
choice, not a free one: solving for `x_i` divides every substituted
coefficient by `a_i`, so `a_i` should be the row's *larger*-magnitude
entry (the standard choice, e.g. as used by PaPILO's own
`DoubletonEquation` presolver) — eliminating the smaller one would
divide by the smaller number, amplifying rather than damping whatever
floating-point noise is already in `rhs`/`a_k`.

Every row elsewhere that still references the eliminated variable
(`A`'s other rows and `G`'s, including `G`'s own single-variable box-
bound rows) is rewritten in place via the same substitution formula —
unlike `colsingleton`, which never needs this step because its
eliminated variable has no other appearances to rewrite. The box-bound
preservation this needs (deriving `lb_i <= x_i <= ub_i`'s equivalent
constraint on the surviving variable before `x_i`'s own bound rows are
folded away) is exactly `colsingleton`'s own derivation, reused
verbatim.

#### 構造体 DoubletonResult

- `unchanged`: Set by the no-candidate fast path: `a`/`b`/`g`/`h`/`c` are exact
  copies of the inputs (see [`unchanged_if_no_candidate`] — 注: 存在しないリンクだった。
  実体は `no_candidate`、リファクタで `inputs_pass_through_unchanged` に改名)。
  `#[allow(dead_code)] // read by tests; eliminate_doubleton_equalities_view returns None instead`

#### 関数 no_candidate (→ inputs_pass_through_unchanged に改名)

The no-substitution fast path of `eliminate_doubleton_equalities`:
when no pruned `A` row is a doubleton candidate, and the full pass
would only rebuild its inputs verbatim, returns copies of the inputs
instead of rewriting every row and rebuilding both matrices.

With no substitution the full pass outputs `A`'s pruned rows with
entries `|v| <= TOL` dropped, and `G` as its non-singleton rows (same
filter) followed by one `(j, 1.0) <= ub_j` / `(j, -1.0) <= -lb_j` row per
finite bound of `extract_bounds(G)`, in column order — exactly the shape
`propagate::rebuild_g_ref` produces. So the copy is taken only when `A`
and `G` are canonical CSR with every entry above `TOL`, and `G`'s
singleton rows are exactly that trailing bound block (bit for bit,
including `h`); anything else goes through the full pass.

Returns `true` when that copy would be exact (the caller keeps its
inputs as they are). A split `G` (`GView::Split`) is canonical with
exactly that bound block by construction, so only its real rows' `TOL`
test remains.

- In-body: Same candidate test as the main loop's, on the pruned row (the
  first doubleton row always claims its variables, since nothing
  is claimed yet).

#### 関数 rewrite_row

Rewrites `row`/`rhs` in place for every eliminated variable `row`
references (looked up via `by_var`, a `var -> index into subs` map),
merging duplicate column indices (a row can gain a term for a variable
it already had) via a scratch map. **Transitive**: substituting `j`
out can introduce a term for a variable that is *itself* eliminated by
a different row this same pass (a chain, e.g. `x0` kept in terms of
`x1`, `x1` in turn eliminated in terms of `x2`) — a single flat pass
over `row` would leave that freshly-introduced term unresolved, so any
newly-produced term is queued back through the same substitution check
rather than written straight to `merged`; `claimed`'s own guard against
a row using an already-claimed variable as *either* of its two terms
(see the pass below) rules out a cycle, so this always terminates.

- Fast path, bit-identical to the general one below: a row with
  strictly increasing columns (so no duplicate to merge) that touches
  no substituted variable comes out of the accumulator as itself,
  minus entries at or below `TOL` — each `accum.add` is the first
  write to its slot, so the stored value is `v` exactly.
- The surviving terms land in the caller's shared sparse accumulator
  rather than a `BTreeMap` built per rewritten row — see
  `crate::sparse::SparseAccum`'s own docs. `take_sorted` emits in
  ascending column order, so the rewritten row's own ordering (which
  feeds later tie-breaks) is unchanged.

#### 関数 eliminate_doubleton_equalities

One non-cascading pass: candidate doubleton rows and which variable
each eliminates are all decided from `a`'s *input* shape — a variable
only claimed as "already eliminated" within this same pass (so two
doubleton rows never both try to eliminate it), not re-checked after
rewriting (mirrors `colsingleton`'s own single-pass scope).
`#[allow(dead_code)] // run_extended calls the GView form directly`

#### 関数 eliminate_doubleton_equalities_full

- `subs` の順序 / `claimed`: `subs` in true discovery (row-iteration) order — required for
  correct recovery later (a *different* round's substitution can
  depend on this round's, and must be resolved after it; sorting by
  variable index instead, as a `BTreeMap`-keyed collection would,
  scrambles that relationship). `claimed` guards *both* of a
  candidate row's variables, not just the one it would eliminate:
  a row whose "keep" side already belongs to an earlier-claimed
  variable (in this same pass) can't be treated as an independent
  doubleton either — that would silently drop the earlier
  elimination's own effect on this row (which needs a real
  `rewrite_row` substitution, not to be treated as if the claimed
  variable were still a live decision variable). Such a row is simply
  deferred: left as a surviving row below, rewritten in terms of the
  earlier substitution, and available again as a fresh candidate on
  the *next* round.
- 境界保存行: Preserve each eliminated variable's own box bounds as a `G` row on
  its surviving partner — identical derivation to `colsingleton`'s
  (see that module's docs for why skipping this silently unconstrains
  the partner). Passed through `rewrite_row` just like every other
  surviving row below: `var_keep` here can itself be a *different*
  row's `var_elim` within this same pass (chained doubletons, e.g.
  `x0` kept in terms of `x1`, `x1` in turn eliminated in terms of
  `x2`) — skipping this rewrite would leave the bound-preserving row
  pointing at `x1` after `x1` itself has zero real appearances left
  anywhere else, silently dropping `x0`'s bound constraint from the
  reduced problem instead of correctly chaining it onto `x2`.
  A genuinely infinite `lb`/`ub` (a real free or one-sided-unbounded
  source variable, not a finite sentinel) makes the corresponding
  side's derived row vacuous (`r <= +inf`) — omitted rather than
  emitted with an infinite `h`, same reasoning and arithmetic as
  `colsingleton`'s own identical derivation (see that module's docs).
- Skip a side the kept partner's own box already implies — only when
  that partner is not itself eliminated in this same pass (its box
  must stay enforced for the implication to hold).
- G 再構築: Surviving (non-eliminated) variables' own box bounds, re-folded as
  single-variable rows exactly as `build_a_g`/`propagate` do — `lb`/
  `ub` themselves are untouched by this pass (only `subs`' own
  variables lose their explicit bound rows, replaced by the
  `extra_g_rows` derived above). `G` is
  `csr_from_rows([new_g_rows, bound rows, extra_g_rows])`, assembled in
  a `CsrRowBuilder` without a `Vec` per bound row (same matrix; the
  rare row the builder rejects falls back to exactly that call).
  (ローカル `direct` はリファクタで `built_directly` に改名)

#### テスト

- `no_candidate_fast_path_matches_full_pass`: The no-candidate fast path must return exactly what the full pass
  would (bit for bit), whenever it fires.

### src/presolve/colsingleton.rs

#### モジュール冒頭 (//!)

- Bound-preservation rows were not part of the first version: "Skipping this (the first version of this module did) silently drops the eliminated variable's bounds: e.g. `x0 + x1 = 5` with only `x0` eliminated left `x1` completely unconstrained above, since removing the row was the *only* place `x1`'s upper reach had been limited."
- Omitting the vacuous side for genuinely infinite `lb_j`/`ub_j`: the classic "free column singleton" case then costs *zero* replacement rows, "letting a chain of these cascade through a network-shaped equality system the same way HiGHS's own presolve does."

#### 関数 skip_implied_bound_rows

- Default on since 2026-09-23 (`analysis/stocfor2_presolve_20260923.md`); `ENOMOTO_KEEP_IMPLIED_BOUND_ROWS` turns it off.

#### 関数 eliminate_singleton_equalities_view

- G reading: originally used `extract_bounds` (which copies every real row into its own `Vec`); now only `lb`/`ub` and the per-column appearance counts of G's real rows are needed, so G is read in place. The G-row exclusion is the same one `dualfix` applies.
- Pivot guard (`SUBSTITUTION_PIVOT_RATIO`): PaPILO applies the same kind of relative threshold before any substitution. Without it, a `coeff` tiny *relative to its own row* amplifies the reduced problem's residual (`~1e-7`) by `max|row| / |coeff|` when `x_j` is recovered — measured on Netlib `modszk1` as ~1e-6 violations of the eliminated rows and an objective slightly *below* the true optimum.
- Two singleton columns can share one row (e.g. `x5 + x7 = 3` with neither appearing anywhere else); only one is solved for, the other stays a real variable referenced as a term.
- Implied-side skip: `propagate` would drop such a row next round anyway.

### src/presolve/scaling.rs

#### モジュール冒頭 (//!) — 並列化の経緯

**Parallelization**: every per-row/per-column loop in this module (`compute`'s column-norm accumulation and row/column normalization, `apply`'s rescaling, `unscale_x`) is embarrassingly parallel in principle, but `apply`/`unscale_x` run sequentially unconditionally — profiling on this crate's target problem sizes (~1000 columns, a couple thousand rows across `A`/`G`) found rayon's per-call dispatch overhead exceeding the arithmetic itself there, the same finding as `simplex.rs`'s per-pivot loops (see `solve_lp_dual_on`'s module docs). `compute`'s own column-norm fold — by far the largest single cost in this crate's presolve pipeline at that same target size (measured at ~38% of total presolve time before this file's sequential rewrite) — picks sequential vs. `rayon` once per call from `RAYON_SIZE_THRESHOLD`, replacing an earlier run-both-and-time self-calibration: this crate's own microbenchmark never found `rayon` beating a plain sequential fold at any size tried, up to 4,000,000 rows, so the live race was pure overhead for a decision with a fixed, always-the-same answer at every problem size this crate has ever actually measured.

#### 関数 col_norm_fold_parallel

- Doc used to say: "Only ever invoked by `compute`'s own self-calibration, never on its own, so it always starts from an all-zero `acc` in practice; written to merge into whatever `acc` already holds anyway; matching `col_norm_fold`'s own contract exactly." (The self-calibration has since been replaced by the `RAYON_SIZE_THRESHOLD` switch.)
- `with_min_len`: an unbounded split (rayon's default for a plain range with no length hint keeps splitting under work-stealing, not just once per thread) makes the O(n) merge cost dominate at just a few thousand rows — measured directly making this ~500x slower than sequential at 200,000 rows before `with_min_len` was added.

#### 関数 compute_impl — ENOMOTO_T_SCALE_NOBOUNDS 経路

- `ENOMOTO_T_SCALE_NOBOUNDS=1` (default 0 = off, the historical behaviour): leave `g`'s single-entry rows (the box-bound rows `build_a_g` adds per finite bound — on e.g. `fit2d` 99% of `g`) out of the Ruiz iteration entirely, so they neither pull on `d` nor get scanned every iteration, and give each one the closed-form row scale `1/|v * d_j|` afterwards (a bound row's own Ruiz fixed point: its scaled coefficient becomes +-1, i.e. the plain bound on `x'_j`).

#### 関数 compute_impl — 単一要素行の高速経路

- Bound-row pairs (`(j, 1.0)`, `(j, -1.0)`: a variable's `ub` row followed by its `lb` row) share one scale since both start at 1 and every update reads only `|v * d_j * e|`, so their factors are equal bit for bit at every iteration.

## 前処理 小規模モジュール群 (src/presolve/*.rs)
`src/presolve/` 配下の小規模モジュール (dualfix, dualpropagate, foldfixed, ineqsingleton,
parallelcols, parallelrows, rowdominance, rowsingleton, smallcoeff, sparsify, stuffing,
dominatedcol) のソースコード中にあった、開発経緯・計測結果・試行錯誤・無効化理由などの
長いコメントをここに集約したもの。コード側には簡潔な日本語ドキュメントのみを残している。
原文は英語のまま (翻訳していない)。

### src/presolve/dualfix.rs

#### モジュール全体 (原文ドキュメント冒頭)

DualFix (Achterberg, Bixby, Gu, Rothberg, Weninger, "Presolve Reductions in Mixed Integer
Programming", §4.4): a variable whose objective cost prefers one direction can be fixed to the
corresponding bound outright — no simplex iteration needed — provided *no* real constraint would
resist moving it that way. "Real" excludes the variable's own box-bound rows (folded into `G` by
`build_a_g`): those aren't independent constraints, they're the bounds themselves, so counting
them would make every variable look locked in both directions by its own bounds and this
reduction would never fire.

(以降の原文はアルゴリズム説明のみで、コード側の日本語ドキュメントに要約済み。履歴的記述なし。)

### src/presolve/rowsingleton.rs

履歴的記述なし (アルゴリズム説明のみで、コード側の日本語ドキュメントに要約済み)。

### src/presolve/foldfixed.rs

#### モジュール全体 (動機の原文)

Left undone, a row that starts with (say) 16 terms and has 14 of them fixed away elsewhere still
*looks* like a 16-variable row to `rowsingleton` (wants exactly 1 live term), `doubleton` (wants
exactly 2), and `aggregator`'s implied-free gate — none of which can fire on it until something
drops those 14 dead terms and shrinks it down to the 2 genuinely live ones.

Run once per outer round, right after whichever passes did the fixing for that round (mirrors
this crate's own "single pass, caller repeats via the round loop" idiom used throughout this
pipeline — a column fixed by *this* round's own `rowsingleton` is picked up by *next* round's
call, not re-scanned within this same one, since `ROWSINGLETON_COLSINGLETON_INNER_ROUNDS`
defaults to a single inner pass anyway).

### src/presolve/ineqsingleton.rs

#### モジュール全体「Ranged rows are one row here」の計測根拠

`G` is all `<=` rows, so a ranged row `L <= r.x <= U` lives there as the pair `r.x <= U`,
`-r.x <= -L` — and every bound-preservation row pair `colsingleton`/`doubleton` emit has exactly
that shape. Counted naively a column appearing only in such a row has *two* appearances and looks
like no singleton at all (Netlib `seba`: 86 of its 121 surviving columns were exactly this).

#### 等式化 (Tight row) の正当性の原文

Tight row when side `S` alone already implies `x_j`'s bound `t` (finite implied value, `t` on the
far side of it): then every optimum has `S` holding with equality — if `S` were slack, `x_j` could
move toward `t` (it is strictly short of `t`, or at `t` which forces `S` tight by the implication)
and strictly improve the objective. The row becomes the equality `a x_j + r = S`, dropping its
other side (implied by the equality), and `colsingleton` then substitutes `x_j` out, skipping the
now-redundant bound-preservation row for `t`.

### src/presolve/dualpropagate.rs

#### モジュール全体「Why this exists」(原文)

`colsingleton`'s own docs note that a column singleton's *inequality* case "needs a sign-based
case analysis of whether the row is guaranteed to bind" and is deferred — and a naive per-column
version of that case analysis (checking only that one column's own objective sign against its one
row) turns out to require a convex epigraph reformulation that *grows* the problem rather than
shrinking it (a variable+row swapped for a variable+two rows), because a single column's own cost
sign says nothing about whether the *row* itself must bind. HiGHS's own `HPresolve.cpp`
(`isDualImpliedFree`, `updateRowDualImpliedBounds`) resolves this the sound way: instead of asking
one column in isolation, it propagates the *entire* dual feasibility system (every column's own
reduced-cost identity, across every row that column touches) and asks whether *that* proves the
row's dual variable can never be zero. This module is that same idea, implemented by reusing this
crate's existing primal propagation code on a transposed problem instead of writing a second,
parallel bound-tightening algorithm from scratch.

#### 「Infinite means literally +/-inf」— 厳密内側判定を撤回した経緯 (モジュール docs と `run` 内コメントの原文を統合)

**"Infinite" means literally `+/-inf`, not merely tighter than the model's own bound.** An earlier
version of this module also fired a column's t-row whenever `propagate`'s own activity tightening
had proven a bound strictly inside the model's original one (mirroring HiGHS's
`isLowerStrictlyImplied`/`isUpperStrictlyImplied`), on the theory that `x_j` could then never
reach that original bound either (i.e. also firing on `orig_ub[j] > ub[j] + TOL`). That theory
silently assumed the row which justified the tightening was still part of the row set
(`real_g_rows`/`a`) this function is handed — but `propagate` itself deletes a row as redundant
right after using it to tighten a bound (`propagate.rs`'s own redundant-row elimination), so the
assumption frequently doesn't hold, making the t-row's implicit "no other constraint keeps `x_j`
off `orig_ub[j]`" premise false in the *current* row set and unsound in general (found on Netlib
`80bau3b`: it fixed 106 columns off a dual box with no actual optimal point / containing no actual
optimal dual solution, moving the objective by +1531). `orig_lb`/`orig_ub` (the model's own,
never-tightened bounds, captured once before `run_extended`'s round loop starts) are kept as
parameters for whichever future fix re-derives this reduction with the row/bound bookkeeping it
actually needs, but this module no longer reads them.

#### 「Column fixing」節の動機 (原文)

This is exactly what closes the gap this crate's own presolve leaves on network-shaped models dense
with equality-row column singletons (e.g. Netlib's `seba`: HiGHS reduces it to 2 rows / 8 columns,
largely via this reduction's own long fix/substitute cascade — see this crate's project memory for
the full investigation): such a column's cost-0, one-sided-bound "slack" is exactly the case
[`find_implied_equalities`]'s own infinite-bound test already builds a dual-sign constraint from,
but the *box* variable sharing that same equality row (finite on both sides, so invisible to that
test's own column selection) is precisely the kind of column only this read-out can fix —
`dualfix`'s simple lock-counting can't reach it either, since it explicitly disqualifies any column
touching an equality row. Once fixed, the row shrinks by one variable, which is exactly the "row
now short enough to be implied-free" condition `aggregator` needs to fire, cascading into
everything downstream that already knows what to do with a fixed column or a shorter equality row.

The same box-constrained-Lagrangian argument (minimizing `c^T x + d^T(row terms)` over a box
`[lb,ub]` independently per coordinate: `r_j > 0` forces `x_j` down to `lb_j`, `r_j < 0` up to
`ub_j`) applies unconditionally, since it only assumes `d` is *some* dual-optimal value — which the
propagated box always contains. This is HiGHS's `HPresolve.cpp` "dominated column" reduction
(`impliedDualRowBounds` feeding `isDominatedCol`), *not* Andersen & Andersen's column-vs-column
comparison ([`super::dominatedcol`]) — this crate's own name collision is coincidental.

#### `run` 内の補足 (原文)

- 双対系が実行不能の場合: A genuinely infeasible dual system here would mean the primal is
  unbounded or infeasible outright — a real finding, but too strong a conclusion to act on from
  this single, partial (box-bound-driven) slice of the full dual system alone.
- 列固定の下限条件: needs `lb_j` finite: an infinite one can never be "fixed" to, and by the same
  argument this module's row-promotion half already relies on, a genuinely infinite `lb_j` would
  instead have contributed its *own* `r_j <= 0` constraint above, making `rlo > TOL` here
  self-contradictory in practice.
- `find_implied_equalities` は `DualReductions` が存在する前に書かれたテストのために残されたラッパー。

### src/presolve/parallelcols.rs

#### モジュール全体「Scope」の根拠 (原文)

Every column's own *lower* bound must be finite, checked before `s` is ever computed — that finite
`lb` is the fixed anchor [`Substitution::apply`]'s recovery formula clamps around, so a
lower-unbounded column (surplus-variable-shaped, `lb=-inf`) is left untouched entirely — no
mirrored upper-anchor formula is implemented, since no Netlib instance in this crate's own
benchmark set has ever needed one. The *upper* bound, by contrast, may be finite or genuinely
infinite: a real Netlib instance (`standgub`) has a 108-column GUB block that is exactly this shape
(`lb=0`, `ub=+inf`, `cost=0` on every member) and is otherwise untouched by every other presolve
pass in this pipeline. A column with *both* sides infinite (genuinely free) is excluded outright —
left for [`super::freevar`] instead. This reduction otherwise never interacts with the
free-variable / extended-dual / `BIG_M` machinery `solve_lp_dual`'s own unbounded-structural
routing exists for: a `kept` column that already had `ub=+inf` before any merge keeps exactly that
same one-sided shape after, just with a wider finite `lb` contribution folded in. A column already
fixed (`lb == ub`, from an earlier reduction this same round, possibly not yet folded out of
`real_rows`/`a` by `foldfixed`) is skipped the same way — merging into or out of a phantom fixed
slot serves no purpose.

#### 既定有効化と計測の経緯 (原文)

**Implemented, unit-tested, measured against the full Netlib set — regressed the aggregate
73-problem `ours` time 8.6% when first measured, concentrated on the same
degenerate/shape-sensitive instances every other structural presolve extension in this crate's
history has hit, but turned on by default anyway (2026-09-21, `presolve.rs`'s own
`ENOMOTO_DISABLE_PARALLELCOLS` opt-out) to make forward progress on the actual structural win**
(`standgub`'s own 108-column GUB block shrinks as expected) while leaving the regression itself as
deliberately deferred future work — see `presolve.rs`'s own call site for the full measurement
history, and the `parallelcols-regression-mechanism` memory for what the regression actually turned
out to be (mostly extra `XB_DRIFT_REL_TOL`-triggered refactorizations, not more simplex
iterations). A separate correctness bug (a merge that could produce a genuinely free column,
degenerate enough after `simplex.rs`'s own free-variable split to blow `extended_dual`'s iteration
budget and fall back to a false `Infeasible` via the unreliable classical `BIG_M` path) was found
and fixed first — see the merge loop's own comment below and the
`parallelcols-greenbea-false-infeasible` memory.

#### 候補探索: 1 呼び出しで群全体を吸収する理由 (原文)

Unlike `parallelrows` (one merge per call, full stop — repeated calls across this pipeline's own
outer-round fixpoint loop pick up whatever a single call leaves behind), a single call here can
absorb an entire group at once. That is deliberate, not merely an optimization: a real Netlib
instance in this crate's own benchmark set (`standgub`) has one 108-column parallel group (a GUB
block of genuinely interchangeable decision variables), and capping this module at one merge per
call would need as many outer rounds as a group has members to fully collapse it — far more than
`run_extended`'s own round cap ever runs.

#### `Substitution::apply` の正当性 (原文)

Clamping to whichever end of `[lb, ub]` `raw` overshoots is provably still feasible for `kept`
(worked out in full, both signs of `s`, in this module's own commit/test history —
`merges_and_recovers_*` tests exercise every case).

#### `merge_parallel_columns_if_any` 内: 列ストリーム化と署名ハッシュ化の経緯 (原文)

- Streamed straight into the compressed column form rather than `n` growable per-column `Vec`s —
  see `CscMat::from_entry_stream`'s own docs; the two row blocks never have to be concatenated
  first. Both blocks are emitted in row order and `a`'s ids all precede `real_rows`'s, so each
  column comes out already ascending by row id — which is what the signature scan below needs, and
  what the per-column `sort_unstable_by_key` it used to run was (redundantly) producing.
- Groups columns by their normalized signature exactly like keying a `HashMap` on the
  `Vec<(row, bits)>` signature would, but without allocating and SipHash-ing one signature per
  column: a cheap multiplicative hash picks the candidate groups and a hit is confirmed by
  recomputing the group representative's signature (deterministic, so bit-identical to the stored
  key) entry by entry. Members are still appended in increasing `j`, and groups are still ordered
  by their first member, so the result is unchanged.

#### 併合ループ: greenbea の偽 Infeasible と `lo == -inf` の併合拒否 (原文)

`var`'s own candidacy only required *its* `lb` to be finite — nothing there stops a *negative* `s`
(opposite-signed leading entry) paired with `var`'s `ub = +inf` from making `lo` itself `-inf`,
which would push `kept`'s own merged lower bound to `-inf`, turning it into a genuinely free
(`lb=-inf` *and* `ub=+inf`) structural column. `simplex.rs::build_std_form_presolved` *does* still
handle that correctly on its own — it splits any surviving doubly-infinite column into
`x_j = x_j^+ - x_j^-` (two `[0, inf)` slots) before `extended_dual` ever sees it, exactly the
documented fallback for `presolve::freevar`'s own residual case — so this is not unsound, just a
shape nothing upstream was ever exercised against. Measured directly on a real Netlib instance
(`greenbea`, eleven `s=-1`/`ub=+inf` pairs): the split's own two halves are forced to occupy
*exactly* the same rows with exactly opposite coefficients (`x_j^+`/`x_j^-` both M-flagged,
perfectly anti-parallel by construction) — apparently degenerate enough, stacked onto an
already-large M-flagged column count, to run `extended_dual`'s main loop out of its own
`MAX_ITERS` budget (confirmed via `ENOMOTO_DEBUG_EXT_ITERS`: `DEBUG_EXT_BAILOUT: MAX_ITERS
exhausted`), which then falls back to the classical `BIG_M` path (`solve_lp_dual`'s own documented
"should be unreachable" fallback) — and *that* path is the one that actually reports the false
`Infeasible` (see [[bigm-fallback-invalid-reference]] memory: already known unreliable independent
of this module). Skip this particular fold outright rather than manufacture that worst-case shape;
`var` is simply left unmerged (eligible for a future call once its own shape changes) — cheaper
than teaching either solver path to cope with an adversarially anti-parallel column pair.

(注: 古典的双対単体法 / BIG_M 経路は 2026-09 に削除済み。)

#### 改名

- `Substitution::lb`/`ub` → `var_lb`/`var_ub` (消去列 `var` の境界であることを明示)
- ローカル `group_keys` → `groups_by_first`

### src/presolve/parallelrows.rs

#### モジュール全体: 対象とする形状と正規化方法の詳細 (原文)

`-h_j/s == h_i` (within `TOL`): the two rows pin `a.x` to exactly `h_i` — **merged into one** new
equality row appended to `(A, b)`, with both original inequality rows dropped from `(G, h)`. This
is the literal row-count reduction the technique is named for — the shape it targets (an MPS
`RANGES`-section range constraint, split by this crate's own `>=`-as-negated-`<=` convention in
[`super::build_a_g`] into exactly this opposite-sign pair) whenever the range width collapses to
(near) zero.

Candidates are found the same way [`redundancy::dedupe_rows`] finds its own (equality-row)
duplicates: normalize every row (skipping length-1 rows — those are box-bound rows folding a
variable's own `lb`/`ub` into `G`, and merging a variable's own two box rows into an equality would
just re-derive a bound [`propagate`] already maintains directly, not a real reduction) by dividing
by its own *signed* first nonzero coefficient — not [`redundancy::reduce_inequalities`]'s own
`|first coeff|` normalization, which deliberately keeps each entry's sign relative to the row's
overall sign and so never lets two negated rows collide; dividing by the signed value instead
always normalizes the first entry to `+1`, so two rows that are negatives of each other land on the
identical signature regardless of which one happens to be written with a positive leading
coefficient. Run *after* [`redundancy::reduce_inequalities`] in the pipeline, so by construction no
two rows sharing a signature here can still be a *positive* multiple of one another.

Single-pass, non-cascading: a signature group with more than 2 rows only ever produces one merge
per row per call, the rest picked up by the pipeline's own outer fixpoint loop calling this again.

#### 未統合 (無効) にした経緯 (原文)

**Implemented, unit-tested, measured against the full Netlib set — then left unintegrated (kept
here, tested, but never called from [`crate::presolve::run_extended`]), mirroring
[`dominatedcol`]/[`sparsify`]'s own precedent.** Wired in once, right after
[`redundancy::reduce_inequalities`], and instrumented directly (not inferred from timing alone):
across all 73 in-scope Netlib instances, zero opposite-sign proportional row pairs were ever found
— `benchmark_highs.py`'s own MPS-reading always keeps a range constraint's two sides with real
slack between them on every instance in this set, never the tight-both-ways degenerate case this
module exists to collapse. Wiring it in therefore cost pure candidate-search overhead (grouping
every multi-variable `G` row by signature) for zero reductions anywhere: aggregate `ours` time went
from 3.85s to 3.91s (+1.5%), 73/73 objective values unchanged either way. Kept here for its
correct, tested core logic — e.g. a future problem source that actually produces tight-range
constraints, or a model-building layer that emits them directly — rather than deleted.

(関連: 2026-09-20 に parallelrows/rowdominance/dominatedcol/sparsify/stuffing/smallcoeff の
6 手法を再配線して再計測し、合計 +17.8% の悪化で再び外した記録がプロジェクトメモリにある。)

#### 関数内コメント (原文)

- 決定的な走査順: Deterministic order: sort groups' own keys isn't needed for correctness (every
  group is independent), but iterating a `HashMap` directly would make which-pair-merges-first
  nondeterministic across runs when a group has more than 2 members — harmless for correctness
  (every valid pairing here is equally valid) but still worth pinning down for reproducible
  benchmarking.
- 同符号の重複: already handled upstream by `redundancy::reduce_inequalities` (and if it somehow
  wasn't — e.g. this function called standalone in a test — merging it here too would need the
  same keep-tighter logic that function already implements; skip rather than duplicate that logic).

### src/presolve/rowdominance.rs

#### モジュール全体: 位置付けの原文

The row-dual of [`dominatedcol`]'s column domination. There, two *columns* sharing every row were
compared coefficient-by-coefficient to decide whether one variable could always be substituted for
another without hurting feasibility or the objective. Here, two *rows* sharing every column are
compared the same way to decide whether satisfying one row's constraint always forces the other's
to hold too — making the forced one redundant, droppable outright, no bound-shifting or fixing
needed (unlike the column case, a dropped row changes nothing about which `x` remain feasible, so
there is no `infeasible`/fix-value bookkeeping here at all). The equality-row exclusion is the same
one [`dualfix`]/[`dominatedcol`] use — a column elsewhere pinned exactly by an equality has no
freedom left for this per-column argument to reason about.

This is strictly weaker than (and cannot rediscover) the *proportional* case
[`parallelrows`]/[`redundancy::reduce_inequalities`] already catch — it exists for the
complementary case those can't reach at all: two rows whose coefficients are **not** proportional,
only pointwise-ordered, need a column's nonnegativity to license the comparison rather than a
single shared scalar. The `lb[k] >= 0` requirement is what makes this pass non-vacuous on real
Netlib data in a way [`dominatedcol`]'s own escape-route conditions measurably are not there (see
that module's own docs on why every structural variable in this crate always has two *finite*
bounds): a variable merely needs a `0` lower bound, which is the common case for ordinary
structural/slack variables, not a *literal infinity* on either side.

Candidate search: the same "let the cheapest available index bound the search" idea
[`dominatedcol`]'s own candidate search and [`sparsify`]'s `anchor` both use, just picked per-row
here instead of per-column/per-equality-row there.

(注: 原文の「A row is only ever actually dropped if *no* edge anywhere in this same call points
*at* it」は実装と逆の書き方になっていた。実装は「他の行を支配した (edge の支配側に現れた) 行は
削除しない」であり、コード側の日本語ドキュメントは実装に合わせた。)

#### 未統合 (無効) にした経緯 (原文)

**Implemented, unit-tested, measured against the full Netlib set — then left unintegrated (kept
here, tested, but never called from [`crate::presolve::run_extended`]), mirroring
[`dominatedcol`]/[`sparsify`]'s own precedent.** Wired in once, right after [`parallelrows`], and
instrumented directly (not inferred from timing alone): zero domination edges were found on any of
the 73 in-scope Netlib instances — the joint condition (every shared column pointwise ordered *and*
nonnegative-lower-bounded on the side that needs it, *and* the right-hand sides ordered to match)
never held for any real row pair measured, the same zero-hit-rate outcome [`dominatedcol`]'s own
docs report for the analogous column case (there for a structural reason specific to this crate's
finite-bounds invariant; here, simply because no row pair in this particular problem set happens to
satisfy a genuinely strict joint condition). Wiring it in cost pure candidate-search overhead (the
anchor-column scan, over every multi-variable row) for zero reductions anywhere — contributing,
together with [`parallelrows`], +1.5% aggregate `ours` time (3.85s unwired vs. 3.91s wired), 73/73
objective values unchanged either way. Kept here for its correct, tested core logic rather than
deleted.

### src/presolve/smallcoeff.rs

#### モジュール全体: 論文の 2 段階判定を単一の累積予算にまとめた根拠 (原文)

Distinct from every other reduction in this pipeline: it never removes a row or a variable, only
individual matrix entries — a variable whose *every* remaining appearance happens to get dropped
this way simply becomes a free column for `dualfix`/`propagate` to pick up on a later round.

**The paper's own two-part scheme is implemented here as a single, strictly more general, per-row
cumulative budget**, rather than transcribed literally. Achterberg et al. first test each entry
individually (`|a_ik| < 1e-3` *and* `|a_ik| * (ub_k - lb_k) * |supp(A_i·)| < 1e-2 * eps`), then
*separately* re-scan the row with a looser, purely cumulative budget (drop entries, in column
order, as long as the running sum of `|a_ik| * (ub_k - lb_k)` stays below `1e-1 * eps`) — but the
second pass already subsumes the first: if every one of a row's (at most `|supp(A_i·)|`) entries
satisfied the first test, their contributions would sum to at most `1e-2 * eps`, comfortably
inside the second pass's own `1e-1 * eps` ceiling regardless of any entry's raw magnitude. Running
only the single, looser cumulative-budget pass therefore finds everything the paper's own two-pass
scheme does (and more, since it never additionally requires `|a_ik| < 1e-3`), while staying just as
sound: the *total* perturbation to row `i`'s own activity from every dropped entry combined never
exceeds the same `1e-1 * eps` ceiling the paper itself already accepts as safe.

A separate, unconditional pass — matching the paper's own "finally, we set coefficients with
`|a_ik| < 1e-10` to zero" — drops any coefficient this small regardless of the cumulative budget or
the variable's own bound width, since a coefficient at that scale is floating-point noise on any
problem this solver's own Ruiz scaling has already normalized.

#### 未統合 (行列を書き換える版) にした経緯 (原文)

**Implemented, unit-tested, and measured against the full Netlib set — then left unintegrated
(kept here, tested, but never called from [`crate::presolve::run_extended`]).** Wired in two ways,
each measured in turn: once per outer round (right after `propagate` derives fresh bounds, so a
coefficient a bound this round just tightened could newly qualify) and, after that measured a
reproducible ~20% aggregate slowdown for a real but small yield (`ENOMOTO_PROF_SMALLCOEFF`: well
under 1% of scanned entries dropped on every instance checked — e.g. `pilotnov` 889/119286,
`ganges` 80/33500, `bnl1` 144/23989, several instances finding nothing at all), once only, at the
very end of the pipeline against its final, tightest bounds. The once-only version recovered the
lost performance (back in line with the pre-change baseline) — but on the exact same full-Netlib
run, `perold` newly crashed ("simplex basis matrix must be nonsingular"), and a synthetic
regression test already in this crate's own suite
(`simplex::tests::beale_cycling_example_terminates_correctly`) newly failed its interior-point
cross-check (misreporting `Unbounded` on a provably bounded LP). Root cause (established, not just
suspected): dropping a coefficient whose *variable* happens to already be exactly fixed
(`lb[k] == ub[k]`, `contribution == 0` unconditionally, so this reduction accepts it regardless of
the coefficient's own magnitude) is an *exact*, zero-error transformation in real arithmetic, but
it still changes the row's shape and shifts its right-hand side by a tiny floating-point amount —
enough to send the affected instance down a different numerical path, the same "a locally-sound
change can still expose latent fragility on an already-marginal, highly degenerate instance"
pattern this session hit repeatedly elsewhere (the `chuzr` rayon-vs-sequential tie-break fix, the
Schork-Gondzio Forrest-Tomlin variant, the fixed-width `chuzc1` candidacy exclusion — see
`simplex.rs`'s own history for those). `perold` and `beale_cycling`'s own IPM cross-check are both
independently already documented elsewhere in this codebase (`HARRIS_RATIO_TOL`'s own docs; this
test's own comment) as sensitive to exactly this class of small numerical perturbation. Kept
registered and tested (not deleted) in case a future, more targeted version — e.g. skipping any
entry whose variable is already exactly fixed, since that specific case is what triggered both
failures above and contributes nothing `dualfix`'s own fixing hasn't already captured — is worth
trying later.

#### 3 つ目の (非破壊的な) 配線 — 現在有効 (原文)

**A third wiring, non-destructive this time, is live**: [`clean_row`] (not
[`remove_small_coefficients`] — the model's `A`/`b` are never touched) feeds
`redundancy::dulmage_mendelsohn_blocks`'s own block-decomposition pre-pass, deciding which
structural edges a negligible coefficient should be left out of when building that pre-pass's
graph. Both prior failures above trace to *mutating* a row/rhs a later stage then solved against;
using the identical negligibility test only to drop a graph edge carries none of that risk — see
`dulmage_mendelsohn_blocks`'s own docs for why dropping an edge there only costs decomposition
recall, never soundness.

### src/presolve/sparsify.rs

#### モジュール全体: 設計判断の原文

This is the conservative half of the general technique (PaPILO/HiGHS also allow a bounded amount of
fill-in when the net nonzero count still improves) — restricting to the subset case trades away
those opportunities for a substitution that can never make anything *less* sparse, no fill-in
accounting or budget needed to prove it.

Unlike `doubleton`/`colsingleton`, this never eliminates a variable or a row outright — it only
makes existing rows sparser, which can turn a row into a fresh row singleton, or shrink a
variable's own column degree enough to make it eligible for `colsingleton`/`dualfix` on a later
pass.

The variable actually eliminated (`scale`'s denominator) is `S_eq`'s own largest-magnitude entry,
not necessarily `anchor` — the same "eliminate the row's largest term" stability rule `doubleton`
uses (dividing by the smallest available coefficient amplifies rounding noise), decoupled here from
which variable happened to be cheapest to search candidates on.

#### 「書き換え済みの行をピボットにしない」— scorpion での系破損 (原文)

**A row already rewritten as a target this call is never itself used as a later pivot** — this is
required for correctness, not just a simplifying scope choice. An earlier version allowed it
(reading every pivot from an immutable start-of-call snapshot, on the reasoning that a row's
*original* content is an equally valid fact about the system regardless of what its own stored form
has since become): confirmed on Netlib `scorpion` to silently corrupt the system when two rows
reference each other this way in the same pass (row 0 used to sparsify row 1, then row 1's
*original* content — while row 1 itself had just been overwritten — used to sparsify row 0 right
back). Each individual substitution is a locally valid row operation, but replacing a *pair* (or
longer chain) of rows with independently-computed linear combinations of their originals is only
guaranteed equivalent to the original pair if the combined transformation is invertible — true for
an isolated pair often enough to not show up immediately, but not guaranteed once many such
substitutions chain together across a whole pass, where it measurably was not. Forbidding a
just-modified row from being read as a pivot keeps every pivot's own stored form and the fact used
to derive other rows identical, side-stepping the question entirely. `b[eq_idx]` is read fresh (not
from a start-of-call snapshot) for the same reason.

#### 未統合 (無効) にした経緯 (原文)

**Implemented, unit-tested (including a regression test for the mutual-reference bug above), and
measured against the full Netlib set — then left unintegrated (kept here, tested, but never called
from [`crate::presolve::run_extended`]).** Wired in once per outer round, right before
`colsingleton`: with the correctness bug fixed, zero objective mismatches across all 73 Netlib
instances — but total `ours` time went from 3.68s to 7.30s (a ~2x aggregate regression),
concentrated almost entirely on a handful of instances already known in this crate's own history to
be unusually sensitive to *any* change in matrix shape: `degen3` (+390%), `25fv47` (+315%),
`wood1p` (+127%), `cycle` (+95%) — `iters` on `degen3` alone went from 2,422 to 11,676 with an
*identical, still-correct* final objective, the same "reshaping the matrix changes chuzc/DSE
tie-breaking, which cascades into a completely different (and on a degenerate instance, potentially
far longer) pivot sequence" pattern this session already hit repeatedly for other structural
presolve changes (the Dulmage-Mendelsohn block-triangularization attempt documented in
`simplex::lu`, connected-component splitting's own "at least 2 real components" gate in
`simplex.rs`). A handful of small instances did improve (`bnl1` -21%, `brandy` -29%), but nowhere
near enough to offset the losses. No cheap pre-gate (route only instances likely to benefit) was
tried before reverting — see this doc comment's own commit for the full numbers if revisiting.

#### 関数内コメント (原文)

- `SparseAccum`: One sparse accumulator for every target-row rewrite — see
  `crate::sparse::SparseAccum`'s own docs for why the merge is not a per-target `BTreeMap`.
- 係数の打ち消し: Only `elim_var` is *proven* to cancel exactly (`scale` was chosen specifically
  to zero it) — any other entry's subtraction result, however small, is the mathematically correct
  new coefficient, not noise, and must be kept as-is rather than dropped by some absolute tolerance:
  a target row's other shared coefficient can land close to (but not at) zero by sheer coincidence
  without being a true cancellation, and silently discarding it would corrupt the row.

#### 改名

- 非公開 enum `Src` → `RowSource`

### src/presolve/stuffing.rs

(未統合にした経緯・計測値は `src/presolve.rs` の `stuffing::fix_singleton_columns` 呼び出し予定箇所の
コメントにある (そのファイルは本メモの担当外)。要旨: 73 Netlib 問題で発火 0 件、計測差はノイズ範囲内。)

#### モジュール全体「Relationship to `dualfix`」(原文)

A singleton column's one nonzero entry gives it either `up_lock=0` or `down_lock=0` (never both
locked, since a lone entry can only resist movement in *one* direction). `dualfix` already fixes
the case where the objective sign *agrees* with the unlocked direction (`down_lock==0 && c>=0`, or
symmetrically `up_lock==0 && c<=0`) — no row reasoning needed there, moving that far is free for
every row simultaneously. This module picks up exactly dualfix's residual: `a_rj>0 && c_j<0` (wants
to move *up*, the *locked* direction for a `<=` row with a positive entry) and its mirror
`a_rj<0 && c_j>0`. Moving that way is no longer unconditionally safe — it uses up row `r`'s own
slack — but with only *one* row to reason about (the column's single appearance), and every other
flexible column in that row treated as a knapsack of competing claims on the same slack, it can
still often be decided outright which of these columns end up at a bound in some optimum, without
solving the LP.

`colsingleton`'s own docs note that a column singleton's *inequality* case "needs a sign-based case
analysis of whether the row is guaranteed to bind" and is deferred; `dualpropagate` resolved the
case where the row provably always binds (a global, propagated argument). This module resolves the
opposite residual — the row does *not* provably bind, so instead of asking "is there room," it asks
"how much room, shared between how many competing columns."

#### Algorithm 1 の各分岐の説明 (原文)

- `alpha <= b_r - Ũr + beta` — even in the worst case for every column not yet decided, pushing
  this one to its upper bound still leaves `r` satisfiable, and doing so can only help the
  objective — fix `x_j = ub_j`.
- otherwise, `b_r <= L̃r` — the row's minimum possible activity (everything not yet decided at its
  *most* row-tightening extreme) already saturates `b_r`, so this column (and, once triggered,
  every column processed after it — `L̃r` only ever grows from here) cannot move up at all — fix
  `x_j = lb_j`.
- otherwise: genuinely undetermined by this row alone (the true LP optimum may sit at a fractional
  point, the classic continuous-knapsack shape the paper motivates this with) — left alone.

`Ũr`/`L̃r` are then advanced by `alpha - beta` unconditionally (matching the paper's own Algorithm
1 line-for-line, not just on the branch that fires): once a column's slot has been *considered* in
this ratio order, every column considered after it must reason about the worst case *including*
the possibility that this one ends up granted its push, whether or not it *was* — a column left
undetermined might still take any value up to `ub_j` in the eventual LP solution.

#### 鏡像の場合を変数変換で帰着させた理由 (原文)

Rather than re-deriving a second, easily-miscrossed set of `Ũ`/`L̃` formulas and branch conditions
from scratch, this module reduces the mirror case to the one above by the substitution
`y_j = ub_j - x_j` applied to every such column in the row at once. Running the identical
[`stuffing_core`] on this transformed row and translating its results back is a pure change of
variables — no separate derivation to get subtly wrong, and no second implementation to keep in
sync with the first if either is ever revisited.

#### 対象外とした範囲の理由 (原文)

`lb`/`ub` for every *other* column in the row may still be infinite — only ever contributing a
consistent `+inf` to `Ũr` or `-inf` to `L̃r`, never both in the same running sum, so no
`inf - inf` ever arises there. A candidate with an infinite bound has no finite `alpha`/`beta`
baseline to reason about, and — since it is a genuinely unbounded column, dualfix's own
unconditional fix would already have caught the favorable-sign case — the unfavorable-sign case
with an infinite bound is simply left to whatever bound-tightening or the LP solve itself resolves
it into. The paper's own algorithm is a fixing procedure, not a bound-strengthening one.

Both cases run independently per row using each column's real, current `lb`/`ub` for every column
*not* in the case currently being decided — including a same-row column that belongs to the
*other* case. This costs a little potential extra reduction on the rare row with columns of both
signs, in exchange for each case's own result never depending on which order the two are
evaluated in.

### src/presolve/dominatedcol.rs

#### モジュール全体: 動機と設計判断の原文

Generalizes [`dualfix`]'s own zero-lock special case — there, a variable is fixed only by comparing
it implicitly against the all-zero "column" (no real row resists moving it at all, i.e. its lock
count on one side is `0`); here, any *other* real column can play that role, catching a variable
`dualfix` alone never would because some row genuinely does resist moving it — just not as much as
it resists moving some other column.

An equality-locked variable can't be pushed either direction without a compensating move
elsewhere, which this pass doesn't attempt to find. When *both* escape routes are open the shift is
unbounded in the direction that only helps the objective — a real unboundedness the LP has
regardless, not a reduction this pass should paper over by guessing a side; when *neither* is open,
only a partial bound tightening is available, which — like `dualfix` and `doubleton` — this pass
leaves alone rather than folding a second reduction kind into one.

Candidate search: the same "let the cheapest available row bound the search" idea [`sparsify`]'s
own `anchor` uses, just picked per-column here instead of per-equality-row there. A domination this
misses is left for a later round's structural change to expose, not chased down exhaustively.

Single-pass rule: a column committed as *either* side of one fix this call is never reused as
either side of a second fix in the same call, even though reusing it purely as an *anchor* again
would often still be sound (its own freedom to absorb a shift isn't used up by lending it to one
fix). The conservative blanket rule is simpler to prove correct outright: once a column might
itself end up fixed this same pass, letting it also serve as the premise for fixing something else
risks the same kind of stale-assumption bug `doubleton`'s own `claimed` guard exists to rule out —
any opportunity this costs is picked up by the next round instead.

#### 未統合 (無効) にした経緯 (原文)

**Implemented, unit-tested, measured against the full Netlib set — then left unintegrated (kept
here, tested, but never called from [`crate::presolve::run_extended`]), mirroring [`sparsify`]'s own
precedent.** The two escape-route conditions genuinely need a *literal* infinity, not merely "a
wide finite range" — a finite range, however large, can always be defeated by an adversarial choice
of the *other* variable's own starting point within *its* range: e.g. with `j` ranging over `[0,3]`
and `k` over `[0,10]` (`k`'s range wider), an optimal solution sitting at `x_j=0, x_k=0` has *zero*
room to shift either way, even though `range_k >= range_j` — a tempting but unsound generalization
this module's own history once tried and caught before shipping. Only an unbounded side sidesteps
this (infinity beats any finite worst case unconditionally), which is also exactly why `dualfix`'s
own zero-lock case needs no escape route at all: comparing against the *implicit* all-zero column
never needs the zero column itself to move, so there is nothing for an adversarial starting point to
defeat.

That requirement collides with an invariant the rest of this crate enforces outright: every
variable must have two *finite* bounds (`model.rs::add_variable` rejects `+/-inf` bounds at the API
boundary; see `presolve.rs`'s own "bounded-variable invariant" docs on [`super::build_a_g`]) — so
neither `ub[j] == f64::INFINITY` nor `lb[k] == f64::NEG_INFINITY` can ever be true for any model
this crate can actually build, and this pass's two fix branches are unreachable in practice, not
merely rare. Confirmed empirically, not just argued: instrumented and run across all 73 solvable
Netlib/HiGHS-comparison instances (`python/enomoto_solver/benchmark_highs.py`), this pass fixed
zero variables on every single one (consistent with every instance's `+/-inf` bounds already having
been substituted with a large finite `BIG_M` before reaching this crate — itself downstream of the
same finite-bounds invariant), while still costing roughly 5-8% of this crate's own total solve
time in pure candidate-search overhead if wired into [`crate::presolve::run_extended`] (aggregate
Netlib total: 3.67s unwired vs. 3.88s wired, `ours`-side only; the `ours`-vs-HiGHS ratio itself
stayed within run-to-run noise, ~2.02-2.03x either way). Kept here for its correct, tested core
logic — e.g. if this crate's finite-bounds invariant is ever relaxed — rather than deleted outright.

(注: 上記の「全変数が有限境界を持つ」不変条件は執筆当時の記述であり、現在のコードベースでも
成り立つかは本メモ作成時に再確認していない。)

### パラメータについて

上記 12 ファイルには、`params::presolve` に既にある定数 (`TOL`, `SMALLCOEFF_EPS`,
`CUMULATIVE_FRACTION`, `NOISE_THRESHOLD`) 以外の調整用数値リテラルはなかった
(残っているのは 0.0 / 1.0 / 符号 / ハッシュ用乗数などの構造的な定数のみ)。そのため
`src/params.rs` への新規定数の追加はない。

## その他のモジュール (sparse / graph / interior_point / mip / model / solver / types / lib / Python パッケージ)
コード中のコメントから切り出した開発経緯・計測値・試行錯誤の記録。原文 (英語) を
ほぼそのまま残し、重複のみ軽く整理した。

---

### src/lib.rs

#### クレート構成 (旧モジュールドキュメントの全文)

> Crate layout, grouped by function:
>
>   - `types`, `model`, `solver` — shared types, the PyO3 API entry point, and
>     top-level LP dispatch (thin orchestration, kept flat).
>   - `sparse` — the crate's one home for sparse storage: the `CsrMat`/`CscMat`
>     compressed pair and the conversions between them, the `SparseVec` sparse
>     vector and the `SparseAccum` accumulator its row merges run on, the sparse x
>     dense arithmetic built on all of them, and the `Csr` alias (faer's own
>     row-major type) plus the helpers that bridge to it. Used by `simplex`,
>     `presolve` and `interior_point::kkt` alike — no other module re-derives a
>     transpose, a `(index, value)` merge, or a mat-vec for itself.
>   - `presolve` (+ `presolve::{scaling,redundancy,propagate}`) — the **shared**
>     presolve pipeline (Ruiz scaling, redundant-equality removal, inequality
>     propagation) run identically by both `simplex` and `interior_point` — one
>     implementation of each pass, not two.
>   - `mip` — branch-and-bound for integer/binary variables, sitting on top of
>     `solver`.
>   - `simplex` (+ `simplex::lu`) — the **active** engine: a from-scratch
>     bounded-variable primal/dual revised simplex (Markowitz/Forrest-Tomlin
>     sparse LU, EXPAND anti-cycling, (dual) steepest-edge pricing), presolved via
>     `presolve`. `solver::solve_lp` calls straight into this.
>   - `interior_point` (+ its `qp`/`kkt` submodules) — the **inactive** IP-PMM
>     interior-point solver this project used before `simplex` was implemented
>     and verified. Kept in the module tree, unused, in case that path is wanted
>     again; also presolved via `presolve`.
>
> `legacy/` (`csr.rs`, `preprocess.rs`, `simplex.rs`) holds the very first,
> since-superseded implementation (a two-phase simplex with its own
> dense-oriented CSR type). It predates both `simplex` and `interior_point`
> above and is unrelated to either; left on disk, out of the module tree
> entirely (not even `mod`-declared here), purely for historical reference.

(注: その後古典的双対単体法は削除され、`simplex` は拡張双対単体法エンジンのみになった。)

#### `env_str!` マクロを作った理由

> `std::env::var` costs an environment lock + a linear `environ` scan + a
> `String` allocation, and the solve path consults ~100 `ENOMOTO_*` flags per LP
> (callgrind: ~10% of `afiro`'s instructions).

#### `SplitAlloc` (mimalloc / システムアロケータの振り分け) の計測経緯

> Presolve works in owned `Vec<Vec<_>>` row lists and rebuilds its CSR matrices
> several times per round, so on the small Netlib problems glibc `malloc`/`free`
> (incl. `malloc_consolidate`) measured at roughly a quarter of all instructions
> of a `solve()` call (callgrind); mimalloc's size-class free lists make those
> short-lived small allocations much cheaper. Routing *every* allocation to
> mimalloc, however, made several mid-size problems 20-80% slower in the simplex
> main loop (`fit2d`, `degen3`, `greenbea`, ... — no extra syscalls, so a
> placement effect on the large dense work vectors), so blocks of `LARGE` bytes
> or more stay with glibc exactly as before.

(注: 定数 `LARGE` は `params::alloc::MIMALLOC_SIZE_LIMIT` に改名。)

---

### src/sparse.rs

#### モジュール全体: 一箇所に集約した経緯

> [`csr_rows`], [`CsrMat::from_faer`] and [`CsrMat::to_faer`] bridge the two, so
> a call site never has to open-code the
> `col_indices_of_row(i).zip(values_of_row(i))` dance that used to be
> copy-pasted across ~20 presolve files.

> This module is the crate's sparse-storage toolbox, so it deliberately carries
> the *complete* set of operations for each representation — both orientations
> of every product, the conversions in both directions, the whole sparse-vector
> algebra — rather than only the subset today's call sites happen to reach.
> `dead_code` is allowed here, and only here: an unused item in this file is
> API surface waiting for its caller, not the rot the lint normally catches, and
> every one of them is exercised by the unit tests at the bottom of the file.

#### `SparseVec` を薄い型にした理由

> A newtype that hid the representation would force a conversion at every one of
> those boundaries; what this type adds instead is the *operations* that were
> previously re-implemented per call site — scatter/gather against a dense
> buffer, a dot product against a dense vector, pruning, and the density check
> that decides sparse-vs-dense dispatch.

#### `scatter_dense`

> kept here so the several call sites that used to open-code a zero-fill plus a
> scatter share one implementation.

#### `HybridVec` (Forrest-Tomlin eta 用の疎/密ハイブリッドベクトル) の導入経緯

> Each consumer of an eta is one of exactly two loops, a dot product against a
> dense vector ([`Self::dot_dense`]) or an axpy into one
> ([`Self::axpy_into_dense`]), and before this type existed each of those was
> written out per call site as a two-armed `match` on the representation — eight
> copies across FTRAN, BTRAN and both capture variants, every one of which had
> to be edited in lockstep to change anything. They are these two methods now.

#### `HybridVec::pack_scaled_dense` の経緯

> Both of the vectors `simplex::lu`'s Forrest-Tomlin update creates on every
> pivot commit are of precisely this shape, each read straight out of a dense
> buffer the caller already has: the replacement column's off-diagonal part
> (`src = a_tilde`, `scale = 1.0`) and the new `R` eta (`src = e_tilde`,
> `scale = -old_pivot`). Both used to be `collect()`ed into a temporary
> `Vec<(usize, f64)>` only to be handed straight to [`Self::pack`], which then
> either kept that `Vec` (sparse arm) or scattered it into a freshly allocated
> dense array and dropped it (dense arm) — two throwaway heap allocations per
> update on a path `ENOMOTO_PROF_PHASES_EXT` measures at 13-20% of wall time, the
> last ones left there after `try_update`'s own two scratch buffers (see
> [`crate::simplex::lu::FtLu`]'s `scratch_a_tilde`) removed the rest.
>
> Going through the dense source directly removes both: the sparse arm allocates
> once at the exact final length (where `collect()` pays for geometric regrowth,
> a filtered iterator being able to report only an upper bound), and the dense
> arm allocates only the array it returns, filling it by copying `src` through
> rather than by scattering pairs into it.
>
> `nnz` is counted in a separate first pass because the sparse-or-dense decision
> needs it *before* either arm can start; that pass is a straight-line scan of a
> contiguous `f64` array with `skip` corrected for afterwards instead of tested
> for inside the loop, which is why reading `src` twice still costs less than
> the one predicated `collect()` it replaces.

その後の一パス化 (関数本体内コメント):

> One pass: every `(i, scale * src[i])` is written unconditionally into a
> reusable length-`len` scratch and the write cursor advances only for a kept
> entry (branch-free compaction), so the pair list and its count come out of a
> single read of `src`. The sparse arm then copies exactly `nnz` pairs out (same
> content and capacity as the former two-pass form); the dense arm is unchanged.

テスト `pack_scaled_dense_matches_collect_then_pack` の由来:

> `pack_scaled_dense` exists only as an allocation-free shortcut for what
> `simplex::lu`'s Forrest-Tomlin update used to spell out as a filtered
> `collect()` handed to `pack` — so what it must guarantee is not some property
> of its own but *equality with that original spelling*, in both
> representations and including the two filters (the skipped pivot slot, and
> products that come out exactly zero). ... `src[5]` is a value that is nonzero
> itself but whose scaled product underflows to zero, which the original's
> post-multiply `v != 0.0` filter dropped and this must drop too (otherwise
> `nnz`, and with it every refactorization trigger reading `fill_count`,
> silently drifts).

#### `HybridVec::for_each_index` がクロージャを取る理由

> The `Box<dyn Iterator>` this replaces bought that with a heap allocation per
> update plus a virtual call per index, on a path that runs every simplex
> iteration; a generic closure monomorphizes into each arm instead, so both
> loops inline and nothing is allocated. The dense arm still scans the whole
> array (it has no index list to walk), exactly as before.

#### `EpochMarks` の導入経緯 (3 つの独立実装の統合)

> The standard epoch-stamp (time-stamp) trick, and the reason it is worth a
> named type here is that this crate had grown **three** independent copies of
> it — [`SparseAccum`]'s own occupancy map, `simplex::lu::GpScratch`'s
> Gilbert-Peierls visited set, and `simplex::lu::FtLu`'s `U^T`-solve "needed"
> set — differing in exactly the way three hand-rolled copies of one idea
> differ: only one of the three handled counter wraparound, and the other two
> were silently wrong (a stale stamp from 2^32 passes ago reading as a live
> mark) if a solve ever ran long enough to wrap. [`Self::begin`] handles it
> once, for all of them.
>
> `u32` stamps rather than `u64`: these arrays are length `m` and are indexed in
> the innermost loop of every FTRAN/BTRAN, so halving their cache footprint
> matters more than never needing the wraparound branch (which costs one
> predictable compare per *pass*, not per index).

#### `SparseAccum` (疎アキュムレータ) の導入経緯

> Every "combine two sparse rows" site in `presolve` used to be written as a
> `BTreeMap<usize, f64>` built per output row — `freevar::axpy_row`,
> `aggregator::axpy_row`, `doubleton::rewrite_row`, `sparsify`'s own target
> merge. That is `O(nnz log nnz)` with a pointer-chasing node per entry, for an
> operation whose natural cost is `O(nnz)` flat array writes; on a wide Netlib
> row (`wood1p`'s 2592-nonzero rows, say) the map's allocation churn dominates
> the arithmetic outright.
>
> The classical fix — Gilbert/Moler/Schreiber's sparse accumulator, the same
> structure `simplex::lu::GpScratch` already uses for its reach-set bookkeeping
> — keeps one `O(n)` value array alive across *all* the merges and uses a
> monotone epoch counter ...
>
> Determinism: [`Self::take_sorted`] sorts the accumulated pattern before
> emitting, so the result is *byte-identical* to what the `BTreeMap` versions
> produced — which matters, since this crate deliberately prefers ordered maps
> wherever iteration order can feed back into a later tie-break (see
> `types.rs::LinearExpr`). The accumulation order itself is the caller's call
> order, so floating-point results are identical too, not merely equivalent.

`SparseAccum::set` / `contains` / `remove`:

> `set`: last write winning — the semantics a `BTreeMap::from_iter` over a
> possibly-duplicated entry list has, which is what `load` needs to stay
> faithful to the merge code this replaced.
> `contains`: a membership test that replaces the `BTreeMap::contains_key`/
> `BTreeSet` lookups the subset checks in `sparsify`/`aggregator` used to do.
> `remove`: (a `BTreeMap::remove`) ...

#### `axpy_row`

> This is the row-elimination kernel `presolve`'s substitution passes
> (`freevar`, `aggregator`) each used to carry their own `BTreeMap` copy of.

#### `csr_to_csc`

> the replacement for the "walk every row, `push` onto `columns[j]`" loops the
> presolve passes that need per-column access used to each write for
> themselves.

#### `csr_row_iter`

> The one place the `col_indices_of_row(i).zip(values_of_row(i))` dance is
> written. It used to be open-coded at ~40 call sites across `presolve/*`, which
> is exactly the kind of duplication that lets two of them quietly disagree
> about whether to filter zeros.

#### `CsrRowBuilder::finish` で faer の検証を省いた理由

> faer's `new_checked` re-validation (a second pass over every column index; ~4%
> of a small LP's `solve()` under callgrind) would only re-prove this.

#### `CscMat::from_entry_stream`

> Written directly, that is `vec![Vec::new(); n_cols]` plus a `push` per entry —
> one heap allocation per column, each then grown by reallocation — for a
> structure that is read-only the moment it is finished. Streamed through here
> it is the usual two allocations and one counting sort, with no intermediate
> concatenation of the blocks either.

---

### src/graph.rs

#### `max_bipartite_matching` を反復版 DFS にした経緯 (degen3 のスタックオーバーフロー)

> Iterative augmenting-path DFS — an explicit stack instead of real recursion,
> for exactly the reason [`tarjan_scc`]'s own docs give for doing the same thing
> to Tarjan's algorithm just below: an augmenting path's length is bounded only
> by `min(p, n_cols)`, which can run into the thousands on this crate's own
> problem sizes, and a genuinely long one previously *did* overflow the call
> stack on a production Netlib instance (`degen3`) once a presolve change
> shifted which rows got fed to this matcher in what order — this crate's own
> project history has the full incident.

深い増加路テスト (`max_bipartite_matching_handles_a_deep_augmenting_chain_without_overflowing_the_stack`) の経緯:

> Built in two phases so the whole test stays `O(N)` rather than `O(N^2)` (an
> earlier version of this test listed each row's *previous*-column preference
> first, which forces recursion during every single row's own initial placement
> below — still correct, but O(N) work apiece made the whole test O(N^2) and far
> too slow to run routinely; the swapped preference order here keeps every one
> of the first `N` rows' own placements `O(1)`, so the only genuinely deep call
> is the one probe row added afterward).
> ...
> That single call is the exact shape (long, ultimately-failing recursive
> descent) that overflowed the call stack with a genuinely recursive DFS on a
> large production instance (`degen3`) — `N = 1_000_000` here comfortably
> exceeds anything a 1-2MB call stack could survive recursively ...
>
> `N = 100_000` rather than something larger: `max_bipartite_matching`'s own
> per-row `vec![false; n_cols]` (one fresh visited buffer per top-level call,
> `n_cols` long) makes the *whole test* — not just the probe — `O(N^2)`
> regardless of how cheap each individual row's own search is, so this is chosen
> as the smallest value that still leaves no realistic doubt (100,000 call
> frames is far beyond what any plausible thread stack could hold) without
> costing more than a fraction of a second here.

(注: 現在の実装は visited をエポックスタンプ (`u32`) で持つため、行ごとの
`vec![false; n_cols]` は既に無い。)

`max_bipartite_matching_recursive_reference` は「反復版に書き換える前の再帰版」を
テスト用の参照実装として残したもの。

#### `dulmage_mendelsohn_blocks_topological` が未使用の理由

> **Currently unused in production** (kept, with tests, for a possible future
> revisit): `simplex::lu::factorize` was extended to use this for a
> block-triangularized basis-matrix factorization, validated for correctness,
> then reverted after measuring a net ~4% aggregate regression on the Netlib
> benchmark — see that function's own doc comment for the full write-up (wins
> on a few block-angular instances outweighed by a broad tax elsewhere from
> paying bipartite-matching cost on every refactorization, mirroring why HiGHS
> itself only does cheap degree-1 peeling here, not full matching-based
> decomposition).

---

### src/interior_point.rs / interior_point/{qp,kkt}.rs

#### 内点法エンジンの位置付けの変遷

> Preprocessing: the problem is put through the same shared, *extended* presolve
> pipeline (`presolve::run_extended` ...) `simplex.rs` uses, rather than the
> plainer elimination-free `presolve::run` this module used before — every
> technique ported into that shared pipeline (including ones that eliminate a
> variable's slot entirely) now benefits this engine too, not just the simplex
> one.

> **Reachable, not default**: `solver::solve_lp` dispatches here only when
> `Model.solve(root_solver="interior")` is requested explicitly — the default
> (`root_solver=None`/`"simplex"`) goes straight to `simplex::solve_lp_dual`
> instead. Kept fully reachable rather than deleted, both as a fallback and so
> the two independent implementations can be run against the same input and
> cross-checked directly (`simplex.rs`'s own `*_matches_independent_ipm_solver`
> tests do exactly this).

(注: 旧ドキュメントは KKT 組立を `spkkt.rs`、Workspace を `ipm.rs` と呼んでいたが、
現在のファイル名はそれぞれ `interior_point/kkt.rs`、`interior_point.rs`。)

`unscale_with_substitutions`:

> the interior-point counterpart of `simplex.rs`'s `unscale_result`, needed now
> that `solve` below runs the same `presolve::run_extended` pipeline simplex.rs
> does instead of the elimination-free `presolve::run`.

`solve_lp`:

> Kept alongside `solve` rather than only reachable through `simplex.rs`'s test
> helper now that `Model.solve`'s `root_solver` argument can select this path
> directly.

要素ごとのベクトル演算を rayon 並列化していることについて:

> For the problem sizes this crate targets these vectors are short enough that
> rayon's dispatch overhead can outweigh the win — real payoff shows up as
> `n`/`p`/`m` grow — but the operations are correct and safe to parallelize at
> any size, unlike e.g. a triangular solve's inherent step-to-step dependency.

#### `qp.rs`: 変数のシフト/分割をしない理由

> no shift/split preprocessing (that was only ever needed by the simplex
> method's ">= 0" requirement; the interior point method below handles
> arbitrary bounds natively).

#### `kkt.rs`: `PARALLELISM` (faer の rayon 並列) を残した経緯

> A run-to-run nondeterminism investigation on a highly degenerate Netlib
> instance briefly disabled `faer`'s `rayon` feature crate-wide — tracing the
> residual nondeterminism there to `faer`'s own internal rayon usage in
> `presolve::redundancy`'s `ColPivQr`, *not* this module — but reverted it:
> doing so also removed real, substantial parallelism `faer`'s dense linear
> algebra gets from `rayon` on plenty of *other* Netlib instances, measured as a
> ~20% aggregate slowdown across the benchmark set with individual problems up
> to 2x slower. The nondeterminism is diagnosed but deliberately left as-is: not
> worth that trade for determinism on one pathological instance.

(注: 定数は `params::interior_point::KKT_PARALLELISM` に移動。)

#### `params::interior_point` の presolve 系定数の由来

> `PROPAGATION_PASSES`: The underlying technique is itself iterative until a
> fixpoint; two rounds here mirror how Gurobi's presolve caps propagation passes
> per presolve round rather than iterating to convergence.
>
> `PRESOLVE_ROUNDS`: mirrors `simplex.rs`'s own `PRESOLVE_ROUNDS` (see that
> constant's own docs for why this is a cap, not a fixed count: `run_extended`
> itself stops early once a round converges).
>
> `ROWSINGLETON_COLSINGLETON_INNER_ROUNDS`: mirrors `simplex.rs`'s own
> `ROWSINGLETON_COLSINGLETON_INNER_ROUNDS` (see that constant's own docs for why
> this inner pair can have more to find after its own first pass, why
> `doubleton` isn't part of this inner repetition, and for the fixpoint check
> that stops it short of this cap).

---

### src/mip.rs

> Simple depth-first branch-and-bound ... Each node re-solves the LP relaxation
> with tightened variable bounds (no warm start) — simple and correct, adequate
> for the problem sizes this MVP targets.

---

### src/model.rs

#### 無限大の変数境界を受け付けるようにした経緯 (旧 BIG_M 不変条件)

> A variable's bounds *may* be genuine `+/-inf` — `simplex.rs`'s presolve
> pipeline (`colsingleton`/`doubleton` in particular) can eliminate a truly free
> variable's row entirely, at zero replacement-row cost, exactly the way HiGHS's
> own free-column-singleton substitution does; substituting a finite `BIG_M`
> sentinel here instead — the old invariant this module used to enforce — would
> hide that from presolve and force it to re-materialize the variable's (fake)
> box bound as real rows on every such elimination, capping how far a chain of
> them can cascade. Only `simplex.rs`'s own `Tableau` (the dual-feasible crash,
> in particular) still needs every *surviving* variable to have two finite
> bounds — `build_std_form_presolved` substitutes `BIG_M` for any genuine
> infinity presolve didn't eliminate, but only *after* presolve has had its
> chance, not before.

(`add_variable` の旧ドキュメント: "see this module's own docs for why that is no
longer rejected here.")

---

### src/solver.rs

> `Simplex` (`simplex::solve_lp_dual`, the bounded-variable dual revised
> simplex) is the default, having replaced the original IP-PMM (PIQP-style
> interior point) path as the primary engine; `Interior`
> (`interior_point::solve_lp`) is kept fully reachable rather than deleted, both
> as a fallback and so the two independent implementations can be run against
> the same input and compared directly.

---

### src/types.rs

#### `LinearExpr` が `BTreeMap` を使う理由 (degen3 の実行時間二峰性)

> `BTreeMap`, not `HashMap`: `presolve::build_a_g`/`simplex.rs`'s
> `build_std_form` both materialize a row's final term order by iterating
> `coeffs` directly (`.coeffs.iter().collect()`) — with a `HashMap`, whose
> default `RandomState` reseeds every process, that order (though always the
> same *set* of terms) could differ between separate runs of the identical
> binary on the identical model. On most problems that never surfaces (nothing
> downstream cares which order a row's terms arrived in), but on a highly
> degenerate one — many exactly-tied Markowitz/ratio-test/normalization
> decisions, which is what "degenerate" means — a row's incoming term order can
> be the one thing deciding which of several equally-valid choices an algorithm
> makes, cascading into a completely different (though equally correct) pivot
> sequence and wall-clock time. Prime suspect for exactly this kind of symptom
> on Netlib `degen3` (bimodal wall-clock time, ~0.8s vs ~3.0-3.5s, across
> repeated runs of one binary) surviving even after every `rayon`
> parallel/sequential choice elsewhere in the crate was made a fixed,
> size-based decision (see `simplex.rs`'s `RAYON_SIZE_THRESHOLD`) ruled out
> thread-scheduling nondeterminism as the cause. `BTreeMap` iterates in a fixed
> (ascending-key) order regardless of process/seed, removing the discrepancy at
> its source rather than downstream at each consumer.

#### `RootSolver` で両エンジンを残している理由

> keeping both reachable, rather than deleting the interior-point path once
> `simplex` became the default, is what makes an apples-to-apples comparison
> between them possible on the exact same problem.

---

### python/enomoto_solver/benchmark_highs.py

#### 無限大境界をそのまま渡すようになった経緯

> `model.rs::add_variable` now accepts genuine `+/-inf` bounds directly (see its
> own docs) — this crate's presolve pipeline substitutes a finite `BIG_M`
> internally only for whatever survives presolve without being eliminated
> outright (`simplex.rs::build_std_form_presolved`), not before presolve ever
> runs. So every Netlib problem here is handed to this crate exactly as HiGHS
> itself reads it from the `.mps` file, MPS `+inf` bounds included — no bound
> substitution happens in this script at all anymore.

#### 問題ごとにサブプロセスで解く理由

> this crate's simplex engine `panic!`s (rather than returning an error) on a
> handful of known-hard Netlib instances (e.g. `cycle`, named for exactly the
> degenerate-pivoting behavior it stresses) when a refactorization hits a
> numerically singular basis — a Rust panic crossing the PyO3 boundary aborts
> the whole interpreter, which would otherwise take the entire batch down with
> one bad problem. A subprocess also gives `--timeout` real teeth (a hung/slow
> solve is simply killed), which an in-process call has no way to do.

#### `_build_our_model` の二乗オーダー解消 (fbcec94)

> highspy copies the whole vector on every attribute access, so read each one
> exactly once — per-element `lp.col_lower_[j]` is O(n^2).

## stormG2_1000 対応: 反復あたりの `O(m)` パス削減 (2026-09-25)

分析 `analysis/stormG2_1000_20260925_055112.md` の §4 の改善策を実装した記録。stormG2_1000 (presolve 後
m ≈ 378K 行) は反復数が HiGHS と同等なのに 1 反復 8.8 ms (HiGHS 0.1 ms) で、原因は 1 反復あたり
15〜16 本の長さ `m` の密ベクトル `fill`/`copy`/全走査だった。策番号は同報告のもの。

### 策1・策5・策6: 融合 FTRAN の出力を非ゼロ位置の記録付きに (src/simplex/lu.rs `NzTrack` / `FtranTrack`)

- 入る列と DSE `tau` の融合 FTRAN (`solve_sparse_into_pair_capture` 等) が超疎 `U` 段 (C5) で解けたとき、
  出力 `alpha_full`/`tau` は `permute_list` が `out.fill(0.0)` してから一覧の位置を書いていた。
  `NzTrack` で前回書いた位置を覚え、そこだけ 0 に戻してから書く。記録の外で全体を書いた場合
  (密経路・非融合経路・DSE の単独 FTRAN) は `set_full` で無効化し、次の疎書き出しが 1 回だけ全体を戻す。
- `a_tilde` (FT 更新用の `L`/`R` 適用後の値) の `copy_from_slice` を、Gilbert-Peierls の到達集合 ∪ 値が非ゼロの
  `R` eta の行だけの書き込みに (策6)。
- 入る列側スクラッチの返却前 `fill(0.0)` と、`tau` 側スクラッチの `l_solve_steps_into` 入口の `fill(0.0)` を、
  超疎 `U` 段の到達スロット (`u_list`) だけの 0 戻しに。`U` 段で全 0 と分かっているかを `FtranTrack` が持つ。
  値 0 の位置はすべて `+0.0` のまま (`+0.0 - x` が `-0.0` になることはない) なので、スクラッチの状態は従来と同一。
- 両ベクトルとも超疎 `U` 段なら、何もしない `u_seq` 全 eta の走査自体を省く。
- 主ループの `x_B` 更新・DSE 更新の行一覧 `xb_rows` を `compact_rows` (`O(m/8)` のブロック走査) ではなく
  記録した位置から作る (値が非ゼロの行を集めて昇順ソート。同じ行・同じ順序) (策5)。
- `ENOMOTO_SPARSE_FTRAN_OUT=0` で従来の全体書き出し (A/B 用)。

### 策2・策5: ピボット行 BTRAN の超疎化 (src/simplex/lu.rs `UnitBtranWork` / `solve_transpose_unit_work`)

- `U^T` 掃引 (`u_transpose_sweep_track`) は `U^T` 順の全スロット (m 個) を `z[p] == 0.0` 判定しながら走査していた。
  非ゼロになった位置をキー (`U^T` 順の位置 = シングルトンの並び → `u_seq` の位置) の最小ヒープに積み、小さい順に
  処理する (`u_transpose_sweep_heap`)。スロット `p` に書く eta はすべて `p` よりキーが小さいので、取り出した時点で
  `z[p]` は確定しており、全走査と同じスロットを同じ順に処理する (値・CLOCK tick ともビット一致)。
- `R` eta を逆適用した位置も一覧に加え、`L^{-T}` 段 (スキャッタ形式) は非ゼロステップの最大ヒープで降順に処理する
  (`l_transpose_hyper_out`)。スキャッタ/ギャザーの選択は従来と同じ判定 (入力の非ゼロ数 ≤ `BTRAN_L_SCATTER_FRACTION * m`)。
- 出力置換 (`permute_btran_out_capture`、`w` 全体を読み `y` 全体に書く) を一覧の位置だけに。`rho` の前回の位置は
  `NzTrack` で消す。非ゼロ行の昇順一覧をそのまま PRICE の行一覧 `rho_rows` に使う (`compact_rows` を省く、策5)。
  `tau` FTRAN 用の非ゼロステップ記録 (`StepCapture`) は昇順ソートして従来と同じ内容にする。
- 一覧が `BTRAN_HYPER_FRACTION` (0.10) `* m` を超えたらその位置から全走査に切り替える (途中から全走査しても同じ
  順序)。結果の非ゼロ率の移動平均 (`FtranDensity` と同じ重み) がその半分以上なら最初から全走査にする
  (当初は「前回が密なら全走査、全走査の結果が疎なら次回また試す」にしていたが、sctap1 のように非ゼロ率が 10% 前後の
  問題で超疎経路と全走査を交互に繰り返し、途中で落ちる分の手間が無駄になっていた)。
- `ENOMOTO_SPARSE_BTRAN=0` で従来の全走査 (A/B 用)。`ENOMOTO_T_BTRAN_HYPER_FRACTION` で閾値を上書き。
- 大域最適化で `rho` を別経路 (`trial_row_ratio`、全体書き) で書く場合は `invalidate_out` で記録を無効化する。

### 策3: FT 更新の eta を疎入力から作る (src/simplex/lu.rs `EtaFile::push_scaled_list` / `FtLu::try_update_tracked`)

- `commit_update` の `push_scaled_dense` は長さ `m` の `e_tilde`/`a_tilde` を 2 回ずつ走査 (数える → 詰める) していた。
  BTRAN の `e_tilde` 記録位置 (`UnitBtranWork::e_touch`) と FTRAN の `a_tilde` 記録位置 (`FtranTrack::a_tilde`) を
  昇順ソート・重複除去して、そこだけから同じ eta を作る。非ゼロ数・疎/密判定・要素順 (添字昇順) が同じなので
  ビット一致。密形式になる場合と記録が無効な場合は従来の密走査。

### 策4: `U` eta の置換で `Vec::remove` をやめる (src/simplex/lu.rs `EtaFile::remove`)

- 置換された `U` eta のヘッダを 3 本の並列配列から `Vec::remove` で除き、後続ヘッダの `slot_pos` を付け直していた
  (後続ヘッダ数 = 非シングルトン `U` 列数に比例する memmove)。ヘッダに死んだ印 (`key = ETA_DEAD_KEY`、要素なし)
  を付けるだけにし、`EtaFile::iter`・`u_transpose_order`・超疎 `U^T` の全走査への切り替えで飛ばす。位置がずれない
  ので `slot_pos` の付け直しも不要。死んだヘッダは次の再分解で捨てられる。

### 策8: `profile_phases` 時の `dot(rho, rho)` 診断を作業量集計側へ

- DSE 重みの相対誤差の診断 (`O(m)`) を `ENOMOTO_PROF_PHASES_EXT_WORK` のときだけにした (フェーズ計測の歪み除去)。

### 策7: 大きな問題で chuzr 候補短縮リスト (S11) を自動で有効に (src/simplex/slope_intercept_dual.rs)

- 主実行不能行プールが数万〜十数万行 (stormG2_1000 で m の 35%) になり、毎反復のプール全走査
  (`Score2::new` + `cmp_lex`、約 8 ns/行) が支配的になっていた。既存の S11 (HiGHS `chooseHyperSparse` 風の
  短縮リスト、既定オフ) を、`m >= CHUZR_SHORTLIST_AUTO_MIN_M` (10,000) の問題では `K` 未指定でも有効にする。
  Netlib (m ≤ 約 6K) には掛からないので経路は変わらない。
- 自動モードの `K` は全走査のたびに `clamp(プール行数 / 64, 64, 512)` で決め直す (storm k=200 で固定 K=32/64/128 は
  chuzr 47.7 / 29.8 / 14.7 µs/反復、プール比例 (除数 32/64/128) では 11.2 / 9.1 / 10.9 µs/反復)。
- 全走査の 2 パス目 (上位 `K+1` 行を挿入ソートで集める。`K` が大きいと `O(K)` の挿入が重い) をやめ、最良行を探す
  1 パス目の中で「最も劣る行を根に持つ二分ヒープ」(`shortlist_heap_offer`) に集める。`cmp_lex` の許容誤差は推移的で
  ないがヒープは panic しない (集合が近似になるだけ)。明示指定 (`ENOMOTO_T_CHUZR_SHORTLIST=K`) の S11 も同じ実装になる。
- 経路はビット同一ではない (近い同点の選び方が変わりうる) が、storm k=50/200 で反復数・目的関数値は不変。
- `ENOMOTO_T_CHUZR_SHORTLIST_AUTO_MIN_M=0` で無効。`_AUTO_K` / `_AUTO_DIV` / `_AUTO_K_MAX` で調整。
- **その後、自動モードは短縮リストをやめて遅延最大ヒープに置き換えた** (`ChuzrEntry`、`ENOMOTO_T_CHUZR_HEAP=0` で上の短縮
  リストに戻る)。本体 (プール平均 8.7 万行) では短縮リストでも chuzr が 54 µs/反復 (リスト 2,000 行超の毎反復走査と
  数十反復ごとの全走査) 残っていた。ヒープはプール全行の `(スコア, 行, 版番号)` を持ち、逸脱か DSE 重みが変わった行
  (`x_B` 更新の一覧と `r`) は版番号を進めて新しい要素を積む。根が古い (版番号違い・プール外) なら捨てる。
  再分解・一覧のない反復・途中で `continue` した反復の後は作り直す (`O(プール)` の heapify)。古い要素がプールの
  2 倍を超えても作り直す。storm k=200 で chuzr 7.2 → 1.8 µs/反復 (反復数・目的関数値は不変)。

### 策9: ドリフト検査の `fill` 省略と大きな問題での間引き (src/simplex/slope_intercept_dual.rs)

- `residual_norm_affine` / `residual_scale_affine` / `residual_norm_slope` の入口の `fill(0.0)` をやめ、残差を集める
  最後の走査で作業領域を 0 に戻す約束にした (値・順序は同じでビット一致)。
- `m >= XB_CHECK_CADENCE_LARGE_M` (10,000) の問題ではドリフト検査の間隔を 20 → `max(100, m / 256)` 反復に
  (`XB_CHECK_CADENCE_LARGE` / `_DIV`)。検査 1 回が `O(m + nnz(A_B))` (m=19K で約 110 万命令) で、storm k=50 では
  20 反復ごとの検査だけで総時間の約 15%、本体 (m=378K) では 100 反復ごとでも未計時分の大半 (1 反復 100 µs 規模) だった。
  間隔を m に比例させて償却コストを m によらず一定にする (k=200 で間隔 100 → 300 が総時間 -11%)。storm の再分解は
  合成クロック起因だけでドリフト起因は 0 回。Netlib には掛からない。`ENOMOTO_T_XB_CHECK_LARGE_M=0` で無効。

### 策10: 大きな問題で合成クロックの再分解間隔を `sqrt(m)` に比例して広げる (src/simplex/slope_intercept_dual.rs)

- 求解の `O(m)` パスを消した後も CLOCK tick は段ごとに一律 `m` を数えるので、再分解は m によらず約 436 反復ごと
  (storm) のまま。再分解 1 回の手間は m に比例し、更新 1 回ごとに増える `R` eta の手間は m によらないので、
  釣り合う間隔は `sqrt(m)` に比例する。`m >= SYNTH_CLOCK_LARGE_M` (10,000) なら係数を
  `SYNTH_CLOCK_FACTOR * sqrt(m / SYNTH_CLOCK_LARGE_REF_M)` にする。基準行数は当初 5,000 (m=19K で約 31、m=76K で
  約 62、m=378K で約 139)、疎な `R` 段 (追加策 R) の後に 2,000 に再調整した (m=378K で約 220。本体 92 → 84 s)。
- 報告の案 (tick を実作業量にする) は Netlib を含む全問題の再分解時期を変えるので、m でゲートできる係数の拡大にした。
- storm k=200: 係数 16 / 32 / 64 で 20.0 / 17.7 / 16.3 s (再分解 219 / 110 / 56 回)。反復数・目的関数値は不変。
  `ENOMOTO_T_SYNTH_CLOCK_LARGE_M=0` で無効。

### 策12: DSE `tau` FTRAN の `U` 段 (src/simplex/lu.rs `u_solve_hyper` / `u_solve_partial`)

策1〜10 の後、storm k=200 (m=75,636) の 1 反復 147 µs のうち FTRAN が 77〜92 µs で、その大半が DSE の
`tau = B^-1 rho` の超疎 `U` 段だった (`tau` の非ゼロは m の約 1.3% で、m に比例して増える。超疎段の中断は 0 回)。

- 超疎 `U` 段 (C5) を「DFS で構造的な到達集合を集める → `u_seq` 位置をソート → 降順に適用」から、「非ゼロになった
  スロットの位置を最大ヒープに積み、降順に取り出して適用しながら書いた行を積む」に変えた。スロット `p` に書く eta は
  すべて `p` の eta より後ろの位置なので、取り出した時点で値は確定しており、適用する eta と順序は以前と同じ
  (値・tick ともビット一致)。DFS の辺走査・スタック・位置のソートが消える。
  一覧が上限を超えたら、その位置から全走査で仕上げる (`UHyper::Full`。以前は `x` に触れる前に中断していた)。
- 超疎 `U` 段の起点を「`L` の到達集合 + 全 `R` eta の行」から「`L` の到達集合 + `R` eta で値が変わった行
  (`GpScratch::r_seeds`)」に。`R` eta が 1,000 個を超えると、全 `R` eta の行を見るだけでランダムアクセスが数千回あった。
  `a_tilde` の記録も同じ一覧を使う。
- **部分 `tau`** (`m >= PARTIAL_TAU_MIN_M` = 10,000 の問題のみ): DSE 重みの更新 (`update_after_pivot_rows`) が読む
  `tau` は入る列の結果 `alpha` の非ゼロ行だけなので、融合 FTRAN で `alpha` が超疎に解けたら、`tau` はその行だけ求める
  (`u_solve_partial`)。必要なスロットの依存閉包を `row_owners` (`U` の行 → その行に要素を持つ eta) でたどり、
  `u_seq` 位置の降順に、各スロットへの寄与を `row_owners` から位置の降順に集めて加える。全体の `U` 段が同じスロットに
  加える演算と同じ値・同じ順序なので、求めた行の値はビット一致 (単体テスト `tracked_iteration_matches_untracked_reference`)。
  ただし CLOCK tick は集めた寄与の数で数えるので再分解の時期が変わりうる (そのため m でゲート)。フリップ結果の併合が
  ある反復や、行一覧での DSE 更新にならない反復では使わない (後者は全体の `tau` を求め直す)。
  `ENOMOTO_T_PARTIAL_TAU_MIN_M=0` で無効。
- storm k=200: FTRAN 92 → 77 µs/反復 (ヒープ化・`r_seeds`) → 17 µs/反復 (部分 `tau`)。総時間 16.8 → 15.1 → 8.5 s。
  k=50: 1.25 → 1.10 → 0.87 s。反復数・目的関数値は不変。

### 追加策 R (報告外): 疎なベクトルへの `R` eta 適用 (src/simplex/lu.rs `FtLu::apply_r_sparse`)

- 策10 で再分解間隔を広げると `R` eta (FT 更新ごとに 1 つ) が数千個たまり、融合 FTRAN は毎回それを全部なめて
  2 本のベクトルとの内積を取っていた (本体で 1 反復数十 µs)。入る列も `tau` の右辺も `L` 段の到達集合は数十個で、
  内積が 0 でない eta はごく一部。
- `R` eta の列方向索引 (位置 → その位置に要素を持つ eta の連結リスト、`r_head`/`r_next`/`r_owner`) を FT 更新の
  採用時に作り、非ゼロになりうる位置 (`L` 段の到達集合) に要素を持つ eta だけを作成順の最小ヒープで処理する。
  eta `k` が `x[p_k]` を変えたら、`p_k` に要素を持つ `k` より新しい eta を加える。選ばれない eta の内積は `±0` の和で
  `x` を変えないので、値はビット一致。CLOCK tick は全 eta の非ゼロ数の和を一括で加える (従来と同じ値)。
  選んだ eta が半数を超えたら残りは全部順に当てる。両ベクトルの `L` 段が Gilbert-Peierls で、`R` eta が
  `R_SPARSE_MIN_ETAS` (256) 個以上あるときだけ使う (少ないうちは全部順に当てる方が速い。常時使うと Netlib sctap1 で +5%)。
- storm k=200: FTRAN 17 → 11 µs/反復、総時間 8.5 → 7.2 s。Netlib 93 問はビット一致。

### BFRT 合成フリップ列の疎 FTRAN にも超疎 `U` 段・疎な `R` 段 (src/simplex/lu.rs `FtLu::solve_sparse_into`)

- BFRT のフリップ列 (`combined_base`/`combined_slope`) の疎 FTRAN は `U` 段を全 eta 走査し、出力を全体置換して
  スクラッチを全体 `fill` していた (1 回 `O(m)` × 3)。本体ではフリップのある反復は 1% 強だが 1 回 1 ms 近く、
  BFRT 段が平均 9.7 µs/反復あった。入る列と同じく、結果密度の移動平均 (`density_bfrt`) が
  `FTRAN_U_HYPER_DENSITY` 未満なら超疎 `U` 段 (`gp.u_hyper`) と疎な `R` 段 (追加策 R) を使う。値・tick はビット一致
  (単体テストで確認)。storm k=200 で BFRT 段 0.7 µs/反復。

### 小さな問題のコード配置を元に戻す (`SPARSE_PATH_MIN_M`)

- 最終判定ベンチで、極小問題 (sc50a/sc50b/kb2/adlittle/blend) が一貫して 5〜7% 遅くなっていた (sc50a +11%、
  sc50b +11.7%)。命令数はほぼ同じ (+0.5〜0.8%) で、callgrind のキャッシュシミュレーションでは I1 ミスが主ループ・
  BTRAN・FT 更新・融合 FTRAN で 1.5〜2 倍 (新しい疎経路のコードがホット関数に入ってコードが肥大・配置が変わった)。
  経路を env で切っても差は縮まらなかった (実行しない分岐でも配置で効く)。
- 新しい疎経路 (超疎 BTRAN、融合 FTRAN の出力記録、疎入力の FT 更新、疎な `R` 段、部分 `tau`、BFRT 列の超疎 FTRAN、
  chuzr の遅延ヒープ、死んだ `U` eta ヘッダ) をすべて元の関数から分離した:
  - `lu.rs`: 元の関数 (`solve_*_pair/triple_capture`、`pair/triple_r_u_permute`、DFS 版 `u_solve_hyper`、
    `solve_sparse_into(_capture)`、`solve_transpose_unit_work`、`commit_update`、`l_solve_steps_into`、`EtaFile::iter/remove`)
    は元のコードに戻し、新経路は `*_tracked` / `*_sparse` / `*_hyper` / `u_solve_hyper_heap` / `commit_update_tracked` の
    別関数 (`#[inline(never)]`) にした。
  - 死んだ `U` eta ヘッダ (策4) はキー (スロット) を残したままピボット 1・要素なしにする形 (`EtaFile::kill`) に変えた。
    `U` 段の走査はそのまま通しても値・tick が変わらないので元のループのままでよく、`U^T` 掃引だけ死んだヘッダがあるとき
    (`n_dead > 0`) に別関数 (`u_transpose_sweep(_track)_live`、`slot_pos[スロット] != 位置` で判定) に回す。
    `lazy_remove` は `m >= SPARSE_PATH_MIN_M` の `FtLu` だけ。
  - 疎な `R` 段は、全 `R` eta が `commit_update_tracked` で列方向索引に載ったときだけ使う (`r_indexed`)。
  - 主ループ `solve_slope_intercept_dual_with` は `solve_slope_intercept_dual_impl::<BIG>` の 2 つの実体に分け、
    `m < SPARSE_PATH_MIN_M` (300) なら新経路のコードを含まない `BIG = false` の実体を使う。
- 閾値 300 は presolve 後 m での計測から (ship04l 313 は新経路で -9%、czprob 463 / ganges 490 は -15%、
  sctap1 269 / fffff800 279 は新経路だと +3〜5%)。
- 結果: 400 回求解の最小時間でベース比 sc50a -1.7%、sc50b +1.7%、kb2 -0.4%、adlittle +0.5%、blend +0.4%、
  afiro +2.2%、sc105 +0.3%。adlittle ×20 の I1 ミスは全体で 4.58M → 4.62M (+1%)、主ループ 206K → 228K
  (分離前は 301K)。Netlib 93 問はビット一致のまま、storm k=200 は 5.5 → 4.9〜5.3 s。

### 効果

- 策1〜6・8 (すべてビット同一) の時点: Netlib 93 問は全問でステータス・目的関数値 (ビット)・反復数がベースと一致。
  storm 縮小版 k=50 (m=18,936): 6.3 s → 2.3 s、k=200 (m=75,636): 132 s → 43 s (反復数 95,510 で不変)。
- 全体 (策1〜10・12・13、BFRT 列の疎 FTRAN):
  - Netlib 93 問: ステータス・目的関数値 (ビット)・反復数とも全問ベースと一致 (大きな問題向けの経路変更は
    すべて `m >= 10,000` でゲート)。`debug_assertions` 付きビルドでも全問通過。`scripts/ab_bench.py --rounds 3`:
    幾何平均 -1.9%、shifted (100 ms) -0.3%、10% 超の退行なし (1 ms 未満の問題の ±数% は計測のばらつき)。
  - storm 縮小版: k=50 6.3 → 0.80 s、k=200 132 → 5.5 s (HiGHS 5.25 s)。反復数・目的関数値は不変
    (k=50 の目的関数値は最終桁が 1 ulp 変わる)。
  - stormG2_1000 本体 (m=378,036): ベース 3,600 s 枠で打ち切り (外挿 ~4,200 s) → 83.4 s (presolve 込み、
    477,103 反復、目的関数値 15802591.120880328、HiGHS 1.15.1 は同じ機械で 61.7 s / 522,245 反復 / 15802591.12088125)。
    1 反復 8.8 ms → 約 165 µs。残りの内訳 (PROF_PHASES_EXT): FTRAN 約 48% (DSE `tau` の `L` 段の
    Gilbert-Peierls、部分 `tau`、`R` 段)、再分解約 22%、BTRAN 約 5%。
- 取り下げ・未実装: 策11 は策2 の `L^T` 段のヒープ化に含めた。策14 (並列化) は策7 のヒープ化で chuzr が
  1 反復数 µs になり不要。策15 (presolve) は本体で 5 s 程度 (総時間の 6%) で未着手。策13 (報告の番号、`d` の
  ドリフト検査) は策9 の間隔拡大で相対的に小さくなったので据え置き。

## pds-100 / s250r10 / square41 / ex10 対応 (2026-09-25)

分析 `analysis/pds100_s250r10_20260925_123500.md` (以下「報告 P」) の §4 と `analysis/square41_ex10_20260925_122411.md`
(以下「報告 S」) の §6 の改善策を実装した記録。策番号はそれぞれの報告のもの。4 問とも HEAD では 600 s 打ち切り
(実行不能行数のプラトー検出の誤発火で Bland 規則に落ちて収束しない)。

### 報告 P 策1 / 報告 S 策1(a): 実行不能行数プラトー検出の上限を実際の反復予算に連動 (src/simplex/slope_intercept_dual.rs)

- 上限 `min(4·stall_limit, MAX_ITERS_FLOOR / 4)` は反復予算が 20,000 固定だった頃の名残で、m ≥ 250 の全問題で
  5,000 反復固定だった。双対単体法 (BFRT 付き) では主実行不能行の個数は単調でなく、大きな問題では最小値を数千反復
  更新しないのが普通なので、pds-100 (反復 ~13,000) と s250r10 (~7,000) で誤発火して Bland 規則に入り、1 反復が
  3〜8 倍遅くなったうえ収束しなくなっていた。
- 上限の頭打ちを実際の予算 `max_iters_for(m, n_total) / 4` にした (m + n ≤ 1,000 なら予算は `MAX_ITERS_FLOOR`
  なので値は従来どおり 5,000)。pilot4/greenbea 型の停滞 (本来の対象) では予算の 1/4 以内で発火する性質は保つ。
- 策2 (指標を双対目的の改善に変える) は見送り: Netlib 93 問は現状 1 問も Bland に入らず、策1 だけで両問題とも
  誤発火しなくなる (pds-100 の上限は 1.75M、s250r10 は 139,600 反復 = `4·stall_limit`)。
- `ENOMOTO_T_PLATEAU_BUDGET_FLOOR=1` で従来の上限 (A/B 用)。
- 結果: Netlib 93 問はステータス・目的関数値 (ビット)・`DEBUG_EXT` の反復数行とも全問一致。pds-100: 打ち切り →
  206 s (174,880 反復、10928229968.0)、s250r10: 打ち切り → 141 s (117,384 反復、-0.17267704190548122)。
  いずれも別の重い計測と同時実行 (負荷 3〜4) での時間。
- square41 (m = 1,754) は上限 `4·stall_limit = 35,080` がそのまま効き、ex10 (m = 63K) は 126 万反復。どちらも
  誤発火しなくなる (square41 は既定経路で 20,906 反復、ex10 は 22,207 反復で最適)。

### 報告 P 策2 / 報告 S 策1(b): プラトー検出で双対目的関数の進展も進展として数える

- 実行不能行数は最適解の手前まで増減しうる (ex10 は開始点の 204 行が最小値のまま、square41 は 300〜380 行で
  2 万反復振動) ので、策1 の上限だけだと反復数の多い問題でいずれ誤発火しうる (square41 は上限 35,080 に対し
  既定経路の反復数が 2〜3 万)。プラトー計数を最後にリセットしてからの `|contribution_base|` の累積が、求解開始から
  の累積 (目的関数の尺度) の `PLATEAU_OBJ_REL` (1e-6) 倍を超えたら (傾き成分の寄与は常に) 進展ありとしてリセットする。
  寄与が微小なまま行集合も動かない本物の停滞 (pilot4/greenbea 型) だけを捕まえる。
- Netlib 93 問は現状 Bland に入らない (計数をリセットする条件が増えるだけ) のでビット一致。
  `ENOMOTO_T_PLATEAU_OBJ_REL=0` で無効。
- 報告 S 策1(c) (Bland から抜ける条件) は見送り (Bland に入らなくなったため)。

### 報告 S 策2: 密な基底の FT 更新の fill 上限を LU の大きさに比例させる (src/simplex/slope_intercept_dual.rs, lu.rs)

- square41 (1,754 × 23,828、列あたり 182 非零) は基底の LU が 16.5 万要素 (≈ 94·m) で、FT 更新 1 回の eta が数千要素
  になり、fill 上限 `FT_BUMP_LIMIT_FACTOR·m = 64·m` (11.2 万) で 20 反復に 1 回再分解していた (1 回 179 ms)。
- 分解の格納要素数 `nnz(LU)` (対角込み、`FtLu::lu_nnz`、再利用分解でもその分解自体の値) が `64·m` 以上なら、
  上限を `FT_BUMP_LU_RATIO · nnz(LU)` (3 倍) にする。当初の案 `max(64m, 3·nnz(LU))` は pilot87 (LU ≈ 31·m) と
  maros-r7 で bump 起因の再分解時期が変わって経路が変わったので、「LU 自体が従来の上限より大きい」ときだけに絞った
  (Netlib の LU は最大でも約 35·m)。
- Netlib 93 問はビット一致。square41: 再分解 1,584 → 49 回、`ENOMOTO_T_FT_BUMP_LU_RATIO=0` で無効。

### 報告 S 策3: PRICE の密結果モード (src/simplex/slope_intercept_dual.rs `price_row_dense`)

- square41 は `rho` が m の 30〜80% 非零で、行方向 PRICE が 1 反復 380 万要素 (PRICE だけで 1 反復の 80%)。各要素で
  `touched[j]` の初到達判定 (分岐) と `touched_cols` への積み込みをしていた。
- 前反復の PRICE 要素数が `PRICE_DENSE_RESULT_RATIO · n_total` (1.0) を超えたら、判定なしで `a_p` に加算だけ行い、
  加算の結果がちょうど 0 になった列には `-0.0` を置いて「触れた」印を残す (`-0.0 + x` と `+0.0 + x` は同じ値)。
  PRICE の後に `a_p` を 1 回順に走査し、ビットが `+0.0` でない列を列番号の昇順で `touched_cols` にする。
  触れた列の集合と `a_p` の値は同じで、一覧の順序は後段 (chuzc1 の候補は `(ratio, j)` の全順序で並べる、`d` 更新は
  列ごとに独立) に影響しない。`-0.0` を読むのは chuzc1 (`|alpha_j| <= TOL` で落ちる) と `d` 更新 (`+ 0.0` で `+0.0` に
  戻してから使う) だけなのでビット一致。`BIG` のみ、`ENOMOTO_T_PRICE_DENSE_RESULT=0` で無効。
- Netlib 93 問はビット一致 (scsd8 など `rho` が密な問題もこのモードに入る)。square41: PRICE 8.76 → 6.65 ms/反復、
  230 → 185 s。残りはメモリ帯域 (1 反復 46 MB の読み出し) と反復数 (HiGHS 10,227 に対し 20,906)。

### 報告 P 策8・策7: chuzc1 の候補全体のヒープ化をやめ、上位 `K` 個を選んでから歩進 (src/simplex/slope_intercept_dual.rs)

- s250r10 は 1 反復の候補が平均 7,500 個で、BFRT の歩進は数個〜十数個で止まるのに全候補を `BinaryHeap::from` で
  ヒープ化していた (chuzc1 の 3 割)。1 パスで `(ratio, j)` 順の小さい方から `CHUZC1_TOPK` (128) 個を上限付きの
  最大ヒープに集めて並べ、先に歩進する。止まらなければ、直前の組の最大より大きい候補から次の組 (個数は 4 倍ずつ) を
  同じように選んで続ける。取り出す順序は全体ヒープと同じなのでビット一致 (策8)。
  当初は止まらなければ残り全部をヒープにしていたが、s250r10 の序盤 (フリップ 11 回/反復) では 32 個で止まらない
  反復が多く、残り (停止候補で刈り込んでいない数千個) の heapify と写しが callgrind で命令数の 17% を占めていた。
  組を 4 倍ずつ広げる方式に変えて 824 → 652 µs/反復 (K = 32)。K = 16 / 32 / 64 / 128 / 256 / 512 は
  661〜694 / 652〜668 / 633 / 605〜633 / 612 / 636 µs/反復で 128 にした。
  停止候補で刈り込んだ後の候補が `CHUZC1_TOPK_MIN_CANDS` (1,024) 未満なら従来の全体ヒープを使う (Netlib czprob で
  K = 128 の選択が全体ヒープより 5% 遅かったため)。
- さらに、この経路では停止候補 (幅が無限の候補の最小) による刈り込みと `candidates` への写しを省き、
  `cand_scratch[..k]` をそのまま候補列にする案 (策7 の一部) も入れたが、Netlib の A/B で scsd8 +17%、gfrd-pnc +19%、
  pilot.we +15%、perold +10%、25fv47 +8% (単独実行の最小時間、ビット一致) と退行した。片側行のスラック (幅無限) が多い
  問題では刈り込みで候補が桁違いに減るのに、刈り込まないと数千候補を毎回選択にかけるため。「幅無限の列が全列の 20%
  未満」で判定する案も pilot.we (+15%) と 25fv47 で外れた。最終的に (1) 列数の多い問題 (`n_total >= PREFETCH_MIN_COLS`、
  `width_inf` がキャッシュに乗らない) に限り、(2) 上位候補の選択を使う反復の `CHUZC1_FAST_PROBE` (64) 回に 1 回は刈り込みを
  行って残った割合を測り、半分より多く残ったら次の測定まで刈り込みを省く、とした (`ENOMOTO_T_CHUZC1_FAST=0` で常に刈り込む)。
  s250r10 の最初の 2 万反復: 刈り込みあり 697 µs/反復、省略 617 µs/反復。
- `BIG` かつ候補数が `K` を超える反復のみ。`ENOMOTO_T_CHUZC1_TOPK=0` で従来の全体ヒープ。
- s250r10 の最初の 2 万反復 (`ENOMOTO_T_PROF_MAX_ITERS` を足した計測用ビルド、単独実行): 1 反復 1,033〜1,143 →
  922〜926 µs (K = 32、残り全部をヒープにする版。chuzc1 441〜488 → 363〜367 µs、うちヒープ 130〜137 → 53 µs)、
  組を広げる版と下のプリフェッチを合わせて 605〜633 µs。

### 報告 P 策9 (touched 配列の廃止): 試して取り下げ

- `a_p[j]` のビットが `+0.0` かで初到達を判定する案 (打ち消しで 0 になった列は `-0.0`) は、`d` 更新の `touched[j] = false`
  が消えて −30 µs だが、PRICE の分岐が `a_p` の読み (キャッシュミス) に依存して解決が遅れ +27 µs で差し引きゼロ。
  1 列 1 ビットのビット集合 (s250r10 で 34 KB) も PRICE +18 µs / `d` 更新 −21 µs で同程度。どちらも取り下げ、
  `touched` のまま (密結果モードの `-0.0` の扱いだけ残した)。

### 列数の多い問題でのソフトウェアプリフェッチ (報告 P 策7 の代わり)

- 報告 P 策7 (列ごとの配列を構造体にまとめる) は `d`・`nb_status` を使う箇所が多く大改造になるので、代わりに
  `n_total >= PREFETCH_MIN_COLS` (10 万) の問題で、PRICE (`price_row_prefetch`)・chuzc1 の候補フィルタ
  (`chuzc1_filter_prefetch`)・`d` 更新 (`dual_update_prefetch`) の列添字ランダムアクセスを `PREFETCH_DIST` (16) 要素先から
  `_mm_prefetch` で先読みする。値は変わらない。小さな問題の主ループのコードを増やさないよう `#[inline(never)]` の
  別関数にした。`ENOMOTO_T_PREFETCH_MIN_COLS=0` で無効、`ENOMOTO_T_PREFETCH_DIST` で距離 (8/16/32 で差なし)。
- s250r10 の最初の 2 万反復: 847〜859 → 823〜825 µs/反復 (PRICE 233 → 209、chuzc1 324〜329 → 314〜317 µs)。

### 報告 P 策10 (`d` ドリフト検査の間引き): 試して取り下げ

- `nnz(A) >= 25 万` で `d` のドリフト検査の周期を `nnz(A)/25 万` 倍にする案は、検査の BTRAN が合成クロックに tick を
  加えるため再分解時期が変わって経路が変わり (s250r10: 117,385 → 113,149 反復、再分解 249 → 241 回)、2 万反復の
  計測でも未計時分が 1 反復 10 µs 減るだけだったので取り下げた。

### 報告 S 策7: `alpha` が密な反復の後は chuzr の遅延ヒープを作り直さず全走査 (src/simplex/slope_intercept_dual.rs)

- ex10 (m = 63K、入る列の FTRAN 結果の 80% が非ゼロ) では `x_B` 更新が毎反復一覧なし (全行走査) になり、遅延ヒープ
  (策7、`m >= 10,000`) が毎反復無効になってプール 2 万行の `BinaryHeap::from` を払っていた (chuzr 0.66 ms/反復)。
  前反復の `x_B` 更新が一覧なしなら、この反復はヒープを作らずプールの全走査 (比較 1 回/行) で選ぶ。次に一覧のある
  反復が来たらヒープを作り直す。`cmp_lex` の許容誤差の非推移性のぶん選ぶ行がヒープと違いうる (経路が変わる) が、
  遅延ヒープ自体が `m >= 10,000` 限定なので Netlib は不変。pds-100 / stormG2_1000 は一覧のない反復がほぼ無く経路不変
  (pds-100 は反復数 174,881 のまま)。`ENOMOTO_T_CHUZR_DENSE_SCAN=0` で無効。

### 報告 S 策11: 求解結果が密な問題では合成クロックの `sqrt(m)` 倍を掛けない

- 策10 (stormG2 対応) の `sqrt(m / 2000)` 倍は「求解の `O(m)` パスを消したので求解の手間は m によらない」ことが前提で、
  ex10 のように入る列の FTRAN 結果が密な問題では求解の手間も m に比例する。入る列の結果の非ゼロ率の移動平均が
  `SYNTH_CLOCK_DENSE_FRACTION` (0.3) 以上なら倍率を掛けない (ex10 約 0.8〜0.9、pds-100 約 0.09)。`m >= 10,000` 限定なので
  Netlib 不変。`ENOMOTO_T_SYNTH_CLOCK_DENSE_FRACTION=0` で無効。
- ex10 (策7 と合わせて): 141.6 s / 23,651 反復 → 116.3 s / 22,207 反復 (再分解 36 → 72 回、chuzr 658 → 398 µs、
  BTRAN 824 → 531 µs、FTRAN 2,018 → 1,704 µs/反復)。

### 報告 P 策5(b): 求解結果が中程度に密な問題では合成クロックの倍率を下げる

- pds-100 (m = 87K) は策10 の倍率 `16·sqrt(m/2000) = 106` で 2,270 反復ごとに再分解していたが、FT 更新が積もるにつれて
  `R` 段 (平均 1,181 eta) と `tau` の密な反復 (FTRAN の全走査フォールバック) が重くなり、間隔が長すぎた。
  最初の 6 万反復: 基準行数 2,000 / 8,000 で 454 / 269 µs/反復 (FTRAN 192 → 92 µs)。完走: 基準行数 2,000 / 8,000 / 32,000
  (係数 106 / 53 / 26) で 179〜206 / 136 / 150 s (反復 174,881 / 169,272 / 178,021)。
- stormG2_1000 は逆に長い間隔が良い (基準行数 5,000 で 92 s、2,000 で 84 s) ので、両者を DSE `tau` の FTRAN 結果の非ゼロ率
  (移動平均) で分ける: stormG2_1000 は最初の 10 万反復で平均 6 非零 / 378K 行 (2e-5)、pds-100 は 1,100 / 87K 行 (1.3%)、
  ex10 は 60〜90%。非ゼロ率が `SYNTH_CLOCK_MID_TAU_FRACTION` (0.2%) 以上なら基準行数を `SYNTH_CLOCK_MID_REF_MULT` (4) 倍に
  する (`SynthDensity::Mid`)。策11 の密 (`Dense`) と合わせて 3 段階。`m >= 10,000` 限定なので Netlib 不変。
  `ENOMOTO_T_SYNTH_CLOCK_MID_TAU_FRACTION=0` で無効。

### 報告 P 策13 の一部: 合成フリップ列の FTRAN 結果の非ゼロ位置を記録 (src/simplex/lu.rs `solve_sparse_into_hyper_tracked`)

- callgrind (pds-100 の最初の 15,000 反復) で命令数の 36% が `memset`、34% が `FtLu::permute_list` の `out.fill(0.0)` だった。
  BFRT の合成フリップ列の FTRAN (pds-100 は 1.7 フリップ/反復でほぼ毎反復) が超疎 `U` 段で解けても、出力
  (`combined_alpha_base`/`_slope`、長さ m = 87K) を毎回全体 0 埋めしていた。さらにフリップのある反復の `x_B` 更新の
  行一覧は `alpha_full`・フリップ結果 2 本を `compact_rows` で全行走査して作っていた (主ループ本体の命令数の大半、
  PROF_PHASES の未計時 17% の正体)。
- 出力に `NzTrack` を付け (`cab_track`/`cas_track`)、超疎に解けたら前回の位置だけ 0 に戻して一覧の位置を書く。記録の外で
  全体を書く経路 (密な FTRAN、入る列の融合 FTRAN への相乗り、段階 A) では無効化する。`x_B` 更新の行一覧は、入る列と
  フリップ結果の記録がすべて有効なら、その和集合の非ゼロ行を昇順に並べて作る (`compact_rows` と同じ行・順序)。
  値・行の順序ともビット一致。`BIG` のみ。
- pds-100 の最初の 6 万反復: 258〜263 → 212〜215 µs/反復 (BFRT 19 → 10 µs、未計時 17% → 6%)。
- 小さな問題では `fill` も `compact_rows` も安く一覧の和集合の並べ替えのほうが高いので、`m >= FLIP_TRACK_MIN_M` (10,000)
  に限る (`ENOMOTO_T_FLIP_TRACK_MIN_M=0` で無効)。callgrind (pds-100 の最初の 15,000 反復) の命令数は 14.3 G → 4.0 G。

### 報告 S 策6 (一部): 実行不能行集合の位置配列を `u32` に (src/simplex.rs `InfeasibleRows`)

- ex10 は `x_B` 更新で 1 反復 3〜5 万行を走査し、行ごとに `InfeasibleRows::pos` (`Option<usize>`、16 バイト) を読む。
  `u32` (集合外は `u32::MAX`) にして 1 行あたりの読み出しを 12 バイト減らした。値・集合の順序は同じ (ビット一致)。
- ex10 の最初の 6,000 反復: `x_B` 更新 800〜813 → 777〜787 µs/反復 (全体 −1.5%)。
- 策6 の残り (傾き 0 専用の行ループ、密な `alpha` での分岐削減) は、`x_b_slope` が全 0 であることを安く知る手段が無いのと、
  `alpha_i = 0` の行も更新すると `x_B` の符号付きゼロが変わりうる (ビット一致でなくなる) ので見送り。

### 報告 S 策5 (FTRAN の出力置換): 試して取り下げ

- `permute_out` を「全スロットの分岐なし置換 + シングルトンのスロットだけ除算」の 2 パスにする案 (ビット一致) は、
  ex10 ではシングルトンが多く 2 パス目がランダムアクセスの全走査に近くなり、最初の 6,000 反復で FTRAN 910〜945 →
  1,429〜1,431 µs/反復と大きく悪化したので取り下げた。除算を逆数の乗算にする案はビット一致でないので未実施。

### 効果 (pds-100 / s250r10 / square41 / ex10 対応の全体)

- Netlib 93 問: ステータス・目的関数値 (ビット)・`DEBUG_EXT` の反復数行とも全問ベースと一致 (大きな問題向けの経路変更は
  `m >= 10,000`・`n_total >= 10 万`・`nnz(LU) >= 64·m` などでゲート)。`cargo test --release --lib` 248 件通過。
  `scripts/ab_bench.py --rounds 3`: 合計 −2.0%、幾何平均 −0.7%、shifted (100 ms) 幾何平均 −0.2%、10% 超の退行なし
  (途中の A/B で出た scsd8・pilot.we・25fv47・czprob の退行は策7 の測定付き切り替えと策8 の候補数ゲートで解消)。
- Mittelmann 5 問 (600 s 打ち切り、2 本並走。同じ機械の負荷で ±15〜50% 揺れる):

| 問題 | HEAD | 本対応後 | HiGHS (依頼時の値) |
|---|---:|---:|---:|
| stormG2_1000 | 84.2 s (同時走行) | 80.8 s (経路不変 477,103 反復) | 64.0 s |
| square41 | 打ち切り | 150.7 s (17,927 反復) | 95.2 s |
| pds-100 | 打ち切り | 137.9 s (168,538 反復) | 75.9 s |
| ex10 | 打ち切り | 129.2 s (24,843 反復) | 90.4 s |
| s250r10 | 打ち切り | 90.8 s (117,384 反復) | 108.3 s |

- 98 問の shifted (100 ms、打ち切りは 600 s) 幾何平均: −6.4%。

## cont1 対応: 主単体法引き継ぎが実行不能解を optimal として返す問題 (2026-09-26)

分析 `analysis/cont1_20260926_001402.md` (以下「報告 C」) の §5 策1〜策3 を実装した記録。HEAD の cont1 は "optimal"
を返すが、元問題の 12 行を最大 6.6e-3 違反する実行不能解で、目的関数値 0.008782471582949961 は HiGHS
(0.00878248600370569) より 1.4e-8 小さかった。原因は仕上げ (`polish_with_true_bounds`) の主単体法への引き継ぎ
(`run_phase2_incremental`) が、比率テストの行き過ぎで上下限を外れた値のまま非基底にした列を、そのまま最終解として
返していたこと (最終基底自体は最適基底)。

### 報告 C 策1・策2: 引き継ぎ後に非基底を境界へ戻して `x_B` を作り直し、双対ループで確かめてから返す (src/simplex/slope_intercept_dual.rs)

- 主単体法が `Optimal` を返したら、`t.x` をそのまま返すのをやめ、基底状態を仕上げのループへ書き戻して、非基底を
  `nb_status` の境界値に置いた右辺 (`compute_rhs_plain`) から `x_B` を解き直し、仕上げの双対ループの先頭へ戻る。
  `x_B` が `PRIMAL_FEAS_TOL` (相対) で実行可能なら、先頭の「実行不能行なし」の分岐が真の費用で双対実行可能性を
  確かめて返す (Netlib の引き継ぎ 13 問と pds-100・s250r10 はすべてこちら)。実行不能なら、基底は真の費用で
  双対実行可能なので、新しい LU で `x_B` と真の被約費用 `d` を作り直して双対単体法で直す (cont1 はこちらで 2〜16 行、
  数〜12 反復)。
- 引き継ぎは `HANDOFF_MAX_ROUNDS` (3) 回まで。それを超えてまだ真の費用で双対実行不能なら、実行不能・非最適な解を
  optimal と報告しないよう `NotSolved` (`None`) にする。`ENOMOTO_HANDOFF_RAW_RETURN=1` で旧動作 (A/B 用)。
- 最初の版は戻るたびに再分解と `d` の作り直しをしていて、引き継ぎ 13 問が +2〜5% (1 回の再分解・BTRAN・`O(nnz)` の分)
  だったので、主単体法の LU で `x_B` を解いて実行可能ならそれだけで戻す形にした。

### 報告 C 策3: 主単体法引き継ぎの比率テスト (src/simplex.rs `run_phase2_incremental`)

- パス 2 の窓 `exact <= alpha1 + PRIMAL_HARRIS_TOL` はステップ長の絶対値なので、窓の中の他の行の行き過ぎが
  `harris·|alpha_i|` になり、`B^-1` が密で `|alpha|` が 100 級の cont1 では 1e-5〜1e-3 の違反を作っていた。EXPAND の
  緩め幅 `delta` がすでに変数空間の許容幅なので、窓なし (`exact <= alpha1`) にした。
- 出る変数が `delta` を超えて上下限を外れたまま非基底になる場合 (すでに外れていた基底変数が出る、最小ステップ
  `EXPAND_TAU/|pivot|` が大きい) は境界に置き直し、次の反復の頭で `x_B` を作り直す。`delta` 以内の外れは従来どおり
  `expand_reset_nonbasics` に任せる。`ENOMOTO_HANDOFF_RATIO_OLD=1` で旧版。
- 報告の案の「すでに外れた基底変数は戻る向きだけでブロックする」(`run_phase` 第 1 段階の規則) も試したが、cont1 の
  引き継ぎが 2,213 → 4,123 反復 (53 → 102 s) に増えたので採らなかった。cont1 の引き継ぎ (同じ双対段の終点から):

| 版 | 引き継ぎ反復 | 引き継ぎ時間 | 戻った後の実行不能行 |
|---|---:|---:|---:|
| 策1・策2 のみ (比率テストは旧版) | 2,213 | 53.0 s | 0 |
| 窓なし + 戻る向きの規則 + 出る変数を境界へ | 4,123 | 101.7 s | 16 |
| 旧窓 + 戻る向きの規則 + 出る変数を境界へ | 2,132 | 50.4 s | 2 |
| **窓なし + 出る変数を境界へ (採用)** | **1,819** | **45.1 s** | 0 |

- 策4 (`ENOMOTO_HANDOFF_FLIP` の既定化)・策5 (摂動量) は経路を変えるので後の A/B 枠で扱う。

### 効果

- cont1: optimal、0.008782486003705103 (HiGHS 0.00878248600370569 と相対 7e-14)、元問題の最大行違反 7.1e-13
  (HEAD は 6.6e-3)。518.7 s (HEAD 546〜553 s。引き継ぎ 55 s → 45 s)。
- Netlib 93 問: ステータス全一致、目的関数値の相対差は最大 9.7e-14 (greenbea)。引き継ぎ経路に入る 13 問はすべて
  「戻った後の実行不能行 0」。`scripts/ab_bench.py --rounds 3`: 合計 −0.1%、幾何平均 +0.1%、10% 超の退行なし
  (最大 fit2p +5.4%。引き継ぎ 13 問は −4.4〜+3.0%)。`cargo test --release --lib` 248 件通過。
- Mittelmann 5 問 (2 本並走): 目的関数値は HEAD と同じ (s250r10 のみ相対 3e-15 の差。pds-100・s250r10 は引き継ぎ経路に
  入り、戻った後の実行不能行 0)。stormG2_1000 73.2 s、square41 142.1 s、pds-100 128.0 s、ex10 114.5 s、s250r10 80.9 s。

## irish-electricity 対応: 大きな問題で前処理を不動点まで回す (2026-09-26)

分析 `analysis/nug08_irish_20260926_013500.md` (以下「報告 N」) と段階 2 の判定 (`analysis/round3_stage_eval_20260926.md`) を受けて、
irish-electricity (104,259 行 × 61,728 列、HiGHS 156 s / 86,602 反復) を完走させるために、(A) 単体法側で「ほぼ冗長な行」を
選ばない・飛ばす策と、(B) 前処理側でほぼ冗長な不等式を除く策を試した。計測は 4 CPU の機械で、断りのない時間は 1 本ずつの実行。

### 原因: 前処理が不動点に達しないまま打ち切られていた (src/presolve.rs `run_extended`)

- 決め手になった実験: 自前の前処理の出力 (単体法に渡す標準形) を MPS に書き出して読み直し、もう一度自前の前処理にかけると
  4.8 万反復・120 s で最適解に達した (1 回目の前処理の出力をそのまま解くと 10 万反復を超えて特異基底で失敗する)。
  HiGHS の presolve 済みモデルを自前で解いても 4.6 万反復・116 s。2 回目の前処理で Ruiz の再スケーリングを止めても
  (縮約だけ) 150 s で解け、縮約を止めて再スケーリングだけにすると解けないので、効いているのは 2 回目の縮約
  (69,082 → 67,502 行)。
- 外側ラウンドごとの縮約を数えると、1 ラウンドあたり双対固定 34 列・多変数の不等式行 78〜82 行ずつの縮約が
  20 ラウンド (上限 `PRESOLVE_ROUNDS`) の最後まで続いて打ち切られていた (2 回目の前処理でも同じ速さで続く)。
  上限を 400 にすると 44 ラウンドで不動点 (67,474 行、前処理 1.6 s → 2.9 s)。連鎖を運んでいるのは上下限伝播で、
  1 ラウンドの伝播パス数 `PROPAGATION_PASSES` (2) では時間方向に連なるランプ制約を上下限が 2 段しか進まない
  (双対固定と冗長行の除去だけをラウンド内で連鎖させる版も作ったが、連鎖は 1 段も進まなかった)。伝播パスを 20 にすると
  7 ラウンドで同じ不動点 (67,470 行) に達し、前処理自体も 1.6 s → 0.9 s に縮む。
- 残っていた冗長な行は双対単体法の基底を極端に悪条件にしていた: 特異化の直前には DSE 重み `sqrt(w_r) = |B^-T e_r|` が
  1e7〜1e12 の行が普通になり、`|alpha|` が 1e-9〜1e-4 (相対 1e-16〜1e-12) の候補しかない行を選んで特異になる
  (報告 N の「tiny_r」「候補が |alpha| 1e-9〜6e-6 の 1 列だけ」はこの結果)。HiGHS に自前の前処理の出力を presolve なしで
  渡しても目的関数値が -1e11 まで崩れ、HiGHS の presolve (追加で 1,635 行) を通すと 4.3 万反復で解ける。

### 採用: 大きな問題の前処理設定 (src/presolve.rs、src/params.rs `PRESOLVE_EXTRA_ROUNDS_LARGE`・`PROPAGATION_PASSES_LARGE`・`LARGE_PRESOLVE_MIN_ROWS`・`INEQ_SINGLETON_LARGE`)

- 等式行 + 多変数の不等式行が `LARGE_PRESOLVE_MIN_ROWS` (1 万) 以上の問題では、
  - 外側ラウンドを上限 (`PRESOLVE_ROUNDS`、20) まで回しても不動点に達せず、しかも最後のラウンドで行・列の縮約
    (A の行数・G の多変数行数・固定列数・消去ログ長のいずれか) が進んでいたら、上下限伝播のパス数を
    `PROPAGATION_PASSES_LARGE` (20) に上げて `PRESOLVE_EXTRA_ROUNDS_LARGE` (20) ラウンドまで延長する。
  - 不等式行の列シングルトン (`ineqsingleton`) を既定で有効にする (`ENOMOTO_INEQ_SINGLETON` を設定すればそちらが優先)。
- 最初は全ラウンドの伝播を 20 パスにしたが、fome13 (18 ラウンドで収束) の経路が変わって 15.9 → 18.6〜19.4 s (+17%)、
  延長を「上限到達」だけで判定すると neos (20 ラウンドとも行・列は不変で、上下限だけが少しずつ締まり続ける) が延長されて
  536 s → 600 s 超になったので、上の 2 条件にした。11 問の前処理の出力ハッシュ (`ENOMOTO_DEBUG_PRESOLVE_HASH`) を段階 1 と
  比べると、変わるのは irish-electricity (20 → 24 ラウンド、73,879 → 67,470 行) と pds-100 (20 → 26 ラウンド、等式 80,031 →
  79,866 行) だけで、他の 9 問は前処理の出力がビット単位で同じ (ineqsingleton も効かない) なので経路不変。
- Netlib (最大 6,071 行) は条件を満たさず経路不変 (目的関数値のビットが全問一致)。`ENOMOTO_T_LARGE_PRESOLVE_MIN_ROWS=0` で
  全体を、`ENOMOTO_T_PRESOLVE_EXTRA_ROUNDS_LARGE=0`・`ENOMOTO_T_INEQ_SINGLETON_LARGE=0` で個別に無効化できる。
- irish-electricity: **最適 126 s (約 4.6 万反復)**、目的関数値 2546254.563336 (HiGHS 2546254.5633092 と相対 1e-11)、
  元問題の最大行違反 2.7e-9。前処理は 1.6 s → 2.1 s。ablation (全ラウンド 20 パス版、1 本ずつ): 20 パス + ineqsingleton
  121 s、20 パスだけ (ineqsingleton なし) 272 s (約 9 万反復)、ineqsingleton だけ (伝播 2 パス・20 ラウンド) は報告 N のとおり
  9.3 万反復で特異基底 → `NotSolved`。

### 最終計測 (f9c812b、段階 1 = a666575 と比較、1 本ずつの実行、600 s 打ち切りは 600 s 扱い)

| 問題 | 段階 1 | 本対応 | 変化 | 目的関数値 (本対応) | 前処理の出力 |
|---|---:|---:|---:|---|---|
| stormG2_1000 | 65.3 | 66.7 | +2.1% | 15802591.120880328 | 同一 |
| square41 | 94.5 | 97.3 | +2.9% | 8.839612486544787 | 同一 |
| pds-100 | 112.7 (再計測 117.9) | 114.9 (再計測 114.4) | +1.9% (−2.9%) | 10928229968.0 | 変化 (延長 6 ラウンド) |
| ex10 | 94.8 | 94.3 | −0.5% | 100.00000000000014 | 同一 |
| s250r10 | 75.9 | 75.6 | −0.5% | −0.17267704190548075 | 同一 |
| cont1 | 364.7 | 373.7 | +2.5% | 0.008782486003705103 | 同一 |
| nug08-3rd | 534.4 | 532.5 | −0.4% | 214.00000000039026 | 同一 |
| irish-electricity | 打ち切り | **125.5** | −79.1% | 2546254.563336221 | 変化 |
| neos | 536.6 | 551.2 | +2.7% | 225425492.2047544 | 同一 |
| fome13 | 15.7 | 15.9 | +1.1% | 90131168.37337178 | 同一 |
| supportcase10 | 117.5 | 121.5 | +3.4% | 3.383923666138001 | 同一 |

- 「同一」の 9 問は前処理の出力ハッシュが段階 1 とビット単位で同じで、目的関数値のビットも同じ (単体法のコードは不変なので
  経路も同じ)。+2〜3% は段階 1 の計測から数時間後に測った機械の揺れ。すべて optimal で元問題の制約違反は 1e-7 以下。
- 11 問の shifted (100 ms) 幾何平均 −12.1%。Netlib 93 問はステータス・目的関数値のビットが全問一致、
  `scripts/ab_bench.py --rounds 3`: 合計 +0.5%、幾何平均 −0.4%、shifted 幾何平均 +0.03% (10% 超と出た afiro・sc205・25fv47・
  scfxm3・seba は経路が同じで、20 回の最小時間の比較では差なし)。Netlib 93 + 11 問の shifted 幾何平均は −1.3%
  (経路が変わった 2 問だけを数えると −1.5%。irish 1 問の改善では採用基準の −2% に届かない)。

### 試して取り下げたもの

(A) 単体法側 (いずれも `ENOMOTO_INEQ_SINGLETON=1`、伝播 2 パスの前処理のまま):

- 報告 N #13 (主実行不能判定を相対 `PRIMAL_FEAS_TOL` に、段階 2 の WIP を移植): 特異化が 9.3 万 → 10.5 万反復に延びるだけ
  (目的関数値は最適の 98.8%)。既定の前処理 (ineqsingleton なし) では 9.5 万反復で特異化。HiGHS の presolve 済みモデルでは
  元問題の 10 行を 1e-7 超 (最大 2.9e-7) 違反する解を返した。
- 比率テストの雑音候補の除外: `|alpha_j| <= ALPHA_NOISE_REL * sqrt(w_r)` (DSE 重みから見た丸め誤差水準) の候補を外し、
  すべて外れた行は既存の `stuck_row_taboo` と同じく一時的にプールから外す (残り 1 行なら雑音とみなし、最後に
  `polish_with_true_bounds` が真の境界で確かめる)。#13 と併用で `ALPHA_NOISE_REL` = 1e-12 は 11.3 万反復、1e-10 は 11.6 万反復で
  特異化 (先送りのみ)、1e-9 は正当な候補まで外して双対実行可能性が崩れ目的関数値が -8e10 に発散。採用した前処理の下では
  irish の経路を 1 ビットも変えず (目的関数値のビットが同じ)、効果が無いので取り下げた。

(B) 前処理側:

- 符号が逆で比例する `<=` 行の組 (`a.x <= h_i` と `-t a.x <= h_j`) を両側有限のスラックを持つ範囲制約 1 行に併合
  (標準形を作るとき、組の幅が負の組は併合しない)。irish では 4,797 組 (うち 52 組は幅 0 = 等式)。単独 (#13・雑音除外と併用) では
  12.8 万反復で特異化。採用した前処理と併用すると 115 s (併合なし 121〜124 s) で差は計測の揺れ程度なのに、ex10 では 40 組の
  併合で経路が変わって 101 → 176 s (+74%、2 本並走) になったので取り下げた。
- 双対固定の連鎖をラウンド内で不動点まで回す (固定で冗長になった行・単一列になった行を除いてロックを外す): 上記のとおり
  連鎖は上下限伝播が運んでいて、この処理では 1 段も進まなかった。

## cont1 報告 C 策5 前半: polish の費用摂動を主ループと揃える (2026-09-26)

### 変更 (src/simplex/slope_intercept_dual.rs `dual_active_costs`)

- 主ループは `perturb_costs` の後にスラック列 (`n_orig..n_total`) を真の費用に戻していたが、仕上げの
  `polish_with_true_bounds` は `perturb_costs` を作り直すだけでスラックも摂動していた。両者を `dual_active_costs` に
  まとめ、polish も主ループと同じ費用を使う。`ENOMOTO_POLISH_PERTURB_SLACK=1` で旧動作 (A/B 用)。
- `ENOMOTO_DEBUG_EXT_ITERS` で polish 開始時の (この段の費用での) 双対実行不能列数 `polish_start_dual_infeasible_cols` を出す。
- 摂動を作り直している箇所は他に無い (`perturb_costs` の呼び出しは主ループと polish の 2 箇所とテスト 1 件)。cleanup・
  主単体法への引き継ぎ (`run_phase2_incremental` / `run_phase`)・引き継ぎ後の `d` の作り直しはすべて真の費用 `std.c` を使う。

### 効果: 経路は変わらない

| cont1 | 旧 (`ENOMOTO_POLISH_PERTURB_SLACK=1`) | 新 |
|---|---:|---:|
| polish 開始時の双対実行不能列 (摂動費用) | 3 | 0 |
| polish の双対反復 | 0 | 0 |
| 真の費用での双対実行不能列 (引き継ぎ時) | 788 | 788 |
| 主単体法への引き継ぎ反復 | 1,819 | 1,819 |
| 総時間 | 363.5 s | 355.1 s |

- cont1 では cleanup 後の基底が主実行可能で polish は 0 反復で終わる (摂動費用での目的関数値 0.014930676906215376)。
  polish の `d` は比率テストにしか使われないので、スラックの摂動の違い (3 列) は経路に効かない。788 列の双対実行不能は
  主ループ自身の摂動 (真の最適値 0.00878 に対し 0.01493) から来ており、減らすには報告 C 策5 後半 (摂動量を真の費用の
  尺度に比例させる) が要る。
- Netlib 93 問: 全問で status・目的関数値のビット・`ENOMOTO_DEBUG_EXT_ITERS` の出力 (polish 反復数・引き継ぎ反復数) が
  ベース (066660a) と一致 (経路が変わった問題なし)。新版の polish 開始時の双対実行不能列は全問 0。HiGHS との相対差は最大 9.8e-11。
  `scripts/ab_bench.py --rounds 3`: 合計 −2.6%、幾何平均 −0.8%、10% 超の退行なし (最大 kb2 +7.6%、経路同一なので揺れ)。
  `cargo test --release --lib` 248 件通過。
- Mittelmann 11 問 (1 本ずつ、ベース → 新): 目的関数値のビットは全問ベースと同じ、すべて optimal。stormG2_1000 61.8 → 63.5、
  square41 95.2 → 93.9、pds-100 114.1 → 115.6、ex10 94.2 → 92.0、s250r10 77.4 → 76.1、cont1 367.4 → 368.9、
  nug08-3rd 539.6 → 519.7、irish-electricity 122.2 → 120.4、neos 528.8 → 538.1、fome13 15.7 → 15.4、supportcase10 116.6 → 116.7 s。

## 密行列の分解の調査 (analysis/dense_lu_20260926_192314.md) の実装: 案 A (密ブロック) と案 B (格納形式・O(m) パス) (2026-09-26)

調査レポート (以下「報告 D」) §4 の改善策を、優先順 (#1 → #3/#4/#6 → #2 → #5 → #7〜#11) に実装・計測した。
Netlib への影響がないものはビット一致 (経路不変) を確かめ、効果のないものは取り下げた。計測は 4 CPU の機械。

### 採用

#### 報告 D #1: 稠密切替の自動有効化 (src/simplex/lu.rs `dense_switch_for`、src/params.rs `DENSE_SWITCH_AUTO_*`)

- 91c1c3d の src を再適用: `factorize_reusing` の通常分解で、`m >= 1 万` かつ直前の通常分解の `nnz(L+U) >= 32 m` の
  ときだけ既存の稠密切替 (B3) を閾値 0.3 で使う。列シングルトンの前処理の後から密度判定をし、密度の数え上げは
  行バッファ長が閾値に届くまで省く。104 問のうち条件を満たすのは nug08-3rd だけ (cont1 は 12〜28/行で掛からない)。
- 判定コストの O(1) 化 (報告 D §1.3) は、切替が起きるのが m = 2 万の nug08 だけで判定 1 回 `O(m)` が無害なので見送り
  (cont1 などの疎な LU は 32 m の条件で判定そのものを行わない)。

#### 報告 D #2: 稠密切替したブロックを密な区間で持つ (src/simplex/lu.rs `LuFactors::dense_s0`、`LPack`、`DenseEta`、`RowOwners`)

- 稠密切替したステップ `s0` 以降 (k x k ブロック) を、疎な形式に戻さず添字なしの連続配列で持つ:
  - `L` の列 `s >= s0` は区間 `(s, m)`、行ミラー `l_row` の行 `r >= s0` は区間 `[s0, r)` を密に (`LPack::with_block`)。
  - `U` の列 eta (スロット `q >= s0`) は行 `[s0, q)` を密に、ブロックより上の行は疎な部分に (`DenseEta { lo, sp_start, sp_len }`、
    既存の密 eta (`ETA_DENSE`) の一般化。超疎 `U` 段は密 eta があれば試さない既存の判定で自動的に外れる)。
  - `U` の行ミラー (`row_owners`) の行 `r >= s0` はスロット区間 `(r, m)` を密に (`RowOwners::set_block`)。
- FT 更新: 置換されたスロットの旧 eta の要素は区間の値を 0 にして外し、行 `p` の消去 (Tomlin) は行 `p` の区間を 0 に
  する。スパイクは従来どおり末尾に疎/密 eta として足す (区間内の位置なら行ミラーの区間に値を入れる)。ブロックは分解後は
  縮むだけで、再分解のたびに作り直す。
- 求解: 区間は添字なしの連続ループ (FTRAN/BTRAN のスキャッタ、`U` の axpy)。BTRAN の `L^T` ギャザーはブロックの列を
  4 本の部分和の内積 (`dot_lanes`) で引く。tick・到達集合・追跡版の上限判定は区間の 0 を数えない (疎な形式と同じ)。
- 直前の分解が密ブロックを持つときはピボット順の再利用を試さない (nug08 で 19 回中 12 回が fill 超過で棄却、試行 15 s。
  経路は不変で 258 → 242 s、3 本並走)。
- 検証: Netlib 93 問を `ENOMOTO_LU_DENSE_SWITCH=0.3 ENOMOTO_LU_DENSE_SWITCH_MIN=8` で強制的に切り替え、ブロックあり/なし
  (`ENOMOTO_LU_DENSE_BLOCK=0`) で status・目的関数値・解ベクトルのビットが全問一致 (37 問で切替が経路を変える。内積化の後は
  5 問が末尾の桁で違い、status と目的関数値 1e-7 以内は全問一致)。単体テスト `ft_update_on_dense_block_matches_full_refactor`
  (m = 420、末尾 120 x 120 の密ブロック、ブロック内外のスロットを 40 回置換して 10 回ごとに再分解と FTRAN/BTRAN/単位 BTRAN を照合)。
- nug08-3rd (同じ build の `ENOMOTO_LU_DENSE_BLOCK` の A/B): ブロックなし 363 s → ブロックあり 333 s (ギャザーの内積化前、2 本並走、反復は同じ 46,963)、
  内積化後 255 s (FTRAN 1.85 ms / BTRAN 1.30 ms / 再分解 1.42 ms 毎反復)。

#### 報告 D #3: `L` と `row_owners` の添字圧縮 (src/simplex/lu.rs `LPack`、`RowOwners`)

- `L` (`l_col`/`l_row`) を `(usize, f64)` 16 B の `CscMat` から添字 `u32` と値 `f64` の別配列 (12 B) に。
- `FtLu::row_owners` を行ごとの `Vec<(usize, f64)>` から全行共有のプール (`u32` + `f64`) に。追加は末尾、削除は `swap_remove`、
  容量超過は行をプール末尾へ倍の容量で移すので、行内の並びは旧版と同じ。
- 演算順序は同じでビット一致 (Netlib 93 問の status・目的関数値・解ベクトル)。cont1 (2 本並走): FTRAN 4.33 → 3.96 ms/反復、
  BTRAN 1.96 → 1.61 ms/反復、全体 418 → 389 s。

#### 案 B の O(m) パス (報告 D #5 の代わり)

- 融合 FTRAN (pair/triple、大きな問題の主ループ) で、入る列の非ゼロ一覧から `L` 段の入力を作る (0 埋め + 非ゼロだけ置く。
  密な入力の `O(m)` の間接読み出し `z[s] = rhs[row_perm[s]]` をやめる)。ビット一致。supportcase10 で FTRAN −2%
  (`ENOMOTO_L_NZ_ENTRY=0` と同時計測で 68.8 → 67.5 s)。
- BTRAN の `L^T`: スキャッタは `L` の行が非空のステップだけ、ギャザーは列が非空のステップだけを走査 (ビット一致)。
- `LPack::transposed` (行ミラーの構築) は密ブロックがなければ要素の並びを直接走査する。

### 取り下げ・見送り

- 報告 D #4 (`L^T` のギャザー回避): cont1 の BTRAN はすでにスキャッタ形式 (40,505 回中ギャザー 58 回) で、報告 D §2.2 の
  「`L^T` 1.35 ms」はスキャッタの時間だった。変更の対象がないので見送り。
- 報告 D #5 (`permute_out`): (a) alpha/tau の 2 本を 1 回の走査で置換 → ex10 の FTRAN +6% (27.5 → 29.2 s。`ENOMOTO_PERMUTE_PAIR=0` で
  27.0 s)。(b) 置換表を `u32` で読む → 差なし (27.2/26.8 s、28.3/28.1 s)。(c) 分岐なしの全置換 + シングルトンだけ割り直す 2 パス →
  supportcase10 の FTRAN 56.7 → 67.5 s (+19%、報告 S 策5 と同じ結果)。(d) ギャザー形式 (出力を連続に書く) → 差なし
  (56.71 vs 56.91 s)。いずれもビット一致の変更だが効果がないので取り下げた。
- 報告 D #6 (`col_max_abs` を値の変化で保つ): 消去の更新・フィルイン・ピボット行の退出ごとに列の最大値を保ち、最大値だった
  要素が小さくなった列だけ古い印を付ける版 (ビット一致、debug ビルドで再計算と照合) を作ったが、cont1 の再計算要素は
  7.4 → 6.8 億 (−8%) しか減らず探索時間は不変、消去は分岐の追加で +5% (同じ基底の再分解ベンチ)。nug08 は再計算 −40% でも
  探索 −1.2 s (全体の 0.5%)。消去の内側ループを重くするだけなので取り下げた (選ばれるピボットはほぼ毎回列の最大値付近で、
  ピボット行の退出で最大値が消える)。
- 報告 D #7 (構築 tick の密ブロック分を減らす): `DENSE_BLOCK_TICK_FRACTION` (既定 1.0 = 無効) を追加。0.5 では再分解が 134 → 166 回に
  増えて FTRAN/BTRAN は −11〜13% だが、1 反復は 5.20 → 5.22 ms で変わらず (経路が変わって反復数が 45,388 → 41,778 に減っただけ)。
- 報告 D #8 (境界付き分解でのピボット順再利用): cont1 の再利用試行は 4/4 が fill 超過で棄却されており効果が見込めないので見送り。
- 報告 D #9 (従属等式の除去、06cb0fd/474bf5a の再適用): nug08-3rd は 250.7 → 235.5 s (−6%、同時計測) だが、落とす行が 1% 未満で
  結局使わない問題でも Markowitz 消去の手間がかかる (stormG2_1000 1.34 s、pds-100 1.73 s、cont1 2.10 s、fome13 0.74 s = 全体の 4.8%)。
  shifted 幾何平均への寄与は log で nug08 −0.062 に対し 4 問で +0.086 と差し引き悪化するので入れない。
- 報告 D #10 (`FtLu::new` の構築削減): nug08 で 1 分解 35〜50 ms (分解全体 450〜750 ms の 7%) と小さく未実施。
- 報告 D #11 (m 長の密スパイクの分割): nug08 の終盤スパイクはブロックより上の行 (S 部分) も 97% 密で、分けても走査量が減らないので見送り。
- 報告 D #12 (探索上限 8): 依頼どおり不採用。
- 稠密切替の閾値: 同じ nug08 基底 (#116) の再分解で θ = 0.2 は分解 626〜753 → 448 ms、fill +8%、θ = 0.1 は 444 ms、fill +25%。
  再分解の減少 (約 −17 s) と求解の増加 (約 +12 s) が釣り合うので 0.3 のまま。

### 最終計測 (19f10e5、ベース 9b93ace、1 本ずつ交互に実行、600 s 打ち切り)

| 問題 | ベース [s] | 本対応 [s] | 変化 | 目的関数値 (本対応) | HiGHS 1.15.1 | 相対差 | HiGHS [s] |
|---|---:|---:|---:|---|---|---:|---:|
| stormG2_1000 | 64.8 | 63.9 | −1.3% | 15802591.120880328 | 15802591.12088125 | 5.8e-14 | 57.5 |
| square41 | 93.0 | 93.9 | +1.0% | 8.839612486544787 | 8.839612486545837 | 1.2e-13 | 59.3 |
| pds-100 | 110.8 | 108.0 | −2.5% | 10928229968.0 | 10928229968.0 | 0 | 75.5 |
| ex10 | 89.9 | 87.1 | −3.0% | 100.00000000000014 | 100.00000000000013 | 1.4e-16 | 90.3 |
| s250r10 | 72.1 | 70.9 | −1.7% | −0.17267704190548075 | −0.17267704190548075 | 0 | 104.8 |
| cont1 | 347.1 | 346.7 | −0.1% | 0.008782486003705103 | 0.00878248600370569 | 5.9e-16 | 181.8 |
| nug08-3rd | 520.2 | **247.5** | **−52.4%** | 214.00000000040208 | 214.00000000037113 | 1.4e-13 | 257.7 |
| irish-electricity | 121.3 | 118.3 | −2.5% | 2546254.563336221 | 2546254.563314395 | 8.6e-12 | 158.0 |
| neos | 515.6 | 507.4 | −1.6% | 225425492.2047544 | 225425492.20475438 | 1.3e-16 | 315.0 |
| fome13 | 15.9 | 15.1 | −5.0% | 90131168.37337178 | 90131168.3733714 | 4.1e-15 | 97.1 |
| supportcase10 | 115.0 | 118.1 | +2.7% | 3.383923666138001 | 3.383923666138003 | 6.6e-16 | 184.3 |

- すべて optimal、元問題の行違反 (相対) は最大 1.4e-10 (nug08-3rd)、列の上下限違反は最大 1.3e-10。
- 経路が変わるのは nug08-3rd だけ (反復 43,847 → 45,363、稠密切替 74 回・平均 k = 1,374)。他の 10 問は目的関数値のビットがベースと同じ。
  ±3% はほぼ機械の揺れ (supportcase10 +2.7% は FTRAN が +0.9% で、`price`/`chuzr`/`x_B` 更新など LU 以外の段が +3〜5%)。
- cont1 は 1 本ずつだと FTRAN 3.55 → 3.57 ms/反復で変わらず、BTRAN 1.54 → 1.41 ms/反復 (−9%)。2 本並走 (帯域の奪い合いがある) では
  FTRAN −8.5%・BTRAN −18% だったので、添字圧縮の効果は主にメモリ帯域が詰まったときに出る。
- 11 問の shifted (100 ms) 幾何平均 −7.7% (Σ log = −0.885)。
- Netlib 93 問 (`scripts/ab_bench.py --rounds 3`、ベース 9b93ace): status・目的関数値・解ベクトルのビットが全問ベースと一致
  (HiGHS との相対差は最大 9.8e-11)。合計 −1.8%、幾何平均 −0.75%、shifted (100 ms) 幾何平均 −0.81%、10% 超の退行なし
  (最大 sctap1 +9.8%・kb2 +9.5% は 5 ms 未満で経路同一。改善は pilot87 −5.4%、maros-r7 −5.4% など大きめの問題)。
  `cargo test --release --lib` 250 件通過。
- **Netlib 93 + Mittelmann 11 = 104 問の shifted (100 ms) 幾何平均 −1.62%** (Netlib 部分 −0.81%、11 問部分 −7.7%)。
  採用基準の −2% には届かない。自動の稠密切替を m >= 1 に広げても Netlib で経路が変わるのは pilot87 だけで、+1.0% (3.56 → 3.60 s)。

## 疎行列の要素の添字型: u16 / u32 の選択を試し、標準形の制約行列を u32 の SoA に (2026-09-27)

**取り消し (2026-09-27)**: 104 問の shifted geomean −0.10% で採用基準 (−2%) に届かず、リポジトリ所有者の判断で不採用。src は f8cfeb8 の状態に戻した (実装は 2c489f4..2310dcd の履歴に残る。制約行列のメモリを 25% 減らすので、メモリが足りない問題が出たときに再利用できる)。以下は試した内容の記録。

依頼: 疎行列の非ゼロ要素の添字 (行番号・列番号) の型を問題の大きさで選ぶ (次元 <= 65,535 なら `u16`、<= `u32::MAX` なら `u32`、
それ以上は `usize`)。添字と値は別配列 (SoA) にする。対象は制約行列 `CsrMat`/`CscMat` (旧 `(usize, f64)` の組で 16 B/要素)、
LU の `LPack`・`RowOwners`・`EtaFile` (既に `u32` + `f64` の 12 B/要素)、前処理の `FaerCsr`。

### 前処理後の次元 (単体法に渡る標準形)

| 問題 | m | n_total | nnz | `u16` に収まるもの |
|---|---:|---:|---:|---|
| square41 | 1,754 | 25,582 | 4,338,308 | 全部 (PRICE 70%) |
| fome13 (成分ごと) | 3,604 | 12,459 | 34,479 | 全部 |
| nug08-3rd | 19,728 | 40,176 | 158,736 | 全部 (FTRAN 38%、再分解 18%) |
| s250r10 | 6,980 | 276,284 | 1,217,043 | LU だけ (m) |
| ex10 | 63,012 | 78,944 | 1,095,452 | LU だけ (m) |
| irish-electricity / pds-100 / supportcase10 / cont1 / neos / stormG2_1000 | 72K〜429K | 108K〜1.4M | | なし |

Netlib 93 問は全問 m < 10,000、n_total <= 13,525 で全部 `u16` に収まる。

### `u16` の効果の試作 (取り下げ)

LU の要素添字 (`LPack`/`RowOwners`/`EtaFile` の `idx`) を型別名で `u16` にした版 (A) と、さらに PRICE 用の行優先コピーの
列添字も `u16` にした版 (B) を作り (該当する問題でだけ正しい試作)、f8cfeb8 と 1 本ずつ交互に計測した。

| 問題 | 版 | ベース [s] | `u16` [s] | 変化 |
|---|---|---|---|---:|
| square41 | B | 90.7 / 92.5 / 91.9 | 89.5 / 94.0 / 89.5 | −0.7% |
| fome13 | B | 14.9 / 15.3 / 14.8 | 14.5 / 16.3 / 15.1 | +2.4% |
| nug08-3rd | A / B | 237.1 | 237.2 / 237.0 | 0.0% / −0.1% |
| ex10 | A | 91.6 / 89.2 | 89.9 / 87.6 | −1.8% |
| s250r10 | A | 73.0 | 73.8 | +1.1% |

- Netlib 93 問 (B、`ab_bench.py --rounds 3`): 合計 −0.01%、幾何平均 −0.34%、shifted (100 ms) 幾何平均 −0.08%。
  maros-r7 −10.1% は 7 回の最小時間で 0.619/0.638 s → 0.638/0.618 s と差がなく揺れ。
- callgrind (B、1 求解あたり): D1 ミスは −0〜11% (adlittle 13.80k → 12.32k、blend 11.38k → 10.49k) 減るが、命令数は同じで、
  コード配置が変わって主ループの I1 ミスは +12〜18% (sc50a 3.39k → 3.91k)。
- 12 → 10 B/要素で読む量は 1/6 減るが、nug08 (FTRAN 38%) でも差が出ない。報告 D #3 (`u32` 化) と同じく、1 本ずつの実行では
  `L`/`U` の走査は帯域律速ではない (帯域の効果は並走時だけ)。
- 方式の比較: (a) 型引数で単相化すると主ループ (105 KB / 123 KB の 2 実体) と `polish`・`finish`・主単体法の引き継ぎ・LU 全体が
  `u16`/`u32` の 2 倍になる (ex10・s250r10 のように m と n_total で型が分かれる問題を拾うには 3 通り)。(b) 格納だけ列挙型にして
  ホットループの外で分岐する版は、`LPack`/`RowOwners`/`EtaFile` を読む約 40 の LU の核と PRICE の各経路に分岐と `u16`/`u32` の
  2 実体が要る。効果が計測の揺れ (±2%) に埋もれるので、どちらも入れず `u32` に一本化した。

### 採用: 標準形の制約行列を `u32` の SoA に (src/sparse.rs `Compressed<I>`・`SpSlice`・`SpBuf`、src/simplex.rs `AIdx`)

- `Compressed`/`CsrMat`/`CscMat`/`CscBuilder` を添字型の型引数 `I: SpIdx` (`u16`/`u32`/`usize`、既定 `usize`) にし、
  `(usize, f64)` の組の配列を `idx: Vec<I>` と `val: Vec<f64>` の別配列に。`row()`/`col()` は `SpSlice` (添字と値のスライス) を
  返し、反復すると `(usize, f64)` (`zip` で 1 つの位置から両方を読む)。`offsets` は `usize` のまま。
- 単体法の標準形 `StdForm` の `rows`/`cols` を `CsrMat<u32>`/`CscMat<u32>` に (`simplex::AIdx = u32`)。1 要素 16 → 12 B で、
  LU・PRICE 用コピー (既に `u32`) とそろう。行・列の 2 形式で 32 → 24 B/要素 (stormG2_1000 の nnz 326 万で 104 → 78 MB)。
  `n_total >= u32::MAX` は `build_std_form_presolved` が `NotSolved` を返す (従来も PRICE の構築で `None` だった)。
- LU の疎な右辺 (入る列、BFRT の結合列) は `SpSlice<u32>` で受け取る (BFRT の作業バッファは `SpBuf<u32>`)。
- 前処理の作業用 (`parallelcols`・`dualpropagate` の `from_entry_stream`) は既定の `usize` のまま。
- PRICE 用の行優先コピーの構築を主ループの関数から `build_price_matrix` (`#[inline(never)]`) に出した (下の I1 ミス対策)。
- `FaerCsr` (faer 0.20 の `SparseRowMat<usize, f64>`): faer の `Index` は `u32`/`u64`/`usize` に実装があり `u16` はない。
  `I` は行ポインタにも使うので `u32` なら nnz も 42 億までになる。前処理と内点法 (既定では使わない) だけの型で単体法の
  主ループに入らないので変えていない。
- 演算順序は同じ (経路不変)。Netlib 93 問の status・目的関数値・解ベクトルのビットが全問ベースと一致。
  `cargo test --release --lib` 250 件通過 (`u16`/`u32` 添字の行列の単体テストを 1 件追加)。

### callgrind (1 求解あたり、11 回と 1 回の差の 1/10、`_core` の関数だけ)

| 問題 | Ir ベース → 本対応 | I1 ミス 全体 | I1 ミス 主ループ | D1 ミス |
|---|---|---|---|---|
| sc50a | 1.291M → 1.292M | 11.81k → 12.51k (+6%) | 3.39k → 3.91k | 2.19k → 2.15k |
| sc50b | 1.327M → 1.328M | 11.43k → 12.45k (+9%) | 3.32k → 3.96k | 2.10k → 2.10k |
| kb2 | 2.114M → 2.115M | 15.50k → 15.75k (+2%) | 4.69k → 5.15k | 3.32k → 3.14k |
| adlittle | 5.234M → 5.228M | 32.86k → 33.29k (+1%) | 11.71k → 12.94k | 13.80k → 13.63k |
| blend | 4.802M → 4.795M | 25.43k → 26.12k (+3%) | 8.46k → 9.51k | 11.38k → 11.16k |

- 最初の版 (`SpIter` が添字と値の反復子を別々に進める) は主ループの I1 ミス +22〜29%、`zip` にして +10〜12%。
  調査用の出力を消すと配置が変わって +16〜25% に戻り、PRICE 用コピーの構築を主ループの外に出して +10〜15% (全体 +1〜9%)。
  主ループの 2 実体は 102.9 / 120.7 KB → 110.8 / 128.2 KB (インライン展開の判断が変わるため。PRICE 用コピーの構築 5.8 KB を
  外に出す前は 105.0 / 122.8 KB)。命令数はどの版も ±0.5% 以内で、差はコード配置だけ。
- 時間 (`ab_bench.py --rounds 8`、< 1 ms の 9 問): 幾何平均 +1.0% (個別には −6〜+4% で揺れの範囲)。

### 最終計測 (7edbc26、ベース f8cfeb8、1 本ずつ交互に実行)

| 問題 | ベース [s] | 本対応 [s] | 変化 | 目的関数値 (両者同じ) |
|---|---:|---:|---:|---|
| stormG2_1000 | 60.0 | 61.0 | +1.6% | 15802591.120880328 |
| square41 | 88.9 / 88.3 | 90.8 / 89.1 | +1.5% | 8.839612486544787 |
| pds-100 | 106.8 | 106.3 | −0.4% | 10928229968.0 |
| ex10 | 91.2 | 89.7 | −1.7% | 100.00000000000014 |
| s250r10 | 73.9 / 71.8 | 69.9 / 70.9 | −3.3% | −0.17267704190548075 |
| cont1 | 333.7 | 333.3 | −0.1% | 0.008782486003705103 |
| nug08-3rd | 238.0 | 236.6 | −0.6% | 214.00000000040208 |
| irish-electricity | 116.2 | 114.1 | −1.8% | 2546254.563336221 |
| neos | 496.2 | 491.7 | −0.9% | 225425492.2047544 |
| fome13 | 15.2 / 15.7 | 15.1 / 15.1 | −2.1% | 90131168.37337178 |
| supportcase10 | 118.5 / 113.1 | 112.5 / 111.6 | −3.2% | 3.383923666138001 |

- すべて optimal で、目的関数値のビットはベースと同じ (経路不変)。11 問の shifted (100 ms) 幾何平均 −1.0%。
- Netlib 93 問 (`ab_bench.py --rounds 3`): 合計 +0.78%、幾何平均 −0.62%、shifted (100 ms) 幾何平均 +0.01%、10% 超の退行なし。
  +7% の pilot・fit2d、+3.5% の pilot87・d2q06c は 5〜15 回ずつ 3 往復の再計測で中央値が同じ (揺れ)。
- **104 問の shifted (100 ms) 幾何平均 −0.10%** (Σ log = −0.104)。採用基準の −2% には届かない。

## 前処理を不動点まで回す: 外側ラウンドの固定上限と規模ゲートの廃止 (2026-09-27)

irish-electricity 対応 (前節) の「20 ラウンドで止まらなければ大きな問題だけ伝播 20 パスで 20 ラウンド延長」は、固定の上限が残り
(もっと長い連鎖ではまた打ち切られる)、規模ゲート (1 万行) にも理屈がなかった。固定の上限と規模ゲートをやめ、不動点まで回すことを
基本にし、打ち切りは問題の大きさに比例した作業量の予算で行う形にした。計測は 4 CPU の機械、断りのない時間は 1 本ずつの実行。

### 事前計測 (`ENOMOTO_DEBUG_PRESOLVE_ROUNDS` を追加、218209e)

外側ラウンドごとの縮約 (A の行数・G の多変数行数・固定列数・消去ログ長)、上下限伝播のパス数と「変化のないパスで止まったか」、
外側ループの打ち切り理由を出す。現行 (f8cfeb8 と同じ設定) と、上限を外した設定 (`ENOMOTO_T_PRESOLVE_ROUNDS=1000`・
`ENOMOTO_T_PROPAGATION_PASSES=1000`・延長なし)、外側だけ上限を外した設定 (`ENOMOTO_T_PRESOLVE_ROUNDS=1000`、伝播 2 パス) を比べた。

| 問題 | 現行: ラウンド (理由) | 伝播が 2 パスで打ち切られたラウンド | 現行サイズ (列x行) | 前処理 ms | 上限なし: ラウンド | 最大パス | サイズ | 前処理 ms | 外側だけ上限なし: ラウンド | サイズ |
|---|---|---:|---|---:|---|---:|---|---:|---|---|
| stormG2_1000 | 4 (不動点) | 0 | 1034119x378036 | 4414 | 4 | 2 | 同じ | 4456 | 4 | 同じ |
| square41 | 2 (不動点) | 0 | 23828x1754 | 3038 | 2 | 1 | 同じ | 3060 | 2 | 同じ |
| pds-100 | 26 (延長で不動点) | 0 | 426096x87224 | 4435 | 26 | 2 | 426094x87222 | 5200 | 26 | 同じ |
| ex10 | 3 (不動点) | 1 | 15932x63012 | 555 | 2 | 4 | 同じ | 336 | 3 | 同じ |
| s250r10 | 3 (不動点) | 0 | 269304x6980 | 1333 | 3 | 2 | 同じ | 1415 | 3 | 同じ |
| cont1 | 3 (不動点) | 1 | 40398x119599 | 116 | 3 | 3 (等式伝播は 1000 パスで打ち切り) | 同じ (上下限のみ変化) | 4138 | 3 | 同じ |
| nug08-3rd | 2 (不動点) | 0 | 20448x19728 | 40 | 2 | 1 | 同じ | 37 | 2 | 同じ |
| irish-electricity | 24 (20 + 延長 4) | 22 | 35874x72104 | 1753 | 4 | 86 | 35874x72099 | 742 | 45 | 35874x72105 |
| neos | 21 (**上限で打ち切り**、上下限だけ変化) | 20 | 36708x428696 | 2622 | 3 | 67 | 同じ (上下限のみ変化) | 1438 | 33 | 同じ |
| fome13 | 18 (不動点) | 8 | 70839x28831 | 956 | 18 | 3 | 70863x28855 | 1148 | 18 | 同じ |
| supportcase10 | 4 (不動点) | 1 | 8980x105261 | 245 | 4 | 3 | 同じ | 263 | 4 | 同じ |

- 外側ラウンドの上限 (20) に当たっていたのは irish-electricity (延長で 24)・pds-100 (延長で 26)・neos (延長されず 21 で打ち切り) の 3 問。
  Netlib 93 問はすべて 16 ラウンド以内 (最大 d2q06c) で不動点に達しており、外側の上限だけを外しても前処理の出力はビット単位で同じ。
- 伝播の 2 パスの上限には、Netlib 51 問・Mittelmann 6 問で 1 ラウンド以上当たっていた (等式行伝播は Netlib 61 問)。
  上限を全部外すと Netlib 47 問で出力が変わり、bore3d は偽の実行不能になる: 巡回的な行構造で上下限が等比級数的に少しずつ削られて
  一点に寄り、`lb > ub` の交差で固定された値に丸め誤差が溜まって、固定列だけの等式行の残差 (-3.1e-9) が `foldfixed` の許容誤差を超える。
  cont1 では等式行伝播が 1000 パス回っても止まらない (前処理 0.1 s → 4.1 s)。

### 採用した方式 (src/presolve.rs `run_extended`、src/params.rs)

- **外側ラウンドは不動点まで** (`PRESOLVE_FIXPOINT`、既定 1、0 で従来の 20 ラウンド + 大きな問題の延長に戻る): ラウンド数の上限を置かず、
  行・列の縮約 (A の行数・G の多変数行数・固定列数・消去ログ長) が前ラウンドから変わらなければ終了する
  (`ROUND_STRUCT_STOP_FIXPOINT`、既定 1。上下限の値の変化だけでは続けない。従来の「上下限の相対変化が `FIXPOINT_RELTOL` 以下なら
  不動点」の判定も残る)。規模による場合分けはしない (`LARGE_PRESOLVE_MIN_ROWS` は ineqsingleton の判定だけに残る)。
- **上下限伝播は 1 ラウンド `PROPAGATION_PASSES` (2) パスのまま**、他の段と交互に回す。伝播の上下限はラウンドをまたいで引き継ぐので、
  長い連鎖もラウンドを重ねれば最後まで進む (irish-electricity は 45 ラウンドで不動点)。1 回の伝播を不動点まで回す版
  (`PROPAGATION_FIXPOINT=1`、下記) は双対による縮約を減らすので既定にしない。
- **作業量の予算** (`PRESOLVE_WORK_BUDGET` = 200): 問題の大きさ (等式行と多変数の不等式行の非零数 + 列数 + 行数) の 200 倍まで。
  作業量は伝播で読んだ非零の延べ数と、ラウンドごとにその時点の非零数 + 列数 (伝播以外の段はどれもほぼ非零数に比例するので 1 回分と数える)。
  104 問での最大は irish-electricity の約 101 倍 (45 ラウンド)、Netlib は最大 d2q06c の 31 倍なので、どの問題でも予算には当たらない
  (上限は病的な問題で前処理が延々と続かないための保険)。
- **等式を 2 本の不等式で表した組を等式にする** (`OPPOSITE_PAIR_EQUALITY`、既定 1、不動点モードのみ): 符号を反転しただけで右辺が
  釣り合う多変数の `<=` 行の組 (`a.x <= u` と `-a.x <= -u`) を、各ラウンドの伝播の直後にハッシュで O(非零数) で探して等式系へ移す
  (`redundancy::find_opposite_equality_pairs`)。幅が正の組 (範囲制約) は対象外 (前節で範囲制約への併合は ex10 を退行させた)。
  - 動機: 外側ラウンドの上限をなくすと irish-electricity は 72,104 行 → 72,105 行、116 s → 144 s (再現性あり、2 回とも 144 s) になった。
    前処理の出力を書き出して比べると、上下限は全列でビット単位で同じで、違いは約 230 列の行 1 本だけ: 従来は途中の順序の違いで
    等式として A に入っていた行が、上限なしでは同じ行の `<=` と `>=` の 2 本の不等式として残り、標準形では常に退化した 2 本のスラックになる。
    従来モードでも `PRESOLVE_ROUNDS` を 19・20・21・25・30 にすると 72,104 行で 116〜119 s、22 にすると 72,105 行で 144 s と、この 1 行で
    時間が決まっていた。組を等式にすると irish は 71 組 (1 ラウンド目 4、2 ラウンド目 65、終盤 2) を等式にして 35,847 x 72,029、114〜119 s。
  - 他に効くのは ex10 (40 組)・neos (849 組)・supportcase10 (50 組) と Netlib の cycle・gfrd-pnc・scrs8・shell・vtp.base
    (vtp.base は 39x35 → 23x18)。いずれも 1 ラウンド目に見つかる (入力の時点で等式が 2 本の不等式として与えられている)。
- 伝播のパスの打ち切り条件を `propagate::PassLimit` にまとめた (`usize` を渡すと従来どおり)。`min_passes` を超えたパスでは有意な変化
  (無限の境界が有限に・相対 `sig_reltol` を超える変化・行の削除・固定) だけを適用し、有意な変化がなくなったら止める。小さな変化まで
  適用し続けると上の bore3d の偽の実行不能が起きる。既定の経路では使わない (`PROPAGATION_FIXPOINT=1` のときだけ)。

### 試して既定にしなかったもの

- **1 回の伝播も不動点まで** (`PROPAGATION_FIXPOINT=1`、有意な変化の閾値 `FIXPOINT_RELTOL` = 1e-3): irish は 4 ラウンドで不動点
  (前処理 1.75 → 0.62 s、35874x72099) になるが、上下限を先に締めきると後の双対による縮約が効かなくなる。`dualpropagate` は無限の境界の
  列からしか双対の制約を作らない (「Infinite means literally +/-inf」) ので、etamacro では含意等式が 30 → 6 本に減って 421 → 445 列、
  Netlib 24 問で出力が変わり `ab_bench` で etamacro +19%・pilot87 +10%、幾何平均 +0.6%。irish 158〜160 s、neos 554 s (従来 494 s)。
- **等式行伝播も不動点まで** (`EQPROP_FIXPOINT=1`): 等式にしか現れない列に有限の境界を与えるので、自由列の代入消去 (colsingleton・
  aggregator・freevar) が効かなくなり前処理後が大きくなる (seba 121x226 → 124x232、maros・greenbea・greenbeb・dfl001・bnl2、
  fome13 70,839 → 70,863 列)。無限→有限の変化だけを有意とみなしても同じ。
- **上下限の相対変化で不動点を判定するだけ** (構造が変わらなくても続ける): neos は 1 ラウンド目から構造不変のまま上下限だけが
  締まり続け、33 ラウンド回って経路が変わる (494 → 541 s)。構造で止めると 2 ラウンド (前処理 2.6 → 0.8 s)。Netlib では上下限だけの
  ラウンドを省く 15 問の出力が変わる (agg が 1 行 1 列増える以外はサイズ同一) が、`ab_bench` で幾何平均 −1.05%、10% 超の退行なし。
- **ineqsingleton を全問題で既定に**: Netlib 21 問で前処理後が小さくなる (seba 121x226 → 15x17、ship 系で行 −8〜−22%) が、
  400 回の最小時間で recipe 437 → 482 µs (2 回目 409 → 555 µs)、scfxm2 10.9 → 13.2 ms (+21%)、`ab_bench` で nesm +11%、幾何平均 +0.84%。
  大きな問題だけ (`LARGE_PRESOLVE_MIN_ROWS`) のまま。

### 最終計測 (3feaf60、base = f8cfeb8、1 本ずつ、base と new を問題ごとに交互)

前処理の出力 (`ENOMOTO_DEBUG_PRESOLVE_HASH`) が base と変わるのは Mittelmann 4 問 (irish-electricity・neos・ex10・supportcase10) と
Netlib 20 問 (agg bandm cycle d2q06c forplan gfrd-pnc greenbeb maros perold pilot pilot.ja pilot.we pilot4 pilot87 pilotnov scagr25 scrs8
shell stair vtp.base)。残りは出力がビット単位で同じで、目的関数値のビットも同じ (経路不変)。

| 問題 | base [s] | new [s] | 変化 | 目的関数値 (new) | 前処理の出力 |
|---|---:|---:|---:|---|---|
| stormG2_1000 | 62.4 | 62.7 | +0.5% | 15802591.120880328 | 同一 |
| square41 | 92.9 | 95.2 | +2.6% | 8.839612486544787 | 同一 |
| pds-100 | 110.5 | 110.2 | −0.3% | 10928229968.0 | 同一 |
| ex10 | 90.5 | 80.4 | −11.2% | 99.99999999999986 | 変化 (40 組を等式に) |
| s250r10 | 72.8 | 74.6 | +2.4% | −0.17267704190548075 | 同一 |
| cont1 | 331.3 | 336.9 | +1.7% | 0.008782486003705103 | 同一 |
| nug08-3rd | 239.0 | 237.3 | −0.7% | 214.00000000040208 | 同一 |
| irish-electricity | 114.3 | 119.2 | +4.3% | 2546254.5633362364 | 変化 (45 ラウンド、71 組) |
| neos | 496.2 | 459.5 | −7.4% | 225425492.20475423 | 変化 (4 ラウンド、849 組) |
| fome13 | 15.5 | 14.8 | −4.6% | 90131168.37337178 | 同一 |
| supportcase10 | 113.8 (再計測 113.2・111.1) | 130.2 (再計測 125.3・124.6) | **+12%** | 3.3839236661380045 | 変化 (50 組) |

- すべて optimal、HiGHS と相対 1e-10 以内。前処理の出力が変わった 4 問の元問題の最大行違反は irish 1.3e-9、ex10 6.5e-14、
  supportcase10 1.0e-14、neos 3.6e-12 (列の上下限の違反は最大で irish の 1.0e-9)。
- supportcase10 の +12% は経路の振れ: 前処理は 0.28 → 0.30 s で、双対単体法の反復が 38,400 → 42,600 (+11%) に増え、1 反復の時間は同じ。
  前処理後は 8980x105261 → 8955x105209 と小さくなっている。
- Netlib 93 問: status はすべて base と同じ、目的関数値は HiGHS と相対 1e-10 以内 (最大 etamacro 9.8e-11)。出力が変わった 20 問の元問題の
  最大行違反は相対 8.8e-9 (pilot.ja、base も同じ 8.8e-9)。`ab_bench --rounds 3`: 合計 −1.8%、幾何平均 −1.1%、10% 超は sc50a (+12%、
  前処理の出力が base と同じなので揺れ) だけ。出力が変わった 20 問は agg −15%・forplan −15%・pilotnov −12%・stair −11%・scagr25 −10%・
  d2q06c −8%、最大の増加は bandm +5.2%。
- 104 問の shifted (100 ms) 幾何平均 **−0.42%** (Netlib −0.46%、Mittelmann 11 問 −0.05%)。

判定の材料: 採用基準 (104 問で −2%、問題あたり 10% 超の退行なし) には届かない (supportcase10 +12%、経路の振れ)。前処理の性質としては、
固定の上限と規模ゲートがなくなり、irish は従来より長い連鎖 (45 ラウンド) でも最後まで進み、neos の上下限だけのラウンドが止まる。

## cont1 報告 C 策5 後半: 費用摂動の総量を真の費用の尺度に合わせる (2026-09-27)

**取り消し (2026-09-27)**: cont1 の引き継ぎは 1,819 → 761 反復に減るが、小さい摂動で主ループが系統的に重くなり (1 反復 +8%) 総時間 +2.7%、104 問の shifted geomean −0.11% で、リポジトリ所有者の判断により不採用。src は 3177ed7 の状態に戻した (実装は 57cd940 の履歴に残る)。案 E (費用 0 の列だけ摂動を縮める) で pilot87 が誤って infeasible を返した件は、既存コードの別のバグとして別作業で調べる。以下は試した内容の記録。

### 変更 (src/simplex.rs `perturb_costs`、src/params.rs `COST_PERTURB_BUDGET_GATE` / `COST_PERTURB_BUDGET_TARGET`)

- 各列の摂動量 `(1 + r)(|c_j| + 1) base` は従来どおり (HiGHS `HEkk::initialiseCost`)。そのうえで構造列の摂動の総量
  `Σ 摂動量_j × 幅_j` と真の費用の尺度 `Σ |c_j| × 幅_j` (幅は箱型なら `ub − lb`、片側有限なら `max(|有限側|, 1)`) を比べ、
  比が `COST_PERTURB_BUDGET_GATE = 0.1` を超えたら、総量がちょうど `COST_PERTURB_BUDGET_TARGET = 0.01` 倍になるよう全列を
  同じ比率で縮める。費用が全部 0 の問題 (`COST_PERTURB_ZERO_COST_SCALE`、klein2 等) は対象外。
- `ENOMOTO_PERTURB_OLD=1` で旧動作 (A/B 用)。`ENOMOTO_T_COST_PERTURB_BUDGET_GATE` / `_TARGET` で閾値を上書き可。
- `ENOMOTO_DEBUG_PERTURB` で摂動の統計 (`PERTURB ... ratio= shrink=`) と、主単体法への引き継ぎ前の真の費用での
  双対実行不能の大きさの分布 (`PERTURB_HANDOFF bad_true_d_hist`) を出す。
- 比が 0.1 を超えるのは 104 問中 cont1 (0.27)・perold (0.77)・pilot4 (0.42) の 3 問だけ (次点は pilot87 0.08、bnl2 0.013。
  Mittelmann の他 10 問は最大 s250r10 の 1.1e-4)。他の 101 問は摂動後の費用がビット単位で同じ (経路不変)。

### cont1 で分かったこと

- 摂動費用での最適基底の真の目的関数値は、摂動を 0.1 倍にしても 0.01487 (旧 0.01493、真の最適 0.00878) で変わらない。
  総量が 0.27 → 0.027 でもなお真の最適値の 3 倍あり、費用 0 の箱型列 4 万本を下限へ寄せる向きの摂動が最適基底を決める。
  0.037 倍 (目標 0.01) 以下で真の最適値の近く (0.0087831) に来る。
- 一方、摂動を外した後の双対実行不能列はどの大きさでも ~770 列残る (788 → 778 / 769 / 759: 目標 1e-2 / 3e-3 / 1e-3)。
  分布は >1e-4: 35 → 21、1e-8〜1e-7: 409 → 440 で、大半は許容誤差級の真の双対退化 (費用 0 の列の被約費用がほぼ 0)。
  摂動の大きさで減るのは「最適からの距離」で、それは引き継ぎ反復に出る。

| cont1 (1 本ずつ、PROF_PHASES_EXT) | 旧 (`ENOMOTO_PERTURB_OLD=1`) | 新 (目標 1e-2) | 目標 3e-3 | 目標 1e-3 |
|---|---:|---:|---:|---:|
| 摂動費用の最適基底の真の目的関数値 | 0.014931 | 0.0087831 | 0.0087828 | 0.0087827 |
| 双対単体法の反復 | 40,491 | 40,693 | 40,619 | 40,692 |
| 主ループ時間 [s] (1 反復) | 306.8 (7.58 ms) | 333.6 (8.20 ms) | 334.5 (8.23 ms) | 331.7 (8.15 ms) |
| 再分解 / ピボット順再利用の試行時間 | 68 / 1.0 s | 74 / 7.8 s | 74 / 7.7 s | 74 / 7.7 s |
| 平均の主実行不能行数 (chuzr の候補) | 44,906 | 58,200 | 58,277 | 58,150 |
| 引き継ぎ時の双対実行不能列 | 788 | 778 | 769 | 759 |
| 主単体法への引き継ぎ反復 / 時間 | 1,819 / 31.0 s | 761 / 12.9 s | 726 / 12.8 s | 682 / 11.6 s |
| 総時間 [s] | 338.0 | 346.8 | 347.6 | 343.5 |

- 引き継ぎは 1,819 → 761 反復 (31 → 13 s) に減るが、主ループが 27 s 遅くなり総時間は相殺以上に増える。主ループの差は
  反復数 (+0.5%) ではなく 1 反復の時間 (+8%): 平均の主実行不能行が 1.3 倍、再分解が 68 → 74 回、ピボット順の再利用が
  4 回採用されて (旧は 0 回) 非ゼロ 300 万 (通常の分解は 135 万) の分解で FTRAN/BTRAN を回す区間がある。縮める目標を
  3 桁変えても主ループは同じ形 (74 回・再利用 4 回採用) なので、偶然の経路の振れではなく、小さい摂動で辿る経路が
  系統的に重い (費用 0 の列を下限へ寄せる摂動が無いと、主実行不能の多い基底を通る)。
- 目的関数値 0.008782486003705051 (HiGHS 0.00878248600370569、相対 7e-14)。元問題の最大行違反 1.4e-11、列違反 0。

### 比べた案 (Netlib 93 問の反復数、`ENOMOTO_DEBUG_EXT_ITERS` の合計。旧 93,953 反復、引き継ぎ 13 問・189 列・276 反復)

| 案 | 経路が変わった問題 | 合計反復 | 変わった問題の反復比の幾何平均 | 10% 超の増 / 減 | 引き継ぎ列 / 反復 | cont1 |
|---|---:|---:|---:|---:|---:|---|
| A: 費用 0 の列の `+1` を 0.1 に | 39 | 96,206 | 1.011 | 3 / 2 | 90 / 180 | 効かない (0.01487、引き継ぎ 1,908) |
| A': 同 0.01 に | 42 | 97,402 | 1.040 | 7 / 2 | 99 / 398 | 引き継ぎ 715 |
| B: `base` を一律 0.1 倍 | 57 | 96,801 | 1.012 | 7 / 2 | 81 / 130 | 効かない (A と同じ) |
| (参考) `base` 0.5 倍 / 2 倍 | 43 / 42 | 96,324 / 95,595 | 1.003 / 1.023 | 4 / 1、4 / 2 | 112 / 376、205 / 451 | — |
| C: 基準を max\|c\| から非零費用の中央値に | 42 | 100,412 | 1.026 | 6 / 1 | 48 / 61 | 効かない (費用 1 個 = 1) |
| D: 総量の比 > 0.01 なら 0.01 に | 4 | 94,795 | 1.038 | 1 / 0 | 111 / 211 | 引き継ぎ 761 |
| E: D を費用 0 の列だけに | 4 | — | — | — | — | pilot87 が **infeasible** (誤り) |
| **採用: 比 > 0.1 なら 0.01 に** | 2 | 93,931 | 0.992 | 0 / 0 | 189 / 276 | 引き継ぎ 761 |

- 摂動を一律に縮める案 (A・B・C) は grow7/15/22・pilot87・cycle・perold・greenbea などで系統的に反復が増える
  (grow15 +23〜63%、pilot87 +5〜21%)。現在の `5e-7 × max|c|` は Netlib では局所的に良い点で、0.5 倍・2 倍でも合計は増える。
- D は pilot87 (比 0.08) の双対反復を +13% 増やす (引き継ぎは 154 → 89 反復に減る)。縮めると増えるのは A・B・C と同じ傾向
  なので、pilot87 を外すよう閾値を 0.1 にした (perold 1,192 → 1,166、pilot4 633 → 637)。
- E は費用非零の列の摂動の総量が既に目標を超える pilot87 で費用 0 の列の摂動を 0 にし、双対単体法が infeasible を返した。
  摂動なしの退化で誤った状態を返す経路が既存コードにある (今回の変更では通らない。別途調べる価値あり)。
- S5 (`ENOMOTO_HANDOFF_FLIP=1`) も cont1 で試したが、788 列のうち 120 列が片側有限でフリップできず引き継ぎに進む (結果不変)。

### 最終計測 (57cd940、base = 3177ed7、1 本ずつ、base と new を問題ごとに交互)

| 問題 | base [s] | new [s] | 変化 | 反復 (base → new) | 目的関数値 (new) |
|---|---:|---:|---:|---|---|
| stormG2_1000 | 61.3 | 60.9 | −0.5% | 477,103 (同) | 15802591.120880328 |
| square41 | 90.2 | 89.2 | −1.1% | 17,927 (同) | 8.839612486544787 |
| pds-100 | 104.4 | 103.9 | −0.5% | 172,151 (同) | 10928229968.0 |
| ex10 | 78.4 | 79.3 | +1.1% | 22,259 (同) | 99.99999999999986 |
| s250r10 | 71.4 | 72.4 | +1.3% | 117,403 (同) | −0.17267704190548075 |
| cont1 | 339.4 / 327.1 | 340.9 / 343.5 | +2.7% | 42,311 → 41,455 | 0.008782486003705051 |
| nug08-3rd | 241.9 | 238.8 | −1.3% | 45,362 (同) | 214.00000000040208 |
| irish-electricity | 120.0 | 119.3 | −0.6% | 48,554 (同) | 2546254.5633362364 |
| neos | 480.4 | 465.6 | −3.1% | 99,988 (同) | 225425492.20475423 |
| fome13 | 15.2 | 15.1 | −1.1% | 162,055 (同) | 90131168.37337178 |
| supportcase10 | 125.9 | 126.1 | +0.1% | 42,600 (同) | 3.3839236661380045 |

- cont1 以外の 10 問は反復数・目的関数値のビットが base と同じ (時間差は揺れ)。cont1 の内訳は上の表 (引き継ぎ −18 s、
  主ループ +27 s)。
- Netlib 93 問: 経路が変わるのは perold・pilot4 の 2 問だけ (他 91 問は反復数・目的関数値のビットが同じ)。HiGHS との相対差は
  perold 2.9e-14、pilot4 3.0e-14、元問題の最大行違反 5.6e-9 / 4.2e-8 (旧 5.5e-10 / 2.2e-10、1e-7 超の行なし)。
  `ab_bench --rounds 3`: 合計 −0.53%、幾何平均 −0.03%。10% 超は afiro (+14%、経路同一。400 回の最小時間は base 65.0/66.5 µs、
  new 67.0/64.8 µs で揺れ)。perold −4.8%、pilot4 +3.0%。
- 104 問の shifted (100 ms) 幾何平均 **−0.11%** (Netlib −0.15%、Mittelmann 11 問 −0.27%。どちらも経路不変の問題の揺れが大半)。
- `cargo test --release --lib` 250 件通過。

判定の材料: 採用基準 (−2%) に届かない。目的の「引き継ぎを減らす」は達成 (cont1 1,819 → 761 反復) したが、cont1 の総時間は
主ループの 1 反復の時間が系統的に増えて +2.7%。`ENOMOTO_PERTURB_OLD=1` で旧動作。

## 特異・悪条件基底への耐性 (作業 #5、単体法側) (2026-09-27)

調査レポート `analysis/singular_basis_20260927_114500.md` の対処法 M1〜M10 を推奨順に実装した。試験問題は
irish-electricity を旧前処理で解くもの (`ENOMOTO_T_PRESOLVE_FIXPOINT=0 ENOMOTO_T_LARGE_PRESOLVE_MIN_ROWS=0 ENOMOTO_INEQ_SINGLETON=1`、
base は特異基底 → 全スラックから解き直し → 再び特異で `NotSolved` 575 s) と pilot87 を `ENOMOTO_PIVOT_THRESHOLD=1e-3` で解くもの
(base は `NotSolved` 12 s)、および Netlib 93 問のストレス 9 設定 (`scripts/singular_stress.py`)。

### 採用 (src/simplex/slope_intercept_dual.rs、src/params.rs、src/simplex/lu.rs)

- **M1 行の雑音判定** (`NOISE_C` = 1、`NOISE_MIN_SQRT_W` = 1e9): chuzr が選んだ行 `r` の DSE 重みが `sqrt(w_r) > 1e9` で、
  逸脱が `C eps sqrt(w_r) max(‖b‖∞, 1)` 以下なら `noise_feasible` にして外す (主ループのみ。polish が真の境界で確かめ直す)。
- **M1' ピボットの雑音判定**: 同じく `sqrt(w_r) > 1e9` の行だけ、比率テストの候補から `|alpha_j| <= C eps sqrt(w_r) ‖a_j‖∞` を外す
  (`filter_noise_pivots`)。全滅したら行を一時的にプールから外す (`stuck_row_taboo` と同じ)。polish にも同じ判定 (`‖rho‖` は PRICE の
  走査で求める) を入れたが、polish は行を外せないので、全滅したら判定なしで候補を作り直す。
- **M2 誤った実行不能の防止** (`infeas_check!`、polish は `polish_infeas_check!`): `Eligible = ∅`・BFRT 使い切りで実行不能を結論する
  直前 (`update_count == 0`) に、(1) 行が M1 の雑音水準か `sqrt(w_r) > INFEAS_GUARD_SQRT_W` (1e10) なら結論せず行を外し、(2) 段階 B では
  `rho` を Farkas の証明として `g = rho^T A`・`t = rho^T b` の境界上の範囲が `t` を丸め誤差の見積もりを超えて外れることを確かめる
  (`infeasibility_certified`。非基底列の `|g_j| <= TOL` は比率テストと同じく 0、基底列は後退安定な LU の残差の水準なら 0)。
  証明できなければ LU の閾値を 1 段上げて再分解・再同期し、上限なら行を外す (polish は `None`)。`UNCERTIFIED_MAX` (1000) 回で `NotSolved`。
  pilot87@1e-3 で壊れた状態から誤って `Infeasible` を返した (M3 だけのとき) のをこれで止めた。
- **M3 特異な再分解からの巻き戻し** (`refactor_main!`・`polish_refactor!`、`rollback_core`): 直近の成功した再分解以降に確定した
  ピボット (`PivotRec`) と BFRT フリップを記録し、再分解が特異なら (1) 最後の 1 ピボットを戻す、(2) 閾値を 1 段上げて同じ基底、
  (3) 記録全体を戻す、(4) ピボット順を再利用せずに分解、の順に試す。PRICE 行列の分割・`row_bounds`・`n_zero_nonbasic` も戻し、
  `x_B`・`d`・実行不能行を再同期する。戻したピボットの `(r, q)` は以後の比率テストで禁止する (`rb_bans`。(3) まで戻したら戻した全
  ピボット)。巻き戻しは `ROLLBACK_MAX` (200) 回まで。全スラックからの解き直し (`safe_pivot`) は巻き戻せないときだけの最後の手段として残る。
  `ENOMOTO_T_PIVOT_ROLLBACK=0` で旧動作。
- **M5 閾値の引き上げ (既定未満のときだけ)** (`PIVOT_ESCALATE_BELOW_DEFAULT`、`sparse_lu::pivot_threshold_below_stability`):
  ピボット閾値が既定の `STABILITY` (0.25) 未満なら、数値的原因の再分解 (`note_numeric_trouble!`) のたびに 1 段上げる
  (HiGHS `reinvertOnNumericalTrouble` の前半)。既定の閾値では何もしないので経路不変。pilot87@1e-3 は `NotSolved` → 最適 3.5 s。
- 無効化・A/B: `ENOMOTO_T_NOISE_C=0` (M1/M1'/M2)、`ENOMOTO_T_NOISE_MIN_SQRT_W`、`ENOMOTO_T_INFEAS_GUARD_SQRT_W`、
  `ENOMOTO_T_NOISE_DRY=1` (M1/M1' を数えるだけ)、`ENOMOTO_T_PIVOT_ROLLBACK=0`、`ENOMOTO_T_PIVOT_ESCALATE_BELOW_DEFAULT=0`。
  `ENOMOTO_DEBUG_EXT_ITERS` で `DEBUG_EXT: noise max_pick_sqrt_w=... noise_rows=... rollbacks=...` と各事象を出す。
- ゲート `1e9` の根拠: 既定設定の Netlib 93 問で chuzr が選んだ行の `sqrt(w_r)` の最大は perold 2.9e8 (次いで pilot.ja 2.5e7、
  dfl001 8.6e6、pilot 3.2e6)。ゲートなしで数えるだけ (`ENOMOTO_T_NOISE_MIN_SQRT_W=0 ENOMOTO_T_NOISE_DRY=1`、C=100 のとき) だと
  M1' が 9 問で候補を外す (dfl001 357 反復、pilot.ja 50 反復など)。irish で特異化に至る行は 1e11〜1e18。

### 試して取り下げたもの

- **C = 100** (レポートの提案値): irish の polish が逸脱 74 (`‖rho‖` 8e11) の本物の違反行を雑音とみなして外し、主単体法への
  引き継ぎが特異で失敗 → 解き直しで `NotSolved`。`eps sqrt(w) ‖b‖` 自体が悲観的な上界なので C = 1 にした (観測した致命ピボット・
  雑音行は C = 1 でも雑音水準の 1e5 倍以上内側)。**polish で行を雑音として外すこと** も同じ理由でやめた (最終段で本物の違反を残す)。
- **M5 の後半 (FT 更新 10 回未満の分解での引き上げ、HiGHS 流)** (`PIVOT_ESCALATE_FEW_UPDATES`、既定 0): Netlib では pilot87 だけ経路が
  変わるが、irish (旧前処理) で閾値が早々に 0.5 になり、巻き戻しが 4 回 → 150 回超 (2 行を交互に巻き戻す繰り返しも出た) に増えて
  1,800 s で終わらない。
- **M7 従属行のスラックを基底へ** (`‖rho‖ > W` の行で `|rho_i|` 最大の行のスラックを比率テストなしで入れ、双対実行不能はフリップ・
  費用シフトで直す): `W = 1e12` では M1 の後に残る行が無く一度も発火せず、`W = 1e7` では 78 回入れて巻き戻しが 51 回に増え、逸脱 6e9 の
  壊れた状態になった。
- **極小ピボットと雑音水準の逸脱の組を雑音扱い** (`|alpha_q| < 1e-7` かつ逸脱が `PRIMAL_FEAS_TOL max(|x|,1)` 以内なら行を外す。
  Netlib では 0 回): irish で巻き戻しが 4 → 352 回。
- 証明に M1' の雑音判定 (`|g_j| <= C eps ‖rho‖ ‖a_j‖∞` を 0) を使う版: `rho` の誤差の判定であって証明の正しさとは無関係 (取り下げ)。
  証明が成り立たないとき `discard_row` の禁止を解く版: 下の pilot.ja の合成問題が 186 s の `NotSolved` になった。
- 見送り: **M4 (階数落ちの修復 + 双対修正)** は M3 の巻き戻しが (4) まで失敗したときだけの保険で、試験した全設定で巻き戻しが失敗した
  例が無く効果を確かめられないため。M6 (悪条件モード)・M8 (チェックポイント) も同じく M3 で不要になった。

### 試験問題の結果 (90670ac)

| 試験 | base (3177ed7) | new |
|---|---|---|
| irish-electricity (旧前処理) | 特異 → 解き直し → 特異、`NotSolved` 575 s | **optimal 380 s**、2546254.5633151024 (HiGHS 2546254.5633092 と相対 2.3e-12)。主ループ 94,649 反復 (M1 の雑音行 2,113、M1' 3 反復で 13,857 候補、巻き戻し 4 回 (いずれも最後の 1 ピボットで済む))、polish 26,456 反復 + 主単体法 7 反復 |
| pilot87 (`ENOMOTO_PIVOT_THRESHOLD=1e-3`) | `NotSolved` 12 s | **optimal 3.5〜4.5 s**、301.7103473331112 (M5 だけで解ける。M1〜M3 だけでは不可) |
| Netlib 93 問 × ストレス 9 設定 | s3 で pilot87 が `NotSolved` | **9 設定すべて 93 問 optimal**、HiGHS と相対 1e-6 以内 (最大 4.4e-10) |
| 実行不能の合成問題 33 問 (Netlib 33 問に `c^T x <= z* - δ` を加える、δ = 1e-3\|z*\| 20 問・1e-5\|z*\| 13 問) | 33 問 infeasible | 32 問 infeasible (証明済み)、pilot.ja (δ = 1e-5) は `NotSolved` (HiGHS も `Unknown`、`rho` 1e16 の壊れた状態で証明が立たない) |

- irish の元問題の最大違反は行 3.4e-7・列 5.7e-8。1e-7 を超える行は 10 本で、どれも `≤ 0` の 2〜5 項の行で各項が 1e-6 級
  (ほぼ 0 の値の絶対誤差)。既定の前処理 (不動点) では 1.3e-9。
- ストレス設定で M1〜M3 が働いたのは s2 の perold (M1' が 1 反復で 5 候補を外す) だけ。
- `cargo test --release --lib` 253 件通過 (証明・雑音ピボットの除外・巻き戻しの単体テスト 3 件を追加)。

### 既定設定での計測

- Netlib 93 問: 反復数 (`ENOMOTO_DEBUG_EXT_ITERS` の各段) と目的関数値のビットが 93 問すべて base と同じ (経路不変。既定設定では
  `sqrt(w_r) > 1e9` の行が選ばれず、閾値も既定なので M1/M1'/M5 は発火せず、M2/M3 は結論・特異時だけ)。
  `ab_bench --rounds 3`: 合計 +0.86%、幾何平均 −0.10%。10% 超は blend・sc50a・shell・greenbeb・bore3d・finnis・fit1p・woodw
  (経路同一。最小時間で測り直すと greenbeb 403/407 → 391/390 ms、fit1p 51.7/50.5 → 51.0/50.2 ms、woodw・shell・finnis も同等、
  blend 632/711 → 697/706 µs、bore3d 783/827 → 844/825 µs で揺れの範囲)。
- Mittelmann 11 問 (1 本ずつ、base と new を問題ごとに交互、600 s 打ち切り): 11 問すべて反復数 (各段) と目的関数値のビットが base と同じ
  (経路不変)。時間差は揺れ (±3%)。

| 問題 | base [s] | new [s] | 変化 | 主ループ反復 | 目的関数値 | 最大行違反 |
|---|---:|---:|---:|---:|---|---:|
| stormG2_1000 | 65.4 | 66.2 | +1.2% | 477,103 | 15802591.120880328 | 2.6e-13 |
| square41 | 99.5 | 99.1 | −0.5% | 17,927 | 8.839612486544787 | 7.3e-14 |
| pds-100 | 109.1 | 111.3 | +2.0% | 172,148 | 10928229968.0 | 7.3e-12 |
| ex10 | 79.8 | 79.3 | −0.6% | 22,259 | 99.99999999999986 | 6.5e-14 |
| s250r10 | 74.3 | 73.0 | −1.8% | 117,384 | −0.17267704190548075 | 8.3e-16 |
| cont1 | 343.8 | 344.1 | +0.1% | 40,491 | 0.008782486003705103 | 7.1e-13 |
| nug08-3rd | 245.8 | 238.5 | −3.0% | 45,362 | 214.00000000040208 | 1.4e-10 |
| irish-electricity | 118.9 | 121.3 | +2.0% | 48,547 | 2546254.5633362364 | 1.3e-9 |
| neos | 496.0 | 505.0 | +1.8% | 83,862 | 225425492.20475423 | 3.6e-12 |
| fome13 | 16.1 | 15.7 | −2.5% | 20,182 (8 成分) | 90131168.37337178 | 1.9e-12 |
| supportcase10 | 132.4 | 136.1 | +2.8% | 42,600 | 3.3839236661380045 | 1.0e-14 |

判定の材料: 頑健さの修正として、試験問題 2 問とストレス 9 設定がすべて解け、既定設定の Netlib 93 問・Mittelmann 11 問は経路不変。

## 摂動なし・小さい摂動での誤った infeasible の修正 (作業 #8、正しさのバグ) (2026-09-28)

調査レポート `analysis/pilot87_false_infeasible_20260927_220123.md` の対処 1〜6 を実装した。費用 0 の列の摂動が 0 (案 E) や
摂動なしだと、段階 B の双対単体法で被約費用が厳密に 0 の列が比率テストの全候補同点 (比 0) を作り、厳密な退化ピボットが続く
(pilot87 で 4783 反復中 3629 回)。同点から極小ピボットを選び続けて基底が壊れ (`‖B^-1 行‖∞` 1e21)、壊れた `x_B` から
BFRT の使い切りで誤って infeasible を返していた (HEAD でも `ENOMOTO_T_NOISE_C=0` で再現。作業 #5 の雑音判定は症状を隠していただけ)。

### 採用 (src/simplex/slope_intercept_dual.rs、src/simplex.rs、src/params.rs)

- **対処 3 費用シフト (根本)** (`shift_degenerate_costs`、`DEGEN_SHIFT_RUN` = 10、`DEGEN_DJ_TOL` = 1e-12): 入る列の `|d_q| <= 1e-12` の
  ピボット (自由列 `Zero` の入基は設計どおり比 0 なので数えない) が 10 回続いたら、非基底列 (固定列・`Zero` を除く) のうち被約費用が
  双対実行可能側に摂動の大きさ `s_j = (1 + r_j)(|c_j| + 1) base` 未満しか離れていない列の `active_cost` と `d` を `s_j` だけ
  双対実行可能側へずらす (HiGHS `shift_cost`・`correctDual` 流。`base`・`r_j` は `perturb_costs` と同じ `cost_perturb_base`・
  `perturb_random`)。主ループだけで、polish は元の摂動済み費用で被約費用を作り直し、真の費用で双対実行不能なら従来どおり
  主単体法への引き継ぎで直す。pilot87 (費用 0 の列の摂動 0) では 1 回のシフト (約 3,200 列) で退化の連鎖が止まり、
  6,081 反復・5 s で最適 (HEAD 既定の雑音判定頼みでは 24,645 反復・13 s)。`ENOMOTO_T_DEGEN_SHIFT_RUN=0` で無効。
  - 連続回数の選び方: 既定設定の Netlib 93 問での最長の連続は tuff の 2 (自由列を数えると pilot4 48・perold 43)、
    Mittelmann 11 問は 4 以下 (s250r10)。Z0N/P0N (下記) は 5・10・20・50 で 93/93、100 では P0N の scsd8 が壊れた基底で
    `NotSolved` (遅すぎると壊れる)。余裕を見て 10。
  - 近い退化 (`|d_q|` 5e-10、費用 0 の列の摂動 1e-3 倍) は連続の判定に掛からない。ここは下の対処 5・6 で拾う。
- **対処 2 M2 の Farkas 証明を常時 on** (`ENOMOTO_T_INFEAS_CERTIFY`、既定 1): 作業 #5 では `noise_on` (`NOISE_C > 0`) のときだけ
  だった `infeas_check!`・`polish_infeas_check!` の証明を雑音判定と独立にした (結論のときだけ `O(nnz)`)。
- **対処 5 摂動を掛け直して解き直す** (`RESTART_BAILOUT`、`ENOMOTO_T_UNCERTIFIED_RESTART`、既定 1): 最初の求解で (a) 証明の立たない
  実行不能の結論で LU の閾値をもう上げられないとき、(b) 対処 6 の不整合、(c) 反復上限に達したとき、(d) polish の証明不成立で
  `None` を返し、`solve_slope_intercept_dual` が安全モード (`safe_pivot`) で最初から解き直す (特異基底の解き直しと同じ経路)。
  解き直しでは費用摂動を既定の大きさに戻す (`set_full_cost_perturbation`: 試験用の縮小係数を無視する。既定設定では摂動は変わらない)。
  作業 #5 の「行を外して壊れた基底で続ける」は解き直しの 2 回目 (安全モード) だけに残した。
- **対処 6 `x_B` の整合検査** (`xb_row_mismatch`、`XB_CONSISTENCY_TOL` = 1e-6): 再分解直後 (FT 更新 0 回) の段階 B で、選んだ行 `r` の
  FTRAN による `x_B[r]` と BTRAN の `rho^T (b - N x_N)` (右辺は増分維持の `rhs_inc_base`) のずれを `max(1, Σ|rho_i rhs_i|)` で割った比が
  1e-6 を超えたら基底が壊れているとみなして対処 5 へ。再分解 1 回に `O(m)` 1 回。既定設定の Netlib 93 問の最大は pilotnov 8.1e-13
  (壊れた pilot87 の場面は -7.34 対 +2.70)。`ENOMOTO_T_XB_CONSISTENCY_TOL=0` で無効。費用シフトなしの Z0N で pilotnov の解き直しが
  4.9 s → 0.4 s に早まる (壊れた基底を早く見つける)。
- **対処 1 摂動の下限** (`perturb_costs`): 列ごとの摂動が基準 `base` を割らないことを `debug_assert!` で守る (案 E のように 0 に張り付く
  変更を禁止)。`perturb_costs` の基準と擬似乱数を `cost_perturb_base`・`perturb_random` に切り出した (値は同じ)。
- 試験用 env (既定は無効): `ENOMOTO_T_PERTURB_FACTOR` (全列の摂動を係数倍、0 で摂動なし)、`ENOMOTO_T_PERTURB_ZERO_COST_FACTOR`
  (費用 0 の列だけ係数倍)。`scripts/singular_stress.py` に設定 `z0/z0n/p0/p0n/p01/p01n/z01/basen` (`--settings perturb` で全部。
  `n` 付きは `ENOMOTO_T_NOISE_C=0`) と `--out` を追加。
- 診断 (`ENOMOTO_DEBUG_EXT_ITERS`): `DEBUG_EXT: degenerate_pivots=... max_run=... cost_shifts=... shifted_cols=... xb_mismatch=...@iter`、
  解き直しは `DEBUG_EXT: broken-basis/max-iters bailout, retrying with safe_pivot and full cost perturbation`。

### 試して取り下げたもの

- **対処 4 小さいピボットを避ける (HiGHS `chooseFinal` の `finalCompare` 流)**: Harris パス 2 の選んだ `|alpha|` が `k_star` までの最大の
  `rel` 倍未満なら、窓より前で最大の `min(0.1 倍, 1)` 以上の最後の候補にピボットする。費用シフトなし・解き直しなしの Z0N で
  `rel` = 1e-6 は失敗 2 問 (pilot87 時間切れ・tuff) のまま、1e-4 は pilot87 が解けるが pilot が `NotSolved` に替わる。既定設定では
  `|alpha_q| < 1e-5 × 最大` が d2q06c・grow22・pilot.ja・pilot・pilot87 で起き (1e-7 未満は 0)、経路を変えずに効かせる閾値が無い。
  連鎖の元 (厳密な同点) は費用シフトで断てるので不要。
- 退化の判定を `|d_q| <= 1e-9`・1e-8 に緩める案: 既定設定で perold 121 回・tuff 111 回・pilot 89 回 (1e-9) と多く、連続でも 43 回に
  なるので、既定の経路を変えずに近い退化 (費用 0 の列の摂動 1e-3 倍) を拾う閾値が無い。近い退化は対処 5・6 に任せた。

### 摂動を変えた設定での結果 (Netlib 93 問、HiGHS と相対 1e-6 で照合、`scripts/singular_stress.py --settings perturb`)

| 設定 | HEAD (ab42697、レポート) | 作業 #8 | 費用シフトの発火 (問題数) | 解き直し |
|---|---|---:|---:|---|
| 既定 / `NOISE_C=0` (base / basen) | 93 / 93 | 93 / 93 | 0 | なし |
| 費用 0 の列の摂動 0 (z0) | 88 (5 問 not_solved) | 93 | 26 | なし |
| 同 + `NOISE_C=0` (z0n) | 86 (5 問が誤 infeasible、2 問 not_solved) | 93 | 26 | なし |
| 摂動なし (p0) | 86 (7 問 not_solved) | 93 | 39 | なし |
| 同 + `NOISE_C=0` (p0n) | 84 (4 問が誤 infeasible、5 問 not_solved) | 93 | 39 | なし |
| 摂動 0.1 倍 (p01 / p01n)、費用 0 の列だけ 0.1 倍 (z01) | 93 | 93 | — | なし |
| (追加) 費用 0 の列の摂動 1e-2 / 1e-3 / 1e-6 倍 + `NOISE_C=0` | — | 93 / 93 / 93 | 1 / 1 / 18 | 1e-3・1e-6 で pilot87 |
| (追加) 全列の摂動 1e-2 / 1e-3 / 1e-6 倍 + `NOISE_C=0` | — | 93 / 93 / 93 | — | なし |
| (多重防御) z0n / p0n で費用シフトなし | — | 93 / 93 | 0 | 7 問 / 9 問 (cycle・perold・pilot.ja・pilot・pilot87・pilotnov・tuff、p0n は grow22・scsd8 も) |
| (多重防御) z0n / p0n で解き直し・整合検査なし | — | 93 / 93 | 26 / 39 | なし |

- 費用シフトと解き直しのどちらか一方だけでも全設定で 93/93。費用シフトなしの解き直しは時間が増える (p0n の pilot 50 s、cycle 4.3 s)。
- z0n の主な問題 (時間・主ループ反復・HiGHS との相対差): pilot87 5.1 s・6,081・4.4e-10、pilot 1.4 s・3,402・1.8e-11、pilot.ja 0.4 s・1,653、
  pilotnov 0.3 s・1,095、perold 0.3 s・1,127、cycle 0.4 s・324、tuff 0.2 s・174 (既定は pilot87 5.3 s・6,072)。
- 作業 #5 の試験: `scripts/singular_stress.py` の 9 設定すべて 93/93、`--cases` の irish-electricity (旧前処理) は optimal
  2546254.5633151024 (作業 #5 と同じビット)、pilot87 (閾値 1e-3) は optimal 301.7103473331112。実行不能の合成問題 33 問は
  作業 #5 と同じく 32 問 infeasible・pilot.ja (δ = 1e-5) だけ `NotSolved` (解き直しても証明が立たない)。
- `cargo test --release --lib` 255 件通過 (費用シフトと整合検査の単体テスト 2 件を追加)。

### 既定設定での計測

- Netlib 93 問: 主ループ・polish・引き継ぎの反復数と目的関数値のビットが 93 問すべて base (ab42697) と同じ (経路不変。
  厳密な退化ピボットの最長の連続は tuff の 2 で費用シフトは発火せず、解き直しも 0 問、整合検査のずれの最大は pilotnov 8.1e-13)。
  `ab_bench --rounds 3` を 2 回: 合計 −1.43% / −1.24%、幾何平均 +0.11% / −0.08%、10% 超の退行なし (2 回目の最大は capri +6.8%・
  maros-r7 +5.7%、経路同一の揺れ)。
- Mittelmann 11 問 (1 本ずつ、base と new を問題ごとに交互、600 s 打ち切り。neos はこの計測で両方 600 s を超えたので打ち切りを
  1,500 s にして測り直した。この計測日の機械は作業 #5 の計測より全体に 5〜60% 遅い): 11 問すべて反復数と目的関数値のビットが base と同じ (経路不変)。
  費用シフトの発火 0、解き直し 0。表は 1 つ前の版 (整合検査を `O(m)` で走査) で測り、最終版で stormG2_1000 を ABBA 順に 4 対測り直した
  (base 80.4 / 78.0 / 77.2 / 77.0 s、new 77.9 / 79.5 / 80.0 / 78.7 s、平均 +1.1%、揺れの範囲)。

| 問題 | base [s] | new [s] | 変化 | 主ループ反復 | 目的関数値 |
|---|---:|---:|---:|---:|---|
| stormG2_1000 | 72.5 | 75.2 | +3.7% | 477,103 (同) | 15802591.120880328 |
| square41 | 152.9 | 146.8 | -4.0% | 17,927 (同) | 8.839612486544787 |
| pds-100 | 122.9 | 123.5 | +0.5% | 172,148 (同) | 10928229968.0 |
| ex10 | 97.4 | 97.0 | -0.4% | 22,259 (同) | 99.99999999999986 |
| s250r10 | 87.7 | 88.7 | +1.1% | 117,384 (同) | -0.17267704190548075 |
| cont1 | 492.6 | 487.8 | -1.0% | 40,491 (同) | 0.008782486003705103 |
| nug08-3rd | 411.0 | 428.1 | +4.2% (再計測 441.6 / 426.1) | 50,600 (同) | 214.00000000040168 |
| irish-electricity | 161.7 | 146.8 | -9.2% | 48,547 (同) | 2546254.5633362364 |
| neos | 799.3 | 817.3 | +2.3% | 83,862 (同) | 225425492.20475423 |
| fome13 | 16.0 | 15.5 | -3.3% | 20,182〜20,249 (8 成分) (同) | 90131168.37337178 |
| supportcase10 | 163.5 | 167.5 | +2.4% | 42,600 (同) | 3.3839236661380045 |

判定の材料: 正しさの修正として、摂動を変えた全設定 (費用 0 の列の摂動 0・摂動なし・0.1 倍、雑音判定の有無) で Netlib 93 問が
optimal かつ HiGHS と相対 1e-6 以内、作業 #5 の試験も全合格。既定設定の Netlib 93 問・Mittelmann 11 問は経路不変。

## 前処理の誤った infeasible の修正: 実行不能判定の相対化・行シングルトンのクランプ・伝播の桁落ち回避 (作業 #9、正しさのバグ) (2026-09-28)

調査レポート `analysis/ken18_false_infeasible_20260928_031518.md` の対処 (A)(B)(C) を実装した。Kennington ken-18 (実行可能、
HiGHS -52217025287.3968) が前処理のラウンド 0 で infeasible になっていた。Ruiz スケール後の座標 (列スケール ~1e-4 で値は 1e5〜1e9) で、
`propagate_equalities` が `l_s = finite_sum_inf - contrib_k` の桁落ち (x_k の寄与 -4.29e6 を足して引く) × `1/|a_ik|` = 53 倍の増幅で
下限を真値より 1.41e-8 (相対 4e-14) 大きく出し、`rowsingleton` が `b'/coeff` (= HiGHS の最適解 x = 36 とビット単位で一致) を
**絶対 1e-9** の判定で「境界の外」として実行不能と判定していた。セッション開始時点から存在するバグ (退行ではない)。

### 採用 (src/presolve.rs、src/presolve/{rowsingleton,foldfixed,propagate}.rs、src/params.rs)

- **(A) 実行不能判定の許容誤差を相対形に** (`presolve::infeas_tol(base, scale) = base * (1 + |scale|)`、`PRESOLVE_REL_TOL`、
  `ENOMOTO_T_PRESOLVE_REL_TOL=0` で従来の絶対形): 丸め誤差は関わる量の大きさに比例するため。相対 1e-9 は倍精度の丸め (2.2e-16) より 7 桁緩く、
  単体法の実行可能性許容誤差 (1e-7) より 2 桁厳しい。対象と `scale`:
  - `rowsingleton`: 固定値の境界からのはみ出し、`scale = |値|`。
  - `foldfixed` (全項が固定された行の残差): `scale = max(|右辺|, max_j |a_j x_j|)`。
  - `propagate_split` / `propagate_equalities` の「最小活動度 > 右辺」「最大活動度 < 右辺」: `scale = max(Σ|項|, |b|)`。Σ|項| は
    絶対 `PROPAGATE_EPS` を超えたとき (まれ) だけ行を走査し直して求める (cold な別関数 `violation_exceeds_tol`。主ループで積算すると
    fit2d で伝播が 4 割遅くなった)。絶対の判定は超えるが相対の範囲に収まる違反は強制行として扱う (強制の条件を
    `|finite_sum - b| <= EPS` から `finite_sum >= b - EPS` に。絶対形のときは同値なので従来の出力は変わらない)。
  - 境界の交差 `lb > ub` (`bounds_inconsistent`、`propagate_equalities` の締めた直後): `scale = max(|lb|, |ub|)` (有限な方)。
    `propagate_split` では、相対の範囲で新たに許した交差 (`> PROPAGATE_EPS`) を最後に 1 点に揃える (`PROPAGATE_EPS` 以内の交差は従来どおり残す)。
  - 既に相対形の `ineqsingleton`・`parallelrows`・`colsingleton` は変更なし。
- **(C) 行シングルトンのクランプ** (`ROWSINGLETON_CLAMP_TOL` = 1e-7、`ENOMOTO_T_ROWSINGLETON_CLAMP_TOL=0` で無効): はみ出しが
  (A) の丸めの範囲 `TOL * (1 + |値|)` なら従来どおり値そのもの (行を厳密に満たす) で固定、それを超えても `1e-7 * max(|値|, 1)` 以内なら
  境界へクランプして固定 (HiGHS `HPresolve` の行シングルトンと同じ扱い)、さらに超えれば実行不能。幅の形は単体法が基底変数の境界違反を
  判定する `row_deviation_plain` の `PRIMAL_FEAS_TOL * max(|x_i|, 1)` (同じスケール後の座標、HiGHS の `primal_feasibility_tolerance` 1e-7) に
  揃えた: 前処理が単体法より厳しい基準で実行不能を宣言しないため。
- **(B) 伝播の桁落ち回避** (`PROP_CANCEL_GUARD` = 0.01、`ENOMOTO_T_PROP_CANCEL_GUARD=0` で無効、`propagate::refine_candidate`):
  `propagate_split`・`propagate_equalities` (下側 `l_s`・上側 `u_s`) で、引き算 `finite_sum - a_ik * bound_k` の桁落ち誤差の見積もり
  `項数 * eps * |a_ik * bound_k|` を `|a_ik|` で割った境界候補の誤差 `項数 * eps * |bound_k|` が、(A) の許容誤差 `PROPAGATE_EPS * (1 + |候補|)` の
  1% を超えうるときだけ、k を除いた和を直接計算し直す (その行をもう 1 回走査)。判定は候補が境界を実際に締めるときだけ行い、
  精緻化した候補で締める条件を判定し直す (締めない候補の誤差は結果に影響しない。全候補で判定すると長い行で遅い)。
  伝播の丸めが (A) の余裕を食いつぶさないことを保証する安全網。それ以外は従来と同じ式 (同じビット)。ken-18 の桁落ち (相対 4e-14) は
  (A) で吸収される大きさなのでこの閾値にはかからない。
- 単体テスト 6 件 (rowsingleton: ken-18 の数値そのもの・クランプ・大きなスケールの実行不能、foldfixed: 相対の空行判定、
  propagate_equalities: 支配 1e12 倍の桁落ち (引き算だと相対 1e-5 ずれ、(C) の 1e-7 でも吸収できない)・相対の実行不能判定) と、
  `tests/test_model.py` に大きなスケール (S = 1e8) の強制行の回帰試験 (base は infeasible) を追加。`cargo test --release --lib` 261 件通過。
- 3 つとも切る (`ENOMOTO_T_PRESOLVE_REL_TOL=0 ENOMOTO_T_ROWSINGLETON_CLAMP_TOL=0 ENOMOTO_T_PROP_CANCEL_GUARD=0`) と、120 問すべてで
  前処理の出力が base (90561a9) とビット単位で同じ (ken-18 も従来どおり infeasible)。

### 試して取り下げたもの

- **(B) を「k の寄与が他の項の絶対値の和の 16 倍を超えたら常に直接和」にする案** (最初の版、8864bc9): ken-18 の行 3749 (650 倍) も
  直すが、Netlib/Kennington/Mittelmann 120 問のうち 27 問 (pds-20・pds-100・cont1 を含む) で前処理の出力のビットが変わる。
  (A)+(C) だけで ken-18 は直り、ulp 級のずれを直しても判定には効かないので、発火条件を上の誤差見積もりに絞った。
- **(B) の判定を全候補で行う版** (d6dc32d): 出力は同じ系統 (変わるのは 10 問) だが、fit2d (25 行 × 10,500 列) で伝播が 0.58 → 0.87 ms/回
  (+50%) に遅くなった (callgrind で `propagate_split` の命令数 +30%)。締める候補だけに絞って +6% (0.58 → 0.61 ms/回)。
- **(C) の幅を `1e-7 * (1 + |値|)`**: 実質同じだが単体法の判定の形 (`max(|x|, 1)`) に揃えた。絶対 1e-7 (HiGHS の値そのもの) は
  スケール後の大きな値で (A) の相対 1e-9 より厳しくなり意味がないので採らない。
- **(D) 含意境界と元の箱制約を分ける**: (A)+(B)+(C) で ken-18 と下の合成問題がすべて直り、変更範囲が広い (lb/ub を読む全段) ので見送り。

### 結果 (最終版)

- **ken-18**: optimal、-52217025287.39681 (HiGHS -52217025287.396805 と相対 1e-16)、8.8 s (HiGHS 10.1 s)。元問題の最大違反 行 1.7e-11
  (相対 1.8e-13)・列 6.6e-12。(A) だけ・(C) だけでも optimal、(B) だけでは直らない (上のとおり ken-18 の誤差は (B) の閾値未満)。
- **前処理の出力 (`ENOMOTO_DEBUG_PRESOLVE_HASH`) が base (90561a9) と変わった問題** (Netlib 93 + Kennington 16 + Mittelmann 11 の 120 問):
  ken-18 (infeasible → 可) と、(B) が発火した Netlib 7 問 (80bau3b・fffff800・pilot・pilot.we・pilot87・pilotnov・stair)。
  (A)+(C) だけ ((B) を切る) では ken-18 以外の 119 問はビット単位で同じ。Kennington の他 15 問・Mittelmann 11 問は同じ (経路不変)。
  7 問のうち主ループの反復数が変わったのは pilot (3,139 → 3,428) と pilot87 (6,072 → 6,375) だけで、他の 5 問は反復数と目的関数値の
  ビットが base と同じ。
- **status と目的関数値** (HiGHS と相対 1e-7): Netlib 93 問すべて optimal で一致 (最大 9.8e-11、etamacro。元問題の行違反の相対最大 1.4e-10)。
  Kennington 16 問すべて optimal で一致 (最大 3.1e-15。base は ken-18 だけ infeasible)。Mittelmann 11 問は前処理の出力が base と同じ
  (作業 #8 で HiGHS と一致を確認済み)。
- **実行不能の判定を緩めすぎていないか**:
  - 合成問題 60 問 (輸送問題の需給不一致・行シングルトンの連鎖・強制行、それぞれ相対のずれ δ = 1e-2, 1e-4, 1e-6, 0, -1e-6 × 規模
    S = 1, 1e3, 1e6, 1e8): new は 60 問すべて HiGHS と status が一致。base は S = 1e8・δ = 0 の強制行 (実行可能) を infeasible と誤判定
    (同じ系統のバグ。(A) だけが直す)。HiGHS が実行不能とする 36 問は base・new とも infeasible。
  - 作業 #5 と同型の実行不能の合成問題 33 問 (Netlib の先頭 33 問に `c^T x <= z* - δ`、δ = 1e-3|z*| 20 問・1e-5|z*| 13 問): base・new とも 33 問 infeasible。
  - 既存の単体テストの infeasible 判定 (rowsingleton・foldfixed・propagate_equalities・simplex の矛盾する等式行など) は変更なしで通過。
- **`scripts/singular_stress.py`**: `--settings perturb` の 8 設定すべて 93/93 (HiGHS と一致)、`--settings base --cases` 93/93、
  irish-electricity (旧前処理) optimal 2546254.5633151024 (作業 #5・#8 と同じビット)、pilot87 (閾値 1e-3) optimal 301.71034733309364
  (前処理の出力が変わったので作業 #8 の 301.7103473331112 とは下位の桁が違う。HiGHS と相対 4.6e-14)。

### 既定設定での計測

- Netlib `ab_bench --rounds 3` を 2 回: 合計 +0.92% / +1.49%、幾何平均 +0.11% / +0.19%。10% 超は 2 回とも pilot (+18.1% / +17.4%) だけ。
  pilot は (B) で前処理の出力が変わり主ループの反復数が 3,139 → 3,428 (+9.2%) に増えた経路の変化 (`ENOMOTO_T_PROP_CANCEL_GUARD=0` で
  反復数・時間とも base と同じ。前処理の各段は 1 ms 未満)。pilot87 は +1.0% / +3.3% (反復 +5.0%)。前処理の出力が同じ問題の最大は
  greenbea +7.5% / sc50b +6.1% (経路同一の揺れ)。
- 前処理の手間 (`ENOMOTO_PROF_PRESOLVE`、base と new を交互に 2 回): 伝播 (`propagate`) は pds-100 38〜39 → 47〜49 ms、
  fome13 15 → 17〜20 ms と 2 割ほど増えるが、前処理全体 (6.6 s / 1.3 s) の 1% 未満で、合計は揺れの範囲 (pds-100 6.53〜6.62 → 6.61〜6.75 s)。
  fit2d は 1 回あたり 0.58 → 0.61 ms。
- Mittelmann 11 問・Kennington の ken-18 以外 15 問は前処理の出力が同じなので経路不変 (Mittelmann の計測は省略)。Kennington は
  1 回ずつの実行で目的関数値のビットが base と同じ。1 回ずつの時間の差 (osa-14 +20%、osa-60 +15%、cre-c −32% など) は、base と new を
  交互に 6 回測り直すと osa-60 1.638 → 1.646 s (+0.5%、前処理 +10 ms)、osa-14 −1% で揺れの範囲。

判定の材料: 正しさの修正として、ken-18 が optimal で HiGHS と一致、120 問の status・目的関数値が HiGHS と一致、実行不能の合成問題の
判定は不変 (base の誤判定 1 問を修正)、作業 #5・#8 の試験も全合格。既定設定の退行は pilot の経路の変化 (+17%) だけ。

## Kennington の遅い問題の高速化 (作業 #10、analysis/kennington_slow_20260928_030000.md の策 A〜G) (2026-09-28)

調査レポートの優先順に A → B → C → G → E → D を試した。採用は A・B の散布形式・D。C・G・E と B の手間による切り替えは取り下げ
(コードと env による切り替えは残す)。F・H・J・K・L・M は未着手。計測は 4 CPU の機械 (この日は Mittelmann が過去の記録の
1.5〜1.8 倍遅い)、断りのない時間は base (924b529) と new を問題ごとに交互に実行した中央値。

### 採用

- **(A) chuzr の遅延ヒープを m < 10,000 でも (src/simplex/slope_intercept_dual.rs、src/params.rs `CHUZR_HEAP_ADAPTIVE_MIN_M` /
  `CHUZR_HEAP_ADAPTIVE_RATIO`)**: `300 (= BIG の実体) <= m < CHUZR_SHORTLIST_AUTO_MIN_M` では策7 の遅延ヒープを有効にし、
  反復ごとに「プール >= 係数 1 × (前反復の x_B 更新一覧長 + 1) × log2(プール)」のときだけヒープ、それ以外は全走査で選ぶ
  (ヒープの手間は積む要素数 × log2(プール)、全走査はプール長に比例)。実行不能行プールの大きさは m では決まらない
  (ken-11 は m = 5,567 でプール 2,262、cre-b は m = 5,110 で 248) ので m の閾値ではなくこの比で切り替える。
  ken-11 0.32 → 0.22 s (−32%)、ken-07 −20% (反復数不変)。Netlib は dfl001 だけ目的関数値の最下位の桁が変わる (反復数同じ、
  `cmp_lex` の許容誤差の非推移性)。`ENOMOTO_T_CHUZR_HEAP_ADAPTIVE_MIN_M=0` で旧版。
- **(B) 部分 tau の散布形式 (src/simplex/lu.rs `u_solve_partial`)**: 閉包のスロットを位置の降順に、各スロットの eta 列を閉包内の行
  にだけ散布する (行ごとに所有者をコピーして位置でソートする旧版をやめる)。値・演算順・tick は旧版と同じ (ビット一致、
  irish-electricity 旧前処理も 94,649 反復・同じ目的関数値)。ken-13 で −5% 程度。`ENOMOTO_T_PARTIAL_TAU_PUSH=0` で旧版。
- **(D) aggregator のピボット比を均衡化前の係数でも判定 (src/presolve/aggregator.rs `eliminate_implied_free_columns_v2_scaled`、
  src/presolve.rs)**: `SUBSTITUTION_PIVOT_RATIO` (1e-2) の判定を、均衡化後の係数に加えて均衡化前の係数 (列スケール `d_j` で割る。
  行スケールは同じ行で共通なので消える) でも行い、どちらかで通れば消去する (HiGHS の `presolve_pivot_threshold` は元の係数での比)。
  pds 系は元の係数がすべて 1 だが均衡化後は同じ行で 1e-3 倍以上違い、implied-free 列の約 2 割が「ピボットが小さい」で消去されず
  等式行が残っていた (レポート §2.1 の「等式行 8,612 vs HiGHS 6,790」の主因)。pds-20: 10,543 → 8,928 行、22,329 → 15,691 反復、
  5.28 → 3.94 s (−25%)。pds-06 4,102 → 2,911 反復 (−14%)、pds-100 172,148 → 125,751 反復 (163 → 128 s)。均衡化前の比だけにすると
  Netlib で消去が減る問題 (pilot.ja +100%、gfrd-pnc +51%) があったので「どちらか」にした (旧版より消去が減ることはない)。
  前処理の出力が変わるのは Netlib 12 問 (agg agg2 agg3 bore3d dfl001 fffff800 greenbea greenbeb scorpion shell sierra stocfor1)、
  Kennington の pds 系、Mittelmann の pds-100・fome13 (大きさは同じで中身が違う)・s250r10。`ENOMOTO_T_AGG_PIVOT_UNSCALED=0` で旧版。

### 試して取り下げたもの

- **(B) 部分 tau と通常の tau を手間で切り替える** (`ENOMOTO_T_PARTIAL_TAU_ADAPTIVE=1`、既定 0): 部分 tau の閉包は値によらず依存する
  `U` 行を全部たどるので、tau が疎な問題では通常の超疎 `U` 段のほうが安い。両者の手間 (触れた非ゼロ数 + 比較回数 + 全走査なら 2m、
  決定的に数える) の移動平均で安いほうを選び、倍々の間隔で測り直す。ken-13 −26%、ken-18 −37%、pds-20・pds-100・stormG2_1000 は
  揺れの範囲 (測り直しを倍々にする前は stormG2_1000 +14%)。ただし tick の数え方が違うので再分解の時期が変わり、irish-electricity
  (旧前処理、作業 #5 の試験) が特異基底の解き直しに入って 1800 s で終わらない (部分 tau の反復を tau の密度の移動平均から外す変更
  `ENOMOTO_T_PARTIAL_TAU_SKIP_DENSITY=1`、部分 tau が安い間は通常の tau を試さない版でも同じ) ので既定にしない。
  部分 tau を常に切る (`PARTIAL_TAU_MIN_M=1e9`) と stormG2_1000 が 86 → 319 s。
- **(C) ドリフト検査の標本検査** (`ENOMOTO_XB_DRIFT_SAMPLE=10`、既定 0、`XB_CHECK_FULL_EVERY` = 5): 1/10 の行の標本の推定残差が許容誤差
  (直近の相対判定の尺度を含む。ken-11 は残差が絶対許容誤差を常に超えて相対判定で止まっていたので、絶対だけでは 1 回も省けなかった)
  の 0.1 倍以下なら全体の検査を省き、5 回に 1 回は全体の検査。ken-11 −9%、他は揺れの範囲。Netlib は pilot 系・d2q06c・dfl001・
  scsd8 の 9 問で経路が変わり、irish-electricity (旧前処理) が再分解の遅れで解き直しに入り 1800 s で終わらない。検査間隔そのものを
  伸ばす案 (`XB_CHECK_INTERVAL=100`) はレポート §5.2 のとおり pilot87 の反復 +8%。
- **(G) 合成クロック** (`SYNTH_CLOCK_LARGE_REF_M` 2,000 → 8,000、または tau の密度 ≥ 0.1 で策10 の sqrt(m) 倍を外す
  `SYNTH_CLOCK_DENSE_TAU_FRACTION`): pds-20 は経路が変わって ±0〜−9%、pds-100 +6.6%、fome13 +1.7%。効果が経路の揺れと区別できない。
- **(E) `permute_out` の分岐をなくす** (シングルトン除算を選択で): cre-b −4%、cre-d +4%、pds-10 ±1% で揺れの範囲。

### 正しさ

- `cargo test --release --lib` 261 件合格。`scripts/singular_stress.py --settings perturb` 8 設定すべて 93/93、`--settings base --cases`
  93/93、irish-electricity (旧前処理) optimal 2546254.5633151024 (作業 #5・#8 と同じビット、567 s)、pilot87 (閾値 1e-3) optimal
  301.71034733309364。
- 120 問すべて status は base と同じ (neos は base・new とも 600 s 打ち切り、cont1 は base 588 s・new 600 s 打ち切り (前処理の出力は
  同じ、打ち切り境界の揺れ))。目的関数値は HiGHS と相対 1e-7 以内。

### 最終計測 (8bf086a、base = 924b529)

Kennington 16 問 (5 回ずつ交互の中央値、秒):

| 問題 | base | new | 変化 | 反復 base → new | HiGHS |
|---|---:|---:|---:|---|---:|
| pds-20 | 5.28 | 3.94 | −25.3% | 22,329 → 15,691 | 2.54 |
| pds-10 | 0.704 | 0.720 | +2.3% | 6,789 → 5,959 | 0.92 |
| pds-06 | 0.268 | 0.231 | −13.8% | 4,102 → 2,911 | 0.44 |
| pds-02 | 0.027 | 0.028 | +4.8% | 759 → 585 | 0.13 |
| cre-a | 0.102 | 0.095 | −6.6% | 2,291 (同じ) | 0.08 |
| cre-b | 1.79 | 1.91 | +6.3% | 8,015 (同じ) | 1.72 |
| cre-c | 0.084 | 0.083 | −0.5% | 1,928 (同じ) | 0.10 |
| cre-d | 0.926 | 0.938 | +1.3% | 5,794 (同じ) | 0.76 |
| ken-07 | 0.016 | 0.013 | −19.6% | 1,137 (同じ) | 0.026 |
| ken-11 | 0.324 | 0.220 | −32.1% | 7,583 → 7,590 | 0.25 |
| ken-13 | 1.27 | 1.11 | −13.2% | 18,159 → 18,027 | 1.02 |
| ken-18 | 10.15 | 9.47 | −6.8% | 62,397 → 62,374 | 10.8 |
| osa-07 | 0.065 | 0.061 | −6.0% | 555 (同じ) | 0.26 |
| osa-14 | 0.192 | 0.189 | −1.6% | 1,148 (同じ) | 1.00 |
| osa-30 | 0.556 | 0.598 | +7.5% | 2,371 (同じ) | 4.36 |
| osa-60 | 1.85 | 1.89 | +2.3% | 4,527 (同じ) | 19.2 |

(HiGHS は調査レポート時の計測。反復が同じ問題の ±8% は揺れ。)

Mittelmann 11 問 (1 回ずつ、秒、600 s 打ち切り): stormG2_1000 86.0 → 87.6 (+1.8%、反復同じ)、square41 174.0 → 185.2 (+6.4%、反復同じ)、
pds-100 163.5 → 127.7 (−21.9%、172,148 → 125,751 反復)、ex10 137.0 → 125.3 (−8.5%)、s250r10 92.7 → 91.6 (−1.2%、117,384 → 100,761 反復)、
cont1 587.9 → 打ち切り、nug08-3rd 518.7 → 511.3、irish-electricity 199.0 → 206.4 (+3.7%、反復同じ)、neos 両方打ち切り、
fome13 17.2 → 19.4 (**+13.1%**、D で前処理の出力が変わり反復 161,925 → 180,571 (+11.5%)、1 反復の時間は +1.5%)、
supportcase10 190.1 → 184.1 (−3.1%)。

Netlib 93 問 (`ab_bench --rounds 3`): 合計 +0.43%、幾何平均 −0.19%。10% 超は greenbea (+26.5%、再計測 +18%: D で前処理の出力が変わり
反復 1,918 → 2,167 (+13%)、1 反復 +6%)、pilot.we / bnl2 / 80bau3b (+10〜15%、結果がビット同一で再計測 7 回で −3〜+3%、揺れ)。

120 問の shifted (100 ms) 幾何平均 **−0.89%** (Netlib +0.53%、Kennington + Mittelmann 27 問 −3.42%)。採用基準 (−2%) には届かない。
10% 超の遅れは greenbea と fome13 で、どちらも前処理の出力の変化による反復数の増加 (1 反復の作業量の増加ではない)。

## 作業 #10 の続き: 経路を変えない策 (F・H・J・M) の追加と再判定 (2026-09-28)

リポジトリ所有者の判断 (A・B 散布形式・D は残し、経路を変えない策を足して再判定) による追加。どれも結果はビット一致
(Netlib 93 問の status・目的関数値・解ベクトルのハッシュが追加前と同じ、Kennington・Mittelmann の目的関数値と反復数も同じ)。
計測はこれまでと同じ 4 CPU の機械。候補の選定は callgrind (`toggle-collect=*solve_slope_intercept_dual_impl*`、
greenbea・25fv47・bandm・scfxm2・ship12l・stair・cre-d・ken-11) の行別の命令数から。

### 採用

- **(J) DSE 重み更新の全行ループから `tunable!` を外す (src/simplex.rs `DseState::update_after_pivot`)**: 下限
  `STEEPEST_EDGE_FLOOR` を毎要素 `tunable!` (`OnceLock` の atomic 読み出し) で読んでいて、ループがベクトル化されていなかった
  (m < 300 の小さな問題はこの O(m) の全行更新を通る)。関数の入口で 1 回読む。Netlib `ab_bench` 合計 −2.4%、幾何平均 −1.0%。
  他の `tunable!` は callgrind で内側ループに無い (ken-11 で `get_or_init` の行は全命令の 0.05%) ので、それ以上は行わない。
- **(F) 超疎 `U` 段の最大ヒープをビット集合の待ち行列に (src/simplex/lu.rs `MonoMaxQueue`、`u_solve_hyper_queue`)**:
  取り出した位置 `k` の eta が書く行の位置は常に `k` より小さいので、位置のビット集合 (と 64 語ごとの上位のビット集合) を
  上から 1 度走査すれば、ヒープと同じ順序 (位置の降順、各位置 1 回) で取り出せる。積み・取り出しは O(1)。レポートの案
  (DFS の位相順) は演算の順序が変わりビット一致にならず、「一覧を位置でソートして 1 パス」は策12 の前の実装 (ヒープより遅かった)
  なので、この形にした。ken-13 −4%、cre-d −4.5%、pds-10 −7%、cre-b −2% (400 回最小時間ではなく 12 回の最小・中央値)。
  `ENOMOTO_T_U_HYPER_BITQUEUE=0` で旧版。同じ待ち行列を疎な `R` 段 (`apply_r_sparse` の最小ヒープ、`ENOMOTO_T_R_BITQUEUE`) と
  超疎 BTRAN の `U^T` 段 (最小ヒープ)・`L^T` 段 (最大ヒープ) (`ENOMOTO_T_BTRAN_BITQUEUE`) にも使う (最小ヒープは位置を
  反転して積む `MonoMinQueue`)。stormG2_1000 −2% ずつ、他は揺れの範囲。待ち行列は単調でない積みにも正しく動く (最上位の語を
  積むたびに更新する) ので、単調性は速度だけの前提 (debug ビルドで `U` 段の単調性を assert)。
- **(M) BFRT フリップ列の FTRAN 出力を m によらず記録版で書く (src/simplex/slope_intercept_dual.rs `flip_solve_track`)**:
  m < `FLIP_TRACK_MIN_M` では毎回 `permute_list` が O(m) の `fill` をしていた (ken-11 で memset が全命令の 11.5%)。出力の書き方
  だけを記録版 (前回書いた位置だけ消す) にし、行一覧の和集合での `x_B` 更新は従来どおり m ≥ 10,000 だけ。時間は ken-11 −1%、
  osa-07 −5%。`ENOMOTO_T_FLIP_SOLVE_TRACK=0` で旧版。

### 試して取り下げたもの

- **(H) BTRAN 全走査の出力置換 (`permute_btran_out_capture`) の記録を分岐なしに**: Netlib 合計 −1.8% だが幾何平均 ±0、
  Kennington・Netlib 中規模の 12 回最小時間は −1.6〜+3%。効果が揺れと区別できない。
- **(E') `permute_out` のシングルトン除算を分岐なしの選択に** (Netlib 幾何平均 +0.5%)、**(E'') 置換だけの 1 パス + シングルトンの
  スロットだけ割り直す 2 パス** (+1.5%)。callgrind では `if d != 0.0 && v != 0.0` の行が 3〜4% だが、どちらも遅くなった。
- **(L) PRICE の基底列スキップ**: 行方向の PRICE はすでに各行を「非基底列 | 基底列」に分割して毎ピボット更新しており
  (`price_nb_end`)、非基底の区間だけを走査している。`xb_union` のソートのマージ化は、和集合を作る一覧 (超疎 `U` 段の到達順)
  がソート済みでないので不可。
- **(K) 再分解 1 回の手間**: 再分解は greenbea で全命令の 6%、うち Markowitz の探索 2.4%。ピボットの選択を変えずに削るには
  探索の作り直しが要るので今回は見送り。

### greenbea・fome13 の切り分け (D による前処理の出力の変化)

1 反復あたりの時間の増加は、どちらも前処理後の問題の形の違いと、それによる反復経路の違い (より密な基底を通る) による。
実装の作業量は変わっていない。

- **greenbea**: 前処理後 1,238 行 × 3,077 列 → 1,223 × 3,062 (等式行 851 → 836)。非零は等式行 14,609 → 14,698、多変数の不等式行
  8,820 → 8,876 と、行は 15 本減るのに非零は +0.6% (代入による fill-in、1 行あたりの非零 +1.8%)。1 反復の作業量
  (`ENOMOTO_PROF_PHASES_EXT_WORK`) は rho 95.8 → 111.3 (+16%)、PRICE 要素 1,872 → 2,237 (+19%)、alpha 267 → 314 (+18%)、
  tau 453 → 516 (+14%) で、これが 1 反復の時間 +6% (73.5 → 77.7 µs) の原因。反復数は 1,918 → 2,167 (+13%)。
- **fome13**: 前処理後の大きさ・非零数は同じ (70,839 列 × 28,831 行、等式行の非零 200,934、多変数の不等式行 4,272 本 / 46,069)
  で、出力のハッシュだけが違う (代入に使う等式行の選び方が変わり係数が違う)。8 個の同じ成分に分解されて並列に解かれる。
  1 反復の作業量は rho 1,194 → 1,289 (+8%)、PRICE 10,061 → 10,858 (+8%)、alpha 1,923 → 2,053 (+7%)、tau 2,706 → 2,816 (+4%)
  で、1 反復の時間の増加 (並列実行なので揺れが大きい、+1.5〜+11%) はこの作業量の増加による。反復数は 161,925 → 180,571 (+11.5%)。

### 正しさ

- `cargo test --lib` (debug、単調性の assert 付き) と `--release` で 261 件合格。
- `scripts/singular_stress.py --settings perturb` 8 設定すべて 93/93、`--settings base --cases` 93/93、irish-electricity (旧前処理)
  optimal 2546254.5633151024 (395 s)、pilot87 (閾値 1e-3) optimal 301.71034733309364。
- 120 問すべて optimal (neos・cont1 も打ち切り 1,500 s で base・new とも optimal)、目的関数値は HiGHS と相対 1e-7 以内。

### 最終計測 (d47457f、base = 924b529 (`/home/user/venv_base`))

Kennington 16 問 (5 回交互の中央値、秒、HiGHS は調査レポート時):

| 問題 | base | new | 変化 | 反復 base → new | HiGHS |
|---|---:|---:|---:|---|---:|
| pds-20 | 4.96 | 3.34 | −32.7% | 22,329 → 15,691 | 2.54 |
| pds-10 | 0.642 | 0.620 | −3.4% | 6,789 → 5,959 | 0.92 |
| pds-06 | 0.256 | 0.208 | −18.8% | 4,102 → 2,911 | 0.44 |
| pds-02 | 0.028 | 0.025 | −11.1% | 759 → 585 | 0.13 |
| cre-a | 0.103 | 0.093 | −10.0% | 2,291 (同じ) | 0.08 |
| cre-b | 1.80 | 1.66 | −7.8% | 8,015 (同じ) | 1.72 |
| cre-c | 0.081 | 0.076 | −5.9% | 1,928 (同じ) | 0.10 |
| cre-d | 0.971 | 0.943 | −2.9% | 5,794 (同じ) | 0.76 |
| ken-07 | 0.015 | 0.013 | −18.0% | 1,137 (同じ) | 0.026 |
| ken-11 | 0.299 | 0.179 | −40.0% | 7,583 → 7,590 | 0.25 |
| ken-13 | 1.03 | 0.936 | −9.4% | 18,159 → 18,027 | 1.02 |
| ken-18 | 8.63 | 7.64 | −11.4% | 62,397 → 62,374 | 10.8 |
| osa-07 | 0.055 | 0.055 | +1.2% | 555 (同じ) | 0.26 |
| osa-14 | 0.170 | 0.167 | −1.6% | 1,148 (同じ) | 1.00 |
| osa-30 | 0.491 | 0.539 | +9.7% | 2,371 (同じ) | 4.36 |
| osa-60 | 1.64 | 1.64 | −0.1% | 4,527 (同じ) | 19.2 |

(osa-30 は 12 回の最小時間で +1.4%、中央値 +0.3% で揺れ。)

Mittelmann 11 問 (1 回ずつ、秒。cont1・neos は打ち切り 1,500 s、他は 600 s):

| 問題 | base | new | 変化 | 反復 base → new | 目的関数値 (new) |
|---|---:|---:|---:|---|---|
| stormG2_1000 | 69.6 | 65.1 | −6.5% | 477,103 (同じ) | 15802591.120880328 |
| square41 | 100.5 | 100.1 | −0.4% | 17,927 (同じ) | 8.839612486544787 |
| pds-100 | 115.8 | 85.1 | −26.5% | 172,148 → 125,751 | 10928229968.0 |
| ex10 | 86.3 | 84.9 | −1.7% | 22,259 (同じ) | 99.99999999999986 |
| s250r10 | 78.3 | 73.1 | −6.6% | 117,384 → 100,761 | −0.17267704190548083 |
| cont1 | 404.8 | 383.7 | −5.2% | 40,491 (同じ) | 0.008782486003705103 |
| nug08-3rd | 256.2 | 260.4 | +1.6% | 45,362 (同じ) | 214.00000000040208 |
| irish-electricity | 129.0 | 125.2 | −2.9% | 48,547 (同じ) | 2546254.5633362364 |
| neos | 575.0 | 574.8 | −0.0% | 83,862 (同じ) | 225425492.20475423 |
| fome13 | 16.1 | 17.8 | +10.1% | 161,925 → 180,571 | 90131168.37337187 |
| supportcase10 | 135.6 | 133.5 | −1.5% | 42,600 (同じ) | 3.3839236661380045 |

Netlib 93 問 (`ab_bench --rounds 3`): 合計 +2.6% (dfl001 など大きい問題の揺れ)、幾何平均 −1.25%、10% 超は greenbea (+18.5%、上の切り分け)。

120 問の shifted (100 ms、600 s で打ち切り扱い) 幾何平均 **−2.19%** (Netlib −0.36%、Kennington + Mittelmann 27 問 −6.36%)。
10% 超の遅れは greenbea (+18.5%) と fome13 (+10.1%) で、どちらも D による前処理の出力の変化で反復数と 1 反復の作業量が増えたもの。

## 論文の数値実験で遅かった中・大規模問題の高速化: 篩い分け法・双対化・部分 tau の待ち行列化 (2026-10-02)

論文 (`paper_extended_simplex_method/paper.pdf` 第 10 節) で ENOMOTO が他のソルバーより遅い、または 600 s で解けなかった
中・大規模問題の原因を、CLP 1.17.11・HiGHS 1.15.1 のログとソースとの照合、callgrind・perf で調べた。詳細は
`analysis/large_problems_20261002.md`、生データは `analysis/large_problems_ab_20261002.json`。

### 採用

- **篩い分け法 (`src/simplex/sifting.rs`、CLP の Sprint)**: 列数 ≫ 行数で行の長い問題 (rail4284: 4,176 行 × 109 万列、
  1 行平均 2,700 非零) で、列の一部の部分問題を解き、その双対で全列の被約費用を求めて入れ替える。2 回目以降は前回の基底から
  有界変数主単体法 (`run_phase2_incremental`) で温めて解く。人工列 (罰金つき) で部分問題を常に実行可能にし、0 になったら外す。
  条件: 構造列 10 万以上、行数の 8 倍以上、1 行の平均非零数 1,000 以上。rail4284 は打ち切り → 117.5 s。
- **双対化 (`src/simplex/dualize.rs`、CLP の `dualize`)**: 前処理後の行数 ≥ 50,000、行数 ≥ 3.5 × 構造列数、構造列の平均非零数
  ≤ 45 の成分を双対 LP で解き、双対 LP の行の双対から元の解を戻す (戻した解が制約を満たさなければ、また双対 LP が最適で
  終わらなければ普通に解く)。neos 打ち切り → 128.6 s、physiciansched3-3 打ち切り → 316 s、supportcase10 321 → 147 s。
- **部分 `tau` の閉包の並べ替えをビット集合の待ち行列に (`u_solve_partial`、ビット一致)**: ken-18 で全命令の約 2 割が
  閉包の `sort_unstable_by_key`。`MonoMaxQueue` に積んで上から取り出す。`ENOMOTO_T_PARTIAL_TAU_BITQUEUE=0` で旧版。
- 篩い分け法・双対化のために、最適で返すときに双対 `y = B^-T c_B` と基底を記録する仕組み (`request_duals`・`take_duals`、
  要求したときだけ働く) を足した。

### 既定では無効

- **強制列の前処理 (`src/presolve/forcingcol.rs`、HiGHS の Forcing col)**: ns1688926 の 8,192 行を HiGHS・CLP と同じく消すが、
  消しても双対単体法が退化で進まず打ち切りのまま (HiGHS も打ち切り)。Netlib の e226・finnis・lotfi で経路が変わって 18〜31%
  遅くなったので既定では無効 (`ENOMOTO_T_FORCING_COL=1`)。

### 試して取り下げたもの

- 篩い分け法を行の短い問題に使う: osa-60 2.8 → 7.7 s、s250r10・datt256 は 600 s 内に収束しない。
- 篩い分けの部分問題を毎回冷えた双対単体法で解く: 退化した最適解の双対が回ごとに大きく変わり、rail4284 で 81 回でも収束しない。
- 双対化を ex10 (列あたり 65 非零) に: 151 → 222 s。cont1・rmine15・neos-5251015 は双対でも 600 s 内に解けない。
- 前処理なしで作った neos の双対: 45 万列が無限の側に置かれ、段階 A が 40 万反復を超えた (前処理・平行移動の後に双対化すると 6 万列)。

### 最終計測 (base `e8c8d61`、new `8a03522`、4 CPU、131 問)

10 秒シフト付き幾何平均 **−7.16%** (Netlib +2.03%、Kennington −2.03%、Mittelmann −18.80%)。Netlib・Kennington は新しい経路に
入らず解はビット一致で、差は計測の揺れ。最初の計測で 10% を超えた afiro・greenbea・pilot.ja・pilot.we・ken-11 は再計測で
+1.8%・−5.1%・+7.4%・−4.4%・−0.9%。Mittelmann で遅くなったのは pds-100 +6.0%、fome13 +4.3%、square41 +1.8% (1 回ずつ)。
基準 (2% 以上の改善、各問題で 10% 以上の遅れなし) を満たすので採用。

## 結果が密な FTRAN の並列化 (不採用、既定で無効) (2026-10-03)

ex10・cont1・irish-electricity などで FTRAN が重い原因を調べた。

- ex10 の再分解の入力 (`ENOMOTO_DUMP_LU_DIR`) を SuperLU (COLAMD) と比べると、自前の Markowitz 分解の L+U は 24〜37 万非零で
  SuperLU の 147〜261 万より 1 桁小さい。再分解直前でも U は分解直後の 1.0〜1.2 倍、R は 14 万前後 (`ENOMOTO_DEBUG_FT_FILL`)。
  FTRAN が重いのは結果 (`alpha`・`tau`) が行数の約 8 割と密で、毎回 U・R の全非零を処理するためで、1 要素あたり約 1.9 ns。
- HiGHS は `tau` が他のベクトルの約 30 倍密なときだけ DSE から Devex に切り替える (`HEkk::switchToDevex`、密度比の 2 乗 > 1000)。
  ex10 は `alpha` 0.9・`tau` 0.84 で当たらない。
- 対処: 行数 2 万以上で `alpha`・`tau` の非ゼロ率の移動平均がどちらも 0.5 以上のとき、2〜3 本の FTRAN を `std::thread::scope` で
  並列に解く (`FtLu::solve_into_pair_capture_tracked`・`triple`、値と tick はビット一致で反復経路は同じ。`FtLu` の tick を `AtomicU64` に)。
  `rayon::join` も試したが、交互に回した比較では scope 版が少し速い (ex10: 並列なし 105.5/100.2 s、rayon 94.6/88.9 s、scope 91.4/85.5 s)。
- 判定 (base `839038c`、new `e5a28f9`、131 問、`analysis/par_ftran_ab_20261003.json`): 10 秒シフト付き幾何平均 −0.09%
  (Netlib +0.84%、Kennington −0.61%、Mittelmann −0.26%)。cont1 −7%、ex10 −6%、pds-100 −5%、rail4284 −4% だが、
  neos-5052403-cygnet +14%、s250r10 +3%。FTRAN は密な問題でも全体の 25〜30% で、並列化で縮むのはその 2〜3 割なので、
  1 問あたり最大約 7% にとどまる。採用基準 (2% 以上) に届かないので既定では無効 (`ENOMOTO_T_PAR_FTRAN_MIN_M=20000` で有効)。
- 同じ問題では FTRAN の後の密な処理 (`x_B` 更新 1.0 ms/反復、chuzr 0.5〜0.6 ms/反復。alpha が密で遅延ヒープが効かず、
  実行不能行のプール 2 万行を 1 行約 30 ns で全走査) も FTRAN と同程度に重い。

## 結果が密な問題の x_B 更新・chuzr の高速化の試み (取り下げ) (2026-10-03)

ex10 (4 CPU、速い時間帯で 1 反復約 4 ms) の段別では `x_B` 更新 930〜950 µs/反復 (約 23%)、chuzr 270〜300 µs/反復 (約 7%)。
他の問題の割合 (`x_B` 更新 + chuzr): irish-electricity 16%、physiciansched3-3 12%、neos・pds-100 8%、ken-18 7%。

- chuzr の全走査を、プールが行数の 1/4 以上なら行番号の昇順に全行をなめる形にする: 270〜282 → 451 µs/反復と悪化
  (プールの一覧順は思ったほどばらばらではなく、6.3 万行すべての所属判定のほうが高い)。
- `refresh_row` を `#[inline(always)]` に (ループ内で関数呼び出しになっていた): `x_B` 更新 950 → 930 µs/反復 (揺れの範囲)。
- `refresh_row` の傾き 0 の行を分岐なしに (実行不能かを分岐なしで判定し、逸脱は常にキャッシュに書き、所属が変わったときだけ
  集合を更新。ビット一致): 948 µs/反復で変わらず。分岐予測ミスが主因という見立ては外れ。
- この段は FTRAN と同じく、密な `alpha` に沿って複数の密な配列を読み書きする処理で、1 本の流れのままでは頭打ちに近い。
  どれも採らない。

## x_B 更新の並列化 (不採用、既定で無効) (2026-10-03)

`x_B` 更新とそれに伴う実行不能集合の更新を、行番号の連続した区間ごとに `std::thread::scope` で並列に行う
(`xb_update_par`。各スレッドは自分の区間の `x_B`・逸脱のキャッシュを書き、所属が変わる行だけを記録し、主スレッドが
行番号の昇順に集合へ適用するので、逐次版と値も集合の並びもビット一致)。ex10 (4 CPU) で 2 回ずつ交互に:

| 設定 | 時間 (s) | `x_B` 更新 (µs/反復) | FTRAN (µs/反復) |
|---|---|---:|---:|
| 並列なし | 86.3 / 91.1 | 946 / 950 | 1132 / 1237 |
| `x_B` 更新だけ並列 | 87.8 / 91.8 | 729 / 731 | 1191 / 1287 |
| FTRAN だけ並列 | 82.9 / 83.6 | 954 / 952 | 896 / 915 |
| 両方 | 80.0 / 80.4 | 685 / 698 | 860 / 864 |

反復数 (22,260) と目的関数値はすべて同じ。`x_B` 更新は 4 スレッドでも −23% (メモリ帯域で頭打ち) で、他のコアが書いた
行を後続の段が読み直すため FTRAN などが同じだけ遅くなり、全体は変わらない。効いているのは FTRAN の並列化で、その 131 問の
判定は −0.09% (上の節)。両方を合わせても採用基準 (2%) に届かない見込みなので不採用とし、既定で無効にした
(`ENOMOTO_T_PAR_XB_MIN_M=20000` で有効)。

## `x_B` のずれに応じた主実行不能の許容誤差 (採用、ns1688926) (2026-10-03)

詳細は `analysis/ns1688926_noise_tol_20261003.md`。ns1688926 は退化ではなく、前処理後の右辺が 5e8 の桁になり、
`x_B` の増分更新の誤差 (1e-6〜1e-5) と同じ大きさの逸脱が数千行に出たり消えたりして主ループが終わらなかった。

- 周期的な再分解で、増分更新の `x_B` と解き直した `x_B` の相対的なずれ `max|Δx|/max(1,|x|)` を測る
  (段階 B、周期的・ドリフト検査の再分解のみ)。
- 実行不能な行の過半 (`ROW_ERR_POOL_FRAC` 0.5) がずれ以下の逸脱しか持たないときだけ、行の実行不能判定の許容誤差を
  `ROW_INFEAS_TOL (1e-9) + min(ROW_ERR_CAP (1e-5), ずれ)` に広げる (`noise_gated_row_tol`)。条件なしだと square41 の
  反復が +33%。polish の許容誤差もこの値を下回らない。許容誤差は `RowBounds::tol` に持つ (`thread_local` を毎回読むと
  拡張モジュールでは関数呼び出しになり Netlib が +0.7%)。
- 131 問 (base `52d1879`): 10 秒シフト付き幾何平均 **−2.31%** (Netlib −0.01%、Kennington −0.05%、Mittelmann −12.95%)、
  10% 以上遅くなった問題なし。ns1688926 は打ち切り → 19.9 s (CLP 18 s)。Netlib 93 問は全問で反復数が base と同じ。採用。
- 取り下げ: 主残差連動の許容誤差 (CLP と同じ量。小さすぎて効かない)、伝播で付いた大きな暗黙の上下限を無限に戻す・
  箱型列を 0 に近い側へ寄せる (右辺は 5.7e8 → 1.5e7 に縮むが、それだけでは終わらない)。

## 基底の求解の心臓部の共通化 段階 1: 主単体法 (採用) (2026-10-05)

FTRAN・BTRAN・FT 更新・再分解トリガを `simplex/basis_kernel.rs` の `BasisKernel` にまとめ、まず主単体法
(`run_phase2_incremental`: 仕上げからの引き継ぎと篩い分けの部分問題の温めた解き直し) をこれに載せ替えた。
合成クロック (`synth_clock_should_refactor`) と `ft_max_updates` も同じモジュールへ移した (双対単体法の動作は不変)。

- 入る列の FTRAN: 常に密の `solve_into` → 密/疎の切り替え (`FtranDensity`) と `a_tilde` の記録。
- ピボット行の BTRAN: `solve_transpose_unit` → `solve_transpose_unit_work` と `e_tilde` の記録。
- FT 更新: `try_update` (FTRAN の `L`/`R` 段と `U^T` の求解をやり直す) → 記録を使う `try_update_precomputed`。
- 再分解トリガに合成クロックを追加。更新回数の上限は主単体法では固定の `FT_MAX_UPDATES` (300) のまま
  (`BasisKernel::new` の引数)。双対単体法の `ft_max_updates(m)` (= max(3m, 300)) を使うと、rail4284 の篩い分けで
  eta が伸びて 1 反復 ~302 → ~325 µs (+7%) になり、経路も変わって 1 パスが境界違反 1.9e-6 で冷えた双対単体法へ落ちた。
- rail4284 (3 回交互、base `b5202f4`): 59.7 → 58.2 s (−2.5%)、篩い分け 88 → 81 パス、主単体法 157,810 → 153,881 反復、
  目的関数は一致。Netlib 93 問: 全問最適・HiGHS と一致。主単体法へ引き継ぐ 13 問は引き継ぎ反復数がすべて同じ
  (pilot87 の引き継ぎ 76 → 69 ms)。

## 基底の求解の心臓部の共通化 段階 2: 双対単体法の仕上げ (採用、経路不変) (2026-10-05)

`polish_with_true_bounds` の入る列の FTRAN・ピボット行の BTRAN・FT 更新・再分解トリガを `BasisKernel` に載せ替えた
(更新回数の上限は `ft_max_updates(m)` を渡す)。FT 更新と再分解トリガは `BasisKernel::update_and_check` に
まとめ、仕上げの判定順 (周期の数え上げは更新の成否によらず毎回進める → 更新が退けられた → 更新回数の上限 →
合成クロック → 周期検査の fill) をそのまま移した。結果の `RefactorDue` でどのトリガかを返す (合成クロック分の
診断の数え上げと、周期検査の時点での残差検査は呼び出し側)。主単体法の `run_phase2_incremental` も同じメソッドに
したので、主単体法では更新が退けられた反復でも周期の数え上げが進む (引き継ぎ 13 問の反復数は不変)。

- BTRAN は `solve_transpose_unit_capture` → `solve_transpose_unit_work` (出力・`e_tilde`・tick はビット一致)。
- Netlib 93 問: 主ループ・仕上げ・引き継ぎの反復数、再分解の回数 (トリガ別) と目的関数がすべて base (`750bf36`)
  と同じ。etamacro だけ `PROF_PHASES_EXT` の集計が違うが、2 つの連結成分を並列に解くのでプロセス全体の計数が
  競合しており、base 同士でも毎回変わる。

## 基底の求解の心臓部の共通化 段階 3: LU 再分解と双対単体法の主ループ (採用、経路不変) (2026-10-05)

- LU 再分解: 双対単体法の `refactorize` の本体 (対角なら専用の分解、そうでなければ前回のピボット順を再利用する
  Markowitz 分解、行リストのスレッドローカルな再利用) を `basis_kernel::factorize_basis` に移し、主単体法の
  `try_refactorize` もこれを使う。特異のときの印 `SINGULAR_BAILOUT` は双対単体法の `refactorize` に残す。
- 主ループのピボット行 BTRAN を `BasisKernel::btran_row_steps` (融合 `tau` FTRAN 用の非ゼロステップの記録付き、
  `BIG` なら超疎版)、FT 更新と再分解トリガを `update_and_check_fused` (入る列の `a_tilde` は融合 FTRAN のものを
  受け取る、`BIG` なら `try_update_tracked`) に載せ替えた。周期検査の間隔 (`xb_check_cadence`)、fill の上限の
  `FT_BUMP_LU_RATIO` による拡大、合成クロックの密度の区分は `BasisKernel` の設定・引数にした。周期検査の時点の
  `x_B(M)`・`d` のドリフト検査は主ループ側 (`RefactorDue::Periodic`)。融合 FTRAN は主ループ側に残す。
- Netlib 93 問: 主ループ・仕上げ・引き継ぎの反復数、トリガ別の再分解回数、目的関数がすべて base (`d946217`) と同じ
  (`BIG` 経路を含む)。
- 速さ: 93 問を交互に 4 回ずつ 2 組で、問題ごとの中央値の比の幾何平均 +1.2〜1.3% (66/93 と 57/93 問が遅い)。
  `ENOMOTO_PROF_PHASES_EXT` の処理別の時間では変えた BTRAN (1573 → 1436 ms) と FT 更新 (579 → 530 ms) はむしろ
  速く、変えていない PRICE が一部の問題で +10〜15% だったので、主ループの機械語の配置の影響とみて採用した。
  部品の関数への `#[inline]` では差は消えなかった。
- rail4284: 主単体法の再分解が対角の専用分解を使うようになって経路が変わった (篩い分け 81 → 89 パス、
  153,881 → 157,162 反復、1 パスが境界違反 2.6e-7 で冷えた双対単体法へ)。時間は同じ (55.2・55.1 s、
  base 54.6・58.8 s)、目的関数は一致。

## LU コアの faer 置き換えと cont1 の密な基底の調査 (取り下げ、src 変更なし) (2026-10-08)

- **faer の稠密 LU を自前実装に置き換える案**: 単体法の LU で faer を使うのは `factorize_dense_faer` (稠密 LU) だけ。
  同じ機械 (4 CPU) で k = 256〜1,700 の稠密 LU を比べると、素朴な right-looking 部分ピボット LU は faer の 2〜10 倍遅い
  (k = 1,081: faer 23〜31 ms、素朴 190 ms)。前後の処理 (稠密行列の作成・`compute_l/compute_u` の複製・疎形式への
  変換) は faer 本体の 40〜100% かかるが、faer の時間は nug08 でも全体の約 2% (8.4 s / 424 s) なので採らない。
- **cont1 が HiGHS の約 2 倍遅い原因** (491 s 対 226 s、HiGHS 1.15.1): LU の実装ではなく通る基底。同じ反復数・同じ
  実行不能行数で、HiGHS の FTRAN 結果は約 12 要素 (`highs_analysis_level=4` の `C_Aq` 欄は `-2 log10(密度)`)、
  ENOMOTO は反復数の約 3 倍の要素 (1 万反復で約 3 万)。5,000 反復時点で HiGHS が基底から出したスラックは
  不等式 (`0.00707 x_k - t <= 0`) の行 4,953・等式 (PDE) の行 47 で、`t` は 1 反復目から基底。ENOMOTO は
  等式の行 4,998・不等式 2 で、`t` は約 1.6 万反復まで非基底。等式の行で構造列を入れると基底が格子上の
  ラプラシアンの部分行列になり、逆行列が密になる。
- 経路が変わらなかったもの: 費用摂動の縮小 (`ENOMOTO_T_PERTURB_FACTOR=0.125`)、`Zero` 列の同点を最大 `|alpha|` で
  崩す (cont1 は前処理後に `Zero` 列が無い)、chuzr の同点を行番号のハッシュで崩す。
- 試作 (取り下げ): 片側無限・費用非零・行数の 10% 以上の長さの列 (`t`) を初期基底に入れる crash (`warm_start_basis`
  を流用、費用シフト 0)。最初の約 3,000 反復は不等式の行で入り FTRAN 結果は 7 要素になるが、その後 BFRT で `t` が
  大きく動いて不等式の行がまとめて実行可能になり (実行不能行 77K → 38K)、等式の行で入る経路に戻る。主ループは
  4.5 万反復 357 s (既定は約 4 万反復 430 s) だが、その後の仕上げで 840 s 以上止まり 1,200 s で打ち切り (原因未調査)。
  HiGHS 型の経路を保つには、前処理で付いた `x` の暗黙の上下限を単体法に渡さない (HiGHS では `x` は自由のまま)、
  または BFRT のフリップを抑えるなど、広く経路を変える変更が要るので見送り。

## auto の HiGHS より遅い LP: 内点法の誤った打ち切り、双対化した問題の点の受け渡し、基底の求解の疎経路の共通化 (2026-10-09)

計測は 4 CPU・15 GB の機械 (`RAYON_NUM_THREADS=4`)。base は `9304586`。

### 採用

- **共有下界での内点法の打ち切りの符号** (`interior_point/boxed.rs`): 同時実行で二段解法の下界との相対差
  `ext = (c·x − L) / max(|c·x|, |L|)` が `bound_gap` 以下なら打ち切っていたが、主実行不能な点では c·x が厳密な下界を下回り
  `ext` が負に大きくなる (pds-20: 5 反復目、主残差 5e-3、`ext = −0.61`)。それでも Optimal で打ち切り、壊れた点から
  クロスオーバーと仕上げを走らせていた (10 月 9 日の計測で nesm・osa-14・pds-06/10/20/100 の内点法が 3〜7 反復)。
  `|ext| <= bound_gap` で判定する。これらは二段解法が勝つ問題で、手元の 5 問の時間は同じ (pds-100 は未計測)。
- **双対化した問題の内点法の点を元の問題に戻す** (`simplex/crossover.rs` の `solve_ipm_crossover_dualized`、
  `simplex/dualize.rs` の `Dualized::primal_point`、`ENOMOTO_T_XO_DUALIZE_BACK`、既定 1): 双対 LP の内点法の点
  (`x_d`、行の双対 `π`) から元の主双対の点 (`x'_j = −π_j`、スラックは行の活動度、`y_i` は行 `i` の `y` 列の値の和) を作り、
  元の問題で内点法を飛ばしてクロスオーバー (`given_point`) を続ける。双対 LP の頂点は元の問題の主の退化で双対実行不能が
  多く (supportcase10: 13,339 本)、仕上げの単体法が終わらなかった。元の問題では頂点を下界で確かめる判定が使える。
  supportcase10 (ipm_crossover 単独、4 スレッド): 99 秒で終わらず (auto では二段解法が 99 秒で勝った) → 24.7 秒
  (内点法 17.5 秒、押し出し 4.6 秒、頂点をギャップ 5.6e-12 で採用、目的値 3.383923666138003 は HiGHS と一致。
  HiGHS の IPX は 6.1 秒)。0 で従来の経路。
- **基底の求解の疎経路を単体法系で共通化** (`simplex/basis_kernel.rs`): FTRAN を `BasisKernel::ftran_fused`
  (入る列に DSE の `tau`・BFRT の合成フリップ列を融合できる。`ftran_col` は融合なし) にまとめ、双対単体法の主ループの
  入る列の FTRAN (密/疎 × 単独/pair/triple × `BIG`) もここから呼ぶ。経路の選び方を `SparsePaths` (疎経路・出力の位置の
  記録・超疎 `U` 段の結果密度のしきい値・密な求解の右辺の割合) にまとめ、既定は行数で決める (`BIG` と同じ境
  `sparse_path_min_m`)。疎経路では FTRAN は超疎 `U` 段で非ゼロ位置だけを書き (1 本用の
  `FtLu::solve_sparse_into_capture_tracked` を追加)、BTRAN は超疎版、FT 更新は位置の記録から eta を作る。主単体法・
  双対単体法の仕上げ・Megiddo 式の押し出しは比率テスト・`x_B` の更新・PRICE を kernel の非ゼロ行の一覧 (昇順) で回す。
  以前の kernel は超疎 `U` 段を使っておらず (`gp.u_hyper` が偽のまま)、押し出しの FTRAN は毎回全 eta を走査していた。
  supportcase10 の押し出し (6,308 ピボット、`m` = 105,209): 13.2 → 4.6 秒。

### 正しさ・経路

- Netlib 93 + Kennington 16 問: `root_solver="simplex"` (1 スレッド) の反復数・トリガ別の再分解回数・BFRT などの数え上げ・
  目的値のビット、`ipm_crossover` の内点法の反復数・押し出しのピボット数・目的値がすべて base と一致 (疎経路に入る
  ken-18・osa-60・pds-10/20・cre-b/d を含む)。単体テスト 304 件が通る。

### 計測 (auto、交互に 3 回の中央値)

| 集合 | 合計 base | 合計 new | 1 秒ずらした幾何平均 new/base |
|---|---|---|---|
| Netlib 93 + Kennington 16 | 34.99 秒 | 35.82 秒 | 1.0025 |

3 回で 10% 以上遅く見えた d2q06c・degen3・fit2p は、9 回ずつでは 0.335/0.340・0.246/0.237・0.316/0.313 秒 (揺れ)。

## auto の内点法を成分ごとに解く・正規方程式の並べ替えを演算量で選ぶ (採用) (2026-10-09)

計測は 4 CPU (Intel Xeon @ 2.80GHz、AVX-512、SMT なし、L3 33 MiB)・メモリ 16 GB の仮想マシン、`RAYON_NUM_THREADS=4`。
同じビルドで両方なし (`ENOMOTO_T_RACE_XO_SPLIT=0`・`ENOMOTO_T_CHOL_ORDER=0`) と両方あり (`=1`・`=2`) を交互に計測。

- **auto の内点法 + クロスオーバーを独立な成分ごとに解く** (`simplex.rs` の `solve_ipm_crossover_race`、
  `ENOMOTO_T_RACE_XO_SPLIT`): 内点法 + クロスオーバー単独と同じく成分に分ける。ある組で内点法が収束しなければ、
  二段解法で解き直さずに結論なしで降りる。fome13 (8 成分) は一括の内点法の終盤で精度が出ず (双対残差が停止基準の
  8.5e-6 倍で停滞)、METIS の並べ替えでは頂点に主実行不能 2 本が残って採用されず、二段解法の 75.8 秒待ちになっていた。
- **正規方程式の並べ替えを、AMD と METIS の演算量の少ない方にする** (`ENOMOTO_T_CHOL_ORDER=2` を既定に): supportcase10
  (双対化した 8,955 行) の分解の演算量 2.0e10 → 1.18e10 (根の密な前線 3,743 列が全体の大半)。第 53・56 回で METIS を常に
  使う案を不採用にした原因の fome13 は、上の成分ごとの解き方で解消した。
- 調べて採らなかったこと: 補正子 (`ENOMOTO_T_IPM_GONDZIO=2`・`_AUTO=6`) は supportcase10 で 29 → 27 反復、求解が増えて
  全体は同じ。faer の密な Cholesky はこの機械で 4 スレッド約 55〜67 GFLOP/s、行列積も 60〜68 GFLOP/s (faer 0.20 は安定版の
  Rust では AVX-512 を使わない) で、根の前線の分解はほぼ行列積の上限。元の問題 (双対化しない) の正規方程式は密な列 300 本を
  外しても nnz(L) 15.5 億、拡大系は 1 反復 1.6 秒で、双対 LP (0.45 秒) より重い。

| 集合 | 合計 (両方なし → あり) | 1 秒ずらした幾何平均 |
|---|---|---|
| Mittelmann 9 問 (fome13・supportcase10・qap15・cont1・neos・nug08-3rd は 2 回、irish-electricity・ex10・pds-100 は 1 回) | 1035 → 748 秒 | 0.818 |
| Netlib 93 + Kennington 16 (3 回) | 41.97 → 40.56 秒 | 0.998 |

nug08-3rd 425 → 160、supportcase10 26.0 → 18.2、fome13 24.9 → 18.3、neos 40.4 → 34.6、dfl001 5.0 → 3.4 秒。遅くなったのは
ex10 161 → 173 秒 (1 回、二段解法が勝つ) と pilot.ja 0.16 → 0.24 秒。目的値はすべて一致。

## 前処理の aggregator の打ち切りの回数 3 → 100 (採用、pds-100) (2026-10-09)

計測は 4 CPU (Intel Xeon @ 2.80GHz、SMT なし)・メモリ 16 GB の仮想マシン、`RAYON_NUM_THREADS=4`。

- 原因: pds-100 の前処理が 146 ラウンド・50.6 秒 (二段解法単独 159.5 秒のうち)。aggregator (v2) は候補を安い順に試し、
  fill-in 超過の見送りが 3 回続くと残りの候補を打ち切る (HiGHS の `nfail == 3`)。HiGHS は少しずつ更新しながら aggregator を
  何度も呼ぶので安いが、ここでは打ち切った残りが前処理の外側のラウンドに持ち越され、ラウンドごとに伝播・他の簡約・行列の
  作り直し (1 ラウンド約 350 ms) をやり直す。後半は 1 ラウンド 22〜44 本しか消せていなかった。
- 打ち切りの回数ごとの前処理 (presolve のみ): 3 回 146 ラウンド 51.9 秒・30 回 8 ラウンド 4.5 秒・100 回 3 ラウンド 3.2 秒・
  打ち切りなし 3 ラウンド 3.0 秒 (pds-100、縮んだ問題の大きさは同等)。irish-electricity は外側のラウンドが他の簡約で決まり
  (どれも 45 ラウンド)、打ち切りなしでは消せない同じ候補を毎ラウンド判定し直して 7.9 → 10.4 秒、100 回なら 7.7 秒。
- 採らなかった案: fill-in の判定でなめた非零の合計に上限 (行列の非零数の 50 倍) を設ける (irish-electricity は 1 回の
  呼び出しで最大 35 倍・45 回で計 1,400 倍に達し、5 倍でも 8.1 秒)。回数を増やすだけで両方を満たせた。
- 採用: v2 の打ち切りの回数を 100 にする (`AGG_V2_MAX_CONSECUTIVE_FILLIN_FAILURES`、`ENOMOTO_T_AGG_V2_MAX_FAILURES`。旧版の
  aggregator は 3 のまま)。118 問で前処理の結果 (縮んだ問題の大きさとラウンド数) は打ち切りなしと同じで、違うのは greenbea・
  greenbeb だけ (1,117 → 1,128 行)。

打ち切りなしと従来 (3 回) の比較 (同じビルドで交互、目的値はすべて一致):

| 集合 | 合計 (3 回 → 打ち切りなし) | 1 秒ずらした幾何平均 |
|---|---|---|
| Netlib 93 + Kennington 16 (3 回) | 40.50 → 40.01 秒 | 0.9996 |
| Mittelmann 9 問 (5 問は 2 回、4 問は 1 回) | 804 → 783 秒 | 0.973 |

pds-100 (auto) 171 → 142 秒、pds-20 6.8 → 4.7 秒、fome13 18.9 → 16.1 秒。遅くなった dfl001 (3.4 → 4.7 秒) は、縮んだ問題の
わずかな違い (3,603 → 3,569 行) で METIS の並べ替えの効きが落ちた (分解の演算量 4.85e8 → 6.54e8、内点法は 61 対 62 反復)。
greenbea・greenbeb は 100 回と 3 回を 5 回ずつ交互に: 0.266 → 0.279 秒、0.568 → 0.393 秒。pds-100 の二段解法単独は
159.5 → 116.6 秒 (前処理 50.7 → 3.5 秒)。

## 独立な成分への分割を前処理の直後に 1 回にまとめ、同時実行を組の単位で行う (採用) (2026-10-09)

それまでは同じ分割を 3 か所で別々にしていた: 二段解法の入口 (`solve_std_form_decomposed`、成分ごと)、内点法 +
クロスオーバーの入口 (`solve_ipm_crossover_split`、大きな成分は 1 つずつ・小さな成分はまとめる)、auto の内点法側
(`solve_ipm_crossover_race`、前日に追加)。auto では二段解法と内点法が同じ問題全体を受け取り、それぞれの中で分け直していた。
同時実行するか (行数 1000 以上) も成分ではなく問題全体で決めていた。

- `simplex.rs` の `solve_presolved`: 前処理の直後に組を 1 回だけ作り (`presolved_groups`: 二段解法と auto は成分ごと、
  内点法 + クロスオーバーの指定は従来の組)、組ごとに解き方を割り振る。auto で行数 `ENOMOTO_T_RACE_MIN_ROWS` 以上の組は
  同時実行、それ以外は選ばれたエンジン (`solve_simplex_block`・内点法 + クロスオーバー。どちらも中で分け直さない)。
  他の呼び出し元 (MIP など) の `solve_std_form_decomposed` はそのまま。
- `race.rs` の `solve_race_groups`: 同時実行する組が 2 つ以上なら、スレッドの配分 (二段解法 1・内点法は残り) はそのまま、
  2 つの側が組の一覧を手分けして解き、組ごとに先着を採る (内点法側は大きな組から並列に、二段解法側は小さな組から順に。
  組ごとの打ち切りのトークンと共有の下界)。
- 試して直したこと: 同時実行する組を 1 組ずつ順に解くと、fome13 (8 成分) で 18 → 35 秒 (小さな組で内点法の並列が効かない)。
- fome13 の外れ: 問題全体を 1 つの同時実行で解く版 (bcea0b5) では、内点法側が 8 成分を分けて解いても 1 成分で頂点が
  採用されないと内点法側全体が結論なしで降り、二段解法の全体を待って 83 秒になることがあった (3 回中 1 回)。組ごとに先着を
  採ると、外れた成分だけを二段解法が拾う (3 回とも 16.5〜25 秒、毎回 1 成分は二段解法が先)。

bcea0b5 との比較 (交互、目的値はすべて一致):

| 集合 | 合計 | 1 秒ずらした幾何平均 |
|---|---|---|
| Netlib 93 + Kennington 16 (3 回) | 40.34 → 39.41 秒 | 0.998 |
| Mittelmann 9 問 (5 問は 2 回、4 問は 1 回) | 782.3 → 783.6 秒 | 0.998 |

## HiGHS の IPX が速い Mittelmann の問題の内訳と、試して採らなかった案 (2026-10-09)

計測は 4 CPU (Intel Xeon @ 2.80GHz、AVX-512、SMT なし、L3 33 MiB)・メモリ 16 GB の仮想マシン。この計算機での基準 (c90aa70、
auto、`benchmarks/auto_race_mitt6_4cpu_c90aa70.jsonl`):

| 問題 | ENOMOTO | HiGHS (勝った側) | ENOMOTO の時間の行き先 |
|---|---|---|---|
| pds-100 | 136.3 秒 | 132.3 秒 (双対単体法) | 前処理 2.5 秒、二段解法が勝つ |
| supportcase10 | 21.6 秒 | 7.3 秒 (IPX、33 反復) | 内点法 (双対化) 15 秒、押し出し 6 秒 |
| qap15 | 35.0 秒 | 16.3 秒 (IPX、28 反復) | 内点法 31 秒 (33 反復)、押し出し 3.6 秒 |
| irish-electricity | 131.5 秒 | 62.5 秒 (IPX、74 反復) | 内点法 26 秒 (92 反復)、頂点の修復 59 秒 (判定に届かず)、仕上げ 30 秒 |
| physiciansched3-3 | 180.3 秒 | 57.3 秒 (IPX、59 反復) | 内点法 (双対化) 151 秒 (101 反復)、押し出し 27 秒 |
| ex10 | 186.7 秒 | 71.6 秒 (IPX、16 反復) | 内点法は因子が大きすぎて 24 秒で降り、二段解法が勝つ |

- **pds-100 の同時実行の取り合い**: この計算機では二段解法の部分が単独 108.7 秒 → auto 116.4 秒 (+7%、内点法は 3 スレッド)。
  16 論理 CPU のノートでの約 3 倍の悪化は再現しない (内点法の 15 スレッドが SMT で二段解法と同じ物理コアを分け合うか、
  メモリ帯域の取り合いの可能性。この計算機では確かめられない)。切り分け用に `ENOMOTO_T_RACE_IPM_THREADS` (内点法側の
  スレッド数、既定 0 = 残り全部) を追加した。
- **ex10**: 双対化 (構造列の平均非零数 65 が上限 45 を超えるので既定では双対化しない。`ENOMOTO_T_DUALIZE_MAX_COL_NNZ=100`) しても、
  双対 LP の正規方程式 (15,892 次元) の因子は METIS で 1.48 億 (ほぼ密)、分解 1 回 8.5e11 flop (この計算機で約 13 秒) で、
  内点法の上限 (`MAX_FACTOR_NNZ` 1 億) を超えて降りる。IPX は正規方程式を分解せず、基底を前処理にした共役勾配法で解くので
  この問題に強い。分解を使わない線形ソルバーが要る (未着手)。
- **physiciansched3-3**: 双対 LP (24,150 行) の正規方程式は METIS で nnz(L) 2,040 万、分解 1 回 3.96e10 flop (約 0.95 秒)。
  時間は反復数 (101、IPX は 59) で、歩幅は多くの反復で 0.1〜0.4、相補積の最小は平均の 1e-2〜1e-3 倍 (中心から外れている)。
  Gondzio の補正子は逆効果 (`ENOMOTO_T_IPM_GONDZIO=2` は 1,200 秒で終わらず、`ENOMOTO_T_IPM_GONDZIO_AUTO=4` は 101 → 77 反復
  だが Newton 系の解き直しが増えて分解の合計 95.5 → 141.6 秒、全体 153.6 → 358.5 秒)。
- **irish-electricity の頂点の修復**: 主実行不能 85 本の頂点を費用をずらした双対単体法で直す修復 (12,854 反復、59 秒) の後の判定
  ギャップが 2.05e-8 でしきい値 1e-8 に届かず、仕上げを元の頂点からやり直していた (10,584 反復、30 秒)。
  - 修復した基底の双対 π も下界に使う: 費用のずらしを戻すと上下限が無限の側を向く被約費用で `L(π) = -inf`、行から導いた
    範囲で測っても -7.7e6 で使えない (不採用)。
  - 判定に届かなかったとき、修復した基底から仕上げを始める: 仕上げ 40 → 83 秒、その後も解き直しが続き全体 136 → 458 秒
    (費用のずらしを戻すと双対実行不能が多く、二段解法の出発点として悪い。不採用)。
  - これまでの計測で修復が走ったのは cont11 (107 秒で採用)・irish-electricity・neos (判定に届かず) の 3 問だけ。

## クロスオーバーの基底の選択: 消去の手間が予算を超えたらマッチングによるブロック上三角の順で選び直す (採用、rmine15) (2026-10-09)

計測は 4 CPU (Intel Xeon @ 2.80GHz、SMT なし)・メモリ 16 GB。

- 原因: rmine15 (前処理後 358,395 行、双対化して内点法) の ipm_crossover 単独 852 秒のうち、内点法 346 秒の後の一次独立な m 列の
  選択 (`BasisSelector`、候補を非零の少ない順に左から 1 本ずつ LU に足す) が約 504 秒。診断の数え上げ (`ENOMOTO_DEBUG_CROSSOVER`、
  内点法を緩めた版): 候補 92,060 列で、三角求解でたどった L の列 1,356 万・**消去で触れた非零 153 億**・作った L の非零 1,527 万。
  列の順番が固定なので、早く足した列の L が長くなり (未ピボットの行が多い)、後の列がそれを何度もたどって消去していた。
- 変更 (`crossover.rs`): 行数 `ENOMOTO_T_XO_LI_MATCH_MIN_M` (既定 5 万) 以上で D が空なら、従来の順で選びながら消去の手間を数え、
  候補の列の非零数の `ENOMOTO_T_XO_LI_ELIM_BUDGET` 倍 (既定 50) を超えたら選び直す: 候補と行の二部マッチング (`graph::
  max_bipartite_matching`) から、各列の非零の行にマッチした列を先に足すブロック上三角の順 (`graph::tarjan_scc` の出力順) に並べ、
  ピボットはマッチした行を優先する (数値的に十分大きいとき、`BasisSelector::pref_row`)。三角の部分では消去もフィルも起きない。
  rmine15: 強連結成分 91,118 個 (最大 8 列)、消去 4 億回、基底の選択 148 → 4.7 秒 (選んだ列の数・頂点の採用は同じ)。
- 試して直したこと: マッチングの順を常に使うと physiciansched3-3 が auto で 171 → 300 秒。候補の 12% がマッチせず
  (90,628 中 79,688)、マッチした行を優先して選んだ基底が悪条件になり (頂点の値が最大 1.5e17、主実行不能 17,089)、頂点が採用
  されずに長い仕上げに入っていた (マッチング自体は 0.27 秒)。従来の順で安く済む問題 (physiciansched3-3 は消去 9 万回) は経路を
  変えない形にした。Fable の調査の「マッチングの計算が重い」という仮説は外れ。
- 診断用に、双対化した問題で元の問題の点を書き出す・読み込む仕組みを追加 (`ENOMOTO_DEBUG_XO_POINT_SAVE=ファイル`、
  `ENOMOTO_DEBUG_XO_POINT_LOAD=ファイル`、`ENOMOTO_DEBUG_XO_POINT_SECS` = 押し出しの締切に使う内点法の時間、既定 1e6)。
  内点法を飛ばしてクロスオーバーだけを繰り返し試せる。
- 気づいたこと: 押し出し (Megiddo 式) の締切 (内点法の時間 × 係数 + 1 秒) で打ち切られると、仕上げが桁違いに長くなる
  (physiciansched3-3 で内点法の時間を 1 秒として渡すと、9,514 本が未処理のまま仕上げ 1,400 秒)。内点法が速い計算機ほど締切が
  短くなるので、16 スレッドの計算機で起きていないか確かめる必要がある。

c475cfa との比較 (auto、1 回ずつ、目的値はすべて一致):

| 問題 | 変更前 | 変更後 |
|---|---|---|
| rmine15 | 939.9 秒 | 415.5 秒 |
| cont1 | 55.2 秒 | 28.4 秒 |
| physiciansched3-3 | 194.0 秒 | 182.7 秒 |
| 他 (irish-electricity・supportcase10・pds-100・neos・nug08-3rd・fome13・qap15・ex10・ken-18) | | ±5% 以内 |
| 12 問の 1 秒ずらした幾何平均 | | 0.871 (合計 1998 → 1421 秒) |

行数 5 万未満の問題 (Netlib 全問、ken-18 以外の Kennington) は経路が変わらない。

## 頂点の修復に非基底の上下限の向きを渡す (採用、irish-electricity) (2026-10-09)

計測は 4 CPU (Intel Xeon @ 2.80GHz、SMT なし)・メモリ 16 GB。

- 原因: 頂点の修復 (費用をずらした双対単体法、`solve_slope_intercept_dual_from_basis`) は基底だけを受け取り、非基底の変数を
  上下どちらの限界に置くかを最初から決め直していた。クロスオーバーで決まった向きが捨てられ、irish-electricity で修復 12,854 反復
  (58.3 秒)。
- 変更 (`crossover.rs`、`set_cleanup_hint`): 押し出しで決まった非基底の向きを `set_warm_nb` で渡す。`ENOMOTO_T_XO_CLEANUP_HINT`
  (ビット 1 = 修復、ビット 2 = 仕上げ、既定 1)。irish-electricity: 修復 12,854 → 8,231 反復 (58.3 → 41.8 秒)。
- 試して採らなかったこと: 仕上げにも向きを渡す (ビット 2) と irish-electricity の仕上げが 34.3 → 57.1 秒と悪化 (不採用、既定から外した)。

変更前 (ビット 0) との比較 (auto、交互に 2 回、fome13 は 4 回、目的値はすべて一致):

| 問題 | 変更前 | 変更後 |
|---|---|---|
| irish-electricity | 129.2 秒 | 114.7 秒 |
| neos | 38.8 秒 | 38.7 秒 |
| fome13 | 18.5〜32.1 秒 (二峰) | 17.1〜26.8 秒 (二峰) |
| cont11 | 900 秒で打ち切り | 900 秒で打ち切り |

fome13 は成分ごとの競争の勝ち方で 17 秒前後と 25〜32 秒前後に分かれ、両方の版で同じように出る (この変更による差ではない)。
修復は cont11・irish-electricity・neos・fome13 の一部の成分でしか走らないので、他の問題は経路が変わらない。

## 正規方程式の Woodbury の列をまとめて解く (採用、rmine15) (2026-10-09)

計測は 4 CPU (Intel Xeon @ 2.80GHz、SMT なし)・メモリ 16 GB。

- 原因: rmine15 (双対化した LP、正規方程式 42,438 次元、稠密な列 30 本を Woodbury で外す) で、分解のたびに `W = M_s^{-1} U` を
  1 列ずつ multifrontal の前進・後退代入 (行列ベクトル積、1 スレッド) で解いており、1 回 2.6 秒 × 53 回 = 140 秒
  (`ENOMOTO_DEBUG_WOODBURY` で計測)。内点法全体 (ipm_crossover 単独 354 秒) の 4 割。
- 変更: `Multifrontal::solve_multi_in_place` (k 本の右辺を行優先の作業域にまとめ、supernode ごとの演算を行列積にする) を追加し、
  Woodbury の列を束ねて解く。束の大きさは列をスレッドに等分した数 (4 本以上、`ENOMOTO_T_WOODBURY_BLOCK` (既定 64) 本以下、
  0 で従来の 1 本ずつ)、束どうしは rayon で並列。rmine15: 140 → 9.8 秒 (束 32 本・並列なしでは 20.5 秒)、ipm_crossover 単独
  354 → 232 秒。
- 経路が変わるのは稠密な列を外す問題だけ: Netlib・Kennington では fit2p、Mittelmann では cont1 (1 本) と rmine15。

変更前 (`ENOMOTO_T_WOODBURY_BLOCK=0`) との比較 (auto、交互、fit2p は 3 回・他は 2 回、目的値はすべて一致):

| 問題 | 変更前 | 変更後 |
|---|---|---|
| rmine15 | 394.1 秒 | 249.8 秒 |
| cont1 | 26.7 秒 | 25.0 秒 |
| fit2p | 0.40 秒 | 0.36 秒 |

rmine15 の内点法で残る時間: 正規方程式の反復 (1 反復 2.3 秒) の歩幅が多くの反復で 1e-3〜1e-1 と小さく 51 反復、その後
正規方程式の解の精度が落ちて拡大系に切り替え (AMD で nnz(L) 1.17 億、1 反復約 10 秒 × 9 反復)。

## 拡大系の並べ替えに METIS を使い、自前の multifrontal (LDLᵀ) で分解する (採用、rmine15) (2026-10-09)

計測は 4 CPU (Intel Xeon @ 2.80GHz、SMT なし)・メモリ 16 GB。

- 原因: rmine15 は内点法の 50 反復目で正規方程式の解の精度が落ちて拡大系に切り替える。拡大系の記号分解は AMD だけで
  nnz(L) 1.17 億・分解 1 回 4.21e11 flop (faer、1 反復約 10 秒 × 9 反復)。
- 変更 (`kkt.rs`、`AugKkt::build`): 正規方程式と同じ並べ替えの選び方 (`symbolic_with_ordering`、AMD と METIS の演算量の少ない方)
  を使う (`ENOMOTO_T_AUG_ORDER`、既定 1、0 で AMD だけ)。分解は試験用だった自前の multifrontal の LDLᵀ を既定にする
  (`ENOMOTO_T_AUG_BACKEND`、既定 2、0 で faer)。rmine15: METIS で nnz(L) 6,125 万・1.11e11 flop (METIS 6 秒)。
  ipm_crossover 単独: 変更前 231 秒 → METIS だけ 183 秒 → METIS + multifrontal 168 秒 (AMD のまま multifrontal は 252 秒で悪化)。

変更前 (`ENOMOTO_T_AUG_ORDER=0,ENOMOTO_T_AUG_BACKEND=0`) との比較 (auto、1 回ずつ、目的値はすべて一致):

| 集合 | 1 秒ずらした幾何平均 (new/base) | 合計 |
|---|---|---|
| Netlib + Kennington (109 問) | 0.998 | 44.7 → 44.1 秒 |
| Mittelmann (11 問) | 0.956 | 1019.6 → 942.5 秒 |

| 問題 | 変更前 | 変更後 |
|---|---|---|
| rmine15 | 260.6 秒 | 193.5 秒 |
| qap15 | 29.8 秒 | 26.4 秒 |
| pds-100 | 111.2 秒 | 104.9 秒 |
| irish-electricity | 110.8 秒 | 114.2 秒 |
| 他 | | ±4% 以内 |

## 内点法の 1 反復の手間: 調べて採らなかった案 (nug08-3rd ほか) (2026-10-09)

計測は 4 CPU (Intel Xeon @ 2.80GHz、SMT なし)・メモリ 16 GB。nug08-3rd (ipm_crossover 単独 122 秒、内点法 19 反復、
正規方程式 METIS nnz(L) 8,416 万・3.67e11 flop) を中心に、`ENOMOTO_DEBUG_REFINE` の分解ごとの時間 (`FACTOR mf ... t=`、
`ENOMOTO_DEBUG_MF` で multifrontal の段ごとの時間も出す) を足して調べた。

- **分解の失敗**: 11・13・15・17 反復目の分解が失敗し、正則化を強めてやり直していた (1 回約 4 秒)。faer の LLT は動的正則化で
  小さなピボットを δ = 1e-8 に置き換える (900〜1,500 個) が、その後の更新で値が溢れて NaN になる。小さなピボットを 1e64 に
  置き換えてその成分を捨てる (LIPSOL・PCx の方法、`ENOMOTO_T_NORMAL_PIVOT_DELTA=1e64`) と失敗はなくなるが、収束が遅れて
  49〜63 反復・241〜297 秒 (`ENOMOTO_T_NORMAL_PIVOT_EPS=1e-10` を併用しても 49 反復)。不採用。
- **最初の分解が遅い**: 1 回目 11〜13 秒・2 回目 6〜7 秒・以後 3.7〜4.5 秒。差はほぼ全部が前線の組み立て (extend-add) で、
  multifrontal の更新行列のプールが最初の分解で 3.7 GB (2 回目 0.64 GB、以後ほぼ 0) を新しく確保し、そのページの割り当てに
  時間がかかる (1 スレッドでも 6.5 秒の差、スレッドの取り合いではない)。L (670 MB) を先に 1 スレッドで触っておく案、glibc の
  mmap・trim のしきい値を上げる案、MADV_HUGEPAGE (この VM では最初の書き込みが 0.3 → 3.0 秒と遅くなる) はどれも効かない。
  入れ子分割の multifrontal はスタックに積む更新行列が大きいのが本質で、確保の量を減らすには前線の作り方を変える必要がある (未着手)。
- **supernode の併合** (`ENOMOTO_T_MF_AMALG=0.05, 0.2`): 2 回目以降の分解 3.8〜4.2 秒で差は揺れの範囲 (併合なし 3.8〜4.2 秒)。
  分解はすでに速く (3.67e11 flop を約 4 秒)、nug08-3rd の時間は反復数と最初の分解・分解の失敗で決まっている。
- **高精度化の段** (停止基準を満たした後の 15〜19 反復目、約 20 秒): nug08-3rd ではクロスオーバーが自明 (超基底 3 本) で不要
  だったが、他の問題のクロスオーバーの頑健さのために入れたものなので触らない。
- **押し出し (Megiddo 式) の締切**: 内点法の時間 × 1 + 1 秒。この計算機での押し出し/内点法の時間の比は physiciansched3-3 で
  27/151 秒などと余裕があり、締切に当たる問題はなかった (速い計算機で比が変わる心配は残る)。

## cont11 の後退の修正: 大きな問題の基底の選択のピボットを厳しくする・修復と解き直しの安全策 (採用) (2026-10-10)

計測は 4 CPU (Intel Xeon @ 2.10GHz、L3 260 MiB、メモリ 15 GB の仮想マシン。途中でコンテナが別の計算機に移ったため、
この節の調査はこの計算機)。

- 見つけた経緯: 最終比較 (基準 7692196) で cont11 が基準 155 秒 → 900 秒で打ち切り。それまでの A/B の問題の集合に cont11 が
  入っていなかった。
- 原因 1 (マッチングの順): 基底の選択で消去の手間が予算を超え、マッチングの順に選び直していた (`7c5a74d`、rmine15 用)。
  cont11 は最大の強連結成分が 29,434 列で、ブロック上三角にならず、超基底が 19 → 112 本に増えた。
  → マッチングの順の最大の成分が `ENOMOTO_T_XO_LI_MATCH_MAX_BLOCK` (既定 1000) 列を超えたら選び直さず、従来の順を続ける
  (rmine15 は 8 列で今までどおり)。
- 原因 2 (基底の条件): 正規方程式の並べ替えを演算量で選ぶ既定 (`373de99`、cont11 では METIS) で内点法の点がわずかに変わり、
  従来の順で選んだ基底が数値的に特異に近くなった。頂点の修復 (費用をずらした双対単体法) は 36 秒で破綻して結果なし、仕上げは
  単体法の再分解で `x_B` の不一致 (相対 0.85) から解き直しになり、900 秒で終わらない (AMD の並べ替えの点なら修復 18 秒)。
  基底の選択のしきい値つき部分ピボットの比 0.1 では、消去が長く続く (cont11 で消去 88 億回) 間に成長が重なる。
  → 行数 5 万以上 (`ENOMOTO_T_XO_LI_PIV_REL_BIG_M`) では比を 0.5 にする (`ENOMOTO_T_XO_LI_PIV_REL_BIG`)。cont11 は頂点が
  そのまま採用されて 71〜77 秒 (修復も仕上げも不要)。全問で 0.5 にすると qap15 (6,330 行) が 20.6 → 27.3 秒 (4 回ずつ) と
  フィルが増えるので、小さな問題は 0.1 のまま。0.5 と 0.1 の比較 (全問 0.5、Mittelmann 12 問 1 回): 行数 5 万以上の問題は
  cont11 以外 ±7% 以内 (rmine15 133 → 143、cont1・irish・physiciansched3-3・neos・pds-100 は同等)、Netlib・Kennington 0.999。
- 安全策 (経路が変わるのは破綻したときだけ):
  - 頂点の修復に時間の上限 (ここまでのクロスオーバーの時間の `ENOMOTO_T_XO_REPAIR_TIME_FACTOR` (既定 2) 倍、10 秒以上)。
    `ExtControl` の締切を使い、外側の締切があれば早い方。
  - 双対単体法の破綻からの解き直し: 与えられた基底から始めた求解は、1 回目が基底を取り出して消すので、解き直しは常に
    スラックの基底からだった (cont11 の仕上げ: 主実行不能 10,456 行の基底 → スラックの基底で 79,201 行、4.3 万反復で 77,273 行
    と進まない)。まず同じ基底から解き直し、それも破綻したらスラックの基底から (`ENOMOTO_T_DUAL_RETRY_WARM`、既定 1)。
    cont11 では基底そのものが特異で効かなかったが、他の破綻では有効なはず。
- 診断: `ENOMOTO_DEBUG_CROSSOVER` で修復の開始 (主実行不能の数)・諦めた理由・時間切れを出す。
- 調べて効かなかったこと: 仕上げにも非基底の向きを渡す (`ENOMOTO_T_XO_CLEANUP_HINT=3`、解き直しで向きが捨てられる)。

## 最終計測: 内点法 + クロスオーバーの高速化 (基準 7692196 → b4a4da1) (2026-10-10)

計測は 4 CPU (Intel Xeon @ 2.80GHz、SMT なし、L3 33 MiB)・メモリ 15 GB の仮想マシン、`RAYON_NUM_THREADS=4`、auto、
基準と新版を問題ごとに交互に 1 回ずつ (打ち切り 900 秒)。HiGHS 1.15.1 は同じ計算機で疑似 auto (双対単体法と IPX を
別プロセスで同時に走らせ先に結論を出した方、`scripts/auto_bench/run.py --solvers highs`)。目的値は全問で一致
(HiGHS との相対差 1e-6 以内。cont11 は HiGHS が 900 秒で解けず、基準と新版の差は相対 7e-9)。

| 集合 | 合計 (基準 → 新版、HiGHS) | 1 秒ずらした幾何平均 新版/基準 | 新版/HiGHS |
|---|---|---|---|
| Netlib 92 | 10.7 → 9.8 秒 (9.6) | 0.997 | 0.995 |
| Kennington 16 | 20.8 → 20.1 秒 (26.0) | 0.979 | 0.852 |
| Mittelmann 12 | 1986.8 → 908.1 秒 (2171.5) | **0.629** | 0.692 |

| 問題 | 基準 | 新版 | HiGHS |
|---|---|---|---|
| rmine15 | 827.6 | 169.4 | 232.6 (IPX) |
| nug08-3rd | 343.9 | 126.6 | 353.5 (単体法) |
| cont11 | 168.3 | 75.3 | 900 で解けず |
| physiciansched3-3 | 152.0 | 126.9 | 38.6 (IPX) |
| ex10 | 128.3 | 125.9 | 49.2 (IPX) |
| pds-100 | 126.9 | 100.1 | 94.8 (単体法) |
| irish-electricity | 92.0 | 76.4 | 45.7 (IPX) |
| cont1 | 39.3 | 20.0 | 273.9 (単体法) |
| neos | 38.2 | 31.3 | 124.8 (IPX) |
| qap15 | 24.5 | 25.6 | 12.1 (IPX) |
| supportcase10 | 22.9 | 15.8 | 5.6 (IPX) |
| fome13 | 23.0 | 14.8 | 40.6 (IPX) |

最初の計測で 10% 以上遅く見えた maros-r7・ken-18・osa-14 は 5 回ずつで 0.553/0.563・10.18/9.64・0.239/0.240 秒 (揺れ)。
まだ HiGHS より遅い Mittelmann の問題: physiciansched3-3 (内点法の反復数 101、IPX 59)・ex10 (分解を使わない線形ソルバーが要る)・
irish-electricity・qap15・supportcase10 (どれも IPX の方が内点法・クロスオーバーとも速い)。

この期間に採用した変更: 正規方程式の並べ替えを演算量で選ぶ・auto の内点法を成分ごと・前処理の aggregator の打ち切り・
成分への分割を 1 回に・基底の選択のマッチングの順 (rmine15)・頂点の修復に非基底の向き (irish)・Woodbury の列をまとめて解く
(rmine15)・拡大系の METIS + multifrontal (rmine15)・cont11 の後退の修正。

## HiGHS の方が速い Mittelmann の問題: Fable の調査と、試した改善策 (2026-10-10)

計測は 4 CPU (Intel Xeon @ 2.80GHz、SMT なし、L3 33 MiB)・メモリ 15 GB、`RAYON_NUM_THREADS=4`。HiGHS の方が速い 6 問
(physiciansched3-3・ex10・pds-100・irish-electricity・qap15・supportcase10) で、ENOMOTO (ipm_crossover 単独と auto、診断出力付き)
と HiGHS (IPX のログ付き、双対単体法) を 1 本ずつ順に計測し、ログを Fable の調査 4 本 (計測はせずログとコードだけ) に渡した。

### 調査の要点

| 問題 | ENOMOTO | HiGHS | 差の主因 (調査) |
|---|---|---|---|
| physiciansched3-3 | ipm_crossover 117 秒 (内点法 101 反復 96 秒、押し出し 19.5 秒) | IPX 38.6 秒 (59 反復 26.7 秒、クロスオーバー 7.4 秒) | 反復数。it 10〜59 の歩幅の中央値 0.1〜0.14 (IPX 0.4〜0.56)、相補積の最小/平均 1e-3〜1e-2 が続く。1 反復は分解 0.65 秒で 61 GFLOP/s (上限近く) |
| ex10 | ipm_crossover 172.6 秒 | IPX 50.2 秒 (16 反復) | 内点法は IPX と互角 (16 反復、拡大系 METIS 3,649 万)。**押し出しの 2,067 本目の再分解で基底が特異になり、内点法の結果を捨てて二段解法で一から解き直す (120 秒)**。正規方程式の記号分解 (捨てる) に 18 秒 |
| pds-100 | auto 100〜116 秒 (二段解法) | 双対単体法 96.3 秒 (逐次の経路、284,637 反復) | 反復数は ENOMOTO が 0.44 倍、1 反復が約 2.7 倍遅い (密な rho・tau の反復の全走査の経路) |
| irish-electricity | auto 77 秒 | IPX 48.4 秒 | 内点法の終盤に修正子の Newton 系の残差が 1e-8 → 1e4 と破綻して 37 反復空回り。頂点の修復のギャップ 1.204e-8 が 1e-8 に届かず仕上げ 29.7 秒 |
| supportcase10 | 15〜16 秒 | IPX 5.6 秒 | 内点法 1 反復 0.285 秒 (IPX は CG で 0.13 秒) と押し出し 4.5 秒 (6,308 ピボット、IPX 310) |
| qap15 | 25〜30 秒 | IPX 単独 25.0 秒 (ベンチマークの 12.1 秒は再現せず) | ほぼ互角。分解の破綻 5 回と押し出し 3 秒 |

### 採用

- **正規方程式の METIS を、AMD の因子が上限の 4 倍を超えるときは試さない** (`ENOMOTO_T_CHOL_SKIP_METIS_RATIO`、既定 4、
  0 で使わない。上限のない拡大系への切り替えでは使わない)。ex10: 内点法の準備 21.7 → 11.3 秒 (ipm_crossover 単独
  172.6 → 156.8 秒)。auto では二段解法が勝つので変わらない。経路が変わるのは AMD の nnz(L) が 4 億を超える問題だけ
  (調べた 6 問では ex10 だけ。METIS の nnz(L) はこれまで AMD の 0.3〜0.5 倍で、上限に収まる見込みがない)。

### 試して採らなかった案

- **Mehrotra の歩幅の決め方** (IPX の `StepSizes`、塞ぐ成分の相補積を全歩の平均の 1/10 以上に保ち `[0.9 max, 1]` に収める。
  試験用 `ENOMOTO_T_IPM_STEP_RULE=1` として実装したが採らずに消した): physiciansched3-3 で 101 → 103 反復、歩幅は it 10 以降
  0.02〜0.2 のまま、続けて走った内点法も 93 反復で全体 117 → 296 秒。歩幅が小さいのは歩幅の決め方ではなく方向そのもの。
- **修正子の残差で終盤の空回りを検知** (`ENOMOTO_T_IPM_CORR_ACC`、コードは既定 0 で残す): irish-electricity の修正子の
  残差は 1 反復おきに破綻するので、3 反復続けて超える条件では発火しない。1 回で発火 (`_K=1`) させると内点法は 92 → 64 反復
  (22 → 15 秒) になるが、頂点の修復のギャップは 1.15e-8 で採用されず、仕上げの時間が大きく揺れる (単独で 70.7 秒、`_K=2`
  では 274 秒)。全体の比較 (auto、Mittelmann 12 問) で irish-electricity 77 → 204 秒、幾何平均 1.093 で不採用。
- **押し出しの再分解の失敗で内点法の結果を捨てない** (ex10): (a) 最後のピボットを戻す → 戻した基底も特異で効かない。
  (b) 押し出しのピボットの比を厳しく (`ENOMOTO_T_XO_MEGIDDO_PIV` 1e-7 → 1e-4・1e-2) → 同じく 2,350 本前後で特異。
  (c) 稠密切替をやめる (`ENOMOTO_T_XO_MEGIDDO_DENSE=0`) → 同じ。(d) 特異になった基底を基底の選択に通し直して一次独立な列と
  スラックで作り直す → 外れた列は 12 本だが作り直しに 87.7 秒 (密な基底)、締切で 9,126 本が未処理になり修復 (主実行不能
  7,839) が 600 秒で終わらない。必要なのは LU の分解の中で特異なピボットをスラックに差し替える仕組み (HiGHS の
  rank deficiency の扱い) で、未着手。

### 未着手の提案 (Fable の調査から)

- multifrontal の三角求解の並列化 (irish 求解 11.4 秒、supportcase10・qap15 各約 2 秒)。正規方程式の組み立ての並列化 (irish 2.7 秒)。
- pds-100: BFRT のフリップがある反復でも部分 tau を使う (`slope_intercept_dual.rs` の `partial_tau && !combined_pending`)、
  rho が密な反復の全走査の経路の O(m) の補助パスを減らす。
- physiciansched3-3・supportcase10: 押し出しで残す超基底を境界に近い列にする (基底の候補の順を 2 段に)。
- qap15: 従属な等式行 (632 行、HiGHS は前処理で除く) による分解の破綻。

## 大きな問題の基底の候補の順: 候補が m を超える本数だけ境界に近い列を後ろへ (採用、supportcase10) (2026-10-10)

計測は 4 CPU (Intel Xeon @ 2.80GHz、SMT なし、L3 33 MiB)・メモリ 15 GB、`RAYON_NUM_THREADS=4`。Fable の調査 (上の節) の案。

- 原因: supportcase10 (双対化、105,209 行) は基底の候補 B が m を 5,211 本超え、非零の少ない順に選ぶと、基底に入らずに残る
  超基底 6,775 本は「境界から遠い (明らかに内点の) 密な列」になり、Megiddo 式の押し出しで 6,308 本が基底変数にふさがれて
  ピボットする (4.3 秒、IPX は 310 ピボット)。
- 試したこと: 全体を距離 / |s_j| の順 (`ENOMOTO_T_XO_LI_ORDER=1`、従来からある試験用) → supportcase10 は押し出し 4.2 → 0.17 秒・
  全体 15.2 → 11.1 秒だが physiciansched3-3 は 109 → 466 秒。絶対のしきい値で 2 段 (`=2`、`ENOMOTO_T_XO_LI_TIER`) → 1〜1e8 では
  何も変わらず 1e10 でだけ効く (尺度に依存するので採らない)。
- 採用: 相対の 2 段 (`=3`): 候補が m を超える本数だけ、距離 / |s_j| の小さい候補を後ろへ (段の中は非零の少ない順)。
  行数 5 万以上 (`ENOMOTO_T_XO_LI_PIV_REL_BIG_M`) で既定、それ未満は従来の順 (qap15 (6,330 行) は 3 で基底の選択のフィルが増え
  900 秒で終わらない)。`ENOMOTO_T_XO_LI_ORDER` で固定できる。
- 行数で変わる既定は `tunable!` (既定値ごと呼び出し箇所で覚える) を使わず環境変数を別に読む。

全問 `=3` と既定 (従来の順) の比較 (auto、1 回ずつ、目的値はすべて一致):

| 集合 | 1 秒ずらした幾何平均 | 備考 |
|---|---|---|
| Netlib + Kennington (109 問) | 1.000 | 5 万行以上は ken-18 などで経路が変わるが同等 |
| Mittelmann 12 問 | (qap15 の打ち切りを含めると 1.318) | 5 万行以上の 7 問: supportcase10 17.3 → 13.8 秒、他 (cont1・cont11・irish・rmine15・physiciansched3-3・neos・pds-100 等) は ±5% 以内 |

採用した形 (5 万行以上だけ) では qap15 など 5 万行未満の問題の経路は変わらない (qap15: 押し出しのピボット 2,198 本で同じ)。

## multifrontal の三角求解の木による並列化 (試験用、既定 0) と、irish-electricity の仕上げの破綻 (2026-10-10)

計測は 4 CPU (Intel Xeon @ 2.80GHz、SMT なし、L3 33 MiB)・メモリ 15 GB、`RAYON_NUM_THREADS=4`。

- **三角求解の並列化** (`ENOMOTO_T_MF_PAR_SOLVE=1`、`multifrontal.rs` の `solve_in_place_tree`): 前進は supernode ごとに子の
  更新ベクトルを子の順に集めて自分の列を解き、`-L21 y` を親へ返す (独立な部分木は並列)。後退は祖先の値だけを読むので親の後に
  子どうしを並列。足す順はスレッド数によらない (従来の逐次とは違う)。反復改良の残差は従来と同じ水準 (1e-13〜1e-8)。
  ipm_crossover 単独: supportcase10 求解 1.92 → 1.63 秒 (全体 11.9 → 11.2 秒)、physiciansched3-3 求解 20.3 → 15.6 秒・内点法
  101 → 94 反復 (経路が変わった) で 118.3 → 104.9 秒。1 反復の求解は 2 割ほどしか速くならない (根に近い大きな supernode を
  1 本の右辺で逐次に解くのが残る)。**irish-electricity は 79 → 265 秒** (内点法は 70 反復で早く終わるが、下の仕上げの破綻で
  二段解法の一からの解き直しになる)。既定にはしない。
- **irish-electricity の仕上げの破綻** (今回の何度かの試験で、内点法の点がわずかに変わると 70〜80 秒が 200〜280 秒になる原因):
  頂点の修復が採用されない (ギャップ 1.15〜1.2e-8 > 1e-8) と元の頂点から仕上げ (費用をずらした双対単体法) に入り、主ループは
  12,028 反復で正しい目的値 2,539,279.3866 (前処理後) に達するが、費用のずれを戻すと双対実行不能 808 列で主単体法に引き継ぎ、
  その主単体法の再分解が特異で失敗して結果なし → 二段解法を一から (190 秒)。
  - 引き継ぎの失敗を特異基底の破綻として印を付け、安全なピボットで同じ基底から解き直す案: 同じ所で同じく失敗し (決定的)、
    スラックの基底からの解き直しになるだけ (265 → 282 秒)。採らない。
  - ex10 (押し出しの再分解)・cont11 (修復・仕上げ) と同じく、根は「途中の基底が数値的に特異になると LU が失敗して上の段が
    全部捨てる」こと。LU の分解の中で特異なピボットの列を空いた行のスラックに差し替えて続ける仕組み (HiGHS の rank deficiency
    の扱い) が 3 問に共通の対策 (未着手)。

## 数値的に特異な基底の救済 (LU の rank deficiency の扱い) と、仕上げの主単体法の相対ピボット (採用) (2026-10-10)

計測は 4 CPU (Intel Xeon @ 2.80GHz、SMT なし、L3 33 MiB)・メモリ 15 GB、`RAYON_NUM_THREADS=4`。ex10・cont11・irish-electricity に
共通の「途中の基底が数値的に特異になると LU が失敗して上の段が全部捨てる」への対策。波及を抑えるため段階に分けた。

1. **LU の部品** (`lu.rs` の `rank_deficient_remainder`、`basis_kernel.rs` の `factorize_basis_repair`): 普通に分解して成功すれば
   何も変えない (経路は同じ)。失敗したら稠密切替なしの疎な Markowitz 分解でピボットの取れなかった残りの列・行を求め、残りの
   列 (基底の位置) を残りの行のスラックに差し替えて分解し直す (HiGHS と同じ)。単位列は行が残る限り消去で値が変わらず必ず
   ピボットに取れるので、残りの列にスラックは入らない。既存の呼び出しは変えていないので経路は全問で同じ。
2. **クロスオーバーの押し出し** (`ENOMOTO_T_XO_MEGIDDO_REPAIR`、既定 0): ex10 は 2,067 本目の再分解で特異になる所を 4 列の
   差し替えで続けられたが、締切 (内点法の時間 + 1 秒) で 3,806 本が残り、頂点の主実行不能 2.9 万で仕上げが 600 秒で終わらない。
   締切を 3 倍にしても 814 本残り主実行不能 2.8 万 (差し替え後も基底の条件が悪い)、押し出し自体も約 110 秒で二段解法 (120 秒) に
   勝てない。既定にしない。
3. **仕上げの主単体法への引き継ぎ** (`run_phase2_incremental`、仕上げと篩い分け法で使う):
   - 再分解が特異で失敗したら [`factorize_basis_repair`] で救済する (`try_refactorize_repair`、`ENOMOTO_T_PRIMAL_BASIS_REPAIR`、
     既定 1)。外れた列は近い方の境界へ。
   - irish-electricity では救済しても主単体法が発散した (1,000 反復で目的値 2.5e6 → 5.5e25、双対実行不能 1 万列): 比率テストの
     ピボットの下限が絶対値 1e-7 だけで、小さなピボットを取って基底が壊れていた。**相対の下限** `|alpha_i| >= r max|alpha|`
     (`ENOMOTO_T_PRIMAL_REL_PIVOT`、既定 1e-5) を足した。1e-7 では同じく発散、1e-5 なら引き継ぎ 1,227 反復・3.4 秒。
   - irish-electricity の破綻する経路 (内点法の点が変わる設定、`ENOMOTO_T_MF_PAR_SOLVE=1`) で 265 → 79 秒 (二段解法の一からの
     解き直しがなくなった)。

両方なしと既定 (救済 + 相対ピボット) の比較 (auto、交互に 1 回、目的値はすべて一致):

| 集合 | 1 秒ずらした幾何平均 | 合計 |
|---|---|---|
| Netlib + Kennington (109 問) | 1.000 | 32.85 → 33.00 秒 |
| Mittelmann 12 問 | 0.992 | 962 → 956 秒 |

pds-100 は 1 回目 102.3 → 112.1 秒だったが 3 回ずつで中央値 105.7 → 102.5 秒 (揺れ)。既定の経路ではこの比較の Mittelmann で
引き継ぎの破綻が起きていないので時間はほぼ同じで、効くのは破綻する経路 (上の irish の例) の頑健さ。

## multifrontal の三角求解の木による並列化を既定に (採用) (2026-10-10)

計測は 4 CPU (Intel Xeon @ 2.80GHz、SMT なし、L3 33 MiB)・メモリ 15 GB、`RAYON_NUM_THREADS=4`。

上の「三角求解の木による並列化」(`ENOMOTO_T_MF_PAR_SOLVE`) は irish-electricity の仕上げの破綻 (79 → 265 秒) で既定にできなかった。
仕上げの主単体法の救済と相対ピボット (上の節) の後で測り直した (既定 0 と 1、auto、交互に 1 回、目的値はすべて一致):

| 集合 | 1 秒ずらした幾何平均 | 合計 |
|---|---|---|
| Netlib + Kennington (109 問) | 0.997 | 34.46 → 33.32 秒 |
| Mittelmann 12 問 | **0.968** | 981.6 → 952.8 秒 |

physiciansched3-3 143.8 → 125.9 秒、rmine15 180.4 → 168.2 秒、neos 33.8 → 31.0 秒。irish-electricity は 80.7 → 87.4 秒 (破綻は
起きない。揺れの範囲)。既定を 1 にした。

## 修正子の残差で内点法の終盤の空回りを検知する (採用、irish-electricity) (2026-10-10)

計測は 4 CPU (Intel Xeon @ 2.80GHz、SMT なし、L3 33 MiB)・メモリ 15 GB、`RAYON_NUM_THREADS=4`。

上の「修正子の残差で終盤の空回りを検知」(`ENOMOTO_T_IPM_CORR_ACC=2`、`_K=1`: 修正子の Newton 系の相対残差が 1e-6 を超えたら
ρ・δ を 1e-8 に上げて近接中心を置き直す) は、irish-electricity の仕上げの破綻で 77 → 204 秒になり採らなかった。仕上げの主単体法の
救済・相対ピボットと三角求解の並列化の後で測り直した (既定と `=2,_K=1`、auto、交互に 1 回、目的値はすべて一致):

| 集合 | 1 秒ずらした幾何平均 | 合計 |
|---|---|---|
| Netlib + Kennington (109 問) | 0.998 | 34.30 → 31.15 秒 |
| Mittelmann 12 問 | 0.994 | 951.3 → 945.6 秒 |

irish-electricity 88.9 → 70.9 秒 (内点法 92 → 64 反復)。ex10 136.6 → 148.6 秒は auto で二段解法が勝つ問題で、これまでも 120〜148 秒で
揺れている。既定を `=2`、`_K=1` にした。

## この回の最終計測: HiGHS の方が速い問題の改善 (基準 b4a4da1 → 08904c1) (2026-10-10)

計測は 4 CPU (Intel Xeon @ 2.80GHz、SMT なし、L3 33 MiB)・メモリ 15 GB、`RAYON_NUM_THREADS=4`、auto、基準と新版を交互に 1 回ずつ。
目的値は全問で一致。

| 集合 | 合計 (基準 → 新版) | 1 秒ずらした幾何平均 新版/基準 |
|---|---|---|
| Netlib + Kennington (109 問) | 33.49 → 31.87 秒 | 0.999 |
| Mittelmann 12 問 | 1029.5 → 970.5 秒 | **0.933** |

| 問題 | 基準 | 新版 | HiGHS (10-10 の計測) |
|---|---|---|---|
| irish-electricity | 90.9 | 73.2 | 45.7 |
| physiciansched3-3 | 143.4 | 123.8 | 38.6 |
| supportcase10 | 17.9 | 13.7 | 5.6 |
| rmine15 | 179.4 | 168.2 | 232.6 |
| neos | 32.6 | 29.2 | 124.8 |
| pds-100 | 118.0 | 111.8 | 94.8 |
| ex10 | 142.0 | 149.9 | 49.2 |
| qap15 | 28.9 | 30.8 | 12.1 (IPX 単独では 25.0) |
| 他 (nug08-3rd・fome13・cont1・cont11) | | ±10% 以内 | |

この回の計測は全体に前回 (10-10 の最終計測) より遅く出ている (基準の irish-electricity 76〜78 → 91 秒など、同じ種類の計算機
でもコンテナの割り当てで揺れる)。HiGHS の時間は前の計測のものなので、HiGHS との比 (新版 0.716、基準 0.768、cont11 を除くと
新版 0.863) は目安。

この回に採用した変更: 大きな問題の基底の候補の相対の 2 段の順 (supportcase10)、見込みのない METIS を省く (ex10 の準備)、
仕上げの主単体法への引き継ぎの特異の救済と相対ピボット (irish-electricity の破綻)、三角求解の木による並列化
(physiciansched3-3・rmine15)、修正子の残差による終盤の空回りの検知 (irish-electricity)。

## 内点法のマルチフロンタル法: 更新行列の台形の形・細い supernode の併合・大きな前線のかたまりごとの Cholesky (採用)、4 スレッドの不具合の修正 (2026-10-13〜14)

計測は 4 CPU (Intel Xeon @ 2.10GHz、メモリ 15 GB の仮想マシン)、Mittelmann 10 問 (内点法 + クロスオーバー、
`scripts/mf_bench/`)。結果は `benchmarks/mf_bench/`、調査は `analysis/mf_regressions_and_fome13_hang_20261013.md`。
なお `solve` の `threads` の既定は 1 (76ee69e 以降) なので、指定しない計測は 1 スレッド。

- 既定にしたもの (`src/interior_point/multifrontal.rs`):
  - 更新行列を幅 128 の列のかたまりごとの台形で持つ (`ENOMOTO_T_MF_PACKED`、確保と 0 埋めがほぼ半分)。
  - 細い supernode の併合 (`ENOMOTO_T_MF_AMALG=64`。以前からあった機能で、既定 0 だった。nug08-3rd だけで試して差なしだった)。
  - 並列に計算する大きな前線の対角ブロックの Cholesky をかたまりごとに (`ENOMOTO_T_MF_BCHOL`、faer の並列 Cholesky は 4 コアで伸びない)。
- 分解の累計の幾何平均の比 (変更前比): 1 スレッド 0.771 (s250r10 0.389、square41 0.377、nug08-3rd 0.830、ns1688926 1.165 は
  内点法の終わりの点がずれて仕上げの単体法が 8 秒延びた当たり外れ)、全体の時間 0.824。4 スレッド 0.832。最大常駐メモリは
  qap15・square41・nug08-3rd で約半分。4 スレッドの square41 は変更前がアドレス空間 13.5 GB を超えて異常終了、今は 4 GB。
- 採らなかったもの (試験用のまま): 子の更新行列を受けていない節点の更新行列を親の前線へ直接書く (`ENOMOTO_T_MF_DIRECT`、
  1.045 倍で遅い)、大きな前線の三角行列の解法を行のかたまりごとに並列に (`ENOMOTO_T_MF_PAR_TRSM`)・L のかたまりの 0 埋めを
  並列に (`ENOMOTO_T_MF_PAR_PREP`) (合わせて 0.988 倍、効果が小さい)。4 スレッドの分解の壁時計は消去木の最長経路 (根の近くの
  大きな前線) で決まり、その中の密な演算はすでに上限に近い。
- 4 スレッドの不具合の修正: fome13 が数十回に 1 回止まる (仕上げの主単体法の発散・循環) / 誤った結論 (`infeasible_or_unbounded`)
  / 目的値が実行ごとに揺れる。真の原因は METIS の同時呼び出し (並べ替えが実行ごとに変わる) で、Mutex で 1 つずつ呼ぶ。
  併せて warm start の LU の検算、解き直しの印の保護、仕上げの主単体法の破綻の検出 (`ENOMOTO_T_PRIMAL_BLOWUP_GUARD`) を入れた。
  修正後は 4 スレッドの fome13 を 100 回解いて目的値がすべて一致。

## 同時実行 (auto) では頂点の修復に時間の上限をかけない (採用、irish-electricity) (2026-10-14)

計測は AMD Ryzen (16 論理 CPU)・Windows・メモリ 15 GB、`auto`、`threads=16`、develop `dc3c9ba` + この変更。

- 見つけた経緯: Mittelmann 全問の比較 (`scripts/auto_bench/mitt_full.py`) で irish-electricity が 234 秒 (二段解法の勝ち)。
  クラウド (4 コア、`ipm_crossover`) では 48.6 秒。同じ計算機で `ipm_crossover` 4/16 スレッド・`auto` 4 スレッドは 26〜30 秒、
  `auto` 16 スレッドだけ 186 秒。内点法 (60 反復) から Megiddo 式の押し出しまでは 4 通りとも同じ。
- 原因: 頂点の修復の時間の上限 (ここまでのクロスオーバーの時間の 2 倍、`ENOMOTO_T_XO_REPAIR_TIME_FACTOR`、cont11 用の安全策、
  `b4a4da1`) が約 15〜16 秒で、修復にかかる時間 (14〜16.6 秒) とほぼ同じ。`auto` 16 スレッドでは修復がわずかに遅く上限を超え、
  修復した基底からの仕上げ (150 秒超) に進んで二段解法に負けていた。
- 対策: 二段解法と同時に解いているとき (共有の下界がある) は上限をかけない (`ENOMOTO_T_XO_REPAIR_TIME_FACTOR_RACE`、既定 0)。
  修復が長引いても二段解法が先に結論を出すので、上限の役目 (止まらないこと) は同時実行が果たしている。
  `ipm_crossover` 単独では従来どおり 2 倍。

| 問題 (auto 16 スレッド、2 回ずつ) | 上限あり (従来) | 上限なし (新) |
|---|---|---|
| irish-electricity | 207.2 / 217.4 秒 (二段解法の勝ち) | 28.8 / 33.3 秒 (修復の頂点、ギャップ 9.4e-9) |
| cont11 | 55.4 / 54.1 秒 | 54.7 / 54.6 秒 (修復を通らず頂点をそのまま採用、影響なし) |

- 残り: 修復の頂点の目的値は 2546254.5834 (最適値 2546254.5633 と相対 7.9e-9。受理の閾値 1e-8 以内)。修復を打ち切った後の
  仕上げが、クラウドの調査 (11 秒) と違い 150 秒以上かかる理由は未調査。

## HiGHS に負けている問題の調査: 押し出しの特異で諦める・METIS を選ぶ基準 0.8 → 0.9 (採用) (2026-10-14)

計測は AMD Ryzen (16 論理 CPU)・Windows・メモリ 15 GB、`auto`、`threads=16`、各 2 回。HiGHS 1.15.1 疑似 auto との比較で
負けていた問題 (irish-electricity は前の節で解決) を調べた。

- ex10 (HiGHS 46 秒、IPX 16 反復): 双対化した内点法 (15 秒) の点から超基底 14,618 本。Megiddo 式の押し出しが途中の再分解で
  基底が特異になり結果なし → 元の問題で内点法をやり直す (19 秒) → 押し出しが締切 (約 20 秒) で 4,586 本残して諦める →
  二段解法 (単独で 96 秒、同時実行では 104〜122 秒) の勝ち。締切を外すと押し出しは 238 秒 (再分解 155 回で 167 秒) かかり、
  終わった頂点は主実行不能 3.2 万 (最大 0.5) で数値が崩れている。稠密切替を切っても 103 秒・主実行不能 3.4 万。
  双対 LP のままクロスオーバーする旧経路 (`ENOMOTO_T_XO_DUALIZE_BACK=0`) は 400 秒で終わらない。
  → 押し出しの途中で基底が特異になったら、時間切れと同じく諦めた印を立て、元の問題で内点法をやり直さない
  (`ENOMOTO_T_XO_SINGULAR_GIVEUP`、既定 1)。やり直しの内点法が同時実行の二段解法と計算資源を取り合っていた分が減る。
- physiciansched3-3 (HiGHS 46 秒、IPX 59 反復): 双対化した内点法が 94 反復 (75〜84 秒、うち分解 56 秒)。12〜56 反復目で
  歩幅 0.03〜0.2・min(sz)/μ 1e-3 と中心から外れて進まない。Gondzio の補正 (`ENOMOTO_T_IPM_GONDZIO` 1/4) は反復 89/75 に
  減るが求解が増えて合計は同じ (72 秒)。双対化しないと 124 秒。正規方程式の並べ替えは METIS/AMD の演算量の比が 0.856 で
  AMD (基準は 0.8 倍未満で METIS) だった。
  → 基準を `ENOMOTO_T_CHOL_ORDER_METIS_RATIO` (既定 0.9) に。因子の非零 2,900 万 → 2,200 万。
  手元の Mittelmann 16 問で比を調べると 0.8〜0.9 は physiciansched3-3 (0.856) と ex10 の双対 LP (0.881) だけ
  (ほかは 0.07〜0.65 か 0.97 以上で選択は変わらない)。

| 問題 (auto 16 スレッド、2 回) | 従来 | 新 (両方) | 特異で諦めるだけ | METIS 0.9 だけ |
|---|---|---|---|---|
| physiciansched3-3 | 94.0 / 90.4 秒 | 89.5 / 86.6 秒 | ― | ― |
| ex10 | 112.1 / 113.1 秒 | 106.5 / 105.9 秒 | 104.5 / 103.5 秒 | 111.7 / 110.7 秒 |

- 残り (未実装): ex10 は押し出しが数値的に崩れる (IPX は 16 反復の点から単体法 0 反復で頂点に着く)。physiciansched3-3 は
  内点法の反復数 (94 対 59) と求解の重さ (Gondzio の補正 1 回あたり分解の約 1/5)。同時実行で二段解法が内点法側と
  計算資源を取り合う (ex10: 単独 96 秒 → 同時実行 104 秒以上)。

## 押し出しに BasisKernel の照合と x_B の残差の検査、時間の上限 2 倍、収束しない点からの頂点で諦める (採用、ex10) (2026-10-14)

計測は AMD Ryzen (16 論理 CPU)・Windows・メモリ 15 GB。ex10 が HiGHS (46 秒) に負けていた原因の続き。

- 原因: 双対化した内点法の点からの Megiddo 式の押し出しで、FT 更新を 300 回まで重ねた LU の誤差で基底が特異と判定され、
  押し出し全体を捨てていた (締切を外しても、再分解 155 回で 238 秒、頂点は主実行不能 3.2 万)。更新の上限を 150 に下げると
  通る (24.6 秒) が、回数ではなく LU の誤差で再分解すべき。
- 対策 1 (`BasisKernel`): 双対単体法の主ループの安全機構のうち、ピボットの 2 通りの値の照合 (`pivot_agrees`、
  `pivot_values_agree`、更新 0 回の直後は照合しない) と、実際の行列での `x_B` の残差 (`basic_residual`) を `BasisKernel` の部品にした。
  主ループはまだ自前の実装を使う (桁違いの検査・特異になるピボットの事前検査・`x_B` のずれの段階的な緩和などと合わせた
  移行は別の作業)。
- 対策 2 (押し出し): 基底を入れ替える**前**に照合し、合わなければこのピボットを捨てて今の基底を再分解し、同じ列をやり直す
  (`ENOMOTO_T_XO_MEGIDDO_VERIFY`、既定 1)。入れ替えてから再分解すると不正確なピボットで動かした `x_B` が残り、pilot.ja が
  0.08 → 0.37 秒 (頂点が主実行不能 59、最大 4.5e4)。ex10 は照合 10 回 (再分解 34 回) で押し出し 24.8 秒。
  `x_B` の残差の検査は 200 回の更新ごと、許容誤差は主ループの緩和の上限 `XB_DRIFT_TOL_MAX` (1e-4) (`ENOMOTO_T_XO_MEGIDDO_XB_CHECK`、
  `ENOMOTO_T_XO_MEGIDDO_XB_TOL`)。主ループの出発点 1e-8 では pds-100 で 26 回余計に再分解し、押し出しが 16.0 → 19.7 秒。
- 対策 3: 押し出しの時間の上限を内点法の時間の 2 倍 (従来 1 倍) に (`ENOMOTO_T_XO_MEGIDDO_TIME_FACTOR`)。ex10 は内点法 16 秒、押し出し 25 秒。
- 対策 4: 収束しなかった内点法の点 (残差で受理) から作った頂点の主実行不能が修復の対象 (`ENOMOTO_T_XO_REPAIR_MAX`) を超えたら
  クロスオーバーを諦める (`ENOMOTO_T_XO_UNCONVERGED_GIVEUP`、既定 1)。pilot.we: 照合で押し出しが特異にならずに通るように
  なった結果、主実行不能 300 (最大 1.35e11) の頂点から仕上げに回って 0.14 → 0.26 秒になっていた。

| 問題 (auto 16 スレッド、1 回) | 従来 | 新 |
|---|---|---|
| ex10 | 103.8 秒 (二段解法の勝ち) | **44.2 秒** (内点法 + クロスオーバー、HiGHS 46 秒) |
| irish-electricity / qap15 / cont1 | 28.9 / 15.7 / 14.3 秒 | 26.0 / 14.2 / 17.5 秒 |
| nug08-3rd / fome13 / cont11 / supportcase10 / physiciansched3-3 / neos / pds-100 | ±3% 以内 | |

Netlib 93 問 (`ipm_crossover`、3 回の中央値): 1 秒ずらした幾何平均 0.0593 → 0.0594 秒、1.3 倍以上変わった問題なし、状態・目的値は
全問一致。cont1 は前の計測では新 13.1 / 旧 15.3 秒で、押し出しは 4 本だけなのでばらつきとみる。

## BasisKernel 段階 4: 双対単体法の主ループのピボットの安全機構と x_B のずれの検査を BasisKernel へ (採用、経路は不変) (2026-10-14)

- ピボットの照合 (`pivot_values_disagree`、更新 0 回の直後は照合しない)、桁違いの検査 (`pivot_grossly_inconsistent`)、
  特異になるピボットの事前検査 (`pivot_makes_singular`、試し分解は呼び出し側の閉包) を `basis_kernel` の関数にし、
  主ループ・仕上げのループ・クロスオーバーの押し出しが同じ判定を使う。
- `x_B` のずれの検査の方針と状態 (許容誤差の段階的緩和、再分解直後の残差、相対判定、標本の事前検査と全体の検査の周期、
  新規残差の下限) を `basis_kernel::XbDriftGuard` にまとめた。残差そのもの (基底・傾きの 2 チャネル) は主ループが測る。
  環境変数の名前と判定の順序は従来どおり。
- 主ループに残したもの: 照合の失敗時の処理 (ピボットを捨てて `(r, q)` を禁止し、再分解・再同期して選び直す)、安全モード
  (`safe_pivot`)、被約費用 `d` のずれ・条件数・実行不能の検査 (傾き・切片法に固有)。
- 確認: Netlib 93 問 + Kennington 16 問を二段解法で解き、反復回数・再分解の回数と理由 (`ENOMOTO_PROF_PHASES_EXT`)・状態・
  目的値が 109 問すべてで移行前と一致 (移行前の同じビルド 2 回でも全問一致で、揺れる問題はない)。Netlib 93 問 5 回の中央値で
  0.05 秒以上の 19 問の比の幾何平均 1.0065 (最大 1.034、最小 0.981)、合計 14.06 → 14.21 秒 (配置の差とみる)。

## 同時実行では押し出しに時間の上限をかけない (neos-5251015)・faer の分解でも Woodbury の稠密な列を束ねて並列に解く (stormG2_1000) (採用) (2026-10-15)

計測は AMD Ryzen (16 論理 CPU)・Windows・メモリ 15 GB、`auto`、`threads=16`。Mittelmann 全問の比較 (dd9ceef 相当) で
HiGHS より遅い・解けなかった問題の続き。

- neos-5251015 (結論なし、HiGHS 376 秒): 内点法 (12 反復、9 秒) の点で上下限の間の列が行数より 9.3 万本多く、Megiddo 式の
  押し出しが上限 (内点法の 2 倍 + 1 秒 = 19 秒) で 7.8 万本残して諦め、同時実行の二段解法も解けない (単独で 600 秒、実行不能な
  行が 11 万 → 22 万と増え続ける。同時実行では 115 秒で解き直しに入り結論なし)。上限なしなら押し出し 123 秒で頂点がそのまま
  最適 (134 秒)。→ 同時実行のときは押し出しに上限をかけない (`ENOMOTO_T_XO_MEGIDDO_TIME_FACTOR_RACE`、既定 0 = 上限なし。
  頂点の修復の上限と同じ考え方。`ipm_crossover` 単独では内点法の 2 倍のまま)。
- stormG2_1000 (249 秒、HiGHS 100 秒): 内点法 109 反復に 242 秒、うち分解 186 秒。正規方程式の因子は小さく (nnz(L) 458 万、
  8.6e7 flops) faer が simplicial を選ぶのでマルチフロンタル法を使わず、稠密な列 119 本の Woodbury の `W = M_s^{-1} U` を
  1 本ずつ逐次に解いていた (マルチフロンタル法の経路は束ねて並列に解く)。→ faer の経路でも列を束ねて複数の右辺を 1 回で解き、
  束どうしを並列に回す (`ENOMOTO_T_WOODBURY_FAER_PAR`、既定 1)。反復・残差・目的値は同じで、内点法 242 → 114 秒。

| 問題 (auto 16 スレッド、1 回) | 従来 | 新 | HiGHS |
|---|---|---|---|
| neos-5251015 | 結論なし (227 秒) | **151 秒** (内点法 + クロスオーバー) | 376 秒 |
| stormG2_1000 | 221 秒 (二段解法) | **163 秒** (内点法 + クロスオーバー) | 100 秒 |

Netlib 93・Kennington 16 (auto 16 スレッド、3 回の中央値) は 1 秒ずらした幾何平均 0.0606 → 0.0602 秒・0.795 → 0.799 秒で、
1.3 倍以上変わった問題なし、状態・目的値は全問一致。
- 残り: savsched1 は押し出しの上限を外しても超基底 20.4 万本に 581 秒 (FTRAN 260 秒・BTRAN 166 秒) で時間切れ
  (HiGHS は IPX で 258 秒)。physiciansched3-3 は内点法の反復数 (94 対 IPX 59)。

## 双対化した問題の内点法の前に行・列をそろえる (physiciansched3-3、採用) (2026-10-15)

計測は 4 CPU・15 GB の機械、`threads=4`。詳細は `analysis/physiciansched3_ipm_20261015.md`。

- physiciansched3-3 の双対化した内点法が 94〜96 反復かかる (IPX は元の問題で 59、同じ双対 LP で 70 反復) 原因を調べた。
  `min(sz)/μ`・`max(sz)/μ` の外れは数個の成分だけで、13 万本の 99.9% 以上は [0.5, 2)μ にあり、歩幅を止めるのもよく中心化
  された成分。主目的値が序盤に最適値から大きく行き過ぎ (内部の単位で -247.6 に対し +3094)、境界の近くを這って戻る経路で、
  IPX も同じ形だが這う区間を早く抜ける。修正子の 2 次の項の縮小・Mehrotra の歩幅の規則・正則化の下げ方・近接中心の更新・
  `INFEAS_GUARD` は効かない。双対 LP の尺度 (列の中の非零 3e-4〜2、費用 5e-17〜900) をそろえると 56 反復 (行だけ 68、列だけ 64)。
  正確な Newton 方向は縮尺で変わらないので、効いているのは尺度に依存する Mehrotra 型の初期点 (全成分を同じ量だけ持ち上げる)。
- → 双対化した問題の内点法の前だけ、幾何平均 4 回 + 平衡化 (`ipm_prescaled` の mode 3) でそろえる
  (`ENOMOTO_T_XO_DUALIZE_IPM_PC`、既定 3)。全問題でそろえる案 (`ENOMOTO_T_XO_IPM_PC`) は第 41・45・48〜50 回で退行があり不採用の
  まま。双対化するのは行数 5 万以上・行数 ≥ 3.5 × 構造列数の問題だけで、Netlib・Kennington は変わらない。

| 問題 (4 スレッド) | 従来 | 新 |
|---|---|---|
| physiciansched3-3 `auto` | 100.2 秒 (内点法 91 反復) | **64.8 秒** (55 反復) |
| physiciansched3-3 `ipm_crossover` | 98.8 秒 (96 反復) | **56.8 秒** (55 反復) |
| supportcase10・ex10 (`auto`・`ipm_crossover`) | 経路は同じ (行列が ±1 で縮尺がすべて 1) | |
| neos `ipm_crossover` (3 回) | 22.1〜22.8 秒 (125 反復) | 23.5〜23.8 秒 (106 反復) |
| neos-5251015 `auto` | 164.9 秒 | 165.6 秒 |

- neos は反復が減るが終盤の反復改良が上限まで回り (求解 9.1 → 11.3 秒)、5〜7% 遅い。
- 診断用に `ENOMOTO_DEBUG_IPM_DUMP` (内点法の問題の書き出し) と再生テスト `ipm_dump_replay`、`ENOMOTO_DEBUG_IPM=2`
  (相補積の分布・歩幅を止める成分・方向の分解) を追加。試験用の IPX の初期点 `ENOMOTO_T_IPM_INIT_IPX` (既定 0) は
  そろえない問題で 96 → 84 反復、そろえた後は差がない。
- 残り: 終盤に正規方程式の分解が 3〜5 回失敗して同じ点で解き直す (動的正則化の閾値 1e-14 が絶対値で、対角が 1e13 に達する
  行列では桁落ちしたピボットを置き換えられず非有限になる)。16 スレッドの機械での計測。

## 内点法 + クロスオーバー: 高精度化の求解の破綻の手当て・基底の選択のフィル・押し出しの順と照合の BTRAN・y_B の判定 (savsched1・neos3、採用) (2026-10-15)

計測は 4 CPU・15 GB の機械、`threads=4`。詳細は `analysis/xo_savsched1_neos3_20261015.md` と `docs/crossover.md` の第 64 回。

- neos3: 内点法の高精度化の 1 反復目で正規方程式の求解が破綻 (相対残差 4e76) して打ち切り、頂点の判定ギャップ 2.2e-8 で不採用だった
  → 高精度化の段だけ、相対残差 > 1e-6 なら ρ・δ を強めて同じ点で解き直す (`ENOMOTO_T_IPM_PUSH_SOLVE_ACC`、既定 1e-6)。
  基底の選択 (マッチングの順) でマッチしなかった 22.8 万行の成分が L に積み上がって 60 秒 → そのスラックを先に入れる
  (`ENOMOTO_T_XO_LI_MATCH_SLACK_FIRST`、既定 1。0.14 秒)。
- savsched1: 超基底 20.4 万本の押し出しが 658 秒 (FTRAN 245・BTRAN 210・再分解 137) → 境界までの距離 / |s_j| の小さい順に押し出す
  (`ENOMOTO_T_XO_MEGIDDO_ORDER`、既定 4。約 1.5 倍)、照合の行の値を `e_tilde · a_tilde` で求めて BTRAN を `U^T` 段だけにする
  (`ENOMOTO_T_XO_MEGIDDO_BTRAN_U`、既定 1。BTRAN 120 → 9 秒、ピボットの列は不変)。
- neos-5251015: 順の変更で最適な基底が粗い y_ipm の下界で受理されず退行 → 頂点の判定で y_B も試す (`ENOMOTO_T_XO_ACCEPT_YB`、既定 1)。
- 不採用: y の補正・最適面への射影・内側の基底のスラックの行の y を 0 にする案 (neos3 の下界が悪化)、双対 LP のままクロスオーバー
  (頂点が主実行不能 4,018 本)、FT 更新の上限 600・1200 (遅い)、IPX の押し出しの順 (1.4 倍遅い)。

| 問題 (4 スレッド) | 従来 | 新 |
|---|---|---|
| neos3 `ipm_crossover` / `auto` | 時間切れ (900 秒) | **47.0 秒 / 50.3 秒** |
| savsched1 `auto` | 788.3 秒 | **273.0 秒** |
| neos-5251015 `auto` | 152.3 秒 | 121.2 秒 |
| rmine15・ex10・qap15・s250r10 `ipm_crossover` | 119.3・45.0・15.1・23.0 秒 | 98.4・43.9・14.6・23.8 秒 |

Netlib 93・Kennington 16 (`ipm_crossover`、交互に 3 回): 全問正解、合計 43.2 → 43.5 秒、10 秒ずらした幾何平均の比 1.000。
遅くなったのは pilot.ja (0.11 → 0.44 秒、押し出しの順) だけ。

## neos-3025225 の異常終了の修正・正規方程式の組み立ての並列化・押し出しの FT 更新の回数の適応 (採用) (2026-10-15)

計測は 4 CPU・15 GB の機械、`threads=4`。詳細は `analysis/mitt_vs_highs_5problems_20261015.md`。

- neos-3025225 (Windows で 0xC00000FD): 前処理の後の独立な成分への分割の union-find の `find` が再帰で、親の鎖が数万段になり
  スレッドのスタック (1 MB) を溢れていた (Linux でも `ulimit -s 1024` で再現、gdb で特定)。再帰しない形に直した (結果は不変)。
  修正後は 1 MB のスタックで `auto` 287〜293 秒・最適 (HiGHS 187 秒、16 論理 CPU)。内点法 (拡大系、nnz(L) 7,210 万) 44 反復 200 秒と
  超基底 6.9 万本の押し出し 89 秒。
- scpm1: 5000 × 5000 の密な正規方程式の組み立て (1 反復 7,800 万組) を、上三角の CSC の列の範囲でスレッドに分けた
  (`ENOMOTO_T_NORMAL_ASM_PAR`、組 200 万以上。各値への足し込みの順は逐次と同じでビット一致)。組み立て 21.8 → 14.2 秒。
- stormG2_1000: 押し出し (FTRAN の結果が平均 12 非零) の時間の 8 割が 300 回ごとの再分解 (128 回 19.6 秒) → 求解の時間が
  再分解の時間に届かない間は FT 更新を 4 倍まで続ける (`ENOMOTO_T_XO_MEGIDDO_FT_ADAPT`、既定 4)。押し出し 23.8 → 9.4 秒。
- 不採用: stormG2_1000 を最初から拡大系 (内点法 154 → 152 秒)、supernodal に固定してマルチフロンタル法 (Woodbury の求解が
  0.36 → 0.6 秒/反復)、ex10 の押し出しの非零行の一覧を走査で作る (`ENOMOTO_T_XO_MEGIDDO_ROWS_DENSE`、差なし)。
- 内訳 (`ipm_crossover`、4 スレッド。HiGHS は同じ計算機の IPX): supportcase10 10.3 秒 (内点法 8.7) 対 5.9 秒、ex10 43.7 秒
  (内点法 18.7・押し出し 23.7) 対 42.5 秒、scpm1 73.8 秒 (内点法 59.3・基底の選択 6.6) 対 67.8 秒、stormG2_1000 183 秒
  (内点法 109 反復 154) 対 IPX 時間切れ。

| auto、4 スレッド | 従来 | 新 |
|---|---|---|
| stormG2_1000 | 194.6 秒 | 182.7 秒 |
| scpm1 | 80.5 秒 | 74.9 秒 |
| neos-5251015 | 125.3 秒 | 109.9 秒 |
| supportcase10・ex10 | 11.1・47.5 秒 | 10.5・49.1 秒 |
| Mittelmann 22 問の 10 秒ずらした幾何平均の比 | 1 | 0.987 (全問正解、1.1 倍以上の退行なし) |

Netlib 93・Kennington 16 (交互に 3 回): `ipm_crossover` は合計 41.9 → 41.7 秒・比 1.000、`auto` は 24.3 → 24.6 秒・比 1.000、全問正解。

## 内点法: Woodbury を疎な V = L⁻¹PU で、記号分解の並べ替えを同時に、演算量の大きな分解では Gondzio の補正子 (stormG2_1000・neos-3025225、採用) (2026-10-15)

計測は 4 CPU・15 GB の機械、`threads=4`。詳細は `analysis/ipm_storm_neos3025225_ex10_20261015.md`。

- stormG2_1000: 正規方程式の稠密な列 119 本の Woodbury で、毎回の分解に W = M_s⁻¹U (37.8 万 × 119 の密な行列) を作り直していた (1 回 0.43 秒)。
  V = L⁻¹PU は消去木の到達集合だけが非零 (p k の 14.8%) なので疎のまま持ち、C = I + VᵀV は非零の多い行を密にして行列積、
  求解は `P^T L^{-T}(z − V C^{-1} V^T z)` にした (`ENOMOTO_T_WOODBURY_SPARSE_V`、faer の simplicial の因子のとき)。Woodbury 1 回 0.13 秒、
  内点法 150 → 111 秒 (再生)。反復数 109 は、Gondzio (89 反復だが補正子の求解で遅い)・IPX の初期点・最初から拡大系のどれでも時間は減らない。
- neos-3025225・ex10 の拡大系: 分解そのものは 23〜60 GFLOP/s で、マルチフロンタル法の既存の切り替えは効かない。記号分解の AMD と METIS を
  同時に計算して設定 19.2 → 12.8 秒 (`ENOMOTO_T_CHOL_ORDER_PAR_NNZ`、結果は不変)。分解が求解よりはるかに重い問題では
  Gondzio の補正子 2 回が割に合う (neos-3025225: 44 → 30 反復) ので、記号分解から決まる演算量の見積もりが 5e10 以上
  (かつ因子の非零 1 個あたり 500 以上) のときだけ 2 回にした (`ENOMOTO_T_IPM_GONDZIO_BIG_FLOPS`。2e10 では qap15・pds-100・scpm1 などが 1〜4% 遅い)。
  ex10 (4.0e10) は Gondzio が効かない (16 → 15 反復で遅い)。

| 4 スレッド | 従来 | 新 | HiGHS (同じ計算機) |
|---|---|---|---|
| stormG2_1000 `ipm_crossover` / `auto` | 170.3 / 190.4 秒 | **131.0 / 139.8 秒** | 双対単体法 75.5 秒、IPX は時間切れ |
| neos-3025225 `ipm_crossover` / `auto` | 283.9 / 319.7 秒 | **244.8 / 268.4 秒** | IPX 195.2 秒、双対単体法は時間切れ |
| ex10 `ipm_crossover` / `auto` | 46.2 / 50.2 秒 | 44.1 / 47.6 秒 | IPX 42.5 秒 |

Netlib 93・Kennington 16 (交互に 3 回): `ipm_crossover`・`auto` とも全問正解、10 秒ずらした幾何平均の比 1.000。

## MIP: HiGHS と同じ手順の Feasibility Jump (FJ2) を既定に、主側の弱さの調査 (採用) (2026-10-16)

計測は 4 CPU・15 GB の機械、両ソルバー 4 スレッド・60 秒。詳細は `analysis/mip_primal_weakness_20261016.md`。

- 原因の調査: 暫定解の出どころを `ENOMOTO_MIP_LOG` のログに出す計装を足し、HiGHS のログの Src と並べた。最初の解が遅い主因は
  Feasibility Jump (旧来の簡略版が comp07-2idx・comp21-2idx・net12 などで解を見つけない)。ほかに RENS・RINS の固定しすぎ
  (根の RENS のサブ MIP の約 1/3 が 0 ノードで実行不能)、木の中の大近傍探索の予算の小ささ、丸め系の連続部分の LP の反復上限。
- 採用: Luteberget & Sartor の FJ を HiGHS の実装 (`FeasibilityJump.hpp`) どおりに移植した (`src/mip/fj.rs`。HiGHS の写しにない
  負の係数の区間の入れ替えは参照実装どおり入れた)。HiGHS の FJ は改善のない手間の上限ですぐ止まるので、時間の上限 (3 秒) まで
  旧来の局所探索と種を変えた FJ2 を続けて最良の解を返す (別スレッド。逐次では FJ2 で見つからなければ旧来のものだけ)。並列モードでは
  FJ のスレッドが終わっていれば根のカットの各ラウンドで受け取る。`ENOMOTO_MIP_NO_FJ2` で以前の形。
- 93 問 (依頼の A・B・C・見張りと既定の 40 問、各 2 回の平均): 主ギャップの和 14.91 → 13.77、最初の解の時刻 (ずらし 1 の幾何平均)
  3.88 → 3.07 秒、解けた数 29 → 28.5 (noswot が 2 回中 1 回時間切れ)、40 問の SGM 21.60 → 21.26 秒。目的値の不一致 0。
- 不採用 (既定では無効で残す): RENS・RINS の固定率の上限 (`ENOMOTO_MIP_FIX_CAP`)、サブ MIP に LP のカット行 (`ENOMOTO_MIP_SUBMIP_CUTS`)、
  並列のサブ MIP の随時受け取り (`ENOMOTO_MIP_POLL_SUBMIPS`)、ランダム丸めの HiGHS 化 (`ENOMOTO_MIP_RR_HIGHS`)、FJ の解だけの間も
  根の暫定解なし用のヒューリスティクスを回す (`ENOMOTO_MIP_FJ2_KEEP_NOINC`)、根の Pump・ダイビングの時間の上限
  (`ENOMOTO_T_MIP_ROOT_DIVE_TIME_FRAC`、未計測)。

## MIP: サブ MIP の停滞による打ち切りと根の基底の引き継ぎを既定に (採用) (2026-10-17)

HiGHS のサブ MIP の使い方に合わせた。詳細は `analysis/mip_primal_weakness_20261016.md` の 7 節。

- サブ MIP の中で、暫定解があり待ち行列から取ったノードの推定値が打ち切り値以上のことが 12 回続いたら止める
  (`ENOMOTO_T_MIP_SUBMIP_STALL`、既定 12、0 で使わない)。
- サブ MIP の根の LP を呼び出し側の LP の基底 (列の状態) から始める (`ENOMOTO_MIP_NO_SUBMIP_BASIS` で使わない)。
- 93 問 (4 スレッド・60 秒、2 回の平均、基準は FJ2 が既定の版): 主ギャップの和 13.77 → 12.99、SGM 38.29 → 37.66 秒、
  既定の 40 問の SGM 21.26 → 20.68 秒、解けた数は同じ (28.5)、目的値の不一致 0。
- 不採用 (既定では無効): ダイビング式の RINS (`ENOMOTO_MIP_RINS_DIVE`)・暫定解のある場合のダイビング式の RENS、木の大近傍探索の
  1 回の時間の上限を外す組み合わせ (csched007 で解なし、10teams が時間切れ)。

## MIP: 待ち行列のノードのためのカットの保護をやめ、共有の待ち行列を下界順にする (採用) (2026-10-18)

pk1 の時間の 2 つの山の調査から。詳細は `analysis/pk1_variance_20261017.md` と `analysis/mip_primal_weakness_20261016.md` の 9 節。

- 待ち行列のノードの基底で効いていたカットを年齢で外さない保護をやめた (HiGHS と同じ。`ENOMOTO_MIP_PROTECT_QUEUE_CUTS` で戻す)。
  待ち行列が数千ノードあると、保護の和でほぼ全てのカットが外せず LP が膨らむ (pk1: 元 45 行が約 545 行、ノードの LP が 2 倍遅い)。
- 共有の待ち行列を、下界の順と「下界と推定値の平均」の順の 2 つで索引する (取り出しは下界最小のまま)。以前は毎回全ノードを
  走査していた (pk1 で錠の中でスレッドあたり 3〜8 秒)。
- 役の復帰で待っているスレッドの数 (`idle`) が下に回る不具合は直さない (`ENOMOTO_MIP_ROLE_IDLE_FIX` で直す)。直すと 93 問 (2 回) で
  主ギャップの和が 12.99 → 15.26 と悪くなる (trento1・neos-1445765 など)。下に回った後は全スレッドが共有の待ち行列へノードを
  出し続け、木全体で下界最小のノードから再開する探索に近くなる。この動きを意図した形で書き直すのは今後の課題。
- 93 問 (4 スレッド・60 秒、2 回の中央値): 解けた数 28.5 → 29.0、SGM 37.66 → 37.92 秒、主ギャップの和 12.99 → 13.58 (揺れの範囲)。
  既定の 40 問: 24.5 → 24.5、SGM 20.53 → 20.58 秒、主ギャップの和 2.565 → 2.006。目的値の不一致 0。pk1 は 4 回とも 22〜24 秒
  (以前は 22〜50 秒の 2 つの山)、noswot が 2 回とも解ける (48.0・45.5 秒)。

## MIP: 手元の待ち行列の上限 1000 と、役の復帰で待っているスレッドの数を合わせる修正を既定に (採用) (2026-10-19)

- 各スレッドの待ち行列が 1000 ノードを超えたら、超えた分を下界の小さい順に共有の待ち行列へ出す (`ENOMOTO_T_MIP_TREE_LOCAL_CAP`、
  既定 1000、0 で使わない)。
- ヒューリスティクス役のスレッドが木に戻るときに `idle` が usize の下に回る不具合を直す (`ENOMOTO_MIP_NO_ROLE_IDLE_FIX` で以前の動き)。
  これまでは役が戻った回だけ全スレッドが毎ノード手元の半分を共有へ出す動きになり、回ごとに探索が変わっていた。
- 40 問 (4 スレッド・60 秒、2 回の中央値): 解けた数 24.5 → 25.0、SGM 20.58 → 20.74 秒、主ギャップの和 2.006 → 1.949、
  目的値の不一致 0。noswot が 2 回とも解ける (38.6・31.7 秒)、binkar10_1 が速い。h80x6320d (根の揺れ)・10teams は揺れの範囲。
  93 問 (2 回の中央値): 解けた数 29.0 → 28.5、SGM 37.92 → 38.05 秒、主ギャップの和 13.58 → 14.10 (揺れの範囲。noswot・binkar10_1・
  eil33-2 が速く、2 回目は neos-3004026-krka で解なし・fastxgemm 0.56)、目的値の不一致 0。

## MIP: 根のカットの上限の拡大、整数列どうしの二項等式の消去、時間上限に前処理・対称性の検出を含める (採用) (2026-10-19)

- 根のカットのループで、1 ラウンドの上限まで採り (候補は上限の 2 倍以上) 目的値が動かなかったら、上限を行の数 (1000 本まで) に広げ、
  ラウンドの上限を 100 以上にし、以降はまったく進まないラウンドも停滞 1 回と数える (`ENOMOTO_MIP_NO_CUT_WIDEN` で無効)。
  neos-3381206-awhea (同じ箱 475 個) は根の下界 415.24 → 452.21 で、60 秒で時間切れ → 10.7 秒で最適。40 問で発動するのは rout だけ
  (3 回の平均 9.4 → 9.7 秒、揺れの範囲)。
- MIP の前処理の二項等式の消去で、両方整数でも係数の比と右辺 / 係数が整数なら消す (`ENOMOTO_PRESOLVE_NO_INT_DOUBLETON` で従来)。
  neos-3083819-nubu は 4725 行 → 510 行、40.0 → 15.5 秒 (HiGHS 9.3 秒)。40 問の前処理の結果は変わらない。
- 分枝限定法に渡す時間上限から、前処理・対称性の検出の時間を引く (時間上限を超えて終わることがあった)。
- 44 問 (40 問 + awhea・beasleyC3・mc11・nubu、4 スレッド・60 秒、1 回): 解けた数 26 → 27、SGM 22.52 → 21.32 秒、目的値の不一致 0。
  10teams (25 → 41 秒)・noswot (34 → 45 秒) はどちらの変更も発動しておらず揺れ。結果は `analysis/cut_widen_int_doubleton_44_20261019.json`。

## MIP: 根のカット選択を HiGHS のスコアにする案と、カットの比較 (不採用) (2026-10-19)

- 計測用の HiGHS (`scripts/highs_instrument.patch`) で neos-911970 の根を比べた。HiGHS は最初の 5 ラウンドは LP 値が 23.26 から
  動かず、25 ラウンドで 51.48 (根の処理の後 52.7)。こちらは既定の選択 (`select_cuts_hybrid`) で 45.54 で止まり、ラウンドの上限・
  停滞判定を緩めても (100 ラウンド、HiGHS の停滞判定) 45.54 のまま。HiGHS の選択 (`ENOMOTO_MIP_CUTSEL_HIGHS`) なら同じ候補から
  25 ラウンドで 50.07、100 ラウンドで 52.90 (1 スレッド) になるので、差はカットの生成ではなく選択。密なカットを避ける
  (`ENOMOTO_T_CUTSEL_DENSITY_EXP` 0.5・1) と下がり (44.33・23.26)、効き目を効いている列だけのノルムで測るだけでも 23.26 で止まった。
  beasleyC3 (701.3 -> 715.9)・mc11 (11029 -> 11036) は HiGHS の選択でもほぼ同じ。
- 44 問 (4 スレッド・60 秒) の解けた数 / SGM: 既定 27 / 21.32、27 / 20.78。HiGHS の選択 25 / 22.89 (h80x6320d が panic、下の修正で
  直した)。HiGHS の選択 + 100 ラウンド 28 / 21.81、28 / 21.57 (neos-911970 19〜27 秒・beasleyC3 30〜47 秒が解け、noswot が時間切れ、
  awhea 7〜11 -> 20〜47 秒・nubu 13〜15 -> 24〜27 秒)。停滞後に HiGHS のスコアへ切り替える第 2 段階 (`ENOMOTO_MIP_CUT_PHASE2`)
  26 / 21.85、27 / 22.47 (neos-911970 も解けない)。どれも既定にはしない。結果は `analysis/cutsel_highs_44_20261019.json`。
- HiGHS の選択で h80x6320d の根の経過が変わり、前処理後の連続列の境界の丸めでの交差 (下限 21.0 > 上限 20.999999999999932) が
  `x.clamp(lo, up)` の panic として表に出た (10 回中 5 回)。`Domain` で許容誤差の範囲の交差をそろえるように直した (9788441)。

## MIP: 前処理の LP による固定 (採用) (2026-10-19)

app1-1・nu25-pr12 の調査 (`analysis/app1-1_nu25-pr12_20261019.md`) から。app1-1 は 0-1 列 1030 個のうち 925 個が「1 にすると LP が
実行不能」で、HiGHS は根のカットでこれを少しずつ表して根を −4 にするが、こちらは根のカットのループで −7〜−8.6 にしかならなかった。

- 前処理の最後、含意を集めるプロービングの前に LP 緩和を解き、LP 解で分数値の整数列ごとに両側の子の LP を反復上限つきで解く。
  片方が実行不能なら逆側に固定し、固定したら LP を解き直して繰り返す (3 回まで)。固定したら前処理をもう一度かける (後処理は手順を
  並べるだけ。整数最適化の前処理は列の番号を保ち尺度をかけない)。最初の 20 列か、最初の LP と同じ時間 (+0.1 秒) で 1 つも固定
  できなければやめる。固定したとき (か最初の LP に 1 秒以上かかったとき) だけ、最後の LP の基底を根の LP に渡す。最初の求解だけ
  (サブ MIP・再スタートの後は使わない)。`ENOMOTO_MIP_NO_LP_PROBE` で使わない、`ENOMOTO_MIP_LP_PROBE_NO_REPRESOLVE` で前処理を
  かけ直さない。
- 44 問 (40 問 + app1-1・nu25-pr12・beasleyC3・mc11、根だけ): 固定が出るのは 7 問 (app1-1 88 列で LP 値 −22.59 → −3.99、
  neos-860300 3 列で +86、dcmulti・nu25-pr12 3 列、flugpl・blend2・30n20b8 1 列)。手間の合計 9 秒、固定が出ない問題で最大約 1 秒。
- 40 問 (4 スレッド・60 秒、各 2 回、前処理のかけ直しの前の版で基底を必ず渡したもの): SGM 22.42 / 21.61 → 23.01 / 21.46 秒。
  早くやめる規則と、固定がなければ基底を渡さない規則を入れた版: 22.01 / 20.86 秒 (平均 −2.6%)、解けた数 25 / 25 → 24 / 25
  (10teams の時間切れ 1 回。固定 0 で経路は既定と同じ、既定でも 11.8〜21.4 秒と揺れる)、主ギャップの和 2.44 / 2.42 → 1.93 / 1.73、
  目的値の不一致 0。基底を渡すと固定 0 の qiu が 2 回とも遅くなった (28 / 40 → 44 / 48 秒) ので、固定がなければ渡さない。
- app1-1 (120 秒): 1 スレッド 30.7 → 12.7〜17.3 秒、4 スレッド 17.7 → 11.2〜16.6 秒。16 スレッド相当 (4 コアに詰め込み、60 秒)
  は 43.7 / 27.0 → 34.0 / 30.5 秒 (−3 の解を見つける主側で決まる)。
- nu25-pr12 は 1 スレッドで遅くなる (24.4 → 48.7〜62.3 秒。強分枝の設定を少し変えた 3 組でも 21.6〜33.2 → 29.9〜64.9 秒)。
  3 列の固定で根の下界は上がる (53523 → 53542) が、木のノードが 365 → 1559 に増え、ノードの基底を戻した直後の LP の反復が
  1.1 万 → 22.5 万になる (基底変数の数が合わない戻しが 0 → 95 回。今の基底のまま解く `ENOMOTO_MIP_RESTORE_KEEP_CURRENT` で
  4.4 万・42 秒)。4 スレッドは 14.8〜17.4 → 16.1〜24.5 秒、16 スレッド相当は 39.8 / 36.4 → 42.3 / 36.4 秒。

## MIP: 固定費用ネットワーク型で木のノードを毎回分離する試作 (不採用) (2026-10-19)

beasleyC3・mc11 の調査 (`analysis/beasleyC3_mc11_20261019.md`) から。HiGHS は待ち行列から取り出したノードごとに分離するが、
こちらは深さ 10 ごとの軽い分離で、木の中でほぼ分離しない。

- 固定費用ネットワーク型 (VUB の行が行の 0.5 以上、連続変数の 0.9 以上が VUB を持つ。根のカット選択の判定は 0.7 のまま) なら、
  取り出したノードで毎回分離し、経路集約の始点も使う (`ENOMOTO_MIP_FC_NODE_SEP` で使う。既定では使わない)。
  beasleyC3 は流量保存の行があり VUB の行が 58% なので、0.7 では当たらない。
- 判定に当たる 20 問 (固定費用型 18 問と 40 問のうちの gr4x6・rout・beavma・ran14x18-disj-8・h80x6320d、4 スレッド・60 秒、
  各 2 回): 解けた数 11 / 11 → 12 / 11、SGM 21.52 / 21.43 → 22.25 / 22.06 秒、目的値の不一致 0。aflow30a 14.3 → 22.7 秒、rout
  8.3 → 10.5 秒と 2 回とも遅く、増えたのは r50x360 (59.6 秒) の 1 回だけ。beasleyC3・mc7・mc8・mc11 はどちらも時間切れで、
  60 秒の下界は上がったり下がったりする。
- beasleyC3・mc11 (120 秒、各 2 回): 下界は beasleyC3 745.4 / 745.5 → 748.1 / 747.8、mc11 11451.6 / 11460.2 → 11477.7 / 11477.0 と
  上がるが解けない。手で同じ設定を入れた 1 回ずつ (57・102 秒で最適) は揺れの当たり。

## MIP: HiGHS だけが解ける 16 問の調査と、クリーク行の拡張・前処理のかけ直し・同値列の代入・根の基底の受け渡し (採用) (2026-10-20)

手元の 16 スレッドで HiGHS だけが解けた 16 問を 9 つの調査 (クラウド、専用 4 コア、両ソルバー 4 スレッド・60 秒) で調べた。
まとめは `analysis/highsonly16_summary_20261020.md`、問題ごとのメモは `analysis/*_20261020.md`。試作はどれも環境変数で入れ、
候補ごとに 40 問 + 16 問を 2 回ずつ測った (`scripts/bench_cand_20261020.py`、結果は `benchmarks/*_4t_60s_20261020_7aab49c_*`)。

- 計測の注意: クラウドのコンテナどうしでも速さが違う (環境変数なしの既定でも 40 問の SGM が 23.34 → 20.37 秒)。候補は同じ種類の
  コンテナで測った既定の 2 回と比べた。4 スレッドの揺れは大きく、30n20b8・neos-1456979 は既定どうしでも解あり / なしが入れ替わる
  (主ギャップの和はこの 2 問に引きずられるので判定に使わない)。
- 判定の物差し: 「HiGHS は解けて ENOMOTO が解けない 12 問」(基準 bc89ad1 で HiGHS が解き ENOMOTO が解けないもの) の求解成功率。
  MIPLIB 40 問は歯止め (目的値の不一致 0、解けていた問題を落とさない、SGM が大きく悪化しない)。
- 採用 (既定にする、`ENOMOTO_MIP_NO_...` で止める):
  - クリーク行の拡張 (`extend_clique_rows`、`ENOMOTO_MIP_NO_CLIQUE_EXTEND`)
  - 行をまとめて等式ができたら前処理をかけ直す (`ENOMOTO_MIP_NO_MERGE_REPRESOLVE`)
  - probing で見つけた同値な 0-1 列を等式にして代入する (`ENOMOTO_MIP_NO_PROBE_EQUIV`)
  - 3 つの組 (2 回): 12 問で解けた数 1.0 → 2.0 (neos-960392 が 2 回とも)、40 問は解けた数 25 / 25・SGM 20.37 → 20.13 秒・
    目的値の不一致 0・落とした問題なし。neos-960392 は根の LP がすでに最適値 -238 で、クリーク行の拡張で根の RENS・RINS が
    最適解に届くようになる。
  - 背景のカットの求解に根の LP の基底を渡し、戻すときも基底を返す (`ENOMOTO_MIP_NO_BG_CUTS_BASIS`)。背景のスレッドが根の LP を
    最初から解き直さずに済む (uccase12 の調査で、背景の LP の解き直しに根の時間の多くを使っていた)。悪くなる理由がないので採用した。
- 最終の計測 (3b35332、4 つを既定にしたもの (newdef) と、4 つを止めたもの (olddef) を同じコンテナで続けて測る対を 2 組、
  HiGHS の基準は `mip_rel_gap=0` で測り直した `benchmarks/*_bc89ad1_highsgap0.*` (40 問 21 問・16 問 15 問を解く)):

  | 組 | 40 問 解けた数 new / old | 40 問 SGM new / old | 不一致 | 16 問 解けた数 new / old | 16 問 主ギャップの和 new / old |
  |---|---|---|---|---|---|
  | basea | 25 / 25 | 21.74 / 21.72 | 0 / 0 | 3 / 2 (nursesched-sprint02 29.9 秒) | 4.03 / 5.06 |
  | baseb | 25 / 25 | 20.16 / 20.51 | 0 / 0 | 3 / 3 | 4.00 / 4.39 |

  16 問では neos-950242 が 2 組とも解なし → 19 (最適値 4)、mzzv42z の暫定解 -15.5k / -14.9k → -17.2k / -17.8k、roll3000 も良くなる。
  40 問では binkar10_1 が 2 組とも速く (29.4 / 24.0 → 18.6 / 12.3 秒)、pk1 が 2 組とも遅い (22.7 / 20.4 → 30.2 / 28.9 秒)。
  同じ 3b35332 の newdef を 10 回 (P1〜P4 の組の片側を含む) 測ると 40 問は 23〜25 問 (10 回中 8 回が 25 問)・不一致 0、16 問は 2〜5 問
  (平均 3.5 問、olddef は 2 回で 2・3 問)。
- 計測の結果は `benchmarks/*_4t_60s_20261020_3b35332_*` (組ごとに `newdef_r<組>` と相手)。d492cc5 (根の基底の受け渡しの前) の対は
  `*_7aab49c_newdef_d492cc5_r<1|2>` と `*_7aab49c_olddef_paired_r<1|2>`。
- 一度既定にして外した: 根の RINS の後も暫定解と根の LP の差が大きければ、固定率 0.6 で止める RENS・RINS をもう一度、長い時間で
  解く `ENOMOTO_MIP_ROOT_WIDE_SUBMIP` (mzzv42z の暫定解 -8.6k〜-16.8k → -20190、neos-960392 -226 → -236)。上の 3 つと組んでも
  12 問で解ける数は増えず、h80x6320d を遅くする (単独で 2 回中 1 回、組で 33〜40 → 53〜55 秒、既定にした 0cf255d の 1 回目で
  時間切れ) ので、既定に戻した。
- 保留: `ENOMOTO_MIP_NODE_CUT_ADAPT` (木のノードで効く間だけ分離)。上の 4 つと組むと 12 問で 2.5 問 (neos-911970 も解ける) だが、
  qiu を 2 回とも時間切れにする (35 → 60 秒)。密なカットでノードの LP が重くなるのが原因で、カットの密度の上限
  (`ENOMOTO_T_MIP_NODE_CUT_ADAPT_DENSITY`) と LP の時間の予算 (`ENOMOTO_T_MIP_NODE_CUT_ADAPT_LP_FRAC`) を足した
  (`analysis/node_cut_adapt_fix_20261020.md`、qiu は時間切れなし・neos-911970 は 13 回中 3 回解ける)。今の既定と組んだ対の計測が
  まだなので既定では使わない。
- 既定にしない候補 (最終の計測で 3b35332 の newdef と同じコンテナで対に測った。`analysis/highsonly16_summary_20261020.md` §3):
  - P1 `ENOMOTO_MIP_CLIQUE_CUTS=fallback` + `ENOMOTO_T_MIP_CLIQUE_FB_FRAC=0.9` (ほかのカットで下界が上がらないときだけクリークカット):
    drayage-25-23 が 2 組とも解ける。40 問は 2 組とも 25 / 25・不一致 0。
  - P2 `ENOMOTO_MIP_FJ_FEAS_EXTEND` + `ENOMOTO_MIP_ROOT_GAP_EXIT`: ns1116954 が 2 組とも解ける。40 問は 25 / 25・不一致 0。
  - P3 physiciansched6-2 の前処理 (`INEQ_SINGLETON`・`DUAL_UB`・`CS_OBJ_PIVOT`・`FJ_LP_REPAIR`): physiciansched6-2 に解 (49524〜) が
    出るが解けない。uccase12 の暫定解を P3 を含む 3 回とも 798739 (最適値 11507) にし、1 組で 40 問の qiu・eil33-2 を落とす。既定にしない。
  - P4 (P1〜P3 全部): 16 問で 2 組とも +2 問 (3 → 5、4 → 6) だが P3 の uccase12 の悪化を含む。
  手元の 16 スレッドで確かめてから既定にするか決める。
- 不採用 (既定では使わない、試作のまま残す): `ENOMOTO_MIP_FJ_POOR_NOINC` (hypothyroid-k1 で最適値の解が出るが noswot・
  nursesched-sprint02・qiu を落とす)、`ENOMOTO_MIP_SYM_LEX_CANON`、`ENOMOTO_MIP_FC_NODE_SEP2` (beasleyC3 を 2 回中 1 回)、
  `ENOMOTO_MIP_OBJ_SUPPORT` (app1-1 は 4 コアでは既定でも解ける)、`ENOMOTO_MIP_CUTSEL_FACE_ANCHOR` (10teams・noswot を落とす)、
  前処理の `ENOMOTO_MIP_INEQ_SINGLETON`。組み合わせ C (採用の 4 つ + FJ_POOR_NOINC + SYM_LEX_CANON + FC_NODE_SEP2) は
  neos-960392 と h80x6320d を落とす。
- 後退の原因 (nursesched-sprint02・hypothyroid-k1 は d1bfefd の FJ2、neos-950242 は 9946555 の対称性の近道) は特定したが、
  直す試作は他の問題を落とすので採用していない。

## MIP: 整数の LP 解が丸めると行に反するとき、ノードを捨てずに分枝する (修正) (2026-10-20)

d492cc5 の計測で beavma が 383738.6 を最適と返した (最適値 383285)。ノードの LP 解が許容誤差 (1e-6) の中で整数のとき、
暫定解として採れなくてもノードを捨てていた。big-M の行 `x17 - 14203 y212 <= 0` で LP が `y212 = 1.06e-10`・`x17 = 1.5e-6` を返すと、
y212 を 0 に丸めた解は行に 1.5e-6 反して捨てられ、ノードの先の解 (y212 = 1) を失う。丸めた解が行に反するときは、整数からのずれが
最大の固定されていない整数列で分枝するようにした。経過は `analysis/beavma_wrong_optimal_20261020.md`。

- d492cc5 で beavma (4 スレッド) を続けて解くと 30 回中 8 回誤り → 同じ修正を当てて 100 回中 0 回。3b35332 以降は 510 回中 0 回
  (再スタートの経過が変わってこの形に当たらないだけ)。`ENOMOTO_MIP_NO_PROBE_EQUIV` でも出なくなるが、同値列の代入は問題の形を変えて
  当たりやすくしていただけで原因ではない。
- 上の最終の計測 (3b35332) にはこの修正が入っていない (起きるのは整数の LP 解が捨てられたときだけ)。

## MIP: 質の悪い FJ の解だけのとき、背景のカットのスレッドを 1 本減らして暫定解なし用の RENS を回す (採用) (2026-10-20)

FJ2 (d1bfefd) を既定にしてから、並列の FJ が根で出す質の悪い解が暫定解になり、暫定解なし用のヒューリスティクス (ダイビング式 RENS・
Pump・ダイビング) が回らなくなった (hypothyroid-k1 は FJ の -3 のまま、nursesched-sprint02 は根で良い解が出ず再スタートしない。
`analysis/regress_nursesched_hypothyroid_ns1116954_neos950242_20261020.md`)。

- 根で暫定解が FJ の解だけで根の LP から遠い (`fj_poor()`、相対ギャップ > `ENOMOTO_T_MIP_FJ_POOR_GAP` = 0.5) とき、暫定解なし用の
  ダイビング式 RENS を回す。そのサブ MIP は根のヒューリスティクスの間の別スレッドで解き、背景のカットの分離のスレッドを 1 本減らして
  空ける (4 スレッドなら 3 -> 2)。主スレッドの Pump・ダイビングは回さないので根の時間はほぼ延びない
  (`ENOMOTO_MIP_FJ_POOR_NOINC` は Pump・ダイビングも回し、根が 10〜40 秒延びて noswot・qiu を落とした)。`ENOMOTO_MIP_NO_FJ_POOR_BG_RENS` で止める。
- 40 問 + 16 問 (クラウド 4 コア、4 スレッド・60 秒、b39be01、同じコンテナで既定と続けて測る対を順番を入れ替えて 2 組。
  `benchmarks/*_4t_60s_20261020_b39be01_{newdef,fjrens}_rFR{a,b}.*`):

  | 組 | 40 問 解けた数 既定 / 試作 | 40 問 SGM | 不一致 | 16 問 解けた数 | 16 問 主ギャップの和 |
  |---|---|---|---|---|---|
  | FRa (既定 → 試作) | 24 / 25 | 21.52 / 20.62 | 0 | 2 / 4 | 4.71 / 2.87 |
  | FRb (試作 → 既定) | 25 / 24 | 19.25 / 20.52 | 0 | 5 / 4 | 3.02 / 2.95 |

  hypothyroid-k1 は 2 組とも -2851 (最適値、既定は -3 / -2692)。nursesched-sprint02 は FRa で既定の時間切れ (229) -> 28.3 秒
  (FRb は両方解ける)。40 問の差は FRa の noswot (時間切れ -> 42.8 秒)・qiu (46.0 -> 29.5 秒)・10teams (16.1 -> 10.0 秒) と、
  FRb の 10teams (10.5 秒 -> 時間切れ)・noswot (19.9 -> 36.6 秒)。この中で試作が働くのは noswot だけで (10teams・uccase12 では
  `fj_poor()` が偽)、noswot は 2 組で向きが逆。16 問で FRb が落とした uccase12 も試作が働かない問題。

## MIP: 根の解発見スレッド (採用) (2026-10-20)

FJ の質の悪い解が暫定解になると、主スレッドは暫定解なし用のヒューリスティクス (局所探索・ダイビング・Pump) を回さない。
neos-950242 では以前 4 (最適値) を出していた根の局所探索が回らず、FJ の 19 のままだった
(`analysis/regress_nursesched_hypothyroid_ns1116954_neos950242_20261020.md`)。

- 根で暫定解が FJ の解だけで根の LP から遠い (`fj_poor()`) とき、根の写しから作った求解を別スレッドで動かし (根の LP の基底を渡す)、
  局所探索 -> fractional / vector length / coefficient diving -> Feasibility Pump を順に回す。時間の予算は残りの 0.3 倍・最大 20 秒
  (`ENOMOTO_T_MIP_FIND_THREAD_FRAC`・`_MAX`)。見つけた解はすぐ共有の置き場に置き、主が根のヒューリスティクスの各手の前と木の各ノードで
  受け取る (待たない)。背景のカットの分離のスレッドを 1 本減らす。`ENOMOTO_MIP_NO_FIND_THREAD` で止める。
- 主の暫定解が質の悪い FJ の解でなくなったら (FJ 以外の解が入るか、根の LP との相対ギャップが 0.5 以下) 止めの合図を立てる
  (`ENOMOTO_T_MIP_FIND_THREAD_STOP_GAP`、`ENOMOTO_MIP_FIND_THREAD_NO_STOP` で止めない)。止めのない版 (533c803) は 2 組とも
  drayage-100-23 を 12 -> 31 秒に遅くし、mzzv42z の暫定解を約 1000〜1500 悪くした。
- 40 問 + 16 問 (クラウド 4 コア、4 スレッド・60 秒、同じコンテナで既定と続けて測る対を順番を入れ替えて 2 組、
  `benchmarks/*_4t_60s_20261020_142913b_{newdef,findthread}_rF2{a,b}.*`):

  | 組 | 40 問 解けた数 既定 / 試作 | 40 問 SGM | 不一致 | 16 問 解けた数 | 16 問 主ギャップの和 |
  |---|---|---|---|---|---|
  | F2a (既定 → 試作) | 25 / 25 | 18.53 / 18.16 | 0 | 5 / 5 | 2.87 / 2.41 |
  | F2b (試作 → 既定) | 25 / 25 | 20.41 / 20.59 | 0 | 5 / 4 | 2.87 / 2.41 |

  neos-950242 は 2 組とも 19 -> 6 (最適値 4)。F2b で落とした uccase12 (既定 49.2 秒) は解発見スレッドが働かない問題。
  1 組だけの差: drayage-100-23 10.3 -> 17.1 秒・pk1 13.3 -> 23.3 秒 (F2a)、neos-960392 21.5 -> 31.4 秒 (F2b)。
  qiu (36.5 -> 17.9、29.6 -> 39.5 秒)・noswot は 2 組で向きが逆。HiGHS は解けて ENOMOTO が解けない問題で解けるようになったものはない。
- 同じブランチの試作 `ENOMOTO_MIP_SYM_ORIG_INC` (元の問題で実行可能だが対称性の行に反する解も、再スタートの前なら暫定解にする) は
  既定では使わない (40 問 + 16 問で当たるのは assign1-5-8 の 1 本だけ)。

## MIP: clique カットの fallback (P1) と、実行可能性問題の FJ の延長・根で打ち切り値に届いたら終える (P2) を既定に (採用) (2026-10-20)

`analysis/highsonly16_summary_20261020.md` §3 の候補 P1・P2。クラウド 4 コア・4 スレッド・60 秒の対の計測 (3b35332、各 2 組) と、
手元 16 スレッドでの確認のあと既定にした。

- P1: `ENOMOTO_MIP_CLIQUE_CUTS` の既定を `fallback` (根のループを clique なしで回し、ほかのカットで伸びず clique カットで伸びる問題でだけ
  根の続きで使う)、`ENOMOTO_T_MIP_CLIQUE_FB_FRAC` の既定を 0.9 に。`ENOMOTO_MIP_CLIQUE_CUTS=off` で使わない。
  drayage-25-23 が 2 組とも解ける (`analysis/drayage_clique_20261020.md`)。
- P2: `ENOMOTO_MIP_FJ_FEAS_EXTEND` (実行可能性問題で FJ を延ばす) と `ENOMOTO_MIP_ROOT_GAP_EXIT` (根の LP が打ち切り値に届いたら根で終える)
  を既定に。`ENOMOTO_MIP_NO_FJ_FEAS_EXTEND`・`ENOMOTO_MIP_NO_ROOT_GAP_EXIT` で使わない。ns1116954 が 2 組とも解ける
  (`analysis/uccase12_ns1116954_20261020.md`)。
- どちらも 40 問は 2 組とも解けた数 25 / 25・目的値の不一致 0。手元 4 スレッド・60 秒の確認: drayage-25-23 36.5 秒、ns1116954 29.0 秒。

## MIP: 打ち切り値つきの根のプロービング (採用) (2026-10-20)

hypothyroid-k1 の調査 (`analysis/hypothyroid_sb_20261020.md`)。HiGHS は根の分離の 1 回目 (`separateImpliedBounds`) で、分数値の 0-1 列を
暫定解の打ち切り値を使う目的の伝播つきでプロービングし、968 列を固定して根で最適を示す。ENOMOTO のプロービングは前処理だけで
打ち切り値を使わず、最初のノードの強分岐に 27 秒使って時間切れになっていた。

- 根で暫定解があるとき、根の LP で分数値の 0-1 列を両側試す (行の伝播 + 目的関数の行 + LP のカットの行)。矛盾した側の逆に大域的に
  固定し、両側とも矛盾したら最適として終える。矛盾しなかった側の 0-1 の含意を定義域に足す。`ENOMOTO_MIP_NO_ROOT_OBJ_PROBE` で止める
  (`_NO_IMPL`・`_NO_CUTS` で含意・カットの行だけ止める)。
- 効きそうなときだけ回す: 候補 (分数値の 0-1 列) が `ENOMOTO_T_MIP_ROOT_OBJ_PROBE_MIN_CANDS` (既定 500) 本以上で、暫定解と根の LP の
  相対ギャップが `ENOMOTO_T_MIP_ROOT_OBJ_PROBE_MAX_GAP` (既定 0.05) 以下のとき。条件なしの版 (a2f7945) は 10teams・noswot・binkar10_1・
  neos-960392 を遅くし、uccase12・drayage-25-23・mc11 の暫定解を悪くした (どれも候補 49〜296 本で固定ほぼ 0、含意だけが大量に残る)。
  hypothyroid-k1 は候補 2435 本・ギャップ 1.2e-2。
- 40 問 + 16 問 (クラウド 4 コア、4 スレッド・60 秒、37d39e6、同じコンテナで既定と続けて測る対を順番を入れ替えて 2 組、
  `benchmarks/*_4t_60s_20261020_37d39e6_{newdef,objprobe2}_rO2{a,b}.*`):

  | 組 | 40 問 解けた数 既定 / 試作 | 40 問 SGM | 不一致 | 16 問 解けた数 | 16 問 主ギャップの和 |
  |---|---|---|---|---|---|
  | O2a (既定 → 試作) | 24 / 24 | 24.82 / 24.59 | 0 | 5 / 6 | 1.960 / 1.948 |
  | O2b (試作 → 既定) | 25 / 25 | 19.86 / 20.38 | 0 | 7 / 9 | 1.519 / 1.420 |

  hypothyroid-k1 は 2 組とも解ける (既定は時間切れ、試作 34.5 秒・22.6 秒)。40 問は 2 組とも 5 秒・3 割を超える差のある問題がない。
  O2b の beasleyC3 (34.4 秒)・roll3000 (48.2 秒) は O2a では解けず揺れ。O2b で落とした uccase12 は条件でプロービングが外れる問題。

## MIP: 木の中の分離の規則をまとめる (採用) (2026-10-20)

`analysis/nodesep_aging_20261020.md`。待ち行列から取り出したノードでは、カットプールのラウンドで解き直した後にノードの分離が
飛ばされ (beasleyC3 は 994 ノードで分離 39 回)、効くノードでも 1 ラウンドしか回らなかった。

- 取り出したノードでもプールのラウンドの後に分離し、LP の値が前のラウンドまでの伸びの 1.01 倍を超えて伸びる間 5 ラウンドまで
  繰り返す (HiGHS の `HighsSeparation::separate` と同じ基準)。効いた割合の指数移動平均が 0.2 以上なら毎回、下回れば深さの規則と
  10 ノードに 1 回の試し。時間はノードの分離が経過時間の 0.1 倍・ノードの LP の時間の 0.25 倍まで、カットの密度にも上限。
  `ENOMOTO_MIP_NO_TREE_SEP` で止める (しきい値は `ENOMOTO_T_MIP_TREE_SEP_*`)。費用の判定 (`ENOMOTO_T_MIP_TREE_SEP_HEAVY`・
  `_CUT_AGE`) は既定では使わない (別に計測中)。
- 40 問 + 16 問 (クラウド 4 コア、4 スレッド・60 秒、9074a38、同じコンテナで既定と続けて測る対を順番を入れ替えて 2 組、
  `benchmarks/*_4t_60s_20261020_9074a38_{newdef,treesep}_rTS{a,b}.*`):

  | 組 | 40 問 解けた数 既定 / 試作 | 40 問 SGM | 不一致 | 16 問 解けた数 | 16 問 主ギャップの和 |
  |---|---|---|---|---|---|
  | TSa (既定 → 試作) | 24 / 26 | 20.43 / 19.49 | 0 | 6 / 8 | 1.457 / 1.420 |
  | TSb (試作 → 既定) | 25 / 26 | 21.22 / 21.02 | 0 | 7 / 9 | 1.487 / 1.481 |

  neos-911970 が 2 組とも解ける (40 問側 26.2・43.3 秒、16 問側 39.0・27.5 秒、既定は時間切れ)。beasleyC3 は TSa だけ 43.5 秒で解ける。
  noswot は TSa で 18.5 -> 35.8 秒、TSb は同じ (34.9 / 34.8 秒)。TSa で落とした uccase12 は揺れる問題。
- カットの年齢を HiGHS と同じ数え方にする試作 (`ENOMOTO_MIP_CUT_AGE_HIGHS`) は逆効果で採らない (ノードの LP の反復がかえって増える)。

## MIP: 局所探索が最初の実行可能解で止まる不具合を直し、強分岐の間も解発見スレッドの解を受け取る (採用) (2026-10-20)

neos-950242 の 2 回目の調査 (`analysis/neos950242_r2_20261020.md`)。

- 局所探索 (`heuristics::local_search`) は実行可能解 z を見つけると目的値の行 `c x <= z - 1e-6·max(|z|,1)` を足して続ける作りだが、
  刻みが行の許容誤差 FEASTOL·(1+|z|) より小さく、行が違反にならないまま探索を抜け、最初の解を返していた。刻みを、目的が整数なら
  floor(許容誤差)+1、そうでなければ max(1e-6|z|, 4·許容誤差) にした (`ENOMOTO_MIP_NO_LS_OBJ_STEP` で以前の刻み)。
- 根の解発見スレッドが動いている間は、強分岐の候補ごとにその解を受け取り、その解でノードが刈れれば強分岐をやめる
  (`ENOMOTO_MIP_NO_FIND_POLL_SB` で使わない)。neos-950242 では最初のノードの強分岐 (約 13 秒) の間、見つかった 4 を受け取れなかった。
- 40 問 + 16 問 (クラウド 4 コア、4 スレッド・60 秒、cfdaeb2、同じコンテナで既定と続けて測る対を順番を入れ替えて 2 組、
  `benchmarks/*_4t_60s_20261020_cfdaeb2_{newdef,lsstep}_rLS{a,b}.*`):

  | 組 | 40 問 解けた数 既定 / 試作 | 40 問 SGM | 不一致 | 16 問 解けた数 | 16 問 主ギャップの和 |
  |---|---|---|---|---|---|
  | LSa (既定 → 試作) | 25 / 25 | 20.12 / 20.26 | 0 | 8 / 7 | 1.502 / 1.194 |
  | LSb (試作 → 既定) | 25 / 25 | 19.79 / 19.47 | 0 | 6 / 7 | 1.524 / 1.174 |

  neos-950242 が 2 組とも解ける (15.6・15.8 秒、既定は 6 で時間切れ)。LSa で落とした hypothyroid-k1 (既定 58.5 秒) と uccase12 は
  60 秒の際の揺れ (この計測の版には打ち切り値つきの根のプロービングが入っていない)。noswot は LSa で 28.8 -> 51.6 秒、LSb で
  26.3 -> 16.4 秒と向きが逆。
- 今の develop (打ち切り値つきの根のプロービング・木の中の分離を含む) と合わせると、hypothyroid-k1 で解発見スレッドの局所探索が
  -27 を返し、暫定解が「FJ の解だけ」でなくなって暫定解なし用の RENS (-2851 = 最適値を出す) と解発見スレッドが止まり、時間切れ
  (-21〜-27) になった。解発見スレッドの解も FJ の解と同じに扱う (`inc_only_fj`) ようにした。手元 4 スレッド・60 秒: hypothyroid-k1
  26.0・25.8 秒、neos-950242 13.8 秒、nursesched-sprint02 36.0 秒、drayage-100-23 19.5 秒で最適。

## 2026-10-20: LP 面の部分 MIP の強化 (LPFACE_TIGHT) は不採用、neos-2978193-inde 2 回目の調査

- LPFACE_TIGHT=1 (T_LPFACE_TIME_FRAC=0.3, TIME_MAX=15, NODES=2000) を 12fb389 で対の計測 (4 スレッド・60 秒、同じコンテナで順序を入れ替えて 2 組)。
  - 40 問: 既定 24/25 → 25/25 (rLFa、10teams の揺れ)、rLFb は 25/25 で同じ。SGM 20.90→20.15 / 18.12→19.28。不一致 0。
  - 16 問: rLFa 6→8 (hypothyroid-k1・uccase12。どちらも揺れの大きい問題)、rLFb 6→5 (nursesched-sprint02 を落とす)。対象の問題で両方の組で解けたものはない。
  - drayage-25-23・ns1116954 などで遅くなる。既定にしない (環境変数のまま)。
- neos-2978193-inde 2 回目 (inv/neos2978193-r2-20261020): 「根のカットが LP に残るから木が大きい」は成り立たない。カットを早く外すほど木が大きくなる。唯一やや良い RESTART_CUTS_TO_POOL=1 は再スタートする問題 (mik-250・mas76・neos-911970) で悪化するので計測にもかけない。メモ: analysis/neos-2978193-inde_r2_20261020.md
- 結果: benchmarks/*_12fb389_{newdef,lpface}_rLF{a,b}.json

## 2026-10-20: HiGHS 式カット選択 + カット巡回 100 + 再スタート後のカット再追加 (HR) は不採用

- CUTSEL_HIGHS=1 T_MIP_CUT_ROUNDS=100 RESTART_CUTS_READD=1 を 233c10f で対の計測 (4 スレッド・60 秒、順序を入れ替えて 2 組)。
  - rHRa: 40 問 25→24 (qiu を落とす)、SGM 22.16→22.97。16 問 5→7 (hypothyroid-k1・neos-960392、どちらも揺れの大きい問題)。
  - rHRb: 40 問 24→23、SGM 23.98→24.99。16 問 5→4 (ns1116954 で解が見つからない)。
  - 不一致 0。対象の問題で両方の組で解けたものはなく、40 問は両方の組で減る。既定にしない。
- 結果: benchmarks/*_233c10f_{newdef,hs100readd}_rHR{a,b}.json

## 2026-10-20: 根のカットが巡回上限に達したら第 2 段階へ (CUT_PHASE2_AT_CAP) は不採用

- timtab1 の調査で、根のカットが 25 巡回の上限で止まり第 2 段階に入らないことが分かった。ENOMOTO_MIP_CUT_PHASE2_AT_CAP=1 を 5638001 で対の計測 (4 スレッド・60 秒、順序を入れ替えて 2 組)。
  - rPCa: 40 問 25→24 (10teams を落とす)、SGM 19.56→21.01。16 問 6→7 (drayage-25-23。P5 でも解けた揺れの大きい問題)、physiciansched6-2 で解が出る。
  - rPCb: 40 問 25→25、SGM 21.41→21.23。16 問 7→7。timtab1 は 60 秒では解けず暫定解は 764772→781411 と悪化、neos-1456979 で解が見つからない。
  - 不一致 0。対象の問題で両方の組で解けたものはない。既定にしない。
- 結果: benchmarks/*_5638001_{newdef,phase2cap}_rPC{a,b}.json

## 2026-10-20: TREE_SEP の HEAVY 1.25 + CUT_AGE 30 は不採用、今の既定の確認 (CB)

- 旧既定 (98b0d12) との比較 rT2a/rT2b では TREE_SEP+HEAVY+CUT_AGE が 40 問 24/25→26/26、16 問 8/9→8/11 だったが、TREE_SEP 自体の効果と区別できないので、TREE_SEP 入りの develop 6eda17d で既定と HEAVY 1.25 + CUT_AGE 30 を対で計測。
  - rHAa: 40 問 26→26、SGM 19.83→20.17。16 問 9→10 (uccase12・neos-960392 を得て beasleyC3 を落とす)。
  - rHAb: 40 問 26→26、SGM 21.72→22.29。16 問 10→9 (beasleyC3 を落とす)。
  - 不一致 0。上乗せの効果はなく、beasleyC3 を 2 組とも落とすので既定にしない。
- 今の既定 f80fa4a と、TREE_SEP・LS_OBJ_STEP・FIND_POLL_SB を止めた形の対の計測 (rCBa/rCBb):
  - 40 問 24→26 / 25→26、16 問 7→8 / 7→10。neos-950242 と neos-911970 は 2 組とも既定でだけ解ける。不一致 0。
- beasleyC3 は今の既定で 32.6 秒 (rHAa)・33.3 秒 (rHAb)・37.7 秒 (rCBb) で解ける回がある (rCBa では解けない)。
- 結果: benchmarks/*_6eda17d_{newdef,heavyage}_rHA{a,b}.json、*_f80fa4a_{newdef,prev}_rCB{a,b}.json、*_98b0d12_{newdef,treesep2}_rT2{a,b}.json

## 2026-10-20: P5 (INEQ_SINGLETON・DUAL_UB・CS_OBJ_PIVOT・FJ_LP_REPAIR・INC_LP_CAP・RINS_FJ_BOOST) は保留

- 1d1bc8c での対の計測 (rP5a/rP5b) と、今の develop に physiciansched6-2 の試作 (2bbc36d) をマージした 5f671fb での対の計測 (rPDa/rPDb)。
  - rPDa: 40 問 25→26 (10teams)、SGM 22.01→21.77。16 問 10→9 (beasleyC3 を落とす)、SGM 37.70→36.80、主ギャップの和 1.09→0.19。
  - rPDb: 40 問 26→26、SGM 20.99→20.59。16 問 11→10 (beasleyC3 を得て uccase12・roll3000 を落とす)、SGM 37.58→35.05、主ギャップの和 1.09→0.10。
  - physiciansched6-2 は既定では 4 組とも解が見つからず、P5 では 4 組とも約 10 秒で解が出る (49624〜51429、最適 49324)。
  - 不一致 0。SGM と主ギャップは良いが、16 問の解けた数が 2 組とも 1 減る (落としたのは揺れの大きい問題) ので、採用の基準 (解けた数が減らない) を満たさない。既定にしない。
- 結果: benchmarks/*_1d1bc8c_{newdef,p5}_rP5{a,b}.json、*_5f671fb_{newdef,p5}_rPD{a,b}.json

## 2026-10-20: p5s (P5 から RINS_FJ_BOOST を除いた 5 つ) も不採用

- physiciansched6-2 で解が出るには INEQ_SINGLETON・DUAL_UB・CS_OBJ_PIVOT・FJ_LP_REPAIR の 4 つがすべて要る (1 つ外すと 30 秒で解なし)。RINS_FJ_BOOST は要らない。uccase12 は 4 つだけだと 798739 に悪化し、INC_LP_CAP で戻る。
- 5f671fb で既定と p5s (4 つ + INC_LP_CAP) を対で計測 (rPSa/rPSb)。
  - 40 問: 26→26 / 26→26、SGM 20.64→20.85 / 19.73→19.59。p5s は rPSa で neos-1456979 の解が見つからない。
  - 16 問: 11→9 / 11→9。2 組とも beasleyC3 (既定 33.4・40.3 秒) と uccase12 (57.9・47.7 秒) を落とす (p5s も最適値の解は持つが証明が間に合わない)。physiciansched6-2 は 51429 / 49524 (既定は解なし)。
  - 不一致 0。16 問の解けた数が 2 組とも 2 減るので既定にしない。beasleyC3 は P5 系の 4 組中 3 組で落ちており、前処理の変更が beasleyC3 の証明を遅くしている見込み (未確認)。
- 結果: benchmarks/*_5f671fb_{newdef,p5s}_rPS{a,b}.json

## 2026-10-21: 同値な 0-1 列の代入 (PROBE_CLIQUE + PROBE_REPRESOLVE、PCR) は不採用

- physiciansched6-2 の 3 回目の調査で、probe が境界を締めると represolve に早く戻り、同値な 0-1 列の代入に届かないことが分かった。既存の PROBE_CLIQUE=1 PROBE_REPRESOLVE=1 で代入されるので、bcb64a1 (develop + physiciansched-r3) で対の計測 (rPRa/rPRb)。
  - 40 問: 26→26 / 26→26、SGM 18.79→19.70 / 19.41→19.37。30n20b8 は 2 組とも解なし → 553。blp-ar98 は 6445→6555 / 6368→7031 と悪化。neos-1456979 は組によって解の有無が入れ替わる。
  - 16 問: 10→9 / 10→9。2 組とも neos-960392 を落とす (既定 32.7・33.6 秒)。physiciansched6-2 は PCR だけでは解が出ない (p5s がないと FJ が解を出さない)。
  - 不一致 0。16 問の解けた数が 2 組とも減るので既定にしない。
- 結果: benchmarks/*_bcb64a1_{newdef,pcr}_rPR{a,b}.json

## 2026-10-21: 再スタートで前の暫定解を参照解に残す (RESTART_REF) と、根の強化との組 (gfr) は不採用

- mzzv42z の 3 回目の調査の試作。c9c751e (develop + mzzv42z-r3) で既定・rref (RESTART_REF=1)・gfr (IMPLBD_GENINT=1 T_MIP_CUT_LP_RETRY=4 FACE_SEP=off RESTART_REF=1) を 2 組 (rMZa/rMZb、順序は逆)。
  - rref: 40 問 25→26 / 26→26、16 問 11→11 / 10→7。rMZb で drayage-25-23・uccase12・neos-911970 を落とし、neos-911970 は rMZa でも 20.8→55.5 秒と遅い。既定にしない。
  - gfr: 40 問 25→25 / 26→25、16 問 11→9 / 10→8。2 組とも neos-911970・neos-960392 (rMZa は -2 しか出ない)・uccase12 を落とす。
  - 一方 gfr は 2 組とも mc11 を解く (25.5・22.7 秒、今日初めて。HiGHS はこのマシンで 65.6 秒)。mzzv42z は -20500・-20520 (最適 -20540)、roll3000 は 2 組とも 12890 に届く (証明なし)。どの部分が mc11 に効き、どの部分が neos-911970・neos-960392 を崩すかは切り分けが要る。
  - 不一致 0。
- 結果: benchmarks/*_c9c751e_{newdef,rref,gfr}_rMZ{a,b}.json

## 2026-10-21: 根のカットが巡回上限で止まり、なお大きく伸びているときに第 2 段階と HiGHS 流のカット管理へ移す (CUT_STRONG_AUTO) を既定に

- timtab1 の 3 回目の調査の試作 (src/mip/separation.rs root_cut_loop、solver.rs hcm_auto)。第 1 段階が 25 ラウンドの上限に当たり、カットで根の値が 3 割以上上がっていて直近 5 ラウンドも伸びているときだけ働く。40 問で働くのは timtab1 だけ (調査で 40 問を 10 秒・13 問を 60 秒で確かめた)。`ENOMOTO_MIP_NO_CUT_STRONG_AUTO` で止める。
- d97754d で対の計測 (rCSa/rCSb、4 スレッド・60 秒):
  - 40 問: 26→26 / 24→26 (rCSb の 10teams・noswot は揺れ)、SGM 20.78→21.05 / 23.72→23.73。
  - 16 問: 10→11 / 8→8、SGM 37.35→34.32 / 42.80→40.78。
  - timtab1 (60 秒では解けない): 暫定解 784984→774209 / 797365→790356 (最適 764772)。根の下界 495790→約 601k。
  - 不一致 0、解けた数は減らない。
- 結果: benchmarks/*_d97754d_{newdef,csa}_rCS{a,b}.json

## 2026-10-21: 固定費用型の根のカットのラウンド延長 (FC_CUT_ROUNDS) は不採用

- mc11 の 3 回目の調査の試作。6d76571 (develop + mc11-r3) で対の計測 (rFCa/rFCb)。
  - 40 問: 26→26 / 26→26、SGM 20.17→20.58 / 18.22→18.36。
  - 16 問: 10→10 / 11→11、SGM 34.06→37.33 / 32.88→32.83。mc11 は 2 組とも解けない (11735→11712 / 11714→11704)。beasleyC3 は rFCa で 22.0 秒 → 時間切れ、rFCb で 36.1→47.3 秒と遅くなる (固定費用型で延長が働き、根に時間を使う)。uccase12・physiciansched6-2 の差は揺れ。
  - 不一致 0。対象の問題は解けず、SGM も悪いので既定にしない。
- 結果: benchmarks/*_6d76571_{newdef,fcr}_rFC{a,b}.json

## 2026-10-21: 面の頂点のカットの選び直し (FACE_RESCUE) は不採用

- roll3000 の 3 回目の調査の試作。da070bc (develop + roll3000-r3) で対の計測 (rFRa/rFRb)。
  - 40 問: 26→26 / 25→26 (10teams は揺れ)、SGM 18.94→19.32 / 21.29→21.39。
  - 16 問: 10→11 / 10→11 だが、増えたのは neos-2978193-inde・neos-960392・uccase12 (揺れの大きい問題)。roll3000 は rFRa で既定 49.6 秒 → 時間切れ、rFRb は 12914→12890 (証明なし)。mzzv42z は 2 組とも悪化 (-19724→-17564 / -18080→-17572)。SGM 33.98→35.75 / 35.36→35.83。
  - 不一致 0。roll3000 は解けるようにならず、SGM が 4 つとも悪いので既定にしない。
- 結果: benchmarks/*_da070bc_{newdef,frs}_rFR{a,b}.json

## 2026-10-21: 固定費用型の問題でサブ MIP にカットの行を渡し、サブ MIP の根のカットを通常並みに回す (FC_SUBMIP) を既定に

- beasleyC3 の 3 回目の調査の試作。HiGHS は根の RENS (カット 434 本を含む LP から作り、通常のカットのループで解く) で 1.8 秒に 756 を出す。ENOMOTO のサブ MIP はカットの行を持たず、根のカットが 5 ラウンド・停滞 3 なので、自分の近傍の最適 (763・770) にも届かず 779・773 で止まる。
- 固定費用ネットワーク型 (fixed_charge_network_for_nodes) の問題だけで、(1) サブ MIP に LP のカットの行を加え (SUBMIP_CUTS と同じ)、(2) サブ MIP の根のカットを 25 ラウンド・停滞 10 にする。40 問で当たるのは gr4x6・rout・beavma・ran14x18-disj-8・h80x6320d、16 問では beasleyC3・mc11。`ENOMOTO_MIP_NO_FC_SUBMIP` で止める。
- 48ea5b8 で対の計測 (rFSa/rFSb、4 スレッド・60 秒):
  - 40 問: 26→26 / 26→25 (rFSb の 10teams は固定費用型でなく経路が変わらないので揺れ)、SGM 18.11→18.02 / 20.52→20.38。
  - 16 問: 10→11 / 10→12、SGM 33.63→32.39 / 37.21→33.20。beasleyC3 は 30.4→36.5 / 時間切れ→22.3 秒 (2 組とも解ける)。mc11 は 11712→11689 (最適値、証明なし) / 11781→11703。
  - 当たる問題: h80x6320d 40.4→33.0 / 45.0→38.2 秒、rout 7.2→9.6 / 9.0→11.1 秒 (遅くなる)。
  - 不一致 0。
- 結果: benchmarks/*_48ea5b8_{newdef,fcs}_rFS{a,b}.json。全問に広げた形 (SUBMIP_CUTS・サブ MIP のラウンド) は 6ffe911 で別に計測中。

## 2026-10-21: Feasibility Jump にだけ p5s の前処理をかけ直した問題を渡す (FJ_P3) を既定に

- physiciansched6-2 の 3 回目の調査の試作。p5s (INEQ_SINGLETON・DUAL_UB・CS_OBJ_PIVOT・FJ_LP_REPAIR・INC_LP_CAP) を本体の前処理に入れると beasleyC3・uccase12 で証明が遅れて不採用だったので、本体の前処理・根・木は既定のまま、FJ のスレッドの中だけで本体の前処理後の問題に INEQ_SINGLETON・CS_OBJ_PIVOT の前処理と DUAL_UB の締め付けをかけ直し、FJ (LP 修復つき) の解を後処理で本体の空間に戻す。FJ の解を受け取ったときの連続列の解き直しの LP には INC_LP_CAP と同じ時間上限を付ける。`ENOMOTO_MIP_NO_FJ_P3` で止める (`ENOMOTO_MIP_FJ_P3=submip` はサブ MIP の前処理でも使う試作のまま、既定では使わない)。
- 5a68a23 で対の計測 (rFPa/rFPb、4 スレッド・60 秒):
  - 40 問: 25→26 / 26→26、SGM 20.43→19.80 / 20.45→20.15。
  - 16 問: 10→10 / 9→9、SGM 37.74→35.98 / 38.60→36.63。physiciansched6-2 は解なし → 50826 / 51029 (最適 49324)。drayage-25-23・beasleyC3・neos-911970 を得て、uccase12 (2 組とも、HiGHS も 60 秒で解けない問題)・neos-2978193-inde を落とす。
  - 不一致 0、解けた数は減らず、SGM は 4 つとも良くなる。
- 結果: benchmarks/*_5a68a23_{newdef,fjp3}_rFP{a,b}.json

## 2026-10-21: 今日の既定化 3 つ (CUT_STRONG_AUTO・FC_SUBMIP・FJ_P3) の組み合わせの確認 (C2)

- develop 2d26a7e で既定と、3 つを止めた形 (NO_CUT_STRONG_AUTO・NO_FC_SUBMIP・NO_FJ_P3) を対で計測 (rC2a/rC2b)。
  - 40 問: 26→26 / 26→26、SGM (止めた形 → 既定) 17.97→18.29 / 20.18→20.79。2 組とも少し遅いが、差の大きい問題は 10teams・noswot・qiu (揺れの大きい問題) と h80x6320d (rC2b で 32.3→42.7 秒、rFS では 2 組とも速かった)。
  - 16 問: 10→10 / 10→10、SGM 35.79→34.27 / 33.55→35.78。beasleyC3 は 時間切れ→43.9 秒 / 19.0→39.3 秒。
  - timtab1 は rC2a で 774858→764772 (最適値、証明なし)。mc11 は rC2a で 11689 (最適値、証明なし)。
  - 不一致 0、解けた数は同じ。組み合わせの効果ははっきりせず、悪化も揺れの範囲と見て、既定はそのままにする。
- 結果: benchmarks/*_2d26a7e_{newdef,prev}_rC2{a,b}.json

## 2026-10-21: FC_SUBMIP の既定化を取り消す (mc11 の誤った最適値)

- サブ MIP の強化を全問に広げた計測 (6ffe911、rSXa) で、suball (SUBMIP_CUTS=1 T_MIP_SUBMIP_CUT_ROUNDS=25 T_MIP_SUBMIP_CUT_STALL=10) が mc11 で 34.24 秒に optimal 11712 を返した (最適値 11689、不一致)。mc11 は固定費用型なので、この経路は既定にした FC_SUBMIP (サブ MIP にカットの行 + 根のカット 25 ラウンド・停滞 10) と同じ。
- 手元 (4 スレッド・60 秒) で suball 3 回・FC_SUBMIP 既定 3 回では再現せず (時間切れ、11689〜11708)。
- 原因が分かるまで FC_SUBMIP を既定から外す (`ENOMOTO_MIP_FC_SUBMIP=1` で使う試作に戻す)。原因の調査を別に立てる。

## 2026-10-21: サブ MIP の強化を全問に広げた計測 (SX)

- 6ffe911 (develop + beasleyC3-r3) で既定・suball (SUBMIP_CUTS=1 T_MIP_SUBMIP_CUT_ROUNDS=25 T_MIP_SUBMIP_CUT_STALL=10)・subrows (SUBMIP_CUTS=1)・subrounds (ROUNDS/STALL だけ) を 2 組 (rSXa/rSXb、順序は逆)。
  - 既定: 40 問 26 / 25、SGM 19.31 / 20.93。16 問 10 / 9、SGM 33.16 / 36.46。
  - subrows: 40 問 26 / 26、SGM 18.94 / 20.12。16 問 12 / 10、SGM 32.91 / 36.38。不一致 0。4 つの指標とも既定以上。
  - suball: 40 問 26 / 26、SGM 19.23 / 21.44。16 問 12 / 10。rSXa で mc11 が optimal 11712 (誤り、最適 11689)。
  - subrounds: 40 問 25 / 25、SGM 20.76 / 20.70。16 問 10 / 9。良くない。
- 効いているのはカットの行で、ラウンドを増やすのは効かない。ただし mc11 の誤った最適値の原因 (調査中、inv/mc11-wrongopt-20261021) が分かるまで、行を渡す形も既定にしない (2026-10-16 の計測では SUBMIP_CUTS で ns1830653・net12 が悪化していたことにも注意)。
- 結果: benchmarks/*_6ffe911_{newdef,suball,subrows,subrounds}_rSX{a,b}.json

## 2026-10-21: 取り出したノードで外された効いていたカットを戻す (RESTORE_READD=3) は保留

- 取り出したノードの最初の LP の調査 (analysis/node_restore_20261021.md): DSE 重みは既定でほぼ引き継がれている。重いのは共有の待ち行列から来たノード (1300〜6500 反復) と、保存した後に加わった・外されたカットのあるノード。READD=3 は外された効いていたカットの行を戻し (手元の待ち行列)、共有の待ち行列には効いていたカットと重みを付けて渡す。共有から来たノードは 150〜290 反復に減り、mc11 (打ち切り値つき 90 秒) の下界・neos-2978193-inde (同 120 秒) の解ける回数が良くなった。
- f3f8692 で対の計測 (rRDa/rRDb):
  - 40 問: 26→25 / 25→25、SGM 21.29→21.55 / 21.57→21.61。rRDa で noswot を落とし、qiu は 30.0→37.1 秒 (調査どおり、ノードが増える)。
  - 16 問: 9→11 / 9→8、SGM 37.57→36.35 / 39.92→39.40。beasleyC3・uccase12・drayage-25-23 の出入りは揺れ。mc11・neos-2978193-inde は 60 秒では解けない。
  - 不一致 0。解けた数・SGM ともはっきりした差がなく、40 問は少し悪い向き。既定にしない (メモリも neos5 で 168→約 350 MB)。
- 結果: benchmarks/*_f3f8692_{newdef,readd}_rRD{a,b}.json

## 2026-10-21: gfr の切り分けの試作 Qf (GR_AUTO=2 FACE_SEP_FC=off RESTART_REF=1) と直した RESTART_REF は保留

- gfr の切り分け (analysis/gfr_split_20261021.md): mc11 に効くのは F (FACE_SEP=off、1 ラウンドの分離が 3 回 → 1 回になり背景のカットが 22〜25 → 50〜57 ラウンド回る)、mzzv42z は G+R+F、neos-911970 を崩すのは F、neos-960392 は G+R+F。Qf は一般整数のある問題だけ G+R+F、固定費用型だけ F、直した X。
- 1feb4bc で既定・qf・rref を 2 組 (rQFa/rQFb、順序は逆)。
  - rQFa: qf は 40 問 26→26 (SGM 20.20→20.24)、16 問 10→12 (SGM 34.19→34.04)。mc11 を 17.7 秒で解く (60 秒の既定の流れで初めて)、uccase12 も解く。mzzv42z -17314→-20500。
  - rQFb: qf は 40 問 26→23 (SGM 21.35→22.45)、16 問 10→9 (SGM 36.14→38.20)。10teams (働かない問題、揺れ)・noswot (一般整数あり、既定も 59.8 秒の境目)・h80x6320d (固定費用型、48.7 秒 → 時間切れ) を落とし、mc11 は最適値 11689 だが証明なし、uccase12 も落とす。
  - 両組とも qnet1 3.5・4.8 → 6.7・7.0 秒 (調査どおり)。neos-1456979 は rQFa で解なし → 234。
  - rref: 40 問 26→26 / 26→25、16 問 10→10 / 10→11。rQFa で neos-960392 を落とし mc11 は 11820 と悪い。
  - 不一致 0。qf は組によって大きく違い (rQFb は 40 問で 3 減る)、基準を満たさないので既定にしない。mc11・mzzv42z には効くので、働く条件をさらに絞る (h80x6320d を外すなど) 余地がある。
- 結果: benchmarks/*_1feb4bc_{newdef,qf,rref}_rQF{a,b}.json

## 2026-10-21: 並列の木の探索で部分木を失ったまま最適と報告する不具合の修正

- mc11 で 2 回 (11712: SUBMIP_CUTS + サブ MIP のカット 25 ラウンド、11728: IMPLBD_GENINT + CUT_LP_RETRY + RESTART_REF) 誤った最適値を返した件の調査 (analysis/mc11_wrongopt_20261021.md、analysis/partree_race_20261021.md)。
- 原因: ヒューリスティクス役のスレッドが木の探索に戻った直後の pool_balance が、busy を増やさずに共有の待ち行列から下界最小のノードを取っていた。そのスレッドは部分木を持ったまま「待っている側」に数えられ、ほかのスレッドが同時に待ち状態で共有の待ち行列が空になると、busy == 0 で探索終了と判定され、残ったノードの下界を捨てて optimal を返していた。サブ MIP の設定には固有でない。
- 修正 (src/mip/solver.rs): 待っている側のままノードを取るときは錠の中で busy に戻す。安全網として、主の終わりに止めた従や共有の待ち行列に打ち切り値未満のノードが残っていれば警告して NotSolved を返す。診断 `ENOMOTO_MIP_TREE_DIAG`、修正を外す `ENOMOTO_MIP_TREE_NO_BALANCE_BUSY_FIX`・`ENOMOTO_MIP_TREE_NO_END_CHECK`。
- 確認: 起きやすくする仕掛けつきで markshare_4_0 が 30 回中 17 回部分木を失って optimal → 修正後 0 回。仕掛けなしの 138 回 (mc11・beasleyC3・rout・neos-911970) で値はすべて正しい。11712 の回がこの経路だったかは確かめられていない (形はよく合う)。計測では "MIP: WARNING" を見張る。

## 2026-10-21: 根のカットが動かない問題で再スタート後の根を短くする (FLAT_RESTART) は不採用

- neos-2978193-inde の 4 回目の調査の試作 `ENOMOTO_MIP_FLAT_RESTART=1` (analysis/ の neos-2978193-inde 4 回目のメモ)。afeef1a (develop 5ed9443 + 試作) で 40 + 16 問、同じコンテナで newdef と対にして 2 組 (FLa: newdef→flat、FLb: flat→newdef)。
- 40 問: FLa newdef 23・SGM 24.35 / flat 22・25.04、FLb flat 25・21.63 / newdef 25・21.45。16 問: FLa newdef 8・44.20 / flat 7・46.37、FLb flat 9・38.64 / newdef 10・36.46。不一致 0、"MIP: WARNING" 0。
- 2 組とも解けた数が減るか同じで SGM も悪いので不採用。10teams (FLa) を落とし、beasleyC3 (FLa)・noswot (FLb) は解けたが揺れの範囲。neos-2978193-inde は両方とも時間切れ (目的値は最適値に到達、証明できない)。

## 2026-10-21: 競合の修正後のサブ MIP 強化 (FC_SUBMIP・SUBMIP_CUTS) の計測 (PF) は既定にしない

- develop 5ed9443 (並列の木の競合の修正後) で 40 + 16 問、newdef / fcs (`ENOMOTO_MIP_FC_SUBMIP=1`) / subrows (`ENOMOTO_MIP_SUBMIP_CUTS=1`) を同じコンテナで 2 組 (PFa・PFb は順を逆に)。
- 40 問 (解けた・SGM): PFa newdef 26・21.05 / fcs 26・21.05 / subrows 26・20.64、PFb newdef 26・21.92 / fcs 26・21.39 / subrows 26・21.17。
- 16 問: PFa newdef 10・35.44 / fcs 10・35.91 / subrows 11・33.54、PFb newdef 10・37.74 / fcs 9・36.03 / subrows 9・35.33。
- 不一致はどの設定も 0。SGM は subrows が 4 つとも良いが、PFb の 16 問で解けた数が 1 減るので基準を満たさない。fcs も PFb で 1 減る。mc11 の誤った最適値 (11712・11728) の原因が分かるまでどちらも既定にしない。
- この計測では計測スクリプトがソルバーの stderr を捨てていて "MIP: WARNING" を見られなかったので、以後は結果の JSON の `mip_warnings` と 1 問 1 行の要約の `MIP_WARNING=` に残すようにした (6ecd00c)。

## 2026-10-21: 同値な 0-1 列の代入を絞って効かせる (PROBE_EQUIV2 + EQUIV2_CUTS) は保留

- physiciansched6-2 の 4 回目の試作 (analysis/ の physiciansched6-2 4 回目のメモ)。537659c で 40 + 16 問、newdef と対にして 2 組 (EQa: newdef→eq2、EQb: eq2→newdef)。
- 40 問 (解けた・SGM): EQa newdef 26・21.56 / eq2 26・22.10、EQb newdef 26・20.29 / eq2 26・20.89。
- 16 問: EQa newdef 8・39.87 / eq2 9・37.51、EQb newdef 10・35.91 / eq2 9・37.06。不一致 0、"MIP: WARNING" 0。
- 40 問の SGM が 2 組とも悪く、16 問は一勝一敗なので既定にしない。eq2 では physiciansched6-2 に 2 組とも暫定解が出ない (newdef は 51029・50826): 代入後の前処理後が 1 万行を切り、FJ 用の問題で INEQ_SINGLETON が効かなくなるため (analysis/fj_nosol_20261021.md)。`ENOMOTO_MIP_FJ_P3_INEQ=1` の計測 (FJQ) の後に組み合わせで測り直す。

## 2026-10-21: FJ 用の問題で行数に依らず INEQ_SINGLETON (FJ_P3_INEQ)・FJ の種の最少回数 (FJ_MIN_TRIALS=8) は不採用

- physiciansched6-2 の FJ が解を出さない調査 (analysis/fj_nosol_20261021.md) の試作。45c6090 で 40 + 16 問、newdef / ineq (`ENOMOTO_MIP_FJ_P3_INEQ=1`) / min8 (`ENOMOTO_MIP_FJ_MIN_TRIALS=8`) を同じコンテナで 2 組 (FJQa・FJQb は順を逆に)。
- 40 問 (解けた・SGM): FJQa newdef 26・22.02 / ineq 26・21.30 / min8 26・21.15、FJQb newdef 26・21.71 / ineq 26・21.30 / min8 24・22.02。
- 16 問: FJQa newdef 11・34.24 / ineq 9・37.12 / min8 10・36.88、FJQb newdef 10・34.80 / ineq 9・35.54 / min8 9・36.88。不一致 0、"MIP: WARNING" 0。
- どちらも 16 問で 2 組とも解けた数が減るので不採用 (ineq は beasleyC3・uccase12、min8 は neos-960392・beasleyC3 を落とす。ineq が FJ 用の問題を変えるのは 55 問中 dcmulti・roll3000 だけなので、落ちた問題の多くは揺れ)。physiciansched6-2 は 6 本とも 9.4〜10.5 秒で暫定解 51029 が出た。
- eq2 (PROBE_EQUIV2 + EQUIV2_CUTS) と ineq の組み合わせは、ineq 単独で良くないので測らない。

## 2026-10-21: 浮動小数の誤差に埋もれた双対証明を捨てる (mc11 の誤った最適値の型)

- mc11 の誤った最適値 11728 の調査の続き (analysis/partree_race_20261021.md §9、Fable)。誤った最適値そのものは約 90 回で再現しなかったが、打ち切り値 11728 を与えると、既知の最適解 11689 を切る双対証明が作られて全スレッドに取り込まれ、数百ノードを LP を解かずに刈る誤りを 46 回中 2 回観測 (11728 の回のログと形が一致、推測)。
- 原因: その証明の行の重み y が -5.4e20 (別の回は 1.6e18)。定数項 Σ y_i b_i と被約費用 c - y^T A が桁落ちし、最適解を 4.5e7 も「破る」証明になる。強分枝の子を打ち切り値つきで解き ObjectiveBound で止まった LP の双対値とみられる (推測)。
- 修正 (src/mip/solver.rs `add_proof_from`): 破れの幅 (最小活動量 - 右辺) が `ENOMOTO_T_MIP_PROOF_NUM_TOL` (1e-9) × (Σ|y_i|(1+|b_i|) + Σ|d_j|(1+|境界_j|)) 以下なら証明とそこから作る衝突を捨てる。Farkas の射線は正規化してから同じ判定。
- 確認: 修正後 mc11 打ち切り値 11728 を 50 回 + 既定 6 回、beasleyC3・rout・neos-911970・pk1 各 3 回 (4 スレッド 60 秒) で目的値はすべて正しい。捨てた証明は 68 回で 1 本。cargo test 308 通過。40 + 16 問の計測は別に立てる。

## 2026-10-21: サブ MIP の前処理だけを強める (PROBE_ADAPTIVE_SUBMIP・CLIQUE_EXTEND_SUBMIP) は不採用

- ユーザーの案 (サブ MIP の強化はカットではなく係数強化・伝播で)。係数強化・伝播は既にサブ MIP の前処理でも行っているので、サブ MIP で弱めている 2 つ (成果連動のプロービングの予算、集合詰め込み行の拡張) を本体並みにした。develop d7a3136 で 40 + 16 問、newdef / subpre (`ENOMOTO_MIP_PROBE_ADAPTIVE_SUBMIP=1 ENOMOTO_MIP_CLIQUE_EXTEND_SUBMIP=1`) / subprb (プロービングだけ) を 2 組 (SPa・SPb は順を逆に)。
- 40 問 (解けた・SGM): SPa newdef 24・25.00 / subpre 24・24.31 / subprb 22・25.49、SPb newdef 26・19.88 / subpre 25・21.03 / subprb 26・20.23。
- 16 問: SPa newdef 5・48.07 / subpre 8・46.89 / subprb 7・43.71、SPb newdef 10・35.49 / subpre 9・36.56 / subprb 9・38.18。不一致 0、"MIP: WARNING" 0。
- SPa は機械が遅く (newdef が 40 問 24・16 問 5)、そこでは subpre・subprb が 16 問で良い (ns1116954・neos-911970・hypothyroid-k1)。速い SPb では両方とも解けた数が減る。基準を満たさないので不採用。

## 2026-10-21: 根のカットの LP を厳密な DSE 重みから解く (CUT_DSE_EXACT)・加えた行の重みを埋めて続きから解く (ROWS_DSE_EXACT + LP_RESUME) は不採用

- physiciansched6-2 の根のカットの LP が終わらない調査 (analysis/lp_hang_20261021.md) の最初の試作。重みがずれる根本の原因 (仕上げ・主単体法への引き継ぎのピボットで重みを更新していない) を直す前の対症療法。7ce7077 (develop d7a3136 + 試作) で 40 + 16 問、newdef / cutdse / rowsres を 2 組 (LDa・LDb は順を逆に)。
- 40 問 (解けた・SGM): LDa newdef 26・21.30 / cutdse 25・22.05 / rowsres 26・21.24、LDb newdef 23・24.68 / cutdse 22・25.95 / rowsres 24・24.14。
- 16 問: LDa newdef 9・37.32 / cutdse 10・39.64 / rowsres 9・39.18、LDb newdef 7・44.96 / cutdse 6・46.97 / rowsres 8・44.80。不一致 0。
- cutdse は 2 組とも 40 問で解けた数が減り SGM も悪い。rowsres は 16 問の SGM が LDa で悪い。どちらも不採用。根本の修正 (計測 DF) で判断する。
- LDb の cutdse で h80x6320d に "MIP: WARNING" が 1 件 (optimal、値は正しい)。本文が残っていなかったので Fable の調査を立て、計測スクリプトに本文も残すようにした (121ed10)。

## 2026-10-21: 仕上げ・主単体法への引き継ぎのピボットでも DSE 重みを更新する (修正、既定)

- physiciansched6-2 の根のカットの LP が終わらない調査 (analysis/lp_hang_20261021.md、Fable)。双対単体法の主ループの出口で保存した DSE 重みを次の warm start に引き継いでいたが、その後の cleanup・polish・主単体法への引き継ぎ (1 回の求解に 20〜3210 回のピボット) では重みを更新していなかった。引き継いだ重みは求解のたびにずれが積もり (10 倍以上ずれた行: 根のカット 4 ラウンドで 1127 行、最大 1e8 倍。binkar10_1 のノードの求解の 92%)、離基行の選択が Dantzig 規則並みになっていた。
- 修正: それらのピボットでも `DseState::update_after_pivot` で重みを更新し、巻き戻し・基底の修復の後は重みを未知にして次の warm start で厳密な値を埋める。`ENOMOTO_NO_POLISH_DSE=1` で以前の動作。修正後はずれた行 0。
- 計測 (8c6fe91 = develop f576181 + 修正、40 + 16 問、2 組): 40 問 (解けた・SGM) DFa 修正 25・21.32 / 修正なし 25・21.40、DFb 25・20.75 / 26・20.93。16 問 DFa 11・34.60 / 10・37.58、DFb 10・33.99 / 9・36.00。SGM は 4 つとも良く、解けた数は計 71 対 70 (DFb の 40 問で揺れる noswot を落とす)。不一致 0、"MIP: WARNING" 0。不具合の修正なので既定にした。
- 修正 + `ENOMOTO_MIP_LP_RESUME=1` (時間切れの LP を続きから解く) は DFa 25・21.25 / 10・33.81、DFb 24・21.16 / 11・34.94 で修正だけと差がなく既定にしない。選んだ行の重みの検査 (`ENOMOTO_DSE_WEIGHT_CHECK`、HiGHS の選び直し相当) は計測 DC で判断する。

## 2026-10-21: 選んだ行の DSE 重みの検査 (DSE_WEIGHT_CHECK) は不採用

- ユーザーの案 (通常の LP と同じく DSE 重みのずれを検出する)。HiGHS は選んだ行の重みを ‖row_ep‖² で上書きし、保持値が 0.25 倍未満なら行を選び直すだけで、全行の計算し直しはしない (analysis/lp_hang_20261021.md §6.3)。試作 `ENOMOTO_DSE_WEIGHT_CHECK=1` (HiGHS と同じ選び直し + ずれが多ければ全行を厳密に計算し直す、`ENOMOTO_T_DSE_RECOMPUTE=0` で選び直しだけ)。
- b19b60a (DSE 重みの修正 + 試作) で 40 + 16 問、newdef (修正だけ) / chk0 (選び直しだけ) / chkrows (検査 + 計算し直し + `ENOMOTO_MIP_ROWS_DSE_EXACT=1`) を 2 組。
- 40 問 (解けた・SGM): DCa newdef 26・22.19 / chk0 25・22.24 / chkrows 24・23.21、DCb newdef 25・20.71 / chk0 25・21.01 / chkrows 24・21.60。
- 16 問: DCa newdef 10・36.77 / chk0 8・39.45 / chkrows 7・44.11、DCb newdef 10・34.99 / chk0 9・36.27 / chkrows 7・41.79。不一致 0。
- 根本の修正の後は検査の出番がほとんどなく (ノードで 0〜7 回)、どちらも修正だけより悪いので不採用。DCb の newdef で roll3000 に "MIP: WARNING" が 1 件 (時間切れ、本文なし)。h80x6320d の警告と合わせて Fable の調査に回した。

## 2026-10-21: 木のスレッドの解を受け取ってから比べる (h80x6320d の警告の誤報)、共有の最良値が主に届かなければ最適と報告しない

- 計測 LDb の cutdse で h80x6320d に "MIP: WARNING" が 1 件 (optimal、値は正しい) 出た件の調査 (analysis/h80x6320d_warning_20261021.md、Fable)。警告は「木のスレッドが主より良い解で終わった」で、答えの正しさに関わらない誤報。主は従を待つ間は受信箱 (従の解) を見ず、終わり際に従が見つけた解は join_workers の後の take_inbox で届くが、join_workers は受信箱を受け取る前に比べて警告していた。根の RINS を切った再現設定で 38 回中 2 回。
- 修正 (src/mip/solver.rs): 従の結果を集めてから受信箱を受け取り、その後で比べる。それでも従が良ければ従の解を暫定解に試し、まだ悪ければ警告。合わせて「共有の最良値が主の暫定解より良い」(公表した解が主に届いていない) ときに警告だけで optimal と報告していたのを NotSolved にした (`ENOMOTO_MIP_TREE_NO_END_CHECK` で以前どおり)。修正版の再現設定 16 回で警告 0。cargo test 308 通過。
- 計測 DCb の newdef の roll3000 (時間切れ) と QPa の newdef の blp-ar98 も同じ警告 #4 の誤報 (時間切れの経路も join_workers → take_inbox の順)。修正後の roll3000 60 秒 10 回で警告 0。PR の mc11 も修正前の develop で本文を取って同じ #4 と確認、10teams は再現しなかったが同じ型とみる。修正入りの 8564ace では 4 問とも警告 0 (各 10 回)。

## 2026-10-21: 双対証明の修正の確認と、FC_SUBMIP・SUBMIP_CUTS の再計測 (PR): 修正は既定のまま、サブ MIP の強化は不採用

- develop bb93649 (双対証明の修正入り) で 40 + 16 問、newdef / oldproof (`ENOMOTO_T_MIP_PROOF_NUM_TOL=0` で修正を外す) / fcs (`ENOMOTO_MIP_FC_SUBMIP=1`) / subrows (`ENOMOTO_MIP_SUBMIP_CUTS=1`) を 2 組 (PRa・PRb は順を逆に)。
- 40 問 (解けた・SGM): PRa newdef 26・22.21 / oldproof 25・22.06 / fcs 26・22.26 / subrows 26・21.99、PRb newdef 26・21.43 / oldproof 25・21.99 / fcs 26・22.27 / subrows 26・22.08。
- 16 問: PRa newdef 11・36.11 / oldproof 9・37.61 / fcs 10・36.83 / subrows 9・37.62、PRb newdef 11・32.54 / oldproof 10・39.84 / fcs 10・36.28 / subrows 9・38.39。不一致はどれも 0。
- 双対証明の修正は解けた数が 2 組とも多く (40 問 +1、16 問 +1〜2) 既定のまま。fcs・subrows は 2 組とも 16 問で解けた数が newdef より減るので不採用 (mc11 の誤った最適値は出なかった)。
- "MIP: WARNING" は PRb の oldproof の mc11 (時間切れ) と PRa の subrows の 10teams (optimal・正しい値) に各 1 件。ビルドが本文を残す前のもので種類は不明。Fable の調査に回した。

## 2026-10-21: 今日の修正 3 つ (DSE 重みの更新・双対証明の誤差・木のスレッドの解の受け取り) を合わせた確認 (TD)

- develop 8564ace で 40 + 16 問、newdef と fixoff (`ENOMOTO_NO_POLISH_DSE=1 ENOMOTO_T_MIP_PROOF_NUM_TOL=0 ENOMOTO_MIP_TREE_NO_END_CHECK=1`) を 2 組 (TDa・TDb は順を逆に)。
- 40 問 (解けた・SGM): TDa newdef 25・21.17 / fixoff 25・22.37、TDb newdef 25・21.40 / fixoff 25・21.43。
- 16 問: TDa newdef 8・38.91 / fixoff 10・39.63、TDb newdef 11・36.73 / fixoff 11・37.08。不一致 0、"MIP: WARNING" 0 (本文を残す計測スクリプトで)。
- SGM は 4 つとも修正ありが良い。TDa の 16 問で解けた数が 2 減ったのは beasleyC3 (755 対 754、47 秒) と uccase12 (50 秒) で、どちらも回ごとに揺れる問題。修正は答えの正しさと LP の内部状態の不具合を直すものなので既定のまま。

## 2026-10-21: Qf の絞り込み P3 を既定に (一般整数のある問題で implied bound・カットの LP の延長・面の分離の停止、小さな固定費用型で面の分離の停止)

- gfr (根のカットの強化) の切り分けから出た Qf (G: 一般整数を相手にした implied bound カット、R: カットを入れた LP の時間の上限で止まったら 4 倍まで解き続ける、F: 固定費用型で面の頂点の分離を止める、X: 再スタート後の暫定解の扱い) の絞り込み (analysis/qf_narrow_20261021.md)。mc11・mzzv42z に効き h80x6320d・nursesched-sprint02・qnet1 を崩していた原因を調べ、X を外し、G・R と面の分離の停止は一般整数の列が自由な列の 1% 以上の問題だけ (`ENOMOTO_T_MIP_GR_AUTO_MIN_FRAC` 0.01)、F は前処理後 5000 列以下の固定費用型だけ (`ENOMOTO_T_MIP_FACE_SEP_FC_MAXCOLS` 5000) にした (閾値は効く問題と崩れる問題の間に引いた値)。
- 計測 (40 + 16 問、newdef と対、4 組):
  - QPa (7a613c0): 40 問 26・20.25 → 26・20.19、16 問 10・36.57 → 11・37.86
  - QPb: 40 問 25・21.05 → 26・20.15、16 問 10・35.07 → 12・33.50
  - QCa (fd17d88 = develop 8564ace + 試作): 40 問 25・21.78 → 26・20.72、16 問 11・36.47 → 11・35.57
  - QCb: 40 問 26・18.51 → 26・18.96、16 問 9・33.94 → 12・32.77
- 解けた数は 4 組とも減らず計 +7 (mc11・roll3000・drayage-25-23・neos-2978193-inde・10teams・noswot など)。SGM は 8 つ中 6 つ良く、悪い 2 つ (QPa の 16 問 +1.3 秒、QCb の 40 問 +0.45 秒) は小さい。mzzv42z の主ギャップは 4 組とも 0.13〜0.16 → 0.005〜0.05。不一致 0、"MIP: WARNING" 0。基準の SGM を 2 か所わずかに外すが、4 組で解けた数が一貫して増えるので既定にした。
- 既定の値: `ENOMOTO_MIP_GR_AUTO=2` 相当、`ENOMOTO_T_MIP_GR_AUTO_MIN_FRAC` 0.01、`ENOMOTO_MIP_FACE_SEP_FC=off` 相当、`ENOMOTO_T_MIP_FACE_SEP_FC_MAXCOLS` 5000。以前の動作は `ENOMOTO_MIP_NO_GR_AUTO=1 ENOMOTO_MIP_FACE_SEP_FC=on`。Qf から X だけ外した qfp1 は QPa の 40 問で -1 なので使わない。
- 残る心配: 閾値は 2 組の問題に合わせたもの。キャッシュにない固定費用型 (beasleyC・mc7/8・h50x2450 など) では未確認。

## 2026-10-21: 時間切れで返す下界が -inf になる 2 経路の修正

- physiciansched6-2 の 5 回目の調査で、時間切れの回に返り値の `best_bound` が -inf になる回があった (既定の mzzv42z でも)。調査 (analysis/bound_inf_20261021.md、Fable)。
- 原因: (A) 木の従のスレッドが写しの根の LP で時間切れになると下界 -inf で終わり、主が従の下界の最小を取るので全体が -inf になる (mzzv42z: 従 3 本が 10843 行の根の LP を基底なしで解いて 60 秒までに終わらない)。従は共有の待ち行列からノードを取る前なので +inf を返すべき。(B) 暫定解なしで終わった求解 (再スタート後を含む) は「前処理の目的値の定数のずれが分からない」として下界を -inf にしていた (実際には定数は offset に入っていてずれは ~0)。
- 修正 (src/mip/solver.rs・mod.rs): 従が根の LP で時間切れ・失敗したときの下界は +inf。求解ごとの根の LP (カット後) の値を持ち、時間切れなどの終わり方と再スタートの返り値の下界をそれで抑える (暫定解があればその値で上から抑える)。暫定解がなくても前処理後の下界を返す。
- 確認: mzzv42z -20785.7・-20783.9 (最適 -20540)、physiciansched6-2 48587〜48823 (49324)、roll3000・timtab1・30n20b8・supportcase26 も有限で最適値以下。cargo test 308 通過。
- 副産物: mzzv42z では木の従 3 本が根の LP を基底なしで解き直して 60 秒までに木に加わらない (写しが根の基底を持たない)。

## 2026-10-21: INEQ_SINGLETON を使う行数の下限を 1 万から 5000 に下げる (m5k) は不採用

- ユーザーの案。`ENOMOTO_T_LARGE_PRESOLVE_MIN_ROWS=5000` (LP の前処理と共通の下限) を develop 34e55d0 で 40 + 16 問、newdef / m5k / m5keq2 (m5k + `PROBE_EQUIV2` + `EQUIV2_CUTS`) を 2 組。
- 40 問 (解けた・SGM): IQa newdef 25・21.14 / m5k 26・19.79 / m5keq2 26・20.45、IQb newdef 26・20.88 / m5k 26・20.37 / m5keq2 26・21.40。
- 16 問: IQa newdef 11・32.67 / m5k 11・36.17 / m5keq2 10・33.49、IQb newdef 11・36.52 / m5k 10・38.42 / m5keq2 10・39.64。不一致 0、"MIP: WARNING" 0。
- m5k は 40 問の SGM が 2 組とも良いが、16 問の SGM が 2 組とも悪く IQb で beasleyC3 を落とすので不採用。physiciansched6-2 は IQa の m5k で根の下界 49110・暫定解 50626 だったが IQb の m5k では 51029 で再現しない。m5keq2 も 16 問で 2 組とも解けた数が減る。

## 2026-10-21: physiciansched6-2 の 5 回目の試作 (代入 + カットの予算 + 代入後の FJ + tableau 行の HiGHS の規則) は保留

- analysis/physiciansched_r5_20261021.md の試作 e2all (`ENOMOTO_MIP_PROBE_EQUIV2=1 ENOMOTO_MIP_EQUIV2_CUTS=1 ENOMOTO_MIP_EQUIV2_FJ=1 ENOMOTO_MIP_EQUIV2_TAB=1`、代入が働くのは 55 問中 physiciansched6-2 だけ)。442434b で 40 + 16 問を 2 組。
- 40 問 (解けた・SGM): R5a newdef 26・20.05 / e2all 26・19.94、R5b newdef 25・20.39 / e2all 25・20.18。
- 16 問: R5a newdef 11・31.47 / e2all 11・33.22、R5b newdef 12・33.51 / e2all 11・35.64 (uccase12 49.3 秒 → 時間切れ)。不一致 0、"MIP: WARNING" 0。
- physiciansched6-2: 暫定解 51029 → 50626・50124、最初の暫定解 9.3〜9.5 → 7.4〜7.5 秒、時間切れの下界 48587 → 49065・49291 (最適 49324)。まだ 60 秒では解けない。
- 16 問の SGM が 2 組とも悪く R5b で解けた数が 1 減る (他の問題は同じ形を解くので揺れか、2 巡目のプロービング 0.1〜0.5 秒の分) ので基準を満たさず保留。physiciansched6-2 が 60 秒で解けるところまで進めてから測り直す。

## 2026-10-22: 木の従に写しの根の基底と DSE 重みを渡す (SNAP_BASIS) は不採用

- 下界 -inf の調査の副産物 (analysis/bound_inf_20261021.md §6、Fable)。従が写しの根の LP を基底なしで解き直す (mzzv42z で 2〜3 万反復・13〜20 秒) のを、主の LP の基底と DSE 重みからの warm start (71〜438 反復・0.1〜0.4 秒) にした。db15019 (develop 68941b0 + 修正) で 40 + 16 問、newdef (修正あり) / nosnap (`ENOMOTO_MIP_TREE_NO_SNAP_BASIS=1`) を 2 組。
- 40 問 (解けた・SGM): SBa newdef 24・21.90 / nosnap 26・20.22、SBb newdef 25・20.43 / nosnap 26・19.98。
- 16 問: SBa newdef 10・36.22 / nosnap 12・35.81、SBb newdef 10・36.56 / nosnap 11・35.94。不一致 0、"MIP: WARNING" 0。
- 2 組とも 40 問・16 問で解けた数が 1〜2 減り SGM も悪い (10teams・noswot・neos-911970・beasleyC3・uccase12 を落とし、mc11 を得る)。従が早く木に加わること自体が損になっている理由は未解明 (Fable に調査を依頼)。修正のコードは inv/bound-inf-20261021 にあり、develop には入れない。

## 2026-10-22: 一般整数のある問題で再スタートの参照解と背景のカットの後の RINS を働かせる (GR_RESTART) は不採用

- mzzv42z の 4 回目の調査 (analysis/mzzv42z_r4_20261021.md) の試作 `ENOMOTO_MIP_GR_RESTART=1`。0e7cff6 (develop 68941b0 + 不採用の SNAP_BASIS + 試作) で 40 + 16 問を 2 組。
- 40 問 (解けた・SGM): GRa newdef 26・19.65 / grr 26・20.17、GRb newdef 26・20.01 / grr 26・19.40。
- 16 問: GRa newdef 12・34.71 / grr 10・35.10 (mc11・roll3000 を落とす)、GRb newdef 9・37.21 / grr 11・33.23 (drayage-25-23・mc11 を得る)。不一致 0、"MIP: WARNING" 0。
- 一勝一敗で、GRa の 16 問で解けた数が 2 減るので不採用。mzzv42z の暫定解は 2 組とも良い (-20240・-20260 → -20390・-20480) が最適には届かない。

## 2026-10-22: 写しの根の基底を根の LP が重い問題 (1 秒以上) だけに渡す (SNAP_BASIS のゲート) も不採用

- SNAP_BASIS が悪化する理由の調査 (analysis/bound_inf_20261021.md §7、Fable): DSE 重みでも時刻でもなく、従が主と同じ頂点から始めて根の被約費用による固定と木のヒューリスティクスの多様性が失われるため (60 秒の揺れが大きく推測を含む)。主の根の LP (カット前) に `ENOMOTO_T_MIP_SNAP_BASIS_MIN_ROOT_SECS` (1) 秒以上かかった問題だけ基底を渡すゲートを付けた (04e763f)。
- cfe4149 (develop 5069597 + 修正) で 40 + 16 問、newdef (ゲート付きの修正) / nosnap を 2 組。
- 40 問 (解けた・SGM): SGa newdef 26・19.89 / nosnap 26・19.71、SGb newdef 26・19.06 / nosnap 27・18.55 (timtab1 を落とす)。
- 16 問: SGa newdef 11・33.87 / nosnap 11・37.19、SGb newdef 11・35.49 / nosnap 11・32.80。不一致 0、"MIP: WARNING" 0。
- SGM が 4 つ中 3 つ悪く、SGb の 40 問で解けた数が 1 減るので不採用。多様性を保ったまま大きい問題の従を速くする (従ごとに摂動するなど) は今後の課題。

## 2026-10-22: 一般整数のある問題の前処理を強める (PRESOLVE_GI) は保留

- 前処理の差の調査 (analysis/presolve_gap_20261022.md) の試作 `ENOMOTO_MIP_PRESOLVE_GI=1`: 一般整数のある問題 (P3 と同じ条件、55 問中 14 問) の前処理だけで、プロービングの含意の伝播 (PROBE_CLIQUE)・プロービング後のかけ直し (PROBE_REPRESOLVE、上限 6)・整数列の implied free の代入 (AGG_INT) を使う。mzzv42z の前処理後 10460×10693 → 7484×7655 (HiGHS 6139×6980)、根のカット後の下界が HiGHS 並み。
- 2986808 (develop 5069597 + 試作) で 40 + 16 問を 2 組。
- 40 問 (解けた・SGM): PGa newdef 26・20.08 / pgi 26・20.78、PGb newdef 26・19.52 / pgi 26・19.79。
- 16 問: PGa newdef 10・34.60 / pgi 10・35.80、PGb newdef 10・35.12 / pgi 10・33.35。不一致 0、"MIP: WARNING" 0。
- mzzv42z は PGb で 60 秒以内に -20540 (最適値) の暫定解が出たが、PGa では既定と同じ -20510。どちらも最適の証明まで行かない。最初の解は 8.5〜9.0 → 12.6〜12.8 秒と遅くなる (前処理が重い)。
- 解けた数は変わらず、SGM が 4 つ中 3 つ悪いので保留。前処理の時間を抑えれば候補になりうる。

## 2026-10-22: physiciansched6-2 の代入 + 根のカットの選択と削除の HiGHS 合わせ (e2hsel) は保留

- カット選択の HiGHS 合わせの調査 (analysis/cutsel_highs_20261022.md) の試作 `ENOMOTO_MIP_EQUIV2_HSEL=1 ENOMOTO_T_MIP_HSEL_AGE=0` を e2all (`PROBE_EQUIV2`・`EQUIV2_CUTS`・`EQUIV2_FJ`・`EQUIV2_TAB`) に足したもの (働くのは 55 問中 physiciansched6-2 だけ)。全問に使う `ENOMOTO_MIP_ROOT_HSEL` は beasleyC3・mc11・neos-911970 などを崩すので候補にしない。f87edd9 で 40 + 16 問を 2 組。
- 40 問 (解けた・SGM): HSa newdef 26・19.47 / e2hsel 25・20.19、HSb newdef 24・20.60 / e2hsel 22・23.21。
- 16 問: HSa newdef 10・36.07 / e2hsel 10・39.14、HSb newdef 11・34.80 / e2hsel 10・33.14。不一致 0、"MIP: WARNING" 0。
- physiciansched6-2: HSa では根の下界が 49324 (最適値) に届いたが暫定解 50124、HSb は下界 49081・暫定解 50626。60 秒では解けない。
- 他の問題は同じ形を解くのに 40 問で -1・-2 と揺れる (計測の揺れの大きさの目安)。基準を満たさないので保留。暫定解を出す側 (根の RINS のサブ MIP、計測 RH) と組み合わせて physiciansched6-2 で確かめる。

## 2026-10-22: 根の RINS のサブ MIP を HiGHS 流に解く (ROOT_SUBMIP_HL) は physiciansched6-2 の組み合わせで判断

- 根の RINS の調査 (analysis/rins_fix_20261022.md): 固定率は HiGHS と同程度で足りていて、差はサブ MIP の解き方 (時間・カット・外側のカットの行・Pump・強分枝)。試作 `ENOMOTO_MIP_ROOT_SUBMIP_HL=1` は暫定解が FJ のものだけのときに働く (55 問中 physiciansched6-2 だけの見込み)。b4cf2b6 で 40 + 16 問、newdef / hl / e2hl (hl + 代入まわり) を 2 組。
- 40 問 (解けた・SGM): RHa newdef 26・19.22 / hl 25・19.44 / e2hl 25・19.67、RHb newdef 25・20.20 / hl 26・20.43 / e2hl 26・19.91。
- 16 問: RHa newdef 9・36.02 / hl 11・32.62 / e2hl 10・34.85、RHb newdef 11・35.40 / hl 11・35.07 / e2hl 10・33.67。不一致 0、"MIP: WARNING" 0。
- physiciansched6-2: e2hl は 2 組とも暫定解 49324 (最適値) を見つけ、下界 49291・49266 (差 33〜58)。hl は 49624・49524。既定は 50826。60 秒では解けない。
- 他の問題は同じ形を解くので 40 + 16 問の差は揺れ。カット選択の HiGHS 合わせ (e2hsel、下界が 49324 に届く回がある) と組んで、physiciansched6-2 を 10 回ずつ解く計測で判断する (inv/psched-combo-20261022)。

## 2026-10-22: physiciansched6-2 の組み合わせ (代入 + 根の RINS の HiGHS 流 + カット選択の HiGHS 合わせ) は保留

- 2dceb52 (develop + rins-fix + cutsel-highs) で physiciansched6-2 を 4 スレッド・60 秒、newdef / e2hl / e2hsel / combo (e2hsel + `ENOMOTO_MIP_ROOT_SUBMIP_HL=1`) を交互に 10 回ずつ (benchmarks/psched_combo_20261022/)。
- 4 設定とも 0/10。newdef: 暫定解 51029、下界 48587〜48688。e2hl: 暫定解 49324 (最適値) が 4 回 (他は 50626)、下界 49065〜49299。e2hsel: 暫定解 50626、下界 48844 (7 回)・49291 (3 回)。combo: 暫定解 50626 (8 回)・49424・49524、下界 49324 に届いたのは 2 回 (そのときの暫定解は 49424/49524)。最適値の解と最適値の下界が同じ回にそろわない。
- 全 40 回で解は元の問題で実行可能、目的値の不一致・"MIP: WARNING" なし。
- 55 問 (combo あり/なし、10 秒): 主問題の前処理後の大きさは全問一致。代入 (EQUIV2) は graph20-20-1rand (370 組)・timtab1 (44 組)・physiciansched6-2 (2168 組) の主問題で働く。ROOT_SUBMIP_HL は暫定解が FJ のものだけなら代入がなくても働き、8 問 (10teams, app1-1, graph20-20-1rand, misc07, mzzv42z, neos-950242, nw04, supportcase26) で動いた (nw04 良化・supportcase26 悪化、各 1 回)。physiciansched6-2 だけの試作ではないので、採るなら 40 + 16 問での判断が要る (RH の 2 組は逆向きで差なし)。
- 60 秒で解けるようにならないので既定にしない。コードは rins-fix・cutsel-highs・physiciansched-r5 のブランチに残す。

## 2026-10-22: physiciansched6-2 が 60 秒で初めて解けた (代入 + 根の RINS の HiGHS 流 + in-out 分離、4/10)

- 内点解からの in-out 分離の調査 (inv/inout-sep-20261022、途中): 代入あり (e2) で physiciansched6-2 の根の下界が 3/3 で 49324 (最適値) に届く (in-out なしは 49199) が暫定解が出ない。
- d00d9b7 (develop a7a7f55 + rins-fix + inout-sep) で physiciansched6-2 を 4 スレッド・60 秒、交互に 10 回ずつ (benchmarks/psched_iohl_20261022/)。E = PROBE_EQUIV2・EQUIV2_CUTS・EQUIV2_FJ・EQUIV2_TAB。
- e2hl (E + ROOT_SUBMIP_HL): 0/10、暫定解 49324 は 2 回、根の下界 49324 は 0 回。
- e2io (E + `ENOMOTO_MIP_INOUT_SEP=1`): 1/10 (32.1 秒)、根の下界 49324 は 7 回だが暫定解 49324 は 1 回。
- e2iohl (E + HL + INOUT_SEP): 4/10 (31.9〜32.6 秒、根で終わる)、暫定解 49324 は 5 回、根の下界 49324 は 8 回。両方がそろった回だけ解ける。
- 全 30 回で解は実行可能、目的値の不一致・"MIP: WARNING" なし。
- in-out 分離と ROOT_SUBMIP_HL は physiciansched6-2 以外でも働くので、既定にするかは 40 + 16 問の対の計測で判断する。

## 2026-10-22: 木の従が根の LP の最適面の上の別の頂点・双対解から始める (TREE_DIVERSE_VERTEX) の調査

- 調査 (analysis/diverse_vertex_20261022.md、試作 7e0cccc `ENOMOTO_MIP_TREE_DIVERSE_VERTEX=<rand|frac|far|none>[,lex][,dual]`): 主の最適面の上を動くと従 3 本は互いに違う頂点に着く (10teams 270〜300 列) が、被約費用は主と同じで根の固定・受け取る境界は変わらない。`dual` (非基底の境界を乱数の幅で緩めて解き戻す) は被約費用が数十〜数千列変わり、受け取る境界が写しの基底なし並みに戻る。最適面に制限する版は mzzv42z で 31 秒かかる。
- 基底なしの従 3 本は互いに同じ頂点に着く (決定的) ことがわかった。
- 軽い 4 問 × 4 回 (60 秒): 既定 13/16、dual 12/16、rand,lex,dual 12/16 で揺れの範囲。重い問題は 60 秒では再スタートで木にほぼ入らず測れない。全 119 回で下界 ≤ 最適値。
- 調査側の判断は既定の候補ではない。決まりに従い、dual を 40 + 16 問の対で測る (inv/dv-a・dv-b-20261022、84642a7)。

## 2026-10-22: 木の従の双対解を双対の最適面の別の点へ動かす (TREE_DIVERSE_VERTEX=dual) は不採用

- 84642a7 (develop + diverse-vertex) で 40 + 16 問、newdef / dvdual (`ENOMOTO_MIP_TREE_DIVERSE_VERTEX=dual`) を順番を入れ替えて 2 組。
- 40 問 (解けた・SGM): DVa newdef 26・19.95 / dvdual 25・20.11、DVb newdef 26・19.64 / dvdual 26・20.52。2 組とも SGM が悪く、DVa は解けた数が減る。dvdual では DVb の 30n20b8・neos-1456979 が解なしで終わった。
- 16 問: DVa 10・36.25 / 10・36.47、DVb 10・34.41 / 11・33.41 (mc11 が解けた)。
- 不一致 0、"MIP: WARNING" 0。40 問で基準を満たさないので既定にしない。試作は 7e0cccc (inv/diverse-vertex-20261022)。

## 2026-10-22: in-out 分離を全問に掛ける (INOUT_SEP) と e2iohl は不採用

- d00d9b7 (develop + rins-fix + inout-sep) で 40 + 16 問、newdef / io (`ENOMOTO_MIP_INOUT_SEP=1`) / e2iohl (代入まわり + ROOT_SUBMIP_HL + INOUT_SEP) を順番を入れ替えて 2 組。
- 40 問 (解けた・SGM): IHa newdef 25・20.20 / io 23・23.03 / e2iohl 25・22.69、IHb newdef 27・19.94 / io 25・22.24 / e2iohl 24・22.92。
- 16 問: IHa newdef 11・33.89 / io 7・40.13 / e2iohl 7・40.55、IHb newdef 9・38.19 / io 7・40.51 / e2iohl 9・38.86。
- in-out で落ちる問題: neos-911970 (両組)、10teams・timtab1、16 問の beasleyC3・mc11・neos-960392 など。physiciansched6-2 は e2iohl でも 2 組とも時間切れ (IHa は暫定解 49324・下界 49191、IHb は 50124・49191。10 回の計測では 4/10)。
- 不一致 0、"MIP: WARNING" 0。全問に掛けると明らかに悪いので既定にしない。代入 (EQUIV2_USED) のある求解だけに限るゲートなどは in-out の調査 (inv/inout-sep-20261022) で続ける。

## 2026-10-22: 根のカットの in-out 分離 (INOUT_SEP) の調査

- 調査 (analysis/inout_sep_20261022.md、inv/inout-sep-20261022 86070e8): 最適面の中心付近の点 x_c (内点法) と x_lp の中点 x(α) で分離し、別枠 50 本を足す。`=face` は毎ラウンド中心を取り直す。補助: `ENOMOTO_MIP_INOUT_NO_BG`、`ENOMOTO_T_MIP_INOUT_GATE`、`ENOMOTO_MIP_INOUT_EQ2_ONLY` (同値の代入がある求解だけ)。
- 根の下界が伸びるのは最適面が広い問題: neos-911970 47.26 → 52.0 (HiGHS 52.1、本数を 100 本にしても 47.26)、physiciansched6-2 (代入あり) 49199 → 49324 (9 回中 4 回)、roll3000・misc07 も伸びる。最適面が狭い問題 (mc11・qnet1・mik・h80x6320d・timtab1) では x_lp のカットを増やすだけになる。
- 60 秒では 1 ラウンドが 2〜3 倍重くなり悪い問題が多い (mc11 2/3 → 0/3、h80x6320d 3/3 → 0/3、qnet1 3.6 → 9.5 秒など。良くなるのは beasleyC3・noswot)。NO_BG・GATE=2 でも戻りきらない。40 + 16 問の IH 計測でも全問の io は不採用。
- 調査側の推奨: 使うなら `ENOMOTO_MIP_INOUT_SEP=1 ENOMOTO_MIP_INOUT_EQ2_ONLY=1` (代入のある求解だけ)。主側 (根の RINS の HiGHS 流) と組んで physiciansched6-2 で測る (inv/psched-ioeq-20261022)。

## 2026-10-22: in-out 分離を代入のある求解だけに限る (INOUT_EQ2_ONLY) + 根の RINS は physiciansched6-2 で 0/10、保留

- bcb6a07 (develop 7dc7e98 + rins-fix + inout-sep 86070e8) で physiciansched6-2 を 60 秒 10 回ずつ (benchmarks/psched_ioeq_20261022/)。
- e2hl: 0/10 (暫定解 49324 は 2 回、根の下界 49324 は 0 回)。e2iohleq (e2hl + `ENOMOTO_MIP_INOUT_SEP=1 ENOMOTO_MIP_INOUT_EQ2_ONLY=1`): 0/10 (根の下界 49324 は 6 回、暫定解 49324 は 3 回)。全問の in-out の 4/10 は再現しなかった。
- e2iohleq の 1 回 (rep 0) は暫定解 49324・下界 49324 (どちらも 49323.99999999999) なのに time_limit で返った。終了判定を調べる (バグ調査)。
- 55 問 (10 秒): 代入が主問題で働くのは beavma・graph20-20-1rand・physiciansched6-2・timtab1、in-out が働くのも同じ 4 問 (timtab1 は悪化)。ROOT_SUBMIP_HL は 7 問で働く (nw04 16976 → 36512 など悪化もある)。
- 不一致 0、"MIP: WARNING" 0。既定にしない (保留)。

## 2026-10-22: 終了判定の修正 (根のカット後の下界・打ち切り値・上限で終わるときの判定) を既定に

- バグ調査 (analysis/term_check_20261022.md): physiciansched6-2 で暫定解 = 下界 = 49324 なのに time_limit で返った。原因は (1) 根の `root_gap_closed` がカット前の LP の値 (cur_lb) と暫定解ありしか見ない、(2) 再スタートで暫定解が前処理に捨てられ打ち切り値だけが渡る、(3) 木の最初の反復の time_up が根のノードを刈る前にある。develop の既定でも当たり、過去の計測の neos-960392 の「暫定解 = 下界 = −238 の時間切れ」11 回はこれ。
- 修正: 7d0da6e・c10c055 (根でカットの後の下界と打ち切り値も見る、上限で終わるとき下界が打ち切り値に届いていれば最適。戻すとき `ENOMOTO_MIP_NO_ROOT_CUT_GAP_EXIT`・`ENOMOTO_MIP_NO_LIMIT_GAP_EXIT`)、8763b65 (再スタート後の問題では試作 PROBE_EQUIV2 を使わない。uccase12 で再スタート後の EQUIV2 の代入が正しい解を切ることが見つかったため。原因はバグ調査 inv/equiv2-bug-20261022 で調べている)。乱数の MIP 300 問で HiGHS と突き合わせて誤り 0。
- cf6d25c (develop e47bbca + 3 つ) で 40 + 16 問、newdef / oldterm (以前の判定) を順番を入れ替えて 2 組。
- 40 問 (解けた・SGM): TFa oldterm 24・24.12 / newdef 25・23.36、TFb newdef 27・21.05 / oldterm 26・20.96。
- 16 問: TFa oldterm 9・44.57 / newdef 8・43.87 (neos-911970・beasleyC3 を落とし mc11 を解く)、TFb newdef 11・37.83 / oldterm 10・38.25 (timtab1・beasleyC3 を解く)。
- 不一致 0、"MIP: WARNING" 0。誤りの修正で、40 問は 2 組とも +1、16 問は合わせて同数、SGM は 3 組で良く 1 組で +0.09 秒なので既定にする。

## 2026-10-22: 係数の強化で許容誤差の範囲で冗長な行を縮めない (誤った最適値の修正、既定)

- バグ調査 (analysis/equiv2_bug_20261022.md): uccase12 の再スタート後に EQUIV2 で 678 組を代入した回に、根の LP が 12043.6 (最適値 11507.405 を越える) になった。組は全部正しく (HiGHS で確認)、原因は前処理の係数の強化 (tighten_coefficients)。プロービングが伝播の誤差の分だけ緩めた幅 1e-9 の連続列ができ、`x + y <= 1 - 1e-9` (許容誤差の範囲で冗長) を `2e-9 x + y <= 1e-9` に縮めて x = 1 を厳密に切っていた。既定の経路でも同じ穴があり、幅 1e-9 の連続列を入れた乱数の MIP で既定の設定でも最適解を切る例が出た。
- 修正 53d41e1: 縮めた後の係数 M - b が 1e-6 (1 + |b|) 以下なら縮めない (`ENOMOTO_MIP_COEF_TIGHTEN_TINY` で以前どおり)。回帰テスト 2 件 (0a9472a、310 件通る)。
- 確かめ: 55 問 (10 秒、既定・EQUIV2) でこの判定が働いた問題はなく前処理の結果は以前と同じ。mip_fuzz_vs_highs 300 問 (既定・EQUIV2) で食い違い 0。uccase12 (EQUIV2 + 再スタート後も使う) の根の LP は 11507.36 に戻る。
- 55 問で前処理が変わらないので 40 + 16 問の計測は省き、誤りの修正として既定にする。再スタート後に EQUIV2 を使わない手当て (8763b65) はそのまま残す。

## 2026-10-22: neos-2978193-inde の木が HiGHS の 5 倍になる原因 (双対証明のカット) の調査

- 調査 (analysis/tree_replay_20261022.md、inv/tree-replay-20261022 430b3c6e): HiGHS (1 スレッド・打ち切り値つき) は決定的に 2503 ノード。試作 `ENOMOTO_MIP_BRANCH_REPLAY` で HiGHS の分枝・ノード順をなぞっても ENOMOTO は 4261〜17521 ノードで、原因は分枝ではなくノードの下界の側。同じノードで固定する 0-1 列が約 19 本少ない。HiGHS の固定の大半は葉の双対証明から作る衝突カット (738 本、y だけ) のカットプールでの伝播。
- ENOMOTO で効かない理由: (a) 証明から大域の境界のままの整数列を右辺に移すので局所的になる (HiGHS「y 8 本の和 >= 5」、ENOMOTO「固定 4 本の和 >= 2」)、(b) カットプールが根の密なカットで非零数の上限に達し、証明のカットが入らない。HiGHS のカットを上限なしで入れるとなぞりの木は 21 ノード。
- 試作 mink = `ENOMOTO_MIP_PROOF_KEEP_INT=1 ENOMOTO_MIP_PROOF_CMIR=1 ENOMOTO_MIP_PROOF_CMIR_POOL=nocap`: neos-2978193-inde 4 スレッド・60 秒 0/3 → 3/3 (34.7〜58.6 秒)、1 スレッド・打ち切り値つき 1153・1181 ノード。40 問 1 回で 25 → 26 (noswot)。LP_INT_BOUNDS・CUTPOOL_PROP も足した版は 40 問で 23 なので採らない。
- 40 + 16 問の対を 2 組測る (inv/mink-a・mink-b-20261022、ffbdfd3)。

## 2026-10-22: 幅が許容誤差以下の列を 1 点に固定する (既定)

- 実装 (analysis/tinywidth_20261022.md): `fix_tiny_width_columns` (src/mip/mod.rs)。幅 ≤ 1e-6 の列を、区間の整数 (なければ下限) に固定する。前処理の入口・LP の前処理の後・プロービングの書き戻し・再スタートで呼ぶ。不等式の行は失う余裕だけ緩め、余裕が 1e-6 を越える列は固定しない。等式の行は破れ 1e-9 (1+|b|) までの列だけ。戻すとき `ENOMOTO_MIP_NO_TINY_WIDTH_FIX`。最初の版 (目的の側の端に固定・行を緩めない) は乱数の MIP で 11/300 の誤りを出したので直した。
- 53d41e1 の防御を外しても uccase12・seed 41 で正しい値。乱数の MIP × HiGHS で厳密に実行可能な点より悪い値を最適と返したもの 0。55 問 (10 秒) で働くのは beavma・uccase12 だけ。
- 76b8e25 で 40 + 16 問、newdef / oldtw を順番を入れ替えて 2 組。40 問 (解けた・SGM): TWa oldtw 25・20.70 / newdef 26・20.01、TWb newdef 26・20.41 / oldtw 25・20.39。16 問: TWa 10・35.91 / 9・37.68 (beasleyC3・mc11 を落とし noswot・neos-960392 を解く)、TWb 11・35.82 / 10・37.90 (mc11 を解く)。不一致 0、"MIP: WARNING" 0。
- 40 問は 2 組とも +1、16 問は合わせて同数、誤りの予防なので既定にする (25f1605・e7a6437)。53d41e1 の防御は残す。

## 2026-10-22: 根のカットのループで下界が伸び切らない原因の調査

- 調査 (analysis/cutloop_hl_20261022.md、inv/cutloop-hl-20261022 04685bb): roll3000 は選択が原因。HiGHS のラウンド k の LP で 1 ラウンド回すと、HiGHS が次に入れたカットを候補にしても質の閾値 (最良の 0.5 倍) で落とす (k=3: 9/22 本で 11349、閾値なしで 22/22 本・11648 = HiGHS)。落ちるのは効き目 0.10〜0.13 の密なカット (単独 +193 など)、採るのは効き目 0.2〜0.35 の疎なカット (単独 +0〜2)。退化した LP で効き目が伸びを表さない。
- 分離: 同じ集約行からは CMIR は HiGHS と同じカット (143/143) だが、同じ点で HiGHS のカットの半分しか候補にない。1 ラウンドの分離は 0.084 秒で HiGHS の 5 倍。前処理ありではラウンドの上限 25 も効く (50 ラウンドで 12533、HiGHS 12619)。neos-911970 は ENOMOTO の頂点が退化した面に留まるのが原因、mzzv42z は LP が大きく時間の上限で 5〜8 ラウンドしか回らない。
- 試作 `ENOMOTO_MIP_CUTSEL_FEEDBACK=main` (前のラウンドの伸びが |目的値| の 1e-3 未満なら閾値を半分に、0.05 まで。裏のカットのループでは使わない): roll3000 の根 12268〜12323 → 12367〜12405、physiciansched6-2 (代入あり) 49091 → 49322。40 + 16 問の対を 2 組測る (inv/cf-a・cf-b-20261022、19f9a94)。

## 2026-10-22: 根のサブ MIP が HiGHS より弱い原因の調査

- 調査 (analysis/submip_hl_20261022.md、inv/submip-hl-20261022): ENOMOTO の根のサブ MIP を MPS に書き出し、HiGHS 1 スレッド・ENOMOTO 単独・サブ MIP と同じ設定 (診断 `ENOMOTO_MIP_AS_SUBMIP`) で解き比べた。原因は MIP の解き方ではなくサブ MIP の設定。physiciansched6-2 (e2) の RINS の近傍は HiGHS 5.2 秒・ENOMOTO 単独 21.8 秒で 49324、サブ MIP の設定では上限 2.0 秒で解なし。roll3000 も単独なら HiGHS と同じ 13562。
- 効いているのは (a) 時間上限 (残りの 7%・最大 6 秒)、(b) サブ MIP の根のカット (5 ラウンド・時間の 1 割 → 0 本)、(c) サブ MIP の中で RENS を回さない (HiGHS は入れ子の RENS が 0.08 秒で当てる)。
- 試作 `ENOMOTO_MIP_SUBMIP_HL2=1`: 暫定解が FJ だけのとき、根の RENS・RINS のサブ MIP に時間 残りの 0.25・最大 15 秒、根のカット 25 ラウンド (3 ラウンド停滞で止める)、サブ MIP の根でダイビング式 RENS。physiciansched6-2 既定 50826〜51029 → 49324 が 2/4、neos-960392 最適 2/2、mzzv42z 平均 -19542 → -20085。physiciansched6-2 (e2) には効かない (外側の根のカットが長い)。40 + 16 問の対を 2 組測る (inv/sh2-a・sh2-b-20261022、61b65d7)。

## 2026-10-22: 双対証明に整数列を残す・証明から CMIR・プールの上限を見ずに入れる (mink) を既定に

- ffbdfd3 (develop + tree-replay) で 40 + 16 問、newdef / mink (`ENOMOTO_MIP_PROOF_KEEP_INT=1 ENOMOTO_MIP_PROOF_CMIR=1 ENOMOTO_MIP_PROOF_CMIR_POOL=nocap`) を 4 組 (2 組で逆向きだったため 3・4 組目を足した)。
- 40 問 (解けた・SGM、newdef / mink): MKa 25・21.19 / 25・21.39、MKb 26・20.35 / 26・20.02、MKc 25・20.95 / 25・20.13、MKd 24・24.44 / 24・24.48。合計 100 / 100。
- 16 問: MKa 12・35.38 / 10・37.05、MKb 10・35.19 / 13・32.11、MKc 11・36.12 / 12・30.64、MKd 6・47.46 / 9・44.61。合計 39 / 44。neos-2978193-inde は mink で 2/4 解ける (46.2・42.0 秒、既定 0/4)。mink だけ解けた回が多いのは beasleyC3 (3 回)・mc11・uccase12・10teams・hypothyroid-k1・neos-911970。
- 不一致 0、"MIP: WARNING" 0。16 問で +5、40 問は同数、SGM は 8 つの比較のうち 5 つで良いので既定にする。戻すとき `ENOMOTO_MIP_NO_PROOF_KEEP_INT` / `ENOMOTO_MIP_NO_PROOF_CMIR` / `ENOMOTO_MIP_PROOF_CMIR_POOL=off` (上限を見て入れるのは `=cap`)。tree-replay の残りの試作 (BRANCH_REPLAY・LP_INT_BOUNDS・CUTPOOL_PROP・PROP_FIXPOINT など) は既定では使わない。

## 2026-10-22: 根のカット選択の閾値の自動調整 (CUTSEL_FEEDBACK=main) は不採用

- 19f9a94 (develop e11e2ec + cutloop-hl) で 40 + 16 問、newdef / cfb (`ENOMOTO_MIP_CUTSEL_FEEDBACK=main`) を順番を入れ替えて 2 組。
- 40 問 (解けた・SGM): CFa newdef 26・22.13 / cfb 26・21.75、CFb cfb 26・23.21 / newdef 26・21.78 (10teams 16.3 → 48.6 秒)。
- 16 問: CFa 8・41.67 / 10・42.11 (cfb で beasleyC3・mc11・neos-960392 を解き hypothyroid-k1 を落とす)、CFb 10・40.74 / 11・38.38 (hypothyroid-k1 を落とす)。mzzv42z の暫定解が 2 組とも悪い (-20470 → -18472、-19540 → -18824)。roll3000・physiciansched6-2 (既定の設定) の根の下界は伸びない。
- 不一致 0、"MIP: WARNING" 0。16 問の SGM が 2 組とも悪く、40 問の SGM も 1 組で大きく悪いので既定にしない。試作は inv/cutloop-hl-20261022 04685bb。

## 2026-10-22: 根のサブ MIP の設定 (SUBMIP_HL2) は保留

- 61b65d7 (develop 93bb16c + submip-hl) で 40 + 16 問、newdef / sh2 (`ENOMOTO_MIP_SUBMIP_HL2=1`) を順番を入れ替えて 2 組。
- 40 問 (解けた・SGM): SHa newdef 27・19.21 / sh2 26・18.48 (timtab1 を落とす)、SHb sh2 25・23.26 / newdef 25・22.08 (10teams を落とし noswot を解く)。
- 16 問: SHa 12・32.62 / 12・31.54、SHb 8・40.76 / 8・40.84。physiciansched6-2 は sh2 で 49524 (SHa)・51029 (SHb)、解けない。neos-960392 は SHb で -232 (newdef -237)。
- 不一致 0、"MIP: WARNING" 0。40 問で解けた数が合わせて 1 減り、SGM も 1 組で悪いので既定にしない。サブ MIP の時間・根のカット・入れ子の RENS の差は残っているので、試作 (inv/submip-hl-20261022) は保留。

## 2026-10-22: 根のカット選択に directed cutoff distance (DCD) を入れる試作

- 調査 (analysis/dircutoff_20261022.md、inv/dircutoff-20261022 53f58b6): SCIP と同じ DCD (d̂ = (x* − x)/‖x* − x‖、DCD = (a·x − b)/|a·d̂|)。スコア = 効き目 + w × max(DCD, 効き目) + 0.1 × 平行度 + 0.1 × 整数割合 (`ENOMOTO_MIP_CUTSEL_DCD=w`)。生の DCD はスコアをほぼ独占する (roll3000 で DCD/効き目の中央値 1.7 万倍)。
- roll3000 の 1 ラウンド (HiGHS のラウンド 3 の LP): 既定 11349 → DCD 11646 (HiGHS 11648)。根のループ全体 (暫定解を与えて 25 ラウンド): 11827 → 12434 (HiGHS 12360)。
- 60 秒 (13 問 × 2): neos-911970・beasleyC3・10teams が速くなる一方、mik-250 5〜6 → 13〜15 秒、mc11 解けなくなる。roll3000 は根の最初のループに暫定解がなく効かない。調査側は既定の候補ではないとするが、決まりに従い 40 + 16 問の対を 2 組測る (inv/dcd-a・dcd-b-20261022)。

## 2026-10-23: 根のカット選択に directed cutoff distance (CUTSEL_DCD=1) は不採用

- 53f58b6 (develop fe6b9bf + dircutoff) で 40 + 16 問、newdef / dcd (`ENOMOTO_MIP_CUTSEL_DCD=1`) を順番を入れ替えて 2 組。
- 40 問 (解けた・SGM): DCa newdef 27・18.06 / dcd 26・18.72、DCb dcd 24・20.97 / newdef 25・20.39。
- 16 問: DCa 11・31.56 / 11・31.61、DCb 9・36.50 / 11・33.83。
- dcd で速くなる: neos-911970 (26 → 13 秒、16 問 49 → 22 秒)、10teams (18 → 4 秒、DCb は newdef が時間切れ)、neos-2978193-inde を 1 回解く。遅くなる: mik-250 (5 → 10〜20 秒)、neos-960392・mc11・noswot・timtab1 などを落とす。roll3000 は変わらない (根の最初のループに暫定解がない)。
- 不一致 0、"MIP: WARNING" 0。2 組とも 40 問で 1 問減り SGM も悪いので既定にしない。DCD の重みの尺度と、暫定解がない間の扱い (analysis/dircutoff_20261022.md の次の手) は未着手。

## 2026-10-23: 根の分離が HiGHS の 5 倍重い原因の調査、結果を変えない高速化を既定に

- 調査 (analysis/sepspeed_20261023.md、inv/sepspeed-20261023 e86dec6、診断 `ENOMOTO_MIP_DEBUG_SEPPROF`): 1 ラウンドの分離 (1 スレッド、ms) は roll3000 97 (経路集約 63・tableau 26。HiGHS 26〜33)、mzzv42z 447 (tableau 321・zerohalf 71。重いのはむしろ LP 430〜990 対 HiGHS 90〜210)、30n20b8 262 (密な tableau 行、HiGHS 80)、neos-911970 59 (面の LP 22・面の頂点の分離 19、HiGHS 6〜8)、physiciansched6-2 3.3 秒のうち面の LP 2.28 秒。
- 重い理由: generate_cuts が 9 割の呼び出しでカットを作らないのに 1 回が重い (roll3000 で 5444 回/ラウンド・77 ms)。substitute の HashMap、mir_efficacy の δ ごとの Vec、CMIR の δ 最大 32 個を全項で評価 (HiGHS は連続項をまとめる)、snf_relaxation の HashSet。
- 結果を変えない高速化 (密な配列、Vec をなくす。浮動小数の計算順も同じ、テスト 313 件) を既定に (beba3b8 のマージ): 分離は roll3000 97 → 60、mzzv42z 447 → 322〜355、30n20b8 262 → 180、neos-911970 59 → 43 ms。
- 試作: `ENOMOTO_MIP_FACE_ADAPT` (面の LP に直前のカット LP の 2 倍の時間上限、解けなければそのループで面の分離をやめる。physiciansched6-2 の 1 ラウンド 3.1 → 1.2 秒、10teams の根のループ 6.3 → 1.2 秒)、`ENOMOTO_MIP_SEP_FAST` (CMIR の評価を HiGHS 形、カットは同じ)。`ENOMOTO_MIP_CMIR_DELTAS_HIGHS` は mc11 の根が下がるので不採用。SEP_FAST + FACE_ADAPT (sq) を 40 + 16 問の対で 2 組測る (inv/sq-a・sq-b-20261023)。

## 2026-10-23: FJ の違反の少ない点からのサブ MIP 修復 (FJ_REPAIR) の調査

- 調査 (analysis/fjrepair_20261023.md、inv/fjrepair-20261023): 55 問で FJ が解を見つけるのは 43 問 (0.1〜5 秒)、解なしの 12 問のうち 10 問は別の手段で 0〜6.4 秒に暫定解。「FJ が違反の少ない点で終わり暫定解が遅い」のは 30n20b8 (違反 1 行) と neos-1456979 (違反 2 行) の 2 問だけ。
- 試作 `ENOMOTO_MIP_FJ_REPAIR=1`: FJ の最良の点の違反行が 20 本以下なら、違反行の整数列 + 1 段の行の整数列 (2000 列まで) を自由にしたサブ MIP を元の目的関数で別スレッドで解く (カット 25 ラウンド、残り時間の 0.25・最大 15 秒・2000 ノード)。実行不能なら違反最小化、残れば段を増やして最大 4 回。診断 `ENOMOTO_MIP_FJ_STATS=1`。
- neos-1456979 は最初の暫定解が 3.7〜3.8 秒・364 (既定は 51.6 秒まで解なし)、最終 224・210。30n20b8 は近傍を 8020 列まで広げても解なし。ほかの 10 問は働かない。40 + 16 問の対を 2 組測る (inv/fr-a・fr-b-20261023、20a79c3)。

## 2026-10-23: 分離の試作 (SEP_FAST + FACE_ADAPT) は保留

- beba3b8 (develop 1540290 + sepspeed、結果を変えない高速化は既定) で 40 + 16 問、newdef / sq (`ENOMOTO_MIP_SEP_FAST=1 ENOMOTO_MIP_FACE_ADAPT=1`) を順番を入れ替えて 2 組。
- 40 問 (解けた・SGM): SQa newdef 26・20.72 / sq 26・20.99、SQb sq 25・19.76 / newdef 26・19.94 (sq で noswot を落とす)。
- 16 問: SQa 11・33.88 / 10・33.76 (sq で neos-960392 を落とす)、SQb 12・31.08 / 11・34.46 (sq で neos-960392 を解く)。
- sq で速い: 10teams (27 → 5 秒)、drayage、h80x6320d、rout。遅い: noswot、qiu、mc11 (SQa)。
- 不一致 0、"MIP: WARNING" 0。40 問で解けた数が合わせて 1 減るので既定にしない (保留)。試作は develop に入っている (環境変数で有効)。

## 2026-10-23: directed cutoff distance の修正版 (CUTSEL_DCD=1 + DCD_T=1) も不採用

- 前回の計測 (DCa・DCb) の版はサブ MIP の中の根のループでも DCD を使う不具合があった。直した版 (dircutoff 0815ea4、サブ MIP では使わない、t = DCD/‖x*−x‖ を効き目の尺度で足す `ENOMOTO_MIP_CUTSEL_DCD_T`) を 15f5b06 (develop 1dce787 + dircutoff) で 40 + 16 問、newdef / dct を 2 組。
- 40 問 (解けた・SGM): DTa newdef 26・19.68 / dct 26・19.77、DTb dct 26・19.77 / newdef 26・19.85。
- 16 問: DTa 11・32.83 / 11・32.06 (dct で mc11 を解き neos-960392 を落とす)、DTb dct 10・33.10 / newdef 12・31.32 (dct で mc11・neos-960392 を落とす)。
- dct で速い: neos-911970 (DTb 29 → 20 秒)、10teams (17.5 → 7.8 秒)。遅い: mik-250 (5〜8 → 13 秒)。roll3000 は解けない (暫定解は 12890 = 最適値まで届く)。
- 不一致 0、"MIP: WARNING" 0。16 問で合わせて 2 減るので既定にしない。

## 2026-10-23: FJ の違反の少ない点からのサブ MIP 修復 (FJ_REPAIR) は不採用

- 20a79c3 (develop 1dce787 + fjrepair) で 40 + 16 問、newdef / fjr (`ENOMOTO_MIP_FJ_REPAIR=1`) を順番を入れ替えて 2 組。
- 40 問 (解けた・SGM): FRa newdef 26・20.15 / fjr 26・18.59、FRb fjr 25・20.47 / newdef 26・19.88 (fjr で 10teams を落とす)。
- 16 問: FRa 11・33.66 / 10・32.24、FRb 11・34.36 / 12・31.41 (fjr で beasleyC3 を 2 組とも落とす)。
- neos-1456979: fjr は 4.3〜4.4 秒に最初の暫定解 364 (既定 39〜41 秒) だが、最終は 364・198 で既定 (178・198) より良くならない。30n20b8 は FRa で fjr 653 / newdef 502。
- 不一致 0、"MIP: WARNING" 0。解けた数が合わせて 40 問で 1、16 問で 2 減るので既定にしない。早い暫定解がその後の改善につながらない理由は調べていない。木の中の FJ (`ENOMOTO_MIP_TREE_FJ`) も効果なし (analysis/fjrepair_20261023.md)。

## 改名一覧 (整理時)

本メモ中は旧名で書かれている。

| 旧名 | 新名 | 場所 |
|---|---|---|
| モジュール `simplex::extended_dual` (`extended_dual.rs`)、`params::extended_dual` | `simplex::slope_intercept_dual` (`slope_intercept_dual.rs`)、`params::slope_intercept_dual` | simplex |
| `solve_lp_dual_extended` | `solve_slope_intercept_dual` | slope_intercept_dual.rs |
| `LARGE` | `MIMALLOC_SIZE_LIMIT` | params::alloc (lib.rs) |
| `EPS` (propagate / smallcoeff) | `PROPAGATE_EPS` / `SMALLCOEFF_EPS` | params::presolve |
| 関数内 `REL_TOL` (4 箇所) | `LEX_REL_TOL` | params::extended_dual |
| `PARALLELISM` (kkt.rs) | `KKT_PARALLELISM` | params::interior_point |
| `orig_of_free` / `n_free` / `x_free` / `shift_of_free` | `orig_of_kept` / `n_kept` / `x_kept` / `shift_of_kept` | simplex.rs |
| `refl_sign` | `reflect_sign` | simplex.rs |
| `solve_lp_dual_classified` | `solve_lp_dual_full_status` | simplex.rs |
| `Tableau::n_orig()` | `Tableau::n_structural()` | simplex.rs / extended_dual.rs |
| `update_verify` | `pivot_values_agree` | simplex.rs / extended_dual.rs |
| `sl_*` / `sl_in` | `shortlist_*` / `in_shortlist` | extended_dual.rs |
| `_iter` | `iter_idx` | extended_dual.rs |
| `gi_candidates` | `greatest_improvement_cands` | extended_dual.rs |
| `fd_cb` / `fd_y` | `fresh_d_cb` / `fresh_d_y` | extended_dual.rs |
| `cm_off` / `cm_pos` / `price_cm` / `pcm` | `col_entry_start` / `price_pos_of_col_entry` / `col_entry_of_price` / `entry_of_price` | extended_dual.rs |
| `drift_r0` | `drift_resid_after_refactor` | extended_dual.rs |
| `n_zero_nb` | `n_zero_nonbasic` | extended_dual.rs |
| `MarkowitzState::colval` / `prof_limit` | `col_value_cache` / `prof_search_limit_hits` | lu.rs |
| `ineqsingleton::run` | `ineqsingleton::resolve_inequality_singletons` | presolve |
| `dualpropagate::run` | `dualpropagate::propagate_dual_bounds` | presolve |
| `dualfix::fix_dominated_variables` | `dualfix::fix_by_lock_count` | presolve |
| `propagate::propagate_nog` | `propagate::propagate_without_g_rebuild` | presolve |
| `true_inf` / `true_sup` | `min_activity` / `max_activity` | propagate.rs |
| `no_candidate` | `inputs_pass_through_unchanged` | doubleton.rs |
| `skip_a` / `skip_g` | `weak_pivot_in_a` / `weak_pivot_in_g` | freevar.rs |
| `parallelcols::Substitution::{lb, ub}` | `var_lb` / `var_ub` | parallelcols.rs |
| `sparsify::Src` | `RowSource` | sparsify.rs |
| `sparse::Csr` (faer の型別名) | `FaerCsr` | crate 全体 |
| 自由関数 `mat_vec` / `mat_vec_into` / `mat_t_vec` / `mat_t_vec_into` (faer Csr 用) | `csr_mat_vec` / `csr_mat_vec_into` / `csr_mat_t_vec` / `csr_mat_t_vec_into` | sparse.rs / interior_point |
| `Compressed::group` | `outer_slice` | sparse.rs |
| interior_point の `dsa` / `dza` / `pk` / `dk` など | `ds_aff` / `dz_aff` / `primal_res_inf` / `dual_res_inf` など | interior_point.rs |

## 2026-10-23: FJ が残す違反行の正体と Local-MIP・連鎖の手の試作 (heur-ls) の調査

- 調査 (analysis/heur_ls_20261023.md、inv/heur-ls-20261023 2f11d39): 30n20b8 で FJ が最後に残す違反行は時刻の定義の等式 (Σ t·y_t − s = 0) で、前処理で y が 0 に固定されても s の下限が締まらず、1 列の手では直せない。最も近い実行可能解まで 28 列を同時に動かす必要がある。
- 試作 (既定は変えない): `ENOMOTO_MIP_LOCALMIP=1` (FJ と並べて別スレッドで Local-MIP 風の局所探索)、`ENOMOTO_MIP_LOCALMIP_CHAIN=1` (違反行を直す手が破る行を次々に直す連鎖の手)、`ENOMOTO_MIP_FJ_CHAIN`・`ENOMOTO_MIP_FJ_SP_BOUNDS`・`ENOMOTO_MIP_LOCALMIP_PAIR`、診断 `ENOMOTO_MIP_FJ_DUMP`。
- lmc (LOCALMIP + CHAIN) の 4 スレッド・60 秒・2 回: 30n20b8 の最初の暫定解 0.74〜0.82 秒、最終 302 (最適)。neos-1456979 は 1.5〜1.7 秒で暫定解。physiciansched6-2 は 50425、mzzv42z も良くなる。roll3000 は変わらず、timtab1 は最適性の証明を失う。FJ_CHAIN と FJ_SP_BOUNDS は候補にしない。
- lmc を 40 + 16 問で計測する (inv/lmc-a-20261023・inv/lmc-b-20261023)。

## 2026-10-23: サブ MIP のヒューリスティクス 5 つの試作 (heur-sub) の調査

- 調査 (analysis/heur_sub_20261023.md、inv/heur-sub-20261023 d383599)。どれも既定は変えない: `ENOMOTO_MIP_FARKAS_DIVE` (Farkas ダイビング)、`ENOMOTO_MIP_ZEROOBJ` (目的を 0 にしたサブ MIP)、`ENOMOTO_MIP_ACS` (Alternating Criteria Search、FJ の違反最少の点から)、`ENOMOTO_MIP_LB2` (中心を移す繰り返しの Local Branching)、`ENOMOTO_MIP_PROX2` (中心を移す Proximity Search)。
- 30n20b8: ACS で最初の暫定解が 26 秒前後 (既定は 44〜55 秒の木から) になるが、最終は 553 で既定 (453〜504) より悪い (根で 7 秒使い、木のノードが 1/4 ほど)。Farkas・zero-objective は解を出さない。neos-1456979 はどれも早まらない。
- LB2 + PROX2 (根は外側の始まりから 10 秒・木は 15 秒たってから・経過時間の 0.1 まで): physiciansched6-2 は 6 回すべて 49625 (既定 51029)、mzzv42z は -20450・-20500 (既定 -20260・-18682)。supportcase26・roll3000 は揺れの範囲。軽い問題 (misc07・10teams・mik-250-20-75-4・qnet1) は既定と同じ時間。
- lbp (`ENOMOTO_MIP_LB2=1 ENOMOTO_MIP_PROX2=1`) を 40 + 16 問で計測する (inv/lbp-a-20261023・inv/lbp-b-20261023、5ce82be)。Farkas・zero-objective は候補にしない。ACS は木の扱いを見直してから。

## 2026-10-23: Local-MIP + 連鎖の手 (lmc) は既定にしない (保留)

- 2f11d39 (develop 330ca50 + heur-ls) で 40 + 16 問、newdef / lmc (`ENOMOTO_MIP_LOCALMIP=1 ENOMOTO_MIP_LOCALMIP_CHAIN=1`) を順番を入れ替えて 2 組。

| 組 | 集合 | newdef 解けた・SGM | lmc 解けた・SGM |
|---|---|---|---|
| LMa (newdef → lmc) | 40 問 | 25・20.38 | 26・20.53 |
| LMa | 16 問 | 11・32.18 | 12・35.52 |
| LMb (lmc → newdef) | 40 問 | 26・18.90 | 26・19.64 |
| LMb | 16 問 | 11・32.53 | 11・31.07 |

- 不一致 0、"MIP: WARNING" 0。解けた数は合わせて 40 問で 1、16 問で 1 増える (lmc だけ解けた: noswot・beasleyC3・roll3000 (LMa)、nursesched-sprint02 (LMb)。newdef だけ解けた: neos-960392 (2 組とも))。
- 30n20b8 は lmc で 2 組とも最初の暫定解 3.9〜4.6 秒・最終 302 (newdef は暫定解なし / 653)。neos-1456979 も 2.2〜2.5 秒で暫定解、最終 189・223 (newdef 222・228)。physiciansched6-2 は 50425 (newdef 51029・49624)、mzzv42z と timtab1 の最終は newdef より少し悪い。
- SGM が 4 つの比べのうち 3 つで悪い (最大 +10%) ので既定にしない。別スレッドが木から CPU を取る分と考えられ、スレッド数・時間の制限 (Local-MIP の時間を短くする、暫定解が出たら止める) を足して測り直す候補。

## 2026-10-23: 繰り返しの Local Branching + 中心を移す Proximity Search (lbp) は不採用

- 5ce82be (develop e290e4c + heur-sub) で 40 + 16 問、newdef / lbp (`ENOMOTO_MIP_LB2=1 ENOMOTO_MIP_PROX2=1`) を順番を入れ替えて 2 組。

| 組 | 集合 | newdef 解けた・SGM | lbp 解けた・SGM |
|---|---|---|---|
| LBa (newdef → lbp) | 40 問 | 26・20.02 | 24・22.54 |
| LBa | 16 問 | 11・31.84 | 9・39.14 |
| LBb (lbp → newdef) | 40 問 | 26・19.97 | 24・21.27 |
| LBb | 16 問 | 10・37.04 | 10・38.22 |

- 不一致 0、"MIP: WARNING" 0。解けた数が合わせて 40 問で 4、16 問で 2 減り、SGM も 4 つとも悪い。lbp で解けなくなった: noswot・eil33-2・neos-2978193-inde (2 組とも)、beasleyC3 (LBa)。lbp だけ解けた: neos-960392 (LBb)。
- physiciansched6-2 は 50124・49625 (newdef 50826・51029)、30n20b8 は 402・553 (newdef 653・653) と良くなるが、根・木のサブ MIP が 30〜60 秒で解ける問題の時間を食う。

## 2026-10-27: Windows では全部 mimalloc に割り当てる (MIP の木のスレッドがヒープの錠で並んでいた) (採用)

手元 (Windows 11、Ryzen 7 5700U、物理 8 / 論理 16) で app1-1 は 4・8 スレッドなら解けるが 16 スレッドでは 2 回とも時間切れだった。
- 16 スレッドで木のスレッドの CPU 使用率の合計は 1.3 コア (各 4〜13%)。潜りのノードの LP は 1 反復 15〜28 ms (4 スレッドは 0.55 ms)。
  待ち行列の錠・待ち (`ENOMOTO_PROF_TREE_PAR` の lock・sleep)・rayon のグローバルプール (`RAYON_NUM_THREADS=1` でも同じ) は原因でなかった。
- 原因は `SplitAlloc` (lib.rs): 4KB 以上のブロックをシステムアロケータ (Windows ではプロセスの既定のヒープ) に回していて、
  ノードの LP の作業配列 (3000 行で 25KB) の確保・解放ごとに全スレッドがヒープの錠に並んでいた。4KB で分けたのは Linux (glibc) での計測による。
- `params::alloc::MIMALLOC_SIZE_LIMIT` を Windows だけ `usize::MAX` にした (Linux は 4KB のまま)。app1-1 (16 スレッド) は CPU 14.1 コア・1 反復 2 ms、
  40.7 秒で最適。Netlib 93 問 (Windows) は合計 6.46 -> 6.11 秒・シフト付き幾何平均 0.0194 -> 0.0182 秒で、悪くなる問題なし。
- Mittelmann MIP 186 問 (16 スレッド・60 秒、HiGHS は parallel=on の 10/26 の結果): 解けた数 38 -> 39、SGM 47.69 -> 47.27 秒、不一致 0
  (HiGHS 36・47.88 秒)。新しく解けたのは app1-1・beasleyC3、落としたのは mc11 (どちらも 60 秒の際で揺れる問題)。nu25-pr12 の 8.7 -> 18.0 秒は
  3 回の解き直しで 8.2〜9.0 秒の揺れ。結果は `benchmarks/mittmip_16t_60s_20261027_mimalloc_highspar.*`。cargo test 316 件通過。

## 2026-10-27: 根の被約費用の早めの記録と早めの再スタート (採用)、ほか再スタート・スレッド配分の試作 (既定では使わない)

HiGHS は根で暫定解が良くなるたびに被約費用で固定して再スタートを重ねる (exp-1-500-5-5 で 41.6% -> 16.4% -> … と 1 秒以下の間隔、
h80x6320d で 82.7% -> 10.9% -> …、負けている 21 問中 14 問で再スタート)。ENOMOTO は最適値を最初から与えても再スタートが遅く
(h80x6320d は 22.6 秒で 1 回目)、1 周が重かった。
- 原因 1: 根の被約費用 (`store_root_redcost`) を根のヒューリスティクスと背景のカットの後にしか記録しないので、根の途中で見つかった
  解 (FJ・Local-MIP・ヒューリスティクス) で固定が進まず、再スタートの判定も根の最後に 1 回だけだった。
- 採用: 根のカットの後 (根のヒューリスティクスの前) と背景のカットで LP を置き換えた後にも記録して固定する (`ENOMOTO_MIP_NO_EARLY_REDCOST`
  で止める)。根のヒューリスティクスで暫定解が良くなり、新たな固定が根の始めに自由だった整数列の 2.5% 以上なら、残りの根の
  ヒューリスティクスを飛ばして再スタートする (`ENOMOTO_MIP_NO_EARLY_RESTART` で止める、`ENOMOTO_T_MIP_EARLY_RESTART_FRAC`)。
- 計測 (Mittelmann MIP 186 問のうち HiGHS (parallel=on) が 60 秒で解き ENOMOTO が解けない・1 割以上遅い 20 問 + mc11、
  手元 Ryzen 7 5700U、16 スレッド・60 秒・2 回): 解けた回数 35 -> 37、SGM 21.99 -> 20.89 秒。p200x1188c 6.5 -> 3.4 秒、
  h80x6320d 52 -> 43 秒、exp-1-500-5-5 15.4 -> 12.6 秒、physiciansched6-2 0/2 -> 1/2、mc11 1/2 -> 2/2。swath1 23.5 -> 31.1 秒は悪化。
  結果は `benchmarks/loss21_{reheur,earlyrc}_20261027.jsonl`。
- 試作 (既定では使わない):
  - `ENOMOTO_MIP_LIGHT_RESTART_ROOT`: 再スタート後の根で重いヒューリスティクス (サブ MIP・ダイビング・局所探索・解探索のスレッド) を飛ばす
    (安い丸めは残す)。neos-860300 34〜38 -> 24〜27 秒など 5 問で速いが、drayage-100-23・neos-911970・swath1 で遅く、全体では負け。
  - `ENOMOTO_MIP_TREE_RESTART`: 木の中で暫定解が良くなり固定が 5% 以上・主のノード 2000 以下なら従を止めて再スタート。mc11 の
    ログつきの 1 回は 42 秒で解けたが、neos-860300・neos-3083819-nubu で木を捨てる損が大きく全体では負け。
  - `ENOMOTO_MIP_FJ_RESTART_BOUNDS`: 再スタート後、FJ・Local-MIP の問題 (最初の求解の問題で作り直さない) の列の境界を今の大域的な
    境界と重ねて狭める (exp-1-500-5-5 で自由な列 990 -> 914 -> … -> 778)。単独ではほぼ効かない。
  - `ENOMOTO_MIP_BG_CUTS_REHEUR=rensgap`: 背景のカットが差を 3 割以上詰めたときだけ強い LP で RENS をもう一度。効果は小さい。
  - `ENOMOTO_MIP_THREAD_BUDGET`: 同時に動く計算のスレッドの合計を T 以下に配る (根の LP の同時実行と根の分離は FJ の分を引く、
    同時のサブ MIP は max(1, (T - 1) / 4)、解探索のスレッドは T >= 4 のときだけ、背景のカットは残り、木は解探索のスレッドが
    生きている間 1 本減らす)。T = 1・2・4・16 で正しく終わることを確かめた。
  - `ENOMOTO_MIP_TREE_PHYS_CAP`: ノードを処理する木のスレッドを物理コア数 (`num_cpus::get_physical()`、`ENOMOTO_T_MIP_PHYS_CORES`)
    までにし、残りをヒューリスティクス役にする。
- 手元の計測で分かったこと: 根の段階で忙しいスレッドは 1〜5 本 (mc11・h80x6320d、16 スレッド) で、詰め込みより直列が問題。
  再スタートの固定率の条件を 5% にするだけ (`ENOMOTO_T_MIP_RESTART_FIRST_FAC=0.05`・`ENOMOTO_T_MIP_RESTART_FAC=0.05`) は 21.99 -> 22.99 秒で効かない。

## 2026-10-28: 再スタートで持ち込むカットの扱いの修正と、前処理の代入を通してカットを写すことを既定にする (採用)

再スタートで持ち込むカットが、新しい求解で効かずに捨てられていた。
- 原因 1: 前の求解が readd (問題の行にせず、根の LP の前にカットの行として戻す) と決めても、新しい求解は HiGHS 流のカット管理を
  まだ判定していないので、カットはプールに入るだけだった。exp-1-500-5-5 では再スタートのたびに根の LP が 6.58e4 -> 2.87e4 に戻り、
  毎周作り直していた。
- 原因 2: 再スタートの前処理で消された列 (固定・代入・平行列の併合) を含むカットは写すときに捨てていた。p200x1188c は前処理が
  列を別の列で置き換える (代入 47 手) ので、持ち込んだ 61〜74 本が全部捨てられ、根の LP が 13388 -> 5679 に戻っていた。
- 採用 (`ENOMOTO_MIP_NO_RESTART_CUTS_FIX` で止める): (1) readd の印を新しい求解に渡してカットの行として戻す、(2) プールの経路の
  カットは大域的に固定された列を代入してから持ち込む。
- 採用 (`ENOMOTO_MIP_NO_RESTART_CUTS_SUBST` で止める): 前処理で消された列を含むカットも、後処理の手順 (代入・平行列の併合) を
  ログの順に代入して写す (`map_restart_cut_subst`)。p200x1188c は 61/61 本を写し (以前 0)、前処理後は 1388 -> 266 行のまま。
  写したカットは前処理後の解について元のカットと余裕が一致する (再スタート前の暫定解で差 6.7e-16 以下、破れ 0)。
- 試作 (既定では使わない): `ENOMOTO_MIP_RESTART_CUTS_ROWS` (以前の `ENOMOTO_MIP_RESTART_CUTS_FIX` の修正 3) は、新たな固定が
  自由だった整数列の `ENOMOTO_T_MIP_RESTART_CUTS_ROWS_FRAC` (0.3) 以上なら readd でも問題の行として持ち込む。前処理が行の列を
  消せず p200x1188c で 947 行・非零 10 倍になり、手元 16 スレッドで 3.4 -> 4.8 秒の回がある。代入で写せば要らない。
  `ENOMOTO_MIP_RESTART_HCM_KEEP` (再スタート後も HiGHS 流のカット管理を使う) は p200x1188c で遅くなり不採用。
- 計測 (手元 Ryzen 7 5700U、16 スレッド・60 秒): 負けている 21 問 (各 2 回) で SGM 20.50 / 21.29 -> 20.30 / 19.67 秒、
  p200x1188c (交互に 3 回) 3.00 -> 2.46 秒、exp-1-500-5-5 10.38 -> 4.28 秒、MIPLIB 40 問 (交互に各 2 回) 解けた数 27 / 26 -> 26 / 27・
  SGM 18.05 / 19.19 -> 18.52 / 18.20 秒、目的値の不一致 0。4 スレッド (Linux) でも MIPLIB 40 問 SGM 21.88 / 21.01 -> 21.00 / 20.54 秒。
  変わるのは根の再スタートで readd・プールの経路を通る問題だけ (21 問では exp-1-500-5-5 と p200x1188c)。
  記録は `analysis/restart_cuts_fix_20261028.md`、結果は `benchmarks/{loss21_cutsfix_subst,p200_exp1_16t,miplib40_16t_cutsfix_subst}_20261028.jsonl`。

## 2026-10-28: 早めのプロービングとかけ直し・根のサブ MIP の成果連動の打ち切りを既定にする (採用)

inv/smallprob-overhead-20261028 の調査 (`analysis/smallprob_overhead_20261028.md`、4 スレッドの機械) の候補を、手元で確かめて既定にした。
- 早めのプロービングとかけ直し (`ENOMOTO_MIP_NO_PROBE_EARLY_REPRESOLVE` で止める): LP による固定の前に行の多い 0-1 列 64 本だけ
  プロービングし、新たな固定が自由な列の 1 割以上ならその境界で前処理をかけ直す。neos8 はプロービングの最初で 0-1 列の大半が固定されるのに
  かけ直さず 46070 行のまま根を解いていた (かけ直すと 6774 行)。
- 根のサブ MIP の成果連動の打ち切り (`ENOMOTO_MIP_NO_SUBMIP_OUTCOME_STOP` で止める): 外側の暫定解より良い解を見つけた後、改善のないまま
  そこまでと同じノード数 (最小 50) が過ぎたら止める。並列のサブ MIP には外側の刈り込みの上限を渡し続け、終わった順に受け取る。
- 計測 (手元 16 スレッド・60 秒、既定と交互に各 2 回): 負けている 21 問 SGM 19.92 / 20.00 -> 19.36 / 19.70 秒 (解けた数 19 / 19 -> 18 / 17)、
  MIPLIB 40 問 18.67 / 19.16 -> 18.75 / 17.78 秒 (25 / 26 -> 26 / 27)、不一致 0。neos8 16.2 -> 6.6 秒、drayage-100-23 5.9 -> 3.0 秒、
  neos17 17.8 -> 11.6 秒、binkar10_1 14.9 -> 9.5 秒。physiciansched6-2 (17 秒 -> 時間切れ 2 回) は根の並列の RENS が当たるかの分かれ目で、
  2 つの試作が直接変える所ではない (`analysis/eprostop_16t_20261028.md`)。
- 試作 `ENOMOTO_MIP_RESTART_CUTS_FIXED` (再スタートで後処理が値を変えない固定列を含むカットを残す) は、既定の代入で写す方がその範囲を
  全部含むので消した。

## 2026-10-28: 再スタートの後の根のヒューリスティクスの扱いを直す (採用)

再スタートの後の根では、前の求解の根で解を見つけなかったヒューリスティクスを飛ばす。既定ではそのため再スタートの後はほぼ RINS だけが走っていた。
- 並列のサブ MIP の解を受け入れたら「解なし」の印を外す (`ENOMOTO_MIP_NO_PAR_HEUR_FOUND` で止める)。並列モードのサブ MIP は出しただけで
  `heur!` に「解なし」と返り、見つけていても飛ばす印が付いていた (p200x1188c の RENS・LP face は 0.01 秒で最適値を見つけていた)。
- 再スタートの後でも軽いもの (trivial・simple rounding・ZI round・randomized rounding・shift-and-propagate) は飛ばさない
  (`ENOMOTO_MIP_NO_RESTART_LIGHT_HEURS` で止める)。
- 計測 (手元 16 スレッド・60 秒、交互に各 2 回): 負けている 21 問 SGM 22.05 / 21.38 -> 21.90 / 21.48 秒、MIPLIB 40 問 19.84 / 18.39 ->
  18.64 / 18.12 秒、不一致 0。h80x6320d 43〜59 -> 27〜30 秒 (5 回中 4 回)、neos-860300 40〜44 -> 31〜36 秒。drayage-100-23 3.1 -> 5.1 秒、
  hypothyroid-k1 23.5 -> 26.6 秒は少し遅い (`analysis/heurfix_20261028.md`)。
- 診断 `ENOMOTO_MIP_DEBUG_SUBMIP_COMPONENTS` (サブ MIP の連結成分) を足した。21 問のサブ MIP 300 本のうち分かれるのは 56 本で、多くは
  大きい 1 つ + 小さいもの (`analysis/submip_components_20261028.md`)。

## 2026-10-28: カットプールの伝播とノードの伝播の不動点を既定にする (採用)

試作だったカットプールの伝播 (HiGHS の `CutpoolPropagation`) を、HiGHS と同じ差分評価に作り直して既定にした。
- 遅くなっていた原因は伝播の手間 (毎ノードでプールを全走査。1 スレッド 60 秒で timtab1 23 秒、neos-860300 は締めた境界 0 で 6 秒)。
  カットの最小活動量を境界の変更の差分で持ち、変わった列を含み余裕が capacity 未満のカットだけを見直すようにした
  (`propagate_cut_pool_incr`。timtab1 23 -> 3.5 秒、neos-860300 6 -> 0.18 秒)。以前の版は `ENOMOTO_MIP_CUTPOOL_PROP_FULL`。
- 1000 回呼んで「締めた境界 + 刈ったノード × 10」が呼び出しの 1% 未満なら、その求解では止める (pk1 は 1 本も締めずに時間の 7 割)。
- 既定にしたもの: カットプールの伝播 (`ENOMOTO_MIP_NO_CUTPOOL_PROP` で止める)、ノードの伝播を不動点まで回し直す
  (`ENOMOTO_MIP_NO_PROP_FIXPOINT` で止める)。
- 計測 (このコンテナ 4 スレッド・60 秒、以前の既定と交互に各 2 回): MIPLIB 40 問 SGM 20.45 / 20.57 -> 18.90 / 19.61 秒
  (解けた数 25 / 26 -> 26 / 26)、負けている 21 問 18.63 / 15.78 -> 17.18 / 15.97 秒 (18 / 19 -> 20 / 19)、不一致 0。
  noswot・mik-250・mas76・rout が速く、eil33-2・neos8 が少し遅い。`cargo test --release --lib` 316 件、fuzz 3 種 各 1500 問 不一致 0。
  記録は `analysis/cutpool_prop_20261028.md`、結果は `benchmarks/cutpool_prop_{3cfg,default}_20261028.jsonl`。

## 2026-10-28: 多品種フロー (MCF) の cut-set カットの試作 (既定では使わない)

SCIP の `sepa_mcf.c` (Achterberg & Raack 2010) を `src/mip/mcf.rs` に移植した。元の行から流量保存の行 (係数の絶対値がそろう行) を品種に
まとめ、容量の行を弧に、品種どうしで弧を共有する行を節点にまとめて網を作り (検出は根で 1 回、数 ms)、節点の集合 S (1 節点ずつと、
弧の余裕・双対値で縮めた 5 つの塊の部分集合) について S の流量保存の行と T -> S の弧の容量の行を足した行を CMIR (`cuts::generate_cuts`) に
通す。`ENOMOTO_MIP_SEPA_MCF=1` (根)、`nodes` (ノードでも)、`auto` (固定費用ネットワーク型でない問題でだけ)。
- 検出: PROBLEMS 40 問 + ネットワーク設計型 31 問の 71 問中 27 問で網が見つかり、23 問でカットの候補が出る (PROBLEMS では 7 問・4 問)。
- 正しさ: `cargo test --release --lib` 317 件、新しい `scripts/mip_fuzz_mcf.py` (多品種ネットワーク設計) で 1 / nodes / auto 計 700 件と
  `scripts/mip_fuzz_fixed_charge.py` 500 件で HiGHS と不一致 0。
- 計測 (手元 4 コア、1 スレッド x 4 並列・120 秒、既定と交互に各 2 回): 品種の多い網・VUB 型でない網で根の下界が上がる
  (ta2-UUE は 4 回とも時間切れ -> 70〜77 秒で解ける、neos-4387871-tavua 最後のギャップ 38% -> 28%、fiber・beavma は根のギャップの
  60%・100% を閉じる)。固定費用ネットワーク型 (mc11・n3700 系・h80x6320d など) では経路集約・flow cover とほぼ同じカットで揺れの範囲
  (h80x6320d は再スタートの経路が変わり 52 -> 110 秒)。網のある 24 問で解けた回 11 -> 12 (全部) / 13 (`auto`)、SGM 74.66 -> 75.34 / 73.03 秒。
- 保留: `auto` を既定にするには網のある問題をもっと集めて確かめる。記録は `analysis/mcf_cuts_20261028.md`、結果は
  `analysis/mcf_cuts_20261028/`。

## 2026-10-28: orbital fixing の試作 (`ENOMOTO_MIP_SYM_OF`、既定では使わない)

オービトープにならない対称性を、lex-leader の行の代わりに探索中の orbital fixing (HiGHS の `StabilizerOrbits::orbitalFixing`) で扱う。
分枝で 1 にした 0-1 列・分枝した一般整数列を動かす生成元を除いた生成元の軌道で、固定された列があれば軌道の 0-1 列を同じ値に固定する。
固定は子の分枝の列に `sym` の印を付けて渡し、再スタートの後は生成元を確かめ直す (`symmetry::verify_generators`)。
- 対象は lex-leader の行を足す 20 問。4 スレッド・60 秒・交互に各 2 回で SGM 20.13 -> 19.84 秒 (解けた回数 29 -> 30 / 40)、
  1 スレッド・4 並列で 29.79 -> 28.10 秒、MIPLIB の最適値との不一致 0。neos5 は時間切れ -> 49〜51 秒、drayage-25-23・nw04・
  sp150x300d が速い。lex-leader の行が根の LP を強めていた qiu・physiciansched6-2 は下界が悪くなる (qiu は 1 スレッドで大きく悪い)。
- 対称性の乱数問題 (`scripts/mip_fuzz_symmetric.py`、頂点推移的なグラフの安定集合など) で HiGHS との不一致 0。
- 16 スレッドで確かめていないので既定にはしない。記録は `analysis/sym_of_20261028.md`、結果は `analysis/sym_of_20261028/`。

## 2026-10-28: Schreier 生成元・整数の平行列の併合・双子の検出の試作 (どれも既定では使わない)

- `ENOMOTO_MIP_SYM_OF_SCHREIER`: orbital fixing の固定群を Schreier 生成元で作る。20 問・4 スレッドで SYM_OF 20.61 -> 20.32 秒
  (解けた回数 28 -> 30 / 40)、揺れの範囲 (`analysis/sym_of_20261028.md`)。
- `ENOMOTO_PRESOLVE_PARALLEL_INT`: 前処理の平行列の併合を、比 ±1・整数の境界の整数列にも広げる。nw04 3427 列などを併合。時間は未計測。
- `ENOMOTO_MIP_SYM_TWINS`: 対称性の検出の前に同じ列 (双子) を列のハッシュで見つけ (nw04 は 4327 組を 0.024 秒)、生成元が動かさない
  組は併合、動かす組は入れ替えを生成元にする。双子のある 8 問・4 スレッドで SGM 18.28 -> 22.27 秒と遅い (nw04 12 -> 29 秒。
  解の見つかり方が変わる)。不一致 0 (`analysis/parint_20261028.md`)。

## 2026-10-28: 平行列の併合先の選び直し・費用 0 のスラック列の消去の試作 (どちらも既定では使わない)

- `ENOMOTO_PRESOLVE_PARALLEL_ALL_KEPT`: `parallelcols` が群の先頭の列だけを併合先にしていたので、先頭の費用の比が違うと群全体が
  併合されなかった (swath1 の費用 0 の同じ連続列 54 本)。併合先を選び直す。64 問で効くのは 3 問、mik-250-20-75-4 9.8〜12.9 -> 6.3〜7.1 秒。
- `ENOMOTO_PRESOLVE_SLACK_COL` (`presolve/slackcol.rs`): 費用 0・有界の連続列が不等式の 1 行 (範囲制約の 2 行) にだけ現れるとき、
  列を消して行を緩める。64 問で効くのは swath1・timtab1 だけで時間は変わらない。乱数問題で不一致 0。
- 記録は `analysis/slackcol_20261028.md`。

## 2026-10-29: 軽いヒューリスティクスの解で早めの再スタートをしない形・閾値 0.05 (却下)

h80x6320d が shift で遅くなる理由を調べた。shift は解を見つけておらず、早めの再スタートは randomized rounding の解で起きていた。
軽い丸め (と rounding・shifting・int shifting) の解では早めの再スタートをしない試作 (`ENOMOTO_MIP_EARLY_RESTART_SKIP_LIGHT`) と
閾値 `ENOMOTO_T_MIP_EARLY_RESTART_FRAC=0.05` を 16 スレッド・60 秒・交互に 2 回で比べた。21 問 SGM 21.00 / 21.09 に対し 21.07 / 21.14・
21.15 / 21.17、40 問 18.08 / 18.24 に対し 18.29 / 18.36・18.13 / 18.58 で、解けた数も減るので既定にしない。shift も既定のまま
(`analysis/skiplight_20261029.md`)。

## 2026-10-29: 2 列のオービトープと双子のオービトープを既定にする (採用)

ccr-e9c2168a の 2 つの試作を既定にした (`ENOMOTO_MIP_NO_ORBITOPE_TWO_COL`・`ENOMOTO_MIP_NO_SYM_TWIN_ORBITOPE` で止める)。
16 スレッド・60 秒・交互に 2 回で、止めた形との差は SGM 1〜2% (21 問 18.99 / 19.50 対 18.88 / 19.06、40 問 18.40 / 18.50 対
17.95 / 18.11) と揺れの範囲、解けた数は既定化したほうが 1 問ずつ多い。食い違い 0。shift なしも同時に測ったが、既定は保留
(`analysis/sym_shift_20261029.md`)。

## 2026-10-29: 全ブランチの取り込みと試作の既定化 (採用)

main・develop 以外のブランチ (inv/cutpool-prop・inv/mcf-cuts・ccr-e9c2168a・ccr-91f8d3bb・ccr-146937e4) を develop に取り込み、
試作を 16 スレッド・60 秒で測り直した (負けている 21 問 + MIPLIB 40 問、3 設定を交互に 2 回)。
- 既定にした: MCF の cut-set カット (`ENOMOTO_MIP_SEPA_MCF` の既定 `auto`、`0` で止める)、orbital fixing (`ENOMOTO_MIP_NO_SYM_OF`)、
  Schreier 生成元 (`ENOMOTO_MIP_NO_SYM_OF_SCHREIER`)、平行列の併合先の選び直し (`ENOMOTO_PRESOLVE_PARALLEL_NO_ALL_KEPT`)、
  費用 0 のスラック列の消去 (`ENOMOTO_PRESOLVE_NO_SLACK_COL`)、twoopt (`ENOMOTO_MIP_TWOOPT=0`)、rounding・shifting・intshifting を根だけ
  (`ENOMOTO_MIP_SHIFT_HEURS` の既定 `root`、`0` で止める)。21 問 SGM 18.71 / 19.72 -> 18.97 / 19.82、40 問 18.01 / 18.13 -> 17.53 / 17.97、
  Netlib 93 問 +0.15%、食い違い 0。
- 既定にしない: `SYM_TWINS`・`PRESOLVE_PARALLEL_INT` (nw04 10 -> 30 秒、neos-960392 が時間切れ)、`LB2`・`PROX2`・`HSUB_STALL`
  (良くなる問題がなく、悪くなった 10 問で SGM +12%)。
- 記録は `analysis/mergeall_20261028.md`。

## 2026-10-28: 平行列の併合先の選び直しを既定にする (採用)

`parallelcols` で群の先頭の列に併合できない列があっても、残りの列から併合先を選び直す (`ENOMOTO_PRESOLVE_PARALLEL_NO_ALL_KEPT` で
以前の形)。以前は先頭の列だけを併合先にしたので、先頭の費用の比が違うと群全体が併合されなかった。
- MIPLIB 40 問・負けている 21 問 (4 スレッド・60 秒・交互に各 2 回): 40 問 SGM 19.53 / 21.66 -> 20.84 / 20.10 秒 (解けた数 26 / 25 ->
  25 / 26)、21 問 19.39 / 20.92 -> 21.51 / 19.17 秒 (18 / 19 -> 17 / 19)、不一致 0。前処理が変わるのは 3 問で、mik-250-20-75-4
  11.3 -> 6.3 秒、swath1・physiciansched6-2 は揺れの範囲 (`analysis/slackcol_20261028.md`)。

## 2026-10-30: tableau のカットの非零の予算 (CglGomory の nReasonable) を、根の下界が止まってからかける形で既定にする (採用)

CBC との比較 (`analysis/cbc_comparison_20261029.md`) から作った試作をブランチ claude/enomoto-cbc-comparison-25e0k5 で測り、develop に取り込んだ。
試作はどれも環境変数で入れる形のままで、既定にしたのは次の 1 つだけ。
- `ENOMOTO_MIP_TAB_NNZ_CBC` (既定で使う。`0` で止める): tableau 行をスコアの順に試し、作ったカットの非零の合計が予算に届いたら止める。
  予算は根で max(5n, nnz/8 + min(10000, nnz + 2m))、ノードで max(2n, nnz/8 + 200)。
- `ENOMOTO_T_MIP_TAB_NNZ_GAIN` (既定 1e-4。`0` で、根でも常に予算をかける): 根で直前のラウンドの目的値の相対的な伸びが 1e-4 を超えるあいだ
  (最初のラウンドを含む) は、予算をかけない。
- 予算を根で常にかける形では、mc11 (後半のラウンドで候補が減り、根の下界 11668 -> 11625) と ns1208400 (密なカットで 1 ラウンド約 13 行)
  が解けなくなった。下界が止まってから予算をかける形にすると、どちらも解ける。
- 58 問 × 2 回: SGM +1.4%、解けた数 80 -> 80。Mittelmann 186 問 × 1 回: SGM −0.2%、解けた数 43 -> 44 (neos-3004026-krka・neos-911970・
  roll3000 が解け、air05・neos-957323 が時間切れ)。どちらも揺れの範囲で、最適値の食い違いは 0。
- qiu は、根の LP の同時実行 (双対単体法と内点法 + クロスオーバー) のどちらが勝つかで頂点が変わり、解けるかどうかが変わる。予算とは関係しない。
- 記録は `analysis/cbcimpl_20261029.md`。

## 2026-10-30: 根のカットの 1 ラウンドの上限を 2 倍ずつ広げる形を既定にする (採用)

- `ENOMOTO_MIP_CUT_WIDEN_DOUBLE` (既定で使う。`0` で止める): 上限 (50 本) まで採っても目的値が動かないラウンドが来たとき、1 ラウンドの上限を
  一気に行の数 (1000 本まで) に広げるのでなく、そういうラウンドのたびに 2 倍にする (50 -> 100 -> 200 -> ... -> 1000)。
- きっかけ: physiciansched6-2 (4 コアの機械) では、50 本から一気に広げたラウンドで 247〜308 本が入り、カットの LP が 1 回の時間の上限
  (60 秒の 2%) に当たってそのラウンドのカットを全部外し、2 回でループが終わって根の下界が 48724 で止まっていた (`analysis/hl4_20261030.md`)。
- 58 問 × 2 回 (4 スレッド・60 秒、12 か所で分担): SGM −2.0%・−4.5%、解けた数 42 -> 42・41 -> 43 (physiciansched6-2・qiu)。
  解けなくなった問題はなく、最適値の食い違いは 0。neos-3381206-awhea (以前の一気に広げる形のきっかけ) は 8.8 -> 7.8 秒。
- 同じ計測で、LP が時間の上限に当たったら以後の本数を半分にする形 (`ENOMOTO_MIP_CUT_LP_HALVE` + `ENOMOTO_T_MIP_CUT_LP_CAP_MULT=3` +
  `ENOMOTO_MIP_CUT_CAP_FROM_LOOP`) は SGM −1.0%・−1.0% だったが、2 倍ずつ広げる形と重ねると得が消えるので既定にしない。
- 記録は `analysis/halve_submip_20261030.md`。

## 2026-10-31: 時間の上限の超過を 2 つ直し、HiGHS 風のサブ MIP などの 7 つの設定 (cand) を既定にする (採用)

- 超過の直し方 (どちらも既定で使う):
  - 根の並列サブ MIP を出すとき (`Solver::spawn_submip`)、空きを待った後に時間の上限を外側の期限までの残りで押さえ、残りがなければ出さない
    (`ENOMOTO_MIP_NO_SUBMIP_SPAWN_CLAMP` で押さえない)。rmatr200-p5 (cand) は、残り 38 秒で作ったサブ MIP が別のサブ MIP を 29 秒待ってから
    38 秒の上限で走り、60 秒の上限に対して 89〜92 秒で返っていた -> 60.1 秒。
  - Local-MIP・FJ の連鎖の手 (`localmip::chain_move`) の中でも時間の上限・止めの合図を見る (`ENOMOTO_MIP_NO_CHAIN_ABORT` で見ない)。
    sorrell3 (旧既定でも) は 1 回の連鎖の手に数秒かかり、FJ のスレッドの終わりを待つ主が 117.5 秒で返った回があった -> 60.6〜60.9 秒。
- 既定にした (それぞれ戻し方): `ENOMOTO_MIP_SUBMIP_HIGHS` の既定 `-s` (`0` で使わない)、`ENOMOTO_MIP_SUBMIP_PC_INHERIT` (`0`)、
  `ENOMOTO_T_MIP_SUBMIP_RELIABLE` の既定 0 (`-1`)、`ENOMOTO_MIP_BG_CUTS_WAIT` (`0`)、`ENOMOTO_MIP_SUBMIP_HIGHS_TRIM` の既定 `r` (`0`)、
  `ENOMOTO_T_MIP_RESTART_FIRST_FAC` の既定 0.01 (`0`)、`ENOMOTO_MIP_BG_CUTS_PROOF_STOP` (`0`)。
- bench7 (`analysis/halve_submip_20261030.md`): 58 問 × 2 回 SGM −6.1%・解けた数 83 -> 85、Mittelmann 186 問 −2.9%・44 -> 49。
  片方だけ解けた 7 回は全部 cand だけ。遅くなる n5-3・neos-1582420・neos-2978193-inde は残りの課題。
- 新ビルドの既定が旧ビルド + cand の環境変数と同じ振る舞いになることを 5 問のログで確かめた。記録は `analysis/cand_default_20261031.md`。

## 2026-11-01: サブ MIP の無駄を削る trim3 を既定にする (採用)

- 既定にした (それぞれ戻し方): `ENOMOTO_MIP_RENS_MORE_NODES_REAL` (RENS のやり直しを本当にノード上限まで進んだときだけにする、`0`)、
  `ENOMOTO_MIP_RENS_RESUME` (やり直しを最初からでなく続きから行う、`0`。REAL の場合分けも含むので両方 `0` で元通り)、
  `ENOMOTO_MIP_RENS_MAX_DEPTH` の既定 2 (深さ 3 の RENS をやめる、`1000`)、`ENOMOTO_MIP_RENS_LPBC_MAX_DEPTH` の既定 1
  (深さ 2 の `RENS (LP before cuts)` をやめる、`1000`)。
- 根拠: 停滞・成果連動で止まった RENS のやり直しは 12 問 3 回で 17 本・89.7 秒・解 0 本、深さ 3 の RENS は 58 問で 135 本中 1 本しか解を出さない
  (`analysis/submip_where_20261101.md`・`rens_more_real_20261101.md`・`rens_depth3_20261101.md`・`rens_resume_20261101.md`)。
  bench9・bench10 (`analysis/halve_submip_20261030.md`): 58 問 4 回 SGM −2.4%・解けた数 168 -> 173、Mittelmann 2 回 差なし (92 -> 91)。
  neos-1171448 は REAL の道の入れ替わりで時間切れの率が上がる (`analysis/neos1171448_20261101.md`)。
- 記録は `analysis/trim3_default_20261101.md`。

## 2026-11-01: 根のカットのループの止め方 cs2 を既定にする (採用)

- 既定にした (それぞれ戻し方): `ENOMOTO_T_MIP_CUT_LP_WORK` の既定 0.1 (外側の根のカットの 1 回の LP の上限を反復で決める、`0`)、
  `ENOMOTO_T_MIP_CUT_LP_WORK_PREV` の既定 5 (`0`)、`ENOMOTO_MIP_CUT_LP_CAP_STOP` の既定 `flat` (根の LP から動いていないループでは
  1 回外したら止める、`0`)、`ENOMOTO_MIP_CUT_CAP_FROM_LOOP` (根のカットの時間の上限をループの始めから数える、`0`)。
- 根拠: neos-960392 は根のカットのループが 3 ラウンド目に入るかを CPU 時間の際で決めていて、入ると根の RENS の近傍が最適解を含まない
  (`analysis/neos960392_20261101.md`・`neos960392_cutstop_20261101.md`)。bench12 (`analysis/halve_submip_20261030.md`): 58 問 2 回 SGM −3.5%・
  解けた数 83 -> 87、Mittelmann −0.6%・46 -> 46、neos-960392 0/3 -> 3/3。既定だけが解けた 2 問は揺れ (`analysis/cs2_check_20261101.md`)。
- 記録は `analysis/cs2_default_20261101.md`。

## 2026-11-02: 目的関数 0 の早めの探索と裏のカットの写しの列の値 (flbgx) を既定にする (採用)

- 既定にした (それぞれ戻し方): `ENOMOTO_MIP_FEAS_FJ_EARLY` の既定 `fl` (実行可能性問題で前処理の LP による固定の前に FJ2 と
  Local-MIP を 3 対 1 のスレッドで並べ、見つかれば最適で終える、`0`)、`ENOMOTO_MIP_BG_CUTS_BASIS_X` の既定 `lpw` (根の LP が 1 秒以上の
  問題で、裏のカットの写しの根の LP に主の列の値も渡す、`0`)。
- 根拠: ns1116954 (`analysis/ns1116954_20261101.md`・`feas_early_lmip_20261102.md`)、physiciansched6-2 (`analysis/phys6_20261101.md`)。
  bench14 (`analysis/halve_submip_20261030.md`): 58 問 2 回 SGM −4.0%・解けた数 82 -> 88、Mittelmann −2.4%・47 -> 49、片方だけ解けた回は
  flbgx 側だけ (ns1116954・physiciansched6-2 3/3・fhnw-binpack4-48 など)。
- 記録は `analysis/flbgx_default_20261102.md`。

## 2026-11-02: 共有の待ち行列のノードの基底の直しと DSE 重み・FJSTOP・裏のカットの止め方 (canddet) を既定にする (採用)

- 既定にした (それぞれ戻し方 `=0`): `ENOMOTO_MIP_POOL_BASIS_FIX` (受け取ったノードの基底を正則に直す)、`ENOMOTO_MIP_POOL_DSE` (DSE 重みも渡す)、
  `ENOMOTO_MIP_SMALL2_FJSTOP` (FJ_P3 の前処理にも止めの合図)、`ENOMOTO_MIP_BG_CUTS_LP_WORK=1` (裏のカットのカットの LP の上限を反復で)、
  `ENOMOTO_MIP_BG_CUTS_DETERM=c` (裏のカットを自分の停滞・手間の上限で止め、主は停滞まで待つ)。
- 根拠: bench18 (`analysis/halve_submip_20261030.md`): 58 問 2 回 SGM −0.4%・解けた数 85 -> 86、Mittelmann −0.6%・45 -> 46。揺れの範囲だが害はなく、
  裏のカットの結果を機械の速さ・根のヒューリスティクスの長さから切り離す (mc11 の遅い機械の真似で 1/3 -> 3/3)。速い機械では mc11・hypothyroid-k1 が待ちの分遅い。
- 記録は `analysis/canddet_default_20261102.md`。

## 2026-11-03: 根のカットのループのカットの LP を、伸びている間は反復の上限で外さない形 (p) を既定にする (採用)

- 既定にした: `ENOMOTO_MIP_CUT_LP_CAP_ROBUST=p` (戻し方 `=0`)。上限に達した後も双対の目的値の窓ごとの伸びを見て、伸びていれば続ける。
- 根拠: 上限が「それまでの最大の 5 倍」に引きずられ、道が変わって長めの LP が来ると外れていた (analysis/robust_cap_20261102.md)。bench20
  (`analysis/halve_submip_20261030.md`): 58 問 2 回 SGM −2.3%・88 -> 88、Mittelmann +0.7%・49 -> 50、def だけが解けた回なし。
- 記録は `analysis/robust_cap_default_20261103.md`。

## 2026-11-04: メモリの試作 (memall) と修復の下界の直し (FZ3_REPAIR_BOUND) を既定にする (採用)

- 既定にした (それぞれ戻し方 `=0`、まとめて run.py の `prememall`): `ENOMOTO_MIP_MEM1_SIBLU=1` (`SIBLU_ROWS` 既定 1000、潜りの兄弟の LU は新しい 1 個だけ)、
  `ENOMOTO_MIP_MEM2=p` (ノードの DSE 重みを f32 の並びに)、`ENOMOTO_MIP_MEM3_TINY_MARGIN` (幅の小さい列の固定の余裕を小さく)、
  `ENOMOTO_MIP_FZ3_REPAIR_BOUND` (修復の下界のずれの式・時間の上限なしの panic)。
- 根拠: bench22 (60 秒) で ±2% の中、600 秒でメモリ不足の 6 問中 5 問が落ちなくなり最大 RSS 1.6〜9.0 GB (`analysis/mitt600_20261103.md`)。
- 記録は `analysis/mem_default_20261104.md`。
- 追記 (同日): `ENOMOTO_MIP_MEM3_TINY_MARGIN` の既定を `m` に直す (小さい余裕は外側の求解と再スタートだけ、サブ MIP は以前の余裕)。サブ MIP でも小さくすると
  qiu が系統的に遅くなった (bench23・bench24)。
- 訂正 (同日): `m` は既定の構成ではサブ MIP の前処理でも小さい余裕のまま (サブ MIP の前処理に `submip = false` が渡る) で、qiu の回復は運だった。
  qiu の遅れの元は解発見スレッドを止める時刻の競争 (`analysis/qiu_margin_20261104.md`、試作 `ENOMOTO_MIP_QIU_FIND_STOP_GAP`)。

## 2026-11-04: メモリの試作 (mem3)・前処理の強制等式 (forceq)・解発見スレッドの止め方 (fstop) を既定にする (採用)

- 既定にした (それぞれ戻し方 `=0`、まとめて run.py の `preall4`): `ENOMOTO_MIP_MEMB=rcq` (ノードの基底・DSE 重みを詰める)、`ENOMOTO_MIP_MEMC` (共有の待ち行列の
  ノードの変更の並び・基底を詰める)、`ENOMOTO_MIP_MEMCAP` (RSS を見て持ち物を捨てる安全弁)、`ENOMOTO_MIP_TREE2_FORCEQ` (`Σ x = K y` から `x = y`)、
  `ENOMOTO_MIP_QIU_FIND_STOP_GAP` (ギャップが大きい間は解発見スレッドを止めない)。
- 根拠: bench25 (60 秒) で 4 設定とも害なし (58 問 −1.0〜−5.3%、Mittelmann all4 49 → 50)。mem3 は 600 秒でメモリ不足の 6 問を含む 9 問が 1200 秒を
  最大 RSS 1.3〜5.0 GB で走り切る (`analysis/mitt600_20261103.md`)。
- 記録は `analysis/mem3_default_20261104.md`。

## 2026-11-04: 報告の下界を目的値の刻みで切り上げる (BOUND_STEP) を既定にする (採用)

- 既定にした: `ENOMOTO_MIP_BOUND_STEP` (戻し方 `=0`)。報告だけの変更 (探索は変えない)。supportcase18 で 47.187 → 48 (HiGHS と同じ)、58 問・fuzz で
  最適値を越える下界・食い違い 0。記録は `analysis/bound_step_default_20261104.md`。

## 2026-11-05: 誤答の芽 2 件を直す (POSTSOLVE_CLIP・CONFLICT_INT_TOL を既定に、採用)

- 既定にした (それぞれ戻し方 `=0`、まとめて戻すには `ENOMOTO_MIP_POSTSOLVE_CLIP=0 ENOMOTO_MIP_CONFLICT_INT_TOL=0`):
  `ENOMOTO_MIP_POSTSOLVE_CLIP` (後処理した解を元の問題の境界に収めてから確かめる)、`ENOMOTO_MIP_CONFLICT_INT_TOL` (HiGHS 式の衝突解析で
  整数列の境界の変更を説明するときの「足りるか」の許容誤差を、丸めの余裕 |a|·1e-6 の 1/10 以下に抑える)。
- 根拠: binkar10_1 で許容誤差の中で境界を越えた解の後処理が費用 1e6 の列に移り、最適値より 0.012 小さい値を「最適」と返していた
  (縮約後の解をずらす診断で直す前 25/25 誤答、直した後 0/25)。traininstance6 では右辺の大きい行で説明の許容誤差 (1e-9 (1+|必要量|)) が
  余裕 1e-6 を越え、局所的な変更を落とした成り立たない衝突で最適解を切っていた (prr で「最適」28420。既知解つきの診断で誤った衝突 3/3 回 → 0/2 回)。
  58 問・60 秒で害なし (15.76 秒・45 問 対 直す前 16.46 秒・44 問)。余裕を 1/2 にする形 (`=h`) は neos5・physiciansched6-2 が遅く採らなかった。
- 記録は `analysis/wrongans_20261105.md`。

## 2026-11-06: 対称性の検出の直し (sym) と基底の受け渡しの直し (lp) を既定にする (採用)

- 既定にした (それぞれ戻し方 `=0`、まとめて run.py の `presymlp`): `ENOMOTO_MIP_HO3_SYMNORM` (検出に渡す行の向きをそろえる)、`ENOMOTO_MIP_HO6_SYMWORK`
  (検出の上限を細分化の後の探索だけに数える)、`ENOMOTO_MIP_HO6_SYMREFINE` (探索の中の細分化を増分で)、`ENOMOTO_MIP_HO4_BGNB` (裏のカットの LP を
  主に入れ替えるとき非基底の置き場所も渡す)、`ENOMOTO_MIP_TREE3_RBASIS` (再スタートの後に合わない基底を捨てる)。
- 根拠: bench28 (60 秒) で sym は 58 問 −0.7%・Mittelmann 50 → 51、lp は 58 問 +1.2%・Mittelmann 50 → 52 (解けた問題の SGM −4.1%)。どちらも既定だけ解けた回なし。
  担当の問題で fastxgemm-n2r6s0t2 (600 秒で最適)・satellites2-60-fs (主の解き直し 385 秒 → 1 反復)・mzzv11 (再スタート後の根の LP 約 1/3) に効く。
- 記録は `analysis/symlp_default_20261106.md`。prr (`PROBE_REPRESOLVE`) は momentum1 で `not_solved` に止まるので既定にせず調べる。

## 2026-11-06: zerohalf の分離と解の研磨が期限を見るようにする (ZH_DEADLINE・POLISH_DEADLINE を既定に、採用)

- 既定にした (それぞれ戻し方 `=0`、まとめて run.py の `prezhpol`): `ENOMOTO_MIP_ZH_DEADLINE` (zerohalf の分離 (mod 2 の消去) が求解の期限と止めの合図を見る)、
  `ENOMOTO_MIP_POLISH_DEADLINE` (返す前の解の研磨の LP に求解の期限を渡し、間に合わなければ研磨しない)。どちらも期限を過ぎた後だけ効く。
- 根拠: bench27 の ipmx で chromaticindex512-7 (zerohalf 1 回 約 21 秒) と dano3_3 (研磨の LP 16〜17 秒) が 60 秒の上限を約 14 秒越えた。直した後は 60.01〜60.1 秒。
  dano3_3 の目的値は研磨ありと 1e-12 で同じ。
- 記録は `analysis/ipmx_harm_20261106.md` (同じ記録で、ipmx の mc11 の悪化は `T_XO_CLEANUP_HINT=3` が根の頂点を変えるためと分かり、大きい LP だけに絞った ipmxm を作った。ipmxm は既定にしていない)。

## 2026-11-06: 根の RINS の固定率の下限 (S4_RINSRATE) と、上がらない裏のカットを待たない形 (S4_BGZERO) を既定にする (採用)

- 既定にした (それぞれ戻し方 `=0`、まとめて run.py の `pres4c`): `ENOMOTO_MIP_S4_RINSRATE` (既定 0.5、外側の根の RINS は固定率が 0.5 未満ならサブ MIP を作らない)、
  `ENOMOTO_MIP_S4_BGZERO` (既定 2、裏のカットが 2 ラウンド回って目的値が全く上がらなければ待たない)。
- 根拠: cod105 (600 秒) 200 → 140 秒 (3 回)。58 問 2 回で SGM 17.08 → 16.11・17.18 → 16.62、解けた数 44 → 44・40 → 42 (drayage-25-23・noswot・neos5 が良い)。
- 記録は `analysis/s4c_default_20261106.md` (元は `analysis/highs_slow_20261106/S4.md`)。

## 2026-11-07: 根の LP を尺度を調整した写しで解く ROOTLP_SCALE を既定にする (採用)

- 既定にした: `ENOMOTO_MIP_ROOTLP_SCALE` (戻し方 `=0`、run.py の `prerootscale`)。主の根の LP (最初・再スタートの後) と前処理の LP による固定の
  最初の LP を、基底があっても行と列の尺度を調整した写しで解く。条件 (行 `ENOMOTO_T_MIP_ROOTLP_SCALE_MIN_M` 10000 以上・係数の幅
  `ENOMOTO_T_MIP_ROOTLP_SCALE_MIN_RANGE` 1e4 以上) は変えていない。
- 根拠: 条件に当たるのは数えた 161 問 (MIPLIB benchmark・Mittelmann の行 1 万以上 103 問と collection の 58 問) のうち 37 問。300 秒 (4 スレッド) で
  momentum1 は下界・解なし → ギャップ 81.8%、neos-2987310-joes は最適 31 → 10 秒 (2 回とも)、satellites2-40・satellites2-60-fs は根の LP 68 → 0.16 秒・
  38〜42 → 6〜8 秒。ほかの問題の差は 2 回で向きが入れ替わる揺れ。58 問には条件に当たる問題がない (1 回回して尺度の調整は一度も働かない)。
- 試して採らなかった: 幅の閾値 1e3 (neos-1367061 で最初の LP 5.5 → 12.8 秒・根の LP 0.12 → 9.6 秒・最適 32 → 61 秒。尺度なしで最適な基底が
  写しでは最適でなく 2924 反復かかる)。記録は `analysis/rootlp_scale_20261106.md`。

## 2026-11-06: 根の LP が壊れたら尺度を調整した写しで解き直す安全網 (ROOTLP_SCALE_RESCUE を既定に、採用)

- 既定にした: `ENOMOTO_MIP_ROOTLP_SCALE_RESCUE` (戻し方 `=0`、run.py の `prerescue`)。根の LP が `Error`・`IterationLimit` で終わったら、内点法 + クロスオーバーの
  前に、行と列の尺度を調整した写しを基底なしの二段解法で解いて解き直す。根の LP が解けると、これまでは `not_solved` で諦めていた。
- 根拠: MIP の根の LP (`TwoStageLp`) は尺度を調整しない。momentum1 (係数の幅 7.9e9) は尺度なしの二段解法が基底なしでも 114 秒で終わらず、尺度を調整した写しなら
  0.7 秒。prr で前処理をかけ直した momentum1 の根の LP の `Error` (`analysis/prr_harm_20261106.md`) は、安全網で 0.53 秒で立ち直る。似た問題 6 問・ほかの問題では
  安全網は働かない (根の LP が壊れない限り何もしない)。
- 同じ記録の試作 `ENOMOTO_MIP_ROOTLP_SCALE=1` (基底があっても根の LP を尺度を調整した写しで解く。momentum1 の根の LP 594 秒 → 0.68 秒) は既定にしていない。
  記録は `analysis/momentum1_rootlp_20261106.md`。

## 2026-11-06: 対称性の検出の同点の行の ±1 倍 (SYMSIGN) と右辺 0 の向き (SYMZERO) を既定にする (採用)

- 既定にした (それぞれ戻し方 `=0`、まとめて run.py の `presymsign`): `ENOMOTO_MIP_SYMSIGN` (-1 倍しても形が同じ行を写しで二重にし、-1 倍で対応する対称性も見つける)、
  `ENOMOTO_MIP_SYMZERO` (向きのそろえで -0.0 を 0.0 にそろえる)。
- 根拠: 生成元が増えるのは neos-827175 (57 → 66)・neos-2746589-doon (31 → 33)・neos859080 (0 → 1) の 3 問。neos859080 は 60 秒で 2/5 回 → 5/5 回 (1.0〜15.7 秒)。
  58 問 2 回 +1.3% (揺れの範囲、検出が変わるのは 1 問)。記録は `analysis/symsign_default_20261106.md` (元は `analysis/symsign_20261106.md`)。

## 2026-11-09: cand1108zd (cand1108 + zerohalf なし + 厳密な DSE 重みから始める DSE_INIT=umr) を既定にする (採用)

- 既定にした (20 個、戻し方は `=0` か元の値。まとめて run.py の `precand1108zd`): `ENOMOTO_SIMPLEX_SCALE=1` (+ `_MIN_M` 10000・`_MIN_RANGE` 1e4)・`ENOMOTO_SIMPLEX_HARRIS2=r`・
  `ENOMOTO_MIP_MPSEP=oqmgs` (+ `_NV` 1・`_EXTRA` 5)・`ENOMOTO_MIP_MUSHAGG=cover`・`ENOMOTO_MIP_PROBE_REPRESOLVE`・`ENOMOTO_MIP_SUBFIX=rtcqf`・
  `ENOMOTO_MIP_NODELP_PERTURB=phg`・`ENOMOTO_MIP_BASIS_NB=t`・`ENOMOTO_MIP_PROBE_BASIS_GUARD=g`・`ENOMOTO_MIP_HNFPRE=bounds`・`ENOMOTO_MIP_CUTLPCAP=ac`・
  `ENOMOTO_MIP_CMIRDELTA=n`・`ENOMOTO_MIP_LPSCALE=h` (+ `_MIN_RANGE` 1e4)・`ENOMOTO_MIP_NO_ZEROHALF=1`・`ENOMOTO_MIP_DSE_INIT=umr`。
- 根拠: Mittelmann の HiGHS に負ける 47 問 (600 秒・2 種、res8): SGM −8.3% (区間 −17.3%〜+0.5%)、解けた 54 → 56 回、1 種でも解く 28 → 30 問。
  res7 (186 問) の cand1108z は既定より解けた +6・SGM −1.7%。遅くなる問題: hypothyroid-k1・enlight_hard・mzzv42z (zerohalf なし)、ns1208400。
- 記録は `analysis/cand1108zd_default_20261109.md`。

## 2026-11-10: 色の細分化で MIP を畳む ENOMOTO_MIP_FOLD=ri を既定にする (採用)

- 既定にした: `ENOMOTO_MIP_FOLD` (既定の値 `riq` = 反転 (R-DRCR)・整数の組 (アフィンな TU の分解の簡単な十分条件)・ログなし。止めるのは `=0` か `off`)。
  van der Hulst「Folding Mixed-Integer Linear Programs and Reflection Symmetries」(arXiv 2603.12136、2026) の第 3・4 節の試作。
  行も列もまとまる畳みだけを使い、平行な列だけ・平行な行だけの畳み (前処理と同じ仕事) はしない。戻した解は全部の回で元の問題で確かめる。
- 根拠: 58 問 (60 秒・4 種): SGM −1.7% (区間 −9.4%〜+4.5%)、解けた 167 → 171 回。Mittelmann の HiGHS に負ける 47 問のうち畳める 10 問
  (600 秒・2 種): SGM 103.6 → 61.3 秒、解けた 12 → 16 回 (neos-957323 は時間切れ → 15 秒)。誤答 0 (fuzz_tiny 400・mip_fuzz_vs_highs 300・
  対称な乱数の fuzz 2000・cargo test)。遅くなる問題: physiciansched6-2 (25 → 40 秒)。
- LP の `ENOMOTO_LP_FOLD` は既定にしていない。記録は `analysis/drcr_20261110.md`。

## 2026-11-11: 動的な辞書式の縮小 ENOMOTO_MIP_SYMDYN=f を既定にする (採用)

- 既定にした: `ENOMOTO_MIP_SYMDYN` (既定の値 `f` = 既定の orbital fixing の後に、分枝の順の動的な辞書式の縮小 (LexRed) を足す。止めるのは `=0` か `off`)。
  van Doornmalen・Hojny「A Unified Framework for Symmetry Handling」(arXiv 2211.01295) の 4.1 節の LexRed と例 11 の分枝の順。補題 6・24・25 から
  orbital fixing と同じ規則に収まるので併用する (SCIP 9 の設定と同じ)。`src/mip/symdyn.rs`。
- 根拠 (既定 = cand1108zd + DRCR): 58 問のうち働く 8 問 (60 秒・4 種): SGM −3.2% (区間 −12.0%〜+4.3%)、解けた 22 → 23 回 (残り 50 問は同じ道、58 問に直すと約 −0.4%)。
  47 問のうち働く 8 問 (600 秒・2 種): SGM +2.4% (区間 +0.2%〜+5.3%、p=0.127)、解けた 10 → 10 回 (悪い向きの差の一部は試作が作られない問題の揺れ)。
  誤答 0 (fuzz_tiny 400・mip_fuzz_vs_highs 300・対称な乱数の fuzz 約 860 問・cargo test 400 件)。効き目ははっきりしない。
- 既定にしていない: `=1` (orbital fixing の代わり、cod105 で弱い)・`o` (軌道の比べ、小さい群で遅い)・`ENOMOTO_MIP_SYMREFL` (反転、MIPLIB で効く問題がない)。
  記録は `analysis/symdyn_20261110.md`。

## 2026-11-17: cand1119 (クリークのカットのシグモイド・双子の対称性・プローブの見積り) を既定にする (採用)

- 既定にした: `ENOMOTO_MIP_CLIQUE_CUTS=sigmoid` (`_SIG_A` 1.8・`_SIG_B` 0.41)・`ENOMOTO_MIP_SYM_TWINS`・`ENOMOTO_MIP_CUTSEL_PROBE_AFFORD`。
  戻し方は `CLIQUE_CUTS=fallback`・`SYM_TWINS=0`・`CUTSEL_PROBE_AFFORD=0`。
- 根拠: P (58 問) SGM −2.9% (区間 −8.1%〜+1.5%)、解けた 319 → 319 回、誤答 0。遅くなる問題: supportcase33 (約 1.3 倍、シグモイドによる)。
  記録は `analysis/cand1119_20261117/`・`analysis/cand1119_default_20261117/`。

## 2026-11-17: 木を分け合うスレッドの間でカットプールを共有する ENOMOTO_MIP_TREE_SHARE_CUTS を既定にする (採用)

- 既定にした: `ENOMOTO_MIP_TREE_SHARE_CUTS` (止めるのは `=0` か `off`)。あるスレッドがカットプールに入れたカットを学習の記録
  (双対証明・衝突と同じ列) に流し、ほかのスレッドが取り込んで自分のカットプールに入れる。カットは大域的な境界で作るので、どのスレッドの
  どのノードでも成り立つ。
- 根拠 (4 スレッド、同じ問題・種の設定は同じ機械): P (58 問 × 3 種・60 秒) SGM −3.1% (区間 −7.4%〜+0.4%)、解けた 132 → 135 回。
  M (6 問 × 2 種・600 秒) SGM −12.7% (区間 −25.4%〜−0.3%)、解けた 7 → 8 回 (kasai 0.69 倍、csched008 0.79 倍で種 1 を 476 秒)。
  全種で 1.25 倍を超える遅れなし (physiciansched6-2 1.19・mc11 1.17)、誤答 0。M の最大 RSS は 2706 → 3354 MB (+24%)。
- 既定にしていない: `ENOMOTO_MIP_TREE_NO_BALANCE` (M の区間の上限 +13.3%、mzzv11 が 1.17 倍)。
  記録は `analysis/sharecuts_20261117/`・treeclose 9.79 節。

## 2026-11-17: 連続列の伝播の相対改善閾値 ENOMOTO_T_PROP_RELTOL_CONT=1e-10 を既定にする (採用)

- 既定にした: `ENOMOTO_T_PROP_RELTOL_CONT` = 1e-10 (戻すのは `=0`)。不等式伝播で、連続列 (整数の印のない列) の有限の境界は、
  締めの幅が `1e-10 × (1 + |境界|)` を超えるときだけ締める。連続列が循環でつながった行で、伝播が回るたびに丸めの誤差のぶん境界を
  締めすぎ、それがたまって実行不能と判定するのを止める。整数列には掛けない (noswot が 2 倍遅くなるため)。
- 根拠: 乱数問題の誤った実行不能 3 件 (seed 12422・15631・11185) を直す。P (58 問 × 3 種・60 秒) SGM +0.7% (区間 −4.1%〜+6.7%)、
  解けた 134 → 134 回。M SGM −5.2% (区間 −15.5%〜+5.5%)、解けた 32 → 34 回。LP (NETLIB) +2.1%、答えの違い 0。
  記録は `analysis/proptol_20261117/` (summ_PX.txt・summ_MX.txt)。

## 2026-11-18: 集約のピボットの比を列の側でも判定する ENOMOTO_AGG_PIVOT_COL を既定にする (採用)

- 既定にした: `ENOMOTO_AGG_PIVOT_COL` (戻すのは `=0`)。前処理の集約 (等式行で列を代入して消す) で、ピボットの係数と**行の**最大係数の比が
  1e-2 に足りず落ちる場合も、**列の**係数の最大との比で足りれば認める。HiGHS 1.15.1 の `aggregator` と同じ考え (規則を読んで自前で書いた)。
  係数 ±1 の列が大きい M の行に出る形 (時刻の列など) を消せるようになる。
- 根拠 (analysis/pcd_20261117、ビルド a9d7bae3d、4 スレッド): P (58 問 × 種 1〜3・60 秒) SGM −4.1% (区間 −8.9%〜−0.2%)、解けた 132 → 135 回。
  M (26 問 × 種 1・2・600 秒) SGM −3.9% (区間 −10.0%〜+3.3%)、解けた 32 → 33 回。全種で 1.25 倍を超えて遅い問題なし、答えの食い違い 0、crash 0。
  大きい M の乱数問題 (analysis/dualfree_20261117/fuzz.py) 1 万問の食い違いは試作なしと同じ 15 件 (新しいものなし)。
  traininstance6 (種 2) は pc だけ 354 秒で最適 (既定は時間切れ)。
- 同時に測った `ENOMOTO_AGG_DUALFREE_INEQ` (双対で陰に自由な不等式行の等式化、pcd) は M −7.0% (CMS750_4 0.45 倍) だが P −1.5% で幅が広く、
  食い違う乱数問題の種が入れ替わるため、既定にせず問題の特徴での入り切りを検討する。

## 2026-11-18: CMIR の効き目の評価を前計算で速くする ENOMOTO_MIP_SEP_FAST を既定にする (採用)

- 既定にした: `ENOMOTO_MIP_SEP_FAST` (戻すのは `=0`)。CMIR の候補の δ ごとの効き目の評価を、連続の項・整数の項の前計算 (`MirEval`、HiGHS の
  `cmirCutGenerationHeuristic` と同じ形) で行う。作るカットは従来と同じ (テスト `cmir_fast_matches_old` で 5000 行を突き合わせ)。
- 根拠 (analysis/gate2_20261117/sepfast、ビルド 4a164d8d2、4 スレッド): P (58 問 × 種 1〜3・60 秒) SGM −0.7% (区間 −2.8%〜+1.4%)、解けた 135 → 135、
  全種で 1.25 倍を超えて遅い問題なし (全種で速いのは neos-911970 0.66〜0.83)、食い違い 0、crash 0、最大 RSS 1653 → 1565 MB。
  作るカットが同じ速さだけの変更なので M は測っていない。

## 2026-11-18: 不採用の試作 12 件を削除 (片付け 第 1 弾)

- 記録で不採用と確かめられた試作を 1 件ずつ消した (依頼書・1 件ごとの結果は analysis/cleanup_20261118/)。既定の振る舞いは変えていない:
  1 件ごとに cargo test 全通過・警告が増えない・1 スレッド・既定の種で 12 問 (p0201・mas76・rout・noswot・misc07・fiber・qnet1・dcmulti・
  blend2・exp-1-500-5-5・neos-860300・khb05250) の状態・目的値・ノード数が消す前と完全に一致、4 件ごとと最後に fuzz 7 本で bad 0。
- 消したもの (src の正味 −4510 行): `QIU_MARGIN_DEPTH`、`FPR` 一式 (fpr.rs・fpr_paper.rs)、`MODKVB` 一式 (modkvb.rs、hnfcut.rs の写し `map_cutvars`)、
  `SEPLEARN` の学習の部分 (計測 `SEPSTAT` は残す)、`REDSPLIT` 一式 (redsplit.rs、cuts.rs の `cmir_with_deltas`)、`LB2`・`PROX2`・`HSUB_STALL` (heur_lns2.rs)、
  `CUTSEL_ENS` (cutsel_ens.rs)、`GCDFORCE` と診断 `DEBUG_GCDCOUNT` (gcdforce.rs)、`OBJ_SUPPORT`、`BRCUT` (brcut.rs)、`IMPLINT_TU` の旧版の分岐
  (判定 `implied_integers_tu` は TU2 の診断が使うので残す)。これらの環境変数は今は何もしない (削除済み、2026-11-18)。
- 飛ばした: `PROBE_EQUIV2_RESTART`。誤答の原因は既定で直っていて (analysis/eqrst_20261113.md)、「要らなくなった制限を外す」束の候補として残っている。

## 2026-11-18: VUBAGG と ORBPP (10 列以上のオービトープ) を既定にする (採用)

- 既定にした (戻すのはそれぞれ `=0`):
  - `ENOMOTO_MIP_VUBAGG`: 双対の集約。行 `Σ a_j x_j − M y ≤ 0` (0-1 の列、`Σ a_j ≤ M`) で、x_j の費用が 0 以下かつ上向きの錠がこの行だけなら
    `x_j = y` とまとめる (SCIP の setppc・linear の双対の前処理に当たる)。畳み込み (FOLD) の前に置き換えて解き、解の x_j を y の値で埋める。
    サブ MIP では使わない。
  - `ENOMOTO_MIP_ORBPP`: 成分ごとに対称性の扱いを選ぶ。パッキング・分割の行が 3 行以上かつ半分以上で、列 (入れ替える組) が 10 以上
    (`ENOMOTO_T_MIP_ORBPP_MIN_COLS`、行は `ENOMOTO_T_MIP_ORBPP_MIN_ROWS`=3) の 0-1 のオービトープだけを静的に扱い
    (根で x_{i,c}=0 (c>i) を固定し、木では全ての行を固定の順で使う。SCIP の orbitope_pp・van Doornmalen–Hojny 5.1 節)、ほかは動的なまま。
- 経緯: SCIP 10.0.2 が数秒で解き当方が遅い問題の切り分け (analysis/vsscip_slow_20261118/、SCIP で 1 つずつ切った比べ)。neos-787933 は
  SCIP の setppc の双対の前処理、graph20-20-1rand は対称性の扱いが決め手だった。
- 根拠 (analysis/vsscip_slow_20261118/g1、4 スレッド。P・M・T は ORBPP の列の下限 3 のころ、S は下限 10 の c0f4b11c0):

  | 組 | 規模 | SGM g1/既定 (95% 区間) | 解けた数 既定 → g1 | 全種で 1.25 倍超遅い問題 |
  |---|---|---|---|---|
  | P | 58 問 × 種 1〜3・60 秒 | −1.2% (−4.6%〜+2.6%) | 135 → 137 | なし (neos-911970 1.74 倍は 2 種だけ、下限 10 で解消) |
  | M | 48 問 × 種 1・2・600 秒 | −8.4% (−33.7%〜+12.6%) | 71 → 73 | CMS750_4・timtab1・rococoC10-001000 (揺れ、下記) |
  | T | 5 問 × 種 1・2 | −92.4% (−99.5%〜−1.2%) | 4 → 6 | なし |
  | S | 6 問 × 種 1〜3 (下限 10) | −65.3% (−94.2%〜−4.3%) | 15 → 18 | timtab1 (揺れ、下記) |

  neos-787933 は 200〜470 秒 → 0.4 秒、graph20-20-1rand は 60 秒で解けない → 36〜52 秒。答えの食い違い 0、crash 0。
- 揺れの判定: M で全種遅かった CMS750_4・timtab1・rococoC10-001000 (と M の fiball 種 1) は VUBAGG の組 0・対称性なしで試作が働かず、
  コードの上でも既定と同じ計算になる。1 スレッドで既定と g1 のログは根まで時刻以外一致し、木でも同じノード数で LP の反復回数が一致した。
  S で測り直すと rococoC10-001000 は 3 種とも 0.57〜0.83 倍、CMS750_4 は 1.29・0.88・0.73 倍。timtab1 は S でも 1.07〜1.27 倍だが、
  P では 0.83 倍で、15〜25 秒と短く 4 スレッドの揺れが大きい。fiball は g1 600 秒のログ (fiball.g1.s1.log.gz) でも組 0・対称性なし。
- 確かめ: cargo test 411 通過・0 失敗 (既定化した木)、fuzz 7 本 (release019 の fuzz.sh と同じ組) bad 0、形を狙った fuzz_g1
  (v 800・c 800・c 4 スレッド 400、ORBPP を小さいオービトープでも働かせる MIN_COLS=0 で c 1600) bad 0。1 スレッドの 8 問
  (graph20-20-1rand・neos-787933・neos8・misc07・neos-911970・p0201・physiciansched6-2・rout、ノード上限 5000) で、既定化した版の既定と
  既定化前の版に環境変数で g1 を付けたものの状態・ノード数・目的値・限界が全て一致 (nodes1t.py・nodes1t.jsonl)。`=0` で 2 つとも切ると
  graph20-20-1rand・neos-787933 は 5000 ノードで解けない元の振る舞いに戻る。
- 最大 RSS は M で 3667 → 6061 MB (fiball 種 1、試作は働かないので揺れ)。

## 2026-11-18: 同時実行で負けた内点法を作る途中でも止める ENOMOTO_IPM_G5CANCEL を既定にする (採用)

- 既定にした: `ENOMOTO_IPM_G5CANCEL` (戻すのは `=0`)。LP の同時実行 (二段解法と内点法 + クロスオーバー) で内点法側が負けた・期限が来たとき、
  内点法は反復の境目でしか止めの合図を見ず、正規方程式・拡大系を作る間 (並べ替え・記号分解) とクロスオーバーの基底の選択の候補のループは
  走り続けていた。これらの途中 (正規方程式の列 1024 本ごと・並べ替えの前後・拡大系に切り替える前・基底の選択の 16 列ごと) でも合図を見て諦める。
  合図が立つのは同時実行で負けたときと期限なので、1 スレッド (同時実行なし) の道は変わらない。診断 `ENOMOTO_IPM_G5CANCEL_LOG` で止めた所を出す。
- 経緯 (analysis/vsscip_slow_20261118/g5、群 5 の調べ): sorrell3 (4 スレッド) の RSS の山 5.3 GB は、前処理の LP プロービングの根の LP の同時実行で
  0.9 秒で負けた内点法が 169162 行の正規方程式 (型の非零 6000 万) を作り続けていたもの (clique 拡張そのものの増えは 1 スレッドで +180 MB)。
  HANG (analysis/hang_20261117/README.md 13.1 節) の highschool1-aigio では、負けたクロスオーバーの基底の選択が期限の後も 11 秒以上 2 コアを使っていた。
- 根拠 (ビルド 4dc2186b7・33433b0a7、4 スレッド):
  - M (slow2 の M 48 問 + 群 5 の 5 問、600 秒): 種 1・2 (MCAN、212 行) で SGM −4.4% (区間 −13.2%〜+6.4%)、解けた 74 → 72。種ごとに向きが逆の 8 問を
    種 3・4 で足した (MCAN2、32 行、解けた 9 → 10) 合わせて 4 種 (244 行) で **SGM −9.3% (区間 −17.8%〜−1.6%)**、解けた 83 → 82。
    全種で速いのは neos-787933 0.40・gen-ip054 0.60・rocI-4-11 0.67・neos5 0.75、全種で 1.25 倍を超えて遅い問題なし、食い違い 0、crash 0。
  - 解けた数の差は揺れ: 片方だけ解けた組は両向きに出る (peg-solitaire-a3・fiball・mzzv11・tbfp-network・traininstance6 など)。片方だけ解けた・
    時間切れの組を診断つきで回すと、試作が働いたのは traininstance6 (種 2) だけで、ほかは一度も働いていない。traininstance6 も 1 スレッド・300 秒で
    試作が一度も働かない回どうし (既定と試作) でノード 36240 対 40358 と揺れる。fiball 種 2 は既定だけで時間切れ・26.5 秒の両方が出る。
  - P (58 問 × 種 1〜3・60 秒): SGM +0.6% (区間 −1.4%〜+2.8%)、解けた 135 → 135、食い違い 0 (小さい問題が多く働く場面がほとんどない)。
  - メモリ: M の最大 RSS の和 −5.4%。sorrell3 は 2 種とも 5.3 → 3.1〜3.2 GB (30 秒の回は 5.3 → 1.1 GB)。根の下界・行数・カットの経過は既定と同じ。
  - 期限: highschool1-aigio (200 秒) で求解 200.09・200.13 秒、負けた側は期限の直後に止まり、求解の後に内点法のスレッドが残らない (HANG の確かめ)。
  - fuzz 8 組 (fuzz_tiny 400・HiGHS との比べ 300・objint 1000・slack 1000 を試作つき) bad 0、cargo test 通過、1 スレッドの 8 問はノード数まで既定と同じ。
- 同じ調べの試作で不採用・保留にしたもの (既定は変えない):
  - `ENOMOTO_MIP_G5INH=pc` (`TC` の引き継ぎの鎖を共有の待ち行列へ付けない + 長い鎖に足さない): n3div36 の 300 秒の回では RSS 3453 → 1318 MB・ノード 2.9 倍
    だが、M (13 分担) SGM −1.4% (区間 −6.8%〜+4.8%)・解けた 73 → 72、P −0.5% (区間 −3.6%〜+2.2%)・解けた 133 → 132、RSS の比の幾何平均 0.978。
    600 秒では密なカットのプールの伸び (n3div36 で 2725 本・1621 万非零) が上回りメモリの効き目が出ないので**不採用**。
  - `ENOMOTO_MIP_G5SEQ=1` (1 スレッドの大きい基底なしの求解を二段解法 → 内点法 + クロスオーバーの順に): neos-3988577-wolgan の 1 スレッドの根の LP が
    600 秒で終わらない件を 36 秒にする。P (1 スレッド) −0.3% (区間 −1.5%〜+0.7%)・解けた 111 → 112。M は 13 分担のうち 5 分担 (wolgan を含まない) で
    −5.0% (区間 −14.7%〜+2.2%)・解けた 17 → 17。**保留** (wolgan などを含む残りの分担を測ってから判断する)。

## 2026-11-18: プロービングの含意を後の伝播に使う形 ENOMOTO_MIP_CLQPRB を、成果の比 ρ ≥ 2 の問題だけで既定にする (採用)

- 既定にした (戻すのは `ENOMOTO_MIP_CLQPRB=0`。既定の値は `1dgrs`、src/mip/mod.rs の `CLQPRB_DEFAULT_ON`): まず既定の形でプロービングを回し、
  何か (固定・締め付け・同値な組) 得られたら、含意を後の伝播に使う形 (HiGHS のクリーク表の使い方に近い) でやり直す。
  成果の比 ρ = (含意の形の固定 + 締め付け + 同値な組) / (既定の形の同じ数) が 2 (`ENOMOTO_T_MIP_CLQPRB_S_RHO`) 未満なら既定の形の結果に戻し、
  その求解の残りでも既定の形を使う。含意の形に切り替えた求解だけ、前処理のかけ直しで含意を引き継ぐ。
- 経緯: CLQPRB は mzzv11 を解けるようにするが、puriri で解を失い (含意で増えた固定で locks の sub-MIP が実行不能に) 不採用・保留だった
  (analysis/clqprb_20261112.md・analysis/prbimp_20261113.md)。gate2 候補 2 (analysis/gate2_20261117/clqprb_s/README.md) で、
  効く問題 (mzzv11 ρ 3.84・neos8 4.04・mzzv42z 3.42) と害の問題 (puriri 1.77) を ρ で分けた。M・P の 94 問で判定が入るのは 28 問、
  含意の形が残るのは上の 3 問だけで、残り 25 問は ρ ≤ 1.77 (既定と同じ前処理)。試作の途中で「既定の形に戻した問題でも前処理のかけ直しで
  含意を引き継ぐ」漏れを見つけて直した (blend2・widden の前処理が既定と変わっていた)。
- 根拠 (4 スレッド、しきい値を選ぶのに使っていない種、漏れを直したビルド。VUBAGG・ORBPP の既定化の前の既定との対):

  | 組 | 規模 | SGM clqs/既定 (95% 区間) | 解けた数 既定 → clqs | 全種で 1.25 倍超遅い問題 |
  |---|---|---|---|---|
  | P | 58 問 × 種 4〜6・60 秒 | −0.4% (−3.1%〜+2.5%) | 130 → 129 | なし |
  | M2 | 含意の形が残る 3 問 × 種 3・4・600 秒 | −24.2% (−51.9%〜+10.7%) | 6 → 6 | なし |

  mzzv11 は 481.6 → 235.0・376.6 → 177.4 秒 (約 2 倍速い。種 3 の別の計測では既定が時間切れ → 377 秒)。mzzv42z 110.0 → 73.4・133.6 → 133.7 秒、
  neos8 4.5 → 5.3・4.2 → 4.5 秒。P の解けた数の 1 減は roll3000 (種 4・5、既定 59.7・56.3 秒 → 時間切れ) で、判定が入らず前処理が既定と同じ
  問題の 60 秒の境目の揺れ (逆向きに neos5 が 1 回解ける)。P で目立つ neos-911970 (1.63・0.85・1.89) も判定が入らない問題で、
  同じ設定・同じ種でも根の下界と時間が揺れる。答えの食い違い 0、crash 0。
- 欠点: 判定が入る 28 問ではプロービングの時間がほぼ 2 倍 (既定の形 + 含意の形。既定の形に戻る問題でも 2 回分)。mzzv11 7.2 → 16.2 秒、
  satellites2-60-fs 6.5 → 13.7、supportcase33 5.9 → 12.6、neos-860300 3.0 → 7.9、30n20b8 3.3 → 7.5、neos8 3.8 → 6.4。ほかは 1 秒未満
  (P の SGM はこの時間込み)。再スタートの後に初めて判定に入る問題は 94 問 × 60 秒で fiber・h80x6320d の 2 問だけで、どちらも既定の形に戻る。
- 確かめ: cargo test 411 通過・0 失敗 (既定化した木)、fuzz 7 本 (release019 の fuzz.sh と同じ組、既定) bad 0。既定で neos8 の根の LP が
  5591×1128 → 4457×560 になり、`ENOMOTO_MIP_CLQPRB=0` で元に戻ることを確かめた。

## 2026-11-18: 1 スレッドの大きい基底なしの LP を二段解法 → 内点法 + クロスオーバーの順に解く ENOMOTO_MIP_G5SEQ を既定にする (採用)

- 既定にした: `ENOMOTO_MIP_G5SEQ` (戻すのは `=0`)、反復の上限の係数 `ENOMOTO_T_MIP_G5SEQ_C` の既定 0.5 (計測と同じ値)。1 スレッドの外側の求解でだけ働く:
  基底のない求解で、大きさ (列 + 行 + 非零) が `ENOMOTO_T_MIP_G5SEQ_SIZE` (5 万) 以上なら、二段解法に反復の上限 0.5 × (行 + 列) を付け、当たれば
  同じスレッドで内点法 + クロスオーバーの頂点を採る (頂点が得られなければ二段解法を続ける)。クロスオーバーの押し出しは同時実行のときと同じく時間の上限を
  かけない (止める役目は LP の期限)。2 スレッド以上は従来どおり同時実行 (変わらない)。
- 経緯 (analysis/vsscip_slow_20261118/g5、群 5): neos-3988577-wolgan の 1 スレッドは根の LP が二段解法だけで 600 秒終わらなかった (4 スレッドは同時実行の
  内点法が 33 秒で勝つ)。1 スレッドには内点法へ逃げる道がなかった。
- 根拠 (ビルド 4dc2186b7、1 スレッド、`seq_t1` 対 `def_t1`):
  - M (slow2 の M 48 問 + 群 5 の 4 問 × 種 1・2・600 秒、208 行): **SGM −2.7% (区間 −8.4%〜+1.5%)**、解けた 38 → 40 (mzzv11・neos-1456979 が seq だけ最適)。
    1.15 倍を超えて遅い問題なし (速いのは mzzv11 0.63・neos-933966 0.46)、食い違い 0、crash 0。
  - wolgan: 既定は 2 種とも根の LP が終わらず下界なし、seq は根を解いて下界 119・木に入る。
  - P (58 問 × 種 1〜3・60 秒): SGM −0.3% (区間 −1.5%〜+0.7%)、解けた 111 → 112 (小さい問題が多く、ほとんど働かない)。
  - RSS が増える組: rail01 (種 1 1821 → 3056 MB・種 2 1759 → 2217 MB、どちらも根から出ない) と wolgan (346 → 522〜587 MB、内点法の分解の分)。ほかは ±100 MB 程度。
  - fuzz 8 組 (大きさの下限 0・係数 0.05 で必ず働く形) bad 0、MIPLIB の 12 問を必ず切り替える形で解いて状態・目的値が既定と同じ、cargo test 通過。
- 上の can の節で「保留」と書いた `ENOMOTO_MIP_G5SEQ` はこの節で採用した。

## 2026-11-18: 実行可能性問題の根の後のやり直し FJ に 30 秒の上限 ENOMOTO_T_MIP_ROBUST_FJ_FEAS_SECS=30 を既定にする (採用)

- 既定にした: `ENOMOTO_T_MIP_ROBUST_FJ_FEAS_SECS` の既定 30 (戻すのは `=inf`)。目的が全部 0 の問題 (実行可能性問題) の根の後のやり直し FJ
  (`ENOMOTO_MIP_ROBUST` の `g`、`robust_fj_retry`) の上限を、従来の「残りの 0.5 (秒の上限なし)」から min(30 秒, 残りの 0.5) にする。
  目的のある問題は従来どおり (min(6 秒, 残りの 0.15))。
- 経緯 (analysis/hang_20261117/README.md、HANG): 実行不能な実行可能性問題では残りの 0.5 が丸ごと空回りし、その間は根が止まる。fhnw-binpack4-4 の
  1 スレッド 600 秒は木に入れず 0 ノードで終わっていた (同じ所の期限の見落としで 900 秒で kill されていた件は fc21f80d5 で直した)。
- 根拠 (ビルド f3ea0afb3、目的が全部 0 の 7 問 × 種 1〜3 × {def, rfs30, def_t1, rfs30_t1}、600 秒、84 行、README の 14 節):
  - 解けた数は同じ (4 スレッド 9 / 9、1 スレッド 9 / 9、各 21 組)、食い違い 0、crash 0。
  - SGM (どちらかが解けた 3 問): rfs30 / def **−9.3% (区間 −24.7%〜+13.8%)**、rfs30_t1 / def_t1 **−8.0% (区間 −18.1%〜+7.4%)**。速さは揺れの範囲。
    解ける 3 問 (fhnw-binpack4-48・neos-3004026-krka・ns1116954) は全設定・全種で解け、上限 30 秒で解を失った回はない。
  - 決着しない実行可能性問題で木が進む: fhnw-binpack4-4 の 1 スレッドは def_t1 が 3 種とも 0 ノード → rfs30_t1 で 7.6〜18.4 万ノード、
    4 スレッドは 16〜36 万 → 39〜72 万ノード。ns1952667 の 4 スレッドも 2〜3 倍。
  - 目的が全部 0 の問題 (Mittelmann 186 問 + MIPLIB 58 問の計 203 問中 7 問) にしか効かないので、P・M 全体の対の比べは省いた。
    区間の上端 +5% の目安は満たさない (7 問・3 種で区間が広い) が、利用者の判断で採用。
- 確かめ: cargo test 409 通過・0 失敗 (既定化した木)、mip_fuzz_vs_highs 300 bad 0。

## 2026-11-18: 不採用の試作 67 件を削除 (片付け 第 2 弾)

- 棚卸しの候補 A の残り 84 件 (analysis/cleanup_20261118/cands2.txt) のうち、計測中・判断待ちの 4 件 (SYMREFL・SYM_LEX_CANON・IMPLINT_TU2・ROOTLP3)
  を除く 80 件を 1 件ずつ記録 (主に analysis/revisit_20261112/inventory.tsv と元の記録) で確かめ、67 件を消した (src の正味 約 −1892 行)。
  手順・確かめは第 1 弾と同じ: 毎回 cargo test 全通過・警告が増えない・1 スレッドの 12 問の状態・目的値・ノード数が消す前と完全に一致、
  およそ 10 件ごとと最後に fuzz 7 本で bad 0 (7 回)。
- 消したもの (環境変数): ZH_ONLY・ZH_PRE・ZH_TRIAL、RESTORE_EXACT_DSE・RESTORE_NEVER、SMALL3_SUBMIP_LIGHT・SMALL2_SUBLIGHT、LNS_NO_CAP、
  EARLY_RESTART_SKIP_LIGHT、NODE_CUTS、TREE1_SB、SUBMIP_FIRST_DONE、OPTFACE_FIRST、OPTFACE_MOVE、TREE_SHARED_QUEUE・TREE_KEEP_SIBLINGS、
  TREE3_JOINCAP、LOSE6_2_PROBE_WAIT・LOSE6_2_BGPROOF、COST_PRIORITY、BG_RETURN_DSE、FC_NODE_SEP・FC_NODE_SEP2・FC_NODE_SEP_ADAPT (と FC_NODE_PATH_HIGHS・
  FC_SEP2_REPAIR)、MC11FIX1_RACE、DIVE_RCFIX、ROOT_SUBMIP_REL、ROOT_WIDE_SUBMIP、FIX_CAP、CMIR_DELTA1・CMIR_DELTAS_HIGHS、CUT_AGE_HIGHS、CUT_EXTEND・
  CUT_EXTEND_CATCHUP、CUT_LP_CONTINUE、CUT_KEEP_LU、CUT_HARRIS2、ORIGROW_TIGHT、RINS_ROOT_BOOST・RINS_DIVE・RENS_DIVE、RR_HIGHS、SUBMIP_NESTED、
  INEQ_SINGLETON・CS_OBJ_PIVOT・DUAL_UB・FJ_LP_REPAIR・IMPL_PROP、DUPCOL・PROBE_EQUIV_FIX・ROWNORM・HO3_ENUM、RESTART_PC・RESTART_REF・RESTART_CUTS_READD・
  IMPLBD_GENINT、NODE_PERTURB・SIMPLEX_POLISH_DSE・POOL1_DONATE、CUTSEL_PROBE_KEEP・INTVUB・FACE_ADAPT、LOCALMIP・LOCALMIP_CHAIN、LP_PROBE_AFTER_EXT、
  BG_DETERM_ROBUST。これらの環境変数は今は何もしない (削除済み、2026-11-18)。多くは「全体で有効にする環境変数」だけで、既定の経路 (FJ_P3・GR_AUTO・
  GR_RESTART など) や他の試作が使う本体は残した。
- 飛ばした (13 件、理由は README): SB_POLY_SCORE (一度消したが、入れ直す候補の sbt と同じ部品に触れうるので戻した)、NODELP2・DFSPQ (gate2 が残すと決めた)、MC11FIX2 (revisit の次の候補)、ROOT_BASIS_FIX (highsloss の効き目と派生の試作)、
  SUBA_RATE・FOCUS (一部の値しか不採用の記録がない)、FACE_SEP (既定の形を選ぶ変数)、SYNTH_CLOCK_FACTOR (再較正のつまみ)、CUTSEL_HIGHS・
  CUTSEL_HIGHS_GUARD (単独の不採用の記録がない・一部が既定)、NODESEL_BANDIT (600 秒で既定より速い面があり不採用と書かれていない)、HNFCUT (HNFPRE と共用)。


## 2026-11-18: 支配される 0-1 列の固定を、支配される側から候補を探す形で既定にする (drevmf、採用)

- 既定にした: `ENOMOTO_MIP_DOMCOL`・`ENOMOTO_MIP_DOMCOL_PRED`・`ENOMOTO_MIP_DOMCOL_REV`・`ENOMOTO_MIP_DOMCOL_NOPROBE2` (どれも `=0` で止める)、
  `ENOMOTO_T_MIP_DOMCOL_MIN_FRAC` の既定 0.1 (`=0` で使わない)。前処理の終わりで支配される 0-1 列を固定し ([`dominated_binary_fixings`])、
  固定が自由な列の 10% 以上なら前処理をかけ直す (かけ直しではプロービングをしない)。10% に満たない固定は捨てる。
- 経緯 (analysis/vsscip_slow_20261118/tree2/README.md 1〜4 節、群 2): SCIP の切り分けで rail507・fast0507 (集合被覆) の決め手は
  presolving/domcol (63019 列中 42278 列を 0.64 秒で固定) だった。当方の DOMCOL(+PRED) は支配する側の最も短い行から相手を探す形で、
  集合被覆では候補がほとんど出ず 26 列しか固定しなかった。`DOMCOL_REV` は支配される側の「行を助ける向き」の最も短い行から探し、
  36886 列を 0.35〜0.5 秒で固定する。`NOPROBE2` は固定の後のかけ直しでプロービングをやり直さない (air03 の 2.8 秒)。
- `MIN_FRAC` 0.1 の理由: drev (REV まで、割合の if なし) の P で、固定の割合が小さい nw04 (3.9%、2.35 倍)・nu25-pr12 (3.6%、1.58 倍)・
  fiber (2.4%、1.35 倍) が全種で遅かった (少しの固定で根のカットの流れが変わる)。効く rail507・fast0507 (58.5%)・air03 (21%) との間に
  問題がないので普通の if で分ける。physiciansched6-2 (0.7%) の得 (drev で 0.54 倍) は失う。
- 根拠 (ビルド 14dbb0121、4 スレッド、domrev/summ_*DREVMF*.txt・summ_S.txt):
  - M (Mittelmann 48 問 + rail507・fast0507 → 49 問 × 種 1・2、600 秒): **SGM −3.6% (区間 −11.5%〜+3.3%)**、解けた 67 → 74、食い違い 0、crash 0。
    固定のあった 6 問 SGM 0.811 (rail507 0.29・fast0507 0.78。どちらも既定は 2 種とも時間切れ → 全種で最適 174)、固定 0 列の 43 問 0.997。
  - P (MIPLIB の 58 問 × 種 1〜3、60 秒): **SGM −0.6% (区間 −4.4%〜+2.3%)**、解けた 133 → 133、食い違い 0。固定あり 7 問 1.063
    (働くのは air03 だけで 1.12)、固定 0 列 51 問 0.986。
  - S (害と効きの 10 問 × 種 1〜3): drevmf 全体 0.843、nw04 1.06・nu25-pr12 1.01・fiber 0.97 (drev の害が消えた)、rail507 0.43・fast0507 0.66。
  - 全種で 1.25 倍を超えて遅い supportcase33 (1.46)・mas76 (1.35) は固定 0 列 (fixcount.txt) で既定と同じ計算の揺れ。drevmf が働く問題で
    1.25 倍を超える遅れはない。
  - RSS: fast0507 3771 → 4894 MB (rail507 は 3126 → 2655 MB)。
- 確かめ: cargo test --lib 409 通過・0 失敗 (既定化した木)、fuzz 7 本 (release019 の fuzz.sh と同じ組、既定) bad 0、被覆型の fuzz
  (tree2/fuzz_cover.py) 2300 問 bad 0 (試作の段階)。既定で rail507 は 36886 列を固定、nw04 は 3440 列を捨てることを確かめた。


## 2026-11-18: 根で間隙が小さいとき重い根のヒューリスティクスを省く ENOMOTO_MIP_S3GAP=0.002 を既定にする (s3g、採用)

- 既定にした: `ENOMOTO_MIP_S3GAP` の既定 0.002 (`=0` で使わない、[`s3_smallgap_skip`])。外側の根で暫定解があり、根の下界との相対の間隙
  (|暫定解| と 1 の大きい方で割る) が 0.002 未満なら、重い根のヒューリスティクス (RENS・RINS・ダイビング・Feasibility Pump・interior rounding など、
  `rootcap_heavy`) を回さない。間隙が 0.002 以上の問題、暫定解のない問題、サブ MIP の中では既定と同じ計算。
- 経緯 (analysis/vsscip_slow_20261118/small3/README.md、群 3 = 小さい問題の手間): exp-1-500-5-5 は 3.1 秒で最適解 (間隙 8.8e-4) が出た後に
  RENS 2.2 秒・RINS 1.2 秒を回して何も見つけず、その後の再スタートで決着していた (SCIP 3.1 秒)。段の形 (普通の if) で足りる: 働く問題は
  間隙が 1e-4 前後で、境目の 0.002 の近くに問題がない。
- 根拠 (4 スレッド):
  - P (MIPLIB の 58 問 × 種 1〜3、60 秒、ビルド 2eb72570b・06afdcf3a、small3/summ_PS3G.txt): **SGM −1.0% (区間 −5.2%〜+3.0%)**、解けた 132 → 131、
    食い違い 0、crash 0。解けた数の 1 減 (noswot 種 1) と遅い側の上位 (neos-911970 1.50・timtab1・eil33-2・roll3000) は、ログつきで解き直すと
    S3GAP が働いていない (既定と同じ計算の 4 スレッドの揺れ)。働くのは khb05250 (根の間隙 1.06e-4、全種で 0.60 倍)・exp-1-500-5-5 (0.79 倍) だけ。
  - M: m_scan.py で Mittelmann 48 問のうち働くのは snp-02-004-104 だけ (+ 根のヒューリスティクスまで 180 秒で届かない 4 問)。この 5 問 × 種 1・2
    (600 秒、ビルド 0bc2d77cb、small3/summ_MS3GX.txt) で害なし: 解けた 0 → 1 (neos-933966 種 2)、snp-02-004-104 の上界の差は相対 5e-7、食い違い 0。
- 確かめ (既定化した木、adaf9b1ab + この変更): cargo test --lib 409 通過・0 失敗、fuzz 7 本 (release019 の fuzz.sh と同じ組、既定) bad 0 (tiny 400×2・highs 300・objint 1000×2・slack 1000×2)。


## 2026-11-18: 根の並列のサブ MIP の待ちを、根の段の 2 倍で打ち切る ENOMOTO_T_MIP_SUBWAIT=2 を既定にする (採用)

- 既定にした: `ENOMOTO_T_MIP_SUBWAIT` の既定 2 (`=0` で従来どおり使わない。環境変数で上書きできる)。外側の根で主が並列のサブ MIP を
  全部待つとき、走り始めてから max(`ENOMOTO_T_MIP_SUBWAIT_MIN` (1 秒), 2 × 根の段の秒 ([`subcap_root_secs`])) を過ぎ、直近その秒のうちに
  外側の上限より良い解を見つけていないサブ MIP を止める。
- 経緯 (analysis/slow2_20261117/README.md 13〜16 節): unitcal_7 では根の被約費用のサブ MIP が 47〜60 秒・500 ノード何も見つけず、主が
  40〜75 秒待っていた。群 5 (vsscip_slow_20261118) は neos-2746589-doon の 4 スレッドが根で進まない原因を同じ待ちと特定した
  (SUBWAIT=2 で 240 秒のノード 5 → 1100)。
- 根拠 (ビルド eb8a24272、4 スレッド、analysis/slow2_20261117/summ_PSW2.txt・summ_MSW2.txt):
  - P (MIPLIB の 58 問 × 種 1〜3、60 秒): **SGM +2.1% (区間 −1.7%〜+7.0%)**、解けた 135 → 134、食い違い 0、crash 0。
  - M (Mittelmann 48 問 + neos-2746589-doon → 49 問 × 種 1・2、600 秒): **SGM +1.5% (区間 −5.8%〜+9.7%)**、解けた 68 → 72、食い違い 0、crash 0。
  - 打ち切りが働くのは M の 49 問中 5 問 (swprobe.py、種 1: csched008・neos-1456979・doon・neos-662469・ran14x18-disj-8)。止めるのは
    その時点で解のないサブ MIP だけ。働かない問題は既定と同じ計算。
  - 全種で 1.25 倍を超えて遅い noswot (P 1.84)・neos-1456979 (M 2.37)・neos-787933 (M 1.58)、M で 1.30 倍の CMS750_4・pg5_34 は、
    ログつきの実行で打ち切りが働かず (neos-1456979 は働いても def の同じサブ MIP が解なしで終わる)、4 スレッドの揺れ
    (noswot は種 4〜13 で sw2/def 0.90)。
  - 効いた: unitcal_7 (種 1 で sw2 だけ 578 秒で解けた)・neos-662469 (種 2 で sw2 だけ解けた) の解けた数、doon の木に入る時刻 210 → 61〜80 秒
    (600 秒では解なしのまま)。害の実例はない。
- 確かめ: cargo test --release --lib 409 通過・0 失敗 (既定化した木)、fuzz 7 本 (release019 の fuzz.sh と同じ組、既定、
  analysis/slow2_20261117/fuzz.sh・fuzz_res.txt) bad 0。


## 2026-11-18: 前処理の最後の疎化を、縮んで消える行の割合 f ≥ 0.6 の問題だけで既定にする (SPARSIFY_LATE=s、採用)

- 既定にした: `ENOMOTO_MIP_SPARSIFY_LATE` の既定を `s` に (`=0` で止める。`=1` は条件なしで疎化をいつも使う比べ用、`=old` は古い疎化)、
  `ENOMOTO_T_MIP_SPL_C` の既定 0.6。前処理の最後 (プロービング・同値の代入の後) に HiGHS と同じ疎化 (`sparsify_rows_highs`、等式の倍を引いて
  非零を減らす) を 1 回かけ、書き換えた行のうち 1 列以下に縮む (行が消えて境界になる) 割合 f が 0.6 以上のときだけ、疎化した問題で前処理を
  かけ直して使う。そうでなければ疎化の前の問題のまま (既定の前と同じ)。サブ MIP・再スタートの前処理ではかけない。
- 経緯 (analysis/gate2_20261117/sparsify/README.md、元は analysis/presolve2_20261111.md): 条件なしの `=1` は kasai に効くが、58 問で解けた 127 → 124、
  air03・nubu がそろって遅く、nw04 のメモリ 2.7 倍で不採用だった。疎化が書き換えた行を数えると、kasai は 462 行が全部縮む (f = 1)。
  air03・nw04 は集合分割の 0-1 の行どうしを引くだけで 1 行も縮まず (f = 0)、nubu は 0.06、mzzv42z は 0 (前処理 15.9 → 42 秒)。
- f ≥ 0.6 の理由: 最初は 0.5 にした (シグモイドの形で書いたが、問題につき 1 回の入り切りなので普通の if と同じ。利用者の方針の訂正で if に)。
  種 1〜8 で physiciansched6-2 (f = 0.585) が 1.29 倍 (8 種中 5 種で 1.48 倍超) だったので 0.6 に上げて外した。MIPLIB benchmark 240 問で f が
  0.585 と 0.917 の間の問題はないので、0.6〜0.9 のどこに置いても入る問題は同じ。2 つ目の条件「書き換えた行のうち 0-1 列だけの行の割合 b ≤ 0.5」
  (`=sb`、残してある) も試したが、b ≈ 1 の問題で悪い向きのものが出ず、根拠が確かめられなかったので入れない。
- 適用範囲 (前処理だけの回、MIPLIB benchmark 240 問 (Mittelmann 186 問を含む) × {既定, s}、scan.jsonl・scan_summ.txt): 疎化が行を書き換えるのは
  100 問、f ≥ 0.6 で入るのは 13 問 (kasai・neos-860300・nursesched-sprint02・decomp2・neos-4954672-berkel・cryptanalysiskb128n5obj14/16 (以上 Mittelmann)、
  irish-electricity・neos-3555904-turama・neos-5093327-huahum・nursesched-medium-hint03・highschool1-aigio・physiciansched3-3)。**入らない 226 問は
  前処理の後の行・列・非零が既定とすべて一致**。疎化の計算そのものの費用は、入らない 226 問の前処理の時間で幾何平均 +0.75% (合計 2705 秒に +8.4 秒)。
- 根拠 (入る問題だけを種を増やして、4 スレッド。summ_in_I.txt・summ_in_J.txt):
  - 解ける 4 問 (種 1〜8): **kasai 0.35 倍 (全種で速い、既定 103〜211 秒 → 37〜70 秒、RSS 573 → 359 MB)**・neos-860300 0.96 (60 秒の組)・
    nursesched-sprint02 1.10・decomp2 1.23 (1〜9 秒の問題で揺れが大きい)。比の SGM 0.82。**全種で 1.25 倍を超えて遅れる問題はない**
    (physiciansched6-2 は 0.6 で外れ既定と同じ)。改善は kasai 1 問が担う。
  - 600 秒で解けない 9 問 (種 1〜4、72 回): 9 問とも全種で時間切れで時間は変わらない。ギャップは turama・huahum が 3 種で良い向き、
    irish-electricity は種で割れる (根の近くで解が出るかどうかが入れ替わる。揺れとして扱った)、残りは揺れか両方解なしで比べられない。
  - 誤答: 160 回 (I・J) で最適どうしの目的値の食い違い 0、片方の下界ともう片方の暫定解の照らし合わせ 119 組で矛盾 0。
- 確かめ (既定化した木、当日の既定 g1・can・clqprb・seq・rfs30・drevmf・sw2・s3g・SUBWAIT=2 を含む先頭に当てて): fuzz 7 本 (release019 の fuzz.sh と同じ組、既定、
  analysis/gate2_20261117/sparsify/fuzz_default.sh) bad 0、cargo test --release 409 通過・0 失敗。先頭で kasai 種 1 は `=0` 289.3 秒 → 既定 64.5 秒。試作の段階で `=s`・`=1` の mip_fuzz_vs_highs 各 300・fuzz_tiny 400・
  fuzz_objint 1000 も bad 0。既定で kasai は 1652 → 1190 行・neos-860300 は 594 → 568 行に疎化し、physiciansched6-2・air03 は `=0` と同じ大きさ。

## 2026-11-18: 反復の上限で止まった二段解法の後に内点法側を待たない ENOMOTO_MIP_RACE_ITERCAP_NOWAIT を既定にする (採用)

- 既定にした: `ENOMOTO_MIP_RACE_ITERCAP_NOWAIT` (戻すのは `=0`)。根の LP の同時実行 (`TwoStageLp::solve_race_ext`) で、二段解法が呼び手の
  反復の上限 (`ENOMOTO_MIP_PRESOLVE_WORK` の手間の予算。主に前処理の LP による固定の最初の LP) で止まったら、内点法 + クロスオーバー側を止めて
  `IterationLimit` を返す。従来は数値的な破綻のときと同じ枝で内点法側を期限 (時間の安全網 30 秒) まで待っていた。根の LP は反復の上限がないので変わらない。
- 経緯 (analysis/hang_20261117/README.md の 16 節、HANG): ns1116954 で前処理の早めの FJ が外れた回、最初の LP は約 2270 反復で手間の上限に当たるのに、
  内点法側を 30 秒の安全網まで待って何も得ず、4 スレッド 60 秒で 49 秒 (計測機では時間切れ・解なし・RSS 2 GB)。待たない形で 48.7 → 22.1 秒。
- 根拠 (ビルド b26443c4b、`rin` 対 `def`、4 スレッド):
  - M (Mittelmann 48 問 × 種 1・2・600 秒、192 行): **SGM −2.3% (区間 −8.7%〜+4.9%)**、解けた 70 → 71、食い違い 0、crash 0。
  - P (MIPLIB 58 問 × 種 1〜3・60 秒、348 行): **SGM +0.6% (区間 −1.7%〜+3.3%)**、解けた 136 → 137、食い違い 0、crash 0。
  - 働く問題 (最初の LP が手間の上限で止まる、M・P の 94 問中 11 問: fast0507・hypothyroid-k1・mzzv11・mzzv42z・neos-3216931-puriri・neos-873061・
    satellites2-60-fs・snp-02-004-104・tbfp-network・uccase12・unitcal_7) に絞ると、M で **−13.0% (区間 −29.5%〜+13.3%)**、解けた 9 → 11
    (snp-02-004-104 種 2・tbfp-network 種 1 が rin だけ解ける)、mzzv42z 0.63・0.73、mzzv11 0.47・0.97。
  - 害は unitcal_7 の 1 問 (1.77・1.38、最初の LP が 0.36 秒で上限に当たり、待てば内点法の頂点が根に渡っていた型)。全種で遅い
    neos-3627168-kasai (1.36・2.16) は働かない側 (道筋が同じはずの揺れ) で rin の影響ではない。働かない群は M −0.2%・P +1.0%。
- 確かめ: cargo test 409 通過・0 失敗 (既定化した木)、mip_fuzz_vs_highs 300 bad 0 (既定化した木)。


## 2026-11-18: 時間切れの後始末で従のスレッドが返すノードの引き継ぎの鎖を展開しない ENOMOTO_MIP_G5FIN を既定にする (採用)

- 既定にした: `ENOMOTO_MIP_G5FIN` (戻すのは `=0`)。木を分け合う従のスレッドは、時間切れで終わるとき (`finish_limit`) 手元の開いたノードを共有の
  待ち行列に返す。そのとき各ノードの `TC` の引き継ぎの鎖を平らな変更の並びに展開していた (`SnapNode::of` → `flat_changes`)。期限を過ぎた後に
  返すノードは主が下界を出すのにしか使わないので、展開せずにノード自身の変更の並びだけで返す (`SnapNode::of_thin`)。
  働くのは「`TimeLimit` で、かつ全体の期限を過ぎている」ときだけ。主が木を止める合図 (最適の確定・木の中の再スタート) やヒューリスティクス役への移りでも
  `TimeLimit` で `finish_limit` に来るが、そこでは従来どおり展開する (最初の試作 9ef77a4e8 はここでも省いて、期限前に返したノードが引き継ぎの固定を
  失ったまま木で使われることがあった。235f4f753 で直した)。期限前に終わる回の探索の道は変わらない。
- 経緯 (analysis/vsscip_slow_20261118/g5、群 5 の調べ): n3div36 (4 スレッド) の最大 RSS 5〜7 GB の持ち主を heaptrack で見ると、ヒープの最大 3.08 GB の
  うち 2.38 GB が時間切れの後始末のこの展開だった (`heaptrack_n3div36_peaks.txt`)。木の途中の RSS は 360 秒で 2.3 GB。
- 根拠 (直した版 902fd8c86、4 スレッド):
  - M (slow2 の M 48 問 × 種 1・2・600 秒、MFIN2・192 行): 解けた 71 → 72、**SGM −0.2% (区間 −6.3%〜+5.9%)**、全種で 1.25 倍を超えて遅い問題なし、
    誤答 0・crash 0。区間の上限は +5% をわずかに超えるが、期限前の探索は同じ処理なので揺れと見た。
  - P (58 問 × 種 1・60 秒、PFIN2): 解けた 39 → 43、SGM −2.7% (区間 −14.2%〜+8.8%)。
  - 時間切れ同士の 22 組: 最大 RSS の比の幾何平均 1.039 (種 1 1.081・種 2 1.005)、時間切れの後の超過は同じ (最大 0.62 / 0.65 秒)。下界は fin が良い 6・悪い 4。
  - 効き目は引き継ぎの鎖の長いノードを大量に返す問題に限られる: n3div36 (種 1・600 秒、直す前の版 9ef77a4e8。期限の後だけの違いなので直した版と同じ道)
    で最大 RSS **6650 → 3751 MB (−44%)**、時間切れの後の超過 1.06 → 0.21 秒。
  - fast0507 (MFIN2 で fin の RSS が多かった組) を 1 スレッド・種 1 で回すと def / fin ともノード 6089・最大 RSS 934 / 935 MB で一致 (期限前に何も変えない)。
    uccase12 (0.5 秒おきの RSS、4 回) の山は 4 回とも finish_limit の前 (木の途中の積み上がり) で、fin の差は揺れ。
- 確かめ: cargo test --release --lib 409 通過・0 失敗 (既定化した木。この機械では libpython を明示して結ぶ `RUSTFLAGS="-L /usr/local/lib -C link-arg=-lpython3.13"`)、
  mip_fuzz_vs_highs 300 bad 0 (既定化した木)。
- 既定化した木 (9bf59a9b0) での n3div36 の取り直し (4 スレッド・600 秒・0.5 秒おきの RSS、`rsst_n3div36_*`): 最大 RSS は既定 (G5FIN) / `=0` で
  種 1 **5833 / 5455 MB**、種 2 **4900 / 5652 MB** (平均 −3%、揺れの範囲)。**直す前の版の −44% は再現しなかった** (事実)。`=0` の回でも期限の後の山は
  +1 MB (種 1)・+24 MB (種 2) しかなく、平らにする展開の山が今の木では出ていない。どちらの回も木の中の再スタートが 2〜3 回あり (従の
  `finish_limit` が 50〜280 秒にも来る、そこは期限前なので G5FIN は働かない)、最後の区間の木が短い (推測: 返すノードの鎖が以前ほど長くならない)。
  既定の種 1 では期限の後 601.1 秒に +700 MB の山が 1 点あり、従が返した後の主の側の何か (未調べ)。G5FIN の害はないが、効き目は今の木ではほぼ見えない。


## 2026-11-19: 暗黙の整数列の丸めていない境界でカットを締めて最適解を切る誤答を直す (TIGHTEN_INTBOUND を既定に)

- 経緯: 整数列のシングルトンの消去の試作 (P2-SCIP-M、analysis/slowm_20261119) の狙った fuzz (`fuzz_intsing.py`) で、既定でも 5000 問中 2 件
  (seed 3103・3006) が誤った最適値を返した (SCIP で確かめた)。fz3103 (12 列・9 行) は 1・2・4 スレッドとも −10.95 (正しくは −14)。
  seed 3006 は Python の Model 経由 (既定 2 スレッド) でだけ誤るが、原因は同じで、MPS 経由との違いはスレッドの数による道筋の揺れ。
- 原因 (デバッグ解 `ENOMOTO_MIP_DEBUG_SOL` で確かめた): カットの後処理 `finish_cut` の係数の締め (HiGHS の `tightenCoefficients`) は「整数列は境界に
  なければ境界から 1 以上離れる」に頼るが、カットの整数列 (`cut_int`) は暗黙の整数の連続列を含み、その大域の境界は伝播などで非整数に締まりうる。
  fz3103 では列 7 (元は連続、大域の下限 0.532) の係数 −5 を −4.34 に締めたカットが最適解 (x7 = 1) を切った。
- 直し `ENOMOTO_MIP_TIGHTEN_INTBOUND` (既定、`=0` で以前の動き。d7a8e2567): 使う境界 (c > 0 なら上限、c < 0 なら下限) が整数のときだけ締める。
- 洗い出し (analysis/slowm_20261119 の 7.1 節): `separate()` が丸めていない大域の境界を渡す 10 か所 (`finish_cut` 4 か所、並列の分離、並列のカットの
  生成、ゼロ半分・hnfcut、整数の変数上下限 `add_int_vbs`、`VB_IMPL`、暗黙の境界) を読んだ。整数の境界を前提にした導出は `finish_cut` の係数の締め
  だけ。ゼロ半分は整数でない境界の列を自分で外し (丸めないとカットが減るだけ)、hnfcut は既定で使わず自分で丸め、ほかはどんな正しい境界でも妥当。
  伝播・分枝 (`domain.rs`) は暗黙の整数列を連続列として扱う (`p.is_int` だけ) ので同じ取り違えはない。
- 試作 `ENOMOTO_MIP_SEP_ROUND_IMPLINT=1` (既定にしない): 上の 10 か所に暗黙の整数列だけ丸めた境界を渡す。一度既定にした (b6762abe3) が、
  正しさの直しではなく「カットを変える」変更で、P (58 問 × 種 1〜3・60 秒・4 スレッド、`analysis/wrong_widden_20261117/summ_PR.txt`) で
  丸めない側 / 丸める側 = **−2.1% [−4.2%, −0.2%]** (丸めるほうが約 2% 遅い。解けた数 136 / 136、食い違い 0、全種で 1.25 倍超なし) だったので
  既定から外した (利用者の判断)。
- 丸めてよい根拠 (試作を使うときの前提。`MipProblem::implied_integers_opt`、前処理後の問題で 1 回判定): 主側の規則 (等式で、他の列が整数・係数と
  右辺の比が整数) はすべての実行可能解で整数、双対側の規則 (費用つきで 1 本の行にだけ現れる列) はすべての最適解で整数を保証する
  (HiGHS の dual implied integer と同じで、`cut_int` を使うカット全体がもともと置く前提)。
- 確かめ (`TIGHTEN_INTBOUND` だけ、既定): fuzz_intsing 4000 問 bad 0、mip_fuzz_vs_highs 300 bad 0、cargo test 409 通過・0 失敗、fuzz 7 本すべて bad 0。
  fz3103・seed 3006 は締めの直しと丸めのどちらか一方だけでも正しく、両方を切ると誤る (−12.2・5.8)。


## 2026-11-19: 運への対策の疑い高の確かめ: QIU_FIND_STOP_GAP・CUT_LP_CAP_STOP=flat (cs2)・SUBWAIT=2 を既定から外す (S4_RINSRATE・BGZERO は残す)

- 背景: 既定にした変更のうち「1 問・1 種の運に合わせた疑い」が高いものを洗い出した (analysis/audit_20261119/README.md)。そのうち 58 問で
  確かめられる 3 つを、採用前の形 (`=0`) と既定で対にして測った (B: MIPLIB の 58 問 × 種 1〜3、60 秒、4 スレッド、696 行、落ち 0)。
- 結果 (比は「外した形 / 既定」、どちらかが解けた 46 問の SGM と 95% ブートストラップ区間):
  - qiu (`ENOMOTO_MIP_QIU_FIND_STOP_GAP`、2026-11-04 から既定): **−0.7% [−3.2%, +1.8%]**、解けた数 138 / 138、全種で 1.25 倍超なし、食い違い 0。
  - cs2 の `ENOMOTO_MIP_CUT_LP_CAP_STOP=flat` (2026-11-01 から既定): **+0.6% [−2.0%, +3.8%]**、解けた数 138 / 138、全種で 1.25 倍超なし、食い違い 0。
  - rins (`ENOMOTO_MIP_S4_RINSRATE`・`ENOMOTO_MIP_S4_BGZERO`): **+3.0% [+0.4%, +5.9%]** (外すと有意に遅い)、解けた数 138 / 138、食い違い 0。
- 判断 (利用者の承認): 差の見えない qiu と cs2 の `flat` は既定から外す (道の分かれ目を減らす)。どちらも環境変数で以前の形を選べる試作として残す
  (`ENOMOTO_MIP_QIU_FIND_STOP_GAP=1`・`ENOMOTO_MIP_CUT_LP_CAP_STOP=flat`)。rins は既定に残す。cs2 のうちカットの LP の上限を反復で数える部分
  (`ENOMOTO_T_MIP_CUT_LP_WORK`) は運を減らす側なので外さない。
- sw2 (`ENOMOTO_T_MIP_SUBWAIT=2`、2026-11-18 から既定): A (SUBWAIT が働く 5 問 + unitcal_7 × 採否に使わなかった種 3〜6、600 秒、4 スレッド、48 行、
  落ち 0) で sw0/既定 **−1.3% [−17.9%, +14.3%]**、解けた数 14 → 15 (sw0 が neos-662469 の種 6 を多く解く)、全種で 1.25 倍超なし、食い違い 0。
  得が確かめられないので既定から外し (利用者の承認)、既定の待ちを sw2 を入れる前の形 (`=0`) に戻した。`ENOMOTO_T_MIP_SUBWAIT=2` で今までの形を選べる。
- 確かめ (3 つを外した既定): cargo test 409 通過・0 失敗、fuzz 7 本 (fuzz_tiny 400×2・mip_fuzz_vs_highs 300・fuzz_objint 1000×2・fuzz_slack 1000×2) すべて bad 0。
## 2026-11-19: 静的なオービトープの固定の後に伝播・プロービングを回し、冗長になった行を外す ENOMOTO_MIP_ORBPP_REPROBE を既定にする (採用)

- 経緯: 1 スレッドで SCIP より遅い MIPLIB の問題の調べ (P2-SCIP-P、analysis/scipslow_20261119)。graph20-20-1rand は当方 1 スレッド 52.5 秒・3940 ノード、
  SCIP 10.0.2 (逐次) 6.4 秒・156 ノード。SCIP は対称性の固定 (666 列。当方の ORBPP と同じ数) の後も伝播・プロービングを続けて最初の根の LP が −12、
  当方は −25.7 (根で 748 列が自由)。SCIP を 1 つずつ切ると、木の orbitope_pp の伝播を切ると時間切れ、双対の前処理を全部切っても 3.6〜7 秒で解ける
  (根の縮小は主の推論だけで足りる)。
- 中身 (`orbpp_reprobe`、src/mip/mod.rs、静的なオービトープの固定の直後): (1) 行の伝播、(2) 静的なオービトープの固定 (`orbitopal_fixing`、詰め込みの固定を
  含む)、(3) 自由な 0-1 列のプロービング (片側が「行の伝播 + オービトープの固定」で矛盾すれば反対側に固定) を、変わらなくなるか 5 回まで繰り返し、
  最後に今の境界で冗長な行 (最小・最大の活動量が両方とも行の範囲内。列が全て固定された行を含む) を外す。主の推論だけで、列のまとめ・置き換え・双対の
  縮小はしない (列の並びも変えない) ので、木のオービトープの固定 (列の対応) はそのまま正しい。双対の縮小と対称性の組み合わせは p0201 の誤答 (SYMDYN=f) の
  元でもあったので避けた。
- graph20 (1 スレッド): 伝播 547・オービトープ 98・プロービング 225 列を固定、根の自由な 0-1 列 1295 → 425、根の LP −25.7 → −11 (SCIP −12)、外した行 3958
  (根の LP 4810 → 852 行)。行を外さないとノードの LP が重く (49 秒中 32 秒) 全体は速くならなかった (52.5 → 49.0〜86.5 秒)。行を外すと 28.5・23.9・35.2 秒 (種 1〜3)。
- **4 スレッド (graph20 × 種 1〜5 × 600 秒、`res_G_s0.jsonl`)**: 既定 41.2〜45.4 秒 → **6.0〜8.2 秒** (平均 44.0 → 7.2 秒、**−81.7%**)、10 回とも最適 −9。
- 全体の計測は省いた: ORBPP (静的なオービトープ) が働くのは P 58・M 48 の 106 問では graph20 だけで、ほかの問題では何もしない (既定と同じ計算)。
  Mittelmann 186 問の洗い出し (`orbscan.jsonl`) では graph20 と supportcase18 (ORBPP の固定 45 列、REPROBE の固定・外す行とも 0) のほかは働かない。
- 確かめ: cargo test 409 通過。mip_fuzz_symmetric 0/300 (種 0・2000)・ORBPP の下限を下げた (`_MIN_COLS=2`・`_MIN_ROWS=2`) mip_fuzz_symmetric 0/300
  (100 問中 38 問で REPROBE が働き、行を外す例も通る)・fuzz_tiny 0/400・mip_fuzz_vs_highs 0/300。誤答 0。
- `ENOMOTO_MIP_ORBPP_REPROBE=0` で以前の振る舞い (固定だけ)。値 `r` はプロービングで行の伝播だけ、`k` は行を外さない (切り分け用)。

## 2026-11-19: 同値な組の巡の手間を本体のプロービングと同じ重みで数える ENOMOTO_MIP_EQUIV2_PWORK を既定にする (採用)

- 問題: mzzv42z の前処理が 11-07 の 8.5 秒から約 16 秒に増えていた (analysis/presolve_par_20261119)。大半は CLQPRB の `g` の判定のための 1 周目
  (既定の形のプロービング) で、その中の同値な組の巡 (`PROBE_CLIQUE=equiv`) が 1 スレッド 3.4 秒・4 スレッド 5.1 秒かかり、結果は使われずに捨てられていた
  (見つけた組が候補の 5% に届かない。analysis/clqprbg_20261119)。
- 原因 (手間の数え漏れ): 前処理は手間で予算を決める (`ENOMOTO_MIP_PRESOLVE_WORK`、既定) が、巡は手間を行の走査 (`debug_work`) だけで数え、
  本体のプロービングの `pwork` が数える活動量の更新・境界の変更を数えない。mzzv42z の本体では work 74 万に対し pwork 8.5 億 (約 1000 倍) で、巡の
  手間の上限 (0.5 秒相当) が効かず、時間の安全網 (0.5 秒 x 10 = 5 秒) か候補の終わりまで走っていた。
- 直し `ENOMOTO_MIP_EQUIV2_PWORK` (既定、`=0` で以前の形): 巡の手間を `pwork` と同じ重み (2.5 x 行の走査 + 5 x 活動量の更新 + 68 x 境界の変更、
  およそナノ秒) で数え、`ENOMOTO_T_MIP_EQUIV2_PWORK_CAP` (5e8、0.5 秒相当) を越えたら止め、`ENOMOTO_T_MIP_EQUIV2_PWORK_GIVEUP` (1e8) を越えて
  1 組もなければやめる (時間の上限と同じ値を手間で)。今までの上限・安全網も残す。`src/mip/mod.rs` の `equiv2_pwork`。
- 効き目: mzzv42z の前処理 4 スレッド 15.2 → 10.5 秒 (巡 1 スレッド 2.98 → 0.74 秒、ρ 3.424 で同じ、前処理の後の問題は md5 で同じ)。mzzv11・
  supportcase33 も前処理の後の問題は同じで秒だけ短い。neos8 は巡の組の数・使う/使わないとも同じ。
- 計測 (4 スレッド、ビルド 755711147、比は epw / def、analysis/equiv2pw_20261119):
  - P (MIPLIB の 58 問 × 種 1〜3、60 秒、348 行): **−2.0% [−4.6%, +0.2%]**、解けた数 138 → 139 (mzzv42z 種 1)、全種で 1.25 倍超の遅れなし、食い違い 0。
  - M (11-07 にプロービングが 2 秒以上で 600 秒以内に解けた 16 問 × 種 1〜3、600 秒、96 行): **−1.0% [−4.1%, +2.0%]**、解けた数 48 → 48、
    全種で 1.25 倍超なし、食い違い 0。
- 確かめ: cargo test 409 通過・0 失敗、fuzz 7 本 (fuzz_tiny 400×2・mip_fuzz_vs_highs 300・fuzz_objint 1000×2・fuzz_slack 1000×2) すべて bad 0。

## 2026-11-19: 目的が全部 0 の問題に限って対称性を SST のカットで扱う ENOMOTO_MIP_SYM_SST_FEAS を既定にする (採用)

- 問題: fhnw-binpack4-4 (目的が全部 0 の実行可能性問題、実際は実行不能) を既定は 4 スレッド・1 スレッドとも 600 秒で示せない。SCIP 10 は
  Schreier-Sims の表のカット (SST、45 行・9 段) で 12 秒で実行不能を示す (analysis/hang_20261117 7・15 節)。当方の SST (`ENOMOTO_MIP_SYM_SST=1`) でも
  解けるが、orbital fixing の代わりに SST を使うと対称性のある最適化問題で P +20.8%・M +41.3% 遅く (同 15.2・15.3 節)、既定にしなかった。
- 直し `ENOMOTO_MIP_SYM_SST_FEAS` (既定、`=0` で以前の形): 目的が全部 0 の問題 (前処理後の費用が全部 0) に限って、orbital fixing の代わりに
  SST のカットの行を足す (`src/mip/mod.rs` の `sym_sst_feas`)。同じ成分で orbital fixing と混ぜると代表の選び方が食い違うおそれがあるので混ぜない。
  対称性で実行不能を示す必要があるのは主にこの型で、最適化問題の道筋は変わらない。働くのは目的が全部 0 で対称性のある問題だけ
  (P・M・目的が全部 0 の 7 問では fhnw-binpack4-4 (SST 45 行) と ns1116954 (19 行))。
- 計測 (比は sstfeas / def、analysis/p2inf_20261119 5.2・5.5 節):
  - F (目的が全部 0 の 7 問 × 種 1〜3、600 秒): 4 スレッド **−32.2% [−69.8%, +5.0%]**・解けた数 10 → 12、1 スレッド **−17.5% [−40.7%, −2.3%]**・
    9 → 12。fhnw-binpack4-4 は 4 スレッド 101.8〜107.7 秒 (約 105 秒)・1 スレッド 254.5〜355.9 秒で実行不能を示す (既定は全種で時間切れ)。
    ns1952667 の 1.18 は対称性のない問題 (何もしない) での揺れ。
  - P (MIPLIB の 58 問 × 種 1〜3、60 秒): **−1.9% [−7.4%, +2.2%]**・解けた数 136 → 138、食い違い 0。働くのは ns1116954 だけ (3.44 → 3.25 秒、
    どちらも 0 ノード) で、ほかは道筋が同じなので、この表は 4 スレッドの揺れの目安 (noswot 0.32・timtab1 1.33) でもある。
- 確かめ: cargo test 409 通過。fuzz_symfeas (mip_fuzz_symmetric の問題の目的を 0 にし仕事の行を = 1 にした対称な実行可能性問題、HiGHS と状態を突き合わせ
  解の実行可能性も確かめる)・mip_fuzz_symmetric・mip_fuzz_vs_highs で bad 0 (採用の版での結果は analysis/p2inf_20261119 5.6 節)。
  **網羅は薄い**: 実行可能な問題は早めの FJ で木の前に終わり、実行不能の多くは前処理で決まるので、fuzz_symfeas で SST の行が入ったのは規模 2 で 30 問中 3 問、
  規模 3 で 200 問中 1 問ほど。SST の行そのものの正しさは hang_20261117 の mip_fuzz_symmetric (SST 単独、オービトープを切った形で 300 × 2 問、
  全部に SST の行が入る) で確かめている。SST_FEAS はそれを使う条件を絞っただけ。

## 2026-11-19: LP の実行不能の証明の際どさを測るとき丸めの誤差ほどの重みの行を落とす ENOMOTO_MIP_LPINF_ROWTINY を既定にする (採用、neos859080 の悪化の直し)

- 問題: neos859080 (実行不能) が 0.1.9 では 4 スレッドで 12〜26 秒で解けたのに、今の既定では 120 秒で時間切れ。0.1.9 の後に既定にした 11 の機能は
  どれを切っても戻らず、commit の二分で 558d7a4ce「ノードの LP の際どい実行不能を信用しない (widden の誤答の直し)」が最初の悪い commit と分かった
  (analysis/p2inf_20261119 1・2 節)。
- 原因: 際どさの判定 `lp_farkas_ratio` は、行の重み y_i が 0 でなければ (1e-17 程度の丸めの誤差でも) その行の境界を数える。片側が無限の行に逆向きの
  微小な重みが載ると行の区間が (−∞, ∞) になり、正しい証明 (標準形での確かめ `std_farkas_ok` は小さな重みの無限の項を無視して成り立つ) を「際どい」と
  みなしていた。neos859080 で証明の 7 割余り。ノードを刈らずに解き直し、強分枝の子を不明にして変数を固定せず、木が大きく育つ。
- 直し `ENOMOTO_MIP_LPINF_ROWTINY` (既定、`=0` で以前の形): |y_i| ≤ 1e-9 (1 + max|y|) の行を射線から落とし、z = yᵀA を残した行だけから作り直してから測る
  (`src/mip/solver.rs` の `lp_farkas_ratio`)。落とした後の射線そのものを測るので、隙間が正ならそのまま厳密な証明 (判定を緩めたのではない)。
  widden の 1e-8 程度の本当に際どい実行不能は今までどおり信用しない。
- 効き目: neos859080 (4 スレッド 90 秒) 時間切れ → 16〜51 秒で実行不能、際どいとされる証明 0 本。10teams・noswot (1 スレッド) も証明の約半分を丸めの誤差で
  際どいとしていた (rowtiny で 0 本)。
- 計測 (比は rowtiny / def、analysis/p2inf_20261119 5 節):
  - P (MIPLIB の 58 問 × 種 1〜6、60 秒、4 スレッド、ビルド 06f20890f、696 行): **+2.0% [−2.0%, +7.8%]**、解けた数 276 → 274、全種で 1.25 倍超遅い問題なし、
    食い違い 0。区間の上端が目安 (+5%) を超えるのは 10teams (2.67) の分: 下界は根で最適 (924) で、解を見つける 4 スレッドの運 (計測機のログで、
    def はノード 27 でほかのスレッドが 924 を見つけ、rowtiny はノード 89 で 950 の後に 924 を見つけられない。手元では 11 回とも 83〜150 ノードで差なし)。
    noswot (1.60) も手元の 8 種では rowtiny 0.56 で速い。
  - M (Mittelmann 48 問 × 種 1・2、600 秒、192 行): **−4.2% [−11.5%, +3.1%]**、解けた数 77 → 77、食い違い 0。2 種とも遅かった rocI-4-11 は
    手元の 4 種の回し直しで比 1.32・1.01・1.29・0.50 (SGM 約 0.96、揺れ)。
- 確かめ: cargo test 410 通過。widden (誤答の元) を rowtiny で 1・4 スレッド × 種 1〜3 の 6 回すべて最適 25009.6634、採用の版で 1・4 スレッド 1 回ずつ
  (結果は analysis/p2inf_20261119 5.9 節)。fuzz_tiny 400×2・mip_fuzz_vs_highs 300 (4・1 スレッド)・fuzz_objint 1000×2・fuzz_slack 1000×2・
  fuzz_cutconf 300 で bad 0 (採用の版の結果は同 5.9 節)。widden の誤答はもともと約 1/260 回と稀なので、6 回で言えるのは「6 回とも正しい」まで。

## 2026-11-19: 根の被約費用のサブ MIP を、ほぼ元の問題の大きさなら始めない ENOMOTO_MIP_P2RRC を既定 (0.9) にする (採用)

- 既定にした: `ENOMOTO_MIP_P2RRC=0.9` (戻すのは `=0`)。根の被約費用のヒューリスティクス (`root_reduced_cost`) で、伝播の後に自由に残る列
  (整数・連続とも、lo < up) の割合が 0.9 以上ならサブ MIP を始めない (素の if)。固定率は整数の列だけで数えるので、連続の列が多い問題では
  固定率が 0.3 を越えても全体はほとんど縮まず、4 スレッドでは本体が元の問題とほぼ同じ大きさのサブ MIP を待つ。dano3_3 (4 スレッドが 1 スレッドより遅い問題、
  P2-PAR) は 4 スレッドだけ固定率 0.32 (1 スレッドは 0.28) でサブ MIP が動き、自由 0.9937 で 88 秒待っていた。
- 閾値: 4 スレッド・種 1・40 秒で P 58 問・M 186 問を走査 (`analysis/par4slow_20261119/scan_rrc.py`)。サブ MIP が動く (固定率 ≥ 0.3) 101 行の
  自由な列の割合は 0.05〜0.82 に連なり、0.8169 と 0.9380 の間が空く。閾値はこの空きの 0.9 に置いた (特定の問題には合わせていない)。止まるのは
  M の 6 問 (rmatr200-p5・dano3_3・rmatr100-p10・dano3_5・cost266-UUE・cmflsp50-24-8-8)、P は 0 問。
- 結果 (ビルド f2fe3471e、4 スレッド):
  - M (6 問 + 固定率 0.29 の net12、種 1〜3・600 秒、42 行): 解けた 9 → 9、SGM **−7.5% (区間 −24.8%〜+3.9%)**、crash 0・食い違い 0。
    dano3_3 0.75 倍 (種 1 210 → 96 秒・0.46、種 2 0.98、種 3 0.95)。dano3_5 は種で向きが逆 (299/360・339/322・344/338)、rmatr100-p10 は差なし。
  - P (58 問 × 種 1〜3・60 秒、348 行): 解けた 139 → 138、SGM +1.5% (区間 −1.2%〜+5.6%)、食い違い 0。P で働く問題は 0 問なので揺れだけ。
    全種で遅い noswot (2.16 倍) はログで P2RRC が働いていない (根の被約費用は候補なし) ことを確かめ、取り直しでは向きが種で入れ替わる。
  - 両方とも時間切れの問題の暫定解は向きが揃わない (cmflsp50-24-8-8 は種 1・2 で def、種 3 で p2rrc が良い、cost266-UUE は種 1 で def、種 2・3 で p2rrc が良い)。
    cmflsp50 のログ (種 1): 既定のサブ MIP は自由 0.9422 で 68 秒に始まり、266 秒にノード上限 500 で解なし (198 秒)。本体はそれを待って木に入るのが 271 秒
    (p2rrc は 205 秒)。暫定解はどちらも RENS の後に木のスレッドの mutation で良くなり、この回は p2rrc が良い。サブ MIP が解を良くしていたのではなく揺れ。
- 確かめ: cargo test 411 通過・0 失敗、mip_fuzz_vs_highs 300 (4・1 スレッド)・mip_fuzz_fixed_charge 100・mip_fuzz_mcf 100 で bad 0。
- 記録: analysis/par4slow_20261119/README.md (P2RRC の節)。

## 2026-11-19: 等式 1 本にだけ現れる整数列を消す ENOMOTO_MIP_INTSING を既定 (1go) にする (採用)

- 既定にした: `ENOMOTO_MIP_INTSING=1go` (戻すのは `=0`)。整数列でも、等式 1 本にだけ現れ、その係数が ±1、行の他の列がすべて整数列で係数・右辺が整数なら
  列シングルトンとして消し、費用を行の他の列へ移す (SCIP の setppc・linear の多重集約に当たる)。`g`: 費用つきで幅 > 1 の「数える」一般整数列
  (行の他の係数がすべて逆符号) は消さない (rocI-4-11・rococoC10-001000 で分枝の手がかりを失う)。`o`: 元の問題に「費用を移すと費用 ≥ 0 の列の費用が負になる」
  整数列シングルトンがあるときだけ、支配される 0-1 列の固定を前処理の前に先にかける (air03 は INTSING の後では費用が負になって固定が 2297 → 160 本に減り
  1.3 倍遅くなった)。P 58 問・M 32 問の前処理で `o` が働く (固定を残す) のは air03 だけ。
- 結果 (4 スレッド): M 37 問 (600 秒、種 1〜3、traininstance6 は 16 種・rocI-4-11 と supportcase33 は 8 種) SGM **−7.1% (区間 −15.2%〜+1.7%)**、
  解けた 72 → 71 (traininstance6 −2: 種 1〜8 で 4 → 2、種 9〜16 で 6 → 6、rocI-4-11 +1)、全種で 1.25 倍超なし。neos-1445765 0.20 倍、
  supportcase33 0.67 倍、piperout-27 0.77 倍、mushroom-best 0.76 倍。P 58 問 (60 秒、種 1〜3、air03 は 10 種) SGM −0.9% (区間 −3.0%〜+1.3%)、
  解けた 144 → 144、全種で 1.25 倍超なし (hypothyroid-k1 0.60 倍、eil33-2 0.88 倍)。
- 確かめ: cargo test 411 通過・0 失敗、fuzz_intsing 300・fuzz 7 本 (既定のまま) で bad 0。P の 6 問 (air03・hypothyroid-k1・eil33-2・nw04・graph20-20-1rand・30n20b8) で
  既定の前処理が `=1go` と同じ (`=0` とは違う) ことを確かめた。
- 記録: analysis/slowm_20261119/README.md §11〜§13。

## 2026-11-20: 根のカットのループの整数刻みの停滞の打ち切りを 3 巡 → 5 巡にする (ENOMOTO_T_MIP_CUT_INTOBJ_STALL=5 を既定に、採用)

- 既定にした: `ENOMOTO_T_MIP_CUT_INTOBJ_STALL` の既定 3 → 5 (戻すのは `=3`)。目的値が整数刻みの問題で、外側の根のカットのループの下界が一度上がった後に
  まったく動かない巡がこの回数続いたら止める規則の、待つ巡数。neos-3381206-awhea (1 スレッド) は外側の根で巡 19〜23 の 5 巡 445.67 のまま動かず、
  巡 24 から 452 台へ跳ねる。3 巡では跳ねる前に止まり 30.7 秒・2319 ノード、5 巡では根で解けて 3.5 秒 (SCIP は 17 巡で 451.6)。
- 結果 (4 スレッド): M (打ち切りが外側の根で働く Mittelmann の 17 問、`scan_st.py` で 186 問から数えた、種 1・2・600 秒) SGM **−8.6% (区間 −25.0%〜+11.3%)**、
  解けた 21 → 22 (comp07-2idx)、全種で 1.25 倍超の遅れなし。両方時間切れの回の暫定解は 7 対 1 で良い。区間の上端は基準 (+5%) を越えるが、
  種で向きが割れる 5 問 (n2seq36q・neos-1456979・rocI-4-11・supportcase33・sp150x300d) の揺れによるもので、利用者の方針 (運で遅くなるなら採用) で採る。
  P (58 問 × 種 1〜3・60 秒) SGM −0.3% (区間 −2.1%〜+1.5%)、解けた 138 → 138。
- 確かめ: cargo test 413 通過・0 失敗。
- 記録: analysis/slowm_20261119/README.md §4・§16。

## 2026-11-20: 詰め込みの行に入る対合の多い対称性の成分を対合ごとの静的な orbisack で扱う ENOMOTO_MIP_SYM_PPLEX を既定にする (採用)

- 問題: cod105 を既定は 4 スレッド 156 秒・1 スレッド 242 秒 (根の下界 −18.29)、SCIP 10 は 1 スレッド 41〜64 秒 (根 −13.53)。SCIP の決め手は SST でも
  対称性の制約でもなく、prop_symmetry.c の `componentPackingPartitioningOrbisackUpgrade` (詰め込み・分割の orbisack への格上げ) とその後のプロービング
  (1024 → 472 列。プロービングを切ると根は −18.2 のまま)。当方は同じ 11 本の生成元を見つけるが、完全オービトープでないので orbital fixing で扱い、
  根では何も固定しない (analysis/scipsym_20261120 1・2 節)。
- 直し `ENOMOTO_MIP_SYM_PPLEX` (既定、`=0` で以前の形、`src/mip/symmetry.rs` の `packing_orbisacks`): 生成元の成分ごとに、生成元と生成元の対合の組から
  作った新しい対合 (可換なら `p q`、そうでなければ `p q p`・`q p q`、100 本まで) のうち「0-1 列の対合で、各 2-巡回が共通の詰め込みの行に入る」ものが
  半分以上なら (SCIP と同じ 1 つの条件)、その成分を対合ごとの 2 列の静的な詰め込みオービトープ (= 列の番号の順の lex-leader `x >=_lex σ(x)`) だけで扱う。
  既存の静的なオービトープの道 (根の固定・ORBPP_REPROBE・木の静的な orbitopal fixing) に載せ、成分の生成元は orbital fixing から外す。
  ヒューリスティクスの解の並べ替えは orbisack が列を共有するので変わらなくなるまで繰り返す (毎回辞書式で真に増える)。サブ MIP では使わない。
- 効き目: cod105 は 66 本の orbisack → 自由な 0-1 列 1005 → 175、根の LP で最適値 −12、0 ノード。P・M の 203 問で働くのは 6 問
  (physiciansched6-2・cod105・brazil3・mzzv11・glass4・nursesched-sprint02)、ほかは道筋が変わらない。
- 計測 (比は pplex / def、analysis/scipsym_20261120 8・9 節):
  - P (MIPLIB の 58 問 × 種 1〜3、60 秒・4 スレッド): **+0.7% [−2.3%, +3.7%]**、食い違い 0、解けた数 138 → 136 (落ちた 10teams・neos5 は PPLEX の働かない
    問題で、1 スレッドでは道筋が一致する 4 スレッドの揺れ)。physiciansched6-2 は 0.84。
  - M (働く 5 問 × 種 1・2、600 秒): 4 スレッド **−47.5% [−83.2%, +8.8%]**、1 スレッド **−46.3% [−83.3%, −0.8%]**、解けた数は同じ、食い違い 0。
    cod105 は 4 スレッド 134.7・154.8 → 21.8・25.3 秒、1 スレッド 190.2・245.0 → 32.6・37.9 秒。全種で 1.25 倍超遅い問題なし。
- 確かめ: cargo test 414 通過 (Q3 の総当たりの単体テストを含む)。fuzz (`fuzz_pplex.py` = 符号の型のケーリーグラフ・巡回グラフの最大独立集合と割り当て、
  `mip_fuzz_symmetric`・`mip_fuzz_vs_highs`) で bad 0。試作の版で格上げした求解 663 回、既定化した版 (環境変数なし) で 325 回。
- 残り: cod105 の 1 スレッドの残り約 30 秒は、対称性より前の「LP による固定」の最初の LP (1024 行で 1025 反復に 31〜36 秒、SCIP は同じ LP を 4.8 秒)。

## 2026-11-20: 衝突の重みを衝突の多さで連続に上げる cwrh0 (ENOMOTO_MIP_CONFLICT_WEIGHT_RAMP=0.1・_RAMP_HCS・ENOMOTO_MIP_LIT_EXPLAIN=sig) を既定にする (採用)

- 既定にした (戻すのはそれぞれ `=0`。3 つとも `=0` で以前の既定と同じ道筋):
  - `ENOMOTO_MIP_CONFLICT_WEIGHT_RAMP` (既定 0.1): 分枝のスコアの衝突の項の重みを w × σ((r̄ − 0.69) / 0.1) にする。
    r̄ は 200 ノードの窓ごとの「作った衝突 / ノード」の移動平均で、衝突をよく作る問題ほど衝突を分枝に使う。部分 MIP では上げない。
  - `_RAMP_HCS`: 衝突スコアを HiGHS 式 (説明に使った列を全部上げる) にする。
  - `ENOMOTO_MIP_LIT_EXPLAIN=sig`: リテラルの衝突で締めた変更を衝突解析で遡る。回数は解析ごとに round(16σ) までに抑える。
  - 試作 `ENOMOTO_MIP_CONFLICT_WEIGHT_DYN` を指定したときは、既定の RAMP は入れない。
- 結果 (4 スレッド、比は cwrh0 / def):
  - P (MIPLIB の 58 問 × 種 1〜3、60 秒): **−1.5% [−7.5%, +2.5%]**、解けた数 139 → 139。noswot 0.31。
  - M (Mittelmann の 48 問 × 種 1・2、600 秒): **−6.4% [−13.2%, +0.8%]**、解けた数 77 → 78。
  - M で全種で遅かった 3 問に種 3〜8 を足すと、遅れは運だった:
    - neos-933966: 8 種で 1.03。def 自体が 1 スレッドで再現せず、数百ノードの道と数千ノードの道に二分される。
    - snp-02-004-104: 8 種で 1.02。
    - neos5: 8 種で 1.13。衝突は少ないが残りの重みで道筋がぶれ、+5〜10% の小さな実の損がある。
  - 速い側は、衝突の多い問題が種を足しても速い: mcsched 8 種すべてで 0.54〜0.80、rocI-4-11 0.77。
  - 片方だけ解けた組の差し引きはほぼ 0。間違った答えは 0。
- 確かめ: cargo test 414 通過。fuzz 11 本 (fuzz_tiny・mip_fuzz_vs_highs 4/1 スレッド・fuzz_objint・fuzz_slack・fuzz_cutconf・mip_fuzz_symmetric) は既定のまま bad 0。
  widden の 1 スレッドは種 1 だけ再現して時間切れになる (暫定解は最適値)。種 2〜5 は 51〜73 秒で、以前の形の種 5 (236 秒) と同じく運の型の遅れ。
- 記録: analysis/p2inf_20261119/README.md 5〜8 節 (8.4・8.5 節が採否と確かめ)。

## 2026-11-20: 実行可能性問題の早めの探索の Local-MIP で連鎖の手を使わず (FEAS_EARLY_LMIP_NO_CHAIN)、解なしならやり直し FJ を省く (FEAS_NORETRY) を既定にする (採用)

- 問題: fhnw-binpack4-4 (実行不能、目的が全て 0) は SCIP 10 が 12 秒、当方は 4 スレッド 108.5 秒・1 スレッド 393.6 秒。4 スレッドは前処理の早めの
  FJ/Local-MIP 60 秒と根の後のやり直し FJ 30 秒が解のないまま上限を使い (木は 17 秒)、1 スレッドは Local-MIP の連鎖の手が 1 手で重く、手間 (ticks) の数えが
  実時間の約 1/7 なので、手間 60・30 秒の上限が実時間 173・121 秒になっていた (analysis/rootlp_20261120 の 1 節)。
- 直し (どちらも目的が全て 0 の問題だけに働く。戻すのはそれぞれ `=0`):
  - `ENOMOTO_MIP_FEAS_EARLY_LMIP_NO_CHAIN` (既定 1、以前は診断用): 早めの探索 (と根の後のやり直し) の Local-MIP で連鎖の手を使わない。
    連鎖なしの方が解ける問題でも速い (fhnw-binpack4-48 は 1 スレッド 51 → 0.2 秒、krka 2.8 → 0.5 秒、lectsched-1 は 4 スレッド 17.8 → 10.8 秒)。
  - `ENOMOTO_MIP_FEAS_NORETRY` (新規、既定 1): 早めの探索 (最初の 1 回) が解なしで上限まで回ったら、根の後のやり直し FJ (`robust_fj_retry`) を回さない。
    閾値は無い。hang_20261117 の F でも、やり直しが解を見つけた記録は無い。
- 計測 (F = 目的が全て 0 の 11 問 × 種 1〜3 × 600 秒、両方を合わせた ncnr / def): 4 スレッド 17/17・**−24.9% [−39.2%, −7.2%]**、
  1 スレッド 15/15・**−71.2% [−92.0%, −27.4%]**、全種で遅い問題なし。目的が 0 でない問題には働かない (`fj_feas_extend` の条件)。
- 確かめ: cargo test 419 通過、fuzz (fuzz_tiny 0/400・mip_fuzz_vs_highs 0/300・fuzz_objint 0/1000・fuzz_slack 0/1000) で誤答 0。
- 残り (別件): 連鎖の手の手間の数え方 (実時間の約 1/7) の直しは、手間で数える他の所の振る舞いを広く変えるので入れていない (analysis/rootlp_20261120 の 5 節)。

## 2026-11-20: 根の Pump・ダイビングの LP 反復の予算を、それまでの LP の反復の割合にする ENOMOTO_MIP_RHBUDGET を既定にする (採用)

- 問題: 暫定解の無い根の Pump と 3 つのダイビングは「根の LP の反復の 4 倍 + 4000」を共有していた (`ENOMOTO_MIP_RHEUR` の `b`・`s`)。根の LP が重い問題では
  そのまま秒が膨らむ。P・M の 203 問の走査 (根だけ・1 スレッド) で、Pump・ダイビングが回ったのは 36 問・計 1180 秒で改善は 1 回、
  秒の大半は根の LP が 60 秒を超える 4 問 (wolgan 346・crypt obj16 270・obj14 255・rail01 98 秒) だった (analysis/rootlp_20261120 の 4 節)。
- 直し `ENOMOTO_MIP_RHBUDGET` (既定 1、`=0` で以前の共有の予算): Pump・ダイビング 1 本の予算を「この求解でここまでに使った LP の反復 (根の LP と根のカット) ×
  割合 + 1000」にする。割合は SCIP の既定と同じ数 (ダイビング 0.05、Pump 0.01。`ENOMOTO_T_MIP_RHBUDGET_DIVE_Q`・`_PUMP_Q`・`_OFS`)。`RHEUR` の `e` はそのまま。
  wolgan は根の Pump・ダイビング 346 → 28 秒、crypt obj14 255 → 44 秒。
- 計測 (rhb / def): P (58 問 × 種 1〜3、60 秒・4 スレッド) 138/138・**−2.4% [−6.1%, +1.1%]**、全種で遅い問題なし。
  M (根で Pump・ダイビングが回る 32 問 × 種 1・2、600 秒・4 スレッド) 14/14・+18.8% [−10.4%, +60.2%] (どちらかが解けた 10 問)。
  全種で遅く見えた neos859080 は、1 スレッドでは既定とノード数まで一致する同じ計算で、4 スレッドの 10 対では遅い 6・速い 4 の揺れ (同 6 節)。
  時間切れの組は rhb の下界が良い例が多い。
- 確かめ: cargo test 419 通過、fuzz で誤答 0 (上と同じ回)。

## 2026-11-20: 最初の LP の前に VB01 の解と pseudoobj の固定をかける ENOMOTO_MIP_VBCLQ=e を既定にする (採用)

- 既定にした (戻すのは `ENOMOTO_MIP_VBCLQ=0`。以前の既定と同じ道筋)。
- 置き場所の規則: LP を使わない発見法とその解による固定は、各求解の最初の LP の直前に 1 回回す。
  - 最初の求解では、前処理の LP による固定 (lp_probe) の直前。
  - それ以外 (再スタートの後・lp_probe のない道) では、根の LP の直前。
- 中身:
  - VB01: SCIP-VB の `vbounds01_on_problem`。衝突グラフの含意を位相順に固定・伝播して解を探す (SCIP の heur_vbounds の形)。
  - pseudoobj (`vbclq::pseudoobj`): その解の値を上限にし、文字を真にしたときの目的の損 (自分 + クリークで偽になる列) が余裕を超える
    0-1 列を固定する。伝播はせず、手間は辺の数に比例する。SCIP の pseudoobj の propuseimplics に当たる。
  - 固定したら前処理をかけ直してから lp_probe を回す。
  - 守り:
    - かけ直しが実行不能と言ったら固定を捨てる (許容誤差の内の解の値で厳密な点が消える場合)。
    - 解の値に目的の最小値が届けば、最適と証明済みとして、前処理の残りと木を飛ばす。
    - 前処理後の問題で外れた解は、元の問題の空間に戻して、外側の答えの候補と打ち切り値にする (暫定解を捨てない)。
- 発端: hypothyroid-k1 で SCIP (11.5 秒) より遅い (28.5 秒)。SCIP の決め手は and 制約・gate extraction ではなかった。
  - vbounds の発見法が最初の LP の前に解を出し、pseudoobj と行の伝播で 1318 列を固定していた。
  - 当方の同じ形で、hypothyroid-k1 は 4 スレッド 9.8 → 1.0 秒。
- 結果 (4 スレッド、比は vbce / def):
  - P (MIPLIB の 58 問 × 種 1〜3、60 秒): **−5.3% [−13.6%, +0.9%]**、解けた数 136 → 137、全種で 1.25 倍超遅い問題なし。
    hypothyroid-k1 0.18・10teams 0.54。neos-860300 1.24 (1.26・1.26・1.20)。neos-860300 は再スタートの後の 1〜3 列の固定で道筋が分かれた。
  - M (e が働きうる 43 問 × 種 1・2、600 秒): **−6.0% [−30.2%, +21.6%]**、解けた数 33 → 36 (直す前の版)。
    - decomp2 2.22 は、最適と証明済みの解の後の前処理が重かったもの。打ち切りの直しで 1.5 秒になり、def の 1.8〜2.0 秒より速い。
    - fastxgemm-n2r6s0t2 1.70 は、e が何もしない問題の 4 スレッドの揺れ (1 スレッドでノード数まで同じ)。
    - n2seq36q 0.17。
  - 試して採らなかった形:
    - `VBCLQ=l` (lp_probe を省く): ns1116954 6.2 倍・neos8 2.8 倍。
    - 根の前の VB01 (`VB01=b`)・長い行のクリーク (`VB01=c`): 早い暫定解の後の再スタートの費用で nw04 2.3〜2.5 倍。
- 確かめ:
  - cargo test 419 通過。
  - fuzz は analysis/scipgate_20261120/fuzz.sh の 7 本。fuzz_eopt (最適で打ち切る道を 2000 問で 178 回通す) を含め、既定で bad 0。
  - 根の前の道だけで回す診断 `VBCLQ=eR` でも 6 本 bad 0 (固定 388 回)。
- 記録: analysis/scipgate_20261120/README.md (1〜16 節)。

## 2026-11-20: 再スタートで固定済みの列を落とす ENOMOTO_MIP_RESTART_DROP_FIXED と、プロービングで止めの合図を細かく見る ENOMOTO_MIP_PRESOLVE_STOP_FINE を既定にする (採用)

- 既定にした (戻すのはそれぞれ `=0`。両方 `=0` で以前の既定と同じ道筋):
  - `ENOMOTO_MIP_RESTART_DROP_FIXED`: 再スタートで渡す問題から、大域的に固定された列を落として番号を詰める (固定の値は行の両辺と目的の定数へ)。
    暫定解・プールのカット・根の LP の基底と解・`SYM_ORIG` も写し、解は元の番号へ戻す。木の中の再スタートの pseudocost・含意・対称性の生成元が
    渡されるときは詰めない。再スタートの判定の分母 (全部の整数列) は詰める前の数のまま (`restart_nint_base`。詰めた数にすると続けて再スタートしやすい)。
    nw04 (TPRE=pl): 87482 → 1842 列、非零 100 万 → 2.6 万、根の基底も合う (40 行中 39 行)。
  - `ENOMOTO_MIP_PRESOLVE_STOP_FINE`: プロービング (と同値な組の巡) で止めの合図を候補ごとに見て、`ENOMOTO_MIP_PREPAR` の窓 (rayon のスレッド) にも
    合図と前処理の期限を渡す。前は 16 候補ごとで、窓のスレッドは合図も期限も受け継がず、nw04 の再スタートの後の FJ のスレッド (FJ_P3 の前処理) を
    主が 4.6〜4.9 秒待っていた (0.6 秒になる)。
  - 試作 (a) `ENOMOTO_MIP_RESTART_DENSE_POOL` (自由な列の非零が問題の行の平均より多いカットをプールへ) は、再スタートの起きる 9 問で +17.9% の害があり落とした。
- 結果 (4 スレッド、比は cb / def): P (MIPLIB の 58 問 × 種 1〜3、60 秒) **+0.5% [−2.0%, +3.0%]**、解けた数 138 → 137 (片方だけは時間の揺れ)。
  M (Mittelmann の 46 問 × 種 1・2、600 秒) **−5.4% [−22.6%, +13.8%]**、解けた数 9 → 10、全種で遅い問題なし、食い違い 0。
  nw04 の TPRE=pl で再スタートする種は def の 2 倍 → 1.4 倍。
- 確かめ: cargo test 419 通過。fuzz (mip_fuzz_vs_highs 300、再スタートの閾値 0 で mip_fuzz_vs_highs 300・1000・mip_fuzz_symmetric 300・mip_fuzz_fixed_charge 200) で bad 0。
- 記録: analysis/objtarget_20261119/README.md 10 節。

## 2026-11-21: 1 スレッドで同じ種の結果を再現させる ENOMOTO_MIP_TIMEDEP=b と ENOMOTO_MIP_DET1T=onil を既定にする (採用)

- 既定にした (戻すのは `ENOMOTO_MIP_TIMEDEP=0 ENOMOTO_MIP_DET1T=0`。それぞれの文字は値に書いたものだけ効く):
  - `ENOMOTO_MIP_TIMEDEP` の `b`: 割合で決める量 (サブ MIP の手間の予算など) の基準を、前処理の後の残り時間 (壁時計) でなく元の時間上限にする。
    ほかの文字 (`w` など) を指定すると `b` は外れるので、続けて使うなら `bw` のように足す。
  - `ENOMOTO_MIP_DET1T` の `o`: 根のカットのループの乱択丸め (OBJPROBE `r`) の枠を、壁時計の秒でなく手間で数える。
  - `n`: 手間の期限の中で解くサブ MIP (木の大近傍探索) の時間の上限を 10 倍の安全網にする (壁時計で先に止まっていた)。
  - `i`: 根の interior rounding の予算を手間で数え、内点法の反復も KKT の分解の演算数で手間の期限まで (壁時計は 10 倍の安全網)。
    内点法の手間はスレッドの手間の合計には足さない (足すと後のサブ MIP の予算が変わり、rout の種 2 が 1.4 倍になった)。
  - `l`: ノードの LP の 1 回の上限 (平均の 50 倍・最低 0.5 秒) を手間で数える (cvs16r128-89 は 0.5 秒の上限で回ごとに違う反復で止まっていた)。
- 結果:
  - 再現性 (P の 58 問、1 スレッド・種 1・60 秒、2 回の記録 (ノードの LP の列) と結果の一致): 既定 54 / 58 → **58 / 58** (`RAYON_NUM_THREADS=1` なし)。
  - 費用 (P の 58 問 × 種 1〜3、60 秒、比は bonil / def): 4 スレッド **−0.1% [−1.4%, +1.3%]**、解けた 138 → 138。
    1 スレッド **+0.3% [−0.4%, +1.0%]**、解けた 123 → 121 (timtab1 の種 2・3。`i` の直しの前の版で、直した版では解ける)。全種で 1.25 倍超の遅れなし。
- 確かめ: cargo test 419 通過。fuzz (analysis/slowm_20261119/fuzz.sh の 7 本) bad 0。
- 記録: analysis/det1t_20261120/README.md、analysis/slowm_20261119/README.md 18 節 (DT の計測)。

## 2026-11-21: 誤ったカットを防ぐ finish_cut の 2 つの直し (CUT_SMALL_FLOOR・FINISH_CANCEL)、引き継ぎの鎖の共有 (INHPOOL)、集約行を流して作る分離 (SEP_TAB_STREAM) を既定にする (採用)

- 既定にした (どれも `=0` で以前の動きに戻る):
  - `ENOMOTO_MIP_CUT_SMALL_FLOOR` (6a6cc51ba): finish_cut の小さい係数の吸収の閾値を 1e-4 × max(最大係数, 1e-3) にする (HiGHS の postprocessCut と同じ)。
  - `ENOMOTO_MIP_FINISH_CANCEL` (63e236dba・3253b6aab): 行の活動の変数を展開して打ち消し合った残り (打ち消す前の大きさの 1e-9 倍以下) を 0 にする。
    この 2 つがないと、GEN_OLD + LIFTED_COVER で 1e-9〜2.2e-16 の残りが係数 1 に拡大され、誤ったカット (x35 + x37 ≤ 1 など) で 4 問 (widden・rocI-4-11・milo・istanbul) が誤答した
    (analysis/rootgap_20261121/README.md 8 節)。
  - `ENOMOTO_MIP_INHPOOL` (a781007d4): 被約費用の固定の引き継ぎの鎖を共有の待ち行列でも Arc で共有する (n3div36 の 4 スレッドの RSS 5553 → 1347 MB)。
  - `ENOMOTO_MIP_SEP_TAB_STREAM` (5c4f5260d): tableau 行の分離で、集約行を全部作ってから配るのでなく、1 行ずつ作って作業のスレッドに流し、予算に届いたら後ろの行は作らない
    (rail01 の最大 RSS 6011 → 4052 MB、根の分離 573 回中 572 回で候補がビット単位で同じ)。
- 結果 (4 スレッド、P = MIPLIB の 58 問 × 種 1〜3、60 秒、比は 直しあり / なし):
  - CUT_SMALL_FLOOR + FINISH_CANCEL: **−0.2% [−1.2%, +0.7%]**、解けた 138 → 138、全種で 1.25 倍超の遅れなし (analysis/cutfloor_20261121/README.md 3 節)。
  - INHPOOL: **+2.3% [−0.2%, +4.9%]**、解けた 138 → 139。noswot が全種で遅く見えたが、種 1〜10 × 2 回で 0.836 [0.62, 1.12]、10teams は種 1〜16 × 2 回で 0.987 [0.71, 1.37] で、4 スレッドの揺れ
    (1 スレッドではノード数も同じ。analysis/inhpool_20261121/README.md)。
  - SEP_TAB_STREAM: **−1.2% [−3.1%, +0.6%]**、解けた 137 → 138、全種で 1.25 倍超の遅れなし。最大 RSS は P では 0.997 倍 (大きな問題を含まない)。M は計測中
    (analysis/candmem_20261121/README.md 4 節)。
- 確かめ: cargo test 419 通過。fuzz (analysis/slowm_20261119/fuzz.sh の 7 本) bad 0。

## 2026-11-21: 再スタート後の根の LP が解けないとき、持ち込んだカットの行を除いて解き直す ENOMOTO_MIP_RESTART_LPFAIL_NOCUTS を既定にする (採用)

- 既定にした (2a3342c9f、`=0` で以前の動きに戻る): カットを問題の行として持ち込んだ再スタートの後、根の LP が二段解法でも内点法でも解けず NotSolved になったとき、
  持ち込んだカットの行を除いた問題を残りの時間で解き直す。カットは大域的に成り立つので、解の集合は変わらない。暫定解は引き継ぐ。新しい閾値はない。
- 原因: ab72-40-100 (4 スレッド) で、再スタートで持ち込んだ密なカット 4 本 (非零 4300〜4560、係数 1e-4〜1) と目的の係数 (9e4〜4.2e9) が合わさって双対値が大きくなりすぎ、
  基底なしの根の LP が解けず 150 秒前後で not_solved で止まっていた (HiGHS 1.15.1 も同じ LP で excessive dual values)。
- 結果: ab72-40-100 (4 スレッド、300 秒、種 1・2) で、カットを除いた根の LP が 1.9 秒で最適になり木に入る (時間切れ、暫定解 -11125278708、下界 -11516878171)。
  解けない場合にしか動かないので、広い計測は省いた。
- 確かめ: cargo test 419 通過。fuzz 7 本 bad 0。
- 記録: analysis/ab72_20261121/README.md。

## 2026-11-21: sub-MIP の前処理の実行不能判定の許容誤差を可能性の許容誤差に揃える ENOMOTO_MIP_SUBMIP_FEASTOL を既定にする (採用)

- 既定にした (d0a9eea36、`=0` で以前の動きに戻る): sub-MIP を解いている間だけ、前処理の実行不能判定の許容誤差を max(従来値, 既存の FEASTOL = 1e-6) にする。新しい閾値はない。
- 原因: momentum1 で、外側の前処理の集約と伝播が連続列に 2e-9 前後の下限を付け、root reduced cost・locks の sub-MIP がそこに固定すると、
  sub-MIP の前処理が最小活動 2e-9 を PROPAGATE_EPS (1e-9) と比べて 0.003 秒で Infeasible と判定していた (書き出した sub-MIP を SCIP で解くと 115670)。
- 結果:
  - momentum1 (4 スレッド、600 秒、種 1〜4): 最終の暫定解 527463・193178・218955・347586 → 173337・154070・154136・154135、最初の改善は 399〜545 秒 (種 1 はなし) → 43〜51 秒。
  - P (MIPLIB の 58 問 × 種 1〜3、4 スレッド、60 秒、比は def / sft0): **+0.5% [−0.8%, +1.8%]**、解けた 137 → 136、全種で 1.25 倍超の遅れなし。
    差の 1 (neos5 種 2) は、種 1〜10 × 2 回で解けた数 18 / 18・幾何平均 43.5 / 43.6 秒の揺れ。
  - sorrell3・kakapo の sub-MIP の Infeasible は直しの有無で変わらない本当の実行不能。確かめた範囲で 1e-9 級の誤判定は momentum1 だけ。
- 確かめ: cargo test 419 通過。fuzz 7 本 bad 0。
- 記録: analysis/primalgap_20261121/README.md 6〜8 節。

## 2026-11-21: 双対証明・カットプールの理由も説明する衝突解析 ENOMOTO_MIP_CONFLICT_PROOF_EXPLAIN (pe) を既定にする (採用)

- 既定にした (`=0` で切る。以前は値に関わらず指定するだけで有効だったのを、`=0` で切れる形に揃えた): 衝突解析で、双対証明で締めた境界の変更を証明の行から、
  カットプールの伝播で締めた変更をカットの写しから説明して遡る (HiGHS の explainBoundChange と同じ考え)。
- 前提の直し (a4c80c052): pe のときプールのカットごとの写しの番号を初回だけ表引きして `pool_arena` に覚える。結果は変えない
  (1 スレッド・5000 ノード上限の 7 問で状態・ノード・目的値・下界・統計の行が一致)。候補 1 本あたり 310〜330 ns → 149〜174 ns (既定 151〜181 ns)。
- 結果:
  - M (Mittelmann、4 スレッド、600 秒): pe / def **0.991 [0.964, 1.018]**、解けた 97 → 98 (analysis/slowm_20261119/README.md 19 節)。
    全種で 1.25 倍超だった supportcase26 は、直しの後 0.94・1.03・1.04 (analysis/sc26pe_20261121/README.md 5・6 節)。
  - 1 スレッドの supportcase26 は 1 ノードあたり def の 1.3 倍 (道筋の違いによる LP 反復の差) が残る。
- 確かめ: cargo test 419 通過 (既定 = pe)。fuzz (rootgap の 7 本を pe つき) bad 0。

## 2026-11-21: 大きな LP の根の手間を詰める 3 つ (CUTSEL_PROBE_FIT・ROOTLP3=e・ROOTCAP=k) を既定にする (採用)

- 既定にした (環境変数が未設定のとき `ENOMOTO_MIP_CUTSEL_PROBE_FIT=1`・`ENOMOTO_MIP_ROOTLP3=e`・`ENOMOTO_MIP_ROOTCAP=k` と同じ。新しい閾値はない):
  - fit (`CUTSEL_PROBE_FIT`): カットの選び方の比べを時間の予算に収める。根の LP の秒が予算の半分を超えるなら比べない (`p`)、比べの中の LP の期限を比べの期限で切る (`d`)。
  - r3e (`ROOTLP3=e`): 再スタートの後の根で、渡す基底が特異なら捨てて基底なしの同時実行で解く。特異でなくても、出発の主実行不能な基底変数の数が
    最初の根の LP を基底なしで解いた反復以上なら捨てる。最初の根では特異でも捨てない (f2865d276 の直し)。
  - rck (`ROOTCAP=k`): 根の LP の秒 T が時間の上限の 2% を超える問題だけ、根のヒューリスティクスの全体を max(0.05 × 時間の上限, 2T)、1 本を max(1 秒, 0.02 × 時間の上限, T)
    で打ち切り、interior rounding は T が予算を超えるなら始めない (632b587b9 の直しで、根の LP の軽い問題には上限をかけない)。
- 原因 (analysis/biglp_20261121 7 節): rail01 はカットの選び方の比べが予算 16〜30 秒に対して 27〜53 秒使っていた。sing44 は再スタートの後の根の LP が特異な基底から
  全スラックの 1 本に落ちて 50 秒。sorrell3 は根のヒューリスティクスに 229 秒 (interior rounding だけで 72 秒) かけて木に入るのが遅れていた。
- 結果 (fix = 3 つ全部、比は fix / def):
  - P (MIPLIB の 58 問 × 種 1〜3、4 スレッド、60 秒): **0.989 [0.976, 1.003]**、解けた 136 → 138、全種で 1.25 倍超の遅れなし (README 7.8 節)。
  - M (Mittelmann 186 問 × 種 1、4 スレッド、600 秒): **0.982 [0.957, 1.007]**、解けた 96 → 99、最適値の食い違い 0 (README 7.9 節)。
  - 全種の遅れの確かめ: M で 1.25 倍超の 9 問を種 2・3 で回し直すと、3 種とも遅いのは fastxgemm-n2r6s0t2 だけ。これは 3 つのどれも働かず (ログに行なし)、
    種 1 × 4 回では def 31.8 秒・fix 29.6 秒で再現しない揺れ。neos-933966 (3.05・0.32・2.71)・neos-1171448 (2.55・0.03・1.58) は種で向きが変わる (README 7.10 節)。
  - r3e の直し (f2865d276): neos-933966・neos-1171448 で r3e が最初の根 (LP プロービングの基底) の特異な基底を捨てて根の頂点を変えていたので、捨てるのを
    再スタートの後の根だけにした。直し後は最初の根が def と同じ。sing44 の再スタートの後の根の LP は 50.3 → 35.9 秒のまま。
  - 個別: rail01 は比べを飛ばして根の LP の後からカットのループの終わりまで 254 → 233 秒。sorrell3 は根のヒューリスティクス約 190 → 58 秒、木に入るのが約 140 秒早く、
    ノード 2〜3 倍 (README 7.7 節)。
- 確かめ: cargo test 419 通過 (既定)。fuzz 7 本 (analysis/biglp_20261121/adopt/fuzz.sh) bad 0。変更前のビルド + 3 つの環境変数と新しい既定のビルドで、1 スレッドの
  7 問 (mas76・noswot・timtab1・rail01 の根・sorrell3・10teams・neos-933966) の状態・目的値・下界・試作の行が一致し、ノードも一致
  (時間切れの 10teams・neos-933966 はノードが止めた時刻で決まるので、ノードの上限で止めた回で一致。analysis/biglp_20261121/README.md 7.11 節)。
- 戻し方: `ENOMOTO_MIP_CUTSEL_PROBE_FIT=0`・`ENOMOTO_MIP_ROOTLP3=0`・`ENOMOTO_MIP_ROOTCAP=0` (どれも `off` も可)。明示した値はこれまでどおりその値で動く
  (例 `ENOMOTO_MIP_ROOTCAP=h` は従来の `h` だけ、`ENOMOTO_MIP_ROOTLP3=s` は `s` だけ)。
- 記録: analysis/biglp_20261121/README.md 7 節。

## 2026-11-21: 列の少ない (MIN_COLS 未満の) パッキング・分割のオービトープを、REPROBE で固定が増えるときだけ静的に扱う ENOMOTO_MIP_ORBPP=cond を既定にする (採用)

- 既定にした: `ENOMOTO_MIP_ORBPP` の未設定 (`=cond`)。
  - 既定の ORBPP (列が `ENOMOTO_T_MIP_ORBPP_MIN_COLS`=10 以上のオービトープだけ静的、2026-11-18) と REPROBE の後に、もう一段の扱いを足す。
  - 対象は、列が 10 未満で静的の条件 (0-1・局所でない・パッキング/分割の行が過半かつ 3 行以上) を満たすオービトープ。
  - 問題の写しでそれらを静的に固定し (x_{i,c}=0, c>i)、REPROBE (行の伝播・オービトープの固定・プロービング) をかける。
  - 比べのため、静的にしない写しにも同じ REPROBE をかける。静的にした写しでだけ固定される列 (静的固定そのものは除く) が 1 列でもあれば
    静的にした写しを採る。0 なら捨てて動的のまま (以前の既定と同じ問題・オービトープ)。閾値はない。
- 戻し方:
  - `ENOMOTO_MIP_ORBPP=1` (cond 以外の値): 以前の既定 (10 列以上だけ静的、小さいものは動的)。
  - `ENOMOTO_MIP_ORBPP=0`: ORBPP を全て使わない (以前と同じ)。
  - 列の下限を変える `ENOMOTO_T_MIP_ORBPP_MIN_COLS=3` (以前の「mc3」) は、`ENOMOTO_MIP_ORBPP=1` と一緒に使うと、3 列以上を条件なしで静的にする以前の形になる。
- 経緯 (analysis/orbpp_20261121/README.md): 下限を 3 にすると misc07 (79x3) は 2.3〜2.6 倍速く、neos-911970 (35x3 が 6 つと 35x6) は 1.7〜2.7 倍遅い。
  - neos-911970 は静的固定から REPROBE で固定が 1 つも増えない (根の LP 解もほぼ静的な代表の形)。それでいて、木の動的な固定と分岐の誘導を失う。
  - misc07 は静的固定 1 列から、プロービング 43 列・オービトープ 2 列の固定が出て、根の限界が 1425 → 1559 に上がる。
  - 構造による条件 (オービトープが 1 つ・分割行・費用・根の LP 解を切るか) では、この 2 問を分けられなかった。
- 根拠 (4 スレッド):

  | 組 | 規模 | SGM cond/既定 (95% 区間) | 解けた数 既定 / cond | 判断を下した問題 |
  |---|---|---|---|---|
  | P | 58 問 × 種 1〜3・60 秒 | 0.997 (0.987〜1.008) | 138 / 138 | misc07 (静的)・neos-911970 (動的に戻す) |
  | M | 186 問 × 種 1・600 秒 | 0.998 (0.973〜1.023) | 100 / 100 | brazil3・supportcase18 (静的)・neos-911970 (動的に戻す) |
  | 集めた 13 問 + 2 問 | 種 1・2・300 秒 | 勝/負/分 17/5/8 (mc3 は 17/6/7) | | 11 問静的・4 問動的に戻す |

  - misc07: ノード 6217・9814・6042 → 2184・1867・2003 (P)。1 スレッドでは 12054 → 3977。
  - ab67-40-100: 既定は 300 秒で時間切れ → cond は 161・165 秒。ab51-40-100 は両種で暫定解が良い。brazil3 (M) は暫定解 283 → 230。
  - 全種で 1.25 倍超遅い問題 (P 0 問、M 11 問) は、どれも判断を下さない問題 (既定と同じ計算) で、4 スレッドの揺れ。
- 確かめ:
  - 1 スレッドで misc07・neos-911970・brazil3 が、変更前 + `ENOMOTO_MIP_ORBPP=cond` と新しい既定で一致した (ノード・目的値・判断の行。brazil3 は時間切れなのでノードは除く)。
  - cargo test・fuzz (mip_fuzz_symmetric 600・fuzz_tiny 400・mip_fuzz_vs_highs 300) は bad 0 (analysis/orbpp_20261121/checks/)。

## 2026-11-22: CMIR の f0 (右辺 / δ の小数部) の決め打ちの上限を外す ENOMOTO_MIP_CMIRGEN=u を既定にする (採用)

- 既定にした: `ENOMOTO_MIP_CMIRGEN` の未設定 (`=u`)。
  - CMIR (src/mip/cuts.rs の `cmir_terms_fast`・`mir_efficacy`) は、δ ごとに f0 = 右辺 / δ − ⌊右辺 / δ⌋ を見る。以前は f0 > 1 − 0.005 の δ を捨てていた。
  - 新しい既定はこの決め打ちの上限を外し、1 − f0 ≤ FEASTOL (1e-6、既存の可能性の許容誤差) のもの (右辺 / δ がほぼ整数で、丸めの意味がない) だけを除く。
  - 数値的に不安定なカットは、既存の `finish_cut` の検査 (係数の幅 1e6・小さい係数の吸収・打ち消しの確かめ・違反・効き目 1e-5) に任せる。新しい閾値はない。
- 戻し方: `ENOMOTO_MIP_CMIRGEN=0` (以前の上限 0.995)。
  - 明示した値は、書いた文字だけが効く。`f` は SCIP の maxfrac 0.999、`d` は SCIP と同じ δ の候補で、どちらも試作。
- 経緯 (analysis/cmirgen_20261122/README.md):
  - 当方の CMIR と SCIP 10.0 の `SCIPcutGenerationHeuristicCMIR` を、同じ置き換え後の項 (診断 `ENOMOTO_MIP_CMIRDUMP`) で比べた。
  - 差は「f0 の上限 (当方 0.995、SCIP 0.999)」と「δ の候補」の 2 か所だった。
  - 例 (mc11): 係数 212・右辺 −1 の行は、δ = 212 で f0 = 0.9953 になり、以前は捨てていた。このカットは効き目 0.445 で、代わりに作っていた δ = 106 のカット (0.240) より強い。
  - mc11 の 5000 行での効き目の和は、206.7 → 353.4 (`f`)。
  - 利用者の案で、0.999 という決め打ちも置かずに上限を外した形 (`u`) を作った。
- 根拠 (4 スレッド・60 秒):

  | 組 | 規模 | ずらし幾何平均の比 (95% 区間) | 解けた数 |
  |---|---|---|---|
  | 9 問 (neos-1582420・mc11・p200x1188c・beasleyC3・neos-911970・exp-1-500-5-5・timtab1・qiu・nw04) | 種 1〜3 | u/def 0.985 (0.903〜1.074)、u/f 1.002 (0.958〜1.049) | def 27 / u 26 (neos-1582420 種 1 は最適値 91 で証明が時間切れ) |
  | P (`f`、0.999 の形) | 58 問 × 種 1〜3 | f/def 1.004 (0.973〜1.035) | 138 / 138 |
  | P (`u`、新しい既定対 `=0`) | 58 問 × 種 1〜3 | def/old 0.995 (0.976〜1.014)、全回で 1.25 倍超の遅れなし | old 138 / def 139 |

  - P の def/old (問題ごと): noswot 0.84・p200x1188c 0.86・pk1 0.89・timtab1 0.90 が良い。10teams 1.50 (種 3 だけ、根は同じで解探しの揺れ)・mc11 1.20 が悪い。
  - 9 問の u/def: p200x1188c 0.82・neos-911970 0.87・neos-1582420 0.90 が良い。mc11 1.28 が悪い (根のループが 25 巡で止まり、第 2 段階に入らなくなる)。
  - 診断 (根だけ・1 スレッド、9 問): 上限を外して作るカットは次のとおり。
    - 新たに f0 > 0.999 で選ばれる δ は少ない (p200x1188c 329、exp-1-500-5-5 46、mc11 35、beasleyC3 28、nw04 5)。
    - `finish_cut` の係数の幅 (1e6) で外れたものは 0 本。通ったカットの係数の幅は 1e4 以下 (neos-911970 の 5 本だけ 1e4〜1e6)。
    - f0 が 1 に近い δ は連続列の係数とノルムが大きくなり、効き目が下がる。そのため δ の選びの中で自然に抑えられる。
- 確かめ:
  - cargo test 419 通過 (既定)。
  - fuzz 11 本 (fuzz_tiny 400 × 3 種・HiGHS との比べ 300 × 2・objint 1000 × 3・slack 1000 × 3) は、新しい既定で bad 0・mismatches 0。
  - 1 スレッドで mc11・p200x1188c・neos-1582420 の根だけ (NODE_LIMIT=1) が、変更前 (同じ HEAD) + `ENOMOTO_MIP_CMIRGEN=u` と新しい既定とで一致した。根の下界・ラウンド数・ノード・暫定解のすべて (analysis/cmirgen_20261122/adopt/)。
- 診断の出力: `ENOMOTO_MIP_LOG` で、最後に `MIP: CMIRGEN high f0 (> 0.995) CMIR cuts` の行が出る (以前なら捨てていた f0 のカットの数・f0 の分布・`finish_cut` での行方・係数の幅)。

## 2026-11-22: 前処理の整数への丸めの余裕を許容誤差 (1e-6) に揃える ENOMOTO_MIP_FZ2_FIX を既定にする (採用)
- 中身 (src/mip/mod.rs の `fz2_fix`):
  - `n`: 整数行の正規化 (`normalize_integer_rows`、係数の最大公約数で割って右辺を丸める) の丸めの余裕を 1e-9 から 1e-6 に。
  - `m`: 併合した整数列の上限の丸めの余裕を 1e-9 から 1e-6 に。
  - 1e-9 だと、右辺 `1 − 2e-9` が 0 に切り下がり、許容誤差の内で実行可能な点を厳密に切っていた (他の整数の丸めと不揃い)。
- 戻し方: `ENOMOTO_MIP_FZ2_FIX=0`。明示した値 `1` は全部、文字の並び (`n`・`m`) はその部分だけ。
- 経緯: 2026-11-03 に fuzz_tiny の悪い最適の直しとして作り (analysis/fuzz_tiny_worse_20261103.md、悪い最適 5 → 0)、「MIPLIB で前処理の結果が変わるかを見てから」で止まっていた。
  見送った試作の洗い出し (analysis/shelved_20261122/README.md) で「正しさの直しで中立」の候補として測り直した。
- 根拠 (P、58 問 × 種 1〜3、4 スレッド・60 秒、ビルド 25562ff71): fz2/def 1.003 (0.985〜1.021)、解けた数 138 / 138、全回で 1.25 倍超の遅れなし、最適値の食い違い 0。
  - Mittelmann は効く問題が少ない見込みで計測しなかった。
- 確かめ: cargo test 419 通過 (既定)。fuzz 7 本 (analysis/shelved_20261122/adopt/fuzz.sh) は bad 0・mismatches 0 (fuzz_tiny の strict は種 0 で 9、種 1000 で 12、出力は fuzz_out.txt)。

## 2026-11-22: 集約行ごとに質が最良の 0.5 倍以上のカットを最大 3 本残す ENOMOTO_MIP_GEN_TOP3 を既定にする (採用)
- 中身 (src/mip/separation.rs の `keep_best`): 集約行 1 本 (の向き 1 つ) から作ったカットの候補 (CMIR・被覆・flow cover など) を、
  最良の 1 本だけでなく、質 (`cut_quality`) が最良の 0.5 倍以上のものから良い順に最大 3 本 (`ENOMOTO_T_MIP_GEN_TOP3_N`) 残す。
  平行度・本数は今までどおり全体の選択 (`select_cuts_hybrid`) に任せる。倍率は全体の選択の質の下限 (`ENOMOTO_T_CUTSEL_MIN_REL`、0.5) と同じ値で、
  GEN_TOP3 だけを変えるときは `ENOMOTO_T_MIP_GEN_TOP3_REL`。
- 戻し方: `ENOMOTO_MIP_GEN_TOP3=0` (最良 1 本だけ)。
- 経緯: 利用者の案 (生成したカットで一番強いものの 0.5 倍以上から最大 3 本)。記録は analysis/gentop3_20261121/README.md。
- 根拠 (4 スレッド):

  | 組 | 規模 | ずらし幾何平均の比 (95% 区間) | 解けた数 |
  |---|---|---|---|
  | P (1 回目) | 58 問 × 種 1〜3、60 秒 | t3/def 1.017 (0.994〜1.040) | 137 / 138 |
  | P (倍率の掃引の r5、同じ設定の 2 回目) | 58 問 × 種 1〜3、60 秒 | 0.983 (0.963〜1.003) | 138 / 139 |
  | M | 186 問 × 種 1、600 秒 | 0.982 (0.959〜1.005) | 97 / 99 (def の traininstance6 の not_solved を含む) |

  - 倍率の掃引 (0.5〜1.0、P): どれも 0.980〜0.994 で、倍率の差は同じ設定の回の間の揺れ (±0.03) より小さい。根拠のそろった 0.5 のまま。
  - 全種で 1.25 倍超の遅れ: P の neos-911970 は t3 で計算が変わらない (候補が 2 本以上来ない) 4 スレッドの揺れ。M の 11 問を種 2・3 で回し直し、
    残ったのは physiciansched6-2 (1.26・1.46・3.3) だけ。1 スレッドでは根の下界・ラウンド数・ノードは同じで、遅れはカットの選び方の試し
    (CUTSEL_PROBE) が 2 巡目まで延びた分 (2.79 → 10.71 秒)。ずらした比 (10 秒) では全種 1.25 倍超にならない。
- 確かめ: cargo test 419 通過 (既定)。fuzz 7 本 (analysis/gentop3_20261121/adopt/fuzz.sh) は bad 0・mismatches 0 (出力は fuzz_out.txt)。

## 2026-11-22: 期限の後の余計な仕事を止める ENOMOTO_MIP_OVERRUN3=ild を既定にする (採用、利用者の判断)

- 既定にした: `ENOMOTO_MIP_OVERRUN3` の未設定を `ild` にした。どれも期限を過ぎた後か、求解の後にだけ働く。
  - `i`: 期限を過ぎてから受け取った解に、twoopt・連続変数の解き直し・被約費用の固定をしない。
  - `l`: 期限の後は、双対単体法の破綻の後の解き直しをしない。
  - `d`: 求解の後の木の待ち行列の片付けを、裏のスレッドに回す。
- 戻し方:
  - `ENOMOTO_MIP_OVERRUN3=0`: 使わない。
  - 文字を明示した場合: その文字だけを使う。`z`・`h`・`r`・`o`・`t` は既定に入れない (`z` は `ENOMOTO_MIP_ZH_DEADLINE` として既定)。
- 経緯: 見送った試作の洗い出し (analysis/shelved_20261122/README.md) で、「既定にしてよい候補」のまま計測されていなかった。
  記録は analysis/mittelmann_ready_20261103/overrun.md。
- 根拠 (4 スレッド): P と M で中立。

  | 組 | 規模 | SGM ov/既定 (95% 区間) | 解けた数 既定 / ov |
  |---|---|---|---|
  | P | 58 問 × 種 1〜3・60 秒 | 1.007 (0.980〜1.034) | 138 / 137 |
  | M | 186 問 × 種 1・600 秒 | 0.986 (0.968〜1.005) | 100 / 99 |

  - 時間切れの回の超過は、P (60 秒) では既定・ov とも平均 0.03 秒・最大 0.2 秒。
    M (600 秒) では既定が平均 0.16 秒・最大 1.1 秒、ov が平均 0.12 秒・最大 1.3 秒。
  - 当時の超過 (radiationm40 の 4.7 秒など) は、その後の期限の直しで今の既定ではほぼ出ない。ov は保険として入れる。
  - 解けた数の −1 と全種の遅れ (neos-1171737・gmu-35-40・peg-solitaire-a3 など) は揺れ。1 スレッド・決定的には、11 問すべてで
    期限の前の道が既定と同じだった (analysis/shelved_20261122/det/)。
- 確かめ: cargo test 419 通過。fuzz 7 本は bad 0・mismatches 0 (analysis/shelved_20261122/adopt2/、ipmxm と同じ回)。

## 2026-11-22: 根の LP の内点法 + クロスオーバーの失敗の直し一式 (ipmxm) を既定にする (採用、利用者の判断)

- 既定にした (どれも `=0` で以前の形に戻る):
  - `ENOMOTO_XO_MIP_CLEANUP_HINT=1`: MIP の外側の根の LP (列 + 非零が 5 万以上) で、クロスオーバーの仕上げに非基底の向きを渡す。
  - `ENOMOTO_XO_IPM_RETRY_PC=3`: そろえずに解いた内点法が受理できる点に届かないとき、行・列をそろえた問題 (`ipm_prescaled` の mode 3) で一度だけ解き直す
    (mas74 の根の LP は、そろえない内点法が 172 反復で破綻し、そろえると数ミリ秒で収束した)。
  - `ENOMOTO_XO_NO_BOUND_STOP_ZERO_COST=1`: 費用がすべて 0 の問題では、クロスオーバーの境界の止めをしない。
  - `ENOMOTO_IPM_KKT_AUG_RATIO=4`: 正規方程式の分解の演算量が 1e9 以上で、拡大系の 4 倍より重ければ拡大系で解く
    (sorrell3 の根の LP は、正規方程式 1.8e10 flops で 1 反復 15 秒、拡大系 3.5e8 flops)。
  - KKT_AUG_RATIO・RETRY_PC・NO_BOUND_STOP は、MIP の外の LP の内点法・クロスオーバーにも効く。
- 経緯: 見送った試作の洗い出し (analysis/shelved_20261122/README.md) の候補。記録は analysis/ipmx_harm_20261106.md・
  analysis/rootlp_ipm_fail_20261105.md。内点法だけで解いたとき、最適な頂点を返す問題が 11 問中 5 → 9 問になった。
  「Mittelmann 600 秒で比べてから」のまま止まっていた。
- 根拠 (4 スレッド): P と M で中立。

  | 組 | 規模 | SGM ipmxm/既定 (95% 区間) | 解けた数 既定 / ipmxm |
  |---|---|---|---|
  | P | 58 問 × 種 1〜3・60 秒 | 1.006 (0.988〜1.024) | 138 / 139 |
  | M | 186 問 × 種 1・600 秒 | 0.993 (0.965〜1.022) | 100 / 99 |

  - 計算を変えるのは、4 スレッドの根の LP の同時実行で内点法が勝つ問題だけ。確かめた 16 問では csched007・neos5・mzzv11 の 3 問。
    - 得: csched007 の種 2 は既定が時間切れ、ipmxm が 401.6 秒で最適。根の LP の反復は 1024 → 704。
    - 損: neos5 は種 1〜3 とも 1.2〜1.5 倍遅い (63 × 63 の小さな LP で、勝ち手が単体法から内点法に入れ替わる)。
      mzzv11 も種 1〜3 とも 1.3〜1.6 倍遅い (勝ち手が内点法から warm に替わる)。
    - ほかの遅れ・解けた数の −1 (peg-solitaire-a3) は、根の LP が単体法・warm で計算が変わらない問題の揺れ。
- 確かめ (analysis/shelved_20261122/adopt2/):
  - cargo test 419 通過。
  - fuzz 7 本は bad 0・mismatches 0。mip_fuzz_symmetric 300 も bad 0。
  - LP: lp_fuzz_vs_highs 300 は ipm_crossover・auto・simplex とも bad 0。
  - Netlib 93 問の内点法 + クロスオーバー (以前の形と交互に 3 回ずつ): 正しく解けた 92 / 92、状態の違いなし、SGM (shift 1 秒) 0.999 [0.995, 1.003]。
    解けない 1 問は forplan の crash で、以前の形でも同じ。

## 2026-11-23: 1 スレッドでも双対証明のプールを列の数に合わせて抑え、使われた証明を残す ENOMOTO_MIP_PROOFCOST=pa を既定にする (採用)

- 既定にした (`=0` で以前の動きに戻る): 1 スレッドの外側の求解でも、双対証明 (と衝突制約) のプールの本数の上限を
  max(200, `ENOMOTO_T_MIP_PROOF_POOL_PER_COL` (4) × 列数) にし (`p`)、捨てるときに前回から使われた印のある証明を後ろに回す (clock 法、`a`)。
  どちらも木を分け合う (2 スレッド以上) ときに以前から既定で入っていた仕組みで、新しい閾値はない。スレッドが 1 本の外側の求解だけに使い、
  サブ MIP (4 スレッドの求解の中でも 1 スレッド) と 2 スレッド以上の求解の根 (木を分け合う前) には使わない。**4 スレッドの動きは変わらない** (コードの経路が `=0` と同じ)。
- 原因 (analysis/hotspot_20261122): 1 スレッドでは証明が上限 2000 本まで溜まり、列の少ない問題ではどの証明もほぼ全部の列にかかるので、境界が 1 本動くたびに
  約 2000 本の差分を足していた。mas76 で全体の 42% (評価 4.5 億・差分の更新 14.3 億・刈り込みは評価の 0.013%)、pk1 で 33%。
- 結果 (1 スレッド):
  - P (58 問 × 種 1〜3、60 秒): pa/既定 **0.997 [0.988, 1.006]**、解けた 118 → 120、全種で 1.25 倍超の遅れなし。pk1 は 3 種とも時間切れ → 53〜60 秒で解ける、
    mas76 は 0.67〜0.75 倍。timtab1 種 2 だけ 48.6 秒 → 時間切れ (種 1 は両方時間切れ、種 3 は 49.5 → 50.7 秒)。
  - 両方解けた組のノードの比 1.003、両方時間切れの組の 60 秒のノードは 1.165 倍 (1 ノードが軽くなる)。
  - 4 スレッド (mas76・pk1、種 1): 既定・`=0` とも生きている証明は 604 本・344 本で同じ (差は 4 スレッドの揺れ)。
- 確かめ (analysis/proofcost_20261123/adopt/): cargo test 419 通過。fuzz 7 本 bad 0、lp_fuzz_vs_highs 300 × 3 (ipm_crossover・auto・simplex) bad 0、
  mip_fuzz_symmetric 300 bad 0。Netlib 93 問 (`python -m enomoto_solver.benchmark_highs`、単体法): 92 問で最適・目的値は HiGHS と一致、forplan は以前から crash。
- 戻し方: `ENOMOTO_MIP_PROOFCOST=0` (`p`・`a` の片方だけも可)。
- 記録: analysis/proofcost_20261123/README.md。

## 2026-11-23: MPS の読み込みで、自由形式で読めないときは固定欄の桁で読み直す (Netlib forplan が読めるように)

- 直した (既定、環境変数なし): `src/mps.rs` の `parse_mps` は、自由形式 (空白区切り) で読めなかったとき (名前の重複・欄の数の不一致など) だけ、データの行を
  固定欄の桁 (2〜3・5〜12・15〜22・25〜36・40〜47・50〜) で読み直す。HiGHS も自由形式の `HMpsFF` で読めなければ固定形式の `HMPSIO` に戻る。
  自由形式で読めるファイルは何も変わらない。
- 原因 (analysis/forplan_20261123): Netlib の forplan は名前に空白を含む固定欄形式 (`DEDO3 1R` など) で、自由形式では名前が切れて重複になり読めなかった。
  2026-11-20 に計測の台本の読み込みを HiGHS 経由から当方の MPS 読み込みに切り替えた (a7e9d28e8) ときから、Netlib の表で forplan が `nan` になっていた。求解は正しい。
- 確かめ: 単体テストを足して cargo test 420 通過。`.miplib_cache` 203 本・Netlib 93 本の読みの結果は forplan 以外すべて直す前と同じ。Netlib 93 / 93 で最適・目的値は HiGHS と一致
  (forplan −664.2189612722)。

## 2026-11-24: 打ち切り値より良くない解を「最適」として返さない (診断用の `ENOMOTO_MIP_CUTOFF`・TPRE の予備の解)

- 直した (既定、環境変数なし): 一番外側の結果で、返す解の値が利用者の打ち切り値 (`ENOMOTO_MIP_CUTOFF`) 以上なら、その解を返さない
  (`patch_user_cutoff`)。木を刈り尽くした「最適」は「実行不能 (打ち切り値より良い解はない)」に、時間・ノードの上限なら解なしにする。TPRE の予備の解
  (`tpre_orig`) も、値が打ち切り値以上なら予備の答えにしない。打ち切り値なし (既定) の求解は何も変わらない。
- 原因 (analysis/ti6_20261124): 根のヒューリスティクスなどの解は打ち切り値と比べずに暫定解にし、木は `min(打ち切り値, 暫定解)` で刈るので、
  打ち切り値より悪い暫定解を持ったまま「最適」で終わっていた。misc07 に打ち切り値 1000 を与えると 3670 を「最適」(最適値は 2810)、traininstance6 に
  打ち切り値 28290.03 を与えると解がないのに objective 41160 (TPRE の予備の解) を返していた。
- 確かめ: 回帰テスト `mip::tests::user_cutoff_drops_solutions_not_better_than_it` を足して cargo test 424 通過。打ち切り値つきの fuzz 300 問・600 通り
  (最適値の少し下 → 実行不能、少し上 → 最適) で誤り 0。MIP の fuzz 7 本すべて誤答 0、LP の fuzz 1000 問 誤答 0、Netlib 93 問すべて最適・目的値は HiGHS と一致。
- 記録: analysis/ti6_20261124/README.md。

## 2026-11-24: Model.solve() に乱数の種の引数 seed を足す

- 足した: `Model.solve(..., seed: Optional[int] = None)`。
  - `None` (既定) なら今まで通り。環境変数 `ENOMOTO_T_MIP_SEED` (計測の台本用に残す) があればその値、なければ 0 で、0 は以前と同じ動き。
  - 範囲は 0 以上 2**64 未満の整数。負の値・2**64 以上は `ValueError`、整数でない値 (`bool` を含む) は `TypeError`。
  - LP (整数変数のないモデル) では使わない。
- 通り道: 種を `MipSettings::seed` から `MipParams::seed` に入れて下まで渡す。
  - 環境変数を直接読んでいた次の所を、パラメータの値を使う形にした: 木のヒューリスティクスの乱数、prechain の FJ・Local-MIP のスレッド、TPRE の 2 か所、`attach_prechain`。
  - サブ MIP には親の種を渡す。前処理の中の VB01 のサブ MIP には thread_local で渡す。
- 1 スレッドなら同じ種で同じ結果 (再現できる)。2 スレッド以上では同じ種でもスレッドのタイミングで揺れうる。
  種を変えて回すと、問題ごとの時間の揺れを確かめられる (README.md・README.ja.md の「乱数の種 (`seed`)」)。
- 確かめ (analysis/seedarg_20261124):
  - 変更前の版と、種 0 で 5 問 (1 スレッド) のノード数・目的値が一致。
  - 種 1 は環境変数と引数で一致し、2026-11-23 の計測とも一致。
  - tests/test_seed.py を足し、pytest 64 件通過 (同じ種で 2 回一致、種でノード数が変わる、範囲・型の誤り)。
  - cargo test 423 通過。fuzz 7 本は誤答 0 (既定・種 7)。
- 記録: analysis/seedarg_20261124/README.md。

## 2026-11-26: 複数スレッドの直し ENOMOTO_MIP_PAR4=fmr を既定にする (採用、利用者の判断)

記録: analysis/par4_20261126/README.md。`=0` で以前の動き。1 スレッドの道筋は変えない (check_default の 6 問は一致、1 スレッドの 6 問で状態・ノード数・目的値が同じ)。

- `f`: 実行可能性問題 (目的が 0) の早めの FJ・Local-MIP (src/mip/mod.rs `feas_fj_lmip_early_from`) で、2 本以上でも 1 本ごとに 1 本のときと同じ手間の期限を置く。
  - 以前は 1 本のときだけ手間の期限で、4 本では壁時計の上限まで回っていた。
  - fhnw-binpack4-4 (実行不能) の 4 スレッド・600 秒で、種 1〜3 とも 77.6 秒 → 42.7〜46.9 秒 (0.57 倍)。
  - 240 問の中のほかの目的が 0 の 5 問は変わらない (ns1116954 は 3.0〜3.5 秒のまま)。
- `m`: 主 (tid 0) が木の中で作ったカットも、ほかのスレッドに流す (以前は従のものだけ)。
- `r`: 従が写しの根のカットプールを入れる間は取り込み中にして、学習の記録 (20000 件の輪) に流し直さない。
- P の 4 スレッド (種 1〜3、60 秒) の比:
  - mr 0.987 [0.963, 1.011]、m 1.005、r 1.017。
  - 既定どうしの比は 1.013 [0.999, 1.028] で、どれも揺れの中 (中立)。
  - 共有の抜けを塞ぐ直しなので、利用者の方針 (中立なら入れる) で既定にした。
- 確かめ: fuzz 7 本 (PAR4=fmr・4 スレッド) は誤答 0。cargo test 424 通過。

## 2026-11-26: 根の tableau 行の並列の形の詰まりを減らす ENOMOTO_MIP_ROOTPAR_CUT を既定にする (採用、利用者の判断)

記録: analysis/rootpar_cut_20261126/README.md。`=0`・`off` で以前の形。1 スレッドではこの形を通らない (check_default の 6 問は一致)。

- 根の分離の tableau 行の並列の形 (主が行の BTRAN と集約、作業のスレッド (threads − 1 本) がカットを作る) で、詰まっていたのは作業のスレッドの側だった
  (nw04: 残りの受け取りの待ち 318 ms/ラウンド、physiciansched6-2: 渡す待ち 80 ms/ラウンド)。
- `s`: 1 行の 2 つの側 (集約行とその符号を変えた行) を別の仕事にする。`m`: 主も待つ間に仕事を取って作る。
- 側ごとに `keep_best` するので、側 0・1 の順、行の番号の順につないだ候補は以前と同じ (決定的なまま速くするだけ)。
- P の 4 スレッド (種 1〜3、60 秒、PAR4=fmr の上): 1.001 [0.991, 1.011]、解けた 138 → 137 (neos5 種 2 の境目の 1 回)、食い違い 0。
  physiciansched6-2 0.86 (3 種とも 26〜30 秒 → 22 秒)。中立なので、利用者の方針 (中立なら入れる) で既定にした。
- 確かめ: fuzz 7 本 (既定) と 4 スレッドの fuzz_objint 1000 ×2・fuzz_slack 1000 ×2 は誤答 0。cargo test 424 通過。

## 2026-11-26: 準備を終えて待っている従がいれば主の控えを終える ENOMOTO_MIP_PARIDLE=h を既定にする (採用、利用者の判断)

記録: analysis/paridle_20261126/README.md。`=0`・`off` で以前の形。1 スレッドでは働かない (check_default の 6 問は一致)。

- 診断 (P の 58 問・種 1・60 秒): 4 スレッドの木の段のスレッド秒のうち遊びは 9.9%。木が分かれる前 (主が木の最初のノードを強分枝している間、従がいない) 4.2%、
  準備を終えた従の最初の待ち 3.5% (主は `TREE_HOLD_SECS` = 1 秒か `TREE_START_NODES` = 8 個まで渡さない)、写しの準備 1.1%、途中 1.0%、終わり 0.2%。
  重複探索は上界の共有の遅れではなく、最適解を見つける順と木の形の違い。
- `h`: 共有の待ち行列で待っている従がいれば (既存の渡す判定 `idle > len`)、控えを終えて渡す。新しい閾値はない。
- P の 4 スレッド (種 1〜3、60 秒): 0.979 [0.945, 1.015] (PAR4=fmr の前)・1.004 [0.980, 1.030] (PAR4=fmr の上)、食い違い 0、遅れはどれも道筋の揺れ
  (10teams は木の前に解けるかどうかで二つに分かれ、h は木に入ってからしか働かない)。中立なので、利用者の方針 (中立なら入れる) で既定にした。
- `e` (従を木の最初のノードの前に始める) は上乗せなし (1.012) で取り下げ。
- 確かめ: fuzz 7 本 (1・4 スレッド、既定) は誤答 0。cargo test 424 通過。

## 2026-11-26: 重複の洗い出しで見つけた写し違いを正しい側にそろえる ENOMOTO_MIP_UNIFY_FIX を既定にする (採用、利用者の判断)

記録: analysis/unify_20261126/README.md (2 節・4 節)。既定は `1` (全部)、`=0`・`off` で以前の形。文字ごとにも入れられる。

- 利用者の指示「LP に限らず、別の箇所で共通する部分は一つにまとめて、そのコードを磨くように」で、src の重複を洗い出した。
  - 道筋の変わらないまとめは、そのまま入れた (unify 1〜8)。
    - 期限のヘルパ
    - 整数を固定した LP の `with_fixed_int_lp`
    - サブ MIP の設定の土台
    - feasRelax 型の補助 MIP
    - 1 本の行の伝播の `Domain::tighten_le_row`・`tighten_le_row_rest` など
  - 写しの間で食い違っていた所のうち動きが変わるものは、正しい側にそろえる切り替えにした。
- 文字:
  - `f`: 旧 FJ・`local_search` の違反の許容誤差を、活動度に比例した値から `is_feasible` より少し狭い値にする (誤答の芽)。
  - `r`: Repair の違反の判定を `is_feasible` と同じにする。
  - `s`: FIXMORE の整数列の丸めの余裕。
  - `m`: 対称な列の併合の丸めの余裕を 1e-6 にする。
  - `l`: LMBOOST に大域の境界を渡す。
  - `t`: `try_lp_solution` を元の費用で解き、反復を累計に入れない。
- P (種 1〜3、60 秒、696 回):
  - 1 スレッド: 1.002 [0.998, 1.005]、解けた数 124 → 124。
  - 4 スレッド: 0.987 [0.965, 1.009]、解けた数 139 → 138。減った 1 回は mzzv42z 種 3 で、58.9 秒が上限の際で時間切れになった。
  - 食い違いは 0。中立なので、利用者の方針 (中立なら入れる) で既定にした。
- 確かめ:
  - check_default は全部一致 (6 問の道筋は変わらない)。cargo test 424 通過。
  - fuzz 7 本と fuzz_bigact 2 本 (活動度の大きい行、新規) は、既定で誤答 0。

## 2026-11-26: 研磨は返す前の 1 回だけにする ENOMOTO_MIP_POLISH_FINAL を既定にする (採用、利用者の判断)

記録: analysis/rootpar_ph_20261126/README.md (5 節)。既定は `1`。`=0`・`off` で以前の形 (`POLISH_WARM=d`: 木の中で暫定解を受け取るたびに研磨)。
`ENOMOTO_MIP_POLISH_WARM` を付ければその形になる。中身は試作の `POLISH_WARM=e` + `ROOTPAR_PH=gj` の組 (`ROOTPAR_PH` のほかの文字 r・b・w・i・f は既定オフのまま)。

- 木の中では暫定解を研磨せず、その点を出した LP (整数を固定した LP) の双対値 × 元の行・列の境界の違反の見積りを足した値で受け取る。
- 研磨の LP (整数を固定した LP をカットなしで) は返す前に 1 回だけ、期限なしで解く (`g`)。返す値は研磨した解の本当の値。
  - `j`: 空いたスレッドがあれば (外側の根・求解の終わり)、温めた単体法と内点法 + クロスオーバーを同時に解く (既存の `solve_race_warm`)。
    求解の終わりでは従のスレッドが止まっているので、同時実行のスレッド数を渡す。なければ反復の上限 G5SEQ_C × (行 + 列) で基底のない入口へ。
- **「最適」の定義の変更 (利用者の決定、案 C)**: 木は研磨しない暫定解を MIP の実行可能性の許容 (`is_feasible`、1e-6 + 1e-9|b|) で受け取り、
  その値で刈る。刈りの誤りはこの許容の水準でしか抑えられないので、最適は「MIP の実行可能性の許容の中での最適」になる
  (HiGHS の mip_feasibility_tolerance や fuzz の判定と同じ定義)。以前 (`d`) は木の中で研磨していたので、単体法の主の許容 (1e-9) の水準だった。
  - 最後の研磨で上がった幅が、刈りの余裕 (abs_gap・rel_gap・1e-9|z|) と W_mip (研磨の LP の双対値 × その許容の和) の大きい方を越えれば、
    最適と言わず `NotSolved` (下界は研磨の前の値) で返す。目的値の格子があれば、刈りの上限が研磨の前後で同じ限り最適のまま。
  - W_lp (単体法の主の許容の水準) では fuzz_objint で 5/1000 回が越えて最適を言えなかった (上がり幅は W_lp の 1.7〜4.7 倍、W_mip の 0.009 倍以下)。
  - 見積りは 1 次の近似で小さく出ることがある (値関数の凸性と、研磨の採り方の 1e-9 |z| の余裕。nattai で最大 2.1e-7)。上から安く押さえる一般の方法はない。
- 計測:
  - dano3_3 (4 スレッド 120 秒、種 1〜3): 以前 TL・111.8・TL (木の中の研磨 2 回・22〜33 秒) → 116.4・88.5・85.7 で 3 種とも最適 (最後の研磨 3.3〜3.5 秒、上限の超過 0)。
  - nattai (4 スレッド 120 秒、種 1〜3): 返した値は HiGHS で整数を固定した LP (許容差 1e-9) の値と一致。
  - P (58 問 × 種 1〜3、60 秒、26e0e27e6): 4 スレッド 1.010 [0.981, 1.039]・解けた数 139 → 138、1 スレッド 0.998 [0.989, 1.006]・121 → 119、食い違い 0。
    減った回は 10teams 4 スレッド種 2 と、上限の際の mc11・timtab1 (1 スレッド)。10teams の 4 スレッドの遅い回の偏り (各 19 回で 6 対 2) は、1 スレッドでは
    道筋がノード数まで同じで、仕組みの差は見つからなかった (README 5.10 節)。
- 1 スレッドの道筋が変わる: check_default で mik-250-20-75-4 のノード数 5856 → 6277 (目的値は同じ、2 回解いて同じ)。基準 `ref_default.json` を書き直した
  (`ENOMOTO_MIP_POLISH_FINAL=0` で前の基準と全部一致)。
- 確かめ (既定、309092db8): fuzz 7 本と fuzz_bigact 2 本は誤答 0・not_solved 0 (tiny 0/400・0/400、vs HiGHS 0/300、objint 0/1000・0/1000、
  slack 0・0、bigact 0/300・0/300)。cargo test 425 通過。先端 (8d45e35b5) の check_default も新しい基準と全部一致。
- 追記 (3f7265069): 従も暫定解を研磨せずに共有の最良値に置くので、同じ解の値が許容の中の違反の分だけ低く最良値に残り、木の終わりの守り
  (共有の最良値が主の暫定解より良ければ最適と言わない、1e-9 |z|) で qiu の 4 スレッドが 12 回に 1 回 NotSolved になっていた。木の終わりでは決めず、
  最後の研磨の確かめで刈りに使った値を min(研磨の前の値, 共有の最良値) として許容 (刈りの余裕・W_mip) で決める。求解の終わりの共有の最良値の守りも
  許容に W_mip を使う。qiu 12 回とも最適、fuzz 9 本と 4 スレッドの objint・slack 各 2 本は誤答 0・not_solved 0 (analysis/rootpar_ph_20261126 の 5.12 節)。


## 2026-11-26: ENOMOTO_MIP_UNIFY_FIX の第 2 弾 (z・p) を既定に加える (採用、利用者の判断)

記録: analysis/unify_20261126/README.md (5 節)。既定の `1` に `z`・`p` を含めた。`=frsmlt` で第 1 弾だけに、`=0`・`off` で以前の形に戻る。

- `z`: 目的値の改善の判定 (23 か所、`solver::better_obj`) で、許容誤差の尺度を比べる相手の値で取る。相手が +∞ (暫定解なし) のときは先に分ける。以前は尺度の取り方が呼び手ごとに割れていて、`b − 1e-9·∞` が NaN で偽になる所もあった。
- `p`: 1 本の行の伝播 (`Domain::tighten_le_row`・`tighten_le_row_rest`) で、無限の項を積で見る (積があふれると、矛盾と誤って判定しうる)。`tc_global_pool_prop` の自前の締め方を `tighten_le_row` にする。
- P (種 1〜3、60 秒、696 回、第 1 弾を既定にした後のビルド):
  - 1 スレッド: 0.997 [0.993, 1.001]、解けた数 118 → 120。
  - 4 スレッド: 1.001 [0.981, 1.022]、解けた数 138 → 138。10teams 1.60 (二つに分かれる問題の種 2)、physiciansched6-2 0.74。
  - 食い違いは 0。中立なので、利用者の方針で既定にした。
- 確かめ: check_default 全部一致 (基準は変えない)、cargo test 425 通過、fuzz 7 本と fuzz_bigact 2 本は誤答 0。

## 2026-11-26: 強分枝の子の LP を空いたスレッドで先に解く ENOMOTO_MIP_PARSB を既定にする (採用、利用者の判断)

記録: analysis/parsb_20261126/README.md。`=0`・`off` で以前の形。2 スレッド以上のときだけ働く (1 スレッドの道筋は変えない。check_default の 6 問は一致)。

- 主のスレッドが強分枝の候補の順に進む間、この後で強分枝するはずの候補 (同じ信頼度の判定) を空いたスレッドの数 (木が分かれる前はスレッド数、木の中では
  待っている木のスレッドの数 + 1) まで集め、子の LP を並列に先に解く。主は今の逐次の繰り返しをそのまま回し、子の入力 (打ち切り値のビット・分けた列の
  定義域・下の子の軌道・子の伝播の境界の並び) が先に解いたときと同じときだけ結果を使う (違えば逐次で解く。子の LP 解が整数のときも逐次で解き直す)。
  選び方・打ち切りの判定は逐次と同じ。新しい閾値はない。
- 先に解いた結果を逐次とビットで同じにするために: 子の LP はどれも強分枝の前の LP の複製から解く (`restore_state` は LP の中の全ては戻さず、子の結果が
  前に解いた子に左右された)、スレッドの LP の印 (`tl_flags`) を作業のスレッドに持ち込む、作業のスレッドは 1 本の rayon の池で回す (子の LP の中の並列を切る)。
  確かめの形 (`v`) で 4 問・既定と c2c とも、状態・反復・目的値・解・双対の不一致 0。既定の逐次 (`=0`) とは解の下の桁 (c2c では反復の数) が違いうる。
- 根の強分枝は 1.7〜2.5 倍速い (4 スレッド: h80x6320d 4.92 → 2.92 秒、eil33-2 4.68 → 2.74 秒、roll3000 3.14 → 1.66 秒、mc11 3.02 → 1.19 秒)。
- P の 4 スレッド (種 1〜3、60 秒): 0.981 [0.966, 0.995] (3d8853863、解けた 137 → 137)・0.994 [0.979, 1.010] (ed02a8cc8、138 → 140)、食い違い 0、
  全種で 1.25 倍超の遅れなし。採用の目安を満たした。
- 確かめ: fuzz 7 本 (既定・4 スレッド、既定化の前は PARSB=1 で既定と c2c) は誤答 0。cargo test 425 通過。

## 2026-11-27: 破綻の後の解き直しで Zero 列も |alpha| 最大で選ぶ ENOMOTO_SIMPLEX_RETRY_ZMAX を既定にする (採用、利用者の判断)

記録: analysis/lpgap_20261126/README.md (8 節)。`=0`・`off` で以前の形に戻る。

- 双対単体法が基底の破綻で解き直す回 (`safe_pivot`) は極小の軸を避けるための回なのに、比 0 の `Zero` (自由な非基底) 列だけは最小添字で入れる規則
  (論文 3.1 節 (iii)) のままで、|alpha| = 1e-9〜1e-8 の列を入れ続け、特異な基底の巻き戻しを繰り返して「50 回続けて捨てた」で止まり、LP 全体が `NotSolved` になっていた
  (supportcase42 の LP 緩和、1 スレッド 13.4 秒で `not_solved`。HiGHS は前処理なし 195 秒・あり 58 秒で最適)。解き直しの回だけ `Zero` 列も |alpha| 最大で選ぶ
  (`ENOMOTO_SIMPLEX_BFRT_GROUP` の `z` と同じ選び方)。supportcase42 の LP 緩和は 17.3 秒で最適 7.3435388 (HiGHS と相対 6e-8)。
- 破綻しない LP の道筋は変わらない。P 1 スレッド (種 1〜3、60 秒、348 回): 1.005 [0.999, 1.010]、最適 126 → 126、1.2 倍を超えて動いた組 0、食い違い 0。
- 確かめ: check_default 全部一致 (70010bfd6 以降の基準)、cargo test 425 通過、fuzz 7 本は誤答 0。

## 2026-11-27: 経路集約ですき間のある行も使う ENOMOTO_MIP_PATHH_SLACK を既定にする (採用、利用者の判断)

記録: analysis/rootbound_20261126/README.md。`=0`・`off` で以前の形。

- gap240 の型 3 (根の下界)。経路集約 (path_highs、HiGHS の移植) は、LP で両側にすき間のある行を出発にも相手にも使っていなかった。
  SCIP の sepa_aggregation は、すき間のある行も近い側を選んで使う。すき間は cMIR の中で連続変数として扱われる。新しい閾値はない。
- 根の下界 (1 スレッド・種 1): istanbul-no-cutoff 71.0 → 91.9 (SCIP 129)、net12 79.5 → 85.0、neos-873061 104.7 → 105.0。
  SCIP の前処理後の istanbul では 96.3 → 108.3 (SCIP 132)。
- P (58 問 × 種 1〜3 × 60 秒): 1 スレッド 1.003 [0.981, 1.025]・解けた 120 → 120、4 スレッド 0.997 [0.980, 1.014]・137 → 138、食い違い 0。中立なので、利用者の方針 (中立なら入れる) で既定にした。
- 1 スレッドの道筋が変わった (check_default: exp-1-500-5-5・qnet1・mik-250-20-75-4 のノード数、目的値は同じ)。基準を書き直した。
- 確かめ: fuzz 7 本 (既定) と 4 スレッドの fuzz_objint 1000 ×2・fuzz_slack 1000 ×2 は誤答 0。cargo test 425 通過。

## 2026-11-27: 難しさを自動で合わせる大近傍探索 ENOMOTO_MIP_ALNS (alnsc の形、`1b`) を既定にする (採用、利用者の判断)

記録: analysis/alns_20261126/README.md (8・9・10 節)。`=0`・`off` で以前の形 (木の大近傍探索の 6 本の腕)。

- CP-SAT の adaptive LNS を木の大近傍探索の中に移した。
  - 近傍は rins・random・graph の 3 本。
  - 難しさは AdaptiveParameterValue の乗算で動かす。近傍は UCB1 で選ぶ。状態は全スレッドで共有する。
  - 1 回の呼び出しを `LNS_CALL_MIN` ずつに分けて続ける。サブ MIP の中では使わない。
- 1 スレッドの予算 b: 大近傍探索の割合を、木と ALNS-CP の「手間あたりの Φ の減り」の比のシグモイドで決める (`LNS_TIME_MIN`〜`HEUR_ROLE_FRAC`)。
  - Φ は主ギャップ × 開いたノードの重み (Σ 0.5^深さ)。
  - ALNS-CP の効き目は、暫定解が変わる前々回からの窓で測る。新しい閾値はない。
- 結果:
  - P (58 問 × 種 1〜3、60 秒): 4 スレッド 0.989 [0.960, 1.018]・解けた 138 → 139、1 スレッド 0.989 [0.972, 1.006]・118 → 120。全回で 1.25 倍超の遅れなし。
  - 上界の弱い 10 問の primal integral (種 1、120 秒): 1 スレッド 7.982 → 7.419、4 スレッド 6.349 → 6.247。
  - 返した解を SCIP の checkSol で確かめた (10 問 × 1・4 スレッド): 誤りなし。
- 1 スレッドの道筋が変わった (check_default: mik-250-20-75-4 3703 → 3657、markshare_4_0 272319 → 248404。目的値は同じ、2 回解いて同じ)。基準を書き直した。
- 確かめ: fuzz 7 本 (既定・4 スレッド) は誤答 0。cargo test 425 通過。

## 2026-11-27: 再分解を分解と求解の手間の釣り合いで決める ENOMOTO_LU_REFAC_BAL (`k`) を既定にする (採用、利用者の判断)

記録: analysis/lpgap_20261126/README.md (9 節)。`=0`・`off` で以前の形 (合成の時計 16 × 分解の見積り と fill の上限)。

- 双対単体法とクロスオーバー (`BasisKernel::check_after_update`) の再分解の時期を、分解 1 回の手間 B と、分解してから k 回の更新で増えた求解の手間 S_k の釣り合い
  (直近 k/2 回の 1 反復の手間 × k ≥ B + S_k) で決める (古典的な再分解の周期の最適化。新しい閾値はない)。fill の上限は使わない。
- 分解の手間 B は、実際の秒に合わせて較正した数え方 34 m + 100 nnz(L+U) + 3 × 消去の積和 (424 回の分解の当てはめ、`src/params.rs` の `CAL_BUILD_*_COEF`)。
  ticks の LU にもこの値を足す。決定的 (1 スレッドの道筋は時間で揺れない)。既定の見積り (80 m + 60 nnz) は密な基底で 3.6〜24 倍軽く、16 倍の時計が
  疎な LP では待ちすぎ (uccase12: 更新が千回以上)、密な基底では分解し直しすぎ (cod105 のクロスオーバー: 5 回ごとに 1024 × 1024 の分解) だった。
- LP 単独: cod105 の megiddo の押し出し 17.05 秒 (分解 65 回) → 0.47 秒 (1 回)、uccase12_rel 168 → 133 秒。dano3_3_fix は 19.3 → 23.3 秒 (遅い向き)。
- P (58 問 × 種 1〜3、60 秒): 1 スレッド 0.982 [0.941, 1.025]・最適 122 → 119、4 スレッド 0.999 [0.964, 1.037]・136 → 141。食い違い 0。
  - 1 スレッドの −3 (mc11 種 2・3、roll3000 種 3、nw04 種 3 を失い、physiciansched6-2 種 2 を得る) は、どれも既定でも 54〜58 秒の 60 秒の境目か、
    道筋の違い。ノードの速さ (ノード / 秒) は同じで、LP が遅くなったものはない。
  - nw04 は種 3 つとも 1.25 倍超遅いが、切り分け (`kr`: ticks の LU は既定の見積りのまま) でも同じ道筋で、元は ticks の予算ではない。再分解の時期が変わって
    縮退した LP の頂点が変わり、既定では根で閉じる道筋 (ノード 0) から外れて前処理をもう一度まわす。1 反復の速さは変わらない。
    既定の道筋は種によらず 1 本なので「種 3 つとも」は 1 回の外れ。道筋の違いだけによる害なので、利用者の方針により仕組みの害には数えない。
- 1 スレッドの道筋が変わった (check_default: exp-1-500-5-5 5 → 9、mik-250-20-75-4 3657 → 3937、markshare_4_0 248404 → 240417。目的値は同じ、2 回解いて同じ)。基準を書き直した。
- 確かめ: fuzz 7 本は誤答 0。cargo test 425 通過。

## 2026-11-27: 変数は M.add_variable で作る (Variable(...) と暗黙の現在のモデルを廃止、利用者の判断)

- 変更: 変数の作り方を `x = Variable(float, 0, 10)` から `x = M.add_variable(float, 0, 10, name=None)` に改めた。
  - `Variable(...)` を直接呼ぶと TypeError (案内つき)。`Variable` は型として残す (isinstance 用)。
  - `Model._stack` (最後に作った Model を「現在の Model」にするクラス変数のスタック) と `with M:` を廃止した。
- 理由:
  - どのモデルに入るかがコードの上で明らかになる。モデルを 2 つ作ると、後のモデルに黙って入っていた。
  - スタックが Model を持ち続けるので、使い終わった Model (Rust 側の行列も) が解放されなかった。
  - スタックはプロセス全体で共有なので、スレッドごとに別のモデルを組むと混ざりえた。
  - `add_constraint`・`set_objective` と同じく、モデルのメソッドにそろう (gurobipy の addVar、highspy の addVariable と同じ形)。
- 速さ (この機械で測った値):
  - 変数を for で 1 つずつ作るのは、1 個あたり約 1.4〜2.3 マイクロ秒 (10 万個で 0.14 秒、100 万個で 2.3 秒)。まとめて作る口は足していない。
  - 遅いのは式の組み立てで、組み込みの `sum` は途中の和を毎回複製するので項の数の二乗の手間 (2000 項 0.016 秒、4000 項 0.065 秒、8000 項 0.27 秒)。
  - `quicksum(...)` を足した (1 つの Function に足し込む。10 万項で約 0.1 秒)。`Function.__iadd__`・`__isub__` もその場で書き換える形にした (変数そのものは書き換えず、新しい式を返す)。
- 書き換え: tests・examples・scripts・benchmarks・analysis の台本 (計 38 本) の `Variable(...)` を `M.add_variable(...)` にした。README・DESIGN も直した。
- 確かめ: Python のテスト 69 件通過 (新しいテスト 5 件を含む)、examples/smoke_test.py、fuzz_slack 50 本 (食い違い 0)。
- 注意: 書き換えた台本は新しい Python 側 (この版以降) でしか動かない。古いビルドを入れたままの環境では、merge の後に `pip install -e .` が要る。

## 2026-11-27: 分枝の得点を SCIP の relpscost に寄せる ENOMOTO_MIP_RELPS は閉じた (不採用、利用者の判断。既定オフのまま残す)

- 記録: analysis/relps_20261127。
- SB_ADAPT が P の 4 スレッドで外れた元は f_A だった。f_A は強分枝の予算を HiGHS の大きさにし、退化のノードでも強分枝する部分。
  - これで強分枝の LP が 2〜4 倍に増えた。f_A だけを止めると既定並みに戻る (mc11 4T 27.3 秒、既定 28.6 秒)。スレッドの取り合いの証拠はない。
- 試作 (文字で選ぶ):
  - `u`: 強分枝したノードで、強分枝していない信頼できない列の点数に n/(n+thr) を掛ける。SCIP の bestuninit を信頼度つきにしたもの。
  - `c`: 反復上限で止まった強分枝の子も、観測に数える。
  - `r`: 根の強分枝の反復を、予算に数えない。
- `u` の P (60 秒): 1 スレッド +4.0% [−0.0, +9.5]、4 スレッド (種 1) +1.0% [−1.9, +4.3]。解けた数は同じ。
  当方では強分枝がノードの 1〜10% でしか起きないので、効く場面が少なく、効いたときは道筋の揺れとして出る。`c`・`r` は 5 問で良し悪しがはっきりしなかった。
- 確かめ: fuzz 7 本は `ENOMOTO_MIP_RELPS=ucr` で誤答 0。cargo test 426 通過。
- 訂正: `ENOMOTO_T_MIP_MINREL=0` は強分枝を止めていなかった。この値は擬似費用の混ぜ方 (pseudocost.rs) だけに使われ、選び方の信頼度の判定には使われていない。
  そのため、treegap_20261123 の「当方の強分枝は木を小さくしていない」という結論は根拠が崩れる。強分枝を本当に止めるには `ENOMOTO_T_MIP_SB_MAXCAND=0` などが要る。

## 2026-11-27: 締め付けだけの周の前処理のかけ直しを既定に (`ENOMOTO_MIP_PRR_TIGHT=o`、利用者の承認)

- 変更: プロービングが固定 0 本で境界を締めただけの周でも、締めた境界で前処理 (係数の強化) をかけ直し、またプロービングする、を繰り返す
  (`src/mip/mod.rs` の `represolve_after_probe`・`prr_tight_mode`)。止めは SCIP の `presolving/abortfac` と同じ形 (その周の固定と締め付けが列の数の 0.0008 倍に届かなければやめる)。
  固定のある周は従来の規則 (`PRR_MIN_FIXED`・`PRR_MIN_ROW_FRAC`・`PROBE_REPRESOLVE_MAX`) のまま。`ENOMOTO_MIP_PRR_TIGHT=0` (か `off`) で従来の形に戻る。新しい閾値はない。
- 理由 (analysis/rootbound_20261126 の 6 節): istanbul-no-cutoff (連続の信頼度の変数の鎖と Big-M=1 の行) では、プロービングの締め付けが鎖を 1 段ずつしか進まず、
  かけ直さないと根の LP が弱いまま。`=o` で 11 周回り、根の下界 107.7 → 143.4 (SCIP 129.4)、1 スレッドで既定は 600 秒で解けないものが 535 秒で最適 204.08。
- P (`analysis/rootbound_20261126/prrto/`、58 問 × 種 1〜3、60 秒、696 回、crash 0、食い違い 0):
  - 1 スレッド: 1.001 [0.999, 1.003]、解けた 121 → 121、全種 1.25 倍超の遅れなし。ノード数が既定と変わったのは blend2 だけ (1 秒未満)。
  - 4 スレッド: 1.013 [0.990, 1.037]、解けた 140 → 141。noswot (1.60、全種) と mc11 (1.28) が遅れたが、揺れと切り分けた:
    1 スレッドでは両方ともノード数が既定と同一。noswot を 4 スレッド・種 1 と 2 で既定と `=o` を並べて解き直すと、ノード数は 17613 / 47826 で両者一致
    (`=o` は noswot の道筋を変えない)。既定どうしでも種 2 は 9.4 秒 (P) と 46.9 秒 (解き直し) に揺れる。
  - 前の形 `=1` (固定のある周でも行の減り方の判定を外す) は misc07・dcmulti・nw04 の道筋まで変え、1 スレッド 1.006 [1.002, 1.010] だった。`=o` でこの害を除いた。
- check_default は全部一致 (6 問とも道筋が変わらない) ので、`ref_default.json` は書き直していない。
- 確かめ: cargo test 426 通過、fuzz 7 本 (release019 の fuzz.sh と同じ組、既定) は誤答 0。

## 2026-11-28: 双対の議論による行の等式化を既定に (`ENOMOTO_MIP_DUALEQ=1`、利用者の承認)

- 変更: 前処理の最後に、双対の議論で不等式行を等式にし (`src/mip/mod.rs` の `dual_row_equalities`)、2 列の等式があれば前処理をかけ直す。
  かけ直しで行か固定でない列が減ったときだけ使い、減らなければ等式にする前の問題に戻す。`ENOMOTO_MIP_DUALEQ=0` (か `off`) で従来の形に戻る
  (`dualeq()`、`env_def!`)。新しい閾値はない。
- 理由: 方針「中立なら入れた方が良い」。presolve2_20261111 では 58 問 × 種 4〜6 で +0.1% [−3.4%, +3.2%]、解けた +1、害なし。
  neos859080 では前処理が 160 → 120 行 (固定でない列も 160 → 120) になり、1 スレッドで実行不能を示すまで 5.2 秒・15461 ノード → 2.5 秒・5221 ノード。
- P (analysis/dualeq2_20261127、58 問 × 種 1〜3、60 秒、1・4 スレッドで各 348 回、落ち 0。4 スレッドは HwBw):
  - 前処理が変わるのは 4 問 (neos-960392・flugpl・binkar10_1・beavma) だけ。1 スレッドでは残りの 54 問 × 3 種がノード数まで既定と一致した。
  - 1 スレッド: 解けた 127 → 127、sgm(1) 11.50 → 11.56。4 スレッド: 解けた 141 → 141、sgm(1) 7.59 → 7.68 (遅れの多くは前処理の変わらない問題で、道筋の揺れ)。
  - binkar10_1 は時間が 1.0〜1.3 倍に延びる (前の記録と同じ向き)。neos-960392 は 1 スレッド種 1 で遅れ、4 スレッド種 1・2 で速くなった (どちらも 1〜2 秒)。
- check_default は全部一致 (6 問とも道筋が変わらない) ので、`ref_default.json` は書き直していない。
- 確かめ: cargo test 428 通過。fuzz 7 本は `DUALEQ=1` (既定化の前) と既定化した木の既定で、1・4 スレッドとも誤答 0。

## 2026-11-28: 再スタートの閾値を緩め、根の再スタートで引き継ぐものを足す形を既定に (`ENOMOTO_MIP_RSTLOOSE=tpci`、利用者の承認)

- 変更 (`src/mip/solver.rs` の `rstloose`・`rst_fac`、`env_def!`): `ENOMOTO_MIP_RSTLOOSE=0` (か `off`) で従来の形に戻る。
  - `t`: 再スタートの固定の割合の閾値を、既存の最も緩い値 0.01 (`ENOMOTO_T_MIP_RESTART_FIRST_FAC`) にそろえる。対象は `RESTART_FAC` 0.025 (根の最後の 2 回目以降)、
    `EARLY_RESTART_FRAC` 0.025、木の中の `TREE_RESTART_FRAC` 0.05・`TREE_RESTART_INC2_FRAC` 0.1。新しい閾値はない。
  - `p`: 根の再スタートでも、LP にないカットプールのカットを持ち越す (`RESTART_ROOT_CUTS` の `p` と同じ道)。
  - `c`: 擬似費用 (観測があれば) を持ち越す。`i`: プロービングの含意 (conflict_edges) を持ち越す。`c`・`i` を持ち越すと固定列の落とし (`RESTART_DROP_FIXED`) は使わない。
  - 部分 MIP では p・c・i は効かない。
- 理由: 方針「再スタートの閾値はなるべく緩めに」「中立なら入れる」。小さな問題 (1 スレッド・種 1) では、ROOTRESTART2 の am で遅れた p200x1188c の型が `t` で直り
  (5.93 → 1.36 秒)、h80x6320d の `t` だけの損 (32.9 → 42.6 秒) は p・c・i の持ち越しで消えた (31.7 秒・3 ノード)。棚卸しは analysis/rootrestart_20261126 の 10.1 節。
- P (analysis/rootrestart_20261126 10.4 節、58 問 × 種 1〜3、60 秒、1・4 スレッドで各 348 回、crash 0、食い違い 0):
  - 1 スレッド: 0.998 [0.989, 1.007]、解けた 125 → 127 (mzzv42z 種 1・3、mc11 種 3 が増え、nw04 種 3 が 60 秒の境目で減る)。
  - 4 スレッド: 1.003 [0.986, 1.021]、解けた 141 → 141。
  - 見立て: fiber は全種 1.25 倍超 (0.5〜0.6 → 0.8〜1.0 秒) だが 1 秒未満なので重く見ない。10teams (1.38)・neos5 の遅れは道筋の揺れと見る。
  - 次の手: 閾値を緩める場所を絞る形 (例: 根の最後だけ緩め、木の中は従来のまま) を比べる。
- check_default: mik-250-20-75-4 のノード数が 3937 → 3287 に変わった (目的値は同じ。2 回解いて同じ) ので `ref_default.json` を書き直した。
  ほかの 5 問は一致。`ENOMOTO_MIP_RSTLOOSE=0` を渡すと前の基準と 6 問とも一致する。
- 確かめ: cargo test 428 通過。fuzz 7 本と fuzz_bigact 2 本は `RSTLOOSE=tpci` (既定化の前) と既定化した木の既定の両方で誤答 0
  (analysis/rootrestart_20261126 の `fuzz_rl.out`・`fuzz_rldef.out`)。

## 2026-11-28: 並列のサブ MIP を待つ間に主がダイビングを回す ENOMOTO_MIP_PAR4ROLE=d を既定にする (採用、利用者の判断、方針「中立なら入れる」)

記録: analysis/par4role_20261127 (3〜6 節)。`=0`・`off` で以前の形。値を渡すとその文字だけになる (`a`・`b`・`s`・`w` は既定オフの試作のまま)。2 スレッド以上の外側の求解だけで働く。

- 診断 (3 節): 4T で伸びない 13 問をスレッドごとに測ると、遊んでいるスレッド秒の 78% は根にあった (木はほぼ 4 本とも動いている)。
  - 根の長さは、主が 1 人で回す仕事で決まる。順の根のヒューリスティクス、並列のサブ MIP の待ち、カットの周、背景のカットの待ち。
  - 空いたスレッドに解探しを足す試作 (`a`・`b`) は、根を縮めなかった (13 問 0.970、根の遊び 1173 → 1169)。
  - 根のカットの周の並列の分離が働かないのは、既定の経路集約 (HiGHS の移植) に並列の形がないため (6.1 節)。
- `d`: 外側の根で並列のサブ MIP を全部待つ間 (`join_submips`)、1 ms ずつ眠る代わりに、主がダイビング 3 種と Feasibility Pump を 1 つずつ回す。
  - 待っているサブ MIP が全部終わる (か一時停止する) と、回しているものも `time_up` で止める。待ちより長く根を延ばさない。
  - 最初の形 `s` は局所探索も回していた。局所探索は自分の時間の枠で走り `time_up` を見ないため、短い問題で根を延ばし、P で 1.062 [1.030, 1.098] の害だった。外したのが `d`。
- P の 4T (58 問 × 種 1〜3、60 秒、3 人で種を分担、ビルド a03425033): 1.010 [0.988, 1.040]、解けた数 141 → 141、食い違い 0、全種で 1.25 倍超遅い問題なし。
- supportcase7・CMS750_4 (4T・600 秒・種 1〜3): 0.980・0.977。CMS750_4 の以前の 1 回だけの遅れは木の段の揺れだった。
- 得は今の版では小さい。
  - P で `d` が解を見つけたのは 174 対のうち 3 対。60 秒では並列のサブ MIP の待ちがもともと短い。
  - supportcase7 は、`s` の頃は根の暫定解を -1109.5 → -1131.6 にしていた。DUALEQ・RSTLOOSE の既定化の後は、既定でも根で同じ解に着く。
  - 効くのは「根の並列のサブ MIP の待ちが長く、暫定解がまだ悪い」問題。
- 1 スレッドの道筋は変わらない (check_default の 6 問は一致。`=0` でも一致)。
- 確かめ: fuzz 7 本 (1・4 スレッド、既定) は誤答 0。cargo test 428 通過。

## 2026-11-28: 誤答の直し: 幅の小さい列の固定が等式の行に残す破れの予算 (fuzz_domcol の種 1399)

- 見つけ方: PREGD (analysis/pregd_20261128) のために書いた、支配列を狙う fuzz (`analysis/pregd_20261128/fuzz_domcol.py`) の種 1399。
  10 列・8 行の小さな MIP で、HiGHS は最適 -52.788 (その解は元の問題で 1e-9 の内で実行可能)、当方の既定は「Presolve: the problem is infeasible」。
  `ENOMOTO_MIP_PRR_TIGHT=0` か `ENOMOTO_MIP_DOMCOL=0` では正しく解けた。
- 原因: 幅の小さい列の固定 ([`fix_tiny_width_columns`]、プロービングの後などに呼ぶ) は、固定で等式の行に残る破れを
  `1e-9 (1 + |右辺|)` まで許していた。ところが固定した列の項を右辺へ移すと右辺が小さくなり、前処理の伝播の許容
  `1e-9 (1 + max(Σ|項|, |b|))` を破れが越えることがある。
  - 種 1399: 等式 `3 x3 + 3 x4 + 2 x6 = 5.973079855275564` で、x6 は行から 1.486539927637782 にちょうど決まる。
    締め付けのかけ直しの後のプロービングが x6 を幅 2.5e-9 の区間の下端 1.4865399251512 に固定した (破れ 5e-9、予算 7e-9 の内)。
  - 行は `3 x3 + 3 x4 ∈ [3.000000005, 3]` (上限は平行な行から) になり、続いて支配の固定 x4 = 0 (同じ列で費用 5 < 6、正しい固定) が入る。
  - 伝播が `-3 x3 <= -3.000000005` を、破れ 5e-9 > 許容 4e-9 として実行不能と判定した。
  - `PRR_TIGHT=o` (2026-11-27 に既定化) は、かけ直しの周が増えてこの道筋を通しただけ。仕組みは `PRR_TIGHT=0` でも同じ形の問題で起こりうる。
- 直し: 等式の行の予算を、候補の列を固定して右辺へ移した後の右辺 `b − Σ a_ij v_j` でも測り、小さい方を使う (`src/mip/mod.rs` の `fix_tiny_width_columns`)。
- 同じ fuzz で出たほかの食い違い 3 件は当方の誤りではない。
  - 種 2880・6174 は HiGHS 1.15.1 の前処理の誤り (HiGHS を前処理なしで解くと当方と一致)。
  - 種 6532 は許容誤差の差 (HiGHS の解が 1e-9 で元の問題を満たさない)。
- 確かめ (直した版、既定・`ENOMOTO_MIP_PRR_TIGHT=0`・`ENOMOTO_MIP_PREGD=pg`):
  - check_default は全部一致 (6 問とも道筋が変わらない)。cargo test 428 通過 (既定・`PRR_TIGHT=0`)。
  - fuzz 7 本 (release019 の fuzz.sh の組) は誤答 0 (既定・`PRR_TIGHT=0`)。`PREGD=pg` も誤答 0。
  - fuzz_domcol 種 0〜5999: 既定・`PRR_TIGHT=0`・`PREGD=pg` のどれも食い違いは種 2880 (HiGHS の前処理の誤り) だけ。
- **0.2.0 (PyPI) でも同じ仕組みの誤答がある**: 0.2.0 を別の venv に入れて fuzz_domcol 種 0〜9999 を回すと、種 4631 (8 列・6 行) で
  実行可能な問題 (HiGHS の最適 0.6868、その解は実行可能) を実行不能と判定した (ほかの食い違いは HiGHS 側の 2880・6174 と許容誤差の 6532)。
  - 0.2.0 でも `ENOMOTO_MIP_NO_TINY_WIDTH_FIX=1` か `ENOMOTO_MIP_DOMCOL=0` で正しく解ける。
  - 0.2.0 の版 (f0eab475f) に今回の直しだけを当てると、4631 は正しく 0.6868 になる。
  - 直しの前の今の版 (31597100e) では、4631 は正しく、1399 が誤る (0.2.0 の後の変更で、誤る種が入れ替わった)。
  - 種 1399 は 0.2.0 では誤らない (`PRR_TIGHT=o` の既定化の後だけ)。

## 2026-11-28: ENOMOTO_MIP_ENUM_ADAPT=1st と ENOMOTO_MIP_NODEROWS_ADAPT=r0k23p (+ NRA_SHARE=1) を既定にする

- 出どころ: c2c の土台の部品を 1 つずつ今の既定に足して測った (analysis/base1_20261128)。版 3f3054603、P (58 問) × 種 1〜3 × 1・4 スレッド、60 秒、2088 回。
  - enum (ENUM_ADAPT=1st): 1 スレッド 1.008 [0.998, 1.017]・解けた数 126 → 126、4 スレッド 0.998 [0.983, 1.013]・141 → 141。全種 1.25 倍超の遅れなし。
  - nra (NODEROWS_ADAPT=r0k23p + NRA_SHARE=1): 1 スレッド 1.006 [0.994, 1.018]・126 → 125、4 スレッド 0.995 [0.984, 1.007]・141 → 140。
    解けた数の −1 は 60 秒の上限すれすれの入れ替わり (mzzv42z 種 3 の既定 56 秒など)。4 スレッドの gr4x6 (0.03 → 0.05 秒) は固定費の揺れ。
  - 食い違い 0。どちらも中立で、利用者の方針 (中立なら入れる) により既定にした (利用者の承認)。
- 中身:
  - ENUM_ADAPT: 列挙の前処理・列挙とプロービングの繰り返し・締め付けでの前処理のかけ直しを全部使い、続けるかをシグモイドで決める (analysis/cutgap_20261123 8 節)。
    `s` は行を選ぶ途中・列挙の途中でも止める、`t` は主でないスレッドの前処理にも時計を置く (analysis/nrashare_20261126 7 節)。
  - NODEROWS_ADAPT: ノードで LP から外す行の割合を、閉じた葉の比から決める (analysis/nodespeed_20261123 8 節)。r0k23p は comboharm・nrashare の直しの組。
    NRA_SHARE は 4 スレッドで統計を全スレッドの合計で数える (1 スレッドでは何もしない)。
- 実装: `src/mip/mod.rs` の `enum_adapt_val` と `src/mip/solver.rs` の `nra_val`・`nra_share_on` を `env_def!` にした。`=0`・`off` で以前の形。
- 道筋: check_default の mik-250-20-75-4 (3287 → 3277)・markshare_4_0 (240417 → 265575) のノード数が変わった (目的値は同じ。2 回解いて同じ)。
  ref_default.json を書き直した。3 つを `=0` で渡すと前の基準と全部一致する。
- 確かめ: fuzz 7 本 (新しい既定) は誤答 0、cargo test 428 通過。全部品 (HEUR_ADAPT=1mkr・FP_STAGE3_LS=a・SB_PROBEBD・NO_LP を含む) の fuzz も誤答 0 (base1 3 節)。
- 見送り: SB_PROBEBD (+ NO_LP) は 4 スレッドで 1.024 [1.004, 1.045]、nu25-pr12・eil33-2・p0201 が種 3 つとも遅い小さな仕組みの遅れ。
  HEUR_ADAPT (+ FP_STAGE3_LS) は 600 秒で確かめ中。

## 2026-11-28: 同じ列の固定と一般の列への支配列を既定に (`ENOMOTO_MIP_PREGD=pg`、利用者の承認)

- 変更 (`src/mip/mod.rs` の `pregd`・`identical_col_fixings`・`dominated_binary_fixings_with`):
  - `p`: 係数が全く同じで型の同じ列の組で、費用の安い列を残し、ほかを下限に固定する (HiGHS の dominatedColumns の、等式の行での場合)。
    残す列を上げられるのは、上限が無いときか、両方 0-1 で同時に 1 にできないとき。
  - `g`: 0-1 の支配列の固定を、両側に有限の境界を持つ一般の整数・連続の列に広げる (整数の列が連続の列を支配することは使わない。HiGHS と同じ)。
  - `ENOMOTO_MIP_PREGD=0` (か `off`) で前の形。新しい閾値はない。
- 理由 (analysis/pregd_20261128): nw04 は同じ列が 41292 本あるのに、当方の支配列は衝突グラフの隣しか見ず 3440 本しか見つけていなかった。
  seymour1 は 921 列が [0,1] の連続列で、0-1 列しか見ない支配列の対象外だった。1 スレッド 600 秒で nw04 39.2 → 20.0 秒・seymour1 334.7 → 166.6 秒・
  supportcase7 349.0 → 234.5 秒。前処理の後の列は HiGHS とほぼ同じになる (46162 対 46189、928 対 890、12245 対 12184)。
- P (`analysis/pregd_20261128/pgp/`、174 問 × 種 1〜3、696 回、crash 0、食い違い 0):
  - 1 スレッド: 0.988 [0.967, 1.010]、解けた 124 → 124、nw04 0.53、害なし。
  - 4 スレッド: 0.989 [0.958, 1.020]、解けた 141 → 141、nw04 0.45。neos-3083819-nubu が全種 1.25〜1.35 倍 (既定で約 2 秒の問題で 0.5 秒の遅れ、
    1 スレッドでは遅れない)、10teams 1.27 (種で速くも遅くもなる、並列の揺れ)。
- check_default は 6 問とも一致 (道筋が変わらない) ので、`ref_default.json` は取り直していない。
- 確かめ (新しい既定): fuzz 7 本 (release019 の fuzz.sh の組) 誤答 0、cargo test 428 通過、fuzz_domcol (種 0〜5999) は既知の種 2880 (HiGHS 1.15.1 の
  前処理の誤り、HiGHS を前処理なしで解くと当方と一致) だけ。

## 2026-11-28: 列挙を縮みの効率で続ける形と、境界で満たされる行の掃除を既定に (`ENOMOTO_MIP_ENUM_ADAPT=1stz`・`ENOMOTO_MIP_ROWCLEAN=1`、利用者の承認)

- 変更 (`src/mip/mod.rs`):
  - `ENUM_ADAPT` の `z` (`enum_adapt_z`): 列挙を続けるか・次に何割の行を列挙するかのシグモイドの物差しを、時間の割合から
    「列挙の固定の数 / 列挙の手間 (列挙した行の自由な列の延べ本数)」に替える。係数は `ENUM_ADAPT` のまま (新しい閾値はない)。
    この求解の最初の列挙は上限つき (400 行・空振り 6) で、全部の行に広げるのはシグモイドが続けると決めた後。途中の止めも同じ物差し。
    前処理のかけ直しは既定の規則 (`PRR_TIGHT` の `o` を含む) のまま。既定は `1st` に `z` を重ねた `1stz`。`=1st` で前の既定、`=0`・`off` で切る。
  - `ROWCLEAN` (`drop_redundant_rows`): クリーク行の拡張の直後に、列の境界だけで両辺が満たされる行 (全部の列が固定された行を含む) を落とす。
    実行可能な点は変わらないので後処理は要らない。サブ MIP では使わない。`=0`・`off` で切る。
- 理由 (analysis/presize240_20261127 の 7・8 節): 前処理の後の大きさが HiGHS より大きい型 A (ex9・ex10) は、列挙を続ければ問題がほぼ消えるのに、
  時間の物差しのシグモイドが列挙を早く止めていた。1 スレッド・種 1 で、`1st` では ex9 53.4 秒 (根の LP 28298×7331)・ex10 時間切れ、
  `1stz` + `ROWCLEAN` では ex9 40.2 秒 (根の LP 0×0)・ex10 61.1 秒 (38×12)。HiGHS は 4.8・35.7 秒、SCIP は 30.7・439.7 秒。
- P (`analysis/presize240_20261127/p/res_P3_s*.jsonl`、58 問 × 種 1〜3、696 回、0c53b2d95、crash 0、食い違い 0):
  - 1 スレッド: 1.000 [0.995, 1.005]、解けた 122 → 122、害なし。
  - 4 スレッド: 1.006 [0.989, 1.022]、解けた 141 → 141。beavma が全種 1.4 倍ほど (根で解ける問題で 0.31 → 0.47 秒)、10teams 0.68。
  - 最初の形 (7 節) の 1 スレッドの費用 (1.022、解けた −4) は、かけ直しの規則の抜け (neos-960392) とサブ MIP での `ROWCLEAN` (noswot・h80x6320d) で、
    直した後は旧既定にも中立 (1.001・1.000、8.3 節)。
- check_default は 6 問とも一致 (道筋が変わらない) ので、`ref_default.json` は取り直していない。
- 確かめ (新しい既定): fuzz 7 本 (`analysis/nrashare_20261126/fuzz.sh`) 誤答 0、cargo test 428 通過、fuzz_domcol (種 0〜5999) は既知の種 2880
  (HiGHS 1.15.1 の前処理の誤り) だけ。

## 2026-11-28: BTRAN の全走査経路の O(m) の走査を分岐の少ない形にする ENOMOTO_LU_BTRAN_OUT を既定に (利用者の承認)

- 変更 (`src/simplex/lu.rs` の `btran_out_fast`、`env_def!`): `ENOMOTO_LU_BTRAN_OUT=0` (か `off`) で従来の形に戻る。
  - BTRAN の全走査の経路で、出力の並べ替えと非ゼロの記録 (`permute_btran_out_capture`) を分岐なしで作業領域 (`StepCapture::buf`) に書き、最後に上限と比べる。
  - `L^T` 段の前の非ゼロの数え上げを 256 個ずつの和にする。
  - 結果・判定はビット一致。新しい閾値はない。
- 根拠 (analysis/lpiter_20261127 9・10 節):
  - bnatt400 の根の LP で、BTRAN が 17.2 → 15.2 µs/反復。callgrind では、全走査の経路の 1 行あたり 22.8 命令だった部分。
  - LP の物差し (単体法・1 スレッド・3 回の中央値) では、`rtib` との組み合わせで Kennington が 0.93 倍。
    既定との組み合わせでは、Netlib・Kennington・Mittelmann とも雑音 (±4%) の範囲。
  - 得は全走査の経路の多い LP に限られるが、害はない (方針「中立なら入れる」)。
- 確かめ:
  - check_default は既定 (オン) でも `=0` でも全部一致し、基準は変わらない。
  - cargo test はオン・オフとも 428 通過。
  - fuzz 7 本 (fuzz_tiny 400×2・fuzz_highs 300・fuzz_objint 1000×2・fuzz_slack 1000×2) は誤答 0。
  - LP の fuzz (`scripts/lp_fuzz_vs_highs.py 2000`、simplex・auto) は不一致 0。
  - 記録は `analysis/lpiter_20261127/fuzz_btranout_default.out` と `fuzz_rtibou.out` (全部入り)。

## 2026-11-29: 最後の研磨を前処理つきにし、時間切れでは期限を渡し、裏の研磨を既定に (`ENOMOTO_MIP_POLISH_PRESOLVE=1`・`ENOMOTO_MIP_OVERRUN240=p`・`ENOMOTO_MIP_POLISH_BG=i`、利用者の承認)

- 変更 (`env_def!`。どれも `=0`・`off` で前の形に戻る):
  - `POLISH_PRESOLVE=1` (src/mip/mod.rs の `polish_presolve_mode`・`polish_presolved`):
    - 最適で終わらないとき (時間切れなど) の最後の研磨 (整数を固定した LP) を、LP の前処理 + 単体法で先に解く。期限は渡さない。
    - 解けなければ、温めた単体法へ回す。
    - この経路は双対値を返さないので、許容の漏れの上界 W は 0。最適の判定には関わらない場面だけで使う。
  - `OVERRUN240=p` (src/mip/solver.rs の `overrun240`): 求解の期限を過ぎてから返すとき、温めた研磨にだけ求解の期限を渡す。前処理つきの研磨には渡さない。
  - `POLISH_BG=i` (src/mip/solver.rs の `PolishBg`):
    - 2 スレッド以上の木で、暫定解が良くなるたびに研磨の頼みを置き、ノードを待っている従のスレッドが裏で研磨する。
    - 返すとき、返す解の研磨が済んでいれば、その結果を使い、最後の研磨を飛ばす。
    - 木の判断には使わない。1 スレッドは通らない。
  - 既定オフのまま残すもの: `POLISH_PRESOLVE=d`・`r`、`POLISH_BG=w`・`a`。
- 理由 (analysis/overrun240_20261127):
  - combo3 の 600 秒の回で上限を越えていた主な原因は、最後の研磨を期限なしに温めた単体法で解いていたこと。
    - 温めた基底は、整数の基底を外しカットの行を落とすと、ほぼ効かない。
    - cuanza は 41 秒、neos-873061 は 23 秒、thor50dday は 17 秒越え、kasavu は終わらなかった。
  - 前処理つきにすると、縮む型 (kasavu・cuanza・neos-873061・thor50dday) の研磨は 0.1〜2.2 秒。上限 + 0.2〜4 秒で、研磨した値を返す (8・10 節)。
  - 前処理で縮まない型 (dano3_5・snp) は、2 スレッド以上で裏の研磨の結果を使えた回だけ、越えが 0〜1 秒になる (9〜11 節)。
  - δ・r・w・a は、A + i より良くならなかった (10・11 節)。
- P (`POLISH_BG=i`、9.4 節、58 問 × 種 1〜3、60 秒):
  - 2 スレッド: 1.018 [0.983, 1.055]、解けた 132 → 135。10teams の遅れは揺れ (種 1〜8 で、既定 18.3 秒・i 16.8 秒)。
  - 4 スレッド: 0.992 [0.972, 1.012]、解けた 141 → 141、害なし。
- 確かめ (新しい既定、先端 227c1e24e 以降):
  - check_default は 6 問とも一致。最適で終わる回と 1 スレッドの木の道筋は変わらないので、`ref_default.json` は取り直していない。
  - fuzz 7 本 (`analysis/paridle_20261126/fuzz.sh`、1・2・4 スレッド) は誤答 0・not_solved 0。cargo test は 428 通過。
- 残る穴: 1 スレッドの dano3_5・snp (14〜30 秒越え)。研磨を内点法の点で止める試作 (`POLISH_IPM`、13 節) で扱う。

## 2026-11-29: 木の中の再スタートを前回の再スタートの得で弱める形を既定に (`ENOMOTO_MIP_TREEEFF=rpshg`、利用者の承認)

- 変更 (src/mip/solver.rs の `treeeff`・`tree_restart_due`・再スタートの引き継ぎ): 既定の TREEEFF を `rpsh` → `rpshg`。`=rpsh` で g を外した前の形に戻る。
  - g: 前回の再スタートで新たに固定できた列の数 k と、2 回目以降の再スタートの閾値の数 e (`ENOMOTO_T_MIP_RESTART_FAC` × 分母) から
    重み w = σ(ln((k + 1) / (e + 1))) を出し、木の中の再スタートに要る「木が大きい」の連続の回数を 1 / w 倍にする。
    新しい閾値は置かず、最初の求解は w = 1 (今のまま)。重みは再スタートの後の solver に thread_local で渡す。
- 理由 (analysis/t1primal_20261126 11・12 節): 30n20b8 は T1PRIMAL の早い解で、固定 0〜9 本の木の中の再スタートが 2〜3 回重なり、
  木を捨てて止まっていた。g で 2 回目以降が起きなくなり、tp の再スタートは 6 種で計 12 → 5 回、幾何平均 373 → 357 秒。
  既定 (T1PRIMAL なし) の 30n20b8 はノード数が全種で同じ。
- P (58 問 × 種 1〜3、60 秒、d3acc1051 の同じビルド): 1 スレッド 1.002 [0.998, 1.005]、解けた 130 → 130。
  4 スレッド 0.990 [0.972, 1.009]、解けた 140 → 141。どちらも全種 1.25 倍超の遅れなし。
  解けた組で道筋の変わったのは timtab1 (種 3 は 40 → 56 秒、1 回目の得 0 本で 2 回目が起きない)・mas76 (19.5 → 14.8 秒)・swath1。
- 確かめ (新しい既定、先端 0052c50e6 以降): check_default は 6 問とも一致 (最適で終わる 6 問は木の中の再スタートが 2 回に届かない) で、
  `ref_default.json` は取り直していない。fuzz 7 本 (analysis/t1primal_20261126/fuzz_g.sh、木の中の再スタートの判定を早めて g の道を通す) と cargo test は fuzz_gdef.out: 誤答 (bad・mismatch) 0、cargo test 428 通過。

## 2026-11-29: 最後の研磨を、反復の上限に当たったら内点法の点で止める形を既定に (`ENOMOTO_MIP_POLISH_IPM=i`、利用者の承認)

- 変更 (src/mip/mod.rs の `polish_ipm_on`・`polish_presolved_capped`・`polish_ipm`、src/mip/solver.rs、`env_def!`): `=0`・`off` で前の形に戻る。
  - 最適で終わらないときの最後の研磨で、前処理つきの単体法を、既存の反復の上限 `polish_iter_cap` (`G5SEQ_C` × (行 + 列)) つきで解く。
  - 上限に当たったら、内点法だけで解く。クロスオーバーも、その後の単体法の仕上げもしない。
  - 内点法の点が採れなければ、温めた研磨で仕上げる (期限なし、安全側)。
  - スレッドの数によらない。
  - 採る決まり:
    - 内点法の点が `is_feasible(FEASTOL)` の内で、目的値が今の値より悪くない (1e-9 相対の丸めの内) なら採る。
    - 今の解が許容の外のときだけ、双対ギャップの内まで悪くても採る。
  - W は、内点法の双対値で `tol_leak_bound` と同じ式で計算し、双対ギャップを引いて 0 で切る (下界が取れなければ 0)。
  - 新しい閾値は置かない。
- 理由 (analysis/overrun240_20261127 の 12〜13 節):
  - 研磨では基底は要らず、解だけが要る (利用者の指摘)。
  - dano3_5 の 1 スレッドの既定の研磨 14.2 秒のうち 7.6 秒は、クロスオーバーの後の単体法 (約 2.5 万反復) だった。
  - 内点法の本体は 2.6〜4.1 秒。
- 6 問 (13.6 節、def と I を同じ機械で):
  - dano3_5 の越え: 1T は 28.1 → 7.0 秒・27.3 → 6.8 秒、8T は 16.4 → 4.5 秒。返す値は既定と同じ。
  - そのほかは、上限の内で前処理つきの単体法が終わり、既定と同じ道筋。
- P (13.7 節、58 問 × 種 1〜3、60 秒):
  - 1T: 1.000 [0.997, 1.002]、解けた 124 → 124。
  - 2T: 1.007 [0.996, 1.018]、解けた 138 → 136。
  - 4T: 1.017 [1.000, 1.035]、解けた 141 → 139。
  - 解けた数の差 (neos5 の 3 回、neos-911970 の 1 回) は揺れ: この設定は探索が終わった後の最後の研磨でだけ読まれ、時間切れまでに解けるかを変えない。
- 確かめ (新しい既定、先端 aadb91a52 (TREEEFF の g が既定) 以降):
  - check_default は 6 問とも一致し、`ref_default.json` は取り直していない。
  - fuzz 7 本 (`analysis/paridle_20261126/fuzz.sh`、1・2・4 スレッド) は誤答 0・not_solved 0。cargo test は 428 通過。
- 2 スレッド以上で、内点法と単体法を同時に解く形 (最初の試作) は、負けたほうの打ち切りを待つ分が大きく、やめた (13.4・13.5 節)。
- 残る穴: snp 型 (上限の内で解けるが、単体法が 15〜19 秒かかる) の、1 スレッドの回と、裏の研磨を使えなかった回。

## 2026-11-29: 待ち行列のノードの保存した基底で効いていて外されたカットを足し直し、保存した基底をそのまま置く形を既定に (`ENOMOTO_MIP_RESTORE_MAP=b`・`ENOMOTO_MIP_HL2_D2=r`、利用者の判断)

- 変更 (src/mip/separation.rs の `restore_map`・`hl2_d2`、src/mip/solver.rs の `restore_node_basis`・`d2b_readd`、src/mip/queue.rs、`env_def!`): `=0`・`off` で前の形に戻る。
  - 待ち行列から取ったノードに付いた基底 (保存した時の行) を、今の LP の行へ写す。
  - ノードの分離の前に効いていないカットを一括で外す (`inactive_cut_mask`) ので、保存した時に効いていた (論理変数が非基底の) カットの行が消え、基底変数の数が合わなくなる。
    既定 (`tree_sep`) では、そのとき直前のノードの最適基底のまま解いていた。
  - 消える行の中身をカットの番号で取っておき (D2b の仕組み)、取り出したノードの基底を置く前に足し直して、保存した基底をそのまま置く。
  - 足し直した行は、効かなくなれば年齢 `ENOMOTO_T_MIP_D2B_AGE` (既存、5) ですぐ外す (`HL2_D2` の `r`)。
  - 新しい閾値は置かない。`RESTORE_MAP` の `i` (番号で写すだけ)・`s` (写した基底と今の基底を選ぶ) は試作のまま。
- 理由 (analysis/nodewarm_20261129):
  - 30n20b8 などで、待ち行列のノードの最初の LP は「基底が合わずに今の基底のまま」の回がいちばん重かった。30n20b8 では 1 本平均 1558〜2068 反復 (そのまま置けた回は 361〜438)。
  - P の 13 問でも同じ型があった。例: kasai 387 対 9、n5-3 561 対 34、qiu 449 対 50、timtab1 202 対 14。
  - 同じノードで両方の基底から解いて比べると (`ENOMOTO_MIP_RESTORE_CF`)、足し直して置いた基底が、ほぼ全ノードで今の基底より速い。
    反復の合計は kasai 139k → 56k、n5-3 23k → 7.1k、qiu 47.7k → 17.2k、timtab1 122k → 85k で、両方を見て良い方を選んだ場合の最良 (55k・7.0k・17.2k・83k) にほぼ届く。
  - 外された効いていたカットは、同じ番号では今の LP に戻っていない (番号で写すだけの `i` で写せた行は 6 問とも 0 本)。
  - 主実行不能の数や量で「どちらの基底から解くか」を選ぶ `s` は、いつも写すより悪かった。
- P (58 問 × 種 1〜3、60 秒、fc7b4d840、4 分担 696 回):
  - 1T: 1.003 [0.984, 1.023]、解けた 125 → 125。
  - 4T: 0.991 [0.978, 1.004]、解けた 140 → 141。
  - 食い違い 0、crash 0。
  - 1T の neos-911970 が 3 種とも遅い (2.27・1.52・2.34 倍)。ノードの LP の反復は同じで、ノードの数が 1.3〜2 倍。保存した基底から解くと別の最適頂点に着き、分枝の道筋が変わる。
    利用者の判断で、道筋の違いによる害として扱う。
- 確かめ (先端 47975b98d (POLISH_IPM・TREEEFF の g が既定) を merge した版):
  - check_default は mik-250-20-75-4 (3277 → 5065) と markshare_4_0 (265575 → 255209) のノード数が変わった。目的値は同じで、2 回解いて同じ。
    `ref_default.json` を取り直した (`ENOMOTO_MIP_RESTORE_MAP=0` で前の基準と全部一致)。
  - fuzz 7 本 (`analysis/nodewarm_20261129/fuzz_def.sh`、1・4 スレッド) は誤答 0。cargo test は 428 通過。

## 2026-11-29: 研磨を前の研磨の最適基底から温める形を既定に (`ENOMOTO_MIP_POLISH_REUSE=b`、利用者の承認)

- 変更 (src/mip/mod.rs の `polish_reuse_on`・`polish_warm_capped`、src/mip/solver.rs の `PolishBg`、`env_def!`): `=0`・`off` で前の形に戻る。
  - 裏の研磨 (`POLISH_BG`) は、取っておいた最適基底から、既存の反復の上限 `polish_iter_cap` つきの単体法 1 本で解く。
    - 基底がなければ、研磨を頼んだスレッドの LP の基底から解く。
    - 最適で終われば、その基底を取っておく (直近の 1 つ)。
    - 上限に当たる・解けなければ、今の経路 (前処理つき → …) へ。
  - 最後の研磨も、取っておいた基底があれば、まずそこから上限つきで温めて解く。
  - 1 スレッドは裏の研磨がないので変わらない。新しい閾値は置かない。
- 理由 (analysis/overrun240_20261127 の 16 節):
  - snp 型は、上限の内で解けるが、前処理つきの単体法が 15〜19 秒かかる。
  - 研磨の LP は元の問題の行だけで、整数の固定値だけが変わる。前の研磨の最適基底から温めれば、1000 反復ほど・0.5 秒で解ける。
  - snp 120 秒の越え: 4T は 17.0 → 1.2 秒、8T は 17.8 → 1.0 秒 (16.4 節)。
  - 再スタートの後の木で待っている従がいない回 (snp 600 秒の 2T・4T) には効かない。再スタートで基底を引き継ぐ直しは作らない (利用者の判断)。
- P (16.5 節、58 問 × 種 1〜3、60 秒):
  - 2T: 0.991 [0.972, 1.009]、解けた 137 → 138。
  - 4T: 0.993 [0.979, 1.007]、解けた 141 → 141。
  - 害なし。
- 確かめ (新しい既定、先端 72f031ec7 の上):
  - check_default は 6 問とも一致 (mik-250-20-75-4 は 5065、markshare_4_0 は 255209)。`ref_default.json` は取り直していない。
  - fuzz 7 本 (`analysis/paridle_20261126/fuzz.sh`、1・2・4 スレッド) は誤答 0・not_solved 0。cargo test は 428 通過。

## 2026-11-29: 主解発見の適応 (`ENOMOTO_MIP_HEUR_ADAPT=1mkr` + `ENOMOTO_MIP_FP_STAGE3_LS=a`) の既定化を見送る (利用者の判断)

- 既定オフの試作のまま残す (analysis/heurfp_20261128)。
- MIPLIB 240 問 × 1・4 スレッド、600 秒、種 1 (analysis/heurfp_20261128/s2、版 bb9540475、960 回、食い違い 0):
  - 1T: 1.006 [0.990, 1.023]、解けた 84 → 83 (既定だけ ns1208400・unitcal_7、heurfp だけ neos-933966)。
  - 4T: 1.009 [0.990, 1.029]、解けた 113 → 110 (既定だけ glass4・netdiversion・supportcase26)。
- 見送りの理由:
  - 比は中立だが、解けた数が 1T・4T とも減った。
  - swath3 (4T 1.69 倍) は、HEUR_ADAPT の FP の第 3 段がサブ MIP の中で満額の孫 MIP を出す仕組みの害 (analysis/comboharm_20261124/swath3.md)。
- それまでの計測: P (58 問・60 秒・種 1〜3) で 1T 1.011・4T 1.004 (analysis/base1_20261128)、狙いの問題の 600 秒で 1T 0.888・解けた数 +3、
  4T の遅れは種 1〜8 で揺れ (analysis/heurfp_20261128)。240 問では得が中立まで薄まった。
- FP の第 3 段の局所探索だけを既定に足す形 (`FP_STAGE3=1` + `FP_STAGE3_LS=a`) は別に測る。

## 2026-11-29: 内点法の並べ替えを止めの合図で待つのをやめる (`ENOMOTO_IPM_ORDER_DETACH`) と、interior rounding の期限を全体の期限までにする (`ENOMOTO_MIP_IPM_HEUR_GDL`) を既定に (止まらないのを止めるだけ)

- neos-3402454-bohle の 1 スレッド 600 秒が 900〜1000 秒たっても止まらなかった (analysis/hang_20261129)。
  - 根の interior rounding の内点法が、拡大系 (288 万 + 2904 次) の並べ替え (faer の AMD に 140 秒以上、METIS に数百秒) の中にいた。並べ替えは止めの合図を見ない。
  - interior rounding の壁時計の期限 (予算の 10 倍) も全体の期限で切っていなかった。
- 直し: パターンの非零が 200 万以上で止めの合図があるときは並べ替えを別スレッドで計算し、合図が立ったら待たずに戻る。interior rounding の期限を全体の期限までにする。
  どちらも `0` か `off` で前の形。期限の前に終わる回の結果は変わらない。
- 確かめ: bohle は 300.47 秒・600.55 秒で返る。cargo test 428、check_default 全部一致、fuzz 7 本と LP fuzz (分離の経路を全部の内点法で通す設定) で誤答 0。
- neos-2075418-temuka の越え (600〜606 秒) は止まらないのではなく、期限で止まった根のカットの LP の後始末の LP 1 本 (約 1 秒) の分。直していない。

## 2026-11-29: FP の第 3 段を、外側の求解だけで局所探索で回す形を既定に (`ENOMOTO_MIP_FP_STAGE3=m`・`ENOMOTO_MIP_FP_STAGE3_LS=a`、利用者の承認)

- 変更 (`src/mip/heuristics.rs` の `fp_stage3_val`・`fp_stage3_ls_val`、`env_def!`):
  - Feasibility Pump が解を出さずに終わったら、LP 解にいちばん近かった丸めの点を出発点に FJ2・Local-MIP を回す (SCIP の feaspump の stage 3 を、
    サブ MIP でなく局所探索で解く)。予算は「その求解の残りの 0.1 倍」と「10 秒」の短い方。暫定解があれば「それより良い」行を足す。
  - `m`: 外側の求解だけで回し、外側の根から出したサブ MIP の中では回さない。
  - `ENOMOTO_MIP_FP_STAGE3=0` (か `off`) で第 3 段を回さない前の形。`FP_STAGE3_LS=0` だけなら第 3 段をサブ MIP で解く (以前の試作の形)。
    `FP_STAGE3=1` はサブ MIP の中でも回す (P で遅い: 下)。HEUR_ADAPT (既定オフ) の `m`・f_g の扱いは `FP_STAGE3` を明示したかで今までどおり分ける
    (HEUR_ADAPT で `m` を付けない形は、第 3 段がサブ MIP の中で回らなくなる)。新しい閾値はない。
- 理由 (analysis/fpst3_20261129): 利用者の見立て「FP の第 3 段の局所探索は効きそう」の確かめ。既定では第 3 段は回っていなかった。
  - st3 (`=1`、サブ MIP の中でも回す): 1T 1.019 [1.003, 1.034]、4T 1.017。サブ MIP の中の第 3 段の秒 (1T で 347 回・102 秒) がそのまま足された
    (blend2 0.4 → 3〜7 秒、ノード数は同じ)。
  - st3m (`=m`): P (58 問 × 種 1〜3、696 回、crash 0、食い違い 0) で 1T 0.999 [0.996, 1.003]・解けた 124 → 125、4T 0.998 [0.980, 1.015]・141 → 139
    (減った 3 回のうち 2 回は第 3 段が回っていない並列の揺れ、1 回は 60 秒の際)。第 3 段は主の求解で 1T 10 回・解 6、4T 46 回・解 12。
    10teams の 4T は解を出した種で 23.9 → 8.1 秒・9.8 → 3.9 秒。中立なので、利用者の方針 (中立なら入れる) で既定にした。
- check_default は 6 問とも一致 (道筋が変わらない。mik-250-20-75-4 5065・markshare_4_0 255209 など) ので、`ref_default.json` は取り直していない。

## 2026-11-30: 写しの数をメモリの上限に収まる数に抑える (`ENOMOTO_MIP_MEMGUARD`)・遅い LP では毎反復期限を見る (`ENOMOTO_MIP_DL_SLOW`)・tableau の候補の非零の上限 (`ENOMOTO_T_MIP_TAB_MEMCAP`) を既定に (利用者の承認)

- 4 スレッドの OOM (neos-3402454-bohle・rail02) と、1 スレッドの bohle が止まらない件の直し (analysis/hang_20261129)。
- MEMGUARD: 写し 1 つの見積り s (非零 270 + 行・列 1700 + 450 MB) と上限 L から k = floor((L − 主の使用量) / s) 本までに、写しを作る並列 (木の従・強分枝・サブ MIP・
  背景のカット・解発見・同時実行の内点法・FJ) の同時の写しを抑える。効き目の小さいものから減らし、木の従を最後に残す。
- TAB_MEMCAP: tableau の候補の非零の合計を 1 億までにする (rail02 は目的値が伸びる間の予算なしの分離で 1 ラウンド 8〜11 GB)。
- そのほか既定: `ENOMOTO_IPM_ORDER_DETACH`・`ENOMOTO_MIP_IPM_HEUR_GDL`・`ENOMOTO_IPM_ORDER_BUSY` (内点法の並べ替えを止めの合図で待つのをやめる等)。
- 確かめ: bohle・rail02・kasavu の 1・4 スレッドが 600 秒で 600.3〜605.1 秒に返る (直す前は OOM・900 秒で kill)。check_default 全部一致、fuzz 7 本誤答 0、cargo test 428。
  P (1・4 スレッド) の確かめは別に報告する。

## 2026-11-30: LU の再分解の入口で求解の期限を見る (`ENOMOTO_MIP_REFAC_DEADLINE`、既定 1、`0`・`off` で前の形)

- ns1644855 1T の根の LP が、反復ごとの特異な再分解と巻き戻し (1 回 2〜4 秒) の連なりで期限を 20〜26 秒過ぎていた件の直し (analysis/nodewarm_20261129 の 7 節)。
- 期限 (ExtControl の時刻の上限) を過ぎたか止めの合図が立っていれば、再分解をせずに時間切れとして返す。手間の期限は見ないので、期限の前の道筋は変わらない。
- 確かめ: ns1644855 1T 600 秒が 625.6 → 603.4 秒。check_default は全部一致、fuzz 7 本 × 1・4T と LP fuzz 2000 × 2 で誤答 0、cargo test 428。

## 2026-11-30: 根の LP の最適面で端数の少ない頂点を選び直す試作 (`ENOMOTO_MIP_FACE_VERTEX`、既定オフ) を閉じる (利用者の判断)

- 試作 (`src/mip/solver.rs` の `Solver::face_vertex`):
  - 被約費用・双対値が 0 でない列・行を固定して、最適面に絞る。
  - その中で、端数を丸める向きの 2 つ目の目的で解き直し、端数の列の少ない頂点を探す。
  - 反復の上限は既存の `polish_iter_cap`。
  - 時期は 2 つで、`a` は根の最初の LP の後、`b` は根のカットのループの終わり。
- 確かめ: 次の 3 つで誤答 0 (analysis/facevertex_20261130)。
  - fuzz 7 本。
  - cargo test 428。
  - 双対退化した小さな問題の fuzz (`fuzz_face.py`) 10000 問。
- 6 問 (qap10・mushroom-best・pg5_34・fast0507・swath3・30n20b8) を 1T・600 秒・種 1〜3 で比べた。
  - 頂点を選び直せた回でも、端数の列の減りは 1〜5 本と小さかった。
  - 秒の差は、元に戻しただけの回でも出ていて、道筋の偶然の幅に入る。
  - a は 30n20b8 で 3 回のうち 2 回が時間切れになった。
- 結論: 良くなったと言える結果は無いので、P は回さずに閉じる。試作は既定オフのまま残す。
- 残る課題: 元に戻すときの解き直しで、最適の基底が変わることがある (道筋が既定と分かれる)。

## 2026-11-30: ALNS の 1 スレッドの予算を経過の差分ごとに積む (`ENOMOTO_MIP_ALNS=1bi`) と、再スタートの判定のカットの数え方を持ち込みと揃える (`ENOMOTO_MIP_NRA_K2Y=1`) を既定に (利用者の承認)

記録: analysis/whyoff_20261130/README.md (2.2・1.3・5・6 節)。前の形に戻す値: `ENOMOTO_MIP_ALNS=1b` (前の既定)、`ENOMOTO_MIP_NRA_K2Y=0`・`off`。

- ALNS の予算 b (`i`):
  - 前の形は「割合 × この求解の全体の経過 − 使った分」。暫定解が変わると割合が σ の真ん中に戻り、過去の経過の全体に高い割合が掛かって予算がまとめて出ていた。
    rococoC10-001000 1T では、100 秒の窓で 76〜84 秒を ALNS-CP に使っていた。
  - ノードごとに「割合 × 手間の経過の差分」を積む形にした (`HEUR_ADAPT` の `heur_adapt_extra` と同じ形)。新しい閾値はない。
- 再スタートの判定 (`NRA_K2Y`):
  - 判定 K・R の「効くカット」に足す `nra_k2_tight` は、プールの締まったカットを全部数えていた (kasai で 2655 本)。
    一方、実際に持ち込むのは `NODEROWS_ADAPT` の `3` の絞りを掛けた 3 本だった。数え方にも同じ絞りを掛けて揃えた。新しい閾値はない。
- P (58 問 × 種 1〜3、60 秒、両方を入れた形、696 回):
  - 1T 1.002 [0.996, 1.008]・解けた 123 → 122 (roll3000 種 3 の 60 秒の境目)。
  - 4T 0.983 [0.955, 1.011]・140 → 141。
  - 全種 1.25 倍超の遅れなし、食い違い 0。中立。
- check_default: mik-250-20-75-4 のノード数が 5065 → 5017 (目的値は同じ、2 回解いて同じ)。`ENOMOTO_MIP_ALNS=1b` で前の基準と全部一致する。`ref_default.json` を書き直した。

## 2026-11-30: 1 スレッドの遅れ (swath3・pg5_34) と木の中の再スタートの調べを区切る (`ENOMOTO_MIP_TREEEFF` の g は既定のまま、利用者の判断)

記録: analysis/why1t_20261130/README.md (結論の節、1〜13 節)。既定は変えない。

- swath3・pg5_34 の 1 スレッドの遅れ:
  - restore (RESTORE_MAP + HL2_D2)・TREEEFF の g・LU_REFAC_BAL のどれも、1 ノードの手間 (ticks / ノード) を増やしていない。差はノード数 (道筋)。
  - 道筋は決定的で、同じ構成・種なら機械によらずノード数が一致する。秒の差の一部は分担の機械の違いだった。
  - 仕組みの害は 1 つ: swath3 種 2 で、g が前回の得 (固定 1 本) で要る回数を 7 → 100 にし、固定 802 本の再スタートを止めた。
  - pg5_34 で restore を外すとノードが減る向きは、種 1〜10 で揃わない (6 種で減り、3 種で増える)。
- 再スタートの実績と次の再スタート (P 348 回 + 600 秒 50 回):
  - 問題の中で、前回の得 k_i は次の得 k_{i+1} を予測しない (ρ −0.05 [−0.31, +0.11])。まとめた相関 +0.8〜0.9 は問題の大きさの違いだけ。
  - 再スタートの効き目は、今の候補の得が弱く説明し (問題の中で ρ −0.29 [−0.47, −0.06])、前回の実績は説明しない。
- 固定の少ない木の中の再スタートを「再スタートしなかった場合」(`ENOMOTO_T_MIP_MAX_RESTARTS` で狙う再スタートの手前で止める) と比べた:
  - 最初の 1 回は固定 0 本でも得が多い (得 19・同 12・害 3)。固定が少ないこと自体は害の印にならない。
  - 2 回目以降は、2 つの版の 19 組で得 6・同 6・害 7。q・残りの見込み・下界の進み・効くカット・持ち込むカット・擬似費用の観測・ギャップのどれでも分けられず、
    ほぼ同じ時点の量で逆の結果になる組が pg5_34・mas74 で出た。結果は再スタートの後の道筋で決まる部分が大きい。
  - 新しい既定 (d26849728 以降) では、2 回目以降の木の中の再スタートは 600 秒・1 スレッドの 64 回中 6 回しか起きない。
- 区切った理由: 2 回目以降の得と害を判定の時点の量で分けられず、新しい閾値なしで判定に入れられる量がない。g (2 回目以降を遅らせる向き) は、
  平均して得も害もない 2 回目以降の再スタートを減らすので、害は小さいと見る。
- 試作 (既定オフで残す): `ENOMOTO_MIP_TREEEFF` の `n` (g の重みを前回と今の候補の得の大きいほうに) と `c` (今の候補の得だけで決める)。
  どちらも swath3 で効くが pg5_34 で害がある (n: 種 2 で 61251 → 69726 ノード以上、c: 種 1・2 で遅い)。fuzz 7 本 (1・4 スレッド) と cargo test 428 で誤答 0。

## 2026-11-30: 双対退化の強い木で分枝の点数を頂点の値に頼らない形に寄せる (`ENOMOTO_MIP_DEGEN_BRANCH=l` を既定に、利用者の承認)

- 変更 (`src/mip/solver.rs` の `select_branch`・`degen_branch_env`、`src/mip/pseudocost.rs` の `degen_w`・`degen_lin`・`hybrid_x`):
  - 分枝を選ぶノードごとに LP の双対退化の度合い d (非基底の列のうち被約費用 0 の割合) を測り、スレッドごとの単純平均 r から
    重み w = σ(10 ln10 (r − 0.8)) を決める。真ん中 0.8 は「双対退化のため強分枝なし」の基準、傾きは S4_DEGSCORE (HiGHS の computeLPDegneracy) の
    10^(10 d) で、新しい閾値はない。主の木だけ。
  - w の分だけ、推論・打ち切り・衝突の項の重みを 1 に寄せ、擬似費用の項の比を (1 − w) S_f + w S_u (S_u は端数を使わない単位あたりの伸び) にする
    (`=l`、利用者の案)。`=1` (端数を 0.5 に寄せる形)・`=m` (測るだけ) は試作として残す。`ENOMOTO_MIP_DEGEN_BRANCH=0` (か `off`) で前の形。
- 理由 (analysis/degenbr_20261130): ns1208400 は LP が強く双対退化していて、どの頂点に行き着くかで分枝が変わり、木が 2000〜26000 ノードに揺れていた。
  1 スレッド 600 秒・種 1〜3 の SGM: ns1208400 280.4 → 88.5 秒、30n20b8 496.3 → 306.6 秒 (3 種とも 1.4〜1.7 倍)。
  退化の無い問題では w は 1e-8 ほどで、ほぼ同点の候補の順位の入れ替えだけが起きる (qap10 は 3 種とも 1.2〜1.3 倍遅い、swath3 は両向き)。
- P (`analysis/degenbr_20261130/p/`、58 問 × 種 1〜3、60 秒、crash 0、食い違い 0):
  - 1 スレッド: 0.987 [0.966, 1.008]、解けた 122 → 124 (10teams)。
  - 4 スレッド: 1.002 [0.978, 1.026]、解けた 141 → 141。10teams 1.55 (全種 1.5 倍超の遅れ、既定 8〜29 秒 → 16〜55 秒)、noswot 0.65。
- check_default: markshare_4_0 のノード数が変わった (255209 → 216850、目的値は同じ。2 回解いて同じ) ので `ref_default.json` を書き直した。
  ほかの 5 問 (mik-250-20-75-4 は 5017) は一致。`ENOMOTO_MIP_DEGEN_BRANCH=0` で前の基準と全部一致する。
- fuzz 7 本 (release019 の fuzz.sh の組、既定): 誤答 0。cargo test: 425 通過・19 無視。

## 2026-11-30: 変数上下限を前処理の最後で一度だけ作り、全スレッドで共有する (`MipProblem::pre`、`ENOMOTO_MIP_PRE_VB`、既定 1、`0` で前の形。結果は変わらない整理)

- 変更:
  - `src/mip/problem.rs`: 前処理の最後に作る構造の入れ物 `PreStruct` (欄ごとに `Option`) と、`MipProblem::pre: Option<Arc<PreStruct>>` を足した。
    `from_rows` では空、`clone_without_implications` では写す。FMjE の作り直し (MCF の網・クリークのグラフ) と共通の入れ物で、MCF とクリークの欄は後で足す。
  - `src/mip/mod.rs` の `build_prestruct`: ROWCLEAN の後・対称性の検出 (`add_symmetry_rows`) の前に (利用者の決めた順: ROWCLEAN → 構造の検出 →
    従属な等式を消す → 対称性の検出)、変数上下限 (`cuts::VarBounds::from_rows`) を作って `pre.vb` に置く。サブ MIP は通らない。
    再スタートの後は前処理をかけ直して同じ所を通り、新しい問題で作り直す (古いものは持ち越さない)。
  - 引き継ぎ: `add_symmetry_rows` (対称性の行を後ろに足すだけ) と `DEPDROP=s` (含意される等式を消すだけ) は `pre` を持ち越す。
    双子の列の併合 (`merge_twin_classes`、既定) は消した列の項を行から除くので、`pre` を持ち越したうえで変数上下限だけを併合の後の行から作り直す。
  - 使う側 (`separation.rs` の最初の分離、`heur_scip.rs` の vbounds): `pre.vb` があればそれを使い、無ければ (サブ MIP など) 前と同じくその場で作る。
    今までは分離がスレッドごとに、vbounds が呼ぶたびに作り直していた。単体テスト・診断 (`cuts.rs`・`separation.rs` のテスト) の呼び出しはそのまま。
- 確かめ: 一時的な検査 (共有した変数上下限と、その場で作ったものの vub・vlb が一致することを分離のたびに確かめる) で、4 スレッド・30 秒の
  nw04・10teams・30n20b8・qap10・air05・fast0507・bppc4-08・gen-ip002・fiber・ns1208400・neos-911970・rout・noswot と check_default の 6 問が全部一致。
  check_default は既定・`ENOMOTO_MIP_PRE_VB=0` とも 6 問一致 (markshare_4_0 は 216850)。
- fuzz 7 本 (release019 の fuzz.sh の組、既定): 誤答 0。cargo test: 425 通過・19 無視。

## 2026-12-01: nra の外す強さを、外した行が LP に戻る割合で直す (`ENOMOTO_MIP_NODEROWS_ADAPT` の既定を `r0k23p` → `r0k23pu` に、利用者の判断)

- 変更 (`src/mip/solver.rs`・`separation.rs`):
  - node_cleanup_rows で nra が外した行の指紋を覚える。add_cut_rows で同じ指紋の行が加わったら「戻った」と数える (プールから戻った行も、分離で作り直された行も)。
  - 外す割合を f_u = σ(logit f_φ + ln((外したまま + 1)/(戻った + 1))) にする。
    - f_φ は今までの割合 (実行不能で閉じた葉の割合 φ から出す)。これを事前の見込みにし、戻り方を証拠として対数オッズに足す。
    - 観測のないうちは今までと同じ。新しい閾値はなく、スレッド数にもよらない。
  - `ENOMOTO_MIP_NODEROWS_ADAPT=r0k23p` で前の形に戻る。
- 理由 (analysis/whyoff_20261130 8・9 節):
  - neos-3627168-kasai では、外した行の 6 割強が LP に戻るのに外し続け、木が閉じにくかった。外す量を少し増やすだけで時間切れになる。
  - 300 秒・種 1〜3: 既定 263.9 / 172.3 / 116.7 秒 → 100.7 / 125.0 / 108.0 秒 (全部最適)。
  - rococoC10-001000 (600 秒) はほぼ同じ (戻る割合が kasai と同程度なので、外す量は増えない)。
- P (`analysis/whyoff_20261130/p/`、58 問 × 種 1〜3、60 秒、crash 0、食い違い 0):
  - 1 スレッド: 0.998 [0.992, 1.005]、解けた 125 → 125。
  - 4 スレッド: 1.000 [0.982, 1.019]、解けた 141 → 141。10teams 0.66・neos-911970 1.31 (どちらも 1 スレッドでは 1.00 前後)。
- check_default: mik-250-20-75-4 のノード数が変わった (5017 → 3969、目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。
  ほかの 5 問 (markshare_4_0 は 216850) は一致。`ENOMOTO_MIP_NODEROWS_ADAPT=r0k23p` で前の基準と全部一致する。
- fuzz 7 本 (release019 の fuzz.sh の組、既定): 誤答 0。cargo test: 428 通過・19 無視。

## 2026-12-01: MCF の網の欠けた節点の行を補って探し直す (`ENOMOTO_MIP_MCF_REPAIR` の既定を `a` に、`0`・`off` で前の形、利用者の判断)

- 変更 (`src/mip/mcf.rs`):
  - `mcf::extract` は、元の検出 (`extract_base`) の後に、欠けた節点の行を補った問題で探し直す (`extract_repaired`)。
    - 補う行は、品種ごとに流量保存の行を ±1 にそろえた和の符号反転。元の行の一次結合なので、実行可能集合は変わらない。
    - 網の節点の行の数 (Σ 節点 × 品種) が増えれば、補った網を使う。比べは大小だけで、新しい閾値はない。
  - 補った行は LP の行ではなく、網の中で元の行の組として持つ (`McfNetwork::virt`)。cut-set の集約で元の行に開く。
  - 補う行のうち、流量の候補の密度の上限 (既存の `MAXFLOWCANDDENSITY`) を超えるものは作らない。結果は変えずに、探し直しの手間を省く。
  - `=1` は、元の検出が失敗したときだけ補う。
- 理由と結果 (analysis/mcfrepair_20261130):
  - 補うと失敗から通るようになる問題は、223 問中 exp-1-500-5-5 と neos-3627168-kasai の 2 問。
  - 元の検出が通る問題でも、12 問で網が大きくなる (lotsize・tr12-30・timtab1 など)。
  - 従属な等式を消した nu25-pr12 (`DEPDROP=sb`) は、補うと元の網に戻る。
- 手間: 元の検出の 0〜約 2 倍 (大きい例は cuanza 1.09 → 1.96 秒)。根で 1 回 (再スタートごとに 1 回) だけ。
- P (58 問 × 種 1〜3、60 秒、版 133a09cef1、crash 0、食い違い 0):
  - 1 スレッド: 0.999 [0.995, 1.003]、解けた 127 → 125。減った 2 回 (mc11・roll3000) は、網の変わらない問題の時間切れのきわの揺れ。
  - 4 スレッド: 1.003 [0.983, 1.023]、解けた 141 → 141。
- 根の下界 (1 スレッド、NODE_LIMIT=1、種 1〜3) は揺れの中。
  - lotsize: 平均 1330641 → 1323074。
  - kasai: 平均 973546 → 974189。
- check_default: 6 問とも一致し、基準は変わらない (mik-250-20-75-4 3969、markshare_4_0 216850)。
- fuzz 7 本 (analysis/comboharm_20261124/fuzz.sh、`=a`): 誤答 0。cargo test: 429 通過・19 無視。

## 2026-12-01: 前処理の後の問題を連結成分に分けて成分ごとに解く (`ENOMOTO_MIP_COMPSPLIT` の既定を `1` に、`0`・`off` で前の形、利用者の判断)

- 変更 (`src/mip/compsplit.rs`、呼ぶのは `src/mip/mod.rs` の対称性の検出の前):
  - 前処理の最後で、自由な列 (下限 < 上限) を行でつないだ連結成分に分ける (`crate::graph::Dsu`、LP の成分分解と共有)。
  - 2 つ以上に分かれたら、成分ごとに別の MIP として入れ子の `solve_problem` で解き、状態・下界・暫定解を合わせる。成分の中では分け直さない。
    サブ MIP・再スタートの後では分けない。
  - 解く順は小さい成分から。時間は残り時間を、まだ解いていない成分の大きさ (非零 + 列) の比で配る。全部の成分を解いた後、時間切れの成分を
    残りの時間で前の暫定解から解き直す。各成分には全部のスレッドを渡す (配分はスレッド数によらない)。
  - 同型の成分は、形のハッシュ (列の並びによらない) で組にし、列の番号の順のまま、または組だけを並べた問題の対称性の検出で写せるものを写しにする。
    代表の 1 つだけを解いて解を写す (写した解が実行不能ならその成分も解く)。
  - 新しい閾値はない。値の文字は選べる形で残す: `d` (分けた数を stderr に)、`r` (全成分の根を先に解いて一時停止し、下界をそろえてから木)、
    `w` (`r` の根の段に残りの全部の時間)、`p` (成分を 1 スレッドずつ並べる比べ用)、`x` (衝突グラフ・含意の境界を成分に引き継がない)。
- 理由と結果 (analysis/components_20261201):
  - 256 問中、前処理の後に分かれるのは 9 問。大きく効くのは neos-5052403-cygnet (6 つのほぼ同じ大きさの成分) で、
    600 秒で既定 186 / 下界 181 (1T・4T とも時間切れ) → 最適 182 (1T 184 秒、4T 189 秒)。成分ごとの下界の切り上げが効く。
  - 12 問 × {1, 4} スレッド × 種 1〜3 (60 秒): 時間の幾何平均 1T 43.58 → 42.08、4T 42.66 → 41.60。良くなったのは seymour1 4T・cygnet 4T、
    悪くなったのは supportcase12 4T (暫定解。大きい成分の FJ/Local-MIP の当たり外れ)・icir97 1T・physiciansched6-2 4T。
  - P 58 問 × 1T × 種 1 (60 秒): 分けたのは 3 問 (fiber 1.6 → 0.9 秒、mzzv42z 50.8 → 45.8 秒、physiciansched6-2 22.0 → 23.6 秒)。
    分けない 55 問は最適で終わる問題は全部同じ、時間切れの 14 問はノード数のきわの揺れだけ。幾何平均 17.09 → 17.07。
  - physiciansched3-3 (600 秒) は 1T で下界が少し上、4T で大きい成分の根のカットが上がらず下界が 5164 低い (後で調べる)。
- check_default: 6 問とも一致し、基準は変わらない (6 問とも分かれない)。
- fuzz: 成分の fuzz (`scripts/mip_fuzz_components.py`、既定 1T 300・4T 300・`rd` 200) 誤答 0 (4T の seed 9537 の 1 件は
  `=0` でも同じで、こちらの解は実行可能で HiGHS の値より良い)。mip_fuzz_vs_highs 500・mip_fuzz_symmetric 300 誤答 0。cargo test: 432 通過・20 無視。

## 2026-12-01: 0-1 列 1 本で強制される等式行から、整数列にも 2 項等式を足す (`ENOMOTO_MIP_FORCEQ_INT` の既定を `1` に、`0`・`off` で前の形、利用者の判断)

- 変更 (`src/mip/mod.rs` の `forceq_int_rows`、呼ぶのは `TREE2_FORCEQ` の直後):
  - 3 列以上の等式行 `Σ a_k x_k + a_y y = b` で、0-1 列 `y` を 1 本選ぶと `y = 0`・`y = 1` の右辺が残りの列の活動の範囲 `[L, U]` の
    一方ずつに一致する (行が `y` の値ごとに強制される) とき、残りの列ごとに `x_k = v0_k + (v1_k − v0_k) y` の 2 項等式を足す。
  - 既定の `TREE2_FORCEQ` は残りが連続列の行に限っていた。これを整数列 (境界が整数) にも広げた。HiGHS が切り替えのない基本の規則でやっていること。
  - 許容誤差は `TREE2_FORCEQ` と同じ (`1e-9.max(8ε·大きさ)`)。新しい閾値はない。`TREE2_FORCEQ` で出た組とは重ねない。
- 理由と結果 (analysis/presaigio_20261201):
  - highschool1-aigio の `linkXY` (`Σ_{5 本} x − 5 y = 0`、全部 0-1) から x = y が 257040 本出て、前処理の後が 66100×228715 → 36316×44733
    (HiGHS は 24747×37087)。4T・600 秒で 解無し → 1206 (根の LP 23.8 秒)。
  - 256 問のうち効くのは 9 問 (aigio 以外は brazil3 13782 本、cryptanalysiskb128n5obj14・16 1328 本ずつ、academictimetablesmall 650 本、
    bab2 88 本、bab6 80 本、gfd-schedulen180f7d50m30k18 36 本、lectsched-5-obj 2 本)。残りの 247 問は 0 本で、道筋は変わらない。
  - 効く 8 問 × 種 1〜4 (4T・600 秒、3 台で分担): academictimetablesmall・brazil3・lectsched-5-obj の差は種の揺れの内
    (academictimetablesmall の解の幾何平均 538 → 429、初解は brazil3 で 13〜16 秒 → 6〜8 秒)。crypt 2 問・gfd は差無し。
    種に依らない差は根の切除の後の下界だけで、bab2 は約 1000 締まり、bab6 は約 2100 緩む (根の LP の値は同じ。bab6 は後で調べる)。
- check_default: 6 問とも一致し、基準は変わらない (6 問の前処理で該当する行がない)。
- fuzz 7 本 (analysis/comboharm_20261124/fuzz.sh、`ENOMOTO_MIP_FORCEQ_INT=1`): 誤答 0。cargo test: 432 通過・20 無視。

## 2026-12-02: 根の LP に尺度つきの写しの双対単体法を加え、尺度なしと反復の数で比べる (`ENOMOTO_MIP_ROOTLP_SCALE_RACE`・`ENOMOTO_MIP_G5SEQ_SCALE` の既定を `1` に、`0`・`off` で前の形、利用者の判断)

- 変更 (`src/simplex/mip_lp.rs`・`src/cancel.rs` の `IterRace`):
  - 4T 以上 (`ROOTLP_SCALE_RACE`): 基底のない LP の同時実行 (`solve_race_ext`、同時実行が 3 本以上のとき) に、修正 Ruiz の尺度
    (`ruiz_factors`) をかけた写しの双対単体法を 1 本加える。本数は内点法側から 1 本回す。
  - 1T (`G5SEQ_SCALE`): G5SEQ (`solve_seq_ipm`) で二段解法が上限 L に着いたら、内点法 + クロスオーバーの代わりに、尺度なしの続きと写しを交互に解く。
    交互は 1 本のスレッドで行い、番は反復の数で受け渡す (`IterRace::new_baton`)。L 以内に結論が出れば写しは作らない。
  - 勝ち負け: 尺度なしと写しは反復の数 (`ticks::LPIT`) で比べ、少ない方を採る (同じなら尺度なし)。時刻の前後によらない。
    内点法側との勝ち負けは、今までどおり先に終わった方。写しが勝てば、その基底と元の尺度に戻した解から元の LP を warm start で解き直す (`adopt_scaled`)。
  - 新しい閾値はない (L は G5SEQ の既存の上限)。値 `f` は写しだけを解いて受け渡す fuzz 用の診断。
- 理由と結果 (analysis/scalerace_20261201、analysis/nslp_20261201 の 13 節):
  - 根の LP に一律に修正 Ruiz の尺度をかけると (値 `r`)、ns1644855 の根の LP は解けるようになる。ただ P では 1T の比 1.034 [0.993, 1.076]、
    解けた数 125 → 124 で、neos-827175 が 2.5 倍遅れた (軽い LP の道筋が変わる)。打ち切り方を変えた形 (`ri`・`r1`) も、
    軽い問題の倍率を外しきれず閉じた。
  - 反復の数で比べると、軽い LP では尺度なしが勝って道筋が変わらず、重い LP でだけ写しが勝つ。
  - ns1644855: 4T・300 秒で 3 種とも根の LP が解ける (既定は下界なし、写しは 60289 反復・209 秒)。1T・700 秒では根の LP が 402 秒で解ける (既定は解けない)。
  - P (58 問 × 種 1〜3、60 秒): 4T は比 0.997 [0.979, 1.015]、解けた数 141 → 140 (mc11 の 1 種)。1T は比 1.003 [0.997, 1.010]、
    解けた数 123 → 121 (mzzv42z の 2 種。途中の LP で内点法の頂点が写しの頂点に替わったことによる道筋の違いで、LP 自体は速い)。
    どちらも 3 種とも 1.25 倍超の遅れはなく、食い違いは 0。
  - 重い 6 問 (4T・300 秒・3 種): ns1644855 以外の 5 問は、根の下界が種ごとに既定と同じ。
- check_default: 6 問とも一致し、基準は変わらない (1T の 6 問で写しが解かれる LP がない)。
- fuzz (fuzz_tiny 400 × 2・mip_fuzz_vs_highs 300): 誤答 0。回した形は次の 5 つ (analysis/scalerace_20261201/fuzz_default.out)。
  - 既定 4T
  - 既定 1T・G5SEQ をすべての基底のない求解に
  - `ROOTLP_SCALE_RACE=f`
  - `G5SEQ_SCALE=f`
  - 前の形 (`=0`)
- cargo test: 432 通過・20 無視。

## 2026-12-02: 最後の研磨にも求解の期限を渡し、値の確かでない暫定解は受け取るときに研磨する (`ENOMOTO_MIP_OVERRUN_DL` の既定を `1u` に、`0`・`off` で前の形、利用者の判断)

- 利用者の方針「制限時間を厳密に守る」により、2026-11-28 の判断 (A)「前処理つきの最後の研磨には期限を渡さない」(`OVERRUN240=p` + `POLISH_PRESOLVE=1`) を改めた。
- 変更 (src/mip/solver.rs の `overrun_dl`・`overrun_dl_u`):
  - `1`: 求解の終わりの最後の研磨のどの段 (前処理つき・反復の上限つき → 内点法・取っておいた基底から・温めた研磨・値の確かでない解の研磨) にも求解の期限を渡す。
    期限を過ぎていれば研磨の LP は解かず、漏れの見積りを足した値で返す。
  - `u`: 値の確かでない暫定解 (`WarmMark::Unknown` になる解。その点を出した LP がない、ヒューリスティクスの解など) は、受け取るその場で
    前処理つきの研磨 (`polish_presolved_capped`) を求解の期限つきで解く。`1` だけでは失われる研磨の得を、上限の内に前へ寄せる。
  - 新しい閾値はない。
- 理由 (analysis/overrun_20261202):
  - snp-02-004-104 は時間切れの後に前処理つきの研磨を期限なしで 13〜18 秒解き、上限を越えていた (1T 120 秒で +15.1 秒、4T 300 秒で +16 秒。目的値の変化は −2e-5)。
  - 8 問 × 1・4T × 120 秒: `1u` の越えは +0.0〜0.8 秒 (既定は最大 +15.1 秒)。研磨の得が大きい cuanza は既定と同じ 1104、kasavu は 1T 1332 (既定 1891)・4T 1551 (既定と同じ)。
    `1` だけでは cuanza 1156・kasavu 2237・1770 に悪くなる。
- P (58 問 × 種 1〜3、60 秒、696 回、crash 0・食い違い 0):
  - `1u`: 1T 1.002 [0.998, 1.006]・解けた数 125 → 125、4T 1.007 [0.986, 1.029]・140 → 141。4T の 10teams の 1.72 は種 1〜8 で揺れ (既定 11.4 秒・1u 13.2 秒)。
  - `1`: 1T 0.999 [0.997, 1.001]・127 → 127、4T 1.006 [0.995, 1.017]・141 → 141。
- 確かめ (新しい既定、先端 9b6e8e99d6 以降): check_default は 6 問とも基準と一致 (`ref_default.json` は変えていない)。fuzz 7 本 (1・4 スレッド) 誤答 0。cargo test 432 通過・20 無視。
- 残る穴: 研磨の外で期限をまたぐ段 (再スタートの後の前処理、1T の根の FJ、LP の仕上げの再分解、時間切れの後のカットの行の削除、大きな強分枝の子の LP)。
  0〜3 秒の越え。段ごとの時刻の診断で数え上げてから、別の直しにする (analysis/overrun_20261202 の 5 節)。

## 2026-12-02: 期限の後に回っていた段に期限の確かめを足す (`ENOMOTO_MIP_DLSTRICT` の既定を `1` (= `epwf`) に、`0`・`off` で前の形、利用者の判断)

- 利用者の方針「制限時間を厳密に守る」の続き (上の `OVERRUN_DL` の項の「残る穴」)。gdb で期限の後の全スレッドのスタックを 0.25 秒ごとに取り
  (analysis/overrun_20261202/dlwatch/sample.py)、期限をまたいで回る段を数え上げてから、その入口に期限の確かめを足した。新しい閾値はない。期限の前の動きは変えない。
- 変更 (値の文字で部品を選ぶ。src/mip/mod.rs の `dlstrict`):
  - `e`: 分枝限定法の LP の求解の入口 (`TwoStageLp::solve`、src/simplex/mip_lp.rs) で、期限を過ぎていれば基底の分解・作業領域の用意をせずに `TimeLimit` を返す。
  - `p`: 強分枝の子の LP の束 (PARSB) で、期限を過ぎたら子の LP を写さずに打ち切る (結果のない子は逐次の強分枝の道)。
  - `w`: 期限を過ぎていれば木の従のスレッドを始めない。
  - `f`: 1 スレッドの根の FJ の時間の上限を期限までの残りで切る。
- 理由 (analysis/overrun_20261202 の 7 節):
  - bohle 4T 600 秒: 越え +3.51 → +0.63 秒。neos-873061 4T: +0.54 → +0.15 秒。目的値はどの組も既定と同じ。
  - roi5alpha10n8 1T 60 秒: 約 63 秒 → 60.37 秒 (`f` だけで)。越えは再スタートの後の子の 1T の FJ が期限を見ずに回っていたもの (7.1 節)。
    再スタートの子の時間の上限を始める直前に数え直す案 (`r`) は効かず、入れていない。
- P (58 問 × 種 1〜3 × {既定, `1`} × {1T, 4T}、60 秒、696 回、crash 0・食い違い 0、7.2 節):
  1T 0.999 [0.996, 1.002]・解けた数 127 → 127、4T 0.991 [0.977, 1.005]・140 → 141。4T の neos5 の 1.25 は種 1〜8 で比 1.007 (揺れ。ただし種 1 は 2 回とも遅かった)。
  この 58 問は既定でも時間切れの回の越えが最大 0.1 秒程度で、差は見えない。
- 確かめ (新しい既定): check_default は 6 問とも基準と一致 (`ref_default.json` は変えていない)。fuzz 7 本 (1・4 スレッド) 誤答 0 (fuzz_dsdef.out)。cargo test 432 通過。
- 残る穴: 再スタートの後の前処理の段、LP の仕上げの再分解、行の追加・削除での LP の作り直し (段ごとに別の直しにする)。

## 2026-12-02: Local-MIP の可能解の連続の列を、整数を固定した LP で決め直す (`ENOMOTO_MIP_LMIP_CONTLP` の既定を `1` (単体法の版) に、`0`・`off` で前の形、利用者の判断)

- 段階 1 (analysis/heurcont_20261202): 連続の列の割合が 0.75 を超える問題では、FJ・Local-MIP の解が最後の暫定解に残る回が多く、研磨で gap が縮んでいた。
- 変更 (src/mip/localmip/contlp.rs):
  - Local-MIP が可能な点に着いたら、整数の列を固定して連続の列だけの LP を解く。LP は 1 つを使い回し、双対単体法で温かく再開する。
  - 連続の列を LP の値に置き換え、目的の行もその値で締め直す。
  - LP に回す手間は、そのスレッドの手間 × 連続の列の割合まで。閾値はなく、スレッドごとに数えるのでスレッドの数に依らない。
- PDLP の版 (`p`) も並べて試したが、1 手あたり 0.1〜0.5 秒かかり (単体法は約 0.02 秒)、仕事の枠の中では解き切れない。既定には入れず、選べる値として残す。
- 8 問 (段階 2): 4T の平均 gap は 0.513 → 0.476。ただし改善の大半は supportcase12 の 1 回から来ている。
- P (58 問 × 種 1〜3 × {既定, `1`} × {1T, 4T}、60 秒、696 回、crash 0・食い違い 0。analysis/heurcont_20261202/s2/README.md の P の節):
  - 1T: 1.000 [0.997, 1.004]、解けた数 122 → 123。
  - 4T: 0.986 [0.966, 1.007]、解けた数 139 → 141。
  - 全種で 1.25 倍超の遅れはない。4T では neos-911970 0.63・10teams 0.73。
- 確かめ (新しい既定): check_default は 6 問とも基準と一致。cargo test 433 通過。fuzz 7 本 (1・4 スレッド) 誤答 0 (analysis/heurcont_20261202/s2/fuzz_default.out)。

## 2026-12-02: `ENDATA` の無い MPS を途中で切れたものとしてエラーにし、MIPLIB の取得を一時ファイル経由にする (正しさ、既定、切り替えなし)

- 症状 (rel240 の分担 8): square47 の 1T が def・cand・PyPI 0.2.1 の 3 つとも約 11 秒で「optimal、目的値 0」を返した (最適値 16)。
- 原因 (analysis/sq47wrong_20261202): ソルバーではなく、途中で切れた MPS。
  - RHS の節が無いと右辺が全部 0 になり、x = 0 が最適な別の問題になる。正しいファイルを 27,000,000 行で切ると再現した。
  - `scripts/run_miplib_benchmark.py` の `fetch` は `.mps` に直接展開していたので、中断で半端なファイルが残り、使い回されていた。
  - `src/mps.rs` は `ENDATA` の無いファイルを黙って読んでいた。
- 変更:
  - `src/mps.rs`: `ENDATA` が無ければエラー `no ENDATA line: the file may be truncated` (Python では `ValueError`)。
  - `fetch`: `.part` に取得・展開してから名前を変える。使い回す前に最後の行が `ENDATA` かを確かめ、違えば取り直す。
  - エラーには切れた所 (最後の節と行の数) も出す。RHS などの節の欠けは、正しいファイルでもあり得るので誤りにも警告にもしない。
- 確かめ: check_default は 6 問とも基準と一致。cargo test 437 通過。fuzz (mip_fuzz_vs_highs 1000 問) 誤答 0。
  square47 の正しいファイルでは 1T・4T とも 600 秒で時間切れ・解なし (誤答なし)。

## 2026-12-02: 連鎖の手の探索を、同じ手を返したまま速くする (`ENOMOTO_MIP_CHAIN_FAST` の既定を `1` に、`0`・`off` で前の HashMap の形、利用者の判断)

- きっかけ (analysis/lsboost_20261202 の 8 節): highschool1-aigio の 4T では、FJ・Local-MIP の混ぜる形で Local-MIP の時間の約 8 割が連鎖の手 (`chain_move`) の探索に使われていた (1 回約 0.7 ms)。
- 変更 (src/mip/localmip.rs の `chain_move_fast`、作業場はスレッドごとに持ち回る):
  - 連鎖の今までの手による行の左辺の変化と、列の新しい値を、`HashMap` から印付きの密な配列と触った行の表に替えた。候補の評価も同じ形にした。
  - 評価の和は行の番号の順に足す。既定の `ENOMOTO_MIP_DETHASH` と同じ順なので、同じ値になる。
  - 悪くなった行の選び方は同点を行の番号で崩すので、行を見る順によらない。
  - 同じ深さの間は、行ごとの「今の連鎖での寄与」と、入れ替えの候補の 1 つ目の列の (行, 変化) を覚えて使い回す。同じ浮動小数の演算を同じ順に行う。
- 同じ手を返すことの確かめ (`ENOMOTO_MIP_CHAIN_CHECK=1`): 連鎖の手のたびに前の形と新しい形を同じ乱数の状態から呼び、手・スコア・手間・乱数の進みを比べた。
  - Local-MIP (向きのスコア): comp21・highschool1-aigio・map16715・cuanza の約 1.9 万回で一致。
  - FJ2 (`ENOMOTO_MIP_FJ_CHAIN`、重み付きの違反量のスコア): 30n20b8・comp21・map16715・cuanza・highschool1-aigio・rmatr200 の約 28 万回で一致。
  - 違ったのは、2 回目を呼んだ時点で時間の打ち切りが立っていた場合だけ。
- 速さ (highschool1-aigio 4T、60 秒の 1 本): 混ぜる形の Local-MIP の手の数は 2.6 万 → 5.2 万、連鎖の手の試みは 3 倍、違反の最少は 122 → 51 行。解はまだ出ない。
- 18 問 × {1T, 4T} の 1 本 (試作 `h` の名で): 2 勝 3 敗で、既定どうしの揺れと同じ程度。
- 確かめ (新しい既定): check_default は、既定でも `ENOMOTO_MIP_CHAIN_FAST=0` でも 6 問とも基準と一致した (道筋が変わらない)。cargo test 445 通過。fuzz 7 本は誤答 0 (analysis/lsboost_20261202/fuzz_chainfast_default.out)。

## 2026-12-03: 前処理が期限を過ぎたら後半の任意の段を飛ばし、残り 0 の求解は LP を作らずに返す (`ENOMOTO_MIP_DLSTRICT` の既定 `1` を `epwfsz` に、`epwf` で前の既定、親の依頼「制限時間を厳密に守る」)

- 見つけた問題: square47 (非零 2733 万) の 1T・60 秒で、ソルバーが 65.3 秒で返っていた (`m.solve` で 66.5 秒)。gdb で期限の後のスタックを取ると、期限をまたいで回っていた段は次のとおり (analysis/overrun_20261202 の 11 節)。
  - 遅い疎化 (`sparsify_rows_highs`、7.2 秒)。
  - HNFPRE・ROWCLEAN・`build_prestruct`。
  - 残り 0 でも作る LP・錠・根の FJ。
- 変更:
  - `s`: 外側の求解の前処理で期限 (`presolve_stop`) を過ぎたら、遅い疎化 (中でも等式ごとに見る)・DUALEQ の late・HNFPRE・ROWCLEAN・`build_prestruct` を飛ばし、その時点の問題で続ける。
  - `z`: 残り 0 の外側の求解は、開始解がなければ LP・錠・FJ を作らずに時間切れを返す。
  - 新しい閾値はない。期限の前の動きは変えない。
- 結果 (`m.solve` の秒):
  - 1T・60 秒: 66.54 → 60.26 秒。
  - 4T・60 秒: 60.18 → 60.22 秒。
  - 1T・600 秒: 600.19 → 600.18 秒 (前から越えない)。
- 確かめ: check_default は 6 問とも基準と一致 (`ref_default.json` は変えていない)。fuzz 1・4 スレッド誤答 0。cargo test 445 通り。
- 整理: 時間の上限は `Model.solve` の入口から数える (内部の問題を組む時間を含み、MPS の読み込みは含まない)。

## 2026-12-03: 分枝の得点の両側の積を重み付き幾何平均にする (`ENOMOTO_MIP_WPROD` を既定に、`=0`・`off` で以前の積。利用者の判断)

- 中身: 擬似費用の得点と強分岐の実測の得点で、両側の積 D·U を Xpress 10 の重み付き幾何平均 min(D,U)^0.4·max(D,U)^0.6 に替える (Shah & Dey arXiv 2507.09455)。`hybrid_x` の正規化 (平均の積との比) の次数を変えないよう、2 乗した min^0.8·max^1.2 を返す (並びは同じ、`pseudocost::gain_prod`)。推論・打ち切り・衝突の項の積は変えない。新しい閾値はない (0.4・0.6 は経験の値であることを承知のうえ)。
- 根拠: analysis/survey_20261202 の 3・4 節 (手元の前後比べ、時間 +1 秒の SGM 比は 1T 1.007・0.973、4T 0.913・0.976) と analysis/candp_20261203 の P の計測。
- 道筋が変わる問題 (check_default): qnet1 (4 → 23)・mik-250-20-75-4 (3969 → 4129)・markshare_4_0 (331871 → 423181) のノード数 (目的値は同じ、2 回解いて同じ)。`ref_default.json` を書き直した。`ENOMOTO_MIP_WPROD=0` で前の基準と全部一致する。
- 確かめ: cargo test 453 通過。fuzz 7 本 (`analysis/survey_20261202/proto/fuzz_wdef.sh`、既定のまま) は誤答 0。
- 比の規則 (`=r`、Le Bodic & Nemhauser) は選べる値として残す (既定より悪い、survey 4 節)。
## 2026-12-03: 既定の候補 cand4 を既定に (`ENOMOTO_MIP_DEPDROP=s`・`ENOMOTO_MIP_ROWDOM=1`・`ENOMOTO_MIP_GFRST=1`・`ENOMOTO_MIP_VB_RELAX=1`、どれも `0`・`off` で前の形、利用者の判断)

- 4 つの部品:
  - `DEPDROP=s` (analysis/depdrop3_20261201): 前処理の最後に従属な等式を消し、多品種フローの網とクリークのグラフは消す前の行から作る。
  - `ROWDOM=1` (analysis/rowdom_20261201): ほかの行の側と列の境界から出る、支配される不等式の側を外す。
  - `GFRST=1` (analysis/treebound_20261201 §5): 根のノードで GLOBALFIX が足した固定を、従のスレッドを始める前の再スタートの判定に数える。
  - `VB_RELAX=1` (analysis/treebound_20261201 §7): CMIR の連続列の置き換えを HiGHS の規則 (項が捨てられる向きなら変数上下限で置き換える) にする。
- 変更: src/mip/solver.rs (`gfrst_on`・`depdrop`・`depdrop_struct_mode`)、src/mip/mod.rs (`rowdom_mode`)、src/mip/cuts.rs (`vb_relax`) の読み方を
  `env_str!` から既定つきの `env_def!` にした。新しい閾値はない。
- 計測:
  - rel240 (MIPLIB 240 問、600 秒、種 1): cand / def は 1T 1.012 [0.995, 1.028]・解けた数 95 → 93、4T 0.986 [0.953, 1.021]・109 → 114。
  - candp (P 58 問 × 種 1〜3、60 秒): 1T 1.030 [0.930, 1.139]・124 → 122、4T 1.015 [0.974, 1.057]・141 → 141。misc07 が 1T で 10〜15 倍・4T で 3〜4 倍遅い (ノード 10〜19 倍)。
  - 切り分け (analysis/candabl_20261202、9 問 × 10 設定、130 回): 大きな遅れは、部品が道筋を変え、その組み合わせで木が大きくなる形。
    道筋が同じ (ノード数が def と同じ) 組の時間は def と同じで、どの部品も効かない問題で手間をかけていない。手間の疑い 2 組は種を足すと消えた。
  - 利用者の方針 (道筋の変化だけによる揺れは本質的な害ではない) で既定にした。
- 要観察 (`DEPDROP=s`、candabl 2.2・2.3 節):
  - netdiversion の根の LP が 2.3 倍 (5.5〜6.5 → 13.4〜15.3 秒、消す等式は 19996 本のうち 2 本。根だけで、木の中のノードあたりの時間は変わらない)。
  - cbs-cta 4T で、最適値 0 の解を根で見つける道筋を 6 種中 3 種で壊す (def は 6 種とも根で解ける。最初の暫定解が悪くなる、ヒューリスティクスの道筋)。
- 確かめ (新しい既定): check_default は exp-1-500-5-5・qnet1 のノード数が変わったので `ref_default.json` を書き直した (4 つとも `=0` で前の基準と全部一致)。
  fuzz 7 本 (1・4 スレッド) 誤答 0 (analysis/candabl_20261202/fuzz_default.out)。cargo test 453 通過・20 無視。

## 2026-12-03: 前処理の打ち切りと、根の面の頂点の分離の効率の判定を既定にする (`ENOMOTO_MIP_PREMARG` の既定を `rdg` に、`ENOMOTO_MIP_FACEEFF` の既定を `1` に、どちらも `0`・`off` で前の形、利用者の承認)

- きっかけ (analysis/longpre_20261202): supportcase6・turama・mzzv11・nursesched-medium-hint03・splice1k1 で、前処理と根の 1 ラウンド目が長く、最初の解が遅い。
  - 疎化の後に、数行の書き換えをきっかけにして前処理全体をかけ直していた (supportcase6 は 1 行で約 14 秒)。
  - かけ直しの中の重い段 (プロービング・同値の組・支配の固定) は、どれも前の回に成果 0 だった。
- `PREMARG` (src/mip/mod.rs の `premarg`、記録は JhRi のくくり出しと共有の src/mip/premarg.rs):
  - `r`: 前の回のプロービングが成果 0 で、その後の変化が「行の書き直しと列の範囲の狭まり」だけなら回さず、前の回の含意を使い回す。
  - `d`: 支配の固定も同じ判定 (目的係数も同じことを求める)。
  - `g`: 繰り返す段の見込みの効率が、その段を除いた前処理の限界の効率 (手間を払って成果を出した段の効率の最小) を下回れば回さない。
    - 対象は、疎化の後のかけ直し・列挙のループの次の周・プロービングの後の 2 回目からのかけ直し。
    - 段の手間は、主のスレッドの手間と、窓のスレッドの手間の和で決定的。窓のスレッドの手間は、主のスレッドの手間には足さない。
- `FACEEFF` (src/mip/separation.rs の `faceeff_on`): 根のカットのループで、面の頂点での分離の効率 (選ばれた本数 ÷ 手間) が、
  今の頂点の分離より低ければ、そのループの以後のラウンドで止める。最初のラウンドは今までどおり。
- 新しい閾値はない。
- 結果:
  - 5 問の前後比べ: supportcase6 の前処理は 1T 27.0 → 13.7 秒・4T 16.7 → 9.3 秒。4T は根の後の clique で 51977 (既定 112573)。
  - P の candp (1T・4T、174 回ずつ、analysis/candp_20261203 の `pre`): 時間の幾何平均の比 1T 0.998 [0.992, 1.003]・4T 0.995 [0.971, 1.020]、
    解けた数は 124 → 124・141 → 141、誤答 0、時間の上限の超過なし (最大 1T 60.05 秒・4T 60.08 秒)。
- 確かめ (新しい既定): check_default は 6 問とも基準と一致 (`ref_default.json` は書き直していない)。cargo test 453 通過。fuzz 7 本は誤答 0 (analysis/longpre_20261202/fuzz_default.out)。

## 2026-12-03: 根の上限のなめらか化と局所探索の 1 切れ (`ENOMOTO_MIP_ROOTCAP_SMOOTH`・`ENOMOTO_MIP_MIXSLICE`) を既定にする (利用者の承認)

- 中身 (analysis/hybrid_20261202 12・13・30 節):
  - `ROOTCAP_SMOOTH`: 既定の `ROOTCAP` の `k` が根のヒューリスティクスに上限をかけるかを、根の LP の壁時計の秒の 0/1 の判定でなく、根の LP の手間 (決定的) で数えた重み w = a / (a + b) で上限を割る連続の形にする。neos-662469 の 4T では、根の LP の秒がこの境の両側に散り、木に入る時刻が 12 秒と 45〜50 秒に分かれていた。
  - `MIXSLICE`: FJ と Local-MIP の時分けで、Local-MIP の 1 切れを定数 0.2 秒でなく直前の FJ の 1 回が使った秒にする。T1PRIMAL・HYBRID の時分けも、最短の秒をやめて直前の 1 回が使った秒だけ貯えがたまってから回す。
  - 新しい閾値はない。`0`・`off` でそれぞれ前の動き。
- 根拠: P の candp の「rcmix」(J4XT の計測、analysis/candp_20261203)。
- 確かめ:
  - check_default は 6 問とも基準と一致した (道筋が変わらない)。`ref_default.json` は書き直していない。
  - cargo test は 453 通り。
  - fuzz 5 本 × 1・4 スレッド × 400 問で誤答 0 (analysis/hybrid_20261202/fuzz30)。
  - neos-662469 の 4T で、既定のログが「ROOTCAP h: … in ticks, weight 0.382」(なめらかな形) になり、`ENOMOTO_MIP_ROOTCAP_SMOOTH=0` で前の形に戻ることを確かめた。

## 2026-12-03: 従属な等式の判定 (DEPEQ、既定の `DEPDROP=s`) が時間の上限を越えないようにする

- 症状: square47 の 4T・60 秒で 341〜372 秒。DEPEQ の密 QR (faer、途中で止められない) が期限を見ずに約 300 秒回っていた (従属な等式は 0 本)。
- 直し (新しい閾値はない、やめたら「従属なし」): 入口で `late_skip`。止めの合図・期限を判定の前と疎な消去のピボットごとに見る。密 QR は始める前に、
  見込みの手間を前処理で測った手間あたりの秒で秒に直して残りの秒と比べ、また得の上限 ÷ 見込みの手間 を前処理の限界の効率と比べて、どちらかなら始めない。
  判定の錠はやめれば結果を残してすぐ放す。診断 `ENOMOTO_MIP_DEPEQ_NOSTOP`。
- 確かめ: square47 60 秒で 1T 59.07 秒・4T 59.38 秒。手元の 177 問で DEPEQ の本数は今の既定と同じ (止めずに判定した最大 0.77 秒)。
  check_default 一致、cargo test 454 通過、fuzz 7 本 (1・4T) 誤答 0。analysis/candabl_20261202 5 節。

## 2026-12-03: 単一機械スケジューリングの位置の行を足す (`ENOMOTO_MIP_SMS` を既定 `p` に、`=0`・`off` で使わない。利用者の判断)

- 中身 (`src/mip/sms.rs`): 外側の求解の前処理の後で、big-M の順序の行の対 (3 項の行で、0-1 列 1 本と係数 ±a の 2 列。範囲の行は片側ずつ) から単一機械 (どの 2 本の仕事も必ずどちらかが先になる、3 本以上のクリーク) を形だけで検出し、仕事ごとに位置の行 s_i ≥ r_min + Σ_j p_j·[j が i の前] を足す。検出されなければ何もしない (乱数も使わない)。新しい閾値はない。Queyranne の不等式 (`q`)・推移性の 3 つ組 (`t`) は既定に入れない (選べる文字として残す)。
- 根拠: analysis/deep_murg_20261203 (neos-3046615-murg は既定で 600 秒で解けず、根の LP 213 → 位置の行で約 1555、最適 1600)。analysis/rel240b_20261203 の段階 2 で、働いた 5 問 (lectsched-5-obj・ic97_potential・neos-3046615-murg・neos-5107597-kakapo・timtab1) が 1T 0.692・4T 0.810、murg を 1T・4T とも新たに解く。ほかの 235 問は新しい既定と同じ道。
- 悪くなる問題: timtab1 1T が 1.45 倍遅い (46.8 → 72.4 秒、rel240b)。機械は仕事 3 本だけで下界にはほとんど効かず、行が増えて道筋が変わったもの (deep_murg の 4.3 節でも p は 1T 63.6 → 87.4 秒・4T 19.6 → 23.2 秒)。
- 確かめ: cargo test 456 通過。check_default は 6 問とも基準と一致 (6 問では検出されない、`ref_default.json` は変えていない)。fuzz 7 本 (`analysis/deep_murg_20261203/fuzz_smsdef.sh`、既定のまま) は誤答 0。時間の越え: murg を既定で 1T・4T の 20 秒で 20.00・20.01 秒、1T 300 秒は 64.1 秒で最適 1600。
- 直し (同じ日): 根の再スタートの後の前処理でも検出が走り、同じ位置の行を重ねて足していた (timtab1)。再スタートの後の求解では足さない (前の求解の行は引き継がれる) ようにし、念のため同じ列の組で係数が比例し下限が同じか強い行があれば足さない。timtab1 1T の再スタートの後の根の LP は 270 → 267 行。cargo test 456 通過・check_default 一致・fuzz 7 本誤答 0 (analysis/deep_murg_20261203 の 6 節)。

## 2026-12-04: candp2 の all (11 部品) を既定にする (利用者の承認)。HYBRID 一式は入れない

- 中身 (どれも `=0`・`off` で前の動き。値の文字の形は各担当の記録のとおり):
  - `ENOMOTO_MIP_OBJSTEP_DEC=1` と `ENOMOTO_MIP_OBJINT` の既定 `hfc` → `hfcldr` (目的の刻みを 10 進表記からも探し、格子 `l`・`d`・`r` も使う。H7if、analysis/deep_triptim1_20261203 5・8 節)。
  - `ENOMOTO_MIP_WAITPRUNE=1` (木を分け合う主が待つ間に、ほかのスレッドの下界がどれも打ち切り値以上なら探索を終える。4T。H7if、同 6 節)。
  - `ENOMOTO_MIP_GAP1` の既定 `u` → `uw`、`ENOMOTO_MIP_ALNS_TREE0=1`、`ENOMOTO_MIP_SUBFIX_SAME=1`、`ENOMOTO_MIP_G5SEQ_SCALE_CAP=1` (JJTM、analysis/deep_chromatic_20261203 3・5・6.2・7 節)。
  - `ENOMOTO_MIP_RHBUDGET_SUB=1` (根の Pump・ダイビングの予算の規則をサブ MIP の根にも。GATE、analysis/deep_puriri_20261203 4 節)。
  - `ENOMOTO_MIP_VBCLQ` の既定 `e` → `eg`、`ENOMOTO_MIP_COMPSPLIT` の既定 `1` → `1f` (GU3W、analysis/hybrid_20261202 36・40 節)。
  - `ENOMOTO_MIP_LSBOOST` の既定 空 → `o` (EwwjY、analysis/lsboost_20261202 11 節)。
- 根拠: P の candp2 (analysis/candp2_20261203 6 節、14 台・4698 回、crash 0・誤答 0)。all は 1T 1.003 [0.983, 1.024]・4T 1.006 [0.978, 1.034] で既定と並び、
  4T の解けた数は 141 → 141。1T の解けた数 124 → 120 は、既定が 50〜59 秒で解いた回の 60 秒の境目の入れ替わり (10teams・mc11・mzzv42z・roll3000・timtab1)。
- 前の確かめ (親の依頼、candp2 7 節): dcmulti 1T の all の 1.3 倍は手元で再現しない (1 部品ずつ外す回で 1.30〜1.40 秒、既定 1.37 秒、ノード同じ)。
  subfixs 4T の 1.043 は害の元の 5 問で種 6 × 2 回の比が 0.986 (揺れ、nw04 はノード 0/1 の入れ替わり)。外した部品はない。
- HYBRID 一式 (combo7 = `HYBRID=elrapgtufn`・`NODEROLE=rtc`・`LCGGAP=su`・`LCGPASS=1`、combo7hw、allc7) は入れない: P で 1.10〜1.15 倍 (1T・4T とも区間の下端 > 1.04)、
  易しい問題での上乗せ (探索役の手間) が元。両方時間切れの問題の PI は良くなる (1T 12.90 → 11.82) が、時間の損の方が大きい。
- 確かめ: cargo test 457 通過。check_default は mik-250-20-75-4 (4129 → 3615)・markshare_4_0 (423181 → 208456) のノード数が変わった (目的値は同じ、3 回解いて同じ。
  主に GAP1 の `w` と LSBOOST の `o`) ので `ref_default.json` を書き直した。11 個を前の値で渡すと前の基準と全部一致する。fuzz 7 本 (1T・4T) 誤答 0。
  時間の越え: candp2 の all で最大 0.09 秒 (1T)・0.08 秒 (4T)。

## 2026-12-04: LCG を行き詰まりの兆しの取り分で回す (`ENOMOTO_MIP_LCGBANK` を既定 `pi` に、`=0`・`off` で切。利用者の判断)

- 中身 (`src/mip/hybrid.rs` の `lcgbank`、`src/mip/solver.rs` の `lcg_bank_tick`): 木のノードの区切りで、LCG (衝突を学ぶ探索) に q × w × (根の後からの秒) の取り分を貯え、使った秒がそれを下回るときだけ LCG を回す。
  - q = f · d · c · p0。f は改善の止まった時間の割合、d は双対退化の度合い、c は閉じた葉のうち実行不能で閉じた割合、p0 は整数の部分の割合。
  - c は (実行不能の葉 + 1) / (閉じた葉 + 2) とし、目的・打ち切り値を使った推論で閉じた葉は打ち切りの側に数える。
  - w は LCG の当たりの率 / 木の窓の当たりの率 (どちらも一様の事前)。
  - 主のスレッドの外側の求解だけで、新しい閾値はない。
- 根拠 (analysis/lcg_20261202 24・25 節):
  - bnatt500 1T: def は 600 秒で実行不能を証明できない。pi は 111〜127 秒で証明する。
  - chromaticindex512-7: 1 回の LCG が残りの木を閉じる。def は 1T 267〜313 秒・4T 145〜191 秒、pi は 4T 101〜111 秒 (1T の p は 126 秒)。
  - mzzv42z 1T: §24 の形では c が定まらず LCG に 19〜22 秒を渡して損をした。c の直しの後、pi は 50.5 / 54.3 / >60 秒 (def 59.5 / 59.5 / >60)。
  - P (58 問、1T・4T、種 1・2、60 秒、696 回、crash 0) では def と揺れの幅で並ぶ。
    - 1T: 解けた 82 → 82、SGM 17.69 → 17.58 (−0.6%、区間 [−2.3, +0.9])。
    - 4T: 解けた 93 → 93、SGM 12.06 → 11.87 (−1.6%、区間 [−5.2, +1.9])、37 勝 27 敗。
- 悪くなる問題 (P、15% 超): 10teams 1T 種 1 (43.9 → >60 秒)、rout 1T 種 2 (8.1 → 11.0 秒)、neos-911970・mc11・timtab1 の 4T の一部。どれも LCG の秒は小さく、道筋の揺れと見る (P の計測は LCG の秒を記録していない)。
- 確かめ:
  - cargo test 460 通過。
  - check_default は 6 問とも基準と一致した (`=0` でも一致)。`ref_default.json` は変えていない。
  - neos17 で既定のログに「MIP: LCGBANK: … p0 0.429 …」が出て、`=0` で出ないことを確かめた。
  - fuzz 7 本 (既定のまま) は誤答 0。

## 2026-12-04: Local-MIP の重み上げに DDFW の寄付を足す (`ENOMOTO_MIP_LSBOOST` の既定 `o` → `od`、`=o` で前の既定、`=0`・`off` で切る。利用者の判断)

- 中身: `d` は、Local-MIP で違反した行の重みを上げるときに、上げた分を周りから引く (DDFW の寄付)。
  - 引く相手は、同じ列でつながる満たされた行のうち、重みの最も大きい 1 本。
  - 重みの下限は 1。
  - 新しい閾値は置かない。
- 根拠: P (58 問 × 種 1・2 × 1T・4T、60 秒、3 台・696 回、crash 0・誤答 0、analysis/lsboost_20261202 13 節)。
  - SGM 比は既定 `o` に対して 1T 1.008 [0.996, 1.020]、4T 0.984 [0.955, 1.015]。
  - 解けた数は 1T 80 → 77、4T 94 → 94。1T で落ちたのは、既定が 58〜59 秒で解いた境目の回 (misc07・mzzv42z) と 10teams。
  - 既定とのノイズの外の差はない。`g` (主の暫定解を Local-MIP へ渡す) は入れない。
- 確かめ (EwwjY):
  - cargo test 460 通過。
  - check_default は既定・`=o` とも 6 問全部が基準と一致した。6 問は 1 スレッドで、Local-MIP の重み上げを通らない。ref_default.json は書き直していない。
  - fuzz 7 本 (既定のまま) 誤答 0。

## 2026-12-04: 4T の根の直し (BG_DETERM_WAITCUT・PROBE_SEQ・CUTSEL_PROBE_WORK を既定に。FEAS_EARLY_SPLIT は試作に戻す、利用者の判断)

- 背景: 1T → 4T の伸びの崩れを rel240b で問題ごとに見ると、安定して崩れる 14 問は「根で決まる」か「4T の根の作業が長い / 根の道筋が 1T と変わる」問題で、
  木のノードが増える型はなかった (H7if、analysis/speedup_20261204 1〜4 節)。方針は「設計はスレッド数に依存しない」。
- 既定にしたもの (どれも `=0` で以前の形):
  - `ENOMOTO_MIP_BG_DETERM_WAITCUT=1`: 裏のカットの決定的な待ちを、主が根のカットのループに使った秒 (根の LP の秒を下限) までにする。以前の上限は
    残り時間 × 0.3 の決め打ち (supportcase7 の 4T で 136 秒待ち、根 284 秒 → 153〜188 秒)。1T の道は変えない (同 5.2 節)。
  - `ENOMOTO_MIP_PROBE_SEQ=1`: 前処理の LP probing の最初の LP (基底なし) を、スレッド数によらず 1T と同じ G5SEQ の順で解く (4T は同時実行になり、
    根に渡る基底が変わっていた。cbs-cta の 4T: 31 秒〜時間切れ → 4 秒、1T と同じ基底)。1T の道は変えない (同 7.1 節)。
  - `ENOMOTO_MIP_CUTSEL_PROBE_WORK=1`: カットの選び方の試しを秒でなく手間 (根の LP の反復) で数え、規則を明示しなければ伸びそのもので比べる
    (nw04 の 4T: 35〜44 秒 → 20 秒)。**1T の道も変わる** (同 7.2 節)。
- 試作に戻したもの: `ENOMOTO_MIP_FEAS_EARLY_SPLIT` (前処理の早い FJ/Local-MIP の 1 本ごとの手間を cap ÷ スレッド数に。`=1` で使う)。
  P の 4T で ns1116954 が 2.5 倍遅くなった (割った予算では FJ が解を見つける前に止まる。1T は解けない問題で、並列の利点を消す) (同 7.4 節)。
- 根拠: P の 58 問 × 種 1〜3・60 秒で、4 つ全部の直し / 全部 `=0` が 4T 1.010 [0.988, 1.033]・1T 1.007 [0.996, 1.018]、食い違い 0・crash 0
  (H7if・FVbj・Fd1i・FnawU・FKBv の 6 塊、同 7.4 節)。4T の小さな遅れの切り分けは同 8 節。
- 確かめ: check_default は CUTSEL_PROBE_WORK で exp-1-500-5-5 のノードが 1 → 0 (目的値同じ、2 回同じ) になったので ref_default.json を書き直した。
  fuzz 7 本 (1T・4T、FEAS_EARLY_SPLIT を外した版で) 誤答 0、cargo test 460 通過。

## 2026-12-05: 前処理と根を、結果を変えずに速くする (`ENOMOTO_MIP_EFFFIX` を既定で全部 `cprkmetdjv` に、`=0`・`off` で前の形、利用者の承認)

- 元は、analysis/effaudit_20261204/root.md の効率の洗い出し (4・5 節)。そのうち、同じ道筋のまま (同じ値を同じ順で返す) 速くできる部品 (8 節)。
  - `c`: 衝突グラフの隣接を HashSet でなく Vec にし、並べ替えて重複を除く。
  - `p`: プロービングの試しの後始末を、密な配列と世代印にする (窓の結果をまとめる `probe_derive` も)。
  - `r`: カットの選び方の試しの 1 ラウンド目を 2 回回さない。手間・ticks・クリークの行の数は同じ量を足す。
  - `k`: `keep_best` の目的係数のノルムを 1 度だけ計る。
  - `m`: CMIR の反転の評価で a / δ を前計算する。
  - `e`: 拡張被覆に、置き換えた項を渡す。
  - `t`: 診断専用の照合ハッシュを省く。
  - `d`: 支配した 0-1 の固定で、写しを省き、`implied_up` を覚える。
  - `j`: FJ2 の `do_move` で、行で変わらない値を外に出す。
  - `v`: 対称性の `verify` を、動く列に触れる行だけでする。
- 確かめの口 `ENOMOTO_MIP_EFFFIX_CHECK=1` (既定オフ): 前の形と新しい形を両方計って比べる。7 問 + P の 14 回で違い 0。
- そのほかの確かめ
  - cargo test 460 通過。
  - check_default は既定・`=0` とも一致した (ref_default.json は変わらない)。
  - fuzz 7 本 (既定) 誤答 0。
- 速さ (1T)
  - 前処理: supportcase6 16.5 → 10.5 秒、irp 4.1 → 2.8 秒、nw04 8.7 → 6.7 秒、turama 52.6 → 46.0 秒。
  - 全体: irp 27.9 → 22.3 秒、nw04 21.7 → 18.5 秒。
  - 7 問とも、状態・ノード数・目的値は前の形と同じ。

## 2026-12-05: 木のノードの処理を結果を変えずに速くする (`ENOMOTO_MIP_TREEFAST` を既定 `pcrbz` に、`=0` で前の形。利用者の承認)

- 背景: 木とノードの処理の効率の洗い出し (analysis/effaudit_20261204/tree.md 1〜5 節)。
  - 既定オフの区間計時 `ENOMOTO_MIP_NODEPROF` で 6 問の木の時間を分けた。双対証明の適用が 13〜38% を占めていた。
  - その大半は係数の輪だった。締まらない係数をなめていた (murg で 1 回 5440 係数に対し、締めの試しは 16)。
- 中身 (どれも道筋を変えない。同 6 節):
  - `p`: 双対証明ごとに、整数列の max |a|·幅 の上界を持つ。余裕がそれ以上なら係数の輪を飛ばす。
    境界が広がったら上げ、輪を回したら下げる (HiGHS の capacity threshold と同じ考え)。
  - `c`: 衝突の節のリテラルを平たい配列に写して伝播の輪を回す。
  - `r`: 双対証明の基準の取り直しで配列を使い回す。
  - `b`: 定義域を戻すとき、行を伝播の待ち行列に積まない。
  - `z`: ZI round の作業用の配列を使い回す。
  - 確かめの口 `ENOMOTO_MIP_TREEFAST_CHECK` (既定オフ): 新旧を両方計算して比べる。
- 速さ (1T、60 秒、前の形と続けて): 秒あたりのノード数が murg 1.12 倍・gen-ip002 1.17 倍・mik 1.12 倍・markshare 1.06 倍・crna 1.04 倍・30n20b8 1.00 倍。
  双対証明の 1 ノードあたりの時間は 28〜43% 減った。4T は揺れの中 (gen-ip002 1.42 倍、murg 1.06 倍、crna は前も新も 6 万〜20 万ノードと揺れる)。
- 確かめ:
  - cargo test 460 通過。
  - check_default は既定・`=0`・確かめの口とも 6 問一致。`ref_default.json` は変えていない。
  - fuzz 7 本 + 対称性・流量 4 本 (既定、1T・4T) 誤答 0。
  - 確かめの口で 6 問と、見張りの集合の 9 問の食い違い 0。9 問は 1T で既定・`=0` のノード数・目的値が同じ。

## 2026-12-05: LCGBANK=pi の直し (`ENOMOTO_MIP_LCGBANK_FIX=ac` を既定に、`=0` で前の形。H7if、利用者の判断)

- 後退: 実行不能な fhnw-binpack4-4 で、LCG の取り分 q × w が 1 を超え (1.6〜1.7)、LCG が時間を食い尽くしていた
  (1T は 300 秒の時間切れが 2 回、4T は 25〜94 秒)。LSBOOST=od は関係ない (analysis/speedup_20261204 10 節)。
- 直し: `a` = q × w を 1 までに。`c` = 木の窓の当たりに、開いたノードの重み (Σ 0.5^深さ) の減り (証明の進み) も数える (analysis/lcg_20261202 27 節)。
- 確かめ:
  - fhnw-binpack4-4 は 1T 10.9〜14.7 秒・4T 20.4〜22.1 秒。
  - bnatt500 1T (131〜147 秒、LCG なしは時間切れ)・chromaticindex512-7 1T (156 秒、LCG なし 301 秒) で LCG の得は残る (同 11 節)。

## 2026-12-05: 内点法の多前線法の作業領域を、結果を変えずに減らす (`ENOMOTO_T_MF_STREAM`・`ENOMOTO_T_MF_POOL_GROW` を既定 1 に、`=0` で前の形。利用者の判断)

- 背景: 内点法の段ごとの計時 (analysis/ipmprof_20261204 の 2・9 節)。
  - square41 の根の LP (拡大系、因子 101 MB) で、1 回目の数値分解の間に最大メモリが約 2.4 GB 増えていた。
  - 使い回しの置き場に、更新行列の配列が 4889 本・1.8 GB たまっていた。
  - 1 回目の分解は 2 回目以降の 4〜5 倍遅かった。
- 原因は 2 つが重なっている (片方だけ直しても減らない)。
  1. 子の更新行列を親が終わるまで積んでおく。子の多い節点では全部が同時に生きる。
  2. 置き場は、足りる配列がないと新しく確保し、小さい配列を残す。
- 中身 (src/interior_point/multifrontal.rs):
  - `ENOMOTO_T_MF_STREAM=1`: 親の前線を先に用意し、子の更新行列を子の順に足して、すぐ置き場に戻す。
    - 並列の部分では、子を「更新行列の大きさの和が親の前線の大きさまで」の塊にまとめ、塊の順に足す。子 1 本ずつだと、子が多く軽い節点 (waihi の根: 子 83340 本) で、錠の手間が分解を上回った。
  - `ENOMOTO_T_MF_POOL_GROW=1`: 最初の分解だけ、置き場に足りる配列がなければ、一番大きいものを広げて使う。
  - 決め打ちの値はない。
- 因子は変わらない。各要素に足す順 (元の値、子の順の更新行列) は前の形と同じ。
  - 単体テスト `mf_variants` (LLᵀ・LDLᵀ、並列・逐次の部分、台形・正方形、2 回目の分解) で、因子と解のビット一致を確かめた。
  - 10 問の根の LP でも、目的値・内点法の反復の数が全部同じ。
- 速さとメモリ (根の LP の内点法 + クロスオーバー、前の形と続けて):
  - square41: 4T 49.6 → 43.1 秒、1T 最大メモリ 3088 → 1143 MB。
  - square47 4T: 119.9 → 95.8 秒。
  - rail01・rail02・waihi・savsched1 は揺れの範囲。
  - 4T の最大メモリはあまり減らない (square41 3716 → 3591 MB)。
- 確かめ:
  - cargo test 460 通過。
  - check_default は既定 (新しい形)・前の形の両方で一致。`ref_default.json` は変えていない。check_default は 1T の MIP で、内点法はほとんど通らない。
  - fuzz 7 本 (新しい既定、1T・4T) と LP の fuzz (多前線法の下限を 0 にして必ず通す、`ipm_crossover`・`auto`) は、誤答・食い違い 0。
- 同じ調べで作った `ENOMOTO_XO_PUSH_RACE` (単独の LP の押し出しの間に二段解法を同時に解く) は既定オフのまま。`ENOMOTO_XO_PUSH_FINISH` は効かなかったので閉じた (同 8 節)。

## 2026-12-05: LSBOOST の d を既定から外す (krka 1T 0.5→36 秒・binpack4-48 0.2→6 秒の後退、analysis/regress_20261205/krka_binpack48.md。`ENOMOTO_MIP_LSBOOST` の既定 `od` → `o`、`=od` で 12-04 の既定、`=0`・`off` で切る。利用者の判断)

- 後退: rel240c (analysis/rel240c_20261204 4 節) で、前の既定 (rel240b) より大きく遅れた 2 問の原因が `d` (Local-MIP の重み上げの DDFW の寄付) と分かった。
  - neos-3004026-krka: 1T 0.5 → 36 秒、4T 0.3 → 39 秒。
  - fhnw-binpack4-48: 1T 0.2 → 6 秒。
  - どちらも目的 0 の実行可能性の問題。前処理の早い Local-MIP が、`o` では 2〜3 万手で解を見つけるのに、`od` では上限まで回っても見つからない。
  - `d` だけを外す (`=o`) と、種 1〜3・1T/4T のどれでも戻る。
- `d` の直し方の案 (既定オフの試作として後で比べる、まだ作っていない) は krka_binpack48.md の 4 節。
- 確かめ:
  - cargo test 462 通過。
  - check_default は 6 問全部が基準と一致した。`ref_default.json` は変えていない。
  - fuzz 7 本 (新しい既定、1T・4T) は誤答 0 (`analysis/lsboost_20261202/fuzz_o_back.sh`)。
  - krka・binpack4-48 は戻った (`res_krka_after.jsonl`)。
    - krka: 1T 0.5 秒、4T 0.3 秒。
    - binpack4-48: 1T 0.2 秒、4T 0.1 秒。

## 2026-12-05: 疎化の後のかけ直しの判定を直す (`ENOMOTO_MIP_PREMARG` の既定 `rdg` → `rdgcvs`、`=rdg` で前の既定、`=0`・`off` で切る。利用者の判断)

- きっかけ: neos-3627168-kasai の後退 (analysis/regress_20261205/kasai.md)。
  - PyPI 0.2.1 では 1T 82〜95 秒・4T 33〜43 秒で解けた。今の既定では 1T 3 種とも 600 秒で時間切れ、4T は時間切れ / 362 / 184 秒だった。
  - 原因は `g` (12-03 に既定化) が、疎化の後の前処理のかけ直しを「見込みの効率が低い」として飛ばしていたこと。
  - そのため、疎化で 1 列以下に縮んだ 462 行が残り、根の LP が 1652 行になった (かけ直せば 1190 行)。
  - 見込みには 2 つのずれがあった。
    - 手間の見込みが、前処理全部の手間 (2.8 億 ticks、かけ直しで回らない LP プロービングを含む) だった。実際は 133 万 ticks。
    - 得の見込みに、行が消えることが入っていなかった。
- 中身 (新しい閾値はない):
  - `c`: 手間の見込みを、段ごとの記録のうち、かけ直しで回る段の手間の和にする (`represolve_cost`)。
  - `v`: 得の見込みに、疎化で非零 1 本以下に縮んだ行の非零を足す。
  - `s`: かけ直しを飛ばしても、縮んだ行を境界に換えて消す (`sparsify_unit_rows`。衝突の組・含意による境界は持ち越す)。
  - kasai を直すのは `s`。`c`・`v` は見込みを実際の手間に合わせる直し (kasai 1.58e6 対 実際 1.33e6)。
- 結果
  - kasai (600 秒、種 1〜3): 1T 91〜107 秒・4T 51〜83 秒。4T の 0.2.1 との約 1.7 倍の差は、部品 1 つに帰せない差として残る (kasai.md 3 節)。
  - `g` を入れた理由の 5 問 (supportcase6・turama・mzzv11・nursesched-medium-hint03・splice1k1): `g` の得が残る (前処理の秒はほぼ同じ)。
  - 見張りの集合 (analysis/pset2_20261205 の guard、19 問・60 秒・種 1〜3): 1T 1.002 [0.999, 1.005]・4T 0.999 [0.991, 1.006]、解けた数 57 → 57、1.25 倍超の遅れなし。
- 確かめ
  - cargo test 462 通過。
  - check_default は既定・`=rdg` とも 6 問一致した (ref_default.json は変わらない)。
  - fuzz 7 本 (既定) は 1T・4T とも誤答 0。
- G 集合 (64 問、300 秒) と P の全体は、まだ回していない。

## 2026-12-05: G5SEQ_SCALE_CAP を既定から外す (`ENOMOTO_MIP_G5SEQ_SCALE_CAP` の既定を `0` に、`=1` で前の形。H7if、利用者の判断)

- 後退: triptim1 1T が 230 秒 → 600 秒の時間切れ (rel240b → rel240c、analysis/regress_20261205/triptim1.md)。
  - 上限で尺度の比べを止めて内点法 + クロスオーバーに切り替えると、根の頂点の端数が 599 本になる。上限なしでは尺度つきの写しが 75585 反復で解き、端数 2 本。
  - 内点法の方が速く着くので、「先に結論を出した方を採る」規則 (試作 `ENOMOTO_MIP_G5SEQ_CONT`、既定オフのまま残す) では取り戻せない。
- 代わりに失うもの: chromaticindex512-7 1T が 146 → 180 秒。P (candp2 の 11 部品まとめて) では中立だった。
- 確かめ: triptim1 1T 228.9〜232.7 秒で最適。check_default 全部一致、cargo test 462 通過、fuzz 7 本 (1T) 誤答 0 (analysis/regress_20261205/triptim1.md の 5 節)。

## 2026-12-05: Python の API に論理の制約を足す (`Model.add_or`・`add_implies`・`add_at_most_one`・`add_exactly_one`・`add_equiv`・`add_xor`、否定の文字 `~x`。H7if、利用者の依頼)

- 中身 (`python/enomoto_solver/logic.py`・`model.py`・`variable.py`。Rust は変えない):
  - 0-1 変数 (整数で境界が [0, 1] の中) の文字 `x` と否定 `~x` (`Variable.__invert__` が `Literal` を返す) を受ける。
  - 1 本の 1 次の行に直して `add_constraint` と同じ口で渡す (否定の文字は `1 − x`)。前処理と LCG の LogicView が節・高々 1 つとして見つける。
  - 文字は可変長の引数で渡し、重複は 1 つとして扱う。空の並び・0-1 でない変数・ほかの Model の変数は ValueError。
  - `x` と `~x` を両方含む節はいつも成り立つので行を足さない。文字が打ち消し合って成り立たない制約は ValueError。
  - 戻り値は `add_constraint` と同じく None。`add_and` (全部真 = 固定) と指標制約 (big-M が要る) は作らない。
- README (英・日) の Usage に「Logical constraints / 論理の制約」の節を足した。
- 確かめ:
  - `tests/test_logic.py`: 各メソッドと混ぜた形で 25 問ずつ、全部の 0-1 の割り当ての数え上げと最適値・実行可能性が一致。誤った入力のエラー。Python のテスト全体 80 件通過。
  - 乱数の 3 文字の節 (0-1 変数 80・節 240 / 340) で HiGHS と答えが一致 (最適値 89 / 実行不能)。
  - cargo test 462 通過、check_default 全部一致 (Rust は変えていない)。

## 2026-12-06: GAP1 の w の first fail を効いている間だけ使う (`ENOMOTO_MIP_GAP1_FFADAPT` の既定を `e` に、`=0`・`off` で前の形 (いつも使う)。FcsJ、利用者の判断)

- 後退: neos-933966 1T が rel240b の 155〜330 秒から、3 種とも 600 秒の時間切れになった。原因は GAP1 の `w` だけ (analysis/regress_20261205/neos-933966.md)。
  - `w` の first fail (同点の候補を列の最短の行の長さで並べ替える) で子の LP が双対退化し、強分岐を退化で飛ばす回が増える。同点が繰り返し出て、LP 1 回の反復が 231 → 405 に増える。
- 中身: first fail で同点の並びが変わった分枝の子と、変わらなかった分枝の子を分けて、処理した数と実行不能で閉じた数を数える。
  前者の閉じた割合 (生の割合) が後者を厳しく上回る間だけ、変えた並びを使う。前者がまだ 1 つもないときは使う。決め打ちの値はない。
  - (閉じた+1)/(処理した+2) で比べる形 (`=b`) は、閉じた子がほとんどない問題で数の少ない側を高く見積もるので切れにくい (neos 種 3 で 493 回使って時間切れ)。
- 結果 (analysis/regress_20261205/ff_adapt.md):
  - neos-933966 1T (600 秒): 時間切れ 3 → 350.9・374.5・157.3 秒で最適 (`w` なしの 329.5・260.6・154.6 秒並み)。
  - chromaticindex512-7 1T (`w` を既定にした根拠): w が並びを変える回が 0 回で道筋は同じ (139.5〜154.9 秒 → 144.7〜150.3 秒、揺れの内)。
  - candp2_20261203 の組 (P 58 問 × 種 1〜3、1T・60 秒): 解けた数 126 → 128、シフト付き幾何平均 16.58 → 16.48。
- 確かめは次の節 (VBCLQ と一緒)。

## 2026-12-06: VBCLQ の既定を `eg` → `e` に戻す (`=eg` で 12-04 の既定。FcsJ が入れた、調べは HEQ1、利用者の判断)

- 後退: supportcase40 4T。`g` (VB01 の変種のサブ MIP を、解が出た後は前のサブ MIP が解を良くしたときだけ続ける) が、外れの変種の後に当たる変種 (tight, best) を飛ばす。
  - VB01 の解が最適の 70% 上 (`eg`) か 0.6% 上 (`e`) かで分かれ、解けた数は `e` の組で 20 本中 19 本、`eg` の組で 20 本中 9 本 (analysis/regress_20261205/supportcase40.md)。
  - 全部の変種を回すのにかかるのは 9 秒ほど。`g` が縮めた VB01 の時間は hybrid_20261202 36 節の 6 問で 0〜0.2 秒だった。
- 確かめ (2 つの既定の変更を入れた版):
  - cargo test 463 通過。
  - check_default は 6 問とも基準と一致した (道筋が変わる問題はない)。`ref_default.json` は書き直していない。
  - fuzz 7 本 (`analysis/regress_20261205/fuzz_default_1206.sh`、release019 と同じ組) は 1T・4T とも誤答 0。

## 2026-12-06: LCG の理由の表の溜まりを直す (`ENOMOTO_MIP_LCGTBL` を既定に、`=0`・`off` で前の形。利用者の判断)

- 後退: rocI-4-11 1T で、LCG を回すほど RSS が増え (61 秒で 12.5 GB)、MEMCAP で 55〜70 秒に打ち切られていた。解けた回でも 5 GB を超えていた。
- 原因: LCG の理由の表 (`table`) が、記録から消えた行を捨てずに溜めていた (61 秒で 1.93 億本・約 14.8 GB。表を指す記録は高々千本)。
  1. 衝突のプールの伝播が、締まらない文字 (同じ文字を課す節の 2 本目以降) にも印を付け、LCG ではそのたびに表に 1 行積んでいた。
  2. 写しの始めまで戻すときの切り詰めを最初の決定から取るため、決定がないと何も捨てなかった。
  3. 決定のない段で戻すと、生きた行の間に死んだ行が残った。
  - 表が 5 億本を超えると理由の番号が -9 (含意) に化ける形でもあった (今回は先にメモリの上限で止まっていた)。
- 直し (src/mip/lcg.rs・conflict_pool.rs・domain.rs):
  - 締まる文字だけに印を付ける。
  - 始めまで戻すときは表を空にする。
  - 戻すときは外す記録が指す番号から後を捨てる。表が始めより上の記録の 2 倍を超えたら、指される行だけに詰めて番号を付け替える (償却)。
  - 表が番号の幅の半分 (2.5 億本) を超える前にも詰める。詰めた後は記録の数以下なので、番号が化けることはない。
  - 決め打ちの値はない。探索の道筋は変えない (行の番号の付け替えだけ)。
- 測った結果 (1T、600 秒、種 1〜3、analysis/lcg_20261202 34 節):
  - rocI-4-11: 既定は時間切れ・256・407 秒 (ピークの RSS 5.3〜11.5 GB) → 495・245・318 秒 (130〜146 MB)、3 本とも最適。
  - bnatt400・bnatt500・chromaticindex512-7 は中立 (やや速い)。
- 診断 `ENOMOTO_MIP_LCGMEM=1` (既定オフ): LCGBANK の前後に RSS と LCG・木の各部の大きさを出す。
- 確かめ: cargo test 463 通過、check_default 全部一致、fuzz 1T・4T 11 本ずつ誤答 0。

## 2026-12-06: `PREMARG` の `r` でプロービングを省くとき、今回固定になった列の組・含意を除く (誤りの種の直し、利用者の承認)

- 見つけたきっかけ: 試作 `ENOMOTO_MIP_LEARN2` の `p` (analysis/learn2_20261205/README.md 5 節)。fuzz_objint の種 143 では、DUALEQ のかけ直しで代入して消え 0 に固定された列 x12 に、前の回の組 x2 ∨ x12 が残った。前処理の後の問題に足すと、最適値が 82 → 148 になる正しくない組だった。
- 既定でこの組を読む所 (クリークのグラフ・含意の境界のカット) は固定の列を飛ばすので、既定の答えは誤っていなかった。
- 直し: 省くとき、前の回に固定でなく今回固定になった列に触れる衝突の組・含意による境界を除く。
- check_default は一致した (既定の道筋は変わらない)。fuzz 7 本は 1T・4T とも誤答 0。cargo test 463 通過。

## 2026-12-06: メモリの守りの写しの見積りを実測に合わせる (`ENOMOTO_MIP_MEMGUARD_PRE=mk` を既定に、`=0`・`off` で前の形。利用者の承認)

- きっかけ: nosol 候補 3。square47・supportcase19 の 4T で、メモリの守りが FJ の写しと根の LP の同時実行の写しを断っていた (analysis/nosol_20261205、reg4t_20261202 §6〜9)。
- 調べ (analysis/memest_20261205):
  - 断る理由は、写し 1 つの見積りより、木の従のスレッドの取り置き (3 本 × s)。square47 の s は前処理の前の問題の大きさ (8.10 GB) だった。
  - 式 `est_copy` (非零 270 + 行・列 1700 + 450 MB) は求解全体の育ちに当てはめた値で、写しには大きすぎた。FJ の写しの実際の増えは square47 で約 1.17 GB (式 2.90 GB)、
    supportcase19 で約 1.2 GB (式 4.06 GB)。bobin の木の従のスレッド 3 本で約 0.42 GB (式 0.614 GB × 3)。
- 直し (src/memguard.rs):
  - `m`: 外側の求解の前処理の後 (主のスレッドの `set_copy`) で、主が始めから実際に育った分を写し 1 つの大きさ s とする (前処理の後の問題の `est_lp` から
    `est_copy` の間)。s / 式 の比を、以後の写しの見積り (FJ・木の従のスレッド・サブ MIP・解発見) に掛け、取り置きもこの s で数える。
    写しを 1 つも持っていない間の `acquire` のたびに測り直し、大きくなっていれば上げる (下げない)。
  - `k`: 根の LP の同時実行・内点法の写しの取り置きは、測り直す前の s (式の値) で数える。`m` だけでは同時実行の写しを持てるようになり、
    kasavu (16.8 → 44.4 秒)・square41 (47 → 76 秒)・temuka (146 秒 → 300 秒で終わらず) の根の LP が遅くなった (reg4t §8 の sabxy と同じ形)。
  - 決め打ちの値・倍率は足していない。
- 測った結果 (4T・種 1、square47・supportcase19 は 600 秒、他は 300 秒):
  - 状態・目的値は 9 問 (square47・supportcase19・kasavu・temuka・square41・bohle・gfd・cygnet・bobin) とも前と同じ。根の LP は kasavu・temuka・square41 で反復の数まで同じ。
  - FJ の写しは 5 問で持てるようになった。square41 は強分枝・サブ MIP・解発見の写しも持てる。最大の使用量は bohle の 9.5 GB まで (上限 14.34 GB)。
  - square47・supportcase19 の解なしは直らない (FJ は解を出さず、根の LP は同時実行を断られたまま二段解法で 600 秒を使い切る)。
- 記録に残すだけの件: 勘定は主の使用量を「全体 − 持った写しの見積り」で出すので、写しを持った直後のまだ育っていない間は主を小さく見る (始めたときの使用量まで下がる)。
- 確かめ: cargo test 463 通過。check_default は 6 問とも基準と一致した (道筋は変わらない。`ref_default.json` は書き直していない)。
  fuzz 7 本 (analysis/memest_20261205/fuzz_default_mk.sh、release019 と同じ組) は 1T・4T・上限 3 億バイトの 4T とも誤答 0・不一致 0。

## 2026-12-06: 根の FJ・Local-MIP のスレッドを、解が出ない間は根のカットのループの終わりまで回す (`ENOMOTO_MIP_ROOTFJ` の既定を `k` に、`=0`・`off` で前の形。利用者の承認)

- きっかけ: nosol の候補 1 (analysis/nosol_20261205)。根が重い問題では、根の FJ・Local-MIP のスレッドが解のないまま 0.25 × 時間上限で止まり、根の残りの間は何も解を探していなかった。
- 中身: 2 スレッド以上で、解が出ない間の FJ のスレッドの延長の上限 `ENOMOTO_T_MIP_FJ_NOSOL_FRAC` (0.25) を 1.0 にする。
  - スレッドは、根のカットのループの終わり (今までの止める合図) か、ほかからの暫定解で止まる。`ENOMOTO_MIP_HYBRID` の `t` と同じ延長。
  - 決め打ちの値は足していない。1 スレッドでは FJ のスレッドが立たないので、何も変わらない。
  - ほかの値を渡すと既定の `k` に代わる。根の LP の前の `p` を足すときは `kp` と書く。
- 測った結果 (analysis/nosol_20261205/proto/README.md):
  - 型 A・B の 6 問 (4T・600 秒・種 1):
    - rail01 で、FJ のスレッドの Local-MIP が 179.6 秒に解を見つけた (既定は解なし、最終 -28.27)。
    - ほかの 4 問 (jarama・ns1644855・rail02・gfd) は変わらない。
  - 型 C の 9 問 (4T): 変わらない。8 問は根のカットのループが 150 秒より前に終わるので、延びる時間がない。
  - 見張りの集合 (pset2 の guard 19 問、4T・60 秒): SGM の比 0.998、解けた数 19・19、1.25 倍超なし。
- 確かめ: cargo test 463 通過。check_default は 6 問とも基準と一致した (1T の道筋は変わらない。`ref_default.json` は書き直していない)。
  fuzz 7 本 (analysis/nosol_20261205/proto/fuzz_default_rootfj.sh、release019 と同じ組) は 1T・4T とも誤答 0・不一致 0。

## 2026-12-06: 木が閉じた後はすぐ探索を終える (`ENOMOTO_MIP_CLOSESTOP` を既定に、`=0`・`off` で前の動き。親の依頼・利用者の承認)

- 件: 4T で LCG などが木を閉じた (`root_dead`) 後も、主のスレッドが潜りを続けていた (chromaticindex1024-7 4T 種 2 で閉じた後 6.9 秒・80 ノード)。
  `root_dead` は根まで戻るときにだけ効き、潜りの子は根まで戻さずに処理するため。
- 直し (src/mip/solver.rs、analysis/closestop_20261206): 閉じた後は潜りの子を待ち行列に戻す (取り出すときに矛盾で刈られる)。主のスレッドは共有の待ち行列の所で
  探索を終える。LCGBANK の LCG の直後に閉じていればそのノードの残りをしない。終わりの確かめ (残ったノードの下界) は主の `root_dead` があれば省く。
- 結果: 閉じてから終えるまで 6.87 秒 → 0.01 秒。状態・目的値は同じ。
- 「終えた後の研磨が 7〜20 秒」は研磨ではなかった: Solver の時計 (前処理の後から) と入口の時計の差 (前処理の時間、512-7 で約 8 秒、1024-7 で約 21 秒)。研磨の LP は 0 本。
- 確かめ: cargo test 463 通過、check_default 一致、fuzz 7 本 × 1T・4T 誤答 0・不一致 0。

## 2026-12-06: 含意の 2 項のカットを clique の表で束ね、根で効かなかったカットを木の前に外す (`ENOMOTO_MIP_IMPLBD_CLQ`・`ENOMOTO_MIP_TREE0DROP` を既定に、`=0`・`off` で前の形。利用者の判断)

- 背景: traininstance6 4T の後退 (rel240b → rel240c、145.7 → 350.1 秒、analysis/regress_20261205/traininstance6.md)。
  - 根の LP の頂点によって、カットの第 1 回に非零 2 個の含意のカット (implied bound) が 1076 本入り、木の LP の行が 2346 → 3545 (+51%) になる。
  - その型に入ると、木の 1 ノードが 35〜40% 重く、ノードも約 2 倍になる。
- `IMPLBD_CLQ`: 同じ列・同じ向きの含意のカットで、y の文字が clique の表で互いに隣り合う (高々 1 つが真) ものを、1 本の持ち上げた行 `s x_k + Σ d_j L_j ≤ b` にまとめる。
  - 束ねた行が破られていれば入れ、それで覆われる 2 項の行は入れない。clique の表から導ける行だけで、新しいしきい値はない。
- `TREE0DROP`: 木に入る前に、根のカットのループのどの回でも双対値が 0 で、今の基底でも基底にあり双対値が 0 のカットの行を LP から外す (プールには残る)。
  - 「効かなかった」は双対値がちょうど 0 のまま、で決める (新しいしきい値はない)。
- 効き目 (analysis/regress_20261205/traininstance6_fix.md、analysis/clqp_20261206)
  - traininstance6 4T 種 1〜6: 幾何平均 301 → 234 秒 (両方)。clq 単独 248、t0d 単独 214。種で 2 倍前後振れるので、腕どうしの差は区別できない。
  - mzzv42z 4T: 56 → 23 秒 (根で閉じる、ノード 0)。mzzv11 4T もノード 0 で閉じる (時間はほぼ同じ)。
  - P の 58 問 × 種 3、60 秒: 1T 0.979 [0.946, 1.014]・解けた数 122 → 124、4T 0.993 [0.954, 1.033]・141 → 141。中立。
    - 得: mzzv42z (1T 0.44・4T 0.48)、10teams (1T 0.65・4T 0.49)。
    - 1.25 倍を超える遅れは 4T の blend2 1.29 だけ (腕ごとに出る問題が違い、揺れとみる)。
- 根の LP の採用を手間で決める案 (`ENOMOTO_MIP_RACE_SCALED_FRESH`、`1`・`s`) は既定にしない。
  - `1` は全種で同じ遅い型の頂点になり遅い (433 秒)。
  - `s` (1T と同じ解き方) は traininstance6 で 207 秒だが、mzzv11 4T で 2〜5 割遅い。
- 確かめ
  - fuzz 7 本 (1T・4T)・mip_fuzz_clique 300・mip_fuzz_fixed_charge 300 (1T・4T、HiGHS と) は誤答 0 (先端 0f90a0f4c で回し直した、analysis/clqp_20261206/fuzz_tip.out)。
  - P の 1392 回でも、既定との最適値・MIPLIB の既知の値との食い違いは 0。
  - cargo test 463 通過。check_default は 6 問とも基準と一致 (ref_default.json は変わらない)。

## 2026-12-06: 対称性の検出の最初の細分化を分割の細分化 (割り手のセルの待ち行列と小さい側) の形に (`ENOMOTO_MIP_SYMFAST=r` を既定に、`=0`・`off` で前の形。親の依頼・利用者の承認)

- 件: chromaticindex512-7 で検出に 3.6 秒、1024-7 で 13.6 秒 (COPT は 12T で全体 1 秒)。段 1 の診断 (`ENOMOTO_MIP_SYMPROF`、analysis/symprof_20261206) で、
  検出の 8 割が最初の細分化だった。毎回全部の行と列を塗り直し、区別が 1 回に 1 段しか伝わらないので、512-7 で約 1000 回、1024-7 で約 2000 回回っていた。
- 直し (src/mip/symmetry.rs の `refine_pt`): bliss・Traces と同じ分割の細分化。割り手のセルへの係数の多重集合で触れた頂点だけを割り、割れたセルは最大の断片を除いて待ち行列へ。
  着く分割は前と同じ (色の値は違う)。色の値は一対一の混ぜ方 (fmix64) で作る (`mix(種, 番号)` では列と行の値が重なり、後の探りの細分化が変わった)。
- 結果: 最初の細分化 512-7 2.7 → 0.03 秒、1024-7 12.3 → 0.07 秒。検出 4.5 → 1.3 秒、14.1 → 2.1 秒。生成元・軌道・探りの回数は同じ。
  全体 (1T・種 1) 177.5 → 166.8 秒、652.2 → 627.0 秒。
- あわせて、前の検出から引き継ぐ口 `detect_seeded` (初めの列の色・前の生成元。試作 F のため、既定の道は使わない) を足した。
- 確かめ: 分割の一致 (`ENOMOTO_MIP_SYMFAST_CHECK`) は 8 問すべて同じ。cargo test 465 通過 (分割の一致と口のテストを足した)。check_default は 6 問とも基準と一致。
  fuzz 7 本と対称性の fuzz 2 本 (1T・4T) は誤答 0・不一致 0。

## 2026-12-06: LCG と木の時間を成果で配る (`ENOMOTO_MIP_LCGBANK` の既定 `pi` → `pieqo`、`=pi` で前の既定、`=0`・`off` で切。利用者の了承)

- 中身 (`src/mip/hybrid.rs` の `LcgBank::eff_share`、`src/mip/solver.rs` の `lcg_bank_tick`): LCG の取り分を、行き詰まりの兆し q × w の代わりに、両腕の成果の効率の比で決める。
  - 成果 = 実質の残りの重み (開いた重み Σ0.5^深さ − 閉じたと分かる重み) の減り。LCG は (a) LCG の 1 回の前後の減りと (b) 木の窓で LCG の節が使われて閉じた分、木は残り。
  - `o`: 効率は腕ごとに自分の成果 / 秒 (両腕の平均でならさない)。取り分 = e_L / (e_L + e_T)。
  - `q`: 成果がまだない間の事前は今の q (なければ 1/2)。
  - 新しい閾値はない。
- 根拠 (analysis/lcg_20261202 35・36・38 節):
  - 9 問 1T 300 秒: rocI-4-11・qiu・bnatt400 で pi より速く、mzzv42z は同等。
  - P の 58 問 × 種 3、60 秒: 1T は解けた 125 → 124・ずらし幾何平均の比 0.995、4T は 141 → 141・0.999。中立。1.3 倍を超える差は 10teams・noswot だけで、どちらも pieqo が速い。誤答 0。
- 弱み (直しは試作 `v`・`s`、既定は切。39・40 節): 両腕とも成果がほぼ 0 のとき、ごく小さい値の比で取り分を片方に寄せる (P の mc11 種 2 で取り分 0.997・LCG 42 秒)。
- 確かめ:
  - cargo test 463 通過。
  - check_default は 6 問とも基準と一致した (道筋が変わらない)。`ref_default.json` は変えていない。
  - fuzz 7 本 (1T・4T、既定のまま) は誤答 0。

## 2026-12-06: 対称性の検出の探りと深い探索を分割の構造の上で行う (`ENOMOTO_MIP_SYMFAST` の既定 `r` → `rp`、`=r` で前の既定、`=0`・`off` で前の形。親の依頼・利用者の承認)

- 件: 最初の細分化を直した後も、highschool1-aigio・neos-873061 では探りと深い探索の段ごとに全部の行と列の色の表 (`groups`・`refine_inc` の中) を作り直していて、検出に 4〜5 秒かかっていた。
- 直し (src/mip/symmetry.rs の `Part`・`search_part`、src/mip/sympre.rs の `probe_part`): 最初の細分化の後の分割を土台にし、1 段ごとに写して 1 列を個別化し、そのセルだけから細分化する。
  A と B の分割はセルの番号で対応させ、近道の置換も分割から作る。確かめ (`verify`) は前と同じ。
- 結果 (1T・種 1、検出 r → rp): highschool1-aigio 4.51 → 1.75 秒、neos-873061 4.87 → 0.53 秒、huahum 0.80 → 0.17 秒、chromaticindex512-7 0.90 → 0.53 秒、1024-7 1.79 → 1.12 秒。
  探りが時間の上限で止まる問題では見つかる生成元が変わる (highschool 28 → 31、huahum 71 → 73)。全体の秒は中立 (512-7 163.2 → 163.3 秒、1024-7 603.7 → 608.4 秒)。
- P の 58 問 (1T・種 1〜3・60 秒): 解けた数 126 → 126、シフト幾何平均 16.204 → 16.233 秒 (中立)。生成元が変わったのは ns1116954 (9 → 13) だけ。
- 確かめ: cargo test 466 通過。check_default は 6 問とも基準と一致。fuzz 7 本と対称性の fuzz 2 本 (1T・4T) は誤答 0・不一致 0。記録は analysis/symprof_20261206 の 5 節。

## 2026-12-07: 網の検出で、小さいとして消した品種の行から品種を作り直さない (`ENOMOTO_MIP_MCF_SKIPTRIED` を既定に、`=0`・`off` で前の形 (SCIP と同じ)。親の依頼・利用者の承認)

- 件: PRELCG の F で固定 4 本を返した後の chromaticindex1024-7 で、網の検出に 27〜31 秒かかっていた (analysis/prelcg_20261206 9 節)。
- 原因 (analysis/mcfslow_20261207): `extract_flow` (SCIP の `extractFlow`) は品種を作り終えるたびに、その時点の最大の品種の半分より小さければ消し、行を品種の外に戻す。
  品種が数千行まで育ってから消されると、同じかたまりの別の行から作り直すことを繰り返す (1 回の検出で 12768 回、行を延べ 3443 万本)。大きさの 2 乗の手間。
- 直し (src/mip/mcf.rs): 小さいとして消した品種の行を、以後、品種を始める行にしない (ほかの品種が育つときに取り込むのは今までどおり)。決め打ちの値はない。
- 結果: 上の問題で網の検出 27 秒 → 0.28 秒 (見つかる品種は同じ)。網の比べ (前処理の後の検出の診断、19 の場合) で 18 は検出の結果が同じ、残る kasavu は前処理の揺れ
  (同じ設定でも行の数が変わる。網はどれも見つからない)。cuanza 2.6 → 1.3 秒。
- 診断 `ENOMOTO_MIP_MCF_TIME` (既定では出さない): 網の検出の段の秒と `extract_flow` の数え。
- 確かめ: cargo test 466 通過、check_default 一致、fuzz 7 本 × 1T・4T 誤答 0・不一致 0。

## 2026-12-06: LCG を専用のスレッドで回し、木のスレッド 1 本と成果で役を入れ替える (`ENOMOTO_MIP_LCGTHREAD` の既定を `efi` に、`=0`・`off` で前の形 (0 番のスレッドの取り分の LCG)。親の依頼・利用者の承認)

- 中身 (src/mip/lcgthread.rs、src/mip/solver.rs)。複数スレッドの外側の求解だけで使い、1T・サブ MIP では使わない (道筋は今のまま)。
  - LCG の探索役を専用のスレッドで、根の LP の前から回す。0 番のスレッドが根の決まった所と木のノードごとに、学んだ節・解・閉じたことを取り込む。
    閉じたら CLOSESTOP の形で止める。
  - `e`: 木のスレッドは減らさない。最後の木のスレッドが、LCG のスレッドと成果の効率 (残りの重みの減り / 秒) の比べで役を入れ替える。
  - `f`: 葉の LP が実行不能・打ち切り以上なら、証明の行を作る。
  - `i`: 根の段は空きのコアがあるときだけ回る (自分以外に状態 R のスレッドがスレッド数だけあれば休む)。
    Linux 以外や `/proc` が読めないときは「空きあり」として `ef` と同じ動き。
  - 1 区切りの手間は、前の区切りの間に 0 番のスレッドが使った手間 (ticks)。決め打ちの値はない。
  - 写しのメモリは memguard の写し 1 つとして取り、持てなければ前の形に戻る。
  - 探索役は外から渡せる口 (`spawn` の `eng`、前処理から持ち越した `hy_lcg`) を残した (PRELCG とつなぐ予定)。
- 根拠 (analysis/lcgthread_20261206 の §6〜8、4T):
  - 閉じる型での得:
    - 段 2 の 9 問 × 種 1・2、300 秒: 解けた 15 → 18、ずらし 10 秒の幾何平均比 0.505 [0.265, 0.964]。
    - bnatt400 0.07、chromaticindex1024-7 0.18、bnatt500 0.30 (既定は 300 秒で解けず)、chromaticindex512-7 0.39。
  - guard 19 問 × 種 1〜3、60 秒: 解けた 57 → 57、efi / 既定 1.008 [0.998, 1.018]。中立。
  - P の 58 問 × 種 1〜3、60 秒 (ef): 解けた 141 → 141、1.015 [0.998, 1.033]。中立。1.3 倍を超える差は 10teams (0.71、ef が速い) だけ。
  - 誤答 0。
- 確かめ:
  - cargo test 466 通過。
  - check_default は 6 問とも基準と一致した (1T の道筋は変わらない)。
  - fuzz 11 本を 1T・4T・4T でメモリの上限を絞ったもの (既定のまま) で回し、誤答 0 (analysis/lcgthread_20261206/fuzz_default.out)。

## 2026-12-07: 絶対値が 1e15 を越える活動量の寄与を無限と同じに数える (`ENOMOTO_MIP_HUGEACT` の既定を `1` に、`0`・`off` で前の形。正しさ、親の依頼・利用者の承認)

- 起きていたこと (analysis/bigbound_20261207):
  - fuzz_rcbig の `big` (上限のない整数列の一部に 9.2e17 の有限の上限) で、既定でも 300 問中 4 問が誤答だった。
  - 9.2e17 付近では 1 ulp が約 128 あり、境界 × 係数を活動量の和に足すと、ほかの項が桁落ちで消える。
  - 次の 3 つで、最適解を切っていた。
    - 伝播の活動量: 締めすぎる。
    - 2 回目の前処理: 支配された列・双対の締め。
    - 衝突の説明の slack: 強すぎる節を学び、LCG が木を閉じる。
- 直し (src/mip/domain.rs・mod.rs・clique.rs):
  - 寄与の絶対値が `HUGE_ACT` を越えるものは、無限と同じに数える (有限の和に入れない)。
  - `HUGE_ACT` = 1e15 は、`propose_upper`・`propose_lower` がすでに境界の上限としていた値で、SCIP の `numerics/hugeval` と同じ。
    新しい値は足していない。
  - 衝突の説明では、大域の境界の寄与が巨大な列は今の境界で数えて説明に含める (今の境界も巨大なら説明をあきらめる)。
- fuzz `scripts/mip_fuzz_bigbound.py` を足した。gen・rc の 2 型の問題で、上限のない整数列の半分に 9.2e17 の上限を置く。
  答えは、上限を無限に戻した問題の HiGHS の値と比べる。
  - 1000 問の誤答: 直す前は 1T 2・2T 1・4T 9、直した後は 0・0・0。
- 確かめ:
  - cargo test 471 通過。
  - check_default 一致。
  - fuzz 9 本 × 1T・4T で誤答 0・不一致 0。
  - P58 (60 秒、種 1) の 1T・4T: 状態・目的値はすべて同じ。幾何平均比 def / off は 1T 1.012、4T 0.991 で揺れの範囲 (中立)。

## 2026-12-08: 打ち切り値つきの知識に印を付け、緩い上限の読み手に渡さない (`ENOMOTO_MIP_KNOWGUARD` の既定を `1` に、`0`・`off` で前の形。正しさ、親の依頼・利用者の承認)

- 起きていたこと (analysis/knowstore_20261208 の 2.3・7):
  - LCG の専用スレッドは、自分の解で締めた上限で節と「閉じた」印を作り、木へ渡す。
    木がその解を受け取らない (または受け取る前) と、木の持たない上限で刈ることになる。
  - 木が LCG の解を受け取らない試し (`ENOMOTO_MIP_KNOWTEST=r`) の 4T の fuzz で誤答 85/1000・41/500・33/500。
- 直し (src/mip/knowscope.rs (新)・solver.rs・separation.rs・lcgthread.rs):
  - 学んだ節・行・辺・カットに、書いた時点の刈りの上限 `u` を印として付ける (無限なら Global)。読み手は自分の上限 `l` が `u` 以下のときだけ使う。
  - LCG → 木の節の束と「閉じた」印、再スタートで持ち越すカット・溜めのカット・`learned2` の辺 (LEARN2 `r`/`e`・SCCEQ `r`) を確かめる。
    基準は `RESTART_LITS` と同じ (自分の暫定解と利用者の打ち切り値で決まる上限)。サブ MIP の再スタートでは `RESTART_CUTS` を取り込まない。
  - 新しい値は足していない。診断 `ENOMOTO_MIP_KNOWSCOPE=1` (既定は切) で、溜め場所ごと・印ごとの本数と緩い読みの数を出す。
- 根拠:
  - 上の fuzz は確かめで 0。再スタートの型 (暫定解を渡さず、子に引き継ぐ上限だけを渡す) は前後とも 0。
  - P58 (60 秒、種 1): 1T で落とした知識は 0。4T で LCG の束 32 を 9 問で落とした。状態・最適値の食い違いは無い。
    幾何平均比 def / off は 1T 1.017、4T 1.047 (落とした 9 問だけでは 0.996)。揺れの範囲 (中立)。
- 確かめ:
  - cargo test 475 通過。
  - check_default 一致。
  - fuzzthreads の 15 本 × 1T・4T で誤答 0。

## 2026-12-08: 再スタートの前処理で、同点の支配の固定を動的な orbitope の列に当てない (`ENOMOTO_MIP_DOMSYM` の既定を `1` に、`0`・`off` で前の形。正しさの備え、親の依頼・利用者の承認)

- 起きうること (analysis/knowstore_20261208 の 8.1。Dom-1):
  - 再スタートで持ち越す対称性の表のうち、動的な orbitope (`ORBITOPES`) だけは子の前処理の後で確かめ直さない。
  - 子の前処理の支配の固定のうち、費用 0 の列の双対の固定・同じ費用の DOMCOL・同一の列 (同点の支配) は、目的値を変えずに代表を選ぶ。
    これが orbitope の行の一部の列にだけ当たると、代表の選び方が orbitope と食い違い、最適解の像を全部消しうる (理屈の上で。例は作れていない)。
  - 費用が 0 でない双対の固定と、費用が厳密に安い DOMCOL は、どの最適解も満たすので安全。
- 直し (src/mip/knowscope.rs の `domsym_filter`、mod.rs・presolve.rs の呼び出し):
  - 外側の再スタートの子の前処理で、費用 0 の列の双対の固定と DOMCOL (同一の列を含む。相手の列が分からないので全部を同点とみなす、安全側) のうち、
    動的な orbitope の列に当たるものを捨てる (README 3.8.3 の決まり)。支配の固定を捨てるのは常に安全。orbitope の列が無い問題では何もしない。
  - 新しい値は足していない。診断 `ENOMOTO_MIP_KNOWSCOPE=1` の `dom_restart` に捨てた本数を足した。試し `ENOMOTO_MIP_KNOWTEST=d` (支配の固定を全部同点とみなす)。
- 根拠:
  - 再スタートを早めた対称な fuzz (`fuzz_symrestart`、1T・4T 300 問) と mip_fuzz_symmetric 1T・4T で誤答 0。捨てた本数 0 (自然な問題では同点が当たらない)。
    試し `d` (1T 300 問) で 1001 本捨てて誤答 0。
  - P58 (60 秒、種 1、def / `DOMSYM=0`): 備えが当たったのは 3 問・5 回 (neos-911970 1T 58・4T 270、nu25-pr12 1T 4・4T 126、physiciansched6-2 4T 32)。どれも答えは同じ。
    状態の食い違いは備えの当たっていない問題だけ (60 秒の境目の揺れ)。両方最適の幾何平均比 def / off は 1T 1.000、4T 1.007 (中立)。
    mc11 4T の dsoff (前の形) で 1 回 `NotSolved` が出たが、3 回ずつの回し直しでは再現しない (備えの道ではない)。
- 確かめ:
  - cargo test 475 通過。
  - check_default 一致。
  - fuzzthreads の 15 本 × 1T・4T で誤答 0。

## 2026-12-08: HNF の合同式を、根の境界だけでなく伝播と分枝の丸めにも使う (`ENOMOTO_MIP_HNFPRE` の既定を `bounds` → `full` に、`=bounds` で前の既定、`=0`・`off` で切。親の依頼・利用者の判断)

- 変えたこと: src/mip/hnf.rs の `mode_env()` の既定を `full` にした。`full` は `hnf_register_final` で登録した合同式の表で、Domain の伝播と分枝の境界を丸める。コメントも直した (mod.rs・domain.rs・solver.rs)。
- 確かめ (analysis/hnffull_20261208):
  - cargo test 475 通過。check_default は 6 問とも一致 (bounds と同じ)。
  - fuzzthreads の 15 本 × 1T・4T、fuzz_hnf.py 4000 問、PRELCG=A の mip_fuzz_vs_highs 300 × 1T・4T で、すべて誤答 0。
- P58 (60 秒、種 1・2): 幾何平均比 full / bounds は 1T 0.992、4T 0.991 (中立)。解けた数は同じ、食い違い 0。
  - 合同式の出る flugpl (1T の節点 55 → 1) と neos-3083819-nubu (比 1T 0.88・4T 0.83) は同じ最適値。

## 2026-12-08: 重い段で求解の期限を見る・手間の数え漏れを埋める・前処理のかけ直しで成果 0 の段を飛ばす (`ENOMOTO_MIP_DLSTRICT` の既定 `epwfsz` → `epwfszjl`、`ENOMOTO_MIP_TICKFILL` の既定 `csd` (新、`0`・`off` で前の形)、`ENOMOTO_MIP_PREMARG` の既定 `rdgcvs` → `rdgcvsp`。親の依頼 (analysis/unify_20261208 の案 2・4)・利用者の承認)

- 起きていたこと (analysis/ticksdl_20261208):
  - 4T で上限を数秒越えていた。kasavu +8.4 秒 (FJ のスレッドの Local-MIP の研磨の LP が、期限の後に 1 回数秒の用意を繰り返す)、buildingenergy +4.3 秒 (LCG のスレッドの葉の LP)。
  - 手間で上限を数える段が、Local-MIP の連鎖の手・列の走査を数えず、上限より何倍も回っていた (app1-1 4T の FP stage 3 LS が上限 5.7 秒に 32.6 秒)。
  - FJ のスレッドの前処理のかけ直し (FJ_P3) が、主で成果 0 だったプロービング・支配の固定を回し直していた (eilA101-2 12.5 秒など)。
- 直し:
  - DLSTRICT の `j`・`l`: FJ のスレッドと LCG のスレッドを、求解の期限をスレッドの期限にして回す。`ContLp::polish` は期限を過ぎたら LP を作らない。
  - TICKFILL `c`・`s`・`d`: Local-MIP の連鎖の手、列の走査の非零、診断だけの分離器の手間を数える (既存の試作の数えをそろえたもの、新しい閾値なし)。`f` は check_default が変わるので既定に入れない。
  - PREMARG の `p`: 外側の最初の求解で尺度が恒等のとき、主の前処理の成果 0 の記録を FJ のスレッドに写す (飛ばす条件は `r`・`d` と同じ)。
- 根拠: 24 問 × 1T・4T の超過の最大は 1T 1.6 → 0.8 秒、4T 8.4 → 2.9 秒。FJ_P3 は eilA101-2 12.5 → 0.4 秒。
  P58 (60 秒、種 1): 4T は解けた数同じ・ずらし幾何平均 4.43 → 4.26・gap 良 8 / 悪 0。1T は揺れの範囲 (中立)。
- 確かめ: cargo test 475 通過。check_default 一致。fuzzthreads の 15 本 × 1T・4T で誤答 0。

## 2026-12-08: 4T で LCG の役で待つスレッドが、ノードを残したまま木の探索を終えるのを直す (`ENOMOTO_MIP_PARKWAIT`、新、既定は入。`0`・`off` で前の形。親の依頼・利用者の承認)

- 起きていたこと (analysis/notsolved_20261208):
  - 入れ替わりのスレッド (LCGTHREAD の `e`) は、役が LCG になると手元のノードを共有の待ち行列に出して待つ (`parked`)。
  - `pool_acquire` はそのとき、共有の待ち行列にノードが残っていても `busy == 0` だけで終わりの印を立てていた。
  - 主は木の終わりの守り「打ち切り値より下のノードが残った」で `not_solved` を返していた (答えの値は正しい)。
  - fuzz_objint 種 5194 の 4T で 2000 回に 6 回。
- 直し: `parked` のスレッドは、共有の待ち行列が空のときだけ終わりの印を立てる。主は役に就かないので、残ったノードは必ず取られる。新しい閾値なし、1T の道は同じ。
  診断 `ENOMOTO_MIP_END_DIAG` (既定は切) でこの形の回を 1 行出す。
- 根拠: 種 5194 の 4T 2000 回で not_solved 0。P58 (60 秒、種 1) は 1T 解けた数同じ (揺れの範囲)、4T 47 → 48 (30n20b8 が時間切れ → 最適)、中立。
- 確かめ: cargo test 475 通過。check_default 一致。fuzzthreads の 15 本 × 1T・4T で誤答 0。

## 2026-12-08: 根の後の GAP1 u (打ち切り値つきの LP プロービング) を、決め打ちの上限ではなく成果で止める (`ENOMOTO_MIP_STAGEEFF` の既定を `g` に (新)、`0`・`off` で前の形。`h` は試作のまま。親の依頼・利用者の承認)

- 起きていたこと (analysis/stuck240_20261207 の型 C、analysis/stageeff_20261207 の 1 節):
  - dano3_3 (1T・4T)・physiciansched6-2 4T・mzzv11 4T で、根の後の GAP1 u が上限 (時間上限の 1 割、600 秒で 60 秒) を使い切っていた。
  - 下界は上がらず、固定もわずかだった。dano3_3 は GAP1 u の後、木が 25 秒で終わっていた。
- 直し (src/mip/solver.rs の `stageeff`・`StageEff`・`lp_probe_cutoff`):
  - 残りの仕事 W = (相対ギャップ) × (まだ固定されていない整数列の割合) を置き、その段の成果を ln(W0/W) で数える。
  - 効率は、LCGBANK の `o` と同じく、腕ごとの「自分の成果 / 自分の秒」とした。木の腕は、まだ木がないので、段の前の求解 (solve の始めから段の始めまで) で代えた。
  - 段の成果が 0 の間は、段の前と同じ秒まで続ける (事前 1/2)。成果が出たら取り分 e_S/(e_S+e_T) を出し、段の秒がそれを越えたら止める。
  - 閾値は置かない。1T・4T とも同じ規則で働く。既存の GAP1 の時間の割合は、外側の上限として残す。
  - `h` (根の発見法を飛ばす・並列 sub-MIP の待ちを止める) は、Gm3w の型 A の結果を待って作り直すので、既定に入れない。
- 根拠 (analysis/stageeff_20261207 の 3・4・7 節):
  - 600 秒の 10 問 × 1T・4T × 種 1・2 で、`g` が働いた所:
    - dano3_3 は 4 回とも ×0.57〜0.70 (GAP1 u が 60 秒から約 4.4 秒に)。
    - mzzv11 4T 種 1 は ×0.43。
  - P58 (60 秒、1T・4T、種 1、既定 (`g`) と `0`) で、`g` が GAP1 u を止めた回は 0 (GAP1 u が回ったのは 5〜6 問で、どれも自分で終わった)。
    - 1T: 解けた数は 41 と 41、ずらし幾何平均比は 1.004。解けた 41 問のうち 39 問は、節点数まで同じ。
    - 4T: 解けた数は 48 と 47、比は 1.033。
    - 4T の悪い側 5 問 (mas76・noswot・30n20b8・dcmulti・physiciansched6-2) を種 1〜3 で回し直すと、良い側と悪い側の両方に出た (30n20b8 は解けた・時間切れが両方向に入れ替わる)。`g` が止めた回は 0 なので、4T の揺れとみる (中立)。
  - 種 1〜3 の def と gh の P58 (696 回) では、`g` が止めたのは 1 回だけ (neos-860300)。
- 確かめ:
  - cargo test 475 通過。
  - check_default 全部一致。答えの変わる問題はない。
  - fuzzthreads の 15 本 × 本当の 1T・4T で誤答 0・不一致 0。THREADS-SEEN は 1 と 4 (analysis/stageeff_20261207/default_g/)。

## 2026-12-08: 1 スレッドの再現性を戻す: 既定の LCGBANK の時計を手間で数える (`ENOMOTO_MIP_DET1T` の既定 `onil` → `onilk`、`=onil` で前の形。親の依頼・利用者の承認)

- 起きていたこと (analysis/det1t_20261208 の結果の節):
  - P58 を 1 スレッド・種 1・60 秒で 2 回ずつ解くと、58 問中 6 問 (neos5・misc07・10teams・noswot・30n20b8・timtab1) で道筋が分かれた。
  - 例: noswot は 14807 と 18035 ノード。misc07 は 1 回目が解け、2 回目は時間切れ。
  - `ENOMOTO_MIP_LCGBANK=0` では 6 問とも一致した。
  - 元は、既定の LCGBANK (`pieqo`) が壁時計を 3 か所で読んでいること。取り分の経過と前の改善からの間、LCG の 1 回の秒の上限、使った量の終わりの時刻。
- 直し (src/mip/solver.rs の `lcg_bank_tick`・`hybrid_lcg_run_tk`、src/ticks.rs の `lcg_count`・`lx_weights`、src/mip/domain.rs、src/mip/conflict_pool.rs):
  - LCGBANK の時計を、求解の始めからの手間の秒 (`(ticks::total() − ticks0) × 1e-9`) にした。
  - LCG の 1 回は手間の予算で止める。壁時計は予算の 10 倍を、区切り全体の安全網にする。
  - LCG の中のふだん数えない手間を、LCG の間だけ 7 種類の数で数える。
    - 衝突解析の索引・説明の項・節の足し・見張りの付け直し・節の中の走査・1 回の用意・LCG の間の PROP。
    - 重みは測った値。P58 と lcgproof の 19 問 (69 問) で、LCG の 1 回 2973 回の壁時計の秒に、非負の最小二乗で当てはめた。新しい決め打ちの値は置いていない。
    - 既存の部分の重みは変えていない。LCG の外では数は 0 のまま。
  - 4T では、LCG の専用スレッド (LCGTHREAD) が立つと LCGBANK は動かないので、変わるのは主に 1T。
- 根拠 (analysis/det1t_20261208 の 3 版目の節):
  - LCG の 1 回の「手間の秒 / 壁時計の秒」: 当てはめる前は中央値 0.128。重みを入れて解き直すと中央値 1.216、幾何平均 0.976。
    - 外れ: net12 5.6 (LCG の葉の LP の LU の数え)、bnatt500 0.57、mc11 0.12。
  - 決定性 (P58、1T、種 1、60 秒、2 回ずつ): 58 / 58 が一致。
  - 速さ (P58、種 1・2、60 秒、`onilk` / `onil`、(秒+1) の幾何平均の比):
    - 1T 0.993 [0.981, 1.006]、解けた数 82 / 82。
    - 4T 0.978 [0.941, 1.016]、解けた数 95 / 94。
    - 誤答 0。misc07 の 1T は 2 種とも解ける。
  - 1 版目・2 版目 (数えを足す前) は、LCG の手間を壁時計の 1/9〜1/4 にしか数えず、misc07 の 1T を失った。neos-960392 では、LCG の 1 回の用意が数えられないため、時間の上限まで繰り返した。
- 確かめ:
  - cargo test 477 通過。
  - check_default 全部一致。6 問は 1T の LCGBANK の道を通らないので、基準は書き直していない。
  - fuzzthreads の 15 本 × 本当の 1T・4T で誤答 0 (既定 `onilk`、analysis/det1t_20261208/fuzz_default_k.out)。

## 2026-12-08: LCG の衝突解析で線形の制約も学ぶ (`ENOMOTO_MIP_LINLEARN` の既定を `1cdrg` に、`0`・`off` で前の形。親の依頼・利用者の承認)

- 中身 (src/mip/linlearn.rs、lcg.rs。analysis/linlearn_20261207 の 1〜21 節):
  - LCG の探索役が、葉の LP の証明の行を学ぶ (`1`)。
  - 衝突を節と並べて線形の制約のまま解析し (`c`)、理由の行を RoundingSat の割り算で丸めて足す (`d`)。
  - 個数の形の行は、節と成果を比べて片方だけ溜めに入れる (`r`)。
  - 線形の解析の成果 ÷ 手間が節より低いときは、その比の分だけ解析に時間を回し、残りは飛ばす (`g`、閾値なし)。
- 根拠 (P58、種 1・2、60 秒、既定と既定 + `1cdrg`。analysis/linlearn_20261207 の 22 節):
  - 4T: 解けた回は 93 → 96 (片方だけ解けた回は L だけ 3、既定だけ 0)。(秒+1) の幾何平均の比は 0.962 [0.918, 1.004]。
    - 問題ごとに 5% 以上の差は、速い 17 問、遅い 10 問。
    - 大きな負けは blend2 (0.8 秒 → 1.1・2.9 秒) だけ。
    - 大きな勝ちは noswot・neos-911970・nu25-pr12・30n20b8 (既定は両方の種で時間切れ、L は 37・41 秒で解いた)。
  - 1T: 比 1.000 [0.991, 1.010]、解けた回は 80 / 80。既定の 1T では木の LCG がほとんど動かず、線形の学びは 116 回中 24 回しか動かない。
  - lcgproof の 19 問 (PRELCG A の上、300 秒) では、sgm10 が 1T 73.09 → 67.48、4T 53.86 → 47.20 (20 節)。
  - 注意: P58 の計測の版には、後で既定になった `ENOMOTO_MIP_DET1T=onilk` (主に 1T の LCGBANK の時計) が入っていない。
- 既定の実行の標準エラーを汚さないよう、数えの行 (`LINLEARN:`・`LINLEARN2:`) は、環境変数を明示したときか `ENOMOTO_MIP_LINLEARN_CHECK` のときだけ出す。
- 確かめ:
  - cargo test 477 通過。check_default 全部一致。
  - 既定のままの本当の 1T・4T の fuzz (analysis/linlearn_20261207/fuzz_default.sh → fuzzdef_t1.out・fuzzdef_t4.out):
    - 10 本とも誤答 0。THREADS-SEEN はそれぞれ 1 と 4。
    - 4T の既知の解での確かめ (fuzz_check、1000 問): LINLEARN_CHECK は学んだ行 2526 本を調べて誤り 0。デバッグ解を切った行は 0。学んだ行は 4374、締めは 1032684。
    - 1T の fuzz_check では、前処理なしの小さい問題で木の LCG が動かず、線形の学びは 0 回 (既定の 1T で動く回が少ないのと同じ)。

## 2026-12-09: 既定の DET1T の `k` の LCG の手間の重みを、LCG の葉の LP の LU と行の締めを含めて当てはめ直す (ticks.rs の `lx_weights`、既定の値の変更。親の依頼・利用者の承認の続き)

- 起きていたこと (analysis/det1t_20261208 の 4 版目の節): 12-08 に既定にした `k` の重みでは、LCG の 1 回の「手間の秒 / 壁時計の秒」が問題によって外れていた。
  - net12 は 5.6 倍に多く数えていた。LCG の葉の LP の LU・LUM を、木で当てはめた重みで数えていたため。
  - mc11 は 0.12 と少なく数えていた。行を締める処理 (`Domain::tighten_le_row`) を数えていなかったため。
- 直し (src/ticks.rs の `LX_N`・`LX_NAMES`・`lx_weights`、src/mip/domain.rs の `tighten_le_row`、src/mip/solver.rs の `hybrid_lcg_run_tk`・`lcg_bank_tick`):
  - LCG 用の数を 12 種類にした。行を締めるときに読む項と、LCG の間の LP・LPIT・LU・LUM の生の数を足した。
  - LP の部分の重みは既存の重みとの差で、負なら LCG の間だけ減らす。PROP は減らさない。
  - 重みは、P58 と lcgproof の 19 問を 1 スレッド・60 秒で解いた LCG の 1 回 3696 回 (29 問) の壁時計の秒に、非負の最小二乗で当てはめた。新しい決め打ちの値は置いていない。
  - LCG の外では数は 0 のまま。
- 根拠:
  - 「手間の秒 / 壁時計の秒」の範囲が 0.12〜5.6 から 0.23〜1.52 に縮んだ (中央値 1.23、幾何平均 0.92)。net12 は 5.6 → 1.04、mc11 は 0.12 → 0.68。
  - 決定性 (P58、1T、種 1、2 回ずつ): 58 / 58 が一致。
  - 速さ (P58、種 1・2、60 秒、新しい既定 / `ENOMOTO_MIP_DET1T=onil`、(秒+1) の幾何平均の比):
    - 1T 0.997 [0.979, 1.014]、解けた数 83 / 82。
    - 4T 1.016 [0.981, 1.053]、解けた数 94 / 95。
    - 誤答 0。misc07 の 1T は 2 種とも解ける。
- 確かめ:
  - cargo test 477 通過。
  - check_default 全部一致。
  - fuzzthreads の 15 本 × 本当の 1T・4T で誤答 0 (analysis/det1t_20261208/fuzz_default_w12.out)。

## 2026-12-09: LCG の探索役の衝突の解析を、整数列の UIP まで遡る形にする (`ENOMOTO_MIP_LCGCONT` の既定を 4 に。親の依頼・利用者の承認)

- 起きていたこと (analysis/lcgdup_20261208 の 2 節): LCG の探索役が同じ節を何百万回も学び直していた (19 問 × 2 種で 820 万回)。
  - 学んだ節の主張の文字が連続列の文字だと、その否定を緩める (FEASTOL の分だけずらす) ので定義域が締まらない。
  - 節は溜めにあっても伝播で効かず、同じ衝突を繰り返す。
- 直し (src/mip/domain.rs の `analyze_multi_bumps`・`Domain::int_uip`、src/mip/lcg.rs の `lcgcont_mode`):
  - 最初の段 (今の段の 1-UIP) で、UIP が連続列の変更なら止めずに理由で置き換え続ける。
  - 今の段の変更が整数列の変更 1 つになる所 (遅くともその段の決定) で止める。整数列の否定には緩めがないので、学んだ節は後戻りの先で必ず効く。
  - それでも主張が定義域を締めないとき (連続列の決定がある・遡れない理由があるとき) は、決定を全部打ち消す節で代える (形 1)。
  - LCG の探索役の写しだけで立てる (木の衝突の解析は変えない)。`ENOMOTO_MIP_LCGCONT=0` (または `off`) で前の既定に戻る。
- 根拠 (19 問 × 種 1〜3 × 4T × 300 秒と P58 × 種 1〜3 × 60 秒、ビルド 38c01cfe1。analysis/lcgdup_20261208 の 10 節):
  - 本計測: 形 4 / 前の既定 0.881 [0.748, 1.039]、証明の秒 0.862 [0.646, 1.150]。解けた数 44 / 43。
    - 速さの主は net12 (前の既定は 249 秒・時間切れ 2 回 → 10〜11 秒)。
  - 見張り P58: 1.003 [0.974, 1.032]、解けた数 142 / 142。
  - 連続列を含む学び直し: 1,046 万回 → 3,464 回。
  - 遅れの訳 (11 節): ns1208400 は LCG が根を閉じるのが間に合うかの境目で、節の長さの差が増幅されたもの。noswot は揺れの中。どちらも誤りではない。
- 確かめ:
  - cargo test 483 通過。
  - check_default 全部一致 (6 問では道筋が変わらない。`ENOMOTO_MIP_LCGCONT=0` でも一致)。
  - 既定のままの本当の 1T・4T の fuzz (analysis/lcgdup_20261208/fuzz_def4.sh → fuzz_def4.out): 15 本とも誤答 0。
    THREADS-SEEN はそれぞれ 1 と 4。
  - 形 4 を指定した fuzz (fuzz_c4.out) も 1T・4T で誤答 0。

## 2026-12-09: LCG の探索役の学んだ節を、浅い段の文字の再帰の自己包摂で縮める (`ENOMOTO_MIP_LCGCONT` の既定を 5 に。親の依頼・利用者の承認)

- 入れたもの (src/mip/domain.rs の `rec_minimize`・`Domain::rec_min`、src/mip/lcg.rs の `lcgcont_mode`。analysis/lcgdup_20261208 の 12〜14 節):
  - 形 4 (整数列の UIP まで遡る解析) に加えて、最初の段 (1-UIP) の節の浅い段の文字を、理由で置き換えて落とせるか再帰で調べて縮める。
  - 長さの上限は縮約の前の長さで比べる。落とせなかった変更は覚えて、調べ直さない。
  - `ENOMOTO_MIP_LCGCONT=4` で形 4 (前の既定)、`=0` (または `off`) でその前の形に戻る。
- 根拠 (どれも c5 / 形 4):
  - 19 問 × 種 1〜3 × 4T × 300 秒: 0.965 [0.898, 1.036]、解けた数 45 / 45。bnatt500 は 0.27〜0.36 倍 (節の長さ 166〜173 → 49〜51)。
  - P58 × 種 1〜3 × 4T × 60 秒: 0.988 [0.959, 1.019]、解けた数 144 / 143。
  - P58 × 種 1 × 1T × 60 秒: 0.992 [0.975, 1.009]、解けた数 39 / 40 (misc07 が 60 秒の際で解けない)。
  - 遅いのは wachplan (4T で平均 1.2 倍)。揺れが大きく、時間切れの回は木の中の再スタートが起きた回 (腕によらない)。
  - 配分の物差しを衝突だけで数える案 (LCGTHREAD の文字 `k`) は bnatt500 で負けたので止めた (13.3 節)。
- 確かめ (c403a10ce):
  - cargo test 489 通過。
  - check_default 全部一致 (`ENOMOTO_MIP_LCGCONT=4` でも一致)。
  - 既定のままの本当の 1T・4T の fuzz (analysis/lcgdup_20261208/fuzz_def5.sh → fuzz_def5.out): 15 本とも誤答 0。THREADS-SEEN はそれぞれ 1 と 4。

## 2026-12-09: LINLEARN の門と溜めの判定の時間を手間で数える (`ENOMOTO_MIP_DET1T` の `w`) を既定に入れたが、LINLEARN を止めてしまったので、直しが入るまでの一時的な戻し (`ENOMOTO_MIP_DET1T` の既定 `onilkw` → `onilk`、`=onilkw` で `w` が入る。親の依頼・利用者の承認)

- 起きていたこと (analysis/det1t_20261208 の 5 版目の節): `ENOMOTO_MIP_LINLEARN` の既定 `1cdrg` が入った後、P58 の 1T・同じ種で graph20-20-1rand の道筋が回ごとに分かれた (3 組とも 697・976・1213 ノードなど)。
  - LINLEARN の段 5 の門 (`LinPool::gate`) と溜めの判定 (`LinPool::offer`) が、壁時計のマイクロ秒 (`us[0..3]`) で決めているため。
- 入れたもの (cd9875af5、src/ticks.rs の `work_clock`、src/mip/linlearn.rs の `LinClock`、src/mip/lcg.rs):
  - `us[0..3]` を手間の時計で数える `DET1T` の `w` を、既定 `onilkw` で入れた。
  - P58 の 1T の決定性は 58 / 58 になった。
- 外した理由 (H7if の知らせ):
  - 手間の時計では、節の解析 (`analyze_multi_bumps`) を数える重み (LCG の当てはめで 0 だった anal・expl) がほぼ 0 だった。
  - そのため、門の節の側の時間がほぼ 0 になり、線形の解析がほぼ止まった (misc07 4T で 1514 → 1 回、mas76 4T で 3323 → 16 回)。
  - P58 の 4T でも、既定と `ENOMOTO_MIP_LINLEARN=0` の比が 0.996 [0.964, 1.029] で、LINLEARN が止まった形と合っていた。
- 今の既定 (直しが入るまでの一時的な戻し、利用者の承認): `ENOMOTO_MIP_DET1T` の既定を `onilk` に戻した。`=onilkw` で `w` が入る。
  - LINLEARN は動くが、1 スレッドの決定性は LINLEARN の分だけ崩れる (graph20-20-1rand)。
  - 門の直し (節の側も同じ物差しで、決定的な数で比べる) は、段 5 の担当 (H7if) が入れる。
  - 直しが入ったら、`w` を既定に戻すかを、決定性・速さの結果を見て改めて決める。
- 確かめ: cargo test 483 通過。check_default 全部一致。

## 2026-12-09: 暫定解の受け取りの oneopt が、確かめに落ちた解を暫定解に残していたのを直す (既定の 4T の誤答。親の依頼)

- 起きていたこと (analysis/oneopt72_20261209、再現は FVbj の analysis/finclean_20261209): fuzz_bigbound の rc 型の種 72 を既定の 4T で解くと、
  HiGHS の 390 に対して optimal 355 を返すことがあった (1164 回中 2 回)。返す解は行 1・6 を 3・6 破る。
- 原因: `Solver::try_incumbent` の oneopt は x をその場で動かし、後の確かめ (今の問題で実行可能か) に落ちても動かした x を暫定解にしていた。
  FJ のスレッドの Local-MIP が渡した解 (上限 9.2e17 の列が 9.2e17、実行可能) で、oneopt が x9 を 0 まで下げる幅を、
  行の余裕 9.2e17 − 3 が浮動小数で 9.2e17 に丸まるので許し、行を破る解 (目的値 355) を作った。前処理なしの解き直しでも同じ道で返った。
- 直し (src/mip/solver.rs): oneopt を写しの上で回し、実行可能で目的値が良くなったときだけ取り替える (twoopt と同じ形)。新しい閾値はない。
- 確かめ:
  - 種 72 の 4T 1000 回で誤答 0 (前は 57 回中 2 回)。
  - fuzz_bigbound の本当の 4T 10000 問で誤答 0。
  - fuzzthreads の 15 本 × 1T・4T で誤答 0。
  - check_default 一致。
  - cargo test 483 通過。

## 2026-12-09: 安全網: 返す解を一番外の求解の終わりで元の問題で確かめ直す (`ENOMOTO_MIP_FINALCHECK` を既定で入れる (新)、`0`・`off` で前の形。親の依頼・利用者の承認)

- ねらい (analysis/finalcheck_20261209): 既定の 4T の誤答 (oneopt72) では、受け取りの誤りの解が、前処理なしの解き直しの道を通って元の問題で確かめられずに返った。
  洗い出すと、前処理なしの解き直しの道と、前処理で何も縮まなかった道は、返す前に元の問題で確かめていなかった。
- 変えたこと (src/mip/mod.rs の `final_check`): 一番外の求解の終わりで、返す解を元の問題で確かめる (許容は後処理の後の確かめと同じ `p.is_feasible(x, 1e-6)`。新しい閾値はない)。
  落ちたら解を返さず、最適なら解けず (`NotSolved`) にする (下界はそのまま)。全部の返り道がここを通る。
- 確かめ:
  - 単体の確かめ 1 本を足した。
  - fuzzthreads の 16 本 × 1T・4T (fuzz_bigbound を含む) で誤答 0、安全網が働いた回 0。
  - check_default 一致 (答えは変わらない)。
  - cargo test 485 通過。

## 2026-12-09: `ENOMOTO_MIP_LMBOOST` のコメントを実際の既定に合わせた (振る舞いは変えない。親の依頼)

- `lmboost_on` は `env_def!("ENOMOTO_MIP_LMBOOST", "1")` で、2026-11-17 の 87c698345 から既定で使われている (`0`・`off` で使わない)。
  コメント 2 か所 (src/mip/solver.rs の `lmboost_on` と `lmip_boost`) が「既定では使わない」のままだったので、「既定で使う」に直した。
- 見つけたのは analysis/lsunify_20261209 の調べ (FJ・Local-MIP の呼ばれ方の一覧)。コードの振る舞いは変えていない。

## 2026-12-09: 正しさの直し: c-MIR の f0 の幅を元の行の単位 δ(1−f0) でも見る (`ENOMOTO_MIP_CMIRABS` を既定で入れる (新)、`0` で前の形。親の依頼)

- 起きていたこと (analysis/cmirabs_20261209、見つけたのは H7if の analysis/prelcgn_20261209 の 8 節):
  - beavma の 4T・PRELCG=AN で、optimal 383327.4 を返すことがあった (最適値は 383285、ログつきで 100 回中 20 回)。
  - 前処理の丸めで 1.5e-13 ずれた行 `-x136 - 314.9999999969996 x330 <= -314.99999999699975` を、c-MIR が x136 の変数上限で置き換えた。
    そのため x330 の係数と右辺が 3.2e-7 ほどに桁落ちし、δ ≈ 1e-7 で f0 が 1 に近いカットができた。
  - 既定の `CMIRGEN=u` は `1 − f0 ≥ 1e-6` だけを見ていたので、このカットが通り、`x330 <= 0` が最適解を切った。
  - 道筋は N によらず、既定でも同じ形の行と LP の点がそろえば起こりうる。
- 直し (src/mip/cuts.rs の `f0_ok`):
  - f0 の幅に加えて、丸めで捨てる右辺の端 `δ (1 − f0)` (元の行の単位) が `FEASTOL` (1e-6) 以上であることを求める。
  - 許容誤差の内で行を破る点を切らないための条件で、新しい閾値は置いていない。δ ≥ 1 なら前と同じ。
- 確かめ:
  - beavma AN・種 2・4T で、直しを入れると誤答 0 / 300 (切ると 20 / 100)。
  - fuzz 19 本 (bigbound・EQLIT・PRELCG=AN を含む) × 本当の 1T・4T で、bad 0。
  - check_default 一致 (答えは変わらない)。
  - P58 の 1T・種 1 の on/off は 1.001 (解けた数 42 / 42)。
  - cargo test 通過。

## 2026-12-09: LINLEARN の門の手間の時計 (`ENOMOTO_MIP_DET1T` の `w`) を 1 スレッドのときだけ効かせる (`ENOMOTO_MIP_DET1T` の既定 `onilk` → `onilkW`、`=onilk` で前の形、`=onilkw` で全スレッド数。方針の例外・利用者の承認)

- 経緯 (analysis/det1t_20261208 の 7 版目とその追い調べ):
  - `w` (LINLEARN の門と溜めの判定の時間を、区間ごとの重さを掛けた決定的な手間で数える) は、1T の決定性を 58 / 58 にする。
  - 4T では今の既定より約 3% 遅かった (P58、1.033 [1.001, 1.066])。
  - 原因は、`w` が 4T で線形の解析を絞りすぎること。損の大きい nu25-pr12・timtab1・h80x6320d で、線形の解析の回数は 1/2〜1/4 になり、溜めに入る行はほぼ 0 になった。
  - その主因は、区間の重さ (問題をまたいだ当てはめ) が問題ごとに「線形の解析は重く、節の解析は軽く」ずれること。重さのずれが 1.5 倍以上の 13 問題が、損の 60% を占めた。
  - 門に探索の項を足す試作 (`ENOMOTO_MIP_LINLEARN` の `u`) では、損は消えなかった。
- 決めたこと (利用者の判断):
  - 1 スレッドの決定性のための仕組みを、決定性が要る 1 スレッドだけに使う。これは方針の例外。
  - 4 スレッドはもともと決定的でなく、壁時計の門のほうが LINLEARN の得を保つ。
- 変えたこと: `ENOMOTO_MIP_DET1T` に `W` を足して既定に入れた。
  - `W` は、求解のスレッド数 (`mip_threads()`) が 1 のときだけ `w` と同じにする (src/mip/solver.rs の `det1t_lin_work`、src/mip/linlearn.rs の `LinClock::start`)。
  - `w` は今までどおり、全スレッド数で効く。
- 確かめ:
  - P58 の 1T の決定性: 58 / 58 (`p58_W1.jsonl`)。
  - P58 の 1T で `=onilkw` と同じ道筋: 時間内に解けた 42 問は、状態・ノード数・目的値がすべて一致。残る 16 問は 60 秒の時間切れで、止まった時点の進み具合だけが違う (`p58_w1.jsonl`)。
  - 4T で今の既定と同じ壁時計の門: nu25-pr12 の 4T で、門の時間 (`us`) が LINCLOCK_DIAG の壁時計とほぼ同じ (線形の解析 272301 対 273364 µs)。`=onilkw` では、手間の数になって壁時計と違う。
  - check_default: 全部一致 (既定・`=onilk` とも)。
  - cargo test: 498 通過。
  - 本当の 1T・4T の fuzz 16 本: 誤答 0 (analysis/treef_20261209 の fuzz_t1.out・fuzz_t4.out。TREEEFF の試作 f を入れて回したもので、`W` の版)。

## 2026-12-09: 木の中の再スタートのガード `R` の費用を、木の全体のやり直しで見る (`ENOMOTO_MIP_TREEEFF` の既定 `rpshg` → `rpshgf`、`=rpshg` で前の形。親の依頼・利用者の承認)

- 起きていたこと (analysis/wachrst_20261209、J4XT の気づき):
  - wachplan の 4T・300 秒は、既定で 3 割前後が時間切れになっていた。時間切れの回は、どれも木の中で再スタートが通った回だった。
  - 判定 (`tree_restart_due`) は、直近の区間の刈った重み q の伸びから木を見積もる。wachplan では木の全体を 4〜8 倍大きく見積もり、「木が大きい」と数えていた。
  - ガード `R` は、木の残りの見込みと根のやり直しの費用だけを比べていた。根の軽い wachplan ではほぼ必ず通る。
  - 再スタートすると、3 分の 1 を刈った木を捨て、ほとんど縮まない問題 (固定 5.7%) を根から解き直していた。
- 変えたこと (src/mip/solver.rs の `tree_restart_guard_ok`):
  - `f` では、ガード `R` の再スタートの費用を、根のやり直し + r × 木の全体の秒の見込み (木の秒 / q) にする。r は判定と同じ、まだ自由な整数列の割合の 2 乗。
  - 比べる木の残りも、全体の平均の進み (木の秒 × (1 − q) / q) で見る。
  - 根の分を除けば、q ≥ 1 − r なら再スタートしない。新しい閾値は置いていない。
- 注意:
  - f は、固定による木の縮み (r) だけを費用に入れる。カットで木が縮む分は、既存の例外 (効いているカットが問題の行の `ENOMOTO_T_MIP_TREEEFF_CRATIO` 倍以上なら `R` を当てない) に任せている。
  - そのため f でも、固定がなくてもカットを持ち込む再スタートは通す (rococoC10-001000)。
  - カットも固定も少ない再スタートで実は効く回を止めうる。P58 と再スタートの起きる 6 問題では見つからなかった。
- 確かめ (analysis/treef_20261209):
  - P58 60 秒、f / 前の既定、答えの食い違いなし: 1T (種 1・2) 0.997 [0.983, 1.008]、4T (種 1〜3) 0.989 [0.964, 1.014]。中立。
  - wachplan 4T 300 秒: 前の既定は再スタートが通った回がすべて時間切れ。f は 9 回とも 158〜216 秒で解けた。
  - csched008 4T 種 1: 時間切れ → 293 秒。rococoC10-001000 4T: 182・169 秒 → 137・130 秒。
  - neos-911970・mc11・eil33-2 は同じ程度。eil33-2 の 1T は 47 → 39 秒、42 → 33 秒。
  - 既定を変えた版で:
    - check_default: 全部一致 (答えは変わらない)。
    - 本当の 1T・4T の fuzz 16 本 (fuzz_symrestart を含む): 誤答 0 (`fuzz_def_t1.out`・`fuzz_def_t4.out`)。
    - cargo test: 501 通過。

## 2026-12-10: 群の構造から完全オービトープを見つける (`ENOMOTO_MIP_ORBGRP` を既定 `m` で入れる (新)、`0`・`off` で前の形、`1` で部分の行列なし。親の依頼・利用者の承認)

- ねらい (analysis/orbgrp_20261209):
  - `find_orbitopes` は、各生成元が 0-1 の 2-巡回だけで行ごとにちょうど 2 列を入れ替える形しか受け付けない。
  - 生成元の取り方が違うだけでオービトープを取りこぼす (SYMKEEP=cx の noswot で 1 → 0)。
- 変えたこと (src/mip/symmetry.rs の `find_orbitopes_grp`、src/mip/mod.rs):
  - `find_orbitopes` が使わなかった成分を対象にする。列の軌道を行にとり、行どうしの等変な対応を作る。
  - 列の上の群を Schreier–Sims で求め、対称群 S_s なら完全オービトープにする。
  - 隣の互換は、実際の置換に直してから全行で列の入れ替えとして働くか確かめる。
  - `m`: 軌道の大きさがそろわない成分では、一番多い大きさ (3 以上) の軌道で部分の行列を作る。
    - 入れ替えが行の外の整数列を動かすときは、列に恒等に働く元を掛けて消す。消せなければ使わない (rout の注意と同じ)。
  - 2 列 (対合 1 本) は、0.1.7 から既定で止めている形なので拾わない。
  - 手間の上限: Schreier–Sims の手間 `ENOMOTO_T_MIP_ORBGRP_WORK` (5e7)、列数 `ENOMOTO_T_MIP_ORBGRP_MAXS` (256)、記憶 `ENOMOTO_T_MIP_ORBGRP_MEM` (s·s·n ≤ 1e7)。
- 確かめ (analysis/symdef_20261209、64 問 = P58 ∪ 対称 32 問、1T・4T、種 1〜3、60 秒):
  - m / 前の既定: 1T 0.999 [0.987, 1.011]、4T 1.018 [0.980, 1.067]。中立。解けた数も同じか多い (1T 134/134、4T 159/157)。
  - 群は 64 問とも前の既定と同じ。
  - noswot は、SYMKEEP=cx と組むと 19×4 のオービトープが戻り、cx だけのときの後退が消える。
  - 誤答 0 (腕どうしの最適値・時間切れの区間)。
  - ORBGRP=m の fuzz (fuzzthreads の一式 1T・4T、symrestart 300 問): 誤答 0。
  - 既定を変えた版で:
    - check_default: 一致 (答えは変わらない)。
    - 本当の 1T・4T の fuzz 一式と symrestart: 誤答 0 (analysis/symdef_20261209/fuzz_newdef_t{1,4}.out・fuzz_symrestart_newdef.out)。
    - cargo test: 501 通過。

## 2026-12-10: 0 番のスレッドの成果の勘定で、共有の待ち行列の開いた重みを足し引きで持つ (`ENOMOTO_MIP_LCGTHREAD` の既定 `efizo` → `efizow`、`=efizo` で前の形。親の依頼・利用者の承認)

- ねらい (analysis/lcgharm_20261210):
  - 4T で LCG を切ると速くなる問題の調べ (LCGHARM) で、0 番のスレッドがノードごとに `lcg_open_weight` を出していることが分かった。
  - そのたびに共有の待ち行列の錠を取り、中のノードを全部なめて Σ 0.5^深さ を出していた。
  - neos5 の 4T では、1 回 32〜122 μs で、壁時計の 5〜13% になった。錠を握る間は、ほかのスレッドも待つ。
- 変えたこと (src/mip/solver.rs の `PoolNodes`・`lcg_open_weight`、src/mip/lcgthread.rs):
  - 共有の待ち行列に、深さ (2000 で頭打ち) ごとのノードの数を持たせる。
  - 入れ出しのたびに、深さの小さい順に「数 × 0.5^深さ」を足して開いた重みを出し直し、原子的な値に書く。0 番のスレッドは錠を取らずにそれを読む。
  - 各項は誤差なく表せるので、ずれは足し算の丸めだけで、入れ出しを重ねても溜まらない。解き方は変えない。
- 確かめ:
  - 錠を取ってなめた値と、4T の比べの 980 回で 26.5 万回突き合わせ、相対の差の最大は 8.6e-15。
  - neos5・neos-911970 の 4T (種 1〜8、60 秒): `w` なしは `w` ありの 1.205 倍の時間 ((秒 + 1) の幾何平均)。
    neos-911970 では、`w` なしの 20.3 秒が `w` ありで 15.1 秒になった。
- 既定を変えた版で:
  - check_default: 全部一致 (1T では共有の待ち行列がないので働かない)。
  - 本当の 1T・4T の fuzz 18 本 (fuzz_knowread_cq の 15 本 + eqlit・domcol・symrestart): 誤答 0
    (analysis/lcgharm_20261210/fuzz_efw_t1.out・fuzz_efw_t4.out)。
  - cargo test: 通過。
- 既定化の後の確かめ (analysis/lcgharm_20261210 の 5 節、4T、種 1〜3、def = `efizo` と w = 既定を同じ台で並べた):
  - P58 (60 秒): 解けた数 144 / 144、(秒+1) の w/def 1.008、ノードの速さ 1.128 倍。
  - lcgproof 19 問 (120 秒): 解けた数 36 / 36、0.986、ノードの速さ 1.047 倍。
  - 0 番のスレッドの勘定の割合: 平均 2.4〜4.4% → 0.4〜0.6%。時間切れの問題 (gen-ip002・gen-ip054・mas74・assign1-5-8) では、
    def で壁時計の 30〜50% だったのが 2〜5 秒になり、同じ時間で回るノードが 1.1〜1.4 倍になった。
  - 解ける問題の秒の差は 4T の揺れの中 (30n20b8 2.13・mc11 1.43 の外れは、勘定の割合が 1% 未満の問題)。差は手間の分で説明できる。
  - 最適値の食い違い 0。
- 一緒に作った `p` (締めの窓は使われた割合で付ける)・`c` (試し直しの間はノードを持ったまま待つ) は、4T で得が見えないので既定にしない
  (analysis/lcgharm_20261210 の 4 節)。

## 2026-12-10: 衝突の点数の 1 回の上げ幅を説明の長さで割る (`ENOMOTO_MIP_CONFBUMP` を既定 `b` で入れる (新)、`0`・`off` で前の形。親の依頼・利用者の承認)

- ねらい (analysis/cwrefit_20261210): 衝突の重みのシグモイド (RAMP、σ((r̄−0.69)/0.1)) を今の既定 (LCG あり) で見直す前に、衝突の点数の付け方を決める。
  - 今の HiGHS 式の付け方は、解析 1 回ごとに説明に出た列すべてへ今の重みを 1 つずつ足す。説明の長さ (中央 40、90% 点 580) の分だけ点数が膨らみ、
    長さの上限を超えて衝突にならなかった説明の分が点数の 2 割を超える問題もある (10teams 0.7〜0.8、neos-911970 0.63、eil33-2 0.3〜0.6)。
- 変えたこと: `b` = 1 回の解析で上げる量を列ごとに今の重み / 説明の長さにする (和を長さによらず今の重み 1 つ分に)。新しい閾値は置かない
  (src/mip/solver.rs の `confbump_has`・`add_conflicts_multi_body`、src/mip/pseudocost.rs の `bump_conflict_scaled`)。
- 根拠 (P58 ∪ lcgproof の 69 問、1T・4T、種 1〜3、lcgproof 300 秒・ほか 60 秒):
  - 段 0: b / 前の既定 0.989 [0.971, 1.007] (log の区間 [−0.030, +0.007])、解けた 300 対 299、答えの食い違い 0。
    a (衝突なしは上げない) 0.995、c (CONFSCORE_LITS=o) 0.996 も区間は 0 をまたぐ。
  - 段 2: b / boff (b の付け方で RAMP を切った形) 0.979、害 0 問・得 2 問。
  - 段 1: r (作った衝突 / ノード、ノード 500) は中央 0.80 (b では 0.83)、11-19 の版より 1.36 倍。
  - 今の既定では RAMP を入れても切っても差が見えず (def / off 0.999、害 0・得 1)、害・得が r で分かれないので、5.1 の規則では中心・幅を出し直せない。
    RAMP の中心・幅 (0.69・0.1) はそのまま置く (利用者の判断)。
- 確かめ (既定を変えた版):
  - check_default: `=0` で前の基準と全部一致。既定では mik-250-20-75-4 (3615 → 3829)・markshare_4_0 (208456 → 365903) のノード数が変わる (目的値は同じ、2 回解いて同じ)。
    `ref_default.json` を書き直した。
  - 本当の 1T・4T の fuzz 一式 22 本・fuzz_domcol 500 問・symrestart 300 問: 誤答 0。cargo test 506 通過。
  - P58 の 1T の決定性: 58 / 58。
## 2026-12-10: 根の周りを既定にする (`ENOMOTO_MIP_PRELCG=APQJUK`・`ENOMOTO_MIP_ROOTLCG=lo`、どれも `=0` で前の形。`ENOMOTO_MIP_ROOTRESTART2=me`・`ENOMOTO_MIP_ROOTLPP=twx` は保留。親の依頼・利用者の承認)

- ねらい (analysis/prelcgeff_20261209、H7if の ROOTLPP の計測):
  - 前処理と並べる LCG (PRELCG)、根の LP の中の LCG (ROOTLCG)、根の再スタートの判定 (ROOTRESTART2)、根の後の LP プロービング (ROOTLPP) を、
    H7if の計測の腕 NRtwx と同じ組で、1 つのコミットでまとめて既定にする依頼だった (別々に入れるとぶつかるため)。
  - ROOTLPP の `twx` は、H7if の 1T の途中結果で chromaticindex1024-7 が 3.7・4.2 秒から種 1・2 とも 60 秒の時間切れになったので、
    切り分けが済むまで既定にしない (HEAD5 の判断)。
  - ROOTRESTART2 の `me` は、判定が壁時計の秒 (前処理・根の LP・カットのループの秒、期限までの残り) なので 1 スレッドでも走りごとに
    再スタートの判定が変わり、P58 1T の決定性の確かめで p200x1188c (943 / 763 ノード)・swath1 (1346 / 1275 ノード) がずれた (目的値は同じ)。
    RR2 を外した形ではずれない。判定を手間 (ticks) に直すまで保留 (利用者の判断 (A))。PRELCG と ROOTLCG の 2 つを先に既定にした。
- 4 つの部品の根拠 (版 3e46392a6、種 1〜2、比は前の既定に対するずらし 10 秒の時間の比):
  - ROOTLCG `lo`: 4 条件 (P58・lcgproof × 1T・4T) すべてで 1 以下。P58 1T 0.990・4T 0.987〜0.995、lcgproof 1T 0.753・4T 0.983〜0.990。
    `o` は根の LP の中の LCG の秒を LP の秒までに抑える直し (`l` だけでは mzzv42z 1T で LCG が 59 秒回った)。
  - PRELCG `APQJUK`: 回の長さを 成果 ÷ 手間 で止める `U` は必須 (U なしの APQJ は P58 4T で 1.047 [1.005, 1.092])。
    `UKRome` の組で 1T は P58 0.974 (解けた 79 → 84)・lcgproof 0.675 (19 → 23)、4T は P58 0.992・lcgproof 1.005 で中立。
    `K` は lpprobe の後の回を根の LP の後 (4T は LCGTHREAD、1T は ROOTLCG) へ回す形。
  - ROOTRESTART2 `me` (保留、参考): 根の再スタートを 成果 ÷ 手間 で判定する。4T の損を消す (P58 4T で APQJUK 1.025 → APQJUKme 0.980〜0.997)。
  - ROOTLPP `twx` (見送り、参考): H7if の計測で、新しい形の上で 0.999、前処理の秒 −13%、cod105 18 倍。`x` は前処理の LP による固定を飛ばし、根の後の
    LP プロービング (4T は空いたコアの手伝い `t`) に任せる。`w` は手伝いの子の LP の双対を LCG の専用のスレッドへ渡す。
- 変えたこと: src/mip/prelcg.rs の `on`・`has`・`value`、src/mip/prechain.rs (A の `ebLib`)、src/mip/hybrid.rs の `rootlcg` で、
  未設定のときの値を既定の値にした。`0`・`off` (と空) で前の既定の形に戻る。
- 決定性のための直し 2 つ (既定化の確かめで見つけた):
  - PRECHAIN `L` の 1 スレッドの FJ・Local-MIP (最初の前処理の LCG の回の前、src/mip/prechain.rs の `pre1t_fj`) の窓を、壁時計の秒から
    手間の秒 ([`crate::ticks::set_vclock`]) に変えた。壁時計だと窓の境目で解が見つかるかどうかが走りごとに変わり、swath1 1T が 2350 / 9771 ノードにずれた。
  - PRELCG `P` で、片側が無限のまま残る列の締めをプロービングの成果に数えない (境界は入れる)。`ROOTLPP` の `x` (前処理の LP による固定なし) と
    組むと、fuzz_slack の種 5363・5450 で実行不能な問題の下限が這い上がり、締め付けによる前処理のかけ直しが終わらずスタックがあふれていた。
    普通のプロービングは片側が無限の締めも数えるので、かけ直しを起こす条件が P と普通で少し違う (EwwjY の指摘)。
- 既定を変えた版で:
  - check_default: exp-1-500-5-5 (0 → 5)・qnet1 (10 → 5)・mik-250-20-75-4 (3829 → 6931) のノード数が変わった (目的値は同じ。2 回解いて同じ) ので
    基準を取り直した。手順: 2 つを `=0` で渡して前の基準と全部一致を確かめ、新しい既定で 2 回解いて同じことを確かめてから `--save`。
  - cargo test: 506 通過。
  - fuzz (本当の 1T・4T、fuzzthreads の一式 15 本・大 M・支配列 2000・既知の解 1000・EQLIT・symrestart): 全部 bad 0
    (analysis/rootdef_20261210、highspy は 1.15.1)。
  - P58 1T の決定性 (種 1、60 秒を 2 回): 58 問とも一致 (時間切れの 16 問は打ち切りの手前までの暫定解の流れで比べた)。

## 2026-12-11: LCGBANK の手柄の付け方と試し直し (`ENOMOTO_MIP_LCGBANK` の既定 `pieqo` → `pieqo6R`、`=pieqo` で前の形。親の依頼・利用者の判断)

- 経緯: DET1T の `W` の既定化の後に、noswot 1T 種 1 が約 210 ノードのまま時間切れになると HwBw が見つけた。
  - 調べると W のせいではなかった。LCGBANK が、木を進めない LCG に時間の 8〜9 割を配り続ける止まりで、W は道筋を変えただけだった。
  - 前の既定でも同じ止まりが起きる: wachplan 1T 種 2 (LCG 52 秒 / 60 秒)、rocI-4-11 種 2 (244 / 300 秒)、net12 種 1 (W で)。
  - 原因は 2 つの重なり (analysis/lcgbank1t_20261210):
    - (1) 木の窓の残りの重みの減りは、その窓で LCG の節が締めか矛盾に 1 回でも使われると、全部 (b) として LCG に付いていた。
    - (2) `o` (腕ごとに自分の成果だけでならす) で、成果 0 の腕の取り分が 0 か 1 に張り付き、二度と測り直されなかった。
- 新しい形の文字:
  - `6` (ノード単位の手柄): (b) を区切り単位でなく、閉じたノードの重み 0.5^深さ で付ける。
    道筋で「効いた LCG の締め」があったノードの数を k として、LCG に 1 − 2^(−k)、木に 2^(−k) を付ける。
    伝播の矛盾が LCG の節なら全部 LCG に付ける。「効いた」の判定:
    - LP で閉じた・続くノード: 最初の LP で効いている境界 (最適なら、解が張り付き被約費用が 0 でない。実行不能なら、Farkas の z = yᵀA の隙間を作る側) に、
      LCG 由来の印があること。
    - 伝播で閉じたノード: 矛盾の行で使った境界に印があること。
    - 印は境界の変更のたびに付ける。LCG の節の締めは印あり。行の伝播の締めは、使った行のほかの列の境界に印があれば印あり (src/mip/domain.rs `mk_on`)。
  - `R` (試し直し): 取り分によらず、前にその腕が 1 区切り (前の LCG の 1 回の秒) を丸ごともらってから、もう一方の腕が 待ち × 1 区切り を使ったら、
    1 区切りを丸ごと与えて測り直す。窓の効率で勝てば待ちを 1 に戻し、負ければ 2 倍にする (LCGTHREAD の e の待ちの倍々と同じ仕組み)。
- 根拠 (1T、版 ef94022c3〜c41d3bcf2、比は前の既定 pieqo との秒の比):
  - 止まりの 4 例:
    - noswot 種 1: 時間切れ → 8〜10 秒。
    - net12 種 1: 暫定解 337 → 214。
    - wachplan 種 2: LCG 53 秒 → 18 秒。
    - rocI-4-11 種 2: LCG 245 秒 → 120 秒。
  - bnatt400 種 1・2: 1.11・1.19。bnatt500 種 1・2: 1.12・1.01。
    - bnatt500 種 1 は 60 秒の上限では落ちる (pieqo 42.5 秒)。300 秒なら解ける。
  - P58 1T 60 秒: 種 1 0.991 [0.882, 1.073]・種 2 0.991 [0.943, 1.036]。
    - 速くなった: noswot・mc11・graph20-20-1rand。
    - 遅くなった: rout (9.8 → 13.6 秒)、上限すれすれの timtab1・30n20b8。
  - lcgproof の 11 問: 種 1 1.077・種 2 1.011 (分担 2 は Gm3w)。答えの食い違いはなし。
  - 比べた形 (どれも既定に含めない、README に表):
    - `k` (矛盾だけ) は bnatt400 で LCG の取り分が 0 に張り付いて時間切れ。`h` (按分) は bnatt を 2〜4 倍。`x` ((b) をどちらにも付けない) は bnatt500 種 2 で時間切れ。
    - `j` (Shapley で半分) は直りが弱い。`y` (HEQ1 の lcg_use_share) は bnatt400 で時間切れ。
    - `4` (伝播の閉じにこのノードの LCG の締め) は 6 とほぼ同じ成績で、印の手間がない (利用者の判断で 6 を採った)。
- 4T: LCGBANK は 1 スレッドの取り分の仕組みで、4T では LCGTHREAD が受け持つ (HEQ1 の LCGHARM が同じ物差しで調べている)。
- 既定を変えた版で:
  - check_default: mik-250-20-75-4 (6931 → 6173) のノード数が変わった (目的値は同じ) ので、基準を取り直した。
    手順: `ENOMOTO_MIP_LCGBANK=pieqo` で前の基準と全部一致を確かめ、新しい既定で 2 回解いて同じことを確かめてから `--save`。
  - cargo test: 514 通過。
  - fuzz (本当の 1T・4T、16 本、highspy 1.16.1、analysis/lcgbank1t_20261210/fuzz_def_t1.out・fuzz_def_t4.out): 1T・4T とも誤答 0。
    refbad (比べ先の HiGHS 1.16.1 の誤り) は fuzz_tiny・fuzz_tiny2 で各 1。
    前に出た 4T の fuzz_objint 種 159 の not_solved は、今の先端では出ない。
    HIGHSFIX 2 組目の研磨と守りの組み合わせが原因で、木に入る道筋では残る (Ei45 が直し中、analysis/objint159_20261211)。
  - P58 1T の決定性 (種 1、60 秒を 2 回、analysis/det1t_20261208/p58_def6R.jsonl): 57/58 が一致。
    - 食い違った ran14x18-disj-8 (時間切れ) の型: 木の中の再スタート (ノード 4500) の後の根で、ROOTLCG `l` が根の LP の中で LCG を回す回数が
      走りごとに変わる (2 回 / 1 回)。ROOTLCG `l` は LCG に回す秒を壁時計 (`start.elapsed()`) で決めるので、1 スレッドでも決定的でない。
    - 根の既定化 (`ROOTLCG=lo`) から入った穴で、LCGBANK の変更そのものではない。前の既定では 60 秒の中で再スタートが起きないので表に出なかった。
    - pieqo6R では 3 組中 2 組で食い違う。前の既定 pieqo は 3 組とも一致 (analysis/lcgbank1t_20261210/ran14x18/)。
## 2026-12-11: 根の後の LP プロービングを既定にする (`ENOMOTO_MIP_ROOTLPP=twx`、`=0` で前の形。親の依頼・利用者の承認、根の周りの既定化の続き)

- 前日の根の周りの既定化 (PRELCG・ROOTLCG) で保留にしていたもの。`x` (前処理の LP による固定を飛ばす) が PRELCG の lpprobe の後の回まで
  飛ばしていて、chromaticindex1024-7 1T が 4 秒から時間切れになっていた。H7if の直し (7dd630db5、`x` でもその回は回す) の後に既定にした。
- 根拠 (H7if、analysis/rootlpp_20261209/README.md 9 節。PRELCG・ROOTLCG の上で twx あり・なし): 1T 種 1・2 で 1.010 [0.993, 1.027] (解けた 93 → 92)、
  4T 種 1 で 0.977 [0.951, 1.002] (55 → 55)、時間切れの組のギャップは twx が小さい側が多い。前の計測で前処理の秒 −13%・cod105 18 倍。
  - `t`: 4T で空いたコアがあれば根のカットのループと並べて手伝い 1 本で LP プロービング (1T・2T・3T はカットのループの後に主で一括、GAP1 u の代わり)。
  - `w`: 手伝いの子の LP が打ち切りを越えたら、その双対から被約費用の行を LCG の専用のスレッドへ。
  - `x`: 前処理の LP による固定の呼び出しを飛ばし、根の後のプロービングに任せる。
- 残る損 (後で P 形の損の調べと一緒に見る): neos8 1T が 3.1 → 9.6 秒 (前処理の LP による固定が要る型)。
- 変えたこと: src/mip/solver.rs の `rootlpp` で、未設定のときの値を `twx` にした。
- 既定を変えた版で:
  - check_default: exp-1-500-5-5 (5 → 0)・qnet1 (5 → 4)・mik-250-20-75-4 (6931 → 3801。merge した LCGBANK=pieqo6R の既定化の後では 6173 → 4171) のノード数が変わった (目的値は同じ。2 回解いて同じ) ので基準を取り直した。
    `ENOMOTO_MIP_ROOTLPP=0` で前の基準と全部一致。
  - cargo test: 514 通過。
  - fuzz (本当の 1T・4T、highspy 1.16.1): fuzz_tiny・fuzz_tiny2 の種 134・1103 だけ bad で、どちらも HiGHS 1.16.1 が Infeasible、当方の点は
    元の問題で最大違反 2e-9 → 比べ先の誤り (REFBAD)。ほかは全部 bad 0。symrestart 1T・4T bad 0。
  - P58 1T の決定性: 58 問中 57 問一致。途中で STAGEEFF・ROOTLCG l・Local-MIP の切れ端の 3 つを手間で数える直しを入れた。
  - 既知の件だった timtab1 1T 種 1 (PRELCG の A の PRECHAIN L の 1 スレッドの前置きが走りごとに違う最初の解を出す) は直した (dc37595e1):
    Local-MIP の連続の列の LP (CONTLP) が、手間の時計の中でも壁時計の締め切りで単体法を止めていた。手間の時計のときは LP の期限も手間で付ける。
    直した後は P58 1T の決定性 58 問とも一致、fuzz 1T・4T は REFBAD のほか bad 0 (analysis/rootdef_20261210/README.md)。

## 2026-12-11: 根の後の LP プロービングの各回に最新の暫定値で目的の伝播・被約費用の固定を当てる (`ENOMOTO_MIP_RLPPU=a`、`=0` で前の形。HEAD5 の依頼・利用者の判断)

- ねらい: ROOTLPP (`twx`) の各回の直前に、その時点の最新の暫定値 U で、目的の行の大域の伝播・根の LP の被約費用の固定・今の LP の被約費用の固定を
  かけ直す。締めはどれも `tighten_global_k1` を通り、知識の倉庫の札は Below(U)。4T の手伝いの写しの固定も、共有の最良値が単調なので主で成り立つ。
- 根拠 (H7if、analysis/rootlpp_20261209/README.md 10 節。P58+lcgproof 69 問、60 秒、NRtwxU/NRtwx):
  1T 種 1 1.000 [0.989, 1.013]、1T 種 2 1.001 [0.993, 1.010]、4T 種 1 0.997 [0.968, 1.023]、4T 種 2 1.002 [0.990, 1.014]、cod105 0.992。
  解けた数は 44/44・44/45・54/55・55/55、目的値の食い違い 0。当てた固定は 1T で 900〜1000 列 (mzzv42z 510、nu25-pr12 201、fiber、blend2)。
- 判断の理由: 時間は中立 (どの組も区間が 1 をまたぐ) だが、固定が当たる (1T で x により前処理の LP による固定がなくなった分を、
  最新の U で拾う) ので入れる (利用者の判断「中立なら入れる」)。
- 変えたこと: src/mip/rlppu.rs で、未設定のときの値を `a` にした。
- 既定を変えた版で:
  - check_default: qnet1 のノード数 4 → 1 (目的値は同じ、2 回同じ) で基準を取り直した。`ENOMOTO_MIP_RLPPU=0` で前の基準と全部一致。
  - fuzz (本当の 1T・4T、highspy 1.16.1): 全部 bad 0 (fuzz_tiny・fuzz_tiny2 の refbad は HiGHS 1.16.1 の既知の誤り)。symrestart 1T・4T bad 0。
  - P58 1T の決定性 (2 回): 両方で解けた 37 問は目的値・ノード数とも一致。ずれは前からある壁時計の部品 (ENUM_ADAPT s の途中止め、根の RENS の
    サブ MIP の締め切り、木の中の締め切り) から。physiciansched6-2 は ENUM_ADAPT s で分かれて片方だけ解けた。
## 2026-12-11: 差分で足りる所を差分にする (HOTFIX4 の候補 1〜3、INCRAUDIT の 2〜5。どれも値がビットで同じで道筋を変えない。親の依頼・利用者の承認)

- 調べ (analysis/hotspot_20261211/README.md。perf の標本を元の行ごとに数えた): 待ち行列の重みの `powi`、含意の表の `Arc` の写し、
  Local-MIP の手の評価の `HashMap`、LU の手間の原子的な足し込み、衝突の節の最小化の集合の走査、保存した基底の行の番号の当て直しが、
  毎回全部を計算し直していた。直した箇所の一覧は同じ README の 6.1 節の表。
- 変えたこと (既定、どれも (i) = 値がビットで同じ):
  - `mip::half_pow`: `0.5f64.powi(n)` 27 か所を 0.5^n の表 (n ≤ 2048) に (src/mip/mod.rs ほか)。
  - `Domain::propagate_impl`: 外側のループごとの `impl_adj.clone()` をやめ、中身を指す参照で読む (domain.rs、`debug_assert` で同じ表を指すことを確かめる)。
  - `chain_move_hash` の `gain`: `HashMap` を密な配列 + 触れた行の一覧に (localmip.rs、足す順は同じ)。
  - LU の手間 `add_tick` 23 か所: ループの中は局所にため、抜けた直後に 1 回足す。途中で手間を読む所より前で足し込む (lu.rs)。
  - 衝突の節の最小化 `to_lits`・`rec_minimize`: 並べた列を 1 度作って二分探索で引く (domain.rs、`debug_assert_eq!` で前の走査と比べる)。
  - 保存した基底の行の番号の写し `row_orig_map`: (epoch, 行数, 記録の長さ, 記録を空にした回数) の控えから返す (solver.rs 4 か所、
    `debug_assert` で当て直した値と比べる)。
- 戻したもの: HOTFIX4 の候補 4 (`MirEval::efficacy` の除算を飛ばす分岐・a/δ の控え)。分岐が外れて h80x6320d 1T が +13%
  (28.3 → 31.9 秒)、控えだけの形も差なし (analysis/hotfix4_20261211/h80_variants.txt)。
- 確かめ: cargo test 514 通過 (release)。check_default 全部一致。決定性 20 種で直す前と同じ。fuzz (本当の 1T・4T、highspy 1.16.1) は
  直す前と同じ (smallcoef の bad は直す前も同じ数、tiny の refbad 1)。P58 1T 種 1 は 42 問中 41 問でノード数・目的値・下界が一致
  (30n20b8 は同じ版でも 99・103 ノードと時間切れに揺れる)。
- 計測 (P58 × 種 1〜3 × 1T・4T、60 秒、直す前・候補 1〜3・全部を交互に。analysis/hotfix4_20261211/summ_p58.txt):
  - 1T: 全部の版で解けた 104 組の時間比 0.980 (種ごとに 0.976・0.977・0.987)、解けた 127 → 128/174。
  - 4T: 122 組の時間比 0.966 (種ごとに 0.926・1.006・0.968)、解けた 144 → 144/174。
  - 効く問題 (1T、3 回の中央値、summ_focus.txt): h80x6320d 31.2 → 30.3 秒、timtab1 53.8 → 51.6 秒、mzzv42z 20.7 → 20.4 秒、
    pk1 は 60 秒で 20.3 万 → 23.2 万ノード。
  - HOTSPOT の v3 で mzzv42z が +9% だった件は 3 回ずつ測り直して揺れの中 (base 19.7・18.8・18.5 秒、v3 20.8・18.4・18.4 秒、res_v3.jsonl)。
- 道筋が変わりうる試作 (ii、既定で切。P58 × 種 1〜3 × 1T・4T を D (上の全部) と交互に、summ_ii.txt):
  - `ENOMOTO_MIP_QWEIGHT_EXACT=1` (待ち行列の重み Σ0.5^深さ を 2^-2000 単位の多倍長の整数で差分に持ち、読むときに 1 回だけ正しく丸める。
    足す順によらず値が同じ): 1T 0.997 (解けた 127 → 127)、4T 0.978 (144 → 144)。1T では D・DQ とも解けた 126 組のうち 125 組で
    ノード数まで同じ (違う 1 組は同じ版でも揺れる 30n20b8)。既定にする案として親に出す。
  - `ENOMOTO_T_EXT_CUTOFF_EVERY=32` (カットオフの判定を 8 反復おきから 32 反復おきに): 1T 1.019 (127 → 125、種 1〜3 のどれでも遅い)、
    4T 0.988。1.5 倍を超える差が 15 組と揺れも大きいので既定は 8 のまま。

## 2026-12-11: 待ち行列の重みを正確な和で持つのを既定にする (`ENOMOTO_MIP_QWEIGHT_EXACT` の既定を 1 に、`=0` で前の形。HEAD5 の依頼・利用者の判断)

- 中身は (ii) の試作のまま (重み Σ0.5^深さ を 2^-2000 単位の多倍長の整数で差分に持ち、読むときに 1 回だけ丸める)。
  既定を変えただけで、`ENOMOTO_MIP_QWEIGHT_EXACT=0` で前の浮動小数の和に戻る。
- 確かめ (28c360819 + この変更、analysis/hotspot_20261211/qw_*.out・analysis/smallcoef_20261211/res_det_qw.jsonl):
  - check_default: 6 問とも基準と一致 (基準の取り直しなし)。
  - fuzz の一式 1T・4T (symrestart を含む): smallcoef 以外はどれも bad 0。
    smallcoef は 1T 133・4T 138 で、直す前 (1T 133・4T 137) と同じ水準 (4T の 1 件の差は 4T の揺れ)。
  - P58 × 1T × 種 1 × 60 秒を 2 回: 解けた 46 問はノード数・目的値とも 2 回で同じ (決定性あり)。
    直す前 (pc) と比べると、解けた数は 46 → 46、ノード数の変わった問題は 10。

## 2026-12-11: LCG の探索役の目的の伝播で、連続列に行の伝播と同じ締め幅の下限を使う (`ENOMOTO_MIP_LCGOBJSTEP` の既定を `o` に、`=0` で前の形。HEAD5 の依頼・利用者の判断)

- savsched1 の 4T で、LCG のスレッドの目的の伝播が連続列 (~3 万列) を決定のたびに 1e-6 ずつ締め、探索役の記録 (トレイル) が列数 × 深さで増え、
  16 GB の台で 200 秒ほどでメモリ不足で落ちていた (13.6 GB)。目的の行の締めに [`Domain::cont_step`] (行の伝播と同じ締め幅の決まり) を渡す。
  直した後は 600 秒で最大 4.8〜4.9 GB で落ちない。
- 比べ (analysis/savsched_oom_20261211 6・7.1 節): lcgproof 1T 0.991・4T 1.031、P58 1T 0.988・4T 0.971 (時間の幾何平均の比)。crash・最適値の食い違いなし。
- 文字 `l` (学んだ線形の行 (LINLEARN) と LCGSHARE p の受け取った行) は試作のまま (既定は切)。
- 確かめ (1b70114fff + この変更、analysis/savsched_oom_20261211 8 節): check_default 6 問とも一致 (基準の取り直しなし)、fuzz の一式 1T・4T (symrestart を含む) は
  smallcoef 以外 bad 0 (smallcoef は 1T 133・4T 136 で前と同じ水準)、P58 × 1T × 種 1 の 2 回で解けた 46 問は全部同じ、cargo test 521 通過。

## 2026-12-12: 単体法の最適の判定に目的の改善の上限の確かめを足す (`ENOMOTO_T_DUAL_RANGE_CHECK`、既定 0 = 前の形、`=1` で入。HEAD5 の依頼・利用者の判断「A2 で進める」)

- fuzz_smallcoef の型 A (尺度付けの後の被約費用が小さく見えて、元の尺度で向きの誤った列を動かさない: 種 128・193・1404) の直し。
  仕上げの段で、|d'_j| (ub'_j − lb'_j) が `TOL` を越える向きの誤った非基底の列を反対の境界へ反転して続ける。
- 入にすると 128・193・1404 と 2 列の再現が直る (smallcoef の BAD 1T 133 → 130、4T 137 → 134)。fuzz の一式は smallcoef 以外 bad 0、
  check_default は入・切とも一致、P58 1T の決定性あり。
- P58 (種 1・2、60 秒) の時間比 A2/前の形: 1T 1.0006 (解けた 92 → 91)、4T 1.0592 (96 → 96)。4T が目に見えて遅いので既定は切。
  詳しくは analysis/smallcoef_20261211/README.md の 6 節。

## 2026-12-12: メモリの見張り (MEMCAP の 3 段目) で止まったときに状態 `memory_limit` を返す (HEAD5 の依頼)

- 今までは MEMCAP の 3 段目が `time_up()` を真にして止めるので、`time_limit` と区別されなかった。
  neos-4413714-turia 4T が 120 秒・1 ノードで `time_limit` になっていたのはこれ (0.5 秒目で RSS 10.9 GB、上限 12.0 GB)。
- `Status::MemoryLimit` (`"memory_limit"`) を足し、3 段目で止まったときは外側の solve がこれを返す。暫定解・下界の扱いは時間切れと同じ。探索の道筋は変えない。
- 確かめ (analysis/notsolved4t_20261212): turia 4T が `memory_limit`。cargo test 522 件通過。check_default 一致。
  fuzz 1T・4T は smallcoef 以外 bad 0 (smallcoef 1T 133・4T 136 で前と同じ水準)。P58 1T の決定性は 30n20b8 の前からある揺れ以外は同じ。

## 2026-12-12: カットの溜めの係数を木の写し・木のスレッドと共有する (`ENOMOTO_MIP_POOLSHARE`、既定で入、`=0`・`off` で前の複製。HEAD5 の依頼「道筋を変えない形で」)

- 主の溜め (`cut_pool`) の係数を `Arc<[(usize, f64)]>` で持つ。木の写し (`TreeSnapshot::pool`) と、それを取り込む木のスレッドは、複製せずに同じ確保を指す。
  - turia 4T では主の溜めが 3 万本・非零 1067 万で、写しと木のスレッド 3 本の約 0.68 GB が減る。
  - 中身は同じなので道筋は変わらない。2 通りの持ち方を 1 つにする案は、`retighten_cut` の食い違いがなくなって道筋が変わるので取らなかった。
- 確かめ (analysis/notsolved4t_20261212 の 5.4 節):
  - check_default は一致。
  - P58 1T は共有の入と切で同じ道筋。eil33-2 は切でも揺れる別の揺れ。
  - P58 4T の時間の合計は、入 943 秒、切 957 秒。
  - 4T 600 秒: s100・splice1k1・proteindesign122trx11p8 は memory_limit で止まらなくなった。square41 は根の段で memory_limit。

## 2026-12-12: LCG の葉の仕事を手間に数える (LCGLEAFLEN の既定入の後の app1-2 1T の根の LP の後退の直し。HEAD5 の依頼)

- LCGLEAFLEN で長い節を溜めに入れなくなると、葉の仕事 (葉の点の組み立てと決定の否定の組み立て) が手間に数えられなくなった。
  そのため、根の LP と並べて回す LCG が予算の中で葉を回り続けた。app1-2 1T の根の LP は 588 反復で 1.5 → 132 秒になった。
- 葉の仕事 (列の数 + 節の長さ) を、LCG の 1 回の用意と同じ種類 (`setup`) で手間に数える。LCGLEAFLEN が入のときだけで、`=0` は前の形のまま。
- 確かめ (analysis/notsolved4t_20261212 の 6 節):
  - app1-2 の根の LP: 1T 0.63 秒、4T 0.70 秒。
  - P58 1T の根の LP の秒の合計: 既定 12.03 秒、`=0` 12.29 秒。
  - check_default は mik だけ違う。
  - turia 4T: 329.9 秒で最適。
  - fuzz 1T・4T は smallcoef 以外 bad 0。
  - P58 1T で道筋が変わったもの: timtab1 は 60 秒で time_limit (`=0` は 46 秒で最適)、binkar10_1 は 2575 ノード (`=0` は 2398)。

## 2026-12-12: LCG の葉で決定を打ち消す節を溜めに入れる長さを `max_len` までにする (`ENOMOTO_MIP_LCGLEAFLEN`、既定で入、`=0`・`off` で前の形。HEAD5 の依頼)

- LCG スレッドが葉で証明の行なしに閉じたとき、決定を全部打ち消す節を溜め (`pool`・`spool`) に長さを見ずに入れていた。
  neos-4413714-turia (0-1 列 19 万本) では 1 本約 10 万 3 千文字の節が葉ごとに溜まり、4T の根の段で RSS が約 70 MB/秒で増えて MEMCAP で止まっていた。
- 衝突の節・木に渡す節と同じ長さの上限 `max_len` (0.3 × 整数列 + 100) を超える節は溜めに入れない (今の枝の理由には使う)。新しいしきい値はない。
- 確かめ (analysis/notsolved4t_20261212 の 4 節): cargo test 522 件通過。fuzz 1T・4T は smallcoef 以外 bad 0。check_default は mik-250-20-75-4 だけ道筋が変わる
  (20585 → 19437 ノード、`=0` なら一致)。P58 1T は入と切で mik 以外同じ道筋、入の 2 回は前からの揺れ (30n20b8・mzzv42z) 以外同じ。
  turia 4T 600 秒: 119 秒で memory_limit → 338 秒で最適 45.370 (最大 RSS 7.3 GB)。

## 2026-12-12: LCG の前は数えなかった仕事を手間に数える (`ENOMOTO_MIP_LCGTKX` を既定で入に、`=0`・`off` で前の形。HEAD5 の依頼・利用者の判断)

- 衝突解析・説明・節の足し・rewatch・scan・tight・鎖の歩み (walk) を、ticks の `lcg_count` からどの LCG の探索 (PRELCG・ROOTLCG・LCGBANK・
  LCGTHREAD・サブ MIP の前段) でも手間に数える。重み (anal・expl・walk) は、LCG の 1 回ごとの壁時計の秒に当てはめた値
  (analysis/worse_primal_20261211 7.2 節、67 問 1741 回: 秒あたりの手間の中央値 0.71 → 1.07)。予算の倍率は当てはめ直していない (今の予算のまま)。
- 重い節の問題 (bab2 など) の 1T で、壁時計の安全網に頼らずに手間で止まる (1T の決定性、7.4 節)。
- P58 + lcgproof 69 問・60 秒の時間比 (入/切): 1T 0.998 (解けた 51 → 50)、4T 0.995 (55 → 55)。悪くなる型 (chromaticindex1024-7・noswot、
  PRELCG の回の長さが正しく数えた手間では短くなる) は 7.5・7.7 節で調べている。
- 確かめ: cargo test 522 通過。check_default は mik-250-20-75-4 のノード数が 4171 → 3863 (目的値は同じ、2 回解いて同じ) で `ref_default.json` を
  書き直した (`ENOMOTO_MIP_LCGTKX=0` で前の基準と全部一致)。fuzz の一式 1T・4T (11 種) はどれも bad 0。

## 2026-12-12: 目的の改善の上限の確かめを既定にする (`ENOMOTO_T_DUAL_RANGE_CHECK` の既定を 1 に、`=0` で前の形。HEAD5 経由の利用者の承認)

- 前の項で 4T が 1.059 倍遅く出た元を調べた。反転はまれで (遅く出た dcmulti・graph20-20-1rand・drayage-100-23 は 4T でも 0 回)、
  4T を取り直すと 1.004 (同じ版どうしの揺れ 0.976) だった。揺れと判断し、絞らずにそのまま既定にした。
  詳しくは analysis/smallcoef_20261211/README.md の 7 節。

## 2026-12-12: 根の再スタートの判定を成果 ÷ 手間にするのを既定にする (`ENOMOTO_MIP_ROOTRESTART2=me`、`=0` で前の形。HEAD5 の依頼・利用者の判断)

- 12-10 の根の周りの既定化で保留にしていたもの。判定が壁時計の秒だったため 1 スレッドでも走りごとに変わっていた。手間で判定する直し
  (`rr2_det`) と、木の中の LCGBANK の LCG の壁時計の安全網の直し (ab958c520、DET1T の道だけ「10 倍、ただし 1 秒より短くしない」) の後に既定にした。
  - `m`: 根のカットのラウンドの頭でも、被約費用で今すぐ固定できる列を数えて判定する (残りのラウンドの縮む分と再スタートの手間を比べる)。
  - `e`: 根の最後の判定を、固定の割合の閾値 (初回 1%・2 回目以降 2.5%) から「次の段の手間 × 縮む割合」と「再スタートの手間」の比べにする。
- 根拠 (FcsJ、analysis/prelcgeff_20261209 の res_rr2_*.jsonl。D 対 RR2=me、60 秒):
  - P58 1T 種 1・2: sgm10 18.58 → 18.39、解けた数 85 → 87。
  - P58+lcgproof 4T 種 1・2: sgm10 15.00 → 14.29 (−4.8%)、どちらも全部解けた。
  - lcgproof の残り 11 問 1T 種 1・2: 解けた数 12 → 10、sgm10 31.06 → 31.70 (落ちたのは際の bnatt500 種 1・neos-2978193-inde 種 1)。
  - 誤りなし。
- 変えたこと: src/mip/solver.rs の `rootrestart2` で、未設定のときの値を `me` にした。
- 既定を変えた版で:
  - check_default: exp-1-500-5-5 (0 → 1)・qnet1 (1 → 24)・mik-250-20-75-4 (4171 → 17211。merge した LCGTKX の既定化の後では 3863 → 20585) のノード数が変わった
    (目的値は同じ。2 回解いて同じ) ので基準を取り直した。`ENOMOTO_MIP_ROOTRESTART2=0` で前の基準と全部一致。
  - cargo test: 521 通過。
  - fuzz (本当の 1T・4T、highspy 1.16.1、analysis/prelcgeff_20261209/fuzz_rr2def_*.out): 全部 bad 0 (fuzz_tiny・fuzz_tiny2 の refbad 1 は
    HiGHS 1.16.1 の既知の誤り)。symrestart 1T・4T bad 0。
  - P58 1T の決定性 (2 回、analysis/prelcgeff_20261209/res_detrr2cut_a/b.jsonl): 両方で解けた 46 問はノード数・目的値・最初の解がすべて一致。
    最初の 2 回では mzzv42z (0 / 88 ノード) と 30n20b8 (447 / 541) がずれた。mzzv42z はカットの選び方の比べを飛ばす判定
    (`CUTSEL_PROBE_FIT` の `p`・`GAP4` の `p`) の根の LP の秒が壁時計の秒で、際 (1.28 秒) にあった。1 スレッドの手間の時計
    (DET1T の `k`) では手間の秒で見る直し (d35d61607) を入れ、直した後 1T の fuzz bad 0。30n20b8 は PRELCG の 2 回目の衝突学習が予算の前で
    止まる揺れで、RR2=0 でも同じように出る (前からの件)。LCGTKX の既定化を取り込んだ版では PRELCG の 2 回目は 5 回とも 9.419e7 で
    揺れは消えたが、ノード数は 5 回のうち 1 回だけ 127 (ほかは 125) で、後の所にまだずれが残る。

## 2026-12-12: 木のノードの LP を、重いと分かった後は gz (BFRT のまとめ) で摂動なしに解くのを既定にする (`ENOMOTO_MIP_NODELP_BFRT_GROUP` の既定を `h` に、`=0`・`off` で前の形。HEAD5 の依頼・利用者の判断)

- 中身は試作 `h` のまま: 深さ 1 以上・部分 MIP の外のノードの LP を、このスレッドのノードの LP が 16 回 (`ENOMOTO_T_MIP_NODELP_BG_MIN`) を越え、
  平均の反復が `ENOMOTO_T_MIP_NODELP_HEAVY` (100、既定の `NODELP_PERTURB` の `g` と同じ段) 以上になった後は `ENOMOTO_SIMPLEX_BFRT_GROUP=gz` で、
  費用の摂動・前向きの Harris なしで解く (一度入れたら戻さない)。原因は supportcase42 の潜りの子の LP で、同じ基底から既定 32810 反復・gz 371・HiGHS 354
  (比のテストの同点の扱い)。supportcase42 1T 600 秒でノード 2175 → 30168、下界 7.3435 → 7.7510 (HiGHS 7.7517)。
- 比べ (analysis/lpwarm_20261211 6.4〜6.6 節、時間のずらし幾何平均の比 h / 既定): P58 1T 0.998 [0.993, 1.004] (種 3 回、解けた 138 → 136)・
  4T 0.990 [0.970, 1.011] (144 → 144)、4T で 1.25 倍を超えた 7 問の種 3 × 3 回 0.980 (62 → 63)、M 48 問 1.004 [0.911, 1.106] (解けた 39/40)、
  lcgproof 1T 1.008 [0.998, 1.017] (10 → 10)・4T 0.981 [0.963, 1.000] (13 → 13)。crash・最適値の食い違いなし。
  悪い側に寄るのは physiciansched6-2 の 4T (1.099、根で閉じずに 1 ノードの木になる回が遅い) と M の cbs-cta・fiball。
- 確かめ (ce890ec78 + この変更、analysis/lpwarm_20261211 7 節): check_default は既定・`=0` とも 6 問とも基準と一致 (基準の取り直しなし)。
  fuzz の一式 1T・4T (symrestart を含む) は smallcoef 以外 bad 0 (smallcoef は 1T 130・4T 133 で前と同じ水準)。
  P58 × 1T × 種 1 × 60 秒の 2 回で解けた 44 問はノード数・目的値とも全部同じ (決定性あり)。cargo test は push_checked で通した。

## 2026-12-12: 前処理の後処理の代入を境界へ丸める (`ENOMOTO_T_SUBST_CLAMP`、既定 1、`=0` で前の形。HEAD5 の依頼、smallcoef の型 G)

- 係数のごく小さい等式で代入して消した列は、後処理で右辺と Σ の 1 ULP 程度の差が 1/|coeff| 倍に拡がって境界を破る
  (fuzz_smallcoef 種 1560: 最後の LP の doubleton が係数 1.6e-9 で x11 を消し、後処理の値が −3.86e-6 で下限 0 を破った)。
  代入式に消したときの境界を持たせ (doubleton・colsingleton・集約)、越えた量 × |coeff| ≤ 1e-9 (1 + |rhs|) で、丸めた後の行の残差も許容に収まるときだけ境界へ丸める。
- smallcoef の BAD 1T 130 → 129、4T 134 → 132 (1560 が消えた)。fuzz の一式 1T・4T は smallcoef 以外 bad 0、check_default は既定・`=0` とも一致。
  P58 1T の 2 回で解けた 45 問のうち 44 問が同じ (違う 30n20b8 は直す前の版でも揺れる)。詳しくは analysis/smallcoef_20261211/README.md の 9 節。

## 2026-12-12: 木の中の再スタートのガード `R` の f を既定から外す (`ENOMOTO_MIP_TREEEFF` の既定 `rpshgf` → `rpshg`、`=rpshgf` で前の形。HEAD5 の依頼・利用者の判断)

- 理由 (analysis/trgain_20261212、f の有無と TRGAIN の 3 腕比べ):
  - Fno (f なし) / 既定: 1T P58+lcgproof 1.007、4T 0.985、4T rst (再スタートの組) 0.981、1T rst 1.033。
  - graphdraw-domain の下界は Fno・TR とも既定より上。
  - TRGAIN (TR) は既定に入れず、試作のまま残す。
- 確かめ (既定を変えた版):
  - check_default: 全部一致 (基準は変わらない)。
  - fuzz 一式 1T・4T (symrestart を含む): bad 0 (analysis/trgain_20261212/fuzz_d_*.out)。
  - cargo test: push_checked で通した。
  - P58 1T 種 1 の 2 回: 両方で解けた 44 問のうち 43 問は同じ。eil33-2 だけノード数がずれる (6311 / 6319、目的値は同じ)。
    f が止めていた木の中の再スタートが通るようになり、再スタートの後の木がずれる。前からある道筋の時刻への依存が表に出たもの。
    (訂正: 最初は「持ち越し `p` が元 (`=rshg` で一致)」と書いたが、3 回ずつ回し直すと `=rshg` でもずれた。元は未特定、analysis/trgain_20261212)

## 2026-12-12: 前処理の LCG の探索役を、持ち越した活動度・phase・再スタートの間隔のまま木で続ける (PRELCG の `A` から `H` を外す。`ENOMOTO_MIP_PRELCG=APQJUKH` で前の形。HEAD5 の依頼・利用者の判断)

- 前は `A` が `H` (持ち越した探索役の活動度・phase・再スタートの間隔を根の問題に合わせて作り直す) を含んでいた。作り直さないと、
  chromaticindex1024-7 で前処理の LCG が積んだ向きのまま閉じに行ける (analysis/worse_primal_20261211 7.8.2 節)。
- 広い比べ (analysis/noh_20261212、HeYZ): P58+lcgproof 69 問の時間比 (H なし / H) は 1T 0.986・4T 0.999 で中立。名指しの 4 問 (chromaticindex1024-7・
  bnatt400・bnatt500・noswot) は 1T 0.820・4T 0.706 (chromaticindex1024-7 1T 0.63・4T 0.54、bnatt500 1T の上限 2 回を解く)。
  悪くなるのは 30n20b8・qiu の 1T の一部。
- 診断の口 `ENOMOTO_MIP_PRELCG_NOH` は片付けた (比べの台本 noh_20261212/run.py・worse_primal_20261211/hcmp.py は腕を `ENOMOTO_MIP_PRELCG=APQJUKH` に書き換え)。
- 確かめ: cargo test 523 通過。check_default は全部一致 (基準は変わらない)。fuzz の一式 1T・4T (11 種) はどれも bad 0。
  P58 1T 種 1 の 2 回 (analysis/noh_20261212/det.py、res_det.jsonl): 2 回とも解けた 43 問はノード数・目的値・下界が全部一致。
  食い違った 15 問はどれも 60 秒の時間切れで止まる回 (止まるノードが壁時計で決まる。qiu は 59.6 秒で解けた回と上限の回)。

## 2026-12-12: 根の下界の行を LCG に渡す形 `ENOMOTO_MIP_RCROW=re` を既定にする (未設定で `re`、`0`・`off` で前の形。利用者の判断・HEAD5 の依頼)

- 根の LP の下界の行と、根の終わりの後の取り替えの 1 本だけを LCG に渡す形 (JhRi の analysis/lcglprow_20261211 の rcre)。
  計測で中立: lcgproof 1T 0.991・4T 0.990、P58 1T 1.003・4T 1.010。
- 変えたこと: src/mip/rcrow.rs の `val` を `env_def!("ENOMOTO_MIP_RCROW", "re")` にした (コメントも合わせた)。
- check_default: mik-250-20-75-4 のノード数 20585 → 19437 (目的値は同じ。2 回解いて同じ) で基準を取り直した。`ENOMOTO_MIP_RCROW=0` で前の基準と全部一致。
  PRELCG の `H` を外す既定化と merge した版では markshare_4_0 も 365903 → 342452 (目的値 1 で同じ。2 回解いて同じ) に変わり、もう一度取り直した
  (この版でも `RCROW=0` なら前の基準と一致)。
- fuzz の一式 1T・4T: smallcoef 以外 bad 0 (smallcoef BAD 1T 129・4T 133、前と同じ程度)。P58 1T の 2 回で時間切れでない 46 問はすべて一致。
  詳しくは analysis/lcglprow_20261211/README.md の 6 節。

## 2026-12-12: 1T の決定性: LCGBANK の 1 回の秒の上限 (残りの半分) を、手間の時計の道では手間で数えた残りから取る (HEAD5 の依頼。FcsJ の 30n20b8 の調べの続き)

- `lcg_bank_tick` の上限 `left.min(0.5 × 残りの秒)` の残りの秒が壁時計の残りだった。DET1T `k` の 1 スレッドの道 (サブ MIP の外) では
  `det1t_left` (外側の始めからの手間の秒で数えた残り) にする。壁時計の道・2 スレッド以上は変えない。
- 30n20b8 1T (FcsJ の版 4b87ee66a で再現): 手間の時計の同じ所 (23.05 秒) でも、壁時計 27〜29 秒から LCG の予算が 16.31 / 15.35 秒に分かれ、
  予算の少ない回が閉じる手前で止まって時間切れになっていた。FcsJ の見立ての「予算の 10 倍の壁時計・安全網」ではなかった (LCGBANK の行の秒は手間の秒)。
  直した版は 6 回とも同じ道 (60 秒では解けない側)。今の先端の既定の 30n20b8 は直す前からこの上限に当たっていない (6 回で LCGBANK の判断・暫定解が同じ)。
- 確かめ: cargo test 525 通過、check_default 全部一致、fuzz の一式 1T・4T bad 0。P58 1T の 2 回で、2 回とも解けた 42 問のうち 41 問が一致。
  違う eil33-2 (最適、6319 / 6303 ノード) は直す前の版でも分かれる別のずれ (analysis/worse_primal_20261211 7.11 節)。

## 2026-12-12: 根の LP の 3 つの既定化 (`ENOMOTO_MIP_G5SEQ_KEEP`・`ENOMOTO_MIP_ROOTLP_SAFEBD`・`ENOMOTO_MIP_CLQEXT_CAP`、どれも `=0`・`off` で前の形。HEAD5 の依頼・利用者の判断)

- `G5SEQ_KEEP`: G5SEQ の二段解法が上限 0.5 (行 + 列) に着いたときの基底・DSE の重み・非基底の置き場所を残し、内点法 + クロスオーバーが
  頂点を返さなかったときの解き直しを全スラック基底からでなく止めた所から続ける。s250r10 1T の根の LP 299412 反復・212 秒 → 157059 反復・142 秒。
- `ROOTLP_SAFEBD`: 根の LP が時間切れ・打ち切りで終わったとき、下界なし (−∞) の代わりに、止めたときの基底の双対 y からラグランジュの下界
  L(y) を丸めの分だけ安全側に寄せて出す。同時実行の別スレッドの写し (尺度つき・二段解法) の下界も拾い、最大を採る。
  s100 1T 300 秒 −∞ → −0.177146、square47 → 9.0、ns1760995 1T 600 秒 → −1352.09、s100 4T 27 秒 → −0.188338 (どれも最適値以下)。
  乱数の LP を反復の上限で止めた fuzz の試験 5000 問・止めた求解 61464 で最適値を越えたものは 0。
- `CLQEXT_CAP`: クリーク行の拡張で足す非零の全体を、拡張の前のモデルの非零の数までにする (HiGHS の `runCliqueMerging` の `maxNewEntries` と同じ考え)。
  ns1760995 は 5487 万非零・55 秒 → 162 万非零・3.3 秒 (根の LP はまだ 600 秒で終わらない)。
- 比べ (analysis/rootlp_iter_20261211 の 6.1.2・8 節、P58 + lcgproof の 69 問 × 種 1 × 60 秒): `G5SEQ_KEEP` は 1T 1.003・4T 0.992 (働くのは
  ran14x18-disj-8 の 1 問だけ)、`CLQEXT_CAP` は 1T 0.999・4T 1.005 (上限に着く問題は 0)。
- 確かめ: cargo test (525 passed)、check_default は新しい既定・各 `=0` とも 6 問とも基準と一致 (基準の取り直しなし)、fuzz の一式 1T・4T 誤答 0、
  P58 1T の 2 回で解けた 46 問のうち 45 問が同じ (違う eil33-2 は同じ設定の 2 回の揺れ)。

## 2026-12-12: 色の入れ替えの対称性を構造で見つけて固定する `ENOMOTO_MIP_CLRSYM` を既定にする (未設定で入、`0`・`off` で切。利用者の判断・HEAD5 の依頼)

- chromaticindex の色の入れ替え (S_4) は、生成元の探索が「色の互換 × グラフの自己同型」の混ざった形で返す。
  そのため完全オービトープにならず、LCG の探索も 24 通りの色の入れ替えの全部について 3 色で塗れないことを示していた
  (analysis/clrsym_20261212 1 節。SCIP 10 も同じで、600 秒で解けない)。
- 前処理の一番前で、構造から色の組を作り、確かめて固定する (src/mip/clrsym.rs)。
  - 組を作る: 分割の行 (Σ x = 1) と、ほかの行に一緒に出る列から作る。
  - 確かめる: 隣の組の入れ替えが、行・費用・上下限を保つ自己同型であること。
  - 固定する: 互いに衝突する分割の行のクリーク (頂点の 3 辺) を違う組に固定し、固定した問題を以後の問題にする。
  - 後の対称性の扱いは固定した問題の上で選ぶので、代表は食い違わない。知識には sym の札を付ける。
- キャッシュの 224 問で働くのは chromaticindex512-7・1024-7 だけ。ほかは空振りで道筋は同じ (検出は最大 0.08 秒)。
- 比べ (120 秒、種 1〜3、答えは同じ):
  - 512-7: 1T 6.3 倍 (約 10 → 1.6 秒)、4T 9.9 倍。
  - 1024-7: 1T 3.3 倍 (31〜59 → 13〜18 秒)、4T 1.2 倍。
  - 残りは PRELCG P のプロービング 7.2 秒で、FcsJ に任せた。
  - cod105・fhnw-binpack4-4・bnatt400/500・noswot は同じ。
- 確かめ:
  - cargo test 528 件が通った。check_default は全部一致 (基準は変わらない)。
  - fuzz 一式 1T・4T (symrestart と、作った彩色・辺彩色・箱詰めの fuzz_color を含む) は bad 0。
  - P58 1T の 2 回: 時間切れでない 43 問は全部一致した。

## 2026-12-12: 1T の決定性: 衝突解析の休みの判定を手間で比べる (DET1T k の 1 スレッドだけ、`ENOMOTO_MIP_CONFLICT_REST_WALL=1` で前の形。HEAD5 の依頼)

- 起きていたこと (analysis/trgain_20261212): eil33-2 1T のノード数が回ごとに 6303〜6323 とずれた。HiGHS 式の衝突解析の休みの判定
  (解析の秒 > 0.1 × 経過の秒 + 0.05) が壁時計で、解析が 1 割の際にある eil33-2 では飛ばす回が変わり、学んだ衝突が 387・419・492 本とずれて、
  同点の候補の選びで木が分かれた。TREEEFF の f を外して木の中の再スタートが通るようになり、子の解きで経過の秒が 0 から数え直されて際に乗っていた。
- 変えたこと (src/mip/solver.rs `add_conflicts_multi_body`): 1 スレッドの手間の時計 (`rr2_det`) では、解析の手間 ÷ 求解の始めからの手間
  (どちらも `ticks::work_clock`) で比べる。4T は今のまま。
- 確かめ: eil33-2 1T 4 回とも 6305 ノード。P58 1T 2 回で両方解けた 41 問はすべて同じ。P58 1T の時間比 1.001 [0.991, 1.009] (前の形と比べ)。
  check_default 全部一致。fuzz 一式 1T・4T bad 0。cargo test は push_checked で通した。

## 2026-12-12: tainted な LCG の探索役の「閉じた」と核を捨てる (正しさの直し。既定の道を含む。HEAD5 経由の利用者の方針)

- 見つけた経緯: 試作 `ENOMOTO_MIP_GAPALLOC=1` の 1T の fuzz_objint で誤答 1 件 (種 925: 正しい 12.0 に対し 12.029 を最適として閉じた)。
- 原因: LCG の探索役 (`lcg::Engine`) は、確かめられない葉の枝を諦めたとき・仮定つきの回の葉を外したときに、ノードの中だけで正しい節を
  溜めに足し、tainted になる (作り直すまで続く)。探索役が「閉じた」(`End::Closed`) を返すときは、その呼び出しの中の確かめられない葉の数しか
  見ないので、前の呼び出しで足した節に頼って誤って閉じうる。4T の 1 か所 (solver.rs の LCGNODE 系) と前処理の LCG は `is_tainted` で守って
  いたが、1T の取り分の LCG (`hybrid_lcg_run_tk`)・4T の LCG の専用スレッド・根の LP の合間の LCG・試作 LCGSYM/LCGFJ の入口は守っていなかった。
  仮定つきの回 (試作 `LCGPRIMAL` の腕 2〜4) が同じ探索役を使うと、その後の普通の探索が閉じた。
- 直し: 上の 4 か所で、探索役が tainted なら「閉じた」を捨てる (予算切れとして扱う)。core の役 (試作 `ENOMOTO_MIP_CORE`) も tainted なら核を
  使わない (`lcgprimal::untaint`)。仮定つきの回の核は前から `untaint` で守っている。
- 前の形に戻す口: `ENOMOTO_MIP_TAINTGUARD=0` (診断用、直す前と後の時間を同じ版で比べる)。
- 確かめ: check_default は全部一致 (基準の問題の道筋は変わらない)。fuzz の一式 1T・4T (fuzz_objint を 3000 問足す)、試作の形 (GAPALLOC・
  LCGPRIMAL の pcr・r・b の 1T・4T) でどれも誤答 0、cargo test 528 本。core の役 (試作) は「閉じた」の旗にも同じ守り。
  P58 1T の決定性と時間は analysis/lcgprimal_20261211 の 15 節。

## 2026-12-12: プロービングの前の疎化を既定にし、前処理の最後の疎化を片付ける (`ENOMOTO_MIP_PROPROW` の既定を `s` に、`=0`・`off` で切。`ENOMOTO_MIP_SPARSIFY_LATE` は削除。HEAD5 の依頼・利用者の方針「中立なら入れる・要らない機構は消す」)

- `s` (src/mip/proprow.rs、analysis/worse_dual_20261211 の 12 節): PRELCG P のプロービングの前に疎化の候補を探し、(a) 行の非零が減る組み合わせ
  (行ごとの基準、f ≥ 0.6 の閾値なし) で行を書き換え、1 列以下に縮んだ行は列の境界にして落とす。(b) 連続列が減るだけの組み合わせは伝播専用の行として
  その回のプロービングに渡す。
- 比べ (analysis/proprow_20261212): P58 1T 0.995 [0.984, 1.008]・4T 0.993 [0.968, 1.014]、M 4T 600 秒 0.967 [0.897, 1.043]、答えの食い違い 0。
  app1-2 の根の LP −263.7 → −230.2 (HiGHS −233.6)。
- 前処理の最後の疎化 (2026-11-18 から、f ≥ 0.6 の閾値つき) は `s` の後ではどの問題でも 0 行だったので消した (`VBCLQ_E_OPT`・`represolve_cost` も)。
  `PROPROW=0` は「疎化なし」で、前の既定に env で戻す口はない。
- 合わせて、1T の決定性: 内点法の丸めを飛ばす判定の根の LP の秒を、1 スレッドの手間の時計では手間で数える (src/mip/heur_ipm.rs、physiciansched6-2 の最初の解のずれ)。
- 確かめ: fuzz 一式 1T・4T・symrestart bad 0、疎化を狙った新しい fuzz (fuzz_sparsify) で s と `=0` の誤答は同じ (前からある誤りは HsTC が直している)、
  check_default は qnet1 24 → 16 (最後の疎化を消したため、理由は check_default.py に記録) で基準を取り直した、P58 1T の 2 回で両方解けた 41 問はすべて同じ、
  cargo test は push_checked で通した。

## 2026-12-12: LCG の間の基底の分解の組み立てを木と同じ重みで数える (`ENOMOTO_MIP_LCGLUB`、既定で入、`=0`・`off` で前の形)。根の LP の中の LCG の 1 回の上限を 1T では手間の残りから (HEAD5 の依頼)

- satellites2-40 1T では、LCGBANK の LCG の葉の LP (実行不能を 1〜3 反復で示す) が、1 回ごとに基底を分解し直していた。
  LCG の間は LU の重みを 0.116 に下げてあるので、この分が数えられず、LCG の手間 / 壁時計は 0.10 (FMELIM で 0.21) だった。
- 分解の組み立てだけを LCG の数の新しい種類 (`lub`) で数え、木と同じ重み (2.11) にする。satellites2-40 は 0.57・0.70、LU の重みを下げた理由の net12 は 0.22 → 0.29。
- 根の LP の中の LCG (`with_root_lp_lcg`) の 1 回の上限は壁時計の残りで決まっていたので、DET1T `k` の 1 スレッドでは手間で数えた残りにする (30n20b8 の LCGBANK と同じ直し)。
- 確かめ: cargo test 528、check_default 一致、fuzz 1T・4T bad 0、P58 1T の決定性 (一致 41、食い違いは時間切れの回だけ)、
  P58 + lcgproof 69 問の時間比 (前の形 / 直した形) 1T 1.012・4T 1.065。analysis/sat40lcg_20261212

## 2026-12-12: ほとんど平行な行の誤答 3 つと前処理のかけ直しの落ちを直す (正しさの直し。既定の道を含む。HEAD5 の依頼、H7if の fuzz_sparsify から)

- 見つけた経緯: H7if の `analysis/proprow_20261212/fuzz_sparsify.py` (等式の倍に 1e-7〜1e-10 のずれを足した行)。食い違いの多くは
  HiGHS (許容 1e-6) が行を許容の内側で破る解を返すためで、判定を HiGHS 1e-9・SCIP 1e-9 で解き直す形にした。残った本当の誤りは 0.2.1 からある。
- 種 639・1308 (不能と誤る): 代入消去 (aggregator・freevar の `axpy_row`) が打ち消しで残った |v| <= 1e-9 の係数を右辺を変えずに捨て、
  その行の伝播が別の微小係数の列の境界を締めすぎた。直し (`sparse::axpy_row_safe`): 不等式行で境界が有限の列の項を捨てるとき、寄与の幅が
  1e-12 を超えれば右辺を安全側に緩める。等式行・無限の境界は従来どおり捨てる (残すと等式の伝播が打ち消しの残りを微小係数で割り、種 855 を不能と誤った)。
- 種 966 (不能と誤る): 代入で 3.3e-8 に打ち消し合った係数で割った境界が、丸めを広げて 7.6e-9 交差した。直し: 境界の交差を実行不能とみなす
  閾値 `propagate::crossing_tol` の係数を 1e-9 から 1e-7 (相対、`ENOMOTO_T_PRESOLVE_CROSS_EPS`) に。閾値以内の交差は 1 点に揃える。
- 種 894 (`PROPROW=0`、SIGSEGV): 締め付けでのかけ直し (`PRR_TIGHT`) が再帰で、小さい問題では打ち切り (0.0008 × 列数) が効かず、
  連続列の上限を毎周 0.03% ずつ締める周を 339 周重ねてスタックを溢れた。直し: `represolve_tight_loop` で繰り返しに回し、周の成果
  (`prr_tight_gain`: 直前の周の入口から `FIXPOINT_RELTOL` で有意に締まった境界・減った行と非零) が 0 か前処理の期限でやめる。回数の上限は置かない。
- 前の形に戻す口: `ENOMOTO_PRESOLVE_NEARPAR=0` と `ENOMOTO_T_PRESOLVE_CROSS_EPS=1e-9` (比べの腕 `NP0`)。
- 確かめ (analysis/nearpar_20261212): cargo test 530 本。check_default は全部一致。istanbul-no-cutoff 1T の前処理の結果は直す前と同じ。
  fuzz の一式 1T・4T は smallcoef 以外 bad 0。fuzz_sparsify 種 0〜999 (1 問ずつ) は bad 0・落ち 0。P58 1T の時間比 (前の形 / 既定) 0.999 [0.995, 1.003]、解けた数 既定 81 / 前の形 82 (差は 30n20b8 の時間切れの境目 1 つ)、目的値の食い違い 0。

## 2026-12-12: PRELCG `P` の LCG のプロービングを簡素な形にする (`ENOMOTO_MIP_PRBSIMPLE` 未設定で `fcn`、`=0`・`off` で前の形。HEAD5 の指示・利用者の方針「中立なら入れる」)

記録: analysis/worse_slow_20261212 の 4 節。
- 形: `f` 片側の伝播の 2 段目 (連続列の細かい締めを固定点まで) をしない、`c` 連続列の変化 (共通の境界・連続列への含意) を記録しない、
  `n` 探りの中の短い 0-1 行の列挙をしない。残るのは 0-1 の固定・一般整数の締め・0-1 どうしの組と同値。
- 時間: P58+lcgproof 69 問 60 秒 種 1 で 1T 0.981 (解けた 48 → 49)・4T 0.981 (55 → 55)。M の探りが 1 秒以上の 11 問 4T 600 秒 種 1・2 で 0.985
  (16/22 → 16/22)。速く: neos-1122047 (14.2 → 3.9 秒 1T)・ex9 (51.8 → 26.3)・noswot・misc07・neos-2978193-inde・unitcal_7。
- 既知の悪化: neos-911970 (1T 20.4 → 42.2 秒。連続列への含意 270 → 0 で後のカットが減る)・drayage-25-23・4T の 10teams・mas76、M の supportcase33・neos-662469。
  `fn` (連続列の記録は残す) は M で 1.063 と悪く、取り戻す形にはならなかった。
- 確かめ: check_default は単独では全部一致、PROPROW=s の既定化と合わせた版で exp-1-500-5-5 のノード 1 → 0 (目的値同じ) なので基準を書き直した (`=0` で前の基準と一致)。fuzz の一式 1T・4T bad 0、P58+lcgproof 1T の決定性 (2 回で両方解けた 46 問のノード一致)、cargo test 529 通過。

## 2026-12-12: LCG の葉の LP の証明の行を既定に (`ENOMOTO_MIP_LCGF`、既定で入、`=0`・`off` で前の形。HEAD5 の依頼・利用者の承認)

- LCG の探索役の葉で、整数列を固めた LP を解き、実行不能なら Farkas の射線から、打ち切り値以上なら双対値から証明の行を作って解析する。
  前の形は証明を作らず「確かめられない」を返し、最後の決定を反対へ進めるだけで、同じ型の葉を回り続けた (satellites2-40 1T)。
- P58 + lcgproof 69 問の時間比 (LCGF / 前の形): 1T 0.992 (qiu 54 → 20 秒、mc11 は解けなくなる)、4T 1.031 (mc11 13.7 → 51 秒)。
- 確かめ: cargo test 530、check_default は mik のノード数が変わり基準を取り直した、fuzz 1T・4T bad 0、P58 1T の決定性 (一致 45、食い違いは時間切れの回だけ)。
  analysis/sat40lcg_20261212 の 5・6 節

## 2026-12-13: 上限ちょうどの解の葉を「良い解がない葉」として扱う (`ENOMOTO_MIP_TAINTSOL`、既定で入、`=0`・`off` で前の形。HEAD5 の依頼・利用者の方針「中立なら入れる」)

- 件: 2026-12-12 の tainted の守り (閉じたを捨てる) の後、30n20b8 1T が 62 秒 → 162 秒に遅れた (Ek66 の P58 1T)。診断 `ENOMOTO_MIP_TAINTDIAG`
  で見ると、捨てた閉じたは 966 回。元は確かめられない葉ではなかった。根の LCG が目的値 = 上限 (706) の解の葉 (連続列なし) に 1875 回着き、それを
  「打ち切りを締めない解の葉」として扱って探索役を tainted にしていた。その探索役を木の LCG に持ち越すので、閉じたが全部捨てられていた。
- 直し (src/mip/lcg.rs の `taint_sol`): 連続列のない問題で、根から始めた探索役が点の全部決まった解の葉に着き、その目的値が上限 u 以上なら、
  良い解がないと示せた葉と同じに扱う。目的の伝播は `≤ u` で等号の点を通すだけで、その点は上限より良くないので、決定の否定は上限の下で
  大域的に正しい (後の上限は締まるだけ)。守り (`TAINTGUARD`) は外さない。連続列のある問題の解の葉は変えない。
- 比べ (analysis/lcgprimal_20261211 の 15 節):
  - P58 1T (Ek66): 解けた数 49 / 49、時間比 1.001、解けた 49 問のノード数が同じ。
  - lcgproof 1T 種 1,2 (FKBv): 28 / 27 件 (mas74 種 1 が 296.6 秒の境目)、両方 optimal の 23 件で 0.994、ノード数が同じ。
  - P58 4T (Hmfg): 54 / 54、時間比 0.989 [0.899, 1.087]。
  - 答えの食い違いはどれも 0。30n20b8 1T は、この機械で 260.6 → 68.7 秒。
- 確かめ:
  - check_default は全部一致 (基準の問題の道筋は変わらない)。
  - fuzz の一式 1T・4T 誤答 0。fuzz_objint を足した分、この道を通る fuzz (fuzz_highs・fuzz_rcbig・fuzz_sym) を足した分も誤答 0。
  - cargo test 530 本。

## 2026-12-13: クリーク行の拡張の上限 `ENOMOTO_MIP_CLQEXT_CAP` を正味の増えで比べる (利用者の判断・HEAD5 の依頼、`=total` で前の形、`=0` で上限なし)

記録: analysis/worse_slow_20261212 の 4 節 (ns1760995 の根の LP の後退の切り分けと、この直し)。
- 理由: PRBSIMPLE=fcn の既定化の後、ns1760995 は上限なしなら拡張の後に 57 万行が支配で消えて根の LP が 2.7 万行 (132 秒) になるのに、
  足した文字の総量の上限では 1.4 万行で止まり、根の LP が 57 万行のまま 600 秒で終わらなかった (PROPROW=s と合わせると 546 秒で時間切れ)。
- 形: 拡張と並べて支配を判定し、消える行は拡張しない・拡張していれば戻す。上限は足した文字 − 消えた行の非零 (HiGHS の `numEntries` と同じ物差し)、
  値は今までと同じ (拡張の前のモデルの非零の数)。
- 結果: ns1760995 1T の根の LP 150 秒、メモリの山 2344 MB (前の形 2557 MB、上限なし 4338 MB)。P58+lcgproof 60 秒 1T・4T とも 1.002 (1T はノードも全部一致)。
- 確かめ: check_default 全部一致、fuzz の一式 1T・4T bad 0。
## 2026-12-13: 厳密な DSE 重みの計算の中の超疎の単位 BTRAN の手間の数えの直し (`ENOMOTO_DSE_UNIT_TICK`、既定で入、`=0`・`off` で前の数え。HEAD5 の依頼)

記録: analysis/dseunit_20261213。
- 原因: 尺度を揃えた写しの後の温めた解き直しで、厳密な DSE 重みを行数 m 回の超疎の単位 BTRAN で作り直す。その 1 回ごとに長さ m の固定の分
  (`u_transpose_sweep_heap` の `tk = m` と `add_tick(m)`) を数えていた。ns1116954 では根の LP の手間が 74.5 tick-秒 (実際は約 8 秒) となり、
  手間で測る ROOTLCG `l` の予算が膨らんだ (impabs の後の LCG の伸び、analysis/rootlp_iter_20261211 の 16 節)。
- 直し: `DseTickGuard` の間は、超疎の経路の手間を触れた位置の数だけ数える (全走査に落ちたら m)。演算は変えない。
- 結果: ns1116954 1T の根の LP 15.1 → 9.4 秒 (LCG 12.5 → 2.4 秒)、turama 8.0 → 3.6 秒 (LCG 10.0 → 2.0 秒)。
  P58 1T 60 秒の時間比 (既定 / 前の形) 1.014、解けた数 43 / 44 (差は道筋で揺れる neos-911970)、根の LP の秒の和 21.3 → 13.3。
- 確かめ: cargo test 530、check_default は mik のノード数が変わり基準を取り直した (`=0` で前の基準と全部一致)、fuzz 1T・4T は smallcoef 以外 bad 0、
  P58 1T の決定性 (2 回で解けた問題は全部一致、食い違いは時間切れの回だけ)。
- 残り: `binv_row` も同じ数えで、次の候補。

## 2026-12-13: カットの LP の進みの確かめで、双対の段階 A のときは打ち切らない (`ENOMOTO_MIP_CUTLP_STAGEA`、既定で入、`=0`・`off` で前の形。利用者の決定)

記録: analysis/worse_dual2_20261212 の 16.1・17.1 節。
- 進みの確かめ (`ExtProgress`) は、双対の段階 A (下界を測れない) にいると窓の伸びが NaN になり、反復の上限と同じに打ち切っていた。
  leo1 は根のカットの 4 ラウンド目の LP が 1000 反復で打ち切られ、カットを外して根のカットのループが 1.1 秒で終わっていた。
  段階 A では打ち切らず、安全網の上限 (`ExtControl::iteration_limit`) まで続ける。
- 結果: leo1 1T の根のカットのループ 4 → 16 ラウンド、根の下界 3.8958e8 → 3.8992e8。
  P58 + lcgproof 69 問 60 秒の時間比 (stagea / 前): 1T 1.000 (解けた 49 / 49)、4T 種 1 1.013 (55 / 55)・種 2 0.985 (54 / 55) で中立。
- 確かめ: check_default 全部一致 (基準は書き直さない)、fuzz 1T・4T bad 0 (REFBAD は既知の 1)、cargo test (push_checked で)。

## 2026-12-13: カットの選びの比べの時間の予算を手間の時計でも見る (`ENOMOTO_MIP_CUTSEL_PROBE_SEPW`、既定で入、`=0`・`off` で前の形。HEAD5 の依頼、数え漏れの直し)

- 根の 1 ラウンド目のカットの選び方の比べ (`CUTSEL_PROBE`、手間で数える) は、分離を 1 ラウンド 0.05 と数え、壁時計の予算 (時間の上限の 5%) を見なかった。
  比べの始めからの手間の時計 (分離・LP を含む) が予算を越えたら、次のラウンドの前でやめる。rail507 1T は比べが 70 → 41 秒。
- 最初の形 (分離の手間を判断の手間に入れる) は berkel で選びが変わって悪化したので、この形に直した (analysis/worse_dual2_20261212 の 5 節)。
- P58 + lcgproof 69 問の時間比 (前 / 直し): 1T 1.012、4T 1.085 (解けた 55 / 54)。
- 確かめ: cargo test 532、check_default 全部一致 (基準は最初の形の前に戻した)、fuzz 1T・4T bad 0、P58 1T の決定性 (一致 43、食い違いは時間切れの回だけ)。

## 2026-12-13: 超疎の単位 BTRAN の手間の数えの直しを binv_row の疎版とクロスオーバーの先読みにも (`ENOMOTO_DSE_UNIT_TICK` の既定を `dbc` に。HEAD5 の依頼)

記録: analysis/dseunit_20261213 の 5 節。
- 洗い出し: 続けて呼んで結果を非零の位置だけ使う所は、DSE 重み `d` のほかに、`basis_inverse_row_sparse` `b` (ノードの固定の候補ごと) と、クロスオーバーの双対の押し出しの先読み `c` があった。
  主ループのピボット行・密な `basis_inverse_row`・仕上げの BTRAN は、1 回ごとに長さ m の仕事が実際にあるので、そのままにした。
- 結果: P58 1T 60 秒の時間比 (dbc / d) 0.999、解けた数 43 / 43。check_default は全部一致、fuzz 1T・4T は smallcoef 以外 bad 0、決定性 (2 回で解けた問題は全部一致)、cargo test 532。

## 2026-12-13: 前処理の後・根の LP の前に trivial を回す (`ENOMOTO_MIP_EARLYHEUR`、既定は `t`、`=0`・`off` で前の形。HEAD5 の依頼、利用者の決定)

記録: analysis/earlyheur_20261213。
- 形: 暫定解がないとき、前処理の後・根の LP の前に trivial (全部 0・下限・上限・ロックの少ない側) を回す (HiGHS と同じ位置)。
  根の LP の後の元の呼び出しは残す。`s` を足すと shift-and-propagate も回す (既定では回さない)。
- 結果 (`ts` で計測、版 ca9f7c79b): 根の LP の終わりに解を持つ問題が 61 問中 1T 20→22・4T 18→22、根の終わりは 1T 32 / 32・4T 37 / 36。
  P58 60 秒の秒の sgm 比 (eh / def) 1T 1.009・4T 0.992、lcgproof 300 秒 1T 1.009・4T 0.893、解けた数は同じ。
  試作の秒は中央 0.11、最大 5.65 (shift-and-propagate を回して解なしの問題)。
- 確かめ: cargo test 532、check_default 全部一致 (基準は書き直さない)、fuzz 1T・4T bad 0 (`ts` と既定の `t` の両方)。
## 2026-12-13: 4T の前処理の空いたコアを使う試作 3 つ (どれも既定は切。HEAD5 の割り当て・利用者の指示)

記録: analysis/parlcg_20261213。
- `ENOMOTO_MIP_PRBPAR=1`: PRELCG P のプロービングを並列にする。巡ごとに列を K 個に分け、巡の始めの写しの探索役で調べ、塊の順に合わせる (決定的)。
  P58+lcgproof 69 問 4T 60 秒で、時間比 0.965、解けた数 55/55、最初の P の結果は 2 回で全部一致。fuzz 4T は smallcoef 以外 bad 0。
- `ENOMOTO_MIP_PARHOLD=p|r`: 並列の区間 (P の並列の巡・並列の LCG・根の内点法の並列の分解) の間、空きのコアの数を越える番号の解探しのスレッドを休ませる口。
  mzzv42z 4T は 17.2 → 15.8 (PRBPAR) → 13.1 (+p) → 11.6 秒 (+pr)。広い組の比べはこれから。
- `ENOMOTO_MIP_PARLCG=p|c`: P の後に裏でポートフォリオ (p) か cube-and-conquer (c) の LCG を決まった手間で回し、次の PRELCG の回の始めで受け取る。動くことだけ確かめた。

## 2026-12-13: 前処理の回で学んだ衝突の組を対称性の軌道で閉じて足す (`ENOMOTO_MIP_ORBEDGE`、既定で入、`=0`・`off` で前の形。GtSC の試作、利用者の決定)

記録: analysis/lockfill_20261213 の 9 節、analysis/orbedge_20261213。
- 形: 前処理の終わりの対称性の検出の後、前処理の回で学んだ衝突の組 (長さ 2 の節) を、検出した生成元で軌道に閉じて `conflict_edges` に足す。
- 結果: P58 60 秒の秒の sgm 比 (入 / 切) 1T 0.998・4T 0.993、解けた数は同じ (42 / 42・48 / 48)。bnatt400 1T の節点 59 → 5。
- 確かめ: check_default は 6 問とも基準と一致 (基準は書き直さない)、fuzz 1T・4T 誤答 0 (`analysis/orbedge_20261213/fuzz_def.out`)。

## 2026-12-13: LCG の c-MIR と線形の解析の遡りの手間を LCG の手間の時計に数える (`ENOMOTO_MIP_LINMIR_TICK`、既定で入、`=0`・`off` で前の形。HEAD5 の依頼)

記録: analysis/deadline_20261213 の 5 節。
- 数え漏れ: 線形の学びの c-MIR (δ ごとに整数の列を全部なめる) と、線形の解析の遡りを数えていなかった。roi5alpha10n8 では LCG の腕の 1 切れ 4.58e9 が 126 秒回った。
- 直し: 期限の見張り (`DlCheck`) に渡す手間を、LCG の数の `lin` (重み 9.252、新しい重みなし) にも足す。
- 結果: roi5alpha10n8 1T `GAPALLOC=b` の腕の切れの「秒 ÷ (手間 × 1e-9)」の中央値が、腕 1 で 10.00 → 1.01、腕 4 で 0.74 → 0.99。
  P58・lcgproof の比べは 5・7 節。
- 確かめ: check_default は mik-250-20-75-4 のノード数が変わり、基準を取り直した (`=0` で前の基準と一致)。fuzz 1T・4T 誤答 0。

## 2026-12-13: PRECHAIN のスレッドを暫定解の後に FJLCG の磨きへ移す (`ENOMOTO_MIP_FJLCG=c`、既定で入、`=0`・`off` で前の形。HEAD5 経由の利用者の判断)

記録: analysis/lcgprimal_20261211 の 16 節。
- 形 (src/mip/prechain.rs の worker、src/mip/fjlcg.rs):
  - 4T の PRECHAIN の FJ・Local-MIP のスレッドで暫定解が出たら、腕の配分を FJLCG の `l` の形 (成果 ÷ 秒の Thompson 抽出) にする。
  - あわせて、そのスレッドの最良の解を磨きの巡 (解探し向きの LCG → Local-MIP) で磨く。巡で良くなる間だけ続け、良くならなかった解は磨き直さない。
  - 探索役はスレッドの中で別に持ち、学んだ節は外に出さない。
  - 1T では PRECHAIN のスレッドを立てないので、動きは変わらない。
- 値の扱い:
  - 未設定・空は `c` です。値を渡すとその文字だけになるので、試作の `l`・`r`・`p` と組むときは `cl` のように `c` も書いてください。
- 根拠 (4T、種 1、def と c の比べ。J2UA・FPUQ):
  - 時間比 c/def は、P58 (600 秒) で 1.027 (10 秒以上の 18 問で 0.980)、lcgproof の 19 問 × 種 2 (300 秒) で 0.933 でした。
  - 解けた数は、P58 で 53 / 53、lcgproof で 30 / 30 です。
  - gap の 10 問では、trento1 が 531 秒で最適まで解けました (既定は時間切れ)。時間切れの暫定解は 2 勝 4 敗です。
  - 答えの食い違い・時間越え・crash は 0 です。
  - J2UA の 3c719f648 の roi5alpha10n8 の越えは def でも起きているので、c に固有ではありません。
- 確かめ:
  - check_default は全部一致しました (基準の取り直しは不要)。
  - fuzz の一式は 1T・4T とも誤答 0 です (fuzz_sym・fuzz_rcbig・comboharm の 7 本・fuzz_highs 3000・fuzz_objint 3000)。
  - cargo test は 527 本通りました。
  - timtab1 4T で次の 3 通りを試し、どれも最適でした。
    - 未設定: c が動き、20.6 秒。
    - `=0`: 前の形で、30.6 秒。
    - `=cl`: c と l の両方が動き、21.3 秒。

## 2026-12-13: 4T の前処理の並列と PRGROW を既定に (`ENOMOTO_MIP_PRBPAR=1`・`ENOMOTO_MIP_PARHOLD=prc`・`ENOMOTO_MIP_PRGROW=1`、どれも `=0`・`off` で前の形。HEAD5 の依頼・利用者の承認)

記録: analysis/combo_20261213 (PRGROW 単独は analysis/lockfill_20261213 の 6 節、並列の試作は analysis/parlcg_20261213、組み合わせの比べは analysis/prgrowpar_20261213)。
- 形: PRBPAR は前処理の LCG の探り `P` を 4T で並列にする。PARHOLD は並列の区間 (前処理 p・根の内点法 r・根の段 c) で解探しのスレッドを休ませる。
  PRGROW は前処理の LCG の回の予算を、成果 ÷ 手間の比で伸ばす。PARLCG と u・v は速くならなかったので外した。
- 結果 (版 189efd5b1、組み合わせ cmb / 既定の秒の sgm 比): P58 60 秒 1T 0.985・4T 0.954、lcgproof 300 秒 1T 0.919・4T 1.095。
  解けた数は lcgproof 4T の wachplan (揺れの大きい問題) を除いて同じ。mas74 の 4T の遅れは、3 回ずつの繰り返しで揺れの幅に入ることを確かめた (幾何平均 109.7 → 104.4 秒)。
- 1T で道筋が変わる問題: bnatt500、graph20-20-1rand、net12、noswot、ns1208400 (55 組中 5 問)。
- 確かめ: check_default 全部一致 (基準は書き直さない)、cargo test、fuzz 1T・4T (highspy 1.16.1) は 22 本とも bad 0。

## 2026-12-13: カットの選びの平行度の上限の既定を 0.1 → 0.5 に (par05、`ENOMOTO_T_CUTSEL_HIGHS_MAXPAR=0.1` で前の形。HEAD5 の依頼・利用者の承認)

記録: analysis/worse_dual2_20261212 の 18 節・22 節 (計測)、analysis/combo_20261213 の「par05 の既定化」の節 (既定化と道筋の変わる問題)。
- 結果: P58 + lcgproof 69 問 60 秒の時間の幾何平均 par05 / 既定 1T 1.020・4T 0.992 / 1.002 (解けた数は同じ)。leo1 の根の下界 3.8857e8 → 3.9466e8。
  遅くなる neos17・dcmulti は、根の後のヒューリスティクスが当たる時刻の違いによる (22 節)。
- 1T で道筋が変わる問題: 49 問中 13 問 (一覧は combo_20261213)。
- 確かめ: check_default で exp-1-500-5-5 (0 → 1)・qnet1 (16 → 56) のノード数が変わり、基準を書き直した (0.1 で前の基準と全部一致)。
  cargo test、fuzz 1T・4T (highspy 1.16.1) は 22 本とも bad 0。

## 2026-12-13: 根のカットのループの止め方 CUTFLAT の a と f を既定に (`ENOMOTO_MIP_CUTFLAT=af`、`=0`・`off` で前の形、`=a`・`=f` で片方だけ。HEAD5 の依頼・利用者の承認)

記録: analysis/worse_dual2_20261212 の 19・20 節 (20.2・20.3)・21 節。
- `a`: 根のカットのループの時間の上限を越えた後、直前のラウンドで目的値が動かなければ、最少のラウンド数 (8) を待たずに止める。
  neos-3216931-puriri 1T は 1 ラウンド目で上限を越えた後、目的値の動かないラウンドを 6 回回し、うち 2 回はカットの LP が 60 秒 × 2 で止まっていた。
  木に入る時刻 509.8 → 191.7 秒 (根の下界は同じ)、600 秒で解なし → 160300。
- `f`: そのラウンドの速さ (目的値の上がり ÷ そのラウンドの秒) が根の LP からの平均の速さ以上なら停滞と数えない。下回っても今の判定
  (目的値の相対変化 1e-4) のまま (今より早くは止めない)。固定のしきい値なし。uccase9 は根のカットが 11 → 29 ラウンド、根の下界 10865.7 → 10873.9。
  同じ形で「下回ったら上がっていても停滞」(d)・「解き始めからの平均」(e) は早く止めすぎた (P58 1T で根の下界が 23〜24 問下がる) ので入れない。
- 結果 (P58 + lcgproof 69 問 60 秒、c25920e68 = par05 の既定化の前): af / 前の時間の比 1T 種 1 1.008、4T 種 1 0.968・種 2 1.027 (2 つの種を合わせて 0.998)。
  解けた数は 1T・4T とも同じ。1T で根の下界が下がった問題なし。
- 道筋が変わる問題 (1T 種 1、60 秒で解き終わるもの・根の下界の変わるもの): swath1 (根の下界 334.50 → 340.71、517 → 2255 ノード、20.7 → 35.8 秒)、
  mas74 (根の下界 10597.4 → 10599.8、60 秒で終わらない)。P58 の外では puriri (a)・uccase9 (f)。
  60 秒で終わらない問題のノード数の差は時間の揺れ。bnatt500 の差 (def だけ 57 秒で解けた) も揺れ (回し直すとどちらも 60 秒で終わらない)。
- 確かめ: check_default 6 問とも基準と一致 (基準は書き直さない)、fuzz 1T・4T (highspy 1.16.1) は 22 本とも bad 0 (REFBAD は既知の 1)、cargo test (push_checked で)。

## 2026-12-14: LAZYPROBE が env_def! の取り違えで 194c300e1 から既定で入っていたのを切に戻す (HEAD5 の依頼、直しは FKBv の 01133c0df)

記録: analysis/cutgap_20261213 の 12 節。
- 穴:
  - 試作 `ENOMOTO_MIP_LAZYPROBE` (FKBv、194c300e1、説明は「既定は切」) の `flags()` が `env_def!("ENOMOTO_MIP_LAZYPROBE", "0")` だった。
  - `env_def!` は未設定のときに既定の文字列を Some で返すので、印なしで入っていた。
  - 根のカットのループで毎ラウンド `lazyprobe_round` が動き、既定の道が利用者の承認なしに変わっていた。
- 影響した版: 194c300e1 が先端に入った 044a5d274 (10:45 UTC ごろ) から、FKBv の直し 01133c0df の前まで (9d659c8e11・ac7e1a85d・7d25855f2 を含む)。
  - その間の check_default の qnet1 のノード数は、9d659c8e11 で 27 (基準 56)、ac7e1a85d で 16 (基準 6)。
  - 見つけた経緯: JJTM の報告から、git bisect で特定した。
- 直し: `flags()` を `env_str!` にし、未設定・`0`・`off` で切にした (FKBv の 01133c0df と同じ形)。中身は変えていない。
  ほかに `env_def!` に既定値 `"0"`・`"off"` を渡している所は LCGMEM だけで、値が `"1"` かで見るので正しく切。
- 確かめ (01133c0df を含む 1afea9853): check_default 全部一致 (未設定で切、`=1` のときだけ qnet1 が変わる)、fuzz 1T・4T 14 本 × 2 とも bad 0、cargo test。

## 2026-12-14: 根のヒューリスティクスの後の早めの再スタートで再スタートしないとき、残りのヒューリスティクスを飛ばさずに回す (`ENOMOTO_MIP_RR2_HEURRESUME` を既定に、`=0`・`off` で前の形。HEAD5 の依頼・利用者の決定)

記録: analysis/cutgap_20261213 の 6.8 節。
- 穴:
  - 根のヒューリスティクスの後の早めの再スタート (被約費用の固定・RENS などの後、固定の割合 2.5% の閾値) は、根の終わりの判定 (`e`) と別の式で決まる。
  - 早めの再スタートを決めて残りのヒューリスティクスを飛ばしたのに、終わりの判定で再スタートしないことがあった (`RR2_RESUME` と同じ形の近道)。
- 直し:
  - 早めの再スタートを決める時点で `e` と同じ式を当て、再スタートしないなら立てずに残りのヒューリスティクスを回す。新しい固定の数は置かない。
- 結果 (P58 + lcgproof + cutgap の 73 問・60 秒):
  - 時間の幾何平均は 1T 1.007・4T 種 1 1.004・種 2 1.009 で、中立。
  - 木に入る時刻は 1.07〜1.11 倍に延びる。
  - 主の積分は種で向きが入れ替わる (0.958・1.054)。
- 確かめ:
  - check_default で qnet1 (56 → 6)・mik-250-20-75-4 (5745 → 11421) のノード数が変わり、基準を書き直した (`=0` で前の基準と全部一致)。
  - fuzz 1T・4T (highspy 1.16.1) は 14 本 × 2 とも bad 0。cargo test が通る。

## 2026-12-14: 試作 `ENOMOTO_MIP_CUTSEL_PROBE_PAR` (カットの選び方の比べの両側の LP を同時に解く) を打ち切り、コードを消した (HEAD5 の依頼・利用者の判断)

記録: analysis/cutgap_20261213 の 15 節。
- 試した形 (既定は切): 両側の分離は主で順に行い、両側の LP を主と手伝いのスレッドで同時に解く。空きのコアが 2 本以上のときだけ使い、LCG のスレッドは休ませない。
- 結果 (手元 4 コア、4T、9 問 × 2 回): 選びは全部同じ。比べの壁時計の比の幾何平均は 1.027。
  - 得は net12 4.7 → 3.1 秒だけ。損は nw04 4.1 → 5.4 秒、glass-sc 0.58 → 0.93 秒。
- 理由: 比べの大部分は分離で、LP を並べても縮まない。4T の比べの合計は、P58 + lcgproof の 69 問で 26.7 秒と小さい。
- 残したもの: `probe_cut_mode_r` を 4 つに分けた形 (`probe_begin`・`probe_pre`・`probe_post`・`probe_finish`、`ProbeRun`)。sepstate の 2c で使う。振る舞いは変えない。
- 戻し方: `git show 788527a2d -- src/mip/separation.rs | git apply` (分けた形の部分は既にあるので、ずれるときは手で当てる)。
- 確かめ: check_default 全部一致、cargo test。

## 2026-12-14: 試作 `ENOMOTO_MIP_RR2_COLSHRINK` (根の終わりの再スタートの判定に自由な整数列の減りを入れる) を打ち切り、コードを消した (HEAD5 の依頼)

記録: analysis/cutgap_20261213 の 14 節。
- 試した形 (既定は切): ROOTRESTART2 `e` の縮む割合を s = 1 − (1 − s_nnz)(1 − s_col) にする。
  - s_col は、自由だった整数列のうち新たに固定した本数の割合。
  - 適用先は、根の終わりの判定と RR2_HEURRESUME の判定。
- 結果 (irp、60 秒):
  - 1T: 再スタートするようになり、遅くなった (種 1: 19.0 → 27.6 秒、種 2: 19.3 → 22.0 秒)。
  - 4T: 再スタートしない。
- 理由: 外れているのは縮みの見積もりではなく、木の手間 W の見積もり。
  - W は根の下界の伸びの速さでギャップを閉じる秒で、8.26 秒と出る。def の実際の木は 3.3 秒。
  - 再スタート後の木も 3.4 秒で、木は軽くならなかった。
- W の見積もりの見直しは、今は手を付けない (記録だけ)。
- 戻し方: `git show 9746ad317 -- src/mip/solver.rs | git apply` (入れたコミット 9746ad317 の src を当て直す)。
- 確かめ: check_default 全部一致、cargo test。

## 2026-12-14: 試作 `ENOMOTO_MIP_CUTSTOP_RATE` (根のカットのループを伸び ÷ 手間で止める) を打ち切り、コードを消した (利用者の決定・HEAD5 の依頼)

記録: analysis/cutgap_20261213 の 11 節。
- 試した形 (どれも既定は切、根だけの 13 問・1T・300 秒):
  1. 分枝 1 回の率との比べ → 1〜3 ラウンドで止まる。
  2. 木の大きさ c·φ^gap (single variable tree size) → 止まらない。
  3. 木が残りの時間で解けないときは t/(T ln φ) と比べる → 止まらない。
  4. Knuth の潜りで見積もった木の減り → 1〜2 ラウンドで止まる。
- 理由: 根の時点の木の見積もりは、桁で外れるか、ラウンドの伸び g に鈍い。ラウンドごとの判断に使える精度にない。
- 止め方は今のまま (`RR2_RESUME` 入り)。今後の課題は、カットのラウンドと木の 1 切れを同じ物差しの腕として比べる形 (木に入ってから実際の率を測る)。
- 確かめ: check_default 全部一致、cargo test。

## 2026-12-14: 早めの再スタートでカットのループを抜けて再スタートしないとき、ループに戻って最後まで回す (`ENOMOTO_MIP_RR2_RESUME` を既定に、`=0`・`off` で前の形。HEAD5 の依頼・利用者の決定)

記録: analysis/cutgap_20261213 の 3.1 節・6.2〜6.7 節。
- 穴: `ROOTRESTART2` の `m` (根のカットのラウンドの頭の判定) は残りのラウンドの見込みの秒を次の段の手間にし、根の終わりの判定 `e` は木の見込みの秒を
  使うので食い違う。`m` でループを抜け、根のヒューリスティクスも飛ばしたのに、終わりの判定で再スタートせずに木に入っていた
  (mik-250-20-75-4・n3div36・p200x1188c は 1〜7 ラウンドで抜けていた)。
- 直し: `m` で抜けた直後に `e` と同じ式で判定し、再スタートしないなら早めの再スタートを取り消し、その根では `m` を止めてループを続け直す。
  利用者の決定 (カットのループは基本的に最後まで回す)。上限つきの形 (`=c`) と、判定の道をそろえる試作 (`RR2_UNIFY`) は採らずに消した。
- 結果: 根の下界 (1T・ノード 1) は mik -57190 → -54247、n3div36 117201 → 123563、p200x1188c 11965 → 14222 (どれも HiGHS 並み)。
  P58 + lcgproof + cutgap の 73 問・60 秒の 3 回で、時間の幾何平均 0.978〜1.031 (中立)、木に入る時刻は 1.10〜1.18 倍に延びる。
  comp07-2idx (4T) は 3 回のうち 2 回で 3〜4 倍速い。
- 確かめ: check_default で mik-250-20-75-4 のノード数が 20825 → 5745 に変わり、基準を書き直した (`=0` で前の基準と全部一致)。
  fuzz 1T・4T (highspy 1.16.1) 14 本 × 2 とも bad 0、cargo test。

## 2026-12-14: 双対側の暗黙の整数の判定を 2 本以上の行に入る列にも (`ENOMOTO_MIP_DUAL_IMPLINT_MULTI` の既定を `1` に、`=0`・`off` で前の形。HEAD5 の依頼・利用者の承認、FKBv の試作)

記録: analysis/cutgap_20261213 の 10.3 節・10.5 節。
- 形: 費用つきの連続列が 2 本以上の不等式行に入るとき、どの行でも費用を下げる向きを止める側が無限か整数 (side / a が整数) で、
  ほかの列が (暗黙の) 整数で係数の比も整数なら、暗黙の整数とする (HiGHS の implied integer と同じ考え)。`h` (HiGHS と同じ広い範囲) は含めない。
- 結果: assign1-5-8 の根の閉じ方 0.092 → 0.337 (HiGHS と同じ)。P58 + lcgproof 60 秒の秒の sgm 比 1T 0.998・4T 0.997。
- 1T で道筋が変わる問題: binkar10_1 (ノード 2081 → 2431)、neos-911970 (時間切れ → 最適)、assign1-5-8。
- 確かめ: check_default 全部一致 (基準は書き直さない)、cargo test、fuzz 1T・4T (highspy 1.16.1) 22 本と mip_fuzz_implint 1000 問 1T・4T はどれも bad 0。

## 2026-12-14: markshare 型を目的値の水準ごとの格子点の列挙で解く層 LATTICEK を既定に (`ENOMOTO_MIP_HNFPRE_LAT` の文字 `k`、印なしで入る。`=0`・`off` で前の形。HEAD5 の依頼・利用者の承認)

記録: analysis/latticek_20261211/README.md。
- 形 (`src/mip/latk.rs`): 行がすべて等式で、費用 0・有界の整数列と、費用の等しい ±1 の単一列 (スラック) だけの問題 (markshare 型) を行の形で判定する (閾値なし)。
  目的の水準 k = Σ s' = 0, 1, 2, … ごとに、スラックの分け方を全部試す。等式系は AHL の核の書き直し (LLL + BKZ-20)、特殊解は i128 の Bareiss の消去、
  格子点は箱を囲む球の中の Fincke–Pohst の列挙、葉は整数で厳密に確かめる。手間 (ticks) が時間の上限の半分を超えたら普通の解き方に戻る。
  見つけた解は元の問題で確かめる。層は 1 スレッド。
- 結果 (600 秒、種 1〜3): markshare_4_0 0.006 秒 (既定 1T 8.6〜12.9 秒)、markshare_5_0 0.037 秒 (既定 1T 時間切れ・4T 354〜411 秒)、
  markshare1 0.57〜0.64 秒・markshare2 2.2〜2.5 秒 (既定は 1T・4T とも時間切れ)。P58 で型に当たるのは markshare_4_0 だけ。
- 確かめ: check_default で markshare_4_0 のノード数が 342452 → 2815 に変わり、基準を書き直した (`=0` で前の基準と全部一致)。
  fuzz 1T・4T (highspy 1.16.1) と新しい fuzz_markshare.py (400 問、総当たり・HiGHS と突き合わせ) はどれも bad 0。
  cargo test は `ENOMOTO_MIP_PARHOLD=0` で回した (cmb の PARHOLD の止まりの件が直るまで)。

## 2026-12-14: memcap の使えるメモリの見積もりから返せるページキャッシュを引く (HEAD5 の依頼)

記録: analysis/memcap_cache_20261214。
- 穴: `memcap_limit` は「cgroup の上限 − 使用量」で、使用量 (v1 usage_in_bytes・v2 memory.current) にページキャッシュが入るので、
  ビルドや大きな mps を読んだ後は数 GB 低く見積もり、段階 3 で早く `memory_limit` にしていた。
- 直し: 上限のある各階層の「上限 − (使用量 − 返せるページキャッシュ)」の最小 (v1 `total_inactive_file`・v2 `inactive_file`、固定の数は足さない)。
  cgroup なしは今まで通り MemAvailable だけ。`mem2_budget` も同じ関数を使う。
- 前後: 上限 11 GB の子 cgroup にキャッシュ 4.4 GB を詰めた supportcase12 4T 200 秒で、見積もり 7716 MB → 9489 MB、
  `memory_limit` (37 秒で段階 3) → `time_limit` (暫定解 -7321.97 → -7370.15)。
- 過去の行: centralrnd の memory_limit 8 行 (見積もり 6.3〜6.7 GB) はこの穴、notsolved4t の 5 行 (10.0〜11.8 GB) も穴がなければ止まらなかった見込み。
  rel240d の `time_limit` で 600 秒より前に終わった 6 行も段階 3 の止まりと見られる。
- 確かめ: cargo test (単体の試し 3 本を足した)、check_default 全部一致、fuzz 1T・4T 22 本とも bad 0。

## 2026-12-14: DUAL_IMPLINT_MULTI の既定を 1h に (HiGHS と同じ範囲の暗黙の整数、HEAD5 の依頼・利用者の判断)

記録: analysis/cutgap_20261213 の 10.6・10.7 節。
- 中身: 双対側の暗黙の整数の判定に、HiGHS の `isImpliedInteger` の双対側と同じ範囲を足す (費用を問わず、列の入る全部の行の有限の両側の辺と
  係数の比が整数、ほかの列が (暗黙の) 整数、列の境界が整数なら暗黙の整数)。`=1` で前の既定、`=0`・`off` で全部切。
- 前後: P58 + lcgproof + assign1-5-8 の 69 問・60 秒で 1T 1.010 (解けた 51 / 51)・4T 0.989 (55 / 55)。この組では h でしか拾えない列が少なく中立。
- 確かめ: check_default 全部一致 (基準は書き直さない)、cargo test 1T・4T (PARHOLD=0)、fuzz 1T・4T 22 本と mip_fuzz_implint 3000 問 1T・4T はどれも bad 0。

## 2026-12-14: PRELCG `P` の探りの中の短い 0-1 行の列挙を、列の探りの手間の上限で回し、成果のない変わらない行は呼び出しをまたいで飛ばす (`ENOMOTO_MIP_PRBENUM` の既定を `bm` に、`=0`・`off` で前の形。利用者の決定・HEAD5 の依頼)

記録: analysis/presolvegap_20261213 の 2・5〜9 節。
- 件: cutgap の型 E (前処理の差) の net12 は、HiGHS の Enumeration 前処理が 0-1 だけの短い行の解を全部たどって 6 列を固定し、根の LP を
  68.40 → 128.29 に上げていた。当方にも同じ列挙 (`enumerate_rows`) があるが、既定では回り切らなかった。
  - `PRBSIMPLE` の `n` が `P` の探りの中の列挙を止める。
  - `ENUM_ADAPT` の `z` の途中の止めが 16 行で止める。
  - 決め手の行が当方の並びで 600 番より後ろ。
- 直し:
  - `b`: `P` の探りの中の列挙を `n` があっても回す。行の数・空振りの上限と途中の止め (`s`・`z`・`k`) は使わず、列の探りと同じ手間の上限 (`ProbeCap`) だけで止める。
  - `m`: 成果 (締め・同値な組) のなかった行の鍵 (固定されていない列と係数・固定された列の寄与・両辺) を求解の間覚え、次の呼び出しで飛ばす。
  - 新しい数は足していない。試作の `t` (Thompson 抽出) は採らず消した。
- 比べ (P58 + lcgproof の 69 問、種 1、60 秒、比は既定比。4T は JMEY の台):
  - `bm`: 1T 1.019 (7 節) / 1.008 (8 節)、4T 1.063 / 1.009。解けた数は同じか 1 問増える (bnatt500)。値の食い違い 0。
  - 根の LP が上がる問題: net12 68.40 → 128.29、beavma 172318.8 → 308731.2、mzzv42z (4T) −800 → −350。
  - 前処理の秒が延びる問題: mzzv42z 3〜6 秒、neos8 0.9〜1.5 秒、physiciansched6-2 0.5 秒前後、neos-3555904-turama 1.5〜3 秒。
- 確かめ: check_default 全部一致 (基準は書き直さない)、cargo test 542 件、fuzz 1T・4T 28 本とも bad 0 (highspy 1.16.1、analysis/presolvegap_20261213/fuzz.sh def)。

## 2026-12-14: 強分枝の子の LP を組の終わりを待たずに途切れなく解く (`ENOMOTO_MIP_PARSB` の既定を `1q` に、`=1` で q なしの前の形。利用者の決定・HEAD5 の依頼、方針「中立なら入れる」)

- 件: 4T の木の始めの 1 秒に遊びが残っていた (4 問の合計 17.8%)。根のノードの強分枝で、PARSB は候補の組 (空いたスレッドの数まで) の子を
  決まった割り振りで解き、組の全部が解けるまで主が待っていた (組の終わりの待ちと、割り振りの偏り)。
- 直し (`src/mip/solver.rs` の `ParsbPipe`): ノードの強分枝の間、作業のスレッドが空いた順に子を 1 つずつ取って解き続ける。主は候補に着くたびに、
  まだ取られていない子が作業のスレッドの数より少なければ次の信頼できない候補の子を足し、当てはめる候補の子だけを待つ (固定の数はない)。
  木の中では作業のスレッドを待っている木のスレッドの数までにし、子を取る前に今の数を見て手を返す。強分枝を終えたら止める合図を立て
  (解いている子の LP も打ち切る)、作業のスレッドを待つ。先に解いた結果を使う条件 (打ち切り値・境界・子の伝播の入力が逐次と同じ) は今の
  PARSB と同じ。PARSB は 2 スレッド以上でしか働かないので 1T の道筋は変わらない。`MipLp` に `'static` を足した。
- 比べ (analysis/lcgprimal_20261211 の 17 節):
  - 4 問 (4T 120 秒、def / POOLDON p / p + q): 木の始め 1 秒の遊び 18.5% / 15.8% / 11.8%、根のノードの強分枝 30n20b8 1.149 / 1.276 / 1.060 秒。
  - 最初の版 (90bbf5fc6、木の中で待っている木のスレッドの数 + 1 本、番号 0 は手を返さない) は P58 4T 60 秒で 1.064 [1.004, 1.128] (96 対) と遅かった。
  - 直した版 (7e5051bb8) は P58 4T 60 秒、種 1 (G6Uy) 1.020 [0.941, 1.105]、種 2 (FUGc、同じ台で def と並べて) 1.012 [0.916, 1.117]、
    合わせて 1.016 [0.954, 1.082] (96 対、中立)。解けた数は同じ、食い違い・crash・止まった行は 0。
- 確かめ (fe6a33c82、先端 7d049d8bc 以降に merge):
  - check_default は全部一致 (基準の問題は 1T なので道筋は変わらない)。
  - fuzz.sh の一式 (既定) は本当の 1T・4T で誤答 0、highspy 1.16.1。cargo test 542 本 (1T・4T)。
  - 確かめ付き `1qv` (先に解いた結果を逐次でも解いてビットで比べる) は fuzz 4T で誤答 0、MIPLIB 4 問で 199 個すべて一致。

## 2026-12-14: 試作 `ENOMOTO_MIP_LAZYPROBE` が印なしで入っていた件 (FKBv、Gsd6 の指摘)

- 試作 `ENOMOTO_MIP_LAZYPROBE` (src/mip/lazyprobe.rs、根の切除平面ループの中のプロービング) は既定で切のつもりだった。
  しかし `flags()` が `env_def!("ENOMOTO_MIP_LAZYPROBE", "0")` だった。`env_def!` は、環境変数が `0`・`off` に設定されたときだけ
  `None` を返し、未設定のときは既定の文字列を `Some("0")` で返す。そのため、印なしでも根のループで探りが走っていた。
- 影響した期間: 先端に入った 044a5d274 (初めのコミットは 194c300e1) から、直した 01133c0df まで。
  - この間の版でビルドした計測は、既定の道が変わっている。例: check_default の qnet1 のノード数が基準 6 → 16。
  - `ENOMOTO_MIP_LAZYPROBE=0` を付けて回したものは影響を受けない。
- 直し: `env_str!("ENOMOTO_MIP_LAZYPROBE").filter(|v| *v != "0" && *v != "off")` にした。
  直した後は check_default が全部一致する。
- 見つけ方: Gsd6 が check_default の qnet1 の食い違いから git bisect で特定した。
- 今後: 既定は切の試作では、`env_def!` の既定の文字列に `"0"` を書かない。未設定のとき切になることを check_default で確かめてから push する。

## 2026-12-14: 根のカットの選び方を、選び方の試しが決められないとき (根の LP が重くて試しを飛ばした・固定費用型のガード) は HiGHS の採点にする (`ENOMOTO_MIP_CUTSEL_HSCORE` の既定を `a` に、`=0`・`off` で前の形。利用者の決定・HEAD5 の依頼)

- 件: 型 Q の bab2 では、当方の表のカットが HiGHS と同じ程度に強いのに、1 本も選ばれていなかった。
  - 同じ集約行を当方の CMIR に通した効き目は、当方 0.0479・HiGHS 0.0424。
  - 当方の既定の採点 (違反量 ÷ ノルム) は、非零の多いカットを落とさない。そのため、選び方の上限の中で表のカットが他の族に負けていた。
  - HiGHS の採点 (違反量 ÷ (効いている非零の本数 × そのノルム)) を使う選び方の試し (`ENOMOTO_MIP_CUTSEL_PROBE`) は、根の LP が予算の半分を超えると飛ばされる。bab2 は根の LP が 48.6 秒、uccase9 は 12.7 秒で、どちらも飛ばされていた。
- 直し (src/mip/separation.rs の `cutsel_hscore`・`cutsel_hscore_force`): 外側の根で、試しがそのループの選び方を決めていない (`CUT_PROBE_CHOICE` が 0) か、固定費用型のガードにかかったときは、HiGHS の採点で選ぶ。試しが決めたときは今のまま。
- 根の伸び (1T・300 秒、def → a): bab2 +61 → +940、uccase9 +54 → +64。germanrr は試しが既に HiGHS の採点を選んでいて変わらない。
- 比べ (P58 + lcgproof、種 1・2、60 秒、138 組):
  - 1T: 0.988 [0.956, 1.013] (732f8109b)、0.985 [0.950, 1.010] (93a34d372、LAZYPROBE 入り)。解けた数は 1 問増える。
  - 4T (FpGQ の台、2b8c811f6): 0.999 [0.969, 1.029]、解けた数 110 対 110。
  - 本当の既定の版 (4f74f734b) の 1T の取り直し: 新しい既定 / 前の形 0.987 [0.954, 1.011]、解けた数 99 対 99。
- 比べた他の形 (消した):
  - b: 試しをやめて HiGHS の採点 1 つ。1T 1.034。
  - b+t: b に `TAB_HIGHS_RULES`。1T 1.060。
  - b′: 選ばれ方に依存する判定を伸び ÷ 秒・候補の割合に直した形。1T 1.059。
  - b′h: b′ に平行度 0.1・本数の上限なし・プールの選び直し。1T 1.068。
  - 負けたのは 10teams・neos859080・neos-827175・physiciansched6-2。HiGHS の採点は、密でも効く表のカットを落とし、その型では試しが既定の選び方を選んでいた。
  - 詳しくは analysis/worse_dual2_20261212 の 25〜28 節。
- 確かめ: check_default 全部一致 (基準は書き直さない)。fuzz.sh 1T・4T 22 本とも bad 0 (highspy 1.16.1)。cargo test は push_checked。
## 2026-12-14: 木の中の支配のカット (ROWSYMH の `g`) を既定に (`ENOMOTO_MIP_ROWSYMH` の既定を `g` に、`=0`・`off` で前の形。利用者の決定・HEAD5 の依頼)

記録: analysis/rowsymh_20261210 の 9 節 (正しさは 9.3、比べは 9.5、既定化は 9.6)。
- 中身:
  - 行だけの群 G_row (目的を消して検出した群) の元 τ について、木のノードの LP 解 x̂ が破る支配の不等式 cᵀ(x − τx) ≤ 0 を大域のカットとして入れ、解き直す (1 ノード 2 回まで、1 回 10 本まで)。
  - τx は実行可能なので、この不等式は全部の最適解で成り立つ (実行可能解の全部ではない)。札は支配 (Dom) で、カットのプール・スレッド間の共有・再スタートの持ち越し・サブ MIP の写しには入れない。再スタートの後は使わない。
- 結果 (4 台、同じ (問題, 種) は同じ台):
  - 破れのあった 5 問 600 秒: 時間の比 1T 1.036・4T 0.909、ノード比 1T 0.898・4T 0.732。misc07 は 1T・4T とも 1.2〜2.6 倍速い。supportcase40 の 4T 種 1 は g だけ解き終える。neos-4738912-atrato の 1T は 3 種のうち 2 種で遅い (139 → 時間切れ、174 → 383 秒)。
  - P58 60 秒: 時間の比 1T 0.987・4T 0.983 で中立。カットが出るのは misc07 と 10teams だけ。
- 確かめ: check_default は既定・`=0` とも全部一致。fuzz 1T・4T (highspy 1.16.1) は 15 本 × 2 とも bad 0 (REFBAD 1 は highspy の誤り)。目的だけ崩す対称性のファズも bad 0。cargo test が通る。
- 後の課題: atrato の 1T の遅れを、カットの成果 ÷ 手間で止める形で抑える。

## 2026-12-14: 試作 `ENOMOTO_MIP_NODELPTS` (ノードごとに LP の強さの段を Thompson sampling で選ぶ) を打ち切り、コードを消した (HEAD5 の依頼・利用者の方針)

記録: analysis/nodelpts_20261211 (3〜5 節)。
- 中身: 深さ 1 以上のノードごとに、段 0 (LP なしで分枝)・1 (LP だけ、木の分離なし)・2 (既定)・3 (強い分離) から 1 つを選ぶ試作。
  選び方は Thompson sampling で、利得の率 = (閉じた重み 0.5^depth × 界の伸び + 暫定解の改善) ÷ ticks。深さはガウス核で文脈にし、古い観測は時間で割り引く。
- 結果:
  - 全 4 段 (cpsatab 11 問 600 秒・P58 60 秒、1T・4T、種 1〜3): 既定に勝たない。P58 1T 1.074、4T 1.046。深い所で段 0 に寄り、LP の界で刈れずに遅くなった (noswot・neos5 など)。
  - 段 1・2 だけ (`=12`、9a60227a0、種 1〜3): P58 1T 0.996、4T 1.034、cpsatab 1T 1.019、4T 1.119。種 1 だけで見えた得 (0.970・0.976) は揺らぎだった。
  - lp を割合 0.5 で混ぜるだけの比べる腕も、P58 1T 1.014・4T 1.040。Thompson sampling の効き目は見えなかった。
- 消したもの: src/mip/nodelpts.rs と solver.rs の `nlt` 一式 (比べる用の `ENOMOTO_MIP_NODELPTS_FIX` も)。
- 戻すとき: 消す前の最後の版は 40c720cc0 (`git show 40c720cc0:src/mip/nodelpts.rs`)。または、消したコミット「NODELPTS の試作のコードを消す」を revert する。
- 残したもの (既定の道の直し、NODELPTS の fuzz で見つけた):
  - `branch_without_lp` で前のノードの強分岐の子の下界 (`last_sb`) を消す。
  - `ENOMOTO_MIP_ACTRECOMP`: 大きな項 (|項| > 1e-3·FEASTOL/ε) を外すとき、行の活動量を一から計算し直す。
- 確かめ: check_default 全部一致、cargo test (push_checked)。

## 2026-12-14: 変数の上下限の持ち上げとクリークでのまとめを既定にする (`ENOMOTO_MIP_VBLIFT` を既定 `lmg` で入れる (新)、`=0`・`off` で前の形。HEAD5 の依頼・利用者の決定)

記録: analysis/vblift_20261214/README.md (元の調べは analysis/waihi_20261211)。
- 穴: neos-4532248-waihi で、前処理の後の根の LP が 0.37 (HiGHS の前処理の後は 5)。big-M の行 `z − c y − c x ≥ −c` (83230 本) と、
  等式 `y = Σ x_i` から出る含意 x ≤ y を組み合わせる縮約 (HiGHS 1.16 の「Implied variable bound aggregation」、analysis/highsgap_20261214 の 3 位) がなかった。
- 中身 (`src/mip/vblift.rs`、前処理の係数の強化の直後):
  - `l`: 行の最小活動量から含意 x ≤ y (0-1 どうし) を集め、`≤` の行で y の係数 > 0・残りの最大活動量 ≤ b − a_y なら y の項を落とす (`z ≥ c x` に)。
  - `m`: 変数の下限の行 `z ≥ c_i x_i` を、1 本の行から見えるクリークごとに `z ≥ Σ c_i x_i` の 1 本にまとめる。
  - `g` (門、固定の数は使わない): まとめた行が無ければ書き換えを全部戻し、まとめに使われなかった `l` の書き換えも戻す。
  - どれも整数解を変えず、列の値も変えないので後処理は要らない。
- 効き目:
  - waihi: 根の LP 0.37 → 7.5 (VBLIFT の後に HiGHS の前処理をかけた値と同じ)。600 秒で解 98.9〜102.2 → 73.9 (1T)、65.5 → 61.6〜65.1 (4T)、下界 1.6〜3.7 → 7.5。
    根の LP は 9 → 70 秒に重くなる (まとめた行で LP そのものが重くなる。HiGHS で解いても 8 倍)。
  - 門のない形では gfd-schedulen180f7d50m30k18 が 6 回とも遅かった (4T で約 2 割) が、門で書き換えが全部戻り損が消えた (1T 103 → 99 秒、4T 157 → 145 秒)。
  - P58 + lcgproof の 101 問 × 1T・4T × 種 1・2、60 秒: 解けた数 1T 96 / 96・4T 113 / 114、両方解けた組の時間比 0.992・0.981。
    門が開くのは atlanta-ip だけで、一般の問題では中立。
- 確かめ:
  - 形を絞った fuzz (`fuzz_vbl.py`、y = Σ x・Σ x ≤ y・x ≤ y の 3 形、big-M の行、余りの項) 3000 件 × 1T・4T を、`1`・`lmg`・既定で、いずれも誤答 0。
  - 既存の fuzz 一式 (`fuzz.sh`、1T・4T) 誤答 0 (REFBAD は fuzz_tiny の種 134 だけ)。
  - check_default は全部一致 (6 問とも門が開かず、既定の道筋は変わらない)。cargo test 通過。

## 2026-12-14: 専用スレッドの区切りを木の手間の時計で止める (`ENOMOTO_MIP_LCGTCLK` の既定を `a` に、`=0`・`off` で前の形。利用者の決定・HEAD5 の依頼)

記録: analysis/lcgtclk_20261214 (経緯は analysis/linmir4t_20261214 の 6・7 節)。
- 前の形の穴: 専用スレッドの普通の区切りは、予算を「前の区切りの間の木の 0 番のスレッドの手間」で決め、止めるのは LCG 自身の手間で行っていた。
  2 つの時計の比の分だけ区切りが毎回縮むか伸び、LCG の数え方 (`LCGTKX`・`LINMIR_TICK`・重み) を直すたびに 4T の区切りが動いた
  (timtab1 4T で区切り 35〜1231 個、中央 0.4〜103 ms)。
- 直し: 区切りを止めるのも木の手間の進みにする。
  - `a` (既定) は、木のスレッドの手間の進みの平均で数える (0 番のスレッドが長い LP で止まっても進む)。
  - `t` は 0 番のスレッドの手間で数える。
  - 木のスレッドは `time_up` から求解ごとの受け渡し箱 (`lcgthread::Shared` の `Tclk`) に手間を書く。固定の数はない。
- 結果 (4T、P58 60 秒・lcgproof 300 秒、種 1・2): 前の形 / `a` の秒の比は、P58 0.986 [0.953, 1.019]、lcgproof 1.005 [0.945, 1.064]、
  全体 0.991 [0.962, 1.020] で中立。
  - 解けた数は同じ。区切りの数は前の形が 2.03 倍 (P58)。
  - timtab1 の区切りは、数え方によらず 90〜120 個・中央 18〜30 ms にそろった。
- 確かめ:
  - check_default 全部一致 (基準は書き直さない)。
  - cargo test。2 つの求解の箱が混ざらない試しと、同じプロセスで 4 スレッドの求解を 2 つ同時に回す試しを足した。
  - fuzz 1T・4T (既定)。11 種 × 1T・4T の 22 本とも bad 0 (tiny の REFBAD 1 は既知の種 134、HiGHS 側の誤り)。

## 2026-12-14: 試作 `ENOMOTO_MIP_ROOTHEUR_ALLOC` (B) と `ENOMOTO_MIP_SUBMIP_EARLY` (awsr) を打ち切り、コードを消した (HEAD5 の依頼・利用者の決定)

記録: analysis/rootheur_20261213 (README の 1〜7 節)。
- 中身:
  - ROOTHEUR_ALLOC (B): 外側の根の発見法の段で、腕の成果 ÷ 手間 (ticks) を見て回し、4T 以上では重い腕 (interior rounding・ダイビング 3 種) を空いたコアの手伝いに配って、決まった位置で受け取る。
  - SUBMIP_EARLY: 根のサブ MIP を空いたコアに前倒しで出す。a (段の始めに根の被約費用・LP face・RENS)、w (join の待ちの前に RINS)、
    s (SUBFIX の RENS ダイブのサブ MIP を並列に)、r (PARHOLD の保持をスレッドの終わりで下ろす)。空きの数は free_cores() から。
- 結果 (4T、種 1、600 秒):
  - B: P58 は解けた数が同じ 54 で、時間の相乗平均 19.41 → 19.76、主の積分 0.0038 → 0.0047。gapb 32 問も得なし。
    neos-1456979 の種 4 本は、主の積分が 4 本とも悪い。手伝いが解を見つけたのは全体で 1 回だけ。
  - 4 つの形 (既定・B・smr・B と smr) は、P58・gapb 32 問とも差が種 1 本の揺れの中。同じ版の既定どうしでも、台によって P58 は 19.4 と 17.7。
  - 遊び (14 問、種 2 本): 根の段の遊びは既定 30.5%・smr 31.9%・B と smr 28.0% で、種による揺れのほうが大きい。
    s が効くのは、主で順に解いていたサブ MIP が重い問題 (30n20b8 の SUBFIX のサブ MIP 5.7 秒) だけ。
- 消したもの: gapalloc.rs の `rootheur_alloc_on`・`RootHeurAlloc`・`submip_early`、fj.rs の `thread_hold`、
  solver.rs の手伝い (`RHA_STEPS`・rha_spawn) と前倒し (`sme_on`・`sme_room`・`sme_sync`、a・w の段)、heuristics.rs の文字 s。
- 戻すとき: 消したコミット eaf0cb40d を revert する。消す前の最後の版は 1c7ae75a6。
  試作を入れたコミットは 96cd80b0e・f9fe19f59・71e012991・16a16aca3・51ea231c4 (src の部分)。
- 残したもの: なし。この 5 つのコミットに既定の道を変える直しは入っていない。
- 確かめ:
  - check_default は、消す前 (1c7ae75a6)・消した後 (eaf0cb40d) とも全部一致。
  - 試作の印を付けた check_default と fuzz 1T・4T (bad 0) は、消す前に確かめた。
  - cargo test (push_checked、4T を含む) が通る。

## 2026-12-14: 試作 `ENOMOTO_MIP_FJLCG` の `v` (磨く・続けるの選びの統計を再スタートで引き継ぐ) のコードを消し、`u` は既定にしない (利用者の決定・HEAD5 の依頼)

記録: analysis/rrcpolish_20261213 の 8.1・8.2 節。
- 比べ (同じ台・同じ版、種 1・2、60 秒、RRCMORE なし): u だけ (FJLCG=`cu`) は既定 `c` に対して P58 1T で 1.172 [95% 区間 1.084, 1.267]、
  4T で 1.172 [1.087, 1.264]。最初の暫定解を必ず磨く固定の手間が短い問題で効く (drayage-25-23 は 2.8 → 17〜24 秒)。中立に当たらないので
  既定にしない。前の muc (RRCMORE + u、600 秒) が def と並んだのは 600 秒で固定の手間が薄まるため (RRCMORE 単独は 1T で 1.002 [0.985, 1.019])。
- `v` は 4T の lcgproof で u より悪かった (1.154 対 0.948)。消したもの: fjlcg.rs の `SEL_CARRY`・`PolishSel::for_solver`・`PolishSel::carry`、
  solver.rs の再スタートの前の `carry` の呼び出し。`u` のコードは残す (消すかは利用者に聞く)。
- 確かめ: check_default 全部一致 (v は既定の道を通らない)、cargo test (push_checked、4T を含む)。
## 2026-12-14: 根のカットの選び方の HiGHS の採点を、既定の採点との合併にする (`ENOMOTO_MIP_CUTSEL_HSCORE` の既定を `a` から `au` に、`=a` で合併なし、`=0`・`off` で前の形。利用者の判断・HEAD5 の依頼)

- 件: a (同じ日の上の項) は、密でも効くカットを落とし、根の LP が重く選び方の試しを飛ばす doon・sing326 で根が下がった (閉じ方 doon 0.10 → 0.00、sing326 0.49 → 0.34)。
- 直し (src/mip/separation.rs の `cutsel_hscore_union`): a で HiGHS の採点に切り替わるラウンドで、HiGHS の採点で選んだ列と既定の採点で選んだ列を上位から交互に 1 本ずつ採る。同じカットと、既に採ったカットとの平行度が a の上限 (`ENOMOTO_T_CUTSEL_HIGHS_MAXPAR`) を超えるものは飛ばす。本数の上限は a と同じ。新しい固定の数は置かない。
- 根 (1T・根だけ・300 秒、閉じ方、前の形 → a → au): uccase9 0.28 → 0.37 → 0.38、bab2 0.56 → 0.61 → 0.62、doon 0.10 → 0.00 → 0.10、sing326 0.49 → 0.34 → 0.42。
- 比べ (P58 + lcgproof、種 1・2、60 秒、138 組、5c9c5620f、au / a):
  - 1T: 1.003 [0.984, 1.020]、解けた数 97 対 97。
  - 4T (FpGQ の台): 1.019 [0.984, 1.056]、解けた数 109 対 110 (mzzv42z 種 1 が 16.8 → 60 秒で時間切れ)。
  - どちらも区間が 1 をまたぐ。詳しくは analysis/worse_dual2_20261212 の 30 節。
- 確かめ: check_default 全部一致 (基準は書き直さない)。fuzz.sh 1T・4T 22 本とも bad 0 (highspy 1.16.1、4T の symrestart は時間の上限で切れたので単独で回し直した)。cargo test は push_checked。


## 2026-12-14: 試作 `ENOMOTO_MIP_FJLCG` の `u` (磨く・続けるの選びで、観測のない磨く腕を先に試す) のコードも消した (利用者の判断・HEAD5 の依頼)

記録: analysis/rrcpolish_20261213 の 8.2 節。
- 消した理由: RRCMORE なしの c 対 cu が P58 1T・4T (60 秒、種 1・2) とも 1.172 倍 (95% 区間は 1T [1.084, 1.267]、4T [1.087, 1.264])。
  最初の暫定解を必ず 1 回磨く固定の手間が短く解ける問題で効く。600 秒でも def と並ぶだけ (8.1 節)。
- 消したもの: fjlcg.rs の `PolishSel::pick` の `u` の分岐 (観測のない磨く腕を先に) と、`polish_select` の `has('u')`。`t` (PolishSel) は残す。
  `FJLCG=cu` などを渡すと、`u` の文字は無視される (`c` と同じ)。
- 戻すとき: 消したコミット (この項のコミット) と、v を消した d97f0862c の中の fjlcg.rs・solver.rs の変更を revert する。u・v を入れた版は be0203445。
- 確かめ: check_default 全部一致 (u は既定の道を通らない)、cargo test (push_checked、4T を含む)。

## 2026-12-14: ALNS-CP に近傍 crossover・dins を足し、試しの段を巡回にする (`ENOMOTO_MIP_ALNS_ARMS` を既定 `cd` に、`=0`・`off` で前の形。利用者の決定・HEAD5 の依頼)

記録: analysis/alnsarm_20261213/README.md (§3 は 5 本の全部入り `cdlpm`、§4 は `cd` の測り直し)。
- 中身:
  - ALNS-CP の近傍 (rins・random・graph) に、以前の木の大近傍探索の腕にあった近傍を ALNS-CP の形で足す。
    - `crossover` (7 番): 暫定解と解のプールの 2 解で値のそろわない整数列を先に外す。
    - `dins` (8 番): 暫定解と LP 解の差の大きい整数列を外し、暫定解 ± max(差, 1) に締める。
    - 外す数は、ほかと同じく ⌈d × 動ける整数列の数⌉。d と UCB の状態は近傍ごとに持つ。
  - 試しの段 (呼んだ回数が 10 回以下で UCB が ∞ の腕) を、番号順に 11 回ずつではなく、呼んだ回数の少ない腕から 1 回ずつの巡回にする
    (FinV の 684ef7edb。`ENOMOTO_MIP_ALNS_ARMS` を使うときだけ)。
  - 文字 `m` (mutation) と `k` (LCGNBR) は試作のまま残す (既定に入れない)。
- 経緯:
  - 5 本の全部入り `cdlpm` (90 問 × 1T/4T × 600・60 秒) は 1T で悪く、4T で五分だった。
  - local branching・proximity は約 3000 回呼んで改善 2 回だったので、コードを消した (45bb97c5d)。
- 効き目 (前回 600 秒で新しい腕が呼ばれた 55 組、600 秒):

  | 種 | スレッド | cd が良い | cd が悪い | 同じ | PI 合計 (def / cd) |
  |---|---|---|---|---|---|
  | 1・2 の和 | 1T | 18 | 13 | 11 | 2545 / 2518 |
  | 1・2 の和 | 4T | 20 | 12 | 11 | 2734 / 2814 |

  - 勝ち負けは cd に少し良く、PI はほぼ同じ。符号検定では 1T p ≈ 0.47、4T p ≈ 0.22 で、はっきりした差ではない。
  - 種 1 と種 2 で同じ向きになった組は、cd が良い組 (1T 5・4T 5) のほうが、悪い組 (1T 2・4T 2) より多い。
  - 両方 optimal の時間は、種によって向きが変わる。
- 確かめ:
  - check_default: mik-250-20-75-4 のノード数が 11421 → 8713 に変わった (目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。
    `ENOMOTO_MIP_ALNS_ARMS=0` では前の基準と全部一致する。
  - fuzz 一式 (`analysis/alnsarm_20261213/fuzz.sh cd`、1T・4T): 誤答 0 (REFBAD は fuzz_tiny の種 134 だけ)。
    - fuzz_symrestart 1T の合計時間は 2607 秒で、`=0` (639 秒) より長かった。ほぼ全部が問題 44 の 1 問による
      (cd 2181 秒・217 万ノード、`=0` 297 秒・39 万ノード。ほかの 43 問は両方 24 秒)。
    - 問題 44 を乱数の種 2・3 で解くと、cd が速かった (種 2: 256 / 279 秒、種 3: 15 / 26 秒、cd / `=0`)。種 0 での遅さは探索の道筋の当たり外れで、cd の一様な遅さではない。
  - cargo test は push_checked で通った (4T を含む)。
- 戻すとき: `ENOMOTO_MIP_ALNS_ARMS=0`。既定の値は `src/mip/alns_cp.rs` の `arms_val`。

## 2026-12-18: MCF の網の検出が求解の期限を見る (savsched1 が時間の上限を越える件、HEAD5 の依頼)

- 原因: 根のカットの 0 周目の MCF の網の検出 (`mcf::extract_flow`) が期限を見ず、savsched1 で約 40 秒かかっていた。
  そのため 1T 種 2 が 637 秒、4T 種 2 hg が 644 秒で終わっていた (上限 600 秒)。
- 直し: `extract_flow` の各回の頭で期限と止める合図を見て、過ぎていたら fail "deadline" で網なしを返す。
  この結果は控えない。期限の中で終わる問題の道筋は変わらない。新しい固定の数はない。
- 診断: LCG の専用スレッドを止めるのに 1 秒より長く待ったら、ログに待った秒と段を出す。
  4T 種 3 bg の 711 秒 (原因 B) を捕まえるためで、調べている途中。
- 確かめ: check_default は全部一致。fuzz_def.sh の 1T・4T は bad 0 で、既知の REFBAD 1 件だけ。
- 詳しくは `analysis/rowsymh_20261210/README.md` §11。

## 2026-12-18: 試作 `ENOMOTO_MIP_SUBLCG` (サブ MIP の前段の LCG) を打ち切り、コードを消した (HEAD5 の依頼・利用者の方針「不要な仕組みは消す」)

記録: analysis/sublcg_20261211・sublcg3_20261212・sublcg4_20261213 (「結果」の節)。
- 中身: RINS・RENS・ALNS などのサブ MIP の前に、固定・境界を仮定として LCG の定義域に置く前段。`1` は探索と修理つき、`p` は伝播だけ
  (矛盾なら近傍を捨て、矛盾しなければ締めた境界と 0-1 の節の行をサブ MIP に渡す)、`x` は共通の入口 `solve_submip_problem` を通る全部に付ける。
- 結果 (sublcg4、36 分担・1032 行、4 台、種 1・2):
  - 解探しの組 56 問 4T 600 秒: PI 平均 def 0.4504、slc (`1`) 0.4600、slp (`xp`) 0.4505 (勝ち/負け 39/50)。
  - P58 60 秒: slp/def の時間比 1T 1.036 [0.977, 1.098]、4T 0.980 [0.939, 1.023]。slc も区別できない。
  - サブ MIP の中の LP の手間 (1 回あたりの反復) は RENS・ALNS rins・locks・clique で 1〜5 割減るだけ、ALNS random・graph (解探しの組) では増えた。
    締めのうち LCG の節からしか出ないものは ALNS で 5〜10%。大きな問題では前段そのものの秒が減った LP の秒を上回った。
- 消したもの: src/mip/sublcg.rs 一式 (`ENOMOTO_MIP_SUBLCG`・`_CHECK`・`_DIAG` (b・w・v)・`ENOMOTO_MIP_SUBMIP_STAT` の数え)、入口の前段と数え、
  `Solver::sublcg`・`submip_front`、`LAST_SUB`、lp_api の `LP_TALLY`、conflict_pool の `since_with`、GAPALLOC の `f` (腕 7「前段つき大近傍探索」。
  腕の枠は 8 のままで 7 は空き。`f` を付けない設定の動きは変わらない)。
- 戻すとき: 消す前の最後の版は bd4566ac9 (`git show bd4566ac9:src/mip/sublcg.rs`)。または、この項のコミット「SUBLCG の試作のコードを消す」を revert する。
- 残したもの:
  - FJ のスレッドに止めの合図 (`HOLD_STOP`) を渡す直し (ac1293e4c。SUBLCG の 4T の fuzz の種 77 で見つけた PARHOLD の止まり)。
  - analysis/sublcg_20261211/fuzz.sh の `TS` (回す並びの指定)。
  - 固定してサブ MIP を解くヒューリスティクスの一覧 (analysis/sublcg4_20261213/README.md)。
- 確かめ: check_default 全部一致、push_checked。

## 2026-12-18: 集約した結びつきの行を分けたカットを根で足す IBAGG を既定に (`ENOMOTO_MIP_IBAGG`、印なしで入る。`=0`・`off` で前の形。HEAD5 の依頼・利用者の判断)

記録: analysis/typegap_20261214/README.md の 3.3.1・3.3.2・3.3.4 節。
- 形 (`src/mip/ibagg.rs`):
  - 行の形の一致だけで型を決める (閾値なし)。0-1 列がちょうど 1 本 (y)、一般整数なしで、残りが同じ向きの連続列の行 Σ a_i x_i ≤ M·y + b。
  - これを列ごとの x_k ≤ b_k + (u_k − b_k)·y に分ける。u_k は列の上限、y = 1 の値、ほかの行から出る上限の最小。列の上限が無限でも作れる。
  - 根で LP 解が破るものだけを、implied bound カットと同じく選びを通さずに足す。
- 狙い: neos-848589 (施設配置) では x の列の上限が無限で、implied bound のカットが 1 本も作られず、根が 1824 で止まっていた (HiGHS 2347)。
- 結果:
  - neos-848589 の根 (1T・300 秒): 1824 → 1940。根の時間の上限を外すと 2349 で、HiGHS と並ぶ。
    - 上限の中で止まる残りの元は、効かない経路の集約の手間 (99 秒で伸び 2.8%)。族ごとの伸び ÷ 手間で止める形は、記録に残すだけにした。
  - P58 ∪ lcgproof の 69 問 (60 秒、種 1・2、目的値の食い違い 0):
    - 時間の比 (IBAGG / 既定) は 1T 0.992・1.003、4T 1.036・0.968 で、中立。
    - 型に当たる問題は 19 問。
- 確かめ:
  - check_default: 6 問とも基準と一致 (exp-1-500-5-5・qnet1 は型に当たるが道筋は変わらない)。基準は書き直していない。
  - fuzz 一式 (`analysis/typegap_20261214/fuzz_ibagg.sh def`、印なしの既定、本当の 1T・4T、highspy 1.16.1): 1T・4T とも全組 bad 0 (tiny の REFBAD 1 は既知の HiGHS 側。施設配置 facility 1000 問 1T・4T とも bad 0 refbad 0 (optimal 766・infeasible 234))。cargo test 544 passed
  - cargo test は push_checked で通った (4T を含む)。
- 戻すとき: `ENOMOTO_MIP_IBAGG=0`。

## 2026-12-18: LCG の専用スレッドの根の段の休み (`i`) が、止める合図と求解の期限で起きる (savsched1 が時間の上限を越える件の原因 B、HEAD5 の承認)

- 原因: 既定の `ENOMOTO_MIP_LCGTHREAD=efizow` の `i` では、根の段でほかのスレッドがコアを全部使っている間、
  LCG のスレッドが前の区切りの秒だけ `sleep` していた。
  savsched1 では 1 区切りが 132 秒かかり、その後の眠りが合図を見なかった。
  そのため 4T 種 3 bg の求解の終わりが約 110 秒遅れた (708 秒・714 秒)。gdb で眠りの中にいるのを確かめた。
- 直し: `park_timeout(min(前の区切りの秒, 期限までの残り))` にし、`stop_join` で join の前に `unpark` する。
  期限の前の眠りの長さは変わらない。
- 結果: 直した版の 4T 種 3 bg は 603.8 秒・608.3 秒で、待ちはなかった。
- 確かめ: check_default は全部一致。fuzz_def.sh の 1T・4T は bad 0 で、既知の REFBAD 1 件だけ。
- 詳しくは `analysis/rowsymh_20261210/README.md` §11.3。

## 2026-12-18: 集合詰めの行による持ち上げを min-max の形の行だけ既定で入れる (`ENOMOTO_MIP_LIFTSPP` を既定 `m` に、`=0`・`off` で前の形。利用者の判断・HEAD5 の依頼)

記録: analysis/typegap_20261214/README.md (3.2.4・3.2.8・3.2.9 節)。
- 中身: `LIFTSPP` (プロービングの含意と集合詰めの行で行に列を足す持ち上げ。HiGHS の前処理の持ち上げに当たる) を、z ≥ Σ a x の形の行
  (片側の行で連続列がちょうど 1 本・係数の向きが z ≥ …、残りが全部 0-1 で係数が正) だけに当てる。型の判定は行の形の一致だけで、数の閾値はない。
- 効き目: toguru の根の LP 1121.0 → 1483.7 (HiGHS と同じ)、1T 300 秒で下界 1129.5 → 1503.8・解 1907.1 → 1652.8 (最適 1613.04)。
  turia・niemur・germanrr では根の LP は変わらない。
- 損の確かめ (FpGQ、版 c8b7aa73c、P58 + lcgproof の 69 問、60 秒、時間の比の幾何平均): 1T 種 1 1.018・種 2 0.982、4T 種 1 1.004・種 2 0.997
  (種 1・2 合わせて 1T 1.000、4T 1.000)。解けた数は減らない。全部の行に当てる `=1` は P58 で 1T 1.116・4T 1.082 の損だった (worse_dual3 の 4 節)。
- 確かめ: check_default 全部一致、fuzz 1T・4T 全部 bad 0、cargo test 544 passed。
- 戻すとき: `ENOMOTO_MIP_LIFTSPP=0`。既定の値は `src/mip/liftspp.rs` の `on`・`minmax_only`。

## 2026-12-18: 試作 `ENOMOTO_MIP_FACLNS` (施設配置の開閉の手、ALNS-CP の近傍 11 番) を打ち切り、コードを消した (HEAD5 の指示・利用者の方針「不要な仕組みは消す」)

記録: analysis/structheur_20261218/faclns/README.md。
- 中身: 構造を使う解探しの優先順 4。暫定解の施設 (変数上限の行か IBAGG の型の行で 2 本以上の列を縛る 0-1 列) に add / drop / swap の 1 手を加えて固定し、
  まわりの整数列を難しさ d で外したサブ MIP。入るかは型の部品 `structype` の施設配置の割合で決めた。
- 結果 (種 1、300 秒):
  - 施設の近傍は map10 (1T・4T)・momentum1 (4T) で 38 回呼ばれ、改善 0。同じ回で、ほかの近傍は改善している。
  - 当たる 5 問のうち neos-848589・irish-electricity・neos-5104907-jarama では、ALNS-CP がそもそも回らない (根が終わらないか、暫定解がない)。
  - 施設を全部開く出発点は、5 問とも施設の数の行 (Σy = p・≤ p) があって実行不能。
- 消したもの: src/mip/faclns.rs、`Solver::faclns`、ALNS-CP の 11 番の入口。11 番は空き番号として残した (名前 `unused11`、NARM は 13 のまま)。
- 戻すとき: 消す前の最後の版は 847d555aa。または、コミット「FACLNS の試作のコードを消す」を revert する。
- 確かめ: check_default 全部一致、push_checked。


## 2026-12-18: メモリの見張り (MEMCAP) で、木の写しを起こす前に数を絞り、段 3 では従の木スレッドから退く (neos-848589 の 4T の memory_limit、HEAD5 の指示)

- 起き方: 以前の 4T の 9 行のうち 8 行は、4 本の木が始まって 3〜120 秒で memory_limit になった。
  木の開始で LP の写しが 1 本 約 0.6 GB 増える。memguard の上限 (cgroup か MemTotal) は MEMCAP の上限より大きく、写しの数を絞らなかった。
- 直し (a): 木の開始で、段 2 の境 (上限の 0.8) までの空きを写しの見込み (`est_copy`) で割り、起こす写しをその数までに絞る。
- 直し (b): 段 3 で、従の木スレッドは手元のノードを共有の列に返して退く (`idle` は増やさない)。
  主は、従がみな終わって見張りが 2 回読み直すまで待ち、それでも段 3 なら止まる。
- `MEMCAP_STOPPED` (外の状態を memory_limit にする印) は主の木の停止だけで立てる。サブ MIP や従の停止では立てない。
- 結果: MEMCAP_MB=8000 の neos-848589 4T は、写しを 3 本から 1 本に絞って 2 本の木で 603.0 秒の TimeLimit になった。
  (b) は gen-ip002 4T (MEMCAP_MB=167) で従 3 本が退き、主 1 本で 90 秒の TimeLimit まで続いた。
- 確かめ: check_default は全部一致。fuzz_def.sh の 1T・4T は bad 0 で、既知の REFBAD 1 件だけ。
- 詳しくは `analysis/rowsymh_20261210/README.md` §12。

## 2026-12-18: 選び方の試しの後に分離の選び方・適応の状態を全部戻す (`ENOMOTO_MIP_CUTSEL_PROBE_ALLBACK` を既定 `s` に、`=0`・`off` で前の形。利用者の判断・HEAD5 の依頼)

記録: analysis/sepstate_20261214/README.md の 9 節。
- 形 (`src/mip/separation.rs` の `probe_allback`・`probe_all_save`・`probe_all_load`):
  - 根の選び方の試し (`ENOMOTO_MIP_CUTSEL_PROBE`) は、終わった後に一部の値しか戻していなかった (選びの値・乱数・tableau の記憶・面の頂点の勘定・LP の反復)。
    `sl`・`sep_adapt`・`cutpar_*`・`sep_pass`・`path_offset` などは、試しの中で動いたまま残っていた。
  - 既定 `s` では、試しの前に `SepState` をまるごと写し、終わりにそれに戻す。KEEP で勝った側に戻すとき (`probe_restore`・resume) は、その側の終わりの状態をまるごと使う。
  - `st` (統計の `SepStats` も戻す) は試作のまま。thread_local に置いた状態は戻さない。
- 結果 (P58、1T、種 1、60 秒):
  - `s` は 43 問が def と一致した (ノード数まで同じ)。違ったのは 60 秒ぎりぎりの timtab1 だけ (def は 56.4 秒で最適、`s` は時間切れ)。解けた数は 44 → 43。
  - `st` は道筋を変え、悪くした (mas76 のノード 51537 → 93227、pk1・qiu・timtab1 が時間切れ)。統計の中に判断に使う値が混じっていたため。これは段 2d-1 で状態の側に移す。
  - ねらいは保守性で、試しの副作用が残る道を閉じること。速さの上の得は見えない。
- 確かめ:
  - check_default: 全部一致 (基準は書き直していない)。
  - fuzz 一式 (`analysis/earlyheur_20261213/fuzz.sh`、1T・4T、highspy 1.16.1): 22 本とも bad 0 (tiny の REFBAD 134 は既知の HiGHS 側)。
  - cargo test は push_checked で通った (4T を含む)。
- 戻すとき: `ENOMOTO_MIP_CUTSEL_PROBE_ALLBACK=0`。

## 2026-12-18: 試作 `ENOMOTO_MIP_RRCMORE` (根の被約費用のサブ MIP を、下界か暫定値が良くなっている間ノード上限を延ばして続ける) のコードを消した (利用者の判断「不要な仕組みは消す」・HEAD5 の依頼)

記録: analysis/rrcpolish_20261213 の 8.2 節。
- 消した理由: 既定の `c` と比べて得が見えず、そもそもほとんど動かない。
  - P58 1T 60 秒の cm/c は 1.002 [0.985, 1.019]、4T は 0.971 [0.937, 1.007]、lcgproof 4T 300 秒は 1.044 [0.896, 1.217]。
    gapb 32 問 4T 300 秒 (種 1・2) は良 18・悪 21・同じ 21 で、悪い側 (jarama・trento1・brazil3・milo) はログで見ると RRCMORE が動いておらず、4T の揺れ。
  - P58 と gapb の 90 問を 1T 300 秒・種 1・LOG で数えると、RRCMORE の行が出たのは 2 問だけ。続けたのは neos-860300 の 1 問 (3 回、解は見つからず)。
    そこでも c と同じ最適 3201 (根、節点 1) で、時間は c 24.5 秒・cm 27.4 秒。neos-1456979 は 250 節点で止めて c と同じ結果。
  - 「成果 ÷ 手間」で続けを決める直しは、効く所が無いので作らない。
- 消したもの: heuristics.rs の `rrc_more`・`RRC_EXT` と `root_reduced_cost_inner` での立て下ろし、solver.rs の `MipParams::node_ext`、
  `rrc_ck`・`rrc_nosol`、`rrc_nosol_continue`、ノード上限での延長。`ENOMOTO_MIP_RRCMORE` を渡しても何も起きない。
- 戻すとき: この項のコミットを revert する。RRCMORE を入れたのは ad0920532。
- 確かめ: check_default 全部一致 (RRCMORE は既定の道を通らない。analysis/rrcpolish_20261213/check/check_default_rrcmore_removed.out)、cargo test (push_checked、4T を含む)。

## 2026-12-18: ビンパッキングの形の 3 つの手を既定に (`ENOMOTO_MIP_BINPACK`・`ENOMOTO_MIP_ALNS_ARMS` の `p`・`ENOMOTO_MIP_FJLCG` の `f`。利用者の判断・HEAD5 の依頼)

記録: analysis/structheur_20261218/binpack.md。
- 形 (`src/mip/binpack.rs`):
  - 品目の行 (0-1 列で係数 1 の等式 Σ x = 1) と、箱の容量行 (Σ a_i x_i − C y ≤ r) を見つける。
  - 型の割合 ([`structype`] の knap・assign) のどちらかが 0 の問題では探さない。
- 3 つの手:
  - 根のヒューリスティクス `binpack`: FFD・BFD・部分和 DP で作り、暫定解を DP で直す。
  - ALNS-CP の近傍 17 `packdp`: サブ MIP を使わず、DP で直した解をそのまま渡す。
  - FJLCG の腕 6 `BINPACK`: 初めの 1 回は作り、その後はスレッドの最良の解から直す。
- 結果 (supportcase18。rel240d の 600 秒は 1T 51・4T 50、HiGHS 49、下界 48):
  - 1T 60 秒で根の binpack を入れると、0.94 秒で 49 (既定は 7 秒で 50)。
  - 4T 60 秒で腕 6 を入れると、2.2 秒で最適 48 を証明 (既定は時間切れで 50)。
- 当たる範囲: 240 問のうち検出が当たるのは 21 問。詰め込みの列の割合が 0.5 を超えるのは supportcase18・neos-4413714-turia・csched008 の 3 問だけ。
  - turia と csched008 では、60 秒の範囲で効き目は見えない。
  - P58 ∪ lcgproof には当たる問題がない。600 秒の比べは要らないとの判断 (HEAD5 経由の利用者)。
- 確かめ:
  - check_default: 6 問とも基準と一致 (当たる問題がない)。基準は書き直していない。
  - fuzz 一式 (`analysis/earlyheur_20261213/fuzz.sh`、印なしの既定、本当の 1T・4T、highspy 1.16.1): 1T・4T とも 22 組すべて bad 0 (tiny の REFBAD 1 は既知の HiGHS 側の 134 番)。
  - 詰め込みの fuzz (`scripts/mip_fuzz_binpack.py` 2000 問、印なしの既定): 1T・4T とも bad 0 (optimal 1395・infeasible 605)。
  - cargo test は push_checked で通った (4T を含む)。
- 戻すとき: `ENOMOTO_MIP_BINPACK=0`・`ENOMOTO_MIP_ALNS_ARMS=cd`・`ENOMOTO_MIP_FJLCG=c` (どれか 1 つだけでも戻せる)。

## 2026-12-19: 集約の長さ 2 の扱い (`ENOMOTO_AGG_SIZE2`) と活動値の補償和 (`ENOMOTO_MIP_ACTCOMP`) を既定に (`=0`・`off` で前の形。利用者の判断・HEAD5 の依頼)

記録: analysis/typegap_20261214/README.md の 3.2.7・3.2.10〜3.2.12 節。
- 形:
  - `ENOMOTO_AGG_SIZE2` (`src/presolve/aggregator.rs` の `size2_on`): 集約でピボットの行か列の長さが 2 なら、ピボットの比を見ずに消す (HiGHS の `aggregator` と同じ)。
  - `ENOMOTO_MIP_ACTCOMP` (`src/mip/domain.rs` の `actcomp_on`): 行の活動値の最小・最大を two-sum の補償和で持ち、丸めの溜まりを打ち消す。`ACTRECOMP` (定期的な全部の計算し直し) は通らない。
  - `ENOMOTO_MIP_FJ_FRESH` は試作のまま (既定は切)。
- 結果 (typegap の plan_ab の 69 問、60 秒、種 1・2、時間の比は td に対する幾何平均):
  - 二つを合わせた ts と td の時間の比は、1T で 1.022・1.023、4T で 0.971・1.004。解けた数 (4 本の和) は td 204、ts 205。
  - 1T で別々に測ると、SIZE2 (tz) は 0.976・0.973、ACTCOMP (tc) は 1.003・1.007。
    同じ道筋の組の比は、同じ並びの 3 回で ts 1.027・tz 0.971・tc 0.987 と振れていて、1T の遅れは台の揺れの中。
  - 前処理の後の問題が変わったのは 12 組で、どれも ACTCOMP の丸めによるもの。SIZE2 はこの集合の前処理の後の問題を変えない。
- 確かめ:
  - check_default: 全部一致 (基準は書き直していない)。
  - fuzz 一式 (`analysis/earlyheur_20261213/fuzz.sh`、1T・4T、highspy 1.16.1): 22 本とも bad 0 (tiny の REFBAD 134 は既知の HiGHS 側)。
  - cargo test は push_checked で通した (4T を含む)。
- 戻すとき: `ENOMOTO_AGG_SIZE2=0`・`ENOMOTO_MIP_ACTCOMP=0`。

## 2026-12-24: 版 0.3.2。誤った答えを返す不具合の直し 6 つ (0.3.1 にこの直しだけを入れた版)

記録: 作業ブランチの analysis/infeas_20261224/README.md の 8 節と backport_031.md (直し 1・2 は作業ブランチの 3c077e28b・2484c1c83)、
analysis/wrongans_20261224/README.md (直し 3・4、8be29760b)、analysis/interior_20261224/README.md (直し 5、49348084c・aa2738d3d・e9d8d1004)。
版ごとの誤答の一覧は analysis/infeas_20261224/release032/wrong031.md。
- 直し 1: 同じプロセスで続けて解くと、前の問題の情報が次の問題に残り、誤答することがあった。
  - 整数の等式から作った合同式の表と、目的値の格子を、別の問題にもそのまま使っていた (合同式の表は 2026-11-07、目的の格子は 2026-12-03 から)。
  - 求解の始めに表を消す。使う前には、もとの前提 (等式・右辺・整数性・固定値・目的) がいまの問題で成り立つかも確かめる (`src/mip/hnf.rs` の `Premises`)。
  - 続けて解く fuzz (1T) の誤答: 0.3.1 は 1800 求解で 6、直した後は 1200 求解で 0。
- 直し 2: 実行可能な問題を「実行不能」と答えることがあった (2026-10-22 から)。
  - 前処理で幅のごく小さい列を固定するとき、固定済みの列の項を右辺に入れずに、行の余裕を測っていた。
  - 右辺へ移してから測る (`src/mip/mod.rs` の `fix_tiny_width_columns`)。
  - さらに、前処理が元の問題で確かめた解を持っているのに実行不能と出たときは、前処理なしで解き直す。
  - 実行可能な点から作った問題の fuzz (fuzz_corr、1T) の誤答: 0.3.1 は 4000 問で 3、直した後は 0。
- 直し 3: 平行でない 2 本の行を 1 本にまとめ、行をゆるめて誤答することがあった。
  - 係数の比が 9.2e6 を越えると、比を整数に直した鍵が最大値に張り付いていた (`src/mip/mod.rs` の `merge_parallel_rows`)。
  - 例: big-M の fuzz の種 8012 (正しい値 65 に対し 71 を「最適」と返した)。
- 直し 4: 独立な部分に分けて解くとき、部分ごとの許容が粗すぎて、最適でない解を「最適」と返すことがあった。
  - 目的値の定数やほかの部分の値と打ち消し合う前の大きさで、許容を測っていた (`src/mip/compsplit.rs`)。
  - 例: 広い係数の fuzz の種 5155 (正しい値 194.1 に対し 235.9)。`ENOMOTO_MIP_COMPSCALE=0` で前の形。
- 直し 5: LP を `lp_solver="interior"` で解くと、解があるのに「実行不能」と答えることが多かった。既定の解き方 (`auto`) には関係しない。
  - 収束しなかったときに、残差の大小で「実行不能」「非有界」を推測していた。証明の判定の符号も逆だった。
  - 内点法が答えるのは「最適」だけにし、その点が元の行・境界を守ることも確かめる。ほかは単体法で解く (`src/interior_point.rs`・`src/solver.rs`)。
  - 前処理が目的関数に移す大きな定数のせいで、終わりの判定が甘くなり、目的値がずれることもあった。元の目的値に対しても誤差を確かめる。
  - Netlib 93 問 (1T) の誤答: 0.3.1 は 59、直した後は 0。
- 直し 6: 複数スレッドで、木の途中から解き直した後に、正しい解を捨てて誤答することがあった。
  - 解き直しで出た解を、元の問題では成り立たない低い値のまま、先に見つけた解と比べていた。元の問題で値を確かめてから比べる (`src/mip/solver.rs`)。
  - 例: 係数のとても小さい fuzz (fuzz_smallcoef) の種 1111 (正しい値 −12.999 に対し 99981)。2T・4T とも、切で 40 回中 38 回が誤答、入で 0 回。
    `ENOMOTO_T_MIP_ORIGCHK_RST=0` で前の形。
- まだ残る型: 係数がとても小さい問題や、係数の大きさの幅が広い問題では、解があるのに「実行不能」と答えることがある。最適でない値を返すことも少しある。
  - fuzz_smallcoef の 2000 問で、有理数だけの計算で確かめた本当の誤りは、1T が 7 (0.3.1 は 8)、4T が 8 (0.3.1 も 8)。4T は走りで少し変わる。
  - これとは別に、厳密には解がないが、右辺を丸め 1 つ分緩めれば解がある問題に「実行不能」と答えたものが 42 (1T・4T とも。0.3.1 も同じ)。許容 1e-6 なら
    解を返すのが望ましい。
  - 分け方は analysis/widecoef_20261224/exact032/README.md。直しは作業ブランチにあり (f6bb2b603・fcef2c838)、変更が大きいのでこの版には入れていない。
- 係数と許容誤差の既定は変えていない。直しを切る環境変数を 2 つ足した (上の `ENOMOTO_MIP_COMPSCALE` と `ENOMOTO_T_MIP_ORIGCHK_RST`)。

## 2026-12-25: 版 0.3.3。解があるのに「実行不能」と答える不具合などの直し (0.3.2 にこの直しだけを入れた版)

記録: 作業ブランチの analysis/infeas_20261224/release033/README.md、analysis/widecoef_20261224/README.md、analysis/bigmround_20261225/README.md、analysis/mem4t_20261224/README.md。
- 直し 1: 係数の大きさの幅が広い問題で、解があるのに「実行不能」と答えることがあった (作業ブランチの f6bb2b603・fcef2c838)。
  - LP は、答えを元の行で確かめ、疑わしければ前処理なしで解き直す (`src/simplex/lpcheck.rs`)。実行不能の証明には、右辺の丸めの誤差の余裕を求める。
  - MIP は、元の問題の上で証明できない「実行不能」を、前処理なし・丸めの余裕を数える慎重な形で解き直す (`ENOMOTO_T_MIP_INFCHK=0` で前の形)。
- 直し 2: 最後の研磨で目的値が悪くなった点を、証明が崩れたまま「最適」と返すことがあった (aed4289ec の RISE_RESOLVE)。
  - 前処理なしで解き直し、それでも崩れるなら「最適」と言わない。`ENOMOTO_T_MIP_RISE_RESOLVE=0` で前の形。
- 直し 3: 木から渡された目的値と元の問題での値が合わない解を、確かめずに受け取っていた (e69209304 の ORIGCHK_MIS)。
  - 元の問題の行を破っていれば直し、直らなければ受け取らない。`ENOMOTO_T_MIP_ORIGCHK_MIS=0` で前の形。
  - 非有界の見分けの求解には、別の番号を振る (dc2761cca)。同じ番号だと正しい解を拒み続け、4T でメモリを使い切る。
- 直し 4: 大 M の行から出した整数列の境界を外側に丸め、行を破る点が残って終わらないことがあった (`src/presolve/propagate.rs` の `int_inward`、6ef228753)。
  - 例: big-M の fuzz の種 11990・12761。`ENOMOTO_T_PRESOLVE_INT_INWARD=0` で前の形。
  - 引き換えに、行を丸めの分 (2e-16) だけ破る点を落とすことがある。fuzz_smallcoef の種 28 は −3 から −2 に変わる (有理数の計算での最適は −2)。
    前処理で固定した連続列の誤差が右辺に畳まれ、係数を掛けた 1.8e-4 の破れに見えるため。
- 直し 5: 直し 1・2 の解き直しが「結論なし」に終わったら、見つけた解から始めて 1 スレッドでもう一度解く (`src/mip/mod.rs` の `careful_np`)。
  - 研磨で「最適」を取り下げた回も同じに扱う。答えが出ている問題では働かない。`ENOMOTO_T_MIP_CAREFUL_1T=0` で 2 回目をしない。
- 直し 6: 開発用の診断の行 (HNFPRE・LCGTHREAD・MEMCAP など) が、`log=False` でも標準エラーに出ていた。`ENOMOTO_MIP_LOG` を付けたときだけ出す。

## 2026-12-25: 版 0.3.4。解があるのに「実行不能」と答える不具合・誤った最適値・ギャップの報告の直し (0.3.3 にこの直しだけを入れた版)

記録: 作業ブランチの analysis/infeas_20261224/release034/README.md、同 README.md の 11・13 節、analysis/widecoef_20261224/README.md の 27 節、analysis/polishroot_20261224/README.md の 19・21 節、analysis/packalns_20261225/README.md、analysis/widecoef_20261224/README.md の 32 節。
- 直し 1: 整数列だけの等式の前処理 (HNFPRE) が、端数のある大きい値を別の分数と取り違え、解のある問題を「実行不能」と答えていた (`src/mip/hnf.rs` の `to_rat`)。
  許す差を、値の大きさの 1e-9 倍から、行の足し引きで積もる丸めの大きさに変えた。
- 直し 2: 前処理の縮約が言った「実行不能」は、係数の範囲によらず元の行で確かめ、証明できなければ前処理なしで解き直す (`src/mip/mod.rs` の `unproved_infeasible`)。
  係数・右辺・列がすべて整数の問題と、前処理の中の探索が示した答えは除く。`ENOMOTO_T_MIP_INFCHK_PRE=0` で前の形。
- 直し 3: 値が整数かの判定で、値の大きさに比例する許容を 1e-6 で頭打ちにした。大きい右辺の端数 0.5 を整数とみて、誤った最適値を返していた。
- 直し 4: 双対単体法の近道 (fast_finish) で終わるとき、被約費用の符号を確かめる。高すぎる下界で最適解を刈っていた。
  普通の問題でも、近道の答えが崩れる回は LP を解き終えてから返すので道筋が変わる (P58 の 1T では exp-1-500-5-5・mas76・p200x1188c・mas74・gen-ip054 の 5 問)。
- 直し 5: ギャップを指定した求解で、`best_bound` に見つけた解の値でなく、証明できている下界を返す。`mip_gap` も 0 でなく実際の値になる。結論なしで返るときも同じ。
- 直し 6: 成分に分かれる問題で、全体の `mip_gap` が指定を越えたら、差の大きい成分から許容を絞って解き直す。その途中で時間が尽きると、前は「最適」だった回が
  「時間切れ」で返る。
- 直し 7: 再スタートの前処理が消した列は仮の値 0 に固定されるが、対称性の処理 (オービトープの固定) がそれを本当の値と読み、正しい解を切っていた
  (箱詰め bp59 の 4T で 18 を最適と返した。正しくは 17)。消した列の本当の値の範囲を使う (`src/mip/symmetry.rs` の `hide_eliminated`)。
  同じ型の箱詰め 75 問・100 走 (4T、60 秒) で、誤答は 3 → 0、正しく解けた数は 91 → 85。固定が減るので、問題によっては遅くなる。
  `ENOMOTO_MIP_ORBHIDE=0` で前の形。
- 直し 8: 平行列・双子の併合で残した列は値の意味が和に変わるのに、併合の前に作ったカットと前処理の LCG の節をそのまま写していた。写せないものは捨てる
  (`src/mip/mod.rs` の `map_restart_row`、`src/mip/prelcg.rs` の `note_merged`)。`ENOMOTO_MIP_MERGEMAP=0` で前の形。
- 直し 9: オービトープの行の順に、親から引き継いだ固定の行まで数えていた。親と子で順が食い違い、別々の代表を残して正しい解を全部切ることがある (1T でも)。
  順は本物の分枝だけで決める (`src/mip/solver.rs` の `branched_orbitope_rows`)。`ENOMOTO_MIP_ORBROWS=0` で前の形。
  オービトープのある普通の問題でも道筋が変わる (P58 の 1T では rout と neos-911970)。
- 直し 10: 前処理と並走する解探しが見つけた正しい解に、元の行を破る木の解が偽の値で勝っていた (試験 `restart_keeps_the_better_incumbent` が、台が混むと落ちる)。
  勝つ点を元の問題で研磨して値を確かめる (`src/mip/mod.rs` の `false_win`)。利用者の入口では別の守りが止めていて、誤答の例は見つかっていない。
  `ENOMOTO_T_MIP_TPRE_RECHK=0` で前の形。
- 残る点 (0.3.3 にもある。分母のある大きい係数の乱数 1 万問で 2 問):
  - 前処理の中の探索・根・木が示した「実行不能」は、これまでどおり係数の範囲がとても広い問題だけを確かめる。解があるのに「実行不能」と答える例が残る
    (fuzz_frac.py の種 8804)。避け方: `ENOMOTO_MIP_NO_PRESOLVE=1`。
  - 大 M の境界の丸め (`INT_INWARD`) が正しい解を落とし、最適でない値を「最適」と返す例が残る (種 9629: −977.785、正しくは −987.91)。
    避け方: `ENOMOTO_T_PRESOLVE_INT_INWARD=0`。
  - 広い係数の乱数で、返した点が元の行を満たすと確かめられない例が残る (lp_fuzz_wide.py の `WIDE_EQ=all`、種 5832。0.3.3 では 4T だけ)。

## 2026-12-26: 版 0.3.5。成分に分かれる問題の異常終了・誤った最適値などの直し (0.3.4 にこの直しだけを入れた版)

記録: 作業ブランチの analysis/infeas_20261224/release035/README.md、analysis/rlppleak_20261226/README.md、analysis/widecoef_20261224/README.md の 34・35 節。

- 直し 1: 独立な部分 (成分) に分かれる問題を 2 スレッド以上で解くと、異常終了するか、最適でない値を「最適」と返すことがあった。根の LP プロービングの
  手伝いのスレッドが見つけた固定が、根の途中で解き終わった成分から次の成分へ残り、列の番号が違う問題に当てはまっていた。求解ごとに持ち主を決め、
  どの出口でも手伝いを止めて捨てる (`src/mip/solver.rs` の `RlppGuard`)。1 スレッドでは起きない。前の版での避け方: `threads=1`。
- 直し 2: 行の疎化が大きい行どうしを打ち消し、丸めの誤差が残った小さい行を後の段が正しいとみなして、最適解を切っていた
  (lp_fuzz_wide.py の MIP の種 804)。誤差が効く書き換えを見送る。`ENOMOTO_T_MIP_SPARSIFY_CANCEL=0` で前の形。
- 直し 3: 2 項の等式の代入で桁落ちした行の誤差を数えず、整数列の境界を 1 つ締めすぎていた (fuzz_smallcoef.py の種 3749)。桁落ちした行の誤差を表に
  持ち、伝播と係数の締めで見込む (`src/presolve/rowerr.rs`)。`ENOMOTO_T_ROWERR=0` で前の形。
- 直し 4: 行の伝播で境界を締めるとき、行の活動量の足し算の丸めを見込んでいなかった (lp_fuzz_wide.py の種 3545、fuzz_smallcoef.py の種 2734・5404)。
  誤差を見込んで締める (`src/mip/domain.rs` の `int_row_err`)。`ENOMOTO_T_MIP_INT_ROWERR=0` で前の形。
- 残る点 (どれも 0.3.4 にもある。作業ブランチでは直っている)。避け方は、この版で例の問題を 1T・4T で 1 回ずつ解いて確かめた:
  - 解があるのに「実行不能」と答える例 (fuzz_frac.py の種 8804)。避け方: `ENOMOTO_MIP_NO_PRESOLVE=1`。
  - 最適でない値を「最適」と返す例 (同 種 9629: −977.785、正しくは −987.91)。避け方: `ENOMOTO_T_PRESOLVE_INT_INWARD=0` か `ENOMOTO_MIP_NO_PRESOLVE=1`。
  - 係数の幅がとても広い問題で、元の行を満たすと確かめられない点を「最適」と返す例 (lp_fuzz_wide.py の `WIDE_EQ=all`、種 5832: 1T で 403102.66、正しくは 403132.55)。
    上の 2 つの環境変数では避けられない。
  - 種 804 は、既定の乱数の種では正しい値を返すが、乱数の種 (`seed`) を 0〜100 に振ると、1T の 4 つ (10・69・92・94) と 4T の 1 つで
    最適でない値 (377772.004 か 377773.495、正しくは 377766.147) を返す。1T の 4 つは `ENOMOTO_MIP_NO_PRESOLVE=1` で正しい値になる。

## 2026-12-26: 版 0.3.6。係数の打ち消しの丸めの残りが変数を固定する誤答の直し (0.3.5 にこの直し 2 つだけを入れた版)

記録: 作業ブランチの analysis/infeas_20261224/release036/README.md、analysis/viagg_20261226/README.md。

- 直し 1: 0-1 変数の `a x <= b y` の形の行 (x がこの行でしか抑えられず、目的も x を増やしたがるとき) で、a と b が末尾の桁だけ違う
  (`0.1*3` と `0.3` など) と、最適でない値を「最適」と返すか、解があるのに「実行不能」と答えることがあった。例: 正しい −4 に対して 0。
  - x を y に置き換える前処理 (双対の集約、`ENOMOTO_MIP_VUBAGG`) で、打ち消した係数の丸めの残り (5.6e-17) が行 `5.6e-17 y <= 0` になり、
    y が 0 に固定されていた。残りが丸めの分にすぎなければ 0 とみなす (`src/mip/mod.rs` の `vubagg_residue`)。
  - `scripts/mip_fuzz_tailbits.py` (総当たりの正解と比べる) の誤答: 0.3.5 は 5000 問で 178、直した後は 20000 問で 0 (4T の 5000 問も 0)。
  - 0.3.5 までの避け方: `ENOMOTO_MIP_VUBAGG=0`。
- 直し 2: Python の式で同じ変数を足し引きして係数が打ち消し合うと、丸めの残りが変数を 0 に固定することがあった (整数最適化でも LP でも)。
  例: `0.1*x + 0.2*x - 0.3*x <= 0` の x の係数が 0 でなく 5.6e-17 になり、x = 0 に固定されていた。
  - 式を足すたびに係数の丸めの誤差を見積もり、結果がその 2 倍以下か、足す前の大きいほうの 2^-45 (約 2.8e-14) 倍以下なら 0 にする
    (`python/enomoto_solver/function.py` の `_add_terms`、`src/model.rs` の `to_linear_expr`)。1 度しか出ない係数は変えない。MPS から読む係数も変えない。
- 残る点は「版 0.3.5」の節のものと、次の 1 つ (0.3.4・0.3.5 にもある):
  - 係数の幅が広い問題を 4 スレッドで解くと、最適でない値を「最適」と返すことがある (lp_fuzz_wide.py の MIP の種 1346: 293728.299、正しくは 293721.411。
    0.3.5 で 80 回中 42 回)。1 スレッドでは 40 回とも正しい。避け方: `threads=1`。

## 2026-12-27: 版 0.3.7。4 スレッドの誤答・制限時間の超過・メモリの膨らみの直し (0.3.6 にこの直し 4 つだけを入れた版)

記録: 作業ブランチの analysis/infeas_20261224/release037/README.md。

- 直し 1: 係数の幅が広い問題を 4 スレッドで解くと、最適でない値を「最適」と返すことがあった (「版 0.3.6」の節の残る点。lp_fuzz_wide.py の MIP の種 1346)。
  - 根の LP を同時に走らせる解き方の 1 つが、丸めに埋もれた「実行不能」を先に返すと、一から作った LP も同じ結論になって信用していた。その証明も際どければ、
    根では信用せずに尺度を調整した解法へ回し、木のノードでは同じ解法で解き直して決める (`src/mip/solver.rs` の `lpinf_fresh_check`)。
  - 前の形に戻す環境変数: `ENOMOTO_T_MIP_NODEINF=0`。0.3.6 までの避け方: `threads=1`。
- 直し 2: 制限時間が来た後に、見つけた解を確かめる LP が期限なしで走り、上限を越えて止まらないことがあった (0.3.4 で入った退行)。
  例: snp-02-004-104 の 4 スレッド・上限 300 秒で 323〜360 秒。
  - 確かめの LP を求解の期限で打ち切る (`src/mip/origchk.rs` の `polish_until`)。間に合わなければ、元の問題の行を絶対値 1e-6 で守る解だけを採る。
    確かめられずに退けた解があれば「最適」「実行不能」とは答えず、時間切れにする。`ENOMOTO_T_MIP_CHK_DL=0` で前の形。
- 直し 3: 前処理の 2 つの段 (対称性の後の探り直し、多品種フローの網の検出) が制限時間を見ていなかった。例: neos-3555904-turama の 4 スレッド・上限 40 秒で 48〜50 秒。
  どちらも期限で抜ける。`ENOMOTO_MIP_DLSTRICT` から `s` を外すと前の形。
- 直し 4: 上限のない (またはとても広い) 整数列どうしが境界を 1 ずつ押し上げ合うと、伝播が終わらず、変更の記録だけで数 GB のメモリを使っていた。
  - 押し上げと分かったら、くり返しをやめてその回の決定を捨てる。答えには使わない (`src/mip/domain.rs` の `creeping`・`creeping_far`)。`ENOMOTO_MIP_LCGCREEP=0` で前の形。
- 残る点は「版 0.3.5」の節のもの (8804・9629・5832・804) と、次の 1 つ (0.3.4〜0.3.6 にもある):
  - 係数の幅が広い問題で、最適でない値を「最適」と返す例 (lp_fuzz_wide.py の MIP の種 901383: 1 スレッドで −115548.495、正しくは −115563.535)。

## 2026-12-28: 版 0.3.8。等式の多い LP・係数の幅が広い MIP の誤答、終わらない LP などの直し (0.3.7 にこの直しだけを入れた版)

記録: 作業ブランチの analysis/infeas_20261224/release038/README.md。

- 直し 1: 等式の多い小さな LP で、解がないのに、または制約を破る点を「最適」と返すことがあった (例: −x+2y=2、2x−y=4、−x=−3)。
  - 1 列の等式どうしの食い違いを見落とさず、代入の打ち消しの残りを係数とみなさない (`src/presolve/rowsingleton.rs`・`doubleton.rs`)。`ENOMOTO_T_DOUBLETON_RESIDUE=0` で後者だけ前の形。
  - LP の解が元の制約を破り、解き直しても直らなければ、「最適」ではなく「結論なし」(`not_solved`) と答える (`src/simplex/lpcheck.rs`)。
    `ENOMOTO_T_LPCHECK=0` で確かめと解き直しの全体 (0.3.7 までにあった分も) を切る。
- 直し 2: 係数の幅が広い MIP で、最適でない値を「最適」と返す、解があるのに「実行不能」と返す、答えを出せずに終わることがあった
  (「版 0.3.7」の節の残る点の 901383 ほか)。行の右辺に残る丸めの誤差を、前処理・伝播・カット・学習・返す前の研磨のそれぞれで見込む。
  - 前の形に戻す環境変数 (それぞれ `=0`): `ENOMOTO_T_CUT_RHS_NOISE`・`ENOMOTO_T_ROWERR_BOUNDROW`・`ENOMOTO_T_ROWERR_LOGIC`・`ENOMOTO_T_ROWERR_SINGLE`・`ENOMOTO_T_FORCEQ_SHIFT`・
    `ENOMOTO_T_OFFSET_AFFINE`・`ENOMOTO_T_UNITROW_SWAP`・`ENOMOTO_T_LCG_LEAF_OPEN`・`ENOMOTO_T_LINLEARN_DIV_TOL`・`ENOMOTO_T_MIP_POLISH_FEAS`。`ENOMOTO_T_MIP_INT_ROWERR` は `=3` で 0.3.7 の形。
  - 開発の枝にある `ENOMOTO_T_SMALL_TERM_RELAX` は、この版では既定で切ってある (`=63` で入る)。
- 直し 3: 受け取った行の、計算の丸めの残りの係数 (`(0.1*3 - 0.3) * x` の 5.6e-17 など) を求解の入口で外す (`src/tinycoef.rs`)。`ENOMOTO_TINYCOEF=0` で前の形。
- 直し 4: 同じプロセスで先に解いた問題や、同時に解いている問題の控えが、次の問題の答えを変えることがあった。求解ごとの番号で控えを分ける (`src/solve_id.rs`)。
- 直し 5: LP の仕上げの範囲の確かめが、丸めの雑音の列を反転して最適の点から離れ、終わらないことがあった (pds-20、4 スレッドの dfl001)。
  基底の列の被約費用の残差の大きさまでの列は反転しない (`src/simplex/slope_intercept_dual.rs`)。0.3.6 でも pds-20 は終わらず、0.3.7 で入った不具合ではない。
- 直し 6: 前処理の行の列挙・列の探りの間も制限時間を見る (neos-3555904-turama の 4 スレッド・上限 40〜41 秒で、1 秒以上の超過が 12 回中 5 回・最大 3.1 秒 → 0 回・最大 0.35 秒)。
- 直し 7: 連結成分に分けて解くとき、前処理の中で見つけた解を成分にも渡す (`src/mip/compsplit.rs`)。`ENOMOTO_T_MIP_COMPSPLIT_START=0` で前の形。
- 残る点は「版 0.3.5」の節のもの (8804・9629・5832・804) と、次のもの:
  - 係数の幅が広い問題の誤答は、減ったがまだ残る (lp_fuzz_wide.py の MIP 3 万問・4 スレッドで 91 → 85 問)。種 76 は、単独の 1 スレッドでだけ 0.3.7 が正答・この版が誤答 (4 スレッドは両版とも誤答)。
    4 スレッドの誤答が増えた種: 9122310 (200 回中 162 → 194)・9128028 (200 回中 86 → 200)・9118676 (600 回中 256 → 343)。前の 2 つは `ENOMOTO_T_CUT_RHS_NOISE` による
    (901383・9121357 を直しているので残した)。3 つとも 1 スレッドは 0.3.7 でも誤答。
  - 1 スレッドでも、台の混みで答えが変わりうる問題が残る (種 1505)。
  - 上限が 1e12 のような広い列の小さい項を、右辺を緩めずに落とす所が残り、正しい整数点を切るカットができうる。
  - noswot は 1 スレッドで 20.6 → 27.8 秒と遅くなった (P58 1 スレッド全体の (秒+10) の比は 1.0085、95% 0.996〜1.021。4 スレッドは 0.9945、95% 0.969〜1.021)。

## 2026-12-28: 版 0.3.9。big-M の行がある MIP で、最適でない値を「最適」と返す誤答の直し (0.3.8 にこの直しだけを入れた版)

記録: 作業ブランチの analysis/widecoef_20261224/release039/README.md。

- 直し 1: big-M の行の係数を縮めるとき、係数と右辺に丸めの食い違いが残り、後の代入で小さくなった係数の列を固定して最適解を切ることがあった
  (8 行 6 列、係数 9999・1500 の例で、正しい -60 に対し 171 を「最適」と返す。1・4 スレッドとも)。倍々精度で求め直して揃える (`src/mip/mod.rs` の `tightened_exactly`)。
  `ENOMOTO_T_COEF_TIGHTEN_EXACT=0` で前の形。
- 直し 2: 強制された 2 項の等式で、丸めの分だけずれた値を使わない。`ENOMOTO_T_FORCEQ_EXACT=0` で前の形。
- 直し 3: カットの計算で落とす小さい項を、右辺に移してから落とす。`ENOMOTO_T_SMALL_TERM_RELAX=0` で 0.3.8 の形。落とす判定は、残す係数すべてと比べる。`ENOMOTO_T_SMALL_TERM_ALL=0` で前の形。
- 直し 4: カットの行を大きな重みで使う単体表の行からは、カットを作らない (`src/mip/separation.rs`)。`ENOMOTO_T_MIP_TAB_CUT_AMP=0` で前の形。
- 直し 5: 受け取れなかった葉の解は、解き直して確かめてから葉を閉じる。`ENOMOTO_T_MIP_LEAF_RECHECK=0` で前の形。
- 直し 6: 部分問題 (サブ MIP) に、別の問題のプロービングの控えを使わない。`ENOMOTO_T_MIP_PRBLAST_SCOPE=0` で前の形。
- 直し 7: 使えるメモリの見積もりを直す。
- 直し 8: カットの右辺を足し合わせで作るとき、丸めの幅が残す係数の 1e-9 倍を越えれば右辺をその幅だけ緩める (前は 1e-7 倍を越えるときだけ)。`ENOMOTO_T_CUT_NOISE_FIN=0` で前の形。
- 直し 9: LP の双対の下界で、境界が無限の列の被約費用を 0 とみなす幅に上限 1e-6 を付ける。前は双対の最大の 1e-9 倍だけで、big-M の行では 1 を越え、
  下界が真の値を越えて最適解を含む子を刈ることがあった (`src/simplex/slope_intercept_dual.rs` の `lb_tiny`)。`ENOMOTO_T_LB_TINY_CAP=0` で前の形。
- 直し 10: 整数列の係数の比 1/1e9 を整数 0 とみなして行を等式にし、最適解を切ることがあった (4 行 4 列の例で、正しい -1 に対し 1 を「最適」と返す。1・4 スレッドとも。
  `src/mip/mod.rs` の `dual_row_equalities`)。`ENOMOTO_T_DUALEQ_INTROW=0` で前の形。整数だけの行の右辺が 1 ulp 小さいだけで、1 小さい整数に切り下げることもなくす (`ENOMOTO_T_NORMROW_ULP=0` で前の形)。
- 直し 11: 相対ギャップを指定し、問題が成分に分かれるとき、成分ごとの差の合計が許容に収まるまでの解き直しが、差が縮まずに終わらないことがあった。縮まなければ止める (`src/mip/compsplit.rs`)。
- 直し 12: 係数が 5 万以上の 2 行の小さな整数の問題で、解があるのに「実行不能」と返すことがあった。前処理が整数の変数の範囲を、整数のすぐ隣の端数のまま使っていた。その整数に寄せる (`src/presolve/propagate.rs`)。
- 直し 13: 係数の幅が極端に広い小さな問題で、前処理が、制約から決まらない列を範囲の端に固定し、最適解を失うことがあった。決まらない列は固定しない (`src/presolve/propagate.rs`)。
- 残る点: 係数・上下限の幅が極端に広い小さな問題では、0.3.8 と同じ誤答が残る (上の記録に種の一覧)。1 スレッドで、答えを出せずに「結論なし」で終わる問題も 0.3.8 と同じく残る。
