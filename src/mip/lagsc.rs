//! 試作 `ENOMOTO_MIP_FJLCG` の文字 `g` (既定は切、analysis/structheur_20261218 の優先順 2、HEAD5 経由の利用者の依頼 2026-12-18):
//! 集合被覆・分割の行を持つ問題に、ラグランジュ緩和の解探し (Caprara–Fischetti–Toth (CFT) の形) を FJLCG の腕として回す。LP は使わない。
//!
//! - 緩和: 被覆・分割の行 (下の文) だけを乗数 v で目的に入れる (被覆は v ≥ 0、分割は符号自由)。被覆の形の行に入る列 (2 値) だけの
//!   部分問題 min Σ c_j x_j の緩和で、割り引いた費用 c̃ = c − vᵀA、下界 L(v) = Σ (v⁺·lo − v⁻·up) + Σ_j min(c̃_j, 0)。ほかの列と行
//!   (一般の行) は緩めない (一般の行に乗数を付けると、大きな係数の行で劣勾配が振れて下界が上がらなかった。brazil3)。
//! - 乗数の初め: CFT と同じく u_i = min_{j ∈ i} c_j ÷ (j が入る被覆・分割の行の数)。
//! - 乗数: 劣勾配 (Polyak の歩幅 λ·(UB − L)/‖g‖²)。UB は組み立てた解の被覆の部分の費用の最良 (CFT と同じく貪欲の値)。λ は CFT の規則 (20 反復の窓の下界の開きが
//!   1% を超えたら半分、0.1% 未満なら 1.5 倍。数は論文のもの)。乗数は切れをまたいで持ち越す。
//! - 被覆の形の行: 2 値の列だけで係数の大きさがそろう行を、負の係数の列を補って文字の和 k_lo ≤ Σ 文字 ≤ k_up として見る (調査の
//!   setppc の組 (分割・詰め・被覆・cardinality・不変ナップサック) と同じ範囲)。k_lo ≥ 1 の行 (被覆・分割・多重被覆) を緩める。
//! - 解の組み立て (CFT の貪欲): 被覆の形の行を、
//!   割り引いた費用での点数 (c̃ > 0 は c̃ ÷ 新しく覆う行の数、c̃ ≤ 0 は c̃ × その数) の小さい列から覆う。分割・詰めの行 (上限 1) が
//!   既に 1 の列は選ばない。覆った後、被覆の行だけに入っていて取り除いても覆いが崩れない列を、費用の大きい順に外す。
//!   被覆の形の行に入らない列は、暫定解があればその値、なければ割り引いた費用の符号で境界に置く。
//! - 組み立てた点が実行可能ならその解を返す。実行可能でなければ、その点から Local-MIP で直す。
//! - 腕の口: GZRx の [`XArm`] ([`super::fjlcg::xarms`] に登録、腕の番号 [`super::fjlcg::A_LAGR`])。重みは型の割合
//!   ([`super::structype`] の setppc)。0 なら作らない。暫定解の前から回す (組み立ての腕)。
use super::fjlcg::{XArm, XCtx};
use super::problem::MipProblem;
use std::time::Instant;

/// 被覆の形の行の文字の和の下限・上限 (上限なしは `i64::MAX`)
#[derive(Clone, Copy, PartialEq)]
struct Lit {
    lo: i64,
    up: i64,
}

/// ヒープの点数 (f64 の全順序)
#[derive(PartialEq, PartialOrd, Clone, Copy)]
struct Key(f64);
impl Eq for Key {}
impl Ord for Key {
    fn cmp(&self, o: &Self) -> std::cmp::Ordering {
        self.0.total_cmp(&o.0)
    }
}

pub(crate) struct LagSc {
    /// 乗数 (行ごと)
    v: Vec<f64>,
    /// 下界の最良とそのときの乗数
    best_lb: f64,
    best_v: Vec<f64>,
    /// 歩幅の係数
    lam: f64,
    /// 歩幅の規則の窓 (直近の下界)
    win: Vec<f64>,
    /// 被覆の形の行 (行 → 種類)
    kind: Vec<Option<Lit>>,
    nsc: usize,
    /// 被覆の形の行に入る列か
    in_sc: Vec<bool>,
    /// 組み立てた解の被覆の部分の費用の最良 (Polyak の歩幅の目標)
    sc_ub: f64,
    /// 通しの記録: 反復、組み立て、実行可能だった組み立て
    pub iters: u64,
    pub builds: u64,
    pub covered: u64,
    /// 割り引いた費用の Local-MIP の回数と、実行可能な解を出した回数
    pub lms: u64,
    pub lm_feas: u64,
    /// 割り引いた費用の写し
    sp2: Option<MipProblem>,
    pub feas: u64,
}

fn is_bin(p: &MipProblem, lo: &[f64], up: &[f64], j: usize) -> bool {
    p.is_int[j] && lo[j] >= 0.0 && up[j] <= 1.0
}

impl LagSc {
    /// 被覆の形の行がなければ `None`。2 値の列だけで係数の大きさがそろう行を、負の係数の列を補って (1 − x) 文字の和として見る
    /// (調査の classify.py と同じ補い)。文字の和の下限・上限が (1, 1) なら分割、(1, 本数以上) なら被覆、(0 以下, 1) なら詰め
    pub(crate) fn new(p: &MipProblem, lo: &[f64], up: &[f64]) -> Option<Self> {
        let mut kind = vec![None; p.m];
        let mut nsc = 0;
        for i in 0..p.m {
            let r = &p.rows[i];
            let Some(&(_, a0)) = r.first() else { continue };
            let s = a0.abs();
            if !(s > 0.0) || !r.iter().all(|&(j, a)| a.abs() == s && is_bin(p, lo, up, j)) {
                continue;
            }
            let nneg = r.iter().filter(|&&(_, a)| a < 0.0).count() as f64;
            let (l, u) = (p.row_lo[i] / s + nneg, p.row_up[i] / s + nneg);
            let len = r.len() as f64;
            // 文字の和の範囲 (整数に丸める。端が整数でない行は外す)
            let li = if l.is_finite() { l.max(0.0) } else { 0.0 };
            let ui = if u.is_finite() { u.min(len) } else { len };
            if (li - li.round()).abs() > 1e-9 || (ui - ui.round()).abs() > 1e-9 || li > ui {
                continue;
            }
            let k = Lit { lo: li.round() as i64, up: if ui >= len { i64::MAX } else { ui.round() as i64 } };
            if k.lo == 0 && k.up == i64::MAX {
                continue;
            }
            kind[i] = Some(k);
            if k.lo >= 1 {
                nsc += 1;
            }
        }
        if env_str!("ENOMOTO_MIP_DEBUG_LAGSC").is_some() {
            let nb = (0..p.n).filter(|&j| is_bin(p, lo, up, j)).count();
            let allbin = (0..p.m).filter(|&i| !p.rows[i].is_empty() && p.rows[i].iter().all(|&(j, _)| is_bin(p, lo, up, j))).count();
            let eqmag = (0..p.m).filter(|&i| !p.rows[i].is_empty() && { let s = p.rows[i][0].1.abs(); p.rows[i].iter().all(|&(_, a)| a.abs() == s) }).count();
            let insc: Vec<bool> = (0..p.n).map(|j| p.cols[j].iter().any(|&(i, _)| kind[i].is_some())).collect();
            let (ca, ct) = (0..p.n).fold((0.0, 0.0), |(a, t), j| (a + if insc[j] { p.cost[j].abs() } else { 0.0 }, t + p.cost[j].abs()));
            let nz = (0..p.n).filter(|&j| p.cost[j] != 0.0).count();
            let nzsc = (0..p.n).filter(|&j| p.cost[j] != 0.0 && insc[j]).count();
            eprintln!("LAGSC new: m {} n {} bin cols {nb} all-bin rows {allbin} equal-magnitude rows {eqmag} set-like rows {} relaxed {nsc}; cost share {:.3} (cost cols {nz}, in set-like rows {nzsc})", p.m, p.n, kind.iter().filter(|k| k.is_some()).count(), ca / ct.max(1e-300));
        }
        if nsc == 0 {
            return None;
        }
        let in_sc: Vec<bool> = (0..p.n).map(|j| p.cols[j].iter().any(|&(i, _)| kind[i].is_some())).collect();
        // 乗数の初め (CFT と同じ): 被覆・分割の行 i に u_i = min_{j ∈ i, 正の係数} c_j ÷ (j が入る被覆・分割の行の数)。費用が負なら 0
        let nrel: Vec<f64> = (0..p.n).map(|j| p.cols[j].iter().filter(|&&(i, _)| kind[i].is_some_and(|k: Lit| k.lo >= 1)).count() as f64).collect();
        let mut v0 = vec![0.0; p.m];
        for i in 0..p.m {
            if kind[i].is_some_and(|k| k.lo >= 1) {
                let u = p.rows[i].iter().filter(|&&(_, a)| a > 0.0).map(|&(j, a)| p.cost[j] / (nrel[j].max(1.0) * a)).fold(f64::INFINITY, f64::min);
                if u.is_finite() {
                    v0[i] = u.max(0.0);
                }
            }
        }
        Some(LagSc { v: v0, best_lb: f64::NEG_INFINITY, best_v: vec![0.0; p.m], lam: 0.1, win: Vec::new(), kind, nsc, in_sc, sc_ub: f64::INFINITY, iters: 0, builds: 0, covered: 0, lms: 0, lm_feas: 0, sp2: None, feas: 0 })
    }

    /// 型の割合: 被覆・分割の行の割合
    pub(crate) fn frac(&self, p: &MipProblem) -> f64 {
        self.nsc as f64 / p.m.max(1) as f64
    }

    /// 乗数を持つ行か (被覆・分割。詰めの行は貪欲の中で守るだけで、緩めない)
    fn relaxed(&self, i: usize) -> bool {
        self.kind[i].is_some_and(|k| k.lo >= 1)
    }

    /// 割り引いた費用 (乗数は被覆・分割の行だけ)
    fn red_cost(&self, p: &MipProblem, v: &[f64]) -> Vec<f64> {
        (0..p.n).map(|j| p.cost[j] - p.cols[j].iter().filter(|&&(i, _)| self.relaxed(i)).map(|&(i, a)| v[i] * a).sum::<f64>()).collect()
    }

    /// 乗数 `v` の下界の値と劣勾配。被覆・分割の行に入る列 (2 値) だけの部分問題の下界 (ほかの列と行は数えない)
    fn eval(&self, p: &MipProblem, v: &[f64], lo: &[f64], up: &[f64]) -> (f64, Vec<f64>) {
        let c = self.red_cost(p, v);
        let mut x = vec![0.0; p.n];
        let mut l = 0.0;
        for j in 0..p.n {
            if self.in_sc[j] {
                x[j] = if c[j] < 0.0 { up[j] } else { lo[j] };
                l += c[j] * x[j];
            }
        }
        let mut g = vec![0.0; p.m];
        for i in 0..p.m {
            if !self.relaxed(i) {
                continue;
            }
            let ax: f64 = p.rows[i].iter().map(|&(j, a)| a * x[j]).sum();
            let (rl, ru) = (p.row_lo[i], p.row_up[i]);
            if v[i] > 0.0 {
                l += v[i] * rl;
                g[i] = rl - ax;
            } else if v[i] < 0.0 {
                l += v[i] * ru;
                g[i] = ru - ax;
            } else if ax < rl {
                g[i] = rl - ax;
            } else if ru.is_finite() && ax > ru {
                g[i] = ru - ax;
            }
        }
        (l, g)
    }

    /// 乗数の符号を行の向きに合わせる (被覆の行は下の側だけ)
    fn project(&self, p: &MipProblem, v: &mut [f64]) {
        for i in 0..p.m {
            if !self.relaxed(i) {
                v[i] = 0.0;
            } else if !p.row_up[i].is_finite() || self.kind[i].is_some_and(|k| k.up == i64::MAX) {
                v[i] = v[i].max(0.0);
            }
        }
    }

    /// 被覆・分割の行に入る列の部分の費用 (Polyak の歩幅の目標に使う)
    fn sc_cost(&self, p: &MipProblem, x: &[f64]) -> f64 {
        (0..p.n).filter(|&j| self.in_sc[j]).map(|j| p.cost[j] * x[j]).sum()
    }

    /// 割り引いた費用 `c` での CFT の貪欲。被覆の形の行に入る列は下限から始め、覆われていない行 (被覆・分割) の文字を真にする列の反転を、
    /// 点数 (反転での割り引いた費用の変化 d、新しく覆う行の数 μ で d > 0 は d ÷ μ、d ≤ 0 は d × μ) の小さい順に選ぶ。反転で分割・詰めの行の
    /// 真の文字が 2 本になるもの、覆われていた行が覆われなくなるものは選ばない。各列は 1 回だけ反転する。覆い終えたら、反転した列のうち
    /// 元の費用が上がったものを、戻しても覆いが崩れないなら費用の大きい順に戻す
    fn build(&self, p: &MipProblem, c: &[f64], lo: &[f64], up: &[f64], base: &[f64]) -> (Vec<f64>, bool) {
        let in_sc = |j: usize| self.in_sc[j];
        let mut x: Vec<f64> = (0..p.n)
            .map(|j| {
                if in_sc(j) {
                    lo[j].max(0.0)
                } else if lo[j].is_finite() && up[j].is_finite() && base.is_empty() {
                    if c[j] < 0.0 { up[j] } else { lo[j] }
                } else {
                    base.get(j).copied().unwrap_or(0.0).clamp(lo[j], up[j])
                }
            })
            .collect();
        // 文字の値: 係数が正なら x、負なら 1 − x
        let lit = |a: f64, v: f64| if a > 0.0 { v } else { 1.0 - v };
        let mut cnt = vec![0i64; p.m];
        for i in 0..p.m {
            if self.kind[i].is_some() {
                cnt[i] = p.rows[i].iter().map(|&(j, a)| lit(a, x[j]).round() as i64).sum();
            }
        }
        let need = |i: usize, cnt: &[i64]| self.kind[i].is_some_and(|k| cnt[i] < k.lo);
        let over = |i: usize, after: i64| self.kind[i].is_some_and(|k| after > k.up);
        let under = |i: usize, after: i64| self.kind[i].is_some_and(|k| after < k.lo);
        // 列 j を反転したときの (行ごとの真の文字の数の変化) が許されるか、新しく覆う行の数
        let eval = |j: usize, cnt: &[i64], x: &[f64]| -> Option<f64> {
            let nv = 1.0 - x[j];
            let mut mu = 0.0;
            for &(i, a) in &p.cols[j] {
                if self.kind[i].is_none() {
                    continue;
                }
                let d = (lit(a, nv) - lit(a, x[j])).round() as i64;
                let after = cnt[i] + d;
                if d > 0 && over(i, after) {
                    return None;
                }
                // 覆われていた行が覆われなくなるのは許す (x_a ≤ x_b の形の 2 文字の行では、x_a を 1 にすると一度覆いが外れ、後で x_b を
                // 1 にして覆い直す。禁じると rail01 で貪欲が途中で詰まった)
                // (外れた行は反転の後にヒープへ戻し、後の反転で覆い直す。μ からは引かない: 引くと y ≥ x の形の行の多い nursesched で、
                // cardinality の行のどの列も μ = 0 になり覆えなかった)
                if d > 0 && need(i, cnt) {
                    mu += 1.0;
                }
            }
            (mu > 0.0).then_some(mu)
        };
        let mut used = vec![false; p.n];
        let mut flipped: Vec<usize> = Vec::new();
        // 点数の遅延評価のヒープ (CFT と同じ): 取り出したときに点数を計算し直し、悪くなっていれば入れ直す
        let score = |j: usize, cnt: &[i64], x: &[f64]| -> Option<f64> {
            let mu = eval(j, cnt, x)?;
            let d = c[j] * (1.0 - 2.0 * x[j]);
            Some(if d > 0.0 { d / mu } else { d * mu })
        };
        let mut heap: std::collections::BinaryHeap<std::cmp::Reverse<(Key, usize)>> = std::collections::BinaryHeap::new();
        let push_row = |i: usize, heap: &mut std::collections::BinaryHeap<std::cmp::Reverse<(Key, usize)>>, cnt: &[i64], x: &[f64], used: &[bool]| {
            for &(j, a) in &p.rows[i] {
                if used[j] || lit(a, x[j]) > 0.5 || lo[j] == up[j] {
                    continue;
                }
                if let Some(sc) = score(j, cnt, x) {
                    heap.push(std::cmp::Reverse((Key(sc), j)));
                }
            }
        };
        for i in 0..p.m {
            if need(i, &cnt) {
                push_row(i, &mut heap, &cnt, &x, &used);
            }
        }
        while let Some(std::cmp::Reverse((Key(sc0), j))) = heap.pop() {
            if used[j] {
                continue;
            }
            let Some(sc) = score(j, &cnt, &x) else { continue };
            if sc > sc0 + 1e-12 * sc0.abs().max(1.0) {
                heap.push(std::cmp::Reverse((Key(sc), j)));
                continue;
            }
            let nv = 1.0 - x[j];
            let mut newly = Vec::new();
            for &(i, a) in &p.cols[j] {
                if self.kind[i].is_some() {
                    let was = need(i, &cnt);
                    cnt[i] += (lit(a, nv) - lit(a, x[j])).round() as i64;
                    if !was && need(i, &cnt) {
                        newly.push(i);
                    }
                }
            }
            x[j] = nv;
            used[j] = true;
            flipped.push(j);
            for i in newly {
                push_row(i, &mut heap, &cnt, &x, &used);
            }
        }
        // 戻し: 元の費用が上がった反転を、費用の大きい順に、戻しても分割・詰めが溢れず被覆・分割が崩れないなら戻す
        flipped.retain(|&j| p.cost[j] * (2.0 * x[j] - 1.0) > 0.0);
        flipped.sort_by(|&a, &b| p.cost[b].abs().total_cmp(&p.cost[a].abs()).then(a.cmp(&b)));
        for j in flipped {
            let nv = 1.0 - x[j];
            let ok = p.cols[j].iter().all(|&(i, a)| {
                if self.kind[i].is_none() {
                    return true;
                }
                let after = cnt[i] + (lit(a, nv) - lit(a, x[j])).round() as i64;
                !over(i, after) && !under(i, after)
            });
            if ok {
                for &(i, a) in &p.cols[j] {
                    if self.kind[i].is_some() {
                        cnt[i] += (lit(a, nv) - lit(a, x[j])).round() as i64;
                    }
                }
                x[j] = nv;
            }
        }
        let covered = (0..p.m).all(|i| !need(i, &cnt));
        if !covered && env_str!("ENOMOTO_MIP_DEBUG_LAGSC").is_some() {
            let left: Vec<usize> = (0..p.m).filter(|&i| need(i, &cnt)).collect();
            let i = left[0];
            let k = self.kind[i].unwrap();
            let why: Vec<String> = p.rows[i].iter().take(8).map(|&(j, a)| format!("x{j}={} a{a} used{} fixed{} ev{:?}", x[j], used[j], lo[j] == up[j], eval(j, &cnt, &x))).collect();
            eprintln!("LAGSC uncovered {} rows; row {i} lit [{}, {}] cnt {} len {}: {}", left.len(), k.lo, k.up, cnt[i], p.rows[i].len(), why.join("; "));
        }
        (x, covered)
    }

    /// 1 切れ: `secs` 秒 (の半分) の劣勾配と、最良の乗数・今の乗数での組み立て。戻り値は (実行可能な最良の解, 実行可能でなかった組み立ての点)
    pub(crate) fn step(
        &mut self,
        p: &MipProblem,
        lo: &[f64],
        up: &[f64],
        secs: f64,
        t_end: Instant,
        stop: Option<&std::sync::atomic::AtomicBool>,
        inc: Option<(f64, &[f64])>,
        seed: u64,
    ) -> (Option<Vec<f64>>, Option<Vec<f64>>) {
        let t0 = Instant::now();
        let base: Vec<f64> = match inc {
            Some((_, x)) => x.to_vec(),
            None => (0..p.n).map(|j| 0.0f64.clamp(lo[j], up[j])).collect(),
        };
        let keep = if inc.is_some() { base.clone() } else { Vec::new() };
        // 目標がまだなければ、乗数 0 の割り引いた費用 (元の費用) で 1 回組み立てて決める
        // 貪欲は、覆い切れたことがあるか、まだ 2 回試していない間だけ使う (覆えない問題 (含意の連鎖の多い nursesched・rail01) では切れの
        // 時間を食うだけなので、劣勾配と割り引いた費用の Local-MIP に回す)
        let greedy_on = self.covered > 0 || self.builds < 2;
        if greedy_on && !self.sc_ub.is_finite() {
            let c = self.red_cost(p, &self.v);
            let (x, ok) = self.build(p, &c, lo, up, &keep);
            self.builds += 1;
            if ok {
                self.covered += 1;
                self.sc_ub = self.sc_cost(p, &x);
            }
        }
        let half = secs * 0.5;
        loop {
            let el = t0.elapsed().as_secs_f64();
            if el >= half || Instant::now() >= t_end || stop.is_some_and(|s| s.load(std::sync::atomic::Ordering::Relaxed)) {
                break;
            }
            let (l, g) = self.eval(p, &self.v, lo, up);
            self.iters += 1;
            if l > self.best_lb + 1e-9 * l.abs().max(1.0) {
                self.best_lb = l;
                self.best_v.clone_from(&self.v);
            }
            let gg: f64 = g.iter().map(|v| v * v).sum();
            if env_str!("ENOMOTO_MIP_DEBUG_LAGSC").is_some() && self.iters % 20 == 1 {
                eprintln!("LAGSC it {} L {l:.6e} |g|^2 {gg:.3e} lam {:.3e} target {:.6e}", self.iters, self.lam, self.sc_ub);
            }
            // CFT の歩幅の規則 (Caprara–Fischetti–Toth 1999 の p = 20 反復ごと): 窓の中の下界の最大と最小の開きが 1% を超えたら半分、
            // 0.1% 未満なら 1.5 倍 (下界が揺れていれば歩幅が大きすぎ、ほとんど動かなければ小さすぎ)
            self.win.push(l);
            if self.win.len() >= 20 {
                let (mx, mn) = self.win.iter().fold((f64::NEG_INFINITY, f64::INFINITY), |(a, b), &v| (a.max(v), b.min(v)));
                let rel = (mx - mn) / mx.abs().max(1.0);
                if rel > 0.01 {
                    self.lam *= 0.5;
                } else if rel < 0.001 {
                    self.lam *= 1.5;
                }
                self.win.clear();
            }
            if gg <= 1e-18 {
                break;
            }
            // 目標: 覆い切れた組み立ての被覆の部分の費用。まだなければ下界の 1 割上 (CFT の初めの UB がないときの形)
            let target = if self.sc_ub.is_finite() { self.sc_ub } else if let Some((z, _)) = inc { z - p.offset } else { l + 0.1 * l.abs().max(1.0) };
            let step = self.lam * (target - l).max(1e-9 * l.abs().max(1.0)) / gg;
            for i in 0..p.m {
                self.v[i] += step * g[i];
            }
            let mut v = std::mem::take(&mut self.v);
            self.project(p, &mut v);
            self.v = v;
        }
        // 組み立て: 最良の乗数と今の乗数で 1 回ずつ
        let mut best: Option<(f64, Vec<f64>)> = None;
        let mut bad: Option<Vec<f64>> = None;
        let bv = self.best_v.clone();
        let cv = self.v.clone();
        for v in [bv, cv] {
            if !greedy_on {
                break;
            }
            let c = self.red_cost(p, &v);
            let (x, ok) = self.build(p, &c, lo, up, &keep);
            self.builds += 1;
            if ok {
                self.covered += 1;
                self.sc_ub = self.sc_ub.min(self.sc_cost(p, &x));
            }
            if env_str!("ENOMOTO_MIP_DEBUG_LAGSC").is_some() {
                let viol = (0..p.m).filter(|&i| { let ax: f64 = p.rows[i].iter().map(|&(j, a)| a * x[j]).sum(); ax < p.row_lo[i] - 1e-6 || ax > p.row_up[i] + 1e-6 }).count();
                eprintln!("LAGSC build: covered {ok} obj {:.6e} sc cost {:.6e} violated rows {viol} (LB {:.6e})", p.objective(&x), self.sc_cost(p, &x), self.best_lb);
            }
            if p.is_feasible(&x, 1e-6) {
                self.feas += 1;
                let z = p.objective(&x);
                if best.as_ref().is_none_or(|(b, _)| z < *b) {
                    best = Some((z, x));
                }
            } else if bad.is_none() {
                bad = Some(x);
            }
        }
        // 割り引いた費用の Local-MIP: 貪欲で実行可能な解ができなければ、目的を最良の乗数の割り引いた費用に置き換えた写しで Local-MIP を
        // 残りの秒だけ回す (含意の連鎖・一般の行は Local-MIP の手が扱う)。見つけた点は元の費用で比べる
        if best.is_none() {
            let rest = secs - t0.elapsed().as_secs_f64();
            if rest > 0.0 && Instant::now() < t_end {
                let c = self.red_cost(p, &self.best_v);
                let sp2 = self.sp2.get_or_insert_with(|| p.clone_without_implications());
                sp2.cost = c;
                self.lms += 1;
                if let Some(mut l) = super::localmip::LocalMip::new(sp2, lo, up, seed, true) {
                    let start = match inc {
                        Some((_, x)) => x.to_vec(),
                        None => bad.clone().unwrap_or_else(|| (0..p.n).map(|j| 0.0f64.clamp(lo[j], up[j])).collect()),
                    };
                    l.set_start(&start);
                    let found: std::cell::RefCell<Option<(f64, Vec<f64>)>> = std::cell::RefCell::new(None);
                    let cb = |y: &[f64]| {
                        let z = p.objective(y);
                        let mut f = found.borrow_mut();
                        if f.as_ref().is_none_or(|(b, _)| z < *b) {
                            *f = Some((z, y.to_vec()));
                        }
                    };
                    l.run((Instant::now() + std::time::Duration::from_secs_f64(rest)).min(t_end), stop, &cb);
                    if let Some((z, y)) = found.into_inner() {
                        if p.is_feasible(&y, 1e-6) {
                            self.lm_feas += 1;
                            best = Some((z, y));
                        }
                    }
                }
            }
        }
        (best.map(|b| b.1), bad)
    }

    /// 目的の重みのうち被覆の形の行に入る列の割合 (|c| の和の比)
    pub(crate) fn cost_share(&self, p: &MipProblem) -> f64 {
        let (a, t) = (0..p.n).fold((0.0, 0.0), |(a, t), j| (a + if self.in_sc[j] { p.cost[j].abs() } else { 0.0 }, t + p.cost[j].abs()));
        if t > 0.0 { a / t } else { 0.0 }
    }

    pub(crate) fn line(&self) -> String {
        format!("Lagrange: {} iterations, best bound {:.6e}, target {:.6e}, step {:.3e}, builds {} covered {} feasible {}, reduced-cost Local-MIP {} feasible {}", self.iters, self.best_lb, self.sc_ub, self.lam, self.builds, self.covered, self.feas, self.lms, self.lm_feas)
    }
}

/// FJLCG の腕 ([`XArm`]) としての包み
pub(crate) struct LagArm {
    lag: LagSc,
}

/// 腕を作る (`ENOMOTO_MIP_FJLCG` に `g` があり、型の割合 setppc が正で、緩める行があるとき)
pub(crate) fn xarm(sp: &MipProblem, st: &super::structype::StructType, _seed: u64) -> Option<(Box<dyn XArm>, f64)> {
    if !super::fjlcg::has('g') || st.shares.setppc <= 0.0 {
        return None;
    }
    let lag = LagSc::new(sp, &sp.col_lo, &sp.col_up)?;
    Some((Box::new(LagArm { lag }), st.shares.setppc))
}

impl XArm for LagArm {
    fn run(&mut self, cx: &XCtx) -> Option<Vec<f64>> {
        let t0 = Instant::now();
        let (f, bad) = self.lag.step(cx.sp, cx.lo, cx.up, cx.secs, cx.t_end, Some(cx.stop), cx.best, cx.seed);
        let better = |y: &[f64]| cx.best.is_none_or(|(z, _)| cx.sp.objective(y) < z);
        if let Some(x) = f {
            return better(&x).then_some(x);
        }
        // 組み立てた点が実行可能でなければ、その点から Local-MIP で残りの秒だけ直す
        let xb = bad?;
        let rest = cx.secs - t0.elapsed().as_secs_f64();
        if rest <= 0.0 {
            return None;
        }
        let mut l = super::localmip::LocalMip::new(cx.sp, cx.lo, cx.up, cx.seed ^ 0x4C41_4752_414E_4745, true)?;
        l.set_start(&xb);
        let found: std::cell::RefCell<Option<(f64, Vec<f64>)>> = std::cell::RefCell::new(None);
        let cb = |y: &[f64]| {
            let z = cx.sp.objective(y);
            let mut f = found.borrow_mut();
            if f.as_ref().is_none_or(|(b, _)| z < *b) {
                *f = Some((z, y.to_vec()));
            }
        };
        l.run((Instant::now() + std::time::Duration::from_secs_f64(rest)).min(cx.t_end), Some(cx.stop), &cb);
        let (_, y) = found.into_inner()?;
        (cx.sp.is_feasible(&y, 1e-6) && better(&y)).then_some(y)
    }

    fn needs_best(&self) -> bool {
        false
    }
}

impl Drop for LagArm {
    fn drop(&mut self) {
        if env_str!("ENOMOTO_MIP_DEBUG_LAGSC").is_some() {
            eprintln!("MIP: FJLCG {}", self.lag.line());
        }
    }
}
