//! 試作 `ENOMOTO_MIP_PSPLIT` (既定は切、記録は analysis/reform_20261229/3_psplit): 大 M で切り替える「どれか 1 つの条件を守る」離接を、列の組に分けた
//! 凸包 (P-split、arXiv 2202.05198 の考え方) で強くする。列は増やさず、拡張した空間の双対から元の列だけのカットを作る。
//!
//! - 離接 ([`detect`]): ちょうど 1 つが 1 になる 0-1 の式 z_k (`y` と `1 − y`、`Σ z = 1` の列、`Σ z ≤ 1` の列と `1 − Σ z`)。z_k = 1 を代入した行の
//!   残りが箱で冗長でなければ場合 k の条件 `a x ≤ b_k` とし、同じ列でつながる条件を 1 つの塊にする。2 行以上・2 つ以上の場合にまたがる塊だけを使う。
//! - カット: どんな λ でも `λx ≤ Σ_k h_k z_k` (h_k は場合 k の条件と箱の上の λx の上からの押さえ)。z_k = 1 の解は場合 k の条件を満たすので正しい。
//!   h_k は μ ≥ 0 の弱双対 `Σ μ_r b_rk + Σ_j max_箱 (λ_j − Σ μ_r a_rj) x_j` で押さえるので、分離の LP の誤差は正しさに入らない。
//! - λ の選び方 ([`Disj::separate`]): 今の点を場合ごとの写しの和に分ける小さい LP (はみ出しの和を最小にする) の双対。列を P 組に分け、行の部分和ごとに
//!   写しを 1 本持つ。P = 1 は締めた大 M と同じ、P = 列の数で凸包。
//!
//! - 2 つの作り方: 最初の分離で拡張の LP 全体を 1 回解いて双対からまとめて作る ([`whole_cuts`]、既定の形) と、毎回今の点を離接ごとに切る (`l`)。
//!   1 つの離接だけを切っても目的が動かない問題 (traininstance) があるので、まとめて作る方が強い。
//!
//! 値の文字: `1` (P を 2 から倍にして一番高い値のもの)、`2`・`4`・`8` (P を固定)、`n` (凸包)。`b` は 0-1 列だけの塊も使う。`l` は離接ごとの分離も使う
//! (`t` は木の中でも)。

use super::cuts::RawCut;
use super::lp::{Basis, LpStatus, SolveLimits, VarStatus};
use super::problem::MipProblem;
use crate::fixhash::HashMap;
use crate::simplex::mip_lp::TwoStageLp;

const INF: f64 = f64::INFINITY;

pub(crate) fn has(c: char) -> bool {
    env_str!("ENOMOTO_MIP_PSPLIT").is_some_and(|v| v != "0" && v != "off" && v.contains(c))
}

/// `ENOMOTO_MIP_PSPLIT_AT`: 根でまとめて作るカットを足す場所。`f` = 根のカットのループの前、`e` = 後、`fe` = 前と後 (どちらも、後で LP の値が
/// 上がったらループに 1 度戻す)。空ならループの中 (はじめの形)
pub(crate) fn at(c: char) -> bool {
    env_str!("ENOMOTO_MIP_PSPLIT_AT").is_some_and(|v| v.contains(c))
}

pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_PSPLIT").is_some_and(|v| v != "0" && v != "off")
}

/// 1 つの塊。場合 0..g.len() は `z = 列` (`neg` なら `1 − 列`)、`rest` なら最後に `1 − Σ z` の場合が付く
#[derive(Clone)]
pub(crate) struct Disj {
    g: Vec<usize>,
    /// 前処理は等式 `y + z = 1` のどちらの列を残すかを並びで決めるので、組の行 `Σ z = 1` の一部が `1 − y` に置き換わっていることがある
    neg: Vec<bool>,
    rest: bool,
    /// 条件に出る列
    cols: Vec<usize>,
    /// 条件の左辺 (列は `cols` の番号)
    rows: Vec<Vec<(usize, f64)>>,
    /// 条件のある場合: (場合の番号, [(行, 右辺)])
    cases: Vec<(usize, Vec<(usize, f64)>)>,
    /// 条件のない場合
    free: Vec<usize>,
    /// 組の数 (0 は列の数)
    parts: usize,
    /// 続けて切れなかった回数と、次に試す回
    miss: u32,
    next: u32,
}

/// `ENOMOTO_MIP_PSPLIT_TREE` = K (既定は切): 木の節の LP を K 個解くごとに 1 回、節の境界の下で拡張の LP を解き、大域で正しい離接のカットを足す。
/// 写しの範囲と h_k には大域の境界だけを使うので、出るカットは木のどこでも正しい (README 9〜10 節)。
/// `a` なら間隔を成果 ÷ 手間で決める ([`Tree::due`]、`None`)
pub(crate) fn tree_every() -> Option<Option<u64>> {
    match env_str!("ENOMOTO_MIP_PSPLIT_TREE") {
        Some("a") => Some(None),
        v => v.and_then(|v| v.parse().ok()).filter(|&k| k > 0).map(Some),
    }
}

#[derive(Clone, Default)]
pub(crate) struct Tree {
    /// 元の行に、木で最初に呼んだときの LP のカットの行を足した問題
    q: Option<Box<MipProblem>>,
    warm: Option<(usize, Basis)>,
    /// 最後に作ったカットと、作った節 (その節の中で、破れるものがなくなるまで足す)
    last: Vec<RawCut>,
    pub node: Option<u64>,
    /// 前に解いてからの節の数
    pub since: u64,
    /// 木を始めたときの手間
    base: Option<f64>,
    /// 前に解いたときの木の手間 (拡張の LP を除く) と、1 回の手間の見積もり
    at: f64,
    cost: f64,
    /// 根の拡張の LP が手間切れだった: 木で解けるまでは、節でなく大域の境界で解く (traininstance2: 下界の大半は根のカットで上がる)
    pub redo_root: bool,
    /// 解けた回の数と手間
    fin: (u64, f64),
    /// 木で作ったカットの鍵 (プールから戻った行も同じ鍵になる) と、それが効いて閉じた節の数
    pub keys: crate::fixhash::HashSet<u64>,
    pub won: u64,
    /// 見た節の数
    seen: u64,
    /// 拡張の LP の回数・手間・閉じる値に届いた回数・作ったカット・LP に足した行
    pub stat: (u64, f64, u64, u64, u64),
}

impl Tree {
    /// `a` の決め方。次の拡張の LP を解いてよければ、その予算 (手間) を返す。手間は木に入ってからの、拡張の LP を除いたもの (`work`) と比べる。
    /// - 返した手間: 木のカットが (LP の重みで) 効いて閉じた節 1 つにつき、少なくとも子 2 つの手間が省けたとみなす (低めの見積もり)。
    /// - 使った手間の合計を返し終えていれば、前の回から 1 回分の手間だけ木を進めるごとに解く (手間の半分を超えない)。
    /// - 返せていなければ、使った分と次の 1 回分が木の手間の 1 割 (木の分離の上限 `ENOMOTO_T_MIP_TREE_SEP_TIME_FRAC` と同じ割合) に収まり、
    ///   前の回から木の手間が倍になったところで試し直す。締め出しはしない。
    pub(crate) fn due(&mut self, every: Option<u64>) -> Option<f64> {
        self.since += 1;
        self.seen += 1;
        let now = crate::ticks::total();
        let base = *self.base.get_or_insert(now);
        if let Some(k) = every {
            return (self.since >= k).then_some(now);
        }
        let work = now - base - self.stat.1;
        let own = tunable!("ENOMOTO_T_MIP_TREE_SEP_TIME_FRAC", 0.1, f64) * work;
        let back = 2.0 * self.won as f64 * work / self.seen as f64 - self.stat.1;
        let paid = self.stat.0 > 0 && back >= 0.0;
        if paid {
            (work - self.at >= self.cost).then_some((own + back).max(self.cost))
        } else {
            (own - self.stat.1 >= self.cost && work >= 2.0 * self.at).then_some(own - self.stat.1)
        }
    }

    /// 根の拡張の LP の手間 (`done` なら解けた)。木の 1 回目の手間の見積もりにする
    pub(crate) fn root_cost(&mut self, k: f64, done: bool) {
        self.cost = if done { k } else { 2.0 * k };
        self.redo_root = !done;
    }

    pub(crate) fn start(&mut self, q: impl FnOnce() -> MipProblem) {
        if self.q.is_none() {
            self.q = Some(Box::new(q()));
        }
    }

    /// 節の境界 `xb` の下で拡張の LP を解く
    #[allow(clippy::too_many_arguments)]
    pub(crate) fn solve(&mut self, ds: &[Disj], xb: (&[f64], &[f64]), lo: &[f64], up: &[f64], cutoff: f64, budget: f64, root: Option<(&MipProblem, Option<&Basis>)>, deadline: Option<std::time::Instant>) {
        let k0 = crate::ticks::total();
        let r = match root {
            // 根のやり直し: 根の段と同じ LP (元の行だけ、根の LP の基底から)
            Some((p, b)) => whole(p, ds, 0, xb, lo, up, cutoff, budget, b, &mut None, deadline),
            None => whole(self.q.as_ref().unwrap(), ds, 0, xb, lo, up, cutoff, budget, None, &mut self.warm, deadline),
        };
        let k = crate::ticks::total() - k0;
        self.stat.0 += 1;
        self.stat.1 += k;
        self.at = crate::ticks::total() - self.base.unwrap_or(0.0) - self.stat.1;
        self.last.clear();
        if let Some((v, c)) = r {
            self.stat.2 += (v >= cutoff) as u64;
            self.stat.3 += c.len() as u64;
            self.last = c;
            self.redo_root = false;
            self.fin.0 += 1;
            self.fin.1 += k;
            self.cost = self.fin.1 / self.fin.0 as f64;
        } else {
            // 解き切れなければ、次は倍の予算が要るとみる
            self.cost = 2.0 * k.max(budget);
        }
    }

    pub(crate) fn last(&self) -> &[RawCut] {
        &self.last
    }
}

/// 分離器の状態 (問題ごとに 1 つ)
#[derive(Clone)]
pub(crate) struct State {
    pub ds: Vec<Disj>,
    /// まとめて作る形を済ませたか
    pub done: bool,
    /// まとめて作る形を次に試す手間 (手間切れで終わったら、求解の手間が倍になったところでもう一度)
    pub next_work: f64,
    /// まとめて作る形に使った、根のカットの上限の時計の分。手間の予算を別に持つので、上限の起点をその分だけずらす (ずらしたら 0 に戻す)
    pub cap_used: f64,
    /// まとめて作ったカット。カットの選び方の比べの中で作ると、負けた側と一緒に LP から消える (b1c1s1 の種 3) ので、取っておいて今の点を切るものを出し直す
    pub kept: Vec<RawCut>,
    /// 手間切れで終わった拡張の LP の (P, 基底)。次はここから続ける
    warm: Option<(usize, Basis)>,
    /// 根のカットのループの前の、元の行だけの LP の基底 (`ENOMOTO_MIP_PSPLIT_AT` の `e` で拡張の LP の始めに使う)
    pub root: Option<Basis>,
    /// 根のカットのループを始めたときの、求解の始めからの手間。拡張の LP の予算はこれを基準にし、ループの手間は入れない (0 なら今の手間)
    pub base: f64,
    /// 木の形 (`ENOMOTO_MIP_PSPLIT_TREE`)
    pub tree: Tree,
    call: u32,
    /// 分離の回数・解いた LP・カット・秒
    pub stat: (u32, u64, u64, f64),
}

fn find(p: &mut [u32], mut a: usize) -> usize {
    while p[a] as usize != a {
        p[a] = p[p[a] as usize];
        a = p[a] as usize;
    }
    a
}

/// 離接を探す
pub(crate) fn detect(p: &MipProblem) -> State {
    let bin = |j: usize| p.is_int[j] && p.col_lo[j] == 0.0 && p.col_up[j] == 1.0;
    let fixed = |j: usize| p.col_lo[j] == p.col_up[j];
    let all = has('b');
    // 行の側ごと (0: ≤ row_up、1: ≥ row_lo を符号を変えたもの) の最大の活動量 (有限の分, 無限の項の数)。0-1 でない列があるか
    let mut act = vec![[(0.0f64, 0u32); 2]; p.m];
    let mut mixed = vec![false; p.m];
    let top = |j: usize, a: f64| if a > 0.0 { a * p.col_up[j] } else { a * p.col_lo[j] };
    for i in 0..p.m {
        for &(j, a) in p.rows[i].iter() {
            mixed[i] |= !bin(j) && !fixed(j);
            for (s, t) in [top(j, a), top(j, -a)].into_iter().enumerate() {
                if t.is_finite() { act[i][s].0 += t } else { act[i][s].1 += 1 }
            }
        }
    }
    // 組 (行, 列, 列が 1 − z か, 等式か)
    #[allow(clippy::type_complexity)]
    let mut groups: Vec<(usize, Vec<usize>, Vec<bool>, bool)> = Vec::new();
    let mut in_eq = vec![false; p.n];
    for i in 0..p.m {
        let r = &p.rows[i];
        if r.len() < 2 || !r.iter().all(|&(j, a)| a.abs() == r[0].1.abs() && bin(j)) {
            continue;
        }
        // 側ごとに `Σ ±c y ≤ u` と読み、負の項を c (z − 1) と書き直すと `Σ z ≤ u / c + 負の項の数`。右辺がちょうど 1 のものが組
        for (sg, u) in [(1.0, p.row_up[i]), (-1.0, -p.row_lo[i])] {
            let neg: Vec<bool> = r.iter().map(|e| sg * e.1 < 0.0).collect();
            if u == r[0].1.abs() * (1.0 - neg.iter().filter(|&&v| v).count() as f64) {
                let eq = p.row_lo[i] == p.row_up[i];
                r.iter().for_each(|&(j, _)| in_eq[j] |= eq);
                groups.push((i, r.iter().map(|e| e.0).collect(), neg, eq));
                break;
            }
        }
    }
    groups.extend((0..p.n).filter(|&j| bin(j) && !in_eq[j]).map(|j| (usize::MAX, vec![j], vec![false], false)));
    let mut out = Vec::new();
    let mut pos = vec![u32::MAX; p.n];
    let mut par: Vec<u32> = (0..p.n as u32).collect();
    for (own, g, neg, eq) in groups {
        let nk = g.len() + usize::from(!eq);
        // 触る行: 行 → 組の列の (場合, 係数)
        let mut hit: std::collections::BTreeMap<usize, Vec<(usize, f64)>> = Default::default();
        for (k, &j) in g.iter().enumerate() {
            for &(i, a) in p.cols[j].iter().filter(|e| e.0 != own && (all || mixed[e.0])) {
                hit.entry(i).or_default().push((k, a));
            }
        }
        // 残りの最大の活動量で冗長でない場合を選ぶ。行を開くのは、2 つ以上の場合に条件があるときだけ
        let mut cand: Vec<(usize, f64, Vec<(usize, f64)>)> = Vec::new();
        let mut kset = std::collections::BTreeSet::new();
        for (&i, zs) in &hit {
            if p.rows[i].len() == zs.len() {
                continue;
            }
            for (s, sg, b) in [(0, 1.0, p.row_up[i]), (1, -1.0, -p.row_lo[i])] {
                if !b.is_finite() {
                    continue;
                }
                let hi = if act[i][s].1 > 0 { INF } else { act[i][s].0 - zs.iter().map(|e| (sg * e.1).max(0.0)).sum::<f64>() };
                // z_k = 1 のとき、1 − z の列は k のほかが全部 1
                let mut base = b;
                if zs.iter().any(|e| neg[e.0]) {
                    zs.iter().filter(|e| neg[e.0]).for_each(|e| base -= sg * e.1);
                    if b.fract() != 0.0 || zs.iter().any(|e| e.1.fract() != 0.0) {
                        // 整数でない和は丸めの分だけ右辺を緩める
                        base += f64::EPSILON * (zs.len() + 2) as f64 * (b.abs() + zs.iter().map(|e| e.1.abs()).sum::<f64>());
                    }
                }
                let mut rhs = vec![base; nk];
                zs.iter().for_each(|&(k, a)| rhs[k] -= if neg[k] { -sg * a } else { sg * a });
                let cs: Vec<(usize, f64)> = rhs.iter().copied().enumerate().filter(|&(_, r)| hi > r + 1e-6 * (1.0 + r.abs())).collect();
                if cs.is_empty() || (cs.len() == nk && cs.iter().all(|c| c.1 == cs[0].1)) {
                    continue;
                }
                kset.extend(cs.iter().map(|c| c.0));
                cand.push((i, sg, cs));
            }
        }
        if cand.len() < 2 || kset.len() < 2 {
            continue;
        }
        g.iter().enumerate().for_each(|(k, &j)| pos[j] = k as u32);
        let rows: Vec<Vec<(usize, f64)>> = cand.iter().map(|c| p.rows[c.0].iter().filter(|e| pos[e.0] == u32::MAX).map(|&(j, a)| (j, c.1 * a)).collect()).collect();
        g.iter().for_each(|&j| pos[j] = u32::MAX);
        for r in &rows {
            let a = find(&mut par, r[0].0);
            for e in &r[1..] {
                let b = find(&mut par, e.0);
                par[b] = a as u32;
            }
        }
        let mut comp: std::collections::BTreeMap<usize, Vec<usize>> = Default::default();
        for (q, r) in rows.iter().enumerate() {
            comp.entry(find(&mut par, r[0].0)).or_default().push(q);
        }
        for qs in comp.values() {
            let mut cases: std::collections::BTreeMap<usize, Vec<(usize, f64)>> = Default::default();
            let mut ix: HashMap<usize, usize> = HashMap::default();
            let mut cols = Vec::new();
            // 列が出る行の数と、場合の番号 (2 つ以上なら usize::MAX)
            let mut seen: Vec<(u32, usize)> = Vec::new();
            let mut rs = Vec::new();
            for (t, &q) in qs.iter().enumerate() {
                let kc = if cand[q].2.len() == 1 { cand[q].2[0].0 } else { usize::MAX };
                rs.push(rows[q].iter().map(|&(j, a)| {
                    let v = *ix.entry(j).or_insert_with(|| { cols.push(j); seen.push((0, kc)); cols.len() - 1 });
                    seen[v].0 += 1;
                    if seen[v].1 != kc { seen[v].1 = usize::MAX }
                    (v, a)
                }).collect::<Vec<_>>());
                for &(k, b) in &cand[q].2 {
                    cases.entry(k).or_default().push((t, b));
                }
            }
            if qs.len() < 2 || cases.len() < 2 || !seen.iter().zip(&cols).any(|(s, &j)| s.0 > 1 && s.1 == usize::MAX && (all || !bin(j))) {
                continue;
            }
            let free = (0..nk).filter(|k| !cases.contains_key(k)).collect();
            let parts = if has('n') { 0 } else if has('4') { 4 } else if has('8') { 8 } else { 2 };
            out.push(Disj { g: g.clone(), neg: neg.clone(), rest: !eq, cols, rows: rs, cases: cases.into_iter().collect(), free, parts, miss: 0, next: 0 });
        }
        for r in &rows {
            r.iter().for_each(|e| par[e.0] = e.0 as u32);
        }
    }
    State { ds: out, done: false, next_work: 0.0, cap_used: 0.0, kept: Vec::new(), warm: None, root: None, base: 0.0, tree: Tree::default(), call: 0, stat: (0, 0, 0, 0.0) }
}

/// `max { c x : a x ≤ b (μ), 箱 }` の弱双対 `μ b + Σ_j max_箱 (c_j − μ a_j) x_j` を最小にする μ ≥ 0。`a` は (列, 係数)。箱が無限の列は、残りがその側で
/// 0 以下でなければ押さえられないので、μ の範囲にする。範囲が空なら `None`
fn best_mu(c: &[f64], a: &[(usize, f64)], b: f64, lo: &[f64], up: &[f64]) -> Option<f64> {
    let (mut dl, mut du) = (0.0f64, INF);
    for &(j, v) in a {
        // c − μ v ≤ 0 (上が無限)、≥ 0 (下が無限)
        let t = c[j] / v;
        if up[j] == INF { if v > 0.0 { dl = dl.max(t) } else { du = du.min(t) } }
        if lo[j] == -INF { if v > 0.0 { du = du.min(t) } else { dl = dl.max(t) } }
    }
    if dl > du {
        return None;
    }
    let mut slope = b;
    let mut bp: Vec<(f64, f64)> = Vec::new();
    for &(j, v) in a {
        let t = c[j] / v;
        // μ が dl を少し越えたときの残りの符号
        let r = if t > dl { v > 0.0 } else { v < 0.0 };
        let x = if r { up[j] } else { lo[j] };
        slope -= v * x;
        if t > dl {
            bp.push((t, (v * (up[j] - lo[j])).abs()));
        }
    }
    if slope.is_nan() || slope >= 0.0 {
        return Some(dl);
    }
    bp.sort_unstable_by(|p, q| p.0.total_cmp(&q.0));
    for (t, d) in bp {
        slope += d;
        if t >= du || slope >= 0.0 {
            return Some(t.min(du));
        }
    }
    // 傾きが負のまま: 条件と箱が両立しない (どんな値でも押さえになる)。範囲の終わりで止める
    Some(if du.is_finite() { du } else { dl })
}

impl Disj {
    /// 場合 `k` の z の値
    fn z(&self, k: usize, x: &[f64]) -> f64 {
        let v = |k: usize| if self.neg[k] { 1.0 - x[self.g[k]] } else { x[self.g[k]] };
        if k < self.g.len() { v(k) } else { 1.0 - (0..self.g.len()).map(v).sum::<f64>() }
    }

    /// 場合の条件 `cs` と箱の上の `c x` の、上からの押さえ。μ は座標ごとに最小にする (始めは `mu`)
    fn support(&self, c: &[f64], cs: &[(usize, f64)], mu: &mut [f64], lo: &[f64], up: &[f64]) -> f64 {
        let mut r: Vec<f64> = c.to_vec();
        for (m, &(q, _)) in mu.iter().zip(cs) {
            self.rows[q].iter().for_each(|&(j, a)| r[j] -= m * a);
        }
        let val = |mu: &[f64]| -> f64 {
            // 丸めの誤差を溜めないように、最初から作り直して押さえる
            let mut r: Vec<f64> = c.to_vec();
            let (mut s, mut e) = (0.0f64, 0.0f64);
            for (m, &(q, b)) in mu.iter().zip(cs).filter(|t| *t.0 > 0.0) {
                self.rows[q].iter().for_each(|&(j, a)| r[j] = (-m).mul_add(a, r[j]));
                s += m * b;
                e += (m * b).abs();
            }
            for (j, &v) in r.iter().enumerate().filter(|t| *t.1 != 0.0) {
                let t = v * if v > 0.0 { up[j] } else { lo[j] };
                s += t;
                e += t.abs();
            }
            if e.is_finite() { s + 1e-12 * e } else { INF }
        };
        let mut best = val(mu);
        for _ in 0..if cs.len() > 1 { 2 * cs.len() } else { 1 } {
            let mut moved = false;
            for t in 0..cs.len() {
                let (q, b) = cs[t];
                let old = mu[t];
                self.rows[q].iter().for_each(|&(j, a)| r[j] += old * a);
                let new = best_mu(&r, &self.rows[q], b, lo, up).unwrap_or(old);
                mu[t] = new;
                let v = if new == old { best } else { val(mu) };
                if v < best {
                    moved |= v < best - 1e-9 * (1.0 + best.abs()) || best == INF;
                    best = v;
                } else {
                    mu[t] = old;
                }
                self.rows[q].iter().for_each(|&(j, a)| r[j] -= mu[t] * a);
            }
            if !moved {
                break;
            }
        }
        best
    }

    /// 部分和の表: 列を `p` 組に分けたときの向きと、行ごとの (向き, 倍率)
    #[allow(clippy::type_complexity)]
    fn dirs(&self, p: usize) -> (Vec<Vec<(usize, f64)>>, Vec<Vec<(usize, f64)>>) {
        let nc = self.cols.len();
        // 部分和 (行の組ごと。比例するものは 1 つにまとめる)
        let mut dirs: Vec<Vec<(usize, f64)>> = Vec::new();
        let mut key: HashMap<Vec<(usize, u64)>, usize> = HashMap::default();
        let mut use_: Vec<Vec<(usize, f64)>> = Vec::with_capacity(self.rows.len());
        for r in &self.rows {
            let mut by: Vec<(usize, usize, f64)> = r.iter().map(|&(j, a)| (j * p / nc, j, a)).collect();
            by.sort_unstable_by_key(|e| (e.0, e.1));
            let mut u = Vec::new();
            for g in by.chunk_by(|a, b| a.0 == b.0) {
                let s = g[0].2;
                let d: Vec<(usize, f64)> = g.iter().map(|e| (e.1, e.2 / s)).collect();
                let k: Vec<(usize, u64)> = d.iter().map(|e| (e.0, e.1.to_bits())).collect();
                let e = *key.entry(k).or_insert_with(|| { dirs.push(d); dirs.len() - 1 });
                u.push((e, s));
            }
            use_.push(u);
        }
        (dirs, use_)
    }

    /// つなぎの行の双対 `yl` (向きごと) と、条件の行の双対 `yc` (場合・条件の順) からカット `coefs x ≤ h0` を作る。双対は μ の出発点に使うだけで、
    /// 正しさは [`Self::support`] の押さえが持つ
    #[allow(clippy::type_complexity)]
    fn from_duals(&self, dirs: &[Vec<(usize, f64)>], yl: &[f64], yc: &[f64], lo: &[f64], up: &[f64]) -> Option<(Vec<(usize, f64)>, f64)> {
        let nc = self.cols.len();
        // λ を列の上に戻し、2 の冪の刻みに丸める (箱が無限の列で、残りがちょうど 0 になるように)
        let snap = |v: f64, g: f64| (v / g).round() * g;
        let mx = yl.iter().fold(0.0f64, |m, v| m.max(v.abs()));
        if !(mx > 0.0 && mx.is_finite()) {
            return None;
        }
        let g = 2f64.powi(mx.log2().floor() as i32 - 24);
        let mut lam = vec![0.0; nc];
        for (d, &v) in dirs.iter().zip(yl) {
            d.iter().for_each(|&(j, a)| lam[j] += snap(v, g) * a);
        }
        // 場合ごとの押さえ
        let nk = self.g.len() + usize::from(self.rest);
        let mut h = vec![INF; nk];
        let mut q = 0;
        for cs in &self.cases {
            let mut mu: Vec<f64> = (0..cs.1.len()).map(|t| snap((-yc[q + t]).max(0.0), g)).collect();
            q += cs.1.len();
            h[cs.0] = self.support(&lam, &cs.1, &mut mu, lo, up);
        }
        if !self.free.is_empty() {
            let v = self.support(&lam, &[], &mut [], lo, up);
            self.free.iter().for_each(|&k| h[k] = v);
        }
        if h.iter().any(|v| !v.is_finite()) {
            return None;
        }
        // λx ≤ Σ h_k z_k。`1 − Σ g` の場合の h は定数と列の係数に分ける
        let h0 = if self.rest { h[self.g.len()] } else { h.iter().copied().sum::<f64>() / nk as f64 };
        let mut coefs: Vec<(usize, f64)> = self.cols.iter().zip(&lam).map(|(&j, &v)| (j, v)).collect();
        // Σ g = 1 の組では Σ h_k z_k = h0 + Σ (h_k − h0) z_k と書いて係数を小さくする
        coefs.extend(self.g.iter().zip(&h).zip(&self.neg).map(|((&j, &v), &n)| (j, if n { v - h0 } else { h0 - v })));
        // 1 − y の項 (h_k − h0)(1 − y) の定数を右辺へ (丸めの分だけ緩める)
        let (add, abs) = h.iter().zip(&self.neg).filter(|e| *e.1).fold((0.0f64, 0.0f64), |(s, e), (&v, _)| (s + (v - h0), e + (v - h0).abs()));
        let h0 = h0 + add + 1e-14 * abs;
        // 丸めの残りの小さい係数は、箱の上のその項の最小を右辺から引いて落とす (Σ c x ≤ h なら、落とした残りは ≤ h − min c_j x_j)
        let big = coefs.iter().fold(0.0f64, |m, e| m.max(e.1.abs()));
        let mut h0 = h0;
        let nx = self.cols.len();
        let mut t = 0;
        coefs.retain(|e| {
            let (l, u) = if t < nx { (lo[t], up[t]) } else { (0.0, 1.0) };
            t += 1;
            if e.1 == 0.0 {
                return false;
            }
            let m = e.1 * if e.1 > 0.0 { l } else { u };
            if e.1.abs() > 1e-9 * big || !m.is_finite() {
                return true;
            }
            h0 -= m;
            false
        });
        if coefs.is_empty() {
            return None;
        }
        coefs.sort_unstable_by_key(|e| e.0);
        Some((coefs, h0))
    }

    /// 点 `x` を切るカットを 1 本作る。`parts` は組の数。返り値の 2 つ目は組の数がもう列の数に届いているか
    fn separate(&self, parts: usize, glo: &[f64], gup: &[f64], x: &[f64], lps: &mut u64) -> Option<RawCut> {
        let nc = self.cols.len();
        let p = if parts == 0 { nc } else { parts.min(nc) };
        let zc: Vec<f64> = self.cases.iter().map(|c| self.z(c.0, x).max(0.0)).collect();
        let zf: f64 = self.free.iter().map(|&k| self.z(k, x).max(0.0)).sum();
        let tot = zf + zc.iter().sum::<f64>();
        // 1 つの場合が 1 なら、点はその場合の条件を満たしている (元の行が LP にある)
        if tot <= 0.0 || zc.iter().fold(zf, |m, &v| m.max(v)) >= tot - 1e-6 {
            return None;
        }
        let lo: Vec<f64> = self.cols.iter().map(|&j| glo[j]).collect();
        let up: Vec<f64> = self.cols.iter().map(|&j| gup[j]).collect();
        let (dirs, use_) = self.dirs(p);
        // 分ける LP: 写し w (部分和 e・場合 c)、はみ出し s±。Σ_c w + s⁺ − s⁻ = α_e(x*)、場合の条件 Σ w ≤ b z*、最小化 Σ (s⁺ + s⁻) / 幅
        let ne = dirs.len();
        let (mut cl, mut cu, mut cc) = (Vec::new(), Vec::new(), Vec::new());
        let mut rows: Vec<Vec<(usize, f64)>> = vec![Vec::new(); ne];
        let (mut rl, mut ru) = (Vec::new(), Vec::new());
        let mut wide = Vec::new();
        let mut left = Vec::new();
        for (e, d) in dirs.iter().enumerate() {
            let (mut l, mut u, mut v) = (0.0, 0.0, 0.0);
            for &(j, a) in d {
                l += a * if a > 0.0 { lo[j] } else { up[j] };
                u += a * if a > 0.0 { up[j] } else { lo[j] };
                v += a * x[self.cols[j]];
            }
            wide.push((l, u));
            left.push(zf + zc.iter().sum::<f64>());
            let w = if (u - l).is_finite() { (u - l).max(1e-9) } else { 1.0 + v.abs() };
            for s in [1.0, -1.0] {
                rows[e].push((cl.len(), s));
                cl.push(0.0);
                cu.push(INF);
                cc.push(1.0 / w);
            }
            rl.push(v);
            ru.push(v);
        }
        let bnd = |b: f64, z: f64| if b.is_finite() { b * z } else { b };
        for (c, cs) in self.cases.iter().enumerate() {
            let mut at: HashMap<usize, usize> = HashMap::default();
            for &(q, b) in &cs.1 {
                let mut r = Vec::new();
                for &(e, s) in &use_[q] {
                    let v = *at.entry(e).or_insert_with(|| {
                        rows[e].push((cl.len(), 1.0));
                        cl.push(bnd(wide[e].0, zc[c]));
                        cu.push(bnd(wide[e].1, zc[c]));
                        cc.push(0.0);
                        left[e] -= zc[c];
                        cl.len() - 1
                    });
                    r.push((v, s));
                }
                r.sort_unstable_by_key(|e| e.0);
                rows.push(r);
                rl.push(-INF);
                ru.push(b * zc[c]);
            }
        }
        for e in 0..ne {
            let z = left[e].max(0.0);
            rows[e].push((cl.len(), 1.0));
            cl.push(bnd(wide[e].0, z));
            cu.push(bnd(wide[e].1, z));
            cc.push(0.0);
        }
        *lps += 1;
        let mut lp = TwoStageLp::new(&cl, &cu, &cc, &rows, &rl, &ru);
        if lp.solve(&SolveLimits::default()) != LpStatus::Optimal || lp.objective() <= 1e-6 {
            return None;
        }
        let y = lp.row_duals();
        let (coefs, h0) = self.from_duals(&dirs, &y[..ne], &y[ne..], &lo, &up)?;
        let a: f64 = coefs.iter().map(|&(j, v)| v * x[j]).sum();
        let nrm = coefs.iter().map(|e| e.1 * e.1).sum::<f64>().sqrt();
        (a > h0 + 1e-6 * (nrm + h0.abs())).then_some(RawCut { coefs, rhs: h0, kind: 0 })
    }
}

/// 拡張の LP の項 1 つあたりに要るとみる手間 ([`whole`] の大きさの歯止め)
fn nnz_work() -> f64 {
    tunable!("ENOMOTO_T_MIP_PSPLIT_NNZ_WORK", 1000.0, f64)
}

/// 元の LP に、離接ごとの写しを足した拡張の LP を解き (手間 `budget` まで)、値と、離接ごとに双対から作ったカットを返す。
/// 双対の残りは h_k の双対の解になっているので、カットを足した LP の値は拡張の LP の値に届く
pub(crate) fn whole(p: &MipProblem, ds: &[Disj], parts: usize, xb: (&[f64], &[f64]), lo: &[f64], up: &[f64], cutoff: f64, budget: f64, basis: Option<&Basis>, warm: &mut Option<(usize, Basis)>, deadline: Option<std::time::Instant>) -> Option<(f64, Vec<RawCut>)> {
    let (mut cl, mut cu, mut cc) = (xb.0.to_vec(), xb.1.to_vec(), p.cost.clone());
    let mut rows: Vec<Vec<(usize, f64)>> = p.rows.to_vec();
    let (mut rl, mut ru) = (p.row_lo.clone(), p.row_up.clone());
    // 離接ごとの (部分和, つなぎの行の始め, 条件の行の番号)
    let mut at = Vec::with_capacity(ds.len());
    // 組み立ての大きさ (項の数)。解けた拡張の LP の手間は、大きいもの (1 万項以上) ではほぼ項の数の 1000 倍以上だったので、1000 倍が予算を超える大きさなら解き切れないとみて作らない
    // (swath1 は組み立てだけでメモリが足りなくなり、30n20b8 は組み立てに 14 秒かかった)
    // 予算がどれだけ大きくても、カットのプールと同じ上限 (元の行の項の 20 倍、少なくとも 20 万) は超えない: 4 スレッドが同時に作ると、
    // bppc4-08・neos-1456979 でメモリが足りなくなり落ちた
    let (mut size, mut nr) = (0usize, 0usize);
    let most = (tunable!("ENOMOTO_T_MIP_CUT_POOL_NNZ_MULT", 20usize, usize) * rows.iter().map(|r| r.len()).sum::<usize>()).max(200_000);
    for d in ds {
        size += rows[nr..].iter().map(|r| r.len()).sum::<usize>();
        nr = rows.len();
        // 次の塊の写しの項の下からの見積もり: 場合ごとの条件の項
        let more: usize = d.cases.iter().map(|c| c.1.iter().map(|e| d.rows[e.0].len()).sum::<usize>()).sum();
        if (size + more) as f64 * nnz_work() > budget || size + more > most {
            crate::ticks::add(crate::ticks::SEP, size as u64);
            return None;
        }
        let nc = d.cols.len();
        let (dirs, use_) = d.dirs(if parts == 0 { nc } else { parts.min(nc) });
        // f·(Σ_{k∈ks} z_k) を (項, 定数) で足す
        let zt = |ks: &[usize], f: f64, r: &mut Vec<(usize, f64)>| -> f64 {
            if let [k] = ks[..] {
                if k < d.g.len() {
                    // 場合 1 つ: 1 項だけ (下の一般の形と同じ値)
                    if f != 0.0 { r.push((d.g[k], if d.neg[k] { -f } else { f })) }
                    return if d.neg[k] { f } else { 0.0 };
                }
            }
            let mut c = 0.0;
            let mut own = vec![0.0; d.g.len()];
            for &k in ks {
                if k < d.g.len() { own[k] += f } else { c += f; own.iter_mut().for_each(|v| *v -= f) }
            }
            c += own.iter().zip(&d.neg).filter(|e| *e.1).map(|e| e.0).sum::<f64>();
            r.extend(d.g.iter().zip(own).zip(&d.neg).filter(|e| e.0 .1 != 0.0).map(|((&j, v), &n)| (j, if n { -v } else { v })));
            c
        };
        let mut push = |mut r: Vec<(usize, f64)>, l: f64, u: f64, rows: &mut Vec<Vec<(usize, f64)>>| {
            r.sort_unstable_by_key(|e| e.0);
            rows.push(r);
            rl.push(l);
            ru.push(u);
            rows.len() - 1
        };
        let link: Vec<Vec<(usize, f64)>> = dirs.iter().map(|v| v.iter().map(|&(j, a)| (d.cols[j], -a)).collect()).collect();
        let wide: Vec<(f64, f64)> = dirs.iter().map(|v| {
            v.iter().fold((0.0, 0.0), |(l, u), &(j, a)| {
                let (x, y) = (a * lo[d.cols[j]], a * up[d.cols[j]]);
                (l + x.min(y), u + x.max(y))
            })
        }).collect();
        // 写しを 1 本足す。範囲 l z ≤ w ≤ u z の片側は w = l z + w' (か u z − w')、w' ≥ 0 の列の下限にして行を減らす。返り値は w を表す項と z の係数
        let mut copy = |e: usize, ks: &[usize], (l, u): (f64, f64), rows: &mut Vec<Vec<(usize, f64)>>, link: &mut Vec<(Vec<(usize, f64)>, f64)>| -> (Option<(usize, f64)>, f64) {
            let (s, base) = if l.is_finite() { (1.0, l) } else if u.is_finite() { (-1.0, u) } else { (1.0, 0.0) };
            link[e].1 += zt(ks, base, &mut link[e].0);
            if l == u {
                return (None, base);
            }
            let v = cl.len();
            cl.push(if l.is_finite() || u.is_finite() { 0.0 } else { -INF });
            cu.push(INF);
            cc.push(0.0);
            link[e].0.push((v, s));
            if l.is_finite() && u.is_finite() {
                let mut r = vec![(v, 1.0)];
                let c = zt(ks, l - u, &mut r);
                push(r, -INF, -c, rows);
            }
            (Some((v, s)), base)
        };
        let mut link: Vec<(Vec<(usize, f64)>, f64)> = link.into_iter().map(|r| (r, 0.0)).collect();
        let mut used: Vec<Vec<usize>> = vec![Vec::new(); dirs.len()];
        let mut conds: Vec<usize> = Vec::new();
        let mut pend = Vec::new();
        for (k, cs) in &d.cases {
            // 部分和 1 つだけの条件は範囲に入れる
            let mut rng: std::collections::BTreeMap<usize, (f64, f64)> = Default::default();
            for &(q, b) in cs {
                for &(e, _) in &use_[q] {
                    rng.entry(e).or_insert(wide[e]);
                }
                if let [(e, s)] = use_[q][..] {
                    let r = rng.get_mut(&e).unwrap();
                    if s > 0.0 { r.1 = r.1.min(b / s) } else { r.0 = r.0.max(b / s) }
                }
            }
            let col: HashMap<usize, (Option<(usize, f64)>, f64)> = rng.iter().map(|(&e, &r)| { used[e].push(*k); (e, copy(e, &[*k], r, &mut rows, &mut link)) }).collect();
            for &(q, b) in cs {
                if use_[q].len() < 2 {
                    conds.push(usize::MAX);
                    continue;
                }
                let mut r = Vec::new();
                let mut f = -b;
                for &(e, s) in &use_[q] {
                    let (v, base) = col[&e];
                    f += s * base;
                    r.extend(v.map(|(v, t)| (v, s * t)));
                }
                let c = zt(&[*k], f, &mut r);
                pend.push((conds.len(), r, -c));
                conds.push(0);
            }
        }
        let nk = d.g.len() + usize::from(d.rest);
        let mut is_used = vec![false; nk];
        for e in 0..dirs.len() {
            used[e].iter().for_each(|&k| is_used[k] = true);
            let ks: Vec<usize> = (0..nk).filter(|&k| !is_used[k]).collect();
            used[e].iter().for_each(|&k| is_used[k] = false);
            size += nk;
            if !ks.is_empty() {
                copy(e, &ks, wide[e], &mut rows, &mut link);
            }
        }
        for (i, r, u) in pend {
            conds[i] = push(r, -INF, u, &mut rows);
        }
        let first = rows.len();
        for (mut r, c) in link {
            // 同じ z の列の項をまとめる
            r.sort_unstable_by_key(|e| e.0);
            r.dedup_by(|a, b| a.0 == b.0 && { b.1 += a.1; true });
            r.retain(|e| e.1 != 0.0);
            push(r, -c, -c, &mut rows);
        }
        at.push((dirs, first, conds));
    }
    crate::ticks::add(crate::ticks::SEP, size as u64);
    size += rows[nr..].iter().map(|r| r.len()).sum::<usize>();
    if size as f64 * nnz_work() > budget || size > most {
        return None;
    }
    let k0 = crate::ticks::total();
    crate::ticks::with_budget(budget, || {
        let mut lp = TwoStageLp::new(&cl, &cu, &cc, &rows, &rl, &ru);
        // 根の基底から始める: 足した行の論理変数を基底に、足した列 (費用 0・自由) を 0 に置けば双対実行可能のまま
        // 前に手間切れで終わった同じ P の LP があれば、そこから続ける (境界が変わって形が違うものは使わない)
        if let Some((_, b)) = warm.take().filter(|w| w.0 == parts && w.1.col.len() == cl.len() && w.1.row.len() == rows.len()) {
            lp.set_basis(&b);
        } else if let Some(b) = basis.filter(|b| b.col.len() == p.n && b.row.len() == p.m) {
            let mut b = b.clone();
            b.col.resize(cl.len(), VarStatus::Zero);
            b.row.resize(rows.len(), VarStatus::Basic);
            lp.set_basis(&b);
        }
        // 上限 `cutoff` を超えたところで止めてよい (双対実行可能なので、そこまでの双対からのカットで同じ下界が出る)
        let r = lp.solve(&SolveLimits { deadline, cutoff, ..Default::default() });
        if has('v') {
            eprintln!("MIP: PSPLIT v: extended LP nnz {size}, {r:?}, work {:.3e} ({:.0} per nonzero) of {budget:.3e}", crate::ticks::total() - k0, (crate::ticks::total() - k0) / size.max(1) as f64);
        }
        *warm = Some((parts, lp.basis()));
        // 実行不能なら証明の重みから作る。重みの向きは決まっていないので両方作る (どんな λ でもカットは正しい)
        let (val, ys) = match r {
            LpStatus::Optimal => (lp.objective(), vec![lp.row_duals()]),
            LpStatus::ObjectiveBound => (cutoff, vec![lp.row_duals()]),
            LpStatus::Infeasible => {
                let y = lp.farkas_ray()?;
                let z = y.iter().map(|v| -v).collect();
                (INF, vec![y, z])
            }
            _ => return None,
        };
        let mut out = Vec::new();
        for y in ys {
        let ymax = y.iter().fold(0.0f64, |m, v| m.max(v.abs()));
        for (d, (dirs, first, conds)) in ds.iter().zip(&at) {
            let (l, u): (Vec<f64>, Vec<f64>) = d.cols.iter().map(|&j| (lo[j], up[j])).unzip();
            let yl = &y[*first..first + dirs.len()];
            if yl.iter().all(|v| v.abs() <= 1e-9 * ymax) {
                continue; // 双対が丸めの残りだけの離接
            }
            // 範囲に入れた条件の双対: 部分和の λ の残りが、その条件が決めている端に向いていれば、残りの分
            let use_ = d.dirs(if parts == 0 { d.cols.len() } else { parts.min(d.cols.len()) }).1;
            let mut yc: Vec<f64> = conds.iter().map(|&i| if i == usize::MAX { 0.0 } else { y[i] }).collect();
            let mut t = 0;
            for (_, cs) in &d.cases {
                let mut left: HashMap<usize, f64> = HashMap::default();
                for (i, &(q, _)) in cs.iter().enumerate().filter(|e| use_[e.1 .0].len() > 1) {
                    use_[q].iter().for_each(|&(e, s)| *left.entry(e).or_insert(yl[e]) += yc[t + i] * s);
                }
                // 部分和の端ごとに一番きつい条件 1 本
                let mut tight: std::collections::BTreeMap<(usize, bool), (f64, usize, f64)> = Default::default();
                for (i, &(q, b)) in cs.iter().enumerate() {
                    if let [(e, s)] = use_[q][..] {
                        let v = if s > 0.0 { b / s } else { -b / s };
                        let c = tight.entry((e, s > 0.0)).or_insert((v, i, s));
                        if v < c.0 { *c = (v, i, s) }
                    }
                }
                for ((e, upper), (_, i, s)) in tight {
                    let r = left.get(&e).copied().unwrap_or(yl[e]);
                    if (r > 0.0) == upper { yc[t + i] = -(r / s).abs() }
                }
                t += cs.len();
            }
            if let Some((coefs, rhs)) = d.from_duals(dirs, yl, &yc, &l, &u) {
                out.push(RawCut { coefs, rhs, kind: 0 });
            }
        }
        }
        Some((val, out))
    })
}

/// まとめて作るカット。P を 2 から倍にして、値が一番高い P のものを使う (同じ値なら小さい P)。手間は、根のカットのループを始めるまでの求解の手間
/// (`ENOMOTO_T_MIP_PSPLIT_WORK` 倍、既定 1) と `cap` (根のカットの時間の上限と同じ量) の大きい方まで
pub(crate) fn whole_cuts(p: &MipProblem, st: &mut State, lo: &[f64], up: &[f64], basis: Option<&Basis>, cap: f64, deadline: Option<std::time::Instant>, verbose: bool) -> Vec<RawCut> {
    if crate::ticks::total() < st.next_work {
        return Vec::new();
    }
    let nmax = st.ds.iter().map(|d| d.cols.len()).max().unwrap_or(0);
    let fixed = [('n', 0), ('2', 2), ('4', 4), ('8', 8)].into_iter().find(|e| has(e.0)).map(|e| e.1);
    let start = crate::ticks::total();
    let mut best: Option<(f64, Vec<RawCut>)> = None;
    let mut q = fixed.unwrap_or(2);
    while nmax > 0 {
        let w = tunable!("ENOMOTO_T_MIP_PSPLIT_WORK", 1.0, f64);
        // 木でも出す形 (`a`) の根では、木の中と同じ割合 (ここまでの手間の 1 割) までにする。上限の秒の 1 割だと、根が 0.1 秒で済む pk1・neos5 でも
        // 300 秒の設定で 30 秒を使い、ここまでの手間と同じだけでも 30n20b8 (根が大半) が 11 → 19 秒になる。解けなければ木でやり直す ([`Tree::redo_root`])
        let own = if tree_every() == Some(None) { tunable!("ENOMOTO_T_MIP_TREE_SEP_TIME_FRAC", 0.1, f64) * start } else { (w * if st.base > 0.0 { st.base } else { start }).max(cap) };
        let left = start + own - crate::ticks::total();
        if left <= 0.0 {
            break;
        }
        let (t, k0) = (std::time::Instant::now(), crate::ticks::total());
        let r = whole(p, &st.ds, q, (lo, up), lo, up, INF, left, basis, &mut st.warm, deadline).filter(|r| r.0 < INF);
        if verbose {
            eprintln!("MIP: PSPLIT: whole LP, P = {q}: {:?} with {} cuts, {:.3}s, work {:.2e} of {left:.2e}", r.as_ref().map(|e| e.0 + p.offset), r.as_ref().map_or(0, |e| e.1.len()), t.elapsed().as_secs_f64(), crate::ticks::total() - k0);
        }
        st.tree.root_cost(crate::ticks::total() - k0, r.is_some());
        let Some(r) = r else { break };
        // 診断 (`v`): 元の LP に作ったカットを足した値 (拡張の LP の値に届くはず)。1 本ずつの係数も出す
        if has('v') {
            let (mut rows, mut rl, mut ru) = (p.rows.to_vec(), p.row_lo.clone(), p.row_up.clone());
            for c in &r.1 {
                let (a, b) = c.coefs.iter().fold((INF, 0.0f64), |(a, b), e| (a.min(e.1.abs()), b.max(e.1.abs())));
                eprintln!("MIP: PSPLIT v: cut of {} columns, |coef| {a:.3e}..{b:.3e}, rhs {:.6e}, {:?}", c.coefs.len(), c.rhs, &c.coefs[..c.coefs.len().min(5)]);
                rows.push(c.coefs.clone());
                rl.push(-INF);
                ru.push(c.rhs);
            }
            let mut lp = TwoStageLp::new(lo, up, &p.cost, &rows, &rl, &ru);
            let s = lp.solve(&SolveLimits::default());
            eprintln!("MIP: PSPLIT v: LP with the cuts {s:?} {:.10e}", lp.objective() + p.offset);
        }
        if best.as_ref().is_none_or(|b| r.0 > b.0 + 1e-9 * (1.0 + b.0.abs())) {
            best = Some(r);
        }
        if fixed.is_some() || q >= nmax {
            break;
        }
        q *= 2;
    }
    st.done = nmax == 0 || best.is_some();
    st.next_work = 2.0 * crate::ticks::total();
    let cuts = best.map_or(Vec::new(), |b| b.1);
    st.kept = cuts.clone();
    cuts
}

/// 今の点を切るカットを集める
pub(crate) fn cuts(st: &mut State, lo: &[f64], up: &[f64], x: &[f64], deadline: Option<std::time::Instant>) -> Vec<RawCut> {
    let t = std::time::Instant::now();
    let grow = has('1');
    let mut out = Vec::new();
    st.call += 1;
    st.stat.0 += 1;
    for d in st.ds.iter_mut() {
        if d.next > st.call {
            continue;
        }
        if deadline.is_some_and(|e| std::time::Instant::now() >= e) {
            break;
        }
        let mut c = d.separate(d.parts, lo, up, x, &mut st.stat.1);
        while c.is_none() && grow && d.parts != 0 && d.parts < d.cols.len() {
            d.parts *= 2;
            c = d.separate(d.parts, lo, up, x, &mut st.stat.1);
        }
        match c {
            Some(c) => {
                d.miss = 0;
                out.push(c);
            }
            // 切れなかった離接は、続けて切れなかった回数だけ間を空ける
            None => {
                d.miss += 1;
                d.next = st.call + d.miss;
            }
        }
    }
    st.stat.2 += out.len() as u64;
    st.stat.3 += t.elapsed().as_secs_f64();
    out
}
