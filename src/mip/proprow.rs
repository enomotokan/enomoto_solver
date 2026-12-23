//! `ENOMOTO_MIP_PROPROW=<文字>` (2026-12-12 から既定 `s`、`=0`・`off` で切。利用者の方針 (中立なら入れる)、analysis/proprow_20261212。HEAD5 の 2026-12-12 の依頼、利用者の案「変数の範囲だけでなく式の範囲を見る推論」、
//! analysis/worse_dual_20261211 の 11・12 節): 疎化 ([`super::sparsify_rows_highs`]) と同じ候補探しで、等式の倍を足すと列が消える
//! (行が短くなる) 行を見つけ、組み合わせた行を **伝播専用の行** として足す。LP には入れず、元の行もそのまま残す。
//! 行を書き換えないので、LP の非零は増えず、使うかどうかの条件 (疎化の f ≥ 0.6) も要らない。
//! 前処理の最後の疎化 (`ENOMOTO_MIP_SPARSIFY_LATE`) は `s` を既定にしたときに片付けた (`s` の後ではどの問題でも 0 行だった)。`=0` では疎化はかからない。
//! - `p`: 前処理のプロービング (LCG のプロービングの手 [`super::prelcg::lcg_probe`]、根の伝播と probe_sweep の定義域) に足す。
//! - `s` (HEAD5 の 2026-12-12 の追加の依頼、疎化を 2 つに分ける): プロービングの前に ([`super::probe`] の PRELCG P の道筋の入口で) 疎化の候補を探し、
//!   (a) 行の非零が減る組み合わせ (HiGHS の規則: 消える非零 > フィルイン。行ごとの非零の増減そのもので決め、f ≥ 0.6 の閾値は使わない) は
//!   模型の行を本当に書き換え、(b) 非零は減らないが連続列の数が減る組み合わせは、行は書き換えずに伝播専用の行としてその回のプロービングに渡す
//!   ([`split`]、[`take_pending`])。`p` と両方立てると、(a) の後の問題で `p` の行も作って足す。
//!
//! 正しさ: 組み合わせた行は元の行と等式の線形結合なので大域で正しい。数値は安全側に作る: 疎化の手順 (行, 等式, 倍率) をなぞり直し、
//! 消した小さい係数 (|v| ≤ 1e-9) は列の境界が有限のときだけ消して、その寄与 |v|·max(|下限|, |上限|) だけ行の範囲を広げる
//! (境界が無限なら係数を残す)。等式の誤差の幅も倍率をかけて引き継ぎ、最後に 1e-9·(1 + |範囲|) を足して両側を広げる。
//! 係数の大きさの比が 1e9 を越える行 (桁落ちの恐れ) は足さない。
use super::problem::MipProblem;
use crate::fixhash::HashMap;
use std::cell::RefCell;
use std::sync::OnceLock;

type PropRow = (Vec<(usize, f64)>, f64, f64);

thread_local! {
    /// `s` の (b) の行: [`split`] が積み、すぐ後の [`super::prelcg::lcg_probe`] が受け取る
    static PENDING: RefCell<Option<Vec<PropRow>>> = const { RefCell::new(None) };
}

pub(crate) fn has(c: char) -> bool {
    static V: OnceLock<Option<String>> = OnceLock::new();
    V.get_or_init(|| match env_str!("ENOMOTO_MIP_PROPROW") {
        Some(v) if v == "0" || v == "off" => None,
        Some(v) if !v.is_empty() => Some(v.to_string()),
        _ => Some("s".to_string()),
    })
    .as_ref()
    .is_some_and(|v| v.contains(c))
}

/// 足した行の数え
#[derive(Default, Clone, Copy, Debug)]
pub(crate) struct Stats {
    /// 疎化の手順の数
    pub ops: usize,
    /// 足した行の数と非零
    pub rows: usize,
    pub nnz: usize,
    /// 書き換わったが短くならなかった・桁の比で捨てた行
    pub not_shorter: usize,
    pub bad_scale: usize,
    /// 消した列 (元の行の長さ − 足した行の長さ の和)
    pub removed: usize,
    pub secs: f64,
}

/// 伝播専用の行 (列番号の昇順の (列, 係数), 下限, 上限) を作る
pub(crate) fn derive(p: &MipProblem) -> (Vec<(Vec<(usize, f64)>, f64, f64)>, Stats) {
    let t0 = std::time::Instant::now();
    let mut st = Stats::default();
    let (mut rows, mut lo, mut up) = (p.rows.clone(), p.row_lo.clone(), p.row_up.clone());
    let mut ops: Vec<(usize, usize, f64)> = Vec::new();
    super::sparsify_rows_highs(&mut rows, &mut lo, &mut up, &p.is_int, &p.col_lo, &p.col_up, p.n, Some(&mut ops), None);
    drop(rows);
    st.ops = ops.len();
    // なぞり直し (誤差の幅つき)
    let mut r: HashMap<usize, HashMap<usize, f64>> = HashMap::default();
    let mut rlo = p.row_lo.clone();
    let mut rup = p.row_up.clone();
    let mut tol = vec![0.0f64; p.m];
    let mut order: Vec<usize> = Vec::new();
    for &(row, e, s) in &ops {
        if !r.contains_key(&e) {
            r.insert(e, p.rows[e].iter().copied().collect());
        }
        if !r.contains_key(&row) {
            r.insert(row, p.rows[row].iter().copied().collect());
            order.push(row);
        }
        let re: Vec<(usize, f64)> = r[&e].iter().map(|(&j, &a)| (j, a)).collect();
        let rhs = rlo[e];
        if rlo[row].is_finite() {
            rlo[row] += s * rhs;
        }
        if rup[row].is_finite() {
            rup[row] += s * rhs;
        }
        let mut t = tol[row] + s.abs() * tol[e] + 1e-12 * (s * rhs).abs();
        let rr = r.get_mut(&row).unwrap();
        for (j, a) in re {
            let v = rr.get(&j).copied().unwrap_or(0.0) + s * a;
            if v == 0.0 {
                rr.remove(&j);
            } else if v.abs() <= 1e-9 && p.col_lo[j].is_finite() && p.col_up[j].is_finite() {
                t += v.abs() * p.col_lo[j].abs().max(p.col_up[j].abs());
                rr.remove(&j);
            } else {
                rr.insert(j, v);
            }
        }
        tol[row] = t;
    }
    let mut out = Vec::new();
    for row in order {
        let rr = &r[&row];
        if rr.len() >= p.rows[row].len() || rr.is_empty() {
            st.not_shorter += 1;
            continue;
        }
        let (mn, mx) = rr.values().fold((f64::INFINITY, 0.0f64), |(a, b), &v| (a.min(v.abs()), b.max(v.abs())));
        if mx > 1e9 * mn {
            st.bad_scale += 1;
            continue;
        }
        let mut v: Vec<(usize, f64)> = rr.iter().map(|(&j, &a)| (j, a)).collect();
        v.sort_unstable_by_key(|x| x.0);
        let sl = |b: f64| tol[row] + 1e-9 * (1.0 + b.abs());
        let l = if rlo[row].is_finite() { rlo[row] - sl(rlo[row]) } else { f64::NEG_INFINITY };
        let u = if rup[row].is_finite() { rup[row] + sl(rup[row]) } else { f64::INFINITY };
        st.removed += p.rows[row].len() - v.len();
        st.nnz += v.len();
        st.rows += 1;
        out.push((v, l, u));
    }
    st.secs = t0.elapsed().as_secs_f64();
    (out, st)
}

/// 伝播専用の行を足した問題 (`s` の (b) の行と `p` の行)。足す行がなければ `None`
pub(crate) fn augmented(p: &MipProblem, verbose: bool, tag: &str) -> Option<MipProblem> {
    let mut extra = if has('s') { take_pending() } else { Vec::new() };
    if has('p') {
        let (rows, st) = derive(p);
        if verbose {
            eprintln!(
                "MIP: PROPROW {tag}: {} rows added ({} nonzeros, {} columns removed by the combinations; {} sparsify steps, {} rewritten rows not shorter, {} badly scaled) ({:.3}s)",
                st.rows, st.nnz, st.removed, st.ops, st.not_shorter, st.bad_scale, st.secs
            );
        }
        extra.extend(rows);
    }
    with_rows(p, extra)
}

/// 行 `cr` + `s` × 等式 `re` (右辺 `rhs`) を伝播専用の行として作る ([`super::sparsify_rows_highs`] の `pb`)。連続列の数が減らなければ、
/// または係数の大きさの比が 1e9 を越えれば `None`。数値は安全側 (小さい係数は境界が有限のときだけ消してその分広げ、両側を広げる)
#[allow(clippy::too_many_arguments)]
pub(crate) fn combine(cr: &HashMap<usize, f64>, re: &[(usize, f64)], s: f64, rhs: f64, lo: f64, up: f64, is_int: &[bool], col_lo: &[f64], col_up: &[f64]) -> Option<PropRow> {
    let cont0 = cr.keys().filter(|&&j| !is_int[j]).count();
    let mut v: HashMap<usize, f64> = cr.clone();
    let mut t = 1e-12 * (s * rhs).abs();
    for &(j, a) in re {
        let x = v.get(&j).copied().unwrap_or(0.0) + s * a;
        if x == 0.0 {
            v.remove(&j);
        } else if x.abs() <= 1e-9 && col_lo[j].is_finite() && col_up[j].is_finite() {
            t += x.abs() * col_lo[j].abs().max(col_up[j].abs());
            v.remove(&j);
        } else {
            v.insert(j, x);
        }
    }
    if v.is_empty() || v.keys().filter(|&&j| !is_int[j]).count() >= cont0 {
        return None;
    }
    let (mn, mx) = v.values().fold((f64::INFINITY, 0.0f64), |(a, b), &x| (a.min(x.abs()), b.max(x.abs())));
    if mx > 1e9 * mn {
        return None;
    }
    let mut row: Vec<(usize, f64)> = v.into_iter().collect();
    row.sort_unstable_by_key(|x| x.0);
    let sl = |b: f64| t + 1e-9 * (1.0 + b.abs());
    let l = if lo.is_finite() { lo + s * rhs - sl(lo + s * rhs) } else { f64::NEG_INFINITY };
    let u = if up.is_finite() { up + s * rhs + sl(up + s * rhs) } else { f64::INFINITY };
    Some((row, l, u))
}

/// `s`: (a) 非零が減る組み合わせで `prob` の行を書き換え、(b) の行をすぐ後のプロービングのために積む。書き換えた行の数を返す
pub(crate) fn split(prob: &mut MipProblem, verbose: bool) -> usize {
    let t0 = std::time::Instant::now();
    let nz0 = prob.nnz;
    let mut b: Vec<PropRow> = Vec::new();
    // 試作 `ENOMOTO_MIP_PROPB` の `r` ([`super::propb::record_split`]): 書き換えの手順を書き留める (書き換えそのものは変えない)
    let rec = super::propb::has('r');
    let pre = rec.then(|| prob.rows.clone());
    let mut ops: Vec<(usize, usize, f64)> = Vec::new();
    let k = super::sparsify_rows_highs(&mut prob.rows, &mut prob.row_lo, &mut prob.row_up, &prob.is_int, &prob.col_lo, &prob.col_up, prob.n, rec.then_some(&mut ops), Some(&mut b));
    if let Some(pre) = pre {
        let (ok, skip) = super::propb::record_split(&pre, &ops, &prob.rows, &prob.row_lo, &prob.row_up);
        if verbose {
            eprintln!("MIP: PROPB r: recorded {ok} rewritten rows ({skip} rewrites not recorded: several equations or a rewritten equation)");
        }
    }
    // 1 列以下に縮んだ行は列の境界にして落とす (前処理の最後の疎化の `PREMARG` の `s` と同じ。プロービングに成果がないとかけ直しが
    // 回らず、行のまま LP に残る: kasai は 462 行)。矛盾が見つかったら落とさない (この後の伝播が見つける)
    let mut dropped = 0usize;
    if k > 0 {
        if let Some((lo2, up2, keep)) = super::sparsify_unit_rows(&prob.col_lo, &prob.col_up, &prob.is_int, &prob.rows, &prob.row_lo, &prob.row_up) {
            dropped = keep.iter().filter(|&&b| !b).count();
            if dropped > 0 {
                let (mut rows, mut rlo, mut rup) = (Vec::new(), Vec::new(), Vec::new());
                for i in 0..prob.m {
                    if keep[i] {
                        rows.push(std::mem::take(&mut prob.rows[i]));
                        rlo.push(prob.row_lo[i]);
                        rup.push(prob.row_up[i]);
                    }
                }
                let mut q = MipProblem::from_rows(lo2, up2, prob.cost.clone(), prob.offset, prob.sense_sign, prob.is_int.clone(), rows, rlo, rup);
                q.conflict_edges = std::mem::take(&mut prob.conflict_edges);
                q.implied_bounds = std::mem::take(&mut prob.implied_bounds);
                *prob = q;
            }
        }
    }
    if k > 0 && dropped == 0 {
        let mut cols: Vec<Vec<(usize, f64)>> = vec![Vec::new(); prob.n];
        for (i, r) in prob.rows.iter().enumerate() {
            for &(j, v) in r {
                cols[j].push((i, v));
            }
        }
        prob.cols = cols;
        prob.nnz = prob.rows.iter().map(|r| r.len()).sum();
    }
    if verbose {
        let bnz: usize = b.iter().map(|r| r.0.len()).sum();
        eprintln!(
            "MIP: PROPROW s: (a) rewrote {k} rows (nonzeros {nz0} -> {}, {dropped} rows of at most one column made bounds), (b) {} propagation rows ({bnz} nonzeros) ({:.3}s)",
            prob.nnz,
            b.len(),
            t0.elapsed().as_secs_f64()
        );
    }
    PENDING.with(|p| *p.borrow_mut() = Some(b));
    k
}

/// [`split`] が積んだ (b) の行を受け取る (無ければ空)
pub(crate) fn take_pending() -> Vec<PropRow> {
    PENDING.with(|p| p.borrow_mut().take()).unwrap_or_default()
}

/// `p` に `extra` の行を足した問題 (列・境界・組・含意は同じ)。足す行がなければ `None`
pub(crate) fn with_rows(p: &MipProblem, extra: Vec<PropRow>) -> Option<MipProblem> {
    if extra.is_empty() {
        return None;
    }
    let mut rows = p.rows.clone();
    let mut lo = p.row_lo.clone();
    let mut up = p.row_up.clone();
    for (v, l, u) in extra {
        rows.push(v);
        lo.push(l);
        up.push(u);
    }
    let mut q = MipProblem::from_rows(p.col_lo.clone(), p.col_up.clone(), p.cost.clone(), p.offset, p.sense_sign, p.is_int.clone(), rows, lo, up);
    // from_rows は整数列の境界を丸めるが、p の境界は丸め済みなので同じ
    q.conflict_edges = p.conflict_edges.clone();
    q.implied_bounds = p.implied_bounds.clone();
    Some(q)
}
