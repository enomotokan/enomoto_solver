//! `ENOMOTO_MIP_FOLD` (2026-11-10 から既定で使う、既定の値 `riq`。`0` で止める。analysis/drcr_20261110.md): MIP を色の細分化で畳んで解き、解を元に戻す
//! (van der Hulst 2026「Folding Mixed-Integer Linear Programs and Reflection Symmetries」の第 4 節)。畳み方の本体は
//! [`crate::simplex::lp_fold`]。
//!
//! 値の文字: `r` 反転も使う、`i` 整数列もまとめる (段階 3)、`n` 整数の組の TU の判定にネットワーク行列 (とその転置) の一般の判定も使う
//! (試作、既定では使わない。analysis/drcrtu_20261111.md)、`q` ログを出さない、`c` 畳んだ数を出すだけで解かない (数える用)、
//! `p` 行が 1 本もまとまらない (平行な列だけの) 畳みと、列が 1 本もまとまらない (平行な行だけの) 畳みも使う (既定では使わない。
//! 前処理が同じ列・同じ行をまとめるので)、`P` 前処理 → 畳む・`Q` 前処理 → 畳む → 前処理・`B` 畳む → 前処理 → 畳む・`N` それを畳めなくなるまで繰り返す・`A` 2 段目は縮むときだけ (試作、[`solve_folded_any`])。`1` は連続列だけ・反転なし。
//!
//! - 連続列だけ (段階 2): 整数列はどれも 1 列だけの組にする (論文の Lemma 28)。和の等しい行は整数列の係数が同じになるので、
//!   畳んだ MIP と元の MIP は解が行き来でき (x_w = δ_w + λ_w z_Q、整数列は δ が整数)、最適値も同じ。
//! - 整数列も (段階 3、論文の Algorithm 1 を簡単にしたもの): 整数の組 Q は和の変数 y_Q = Σ λ_w (x_w − δ_w) (整数) にまとめる。
//!   畳んだ MIP は元の緩和 (元の整数解は畳んだ問題の整数解に写り目的値が同じ、Theorem 26 (i)) なので下界はそのまま使える。
//!   元に戻すには、整数の 1 列の組の値と整数の組の和を固定した元の問題 (繊維) の LP を解き、頂点が整数なら元の整数解
//!   (Theorem 32)。繊維が整数の多面体になるよう、組ごとに「組の列の係数が行の中で λ に比例する行は打ち消す (アフィンな TU の
//!   分解 A = S + U T の U)、残り S と組の和の行 T を並べた行列が TU」を確かめた組だけまとめる。TU の判定はネットワーク行列の
//!   一般の判定ではなく、剥がし (非零 1 つ以下の行・列を除く) と Heller-Tompkins の 2 色塗り (列の非零が 2 つ、またはその転置) の
//!   十分条件だけ。連続列を含む行と、係数・左辺・右辺が整数でない行 (V_R) では組の列が全部打ち消されることを求める
//!   (連続列の部分の TU は使わない。論文より狭い)。
//! - 安全網: 戻した解は元の問題で実行可能か (整数性も) を全部の回で確かめ、段階 3 では目的値が畳んだ問題の値以下 (最適の証明)
//!   かも確かめる。外れたら畳まずに残りの時間で元の問題を解く。

use super::problem::MipProblem;
use super::solver::{MipResult, MipStatus};
use crate::simplex::lp_fold::{Fold, FoldIn, FoldOpts};

/// `ENOMOTO_MIP_FOLD` の値。2026-11-10 から既定で使う (既定の値 `rinq` = 反転・整数の組・ログなし (0.1.7 で `n` を足した、束 cand1114)。`0` か `off` で止める。
/// analysis/drcr_20261110.md の既定化の節)。
pub fn flags() -> Option<&'static str> {
    env_def!("ENOMOTO_MIP_FOLD", "rinq").filter(|_| !super::sumcut::lossless())
}

/// 畳み方と畳んだ問題。
pub struct MipFold {
    pub fold: Fold,
    pub q: MipProblem,
    /// 整数の組 (2 列以上) があるか (戻すのに繊維の LP が要る)。
    pub int_groups: bool,
    pub secs: f64,
}

fn integral(v: f64) -> bool {
    (v - v.round()).abs() <= (1e-9 * (1.0 + v.abs())).min(1e-6)
}

fn fold_in<'a>(p: &'a MipProblem, int_key: Option<&'a [u64]>, single: Option<&'a [bool]>) -> FoldIn<'a> {
    FoldIn { col_lo: &p.col_lo, col_up: &p.col_up, cost: &p.cost, is_int: &p.is_int, rows: &p.rows, row_lo: &p.row_lo, row_up: &p.row_up, int_key, single }
}

/// 段階 3 の整数列の初めの鍵: V_R の行の係数 (符号を揃えて) と、ほかの行の ±1 でない係数の位置と値。
fn int_keys(p: &MipProblem, vr: &[bool]) -> Vec<u64> {
    use std::hash::{Hash, Hasher};
    (0..p.n)
        .map(|j| {
            if !p.is_int[j] {
                return 0;
            }
            let mut ent: Vec<(usize, i64, bool)> = Vec::new();
            for &(i, a) in &p.cols[j] {
                if vr[i] {
                    ent.push((i, (a * 1e9).round() as i64, true));
                } else if a.abs() != 1.0 {
                    ent.push((i, (a * 1e9).round() as i64, false));
                }
            }
            ent.sort_unstable();
            if ent.first().is_some_and(|e| e.1 < 0) {
                for e in ent.iter_mut() {
                    e.1 = -e.1;
                }
            }
            let mut h = std::collections::hash_map::DefaultHasher::new();
            ent.hash(&mut h);
            h.finish()
        })
        .collect()
}

/// 畳む。畳まないなら `None`。
thread_local! {
    /// 畳み込みの判定に使える秒 ([`solve_folded`]・[`solve_folded_any`] が求解の時間の上限を置く。それ以外では無限)
    static FOLD_TIME_LEFT: std::cell::Cell<f64> = const { std::cell::Cell::new(f64::INFINITY) };
}

/// `secs` を畳み込みの判定に使える秒にして `f` を実行し、元に戻す
fn with_fold_time<R>(secs: f64, f: impl FnOnce() -> R) -> R {
    let prev = FOLD_TIME_LEFT.with(|c| c.replace(secs.max(0.0)));
    let r = f();
    FOLD_TIME_LEFT.with(|c| c.set(prev));
    r
}

/// [`try_fold_with`] を、畳み込みの判定に使える秒を `secs` にして呼ぶ (試作 `ENOMOTO_MIP_ROWFOLD` から使う。[`super::rowfold`])。
pub(crate) fn try_fold_timed(p: &MipProblem, verbose: bool, fl: &str, secs: f64) -> Option<MipFold> {
    with_fold_time(secs, || try_fold_with(p, verbose, fl))
}

pub fn try_fold(p: &MipProblem, verbose: bool) -> Option<MipFold> {
    try_fold_with(p, verbose, flags()?)
}

/// [`try_fold`] の本体 (値の文字 `fl` を引数で受け取る。数える用の [`count_hook`] からも呼ぶ)。
pub fn try_fold_with(p: &MipProblem, verbose: bool, fl: &str) -> Option<MipFold> {
    let log = verbose || !fl.contains('q');
    let t0 = std::time::Instant::now();
    let opts = crate::simplex::lp_fold::opts_from_env(fl.contains('r'));
    // 畳み込みの判定の時間の上限 (`max_secs`) を、求解の時間の上限の残り ([`FOLD_TIME_LEFT`]) でも切る。square47 (非零 2733 万) は
    // 畳めないと決めるまでに 19〜27 秒かかり、時間の上限 20 秒で 28 秒まで越えていた (analysis/hybrid_20261202 35 節)
    let opts = crate::simplex::lp_fold::FoldOpts { max_secs: opts.max_secs.min(FOLD_TIME_LEFT.with(|c| c.get())), ..opts };
    let ints = fl.contains('i');
    let f = if !ints {
        Fold::build(&fold_in(p, None, None), opts)
    } else {
        // V_R: 連続列を含む行、係数か有限の左辺・右辺が整数でない行
        let vr: Vec<bool> = (0..p.m)
            .map(|i| {
                p.rows[i].iter().any(|&(j, a)| !p.is_int[j] || !integral(a))
                    || (p.row_lo[i].is_finite() && !integral(p.row_lo[i]))
                    || (p.row_up[i].is_finite() && !integral(p.row_up[i]))
            })
            .collect();
        // 診断 `ENOMOTO_T_FOLD_NOVR` (数えるモード `c` のときだけ効く。解くときは無視): V_R を空にして、連続列の部分が全部 TU なら
        // どこまで縮むかの上限を数える (analysis/drcrtu_20261111.md の (6))。戻せる保証がないので解くのには使わない
        let vr: Vec<bool> = if fl.contains('c') && env_str!("ENOMOTO_T_FOLD_NOVR").is_some() { vec![false; p.m] } else { vr };
        let keys = int_keys(p, &vr);
        // 段の間で時間の上限 (`opts.max_secs`、求解の残りで切ったもの) を見て、越えたら畳まない (変化なし。analysis/hybrid_20261202 35 節)
        if t0.elapsed().as_secs_f64() > opts.max_secs {
            return None;
        }
        if env_str!("ENOMOTO_T_FOLD_PROF").is_some() { eprintln!("FOLD_PROF mip keys {:.3}s", t0.elapsed().as_secs_f64()); }
        let f1 = Fold::build(&fold_in(p, Some(&keys), None), FoldOpts { max_ratio: 1.0, ..opts });
        match f1 {
            None => None,
            Some(f1) => {
                if env_str!("ENOMOTO_T_FOLD_PROF").is_some() { eprintln!("FOLD_PROF mip f1 {:.3}s", t0.elapsed().as_secs_f64()); }
                // 整数の組ごとに打ち消しと TU を確かめる
                let mut single = vec![false; p.n];
                // TU を確かめる行列 (列 → (行, 係数)) を行の連結成分ごとに持つ (行 0..m は元の行、m.. は組の和の行)。TU の十分条件
                // (`tu::tu_cols_f64`: 剥がしと芯の 2 色塗り) は連結成分ごとに閉じているので、新しい組が触れる成分だけを集めて確かめれば、
                // 全体を確かめるのと同じ答えになる (全体を毎回複写して確かめると組の数の 2 乗の手間になり、neos-631710 で 208 秒かかった)
                let mut nrows_m = p.m;
                let mut dsu: Vec<usize> = (0..p.m).collect();
                let mut comp_cols: crate::fixhash::HashMap<usize, Vec<Vec<(usize, f64)>>> = crate::fixhash::HashMap::default();
                fn find(d: &mut [usize], mut x: usize) -> usize {
                    while d[x] != x {
                        d[x] = d[d[x]];
                        x = d[x];
                    }
                    x
                }
                let mut groups: Vec<(usize, Vec<u32>)> = f1.red_members.iter().enumerate().filter(|(q, mem)| f1.red.is_int[*q] && mem.len() > 1).map(|(q, m)| (q, m.clone())).collect();
                groups.sort_by_key(|g| std::cmp::Reverse(g.1.len()));
                // TU の判定: 既定は剥がしと 2 色塗りの十分条件、値の文字 `n` でネットワーク行列 (とその転置) の一般の判定も
                // (`tu::tu_cols_f64_net`、analysis/drcrtu_20261111.md)。どちらも列を減らしても真のままで、連結成分ごとに閉じている
                let use_net = fl.contains('n');
                let net_max: usize = env_str!("ENOMOTO_T_FOLD_NET_MAX").and_then(|v| v.parse().ok()).unwrap_or(2_000_000);
                // ネットワークの判定に渡す非零の合計の上限 (決定的な仕事量の上限。超えたら残りの組は外す)。既定は元の非零の 0.25 倍 + 200 万
                // (`ENOMOTO_T_FOLD_NET_WORK` で倍率)。上限なしでは畳めない問題で大きな成分を組ごとに確かめ直す手間が大きく
                // (chromaticindex1024-7 0.5 → 284 秒、s100 1.7 → 438 秒)、2 倍でも square47 で 18.6 → 35 秒だった。当たる問題の仕事は
                // widden 100 万・decomp2 400・physiciansched6-2 1500 (analysis/drcrtu_20261111.md)
                let nnz_p: usize = p.rows.iter().map(|r| r.len()).sum();
                let net_work_mult: f64 = env_str!("ENOMOTO_T_FOLD_NET_WORK").and_then(|v| v.parse().ok()).unwrap_or(0.25);
                let net_budget = std::cell::Cell::new((net_work_mult * nnz_p as f64) as usize + 2_000_000);
                let net_used = std::cell::Cell::new(0usize);
                let net_over = std::cell::Cell::new(0usize);
                // 2 周目 (`n`) の判定: ネットワーク行列かその転置か (仕事量の上限つき。超えたら偽)
                let net_test = |nr: usize, cols: &[Vec<(usize, f64)>]| -> bool {
                    let nnz: usize = cols.iter().map(|c| c.len()).sum();
                    if net_used.get() + nnz > net_budget.get() {
                        net_over.set(net_over.get() + 1);
                        return false;
                    }
                    net_used.set(net_used.get() + nnz);
                    super::tu::tu_cols_f64_net(nr, cols, net_max)
                };
                let (mut ok_g, mut bad_g) = (0usize, 0usize);
                // 外した理由の内訳 (V_R の行が残る・S に ±1 でない係数・TU の判定に落ちた) と、TU に落ちた行列の書き出しの数
                let (mut vr_fail, mut pm1_fail, mut tu_fail, mut n_dump, mut net_ok) = (0usize, 0usize, 0usize, 0usize, 0usize);
                // 組ごとに、打ち消しのあと残る行列 S の列 (組の和の行はまだ足さない) と打ち消しの有無。V_R の行が残る組は None
                let group_s = |mem: &[u32]| -> Option<(bool, Vec<Vec<(usize, f64)>>)> {
                    // 行ごとの組の列の係数 (λ をかけて)
                    let mut by_row: crate::fixhash::U64Map<Vec<f64>> = crate::fixhash::U64Map::default();
                    for (k, &w) in mem.iter().enumerate() {
                        let lam = f1.col_sign[w as usize];
                        for &(i, a) in &p.cols[w as usize] {
                            let e = by_row.entry(i as u64).or_insert_with(|| vec![0.0; mem.len()]);
                            e[k] = a * lam;
                        }
                    }
                    let mut cancel = false;
                    let mut s_cols: Vec<Vec<(usize, f64)>> = vec![Vec::new(); mem.len()];
                    let mut rows_sorted: Vec<_> = by_row.into_iter().collect();
                    rows_sorted.sort_by_key(|r| r.0);
                    for (i, vals) in rows_sorted {
                        let i = i as usize;
                        let a0 = vals[0];
                        if a0 != 0.0 && vals.iter().all(|&v| (v - a0).abs() <= 1e-12 * a0.abs()) {
                            cancel = true;
                            continue;
                        }
                        if vr[i] {
                            return None;
                        }
                        for (k, &v) in vals.iter().enumerate() {
                            if v != 0.0 {
                                // S の係数は元の係数 (λ をかける前)
                                let w = mem[k] as usize;
                                s_cols[k].push((i, v * f1.col_sign[w]));
                            }
                        }
                    }
                    Some((cancel, s_cols))
                };
                let gdata: Vec<Option<(bool, Vec<Vec<(usize, f64)>>)>> = groups.iter().map(|(_, mem)| group_s(mem)).collect();
                if env_str!("ENOMOTO_T_FOLD_PROF").is_some() { eprintln!("FOLD_PROF mip gdata {:.3}s", t0.elapsed().as_secs_f64()); }
                if t0.elapsed().as_secs_f64() > opts.max_secs {
                    return None;
                }
                // 近道: V_R の条件を満たす組を全部並べた行列が TU なら全部認める (TU の十分条件は列を減らしても成り立つので、
                // 1 組ずつ足していっても全部認められる。結果は 1 組ずつの判定と同じ)
                let all_ok = {
                    let mut cols_all: Vec<Vec<(usize, f64)>> = Vec::new();
                    let mut nr = p.m;
                    for (g, (_, mem)) in gdata.iter().zip(&groups) {
                        if let Some((cancel, sc)) = g {
                            for (k, c) in sc.iter().enumerate() {
                                let mut c = c.clone();
                                if *cancel {
                                    c.push((nr, f1.col_sign[mem[k] as usize]));
                                }
                                cols_all.push(c);
                            }
                            if *cancel {
                                nr += 1;
                            }
                        }
                    }
                    super::tu::tu_cols_f64(nr, &cols_all)
                };
                if env_str!("ENOMOTO_T_FOLD_PROF").is_some() { eprintln!("FOLD_PROF mip batch {:.3}s ok {all_ok}", t0.elapsed().as_secs_f64()); }
                if t0.elapsed().as_secs_f64() > opts.max_secs {
                    return None;
                }
                // 1 周目は今まで通り (剥がしと 2 色塗りの十分条件、組の大きい順)。`n` なら 1 周目に外れた組を同じ順で 2 周目に
                // ネットワークの判定で確かめ直す (1 周目の結果は `n` なしと同じになり、認める組は増えるだけ。1 周目から一般の判定を
                // 使うと、早く認めた組の成分が 2 色塗りで分からなくなり、後の組がまとめて外れて s100 で 6289 → 1038 組に減った)
                let mut queue: Vec<(usize, bool, Vec<Vec<(usize, f64)>>)> = Vec::new();
                for (gi, ((_q, mem), g)) in groups.iter().zip(gdata).enumerate() {
                    let (good, cancel, s_cols) = match g {
                        Some((c, sc)) => (true, c, sc),
                        None => (false, false, Vec::new()),
                    };
                    if good && all_ok {
                        ok_g += 1;
                        continue;
                    }
                    // 近道 (結果は同じ): S に ±1 でない係数があれば TU の十分条件は必ず外れる (`tu::tu_cols_f64` も最初にそれで偽を返す。
                    // ネットワークの判定も ±1 だけ)
                    if !good {
                        vr_fail += 1;
                    }
                    let pm1 = s_cols.iter().all(|c| c.iter().all(|&(_, a)| a == 1.0 || a == -1.0));
                    if good && !pm1 {
                        pm1_fail += 1;
                    }
                    if good && pm1 {
                        queue.push((gi, cancel, s_cols));
                    } else {
                        bad_g += 1;
                        for &w in &groups[gi].1 {
                            single[w as usize] = true;
                        }
                    }
                }
                for pass in 0..2 {
                    if t0.elapsed().as_secs_f64() > opts.max_secs {
                        return None;
                    }
                    if pass == 1 && !use_net {
                        break;
                    }
                    for (gi, cancel, mut s_cols) in std::mem::take(&mut queue) {
                        // 組ごとにも時間の上限を見る (越えたら畳まない。周の始めだけでは、組ごとに成分全体を確かめ直す手間が
                        // 組の数の 2 乗で効く問題で上限を大きく越えた: neos-4322846-ryton 1T・120 秒で 1 周目だけで 176 秒。
                        // 越えなければ道筋は前と同じ。1 周目で越えれば前も 2 周目の始めで None になっていた。analysis/tlover_20261222)
                        if t0.elapsed().as_secs_f64() > opts.max_secs {
                            return None;
                        }
                        let mem = &groups[gi].1;
                        if pass == 1 && net_over.get() > 0 {
                            // 仕事量の上限に達したら、残りの組は試す行列も作らずに外す (作るだけで成分の大きさの手間がかかり、
                            // s100 で 1.7 → 19.9 秒になった)
                            net_over.set(net_over.get() + 1);
                            tu_fail += 1;
                            bad_g += 1;
                            for &w in mem {
                                single[w as usize] = true;
                            }
                            continue;
                        }
                        if cancel {
                            for (k, &w) in mem.iter().enumerate() {
                                s_cols[k].push((nrows_m, f1.col_sign[w as usize]));
                            }
                            dsu.push(nrows_m);
                        }
                        // 新しい列が触れる行の成分
                        let mut roots: Vec<usize> = Vec::new();
                        let mut seen_roots: crate::fixhash::HashSet<usize> = crate::fixhash::HashSet::default();
                        for c in &s_cols {
                            for &(i, _) in c {
                                let r = find(&mut dsu, i);
                                if seen_roots.insert(r) {
                                    roots.push(r);
                                }
                            }
                        }
                        // 成分の列と新しい列を集め、行の番号を詰めて確かめる
                        let mut trial: Vec<Vec<(usize, f64)>> = Vec::new();
                        for r in &roots {
                            if let Some(cs) = comp_cols.get(r) {
                                trial.extend(cs.iter().cloned());
                            }
                        }
                        trial.extend(s_cols.iter().cloned());
                        let mut remap: crate::fixhash::U64Map<usize> = crate::fixhash::U64Map::default();
                        let local: Vec<Vec<(usize, f64)>> = trial
                            .iter()
                            .map(|c| {
                                c.iter()
                                    .map(|&(i, a)| {
                                        let k = remap.len();
                                        (*remap.entry(i as u64).or_insert(k), a)
                                    })
                                    .collect()
                            })
                            .collect();
                        let tu_ok = if pass == 0 { super::tu::tu_cols_f64(remap.len(), &local) } else { net_test(remap.len(), &local) };
                        if tu_ok {
                            // 成分をつなぐ
                            let mut merged: Vec<Vec<(usize, f64)>> = Vec::new();
                            for r in &roots {
                                if let Some(cs) = comp_cols.remove(r) {
                                    merged.extend(cs);
                                }
                            }
                            merged.extend(s_cols);
                            if let Some(&r0) = roots.first() {
                                for &r in &roots[1..] {
                                    dsu[r] = r0;
                                }
                                comp_cols.insert(r0, merged);
                            }
                            if cancel {
                                nrows_m += 1;
                            }
                            ok_g += 1;
                            if pass == 1 {
                                net_ok += 1;
                            }
                            continue;
                        }
                        if cancel {
                            dsu.pop();
                            for c in s_cols.iter_mut() {
                                c.pop();
                            }
                        }
                        if pass == 0 && use_net {
                            queue.push((gi, cancel, s_cols));
                            continue;
                        }
                        tu_fail += 1;
                        tu_dump(remap.len(), &local, mem.len(), &mut n_dump);
                        bad_g += 1;
                        for &w in mem {
                            single[w as usize] = true;
                        }
                    }
                }
                COUNT_GROUPS.with(|c| c.set([ok_g, vr_fail, pm1_fail, tu_fail]));
                if log {
                    eprintln!(
                        "MIP_FOLD: integer groups: {} accepted, {} rejected (V_R rows {}; rejected for V_R {}, non-±1 {}, TU {}; net {} accepted by net {} work {} over {}, panics {}, cert fails {})",
                        ok_g,
                        bad_g,
                        vr.iter().filter(|&&b| b).count(),
                        vr_fail,
                        pm1_fail,
                        tu_fail,
                        use_net,
                        net_ok,
                        net_used.get(),
                        net_over.get(),
                        super::network::NET_PANICS.with(|c| c.get()),
                        super::network::NET_VERIFY_FAIL.with(|c| c.get())
                    );
                }
                if env_str!("ENOMOTO_T_FOLD_PROF").is_some() { eprintln!("FOLD_PROF mip groups {:.3}s", t0.elapsed().as_secs_f64()); }
                // 2 度目の組み立ては、時間の上限の残り (最初からの経過を引いた分) で切る
                Fold::build(&fold_in(p, Some(&keys), Some(&single)), FoldOpts { max_secs: (opts.max_secs - t0.elapsed().as_secs_f64()).max(0.0), ..opts })
            }
        }
    };
    let Some(f) = f else {
        if log {
            eprintln!(
                "MIP_FOLD: no fold (n {} m {}) in {:.3}s (reason line {}, ratio {:.3})",
                p.n,
                p.m,
                t0.elapsed().as_secs_f64(),
                crate::simplex::lp_fold::LAST_FAIL.with(|c| c.get()),
                crate::simplex::lp_fold::LAST_RATIO.with(|c| c.get())
            );
        }
        return None;
    };
    // 行の組がどれも 1 行だけ (行が 1 本もまとまらない) なら、列の組は係数の同じ列 (平行な列) の集まりで、MIP の前処理が同じ列を
    // まとめる (`parallel columns merged`)。畳んでも前処理と同じ仕事を別の変数の形 (平均・和) でするだけで、neos-2987310-joes
    // (連続列 2943 本、既定 11 秒 → 53 秒) と nw04 (整数の組、12.9 → 15.6 秒) で遅くなったので畳まない
    if f.stats.row_parts == p.m && f.stats.bip_rows == 0 && !fl.contains('p') {
        if log {
            eprintln!("MIP_FOLD: no fold: only parallel columns (n {} -> {}, rows not merged); the MIP presolve merges them", p.n, f.stats.n_red);
        }
        return None;
    }
    // 列が 1 本もまとまらない (構造の列の数が同じで、双極の列もない) なら、行の組は係数の同じ行 (平行な行) の集まりで、MIP の
    // 前処理が同じ行を除く。roll3000 (行 2295 → 2091) と neos-860300 (行 850 → 595) が 58 問の種 1〜3 の全部の回で遅くなったので畳まない
    if f.stats.n_red == p.n && f.stats.bip_cols == 0 && !fl.contains('p') {
        if log {
            eprintln!("MIP_FOLD: no fold: only parallel rows (m {} -> {}, columns not merged); the MIP presolve removes them", p.m, f.stats.m_red);
        }
        return None;
    }
    let r = &f.red;
    let q = MipProblem::from_rows(r.col_lo.clone(), r.col_up.clone(), r.cost.clone(), p.offset + r.offset, p.sense_sign, r.is_int.clone(), r.rows.clone(), r.row_lo.clone(), r.row_up.clone());
    let int_groups = f.stats.int_groups > 0;
    let st = &f.stats;
    let secs = t0.elapsed().as_secs_f64();
    if log {
        eprintln!(
            "MIP_FOLD: n {} -> {}, m {} -> {} (ints {} -> {}, int groups {} with {} cols, bip cols {}, bip rows {}, neg cols {}, absorbed {}) in {:.3}s",
            st.n,
            st.n_red,
            st.m,
            st.m_red,
            p.is_int.iter().filter(|&&b| b).count(),
            q.is_int.iter().filter(|&&b| b).count(),
            st.int_groups,
            st.int_grouped_cols,
            st.bip_cols,
            st.bip_rows,
            st.neg_cols,
            st.absorbed,
            secs
        );
    }
    impl_diag(p, "fold in");
    impl_diag(&q, "fold out");
    impl_diag_members(p, &q, &f);
    Some(MipFold { fold: f, q, int_groups, secs })
}

/// 診断 `ENOMOTO_T_FOLD_TUDUMP=<ディレクトリ>` (既定では使わない。analysis/drcrtu_20261111.md): 整数の組の TU の判定に落ちた行列を
/// 1 つずつファイルに書き出す (問題ごとに先頭の 40 個、非零 50 万以下)。1 行目は `行の数 列の数 新しい組の列の数` (新しい組の列は後ろ)、
/// 2 行目からは列ごとに `行:係数` を空白で並べたもの。ファイル名は `<ENOMOTO_T_FOLD_TUDUMP_TAG>_<番号>.txt`。
fn tu_dump(nrows: usize, cols: &[Vec<(usize, f64)>], new_cols: usize, n_dump: &mut usize) {
    let Some(dir) = env_str!("ENOMOTO_T_FOLD_TUDUMP") else { return };
    let nnz: usize = cols.iter().map(|c| c.len()).sum();
    if *n_dump >= 40 || nnz > 500_000 {
        return;
    }
    let tag = env_str!("ENOMOTO_T_FOLD_TUDUMP_TAG").unwrap_or("p");
    let mut s = format!("{nrows} {} {new_cols}\n", cols.len());
    for c in cols {
        let v: Vec<String> = c.iter().map(|&(i, a)| format!("{i}:{a}")).collect();
        s.push_str(&v.join(" "));
        s.push('\n');
    }
    let _ = std::fs::write(format!("{dir}/{tag}_{:03}.txt", *n_dump), s);
    *n_dump += 1;
}

impl MipFold {
    /// 畳んだ問題の解 y を元の問題の解に戻す (整数の組があれば繊維の LP を解く)。戻せなければ `None`。
    pub fn lift(&self, p: &MipProblem, y: &[f64]) -> Option<Vec<f64>> {
        lift_fold(&self.fold, self.int_groups, p, y)
    }
}

/// [`MipFold::lift`] の本体 (畳み方 `f` と整数の組の有無 `int_groups` だけで戻す。安全網の控え ([`solve_folded_mf`]) が別のスレッドから呼ぶ)
fn lift_fold(f: &Fold, int_groups: bool, p: &MipProblem, y: &[f64]) -> Option<Vec<f64>> {
    {
        let mut x = f.unfold(y);
        if int_groups {
            // 繊維: 1 列だけの整数列は値に固定、整数の組は和 Σ λ_w x_w = y_q + Σ λ_w δ_w を固定、連続列は自由
            let mut lo = p.col_lo.clone();
            let mut up = p.col_up.clone();
            for j in 0..p.n {
                let qq = f.col_red[j];
                let grouped = qq != u32::MAX && f.red_scale[qq as usize] > 1.0;
                if p.is_int[j] && !grouped {
                    let v = x[j].round();
                    lo[j] = v;
                    up[j] = v;
                }
            }
            let mut rows = p.rows.clone();
            let mut rlo = p.row_lo.clone();
            let mut rup = p.row_up.clone();
            for (qq, mem) in f.red_members.iter().enumerate() {
                if f.red_scale[qq] <= 1.0 {
                    continue;
                }
                let mut row: Vec<(usize, f64)> = mem.iter().map(|&w| (w as usize, f.col_sign[w as usize])).collect();
                row.sort_by_key(|e| e.0);
                let s = y[qq].round() + mem.iter().map(|&w| f.col_sign[w as usize] * f.col_off[w as usize]).sum::<f64>();
                rows.push(row);
                rlo.push(s);
                rup.push(s);
            }
            if lift_small() {
                // `ENOMOTO_MIP_FOLD_LIFTSMALL` (既定): 固定した列を右辺に移し、自由な列だけの LP を解く
                x = fiber_lp_small(&lo, &up, &p.cost, &rows, &rlo, &rup)?;
            } else {
                let mut lp = crate::simplex::mip_lp::TwoStageLp::new(&lo, &up, &p.cost, &rows, &rlo, &rup);
                let st = lp.solve(&super::lp::SolveLimits::default());
                if st != super::lp::LpStatus::Optimal {
                    eprintln!("MIP_FOLD: the fiber LP ended with {st:?}");
                    return None;
                }
                x = lp.col_values();
            }
        }
        for j in 0..p.n {
            if p.is_int[j] {
                let v = x[j].round();
                if (x[j] - v).abs() > 1e-6 {
                    eprintln!("MIP_FOLD: lifted value of integer column {j} is not integral ({})", x[j]);
                    return None;
                }
                x[j] = v;
            }
        }
        p.is_feasible(&x, 1e-6).then_some(x)
    }
}

/// `ENOMOTO_MIP_FOLD_LIFTSMALL` (既定は入、`0`・`off` で前の形。analysis/deadline_20261213 の 10 節、HEAD5 の依頼): 畳んだ解を戻す繊維の LP
/// ([`MipFold::lift`]) を、固定した列 (整数の組でない整数列) を右辺に移した自由な列だけの LP にする。前の形は元の問題の全部の列・行の LP を
/// 解き、physiciansched3-3 4T では求解の期限の後に 1.03 秒かかった (この LP は返す解を作るのに要るので期限では止められない)。
/// 戻した解は前の形と同じく元の問題で実行可能性を確かめる ([`MipFold::lift`] の終わり)
fn lift_small() -> bool {
    env_def!("ENOMOTO_MIP_FOLD_LIFTSMALL", "1").is_some()
}

/// [`lift_small`] の LP: `lo[j] == up[j]` の列を値に固定して右辺に移し、自由な列だけで解く。自由な列のない行は落とす (固定した値での
/// 行の破れは、呼ぶ側の元の問題での実行可能性の確かめで見つかる)。最適でなければ `None`。返すのは全部の列の値
fn fiber_lp_small(lo: &[f64], up: &[f64], cost: &[f64], rows: &[Vec<(usize, f64)>], rlo: &[f64], rup: &[f64]) -> Option<Vec<f64>> {
    let n = lo.len();
    let mut x: Vec<f64> = (0..n).map(|j| if lo[j] >= up[j] { lo[j] } else { 0.0 }).collect();
    // 自由な列の新しい番号
    let mut map = vec![usize::MAX; n];
    let mut free: Vec<usize> = Vec::new();
    for j in 0..n {
        if lo[j] < up[j] {
            map[j] = free.len();
            free.push(j);
        }
    }
    if free.is_empty() {
        return Some(x);
    }
    let (mut r2, mut l2, mut u2) = (Vec::new(), Vec::new(), Vec::new());
    for (i, row) in rows.iter().enumerate() {
        let mut k = 0.0;
        let mut nr: Vec<(usize, f64)> = Vec::new();
        for &(j, a) in row {
            if map[j] == usize::MAX {
                k += a * x[j];
            } else {
                nr.push((map[j], a));
            }
        }
        if nr.is_empty() {
            continue;
        }
        r2.push(nr);
        l2.push(rlo[i] - k);
        u2.push(rup[i] - k);
    }
    let lo2: Vec<f64> = free.iter().map(|&j| lo[j]).collect();
    let up2: Vec<f64> = free.iter().map(|&j| up[j]).collect();
    let c2: Vec<f64> = free.iter().map(|&j| cost[j]).collect();
    let mut lp = crate::simplex::mip_lp::TwoStageLp::new(&lo2, &up2, &c2, &r2, &l2, &u2);
    let st = lp.solve(&super::lp::SolveLimits::default());
    if st != super::lp::LpStatus::Optimal {
        eprintln!("MIP_FOLD: the fiber LP ended with {st:?}");
        return None;
    }
    let v = lp.col_values();
    for (k, &j) in free.iter().enumerate() {
        x[j] = v[k];
    }
    Some(x)
}

/// 診断 `ENOMOTO_MIP_FOLD_IMPLDIAG` (analysis/foldpre_20261112.md、解く側は変えない): 問題 `p` の暗黙の整数の本数 (主側だけ、双対側で
/// 増える分、HO2 (OBJINT の `h`) で増える分) と目的関数の刻み (整数列だけ、HO2 の暗黙の整数も使う、さらに固定された列を整数扱い
/// (OBJINT の `f`)) を 1 行出す。`tag` は場所 (`fold in`・`fold out`・`solver`)。
pub fn impl_diag(p: &MipProblem, tag: &str) {
    if env_str!("ENOMOTO_MIP_FOLD_IMPLDIAG").is_none() {
        return;
    }
    let t0 = std::time::Instant::now();
    let cnt = |m: &[bool]| m.iter().zip(&p.is_int).filter(|(a, b)| **a && !**b).count();
    let prim = p.implied_integers_opt(false);
    let dual = p.implied_integers_opt(true);
    let ho2 = p.implied_integers_ho2();
    let ncont = p.is_int.iter().filter(|&&b| !b).count();
    let costed_cont = (0..p.n).filter(|&j| !p.is_int[j] && p.cost[j] != 0.0 && p.col_lo[j] < p.col_up[j]).count();
    let costed_cont_ho2 = (0..p.n).filter(|&j| !ho2[j] && p.cost[j] != 0.0 && p.col_lo[j] < p.col_up[j]).count();
    let st0 = p.objective_step();
    let st_h = p.objective_step_mask(&ho2, None);
    let st_hf = p.objective_step_mask(&ho2, Some((&p.col_lo, &p.col_up)));
    eprintln!(
        "IMPLDIAG {tag}: n {} m {} ints {} conts {} | implied primal {} dual +{} ho2 +{} | costed conts {} (not ho2 {}) | obj step int {:?} h {:?} hf {:?} ({:.2}s)",
        p.n,
        p.m,
        p.n - ncont,
        ncont,
        cnt(&prim),
        cnt(&dual) - cnt(&prim),
        cnt(&ho2) - cnt(&dual),
        costed_cont,
        costed_cont_ho2,
        st0,
        st_h,
        st_hf,
        t0.elapsed().as_secs_f64()
    );
}

/// 診断 `ENOMOTO_MIP_FOLD_IMPLDIAG` の続き: 畳んだ問題の連続列ごとに、元の列 (組の仲間) が全部 (HO2 までの) 暗黙の整数なのに畳んだ列が
/// 暗黙の整数にならない (失われた) 本数と、暗黙の整数とふつうの連続列が混ざった (まとめたせいで失われうる) 本数を出す。
fn impl_diag_members(p: &MipProblem, q: &MipProblem, f: &Fold) {
    if env_str!("ENOMOTO_MIP_FOLD_IMPLDIAG").is_none() {
        return;
    }
    let mp = p.implied_integers_ho2();
    let mq = q.implied_integers_ho2();
    let mut all_impl = vec![true; q.n];
    let mut any_impl = vec![false; q.n];
    let mut size = vec![0usize; q.n];
    for w in 0..p.n {
        let c = f.col_red[w];
        if c == u32::MAX || p.is_int[w] {
            continue;
        }
        let c = c as usize;
        size[c] += 1;
        if mp[w] {
            any_impl[c] = true;
        } else {
            all_impl[c] = false;
        }
    }
    let (mut lost, mut lost_cost, mut mixed, mut kept, mut merged) = (0, 0, 0, 0, 0);
    for c in 0..q.n {
        if q.is_int[c] || size[c] == 0 {
            continue;
        }
        if size[c] >= 2 && any_impl[c] {
            merged += 1;
        }
        if all_impl[c] && any_impl[c] {
            if mq[c] {
                kept += 1;
            } else {
                lost += 1;
                if q.cost[c] != 0.0 {
                    lost_cost += 1;
                }
            }
        } else if any_impl[c] {
            mixed += 1;
        }
    }
    eprintln!("IMPLDIAG members: implied-integer continuous columns of the fold: kept {kept}, lost {lost} (with cost {lost_cost}), mixed with plain continuous {mixed}, merged groups {merged}");
}

/// `ENOMOTO_MIP_FOLD`: 畳んで `solve` で解き、元に戻す。畳まないなら `None`。安全網に外れたら残りの時間で元を `solve` で解く。
pub fn solve_folded(p: &MipProblem, time_limit: f64, verbose: bool, solve: &dyn Fn(&MipProblem, f64) -> MipResult) -> Option<MipResult> {
    with_fold_time(time_limit, || solve_folded_inner(p, time_limit, verbose, solve))
}

fn solve_folded_inner(p: &MipProblem, time_limit: f64, verbose: bool, solve: &dyn Fn(&MipProblem, f64) -> MipResult) -> Option<MipResult> {
    if flags().is_some_and(|f| f.contains('c')) {
        // 数えるだけ (畳んだ数を出して解かずに終える)
        let _ = try_fold(p, true);
        return Some(MipResult { status: MipStatus::NotSolved, x: None, objective: None, best_bound: f64::NEG_INFINITY, nodes: 0, lp_iterations: 0 });
    }
    let mf = try_fold(p, verbose)?;
    Some(solve_folded_mf(p, mf, time_limit, verbose, solve))
}

/// [`solve_folded`] の本体 (畳んだ `mf` を受け取る)。
fn solve_folded_mf(p: &MipProblem, mf: MipFold, time_limit: f64, verbose: bool, solve: &dyn Fn(&MipProblem, f64) -> MipResult) -> MipResult {
    let t0 = std::time::Instant::now();
    // 診断 `ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2=ファイル`: 書き出す列は畳んだ後の番号なので、元の列 w ごとの `畳んだ列 λ δ 倍率` を `ファイル.fold` に書く
    // (y_q = 倍率 × 組の λ (x − δ) の平均。双極の列の番号は 4294967295。analysis/presolcut_20261228)
    if let Some(path) = env_str!("ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2").map(|f| format!("{f}.fold")).filter(|f| !std::path::Path::new(f).exists()) {
        let f = &mf.fold;
        let _ = std::fs::write(path, (0..f.col_red.len()).map(|w| {
            let q = f.col_red[w];
            format!("{q} {:e} {:e} {:e}\n", f.col_sign[w], f.col_off[w], if q == u32::MAX { 1.0 } else { f.red_scale[q as usize] })
        }).collect::<String>());
    }
    // 整数の組で畳んだ問題は元の問題の緩和になりうる: 木が暫定解を受け取るたびに元の問題へ戻して確かめ、戻して一番良いものを持つ
    // ([`super::origchk::capture_begin`])。最後の解を戻すと値が悪くなるときに、途中の解の方が良ければそれを使う。畳んだ値は元の値では
    // ないので診断 `MIP-INC` には出さず ([`super::FOLD_RELAX`])、戻した値を出す
    let relax = mf.int_groups;
    if relax {
        super::FOLD_RELAX.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
    }
    let cap = relax.then(|| {
        let (fold, pa) = (mf.fold.clone(), std::sync::Arc::new(p.clone()));
        let lift: super::origchk::Lifter = std::sync::Arc::new(move |y: &[f64]| lift_fold(&fold, true, &pa, y).map(|x| (pa.objective(&x), x)));
        super::origchk::capture_begin(&mf.q, lift)
    });
    let mut r = solve(&mf.q, (time_limit - mf.secs).max(0.0));
    let best_cap = cap.and_then(super::origchk::capture_end);
    if relax {
        super::FOLD_RELAX.fetch_sub(1, std::sync::atomic::Ordering::Relaxed);
    }
    if verbose || env_str!("ENOMOTO_MIP_LOG").is_some() {
        if let Some((z, _)) = &best_cap {
            eprintln!("MIP_FOLD: the best solution from the folded tree lifts to {}", p.sense_sign * z);
        }
    }
    let best_cap = || best_cap.clone();
    let left = || (time_limit - mf.secs - t0.elapsed().as_secs_f64()).max(0.0);
    // 元の問題を解き直す。解き直しに解がない・`keep` より悪いとき (残りの時間がない) は、`keep` (元の問題で実行可能) を残す。
    // 残さなかった版では、畳んだ問題の木が締め切りの間際に畳んだ値の小さい解 (LCG のスレッドの解) を受け取って「最適」で終わると、
    // 残り 0 秒の解き直しが解なしで返り、ノード 0・暫定解なし・下界 -inf の結果になった (neos-3083784-nive の 4T、
    // analysis/slow_coll_20261219/neos-3083784-nive.md)
    let fallback = |why: &str, keep: Option<(f64, Vec<f64>)>, r: &MipResult| {
        eprintln!("MIP_FOLD: safety net: {why}; solving the original ({:.2}s left)", left());
        let mut f = solve(p, left());
        if let Some((z, x)) = keep {
            let fz = f.x.as_ref().map(|y| p.objective(y));
            if fz.is_none_or(|fz| fz > z) {
                eprintln!("MIP_FOLD: safety net: keeping the lifted solution {} (the re-solve of the original gave {:?})", p.sense_sign * z, fz.map(|v| p.sense_sign * v));
                if f.x.is_none() {
                    f.status = MipStatus::TimeLimit;
                }
                f.objective = Some(z);
                f.x = Some(x);
                f.nodes += r.nodes;
                f.lp_iterations += r.lp_iterations;
            }
        }
        f
    };
    match r.status {
        MipStatus::Infeasible => return r,
        MipStatus::Unbounded | MipStatus::InfeasibleOrUnbounded if !mf.int_groups => return r,
        MipStatus::Unbounded | MipStatus::InfeasibleOrUnbounded | MipStatus::NotSolved if r.x.is_none() => return fallback("the folded problem gave no solution", best_cap(), &r),
        _ => {}
    }
    if let Some(y) = r.x.take() {
        let zr = r.objective.unwrap_or(mf.q.objective(&y));
        let tl = std::time::Instant::now();
        let lifted = mf.lift(p, &y);
        if verbose || crate::mip::solver::end_diag_pub() {
            eprintln!("MIP_FOLD: lift {:.3}s", tl.elapsed().as_secs_f64());
        }
        match lifted {
            Some(mut x) => {
                let mut z = p.objective(&x);
                if verbose || !flags().is_some_and(|f| f.contains('q')) {
                    eprintln!("MIP_FOLD: lifted solution objective {} (folded {}), status {:?}", p.sense_sign * z, p.sense_sign * zr, r.status);
                }
                if z > zr + 1e-6 * (1.0 + zr.abs()) {
                    // 整数の組で戻した解が畳んだ問題の値より悪い: 途中の解から戻したものの方が良ければそちらにする
                    if let Some((zc, xc)) = best_cap().filter(|(zc, _)| *zc < z) {
                        eprintln!("MIP_FOLD: a solution kept from the folded tree lifts to {} (better than the last one)", p.sense_sign * zc);
                        (z, x) = (zc, xc);
                    }
                    // 最適の証明にならない
                    if r.status == MipStatus::Optimal {
                        let keep = p.is_feasible(&x, 1e-6).then_some((z, x));
                        return fallback("the lifted solution is worse than the folded optimum", keep, &r);
                    }
                }
                r.objective = Some(z);
                r.x = Some(x);
            }
            None => return fallback("the lifted solution is not feasible", best_cap(), &r),
        }
    }
    r
}

/// 試作 (既定では使わない): 値の文字 `P` (前処理 → 畳む。畳んだ問題は前処理をかけずに解く) と `Q` (前処理 → 畳む → 前処理) で、
/// MIP の前処理をかけた問題を畳む (論文は PaPILO の後に畳む)。どちらもなければ今まで通り元の問題を畳む ([`solve_folded`]、畳む → 前処理)。
/// 戻すのは 3 段 (畳んだ問題の後処理 → 配る (整数の組は繊維の LP) → 前の前処理の後処理) で、最後に元の問題での実行可能性を確かめる。
/// `solve` は前処理をかける求解、`solve_np` はかけない求解。
pub fn solve_folded_any(
    p: &MipProblem,
    time_limit: f64,
    verbose: bool,
    solve: &dyn Fn(&MipProblem, f64) -> MipResult,
    solve_np: &dyn Fn(&MipProblem, f64) -> MipResult,
) -> Option<MipResult> {
    with_fold_time(time_limit, || solve_folded_any_inner(p, time_limit, verbose, solve, solve_np))
}

fn solve_folded_any_inner(
    p: &MipProblem,
    time_limit: f64,
    verbose: bool,
    solve: &dyn Fn(&MipProblem, f64) -> MipResult,
    solve_np: &dyn Fn(&MipProblem, f64) -> MipResult,
) -> Option<MipResult> {
    let fl = flags()?;
    let pre_p = fl.contains('P');
    // 後の求解: P は前処理なし、Q (と既定) は前処理あり
    let leaf: &dyn Fn(&MipProblem, f64) -> MipResult = if fl.contains('Q') || !pre_p && !fl.contains('B') { solve } else { solve_np };
    if fl.contains('A') {
        // 試作 `A` (analysis/foldpre_20261112.md、既定では使わない): 前後 (`BQ`) の 2 段目を、前処理した問題を畳んでみて自由な列が
        // `ENOMOTO_T_FOLD_STAGE2_MIN` (既定 0.05) 以上減るときだけかける。減らなければ前処理をもう一度かける今の求解に戻す
        // (畳むための前処理 1 回分が無駄になる)。前で畳めなくても後の判定はする
        let min: f64 = tunable!("ENOMOTO_T_FOLD_STAGE2_MIN", 0.05, f64);
        let inner = |q: &MipProblem, t: f64| -> MipResult {
            let t1 = std::time::Instant::now();
            match solve_folded_gated(q, t, verbose, solve, min) {
                Some(r) => r,
                None => solve(q, (t - t1.elapsed().as_secs_f64()).max(0.0)),
            }
        };
        if let Some(r) = solve_folded(p, time_limit, verbose, &inner) {
            return Some(r);
        }
        let t1 = std::time::Instant::now();
        return Some(match solve_folded_gated(p, time_limit, verbose, solve, min) {
            Some(r) => r,
            None => solve(p, (time_limit - t1.elapsed().as_secs_f64()).max(0.0)),
        });
    }
    if fl.contains('N') {
        // 試作 `N` (analysis/foldpre_20261112.md、既定では使わない): 畳む → 前処理 → 畳む → 前処理 → … を畳めなくなるまで (畳みの比が
        // 小さくならない、または段数 `ENOMOTO_T_FOLD_STAGES` (既定 8)) 繰り返す。最後は前処理ありで解く。戻すときは段を逆にたどる
        // (各段は繊維の LP と前処理の後処理、どちらも安全網つき)。前で畳めなければ前処理から始める。`c` なら段ごとの大きさを数えるだけ。
        let maxd: usize = tunable!("ENOMOTO_T_FOLD_STAGES", 8usize, usize);
        if fl.contains('c') {
            count_stages(p, maxd);
            return Some(MipResult { status: MipStatus::NotSolved, x: None, objective: None, best_bound: f64::NEG_INFINITY, nodes: 0, lp_iterations: 0 });
        }
        let inner = |q: &MipProblem, t: f64| -> MipResult {
            let t1 = std::time::Instant::now();
            match pre_rec(q, t, verbose, solve, 2, maxd) {
                Some(r) => r,
                None => solve(q, (t - t1.elapsed().as_secs_f64()).max(0.0)),
            }
        };
        if let Some(r) = solve_folded(p, time_limit, verbose, &inner) {
            return Some(r);
        }
        return pre_rec(p, time_limit, verbose, solve, 1, maxd);
    }
    if fl.contains('B') {
        // 試作 `B` (analysis/foldpre_20261112.md、既定では使わない): 前と後の両方。元の問題を畳み、畳んだ問題を前処理してもう一度畳む
        // (後は `Q` があれば 前処理 → 畳む → 前処理、なければ `P` と同じ 前処理 → 畳む)。後で畳めなければ畳んだ問題をふつうに解く。
        // 前で畳めなければ後だけ。
        let inner = |q: &MipProblem, t: f64| -> MipResult {
            let t1 = std::time::Instant::now();
            match solve_folded_pre(q, t, verbose, solve, leaf) {
                Some(r) => r,
                None => solve(q, (t - t1.elapsed().as_secs_f64()).max(0.0)),
            }
        };
        if let Some(r) = solve_folded(p, time_limit, verbose, &inner) {
            return Some(r);
        }
        return solve_folded_pre(p, time_limit, verbose, solve, leaf);
    }
    if !pre_p && !fl.contains('Q') {
        return solve_folded(p, time_limit, verbose, solve);
    }
    solve_folded_pre(p, time_limit, verbose, solve, leaf)
}

/// `N` の段 `d` (1 から): 前処理して畳み、畳んだ問題を段 `d + 1` に渡す (`maxd` 段を越えたら前処理ありで解く)。畳まないなら `None`。
fn pre_rec(p: &MipProblem, time_limit: f64, verbose: bool, solve: &dyn Fn(&MipProblem, f64) -> MipResult, d: usize, maxd: usize) -> Option<MipResult> {
    let inner = |q: &MipProblem, t: f64| -> MipResult {
        if d < maxd {
            let t1 = std::time::Instant::now();
            if let Some(r) = pre_rec(q, t, verbose, solve, d + 1, maxd) {
                return r;
            }
            return solve(q, (t - t1.elapsed().as_secs_f64()).max(0.0));
        }
        solve(q, t)
    };
    solve_folded_pre(p, time_limit, verbose, solve, &inner)
}

/// `N` と `c`: 段ごとに (畳む、前処理) の後の自由な列 (下限 < 上限) と行の数を 1 行ずつ出す。比べ用に、畳まずに前処理だけの大きさも出す。
fn count_stages(p: &MipProblem, maxd: usize) {
    let free = |q: &MipProblem| (0..q.n).filter(|&j| q.col_lo[j] < q.col_up[j]).count();
    let t0 = std::time::Instant::now();
    if let Some((q, _)) = super::presolve_for_fold(p, false) {
        eprintln!("MIP_FOLD_STAGE base: presolve only: free cols {} -> {}, m {} -> {}", free(p), free(&q), p.m, q.m);
    }
    let mut cur = p.clone();
    for d in 1..=maxd {
        let (n0, m0) = (free(&cur), cur.m);
        match try_fold(&cur, false) {
            Some(mf) => {
                eprintln!("MIP_FOLD_STAGE {d}: fold: free cols {n0} -> {}, m {m0} -> {} ({:.2}s)", free(&mf.q), mf.q.m, t0.elapsed().as_secs_f64());
                cur = mf.q;
            }
            None => {
                eprintln!("MIP_FOLD_STAGE {d}: no fold: free cols {n0}, m {m0}");
                if d > 1 {
                    break;
                }
            }
        }
        let (n1, m1) = (free(&cur), cur.m);
        match super::presolve_for_fold(&cur, false) {
            Some((q, _)) => {
                eprintln!("MIP_FOLD_STAGE {d}: presolve: free cols {n1} -> {}, m {m1} -> {} ({:.2}s)", free(&q), q.m, t0.elapsed().as_secs_f64());
                cur = q;
            }
            None => break,
        }
    }
}

/// `A` の後の段: 前処理して畳んでみて、自由な列が `min` の割合以上減るなら畳んだ問題を前処理ありで解いて戻す。減らない・畳めないなら `None`。
fn solve_folded_gated(p: &MipProblem, time_limit: f64, verbose: bool, solve: &dyn Fn(&MipProblem, f64) -> MipResult, min: f64) -> Option<MipResult> {
    let fl = flags()?;
    let t0 = std::time::Instant::now();
    let (prob, unpre) = super::presolve_for_fold(p, false)?;
    let free = |q: &MipProblem| (0..q.n).filter(|&j| q.col_lo[j] < q.col_up[j]).count();
    let mf = try_fold(&prob, verbose)?;
    let (f0, f1) = (free(&prob), free(&mf.q));
    let ok = (f1 as f64) <= (1.0 - min) * f0 as f64;
    if verbose || !fl.contains('q') || env_str!("ENOMOTO_MIP_LOG").is_some() {
        eprintln!("MIP_FOLD: stage 2 gate: free cols {f0} -> {f1} ({}) after the presolve in {:.3}s", if ok { "fold" } else { "skip" }, t0.elapsed().as_secs_f64());
    }
    if !ok {
        return None;
    }
    let mut r = solve_folded_mf(&prob, mf, (time_limit - t0.elapsed().as_secs_f64()).max(0.0), verbose, solve);
    if let Some(xr) = r.x.take() {
        let mut x = unpre(&xr);
        for j in 0..p.n {
            if p.is_int[j] {
                x[j] = x[j].round();
            }
        }
        if p.is_feasible(&x, 1e-6) {
            let z = p.objective(&x);
            r.best_bound += z - prob.objective(&xr);
            r.objective = Some(z);
            r.x = Some(x);
        } else {
            let left = (time_limit - t0.elapsed().as_secs_f64()).max(0.0);
            eprintln!("MIP_FOLD: safety net: the solution mapped back through the presolve is not feasible; solving the original ({left:.2}s left)");
            return Some(solve(p, left));
        }
    }
    Some(r)
}

/// `P`・`Q` の本体: 前処理してから畳み、畳んだ問題を `inner` で解く (P は前処理なし、Q は前処理あり)。畳まないなら `None`。
fn solve_folded_pre(
    p: &MipProblem,
    time_limit: f64,
    verbose: bool,
    solve: &dyn Fn(&MipProblem, f64) -> MipResult,
    inner: &dyn Fn(&MipProblem, f64) -> MipResult,
) -> Option<MipResult> {
    let fl = flags()?;
    let t0 = std::time::Instant::now();
    let (prob, unpre) = super::presolve_for_fold(p, false)?;
    let secs_pre = t0.elapsed().as_secs_f64();
    if verbose || !fl.contains('q') {
        eprintln!("MIP_FOLD: presolved before folding: n {} -> {}, m {} -> {} in {:.3}s", p.n, prob.n, p.m, prob.m, secs_pre);
    }
    let mut r = solve_folded(&prob, (time_limit - secs_pre).max(0.0), verbose, inner)?;
    if let Some(xr) = r.x.take() {
        let mut x = unpre(&xr);
        for j in 0..p.n {
            if p.is_int[j] {
                x[j] = x[j].round();
            }
        }
        if p.is_feasible(&x, 1e-6) {
            let z = p.objective(&x);
            r.best_bound += z - prob.objective(&xr);
            r.objective = Some(z);
            r.x = Some(x);
        } else {
            let left = (time_limit - t0.elapsed().as_secs_f64()).max(0.0);
            eprintln!("MIP_FOLD: safety net: the solution mapped back through the presolve is not feasible; solving the original ({left:.2}s left)");
            return Some(solve(p, left));
        }
    }
    Some(r)
}

thread_local! {
    /// 診断 `ENOMOTO_MIP_FOLD_COUNT`: 直前の [`try_fold_with`] で認めた整数の組の数と、外した数の理由ごとの内訳 (V_R の行が残る・±1 でない係数・TU)
    static COUNT_GROUPS: std::cell::Cell<[usize; 4]> = const { std::cell::Cell::new([0; 4]) };
    /// 同: いま入っているサブ MIP の番号の列 (入れ子なら後ろが内側)、番号の続き、数えに使った秒の和
    static COUNT_STACK: std::cell::RefCell<(Vec<usize>, usize, f64)> = const { std::cell::RefCell::new((Vec::new(), 0, 0.0)) };
}

/// 診断 `ENOMOTO_MIP_FOLD_COUNT`: サブ MIP 1 回の区間。終わりに番号・入れ子の深さ・秒 (数えに使った秒を除く)・手間を 1 行出す。
pub struct CountSpan {
    t0: std::time::Instant,
    tk0: f64,
    c0: f64,
}

impl CountSpan {
    pub fn enter() -> Option<CountSpan> {
        env_str!("ENOMOTO_MIP_FOLD_COUNT")?;
        let c0 = COUNT_STACK.with(|c| {
            let mut c = c.borrow_mut();
            c.1 += 1;
            let id = c.1;
            c.0.push(id);
            c.2
        });
        Some(CountSpan { t0: std::time::Instant::now(), tk0: crate::ticks::total(), c0 })
    }
}

impl Drop for CountSpan {
    fn drop(&mut self) {
        COUNT_STACK.with(|c| {
            let mut c = c.borrow_mut();
            let id = c.0.pop().unwrap_or(0);
            eprintln!(
                "MIP_FOLD_COUNT span: id {id} depth {} secs {:.4} work {:.4}",
                c.0.len(),
                self.t0.elapsed().as_secs_f64() - (c.2 - self.c0),
                crate::ticks::total() - self.tk0
            );
        });
    }
}

/// 試作 `ENOMOTO_MIP_FOLD_COUNT` (診断、既定では使わない。analysis/drcr2_20261111.md の (3)): 分枝・固定の後のノード、サブ MIP、再スタートの後の
/// 問題で、畳める構造がどれだけ出るかを数えて 1 行出す (畳みはしない)。固定された列は右辺に移してから、規則 (平行な列・行だけなら畳まない)
/// を外した `rip` の手順で畳んだときの大きさを数える。`tag` は場所 (`node d=10`・`submip`・`restart 1` など)。
pub fn count_hook(p: &MipProblem, lo: &[f64], up: &[f64], tag: &str) {
    if env_str!("ENOMOTO_MIP_FOLD_COUNT").is_none() {
        return;
    }
    let t0 = std::time::Instant::now();
    // 固定された列を除き、行の範囲をずらす
    let keep: Vec<bool> = (0..p.n).map(|j| lo[j] < up[j]).collect();
    let mut newid = vec![usize::MAX; p.n];
    let mut k = 0;
    for j in 0..p.n {
        if keep[j] {
            newid[j] = k;
            k += 1;
        }
    }
    let mut rows = Vec::with_capacity(p.m);
    let (mut rlo, mut rup) = (Vec::with_capacity(p.m), Vec::with_capacity(p.m));
    for i in 0..p.m {
        let mut sh = 0.0;
        let mut r = Vec::new();
        for &(j, a) in &p.rows[i] {
            if keep[j] {
                r.push((newid[j], a));
            } else {
                sh += a * lo[j];
            }
        }
        if r.is_empty() {
            continue;
        }
        rows.push(r);
        rlo.push(p.row_lo[i] - sh);
        rup.push(p.row_up[i] - sh);
    }
    let pick = |v: &[f64]| -> Vec<f64> { (0..p.n).filter(|&j| keep[j]).map(|j| v[j]).collect() };
    let q = MipProblem::from_rows(pick(lo), pick(up), pick(&p.cost), 0.0, p.sense_sign, (0..p.n).filter(|&j| keep[j]).map(|j| p.is_int[j]).collect(), rows, rlo, rup);
    COUNT_GROUPS.with(|c| c.set([0; 4]));
    // 今の既定 (`rinq`) と同じ TU の判定に `p` を足す
    let r = try_fold_with(&q, false, "ripnq");
    let g = COUNT_GROUPS.with(|c| c.get());
    let secs = t0.elapsed().as_secs_f64();
    let id = COUNT_STACK.with(|c| {
        let mut c = c.borrow_mut();
        c.2 += secs;
        c.0.last().copied().unwrap_or(0)
    });
    let tail = format!("in {secs:.4}s; id {id}, groups ok {} vr {} pm1 {} tu {}", g[0], g[1], g[2], g[3]);
    match r {
        Some(f) => {
            let st = &f.fold.stats;
            eprintln!(
                "MIP_FOLD_COUNT {tag}: free n {} m {} (of n {}) -> n {} m {} (int groups {} with {} cols, bip cols {}, bip rows {}) {tail}",
                q.n, q.m, p.n, st.n_red, st.m_red, st.int_groups, st.int_grouped_cols, st.bip_cols, st.bip_rows
            );
        }
        None => eprintln!("MIP_FOLD_COUNT {tag}: free n {} m {} (of n {}) -> no fold {tail}", q.n, q.m, p.n),
    }
}

thread_local! {
    /// [`count_hook`] で数えたノードの深さ (同じ深さは 1 回だけ)
    static COUNTED_DEPTHS: std::cell::RefCell<Vec<usize>> = const { std::cell::RefCell::new(Vec::new()) };
}

/// ノードで数える (`ENOMOTO_MIP_FOLD_COUNT`、深さ 0・5・10・20・30・50 の最初のノードで 1 回ずつ)。
pub fn count_node(p: &MipProblem, lo: &[f64], up: &[f64], depth: usize) {
    if env_str!("ENOMOTO_MIP_FOLD_COUNT").is_none() || ![0usize, 5, 10, 20, 30, 50].contains(&depth) {
        return;
    }
    if COUNTED_DEPTHS.with(|c| {
        let mut c = c.borrow_mut();
        if c.contains(&depth) {
            true
        } else {
            c.push(depth);
            false
        }
    }) {
        return;
    }
    count_hook(p, lo, up, &format!("node d={depth}"));
}
