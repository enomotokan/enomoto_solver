//! クレート内の各層で受け渡す共通データ型。PyO3 境界 (`model.rs`) が Python 側の
//! `Model` / `Variable` / `Function` / `Constraint` からこれらを組み立て、各ソルバー
//! (`simplex`、`interior_point`、`mip`) は Python を意識せずにこれらだけを扱う。

use pyo3::exceptions::PyValueError;
use pyo3::PyResult;

/// 決定変数の種類。二値変数専用の種類はなく、二値変数は境界 `[0, 1]` の `Integer` で表す。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum VarType {
    /// 連続変数。
    Continuous,
    /// 整数変数 (分枝限定法の対象)。
    Integer,
}

impl VarType {
    /// FFI 境界から渡される文字列 (`"continuous"` / `"integer"`。Python 側の
    /// `types.py` で正規化済み) を解釈する。それ以外は `ValueError`。
    pub fn parse(s: &str) -> PyResult<Self> {
        match s {
            "continuous" => Ok(VarType::Continuous),
            "integer" => Ok(VarType::Integer),
            other => Err(PyValueError::new_err(format!(
                "unknown variable type '{other}' (expected 'continuous' or 'integer')"
            ))),
        }
    }
}

/// 目的関数の向き (最小化/最大化)。ソルバー内部はすべて最小化形で扱い、
/// 最大化は各ソルバーの標準形を作る時点で目的係数の符号を反転して処理する。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Sense {
    /// 最小化。
    Minimize,
    /// 最大化。
    Maximize,
}

impl Sense {
    /// `"minimize"` / `"maximize"` を解釈する。それ以外は `ValueError`。
    pub fn parse(s: &str) -> PyResult<Self> {
        match s {
            "minimize" => Ok(Sense::Minimize),
            "maximize" => Ok(Sense::Maximize),
            other => Err(PyValueError::new_err(format!(
                "unknown objective sense '{other}' (expected 'minimize' or 'maximize')"
            ))),
        }
    }
}

/// 制約行の比較演算子。制約は Rust に届く時点で `expr <sense> rhs` の形に正規化済み。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum RowSense {
    /// `<=`
    Le,
    /// `>=`
    Ge,
    /// `==`
    Eq,
}

impl RowSense {
    /// `"<="` / `">="` / `"=="` を解釈する。それ以外は `ValueError`。
    pub fn parse(s: &str) -> PyResult<Self> {
        match s {
            "<=" => Ok(RowSense::Le),
            ">=" => Ok(RowSense::Ge),
            "==" => Ok(RowSense::Eq),
            other => Err(PyValueError::new_err(format!(
                "unknown constraint sense '{other}' (expected '<=', '>=' or '==')"
            ))),
        }
    }

    /// 両辺に -1 を掛けたときの向き (`<=` と `>=` を入れ替え、`==` はそのまま)。
    /// 不等式の向きを一方にそろえたい標準形の構築用 (現在は未使用)。
    pub fn flip(self) -> Self {
        match self {
            RowSense::Le => RowSense::Ge,
            RowSense::Ge => RowSense::Le,
            RowSense::Eq => RowSense::Eq,
        }
    }
}

/// `solver::solve_lp` (および MIP の各ノードの緩和問題) が使う LP エンジンの選択。
/// Python の `Model.solve(lp_solver=...)` に対応し、既定は `"simplex"`。
/// 両エンジンは前処理 (`crate::presolve`) だけを共有する独立実装なので、
/// 同じ問題で結果を突き合わせる検証に使える。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum RootSolver {
    /// 傾き・切片二段解法 (既定)。
    Simplex,
    /// IP-PMM 内点法。
    Interior,
    /// 単体法と同じ前処理の後、箱型制約付き IP-PMM 内点法 + クロスオーバー
    /// (Liu & Lu 2024 のらせん型) で最適基底解を求める。
    IpmCrossover,
    /// 既定。使えるスレッドが 2 本以上 ([`LpOptions::threads`]) なら傾き・切片双対二段解法 (1 スレッド) と
    /// 内点法 + クロスオーバー (残りのスレッド) を同時に解いて先に結論を出した側を採り、1 本なら
    /// 傾き・切片双対二段解法から始め、手間が内点法 1 回の見込みに着いたら内点法 + クロスオーバーと交互に進める。
    Auto,
}

impl RootSolver {
    /// `"simplex"` / `"interior"` を解釈する。それ以外は `ValueError`。
    pub fn parse(s: &str) -> PyResult<Self> {
        match s {
            "simplex" => Ok(RootSolver::Simplex),
            "interior" => Ok(RootSolver::Interior),
            "ipm_crossover" => Ok(RootSolver::IpmCrossover),
            "auto" => Ok(RootSolver::Auto),
            other => Err(PyValueError::new_err(format!(
                "unknown lp_solver '{other}' (expected 'auto', 'simplex', 'interior' or 'ipm_crossover')"
            ))),
        }
    }
}

/// 1 つの決定変数の種類と境界。境界は `+/-inf` でもよい (NaN と `lb > ub` は
/// `model.rs::add_variable` で弾かれる)。
#[derive(Debug, Clone)]
pub struct VariableData {
    /// 変数の種類 (連続/整数)。
    pub vtype: VarType,
    /// 下限。
    pub lb: f64,
    /// 上限。
    pub ub: f64,
}

/// 式の係数: (変数番号, 係数) を番号の昇順に、番号の重なりなく並べた配列。作った後は読むだけ。
///
/// 前は `BTreeMap<usize, f64>` だった。節点の大きさが決まっているので、係数が 2〜3 個の行でも 1 行に約 200 バイト使い、
/// 行 405 万の uc720-7-4-4-8 ではモデルだけで 1.1 GB になった (analysis/memtree_20261224/README.md)。読む形 (`(&番号, &係数)` を
/// 昇順に返す `iter`) と、同じ番号を何度も入れたら最後の値が残ることは `BTreeMap` と同じ
#[derive(Debug, Clone, Default, PartialEq)]
pub struct Coeffs(Box<[(usize, f64)]>);

impl Coeffs {
    pub fn len(&self) -> usize {
        self.0.len()
    }

    pub fn is_empty(&self) -> bool {
        self.0.is_empty()
    }

    pub fn iter(&self) -> CoeffsIter<'_> {
        self.0.iter().map(|(j, v)| (j, v))
    }

    pub fn keys(&self) -> impl Iterator<Item = &usize> + '_ {
        self.0.iter().map(|(j, _)| j)
    }
}

type CoeffsIter<'a> = std::iter::Map<std::slice::Iter<'a, (usize, f64)>, fn(&'a (usize, f64)) -> (&'a usize, &'a f64)>;

impl FromIterator<(usize, f64)> for Coeffs {
    fn from_iter<I: IntoIterator<Item = (usize, f64)>>(it: I) -> Self {
        let mut v: Vec<(usize, f64)> = it.into_iter().collect();
        if !v.windows(2).all(|w| w[0].0 < w[1].0) {
            v.sort_by_key(|e| e.0);
            // 同じ番号は最後の値を残す
            let mut k = 0;
            for i in 0..v.len() {
                if i + 1 == v.len() || v[i + 1].0 != v[i].0 {
                    v[k] = v[i];
                    k += 1;
                }
            }
            v.truncate(k);
        }
        Coeffs(v.into_boxed_slice())
    }
}

impl<'a> IntoIterator for &'a Coeffs {
    type Item = (&'a usize, &'a f64);
    type IntoIter = CoeffsIter<'a>;
    fn into_iter(self) -> Self::IntoIter {
        self.iter()
    }
}

/// 変数の疎な線形結合と定数項: `sum(coeffs[j] * x_j) + constant`。
/// Python の `Function` の `{index: coeff}` 表現を `model.rs::to_linear_expr` で
/// 組み立て直したもの。
///
/// `HashMap` ではなく番号順の [`Coeffs`] を使うのは、行の項の並び順を実行ごとに固定する
/// ため。退化した問題では項の順序がタイブレークを左右し、ピボット列や実行時間が
/// 実行ごとに変わりうる (経緯は `docs/improvement_history.md`)。
#[derive(Debug, Clone)]
pub struct LinearExpr {
    /// 変数番号 → 係数 (番号の昇順に並ぶ)。
    pub coeffs: Coeffs,
    /// 定数項。
    pub constant: f64,
}

/// `Model.set_objective(...)` で登録された目的関数: 式と最適化の向き。
#[derive(Debug, Clone)]
pub struct Objective {
    /// 目的関数の式。
    pub expr: LinearExpr,
    /// 最小化/最大化。
    pub sense: Sense,
}

/// `Model.add_constraint(...)` で登録された制約 1 本を `expr <sense> rhs` に
/// 正規化したもの (例: Python の `x + y <= 10` → `expr = x + y`, `sense = Le`, `rhs = 10`)。
#[derive(Debug, Clone)]
pub struct ConstraintRow {
    /// 左辺の式 (定数項は `rhs` 側に移してある)。
    pub expr: LinearExpr,
    /// 比較演算子。
    pub sense: RowSense,
    /// 右辺の定数。
    pub rhs: f64,
}

/// 求解の結果状態。どのソルバーもアルゴリズムによらずこのいずれかを返す。
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Status {
    /// 最適解が見つかった。
    Optimal,
    /// 実行可能解が存在しない。
    Infeasible,
    /// 目的関数が非有界。
    Unbounded,
    /// 有限の最適値を持たないこと (実行不能か非有界のどちらか) は証明したが、
    /// どちらかは区別していない。傾き・切片二段解法の段階 A (傾き問題) が `z^1 < 0` で
    /// 終わった場合 (論文の系 7.3 (i))。
    /// [`LpOptions::distinguish_infeasible_unbounded`] が `false` (既定) のときだけ返る。
    /// `true` なら段階 B まで進めて `Infeasible` か `Unbounded` を返す。
    InfeasibleOrUnbounded,
    /// どの判定にも至らずに諦めた (回復できない特異な基底や反復上限など)。
    /// 問題自体については何も主張しない。
    NotSolved,
    /// 整数最適化が時間上限で打ち切られた (暫定解があれば `x` と `objective` に入る)。
    TimeLimit,
    /// 整数最適化がノード数上限で打ち切られた (暫定解があれば `x` と `objective` に入る)。
    NodeLimit,
    /// 整数最適化がメモリの見張り (`ENOMOTO_MIP_MEMCAP` の段階 3) で打ち切られた (暫定解があれば `x` と `objective` に入る)。
    /// 以前は `TimeLimit` と区別していなかった (analysis/notsolved4t_20261212)。
    MemoryLimit,
}

/// 求解ごとのオプション (モデルの中身ではなく、何を報告するかを変えるもの)。
/// `Model.solve` から LP エンジンまで渡される。
#[derive(Debug, Clone, Copy, Default)]
pub struct LpOptions {
    /// `false` (既定): 結果は `Optimal` / `Infeasible` / [`Status::InfeasibleOrUnbounded`]
    /// のいずれか。段階 A が `z^1 < 0` ならそこで止まり、`z^1 = 0` なら段階 B で
    /// 最適解を求めるか実行不能を証明する。
    /// `true`: `z^1 < 0` の場合も段階 B を実行して `Infeasible` / `Unbounded` を区別する。
    /// このとき前処理の「改善方向レイによる非有界判定」の近道は使わない
    /// (問題の残りの実行可能性を確認できないため)。
    pub distinguish_infeasible_unbounded: bool,
    /// 真なら単体法の経路で、前処理後の標準形を内点法 + クロスオーバーで解く
    /// (`RootSolver::IpmCrossover`)。
    pub ipm_crossover: bool,
    /// 真なら (`RootSolver::Auto` で `threads >= 2`)、前処理後の問題を傾き・切片双対二段解法と
    /// 内点法 + クロスオーバーで同時に解く (行数が `ENOMOTO_T_RACE_MIN_ROWS` (既定 0) 未満の組は二段解法だけ)。
    pub auto_race: bool,
    /// 真なら (`RootSolver::Auto` で `threads` が 1 以下、`ENOMOTO_LP_ALT1T`)、二段解法から始め、手間が内点法の見込みに達したら内点法 +
    /// クロスオーバーと 1 スレッドで交互に進める (`simplex::race::solve_alternate`)。
    pub auto_alt: bool,
    /// この求解に使うスレッドの数 (`Model.solve(threads=...)` をこのプロセスが使える CPU の数で頭打ちにしたもの。
    /// 0 は 1 と同じ)。求解全体はこの数のスレッドの rayon プールで動き、同時実行では二段解法に 1、
    /// 内点法 + クロスオーバーに残りを割り当てる。
    pub threads: usize,
}

impl Status {
    /// Python に返す dict の `"status"` キーに入れる文字列
    /// (Python 側の `Solution.status`)。
    pub fn as_str(&self) -> &'static str {
        match self {
            Status::Optimal => "optimal",
            Status::Infeasible => "infeasible",
            Status::Unbounded => "unbounded",
            Status::InfeasibleOrUnbounded => "infeasible_or_unbounded",
            Status::NotSolved => "not_solved",
            Status::TimeLimit => "time_limit",
            Status::NodeLimit => "node_limit",
            Status::MemoryLimit => "memory_limit",
        }
    }
}

/// 求解結果。`solver::solve_lp` と `mip::solve_mip` の戻り値。
#[derive(Debug, Clone)]
pub struct SolveResult {
    /// 結果状態。
    pub status: Status,
    /// 目的関数値 (`status == Optimal` のときだけ `Some`)。
    pub objective: Option<f64>,
    /// 解ベクトル (元の変数の順。`status == Optimal` のときだけ `Some`)。
    pub x: Option<Vec<f64>>,
    /// MIP がノード数上限で打ち切られたか (最良暫定解を返しており、最適性は未証明)。
    /// 通常の LP では常に `false`。
    pub node_limit_hit: bool,
    /// 整数最適化の探索の要約 (LP では `None`)。
    pub mip: Option<MipSummary>,
}

/// 整数最適化の探索の要約 (目的値は元の向き)。
#[derive(Debug, Clone, Copy)]
pub struct MipSummary {
    /// 証明済みの最良の限界 (最小化なら下界、最大化なら上界)。
    pub best_bound: f64,
    /// 相対ギャップ `|暫定解 - 限界| / max(|暫定解|, 1)` (暫定解がなければ +inf)。
    pub gap: f64,
    /// 処理したノード数。
    pub nodes: u64,
    /// 単体法の反復数の合計。
    pub lp_iterations: u64,
    /// 根の切除平面ループを終えた時点の LP の目的値 (再スタートがあれば最後の根のもの。なければ NaN)。
    pub root_bound: f64,
    /// 最初の根の LP (カットの前) の目的値 (再スタートの後の根の LP ではない。なければ NaN)。
    pub root_lp_value: f64,
    /// 最初の根の LP を解くのにかかった秒 (なければ NaN)。
    pub root_lp_time: f64,
    /// 最初の暫定解を見つけた時刻 [秒] (求解の開始から。なければ NaN)。
    pub first_solution_time: f64,
    /// 最初の暫定解の目的値 (なければ NaN)。
    pub first_solution_objective: f64,
}

/// 整数最適化の求解設定 (`None` なら既定値または環境変数の値)。
#[derive(Debug, Clone, Copy, Default)]
pub struct MipSettings {
    /// 時間上限 [秒]。
    pub time_limit: Option<f64>,
    /// 相対ギャップの許容値 (既定 1e-4)。
    pub rel_gap: Option<f64>,
    /// ノード数上限。
    pub node_limit: Option<u64>,
    /// 使うスレッドの数 (未指定なら `LpOptions::threads`。Python の `Model.solve` は未指定のとき [`crate::mip::default_threads`]
    /// (使える CPU の数 + 1 の半分) を渡す。[`crate::mip::max_threads`] を超える値は頭打ちにする)。2 以上なら基底のない緩和問題
    /// (根など) を二段解法と内点法 + クロスオーバーで同時に解き、木の探索もこの数のスレッドで分け合う。
    pub threads: Option<usize>,
    /// 乱数の種 (`Model.solve(seed=...)`)。未指定なら環境変数 `ENOMOTO_T_MIP_SEED`、なければ 0 ([`crate::mip::solver::MipParams::seed`])。
    /// LP (整数変数のないモデル) では使わない
    pub seed: Option<u64>,
}

/// 変数の境界・行の右辺・範囲で、絶対値がこれ以上の値は無限大とみなす (HiGHS の `infinite_bound` の既定と同じ)。
/// 係数と目的の係数には使わない。
pub const INFINITE_BOUND: f64 = 1e20;

/// 下限・上限の組を、[`INFINITE_BOUND`] 以上を無限大とみなしてそろえる。下限が `+inf`・上限が `-inf` になる逆向きの値は、
/// HiGHS (モデルを受け付けずにエラー) と同じく `Err` (理由)。NaN はそのまま返す。
pub fn normalize_bounds(lo: f64, hi: f64) -> Result<(f64, f64), String> {
    if lo >= INFINITE_BOUND {
        return Err(format!("the lower bound {lo:e} is +infinity (values of 1e20 or more in absolute value are treated as infinite)"));
    }
    if hi <= -INFINITE_BOUND {
        return Err(format!("the upper bound {hi:e} is -infinity (values of 1e20 or more in absolute value are treated as infinite)"));
    }
    Ok((if lo <= -INFINITE_BOUND { f64::NEG_INFINITY } else { lo }, if hi >= INFINITE_BOUND { f64::INFINITY } else { hi }))
}
