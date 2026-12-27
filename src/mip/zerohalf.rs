//! {0, 1/2}-Chvátal-Gomory カット (zerohalf、SCIP の `sepa_zerohalf.c` を簡略化したもの)。
//!
//! 整数変数だけ・整数係数・整数右辺の行 `a_i x <= b_i` を、変数を LP 値に近い方の境界で置き換えた
//! `x' >= 0` の空間で mod 2 で扱う。行の部分集合 R に乗数 1/2 を掛けて足し丸めると
//! `sum_j floor(c_j / 2) x'_j <= floor(beta / 2)` (`c = sum_R a_i`、`beta = sum_R b'_i`) が成り立ち、
//! beta が奇数なら LP 点での違反量は `(1 - sum_R s_i - sum_{c_j 奇数} x'_j) / 2` (`s_i` は行の余裕)。
//! R は SCIP と同じく、余裕 0 の行を軸にした mod 2 のガウス消去で探す (LP 値の大きい列から消す)。
//! 消去は違反量の見積りにだけ使い、カットは選んだ R から元の係数で厳密に作り直す。

use super::cuts::RawCut;

const MIN_VIOL: f64 = 0.1;

/// mod 2 の行: 列の奇偶 (ビット集合)、右辺の奇偶、余裕 (見積り)、元の行の組み合わせ (ビット集合)。
#[derive(Clone)]
struct Mod2Row {
    cols: Vec<u64>,
    rhs_odd: bool,
    slack: f64,
    combo: Vec<u64>,
}

fn bit(v: &[u64], i: usize) -> bool {
    (v[i / 64] >> (i % 64)) & 1 == 1
}

fn flip(v: &mut [u64], i: usize) {
    v[i / 64] ^= 1u64 << (i % 64);
}

fn xor_into(a: &mut [u64], b: &[u64]) {
    for (x, y) in a.iter_mut().zip(b) {
        *x ^= *y;
    }
}

/// zerohalf カットを作る。`rows`/`row_lo`/`row_up` は元の行、`lo`/`up` は大域的な境界、`x` は LP 解。
/// 戻り値のカットは構造変数だけの式。
///
/// (Cgl012cut の前処理に寄せた試作 `ENOMOTO_MIP_ZH_PRE` は 2026-11-18 に削除。analysis/cleanup_20261118/)
thread_local! {
    /// このスレッドの zerohalf の分離の期限 ([`with_zh_deadline`])。過ぎたら消去の途中でやめ、カットを返さない
    static ZH_DEADLINE: std::cell::Cell<Option<std::time::Instant>> = const { std::cell::Cell::new(None) };
}

/// `ENOMOTO_MIP_OVERRUN3` の `z` (試作、analysis/mittelmann_ready_20261103/overrun.md): `deadline` をこのスレッドの zerohalf の分離の期限にして
/// `f` を実行する。mod 2 の消去は大きな問題で 1 回 数秒かかり (radiationm40-10-02 の裏のカットのスレッド)、止めの合図・期限を見ないので、
/// 主が `BgCuts::finish` で期限の後も待っていた。期限を過ぎた後だけ効く (その回のカットを捨てる。ラウンドも期限で捨てられる)
pub(crate) fn with_zh_deadline<R>(deadline: Option<std::time::Instant>, f: impl FnOnce() -> R) -> R {
    let prev = ZH_DEADLINE.with(|d| d.replace(deadline));
    let r = f();
    ZH_DEADLINE.with(|d| d.set(prev));
    r
}

/// `ENOMOTO_MIP_OVERRUN3` (既定 `ildh`。`ild` は 2026-11-22 から、`h` は 2026-12-27 から (analysis/snpover_20261226 の 9 節)。`=0` で使わない、文字を明示すればその文字だけ。analysis/mittelmann_ready_20261103/overrun.md・
/// analysis/shelved_20261122): 時間の上限の超過を減らす直しを文字で選ぶ。
/// `z`: zerohalf の分離が期限を見る ([`with_zh_deadline`])。`i`: 期限を過ぎた後に受け取った解の twoopt などをしない (`o` は oneopt も)。
/// `l`: 双対単体法の破綻の後の解き直しを期限の後にしない。`h`: 根の局所探索の時間の枠を期限までの残りで頭打ちにする。
/// `d`: 求解の後の木の待ち行列の片付けを裏のスレッドに回す。`r`: 期限の直前 (残りが max(1 秒, 根の LP の 2 倍) 未満) には再スタートしない。
/// `t`: 解の受け取りの各手順の時間をログに出す (診断用)
pub(crate) fn overrun3(c: char) -> bool {
    env_def!("ENOMOTO_MIP_OVERRUN3", "ildh").is_some_and(|v| v.contains(c))
}

/// zerohalf の分離が求解の期限・止めの合図を見るか (`ENOMOTO_MIP_ZH_DEADLINE`、既定 1、`=0` で以前の形 = `ENOMOTO_MIP_OVERRUN3` の `z` の
/// ときだけ)。chromaticindex512-7 では mod 2 の消去が 1 回 約 21 秒かかり、根の LP が早く終わる設定 (内点法 + クロスオーバーの試作 ipmx) で
/// カットの選び方の比べと根のカットの 0 ラウンド目が期限を 11〜14 秒越えていた (analysis/ipmx_harm_20261106.md)。期限を過ぎた後だけ効く
pub(crate) fn zh_deadline_on() -> bool {
    overrun3('z') || env_def!("ENOMOTO_MIP_ZH_DEADLINE", "1").is_some()
}

fn zh_past_deadline() -> bool {
    // 止めの合図 ([`crate::cancel::halted`]、木の探索の従のスレッド) も期限と同じに扱う
    ZH_DEADLINE.with(|d| d.get()).is_some_and(|d| std::time::Instant::now() >= d) || crate::cancel::halted()
}

pub fn zerohalf_cuts(rows: &[Vec<(usize, f64)>], row_lo: &[f64], row_up: &[f64], is_int: &[bool], lo: &[f64], up: &[f64], x: &[f64], max_cuts: usize) -> Vec<RawCut> {
    let n = x.len();
    let is_integral = |v: f64| (v - v.round()).abs() <= 1e-9;
    // 各列の置き換え: 下限側なら (true, l)、上限側なら (false, u)。x'_j の LP 値。
    let mut use_lower = vec![true; n];
    let mut xbar = vec![0.0; n];
    let mut col_ok = vec![false; n];
    for j in 0..n {
        if !is_int[j] {
            continue;
        }
        let (l, u) = (lo[j], up[j]);
        let lf = l.is_finite() && is_integral(l);
        let uf = u.is_finite() && is_integral(u);
        if !lf && !uf {
            continue;
        }
        col_ok[j] = true;
        use_lower[j] = lf && (!uf || x[j] - l <= u - x[j]);
        xbar[j] = if use_lower[j] { (x[j] - l).max(0.0) } else { (u - x[j]).max(0.0) };
    }
    // 列: LP 値が境界から離れている整数列だけ (境界上の列は違反量に効かない)
    let mut col_index = vec![usize::MAX; n];
    let mut cols: Vec<usize> = Vec::new();
    for j in 0..n {
        if col_ok[j] && xbar[j] > 1e-9 {
            col_index[j] = cols.len();
            cols.push(j);
        }
    }
    // 試作 `ENOMOTO_MIP_ZH_PRUNE` (既定は切): 分数の列を奇数の係数で含まず、置き換えた右辺が偶数の行の側を落とす
    // (mod 2 で 0 の行。組み合わせても列にも右辺の奇偶にも効かず、余裕を足すだけ)
    let min_viol = super::dyncount_cuts::val(super::dyncount_cuts::ZH_VIOL, MIN_VIOL);
    let prune = env_str!("ENOMOTO_MIP_ZH_PRUNE").is_some_and(|v| v != "0" && v != "off");
    let mut pruned = 0usize;
    // 対象の行の向き (元の行番号、符号 +1 は <= 側、-1 は >= 側を反転したもの、向きをそろえた右辺)
    let mut sides: Vec<(usize, f64, f64)> = Vec::new();
    // 診断用の手間 ([`crate::ticks::diag_add`]、既定の手間・期限には入れない): 行の非零 + 列
    crate::ticks::diag_add((n + rows.iter().map(|r| r.len()).sum::<usize>()) as u64);
    for (i, r) in rows.iter().enumerate() {
        if r.is_empty() || !r.iter().all(|&(j, a)| col_ok[j] && is_integral(a)) {
            continue;
        }
        let act: f64 = r.iter().map(|&(j, a)| a * x[j]).sum();
        for (sg, b) in [(1.0, row_up[i]), (-1.0, row_lo[i])] {
            if !b.is_finite() || !is_integral(b) {
                continue;
            }
            let (bs, slack) = (sg * b, sg * (b - act));
            if slack < 1.0 - 2.0 * min_viol {
                if prune {
                    let mut beta = bs;
                    let mut odd_frac = false;
                    for &(j, a) in r {
                        let a = sg * a;
                        beta -= a * if use_lower[j] { lo[j] } else { up[j] };
                        odd_frac |= col_index[j] != usize::MAX && (a.round() as i64).rem_euclid(2) == 1;
                    }
                    if !odd_frac && (beta.round() as i64).rem_euclid(2) == 0 {
                        pruned += 1;
                        continue;
                    }
                }
                sides.push((i, sg, bs));
            }
        }
    }
    if sides.is_empty() {
        return Vec::new();
    }
    super::dyncount_cuts::mark(super::dyncount_cuts::ZH_VIOL, true, true);
    let nc = cols.len();
    let ns = sides.len();
    let (wc, ws) = (nc.div_ceil(64).max(1), ns.div_ceil(64).max(1));
    // 大きさの上限 (`ENOMOTO_T_MIP_ZH_MAXWORDS`、既定 5e7 語、以前と同じ)。netdiversion (純 0-1、全行が整数) は行の側が約 12 万で
    // この上限に掛かり、毎回 0 本で返っていた (analysis/worse_dual3_20261212)
    let max_words = tunable!("ENOMOTO_T_MIP_ZH_MAXWORDS", 5e7f64, f64);
    if (ns as f64) * (wc + ws) as f64 > max_words {
        if env_str!("ENOMOTO_MIP_ZH_VERBOSE").is_some() {
            eprintln!("MIP: zerohalf: skipped (sides {ns}, pruned {pruned}, columns {nc}, words {:.3e} > {max_words:.3e})", (ns as f64) * (wc + ws) as f64);
        }
        return Vec::new();
    }
    if env_str!("ENOMOTO_MIP_ZH_VERBOSE").is_some() {
        eprintln!("MIP: zerohalf: sides {ns}, pruned {pruned}, columns {nc}, words {:.3e}", (ns as f64) * (wc + ws) as f64);
    }
    // mod 2 の行を作る
    let mut m2: Vec<Mod2Row> = Vec::with_capacity(ns);
    for (s, &(i, sg, bs)) in sides.iter().enumerate() {
        crate::ticks::diag_add((wc + ws + rows[i].len()) as u64);
        let mut cv = vec![0u64; wc];
        let mut beta = bs;
        let mut act = 0.0;
        for &(j, a) in &rows[i] {
            let a = sg * a;
            act += a * x[j];
            // 置き換えた右辺: beta -= a * (境界)
            beta -= a * if use_lower[j] { lo[j] } else { up[j] };
            if (a.round() as i64).rem_euclid(2) == 1 && col_index[j] != usize::MAX {
                flip(&mut cv, col_index[j]);
            }
        }
        let slack = bs - act;
        let mut combo = vec![0u64; ws];
        flip(&mut combo, s);
        m2.push(Mod2Row { cols: cv, rhs_odd: (beta.round() as i64).rem_euclid(2) == 1, slack: slack.max(0.0), combo });
    }
    let nr = m2.len();
    // 消去: LP 値の大きい列から、その列を含む余裕 0 の行を軸に他の行から消す
    let mut order: Vec<usize> = (0..nc).collect();
    order.sort_by(|&a, &b| xbar[cols[b]].total_cmp(&xbar[cols[a]]));
    let mut is_pivot = vec![false; nr];
    let check = ZH_DEADLINE.with(|d| d.get()).is_some();
    for &c in &order {
        if check && zh_past_deadline() {
            return Vec::new();
        }
        crate::ticks::diag_add(nr as u64);
        let Some(p) = (0..nr).find(|&r| !is_pivot[r] && m2[r].slack <= 1e-9 && bit(&m2[r].cols, c)) else { continue };
        is_pivot[p] = true;
        let piv = m2[p].clone();
        for r in 0..nr {
            if r != p && bit(&m2[r].cols, c) {
                crate::ticks::diag_add((wc + ws) as u64);
                xor_into(&mut m2[r].cols, &piv.cols);
                m2[r].rhs_odd ^= piv.rhs_odd;
                m2[r].slack += piv.slack;
                xor_into(&mut m2[r].combo, &piv.combo);
            }
        }
        // 軸の行ではこの列は残るので、その LP 値を余裕に足す (以後この列は数えない)
        m2[p].slack += xbar[cols[c]];
        flip(&mut m2[p].cols, c);
    }
    // 見積りで違反しそうな組み合わせからカットを作る
    let mut cands: Vec<(f64, Vec<u64>)> = Vec::new();
    for r in &m2 {
        if !r.rhs_odd {
            continue;
        }
        let mut val = r.slack;
        let mut seen_cols = 0u64;
        for (c, &j) in cols.iter().enumerate() {
            seen_cols += 1;
            if bit(&r.cols, c) {
                val += xbar[j];
                if val >= 1.0 - 2.0 * min_viol {
                    break;
                }
            }
        }
        crate::ticks::diag_add(seen_cols);
        if val < 1.0 - 2.0 * min_viol {
            cands.push((val, r.combo.clone()));
        }
    }
    cands.sort_by(|a, b| a.0.total_cmp(&b.0));
    if env_str!("ENOMOTO_MIP_ZH_VERBOSE").is_some() {
        // 診断: 違反量が最大 (1/2、余裕 0 の行だけで分数の列が全部偶数) の組み合わせの数
        let nmax = cands.iter().filter(|c| c.0 <= 1e-6).count();
        eprintln!("MIP: zerohalf: candidates {} (max violation {nmax}), pivots {}", cands.len(), is_pivot.iter().filter(|&&b| b).count());
    }
    let mut out: Vec<RawCut> = Vec::new();
    let mut seen: Vec<Vec<u64>> = Vec::new();
    let mut c = vec![0.0f64; n];
    // 診断 `ENOMOTO_MIP_ZH_FORCEMAX` (既定では使わない): 違反量が最大 (見積りの余裕 0) の組み合わせのカットに印 (kind 250) を付け、選びを通さず LP に入れる
    let force_max = env_str!("ENOMOTO_MIP_ZH_FORCEMAX").is_some();
    for (val, combo) in cands {
        if out.len() >= max_cuts {
            break;
        }
        if check && zh_past_deadline() {
            return Vec::new();
        }
        if seen.contains(&combo) {
            continue;
        }
        crate::ticks::diag_add((ns + seen.len() * ws) as u64);
        seen.push(combo.clone());
        // 元の係数で c = sum_R a_i、beta = sum_R b_i
        let mut touched: Vec<usize> = Vec::new();
        let mut beta = 0.0;
        for (s, &(i, sg, bs)) in sides.iter().enumerate() {
            if !bit(&combo, s) {
                continue;
            }
            beta += bs;
            crate::ticks::diag_add(rows[i].len() as u64);
            for &(j, a) in &rows[i] {
                if c[j] == 0.0 {
                    touched.push(j);
                }
                c[j] += sg * a;
                if c[j] == 0.0 {
                    c[j] = 1e-300;
                }
            }
        }
        // x' の空間で floor(c'/2) x' <= floor(beta'/2)、元の変数に戻す
        let mut coefs: Vec<(usize, f64)> = Vec::new();
        let mut bp = beta;
        let mut cprime: Vec<(usize, f64)> = Vec::with_capacity(touched.len());
        for &j in &touched {
            let cj = c[j].round();
            c[j] = 0.0;
            if cj == 0.0 {
                continue;
            }
            if use_lower[j] {
                bp -= cj * lo[j];
                cprime.push((j, cj));
            } else {
                bp -= cj * up[j];
                cprime.push((j, -cj));
            }
        }
        let rhs_p = (bp.round() / 2.0).floor();
        let mut rhs = rhs_p;
        for (j, cp) in cprime {
            let g = (cp / 2.0).floor();
            if g == 0.0 {
                continue;
            }
            if use_lower[j] {
                // g (x - l)
                coefs.push((j, g));
                rhs += g * lo[j];
            } else {
                // g (u - x)
                coefs.push((j, -g));
                rhs -= g * up[j];
            }
        }
        if coefs.is_empty() {
            continue;
        }
        let act: f64 = coefs.iter().map(|&(j, a)| a * x[j]).sum();
        if act > rhs + 1e-6 {
            out.push(RawCut { coefs, rhs, kind: if force_max && val <= 1e-6 { 250 } else { 0 } });
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn odd_cycle_in_a_triangle() {
        // 頂点被覆の三角形: x0 + x1 <= 1, x1 + x2 <= 1, x0 + x2 <= 1、LP 点 (0.5, 0.5, 0.5)
        // → x0 + x1 + x2 <= 1
        let rows = vec![vec![(0, 1.0), (1, 1.0)], vec![(1, 1.0), (2, 1.0)], vec![(0, 1.0), (2, 1.0)]];
        let lo = [0.0; 3];
        let up = [1.0; 3];
        let cuts = zerohalf_cuts(&rows, &[f64::NEG_INFINITY; 3], &[1.0; 3], &[true; 3], &lo, &up, &[0.5, 0.5, 0.5], 10);
        assert!(!cuts.is_empty(), "no zerohalf cut");
        let c = &cuts[0];
        let act: f64 = c.coefs.iter().map(|&(j, a)| a * 0.5).sum();
        assert!(act > c.rhs + 0.4, "{:?} <= {}", c.coefs, c.rhs);
        for pt in [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]] {
            let a: f64 = c.coefs.iter().map(|&(j, v)| v * pt[j]).sum();
            assert!(a <= c.rhs + 1e-9);
        }
    }

    /// 乱数の小さな整数行で、zerohalf カットが全ての整数実行可能点で成り立つことを総当たりで確かめる。
    #[test]
    fn random_validity() {
        let mut seed = 777u64;
        let mut rnd = || {
            seed ^= seed << 13;
            seed ^= seed >> 7;
            seed ^= seed << 17;
            (seed >> 11) as f64 / (1u64 << 53) as f64
        };
        let mut found = 0;
        for _ in 0..3000 {
            let n = 2 + (rnd() * 4.0) as usize;
            let m = 2 + (rnd() * 5.0) as usize;
            let lo: Vec<f64> = (0..n).map(|_| -(rnd() * 2.0).floor()).collect();
            let up: Vec<f64> = (0..n).map(|j| lo[j] + 1.0 + (rnd() * 2.0).floor()).collect();
            let mut rows = Vec::new();
            let (mut rl, mut ru) = (Vec::new(), Vec::new());
            for _ in 0..m {
                let mut r: Vec<(usize, f64)> = Vec::new();
                for j in 0..n {
                    if rnd() < 0.6 {
                        let a = ((rnd() - 0.5) * 6.0).round();
                        if a != 0.0 {
                            r.push((j, a));
                        }
                    }
                }
                if r.is_empty() {
                    continue;
                }
                rows.push(r);
                let b = ((rnd() - 0.3) * 6.0).round();
                if rnd() < 0.3 {
                    rl.push(b);
                    ru.push(b);
                } else {
                    rl.push(f64::NEG_INFINITY);
                    ru.push(b);
                }
            }
            let x: Vec<f64> = (0..n).map(|j| lo[j] + rnd() * (up[j] - lo[j])).collect();
            let cuts = zerohalf_cuts(&rows, &rl, &ru, &vec![true; n], &lo, &up, &x, 10);
            found += cuts.len();
            // 全ての整数点を列挙
            let mut pt: Vec<f64> = lo.clone();
            loop {
                let feas = rows.iter().enumerate().all(|(i, r)| {
                    let a: f64 = r.iter().map(|&(j, v)| v * pt[j]).sum();
                    a <= ru[i] + 1e-9 && a >= rl[i] - 1e-9
                });
                if feas {
                    for c in &cuts {
                        let a: f64 = c.coefs.iter().map(|&(j, v)| v * pt[j]).sum();
                        assert!(a <= c.rhs + 1e-9, "invalid zerohalf cut {:?} <= {} at {pt:?}; rows {rows:?} {rl:?} {ru:?}", c.coefs, c.rhs);
                    }
                }
                let mut k = 0;
                while k < n {
                    pt[k] += 1.0;
                    if pt[k] <= up[k] {
                        break;
                    }
                    pt[k] = lo[k];
                    k += 1;
                }
                if k == n {
                    break;
                }
            }
        }
        assert!(found > 50, "only {found} cuts");
    }
}
