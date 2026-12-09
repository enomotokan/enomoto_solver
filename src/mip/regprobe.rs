//! 試作 `ENOMOTO_MIP_REGPROBE` (既定は切、analysis/regprobe_20261208、docs/backlog.md の「領域のプロービング」): 前処理の LP による固定
//! ([`super::lp_probe`]) の最初の LP の直後に、空間を 2 つの「かつ」の領域で覆う組を作り、片方の領域に打ち切り値より良い解がなければ、
//! もう片方の「かつ」の文字を固定する。
//!
//! - 領域の組: 0-1 の列 x ごとに、R1 = (x = 1 ∧ x = 1 が含意する文字)、R2 = (x = 0 ∧ x = 0 が含意する文字)。含意は長さ 2 の
//!   組から 1 段で取る (前処理: 問題の `conflict_edges`。前処理の LCG が問題に返した組を含む。木: それに木の学んだ長さ 2 の節を足す)。
//!   両側とも含意がなければ今の LP プロービングと同じなので作らない。R1 ∪ R2 は含意の成り立つ空間の全部。
//!   前処理の LCG の探索役の中の節は、打ち切り値に厳密に頼る (暫定解を除く) ものがありうるので、非厳密の前処理では使わない。
//! - ふるい (LP なし): 最初の LP の値 z と被約費用 d から、c x ≥ z + Σ_j d_j (x_j − x*_j) (被約費用の行。x* は LP の解)。領域の
//!   定義域での右辺の最小 (列ごとに区間の端で) を下界の見積もりにする。数値の誤差の見積もりを引く。
//! - 本番 (LP): 残った組のうち、見積もりが打ち切り値に近い組から、最初の LP の基底で温めた LP ([`lp_try`]) で両側を解く。
//! - 消し方は**非厳密**: 下界が打ち切り値 U + 許容を厳密に越える領域だけを消す (U の値の解、すなわち暫定解は必ず残る)。
//!   片方が消えたら、もう片方の文字を問題の境界に書く (U より良い解は全部そちらにある)。両方消えたら、U より良い解はない:
//!   暫定解が今の問題で実行可能なら、列をその値に固定する (U の値の解が最適)。どちらも暫定解を問題に残すので、暫定解を
//!   持ち込まない読み手 (再スタート・後処理) にも害がない。打ち切り値つき (Below(U)) の知識で、定式化に返す道は使わない。
//! - 手数: LP の手間 (ticks) の和が min(固定できた組の数 + 1, 倍率 [`lp_cap`]) × (最初の LP の手間) 以下の間だけ解く。
//! - 連鎖 (HEAD5 の依頼その 3、p・c・i とも): 組を 1 つ消して固定するたびに伝播し、締めた境界で残りの組の見積もりを差分で直してから ([`Est`])
//!   次の組を試す。伝播で矛盾したら、p は安全側で何もしない (始めの境界に戻す)、c は刈り込みの上限より良い解なし、i は何もしない (木が刈る)。
//! - [`lp_try`] は EwwjY の「lpprobe の後の LP の手」と共有する部品 (文字 k 本の境界を置いて温めた LP を解き、戻す)。

use super::conflict_pool::Lit;
use std::sync::atomic::{AtomicU64, Ordering};
use super::lp::{LpStatus, SolveLimits};
use super::problem::MipProblem;
use crate::simplex::mip_lp::TwoStageLp;

/// 切り替え (`ENOMOTO_MIP_REGPROBE`、既定は切)。文字: `p` 前処理の最初の LP の直後、`c` 根のカットのループの後 (木の空間で組を作り直す)、
/// `i` 暫定解が良くなるたびに溜めた組の下界と打ち切り値を比べる、`l` 条件つきの下界の溜め ([`super::condlb`])、
/// `u` GAP1 の LP プロービングを LCG の形に (子の証明の行から節、すぐ伝播で連鎖、生き残った子の値を `l` に)、
/// `w` GAP1 の子の双対の証明の行を RCROW の行として LCG に渡す (`1` は `pic`)
pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_REGPROBE").is_some_and(|v| !v.is_empty() && v != "0" && v != "off")
}

pub(crate) fn has(c: char) -> bool {
    env_str!("ENOMOTO_MIP_REGPROBE").is_some_and(|v| v.contains(c) || (v == "1" && "pic".contains(c)))
}

/// [`lp_try`] の結果
#[derive(Debug)]
pub(crate) enum LpTry {
    /// 実行不能 (Farkas の証明の行 (係数, 右辺, 誤差の見積もり) が作れれば添える)
    Infeasible(Option<(Vec<(usize, f64)>, f64, f64)>),
    /// 打ち切り値以上 (双対の証明の行が作れれば添える)
    Cutoff(Option<(Vec<(usize, f64)>, f64, f64)>),
    /// 最適値 (定数項なし)
    Bound(f64),
    /// 答えが出なかった
    Unknown,
}

/// LP `lp` (問題 `p` の全部の行、列の境界は今の問題の境界) に、文字 `lits` の境界を置いて解き、境界と基底を元に戻す。
/// `cutoff` (定数項なし) を越えたら止める。返す 2 つ目は使った手間 (ticks)。文字の境界が今の境界と矛盾すれば `Infeasible(None)`
pub(crate) fn lp_try(lp: &mut TwoStageLp, p: &MipProblem, lits: &[Lit], cutoff: f64, deadline: Option<std::time::Instant>) -> (LpTry, f64) {
    let t0 = crate::ticks::total();
    let b0 = lp.basis();
    let mut lo = p.col_lo.clone();
    let mut up = p.col_up.clone();
    let mut touched: Vec<usize> = Vec::new();
    for &(j, is_up, v) in lits {
        if is_up {
            up[j] = up[j].min(v);
        } else {
            lo[j] = lo[j].max(v);
        }
        if lo[j] > up[j] {
            return (LpTry::Infeasible(None), 0.0);
        }
        touched.push(j);
    }
    touched.sort_unstable();
    touched.dedup();
    for &j in &touched {
        lp.set_col_bounds(j, lo[j], up[j]);
    }
    let st = lp.solve(&SolveLimits { cutoff, deadline, ..Default::default() });
    let res = match st {
        LpStatus::Infeasible => {
            let y = lp.farkas_ray();
            LpTry::Infeasible(y.and_then(|y| super::lcgthread::proof_row(lp, p, &y, false, cutoff, &lo, &up)))
        }
        LpStatus::ObjectiveBound => LpTry::Cutoff(super::lcgthread::proof_row(lp, p, &lp.row_duals(), true, cutoff, &lo, &up)),
        LpStatus::Optimal => {
            let z = lp.objective();
            if z >= cutoff {
                LpTry::Cutoff(super::lcgthread::proof_row(lp, p, &lp.row_duals(), true, cutoff, &lo, &up))
            } else {
                LpTry::Bound(z)
            }
        }
        _ => LpTry::Unknown,
    };
    for &j in &touched {
        lp.set_col_bounds(j, p.col_lo[j], p.col_up[j]);
    }
    lp.set_basis(&b0);
    (res, (crate::ticks::total() - t0).max(0.0))
}

/// 0-1 の列か (今の境界で)
fn bin(p: &MipProblem, j: usize) -> bool {
    p.is_int[j] && p.col_lo[j] == 0.0 && p.col_up[j] == 1.0
}

/// 文字の番号 (2j: x_j = 1、2j + 1: x_j = 0) を (列, 値) に
fn lit_of(c: u32) -> (usize, f64) {
    ((c / 2) as usize, if c % 2 == 0 { 1.0 } else { 0.0 })
}

/// 被約費用の行の見積もりの部品: 列 j の区間 [l, u] での d_j (x_j − x*_j) の最小
fn rc_min(d: f64, xs: f64, l: f64, u: f64) -> f64 {
    if d > 0.0 {
        d * (l - xs)
    } else if d < 0.0 {
        d * (u - xs)
    } else {
        0.0
    }
}

/// 連鎖 (HEAD5 の依頼その 3) の見積もりの更新: 被約費用の行 c x ≥ z + Σ_j d_j (x_j − x*_j) の下界の見積もり ([`build`]) を、境界が締まるたびに
/// 差分で直す。領域の側の見積もり = z + Σ_j rc_min(j の区間) + Σ_{側の文字 (j, v)} (rc_min(v, v) − rc_min(j の区間)) なので、側の文字の列の
/// 区間は打ち消し合う。境界が締まった列 j の rc_min の増え Δ_j を全体の和 `dsum` に足し、側の文字の列の分を引けば、[`build`] のときの見積もりから
/// 今の見積もりが出る (列ごとの増えの和は `dcum`)。締めた境界の数値の誤差の見積もりは全体の和から引く (安全側)。側の文字が今の境界と矛盾すれば、その側は空
pub(crate) struct Est {
    x: Vec<f64>,
    rc: Vec<f64>,
    lo: Vec<f64>,
    up: Vec<f64>,
    dcum: Vec<f64>,
    dsum: f64,
}

impl Est {
    /// [`build`] に渡したのと同じ LP の解・被約費用・境界から始める
    pub(crate) fn new(x: &[f64], rc: &[f64], lo: &[f64], up: &[f64]) -> Self {
        Est { x: x.to_vec(), rc: rc.to_vec(), lo: lo.to_vec(), up: up.to_vec(), dcum: vec![0.0; lo.len()], dsum: 0.0 }
    }

    /// 新しい境界 (締まる向きだけ取る) に合わせる。変わった列の数を返す
    pub(crate) fn update(&mut self, nlo: &[f64], nup: &[f64]) -> usize {
        let mut k = 0usize;
        for j in 0..self.lo.len().min(nlo.len()).min(nup.len()) {
            let (l, u) = (nlo[j].max(self.lo[j]), nup[j].min(self.up[j]));
            if l == self.lo[j] && u == self.up[j] {
                continue;
            }
            if l > u {
                // 空の区間 (呼び手が矛盾として扱う)。見積もりは直さない
                continue;
            }
            let (d, xs) = (self.rc[j], self.x[j]);
            let (old, new) = (rc_min(d, xs, self.lo[j], self.up[j]), rc_min(d, xs, l, u));
            if old.is_finite() && new.is_finite() {
                let dl = new - old;
                self.dcum[j] += dl;
                self.dsum += dl - 1e-9 * d.abs() * (1.0 + xs.abs() + l.abs() + u.abs());
            }
            self.lo[j] = l;
            self.up[j] = u;
            k += 1;
        }
        k
    }

    /// 側 `side` ([`build`] のときの見積もり `est0`) の今の見積もり。側がない・側の文字が今の境界と矛盾すれば無限大 (その側は空)
    pub(crate) fn side(&self, est0: f64, side: Option<&[u32]>) -> f64 {
        let Some(side) = side else { return f64::INFINITY };
        if !est0.is_finite() {
            return est0;
        }
        let mut s = est0 + self.dsum;
        for &c in side {
            let (j, v) = lit_of(c);
            if v < self.lo[j] || v > self.up[j] {
                return f64::INFINITY;
            }
            s -= self.dcum[j];
        }
        s
    }
}

/// 領域の組 (列 `j` の R1 = x_j = 1 側、R2 = x_j = 0 側。文字の番号は 2j: x_j = 1、2j + 1: x_j = 0) と、被約費用の行の下界の見積もり
/// (定数項なし)。空の領域 (含意どうしが矛盾) は `None`
pub(crate) struct Pair {
    pub j: usize,
    pub side: [Option<Vec<u32>>; 2],
    pub est: [f64; 2],
}

/// 段 p・c の LP の手間の上限 (最初の LP・根の LP の手間の何倍まで。`ENOMOTO_T_MIP_REGPROBE_LP_CAP`、既定 20)
pub(crate) fn lp_cap() -> f64 {
    tunable!("ENOMOTO_T_MIP_REGPROBE_LP_CAP", 20.0, f64)
}

/// 長さ 2 の組 (a, b) (「a と b は同時に成り立たない」) から、1 段の含意 a → ¬b、b → ¬a を作る (0-1 の列だけ)
pub(crate) fn implications(n: usize, is_bin: &dyn Fn(usize) -> bool, pairs: &[(u32, u32)]) -> Vec<Vec<u32>> {
    let mut imp: Vec<Vec<u32>> = vec![Vec::new(); 2 * n];
    for &(a, b) in pairs {
        let (ja, jb) = ((a / 2) as usize, (b / 2) as usize);
        if ja >= n || jb >= n || ja == jb || !is_bin(ja) || !is_bin(jb) {
            continue;
        }
        imp[a as usize].push(b ^ 1);
        imp[b as usize].push(a ^ 1);
    }
    for v in imp.iter_mut() {
        v.sort_unstable();
        v.dedup();
    }
    imp
}

/// 行 1 本からの長さ 2 の組 (「文字 a と b は同時に成り立たない」、文字の番号は 2j: x_j = 1、2j + 1: x_j = 0)。行 Σ a x ≤ b (下限は −1 倍) の
/// 最小活動量 (有限のときだけ) に、文字 l を置いたときの増え δ_l を足して、δ_a + δ_b が残り (b − 最小活動量) を越える組を出す
/// (問題の `conflict_edges` は前処理のプロービングの後でできるので、最初の LP の直後にはまだない)。手間は組の数と行の長さで数え、
/// `max_work` を越えたらやめる
pub(crate) fn row_pairs(p: &MipProblem, is_bin: &dyn Fn(usize) -> bool, lo: &[f64], up: &[f64], max_work: usize) -> Vec<(u32, u32)> {
    let mut out: Vec<(u32, u32)> = Vec::new();
    let mut work = 0usize;
    let mut lits: Vec<(f64, u32)> = Vec::new();
    'rows: for (i, row) in p.rows.iter().enumerate() {
        for (sg, rhs) in [(1.0f64, p.row_up[i]), (-1.0f64, -p.row_lo[i])] {
            if !rhs.is_finite() {
                continue;
            }
            work += row.len();
            if work > max_work {
                break 'rows;
            }
            let mut minact = 0.0f64;
            let mut fin = true;
            lits.clear();
            for &(j, a) in row {
                let a = sg * a;
                let m = if a > 0.0 { a * lo[j] } else { a * up[j] };
                if !m.is_finite() {
                    fin = false;
                    break;
                }
                minact += m;
                if is_bin(j) && lo[j] < up[j] {
                    // 増える側の文字: a > 0 なら x_j = 1 (増え a)、a < 0 なら x_j = 0 (増え −a)
                    if a > 0.0 {
                        lits.push((a, 2 * j as u32));
                    } else if a < 0.0 {
                        lits.push((-a, 2 * j as u32 + 1));
                    }
                }
            }
            if !fin || lits.len() < 2 {
                continue;
            }
            let slack = rhs - minact;
            let tol = 1e-9 * (1.0 + rhs.abs().max(minact.abs()));
            lits.sort_by(|a, b| b.0.total_cmp(&a.0));
            for x in 0..lits.len() {
                // δ_x が単独で残りを越える文字は前処理が固定する (組にしない)
                if lits[x].0 > slack + tol {
                    continue;
                }
                for y in x + 1..lits.len() {
                    if lits[x].0 + lits[y].0 <= slack + tol {
                        break;
                    }
                    out.push((lits[x].1.min(lits[y].1), lits[x].1.max(lits[y].1)));
                    work += 1;
                }
                if work > max_work {
                    break 'rows;
                }
            }
        }
    }
    out.sort_unstable();
    out.dedup();
    out
}

/// 被約費用の行 c x ≥ z + Σ_j d_j (x_j − x*_j) (x* は LP の解、z はその値) から、境界 `lo`・`up` での領域ごとの下界の見積もりを作る
/// (誤差の見積もりを引く)。両側とも含意のない列は作らない (今の LP プロービングと同じ)。見積もれなければ `None`
#[allow(clippy::too_many_arguments)]
pub(crate) fn build(n: usize, is_bin: &dyn Fn(usize) -> bool, imp: &[Vec<u32>], lo: &[f64], up: &[f64], x: &[f64], rc: &[f64], z: f64) -> Option<Vec<Pair>> {
    if x.len() < n || rc.len() < n || !z.is_finite() {
        return None;
    }
    let mut base = 0.0f64;
    let mut err = 0.0f64;
    for j in 0..n {
        let d = rc[j];
        if d == 0.0 {
            continue;
        }
        let m = rc_min(d, x[j], lo[j], up[j]);
        if !m.is_finite() {
            // 向きの側の境界が無限の列に被約費用が残った: 見積もりが作れない
            return None;
        }
        base += m;
        err += d.abs() * (1.0 + x[j].abs() + lo[j].abs().min(up[j].abs()));
    }
    let err = err * 1e-9 + 1e-9 * (1.0 + z.abs());
    let est = |lits: &[u32]| -> f64 {
        let mut s = z + base - err;
        for &c in lits {
            let (j, v) = lit_of(c);
            s += rc_min(rc[j], x[j], v, v) - rc_min(rc[j], x[j], lo[j], up[j]);
        }
        s
    };
    let mut out = Vec::new();
    for j in 0..n {
        if !is_bin(j) {
            continue;
        }
        let (c1, c0) = (2 * j as u32, 2 * j as u32 + 1);
        if imp[c1 as usize].is_empty() && imp[c0 as usize].is_empty() {
            continue;
        }
        let mk = |c: u32| -> Option<Vec<u32>> {
            let mut v = vec![c];
            v.extend(imp[c as usize].iter().copied().filter(|&e| {
                // 既に定まった列の文字は、定まった値と同じなら要らない (違えば領域は空)
                let (jj, val) = lit_of(e);
                !(lo[jj] == up[jj] && lo[jj] == val)
            }));
            v.sort_unstable();
            v.dedup();
            if v.windows(2).any(|w| w[0] ^ 1 == w[1]) {
                return None;
            }
            if v.iter().any(|&e| {
                let (jj, val) = lit_of(e);
                val < lo[jj] || val > up[jj]
            }) {
                return None;
            }
            Some(v)
        };
        let side = [mk(c1), mk(c0)];
        let est = [side[0].as_ref().map_or(f64::INFINITY, |v| est(v)), side[1].as_ref().map_or(f64::INFINITY, |v| est(v))];
        out.push(Pair { j, side, est });
    }
    Some(out)
}

/// 領域の文字 (番号) を衝突の文字の形 (x_j ≥ 1 か x_j ≤ 0) に
pub(crate) fn lits_of(side: &[u32]) -> Vec<Lit> {
    side.iter()
        .map(|&c| {
            let (j, v) = lit_of(c);
            if v > 0.5 {
                (j, false, 1.0)
            } else {
                (j, true, 0.0)
            }
        })
        .collect()
}

/// 領域の文字 (番号) を (列, 値) に
pub(crate) fn fixes_of(side: &[u32]) -> Vec<(usize, f64)> {
    side.iter().map(|&c| lit_of(c)).collect()
}

/// 最初の LP の直後の領域のプロービング ([`super::lp_probe`] から呼ぶ)。`x`・`rc`・`z` は最初の LP の解・被約費用・値 (定数項なし)、
/// `u` は暫定解の値 (定数項なし。非厳密に使う)、`sol` はその解 (両方の領域が消えたときに列を固定する)、`first_ticks` は最初の LP の手間。
/// 含意は問題の長さ 2 の組 (`conflict_edges`。前処理の LCG が返した組を含む) から取る。締めた境界は `prob` と `lp` に書く。締めた列の数を返す
#[allow(clippy::too_many_arguments)]
pub(crate) fn after_first_lp(
    prob: &mut MipProblem,
    lp: &mut TwoStageLp,
    x: &[f64],
    rc: &[f64],
    z: f64,
    u: f64,
    sol: Option<&[f64]>,
    first_ticks: f64,
    first_secs: f64,
    deadline: Option<std::time::Instant>,
    verbose: bool,
) -> usize {
    let n = prob.n;
    if x.len() != n || rc.len() != n || !u.is_finite() || !z.is_finite() {
        return 0;
    }
    let t0 = std::time::Instant::now();
    // 打ち切り値の許容 (木の刈り込みの上限と同じ形)。消すのは下界が u + tol を越える領域だけ (u の値の解は残る)
    let lim = u + 1e-6 * u.abs().max(1.0);
    let isb = |j: usize| bin(prob, j);
    let mut edges = prob.conflict_edges.clone();
    edges.extend(row_pairs(prob, &isb, &prob.col_lo, &prob.col_up, 20 * prob.nnz.max(1000)));
    let imp = implications(n, &isb, &edges);
    let Some(cand) = build(n, &isb, &imp, &prob.col_lo, &prob.col_up, x, rc, z) else { return 0 };
    let n_pairs = cand.len();
    let t_build = t0.elapsed().as_secs_f64();
    // 連鎖 (HEAD5 の依頼その 3): 組を 1 つ消して固定するたびに、前処理の定義域で伝播し、締めた境界を `prob`・`lp` に書き、残りの組の見積もりを
    // 締めた境界で更新してから次の組を試す ([`Est`])。伝播で矛盾したら、安全側で何もしない (始めの境界に戻す)
    let (lo0, up0) = (prob.col_lo.clone(), prob.col_up.clone());
    let mut dom = super::domain::Domain::new(prob);
    let mut est = Est::new(x, rc, &prob.col_lo, &prob.col_up);
    let mut contra = !dom.propagate(prob);
    let mut chain_props = 0usize;
    // 定義域の境界を `prob`・`lp`・見積もりに写す
    let sync = |prob: &mut MipProblem, lp: &mut TwoStageLp, dom: &super::domain::Domain, est: &mut Est| {
        for j in 0..prob.n {
            if dom.lo[j] > prob.col_lo[j] || dom.up[j] < prob.col_up[j] {
                prob.col_lo[j] = prob.col_lo[j].max(dom.lo[j]);
                prob.col_up[j] = prob.col_up[j].min(dom.up[j]);
                lp.set_col_bounds(j, prob.col_lo[j], prob.col_up[j]);
            }
        }
        est.update(&prob.col_lo, &prob.col_up);
    };
    if !contra {
        sync(prob, lp, &dom, &mut est);
    }
    // 片側 `side` の文字を固定して伝播する。矛盾なら偽
    let apply = |prob: &mut MipProblem, lp: &mut TwoStageLp, dom: &mut super::domain::Domain, est: &mut Est, side: &[u32]| -> bool {
        for (j, v) in fixes_of(side) {
            if v < dom.lo[j] || v > dom.up[j] {
                return false;
            }
            dom.tighten_lower(prob, j, v);
            dom.tighten_upper(prob, j, v);
            if dom.infeasible {
                return false;
            }
        }
        if !dom.propagate(prob) {
            return false;
        }
        sync(prob, lp, dom, est);
        true
    };
    let mut alive = vec![true; cand.len()];
    let mut both_dead = false;
    let mut sieve_dead = 0usize;
    // ふるい (連鎖つき): 見積もりで片側が消える組を固定し、固定で見積もりが上がった組を次の周回で拾う (周回は 3 回まで)
    for _ in 0..3 {
        if contra || both_dead {
            break;
        }
        let before = sieve_dead;
        for (k, pr) in cand.iter().enumerate() {
            if !alive[k] {
                continue;
            }
            let e = [est.side(pr.est[0], pr.side[0].as_deref()), est.side(pr.est[1], pr.side[1].as_deref())];
            let (d1, d0) = (e[0] > lim, e[1] > lim);
            if d1 && d0 {
                both_dead = true;
                break;
            }
            if d1 || d0 {
                alive[k] = false;
                sieve_dead += 1;
                chain_props += 1;
                if !apply(prob, lp, &mut dom, &mut est, pr.side[if d1 { 1 } else { 0 }].as_ref().unwrap()) {
                    contra = true;
                    break;
                }
            }
        }
        if sieve_dead == before {
            break;
        }
    }
    // 本番: 見積もりの大きい方が打ち切り値に近い組から。LP の手間の和が min(消せた組 + 1, 上限の倍率) × 最初の LP の手間 以下で、
    // LP プロービングの締め切りの前の間 (倍率の上限がないと、消せる組が多い問題 (air03・nw04) で全部の組を回して時間切れまで止まらない)。
    // 秒も同じ倍率で最初の LP の秒 (0.01 秒以上) に揃える (nw04 では 1 回の LP の境界の付け外しが重く、手間の数えより秒が 4 倍ほど延びる)。
    // 試す前に今の見積もりで消えていれば、LP なしで固定する (連鎖で見積もりが上がった組)
    let (mut lp_tries, mut lp_dead, mut spent) = (0usize, 0usize, 0.0f64);
    if !both_dead && !contra {
        let mut order: Vec<usize> = (0..cand.len()).filter(|&k| alive[k]).collect();
        order.sort_by(|&a, &b| {
            let (pa, pb) = (&cand[a], &cand[b]);
            pb.est[0].max(pb.est[1]).total_cmp(&pa.est[0].max(pa.est[1])).then(pa.j.cmp(&pb.j))
        });
        let unit = first_ticks.max(1.0);
        let cap = lp_cap();
        let t_lp = std::time::Instant::now();
        for k in order {
            let pr = &cand[k];
            let e = [est.side(pr.est[0], pr.side[0].as_deref()), est.side(pr.est[1], pr.side[1].as_deref())];
            let mut dead = [e[0] > lim, e[1] > lim];
            let by_est = dead[0] || dead[1];
            if !by_est {
                let kk = (lp_dead as f64 + 1.0).min(cap);
                if spent > kk * unit || t_lp.elapsed().as_secs_f64() > kk * first_secs.max(0.01) || deadline.is_some_and(|d| std::time::Instant::now() > d) {
                    break;
                }
                for s in 0..2 {
                    let (r, tk) = lp_try(lp, prob, &lits_of(pr.side[s].as_ref().unwrap()), lim, deadline);
                    spent += tk;
                    lp_tries += 1;
                    dead[s] = matches!(r, LpTry::Infeasible(_) | LpTry::Cutoff(_));
                }
            }
            if dead[0] && dead[1] {
                both_dead = true;
                break;
            }
            if dead[0] || dead[1] {
                alive[k] = false;
                if by_est {
                    sieve_dead += 1;
                } else {
                    lp_dead += 1;
                }
                chain_props += 1;
                if !apply(prob, lp, &mut dom, &mut est, pr.side[if dead[0] { 1 } else { 0 }].as_ref().unwrap()) {
                    contra = true;
                    break;
                }
            }
        }
    }
    // 書く: 矛盾なら始めの境界に戻す (安全側)。両側とも消えた組があれば、暫定解が始めの問題で実行可能なら列をその値に固定する
    let restore = |prob: &mut MipProblem, lp: &mut TwoStageLp| {
        for j in 0..prob.n {
            if prob.col_lo[j] != lo0[j] || prob.col_up[j] != up0[j] {
                prob.col_lo[j] = lo0[j];
                prob.col_up[j] = up0[j];
                lp.set_col_bounds(j, lo0[j], up0[j]);
            }
        }
    };
    let mut k = 0usize;
    if contra {
        restore(prob, lp);
        if verbose {
            eprintln!("MIP: REGPROBE p: the propagation after a fixing found a contradiction; nothing applied");
        }
    } else if both_dead {
        restore(prob, lp);
        // u より良い解はない (u + 許容まで): 暫定解が今の問題で実行可能なら、列をその値に固定する (u の値の解が最適)
        if let Some(s) = sol.filter(|s| s.len() == n && prob.is_feasible(s, 1e-9)) {
            for j in 0..n {
                if prob.col_lo[j] < prob.col_up[j] {
                    let v = if prob.is_int[j] { s[j].round() } else { s[j] };
                    prob.col_lo[j] = v;
                    prob.col_up[j] = v;
                    lp.set_col_bounds(j, v, v);
                    k += 1;
                }
            }
        }
    } else {
        k = (0..n).filter(|&j| prob.col_lo[j] > lo0[j] || prob.col_up[j] < up0[j]).count();
        // 診断 (HEAD5 の依頼): 固定した整数列のうち最初の LP の解で端数だった数
        let fr = (0..n).filter(|&j| prob.is_int[j] && lo0[j] < up0[j] && prob.col_lo[j] == prob.col_up[j] && (x[j] - x[j].round()).abs() > 1e-6).count();
        st_add(P_FRAC, fr as u64);
    }
    st_add(P_CHAIN, chain_props as u64);
    for (i, v) in [n_pairs, sieve_dead, lp_tries, lp_dead, k, usize::from(both_dead)].into_iter().enumerate() {
        st_add(P0 + i, v as u64);
    }
    if verbose {
        eprintln!(
            "MIP: REGPROBE p: {n_pairs} region pairs ({} pairs of literals), sieve removed {sieve_dead}, LP {lp_tries} tries removed {lp_dead} ({spent:.3e} ticks, unit {first_ticks:.3e}), both sides gone {both_dead}, contradiction {contra}; tightened {k} columns after {chain_props} chained fixings ({:.3}s, of which building the pairs {t_build:.3}s)",
            edges.len(),
            t0.elapsed().as_secs_f64()
        );
    }
    k
}

/// 診断の数え (全スレッドの和。外側の求解の終わりに [`report`] が 1 行出して 0 に戻す)。番号は [`NAMES`]
pub(crate) static ST: [AtomicU64; NST] = [const { AtomicU64::new(0) }; NST];
pub(crate) const NST: usize = 47;
const NAMES: [&str; 20] = [
    "p_pairs", "p_sieve", "p_lp", "p_lp_dead", "p_fixed", "p_both",
    "c_pairs", "c_sieve", "c_lp", "c_lp_dead", "c_fixed", "i_updates", "i_fixed",
    "u_clauses", "u_clause_is_fix", "u_no_proof", "u_chain", "u_fixed", "u_lb", "w_rows",
];
pub(crate) const P0: usize = 0;
pub(crate) const C0: usize = 6;
pub(crate) const U0: usize = 13;
/// 条件つきの下界の溜めの数え (出どころごと 6 つ: 溜めた, u0 が有限, 取り出した長さ 1, 2, 3 以上, 手間)
pub(crate) const L0: usize = 20;
pub(crate) const L_UPD: usize = 38;
/// 連鎖 (HEAD5 の依頼その 3) と再スタート (その 4) の数え。名前は [`NAMES2`]
pub(crate) const P_CHAIN: usize = 39;
pub(crate) const C_CHAIN: usize = 40;
pub(crate) const I_CHAIN: usize = 41;
/// 段 c (伝播を含む) で新たに固定した整数列の数の和
pub(crate) const C_INTFIX: usize = 42;
/// 段 c の固定がある根で、再スタートした回数 / そのうち段 c の固定を除くと閾値に届かなかった回数
pub(crate) const C_RST: usize = 43;
pub(crate) const C_RST_PIVOT: usize = 44;
/// 段 p・c で固定した整数列のうち、その段の LP の解 (p: 前処理の最初の LP、c: 根のカットの後の LP) で端数だった数 (HEAD5 の依頼)
pub(crate) const P_FRAC: usize = 45;
pub(crate) const C_FRAC: usize = 46;
const NAMES2: [(&str, usize); 8] = [
    ("p_chain", P_CHAIN), ("c_chain", C_CHAIN), ("i_chain", I_CHAIN), ("c_int_fixed", C_INTFIX), ("c_restarts", C_RST), ("c_restarts_pivotal", C_RST_PIVOT),
    ("p_fixed_frac", P_FRAC), ("c_fixed_frac", C_FRAC),
];

#[inline]
pub(crate) fn st_add(i: usize, v: u64) {
    if v > 0 {
        ST[i].fetch_add(v, Ordering::Relaxed);
    }
}

/// 外側の求解の終わり: `REGPROBE: {...}` を標準エラーへ出して 0 に戻す (`ENOMOTO_MIP_REGPROBE` のときだけ)
pub(crate) fn report() {
    if !on() {
        return;
    }
    let v: Vec<u64> = ST.iter().map(|a| a.swap(0, Ordering::Relaxed)).collect();
    let mut parts: Vec<String> = NAMES.iter().enumerate().map(|(i, n)| format!("\"{n}\": {}", v[i])).collect();
    for (s, n) in super::condlb::SRC_NAMES.iter().enumerate() {
        let b = L0 + 6 * s;
        parts.push(format!("\"l_{n}\": [{}, {}, {}, {}, {}, {}]", v[b], v[b + 1], v[b + 2], v[b + 3], v[b + 4], v[b + 5]));
    }
    parts.push(format!("\"l_updates\": {}", v[L_UPD]));
    for (n, i) in NAMES2 {
        parts.push(format!("\"{n}\": {}", v[i]));
    }
    eprintln!("REGPROBE: {{{}}}", parts.join(", "));
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 差分で直した見積もり ([`Est`]) は、締めた境界で作り直した見積もり ([`build`]) を越えず、ほぼ同じ (誤差の見積もりの分だけ低い)
    #[test]
    fn regprobe_est_matches_rebuild() {
        let mut s = 987654321u64;
        let mut rnd = || {
            s ^= s << 13;
            s ^= s >> 7;
            s ^= s << 17;
            s
        };
        let mut checked = 0usize;
        for _ in 0..200 {
            let n = 2 + (rnd() % 6) as usize;
            // 0-1 の列と整数の列を混ぜる
            let is_bin: Vec<bool> = (0..n).map(|_| rnd() % 3 != 0).collect();
            let lo0: Vec<f64> = (0..n).map(|j| if is_bin[j] { 0.0 } else { -((rnd() % 3) as f64) }).collect();
            let up0: Vec<f64> = (0..n).map(|j| if is_bin[j] { 1.0 } else { lo0[j] + (rnd() % 4) as f64 }).collect();
            let x: Vec<f64> = (0..n).map(|j| lo0[j] + (up0[j] - lo0[j]) * ((rnd() % 5) as f64) / 4.0).collect();
            let rc: Vec<f64> = (0..n).map(|_| ((rnd() % 41) as f64 - 20.0) / 7.0).collect();
            let z = ((rnd() % 100) as f64) / 3.0;
            // 含意: 0-1 の列の組を少し
            let mut pairs = Vec::new();
            for a in 0..n {
                for b in a + 1..n {
                    if is_bin[a] && is_bin[b] && rnd() % 3 == 0 {
                        pairs.push(((2 * a + (rnd() % 2) as usize) as u32, (2 * b + (rnd() % 2) as usize) as u32));
                    }
                }
            }
            let isb = |j: usize| is_bin[j];
            let imp = implications(n, &isb, &pairs);
            let Some(c0) = build(n, &isb, &imp, &lo0, &up0, &x, &rc, z) else { continue };
            // 境界を締める: 0-1 の列を 1 本固定し、整数の列の幅を縮める
            let mut lo1 = lo0.clone();
            let mut up1 = up0.clone();
            for j in 0..n {
                if is_bin[j] {
                    if rnd() % 4 == 0 {
                        let v = (rnd() % 2) as f64;
                        lo1[j] = v;
                        up1[j] = v;
                    }
                } else if up1[j] > lo1[j] && rnd() % 2 == 0 {
                    lo1[j] += 1.0;
                }
            }
            let mut est = Est::new(&x, &rc, &lo0, &up0);
            est.update(&lo1, &up1);
            let Some(c1) = build(n, &isb, &imp, &lo1, &up1, &x, &rc, z) else { continue };
            for pr0 in &c0 {
                let Some(pr1) = c1.iter().find(|q| q.j == pr0.j) else { continue };
                for s in 0..2 {
                    let e = est.side(pr0.est[s], pr0.side[s].as_deref());
                    // 作り直しで側が消えた (文字が新しい境界と矛盾) なら、差分でも無限大
                    let r = if pr1.side[s].is_none() || pr0.side[s].as_ref().is_some_and(|v| fixes_of(v).iter().any(|&(j, v)| v < lo1[j] || v > up1[j])) {
                        f64::INFINITY
                    } else {
                        pr1.est[s]
                    };
                    if r.is_infinite() {
                        assert!(e.is_infinite() || pr1.side[s].is_none(), "{e} {r}");
                        continue;
                    }
                    if !e.is_finite() {
                        continue;
                    }
                    assert!(e <= r + 1e-9 * (1.0 + r.abs()), "差分の見積もり {e} が作り直し {r} を越えた");
                    assert!(e >= r - 1e-6 * (1.0 + r.abs()), "差分の見積もり {e} が作り直し {r} より低すぎる");
                    checked += 1;
                }
            }
        }
        assert!(checked > 100, "{checked}");
    }
}
