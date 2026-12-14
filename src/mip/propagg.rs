//! 試作 `ENOMOTO_MIP_PROPAGG` (既定では使わない。analysis/nodewarm_20261129 の 12 節、利用者の案の (c)): 伝播向けの集約。
//!
//! カット生成の経路集約 ([`Solver::path_aggregation`]) と同じく、行を 1 本選び、集約した行に残った列を、それを含む別の行で打ち消すことを
//! 最大 [`PATH_AGG_MAX_LEN`] 段繰り返し、各段の集約した行に CMIR の丸め ([`cmir_any`]) と仕上げ (係数の締め付けなど、[`finish_cut_any`])
//! をかける。違いは 2 つ:
//! - 打ち消す列の選び方: LP 解で境界から遠い連続列ではなく、活動量の幅 |係数| × (上限 − 下限) (大域的な境界) が最も広い列 (整数・連続とも)。
//!   幅の広い列は行の伝播を止めている列なので、それを消すと残りの列が締まりやすい。
//! - 出来た行は LP 解を切るかどうかによらず、伝播専用の行としてカットプールに入れる ([`Solver::add_prop_row`]。LP には入れない)。
//!
//! 集約の元は、元の問題の行・LP に入っているカット・カットプールのカット (どれも大域的に成り立つ)・すでに作った伝播専用の行。
//! 不等式は向きをそろえ、重みが非負になる側だけを使う (行 `l <= a x <= u` は重み w > 0 なら `a x <= u`、w < 0 なら `l` の側)。
//! 出来た行のうち、すでにある伝播専用の行や同じ回に作った行とほぼ平行なもの (カットの選択と同じ平行度 [`cut_parallelism`] と上限
//! `ENOMOTO_T_CUTSEL_MAXPAR`) は捨てる。根のカットのループの後に主が 1 回だけ回す。

use super::cuts::{cmir_any, CutVars};
use super::lp_api::MipLp;
use super::separation::{cut_parallelism, finish_cut_any, PATH_AGG_MAX_LEN, PATH_AGG_MAX_ROW_LEN};
use super::solver::Solver;

/// `ENOMOTO_MIP_PROPAGG` が入っているか (`0`・`off` は切)
pub(super) fn on() -> bool {
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *ON.get_or_init(|| env_str!("ENOMOTO_MIP_PROPAGG").is_some_and(|v| v != "0" && v != "off"))
}

/// 集約の元の行の種類 (診断で数える): 元の問題の行・カット (LP の行とカットプール)・伝播専用の行
const SRC_ROW: u8 = 0;
const SRC_CUT: u8 = 1;
const SRC_PROP: u8 = 2;

impl<L: MipLp> Solver<'_, L> {
    /// 伝播向けの集約 (モジュールの説明)。作った伝播専用の行の数を返す
    pub(super) fn propagg_root(&mut self) -> usize {
        if !on() || self.params.submip || self.snap.is_some() || self.time_up() {
            return 0;
        }
        let t0 = std::time::Instant::now();
        let p = self.p;
        let n = p.n;
        // 集約の元: (係数 (列の昇順), 下限, 上限, 種類)
        let mut src: Vec<(Vec<(usize, f64)>, f64, f64, u8)> = Vec::new();
        for i in 0..p.m {
            src.push((p.rows[i].clone(), p.row_lo[i], p.row_up[i], SRC_ROW));
        }
        for i in p.m..self.lp.num_rows() {
            let (l, u) = self.lp.row_bounds(i);
            let mut r = self.lp.row(i);
            r.sort_by_key(|e| e.0);
            src.push((r, l, u, SRC_CUT));
        }
        for k in 0..self.cut_pool.len() {
            let mut r = self.cut_pool[k].0.to_vec();
            r.sort_by_key(|e| e.0);
            src.push((r, f64::NEG_INFINITY, self.cut_pool[k].1, if self.pool_prop[k] { SRC_PROP } else { SRC_CUT }));
        }
        let lo = self.dom.global_lo.clone();
        let up = self.dom.global_up.clone();
        let width = |j: usize| up[j] - lo[j];
        // 列 → それを含む元の行 (長い行は使わない。経路集約と同じ上限)
        let mut col_rows: Vec<Vec<usize>> = vec![Vec::new(); n];
        for (i, r) in src.iter().enumerate() {
            if r.0.len() <= PATH_AGG_MAX_ROW_LEN {
                for &(j, _) in &r.0 {
                    col_rows[j].push(i);
                }
            }
        }
        // CMIR に渡す変数 (分離と同じく大域的な境界、整数の印は `cut_int`。暗黙の整数の列の境界は丸める)
        let mut is_int = self.smat.cut_int.clone();
        let (mut clo, mut cup) = (lo.clone(), up.clone());
        for j in 0..n {
            if is_int[j] && !p.is_int[j] {
                clo[j] = (clo[j] - super::domain::FEASTOL).ceil();
                cup[j] = (cup[j] + super::domain::FEASTOL).floor();
            }
            if !self.smat.cut_imp.is_empty() && self.smat.cut_imp[j] {
                is_int[j] = false;
            }
        }
        let x = self.lp.col_values();
        let vars = CutVars { lo: &clo, up: &cup, is_int: &is_int, x: &x[..n], vb: None, imp: None };
        let inc = self.incumbent.as_ref().map(|(_, v)| v.clone());
        let maxpar = tunable!("ENOMOTO_T_CUTSEL_MAXPAR", 0.3, f64);
        // 始点の数は経路集約と同じ上限
        let max_starts = tunable!("ENOMOTO_T_MIP_PATH_STARTS", 1000usize, usize);
        let mut scratch = vec![0.0f64; n];
        let mut agg = vec![0.0f64; n];
        let mut in_agg = vec![false; n];
        let mut touched: Vec<usize> = Vec::new();
        let mut used = vec![false; src.len()];
        // 作った行 (係数, 右辺) と、その元の行の種類の数
        let mut made: Vec<(Vec<(usize, f64)>, f64)> = Vec::new();
        let mut made_src = [0u64; 3];
        let mut stats = [0u64; 4]; // [始点, 集約した段, 丸めが作れた, 平行で捨てた]
        let existing: Vec<Vec<(usize, f64)>> = (0..self.cut_pool.len()).filter(|&k| self.pool_prop[k]).map(|k| {
            let mut r = self.cut_pool[k].0.to_vec();
            r.sort_by_key(|e| e.0);
            r
        }).collect();
        let mut starts = 0usize;
        for start in 0..src.len() {
            if starts >= max_starts || (start % 64 == 0 && self.time_up()) {
                break;
            }
            let (row, l, u, _) = &src[start];
            if row.len() < 2 || row.len() > PATH_AGG_MAX_ROW_LEN {
                continue;
            }
            // 始点の向き: 上側が有限なら a x <= u、そうでなければ −a x <= −l
            let (sign, mut rhs) = if u.is_finite() {
                (1.0, *u)
            } else if l.is_finite() {
                (-1.0, -*l)
            } else {
                continue;
            };
            starts += 1;
            stats[0] += 1;
            for &j in &touched {
                agg[j] = 0.0;
                in_agg[j] = false;
            }
            touched.clear();
            let mut path: Vec<(usize, f64)> = vec![(start, sign)];
            used[start] = true;
            for &(j, a) in row {
                if !in_agg[j] {
                    in_agg[j] = true;
                    touched.push(j);
                }
                agg[j] += sign * a;
            }
            for step in 0..PATH_AGG_MAX_LEN {
                if step > 0 {
                    stats[1] += 1;
                    let amax = touched.iter().fold(0.0f64, |mx, &j| mx.max(agg[j].abs()));
                    let base: Vec<(usize, f64)> = touched.iter().filter(|&&j| agg[j].abs() > 1e-9 * amax.max(1.0)).map(|&j| (j, agg[j])).collect();
                    if let Some(raw) = cmir_any(&vars, &base, rhs) {
                        if let Some((mut c, r)) = finish_cut_any(raw, n, &self.smat.cut_int, &lo, &up, &x[..n], inc.as_deref(), &mut scratch) {
                            stats[2] += 1;
                            c.sort_by_key(|e| e.0);
                            let par = existing.iter().chain(made.iter().map(|m| &m.0)).any(|e| cut_parallelism(&c, e) > maxpar);
                            if par {
                                stats[3] += 1;
                            } else {
                                for &(i, _) in &path {
                                    made_src[src[i].3 as usize] += 1;
                                }
                                made.push((c, r));
                            }
                        }
                    }
                }
                // 打ち消す列: 活動量の幅 |係数| × 幅 が最も広いもの
                let amax = touched.iter().fold(0.0f64, |mx, &j| mx.max(agg[j].abs()));
                let mut best: Option<(usize, f64)> = None;
                for &j in &touched {
                    if agg[j].abs() <= 1e-9 * amax.max(1.0) || !(width(j) > 0.0) {
                        continue;
                    }
                    let w = agg[j].abs() * width(j);
                    if best.is_none_or(|(_, bw)| w > bw) {
                        best = Some((j, w));
                    }
                }
                let Some((j, _)) = best else { break };
                // 相手の行: 未使用で j を含み、重みの向きの側が有限なもの。短い行を優先 (集約した行が密にならないよう)
                let mut pick: Option<(usize, f64, usize)> = None;
                for &i in &col_rows[j] {
                    if used[i] {
                        continue;
                    }
                    let (ref r, rl, ru, _) = src[i];
                    let Some(&(_, arj)) = r.iter().find(|&&(k, _)| k == j) else { continue };
                    if arj.abs() < 1e-9 {
                        continue;
                    }
                    let w = -agg[j] / arj;
                    if !((w > 0.0 && ru.is_finite()) || (w < 0.0 && rl.is_finite())) {
                        continue;
                    }
                    if pick.is_none_or(|(_, _, len)| r.len() < len) {
                        pick = Some((i, w, r.len()));
                    }
                }
                let Some((ri, w, _)) = pick else { break };
                // 重みの比が大きすぎる集約は数値的に危ないので止める (経路集約と同じ)
                let wmax = path.iter().fold(w.abs(), |mx, &(_, v)| mx.max(v.abs()));
                let wmin = path.iter().fold(w.abs(), |mn, &(_, v)| mn.min(v.abs()));
                if wmax / wmin > 1e4 {
                    break;
                }
                used[ri] = true;
                path.push((ri, w));
                let (ref r, rl, ru, _) = src[ri];
                for &(k, a) in r {
                    if !in_agg[k] {
                        in_agg[k] = true;
                        touched.push(k);
                    }
                    agg[k] += w * a;
                }
                rhs += if w > 0.0 { w * ru } else { w * rl };
                agg[j] = 0.0;
            }
            for &(i, _) in &path {
                used[i] = false;
            }
        }
        let added0 = self.pool_prop.iter().filter(|&&b| b).count();
        for (c, r) in &made {
            self.add_prop_row(c, *r);
        }
        let added = self.pool_prop.iter().filter(|&&b| b).count() - added0;
        let msg = format!(
            "MIP: PROPAGG: starts {}, aggregated rows {}, rounded {}, parallel dropped {}, propagation rows added {added} (source rows: original {}, cuts {}, propagation rows {}) ({:.3}s)",
            stats[0],
            stats[1],
            stats[2],
            stats[3],
            made_src[SRC_ROW as usize],
            made_src[SRC_CUT as usize],
            made_src[SRC_PROP as usize],
            t0.elapsed().as_secs_f64()
        );
        if self.params.verbose {
            eprintln!("{msg}");
        }
        if let Some(f) = env_str!("ENOMOTO_MIP_PROPROW_STATS") {
            use std::io::Write as _;
            if let Ok(mut fh) = std::fs::OpenOptions::new().create(true).append(true).open(f) {
                let _ = writeln!(fh, "{msg}");
            }
        }
        added
    }
}
