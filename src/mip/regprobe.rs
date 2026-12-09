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
/// `w` GAP1 の子の双対の証明の行を RCROW の行として LCG に渡す (`1` は `pic`)。
/// HEAD5 の依頼 (既定は切): `n` 連鎖をしない (直し前の形、比べ用)、`k` (a) 学んだ節からの領域、`e` (b) 領域を伝播で広げて見積もる、
/// `o` (c) 並べ順を消せる見込み × 縮みに、`d` (d) 条件つきの下界の溜め (強分枝の子を含む) の下界も使う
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
    /// z + Σ_j rc_min(始めの区間) − 誤差の見積もり ([`build`] の `z + base − err` と同じ。[`Self::region`] が使う。作れなければ −∞)
    zb0: f64,
}

impl Est {
    /// [`build`] に渡したのと同じ LP の解・被約費用・境界から始める
    pub(crate) fn new(x: &[f64], rc: &[f64], lo: &[f64], up: &[f64]) -> Self {
        Est { x: x.to_vec(), rc: rc.to_vec(), lo: lo.to_vec(), up: up.to_vec(), dcum: vec![0.0; lo.len()], dsum: 0.0, zb0: f64::NEG_INFINITY }
    }

    /// [`Self::new`] に LP の値 `z` (定数項なし) を足して、一般の領域の見積もり ([`Self::region`]) も使えるようにする
    pub(crate) fn with_z(x: &[f64], rc: &[f64], lo: &[f64], up: &[f64], z: f64) -> Self {
        let mut e = Self::new(x, rc, lo, up);
        let n = lo.len().min(x.len()).min(rc.len());
        let (mut base, mut err) = (0.0f64, 0.0f64);
        let mut ok = z.is_finite();
        for j in 0..n {
            let d = rc[j];
            if d == 0.0 {
                continue;
            }
            let m = rc_min(d, x[j], lo[j], up[j]);
            if !m.is_finite() {
                ok = false;
                break;
            }
            base += m;
            err += d.abs() * (1.0 + x[j].abs() + lo[j].abs().min(up[j].abs()));
        }
        if ok {
            e.zb0 = z + base - (err * 1e-9 + 1e-9 * (1.0 + z.abs()));
        }
        e
    }

    /// 一般の領域 (列ごとの区間の「かつ」、[`Region::boxes`]) の今の見積もり: z + Σ_j rc_min(今の区間) + Σ_{領域の列} (rc_min(領域の区間 ∩ 今の区間) − rc_min(今の区間))。
    /// 領域が今の境界と矛盾すれば無限大 (空)。[`Self::with_z`] で作っていなければ −∞ (見積もらない)
    pub(crate) fn region(&self, boxes: &[(usize, f64, f64)]) -> f64 {
        if !self.zb0.is_finite() {
            return f64::NEG_INFINITY;
        }
        let mut s = self.zb0 + self.dsum;
        for &(j, l, u) in boxes {
            let (l, u) = (l.max(self.lo[j]), u.min(self.up[j]));
            if l > u {
                return f64::INFINITY;
            }
            let (d, xs) = (self.rc[j], self.x[j]);
            let (a, b) = (rc_min(d, xs, l, u), rc_min(d, xs, self.lo[j], self.up[j]));
            if a.is_finite() && b.is_finite() {
                s += a - b;
            }
        }
        s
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

    /// 側 `side` ([`build`] のときの見積もり `est0`) の今の見積もり (テストで [`Self::region`] の元の形と比べる)。側がない・側の文字が今の境界と矛盾すれば無限大 (その側は空)
    #[cfg_attr(not(test), allow(dead_code))]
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

/// 一般の領域 (HEAD5 の依頼 (a)〜(d)): 文字の「かつ」。候補 ([`Cand`]) は空間を覆う領域の並び (0-1 の列の組は 2 つ、学んだ節は節の長さの数)。
/// 1 つを除いて全部の領域に打ち切り値より良い解がなければ、残りの領域の文字を固定する。全部なければ打ち切り値より良い解はない
#[derive(Clone, Debug)]
pub(crate) struct Region {
    /// 領域を決める文字 (固定するときに置く)
    pub lits: Vec<Lit>,
    /// `lits` の列ごとの区間 (作るときに 1 回だけ求める)
    pub bx: Vec<(usize, f64, f64)>,
    /// (b) 伝播で広げた列ごとの区間 (`lits` を含む)。空なら `lits` の区間だけ
    pub exp: Vec<(usize, f64, f64)>,
    /// (b) 伝播で空になった (またはもともと文字どうしが矛盾する)
    pub empty: bool,
    /// LP で確かめた下界 (なければ −∞。境界が締まっても下界のまま)
    pub lpb: f64,
}

impl Region {
    pub(crate) fn new(lits: Vec<Lit>) -> Self {
        let bx = lit_boxes(&lits);
        Region { lits, bx, exp: Vec::new(), empty: false, lpb: f64::NEG_INFINITY }
    }

    /// 列ごとの区間 (伝播で広げていればそれ、なければ文字の区間を列ごとに重ねたもの)
    pub(crate) fn boxes(&self) -> &[(usize, f64, f64)] {
        if !self.exp.is_empty() {
            return &self.exp;
        }
        &self.bx
    }
}

/// 文字の並びを列ごとの区間に (列の順に並べて重ねる)
pub(crate) fn lit_boxes(lits: &[Lit]) -> Vec<(usize, f64, f64)> {
    let mut t: Vec<(usize, f64, f64)> = lits.iter().map(|&(j, is_up, b)| if is_up { (j, f64::NEG_INFINITY, b) } else { (j, b, f64::INFINITY) }).collect();
    t.sort_by(|a, b| a.0.cmp(&b.0));
    let mut v: Vec<(usize, f64, f64)> = Vec::with_capacity(t.len());
    for (j, l, u) in t {
        match v.last_mut() {
            Some(x) if x.0 == j => {
                x.1 = x.1.max(l);
                x.2 = x.2.min(u);
            }
            _ => v.push((j, l, u)),
        }
    }
    v
}

/// 候補 (空間を覆う領域の並び)
#[derive(Clone, Debug)]
pub(crate) struct Cand {
    pub regions: Vec<Region>,
    /// (a) 学んだ節から作った候補
    pub learned: bool,
    /// まだ決着していない
    pub alive: bool,
}

/// 0-1 の列の組 ([`build`]) を候補に (空の側は空の領域)
pub(crate) fn cands_of_pairs(cand: &[Pair]) -> Vec<Cand> {
    cand.iter()
        .map(|pr| {
            let mk = |s: usize| match &pr.side[s] {
                Some(v) => Region::new(lits_of(v)),
                None => Region { empty: true, ..Region::new(vec![if s == 0 { (pr.j, false, 1.0) } else { (pr.j, true, 0.0) }]) },
            };
            Cand { regions: vec![mk(0), mk(1)], learned: false, alive: true }
        })
        .collect()
}

/// (a) 衝突の溜めの短い節 (成り立たない文字の組 {l_1, …, l_k}、k = 2・3、整数列の文字だけ) を候補に: 領域は ¬l_i (x ≤ v の否定は x ≥ v + 1)
pub(crate) fn cands_of_nogoods<'a>(nogoods: impl Iterator<Item = &'a [Lit]>, is_int: &[bool]) -> Vec<Cand> {
    let mut out = Vec::new();
    for c in nogoods {
        if !(2..=3).contains(&c.len()) || c.iter().any(|&(j, _, _)| j >= is_int.len() || !is_int[j]) {
            continue;
        }
        let regions = c.iter().map(|&(j, is_up, v)| Region::new(vec![if is_up { (j, false, v + 1.0) } else { (j, true, v - 1.0) }])).collect();
        out.push(Cand { regions, learned: true, alive: true });
    }
    out
}

/// (b) 領域の文字を定義域 `d` (今の境界) に置いて伝播し、締まった区間を `exp` に、矛盾なら `empty` にする。定義域は元に戻す
pub(crate) fn expand(d: &mut super::domain::Domain, p: &MipProblem, r: &mut Region) {
    if r.empty || d.infeasible {
        return;
    }
    let pos = d.stack_len();
    let mut ok = true;
    for &(j, is_up, v) in &r.lits {
        if is_up {
            if v < d.lo[j] {
                ok = false;
                break;
            }
            d.tighten_upper(p, j, v);
        } else {
            if v > d.up[j] {
                ok = false;
                break;
            }
            d.tighten_lower(p, j, v);
        }
        if d.infeasible {
            ok = false;
            break;
        }
    }
    ok = ok && d.propagate(p);
    if !ok {
        r.empty = true;
    } else {
        let mut cols: Vec<usize> = d.changes_since(pos).map(|(j, _, _)| j).collect();
        cols.sort_unstable();
        cols.dedup();
        r.exp = cols.into_iter().map(|j| (j, d.lo[j], d.up[j])).collect();
    }
    d.backtrack_to(p, pos);
}

/// 候補の判定の結果 (領域ごとの下界と、消えた理由)
pub(crate) struct Verdict {
    /// 消えた領域
    pub dead: Vec<bool>,
    /// 伝播で空 (b)・文字だけの見積もりで消えた・広げた見積もりで初めて消えた (b)・ほかの下界で初めて消えた (d)・LP の下界で消えた
    pub by_empty: usize,
    pub by_plain: usize,
    pub by_exp: usize,
    pub by_other: usize,
    pub by_lp: usize,
    /// 領域ごとの今の下界 (並べ順に使う)
    pub bound: Vec<f64>,
}

/// 候補を今の見積もりで判定する。`strict` なら下界が `lim` を越える領域だけ、でなければ `lim` 以上を消す。`other` は (d) ほかの溜めの下界
pub(crate) fn judge(est: &Est, c: &Cand, lim: f64, strict: bool, other: &dyn Fn(&Region) -> f64) -> Verdict {
    let over = |v: f64| if strict { v > lim } else { v >= lim };
    let k = c.regions.len();
    let mut v = Verdict { dead: vec![false; k], by_empty: 0, by_plain: 0, by_exp: 0, by_other: 0, by_lp: 0, bound: vec![f64::NEG_INFINITY; k] };
    for (i, r) in c.regions.iter().enumerate() {
        if r.empty {
            v.dead[i] = true;
            v.by_empty += 1;
            v.bound[i] = f64::INFINITY;
            continue;
        }
        let plain = est.region(&r.bx);
        let ex = if r.exp.is_empty() { plain } else { est.region(&r.exp).max(plain) };
        let ot = other(r);
        let b = ex.max(ot).max(r.lpb);
        v.bound[i] = b;
        if over(plain) {
            v.dead[i] = true;
            v.by_plain += 1;
        } else if over(ex) {
            v.dead[i] = true;
            v.by_exp += 1;
        } else if over(ot) {
            v.dead[i] = true;
            v.by_other += 1;
        } else if over(r.lpb) {
            v.dead[i] = true;
            v.by_lp += 1;
        }
    }
    v
}

/// (c) 並べ順の値: 消せる見込み × 消せたときの縮み。領域を下界の大きい順に並べ、最後の 1 つを除いて全部消えたら最後の領域を固定する。
/// 見込みは消す側の領域ごとの (下界 − z) / (打ち切り値 − z) (0〜1 に切る。根の LP からの距離のうち見積もりが埋めた割合) の積、
/// 縮みは残る領域の文字 (広げていれば広げた区間) で固定される整数列のうち LP の解 `x` で端数の列の数 (分枝の対象が減る数)。
/// 端数の列がなければ、固定される整数列の数を、その問題の整数列の数で割った値 (端数の列 1 本より小さい) を使う (重みの決め打ちはしない)
pub(crate) fn score(c: &Cand, bound: &[f64], z: f64, lim: f64, x: &[f64], is_int: &[bool]) -> f64 {
    let k = c.regions.len();
    if k < 2 || !(lim > z) {
        return 0.0;
    }
    let mut ord: Vec<usize> = (0..k).collect();
    ord.sort_by(|&a, &b| bound[b].total_cmp(&bound[a]));
    let mut q = 1.0f64;
    for &i in &ord[..k - 1] {
        q *= ((bound[i] - z) / (lim - z)).clamp(0.0, 1.0);
    }
    let rest = &c.regions[ord[k - 1]];
    let (mut frac, mut ints) = (0usize, 0usize);
    for &(j, l, u) in rest.boxes() {
        if j < is_int.len() && is_int[j] && l == u {
            ints += 1;
            if j < x.len() && (x[j] - x[j].round()).abs() > 1e-6 && (x[j] - l).abs() > 1e-6 {
                frac += 1;
            }
        }
    }
    let shrink = if frac > 0 { frac as f64 } else { ints as f64 / (is_int.len().max(1) as f64 + 1.0) };
    q * shrink
}

/// 段 (p・c・i) ごとの操作 ([`drive`] が使う)
pub(crate) trait Stage {
    /// 文字を固定する (連鎖なら伝播も)。矛盾なら偽
    fn fix(&mut self, lits: &[Lit]) -> bool;
    /// 今の境界 (見積もりの更新に使う)
    fn bounds(&self) -> (Vec<f64>, Vec<f64>);
    /// LP で領域 (列ごとの区間) を確かめる: (消えたか, 下界)。答えが出なければ (偽, −∞)
    fn lp(&mut self, boxes: &[(usize, f64, f64)]) -> (bool, f64);
    /// LP をもう 1 組試してよいか (LP で消せた候補の数 `lp_dead` で手間の上限を決める)
    fn lp_ok(&mut self, lp_dead: usize) -> bool;
    /// (b) 伝播で広げてよいか (手間の上限)
    fn expand_ok(&mut self, dead: usize) -> bool;
    /// (b) 伝播で広げる (定義域は元に戻す)
    fn expand(&mut self, r: &mut Region);
    /// (d) ほかの溜めの下界 (なければ −∞)
    fn other(&self, r: &Region) -> f64;
}

/// [`drive`] の設定
pub(crate) struct DriveOpt {
    /// 下界が打ち切り値を越える領域だけ消す (p)。偽なら以上を消す (c・i)
    pub strict: bool,
    /// 連鎖 (固定ごとに見積もりを直す。伝播は [`Stage::fix`] の側)
    pub chain: bool,
    /// (b) 伝播で広げる
    pub expand: bool,
    /// (c) 並べ順を消せる見込み × 縮みに
    pub order: bool,
    /// LP を使う
    pub use_lp: bool,
}

/// [`drive`] の結果と数え
#[derive(Default, Debug)]
pub(crate) struct DriveOut {
    pub sieve: usize,
    pub lp_tries: usize,
    pub lp_dead: usize,
    /// 全部の領域が消えた候補があった (打ち切り値より良い解はない)
    pub all_dead: bool,
    /// 固定の後の伝播で矛盾した
    pub contra: bool,
    /// 固定した (伝播を数えない) 候補の数
    pub chain: usize,
    /// 固定した文字の整数列のうち、LP の解で端数だった列
    pub frac: usize,
    /// (a)〜(d) の数え ([`XNAMES`] の順)
    pub x: [u64; NX],
}

/// (a)〜(d) の数えの名前 (段ごと)
pub(crate) const NX: usize = 10;
const XNAMES: [&str; NX] = [
    "a_cands", "a_sieve", "a_lp", "a_fixed", "a_frac", "b_empty", "b_exp", "d_other", "b_decided", "d_decided",
];

/// 候補を回す: ふるい (連鎖つき、周回は 3 回まで) → LP (並べ順は (c) なら [`score`]、でなければ下界の大きい側が打ち切り値に近い順)。
/// 1 つを除いて領域が消えた候補は残りの領域の文字を固定し、全部消えた候補があれば止める (`all_dead`)
#[allow(clippy::too_many_arguments)]
pub(crate) fn drive<S: Stage>(st: &mut S, cands: &mut [Cand], est: &mut Est, lim: f64, z: f64, x: &[f64], is_int: &[bool], opt: &DriveOpt) -> DriveOut {
    let mut out = DriveOut::default();
    out.x[0] = cands.iter().filter(|c| c.learned).count() as u64;
    // (b): 見積もりの大きい候補から、手間の上限まで広げる
    if opt.expand {
        let mut ord: Vec<(usize, f64)> = cands
            .iter()
            .enumerate()
            .map(|(k, c)| (k, c.regions.iter().map(|r| est.region(&r.bx)).fold(f64::NEG_INFINITY, f64::max)))
            .collect();
        ord.sort_by(|a, b| b.1.total_cmp(&a.1).then(a.0.cmp(&b.0)));
        let mut n_empty = 0usize;
        for (k, _) in ord {
            if !st.expand_ok(n_empty) {
                break;
            }
            for r in cands[k].regions.iter_mut() {
                st.expand(r);
                n_empty += usize::from(r.empty);
            }
        }
    }
    // 候補 1 つを今の判定で決める。決まれば真 (固定・全部消えた・矛盾)
    let dbg = env_str!("ENOMOTO_MIP_REGPROBE_DEBUG").is_some();
    let decide = |st: &mut S, c: &mut Cand, v: &Verdict, est: &mut Est, out: &mut DriveOut, by_lp: bool| -> bool {
        let alive: Vec<usize> = (0..c.regions.len()).filter(|&i| !v.dead[i]).collect();
        if alive.len() > 1 {
            return false;
        }
        if dbg {
            eprintln!("REGPROBE_DEBUG decide lim {lim} by_lp {by_lp} alive {alive:?} bound {:?} lpb {:?} empty {:?} lits {:?}", v.bound, c.regions.iter().map(|r| r.lpb).collect::<Vec<_>>(), c.regions.iter().map(|r| r.empty).collect::<Vec<_>>(), c.regions.iter().map(|r| r.lits.clone()).collect::<Vec<_>>());
        }
        c.alive = false;
        out.x[5] += v.by_empty as u64;
        out.x[6] += v.by_exp as u64;
        out.x[7] += v.by_other as u64;
        out.x[8] += u64::from(v.by_empty + v.by_exp > 0);
        out.x[9] += u64::from(v.by_other > 0);
        if by_lp {
            out.lp_dead += 1;
        } else {
            out.sieve += 1;
        }
        if c.learned {
            out.x[if by_lp { 2 } else { 1 }] += 1;
        }
        if alive.is_empty() {
            out.all_dead = true;
            return true;
        }
        let lits = c.regions[alive[0]].lits.clone();
        let mut cols: Vec<usize> = lits.iter().map(|l| l.0).collect();
        cols.sort_unstable();
        cols.dedup();
        let fr = cols.iter().filter(|&&j| j < is_int.len() && is_int[j] && j < x.len() && (x[j] - x[j].round()).abs() > 1e-6).count();
        out.frac += fr;
        if c.learned {
            out.x[3] += cols.len() as u64;
            out.x[4] += fr as u64;
        }
        out.chain += 1;
        if !st.fix(&lits) {
            out.contra = true;
            return true;
        }
        if opt.chain {
            let (lo, up) = st.bounds();
            est.update(&lo, &up);
        }
        true
    };
    // ふるい
    for _ in 0..3 {
        let before = out.chain + out.sieve;
        for k in 0..cands.len() {
            if !cands[k].alive {
                continue;
            }
            let v = judge(est, &cands[k], lim, opt.strict, &|r| st.other(r));
            let _ = decide(st, &mut cands[k], &v, est, &mut out, false);
            if out.all_dead || out.contra {
                return out;
            }
        }
        if out.chain + out.sieve == before || !opt.chain {
            break;
        }
    }
    if !opt.use_lp {
        return out;
    }
    // LP: 並べる
    let mut ord: Vec<(usize, f64, f64)> = Vec::new();
    for (k, c) in cands.iter().enumerate() {
        if !c.alive {
            continue;
        }
        let v = judge(est, c, lim, opt.strict, &|r| st.other(r));
        let mx = v.bound.iter().copied().fold(f64::NEG_INFINITY, f64::max);
        let sc = if opt.order { score(c, &v.bound, z, lim, x, is_int) } else { 0.0 };
        ord.push((k, sc, mx));
    }
    ord.sort_by(|a, b| b.1.total_cmp(&a.1).then(b.2.total_cmp(&a.2)).then(a.0.cmp(&b.0)));
    for (k, _, _) in ord {
        if !cands[k].alive {
            continue;
        }
        let mut v = judge(est, &cands[k], lim, opt.strict, &|r| st.other(r));
        if decide(st, &mut cands[k], &v, est, &mut out, false) {
            if out.all_dead || out.contra {
                return out;
            }
            continue;
        }
        if !st.lp_ok(out.lp_dead) {
            break;
        }
        for i in 0..cands[k].regions.len() {
            if v.dead[i] {
                continue;
            }
            let bx = cands[k].regions[i].boxes().to_vec();
            let (dead, b) = st.lp(&bx);
            out.lp_tries += 1;
            let r = &mut cands[k].regions[i];
            r.lpb = r.lpb.max(b);
            if dead {
                v.dead[i] = true;
                v.by_lp += 1;
            }
        }
        if decide(st, &mut cands[k], &v, est, &mut out, true) && (out.all_dead || out.contra) {
            return out;
        }
    }
    out
}

/// 段ごとの (a)〜(d) の数えを足す (`stage` は 0 = p、1 = c、2 = i)
pub(crate) fn st_add_x(stage: usize, x: &[u64; NX]) {
    for (i, &v) in x.iter().enumerate() {
        st_add(X0 + NX * stage + i, v);
    }
}

/// 領域の組 (列 `j` の R1 = x_j = 1 側、R2 = x_j = 0 側。文字の番号は 2j: x_j = 1、2j + 1: x_j = 0) と、被約費用の行の下界の見積もり
/// (定数項なし)。空の領域 (含意どうしが矛盾) は `None`
pub(crate) struct Pair {
    pub j: usize,
    pub side: [Option<Vec<u32>>; 2],
    #[cfg_attr(not(test), allow(dead_code))]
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
#[cfg_attr(not(test), allow(dead_code))]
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
    // 候補を回す ([`drive`])。連鎖 (`n` でなければ): 固定ごとに前処理の定義域で伝播し、締めた境界を `prob`・`lp` に書き、見積もりを直す。
    // 伝播で矛盾したら、安全側で何もしない (始めの境界に戻す)。(a) は前処理に学んだ節の溜めがないので使わない。(d) も溜めがないので使わない
    let (lo0, up0) = (prob.col_lo.clone(), prob.col_up.clone());
    let mut cands = cands_of_pairs(&cand);
    let mut est = Est::with_z(x, rc, &prob.col_lo, &prob.col_up, z);
    let chain = !has('n');
    let opt = DriveOpt { strict: true, chain, expand: has('e'), order: has('o'), use_lp: true };
    let mut dom = super::domain::Domain::new(prob);
    if opt.expand {
        dom.add_implications(n, &edges);
    }
    let ok0 = dom.propagate(prob);
    let mut st = PStage {
        prob,
        lp,
        dom,
        chain,
        lim,
        deadline,
        unit: first_ticks.max(1.0),
        first_secs: first_secs.max(0.01),
        cap: lp_cap(),
        t_lp: None,
        t_exp: None,
        gain: 0,
    };
    let out = if ok0 {
        if chain {
            st.sync();
        }
        let is_int = st.prob.is_int.clone();
        drive(&mut st, &mut cands, &mut est, lim, z, x, &is_int, &opt)
    } else {
        DriveOut { contra: true, ..Default::default() }
    };
    let spent = st.t_lp.map_or(0.0, |(_, tk0)| crate::ticks::total() - tk0);
    let prob = st.prob;
    let lp = st.lp;
    let (contra, both_dead) = (out.contra, out.all_dead);
    // 書く: 矛盾なら始めの境界に戻す (安全側)。全部の領域が消えた候補があれば、暫定解が始めの問題で実行可能なら列をその値に固定する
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
    st_add(P_CHAIN, out.chain as u64);
    st_add_x(0, &out.x);
    for (i, v) in [n_pairs, out.sieve, out.lp_tries, out.lp_dead, k, usize::from(both_dead)].into_iter().enumerate() {
        st_add(P0 + i, v as u64);
    }
    if verbose {
        eprintln!(
            "MIP: REGPROBE p: {n_pairs} region pairs ({} pairs of literals), sieve decided {}, LP {} tries decided {} ({spent:.3e} ticks, unit {first_ticks:.3e}), all regions gone {both_dead}, contradiction {contra}; tightened {k} columns after {} fixings ({:.3}s, of which building the pairs {t_build:.3}s); x {:?}",
            edges.len(),
            out.sieve,
            out.lp_tries,
            out.lp_dead,
            out.chain,
            t0.elapsed().as_secs_f64(),
            out.x
        );
    }
    k
}

/// 段 p ([`Stage`]): 前処理の問題・最初の LP で候補を回す
struct PStage<'a> {
    prob: &'a mut MipProblem,
    lp: &'a mut TwoStageLp,
    dom: super::domain::Domain,
    chain: bool,
    lim: f64,
    deadline: Option<std::time::Instant>,
    unit: f64,
    first_secs: f64,
    cap: f64,
    /// 手間の数えの始め (LP と (b) 伝播で広げるのとで別々。最初に試すときに置く。ふるいの手間は数えない)
    t_lp: Option<(std::time::Instant, f64)>,
    t_exp: Option<(std::time::Instant, f64)>,
    /// (b) で空になった領域の数 (手間の上限にも足す)
    gain: usize,
}

impl PStage<'_> {
    /// 定義域の境界を `prob`・`lp` に写す
    fn sync(&mut self) {
        for j in 0..self.prob.n {
            if self.dom.lo[j] > self.prob.col_lo[j] || self.dom.up[j] < self.prob.col_up[j] {
                self.prob.col_lo[j] = self.prob.col_lo[j].max(self.dom.lo[j]);
                self.prob.col_up[j] = self.prob.col_up[j].min(self.dom.up[j]);
                self.lp.set_col_bounds(j, self.prob.col_lo[j], self.prob.col_up[j]);
            }
        }
    }

    /// 手間の上限 (LP と (b) で別々): 始めからの手間と秒が min(成果 + 1, 倍率) × 最初の LP の手間・秒 以下で、締め切りの前
    fn budget(&mut self, gain: usize, exp: bool) -> bool {
        let slot = if exp { &mut self.t_exp } else { &mut self.t_lp };
        let (t0, tk0) = *slot.get_or_insert_with(|| (std::time::Instant::now(), crate::ticks::total()));
        let k = (gain as f64 + 1.0).min(self.cap);
        crate::ticks::total() - tk0 <= k * self.unit && t0.elapsed().as_secs_f64() <= k * self.first_secs && !self.deadline.is_some_and(|d| std::time::Instant::now() > d)
    }
}

impl Stage for PStage<'_> {
    fn fix(&mut self, lits: &[Lit]) -> bool {
        for &(j, is_up, v) in lits {
            if is_up {
                if v < self.dom.lo[j] {
                    return false;
                }
                self.dom.tighten_upper(self.prob, j, v);
            } else {
                if v > self.dom.up[j] {
                    return false;
                }
                self.dom.tighten_lower(self.prob, j, v);
            }
            if self.dom.infeasible {
                return false;
            }
        }
        if self.chain && !self.dom.propagate(self.prob) {
            return false;
        }
        if !self.chain {
            // 連鎖なし (`n`、直し前の形): 文字の境界だけ書く (伝播しない)
            for &(j, _, _) in lits {
                let (l, u) = (self.dom.lo[j].max(self.prob.col_lo[j]), self.dom.up[j].min(self.prob.col_up[j]));
                self.prob.col_lo[j] = l;
                self.prob.col_up[j] = u;
                self.lp.set_col_bounds(j, l, u);
            }
            return true;
        }
        self.sync();
        true
    }
    fn bounds(&self) -> (Vec<f64>, Vec<f64>) {
        (self.prob.col_lo.clone(), self.prob.col_up.clone())
    }
    fn lp(&mut self, boxes: &[(usize, f64, f64)]) -> (bool, f64) {
        let mut lits: Vec<Lit> = Vec::with_capacity(2 * boxes.len());
        for &(j, l, u) in boxes {
            if l > self.prob.col_lo[j] {
                lits.push((j, false, l));
            }
            if u < self.prob.col_up[j] {
                lits.push((j, true, u));
            }
        }
        let (r, _) = lp_try(self.lp, self.prob, &lits, self.lim, self.deadline);
        match r {
            LpTry::Infeasible(_) | LpTry::Cutoff(_) => (true, f64::INFINITY),
            LpTry::Bound(z) => (false, z),
            LpTry::Unknown => (false, f64::NEG_INFINITY),
        }
    }
    fn lp_ok(&mut self, lp_dead: usize) -> bool {
        self.budget(lp_dead + self.gain, false)
    }
    fn expand_ok(&mut self, dead: usize) -> bool {
        self.gain = dead;
        self.budget(dead, true)
    }
    fn expand(&mut self, r: &mut Region) {
        expand(&mut self.dom, self.prob, r);
    }
    fn other(&self, _r: &Region) -> f64 {
        f64::NEG_INFINITY
    }
}

/// 診断の数え (全スレッドの和。外側の求解の終わりに [`report`] が 1 行出して 0 に戻す)。番号は [`NAMES`]
pub(crate) static ST: [AtomicU64; NST] = [const { AtomicU64::new(0) }; NST];
pub(crate) const NST: usize = 77;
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
/// (a)〜(d) の数え: 段 p・c・i ごとに [`NX`] 個 ([`XNAMES`])
pub(crate) const X0: usize = 47;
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
    for (si, sn) in ["p", "c", "i"].iter().enumerate() {
        let b = X0 + NX * si;
        parts.push(format!("\"x_{sn}\": {{{}}}", XNAMES.iter().enumerate().map(|(i, n)| format!("\"{n}\": {}", v[b + i])).collect::<Vec<_>>().join(", ")));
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
