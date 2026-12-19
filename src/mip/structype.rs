//! 問題の型の判定 (analysis/structheur_20261218 の 2 節。HEAD5 経由の利用者の依頼「構造を使う解探しをそれぞれ試作」の共通の部品)。
//!
//! 行を MIPLIB 2017 の行の型 ([`RowClass`]、17 種類) に分け、そのうえで「型に当たる行・列の割合」([`TypeShares`]) を出す。
//! 割合は閾値で切らず、そのまま「その型の手に回す時間の重み」に使う (割合が 0 の型の手は回さない)。
//! 行と列を 1 度ずつなめるだけ (O(非零の数)) で、前処理の後の問題 ([`MipProblem`]) の行・列・境界・整数性だけから決まる。
//!
//! 使い方:
//!
//! ```ignore
//! let st = super::structype::analyze(p);          // p: &MipProblem (前処理の後)
//! if st.shares.assign > 0.0 { /* 割り当ての手を腕に入れる。重みは st.shares.assign */ }
//! for &i in &st.partition_rows { /* 集合分割の行 (補変数込みで Σ = 1) */ }
//! ```
//!
//! - 境界が等しい列 (固定) は行から外し、右辺に移して数える。
//! - 2 値の列は、負の係数なら補変数 (1 − x) に置き換えて型を決める (MIPLIB と同じ)。
//! - 割合の分母: 行の型の割合は生きている行 (empty・free を除く) の数、列の割合は 2 値の列の数 (割り当て・GAP) か、固定でない列の数。
//! - `ENOMOTO_MIP_STRUCTYPE_DEBUG` (診断): 前処理の最後で、行の型の割合と型の割合を 1 行ずつ出す (動きは変えない)。
//!
//! analysis/structheur_20261218/classify.py (Python 版) と同じ定義 (塊の角・時間の添字・2 段階はまだ測れないので入れていない)。

use super::problem::MipProblem;

/// MIPLIB 2017 の行の型 (この順で最初に当たったもの)
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub(crate) enum RowClass {
    Empty,
    Free,
    Singleton,
    Aggregation,
    Precedence,
    VariableBound,
    SetPartitioning,
    SetPacking,
    SetCovering,
    Cardinality,
    InvariantKnapsack,
    EquationKnapsack,
    BinPacking,
    Knapsack,
    IntegerKnapsack,
    MixedBinary,
    GeneralLinear,
}

impl RowClass {
    pub(crate) const ALL: [RowClass; 17] = [
        RowClass::Empty,
        RowClass::Free,
        RowClass::Singleton,
        RowClass::Aggregation,
        RowClass::Precedence,
        RowClass::VariableBound,
        RowClass::SetPartitioning,
        RowClass::SetPacking,
        RowClass::SetCovering,
        RowClass::Cardinality,
        RowClass::InvariantKnapsack,
        RowClass::EquationKnapsack,
        RowClass::BinPacking,
        RowClass::Knapsack,
        RowClass::IntegerKnapsack,
        RowClass::MixedBinary,
        RowClass::GeneralLinear,
    ];
    pub(crate) fn name(self) -> &'static str {
        match self {
            RowClass::Empty => "empty",
            RowClass::Free => "free",
            RowClass::Singleton => "singleton",
            RowClass::Aggregation => "aggregation",
            RowClass::Precedence => "precedence",
            RowClass::VariableBound => "variable bound",
            RowClass::SetPartitioning => "set partitioning",
            RowClass::SetPacking => "set packing",
            RowClass::SetCovering => "set covering",
            RowClass::Cardinality => "cardinality",
            RowClass::InvariantKnapsack => "invariant knapsack",
            RowClass::EquationKnapsack => "equation knapsack",
            RowClass::BinPacking => "bin packing",
            RowClass::Knapsack => "knapsack",
            RowClass::IntegerKnapsack => "integer knapsack",
            RowClass::MixedBinary => "mixed binary",
            RowClass::GeneralLinear => "general linear",
        }
    }
    /// 生きている行 (割合の分母に入る行) か
    pub(crate) fn live(self) -> bool {
        !matches!(self, RowClass::Empty | RowClass::Free)
    }
    /// 被覆・分割・詰めの集まり (structheur の表の「被覆・分割・詰め」)
    pub(crate) fn is_setppc(self) -> bool {
        matches!(self, RowClass::SetPartitioning | RowClass::SetPacking | RowClass::SetCovering | RowClass::Cardinality | RowClass::InvariantKnapsack)
    }
    /// ナップサックの集まり
    pub(crate) fn is_knap(self) -> bool {
        matches!(self, RowClass::Knapsack | RowClass::EquationKnapsack | RowClass::BinPacking | RowClass::IntegerKnapsack)
    }
    /// 変数の上下限・優先の集まり
    pub(crate) fn is_vb(self) -> bool {
        matches!(self, RowClass::VariableBound | RowClass::Precedence | RowClass::Aggregation | RowClass::Singleton)
    }
    /// 一般の線形の集まり
    pub(crate) fn is_general(self) -> bool {
        matches!(self, RowClass::MixedBinary | RowClass::GeneralLinear)
    }
}

/// 型の割合 (どれも 0〜1。閾値なし。0 なら、その型の手は回さない)
#[derive(Clone, Debug, Default)]
pub(crate) struct TypeShares {
    /// 被覆・分割・詰めの行 (set partitioning/packing/covering, cardinality, invariant knapsack) の、生きている行の中の割合
    pub(crate) setppc: f64,
    /// 割り当て: 2 値の列のうち、ちょうど 1 本の集合分割の行に入る列の割合
    pub(crate) assign: f64,
    /// 一般化割り当て (GAP): 2 値の列のうち、割り当ての列で容量の行 (knapsack, invariant knapsack, bin packing, mixed binary) にも入る列の割合
    pub(crate) gap: f64,
    /// 施設配置: 変数上限の行で 2 本以上の列を縛る 2 値の列 y と、集約した結びつきの行 (Σ a x ≤ M y + b、2 値の列 1 本と逆の向きの
    /// 2 値でない列 2 本以上) の y に縛られる列の、(固定でない列の中の) 割合
    pub(crate) facility: f64,
    /// 流れの保存: ちょうど 2 本の等式の行に、符号が逆で大きさが同じ係数で入る列 (弧) の割合
    pub(crate) arc: f64,
    /// ナップサックの行 (knapsack, equation knapsack, bin packing, integer knapsack) の割合
    pub(crate) knap: f64,
    /// 大 M の離接: 2 値 1 本と、符号が逆で大きさが同じ 2 値でない列 2 本からなる 3 列の行の割合
    pub(crate) bigm: f64,
    /// グラフ: 2 列の set packing の行 (x_u + x_v ≤ 1) の割合
    pub(crate) edge: f64,
    /// min-max: 目的が 1 列だけのとき、その列が入る行の割合 (2 列以上なら 0)
    pub(crate) minmax: f64,
    /// 変数の上下限・優先の行 (variable bound, precedence, aggregation, singleton) の割合
    pub(crate) vb: f64,
    /// 一般の線形の行 (mixed binary, general linear) の割合
    pub(crate) general: f64,
}

impl TypeShares {
    /// (名前, 割合) の組 (ログ・腕の重みの表に使う)
    pub(crate) fn named(&self) -> [(&'static str, f64); 11] {
        [
            ("setppc", self.setppc),
            ("assign", self.assign),
            ("gap", self.gap),
            ("facility", self.facility),
            ("arc", self.arc),
            ("knap", self.knap),
            ("bigm", self.bigm),
            ("edge", self.edge),
            ("minmax", self.minmax),
            ("vb", self.vb),
            ("general", self.general),
        ]
    }
}

/// 型の判定の結果
#[derive(Clone, Debug, Default)]
pub(crate) struct StructType {
    /// 行ごとの型 (`p.rows` と同じ番号)
    pub(crate) row_class: Vec<RowClass>,
    /// 行の型ごとの数 ([`RowClass::ALL`] の順)
    pub(crate) class_count: [usize; 17],
    /// 生きている行 (empty・free を除く) の数
    pub(crate) live_rows: usize,
    /// 固定でない列の数・そのうち 2 値の列の数
    pub(crate) free_cols: usize,
    pub(crate) bin_cols: usize,
    /// 2 値の列か (整数・固定でない・境界が [0, 1] の中)
    pub(crate) binary: Vec<bool>,
    /// 集合分割の行 (補変数込みで Σ = 1) の番号
    pub(crate) partition_rows: Vec<usize>,
    /// 列ごとに、入っている集合分割の行の数 (割り当ての列は 1)
    pub(crate) partition_deg: Vec<u32>,
    /// 型の割合
    pub(crate) shares: TypeShares,
}

impl StructType {
    /// 行の型の割合 (生きている行の中で)
    pub(crate) fn class_share(&self, c: RowClass) -> f64 {
        let k = RowClass::ALL.iter().position(|&x| x == c).unwrap();
        self.class_count[k] as f64 / self.live_rows.max(1) as f64
    }
}

const EPS: f64 = 1e-12;

fn is_intv(x: f64) -> bool {
    (x - x.round()).abs() < 1e-9
}

/// 行の片側 `Σ c_j x_j ≤ b` (2 値の列だけ) を、補変数で係数を全部正にしてから調べる
#[derive(PartialEq)]
enum Side {
    Pack1,
    Invk,
    BinPack,
    Knap,
    Other,
}

fn side(r: &[(usize, f64)], sgn: f64, rhs: f64) -> Side {
    let mut b = rhs;
    let mut all1 = true;
    let mut allint = true;
    let mut mx = 0.0f64;
    for &(_, a) in r {
        let c = sgn * a;
        if c < 0.0 {
            b -= c;
        }
        let c = c.abs();
        all1 &= (c - 1.0).abs() < EPS;
        allint &= is_intv(c);
        mx = mx.max(c);
    }
    if all1 {
        if (b - 1.0).abs() < 1e-9 {
            return Side::Pack1;
        }
        if b >= 2.0 - 1e-9 && is_intv(b) {
            return Side::Invk;
        }
        return Side::Other;
    }
    if is_intv(b) && allint {
        let nmx = r.iter().filter(|&&(_, a)| a.abs() == mx).count();
        if (mx - b).abs() < 1e-9 && nmx == 1 && b >= 2.0 {
            return Side::BinPack;
        }
        return Side::Knap;
    }
    Side::Other
}

/// 1 本の行の型 (MIPLIB 2017 の順)。`r` は固定の列を外した行、`lo`・`up` は固定の列を右辺へ移した後の範囲
fn row_class(r: &[(usize, f64)], lo: f64, up: f64, is_int: &[bool], binary: &[bool]) -> RowClass {
    if r.is_empty() {
        return RowClass::Empty;
    }
    if lo == f64::NEG_INFINITY && up == f64::INFINITY {
        return RowClass::Free;
    }
    if r.len() == 1 {
        return RowClass::Singleton;
    }
    if r.len() == 2 {
        let ((j1, a1), (j2, a2)) = (r[0], r[1]);
        if lo == up {
            return RowClass::Aggregation;
        }
        if is_int[j1] == is_int[j2] && binary[j1] == binary[j2] && (a1 + a2).abs() < EPS {
            return RowClass::Precedence;
        }
        if binary[j1] != binary[j2] {
            return RowClass::VariableBound;
        }
    }
    let allbin = r.iter().all(|&(j, _)| binary[j]);
    if allbin {
        if lo == up {
            if r.iter().all(|&(_, a)| (a.abs() - 1.0).abs() < EPS) {
                // 補変数込みで Σ = k
                let b = up - r.iter().filter(|&&(_, a)| a < 0.0).map(|&(_, a)| a).sum::<f64>();
                return if (b - 1.0).abs() < 1e-9 { RowClass::SetPartitioning } else { RowClass::Cardinality };
            }
            return RowClass::EquationKnapsack;
        }
        // 片側 ≥ の行で、補変数込みで Σ y ≥ 1 なら被覆 (≤ の向きに直すと invariant knapsack に見えるので先に見る)
        if up == f64::INFINITY && r.iter().all(|&(_, a)| (a.abs() - 1.0).abs() < EPS) {
            let b = lo - r.iter().filter(|&&(_, a)| a < 0.0).map(|&(_, a)| a).sum::<f64>();
            if (b - 1.0).abs() < 1e-9 {
                return RowClass::SetCovering;
            }
        }
        let s_up = (up < f64::INFINITY).then(|| side(r, 1.0, up));
        let s_lo = (lo > f64::NEG_INFINITY).then(|| side(r, -1.0, -lo));
        // 片側だけの行 (両側の不等式は mixed binary)
        let s = match (s_up, s_lo) {
            (Some(s), None) | (None, Some(s)) => s,
            _ => return RowClass::MixedBinary,
        };
        return match s {
            Side::Pack1 => RowClass::SetPacking,
            Side::Invk => RowClass::InvariantKnapsack,
            Side::BinPack => RowClass::BinPacking,
            Side::Knap => RowClass::Knapsack,
            Side::Other => RowClass::MixedBinary,
        };
    }
    if r.iter().all(|&(j, _)| is_int[j]) {
        return if r.iter().all(|&(_, a)| a > 0.0) || r.iter().all(|&(_, a)| a < 0.0) { RowClass::IntegerKnapsack } else { RowClass::GeneralLinear };
    }
    if r.iter().any(|&(j, _)| binary[j]) {
        return RowClass::MixedBinary;
    }
    RowClass::GeneralLinear
}

/// 問題の型を判定する (O(非零の数))
pub(crate) fn analyze(p: &MipProblem) -> StructType {
    let n = p.n;
    let fixed: Vec<bool> = (0..n).map(|j| p.col_lo[j] == p.col_up[j]).collect();
    let binary: Vec<bool> = (0..n).map(|j| p.is_int[j] && !fixed[j] && p.col_lo[j] >= 0.0 && p.col_up[j] <= 1.0).collect();
    let mut row_class = Vec::with_capacity(p.m);
    let mut rows_f: Vec<Vec<(usize, f64)>> = Vec::with_capacity(p.m);
    for i in 0..p.m {
        let mut sh = 0.0;
        let mut r = Vec::with_capacity(p.rows[i].len());
        for &(j, a) in &p.rows[i] {
            if a == 0.0 {
                continue;
            }
            if fixed[j] {
                sh += a * p.col_lo[j];
            } else {
                r.push((j, a));
            }
        }
        let lo = if p.row_lo[i] > f64::NEG_INFINITY { p.row_lo[i] - sh } else { f64::NEG_INFINITY };
        let up = if p.row_up[i] < f64::INFINITY { p.row_up[i] - sh } else { f64::INFINITY };
        row_class.push(row_class_eq(&r, lo, up, p, &binary));
        rows_f.push(r);
    }
    let mut class_count = [0usize; 17];
    for &c in &row_class {
        class_count[RowClass::ALL.iter().position(|&x| x == c).unwrap()] += 1;
    }
    let live: Vec<usize> = (0..p.m).filter(|&i| row_class[i].live()).collect();
    let mm = live.len().max(1) as f64;
    let free_cols = (0..n).filter(|&j| !fixed[j]).count();
    let nn = free_cols.max(1) as f64;
    let bin_cols = binary.iter().filter(|&&b| b).count();
    let nb = bin_cols.max(1) as f64;
    let frac = |f: &dyn Fn(RowClass) -> bool| live.iter().filter(|&&i| f(row_class[i])).count() as f64 / mm;
    let mut sh = TypeShares {
        setppc: frac(&|c| c.is_setppc()),
        knap: frac(&|c| c.is_knap()),
        vb: frac(&|c| c.is_vb()),
        general: frac(&|c| c.is_general()),
        ..Default::default()
    };
    // 割り当て・GAP
    let partition_rows: Vec<usize> = live.iter().copied().filter(|&i| row_class[i] == RowClass::SetPartitioning).collect();
    let mut partition_deg = vec![0u32; n];
    for &i in &partition_rows {
        for &(j, _) in &rows_f[i] {
            partition_deg[j] += 1;
        }
    }
    let mut incap = vec![false; n];
    for &i in &live {
        if matches!(row_class[i], RowClass::Knapsack | RowClass::InvariantKnapsack | RowClass::BinPacking | RowClass::MixedBinary) {
            for &(j, _) in &rows_f[i] {
                incap[j] = true;
            }
        }
    }
    let assigned = (0..n).filter(|&j| binary[j] && partition_deg[j] == 1);
    let (mut na, mut ng) = (0usize, 0usize);
    for j in assigned {
        na += 1;
        ng += incap[j] as usize;
    }
    sh.assign = na as f64 / nb;
    sh.gap = ng as f64 / nb;
    // 施設配置: 変数上限の行で y (2 値) が縛る列。2 本以上を縛る y の、縛られる列
    let mut partner: Vec<Vec<usize>> = vec![Vec::new(); n];
    for &i in &live {
        if row_class[i] == RowClass::VariableBound {
            let ((j1, _), (j2, _)) = (rows_f[i][0], rows_f[i][1]);
            let (y, x) = if binary[j1] { (j1, j2) } else { (j2, j1) };
            partner[y].push(x);
        }
    }
    let mut fl_x = vec![false; n];
    // 集約した結びつきの行 (IBAGG の型、Σ a_j x_j ≤ M y + b): 2 値の列 y が 1 本だけで、ほかの列 (2 本以上、2 値でない) の係数がどれも
    // y と逆の向き (≤ の形に直して x は正、y は負)。y = 0 で x を全部 b 以下に締めるので、x は y に縛られる (変数上限の行の集約形)。
    // neos-848589 では変数上限の行がなく、この形の行だけで施設配置の割合が 0 になっていた (GtBL の施設配置の近傍が回らない。2026-12-18)
    for &i in &live {
        let r = &rows_f[i];
        if r.len() < 3 {
            continue;
        }
        let ys: Vec<usize> = (0..r.len()).filter(|&k| binary[r[k].0]).collect();
        if ys.len() != 1 {
            continue;
        }
        let ay = r[ys[0]].1;
        let up_side = p.row_up[i] < f64::INFINITY;
        let lo_side = p.row_lo[i] > f64::NEG_INFINITY;
        // ≤ の側: x は正・y は負。≥ の側: x は負・y は正 (符号を返すと同じ形)
        let ok = |sgn: f64| sgn * ay < 0.0 && r.iter().enumerate().all(|(k, &(_, a))| k == ys[0] || sgn * a > 0.0);
        if (up_side && ok(1.0)) || (lo_side && ok(-1.0)) {
            for (k, &(j, _)) in r.iter().enumerate() {
                if k != ys[0] {
                    fl_x[j] = true;
                }
            }
        }
    }
    for y in 0..n {
        let v = &mut partner[y];
        v.sort_unstable();
        v.dedup();
        if v.len() >= 2 {
            for &x in v.iter() {
                fl_x[x] = true;
            }
        }
    }
    sh.facility = fl_x.iter().filter(|&&b| b).count() as f64 / nn;
    // 流れの保存 (弧の列)
    let eq: Vec<bool> = (0..p.m).map(|i| row_class[i].live() && p.row_lo[i] == p.row_up[i]).collect();
    let mut arc = 0usize;
    for j in 0..n {
        if fixed[j] {
            continue;
        }
        let mut e = p.cols[j].iter().filter(|&&(i, a)| a != 0.0 && eq[i]);
        if let (Some(&(_, a1)), Some(&(_, a2)), None) = (e.next(), e.next(), e.next()) {
            if a1 * a2 < 0.0 && (a1.abs() - a2.abs()).abs() < 1e-9 {
                arc += 1;
            }
        }
    }
    sh.arc = arc as f64 / nn;
    // min-max: 目的が 1 列だけのとき、その列が入る行の割合
    let objc: Vec<usize> = (0..n).filter(|&j| !fixed[j] && p.cost[j] != 0.0).collect();
    if objc.len() == 1 {
        let j = objc[0];
        sh.minmax = p.cols[j].iter().filter(|&&(i, a)| a != 0.0 && row_class[i].live()).count() as f64 / mm;
    }
    // 大 M の離接・グラフの辺
    let (mut bigm, mut edge) = (0usize, 0usize);
    for &i in &live {
        let r = &rows_f[i];
        if r.len() == 3 {
            let nbin = r.iter().filter(|&&(j, _)| binary[j]).count();
            if nbin == 1 {
                let o: Vec<f64> = r.iter().filter(|&&(j, _)| !binary[j]).map(|&(_, a)| a).collect();
                if (o[0] + o[1]).abs() < 1e-9 {
                    bigm += 1;
                }
            }
        }
        if row_class[i] == RowClass::SetPacking && r.len() == 2 {
            edge += 1;
        }
    }
    sh.bigm = bigm as f64 / mm;
    sh.edge = edge as f64 / mm;
    StructType { row_class, class_count, live_rows: live.len(), free_cols, bin_cols, binary, partition_rows, partition_deg, shares: sh }
}

fn row_class_eq(r: &[(usize, f64)], lo: f64, up: f64, p: &MipProblem, binary: &[bool]) -> RowClass {
    row_class(r, lo, up, &p.is_int, binary)
}

/// `ENOMOTO_MIP_STRUCTYPE_DEBUG`: 行の型の割合と型の割合を出す
pub(crate) fn debug_print(p: &MipProblem) {
    if env_str!("ENOMOTO_MIP_STRUCTYPE_DEBUG").is_none() {
        return;
    }
    let t0 = std::time::Instant::now();
    let st = analyze(p);
    let mut cls: Vec<String> = RowClass::ALL
        .iter()
        .zip(st.class_count.iter())
        .filter(|&(c, &k)| k > 0 && c.live())
        .map(|(c, &k)| format!("{} {:.3}", c.name(), k as f64 / st.live_rows.max(1) as f64))
        .collect();
    cls.sort();
    eprintln!("MIP: [structype] {} live rows, {} free columns ({} binary); row classes: {}", st.live_rows, st.free_cols, st.bin_cols, cls.join(", "));
    let ty: Vec<String> = st.shares.named().iter().map(|(k, v)| format!("{k} {v:.4}")).collect();
    eprintln!("MIP: [structype] type shares: {} ({:.3}s)", ty.join(", "), t0.elapsed().as_secs_f64());
}

#[cfg(test)]
mod tests {
    use super::*;

    fn prob(n: usize, rows: Vec<Vec<(usize, f64)>>, lo: Vec<f64>, up: Vec<f64>, is_int: Vec<bool>, cost: Vec<f64>, cub: Vec<f64>) -> MipProblem {
        MipProblem::from_rows(vec![0.0; n], cub, cost, 0.0, 1.0, is_int, rows, lo, up)
    }

    #[test]
    fn classes_and_assignment() {
        // 列 0..4 は 2 値、列 4 は連続 [0, 10]
        let inf = f64::INFINITY;
        let p = prob(
            5,
            vec![
                vec![(0, 1.0), (1, 1.0)],                       // 0: x0 + x1 = 1 (2 列の等式は aggregation)
                vec![(0, 1.0), (1, 1.0), (2, 1.0)],             // 1: = 1 → set partitioning
                vec![(0, 1.0), (1, -1.0), (2, 1.0)],            // 2: x0 − x1 + x2 ≤ 0 → 補変数で x0 + x̄1 + x2 ≤ 1 → set packing
                vec![(0, 1.0), (1, 1.0), (3, 1.0)],             // 3: ≥ 1 → set covering
                vec![(0, 3.0), (2, 4.0), (3, 5.0)],             // 4: ≤ 7 → knapsack
                vec![(4, 1.0), (3, -10.0)],                     // 5: x4 ≤ 10 x3 → variable bound
                vec![(0, 1.0), (1, 1.0), (2, 1.0), (3, 1.0)],   // 6: = 2 → cardinality
                vec![(0, 2.0), (1, 2.0), (2, 2.0), (3, 2.0)],   // 7: ≤ 2 (係数 2) → knapsack (全部 1 でない)
            ],
            vec![1.0, 1.0, -inf, 1.0, -inf, -inf, 2.0, -inf],
            vec![1.0, 1.0, 0.0, inf, 7.0, 0.0, 2.0, 2.0],
            vec![true, true, true, true, false],
            vec![1.0, 0.0, 0.0, 0.0, 0.0],
            vec![1.0, 1.0, 1.0, 1.0, 10.0],
        );
        let st = analyze(&p);
        use RowClass::*;
        assert_eq!(st.row_class, vec![Aggregation, SetPartitioning, SetPacking, SetCovering, Knapsack, VariableBound, Cardinality, Knapsack]);
        assert_eq!(st.partition_rows, vec![1]);
        // 2 値の列 4 本のうち、分割の行 1 本だけに入るのは 0, 1, 2 (3 本)。容量 (knapsack) の行にも入るのは 0, 1, 2 (行 7) と 3 は分割に入らない
        assert!((st.shares.assign - 0.75).abs() < 1e-12);
        assert!((st.shares.gap - 0.75).abs() < 1e-12);
        assert!(st.shares.minmax > 0.0);
    }

    #[test]
    fn aggregated_linking_row_counts_as_facility() {
        // x0 + 2 x1 + 3 x2 ≤ 10 y (y = 列 3、2 値)。x は連続 [0, 10]
        let inf = f64::INFINITY;
        let p = MipProblem::from_rows(
            vec![0.0; 4],
            vec![10.0, 10.0, 10.0, 1.0],
            vec![0.0, 0.0, 0.0, 1.0],
            0.0,
            1.0,
            vec![false, false, false, true],
            vec![vec![(0, 1.0), (1, 2.0), (2, 3.0), (3, -10.0)], vec![(0, 1.0), (1, 1.0), (2, 1.0)]],
            vec![-inf, 1.0],
            vec![0.0, inf],
        );
        let st = analyze(&p);
        assert!((st.shares.facility - 0.75).abs() < 1e-12, "{}", st.shares.facility);
    }

    #[test]
    fn fixed_columns_move_to_rhs() {
        // x0 + x1 + x2 = 2 で x2 が 1 に固定 → x0 + x1 = 1 (2 列の等式なので aggregation)。x0 + x1 + x2 + x3 = 2 → x0 + x1 + x3 = 1 で set partitioning
        let p = MipProblem::from_rows(
            vec![0.0, 0.0, 1.0, 0.0],
            vec![1.0; 4],
            vec![0.0; 4],
            0.0,
            1.0,
            vec![true; 4],
            vec![vec![(0, 1.0), (1, 1.0), (2, 1.0)], vec![(0, 1.0), (1, 1.0), (2, 1.0), (3, 1.0)]],
            vec![2.0, 2.0],
            vec![2.0, 2.0],
        );
        let st = analyze(&p);
        assert_eq!(st.row_class, vec![RowClass::Aggregation, RowClass::SetPartitioning]);
        assert_eq!(st.free_cols, 3);
    }
}
