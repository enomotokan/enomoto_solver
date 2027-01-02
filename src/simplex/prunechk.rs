//! `ENOMOTO_MIP_PRUNECHK` (既定で入、`0` で切。analysis/prunechk_20261228): 枝を捨てる前の、LP の結論の検算。
//!
//! 双対単体法の結論 (下界が打ち切り値以上・実行不能) を、その LP の行の重み y と、今の行・右辺・列の境界の元の値だけから計算し直した
//! ラグランジュの下界で確かめる。求解の途中で差分で更新した量 (標準形の右辺・列のずらし・活動量・被約費用) は使わない。
//! どんな y でも正しい下界なので、確かめられた結論は y の誤差によらない。
//!
//! 関門は [`super::mip_lp::TwoStageLp`] の求解の出口に置く ([`super::mip_lp::TwoStageLp::solve`] など) ので、節・強分枝の子・LCG の葉・
//! プロービング・潜りのどの LP も通る。
use std::sync::atomic::{AtomicU64, Ordering::Relaxed};

/// 札の `o`: 打ち切り値より下で最適に終わった LP の値も確かめ、届かない分を目的値から引く (値は節の下界・被約費用の固定に残るため)
pub(crate) fn optimal_too() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| mode() != 0 && env_str!("ENOMOTO_MIP_PRUNECHK").is_some_and(|v| v.contains('o')))
}

/// `ENOMOTO_MIP_PRUNECHK_OFF` (既定 1、`0` で前の形。analysis/wa1813810_20270102): MIP の LP の目的値の相対差の許容を、LP の外で足す目的の定数を
/// 足した元の目的値でも測る ([`size`]・[`super::StdForm::obj_size`])。`1o`: 打ち消しのある LP では打ち切り値より下の最適値も検算する (2)
pub(crate) fn offset_mode() -> u8 {
    static V: std::sync::OnceLock<u8> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_PRUNECHK_OFF").map_or(1, |v| if v == "0" { 0 } else { 1 + v.contains('o') as u8 }))
}

/// 値 `v` の検算の許容の基準。LP の値 `c·x` は目的の定数 `off` を足す前なので、定数と打ち消し合うと元の目的値よりずっと大きく、相対 1e-6 が
/// 粗い差を通す (scripts/lp_fuzz_wide.py の MIP の種 1813810: `c·x` = -5.45e8、元は 4.27e4)。小さい方なので、前に落ちた検算が通ることはない
pub(crate) fn size(v: f64, off: f64) -> f64 {
    v.abs().min((v + off).abs()).max(1.0)
}

/// 札の `s` (既定で入、`1` で切): 時間・反復の上限で止まった LP の双対の下界 (強分枝の子・根の LP) も、元の行と境界から確かめる
pub(crate) fn stopped_too() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| mode() != 0 && env_str!("ENOMOTO_MIP_PRUNECHK").is_none_or(|v| v.contains('s')))
}

/// 検算を使うか。`1s` (既定)・`1`: 使う、`0`: 使わない、`d`: 数えるだけ (結論は変えない)
pub(crate) fn mode() -> u8 {
    static V: std::sync::OnceLock<u8> = std::sync::OnceLock::new();
    *V.get_or_init(|| match env_str!("ENOMOTO_MIP_PRUNECHK") {
        Some(v) if matches!(&v[..], "" | "0" | "off") => 0,
        Some(v) if v.contains('d') => 1,
        _ => 2,
    })
}

/// 数え (全スレッド): [打ち切り値で止めた LP の検算, 最適値が打ち切り値以上の LP の検算, 実行不能の検算,
/// それぞれ落ちた数 ×3, 倍精度では落ちて倍々精度で通った数, 解き直し, 解き直して通った, 打ち切り値より下の最適になった, 上限で止まった,
/// 結論なしにした, 検算で見た非零, 検算のナノ秒, 解き直しのナノ秒, 打ち切り値より下の最適の検算, 値を下げた, 下界がなかった,
/// 行の重みを磨いて通った, 解き直しても同じ結論 (前の状態に戻した), 上限で止まった LP の下界の検算, その下界を下げた]
pub(crate) static ST: [AtomicU64; 22] = [const { AtomicU64::new(0) }; 22];

pub(crate) fn add(k: usize, v: u64) {
    ST[k].fetch_add(v, Relaxed);
}

pub(crate) fn report() {
    let s: Vec<u64> = ST.iter().map(|v| v.load(Relaxed)).collect();
    eprintln!(
        "MIP: PRUNECHK (all threads, cumulative): checked objbound {} optimal {} infeasible {}; failed {} {} {}; passed in double-double {}; re-solved {}: passed {} below the cutoff {} limit {} no conclusion {}; nonzeros {}; check {:.3}s re-solve {:.3}s; optimal below the cutoff checked {} lowered {} without a bound {}; passed after dropping loose rows {} same conclusion after the re-solve {}; stopped at a limit checked {} lowered {}",
        s[0], s[1], s[2], s[3], s[4], s[5], s[6], s[7], s[8], s[9], s[10], s[11], s[12], s[13] as f64 * 1e-9, s[14] as f64 * 1e-9, s[15], s[16], s[17], s[18], s[19], s[20], s[21]
    );
}

/// 倍々精度の和 (下位の桁を別に持つ)
#[derive(Clone, Copy, Default)]
struct Dd(f64, f64);

impl Dd {
    fn add(&mut self, h: f64, l: f64) {
        let s = self.0 + h;
        let b = s - self.0;
        let e = (self.0 - (s - b)) + (h - b) + (self.1 + l);
        let r = s + e;
        *self = Dd(r, e - (r - s));
    }

    fn add_prod(&mut self, a: f64, b: f64) {
        let p = a * b;
        self.add(p, a.mul_add(b, -p));
    }
}

/// 検算に渡す LP。どれも元の空間の値 (列のずらし・行の符号・尺度をかける前)
pub(crate) struct View<'a> {
    pub rows: &'a [Vec<(usize, f64)>],
    pub row_lo: &'a [f64],
    pub row_up: &'a [f64],
    pub lo: &'a [f64],
    pub up: &'a [f64],
}

/// `c·x` の下界 `Σ_i y_i r_i + Σ_j min (c − Aᵀy)_j x_j` を安全側の丸めで返す (`cost` が `None` なら c = 0 で、正なら実行不能の証明)。
/// 要る側の境界が無限の行は落とす (落としても下界のまま)。境界が無限の向きの列の被約費用は、丸めの幅か今の求解と同じ大きさ
/// (`tiny`) 以下なら 0 とみなし、越えれば -∞。`dd` なら和を倍々精度でとる
pub(crate) fn bound(v: &View, cost: Option<&[f64]>, y: &[f64], sign: f64, tiny: f64, dd: bool) -> f64 {
    // 1 項の丸めの幅
    let eps = if dd { 16.0 * f64::EPSILON * f64::EPSILON } else { f64::EPSILON };
    let n = v.lo.len();
    let mut d: Vec<Dd> = match cost {
        Some(c) => c.iter().map(|&c| Dd(c, 0.0)).collect(),
        None => vec![Dd::default(); n],
    };
    let mut dm: Vec<f64> = d.iter().map(|d| d.0.abs()).collect();
    let mut dk = vec![0u32; n];
    let (mut lb, mut mag, mut terms, mut nnz) = (Dd::default(), 0.0f64, 0usize, 0usize);
    for (i, &yi) in y.iter().enumerate().take(v.rows.len()) {
        let yi = sign * yi;
        if yi == 0.0 {
            continue;
        }
        let b = if yi > 0.0 { v.row_lo[i] } else { v.row_up[i] };
        if !b.is_finite() {
            continue;
        }
        if dd {
            lb.add_prod(yi, b);
        } else {
            lb.0 += yi * b;
        }
        mag += (yi * b).abs();
        terms += 1;
        nnz += v.rows[i].len();
        for &(j, a) in &v.rows[i] {
            if dd {
                d[j].add_prod(-yi, a);
            } else {
                d[j].0 -= yi * a;
            }
            dm[j] += (yi * a).abs();
            dk[j] += 1;
        }
    }
    add(12, (nnz + n) as u64);
    for j in 0..n {
        if dm[j] == 0.0 {
            continue;
        }
        let e = (dk[j] as f64 + 2.0) * eps * dm[j];
        let (dj, lo, up) = (d[j].0, v.lo[j], v.up[j]);
        // d_j の真の値は [dj − e, dj + e] にある。dj x の最小と、幅 e の分の引きしろ
        let x = if dj > 0.0 { lo } else { up };
        if dj != 0.0 {
            if x.is_finite() {
                if dd {
                    lb.add_prod(dj, x);
                    lb.add(d[j].1 * x, 0.0);
                } else {
                    lb.0 += dj * x;
                }
                mag += (dj * x).abs();
                terms += 1;
            } else if dj.abs() > e.max(tiny) {
                return f64::NEG_INFINITY;
            }
        }
        // 真の値の符号が逆になりうるときは、もう片方の境界も見る
        let w = if dj.abs() > e { if x.is_finite() { x.abs() } else { 0.0 } } else { [lo, up].iter().filter(|t| t.is_finite()).fold(0.0f64, |m, t| m.max(t.abs())) };
        lb.add(-2.0 * e * w, 0.0);
        terms += 1;
    }
    let r = lb.0 + lb.1;
    // 倍々精度でも、最後に 1 つの倍精度へ丸める分は引く
    r - (terms as f64 + 2.0) * eps * mag - f64::EPSILON * r.abs()
}

/// 下界が打ち切り値 `cutoff` に届くか。届かない幅は、丸めを見込んだ今の刈りの許容 (目的値の相対 1e-6、`ENOMOTO_T_MIP_BOUND_ROUND` と同じ) まで許す
pub(crate) fn bound_ok(v: &View, cost: &[f64], y: &[f64], cutoff: f64, off: f64) -> bool {
    if y.len() < v.rows.len() || y.iter().any(|t| !t.is_finite()) {
        return false;
    }
    let ymax = y.iter().fold(0.0f64, |a, t| a.max(t.abs()));
    let tiny = tiny(ymax);
    let need = cutoff - 1e-6 * size(cutoff, off);
    if bound(v, Some(cost), y, 1.0, tiny, false) >= need {
        return true;
    }
    let ok = bound(v, Some(cost), y, 1.0, tiny, true) >= need;
    add(6, ok as u64);
    ok
}

/// 上限で止まった LP の重み `y` からの下界 `lb` (標準形の右辺から計算したもの) を、元の行と境界からも計算し、許容を越えて足りなければそちらを返す。
/// どちらも同じ y の下界なので、足りないのは標準形の右辺・ずらしの誤差か、丸めの引きしろ
pub(crate) fn stopped_bound(v: &View, cost: &[f64], y: &[f64], lb: f64, off: f64) -> f64 {
    let t0 = std::time::Instant::now();
    add(20, 1);
    let r = if bound_ok(v, cost, y, lb, off) {
        lb
    } else {
        add(21, 1);
        let ymax = y.iter().fold(0.0f64, |a, t| a.max(t.abs()));
        let b = if y.len() < v.rows.len() || !ymax.is_finite() { f64::NEG_INFINITY } else { bound(v, Some(cost), y, 1.0, tiny(ymax), true) };
        if env_str!("ENOMOTO_MIP_DEBUG_PRUNECHK").is_some() {
            eprintln!("PRUNECHK stopped: m {} n {} bound {lb:.12e} -> {b:.12e}", v.rows.len(), v.lo.len());
        }
        if mode() == 2 { b.min(lb) } else { lb }
    };
    add(13, t0.elapsed().as_nanos() as u64);
    r
}

/// 落ちた `y` を磨いた重み (変える所がなければ `None`)。どんな y でも正しい下界なので、選び方は結論の正しさに関わらない。
/// - 点 `x` で余裕のある行の重み (双対の許容の内の逆符号が、余裕の幅の倍だけ下界を下げる) を 0 にする
/// - 真の値が 0 の被約費用に残った丸めは、列の境界が大きい (1e12 など) と下界を大きく下げる。その列を含む行の重みに戻して 0 にする
fn polish(v: &View, cost: Option<&[f64]>, y: &[f64], x: Option<&[f64]>, share: f64) -> Option<Vec<f64>> {
    let n = v.lo.len();
    let mut z = y.to_vec();
    let mut any = false;
    let side = |t: f64, i: usize| if t > 0.0 { v.row_lo[i] } else { v.row_up[i] };
    if let Some(x) = x {
        for (i, r) in v.rows.iter().enumerate() {
            let b = side(z[i], i);
            if z[i] != 0.0 && b.is_finite() && z[i] * (r.iter().map(|&(j, a)| a * x[j]).sum::<f64>() - b) > share {
                z[i] = 0.0;
                any = true;
            }
        }
    }
    // 戻した重みはほかの列の被約費用も動かすので、2 回まで見る
    for _ in 0..2 {
        let mut d: Vec<Dd> = cost.map_or_else(|| vec![Dd::default(); n], |c| c.iter().map(|&c| Dd(c, 0.0)).collect());
        let mut dm: Vec<f64> = d.iter().map(|d| d.0.abs()).collect();
        for (i, r) in v.rows.iter().enumerate() {
            if z[i] != 0.0 && side(z[i], i).is_finite() {
                for &(j, a) in r {
                    d[j].add_prod(-z[i], a);
                    dm[j] += (z[i] * a).abs();
                }
            }
        }
        // 列ごとの戻す先: 重みの向きが変わらず、係数の一番大きい行
        let mut to: Vec<Option<(usize, f64)>> = vec![None; n];
        let bad: Vec<bool> = (0..n)
            .map(|j| {
                let (dj, b) = (d[j].0, if d[j].0 > 0.0 { v.lo[j] } else { v.up[j] });
                dj != 0.0 && dj.abs() <= 1e-9 * dm[j] && !((dj * b).abs() <= share)
            })
            .collect();
        if !bad.iter().any(|&b| b) {
            break;
        }
        for (i, r) in v.rows.iter().enumerate() {
            for &(j, a) in r {
                if bad[j] && a != 0.0 && to[j].is_none_or(|t| a.abs() > t.1.abs()) {
                    let t = z[i] + d[j].0 / a;
                    if t != 0.0 && side(t, i).is_finite() && (z[i] == 0.0 || t.signum() == z[i].signum()) {
                        to[j] = Some((i, a));
                    }
                }
            }
        }
        let mut moved = false;
        for j in 0..n {
            if let Some((i, a)) = to[j] {
                z[i] += d[j].0 / a;
                moved = true;
            }
        }
        if !moved {
            break;
        }
        any = true;
    }
    any.then_some(z)
}

/// 落ちた `y` を磨いて ([`polish`])、下界が打ち切り値に届くか。`x` は最適に終わった点 (打ち切り値で止めたときはない)
pub(crate) fn polish_ok(v: &View, cost: &[f64], y: &[f64], x: Option<&[f64]>, cutoff: f64, off: f64) -> bool {
    if y.len() < v.rows.len() || x.is_some_and(|x| x.len() < v.lo.len()) || y.iter().any(|t| !t.is_finite()) {
        return false;
    }
    let w = 1e-6 * size(cutoff, off);
    polish(v, Some(cost), y, x, w / (v.rows.len() + v.lo.len()).max(1) as f64).is_some_and(|z| {
        let tiny = tiny(z.iter().fold(0.0f64, |a, t| a.max(t.abs())));
        bound(v, Some(cost), &z, 1.0, tiny, true) >= cutoff - w
    })
}

/// 診断: 目的値と下界の差の内訳 (行の余裕の側の和・最大と、列の被約費用の側の和・最大)
pub(crate) fn split(v: &View, cost: &[f64], y: &[f64], x: &[f64]) -> [(f64, f64, f64); 2] {
    let mut d = cost.to_vec();
    let mut o = [(0.0, 0.0, 0.0); 2];
    let mut put = |k: usize, t: f64, w: f64| {
        o[k].0 += t;
        if t > o[k].1 {
            o[k].1 = t;
            o[k].2 = w;
        }
    };
    for (i, r) in v.rows.iter().enumerate() {
        let b = if y[i] > 0.0 { v.row_lo[i] } else { v.row_up[i] };
        if y[i] == 0.0 || !b.is_finite() {
            continue;
        }
        put(0, y[i] * (r.iter().map(|&(j, a)| a * x[j]).sum::<f64>() - b), y[i]);
        r.iter().for_each(|&(j, a)| d[j] -= y[i] * a);
    }
    for (j, &dj) in d.iter().enumerate() {
        let b = if dj > 0.0 { v.lo[j] } else { v.up[j] };
        if dj != 0.0 && b.is_finite() {
            put(1, dj * (x[j] - b), dj);
        }
    }
    o
}

/// 最適に終わった LP の目的値 `obj` から引く幅。下界が `obj` に届くなら 0、下界がなければ `None`
pub(crate) fn optimal_gap(v: &View, cost: &[f64], y: &[f64], x: &[f64], obj: f64, off: f64) -> Option<f64> {
    if y.len() < v.rows.len() || y.iter().any(|t| !t.is_finite()) {
        return None;
    }
    let tiny = tiny(y.iter().fold(0.0f64, |a, t| a.max(t.abs())));
    let need = obj - 1e-6 * size(obj, off);
    if bound(v, Some(cost), y, 1.0, tiny, false) >= need {
        return Some(0.0);
    }
    let b = bound(v, Some(cost), y, 1.0, tiny, true);
    if b >= need || polish_ok(v, cost, y, Some(x), obj, off) { Some(0.0) } else if b.is_finite() { Some(obj - b) } else { None }
}

/// 行の重み `y` (向きはどちらでもよい) が実行不能の証明か
pub(crate) fn infeasible_ok(v: &View, y: &[f64]) -> bool {
    if y.len() < v.rows.len() || y.iter().any(|t| !t.is_finite()) {
        return false;
    }
    let ymax = y.iter().fold(0.0f64, |a, t| a.max(t.abs()));
    if ymax == 0.0 {
        return false;
    }
    let tiny = tiny(ymax);
    if [1.0, -1.0].iter().any(|&s| bound(v, None, y, s, tiny, false) > 0.0) {
        return true;
    }
    let ok = [1.0, -1.0].iter().any(|&s| bound(v, None, y, s, tiny, true) > 0.0);
    add(6, ok as u64);
    ok
}

/// 境界が無限の向きの被約費用を 0 とみなす大きさ (求解の側と同じ双対の最大の 1e-9 倍、ただし 1e-6 まで)
fn tiny(ymax: f64) -> f64 {
    (1e-9 * (1.0 + ymax)).min(1e-6)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn view<'a>(rows: &'a [Vec<(usize, f64)>], rl: &'a [f64], ru: &'a [f64], lo: &'a [f64], up: &'a [f64]) -> View<'a> {
        View { rows, row_lo: rl, row_up: ru, lo, up }
    }

    /// min x0 + x1, x0 + 2 x1 >= 3, 0 <= x <= 10: 最適値 1.5 (y = 0.5)。正しい y は通り、大きすぎる打ち切り値と間違った y は落ちる
    #[test]
    fn prunechk_bound_accepts_only_what_the_rows_prove() {
        let rows = vec![vec![(0, 1.0), (1, 2.0)]];
        let v = view(&rows, &[3.0], &[f64::INFINITY], &[0.0, 0.0], &[10.0, 10.0]);
        assert!(bound_ok(&v, &[1.0, 1.0], &[0.5], 1.5, 0.0));
        assert!(!bound_ok(&v, &[1.0, 1.0], &[0.5], 1.6, 0.0));
        assert!(!bound_ok(&v, &[1.0, 1.0], &[2.0], 1.5, 0.0));
        // 符号が逆の y は、境界が無限の側なので落とされ、下界は 0
        assert!(!bound_ok(&v, &[1.0, 1.0], &[-0.5], 1.5, 0.0));
    }

    /// 目的の定数と打ち消し合う値は、足した後の大きさの相対 1e-6 で確かめる: min x0, x0 >= 1e8 に 50 の過大は、定数なしなら許容 100 の内、
    /// 定数 -1e8 + 7 なら外
    #[test]
    fn prunechk_tolerance_follows_the_original_objective() {
        let rows = vec![vec![(0, 1.0)]];
        let v = view(&rows, &[1e8], &[f64::INFINITY], &[0.0], &[1e9]);
        assert!(bound_ok(&v, &[1.0], &[1.0], 1e8 + 50.0, 0.0));
        assert!(!bound_ok(&v, &[1.0], &[1.0], 1e8 + 50.0, -1e8 + 7.0));
        assert!(bound_ok(&v, &[1.0], &[1.0], 1e8, -1e8 + 7.0));
        assert_eq!(optimal_gap(&v, &[1.0], &[1.0], &[1e8 + 50.0], 1e8 + 50.0, 0.0), Some(0.0));
        assert!(optimal_gap(&v, &[1.0], &[1.0], &[1e8 + 50.0], 1e8 + 50.0, -1e8 + 7.0).is_some_and(|g| (g - 50.0).abs() < 1e-6));
    }

    /// x0 + x1 >= 3, 0 <= x <= 1 は実行不能。範囲を 0..2 にすると可能なので、同じ重みは証明にならない
    #[test]
    fn prunechk_infeasible_needs_a_gap() {
        let rows = vec![vec![(0, 1.0), (1, 1.0)]];
        let (rl, ru) = ([3.0], [f64::INFINITY]);
        assert!(infeasible_ok(&view(&rows, &rl, &ru, &[0.0, 0.0], &[1.0, 1.0]), &[1.0]));
        assert!(infeasible_ok(&view(&rows, &rl, &ru, &[0.0, 0.0], &[1.0, 1.0]), &[-1.0]));
        assert!(!infeasible_ok(&view(&rows, &rl, &ru, &[0.0, 0.0], &[2.0, 2.0]), &[1.0]));
    }

    /// 真の値が 0 の被約費用に残った丸めが上限 1e12 に掛かって落ちる重みは、行の重みへ戻すと通る。正しくない打ち切り値は磨いても通らない
    #[test]
    fn prunechk_polish_moves_noise_back_into_the_rows() {
        // min x0, x0 − x1 = 5, x1 >= 0, x0 <= 1e12: y = 1 で下界 5。y を 1e-13 だけずらすと x0 の被約費用が −1e-13
        let rows = vec![vec![(0, 1.0), (1, -1.0)]];
        let v = view(&rows, &[5.0], &[5.0], &[0.0, 0.0], &[1e12, 10.0]);
        let y = [1.0 + 1e-13];
        assert!(!bound_ok(&v, &[1.0, 0.0], &y, 5.0, 0.0));
        assert!(polish_ok(&v, &[1.0, 0.0], &y, Some(&[5.0, 0.0]), 5.0, 0.0));
        assert!(!polish_ok(&v, &[1.0, 0.0], &y, Some(&[5.0, 0.0]), 5.1, 0.0));
    }

    /// 右辺 1e16 どうしの差が 1 だけの隙間: 倍精度の丸めの幅では言えず、倍々精度で言える
    #[test]
    fn prunechk_double_double_sees_small_gaps() {
        let rows = vec![vec![(0, 1.0)], vec![(0, 1.0)]];
        let v = view(&rows, &[1e16, f64::NEG_INFINITY], &[f64::INFINITY, 1e16 - 2.0], &[f64::NEG_INFINITY], &[f64::INFINITY]);
        assert!(!(bound(&v, None, &[1.0, -1.0], 1.0, 1e-9, false) > 0.0));
        assert!(infeasible_ok(&v, &[1.0, -1.0]));
    }
}
