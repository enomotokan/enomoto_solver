//! 分枝切除法が扱う問題データ (最小化形、行は `row_lo <= a_i x <= row_up` の範囲制約)。

use crate::types::{ConstraintRow, Objective, RowSense, Sense, VarType, VariableData};

/// 整数変数の境界を丸めるときの許容誤差。
pub const INT_ROUND_TOL: f64 = 1e-6;

/// 整数の値の丸めの余裕: [`INT_ROUND_TOL`] と、値の大きさに比例する丸めの分 4 ε |v| (`normalize_integer_rows` の右辺と同じ見積もり) の大きい方。
/// 1e10 の大きさの引き算は 1e-6 より大きくずれうる。|v| が約 1e9 までは 1e-6 だけのときとビットまで同じ。整数でない値は |v| < 2^52 なので、
/// 余裕は 1/4 で止める (1/2 だと 2^52 より上の整数から引いた値が偶数丸めで隣の整数になる)
#[inline(always)]
pub(crate) fn int_slack(v: f64) -> f64 {
    INT_ROUND_TOL.max(4.0 * f64::EPSILON * v.abs()).min(0.25)
}

/// 整数だけを取る列・行の下限 `v` を整数にする。切り上げるが、計算の丸めで整数をわずかに越えた値 (−14 が −13.999999999999998 になったもの) はその整数に
/// 戻す。許容なしの切り上げは、その整数の値を失う (analysis/preswap_20270102 の 4 節)。整数の値と無限はそのまま
#[inline(always)]
pub(crate) fn int_lo(v: f64) -> f64 {
    (v - int_slack(v)).ceil()
}

/// 整数だけを取る列・行の上限 `v` を整数にする ([`int_lo`] の逆向き)
#[inline(always)]
pub(crate) fn int_up(v: f64) -> f64 {
    (v + int_slack(v)).floor()
}

/// 写しの間で共有し、書くときに初めて分ける入れ物 (`Arc::make_mut`)。問題の行・列の表は求解の中で何枚も写す (元の問題の空間での確かめ・
/// 対称性の行を足す前の問題・ヒューリスティクス・木のスレッド) のに、ほとんどの写しは読むだけなので、深く写すと大きい問題で 1 枚 数百 MB を
/// 取っていた (neos-3402454-bohle の 4T で約 400 MB × 5 枚。analysis/memtree_20261224 の 5.17 節)。読み書きの仕方は中身と同じ
#[derive(Default)]
pub struct Shared<T>(std::sync::Arc<T>);

impl<T> Clone for Shared<T> {
    fn clone(&self) -> Self {
        Shared(self.0.clone())
    }
}

impl<T: std::fmt::Debug> std::fmt::Debug for Shared<T> {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        self.0.fmt(f)
    }
}

impl<T> From<T> for Shared<T> {
    fn from(v: T) -> Self {
        Shared(std::sync::Arc::new(v))
    }
}

impl<T> std::ops::Deref for Shared<T> {
    type Target = T;
    #[inline]
    fn deref(&self) -> &T {
        &self.0
    }
}

impl<T: Clone> std::ops::DerefMut for Shared<T> {
    #[inline]
    fn deref_mut(&mut self) -> &mut T {
        std::sync::Arc::make_mut(&mut self.0)
    }
}

impl<T> Shared<T> {
    /// 共有の中身 (LP が問題の行をそのまま持つときに使う。[`crate::simplex::mip_lp::TwoStageLp::new_arc`])
    pub fn arc(&self) -> &std::sync::Arc<T> {
        &self.0
    }
}

impl<T: Clone> Shared<T> {
    /// 中身を取り出す (ほかに写しがなければ写さない)
    pub fn into_inner(self) -> T {
        std::sync::Arc::unwrap_or_clone(self.0)
    }
}

/// 同じものを共有していれば中身を見ずに等しい
impl<T: PartialEq> PartialEq for Shared<T> {
    fn eq(&self, o: &Self) -> bool {
        std::sync::Arc::ptr_eq(&self.0, &o.0) || self.0 == o.0
    }
}

impl<'a, T> IntoIterator for &'a Shared<Vec<T>> {
    type Item = &'a T;
    type IntoIter = std::slice::Iter<'a, T>;
    fn into_iter(self) -> Self::IntoIter {
        self.0.iter()
    }
}

/// MIP の問題データ。目的は常に最小化 (`cost` は最大化なら符号反転済み)。
#[derive(Debug, Clone)]
pub struct MipProblem {
    /// 列 (変数) の数。
    pub n: usize,
    /// 行の数。
    pub m: usize,
    /// 列の下限・上限 (整数列は丸め済み)。
    pub col_lo: Vec<f64>,
    pub col_up: Vec<f64>,
    /// 最小化形の費用。
    pub cost: Vec<f64>,
    /// 目的の定数項 (最小化形)。
    pub offset: f64,
    /// 元の向きに戻すときの符号 (最小化 +1、最大化 -1)。
    pub sense_sign: f64,
    /// 整数列か。
    pub is_int: Vec<bool>,
    /// 行 (列番号の昇順の (列, 係数))。
    pub rows: Shared<Vec<Vec<(usize, f64)>>>,
    /// 行の下限・上限。
    pub row_lo: Vec<f64>,
    pub row_up: Vec<f64>,
    /// 列方向の表現 (列 → (行, 係数))。
    pub cols: Shared<Vec<Vec<(usize, f64)>>>,
    /// プロービングで見つけた 0-1 列の含意を、同時には真にならない文字の組として持つ (文字 `2j` は `x_j = 1`、
    /// `2j + 1` は `x_j = 0`)。衝突グラフ ([`super::clique::CliqueGraph`]) の辺に加える。
    pub conflict_edges: Vec<(u32, u32)>,
    /// 試作 `ENOMOTO_MIP_TREEEDGE` ([`super::treeedge`]): 上の組の隣接。木が初めて使うときに作り、全部のスレッドで共有する
    pub(crate) tree_adj: std::sync::OnceLock<std::sync::Arc<super::treeedge::Adj>>,
    /// 試作 `ENOMOTO_MIP_FJ_EJECT` ([`super::fjeject`]) のクリークの表
    pub(crate) fj_eject: super::fjeject::Cache,
    /// プロービングで見つけた含意 `x_j = v ⇒ x_k <= b` (上限) / `x_k >= b` (下限): (j, v, k, 上限か, b)。
    /// implied bound カットの分離に使う。
    pub implied_bounds: Vec<(u32, bool, u32, bool, f64)>,
    /// 行の非零の数と整数列の数 (`from_rows` で数える。作った後に `rows`・`is_int` を変えるなら数え直すこと)。
    pub nnz: usize,
    pub nint: usize,
    /// 前処理の最後 (ROWCLEAN の後・対称性の検出の前) に作り、分枝切除法の全スレッドで共有する構造 ([`PreStruct`]、`super::build_prestruct`)。
    /// `from_rows` では空 (サブ MIP・再スタートの後の作り直しでは、また前処理の最後を通ったときに作る)
    pub(crate) pre: Option<std::sync::Arc<PreStruct>>,
    /// `ENOMOTO_MIP_FINALDROP`: 今の列 -> 落とす前の列の番号 ([`crate::simplex::ColTags`])。LP の費用の揺らしだけが使う。`from_rows` では空
    pub(crate) col_tags: crate::simplex::ColTags,
    /// 同じ試作: 落とした固定列のうちの整数列の数 ([`Self::nint_full`])。`from_rows` では 0
    pub(crate) lost_int: usize,
}

/// 前処理の最後 (ROWCLEAN の後・対称性の検出の前) に作り、分枝切除法の全スレッドで共有する構造 ([`MipProblem::pre`])。
/// 欄ごとに `Option` で、使う側は空ならその場で作る形に戻る。対称性の行を足す ([`super::add_symmetry_rows`]) ときは引き継ぎ、
/// 双子の列を併合する ([`super::merge_twin_classes`]) ときは変数上下限を作り直す
#[derive(Default, Clone)]
pub(crate) struct PreStruct {
    /// 変数上下限 ([`super::cuts::VarBounds::from_rows`] の結果。p の行だけから決まる)。`ENOMOTO_MIP_PRE_VB=0` で作らない (使う側がその場で作る前の形)
    pub(crate) vb: Option<std::sync::Arc<super::cuts::VarBounds>>,
    /// 試作 `ENOMOTO_MIP_DEPDROP=s` (analysis/nodewarm_20261129 の 14 節): 多品種フローの網と、消した従属な等式 ([`super::mcf::McfPre`])
    pub(crate) mcf: Option<std::sync::Arc<super::mcf::McfPre>>,
    /// 試作 `ENOMOTO_MIP_DEPDROP=s`: クリーク (衝突) のグラフ。従属な等式を消す前の行から作る (割り当て型の問題で消える Σx = 1 のクリークを残す)。
    /// 双子の併合で列を消したら捨てる (併合した列が 0-1 でなくなりうる)。無ければ分離がその場で作る
    pub(crate) clique: Option<std::sync::Arc<super::clique::CliqueGraph>>,
    /// 試作 `ENOMOTO_MIP_DEPDROP` の `h` (既定オフ、analysis/candabl_20261202 9 節): `s` で MIP の行から消した従属な等式 (係数・右辺)。
    /// 行の違反を数える局所探索 (FJ・Local-MIP) には、これを足した問題 ([`MipProblem::with_dep_rows`]) を渡す
    pub(crate) dep_rows: Option<std::sync::Arc<Vec<(Vec<(usize, f64)>, f64)>>>,
    /// 試作 `ENOMOTO_MIP_VBCUT` ([`super::separation::vbcut`]): 材料を足した変数上下限の表。外側の最初の分離で 1 度だけ作り、全スレッドで使う
    pub(crate) vbx: std::sync::OnceLock<std::sync::Arc<super::cuts::VarBounds>>,
}

impl MipProblem {
    /// 列の数で決まる線に使う列の数。解く直前に固定列を落とした問題 (`ENOMOTO_MIP_FINALDROP`) では落とす前の数、ほかは `n`。
    /// 前処理は固定した列を番号ごと残し、線はその数で合わせてあるので、落としても同じ線にする
    pub(crate) fn n_full(&self) -> usize {
        self.col_tags.as_deref().map_or(self.n, |t| t.1)
    }

    /// 整数列の数で決まる線・固定率に使う整数列の数 ([`Self::n_full`] と同じ理由。固定率は落とした列を固定済みと数える)
    pub(crate) fn nint_full(&self) -> usize {
        self.nint + self.lost_int
    }

    /// 前処理の最後の構造の MCF の欄 ([`PreStruct::mcf`])
    pub(crate) fn mcf_pre(&self) -> Option<&std::sync::Arc<super::mcf::McfPre>> {
        self.pre.as_ref()?.mcf.as_ref()
    }

    /// 前処理の最後の構造 ([`Self::pre`]) を写して `f` で書き換える (無ければ空から作る)
    pub(crate) fn update_pre(&mut self, f: impl FnOnce(&mut PreStruct)) {
        let mut s = self.pre.as_deref().cloned().unwrap_or_default();
        f(&mut s);
        self.pre = Some(std::sync::Arc::new(s));
    }
}

impl MipProblem {
    /// 試作 `ENOMOTO_MIP_DEPDROP` の `h`: 前処理の最後に消した従属な等式 ([`PreStruct::dep_rows`]) を行の後ろに足した写し。消した行は残りの等式の
    /// 一次結合なので、実行可能な点の集合は `self` と同じ (列も同じ)。局所探索 (行の違反を数える) の地形だけが消す前に戻る。
    /// 消した行がない・列の番号が合わない (列を消す段の後) なら `None`
    pub(crate) fn with_dep_rows(&self) -> Option<MipProblem> {
        let d = self.pre.as_ref()?.dep_rows.as_ref()?;
        if d.is_empty() || d.iter().any(|(r, _)| r.iter().any(|&(j, _)| j >= self.n)) {
            return None;
        }
        let mut rows = self.rows.clone();
        let mut lo = self.row_lo.clone();
        let mut up = self.row_up.clone();
        for (r, b) in d.iter() {
            rows.push(r.clone());
            lo.push(*b);
            up.push(*b);
        }
        let mut q = MipProblem::from_rows(self.col_lo.clone(), self.col_up.clone(), self.cost.clone(), self.offset, self.sense_sign, self.is_int.clone(), rows, lo, up);
        q.conflict_edges.clone_from(&self.conflict_edges);
        q.implied_bounds.clone_from(&self.implied_bounds);
        q.pre.clone_from(&self.pre);
        Some(q)
    }
}

impl std::fmt::Debug for PreStruct {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str("PreStruct { .. }")
    }
}

impl MipProblem {
    /// 含意 (`conflict_edges`・`implied_bounds`) を除いた写し (試作 `ENOMOTO_MIP_GAP4` の `o`: 対称性の扱いの前の問題 `orig` は実行可能性の
    /// 確かめにしか使わないのに、木の各スレッドが深く写していた。neos-957323 では含意が大きく、写し 1 つで数百 MB)
    pub fn clone_without_implications(&self) -> MipProblem {
        MipProblem {
            n: self.n,
            m: self.m,
            col_lo: self.col_lo.clone(),
            col_up: self.col_up.clone(),
            cost: self.cost.clone(),
            offset: self.offset,
            sense_sign: self.sense_sign,
            is_int: self.is_int.clone(),
            rows: self.rows.clone(),
            row_lo: self.row_lo.clone(),
            row_up: self.row_up.clone(),
            cols: self.cols.clone(),
            conflict_edges: Vec::new(),
            tree_adj: Default::default(),
            fj_eject: Default::default(),
            implied_bounds: Vec::new(),
            nnz: self.nnz,
            nint: self.nint,
            pre: self.pre.clone(),
            col_tags: self.col_tags.clone(),
            lost_int: self.lost_int,
        }
    }

    /// 診断用: 自由 MPS 形式で書き出す (最小化形の費用と定数項、行の範囲は RANGES、整数列は MARKER)。
    pub fn write_mps(&self, path: &str) -> std::io::Result<()> {
        use std::fmt::Write as _;
        let mut o = String::new();
        let _ = writeln!(o, "NAME sub\nROWS\n N obj");
        let mut kind = Vec::with_capacity(self.m);
        for i in 0..self.m {
            let (l, u) = (self.row_lo[i], self.row_up[i]);
            let k = if l == u { 'E' } else if l.is_finite() && !u.is_finite() { 'G' } else { 'L' };
            kind.push(k);
            let _ = writeln!(o, " {k} r{i}");
        }
        let _ = writeln!(o, "COLUMNS");
        let mut cols: Vec<Vec<(usize, f64)>> = vec![Vec::new(); self.n];
        for (i, r) in self.rows.iter().enumerate() {
            for &(j, a) in r {
                cols[j].push((i, a));
            }
        }
        let mut in_int = false;
        for j in 0..self.n {
            if self.is_int[j] != in_int {
                let _ = writeln!(o, " M{j} 'MARKER' '{}'", if self.is_int[j] { "INTORG" } else { "INTEND" });
                in_int = self.is_int[j];
            }
            if self.cost[j] != 0.0 {
                let _ = writeln!(o, " c{j} obj {:.17e}", self.cost[j]);
            }
            for &(i, a) in &cols[j] {
                let _ = writeln!(o, " c{j} r{i} {a:.17e}");
            }
            if self.cost[j] == 0.0 && cols[j].is_empty() {
                let _ = writeln!(o, " c{j} obj 0");
            }
        }
        if in_int {
            let _ = writeln!(o, " Mend 'MARKER' 'INTEND'");
        }
        let _ = writeln!(o, "RHS");
        if self.offset != 0.0 {
            let _ = writeln!(o, " rhs obj {:.17e}", -self.offset);
        }
        for i in 0..self.m {
            let v = if kind[i] == 'G' { self.row_lo[i] } else if self.row_up[i].is_finite() { self.row_up[i] } else { 0.0 };
            if v != 0.0 {
                let _ = writeln!(o, " rhs r{i} {v:.17e}");
            }
        }
        let _ = writeln!(o, "RANGES");
        for i in 0..self.m {
            if kind[i] == 'L' && self.row_lo[i].is_finite() && self.row_up[i].is_finite() {
                let _ = writeln!(o, " rng r{i} {:.17e}", self.row_up[i] - self.row_lo[i]);
            }
            if kind[i] == 'L' && !self.row_up[i].is_finite() {
                // 両側とも無限の行 (自由な行) は L 0 + 範囲なしにはできないので、大きな右辺にする
            }
        }
        let _ = writeln!(o, "BOUNDS");
        for j in 0..self.n {
            let (l, u) = (self.col_lo[j], self.col_up[j]);
            if l == u {
                let _ = writeln!(o, " FX bnd c{j} {l:.17e}");
                continue;
            }
            if l.is_finite() {
                let _ = writeln!(o, " LO bnd c{j} {l:.17e}");
            } else {
                let _ = writeln!(o, " MI bnd c{j}");
            }
            if u.is_finite() {
                let _ = writeln!(o, " UP bnd c{j} {u:.17e}");
            } else if self.is_int[j] {
                let _ = writeln!(o, " PL bnd c{j}");
            }
        }
        let _ = writeln!(o, "ENDATA");
        std::fs::write(path, o)
    }
}

impl MipProblem {
    /// モデルの変数・目的・制約から作る。整数列の境界は丸める。
    pub fn from_model(variables: &[VariableData], objective: &Objective, constraints: &[ConstraintRow]) -> Self {
        let n = variables.len();
        let sense_sign = match objective.sense {
            Sense::Minimize => 1.0,
            Sense::Maximize => -1.0,
        };
        let mut cost = vec![0.0; n];
        for (&j, &v) in &objective.expr.coeffs {
            cost[j] += sense_sign * v;
        }
        let offset = sense_sign * objective.expr.constant;
        let is_int: Vec<bool> = variables.iter().map(|v| v.vtype == VarType::Integer).collect();
        let mut col_lo: Vec<f64> = variables.iter().map(|v| v.lb).collect();
        let mut col_up: Vec<f64> = variables.iter().map(|v| v.ub).collect();
        for j in 0..n {
            if is_int[j] {
                if col_lo[j].is_finite() {
                    col_lo[j] = int_lo(col_lo[j]);
                }
                if col_up[j].is_finite() {
                    col_up[j] = int_up(col_up[j]);
                }
            }
        }
        let mut rows = Vec::with_capacity(constraints.len());
        let mut row_lo = Vec::with_capacity(constraints.len());
        let mut row_up = Vec::with_capacity(constraints.len());
        for c in constraints {
            let row = crate::sparse::collect_with_capacity(c.expr.coeffs.len(), c.expr.coeffs.iter().filter(|&(_, &v)| v != 0.0).map(|(&j, &v)| (j, v)));
            let rhs = c.rhs - c.expr.constant;
            let (lo, up) = match c.sense {
                RowSense::Le => (f64::NEG_INFINITY, rhs),
                RowSense::Ge => (rhs, f64::INFINITY),
                RowSense::Eq => (rhs, rhs),
            };
            rows.push(row);
            row_lo.push(lo);
            row_up.push(up);
        }
        Self::from_rows(col_lo, col_up, cost, offset, sense_sign, is_int, rows, row_lo, row_up)
    }

    /// 行データの列方向の表現 (列 → (行, 係数)、行の昇順)。列の長さを先に数えて、ちょうどの大きさで確保する
    /// (足しながら倍々に伸ばすと 3〜4 割の余白が残る)
    pub(crate) fn columns_of(n: usize, rows: &[Vec<(usize, f64)>]) -> Vec<Vec<(usize, f64)>> {
        let mut len = vec![0u32; n];
        for r in rows {
            for &(j, _) in r {
                len[j] += 1;
            }
        }
        let mut cols: Vec<Vec<(usize, f64)>> = len.iter().map(|&k| Vec::with_capacity(k as usize)).collect();
        for (i, r) in rows.iter().enumerate() {
            for &(j, v) in r {
                cols[j].push((i, v));
            }
        }
        cols
    }

    /// 行データから作る (列方向の表現をここで作る)。
    #[allow(clippy::too_many_arguments)]
    pub fn from_rows(
        col_lo: Vec<f64>,
        col_up: Vec<f64>,
        cost: Vec<f64>,
        offset: f64,
        sense_sign: f64,
        is_int: Vec<bool>,
        rows: impl Into<Shared<Vec<Vec<(usize, f64)>>>>,
        row_lo: Vec<f64>,
        row_up: Vec<f64>,
    ) -> Self {
        let rows: Shared<Vec<Vec<(usize, f64)>>> = rows.into();
        let cols = Self::columns_of(col_lo.len(), &rows).into();
        Self::from_rows_cols(col_lo, col_up, cost, offset, sense_sign, is_int, rows, cols, row_lo, row_up)
    }

    /// [`Self::from_rows`] の本体。`cols` は `rows` の列方向の表現 ([`Self::columns_of`])
    #[allow(clippy::too_many_arguments)]
    pub(crate) fn from_rows_cols(
        col_lo: Vec<f64>,
        col_up: Vec<f64>,
        cost: Vec<f64>,
        offset: f64,
        sense_sign: f64,
        is_int: Vec<bool>,
        rows: Shared<Vec<Vec<(usize, f64)>>>,
        cols: Shared<Vec<Vec<(usize, f64)>>>,
        row_lo: Vec<f64>,
        row_up: Vec<f64>,
    ) -> Self {
        let n = col_lo.len();
        let m = rows.len();
        // 整数列の境界は整数に丸める (伝播・カットは整数列の境界が整数であることを前提にする。前処理の伝播は
        // 整数でない境界を返しうる)。丸めて下限 > 上限になれば実行不能で、定義域が検出する。
        let (mut col_lo, mut col_up) = (col_lo, col_up);
        for j in 0..n {
            if is_int[j] {
                if col_lo[j].is_finite() {
                    col_lo[j] = int_lo(col_lo[j]);
                }
                if col_up[j].is_finite() {
                    col_up[j] = int_up(col_up[j]);
                }
            }
        }
        debug_assert_eq!(cols.len(), n);
        let nnz = rows.iter().map(|r| r.len()).sum();
        let nint = is_int.iter().filter(|&&b| b).count();
        MipProblem { n, m, col_lo, col_up, cost, offset, sense_sign, is_int, rows, row_lo, row_up, cols, conflict_edges: Vec::new(), tree_adj: Default::default(), fj_eject: Default::default(), implied_bounds: Vec::new(), nnz, nint, pre: None, col_tags: None, lost_int: 0 }
    }

    /// 整数列と暗黙の整数列 (連続列だが、整数解では必ず整数値になるもの) の印。カット生成で整数として扱う
    /// (分枝はしない)。等式行 `a_j x_j + sum_k a_k x_k = b` で、他の列がすべて (暗黙の) 整数、
    /// `a_k / a_j` と `b / a_j` がすべて整数なら `x_j` は暗黙の整数 (HiGHS の implied integer の主側の判定)。
    /// 双対側の判定 (HiGHS の dual implied integer): 費用が非零で 1 本の不等式行にしか現れない列は、最適解では
    /// 境界か、費用を下げる向きに効く行の側を等号にする値を取るので、境界 (有限のもの) が整数で、その行の側と
    /// 他の列が同じ条件を満たせば暗黙の整数 (どの最適解でも整数値。`ENOMOTO_MIP_NO_DUAL_IMPLINT` で使わない)。
    /// 新しく印のついた列から更に判定が進むので、変化がなくなるまで繰り返す。
    pub fn implied_integers(&self) -> Vec<bool> {
        self.implied_integers_opt(env_str!("ENOMOTO_MIP_NO_DUAL_IMPLINT").is_none() && !super::sumcut::lossless())
    }

    /// [`Self::implied_integers`] の本体 (`dual` で双対側の判定を使うか。診断で主側だけの本数を数えるのにも使う)。
    pub fn implied_integers_opt(&self, dual: bool) -> Vec<bool> {
        let loose = implbtol();
        let mark = self.implied_integers_tol(dual, loose);
        // 診断 `ENOMOTO_MIP_IMPLBTOL_LOG`: 許容を合わせたことで増えた列 (と、そのうち費用のある列) の数
        if loose && env_str!("ENOMOTO_MIP_IMPLBTOL_LOG").is_some() {
            let old = self.implied_integers_tol(dual, false);
            let new: Vec<usize> = (0..self.n).filter(|&j| mark[j] && !old[j]).collect();
            if !new.is_empty() {
                let j = new[0];
                eprintln!("IMPLBTOL: n {} new {} costed {} (e.g. column {j} [{:?}, {:?}])", self.n, new.len(), new.iter().filter(|&&j| self.cost[j] != 0.0).count(), self.col_lo[j], self.col_up[j]);
            }
        }
        mark
    }

    /// 暗黙の整数の判定の 1 行分: 行 `i` を列 `j` の係数 `a` で割ると、ほかの列 (`mark` = (暗黙の) 整数) の係数と辺 `sides` が整数か。
    /// 整数なら、行の式で決まる `x_j` が整数から離れうる幅を返す。係数の比の端数には列の値を掛ける: 比 1 + 1e-10 を 1 と見ると、値 1e6 の列で
    /// 1e-4 離れ、整数とみなした `x_j` の境界や活動量の丸めが解を切る (analysis/preswap_20270102 の 6.3 節)。幅の線は、比の端数と同じ 1e-9。整数の許容 1e-6 では足りない:
    /// カットの係数が離れを増幅し、離れ 5.8e-7 の列で正しい解を 0.05 破るカットができた。
    /// 倍精度の丸めほどの端数 (4 ε) はデータの書き表し方の分なので数えない (列が無限でもよい)。`ENOMOTO_T_IMPLINT_RANGE=0` で以前の動き
    fn implint_err(&self, i: usize, j: usize, a: f64, sides: [f64; 2], mark: &[bool], off: &[f64]) -> Option<f64> {
        let frac = |v: f64| (v - v.round()).abs();
        let integral = |v: f64| frac(v) <= (1e-9 * v.abs().max(1.0)).min(1e-6);
        if sides.iter().any(|&v| v.is_finite() && !integral(v / a)) || self.rows[i].iter().any(|&(k, b)| k != j && !(mark[k] && integral(b / a))) {
            return None;
        }
        if tunable!("ENOMOTO_T_IMPLINT_RANGE", 1usize, usize) == 0 {
            return Some(0.0);
        }
        let part = |v: f64| if frac(v) > 4.0 * f64::EPSILON * v.abs() { frac(v) } else { 0.0 };
        let mut e = sides.iter().filter(|v| v.is_finite()).fold(0.0f64, |m, &v| m.max(part(v / a)));
        for &(k, b) in &self.rows[i] {
            let q = b / a;
            if k != j {
                e += q.abs() * off[k];
                if part(q) > 0.0 {
                    e += part(q) * self.col_lo[k].abs().max(self.col_up[k].abs());
                }
            }
        }
        (e <= 1e-9).then_some(e)
    }

    /// [`Self::implied_integers_opt`] の中身。`loose` なら、伝播がちょうど緩めた分だけずれた境界を整数とみなす ([`integral_bound`])
    fn implied_integers_tol(&self, dual: bool, loose: bool) -> Vec<bool> {
        let mut mark = self.is_int.clone();
        // 印を付けた連続列の値が整数から離れうる幅 ([`Self::implint_err`])
        let mut off = vec![0.0f64; self.n];
        loop {
            let mut changed = false;
            for j in 0..self.n {
                if mark[j] {
                    continue;
                }
                // どの規則でも、使った行での整数からの離れの最大
                let mut e = 0.0f64;
                let mut row_ok = |i: usize, a: f64, sides: [f64; 2]| {
                    let r = self.implint_err(i, j, a, sides, &mark, &off);
                    e = e.max(r.unwrap_or(0.0));
                    r.is_some()
                };
                let ok = self.cols[j].iter().any(|&(i, a)| self.row_lo[i] == self.row_up[i] && row_ok(i, a, [self.row_lo[i]; 2])) || (dual && dual_implint_multi_h() && {
                    // 試作 `ENOMOTO_MIP_DUAL_IMPLINT_MULTI` の `h` (HiGHS の `HPresolve::isImpliedInteger` の双対側と同じ範囲): 費用を問わず、
                    // 列の入る全部の行の有限の両側の辺が side / a で整数、他の列が (暗黙の) 整数で係数の比も整数、列の境界も整数なら暗黙の整数
                    // (他の列を整数に決めると x_j のとれる範囲の両端は整数なので、x_j を整数に動かした解が必ずある。費用が 0 でもよい)
                    let ok = !self.cols[j].is_empty()
                        && [self.col_lo[j], self.col_up[j]].iter().all(|&v| !v.is_finite() || integral_bound(v, loose))
                        && self.cols[j].iter().all(|&(i, a)| row_ok(i, a, [self.row_lo[i], self.row_up[i]]));
                    if ok && env_str!("ENOMOTO_MIP_DUAL_IMPLINT_MULTI_LOG").is_some() {
                        eprintln!("IMPLINT_MULTI h: column {j} ({} rows)", self.cols[j].len());
                    }
                    ok
                }) || (dual && self.cols[j].len() > 1 && self.cost[j] != 0.0 && dual_implint_multi() && {
                    // `ENOMOTO_MIP_DUAL_IMPLINT_MULTI` (2026-12-14 から既定で入、analysis/cutgap_20261213 の 10.3 節): 1 本の行の判定を、列の入るどの行でも
                    // 成り立つ形に広げる。費用を下げる向きに x_j を動かすのを止める側 (行ごとに上の `side` と同じ) が、どの行でも無限か
                    // 整数 (side / a が整数) で、他の列が (暗黙の) 整数で係数の比も整数なら、最適解の x_j は境界か、ある行の側を等号に
                    // する値なので整数。assign1-5-8 の超過分の列 (5 本の行に入る) を HiGHS は implied integer と見なす
                    let ok = [self.col_lo[j], self.col_up[j]].iter().all(|&v| !v.is_finite() || integral_bound(v, loose))
                        && self.cols[j].iter().all(|&(i, a)| {
                            let side = if (self.cost[j] > 0.0) == (a > 0.0) { self.row_lo[i] } else { self.row_up[i] };
                            row_ok(i, a, [side; 2])
                        });
                    // 診断 `ENOMOTO_MIP_DUAL_IMPLINT_MULTI_LOG`: 広げた判定で印がついた列を出す (fuzz で判定が働いたかを数える)
                    if ok && env_str!("ENOMOTO_MIP_DUAL_IMPLINT_MULTI_LOG").is_some() {
                        eprintln!("IMPLINT_MULTI: column {j} ({} rows)", self.cols[j].len());
                    }
                    ok
                }) || (dual && self.cols[j].len() == 1 && self.cost[j] != 0.0 && {
                    let (i, a) = self.cols[j][0];
                    // 費用を下げる向きに x_j を動かすのを止める行の側: c > 0 なら x_j を減らすので、a > 0 なら行の値が
                    // 減って下側、a < 0 なら上側で止まる (c < 0 なら逆)
                    let side = if (self.cost[j] > 0.0) == (a > 0.0) { self.row_lo[i] } else { self.row_up[i] };
                    [self.col_lo[j], self.col_up[j]].iter().all(|&v| !v.is_finite() || integral_bound(v, loose))
                        && row_ok(i, a, [side; 2])
                });
                if ok {
                    off[j] = e;
                    mark[j] = true;
                    changed = true;
                }
            }
            if !changed {
                return mark;
            }
        }
    }

    /// `ENOMOTO_MIP_HO2_IMPLINT` (試作、既定では使わない。analysis/highs_only_20261105/G2.md): [`Self::implied_integers`] に、HiGHS の
    /// 双対側の暗黙の整数の規則 (`HPresolve::isImpliedInteger` の後半) を足す。連続列 `j` の出てくる行が全部、ほかの列が (暗に)
    /// 整数で、`a_ij` で割った係数・有限の左辺と右辺が整数、列の有限の境界も整数なら、整数列を整数値に固定したとき `x_j` の
    /// 取りうる範囲は端が整数の区間なので、整数の最適解がある。[`Self::implied_integers`] の双対の規則は出てくる行が 1 本の列
    /// だけ。csched008 の目的関数の列 (メイクスパン、8 行) は HiGHS では暗に整数 (「Objective function is integral with scale 1」)
    /// だが、こちらでは刻みが付かない。印を付けた列を前提に繰り返す (HiGHS と同じ)。
    pub fn implied_integers_ho2(&self) -> Vec<bool> {
        let loose = implbtol();
        let mut mark = self.implied_integers();
        // 始めの印の列の離れは分からないので 0 とし、ここで足す列の分だけを数える
        let mut off = vec![0.0f64; self.n];
        loop {
            let mut changed = false;
            for j in 0..self.n {
                if mark[j] || self.cols[j].is_empty() {
                    continue;
                }
                if ![self.col_lo[j], self.col_up[j]].iter().all(|&v| !v.is_finite() || integral_bound(v, loose)) {
                    continue;
                }
                let mut e = 0.0f64;
                let ok = self.cols[j].iter().all(|&(i, a)| {
                    let r = self.implint_err(i, j, a, [self.row_lo[i], self.row_up[i]], &mark, &off);
                    e = e.max(r.unwrap_or(0.0));
                    r.is_some()
                });
                if ok {
                    off[j] = e;
                    mark[j] = true;
                    changed = true;
                }
            }
            if !changed {
                return mark;
            }
        }
    }

    /// 旧版の TU の規則 (試作 `ENOMOTO_MIP_IMPLINT_TU` は 2026-11-18 に削除。analysis/implint_tu_20261110.md で +164%、analysis/cleanup_20261118/。
    /// 今は `ENOMOTO_MIP_IMPLINT_TU2` の診断 `ENOMOTO_MIP_DEBUG_IMPLINTCOUNT` の比べ ([`super::implint_tu::debug_count`]) だけが使う):
    /// `base` (整数列と [`Self::implied_integers`] の印) に加えて、連続列の部分が
    /// 完全単模 (TU) になる連続列の集まりをまとめて暗に整数とする。整数列を整数値に固定すると、残りの連続列の制約は
    /// 「TU の行列 x_C ∈ 整数の区間」になり、その多面体の頂点は整数なので、整数の最適解がある (カット生成で整数として扱える)。
    /// 候補は境界が整数か無限の連続列。行ごとに、最初の候補の係数の絶対値で割ると、候補の係数が ±1、(暗に) 整数の列の係数と
    /// 有限の左辺・右辺が整数 (固定された連続列はその寄与が整数)、候補でない連続列を含まない、でなければその行の候補を外す。
    /// 行への出現が 3 つ以上の候補も外し、残りで Heller-Tompkins の条件 (同じ符号の 2 つの行は別の組、逆の符号なら同じ組) の
    /// 2 色塗りに矛盾する列を外す。変化がなくなるまで繰り返す。physiciansched6-2 の前処理後の問題では、罰の列 s_k (自分の行と
    /// 長い行 Σ s_k − z ≤ 0 の 2 本) と z の 434 本がこれに当たる (1 列ずつの判定では互いを前提にし合って 0 本)。HiGHS は前処理で
    /// z を消して s_k を 1 行の暗に整数の列にする (424 本) (analysis/highstree_phys_20261024.md)
    pub fn implied_integers_tu(&self, base: &[bool]) -> Vec<bool> {
        let integral = |v: f64| (v - v.round()).abs() <= (1e-9 * v.abs().max(1.0)).min(1e-6);
        let n = self.n;
        let mut cand: Vec<bool> = (0..n)
            .map(|j| !base[j] && self.col_lo[j] < self.col_up[j] && [self.col_lo[j], self.col_up[j]].iter().all(|&v| !v.is_finite() || integral(v)))
            .collect();
        let fixed_cont = |j: usize| !base[j] && self.col_lo[j] == self.col_up[j];
        loop {
            let mut changed = false;
            for i in 0..self.m {
                let r = &self.rows[i];
                let Some(&(_, a0)) = r.iter().find(|&&(j, _)| cand[j]) else { continue };
                let s = 1.0 / a0.abs();
                let ok = r.iter().all(|&(j, a)| {
                    if cand[j] {
                        (a.abs() * s - 1.0).abs() <= 1e-9
                    } else if base[j] {
                        integral(a * s)
                    } else {
                        fixed_cont(j) && integral(self.col_lo[j] * a * s)
                    }
                }) && [self.row_lo[i], self.row_up[i]].iter().all(|&v| !v.is_finite() || integral(v * s));
                if !ok {
                    for &(j, _) in r {
                        if cand[j] {
                            cand[j] = false;
                            changed = true;
                        }
                    }
                }
            }
            for j in 0..n {
                if cand[j] && self.cols[j].len() > 2 {
                    cand[j] = false;
                    changed = true;
                }
            }
            // Heller-Tompkins の 2 色塗り (行が頂点、出現 2 つの候補の列が辺)
            let mut adj: Vec<Vec<(usize, bool, usize)>> = vec![Vec::new(); self.m];
            for j in 0..n {
                if cand[j] && self.cols[j].len() == 2 {
                    let ((i1, a1), (i2, a2)) = (self.cols[j][0], self.cols[j][1]);
                    let same = (a1 > 0.0) == (a2 > 0.0);
                    adj[i1].push((i2, same, j));
                    adj[i2].push((i1, same, j));
                }
            }
            let mut color: Vec<i8> = vec![-1; self.m];
            let mut bad: Vec<usize> = Vec::new();
            for r0 in 0..self.m {
                if color[r0] >= 0 || adj[r0].is_empty() {
                    continue;
                }
                color[r0] = 0;
                let mut q = std::collections::VecDeque::from([r0]);
                while let Some(r) = q.pop_front() {
                    for &(r2, same, j) in &adj[r] {
                        let want = color[r] ^ (same as i8);
                        if color[r2] < 0 {
                            color[r2] = want;
                            q.push_back(r2);
                        } else if color[r2] != want {
                            bad.push(j);
                        }
                    }
                }
            }
            for j in bad {
                if cand[j] {
                    cand[j] = false;
                    changed = true;
                }
            }
            if !changed {
                break;
            }
        }
        (0..n).map(|j| base[j] || cand[j]).collect()
    }

    /// 点 `x` の目的値 (最小化形、定数項込み)。
    pub fn objective(&self, x: &[f64]) -> f64 {
        self.offset + (0..self.n).map(|j| self.cost[j] * x[j]).sum::<f64>()
    }

    /// `ENOMOTO_T_MIP_FEASABS` の解き直し ([`super::refine_fixed`]) に回す点か: 確かめに落ち、破れているのが右辺の大きい行 (許容の相対の項が
    /// `tol` を越える行) だけ。ほかの落ちた候補は前と同じく捨てる (普通の問題の道筋を変えない)
    pub fn only_big_rows_violated(&self, x: &[f64], tol: f64) -> bool {
        if !feas_abs_on() || self.is_feasible(x, tol) {
            return false;
        }
        (0..self.n).all(|j| {
            let v = x[j];
            v.is_finite() && v >= self.col_lo[j] - feas_tol(tol, self.col_lo[j]) && v <= self.col_up[j] + feas_tol(tol, self.col_up[j]) && !(self.is_int[j] && (v - v.round()).abs() > tol)
        }) && (0..self.m).all(|i| {
            let act: f64 = self.rows[i].iter().map(|&(j, a)| a * x[j]).sum();
            let ok = |b: f64, d: f64| d <= feas_tol(tol, b) || 1e-9 * b.abs() > tol;
            ok(self.row_lo[i], self.row_lo[i] - act) && ok(self.row_up[i], act - self.row_up[i])
        })
    }

    /// 行 `i` が「厳密な整数の行」([`exact_int_row`]) か
    pub(crate) fn exact_int_row(&self, i: usize) -> bool {
        let fin = |b: f64| if b.is_finite() { b } else { 0.0 };
        exact_int_row(self.rows[i].iter().copied(), fin(self.row_lo[i]), fin(self.row_up[i]), |j| self.is_int[j], &self.col_lo, &self.col_up)
    }

    /// 点 `x` が許容誤差 `tol` で実行可能か (整数性も確かめる)。行・境界の許容誤差は
    /// 絶対値 `tol` に、右辺の大きさに比例する丸め誤差分 (`1e-9 |rhs|`) を足したもの。
    pub fn is_feasible(&self, x: &[f64], tol: f64) -> bool {
        let abs = feas_abs_on();
        let unit = introw_on();
        // 整数の列に端数が残るか (残れば、返すときに丸める点でも厳密な整数の行を確かめる)
        let mut frac = false;
        for j in 0..self.n {
            let v = x[j];
            if !v.is_finite() {
                return false;
            }
            frac |= self.is_int[j] && v != v.round();
            if v < self.col_lo[j] - feas_tol(tol, self.col_lo[j]) || v > self.col_up[j] + feas_tol(tol, self.col_up[j]) {
                return false;
            }
            if self.is_int[j] && (v - v.round()).abs() > tol {
                return false;
            }
        }
        for i in 0..self.m {
            let act: f64 = self.rows[i].iter().map(|&(j, a)| a * x[j]).sum();
            if act < self.row_lo[i] - feas_tol(tol, self.row_lo[i]) || act > self.row_up[i] + feas_tol(tol, self.row_up[i]) {
                return false;
            }
            // 相対の項 (1e-9 |右辺|) に頼って通る行だけ: 丸めの幅まで ([`feas_abs_on`])。右辺が 1000 以下の行 (相対の項が `tol` 以下) は前のまま
            let b = if act < self.row_lo[i] { self.row_lo[i] } else { self.row_up[i] };
            if abs && (act < self.row_lo[i] - tol || act > self.row_up[i] + tol) && 1e-9 * b.abs() > tol {
                let w = tol + 8.0 * f64::EPSILON * self.rows[i].iter().map(|&(j, a)| (a * x[j]).abs()).sum::<f64>();
                if act < self.row_lo[i] - w || act > self.row_up[i] + w {
                    FEASABS_REJECT.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                    return false;
                }
            }
            // 厳密な整数の行 ([`exact_int_row`]) は 1 の単位で: 列の端数 1e-6 に係数 1e11 が掛かると 1 の破れが隠れ、丸めて返すと現れる
            // (analysis/introw_20261229)
            if unit {
                let act = if frac { self.rows[i].iter().map(|&(j, a)| a * x[j].round()).sum() } else { act };
                if (act < self.row_lo[i] - 0.5 || act > self.row_up[i] + 0.5) && self.exact_int_row(i) {
                    return false;
                }
            }
        }
        true
    }

    /// 目的値が整数刻みしか取らないなら、その刻み (最小の正の値) を返す。
    /// 費用が非零の列がすべて整数で、係数が共通の刻みの整数倍のとき。
    pub fn objective_step(&self) -> Option<f64> {
        self.objective_step_bounds(None)
    }

    /// [`Self::objective_step`] の本体。境界 `(lo, up)` を渡せば、そこで整数値に固定された連続列を整数列と同じに扱う。
    pub fn objective_step_bounds(&self, bounds: Option<(&[f64], &[f64])>) -> Option<f64> {
        self.objective_step_mask(&self.is_int, bounds)
    }

    /// [`Self::objective_step_bounds`] の整数列の印を `int_mask` に替えたもの (暗黙の整数列を整数として扱うときに使う)。
    pub fn objective_step_mask(&self, int_mask: &[bool], bounds: Option<(&[f64], &[f64])>) -> Option<f64> {
        let mut coefs: Vec<(f64, f64)> = Vec::new();
        for j in 0..self.n {
            if self.cost[j] != 0.0 {
                // 整数値に固定された列は整数列と同じに扱う (寄与 c_j v_j は刻みの整数倍)
                let fixed_int = bounds.is_some_and(|(lo, up)| lo[j] == up[j] && lo[j] == lo[j].round());
                if !int_mask[j] && !fixed_int {
                    return None;
                }
                let (lo, up) = bounds.map_or((self.col_lo[j], self.col_up[j]), |(lo, up)| (lo[j], up[j]));
                coefs.push((self.cost[j].abs(), lo.abs().max(up.abs())));
            }
        }
        step_of_coefs(&coefs)
    }

    /// 課題 OBJINT の `c` (連続列の混ざった目的の刻み、analysis/objint_20261112.md): 費用のある列を、整数部 (`int_mask` の列と、境界
    /// `(lo, up)` で整数値に固定された列) と連続部 (それ以外) に分ける。整数部に刻み `s` があり、連続部の列が全部有界なら
    /// `(s, m, M, 連続部の列の数)` を返す (`m`・`M` は連続部 `Σ c_j x_j` の最小・最大)。目的値は `offset + k s + [m, M]` にしか乗らない。
    /// 整数部の費用がなければ `None` (連続部だけの目的は刻みがない)
    /// (係数の絶対値, 列の値の絶対値の上限) の共通の刻み ([`step_of_coefs`])
    pub fn step_of(coefs: &[(f64, f64)]) -> Option<f64> {
        step_of_coefs(coefs)
    }

    pub fn objective_split_gap(&self, int_mask: &[bool], lo: &[f64], up: &[f64]) -> Option<(f64, f64, f64, usize)> {
        let (mut coefs, mut m, mut mm, mut nc) = (Vec::new(), 0.0f64, 0.0f64, 0usize);
        for j in 0..self.n {
            let c = self.cost[j];
            if c == 0.0 {
                continue;
            }
            if int_mask[j] || (lo[j] == up[j] && lo[j] == lo[j].round()) {
                coefs.push((c.abs(), lo[j].abs().max(up[j].abs())));
            } else {
                if !lo[j].is_finite() || !up[j].is_finite() {
                    return None;
                }
                let (a, b) = (c * lo[j], c * up[j]);
                m += a.min(b);
                mm += a.max(b);
                nc += 1;
            }
        }
        step_of_coefs(&coefs).map(|s| (s, m, mm, nc))
    }
}

/// `ENOMOTO_MIP_IMPLBTOL` (既定で入。2026-12-27 に既定化、analysis/objub_20261226 の 9 節。`0`・`off` で前の形): 暗黙の整数の判定で、伝播がちょうど緩めた分だけずれた列の境界を整数とみなす ([`integral_bound`])
fn implbtol() -> bool {
    env_str!("ENOMOTO_MIP_IMPLBTOL").is_none_or(|v| v != "0" && v != "off")
}

/// [`implbtol`] のとき、元のデータの本物の端数が、伝播の緩める幅 (かその 2 倍: 緩めた後に一致する) と偶然同じ大きさ (999.000001 など) なら、丸め 64 個分
/// (相対 1.4e-14) だけ緩い側へずらした問題を返す。こうすると [`integral_bound`] は本物の端数を整数と取り違えない。該当がなければ `None`
pub(crate) fn split_real_fractions(p: &MipProblem) -> Option<MipProblem> {
    if !implbtol() {
        return None;
    }
    // v (列の境界、または行の辺 ÷ 係数) が紛らわしければ、ずらす幅
    let near = |v: f64| {
        let k = v.round();
        let (d, s) = ((v - k).abs(), 1e-9 * (1.0 + k.abs()));
        (v.is_finite() && [s, 2.0 * s].iter().any(|t| (d - t).abs() <= 32.0 * f64::EPSILON * (1.0 + k.abs()))).then(|| 64.0 * f64::EPSILON * (1.0 + k.abs()))
    };
    let mut q: Option<MipProblem> = None;
    for j in (0..p.n).filter(|&j| !p.is_int[j]) {
        if let Some(e) = near(p.col_lo[j]) {
            q.get_or_insert_with(|| p.clone()).col_lo[j] -= e;
        }
        if let Some(e) = near(p.col_up[j]) {
            q.get_or_insert_with(|| p.clone()).col_up[j] += e;
        }
    }
    for i in 0..p.m {
        for (side, sg) in [(p.row_lo[i], -1.0), (p.row_up[i], 1.0)] {
            let e = p.rows[i].iter().filter(|e| !p.is_int[e.0] && e.1 != 0.0).filter_map(|&(_, a)| near(side / a).map(|e| e * a.abs())).fold(0.0, f64::max);
            if e > 0.0 {
                let q = q.get_or_insert_with(|| p.clone());
                *(if sg < 0.0 { &mut q.row_lo[i] } else { &mut q.row_up[i] }) += sg * e;
            }
        }
    }
    q
}

/// 列の境界が整数か。伝播 ([`super::domain::Domain::tighten_le_row_rest`] など) は連続列の境界を `1e-9 (1 + |v|)` 緩めて入れる (82 → 81.999999917) が、
/// 普通の許容は `1e-9 |v|` で、その差の分だけ毎回外れて暗黙の整数 (目的の刻み) を見落とす。`loose` なら、整数 k からちょうど緩めた幅だけ (倍精度の丸めの
/// 内で) ずれた値も整数とみなす。許容を広げるのではないので、100000.0001 のような本物の端数は整数にしない (偶然の一致は [`split_real_fractions`])。向きは問わない (列を反転すると逆になる)
fn integral_bound(v: f64, loose: bool) -> bool {
    let k = v.round();
    let d = (v - k).abs();
    let slack = 1e-9 * (1.0 + k.abs());
    d <= (1e-9 * v.abs().max(1.0)).min(1e-6) || (loose && (d - slack).abs() <= 4.0 * f64::EPSILON * (1.0 + k.abs()))
}

/// 係数 (絶対値) の共通の刻み: 1〜1000 倍 (11 通り) して全部整数になれば、その gcd を倍率で割ったもの ([`step_of_coefs_table`])。
/// 見つからなければ 10 進表記の形 ([`step_of_coefs_dec`]、`ENOMOTO_MIP_OBJSTEP_DEC`、2026-12-04 に既定化。`0`・`off` で切る)。
/// どちらの形も係数の端数を 1e-9 (相対) まで許すので、端数 × 列の値の大きさの和が刻みに比べて無視できること ([`step_error_ok`]) を確かめてから使う
fn step_of_coefs(cw: &[(f64, f64)]) -> Option<f64> {
    let coefs: Vec<f64> = cw.iter().map(|t| t.0).collect();
    step_of_coefs_table(&coefs).filter(|&s| step_error_ok(cw, s)).or_else(|| if super::solver::objstep_dec() { step_of_coefs_dec(&coefs).filter(|&s| step_error_ok(cw, s)) } else { None })
}

/// 刻み `s` の格子からの目的値のずれの上限 `Σ |c_j - k_j s| w_j` (w_j は列の値の絶対値の上限) が `1e-6 s` 以内か。係数だけを見ると、費用 3e-10・
/// 上限 1e9 の整数列を費用 0 とみなし、ほかの費用の刻み 5 で「暫定解より良い値は 5 下しかない」と閉じて、0.2 悪い値を最適と返していた
/// (analysis/kumeu_cut_20261228)。倍精度の丸めほどの端数 (4 ε c_j) は、データの書き表し方の分なので数えない (列が無限でもよい)。
/// `ENOMOTO_T_OBJSTEP_RANGE=0` で以前の動き
fn step_error_ok(cw: &[(f64, f64)], s: f64) -> bool {
    if tunable!("ENOMOTO_T_OBJSTEP_RANGE", 1usize, usize) == 0 {
        return true;
    }
    let e: f64 = cw.iter().map(|&(c, w)| ((c - (c / s).round() * s).abs(), c, w)).filter(|&(e, c, _)| e > 4.0 * f64::EPSILON * c).map(|(e, _, w)| e * w).sum();
    e <= 1e-6 * s
}

/// [`step_of_coefs`] の倍率の表の形 (環境変数によらない)。
fn step_of_coefs_table(coefs: &[f64]) -> Option<f64> {
    if coefs.is_empty() {
        return None;
    }
    // 係数を最小値で割ったものが整数に近ければ、最小値を刻みとし、その gcd を取る。
    let minc = coefs.iter().cloned().fold(f64::INFINITY, f64::min);
    // 有理数の刻みを小さな分母で探す (1, 2, ..., 1000 倍して整数になるか)。
    for mult in [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0, 12.0, 100.0, 1000.0] {
        let scaled: Vec<f64> = coefs.iter().map(|&c| c * mult).collect();
        if scaled.iter().all(|&s| (s - s.round()).abs() <= (1e-9 * s.max(1.0)).min(1e-6)) {
            let mut g = 0i64;
            for s in &scaled {
                let v = s.round() as i64;
                g = gcd(g, v);
            }
            if g > 0 {
                return Some(g as f64 / mult);
            }
        }
    }
    let _ = minc;
    None
}

/// [`step_of_coefs`] の試作 `ENOMOTO_MIP_OBJSTEP_DEC` (既定では使わない、analysis/deep_triptim1_20261203 の 5 節) の形: 倍率の表で
/// 見つからないとき、各係数を最短の 10 進表記 `m × 10^-k` (Rust の `{}`、例 0.0001・1.3) にし、分母をそろえて分子の gcd を取る
/// (倍率の表に頼らない)。triptim1 の目的は 0.0001〜1.3 の係数の整数列の和で、刻み 1e-4 が表 (1000 倍まで) から漏れ、4 スレッドで
/// 最適値の解があっても下界 22.8680875 と 22.8681 の差が閉じなかった。
/// 分母の桁 `k` が i128 に収まらない (小数部が 18 桁を超える) 係数があれば `None`。出した刻みで各係数が割り切れることを、
/// 表の形と同じ許容 (`1e-9 × max(|c / s|, 1)`) で確かめる。
/// 正の有限な値 `c` の最短の 10 進表記 (Rust の `{:e}`) を `(分子, 小数部の桁数 k)` (c = 分子 × 10^-k) にする。
/// 小数部が 18 桁を超える・分子が i128 に収まらなければ `None` (試作 `ENOMOTO_MIP_OBJSTEP_DEC`・目的の格子 [`super::hnf::objective_lattice`])
pub(crate) fn decimal_parts(c: f64) -> Option<(i128, u32)> {
    if !c.is_finite() || c <= 0.0 {
        return None;
    }
    let t = format!("{c:e}");
    let (mant, exp) = t.split_once('e')?;
    let exp: i32 = exp.parse().ok()?;
    let (ip, fp) = mant.split_once('.').unwrap_or((mant, ""));
    let digits: i128 = format!("{ip}{fp}").parse().ok()?;
    let k = fp.len() as i32 - exp;
    if k <= 0 {
        return digits.checked_mul(10i128.checked_pow((-k) as u32)?).map(|m| (m, 0));
    }
    if k > 18 {
        return None;
    }
    Some((digits, k as u32))
}

fn step_of_coefs_dec(coefs: &[f64]) -> Option<f64> {
    let ds: Vec<(i128, u32)> = coefs.iter().map(|&c| decimal_parts(c)).collect::<Option<_>>()?;
    let kmax = ds.iter().map(|&(_, k)| k).max()?;
    let mut g: i128 = 0;
    for &(m, k) in &ds {
        let v = m.checked_mul(10i128.checked_pow(kmax - k)?)?;
        let (mut a, mut b) = (g, v);
        while b != 0 {
            let r = a % b;
            a = b;
            b = r;
        }
        g = a.abs();
    }
    if g <= 0 {
        return None;
    }
    let s = g as f64 / 10f64.powi(kmax as i32);
    coefs.iter().all(|&c| {
        let q = c / s;
        (q - q.round()).abs() <= (1e-9 * q.abs().max(1.0)).min(1e-6)
    }).then_some(s)
}

fn gcd(a: i64, b: i64) -> i64 {
    let (mut a, mut b) = (a.abs(), b.abs());
    while b != 0 {
        let t = a % b;
        a = b;
        b = t;
    }
    a
}

/// `ENOMOTO_T_MIP_FEASABS` (既定 1、0 で以前の動き。analysis/widecoef_20261224 の 12・27 節): 行の破れを `tol` + 丸めの幅 8ε Σ|a x| までしか許さない。
/// 相対の項 1e-9 |右辺| は、右辺 1e11 の行で 100 の破れを実行可能とみて、整数の組が実行不能な点を最適と返す (scripts/lp_fuzz_wide.py の MIP の
/// 種 457・1445・2496 など)
pub(crate) fn feas_abs_on() -> bool {
    tunable!("ENOMOTO_T_MIP_FEASABS", 1usize, usize) != 0
}

/// `ENOMOTO_T_MIP_INTROW` (既定 1、0 で以前の動き。analysis/introw_20261229): 厳密な整数の行 ([`exact_int_row`]) の破れを 1 の単位で判定する。
/// 受け入れ・伝播・衝突の説明・前処理が同じ札を見る (片方だけ厳しいと、食い違って「結論なし」になる)
pub(crate) fn introw_on() -> bool {
    tunable!("ENOMOTO_T_MIP_INTROW", 1usize, usize) != 0
}

/// 厳密な整数の行か: 列が全部整数で境界が有限の整数、係数と右辺 `lo`・`up` (無限の側は 0 を渡す) が整数、`Σ|a| max|境界| + |右辺|` が 2^53 以下。
/// このとき活動は倍精度で誤差なしに出て、破れは 0 か 1 以上なので、許容は 0 と 1 の真ん中 0.5 を越えなくてよい。
/// 許容が 0.5 を越えうる所 (係数か右辺が 1e6 級以上の行) でだけ呼ぶ
#[cold]
pub(crate) fn exact_int_row(row: impl Iterator<Item = (usize, f64)>, lo: f64, up: f64, is_int: impl Fn(usize) -> bool, col_lo: &[f64], col_up: &[f64]) -> bool {
    let int = |v: f64| v.is_finite() && v == v.trunc();
    let mut s = lo.abs().max(up.abs());
    if !int(lo) || !int(up) {
        return false;
    }
    for (j, a) in row {
        if a == 0.0 {
            continue;
        }
        if !is_int(j) || !int(a) || !int(col_lo[j]) || !int(col_up[j]) {
            return false;
        }
        s += a.abs() * col_lo[j].abs().max(col_up[j].abs());
    }
    s <= 2.0f64.powi(53) && introw_hit()
}

/// 1 の単位の判定が効いた (前の許容と答えが変わりうる) 回数。0 の求解は札を切ったのと同じ道筋。診断 `ENOMOTO_DEBUG_INTROW` で最初の 1 回を出す
static INTROW_HITS: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);

/// [`INTROW_HITS`] を数えて真を返す
pub(crate) fn introw_hit() -> bool {
    if INTROW_HITS.fetch_add(1, std::sync::atomic::Ordering::Relaxed) == 0 && env_str!("ENOMOTO_DEBUG_INTROW").is_some() {
        eprintln!("INTROW: a row was judged by units");
    }
    true
}

/// `FEASABS` が落とした (相対の項だけで通っていた) 点の確かめの回数。診断 `ENOMOTO_DEBUG_FEASABS` で出す
pub(crate) static FEASABS_REJECT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);

/// 境界 `b` に対する実行可能性の許容誤差 (絶対 `tol` + 相対 1e-9)。
#[inline]
fn feas_tol(tol: f64, b: f64) -> f64 {
    tol + 1e-9 * b.abs()
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 約 1e9 までは 1e-6 の丸めとビットまで同じ、整数は 2^53 の先まで動かない、大きい値の数 ulp のずれは元の整数に戻る
    #[test]
    fn int_rounding() {
        let mut s = 1u64;
        for k in 0..200_000 {
            s = s.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            let big = f64::from_bits(((1023 + (s >> 32) % 55) << 52) | (s >> 12));
            let v = if k & 1 == 0 { big } else { -big };
            let n = v.round();
            assert_eq!((int_lo(n), int_up(n)), (n, n));
            if v.abs() < 1e9 {
                assert_eq!((int_lo(v), int_up(v)), ((v - 1e-6).ceil(), (v + 1e-6).floor()));
            }
            if n.abs() < 1e14 {
                let e = 3.0 * f64::EPSILON * n;
                assert_eq!((int_lo(n + e.abs()), int_up(n - e.abs())), (n, n), "{n}");
            }
        }
        assert_eq!((int_lo(f64::NEG_INFINITY), int_up(f64::INFINITY)), (f64::NEG_INFINITY, f64::INFINITY));
    }

    /// 厳密な整数の行の 1 の破れ (右辺 1.76e11) は、列の端数 1e-11 に隠れていても受け入れない。連続列が混ざる行・境界が無限の行は前の許容のまま
    /// (analysis/introw_20261229 の `big` 種 829)
    #[test]
    fn exact_int_rows_are_judged_by_units() {
        let make = |int1: bool, up1: f64| {
            MipProblem::from_rows(vec![0.0, 1.0], vec![1.0, up1], vec![1.0, 1.0], 0.0, 1.0, vec![true, int1], vec![vec![(0, -99999999999.0), (1, 1e11)]], vec![2.0], vec![f64::INFINITY])
        };
        // 活動 −(1e11 − 1) + 1e11 (1 + 1e-11) = 2 に見えるが、丸めると 1
        let x = [1.0, 1.0 + 1e-11];
        assert!(make(true, 5.0).exact_int_row(0));
        assert!(!make(true, 5.0).is_feasible(&x, 1e-6));
        assert!(make(true, 5.0).is_feasible(&[0.0, 1.0], 1e-6));
        assert!(make(false, 5.0).is_feasible(&x, 1e-6));
        assert!(!make(true, f64::INFINITY).exact_int_row(0));
        // 公約数を掛けても割っても、整数で割り切れる限り同じ結論。割って端数になった行は厳密ではなく、前の許容のまま
        let scaled = |f: f64| {
            let mut p = make(true, 5.0);
            p.rows[0].iter_mut().for_each(|e| e.1 *= f);
            p.row_lo[0] *= f;
            p
        };
        assert!(scaled(6.0).exact_int_row(0) && !scaled(6.0).is_feasible(&x, 1e-6));
        assert!(!scaled(1.0 / 3.0).exact_int_row(0));
        // Σ|a| max|境界| が 2^53 を越える行も前のまま
        assert!(!make(true, 1e6).exact_int_row(0));
    }

    /// `ENOMOTO_T_DUAL_TOL_NOISE` (既定 16) の目的値の格子 ([`crate::simplex::mip_lp::TwoStageLp::set_objective_grid`]): MIP の Solver が LP に渡す
    /// 刻み (刈りの刻み `obj_step`、[`MipProblem::objective_step_mask`] に整数値に固定された列を足したもの) は、目的の定数項 (前処理の
    /// 定数、サブ MIP で消した列の寄与) を含まない c·x の格子で、原点は 0。目的の倍率 (費用 2.5 倍など) は刻みに入る。
    /// 小さな乱数の問題で、(a) 整数の点の c·x が刻みの倍数 (定数項によらない)、(b) LP の gap を置いたとき objective ≤ objective_node ≤
    /// 整数の最適値 (列挙) を確かめる。サブ MIP・再スタート・4T の従も、それぞれの Solver が自分の問題の費用と刻みから同じ道で LP に渡す
    #[test]
    fn objective_grid_origin_and_scale() {
        use crate::mip::lp::SolveLimits;
        use crate::simplex::mip_lp::TwoStageLp;
        let mut seed = 12345u64;
        let mut rnd = |k: u64| {
            seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (seed >> 33) % k
        };
        let mut checked = 0;
        for _ in 0..300 {
            let n = 4;
            let scale = [1.0, 2.5, 0.5, 3.0][rnd(4) as usize];
            let offset = [0.0, 0.25, -7.3, 1e3 + 0.1][rnd(4) as usize];
            let cost: Vec<f64> = (0..n).map(|_| (rnd(7) as f64 - 3.0) * scale).collect();
            // 列 3 は連続列。整数値に固定するか (刻みに入る)、固定しないか (費用があれば刻みなし)
            let fix3 = rnd(2) == 0;
            let (lo, up): (Vec<f64>, Vec<f64>) = (0..n).map(|j| if j == 3 && fix3 { (1.0, 1.0) } else { (0.0, 2.0) }).unzip();
            let is_int = vec![true, true, true, false];
            let row: Vec<(usize, f64)> = (0..n).map(|j| (j, rnd(5) as f64 - 2.0)).collect();
            let rhs = rnd(4) as f64;
            let p = MipProblem::from_rows(lo.clone(), up.clone(), cost.clone(), offset, 1.0, is_int.clone(), vec![row.clone()], vec![f64::NEG_INFINITY], vec![rhs]);
            let Some(step) = p.objective_step_mask(&p.is_int, Some((&lo, &up))) else { continue };
            // 整数の点 (列 3 は固定値) を列挙: c·x は刻みの倍数 (定数項は入らない)、最適値も求める
            let mut best = f64::INFINITY;
            for a in 0..3 {
                for b in 0..3 {
                    for c in 0..3 {
                        let x = [a as f64, b as f64, c as f64, if fix3 { 1.0 } else { 0.0 }];
                        let cx: f64 = (0..n).map(|j| cost[j] * x[j]).sum();
                        let w = cx / step;
                        assert!((w - w.round()).abs() <= 1e-9, "c·x {cx} は刻み {step} の倍数でない (offset {offset})");
                        let act: f64 = row.iter().map(|&(j, v)| v * x[j]).sum();
                        if act <= rhs + 1e-9 {
                            best = best.min(cx);
                        }
                    }
                }
            }
            // LP: 列 3 を固定しないときは連続 [0, 2] (費用 0 のときだけここに来る)
            let mut lp = TwoStageLp::new_arc(&lo, &up, &p.cost, p.rows.arc(), &p.row_lo, &p.row_up);
            lp.set_objective_grid(Some(step));
            if lp.solve(&SolveLimits::default()) != crate::mip::lp::LpStatus::Optimal || !best.is_finite() {
                continue;
            }
            for &g in &[1e-9, 1e-7 * step, 0.3 * step, 1.7 * step] {
                lp.set_polish_gap_for_test(g);
                let (l, r) = (lp.objective(), lp.objective_node());
                assert!(l <= r, "objective {l} > objective_node {r}");
                assert!(r <= best + 1e-9 * best.abs().max(1.0), "objective_node {r} が整数の最適値 {best} を越える (step {step}, gap {g})");
                // c·x が格子の点で gap が刻みより小さければ c·x そのもの (gap のない求解と同じ値)
                let cx = l + g;
                if g < step && ((cx / step) - (cx / step).round()).abs() <= 1e-12 {
                    assert!((r - cx).abs() <= 1e-12 * cx.abs().max(1.0), "step {step} gap {g}: {r} vs c·x {cx}");
                }
            }
            checked += 1;
        }
        assert!(checked >= 50, "checked {checked}");
    }

    #[test]
    fn implied_integers_scale_ratio_error_by_the_column_range() {
        // x1 = (1 + d) x0、x2 = 1000 x1。比の端数 d は 1e-9 の内でも、x0 の範囲を掛けた離れが 1e-6 を越えれば整数ではない。離れは鎖を通しても伝わる
        let mask = |d: f64, up: f64| {
            MipProblem::from_rows(
                vec![0.0; 3],
                vec![up, f64::INFINITY, f64::INFINITY],
                vec![0.0; 3],
                0.0,
                1.0,
                vec![true, false, false],
                vec![vec![(0, 1.0 + d), (1, -1.0)], vec![(1, 1000.0), (2, -1.0)]],
                vec![0.0; 2],
                vec![0.0; 2],
            )
            .implied_integers_opt(false)
        };
        assert_eq!(mask(0.0, f64::INFINITY), vec![true; 3]);
        assert_eq!(mask(2.0 * f64::EPSILON, f64::INFINITY), vec![true; 3]);
        assert_eq!(mask(5e-10, 1e5), vec![true, false, false]);
        assert_eq!(mask(5e-10, f64::INFINITY), vec![true, false, false]);
        assert_eq!(mask(5e-10, 1.0), vec![true, true, false]);
        assert_eq!(mask(5e-13, 1.0), vec![true; 3]);
    }

    #[test]
    fn implied_integers_chain_through_equalities() {
        // x0, x1 整数。s2: 2 x0 + 3 x1 + s2 = 7 → s2 は暗黙の整数。
        // s3: 2 s3 - s2 = 4 は係数比 1/2 なので整数にならない。s4: s4 + x0 - s2 = 1 → 暗黙の整数 (連鎖)。
        let inf = f64::INFINITY;
        let p = MipProblem::from_rows(
            vec![0.0; 5],
            vec![10.0, 10.0, inf, inf, inf],
            vec![0.0; 5],
            0.0,
            1.0,
            vec![true, true, false, false, false],
            vec![vec![(0, 2.0), (1, 3.0), (2, 1.0)], vec![(2, -1.0), (3, 2.0)], vec![(0, 1.0), (2, -1.0), (4, 1.0)]],
            vec![7.0, 4.0, 1.0],
            vec![7.0, 4.0, 1.0],
        );
        assert_eq!(p.implied_integers(), vec![true, true, true, false, true]);
    }

    #[test]
    fn integral_bound_accepts_the_propagation_slack() {
        // 伝播が緩めた境界は `loose` でだけ整数と見る。本物の端数はどちらでも見ない
        for v in [1.0f64, 7.0, 82.0, 93.0, 410.0, 123456.0, 1e7] {
            for r in [v, -v] {
                let slack = 1e-9 * (1.0 + v);
                assert!(super::integral_bound(r - slack, true) && super::integral_bound(r + slack, true), "{r}");
                assert!(super::integral_bound(r, false) && super::integral_bound(r, true));
                assert!(!super::integral_bound(r - 1.5 * slack, true) && !super::integral_bound(r + 0.5, true), "{r}");
            }
        }
        for v in [5.0005, 1000.0004, 1000.000002, 100000.0001, 100000.00001, 32.9999999] {
            assert!(!super::integral_bound(v, true), "{v}");
        }
        assert!(!super::integral_bound(82.0 - 1e-9 * 83.0, false));
        assert!(!super::integral_bound(f64::NAN, true));
    }

    #[test]
    fn implied_integers_ho2_makespan() {
        // x0, x1 整数。c (列 2) はメイクスパン: 3 x0 - c <= 0、2 x1 - c <= -1 (2 行に出る。1 本の行の双対の規則では外れたが、
        // 2026-12-14 から既定の `ENOMOTO_MIP_DUAL_IMPLINT_MULTI` では、費用 1 で止める側の右辺 0・-1 が整数なので暗黙の整数)。
        // HiGHS の規則でも暗黙の整数。w (列 3) は 2 x0 - 2 w <= 1 で右辺を係数で割ると 0.5 なので外れる
        let inf = f64::INFINITY;
        let p = MipProblem::from_rows(
            vec![0.0; 4],
            vec![10.0, 10.0, inf, inf],
            vec![0.0, 0.0, 1.0, 0.0],
            0.0,
            1.0,
            vec![true, true, false, false],
            vec![vec![(0, 3.0), (2, -1.0)], vec![(1, 2.0), (2, -1.0)], vec![(0, 2.0), (3, -2.0)]],
            vec![-inf, -inf, -inf],
            vec![0.0, -1.0, 1.0],
        );
        // `ENOMOTO_MIP_DUAL_IMPLINT_MULTI=0` で回すと前の形 (c に印がつかない)
        let multi = super::dual_implint_multi();
        assert_eq!(p.implied_integers(), vec![true, true, multi, false]);
        assert_eq!(p.implied_integers_ho2(), vec![true, true, true, false]);
    }

    #[test]
    fn implied_integers_tu_penalty_network() {
        // b0, b1 は 2 値。s0 >= 100 b0 - 200 (行 0)、s1 >= 300 b1 - 100 (行 1)、z >= s0 + s1 (行 2)、z の費用 1。
        // 1 列ずつの判定では s と z が互いを前提にし合って決まらないが、連続列の部分 (s0, s1, z) は TU なので 3 本とも暗に整数。
        // 行 3 (b0 + w <= 2.5) の w は右辺が整数でないので外れる
        let inf = f64::INFINITY;
        let p = MipProblem::from_rows(
            vec![0.0; 6],
            vec![1.0, 1.0, inf, inf, inf, inf],
            vec![0.0, 0.0, 0.0, 0.0, 1.0, 0.0],
            0.0,
            1.0,
            vec![true, true, false, false, false, false],
            vec![vec![(0, 100.0), (2, -1.0)], vec![(1, 300.0), (3, -1.0)], vec![(2, 1.0), (3, 1.0), (4, -1.0)], vec![(0, 1.0), (5, 1.0)]],
            vec![-inf, -inf, -inf, -inf],
            vec![200.0, 100.0, 0.0, 2.5],
        );
        let b = p.implied_integers();
        assert_eq!(b, vec![true, true, false, false, false, false]);
        assert_eq!(p.implied_integers_tu(&b), vec![true, true, true, true, true, false]);
    }

    /// 試作 `ENOMOTO_MIP_OBJSTEP_DEC` の刻み: triptim1 の目的の係数 (前処理の後) と、表の形でも出る場合・出ない場合
    #[test]
    fn a_tiny_cost_on_a_wide_column_refines_the_step() {
        // 費用 5 と 3e-10: 値が 1 までの列なら刻み 5 (ずれ 3e-10)、1e9 までなら 5 は使えない
        assert_eq!(super::step_of_coefs(&[(5.0, 10.0), (3e-10, 1.0)]), Some(5.0));
        assert!(super::step_of_coefs(&[(5.0, 10.0), (3e-10, 1e9)]).is_none_or(|s| s < 1e-9));
        // 丸めほどの端数は、列が無限でも刻みを消さない
        assert_eq!(super::step_of_coefs(&[(0.1 + 0.2, f64::INFINITY), (0.1, f64::INFINITY)]), Some(0.1));
    }

    #[test]
    fn step_of_coefs_dec_cases() {
        let s = super::step_of_coefs_dec(&[1.0, 1.0, 1.0, 0.001, 0.001, 0.005, 0.0001, 1.3]).unwrap();
        assert!((s - 1e-4).abs() < 1e-15, "{s}");
        // 表の形 (1000 倍まで) では出ない (環境変数 `ENOMOTO_MIP_OBJSTEP_DEC` によらない形で確かめる)
        assert_eq!(super::step_of_coefs_table(&[1.0, 0.0001, 1.3]), None);
        assert!((super::step_of_coefs_dec(&[6.0, 9.0, 15.0]).unwrap() - 3.0).abs() < 1e-12);
        assert!((super::step_of_coefs_dec(&[2.5, 0.75]).unwrap() - 0.25).abs() < 1e-12);
        assert!((super::step_of_coefs_dec(&[1e6, 3e6]).unwrap() - 1e6).abs() < 1e-6);
        // 小数部が 18 桁を超える係数は扱わない
        assert_eq!(super::step_of_coefs_dec(&[1.0, 1e-20]), None);
        assert_eq!(super::step_of_coefs_dec(&[1.0, 0.0]), None);
    }
}

/// `ENOMOTO_MIP_DUAL_IMPLINT_MULTI` (2026-12-14 から既定は `1`、同日 `1h` に広げた。`=1` で `h` なし、`=0`・`off` で前の形。
/// analysis/cutgap_20261213 の 10.3〜10.6 節、FKBv の試作、HEAD5 の依頼・利用者の承認): 双対側の暗黙の整数の判定
/// ([`MipProblem::implied_integers`]) を、2 本以上の行に入る列にも使う。
/// 根拠: assign1-5-8 の根の閉じ方 0.092 → 0.337 (HiGHS と同じ)、型 Q のほかの 5 問は変わらない。`h` は HiGHS と範囲をそろえる (69 問で中立)
pub(crate) fn dual_implint_multi() -> bool {
    env_def!("ENOMOTO_MIP_DUAL_IMPLINT_MULTI", "1h").is_some()
}

/// [`dual_implint_multi`] の文字 `h` (2026-12-14 から既定): HiGHS と同じ範囲 (費用を問わず、全部の行の両側の辺が整数) の判定も使う
pub(crate) fn dual_implint_multi_h() -> bool {
    env_def!("ENOMOTO_MIP_DUAL_IMPLINT_MULTI", "1h").is_some_and(|v| v.contains('h'))
}

#[cfg(test)]
mod shared_tests {
    use super::Shared;

    /// 写しは書くまで同じ実体を指し、書いた側だけが分かれる
    #[test]
    fn clone_shares_until_written() {
        let a: Shared<Vec<i32>> = vec![1, 2].into();
        let mut b = a.clone();
        assert!(std::ptr::eq(a.as_ptr(), b.as_ptr()));
        b.push(3);
        assert_eq!((a.len(), b.len()), (2, 3));
        assert!(!std::ptr::eq(a.as_ptr(), b.as_ptr()));
        assert_eq!(b.into_inner(), vec![1, 2, 3]);
    }
}
