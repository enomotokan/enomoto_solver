//! 試作 `ENOMOTO_MIP_LCG1` の `l` (analysis/lcg_20261202): 線形の行の「論理の制約の見方」。
//!
//! 0-1 の列だけの行のうち、節・高々 1 つ (と、その両方 = ちょうど 1 つ) と同値なものを見つけ、文字の形で持つ。元の線形の行は
//! そのまま残し (LP と行の伝播に使う)、この見方は伝播・衝突の説明の側で使う (CP-SAT の前処理が linear を bool_or・at_most_one に
//! 言い換えるのに当たる。ただし言い換えるのは行と同値なときだけ)。
//!
//! - 行の各側を `Σ c_j x_j <= b` にし、負の係数の列を補の文字にして `Σ w_k l_k <= b'` (w_k > 0) にする。
//!   - どの文字 1 つも収まり (`w_k <= b'`)、どの 2 つも収まらない (`w_k + w_m > b'`) なら、高々 1 つ (`l_k` のうち真は 1 つまで) と同値。
//!   - 補にして `Σ w_k l̄_k >= W - b'` (W = Σ w) と読み、どの文字 1 つでも右辺に届く (`w_k >= W - b' > 0`) なら、節 (`l̄_k` のどれかが真) と同値。
//! - 伝播は、節は 2 watched literal、高々 1 つは文字ごとの表 (真になったらほかの文字を偽に)。締めた境界の理由は元の行の番号にするので、
//!   衝突解析は行から説明できる (理由の付かない締め付けを作らない。analysis/lcg_20261202/ref.md の 7 節の 8)。
//! - 新しい閾値はない。係数の判定は浮動小数の和なので、推論の正しさにかかわる側 (高々 1 つ: どの 2 つも収まらない、節: 全部偽では
//!   届かない) は 1e-9 (1 + |b'|) の余裕をもって成り立つときだけ言い換える。同値かどうか (1 つなら収まる・1 つで届く) の側は同じ幅だけ緩く見る
//!   (そちらが外れても、見方の推論が行より弱いだけで誤りにはならない)。

use super::domain::{ConflictSrc, Domain};
use super::problem::MipProblem;

/// 文字: (列, 真なら x = 1 の文字・偽なら x = 0 の文字)
pub type BLit = (usize, bool);

/// 言い換えた制約の出どころ: 行の番号と、`<=` の側 (真なら行の上限、偽なら下限)
#[derive(Clone, Copy, Debug)]
pub struct Src {
    pub row: usize,
    pub upper: bool,
}

/// 文字の並びの集まり (節か高々 1 つ)。文字は [`lit_id`] の番号で 1 本に続けて持つ: スレッドごとに作るので、行ごとの `Vec<BLit>`
/// (1 文字 16 バイト) では行列より大きくなる (analysis/memtree_20261224、square47)
#[derive(Default)]
pub struct LitRows {
    /// 並び `i` の文字は `lit[beg[i]..beg[i + 1]]` (最後の並びの終わりは `lit` の長さ)
    beg: Vec<usize>,
    lit: Vec<u32>,
    src: Vec<Src>,
}

impl LitRows {
    fn push(&mut self, ls: impl Iterator<Item = BLit>, src: Src) {
        self.beg.push(self.lit.len());
        self.lit.extend(ls.map(|l| lit_id(&l) as u32));
        self.src.push(src);
    }

    fn len(&self) -> usize {
        self.src.len()
    }

    #[inline]
    fn get(&self, i: usize) -> (&[u32], Src) {
        (&self.lit[self.beg[i]..self.beg.get(i + 1).copied().unwrap_or(self.lit.len())], self.src[i])
    }

    fn shrink(&mut self) {
        self.beg.shrink_to_fit();
        self.lit.shrink_to_fit();
        self.src.shrink_to_fit();
    }

    #[cfg(test)]
    fn iter(&self) -> impl Iterator<Item = (Vec<BLit>, Src)> + '_ {
        (0..self.len()).map(|i| (self.get(i).0.iter().map(|&l| lit_of(l)).collect(), self.src[i]))
    }
}

/// 論理の制約の見方 (問題 1 つぶん)
pub struct LogicView {
    /// 節 (文字のどれかが真)
    clauses: LitRows,
    /// 高々 1 つ (文字のうち真は 1 つまで)
    amos: LitRows,
    /// 集計: [見た行, 0-1 だけの行, 節の側, 高々 1 つの側, ちょうど 1 つの行, 2 文字の節 (含意), 冗長な側, どちらかの側が論理の制約になった行]
    pub stats: [usize; 8],
    /// 節の見張り: 文字の番号 (2j + 真か) -> その文字を見張る節。見張りは「偽になった」ときに見る
    watch: Vec<Vec<u32>>,
    /// 節ごとの見張る 2 つの文字の位置
    cw: Vec<[u32; 2]>,
    /// 文字の番号 -> その文字を含む高々 1 つ (番号の昇順): 文字 `l` の分は `amo_of[amo_beg[l]..amo_beg[l + 1]]`
    amo_beg: Vec<usize>,
    amo_of: Vec<u32>,
}

#[inline]
fn lit_id(&(j, v): &BLit) -> usize {
    2 * j + usize::from(v)
}

/// [`lit_id`] の逆
#[inline]
fn lit_of(l: u32) -> BLit {
    (l as usize / 2, l % 2 == 1)
}

/// 文字が今の定義域で真か・偽か (どちらでもなければ `None`)
#[inline]
fn value(dom: &Domain, &(j, v): &BLit) -> Option<bool> {
    if dom.lo[j] >= 1.0 {
        Some(v)
    } else if dom.up[j] <= 0.0 {
        Some(!v)
    } else {
        None
    }
}

impl LogicView {
    /// 問題の行から作る。`glo`・`gup` は大域的な境界 (0-1 列の判定に使う)
    pub fn build(p: &MipProblem, glo: &[f64], gup: &[f64]) -> Self {
        let bin = |j: usize| p.is_int[j] && glo[j] >= 0.0 && gup[j] <= 1.0 && glo[j] < gup[j];
        let mut v = LogicView { clauses: LitRows::default(), amos: LitRows::default(), stats: [0; 8], watch: vec![Vec::new(); 2 * p.n], cw: Vec::new(), amo_beg: vec![0; 2 * p.n + 1], amo_of: Vec::new() };
        for i in 0..p.m {
            v.stats[0] += 1;
            let row = &p.rows[i];
            // 固定された列は定数に。自由な列は全部 0-1 でなければ見ない
            let mut konst = 0.0;
            let mut terms: Vec<(usize, f64)> = Vec::with_capacity(row.len());
            let mut ok = true;
            for &(j, a) in row {
                if a == 0.0 {
                    continue;
                }
                if glo[j] == gup[j] {
                    konst += a * glo[j];
                } else if bin(j) {
                    terms.push((j, a));
                } else {
                    ok = false;
                    break;
                }
            }
            if !ok || terms.is_empty() {
                continue;
            }
            v.stats[1] += 1;
            let mut is_clause = [false; 2];
            let mut is_amo = [false; 2];
            for (s, &(b, upper)) in [(p.row_up[i] - konst, true), (konst - p.row_lo[i], false)].iter().enumerate() {
                if !b.is_finite() {
                    continue;
                }
                // `Σ c x <= b`: 上限の側は c = a、下限の側は c = -a (Σ -a x <= -(lo - konst))
                let sign = if upper { 1.0 } else { -1.0 };
                let mut bb = b;
                let mut lits: Vec<(BLit, f64)> = Vec::with_capacity(terms.len());
                for &(j, a) in &terms {
                    let c = sign * a;
                    if c > 0.0 {
                        lits.push(((j, true), c));
                    } else {
                        // c x = c - c (1 - x) = c + |c| x̄
                        bb -= c;
                        lits.push(((j, false), -c));
                    }
                }
                let w: f64 = lits.iter().map(|&(_, c)| c).sum();
                let tol = 1e-9 * (1.0 + bb.abs());
                if w <= bb + tol {
                    v.stats[6] += 1;
                    continue;
                }
                if bb < -tol {
                    // どの割り当ても満たさない (行は実行不能): 言い換えない
                    continue;
                }
                let wmax = lits.iter().map(|&(_, c)| c).fold(0.0f64, f64::max);
                let mut ws: Vec<f64> = lits.iter().map(|&(_, c)| c).collect();
                ws.sort_by(|a, b| a.total_cmp(b));
                // 高々 1 つ: 最大の w <= b' (余裕つき) かつ 最小の 2 つの和 > b' (余裕つき)
                if lits.len() >= 2 && wmax <= bb + tol && ws[0] + ws[1] > bb + tol {
                    is_amo[s] = true;
                    v.amos.push(lits.iter().map(|&(l, _)| l), Src { row: i, upper });
                }
                // 節 (補の文字): W - b' > 0 (余裕つき: 全部偽では届かない) かつ 最小の w >= W - b' (1 つで届く)
                let r = w - bb;
                if r > tol && ws[0] >= r - tol {
                    is_clause[s] = true;
                    let neg = |&((j, val), _): &(BLit, f64)| (j, !val);
                    if lits.len() == 2 {
                        v.stats[5] += 1;
                    }
                    let id = v.clauses.len() as u32;
                    let w1 = u32::from(lits.len() > 1);
                    v.watch[lit_id(&neg(&lits[0]))].push(id);
                    if w1 == 1 {
                        v.watch[lit_id(&neg(&lits[1]))].push(id);
                    }
                    v.cw.push([0, w1]);
                    v.clauses.push(lits.iter().map(neg), Src { row: i, upper });
                }
            }
            v.stats[7] += usize::from(is_clause.iter().chain(is_amo.iter()).any(|&b| b));
            v.stats[2] += is_clause.iter().filter(|&&b| b).count();
            v.stats[3] += is_amo.iter().filter(|&&b| b).count();
            // ちょうど 1 つ: 片側が高々 1 つで、反対側が同じ文字の節
            if (is_amo[0] && is_clause[1]) || (is_amo[1] && is_clause[0]) {
                v.stats[4] += 1;
            }
        }
        v.clauses.shrink();
        v.amos.shrink();
        // 文字ごとの表: 数えてから、高々 1 つの番号の順に詰める
        for &l in &v.amos.lit {
            v.amo_beg[l as usize + 1] += 1;
        }
        for k in 1..v.amo_beg.len() {
            v.amo_beg[k] += v.amo_beg[k - 1];
        }
        v.amo_of = vec![0; v.amos.lit.len()];
        let mut at = v.amo_beg.clone();
        for a in 0..v.amos.len() {
            for &l in v.amos.get(a).0 {
                v.amo_of[at[l as usize]] = a as u32;
                at[l as usize] += 1;
            }
        }
        v
    }

    /// 1 行の集計 (`ENOMOTO_MIP_LOG`)
    pub fn summary(&self) -> String {
        let s = &self.stats;
        format!(
            "rows {}, 0-1 only {}, rows with a logical side {}, clause sides {} (2-literal {}), at-most-one sides {}, exactly-one rows {}, redundant sides {}",
            s[0], s[1], s[7], s[2], s[5], s[3], s[4], s[6]
        )
    }

    /// 文字 `l` を偽に (真を禁じる) する: 理由は行 `src`。矛盾なら偽
    fn falsify(p: &MipProblem, dom: &mut Domain, &(j, val): &BLit, src: Src) -> bool {
        dom.set_row_reason(src.row);
        if val {
            dom.tighten_upper(p, j, 0.0);
        } else {
            dom.tighten_lower(p, j, 1.0);
        }
        dom.set_external(false);
        !dom.infeasible
    }

    /// 記録の位置 `start` より後の境界の変更で伝播する (固定点まで、最大 10 周。各周の後に行の伝播も)。締めた数、矛盾なら `Err`
    /// (矛盾の出どころは元の行: 定義域の `conflict` に置く)
    pub fn propagate(&mut self, p: &MipProblem, dom: &mut Domain, start: usize) -> Result<usize, ()> {
        let mut pos = start;
        let mut n = 0usize;
        for _ in 0..10 {
            let end = dom.stack_len();
            if pos >= end {
                break;
            }
            let changed: Vec<(usize, bool)> = dom.changes_since(pos).map(|(j, up, _)| (j, up)).collect();
            pos = end;
            for (j, up) in changed {
                if j >= p.n || !(dom.lo[j] >= 1.0 || dom.up[j] <= 0.0) {
                    continue;
                }
                // 上限が 0 に (x = 0): 文字 (j, 偽) が真、(j, 真) が偽。下限が 1 に: 逆
                let _ = up;
                let v1 = dom.lo[j] >= 1.0;
                let t: BLit = (j, v1);
                let f: BLit = (j, !v1);
                // 真になった文字を含む高々 1 つ: ほかの文字を偽に
                let tk = lit_id(&t);
                for &a in &self.amo_of[self.amo_beg[tk]..self.amo_beg[tk + 1]] {
                    let (ls, src) = self.amos.get(a as usize);
                    for &l in ls {
                        let l = lit_of(l);
                        if l == t {
                            continue;
                        }
                        match value(dom, &l) {
                            Some(false) => {}
                            Some(true) => {
                                dom.conflict = Some(ConflictSrc::Row(src.row, src.upper));
                                dom.infeasible = true;
                                return Err(());
                            }
                            None => {
                                n += 1;
                                if !Self::falsify(p, dom, &l, src) {
                                    return Err(());
                                }
                            }
                        }
                    }
                }
                // 偽になった文字を見張る節: 見張りを移すか、もう一方を真に (= その否定を偽に)
                let key = lit_id(&f);
                let mut i = 0usize;
                while i < self.watch[key].len() {
                    let c = self.watch[key][i] as usize;
                    let [w0, w1] = self.cw[c];
                    let (ls, src) = self.clauses.get(c);
                    let w = if ls[w0 as usize] as usize == key {
                        0
                    } else if ls[w1 as usize] as usize == key {
                        1
                    } else {
                        self.watch[key].swap_remove(i);
                        continue;
                    };
                    let (me, other) = if w == 0 { (w0 as usize, w1 as usize) } else { (w1 as usize, w0 as usize) };
                    if other != me && value(dom, &lit_of(ls[other])) == Some(true) {
                        i += 1;
                        continue;
                    }
                    if let Some(t2) = (0..ls.len()).find(|&t2| t2 != me && t2 != other && value(dom, &lit_of(ls[t2])) != Some(false)) {
                        let nk = ls[t2] as usize;
                        self.cw[c][w] = t2 as u32;
                        self.watch[nk].push(c as u32);
                        self.watch[key].swap_remove(i);
                        continue;
                    }
                    i += 1;
                    match if other == me { Some(false) } else { value(dom, &lit_of(ls[other])) } {
                        Some(true) => {}
                        Some(false) => {
                            dom.conflict = Some(ConflictSrc::Row(src.row, src.upper));
                            dom.infeasible = true;
                            return Err(());
                        }
                        None => {
                            // ls[other] を真に = その否定を偽に
                            let (oj, ov) = lit_of(ls[other]);
                            n += 1;
                            if !Self::falsify(p, dom, &(oj, !ov), src) {
                                return Err(());
                            }
                        }
                    }
                }
            }
            let (k0, wc0) = (dom.stack_len(), super::domain::work_cuts());
            if !dom.propagate(p) {
                return Err(());
            }
            if dom.creeping(p, k0, wc0, "logic") {
                break;
            }
        }
        Ok(n)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn prob(rows: Vec<Vec<(usize, f64)>>, lo: Vec<f64>, up: Vec<f64>, n: usize) -> MipProblem {
        MipProblem::from_rows(vec![0.0; n], vec![1.0; n], vec![0.0; n], 0.0, 1.0, vec![true; n], rows, lo, up)
    }

    /// 集合詰め込み (x0 + x1 + x2 <= 1) は高々 1 つ、集合被覆 (x0 + x1 + x2 >= 1) は節、等式はちょうど 1 つ。
    /// x0 - x3 <= 0 (x0 => x3) は 2 文字の節。2 x0 + x1 + x2 <= 2 はどちらでもない
    #[test]
    fn classify_rows() {
        let p = prob(
            vec![vec![(0, 1.0), (1, 1.0), (2, 1.0)], vec![(0, 1.0), (1, 1.0), (2, 1.0)], vec![(0, 1.0), (1, 1.0), (2, 1.0)], vec![(0, 1.0), (3, -1.0)], vec![(0, 2.0), (1, 1.0), (2, 1.0)]],
            vec![f64::NEG_INFINITY, 1.0, 1.0, f64::NEG_INFINITY, f64::NEG_INFINITY],
            vec![1.0, f64::INFINITY, 1.0, 0.0, 2.0],
            4,
        );
        let v = LogicView::build(&p, &p.col_lo, &p.col_up);
        // 高々 1 つ: 行 0 と行 2 の上限の側 (と、2 文字の行 3 も高々 1 つ (x0 と x̄3) として数える)
        assert_eq!(v.amos.iter().filter(|(l, _)| l.len() == 3).count(), 2);
        // 節: 行 1 と行 2 の下限の側、行 3 (x̄0 ∨ x3)
        assert_eq!(v.clauses.iter().filter(|(l, _)| l.len() == 3).count(), 2);
        assert!(v.clauses.iter().any(|(l, s)| s.row == 3 && l.len() == 2 && l.contains(&(0, false)) && l.contains(&(3, true))));
        assert_eq!(v.stats[4], 1);
        assert!(v.clauses.iter().chain(v.amos.iter()).all(|(_, s)| s.row != 4));
    }

    /// 伝播: x0 + x1 + x2 >= 1 で x0 = x1 = 0 なら x2 = 1、x2 + x3 <= 1 で x3 = 0 (理由はどちらも元の行)
    #[test]
    fn propagate_clause_and_amo() {
        let p = prob(vec![vec![(0, 1.0), (1, 1.0), (2, 1.0)], vec![(2, 1.0), (3, 1.0)]], vec![1.0, f64::NEG_INFINITY], vec![f64::INFINITY, 1.0], 4);
        let mut v = LogicView::build(&p, &p.col_lo, &p.col_up);
        let mut dom = Domain::new(&p);
        let s0 = dom.stack_len();
        dom.tighten_upper(&p, 0, 0.0);
        dom.tighten_upper(&p, 1, 0.0);
        assert!(v.propagate(&p, &mut dom, s0).is_ok());
        assert_eq!(dom.lo[2], 1.0);
        assert_eq!(dom.up[3], 0.0);
    }
}
