//! 試作 `ENOMOTO_MIP_BRROW` (既定は切、analysis/brrow_20270101、利用者の案): 左辺が小数の行で分ける分枝。
//!
//! 整数列だけ・係数を誤差なしで整数に直せる行 `i` の左辺を、係数の最大公約数の刻み `g` で割った `t = a x / g` は、整数解ではいつも整数。
//! 今の LP 解で `t` が小数なら `t <= ⌊t⌋` と `t >= ⌈t⌉` で分けられる。分枝の変数として論理変数の番号 `n + i` を使い、列の候補と同じ点数・
//! 同じ強分枝の枠で競わせる。行は足さず、行の上下限を節の中だけ変える (LP: [`crate::simplex::mip_lp::TwoStageLp::set_row_units`]、
//! 定義域: [`super::domain::Domain::set_row_units`])。`e` は LP にない式 (行の 0-1 列の個数の和の全部と一部・一般整数列の和・クリークの全体と半分・GMI の元の離接。1 種だけなら
//! `S`・`Q`・`D`) も候補にし、行を 1 本足して分ける (1 スレッドだけ)。`F` は式があれば必ず式で分ける (fuzz 用)。
//! `m` は両側の観測がない式を予測だけでは選ばない、`w` は D を全部の小数の列から作って深さの順に取る、`g` は予測と実測を書き出す (診断)、
//! `r` は `b` を行だけに (列は既定の予測のまま)、`M` は `m` を行にも広げたもの、`N` は候補を作り LP にも足すが選ばない (切り分け用)、
//! `v` は見込める木の減り分が手間に見合う節・候補だけで行・式を作って測る、
//! `k` (`v` と組、1 スレッドだけ) は、式を使わない既定のままの走で、強分枝をした節の LP の写しの上でだけ式・行を測り、見込める木の減り分が手間に見合うと決まったときに初めて本体を式入りに切り替える (切り替えなければ道筋は既定と同じ)、
//! `K` は強分枝をした全部の節で写しの測りをするだけで決して切り替えない (道筋が既定と一致することの確かめ用)、
//! `s` はどの節でも列・行と式の上位を同じ本数だけ必ず強分枝する (切り分け用)。`b` は観測のない候補の初めの予測を罰金 (双対単体法 1 歩分の伸び) にする
//!
//! 値の文字: `1` (ほかの文字だけでもよい) で使う。`f` は候補があれば必ず行で分ける (fuzz 用)。`p` は節だけの行の上下限が LP にある間も、
//! 大域の行の上下限だけから作る証明を許す (証明の右辺は [`super::lp_api::MipLp::row_bounds`] = 大域の値から計算するので正しい)
use super::lp::VarStatus;
use super::lp_api::MipLp;
use super::domain::{BranchExpr, FEASTOL};
use crate::fixhash::{HashMap, HashSet};
use super::problem::MipProblem;
use super::solver::Solver;
use std::sync::atomic::{AtomicU64, Ordering::Relaxed};
use std::sync::Arc;

/// 使うか
pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_BRROW").is_some_and(|v| !matches!(v, "" | "0" | "off"))
}

pub(crate) fn has(c: char) -> bool {
    env_str!("ENOMOTO_MIP_BRROW").is_some_and(|v| v.contains(c))
}

/// 数え: [候補に行があった分枝の選び, 行で分けた節, 強分枝で片側が閉じて締めた行, 強分枝で測った行, 候補の行の延べ, 罰金を出した候補, その μ 秒, 種類ごとの (分けた節・強分枝した数) が 7〜9・10〜12, 作った式の延べ, 表に入れた式, LP に足した式の行, 分枝の後の伝播で締まった数 (列・行・式の順に 回数, 合計), `v` で候補を作らなかった・作った節、測らなかった・測った行と式, `k` の写しで測った節・その μ 秒・切り替えた節の番号 (まだなら 0)]
static STATS: [AtomicU64; 29] = [const { AtomicU64::new(0) }; 29];

pub(crate) fn count(k: usize, v: u64) {
    if v != 0 {
        STATS[k].fetch_add(v, Relaxed);
    }
}

pub(crate) fn report(nodes: u64) {
    let g = |k: usize| STATS[k].load(Relaxed);
    eprintln!("BRROW: nodes {nodes} selections_with_rows {} branched_on_rows {} row_sides_closed {} rows_strong_branched {} row_candidates {} penalties {} penalty_secs {:.2} expr_branched sum {} clique {} disj {} expr_sb sum {} clique {} disj {} exprs made {} kept {} rows_added {} infer col {} {} row {} {} expr {} {} gen_skip {} gen_go {} test_skip {} test_go {} shadow_nodes {} shadow_secs {:.3} switched_at {}", g(0), g(1), g(2), g(3), g(4), g(5), g(6) as f64 * 1e-6, g(7), g(8), g(9), g(10), g(11), g(12), g(13), g(14), g(15), g(16), g(17), g(18), g(19), g(20), g(21), g(22), g(23), g(24), g(25), g(26), g(27) as f64 * 1e-6, g(28));
}

/// 分けられる行の表
pub(crate) struct Units {
    /// 行ごとの左辺の刻み (分けない行は 0)
    pub g: Arc<Vec<f64>>,
    /// 分けられる行と、左辺を整数とみなす許容 (列の許容 `FEASTOL` × 係数の絶対値の和 ÷ 刻み)
    rows: Vec<(usize, f64)>,
}

/// 係数を誤差なしで整数に直した (2 の冪を掛けて整数になる) ときの最大公約数を、元の尺度に戻した値。直せなければ `None`
fn unit(row: &[(usize, f64)]) -> Option<f64> {
    // 倍精度の数は必ず 2 の冪倍で整数になる。整数の大きさが 2^53 を越えるものだけ外す (左辺の和が正確に表せない)
    let mut e = 0i32;
    for &(_, a) in row {
        if !a.is_finite() || a == 0.0 {
            return None;
        }
        while (a * 2f64.powi(e)).fract() != 0.0 {
            e += 1;
            if e > 52 {
                return None;
            }
        }
    }
    let s = 2f64.powi(e);
    let (mut g, mut sum) = (0u64, 0.0f64);
    for &(_, a) in row {
        let v = (a * s).abs();
        sum += v;
        if sum > 2f64.powi(53) {
            return None;
        }
        let (mut x, mut y) = (v as u64, g);
        while y != 0 {
            (x, y) = (y, x % y);
        }
        g = x;
    }
    (g > 0).then(|| g as f64 / s)
}

impl Units {
    fn new(p: &MipProblem) -> Option<Units> {
        let mut g = vec![0.0; p.m];
        let mut rows = Vec::new();
        for i in 0..p.m {
            let r = &p.rows[i];
            // 1 列の行は列の分枝と同じ、左辺の値が決まっている行は小数にならない、両側とも無限の行は LP にない
            if r.len() < 2 || p.row_lo[i] == p.row_up[i] || !(p.row_lo[i].is_finite() || p.row_up[i].is_finite()) || !r.iter().all(|&(j, _)| p.is_int[j]) {
                continue;
            }
            let Some(u) = unit(r) else { continue };
            let tol = FEASTOL * r.iter().map(|&(_, a)| a.abs() / u).sum::<f64>();
            if tol < 0.5 {
                g[i] = u;
                rows.push((i, tol));
            }
        }
        // 候補の行がなくても、`e` の式は列だけから作れる
        (!rows.is_empty() || ['e', 'S', 'Q', 'D'].into_iter().any(has)).then(|| Units { g: Arc::new(g), rows })
    }
}

impl<L: MipLp> Solver<'_, L> {
    /// 求解の始めに 1 回: 行の刻みの表を作り、LP・定義域・擬似費用に行の置き場を用意する。サブ MIP と、目的を 0 にして
    /// 解だけを探す横の求解 (`ENOMOTO_MIP_ZEROSIDE` の子。下界の伸びがないので点数が付かない) では使わない
    pub(super) fn brrow_init(&mut self) {
        if !on() || self.params.submip || super::zeroside::child_on() {
            return;
        }
        let Some(u) = Units::new(self.p) else { return };
        if has('k') || has('K') {
            self.brx.pend = (self.params.threads <= 1).then(|| Arc::new(u));
            return;
        }
        self.brrow_start(Arc::new(u));
    }

    /// 本体で行・式の分枝を使い始める (`k` では木の途中から)
    fn brrow_start(&mut self, u: Arc<Units>) {
        self.dom.set_row_units(u.g.clone());
        self.lp.set_row_units(u.g.clone());
        self.pc.set_rows(self.p.m);
        if self.params.verbose && self.snap.is_none() {
            eprintln!("MIP: BRROW: {} of {} rows can be branched on", u.rows.len(), self.p.m);
        }
        self.brx.on = self.params.threads <= 1 && ['e', 'S', 'Q', 'D'].into_iter().any(has);
        self.brrow = Some(u);
    }

    /// 今の LP 解で左辺が小数の行の (列 `n + i`, 左辺 ÷ 刻み)。両側の子が行の今の上下限の中に値を持つものだけ
    /// (片側が空なら、分枝でなく行の締めにあたる)
    pub(super) fn brrow_cands(&mut self) -> Vec<(usize, f64)> {
        let Some(u) = self.brrow.clone() else { return Vec::new() };
        let p = self.p;
        // LP を作り直した後でも刻みを必ず持たせる (共有の表を指すだけ)
        self.lp.set_row_units(u.g.clone());
        let act = self.lp.row_activities();
        crate::ticks::add(crate::ticks::HEUR, u.rows.len() as u64);
        let mut out = Vec::new();
        for &(i, tol) in &u.rows {
            let g = u.g[i];
            let t = act[i] / g;
            if (t - t.round()).abs() <= tol {
                continue;
            }
            let (dn, up) = (t.floor(), t.ceil());
            let (l, h) = self.dom.bounds_of(p.n + i);
            // LP の行が外されている (両側とも無限) か、境界が問題の行と違うなら使わない
            if dn < l || up > h || dn * g < p.row_lo[i] || up * g > p.row_up[i] || self.lp.row_bounds(i) != (p.row_lo[i], p.row_up[i]) {
                continue;
            }
            out.push((p.n + i, t));
        }
        count(0, !out.is_empty() as u64);
        count(4, out.len() as u64);
        out
    }

    /// 候補のうち片側でも観測がないものについて、双対単体法 1 歩分の伸びを単位あたりで [下, 上] に出す (罰金。Driebeek 1966・Tomlin 1971、
    /// 並べ方としての当たりは analysis/treecnt_20270101 の 1.3 節)。基底にある `x_k` の単体表の行 `x_k + Σ ᾱ_j x_j = β` で、動ける非基底の
    /// 変数の比 |d_j| / |ᾱ_j| の最小が 1 単位動かす費用。BTRAN は候補ごとに 1 回で、一度出した値は観測が入るまで使い回す。動かせる変数がない側 (子は実行不能) は打ち切り値までの隙間
    pub(super) fn brrow_penalties(&mut self, cands: &[(usize, f64, f64)], node_obj: f64) -> HashMap<usize, [f64; 2]> {
        let mut out = HashMap::default();
        let (n, m) = (self.p.n, self.lp.num_rows());
        let mut want: HashMap<usize, f64> = HashMap::default();
        for c in cands {
            if self.pc.side_observations(c.0, false) == 0 || self.pc.side_observations(c.0, true) == 0 {
                want.insert(c.0, self.bfr(c.0, c.1));
            }
        }
        if want.is_empty() {
            return out;
        }
        let t0 = std::time::Instant::now();
        let mut fresh = 0u64;
        let gap = self.prune_limit() - node_obj;
        let gap = if gap.is_finite() && gap > 0.0 { gap } else { 1e20 };
        let pos: Vec<(usize, usize)> = (0..m).map(|s| (s, self.lp.basic_var(s))).filter(|e| want.contains_key(&e.1)).collect();
        let mut t = self.tab_ctx();
        for (s, k) in pos {
            let f = want[&k];
            let unit = |t: f64, dist: f64| t.min(gap / dist.max(1e-6));
            let u = match self.brx.col_pen.get(&k) {
                Some(&u) => u,
                None => {
                    let w = self.lp.basis_inverse_row_sparse(s);
                    let th = self.tab_row(&mut t, &w, &[], k);
                    let g = if k < n { 1.0 } else { self.brrow.as_ref().map_or(1.0, |u| u.g[k - n]) };
                    fresh += 1;
                    let u = [th[0] * g, th[1] * g];
                    self.brx.col_pen.insert(k, u);
                    u
                }
            };
            out.insert(k, [unit(u[0], f), unit(u[1], 1.0 - f)]);
        }
        count(5, fresh);
        count(6, t0.elapsed().as_micros() as u64);
        out
    }

    /// 観測のない候補 (`b` は列も行も、`r` は行だけ) の点数を罰金で付け直し、使った罰金を返す
    pub(super) fn brrow_predict(&mut self, cands: &mut [(usize, f64, f64)], node_obj: f64) -> HashMap<usize, [f64; 2]> {
        let (n, b) = (self.p.n, has('b'));
        let want: Vec<(usize, f64, f64)> = cands.iter().filter(|c| b || c.0 >= n).copied().collect();
        let pen = self.brrow_penalties(&want, node_obj);
        for c in cands.iter_mut() {
            if let Some(&u) = pen.get(&c.0) {
                c.2 = self.brrow_score(c.0, self.bfr(c.0, c.1), u);
            }
        }
        pen
    }

    /// 測る前の両側の伸びの予測 [下, 上] (罰金があればそれ、なければ擬似費用)
    pub(super) fn brv_pred(&self, j: usize, v: f64, pens: &HashMap<usize, [f64; 2]>) -> [f64; 2] {
        let (cd, cu) = pens.get(&j).map_or_else(|| (self.pc.cost_down(j), self.pc.cost_up(j)), |&u| self.brrow_unit(j, u));
        let f = self.bfr(j, v);
        [cd * f, cu * (1.0 - f)]
    }

    /// 分枝の選びの始め: 比べる相手を、予測で一番の列にする
    pub(super) fn brv_begin(&mut self, top: Option<(usize, f64)>, pens: &HashMap<usize, [f64; 2]>) {
        let y = top.map_or(0.0, |(j, v)| y_of(self.brv_pred(j, v, pens)));
        let w = &mut self.brx.v;
        (w.best, w.col, w.cost, w.extra0) = (y, y, 0, self.brx.sb_extra);
    }

    /// この節で行・式の候補を作るか: 今までの縮み方で見込める木の減り分 (反復) が、今までの 1 節あたりの手間を上回るか。
    /// 作った節の記録が擬似費用の信頼の数 `thr` に届くまでは作る
    pub(super) fn brv_gen(&self, node_obj: f64, thr: f64) -> bool {
        let (w, gap) = (&self.brx.v, self.prune_limit() - node_obj);
        if (w.n as f64) < thr.max(1.0) || !gap.is_finite() {
            return true;
        }
        // 減り分の期待値。e^ が溢れるなら、縮んだことがあるかだけで決める
        let l = gap / w.col;
        let gain = if l.exp().is_finite() { w.shrink.mean(|r| l.exp() - (l * r).exp()) } else { w.shrink.mean(|r| if r < 1.0 { f64::INFINITY } else { 0.0 }) };
        let ok = gain * self.avg_node_iters().max(1) as f64 > w.total as f64 / w.n as f64;
        count(22 + ok as usize, 1);
        ok
    }

    /// 行・式の種類 (行・和・クリーク・D)
    fn brv_kind(&self, j: usize) -> usize {
        let m = self.p.n + self.p.m;
        if j < m { 0 } else { 1 + self.brx.ex[j - m].kind as usize }
    }

    /// 行・式 `j` を強分枝するか: 同じ種類の今までの「実測 ÷ 予測」の分布で見た、今の一番より減る木の大きさ (反復) の期待値が、
    /// 今までの 1 本あたりの反復を上回るか。その種類の記録が擬似費用の信頼の数 `thr` に届くまでは測る
    pub(super) fn brv_worth(&mut self, j: usize, v: f64, pens: &HashMap<usize, [f64; 2]>, node_obj: f64, thr: f64) -> bool {
        let y = y_of(self.brv_pred(j, v, pens));
        self.brv_worth_y(self.brv_kind(j), y, node_obj, thr)
    }

    /// [`Self::brv_worth`] の、種類 `k`・予測 `y` から決める所
    fn brv_worth_y(&mut self, k: usize, y: f64, node_obj: f64, thr: f64) -> bool {
        let gap = self.prune_limit() - node_obj;
        let w = &mut self.brx.v;
        w.pre = (y, gap);
        let h = &w.ratio[k][(y <= 0.0) as usize];
        if w.tests == 0 || (h.n as f64) < thr.max(1.0) {
            return true;
        }
        let unit = if y > 0.0 { y } else if gap.is_finite() { gap } else { return true };
        // e^ が溢れるか隙間が無限なら、今の一番に勝ったことがありうるかだけで決める
        let (best, t) = (w.best, |y: f64| (gap / y).exp());
        let fin = gap.is_finite() && t(best).is_finite();
        let gain = h.mean(|r| if r * unit <= best { 0.0 } else if fin { t(best) - t(r * unit) } else { f64::INFINITY });
        let ok = gain * self.avg_node_iters().max(1) as f64 > self.brx.sb_extra as f64 / self.brx.v.tests as f64;
        count(24 + ok as usize, 1);
        ok
    }

    /// 強分枝で測った行・式の、実測 ÷ 予測を足す
    pub(super) fn brv_measured(&mut self, j: usize, g: [f64; 2]) {
        if j < self.p.n {
            return;
        }
        self.brv_ratio(self.brv_kind(j), y_of(g));
    }

    fn brv_ratio(&mut self, k: usize, y: f64) {
        let (p, gap) = self.brx.v.pre;
        if p > 0.0 && p.is_finite() {
            self.brx.v.ratio[k][0].add(y / p);
        } else if gap.is_finite() && gap > 0.0 {
            self.brx.v.ratio[k][1].add(y / gap);
        }
    }

    /// 候補 `j` の伸び (実測か予測) を見た。`best` なら今の一番になる
    pub(super) fn brv_seen(&mut self, j: usize, g: [f64; 2], best: bool) {
        let (y, n) = (y_of(g), self.p.n);
        let w = &mut self.brx.v;
        if j < n {
            w.col = w.col.max(y);
        }
        if best {
            w.best = y;
        }
    }

    /// 候補を作った節の終わり: 縮み方と手間を足す
    pub(super) fn brv_end(&mut self) {
        self.brx_mark(None);
        let extra = self.brx.sb_extra;
        let w = &mut self.brx.v;
        w.n += 1;
        w.shrink.add(if w.best > w.col { w.col / w.best } else { 1.0 });
        w.total += w.cost + (extra - w.extra0);
    }

    /// `k`: 列 `j` の両側の伸び (`g` は実測、なければ予測) の y
    pub(super) fn brs_y(&self, j: usize, v: f64, g: Option<[f64; 2]>) -> f64 {
        y_of(g.unwrap_or_else(|| self.brv_pred(j, v, &HashMap::default())))
    }

    /// `k`: 分枝する列が決まった後に呼ぶ (LP は節の LP、`y` はこの節の列の一番)。記録が足りなければ、この節の LP の写しの上で行・式を測る。
    /// 足りていて、見込める減り分が手間を上回れば本体を切り替える (次の節から)。切り替えない限り、本体の状態は手間の数えも含めて変えない
    pub(super) fn brs_step(&mut self, y: f64, tried: usize, cands: &[(usize, f64, f64)], node_obj: f64, thr: f64, lim: u64, look: usize) {
        let Some(u) = self.brx.pend.clone() else { return };
        let extra = self.brx.sb_extra;
        let w = &mut self.brx.v;
        (w.best, w.col, w.cost, w.extra0) = (y, y, 0, extra);
        // `F` と組なら測らずに切り替える (fuzz 用: 木の途中から使い始める所の正しさ)
        if ((w.n as f64) < thr.max(1.0) || has('K')) && !has('F') {
            if tried > 0 {
                let t0 = std::time::Instant::now();
                // 式を作る所はこのスレッドで (手間の数えは戻す)、LP を解く所は別のスレッドで行う ([`Self::brs_measure`])。
                // LU は写しと共有で、その演算量の数えを次の再分解の判断が読むので、これも戻す
                let lu = self.lp.lu_ticks();
                super::sblpp::no_ticks(|| {
                    let lp = self.lp.clone();
                    let (lp, pc) = (std::mem::replace(&mut self.lp, lp), self.pc.clone());
                    self.lp.set_row_units(u.g.clone());
                    self.pc.set_rows(self.p.m);
                    self.brrow = Some(u.clone());
                    self.brs_measure(lp, &u, cands, node_obj, thr, lim, look);
                    (self.pc, self.brrow) = (pc, None);
                });
                self.lp.restore_lu_ticks(lu);
                self.brv_end();
                count(26, 1);
                count(27, t0.elapsed().as_micros() as u64);
            }
            return;
        }
        if has('F') || (self.prune_limit() - node_obj).is_finite() && self.brv_gen(node_obj, thr) {
            self.brx.pend = None;
            STATS[28].store(self.nodes, Relaxed);
            if self.params.verbose {
                let w = &self.brx.v;
                eprintln!("MIP: BRROW: switched on at node {} (shadow nodes {}, mean ln T ratio {:.4})", self.nodes, w.n, w.shrink.mean(|r| r));
            }
            self.brrow_start(u);
        }
    }

    /// 写し (`self.lp`・`self.pc`・`self.brrow` は差し替え済み) の上で、行・式を点数の上から強分枝し、一番を `self.brx.v.best` に残す。
    /// `self.lp` は本物 (`real`) に戻す。LP の求解はスレッドごとの控えを多く持つので、写しは別の 1 本のスレッドで解いて切り離す (`CUTPIPE` と同じ考え)
    #[allow(clippy::too_many_arguments)]
    fn brs_measure(&mut self, real: L, u: &Units, cands: &[(usize, f64, f64)], node_obj: f64, thr: f64, lim: u64, look: usize) {
        let (p, n, m) = (self.p, self.p.n, self.p.m);
        let x = self.lp.col_values();
        let cols: Vec<(usize, f64, f64)> = cands.iter().filter(|c| c.0 < n && is_frac(x[c.0], 1.0)).map(|c| (c.0, x[c.0], c.2)).collect();
        let frac: Vec<(usize, f64)> = cols.iter().map(|c| (c.0, c.1)).collect();
        let act = self.lp.row_activities();
        let mut rows: Vec<(usize, f64, f64)> = Vec::new();
        for &(i, tol) in &u.rows {
            let (g, t) = (u.g[i], act[i] / u.g[i]);
            if (t - t.round()).abs() > tol && t.floor() * g >= p.row_lo[i] && t.ceil() * g <= p.row_up[i] && self.lp.row_bounds(i) == (p.row_lo[i], p.row_up[i]) {
                rows.push((n + i, t, 0.0));
            }
        }
        // (分枝の変数, 値, 点数, 罰金, 種類)
        let pen = self.brrow_predict(&mut rows, node_obj);
        let mut all: Vec<(usize, f64, f64, Option<[f64; 2]>, usize)> = rows.iter().map(|r| (r.0, r.1, r.2, pen.get(&r.0).copied(), 0)).collect();
        let made = self.brx_make(&cols, &frac, node_obj);
        let mut lp = std::mem::replace(&mut self.lp, real);
        let Some(mut sc) = made else { return };
        sc.sort_by(|a, b| b.0.total_cmp(&a.0).then(a.4.cmp(&b.4)));
        sc.truncate((2.0 * tunable!("ENOMOTO_T_MIP_SB_LOOKAHEAD", 9.0, f64)) as usize);
        self.pc.grow_to(n + m + sc.len() + 1);
        let r0 = lp.num_rows();
        all.extend(sc.iter().enumerate().map(|(k, e)| (n + m + k, e.1, e.0, Some(e.2), 1 + e.5.kind as usize)));
        all.sort_by(|a, b| b.2.total_cmp(&a.2));
        let add: Vec<(Vec<(usize, f64)>, f64, f64)> = sc
            .into_iter()
            .map(|e| {
                let (l, h) = Self::brx_range(&e.5.c, &self.dom.global_lo, &self.dom.global_up);
                (e.5.c, l, h)
            })
            .collect();
        let (lim0, lim1, off, cut) = (self.limits((10 * self.avg_node_iters()).max(20_000)), self.limits(lim), p.offset, self.prune_limit());
        let halt = crate::cancel::inherit().flag();
        let bg = crate::simplex::slope_intercept_dual::BFRT_GROUP_SCOPE.with(|c| c.get());
        // 頼み: (分枝の変数, 値)。答え: (両側の伸び, 反復)。初めの答えは、式の行を足して解き直した反復 (最適でなければ閉じる)
        let (ask, asked) = std::sync::mpsc::channel::<(usize, f64)>();
        let (tell, told) = std::sync::mpsc::channel::<([f64; 2], u64)>();
        let work = move || {
            use super::lp::LpStatus as St;
            crate::simplex::slope_intercept_dual::BFRT_GROUP_SCOPE.with(|c| c.set(bg));
            let it0 = lp.total_iterations();
            if !add.is_empty() {
                lp.add_rows(&add);
                lp.set_expr_rows((0..add.len()).map(|k| (k, r0 + k)).collect());
                if lp.solve(&lim0) != St::Optimal {
                    return;
                }
            }
            let _ = tell.send(([0.0; 2], lp.total_iterations() - it0));
            let saved = lp.save_state();
            while let Ok((j, v)) = asked.recv() {
                let (mut g, it0) = ([0.0; 2], lp.total_iterations());
                for up in [false, true] {
                    let (l, h) = if up { (v.ceil(), f64::INFINITY) } else { (f64::NEG_INFINITY, v.floor()) };
                    lp.set_col_bounds(j, l, h);
                    let st = lp.solve(&lim1);
                    let o = lp.objective() + off;
                    g[up as usize] = match st {
                        St::Infeasible | St::ObjectiveBound => f64::INFINITY,
                        St::Optimal | St::IterationLimit if o >= cut => f64::INFINITY,
                        St::Optimal | St::IterationLimit => (o - node_obj).max(0.0),
                        _ => 0.0,
                    };
                    lp.restore_state(&saved);
                }
                if tell.send((g, lp.total_iterations() - it0)).is_err() {
                    return;
                }
            }
        };
        std::thread::scope(|sc| {
            sc.spawn(crate::mip::domain::own(move || crate::cancel::with_halt(halt, work)));
            let Ok((_, it)) = told.recv() else { return };
            self.brx.v.cost += it;
            let mut bad = 0;
            for (j, v, _, pen, kind) in all {
                if bad >= look || self.time_up() {
                    break;
                }
                let f = self.bfr(j, v);
                let (cd, cu) = pen.map_or_else(|| (self.pc.cost_down(j), self.pc.cost_up(j)), |q| self.brrow_unit(j, q));
                if !self.brv_worth_y(kind, y_of([cd * f, cu * (1.0 - f)]), node_obj, thr) {
                    continue;
                }
                if ask.send((j, v)).is_err() {
                    break;
                }
                let Ok((g, it)) = told.recv() else { break };
                self.brx.sb_extra += it;
                self.brx.v.tests += 1;
                if let Some(q) = pen {
                    self.brrow_calibrate(f, q, g, node_obj);
                }
                let y = y_of(g);
                self.brv_ratio(kind, y);
                if y > self.brx.v.best {
                    self.brx.v.best = y;
                    bad = 0;
                } else {
                    bad += 1;
                }
            }
            drop(ask);
        });
    }

    /// 罰金で予測した候補の点数。観測のある側は擬似費用のまま、ない側は罰金 × (今までの実際の伸び ÷ 罰金)
    pub(super) fn brrow_score(&self, j: usize, frac: f64, u: [f64; 2]) -> f64 {
        self.pc.hybrid_score_unit(j, frac, self.brrow_unit(j, u))
    }

    /// [`Self::brrow_score`] の、単位あたりの伸びの予測 (下, 上)
    fn brrow_unit(&self, j: usize, u: [f64; 2]) -> (f64, f64) {
        let r = if self.brrow_cal[0] > 0.0 && self.brrow_cal[1] > 0.0 { self.brrow_cal[0] / self.brrow_cal[1] } else { 1.0 };
        let cd = if self.pc.side_observations(j, false) > 0 { self.pc.cost_down(j) } else { r * u[0] };
        let cu = if self.pc.side_observations(j, true) > 0 { self.pc.cost_up(j) } else { r * u[1] };
        (cd, cu)
    }

    /// 強分枝で測った伸びで、罰金の目盛りを合わせる (どちらも打ち切り値までの隙間で頭打ちにして足す)
    pub(super) fn brrow_calibrate(&mut self, frac: f64, u: [f64; 2], gains: [f64; 2], node_obj: f64) {
        let gap = (self.prune_limit() - node_obj).max(0.0);
        for (p, g) in [(u[0] * frac, gains[0]), (u[1] * (1.0 - frac), gains[1])] {
            let (p, g) = (p.min(gap), g.max(0.0).min(gap));
            if p.is_finite() && g.is_finite() && p < 1e19 {
                self.brrow_cal[0] += g;
                self.brrow_cal[1] += p;
            }
        }
    }

    /// 点 `x` での列 `j` の値。`j >= n` なら行の左辺 ÷ 刻み
    pub(super) fn brrow_val(&self, x: &[f64], j: usize) -> f64 {
        if j < self.p.n {
            return x[j];
        }
        let i = j - self.p.n;
        if i >= self.p.m {
            return self.brx.ex[i - self.p.m].c.iter().map(|&(k, a)| a * x[k]).sum();
        }
        let g = self.brrow.as_ref().map_or(1.0, |u| u.g[i]);
        self.p.rows[i].iter().map(|&(k, a)| a * x[k]).sum::<f64>() / g
    }

    /// 今の LP 解での列 `j` の値 ([`Self::brrow_val`] と同じ)
    pub(super) fn brrow_lp_val(&self, j: usize) -> f64 {
        if j < self.p.n {
            return self.lp.col_value(j);
        }
        let i = j - self.p.n;
        if i >= self.p.m {
            return self.brx.ex[i - self.p.m].c.iter().map(|&(k, a)| a * self.lp.col_value(k)).sum();
        }
        let g = self.brrow.as_ref().map_or(1.0, |u| u.g[i]);
        self.p.rows[i].iter().map(|&(k, a)| a * self.lp.col_value(k)).sum::<f64>() / g
    }
}

/// 点数を付けた式: (点数, 値, 罰金, 表にあればその番号, 指紋, 式)
type Scored = (f64, f64, [f64; 2], Option<usize>, u64, BranchExpr);

/// 行を足して分ける式の表 (`e`)。番号 k の式は分枝の変数 `n + m + k`
#[derive(Default)]
pub(super) struct Exprs {
    pub on: bool,
    ex: Vec<Arc<BranchExpr>>,
    /// 係数の並びの指紋 → 番号 (同じ指紋なら中身も比べる)
    by_key: HashMap<u64, Vec<usize>>,
    /// 式の行に付けたカットの番号 → 式の番号
    pub ids: HashMap<u64, usize>,
    /// 罰金の控え: 列・行は番号、式は係数の並びの指紋で
    col_pen: HashMap<usize, [f64; 2]>,
    ex_pen: HashMap<u64, [f64; 2]>,
    /// 元の行の左辺の刻み (整数だけの行でなければ 0。初めに使うときに作る)
    row_unit: Vec<f64>,
    cut_unit: HashMap<u64, f64>,
    /// 診断 `g`: 測る前の (両側の伸びの予測, 観測の数) と、測った (分枝の変数, 値) の両側の伸び (閉じた側は無限)
    pre: ([f64; 2], u32),
    meas: HashMap<(usize, u64), [f64; 2]>,
    /// 今の分枝の選びの深さ、行・式の強分枝に使った反復の合計、強分枝中の (候補, 始めの反復の合計)
    depth: usize,
    pub sb_extra: u64,
    cur: Option<(usize, u64)>,
    v: Worth,
    /// `k`: まだ本体で使っていない行の刻みの表
    pub pend: Option<Arc<Units>>,
}

/// `v` (手間を絞る) の控え。y = 1 / ln φ (φ^(−l) + φ^(−r) = 1 の φ、Le Bodic・Nemhauser 2017) で、隙間 G を閉じる木の大きさは e^(G / y)
#[derive(Default)]
struct Worth {
    /// この節の今の一番の y、列の一番の y
    best: f64,
    col: f64,
    /// 行・式を強分枝した本数 (反復の合計は `sb_extra`)
    tests: u64,
    /// 測る前の (y の予測, 隙間)
    pre: (f64, f64),
    /// この節の候補作りの手間 (反復に直したもの) と、始めの `sb_extra`
    cost: u64,
    extra0: u64,
    /// 候補を作った節の数、ln T(選んだもの) ÷ ln T(列の一番) の分布、手間の合計
    n: u64,
    shrink: Hist,
    total: u64,
    /// 強分枝した行・式の、y の実測 ÷ 予測の分布と、予測が 0 のものの y の実測 ÷ 隙間の分布 (種類ごとに 行・和・クリーク・D)
    ratio: [[Hist; 2]; 4],
}

/// 正の値の分布。2^(1/2) 刻みの箱に数え、箱の中の平均で代表する (0 は別)
#[derive(Default, Clone)]
struct Hist {
    zero: u64,
    n: u64,
    bins: std::collections::BTreeMap<i32, (u64, f64)>,
}

impl Hist {
    fn add(&mut self, x: f64) {
        self.n += 1;
        if x > 0.0 && x.is_finite() {
            let b = self.bins.entry((2.0 * x.log2()).floor() as i32).or_default();
            *b = (b.0 + 1, b.1 + x);
        } else {
            self.zero += 1;
        }
    }
    /// f の期待値 (0 の分は f(0))
    fn mean(&self, f: impl Fn(f64) -> f64) -> f64 {
        let z = if self.zero > 0 { self.zero as f64 * f(0.0) } else { 0.0 };
        (z + self.bins.values().map(|&(k, s)| k as f64 * f(s / k as f64)).sum::<f64>()) / self.n.max(1) as f64
    }
}

/// 両側の伸び [下, 上] の y。片側でも 0 なら 0 (閉じない)
fn y_of(g: [f64; 2]) -> f64 {
    let (lo, hi) = if g[0] < g[1] { (g[0], g[1]) } else { (g[1], g[0]) };
    if lo <= 1e-9 || !hi.is_finite() { if lo > 1e-9 { f64::INFINITY } else { 0.0 } } else { hi / super::pseudocost::ratio_rule_y(lo / hi) }
}

/// 単体表の行を出すための今の LP の写しと作業域
struct Tab {
    cst: Vec<VarStatus>,
    rst: Vec<VarStatus>,
    d: Vec<f64>,
    y: Vec<f64>,
    alpha: Vec<f64>,
    touched: Vec<usize>,
    /// 最後に出した行の (列, ᾱ)・(行, ᾱ)
    cols: Vec<(usize, f64)>,
    rows: Vec<(usize, f64)>,
}

fn fp(c: &[(usize, f64)]) -> u64 {
    c.iter().fold(0xcbf2_9ce4_8422_2325u64, |h, &(j, a)| (h ^ (j as u64) ^ a.to_bits().rotate_left(17)).wrapping_mul(0x0000_0100_0000_01b3).rotate_left(23))
}

/// 値 `v` が、係数の絶対値の和 `s` から見た許容の外で小数か (列の整数の許容 `FEASTOL` を式に直したもの。係数の大きい式は自然に外れる)
fn is_frac(v: f64, s: f64) -> bool {
    (v - v.round()).abs() > FEASTOL * s
}

/// (文字・列, 値) を値の大きい順に取り、和が全体の半分に一番近い、小数の所で切る。取った数
fn half(v: &mut [(u32, f64)]) -> Option<usize> {
    v.sort_by(|a, b| b.1.total_cmp(&a.1).then(a.0.cmp(&b.0)));
    let tot: f64 = v.iter().map(|e| e.1).sum();
    let (mut s, mut best) = (0.0, None::<(f64, usize)>);
    for (k, e) in v.iter().enumerate() {
        s += e.1;
        if k + 1 == v.len() {
            break;
        }
        let d = (s - 0.5 * tot).abs();
        if is_frac(s, (k + 1) as f64) && best.is_none_or(|b| d < b.0) {
            best = Some((d, k + 1));
        }
    }
    best.map(|b| b.1)
}

/// 文字の和を列の式に直す: (係数, 定数)。`Σ 文字 = Σ c x + 定数`
fn lits_expr(l: &[u32]) -> (Vec<(usize, f64)>, f64) {
    let mut c: Vec<(usize, f64)> = l.iter().map(|&u| ((u / 2) as usize, if u % 2 == 0 { 1.0 } else { -1.0 })).collect();
    c.sort_unstable_by_key(|e| e.0);
    (c, l.iter().filter(|&&u| u % 2 == 1).count() as f64)
}

impl<L: MipLp> Solver<'_, L> {
    /// 分枝した後の伝播で締まった数を、分けたものの種類ごとに数える
    pub(super) fn brx_infer(&self, j: usize, k: usize) {
        if self.brrow.is_some() {
            let t = if j < self.p.n { 16 } else if j < self.p.n + self.p.m { 18 } else { 20 };
            count(t, 1);
            count(t + 1, k as u64);
        }
    }

    /// 分枝の選びの始め: 深さを控え、`ENOMOTO_MIP_BRROW_DMAX` (診断、なければ無制限) より深いか。負なら全部の節で使わない (札を入れるだけで変わる所の切り分け)
    pub(super) fn brx_deep(&mut self, depth: usize) -> bool {
        self.brx_mark(None);
        self.brx.depth = depth;
        env_str!("ENOMOTO_MIP_BRROW_DMAX").and_then(|v| v.parse::<i64>().ok()).is_some_and(|d| depth as i64 > d)
    }

    /// 強分枝の反復を、行・式の分だけ [`Exprs::sb_extra`] に足す。次に測る候補が `j`
    pub(super) fn brx_mark(&mut self, j: Option<usize>) {
        if self.brrow.is_some() {
            if let Some((k, it)) = self.brx.cur.take() {
                if k >= self.p.n {
                    self.brx.sb_extra += self.sb_iters - it;
                    self.brx.v.tests += 1;
                }
            }
            self.brx.cur = j.map(|j| (j, self.sb_iters));
        }
    }

    /// 今の LP (節の最適基底) での列・式 `j` の罰金 (列 `j` の単位あたり、[下, 上])。基底にないか、被約費用の向きが許容を越えて違う
    /// (摂動・シフトが残った) 基底なら使わない
    pub(super) fn cap_penalty(&mut self, j: usize) -> Option<[f64; 2]> {
        let (n, m) = (self.p.n, self.p.m);
        let (key, g) = if j < n {
            (j, 1.0)
        } else if j < n + m {
            (j, self.brrow.as_ref().map_or(1.0, |u| u.g[j - n]))
        } else {
            // LP に足した式の行
            let r = self.cut_ids.iter().position(|id| self.brx.ids.get(id) == Some(&(j - n - m)))?;
            (n + m + r, 1.0)
        };
        let s = (0..self.lp.num_rows()).find(|&s| self.lp.basic_var(s) == key)?;
        let mut t = self.tab_ctx();
        let eps = 1e-7;
        let off = |st: VarStatus, d: f64| match st {
            VarStatus::Lower => d < -eps,
            VarStatus::Upper => d > eps,
            VarStatus::Zero => d.abs() > eps,
            VarStatus::Basic => false,
        };
        let bad = (0..n).any(|k| off(t.cst[k], t.d[k]) && self.lp.col_bounds(k).0 < self.lp.col_bounds(k).1)
            || (0..t.rst.len()).any(|i| off(t.rst[i], t.y[i]) && self.lp.row_bounds_node(i).0 < self.lp.row_bounds_node(i).1);
        if bad {
            return None;
        }
        let w = self.lp.basis_inverse_row_sparse(s);
        let th = self.tab_row(&mut t, &w, &[], key);
        Some([th[0] * g, th[1] * g])
    }

    pub(super) fn brx_note(&self, j: usize, off: usize) {
        if let Some(e) = j.checked_sub(self.p.n + self.p.m).and_then(|k| self.brx.ex.get(k)) {
            count(7 + off + e.kind as usize, 1);
        }
    }

    fn tab_ctx(&self) -> Tab {
        let b = self.lp.basis_ref();
        Tab {
            cst: b.col.clone(),
            rst: b.row.clone(),
            d: self.lp.reduced_costs_ref().into_owned(),
            y: self.lp.row_duals(),
            alpha: vec![0.0; self.p.n],
            touched: Vec::new(),
            cols: Vec::new(),
            rows: Vec::new(),
        }
    }

    /// 式 `e` (基底の変数 `k`、または `pi` の式で `k` は `usize::MAX`) の単体表の行 `e + Σ ᾱ_j x_j = β` を `w = (e の基底の係数)ᵀ B⁻¹` から作り、
    /// `e` を [下, 上] に 1 単位動かす費用 (双対単体法の比の最小) を返す。ᾱ は `t.cols`・`t.rows` に残す
    fn tab_row(&self, t: &mut Tab, w: &[(usize, f64)], pi: &[(usize, f64)], k: usize) -> [f64; 2] {
        let eps = 1e-9;
        // e を σ の向きに動かすには Σ ᾱ_j Δx_j = -σ。下限の変数は増える向き、上限の変数は減る向きにだけ動ける
        let mut th = [f64::INFINITY; 2];
        let mut look = |st: VarStatus, a: f64, d: f64| {
            let (side, r) = match st {
                VarStatus::Lower => (usize::from(a < 0.0), d.max(0.0) / a.abs()),
                VarStatus::Upper => (usize::from(a > 0.0), (-d).max(0.0) / a.abs()),
                VarStatus::Zero => {
                    th = [0.0; 2];
                    return;
                }
                _ => return,
            };
            th[side] = th[side].min(r);
        };
        t.cols.clear();
        t.rows.clear();
        let mut work = (w.len() + pi.len()) as u64;
        let put = |alpha: &mut [f64], touched: &mut Vec<usize>, j: usize, v: f64| {
            if alpha[j] == 0.0 {
                touched.push(j);
            }
            alpha[j] += v;
            if alpha[j] == 0.0 {
                alpha[j] = 1e-300;
            }
        };
        for &(i, wi) in w {
            let r = self.lp.row_ref(i);
            work += r.len() as u64;
            for &(j, a) in r {
                put(&mut t.alpha, &mut t.touched, j, wi * a);
            }
            let (l, u) = self.lp.row_bounds_node(i);
            if l < u && wi.abs() > eps {
                look(t.rst[i], -wi, t.y[i]);
                t.rows.push((i, -wi));
            }
        }
        for &(j, c) in pi {
            put(&mut t.alpha, &mut t.touched, j, -c);
        }
        for q in 0..t.touched.len() {
            let j = t.touched[q];
            let a = std::mem::take(&mut t.alpha[j]);
            if a.abs() > eps && j != k {
                let (l, u) = self.lp.col_bounds(j);
                if l < u {
                    look(t.cst[j], a, t.d[j]);
                    t.cols.push((j, a));
                }
            }
        }
        t.touched.clear();
        crate::ticks::add(crate::ticks::HEUR, work);
        th
    }

    /// 単体表の行 (`t` に残した、基底の整数列 `k`、値の小数部 `f0`) から GMI カットの元の離接を作る (Karamanov・Cornuéjols "Branching on
    /// general disjunctions")。整数の非基底は ᾱ の小数部が `f0` 以下なら切り捨て、越えれば切り上げ。左辺が整数の行の余りは行の式に戻す
    fn disj_raw(&mut self, t: &Tab, k: usize, f0: f64) -> Vec<(usize, f64)> {
        let rnd = |g: f64| {
            let fl = (g + 1e-9).floor();
            if g - fl <= f0 { fl } else { fl + 1.0 }
        };
        let mut acc: std::collections::BTreeMap<usize, f64> = std::collections::BTreeMap::new();
        acc.insert(k, 1.0);
        for &(j, a) in &t.cols {
            if self.p.is_int[j] {
                let s = match t.cst[j] {
                    VarStatus::Lower => 1.0,
                    VarStatus::Upper => -1.0,
                    // 境界のない非基底の列は両向きに動くので、係数は今の ᾱ に一番近い整数 (残すと式の罰金が 0 になる)
                    VarStatus::Zero => 0.0,
                    VarStatus::Basic => continue,
                };
                let v = if s == 0.0 { a.round() } else { s * rnd(s * a) };
                if v != 0.0 {
                    *acc.entry(j).or_insert(0.0) += v;
                }
            }
        }
        for &(i, a) in &t.rows {
            let s = match t.rst[i] {
                VarStatus::Lower => 1.0,
                VarStatus::Upper => -1.0,
                _ => continue,
            };
            let g = self.int_unit(i);
            if g > 0.0 {
                let v = s * rnd(s * a * g);
                if v != 0.0 {
                    for &(j, c) in self.lp.row_ref(i) {
                        *acc.entry(j).or_insert(0.0) += v * (c / g);
                    }
                }
            }
        }
        acc.into_iter().filter(|e| e.1 != 0.0).collect()
    }

    /// [`Self::disj_raw`] のうち、式として使えるもの
    fn disj_of(&mut self, t: &Tab, k: usize, f0: f64) -> Option<Vec<(usize, f64)>> {
        let c = self.disj_raw(t, k, f0);
        // 係数の和の誤差の許し ([`is_frac`]) で大きい式は外れる。長さは節のカットと同じ上限
        (c.len() > 1 && c.len() <= self.node_maxlen() && c.iter().all(|e| e.1.fract() == 0.0)).then_some(c)
    }

    /// GMI カットの非基底の空間での係数の 2 乗和 (小さいほど、切る平面が今の解から遠い)
    fn disj_norm(&mut self, t: &Tab, f0: f64) -> f64 {
        let mut gs = 0.0;
        let mut add = |s: f64, int: bool| {
            let g = if int {
                let f = s - (s + 1e-9).floor();
                if f <= f0 { f / f0 } else { (1.0 - f) / (1.0 - f0) }
            } else if s > 0.0 {
                s / f0
            } else {
                -s / (1.0 - f0)
            };
            gs += g * g;
        };
        for &(j, a) in &t.cols {
            add(if t.cst[j] == VarStatus::Upper { -a } else { a }, self.p.is_int[j]);
        }
        for &(i, a) in &t.rows {
            if matches!(t.rst[i], VarStatus::Lower | VarStatus::Upper) {
                let g = self.int_unit(i);
                let a = if t.rst[i] == VarStatus::Upper { -a } else { a };
                add(if g > 0.0 { a * g } else { a }, g > 0.0);
            }
        }
        gs
    }

    /// 診断 `g`: 測る前の予測を控える
    pub(super) fn brx_pre(&mut self, j: usize, v: f64, u: Option<[f64; 2]>) {
        let (cd, cu) = u.map_or_else(|| (self.pc.cost_down(j), self.pc.cost_up(j)), |u| self.brrow_unit(j, u));
        let f = self.bfr(j, v);
        self.brx.pre = ([cd * f, cu * (1.0 - f)], self.pc.min_observations(j));
    }

    /// 診断 `g`: 分けた子の節の LP の実際の伸びを、強分枝で測った伸びと並べる。最後の数は、子の LP 解が分けた側を破っている量
    pub(super) fn brx_child(&self, j: usize, up: bool, v: f64, x: f64, gain: f64, closed: bool, depth: usize) {
        let m = self.brx.meas.get(&(j, v.to_bits())).map_or(f64::NAN, |g| g[up as usize]);
        let kind = if j < self.p.n { -2 } else if j < self.p.n + self.p.m { -1 } else { self.brx.ex[j - self.p.n - self.p.m].kind as i32 };
        let bad = if up { v.ceil() - x } else { x - v.floor() };
        eprintln!("BRC {} {kind} {} {m:.6e} {gain:.6e} {} {:.3e} {}", self.nodes, up as u8, closed as u8, bad.max(0.0), depth);
    }

    /// 診断 `g`: 強分枝で測った候補の、予測の点数・実測の伸び・打ち切りと、式なら構成する列の衝突・推論・打ち切りの率の集め方 3 通り
    /// (平均・小数の度合いの重み付き平均・最大) を [下, 上] で出す
    pub(super) fn brx_diag(&mut self, j: usize, v: f64, pred: f64, gains: [f64; 2], cut: [bool; 2], node_obj: f64) {
        let (n, m) = (self.p.n, self.p.m);
        let gap = self.prune_limit() - node_obj;
        let c: Vec<(usize, f64)> = match j {
            _ if j < n => vec![(j, 1.0)],
            _ if j < n + m => self.p.rows[j - n].clone(),
            _ => self.brx.ex[j - n - m].c.clone(),
        };
        let kind = if j < n { -2 } else if j < n + m { -1 } else { self.brx.ex[j - n - m].kind as i32 };
        self.brx.meas.insert((j, v.to_bits()), [0, 1].map(|k| if cut[k] { f64::INFINITY } else { gains[k] }));
        let (pg, obs) = self.brx.pre;
        let mut out = format!(" {:.6e} {:.6e}", pg[0], pg[1]);
        for what in 0..3 {
            for up in [false, true] {
                let (mut s, mut ws, mut w, mut mx) = (0.0, 0.0, 0.0, 0.0f64);
                for &(k, a) in &c {
                    // 式を下げるのは、係数が正の列を下げ、負の列を上げること
                    let d = up == (a > 0.0);
                    let z = self.pc.side_rate(k, d, what);
                    let x = self.lp.col_value(k);
                    let f = a.abs() * (x - x.round()).abs();
                    s += z;
                    ws += f * z;
                    w += f;
                    mx = mx.max(z);
                }
                out += &format!(" {:.6e} {:.6e} {:.6e}", s / c.len() as f64, if w > 0.0 { ws / w } else { s / c.len() as f64 }, mx);
            }
        }
        out += &format!(" {} {}", self.brx.depth, self.brx.cur.map_or(0, |c| self.sb_iters - c.1));
        eprintln!("BRG {} {kind} {} {} {v:.6} {pred:.6e} {:.6e} {:.6e} {} {} {gap:.6e} {:.3e}{out}", self.nodes, c.len(), obs, gains[0], gains[1], cut[0] as u8, cut[1] as u8, self.pc.cw_dyn * self.pc.cw_mult);
    }

    /// LP の行 `i` の左辺が整数列だけで、刻み g の倍数になるなら g (そうでなければ 0)。上下限も g の倍数のときだけ
    fn int_unit(&mut self, i: usize) -> f64 {
        let (n, m) = (self.p.n, self.p.m);
        let calc = |s: &Self| {
            let r = s.lp.row_ref(i);
            let g = if r.iter().all(|&(j, _)| j < n && s.p.is_int[j]) { unit(r).unwrap_or(0.0) } else { 0.0 };
            let (l, u) = s.lp.row_bounds(i);
            if g > 0.0 && [l, u].iter().all(|b| b.is_infinite() || (b / g).fract() == 0.0) { g } else { 0.0 }
        };
        if i < m {
            if self.brx.row_unit.is_empty() {
                self.brx.row_unit = vec![-1.0; m];
            }
            if self.brx.row_unit[i] < 0.0 {
                self.brx.row_unit[i] = calc(self);
            }
            return self.brx.row_unit[i];
        }
        let id = self.cut_ids[i - m];
        if let Some(&g) = self.brx.cut_unit.get(&id) {
            return g;
        }
        let g = calc(self);
        self.brx.cut_unit.insert(id, g);
        g
    }

    /// 式の最小・最大 (`lo`・`up` の箱で)
    fn brx_range(c: &[(usize, f64)], lo: &[f64], up: &[f64]) -> (f64, f64) {
        c.iter().fold((0.0, 0.0), |(l, u), &(j, a)| if a > 0.0 { (l + a * lo[j], u + a * up[j]) } else { (l + a * up[j], u + a * lo[j]) })
    }

    /// LP にある式の行を今の定義域に合わせる: 今締まっていない式の (余裕のある) 行を外し、締まっていて LP にない式の行を足し、上下限を写す。
    /// 足す行の大域の上下限は大域の箱での式の範囲 (何も切らない) なので、大域に正しい行として扱ってよい
    pub(super) fn brx_sync(&mut self) {
        // やめた (`on` を下ろした) 後も、残った行の上下限は節に合わせ続ける
        if self.brx.ex.is_empty() {
            return;
        }
        let m = self.p.m;
        let act = self.dom.active_exprs(m);
        let mut have: HashSet<usize> = HashSet::default();
        let mut remove = vec![false; self.lp.num_rows()];
        let mut any = false;
        {
            let b = self.lp.basis_ref();
            for (r, id) in self.cut_ids.iter().enumerate() {
                let Some(&k) = self.brx.ids.get(id) else { continue };
                let on = act.binary_search(&k).is_ok();
                if (!on || have.contains(&k)) && b.row[m + r] == VarStatus::Basic {
                    remove[m + r] = true;
                    any = true;
                } else if on {
                    have.insert(k);
                }
            }
        }
        if any {
            self.delete_lp_rows(&remove);
        }
        let need: Vec<usize> = act
            .iter()
            .copied()
            .filter(|k| !have.contains(k))
            .filter(|&k| {
                // 列の境界だけで成り立つ (固定だけで済む) 式は足さない
                let (l, u) = Self::brx_range(&self.brx.ex[k].c, &self.dom.lo, &self.dom.up);
                let (bl, bu) = self.dom.bounds_of(self.p.n + m + k);
                l < bl || u > bu
            })
            .collect();
        self.brx_add_rows(&need);
        self.brx_tag();
    }

    fn brx_add_rows(&mut self, ks: &[usize]) {
        let rows: Vec<(Vec<(usize, f64)>, f64, f64)> = ks
            .iter()
            .map(|&k| {
                let (l, u) = Self::brx_range(&self.brx.ex[k].c, &self.dom.global_lo, &self.dom.global_up);
                (self.brx.ex[k].c.clone(), l, u)
            })
            .collect();
        if rows.is_empty() {
            return;
        }
        let id0 = self.next_cut_id;
        self.add_cut_rows(&rows);
        for (t, &k) in ks.iter().enumerate() {
            self.brx.ids.insert(id0 + t as u64, k);
        }
        count(15, rows.len() as u64);
    }

    /// 式の行の位置を LP に教え、今の定義域の上下限を写す
    fn brx_tag(&mut self) {
        let m = self.p.m;
        let tags: Vec<(usize, usize)> = self.cut_ids.iter().enumerate().filter_map(|(r, id)| self.brx.ids.get(id).map(|&k| (k, m + r))).collect();
        self.lp.set_expr_rows(tags.clone());
        for (k, _) in tags {
            let j = self.p.n + m + k;
            let (l, u) = self.dom.bounds_of(j);
            if self.lp.col_bounds(j) != (l, u) {
                self.lp.set_col_bounds(j, l, u);
            }
        }
    }

    /// 行を足して分ける式を作り、罰金 (観測があれば履歴) で点数を付け、強分枝が見る本数の上限まで候補に混ぜる。LP に切らない行を足して
    /// 解き直す。解き直しが最適にならなければ偽 (式をやめて節を解き直す)
    pub(super) fn brx_add_cands(&mut self, cands: &mut Vec<(usize, f64, f64)>, pens: &mut HashMap<usize, [f64; 2]>, frac: &[(usize, f64)], node_obj: f64, allow_sb: bool) -> bool {
        // `m`・`M` で強分枝をしない節では、測っていない式は選ばれないので作らない
        if (has('m') || has('M')) && !allow_sb {
            return true;
        }
        let t0 = std::time::Instant::now();
        let (n, m) = (self.p.n, self.p.m);
        let Some(mut sc) = self.brx_make(cands, frac, node_obj) else { return true };
        let la = (2.0 * tunable!("ENOMOTO_T_MIP_SB_LOOKAHEAD", 9.0, f64)) as usize;
        sc.sort_by(|a, b| b.0.total_cmp(&a.0).then(a.4.cmp(&b.4)));
        // 強分枝をしない節では、今の一番に勝つ 1 本だけ
        let force = has('F') && !sc.is_empty();
        let top = cands.iter().map(|c| c.2).fold(f64::NEG_INFINITY, f64::max);
        if allow_sb {
            sc.truncate(la);
        } else {
            sc.truncate(1);
            if !force {
                sc.retain(|e| e.0 > top);
            }
        }
        if force {
            cands.clear();
        }
        let mut ks = Vec::new();
        for (score, v, u, old, key, e) in sc {
            let k = old.unwrap_or_else(|| {
                let k = self.brx.ex.len();
                let e = Arc::new(e);
                self.dom.add_branch_expr(e.clone());
                self.brx.ex.push(e);
                self.brx.by_key.entry(key).or_default().push(k);
                count(14, 1);
                k
            });
            ks.push(k);
            pens.insert(n + m + k, u);
            cands.push((n + m + k, v, score));
        }
        let need = n + m + self.brx.ex.len();
        self.pc.grow_to(if need > self.pc.len() { need.next_power_of_two() } else { need });
        cands.sort_by(|a, b| b.2.total_cmp(&a.2));
        let inlp: HashSet<usize> = self.cut_ids.iter().filter_map(|id| self.brx.ids.get(id).copied()).collect();
        ks.retain(|k| !inlp.contains(k));
        count(6, t0.elapsed().as_micros() as u64);
        if ks.is_empty() {
            return true;
        }
        self.brx_add_rows(&ks);
        self.brx_tag();
        let it0 = self.lp.total_iterations();
        let st = self.lp.solve(&self.limits_k((10 * self.avg_node_iters()).max(20_000), 0));
        self.node_iters += self.lp.total_iterations() - it0;
        self.brx.v.cost += self.lp.total_iterations() - it0;
        if st != super::lp::LpStatus::Optimal {
            self.brx.on = false;
            return false;
        }
        true
    }

    /// 今の LP 解から式を作り、罰金 (観測があれば履歴) で点数を付ける: (点数, 値, 罰金, 表にあればその番号, 指紋, 式)。基底が使えなければ `None`
    fn brx_make(&mut self, cands: &[(usize, f64, f64)], frac: &[(usize, f64)], node_obj: f64) -> Option<Vec<Scored>> {
        let (p, n, m) = (self.p, self.p.n, self.p.m);
        let x = self.lp.col_values();
        let all = has('e');
        let mut made: Vec<BranchExpr> = Vec::new();
        let lit_val = |u: u32| if u % 2 == 0 { x[(u / 2) as usize] } else { 1.0 - x[(u / 2) as usize] };
        if all || has('S') {
            let mut rows: Vec<usize> = frac.iter().flat_map(|&(j, _)| p.cols[j].iter().map(|e| e.0)).collect();
            rows.sort_unstable();
            rows.dedup();
            for i in rows {
                let r = &p.rows[i];
                let (glo, gup) = (&self.dom.global_lo, &self.dom.global_up);
                let bin = |j: usize| p.is_int[j] && glo[j] == 0.0 && gup[j] == 1.0;
                let bins: Vec<u32> = r.iter().filter(|e| bin(e.0)).map(|e| 2 * e.0 as u32).collect();
                let gens: Vec<u32> = r.iter().filter(|e| p.is_int[e.0] && glo[e.0] < gup[e.0] && !bin(e.0)).map(|e| 2 * e.0 as u32).collect();
                let g = self.int_unit(i);
                // 係数が全部同じ行 (個数の行・クリーク・分割) は、全体の和が行の左辺そのもの
                let same = g > 0.0 && (r.iter().all(|e| e.1 == g) || r.iter().all(|e| e.1 == -g));
                // 行の 0-1 列の個数の和・一般整数列の和 (係数は 1 に置き直すので、行の係数がばらばらでも、連続列があっても使える)
                for l in [&bins, &gens] {
                    if l.len() >= 2 && !(same && l.len() == r.len()) && is_frac(l.iter().map(|&u| lit_val(u)).sum(), l.len() as f64) {
                        made.push(BranchExpr { c: lits_expr(l).0, rest: Vec::new(), rest_at: f64::INFINITY, kind: 0 });
                    }
                }
                let mut v: Vec<(u32, f64)> = bins.iter().map(|&u| (u, lit_val(u))).filter(|e| e.1 > FEASTOL).collect();
                let Some(h) = half(&mut v) else { continue };
                let a: Vec<u32> = v[..h].iter().map(|e| e.0).collect();
                let cap = if !same { f64::INFINITY } else if r[0].1 > 0.0 { p.row_up[i] / g } else { -p.row_lo[i] / g };
                let clq = cap < 2.0 && r.iter().all(|e| p.col_lo[e.0] >= 0.0 && p.col_up[e.0] <= 1.0);
                let rest = if clq { r.iter().map(|e| 2 * e.0 as u32).filter(|u| !a.contains(u)).collect() } else { Vec::new() };
                made.push(BranchExpr { c: lits_expr(&a).0, rest, rest_at: if clq { 1.0 } else { f64::INFINITY }, kind: 0 });
            }
        }
        if all || has('Q') {
            let g = self.clique_graph_get();
            let mut cs: Vec<u32> = frac.iter().flat_map(|&(j, _)| [2 * j as u32, 2 * j as u32 + 1]).flat_map(|u| g.cliques_of(u).iter().copied()).collect();
            cs.sort_unstable();
            cs.dedup();
            for c in cs {
                let l = g.clique(c);
                let mut v: Vec<(u32, f64)> = l.iter().map(|&u| (u, lit_val(u))).filter(|e| e.1 > FEASTOL).collect();
                if is_frac(v.iter().map(|e| e.1).sum(), v.len() as f64) {
                    made.push(BranchExpr { c: lits_expr(l).0, rest: Vec::new(), rest_at: f64::INFINITY, kind: 1 });
                }
                if let Some(h) = half(&mut v) {
                    let a: Vec<u32> = v[..h].iter().map(|e| e.0).collect();
                    let (e, neg) = lits_expr(&a);
                    made.push(BranchExpr { c: e, rest: l.iter().copied().filter(|u| !a.contains(u)).collect(), rest_at: 1.0 - neg, kind: 1 });
                }
            }
        }
        let la = (2.0 * tunable!("ENOMOTO_T_MIP_SB_LOOKAHEAD", 9.0, f64)) as usize;
        let mr = self.lp.num_rows();
        let mut pos: HashMap<usize, usize> = HashMap::default();
        for s in 0..mr {
            pos.insert(self.lp.basic_var(s), s);
        }
        let mut t = self.tab_ctx();
        if all || has('D') {
            let mut cols: Vec<(usize, f64, f64)> = cands.iter().filter(|c| c.0 < n).copied().collect();
            cols.sort_by(|a, b| b.2.total_cmp(&a.2));
            let wide = has('w');
            // 診断 `g`: 根の近くで、全部の小数の整数列から作った離接が、どの条件で候補から外れるか (並びは深さの順)
            if has('g') && self.nodes <= 1 {
                let mut out: Vec<(f64, String)> = Vec::new();
                for j in (0..n).filter(|&j| p.is_int[j] && is_frac(x[j], 1.0)) {
                    let rank = cols.iter().position(|c| c.0 == j);
                    let Some(&s) = pos.get(&j) else { continue };
                    let w = self.lp.basis_inverse_row_sparse(s);
                    self.tab_row(&mut t, &w, &[], j);
                    let f0 = x[j] - x[j].floor();
                    let c = self.disj_raw(&t, j, f0);
                    let d = 1.0 / self.disj_norm(&t, f0).max(1e-30).sqrt();
                    let (v, a) = c.iter().fold((0.0, 0.0), |(v, a), &(j, c)| (v + c * x[j], a + c.abs()));
                    let (gl, gu) = Self::brx_range(&c, &self.dom.global_lo, &self.dom.global_up);
                    let cost = c.iter().filter(|e| p.cost[e.0] != 0.0).count();
                    let head: Vec<(usize, f64, f64, f64)> = c.iter().take(4).map(|e| (e.0, e.1, self.dom.global_lo[e.0], self.dom.global_up[e.0])).collect();
                    out.push((d, format!("BRD {} src {j} rank {rank:?}/{} depth {d:.5} len {} max {} costed {cost} v {v:.6} frac {} range {gl} {gu} key {:x} {head:?}", self.nodes, cols.len(), c.len(), self.node_maxlen(), is_frac(v, a), fp(&c))));
                }
                out.sort_by(|a, b| b.0.total_cmp(&a.0));
                out.iter().take(25).for_each(|e| eprintln!("{}", e.1));
            }
            let mut deep: Vec<(f64, BranchExpr)> = Vec::new();
            for &(j, v, _) in cols.iter().take(if wide { usize::MAX } else { la }) {
                let Some(&s) = pos.get(&j) else { continue };
                let w = self.lp.basis_inverse_row_sparse(s);
                self.tab_row(&mut t, &w, &[], j);
                if let Some(c) = self.disj_of(&t, j, v - v.floor()) {
                    let d = if wide { self.disj_norm(&t, v - v.floor()) } else { 0.0 };
                    deep.push((d, BranchExpr { c, rest: Vec::new(), rest_at: f64::INFINITY, kind: 2 }));
                }
            }
            deep.sort_by(|a, b| a.0.total_cmp(&b.0));
            made.extend(deep.into_iter().take(la).map(|e| e.1));
        }
        count(13, made.len() as u64);
        if let Some(f) = env_str!("ENOMOTO_MIP_BRROW_DUMP").filter(|_| self.nodes == 0 || self.nodes.is_power_of_two()) {
            self.brx_dump(f, &x, &made);
        }
        // 点数
        let gap = self.prune_limit() - node_obj;
        let gap = if gap.is_finite() && gap > 0.0 { gap } else { 1e20 };
        let none = n + m + self.brx.ex.len();
        self.pc.grow_to((none + 1).next_power_of_two().max(none + 1));
        let mut bs = None;
        let mut seen: HashSet<u64> = HashSet::default();
        let mut sc: Vec<Scored> = Vec::new();
        for e in made {
            let key = fp(&e.c);
            // 同じ列の x と 1 − x を両方含むクリークは使わない
            if e.c.len() < 2 || e.c.windows(2).any(|w| w[0].0 == w[1].0) || !seen.insert(key) {
                continue;
            }
            let (v, s) = e.c.iter().fold((0.0, 0.0), |(v, s), &(j, a)| (v + a * x[j], s + a.abs()));
            let (gl, gu) = Self::brx_range(&e.c, &self.dom.global_lo, &self.dom.global_up);
            // 両側とも無限の行は LP で縛れない (`set_row_node`)
            if !is_frac(v, s) || !(gl.is_finite() || gu.is_finite()) {
                continue;
            }
            let old = self.brx.by_key.get(&key).and_then(|l| l.iter().copied().find(|&k| self.brx.ex[k].c == e.c));
            let j = old.map_or(none, |k| n + m + k);
            let (l, h) = old.map_or((f64::NEG_INFINITY, f64::INFINITY), |_| self.dom.bounds_of(j));
            if v.floor() < l || v.ceil() > h {
                continue;
            }
            let u = match self.brx.ex_pen.get(&key) {
                Some(&u) => u,
                None => {
                    if bs.is_none() {
                        bs = self.lp.basis_solver();
                    }
                    let b = bs.as_mut()?;
                    let mut c = vec![0.0; mr];
                    for &(j, a) in &e.c {
                        if let Some(&s) = pos.get(&j) {
                            c[s] = a;
                        }
                    }
                    b.btran(&mut c);
                    let w: Vec<(usize, f64)> = c.into_iter().enumerate().filter(|e| e.1 != 0.0).collect();
                    let u = self.tab_row(&mut t, &w, &e.c, usize::MAX);
                    count(5, 1);
                    self.brx.v.cost += 1;
                    self.brx.ex_pen.insert(key, u);
                    u
                }
            };
            let f = v - v.floor();
            let u = [u[0].min(gap / f.max(1e-6)), u[1].min(gap / (1.0 - f).max(1e-6))];
            let score = self.brrow_score(j, f, u);
            sc.push((score, v, u, old, key, e));
        }
        if has('g') && self.nodes <= 1 {
            let mut o: Vec<(f64, String)> = sc.iter().map(|e| (e.0, format!("BRS {} kind {} len {} v {:.6} score {:.4e} pen {:.4e} {:.4e} key {:x}", self.nodes, e.5.kind, e.5.c.len(), e.1, e.0, e.2[0], e.2[1], e.4))).collect();
            o.sort_by(|a, b| b.0.total_cmp(&a.0));
            o.iter().enumerate().filter(|(i, e)| *i < 25 || e.1.contains("kind 2")).for_each(|(i, e)| eprintln!("{} rank {i}/{}", e.1, o.len()));
        }
        Some(sc)
    }

    /// 診断 `ENOMOTO_MIP_BRROW_DUMP=ファイル`: 刻みの数え上げ (analysis/brrow_20270101/tick.py) のため、整数列だけの行 (1 回目だけ) と、
    /// 節 1・2・4・8… での大域で固定の列・LP 解・作った式を書き足す
    fn brx_dump(&self, f: &str, x: &[f64], made: &[BranchExpr]) {
        use std::io::Write;
        let p = self.p;
        let Ok(mut o) = std::fs::OpenOptions::new().create(true).append(true).open(f) else { return };
        let terms = |c: &[(usize, f64)]| c.iter().map(|e| format!("{} {}", e.0, e.1)).collect::<Vec<_>>().join(" ");
        let mut s = String::new();
        if o.metadata().is_ok_and(|m| m.len() == 0) {
            for (i, r) in p.rows.iter().enumerate().filter(|(_, r)| !r.is_empty() && r.iter().all(|e| p.is_int[e.0])) {
                s += &format!("R {} {} {}\n", p.row_lo[i], p.row_up[i], terms(r));
            }
        }
        let (gl, gu) = (&self.dom.global_lo, &self.dom.global_up);
        let fixed: Vec<(usize, f64)> = (0..p.n).filter(|&j| p.is_int[j] && gl[j] == gu[j]).map(|j| (j, gl[j])).collect();
        let pt: Vec<(usize, f64)> = (0..p.n).filter(|&j| p.is_int[j] && x[j] != 0.0).map(|j| (j, x[j])).collect();
        s += &format!("N {}\nF {}\nX {}\n", self.nodes, terms(&fixed), terms(&pt));
        for e in made {
            s += &format!("E {} {}\n", e.kind, terms(&e.c));
        }
        s += "END\n";
        let _ = o.write_all(s.as_bytes());
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn units_are_exact() {
        assert_eq!(unit(&[(0, 6.0), (1, -9.0), (2, 15.0)]), Some(3.0));
        assert_eq!(unit(&[(0, 0.5), (1, 1.25)]), Some(0.25));
        assert_eq!(unit(&[(0, 1.0), (1, 1.0)]), Some(1.0));
        // 0.1 は 2 の冪倍では整数の範囲に収まらない
        assert_eq!(unit(&[(0, 0.1), (1, 0.2)]), None);
    }
}
