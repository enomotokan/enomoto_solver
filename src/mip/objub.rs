//! 試作 `ENOMOTO_MIP_OBJUB` (既定は切、analysis/objub_20261226): 解の値 U を、目的の列の境界として前処理と伝播に使う。
//!
//! 目的が連続の列 1 本 z だけの問題 (最小最大の形など) が対象。c z <= U − 定数項 は、U より良い解を 1 つも失わない。文字:
//! - `a`: 前処理の終わりに解があれば、z の境界に U を入れて前処理をかけ直す (いつも)。再スタートに渡す問題にも入れる
//! - `k`: `a` と同じだが、かけ直しは縮みの見積もり ([`estimate`]) が見合うときだけ
//! - `l`: z の境界を LP にも残す (文字がなければ LP からは外す)
//! - `n`: ノードの伝播でも z の境界に打ち切り値を入れる
//! - `c`: 解が良くなったら縮みを見積もり直し、見合えば再スタートする ([`worth_restart`]。`a`・`k` と合わせて使う)
//!
//! LP から外してよいのは z 自身の境界だけ (z から締まったほかの列の境界は、それを根拠に消えた行があるので残す)。外した LP の点が
//! z > U なら目的の値が打ち切り値を超えるので、刈られる。前処理が目的をほかの列へ移した問題では [`sole`] が `None` になり、外さない。

use super::problem::MipProblem;

fn mode() -> Option<&'static str> {
    static V: std::sync::OnceLock<Option<String>> = std::sync::OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_OBJUB").filter(|v| *v != "0" && *v != "off").map(|v| v.to_string())).as_deref()
}

pub(crate) fn has(c: char) -> bool {
    mode().is_some_and(|m| m.contains(c))
}

pub(crate) fn on() -> bool {
    mode().is_some()
}

/// 前処理に U を入れるか (`a`・`k`)
pub(crate) fn pre_on() -> bool {
    has('a') || has('k')
}

thread_local! {
    /// U を入れた前処理のかけ直しの中か (かけ直しは 1 回だけ)
    pub(crate) static AGAIN: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

thread_local! {
    /// 最後に見積もった (または境界に入れた) 解の値と、見積もりに使った手間の合計
    static LAST: std::cell::Cell<(f64, f64)> = const { std::cell::Cell::new((f64::INFINITY, 0.0)) };
}

/// 一番外の求解の始めに呼ぶ
pub(crate) fn reset() {
    LAST.with(|c| c.set((f64::INFINITY, 0.0)));
}

/// 値 `z` を境界に入れたことを記す (同じ値で見積もり直さない)
pub(crate) fn note(z: f64) {
    LAST.with(|c| c.set((c.get().0.min(z), c.get().1)));
}

/// `c`: 解の値 `z` が前に見積もった値より良ければ、今の大域的な境界 `lo`・`up` にそれを足した縮みを見積もり、再スタートが見合うかを返す。
/// 残りの手間を今までと同じと見れば、得は f × 今まで、損は 小さくなった問題で同じ所まで戻る (1 − f) × 今まで なので、f >= 1 − f で採る。
/// (`ENOMOTO_T_MIP_OBJUB_C_FRAC` はその境目 1/2 を変える。fuzz で 0 にして毎回かけるため)。見積もりの手間の合計は全体の 1/20 まで (届かなければ後の機会に回す)
pub(crate) fn worth_restart(p: &MipProblem, lo: &[f64], up: &[f64], z: f64, verbose: bool) -> bool {
    let (last, work) = LAST.with(|c| c.get());
    if !(z < last - 1e-9 * z.abs().max(1.0)) || work * 20.0 > crate::ticks::total() {
        return false;
    }
    let Some(j) = sole(p) else { return false };
    let t0 = crate::ticks::total();
    let mut q = p.clone();
    q.col_lo.copy_from_slice(lo);
    q.col_up.copy_from_slice(up);
    let (f, c, r) = estimate(p, q, j, col_value(p, j, z));
    LAST.with(|c| c.set((z, work + (crate::ticks::total() - t0))));
    let go = f >= tunable!("ENOMOTO_T_MIP_OBJUB_C_FRAC", 0.5, f64);
    if verbose {
        eprintln!("MIP: OBJUB c: new solution {z:.10e}: estimated reduction {f:.4} of the nonzeros ({c} columns fixed, {r} rows redundant); {}", if go { "restart" } else { "no restart" });
    }
    go
}

/// 目的が決まっていない連続の列 1 本だけなら、その列。決まった列の費用は定数なので見ない
pub(crate) fn sole(p: &MipProblem) -> Option<usize> {
    let mut it = (0..p.n).filter(|&j| p.cost[j] != 0.0 && p.col_lo[j] < p.col_up[j]);
    let j = it.next()?;
    (it.next().is_none() && !p.is_int[j]).then_some(j)
}

/// 目的の値 `z` に当たる列 `j` の値 (決まった列の費用を引く)
pub(crate) fn col_value(p: &MipProblem, j: usize, z: f64) -> f64 {
    let fixed: f64 = (0..p.n).filter(|&k| k != j && p.cost[k] != 0.0).map(|k| p.cost[k] * p.col_lo[k]).sum();
    (z - p.offset - fixed) / p.cost[j]
}

/// 列 `j` の境界を、目的が悪くなる側だけ `v` まで締める。締まったら真
pub(crate) fn clamp(cost: f64, lo: &mut f64, up: &mut f64, v: f64) -> bool {
    if !v.is_finite() {
        return false;
    }
    // 計算の丸め (62.000000000000114 など) を落とす。境界が整数でないと暗黙の整数列でなくなり、目的の刻みを失う (fuzz_objub.py 種 1235)
    let r = (v * 1024.0).round() / 1024.0;
    let v = if (v - r).abs() <= 1e-9 * v.abs().max(1.0) { r } else { v };
    if cost > 0.0 && v < *up {
        *up = v.max(*lo);
        true
    } else if cost < 0.0 && v > *lo {
        *lo = v.min(*up);
        true
    } else {
        false
    }
}

/// LP で外す境界 (列, 上限か, LP に見せる値)。打ち切り値が今の境界以下なら、境界を超えた点は打ち切り値で必ず刈られるので無限にする。
/// そうでなければ問題の境界のまま据える (後から伝播で締まっても LP には渡さない)
pub(crate) fn lp_hide(p: &MipProblem, cutoff: f64) -> Option<(usize, bool, f64)> {
    if !on() || has('l') {
        return None;
    }
    let j = sole(p)?;
    let upper = p.cost[j] > 0.0;
    let b = if upper { p.col_up[j] } else { p.col_lo[j] };
    let v = if cutoff.is_finite() { col_value(p, j, cutoff) } else { f64::NAN };
    let tol = 1e-9 * v.abs().max(1.0);
    let covered = if upper { v <= b + tol } else { v >= b - tol };
    Some((j, upper, if !covered { b } else if upper { f64::INFINITY } else { f64::NEG_INFINITY }))
}

/// 縮みの見積もり: 列 `j` の境界を `v` まで締めて、行の伝播と前処理の早いプロービング ([`super::quick_probe_fixings`]) だけをし、減る非零の
/// 割合 (決まる列の分と、いつも成り立つようになる行の分) を返す。`(割合, 新しく決まる列, 要らなくなる行)`。実行不能なら割合 1。
/// 伝播だけでは足りない: neos-4532248-waihi では伝播が決めるのは 1604 列で、続くプロービング (64 列) が 76187 列を決める
/// `q` は `p` の境界を今の大域的なものにした写し (なければ `p` の写し)。減る割合は `p` に対して数える
pub(crate) fn estimate(p: &MipProblem, mut q: MipProblem, j: usize, v: f64) -> (f64, usize, usize) {
    let live = |q: &MipProblem| {
        let mut d = super::domain::Domain::new(q);
        if !d.propagate(q) {
            return None;
        }
        let (mut nnz, mut rows) = (0usize, 0usize);
        for i in 0..q.m {
            let (mut lo, mut up, mut k) = (0.0f64, 0.0f64, 0usize);
            for &(c, a) in &q.rows[i] {
                k += (d.lo[c] < d.up[c]) as usize;
                let (l, u) = if a > 0.0 { (a * d.lo[c], a * d.up[c]) } else { (a * d.up[c], a * d.lo[c]) };
                lo += l;
                up += u;
            }
            let side = |b: f64| if b.is_finite() { b.abs() } else { 0.0 };
            let t = 1e-9 * (1.0 + side(q.row_lo[i]).max(side(q.row_up[i])));
            if k > 0 && !(lo >= q.row_lo[i] - t && up <= q.row_up[i] + t) {
                nnz += k;
                rows += 1;
            }
        }
        crate::ticks::add(crate::ticks::PRE, q.nnz as u64);
        Some((nnz, rows, (0..q.n).filter(|&c| d.lo[c] < d.up[c]).count()))
    };
    let Some(a) = live(p) else { return (1.0, p.n, p.m) };
    clamp(p.cost[j], &mut q.col_lo[j], &mut q.col_up[j], v);
    let b = super::quick_probe_fixings(&mut q, false, false).and_then(|_| live(&q)).unwrap_or((0, 0, 0));
    (1.0 - b.0 as f64 / a.0.max(1) as f64, a.2.saturating_sub(b.2), a.1.saturating_sub(b.1))
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 最小最大の形: z >= 10 y_i、U = 5 なら y は全部 0 に決まり、行も要らなくなる
    #[test]
    fn estimate_counts_the_big_m_columns() {
        let rows: Vec<Vec<(usize, f64)>> = (1..5).map(|k| vec![(0, 1.0), (k, -10.0)]).collect();
        let p = MipProblem::from_rows(vec![0.0; 5], vec![f64::INFINITY, 1.0, 1.0, 1.0, 1.0], vec![1.0, 0.0, 0.0, 0.0, 0.0], 0.0, 1.0, vec![false, true, true, true, true], rows, vec![0.0; 4], vec![f64::INFINITY; 4]);
        assert_eq!(sole(&p), Some(0));
        assert_eq!(col_value(&p, 0, 5.0), 5.0);
        let (f, c, r) = estimate(&p, p.clone(), 0, 5.0);
        assert_eq!((f, r), (1.0, 4));
        assert!(c >= 4);
        assert_eq!(estimate(&p, p.clone(), 0, 20.0).0, 0.0);
    }
}
