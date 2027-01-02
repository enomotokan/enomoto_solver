//! 内点法 + クロスオーバーによる LP 求解 (`RootSolver::IpmCrossover`)。
//!
//! 前処理後の標準形 [`StdForm`] (`A z = b, lb <= z <= ub`、各行にスラック列) を
//! 箱型制約付きの PIQP 型内点法 ([`crate::interior_point::boxed`]) で解き、得られた
//! (頂点とは限らない) 最適解から最適基底を作る。クロスオーバーは
//!
//!   T. Liu and H. Lu, "A New Crossover Algorithm for LP Inspired by the Spiral Dynamic
//!   of PDHG", arXiv:2409.14715 (INFORMS J. Comput. 2025)
//!
//! の方式に従う (著者の参照実装 github.com/MIT-Lu-Lab/crossover の構成と同じ段):
//!
//! 1. **主の押し出し (primal push)**: 境界に近い変数 (`x_j - l_j <= max(γ s_j, tol)` など、
//!    `s = c - A^T y`) を非基底として境界に固定し、残り (基底候補 `B`) について、乱数で摂動した
//!    費用 `c̃` の `null(A_B)` への射影 `v = -(c̃_B - A_B^T ŷ)` (PDHG のらせんの「前進」成分) の
//!    向きに比率テストで進め、境界に当たった変数を非基底に移す。`|B| <= m` で `|B|` が
//!    減らなくなるまで繰り返す。
//! 2. **双対の押し出し (dual push)**: 双対活性集合 `D` (基底 ∪ 被約費用 ≈ 0 の列) について、
//!    乱数で摂動した右辺 `b̃` の `A_D` の値域の直交補空間への射影 `v_y = b̃ - A_D x̂` の向きに
//!    `y` を動かし (`A_D^T v_y = 0` なので `D` の被約費用は動かない)、被約費用が 0 に達した列を
//!    `D` に加える。`|D|` が増えなくなるまで繰り返す (`A_D` が行フルランクになれば `v_y = 0`)。
//! 3. **一次独立性の検査**: `B` を優先し、次に `D \ B`、最後にスラック列の順で、一次独立な
//!    `m` 列を選んで基底にする (左から順の疎 LU、Gilbert–Peierls)。
//! 4. **仕上げ**: その基底から `polish_with_true_bounds` (有界双対単体法 + 主単体法への
//!    引き継ぎ) を走らせる。基底が既に最適ならそのまま返る。
//!
//! ## 計算の効率化
//!
//! 参照実装は射影 (最小二乗) を毎回 QR/反復法で一から解くが、ここでは次のようにする:
//!
//! - 射影はどちらも拡大系 `[diag(t) A^T; A diag(m)]` を解いて得る (主: `t_j = 1` (基底候補)
//!   / `H` (非基底)、`m = -ε`。双対: `t_j = ε` (`D`) / `H` (`D` 外)、`m = -1`)。この非零
//!   パターンは全列の `A` で決まり、AMD 順序・記号分解は 1 回だけ (`AugKkt`)。
//! - 1 回の押し出しで `B`/`D` は 1 列ずつしか変わらないので、毎回数値分解し直さず、
//!   分解後の変化を縁取り (bordering) で正確に扱う: 主では非基底に移った列に制約 `v_j = 0`
//!   (縁 `e_j`)、双対では `D` に加わった列を新しい変数 (縁 `[0; a_j]`) として加え、
//!   `k x k` の Schur 補行列だけを密に解く。1 歩の手間は KKT の三角求解 2 回 + `O(k·dim)` で、
//!   `k` が上限 (メモリと手間から決める) に達したら対角を更新して数値分解し直す。
//! - 比率テストで同時に境界 (双対では 0) に達した列は許容誤差でまとめて移す。
//! - 基底の選択は優先順の左から順の疎 LU で、スラック列 (単位列) は消去なしで受理できる。

use super::basis_kernel::{factorize_basis, ft_max_updates, BasisKernel};
use super::slope_intercept_dual::polish_with_true_bounds;
use super::{perturb_random, sparse_lu, NbStatus, SimplexResult, StdForm};
use crate::interior_point::boxed::{solve_box_lp, solve_box_lp_warm, BoxIpmResult, WarmStart};
use crate::interior_point::pdlp::{solve_pdlp, PdlpOptions, PdlpResult};
use crate::interior_point::kkt::AugKkt;
use crate::sparse::{csr_from_row_fn, csr_from_rows, csr_row_iter, sparse_dot_dense, FaerCsr};
use crate::types::Status;
use std::time::Instant;

/// 列の主の状態 (押し出し中)。
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum PStat {
    Basic,
    Lower,
    Upper,
}

/// クロスオーバーのパラメータ (参照実装の既定値に合わせる)。
mod prm {
    /// 境界・0 の判定の絶対許容誤差 (`tol_bound`)。
    pub const TOL_BOUND: f64 = 1e-8;
    /// 非基底の判定で、主変数の境界までの距離と被約費用を比べる比 (`gamma`)。
    pub const GAMMA: f64 = 1.0;
    /// 0 とみなす値 (`epsilon_zero`)。射影の向きの成分・比率テストの分母に使う。
    pub const EPS_ZERO: f64 = 1e-10;
    /// 双対の比率テストで、`D` の列での射影誤差の何倍以下の `|a_j^T v_y|` を 0 とみなすか。
    pub const NOISE_FACTOR: f64 = 10.0;
    /// 1 歩で `A x = b`・`A_D^T y = c_D` からずれてよい量。超えたらその場で補正する。
    pub const DRIFT_TOL: f64 = 1e-9;
    /// 押し出しの向きが零空間に入っているとみなす相対残差 (`‖A v‖ ≤ NULL_REL ‖v‖`)。
    pub const NULL_REL: f64 = 1e-6;
    /// 双対の押し出しの向きの相対残差の上限 (`‖A_D^T v_y‖ ≤ NULL_REL_DUAL |v_y|`)。
    pub const NULL_REL_DUAL: f64 = 1e-3;
    /// 主の射影の向き `v` の成分を 0 とみなす閾値 (摂動費用は大きさ O(1))。
    pub const V_REL_ZERO: f64 = 1e-7;
    /// 主の射影系の下段対角の大きさ (`-ε`)。
    pub const EPS_PRIMAL: f64 = 1e-12;
    /// 双対の射影系で `D` の列に置く上段対角 (リッジ正則化)。
    pub const EPS_DUAL: f64 = 1e-12;
    /// 射影から外す列に置く上段対角 (実質的に列を消す)。
    pub const BIG: f64 = 1e12;
    /// 分解 1 回の手間の見積もり `REFACTOR_WORK_FACTOR * (nnz(L) + dim)` (縁の処理の手間がこれを超えたら
    /// 分解し直す。記号分解・AMD を含む分解は三角求解 1 回 (`2 nnz(L)`) のおよそ 10 倍強)。
    pub const REFACTOR_WORK_FACTOR: f64 = 24.0;
    /// 縁取りの列数の上限 (これを超えたら数値分解し直す)。
    pub const MAX_BORDER: usize = 64;
    /// 縁取りの `K^{-1} U` に使ってよいメモリ (バイト)。
    pub const BORDER_MEM: usize = 512 << 20;
    /// 内点法が収束しなかったとき、最良の反復点の相対残差 (許容値 1e-8 の倍率) がこれ以下なら
    /// クロスオーバーに進む (1e4 倍 = 相対 1e-4 程度)。
    pub const IPM_ACCEPT_REL: f64 = 1e4;
    /// 同じく、ギャップだけはこの倍率まで受理する (主・双対の残差が小さければ、ギャップが残っていても
    /// クロスオーバーと仕上げで直せる: greenbeb・perold。第 10 回の比較で 1e4 から緩めた)。
    pub const IPM_ACCEPT_GAP_REL: f64 = 1e8;
    /// 基底の選択のピボット行の候補にする成分の、未ピボット行の最大成分に対する比。
    pub const LI_PIV_REL: f64 = 0.1;
    /// 行数が `LI_PIV_REL_BIG_M` 以上の問題での比。0.1 では消去が長く続く大きな問題で成長が重なり、選んだ基底が
    /// 単体法の再分解で特異になった (cont11、119,599 行: 頂点の修復・仕上げが破綻して 900 秒で終わらず、0.5 なら頂点が
    /// そのまま採用されて 71〜77 秒)。小さな問題では 0.5 だとフィルが増える (qap15、6,330 行: 20.6 → 27.3 秒)。
    pub const LI_PIV_REL_BIG: f64 = 0.5;
    pub const LI_PIV_REL_BIG_M: usize = 50_000;
    /// 基底の選択で列を受理する残差の相対閾値 (消去後の未ピボット行の最大成分 / 列の最大成分)。1e-9 では
    /// ほぼ一次従属な列も通り、悪条件な基底で仕上げが長引いた (pilot87 25 → 7 秒、pilot.ja 18 → 0.8 秒。第 21 回)。
    pub const LI_TOL: f64 = 1e-2;
    /// 双対の押し出しの開始時に `|D| < DUAL_SKIP_FRAC · m` なら押し出しを飛ばす (欠けた階数が多すぎ、
    /// 押し出しの歩数 ≈ `m - rank(A_D)` が仕上げの単体法より高くつく: cre-*, ken-*)。
    pub const DUAL_SKIP_FRAC: f64 = 0.7;
    /// 双対の押し出しの時間が内点法の時間のこの倍数を超えたら打ち切る。
    pub const DUAL_TIME_FACTOR: f64 = 2.0;
}

/// 拡大系 `K = [diag(t) A^T; A diag(m)]` の分解と、分解後に足した縁取り
/// `[K U; U^T C]` の Schur 補行列による正確な求解。
///
/// 押し出しの 1 回の数値分解の間 (エポック) は右辺 (乱数で摂動した費用・右辺) を固定し、
/// `K^{-1} r` を [`Self::set_base`] で一度だけ計算する。各歩の向きは
/// `w = K^{-1} r - (K^{-1} U) S^{-1} (-(U^T K^{-1} r))` で、新しい縁 1 本の求解と `O(k·dim)` だけで済む。
/// 縁の手間の累計が数値分解 1 回の時間を超えたら ([`Self::should_refactor`]) 分解し直す。
struct BorderedKkt {
    /// 直近の分解の拡大系 (列の部分集合 `cols` だけ)。
    kkt: Option<AugKkt>,
    /// 全体の列数 `n` と行数 `m` (呼び出し側の添字は全体の `n + m`)。
    n: usize,
    m: usize,
    /// 分解に含めた列 (`top_j < BIG`) とその局所添字 (`local[j]`、含まない列は `usize::MAX`)。
    cols: Vec<usize>,
    local: Vec<usize>,
    /// 局所系の次元 `|cols| + m`。
    dim: usize,
    /// 縁の列 (局所系の添字での疎ベクトル)。
    u: Vec<Vec<(usize, f64)>>,
    /// `K^{-1} u_i` (密、局所系)。
    kinv_u: Vec<Vec<f64>>,
    /// Schur 補行列 `S = C - U^T K^{-1} U` (行優先、`k x k`、縁を足すたびに広げる)。
    schur: Vec<Vec<f64>>,
    /// `K^{-1} r` (このエポックの右辺、局所系)。
    base: Vec<f64>,
    /// 局所系の作業領域。
    work: Vec<f64>,
    /// 直近の数値分解にかかった時間と、それ以降の縁の処理の累計時間 (秒)。
    factor_secs: f64,
    border_secs: f64,
    /// 数値分解の回数と三角求解の回数 (統計)。
    n_factor: usize,
    n_solve: usize,
    /// 縁 1 本の求解の時間の累計と回数 (見込みの計算用)。
    border_solve_secs: f64,
    n_border_solves: usize,
    /// 数値分解 (記号分解を含む) の時間の累計 (統計)。
    total_factor_secs: f64,
    /// 分解し直しの判断に使う手間の見積もり (決定的): 分解 1 回の手間 (`REFACTOR_WORK_FACTOR * nnz(L)`) と、
    /// 分解し直した後の縁の処理の手間の累計 (三角求解 1 回 = `2 nnz(L)`、縁の補正 = `k * dim`)。
    /// 以前は実測時間で判断していたため、計時の揺れで分解し直す時点 (と引き直す摂動) が実行ごとに変わり、
    /// クロスオーバーの経路と仕上げの時間が大きくばらついた (pilot87 で 5〜800 秒)。
    factor_work: f64,
    border_work: f64,
    nnz_l: f64,
}

impl BorderedKkt {
    fn new(n: usize, m: usize) -> Self {
        BorderedKkt {
            kkt: None,
            n,
            m,
            cols: Vec::new(),
            local: vec![usize::MAX; n],
            dim: 0,
            u: Vec::new(),
            kinv_u: Vec::new(),
            schur: Vec::new(),
            base: Vec::new(),
            work: Vec::new(),
            factor_secs: 0.0,
            border_secs: 0.0,
            n_factor: 0,
            n_solve: 0,
            border_solve_secs: 0.0,
            n_border_solves: 0,
            total_factor_secs: 0.0,
            factor_work: 0.0,
            border_work: 0.0,
            nnz_l: 0.0,
        }
    }

    /// 縁の数の上限 (`K^{-1} U` のメモリ)。
    fn max_border(&self) -> usize {
        (prm::BORDER_MEM / (8 * self.dim.max(1))).clamp(4, prm::MAX_BORDER)
    }

    /// 全体の添字 → 局所系の添字 (x 側は `local[j]`、行側は `|cols| + i`)。
    #[inline]
    fn to_local(&self, g: usize) -> usize {
        if g < self.n {
            self.local[g]
        } else {
            self.cols.len() + (g - self.n)
        }
    }

    /// 対角 (全体の添字、`top_j >= BIG` の列は系から除く) で拡大系を作り直して数値分解し、
    /// 右辺 `r` (全体の添字) で新しいエポックを始める。非零パターンが変わるので記号分解もやり直す
    /// (除いた列の `A_j A_j^T` 由来の fill-in を持ち込まないため。全列で 1 回だけ記号分解して大きな
    /// 対角で列を消す方法より、cre-b で分解・求解とも軽い)。
    fn factor(&mut self, std: &StdForm, top: &[f64], mid: &[f64], r: &[f64]) {
        let t = Instant::now();
        let (n, m) = (self.n, self.m);
        for &j in &self.cols {
            self.local[j] = usize::MAX;
        }
        self.cols.clear();
        for j in 0..n {
            if top[j] < prm::BIG {
                self.local[j] = self.cols.len();
                self.cols.push(j);
            }
        }
        let ns = self.cols.len();
        let rows: Vec<Vec<(usize, f64)>> = (0..m)
            .map(|i| std.rows.row(i).iter().filter(|&&(j, _)| self.local[j] != usize::MAX).map(|&(j, v)| (self.local[j], v)).collect())
            .collect();
        let a_sub = csr_from_rows(&rows, ns);
        drop(rows);
        let mut kkt = AugKkt::new(&a_sub);
        let top_l: Vec<f64> = self.cols.iter().map(|&j| top[j]).collect();
        kkt.factor(&top_l, mid);
        self.dim = ns + m;
        self.base = vec![0.0; self.dim];
        for (k, &j) in self.cols.iter().enumerate() {
            self.base[k] = r[j];
        }
        self.base[ns..].copy_from_slice(&r[n..]);
        kkt.solve_in_place(&mut self.base);
        self.kkt = Some(kkt);
        self.u.clear();
        self.kinv_u.clear();
        self.schur.clear();
        self.n_factor += 1;
        self.n_solve += 1;
        self.factor_secs = t.elapsed().as_secs_f64();
        self.total_factor_secs += self.factor_secs;
        self.border_secs = 0.0;
        self.nnz_l = self.kkt.as_ref().map_or(0, |k| k.factor_nnz()) as f64;
        self.factor_work = tunable!("ENOMOTO_T_XO_REFACTOR_WORK", prm::REFACTOR_WORK_FACTOR, f64) * (self.nnz_l + self.dim as f64);
        self.border_work = 0.0;
    }

    /// 縁を `extra` 本足す前に分解し直すべきか: メモリの上限か、縁の手間 (これまでの累計 + これから足す
    /// `extra` 本の求解の見込み) が数値分解 1 回を上回るなら分解し直す (許容誤差の範囲で一度に多くの列が
    /// D に入る退化した問題 (cre-b) で、1 列ずつ縁を足すより速い)。
    fn should_refactor(&self, extra: usize) -> bool {
        let solve_work = 2.0 * self.nnz_l + (self.u.len() + extra) as f64 * self.dim as f64;
        self.u.len() + extra > self.max_border() || self.border_work + extra as f64 * solve_work > self.factor_work
    }

    /// 縁 `u` (全体の添字) と右下 `c` を加える。x 側の添字は分解に含まれる列でなければならない。
    fn add_border(&mut self, u: Vec<(usize, f64)>, c: f64) {
        let t = Instant::now();
        let u: Vec<(usize, f64)> = u.into_iter().map(|(g, v)| (self.to_local(g), v)).collect();
        debug_assert!(u.iter().all(|&(i, _)| i < self.dim));
        let mut w = vec![0.0; self.dim];
        for &(i, v) in &u {
            w[i] = v;
        }
        self.kkt.as_mut().expect("factor first").solve_in_place(&mut w);
        self.n_solve += 1;
        self.border_solve_secs += t.elapsed().as_secs_f64();
        self.n_border_solves += 1;
        self.border_work += 2.0 * self.nnz_l + (self.u.len() + 1) as f64 * self.dim as f64;
        let k = self.u.len();
        let mut row = Vec::with_capacity(k + 1);
        for i in 0..k {
            let sij = -sparse_dot_dense(&self.u[i], &w);
            self.schur[i].push(sij);
            row.push(sij);
        }
        row.push(c - sparse_dot_dense(&u, &w));
        self.schur.push(row);
        self.u.push(u);
        self.kinv_u.push(w);
        self.border_secs += t.elapsed().as_secs_f64();
    }

    /// 局所系の解 `w` に縁の補正 `w -= (K^{-1} U) S^{-1} (U^T w - rb)` を施す。
    fn border_correct(&self, w: &mut [f64], rb: &[f64]) {
        let k = self.u.len();
        if k == 0 {
            return;
        }
        // S λ = rb - U^T K^{-1} r、w = K^{-1} r - (K^{-1} U) λ
        let g: Vec<f64> = (0..k).map(|i| rb[i] - sparse_dot_dense(&self.u[i], w)).collect();
        let mut sflat: Vec<f64> = self.schur.iter().flatten().copied().collect();
        let lam = dense_solve(k, &mut sflat, g);
        for j in 0..k {
            let l = lam[j];
            if l != 0.0 {
                for (o, wi) in w.iter_mut().zip(&self.kinv_u[j]) {
                    *o -= l * wi;
                }
            }
        }
    }

    /// 局所系の解を全体の添字 (長さ `n + m`、系に含まない列は 0) に書く。
    fn scatter(&self, w: &[f64], out: &mut [f64]) {
        let (n, ns) = (self.n, self.cols.len());
        out[..n].fill(0.0);
        for (k, &j) in self.cols.iter().enumerate() {
            out[j] = w[k];
        }
        out[n..].copy_from_slice(&w[ns..]);
    }

    /// 縁取り系 `[K U; U^T C] [w; λ] = [r; rb]` の `w` を `r` (全体の添字) に上書きする (任意の右辺)。
    /// 系に含まない列の右辺は無視する。
    fn solve_general(&mut self, r: &mut [f64], rb: &[f64]) {
        let t = Instant::now();
        let (n, ns) = (self.n, self.cols.len());
        let mut w = std::mem::take(&mut self.work);
        w.clear();
        w.resize(self.dim, 0.0);
        for (k, &j) in self.cols.iter().enumerate() {
            w[k] = r[j];
        }
        w[ns..].copy_from_slice(&r[n..]);
        self.kkt.as_mut().expect("factor first").solve_in_place(&mut w);
        self.n_solve += 1;
        self.border_work += 2.0 * self.nnz_l + self.u.len() as f64 * self.dim as f64;
        self.border_correct(&mut w, rb);
        self.scatter(&w, r);
        self.work = w;
        self.border_secs += t.elapsed().as_secs_f64();
    }

    /// 現在の縁取り系での `[K U; U^T C]^{-1} [r; 0]` の上段 (`r` はこのエポックの右辺) を `out`
    /// (全体の添字) に書く。
    fn solve_base(&mut self, out: &mut [f64]) {
        let t = Instant::now();
        let mut w = std::mem::take(&mut self.work);
        w.clear();
        w.extend_from_slice(&self.base);
        let zeros = vec![0.0; self.u.len()];
        self.border_work += self.u.len() as f64 * self.dim as f64;
        self.border_correct(&mut w, &zeros);
        self.scatter(&w, out);
        self.work = w;
        self.border_secs += t.elapsed().as_secs_f64();
    }
}

/// 部分ピボット付きガウス消去で `S x = rhs` を解く (`k` は小さい)。特異な列は 0 にする。
fn dense_solve(k: usize, s: &mut [f64], mut rhs: Vec<f64>) -> Vec<f64> {
    let mut perm: Vec<usize> = (0..k).collect();
    for col in 0..k {
        let (mut best, mut bv) = (col, s[perm[col] * k + col].abs());
        for r in col + 1..k {
            let v = s[perm[r] * k + col].abs();
            if v > bv {
                best = r;
                bv = v;
            }
        }
        perm.swap(col, best);
        let pr = perm[col];
        let piv = s[pr * k + col];
        if piv.abs() < 1e-300 {
            continue;
        }
        for r in col + 1..k {
            let rr = perm[r];
            let f = s[rr * k + col] / piv;
            if f != 0.0 {
                for c in col..k {
                    s[rr * k + c] -= f * s[pr * k + c];
                }
                rhs[rr] -= f * rhs[pr];
            }
        }
    }
    let mut x = vec![0.0; k];
    for col in (0..k).rev() {
        let pr = perm[col];
        let piv = s[pr * k + col];
        if piv.abs() < 1e-300 {
            continue;
        }
        let mut v = rhs[pr];
        for c in col + 1..k {
            v -= s[pr * k + c] * x[c];
        }
        x[col] = v / piv;
    }
    x
}

/// クロスオーバーの統計 (`ENOMOTO_DEBUG_CROSSOVER`)。
#[derive(Default, Debug)]
struct Stats {
    ipm_iters: usize,
    basic_after_detect: usize,
    primal_steps: usize,
    basic_after_push: usize,
    dual_active_start: usize,
    dual_steps: usize,
    primal_corrections: usize,
    dual_corrections: usize,
    dual_active_end: usize,
    li_from_b: usize,
    li_from_d: usize,
    li_slack: usize,
    factors: usize,
    solves: usize,
    factor_secs: f64,
}

/// `‖A x - b‖∞` (診断用)。
fn primal_resid(std: &StdForm, x: &[f64]) -> f64 {
    let mut r = std.b.clone();
    for j in 0..std.n_total {
        for &(i, a) in std.cols.col(j) {
            r[i] -= a * x[j];
        }
    }
    r.iter().fold(0.0f64, |m, v| m.max(v.abs()))
}

/// 列 `j` の `A` の列 (`std.cols`)。
#[inline]
fn col(std: &StdForm, j: usize) -> &[(usize, f64)] {
    std.cols.col(j)
}

/// `out = A^T y` (全列)。
fn at_y(std: &StdForm, y: &[f64], out: &mut [f64]) {
    use rayon::prelude::*;
    out.par_iter_mut().enumerate().for_each(|(j, o)| *o = sparse_dot_dense(std.cols.col(j), y));
}

/// 乱数 (列番号と回数のハッシュ、[0, 1))。
#[inline]
fn rnd(j: usize, round: usize) -> f64 {
    perturb_random(j.wrapping_mul(0x9E37_79B9).wrapping_add(round.wrapping_mul(0x85EB_CA6B)))
}

/// 内点法 + クロスオーバーで `std` を解く。内点法が最適に収束しなければ `None`
/// (呼び出し側が傾き・切片二段解法で解き直す)。
/// [`solve_ipm_crossover_with`] の設定。
#[derive(Default)]
pub(super) struct XoOptions<'a> {
    /// 内点法の双対の近接中心 (LP の符号。二段解法の段階 A の双対など)。
    pub dual_center: Option<&'a [f64]>,
    /// 真なら問題が双対実行可能だと分かっている (段階 A で `z^1 = 0`)。内点法は「最適」か「双対の発散
    /// (主実行不能)」だけを結論し、主実行不能なら `Infeasible` を返す。
    pub dual_feasible_known: bool,
    /// 内点法を飛ばして使う点 `(x (全列), y, 内点法の時間)`。境界にある列を固定した小さな問題で、元の問題の内点法の
    /// 点からクロスオーバーを続けるときに使う ([`fix_and_resolve`])。
    pub given_point: Option<(&'a [f64], &'a [f64], f64)>,
    /// 基底の足りない列を、スラックで埋める前に被約費用 |s_j| の小さい列から試して埋める (足りない数のこの倍まで試す。
    /// `ENOMOTO_T_XO_FILL_BY_S` と同じで、大きい方を使う。0 で使わない)。試作 `ENOMOTO_MIP_ROOTLP_PRESOLVE=d` が使う: 主双対の
    /// 最適な点は退化していて境界の内側の列が少なく (neos-873061 で 184 本 / 93292 行)、スラックで埋めると双対実行不能が残り
    /// 仕上げの単体法に 95 秒以上かかった (埋めると 0.24 秒)
    pub fill_by_s: usize,
    /// 真なら押し出し (主の押し出し・基底の選択・Megiddo 式の押し出し) で作った基底と、その基底解 (頂点) を
    /// [`XO_VERTEX`] に残して、仕上げの単体法を走らせずに `None` を返す (分枝限定法のヒューリスティクス用)。
    /// この基底は主実行可能な頂点を与えるが、**双対実行可能とは限らない** (最適基底ではない)。
    pub vertex_only: bool,
    /// 真なら内点法の点 (全列の `x` (上下限に収めたもの)、`y`、内点法の時間) を [`XO_IPM_POINT`] に残して、
    /// クロスオーバーに進まずに `None` を返す (双対化した問題の点から元の問題の点を作る、[`solve_ipm_crossover_dualized`])。
    pub ipm_point_only: bool,
}

/// 試作 `ENOMOTO_XO_INTFIRST` (既定では使わない、analysis/deep_triptim1_20261203 の 7 節): MIP の整数列の印 (構造の列の数の長さ)。
/// MIP の求解が根の LP の前に置き ([`set_xo_int_hint`])、クロスオーバーは構造の列の数が合うときだけ使う ([`xo_int_hint`])。
/// どのスレッドで内点法 + クロスオーバーを解いても同じに効くよう、スレッドごとでなくプロセスで 1 つ持つ (順の決め方にだけ使い、
/// 合わない問題には使わないので、ほかの問題の LP に紛れても正しさは変わらない)
static XO_INT_HINT: crate::solve_id::Slots<Option<std::sync::Arc<Vec<bool>>>> = crate::solve_id::Slots::new(|| None);

/// [`XO_INT_HINT`] を置く (`None` で消す)。
pub(crate) fn set_xo_int_hint(h: Option<std::sync::Arc<Vec<bool>>>) {
    if let Ok(mut g) = XO_INT_HINT.write() {
        *g = h;
    }
}

/// 試作 `ENOMOTO_XO_INTFIRST` が有効で、置いた印の長さが構造の列の数 `n_orig` と合えば、その印。
fn xo_int_hint(n_orig: usize) -> Option<std::sync::Arc<Vec<bool>>> {
    if env_str!("ENOMOTO_XO_INTFIRST").is_none() {
        return None;
    }
    XO_INT_HINT.read().ok()?.as_ref().filter(|h| h.len() == n_orig).cloned()
}

thread_local! {
    /// `vertex_only` で止めたときの (基底 (列番号、長さ m), 基底解 (全列。主実行可能でなければ `None`))。
    static XO_VERTEX: std::cell::RefCell<Option<(Vec<usize>, Option<Vec<f64>>)>> = const { std::cell::RefCell::new(None) };
}

/// 試作 `ENOMOTO_XO_PUSH_RACE` (既定オフ、analysis/ipmprof_20261204 の 8 節): 押し出しを始めたことを、同時に二段解法を一から解く側
/// ([`super::solve_ipm_crossover_engine`]) に知らせる合図。状態は 0 (待ち)・1 (押し出しを始めた)・2 (クロスオーバーが終わった)。
pub(super) struct PushSignal {
    state: std::sync::Mutex<u8>,
    cv: std::sync::Condvar,
}

impl PushSignal {
    pub(super) fn new() -> Self {
        PushSignal { state: std::sync::Mutex::new(0), cv: std::sync::Condvar::new() }
    }
    /// 状態を `s` に進める (戻さない)。
    pub(super) fn set(&self, s: u8) {
        let mut g = self.state.lock().unwrap();
        if *g < s {
            *g = s;
        }
        self.cv.notify_all();
    }
    /// 状態が 0 でなくなるまで待って、その状態を返す。
    pub(super) fn wait(&self) -> u8 {
        let mut g = self.state.lock().unwrap();
        while *g == 0 {
            g = self.cv.wait(g).unwrap();
        }
        *g
    }
}

thread_local! {
    /// [`PushSignal`] (置かれていれば、このスレッドのクロスオーバーは二段解法と同時に解いている扱い)。
    pub(super) static PUSH_SIGNAL: std::cell::RefCell<Option<std::sync::Arc<PushSignal>>> = const { std::cell::RefCell::new(None) };
}

/// 二段解法と同時に解いているか: 共有の下界がある (`RootSolver::Auto`・MIP の根の同時実行・G5SEQ) か、
/// 試作 `ENOMOTO_XO_PUSH_RACE` で押し出しの間に二段解法を一から走らせているか。同時に解いているなら、押し出しと修復に
/// 時間の上限をかけない (止まらないことは、同時に走る二段解法が受け持つ)。
fn race_like() -> bool {
    crate::cancel::bound().is_some() || PUSH_SIGNAL.with(|p| p.borrow().is_some())
}

/// 試作 `ENOMOTO_XO_PUSH_RACE` (既定オフ): [`super::solve_ipm_crossover_engine`] が、押し出しを始めた時点から二段解法を一から同時に解き、
/// 先に結論を出した側を採る (押し出しと修復に時間の上限をかけない。MIP の根の同時実行と同じ扱い)。
pub(super) fn push_race_on() -> bool {
    env_str!("ENOMOTO_XO_PUSH_RACE").is_some_and(|v| v != "0")
}

/// 試作 `ENOMOTO_XO_PUSH_FINISH` (既定オフ、analysis/ipmprof_20261204 の 8 節): 押し出しが時間切れで超基底を多く残しても
/// クロスオーバーを諦めず (二段解法を一から解かず)、残りを近い方の境界に置いた基底から修復・仕上げに進む。
pub(super) fn push_finish_on() -> bool {
    env_str!("ENOMOTO_XO_PUSH_FINISH").is_some_and(|v| v != "0")
}

/// 試作 `ENOMOTO_XO_PUSH_TRIAL` (既定は切、analysis/rootheavy_20261228 の c 節): 単独の LP の押し出しで、今の上限 (内点法の秒 × 2 + 1 秒) に着いたら
/// 押し出しを捨てて二段解法に移る代わりに、残りの押し出しの見込み (残り × それまでの 1 本の手間) と同じだけの手間を二段解法に渡して 1 回だけ試す。
/// 結論が出ればそれを採り、出なければ押し出しの続きに戻る (その後は上限なし)。二段解法の手間は残りの本数や行数から見込めない (1.6 秒〜900 秒超) ので、
/// 見込みを当てずに、余分を高々「残りの見込み」1 回分に抑える。小さな問題で試しを始めさせるには、`ENOMOTO_T_XO_PUSH_TRIAL_BASE` (1 秒の下駄に当たる手間、既定 1e9) を下げる。渡す手間は `ENOMOTO_T_XO_PUSH_TRIAL_CAP` 倍 (既定 1) にできる (どちらも試験用)。時計は壁時計ではなく手間 ([`crate::ticks`]) なので、止まる所は走りごとに変わらない。
pub(super) fn push_trial_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_XO_PUSH_TRIAL").is_some_and(|v| v != "0" && v != "off"))
}

/// `lp_solver="ipm_crossover"` の明示では、押し出しに時間の上限をかけず最後まで続ける (既定。`ENOMOTO_XO_EXPLICIT_FULL=0` で前の形: 内点法の秒 × 2 + 1 秒で
/// あきらめて二段解法を一から解く)。指定した解き方で解く、という利用者の判断 (2026-12-29、analysis/rootheavy_20261228 の e 節)。
/// 二段解法に移るのは [`note_why`] の理由があるときだけで、理由をログに 1 行出す
pub(super) fn explicit_full_on() -> bool {
    env_str!("ENOMOTO_XO_EXPLICIT_FULL").is_none_or(|v| v != "0" && v != "off")
}

/// 二段解法で解き直す理由を置く (英語、[`super::solve_ipm_crossover_engine`] がログに出す)
fn note_why(s: &'static str) {
    XO_WHY.with(|w| w.set(Some(s)));
}

/// [`push_trial_on`] の試しの中身: 引数は残りの本数と、押し出しに使った手間・済んだ本数。結論が出たら真 (結果は呼び出し側が持つ)
struct PushTrial<'a> {
    /// 押し出しがこの手間を使ったら試す
    start: f64,
    run: &'a mut dyn FnMut(usize, f64, usize) -> bool,
}

thread_local! {
    /// [`push_trial_on`] の試しに使う LP のオプション (単独の LP の内点法 + クロスオーバーの入口が置く。なければ試さない) と、入口での内点法の手間
    pub(super) static PUSH_TRIAL_OPTS: std::cell::Cell<Option<(crate::types::LpOptions, f64)>> = const { std::cell::Cell::new(None) };
    /// `lp_solver="ipm_crossover"` を明示した求解の中 (単独の LP の入口が置く。同時実行・MIP の内点法では偽)
    pub(super) static XO_EXPLICIT: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// 結論を出せなかった理由 ([`note_why`])
    pub(super) static XO_WHY: std::cell::Cell<Option<&'static str>> = const { std::cell::Cell::new(None) };
    /// 押し出しの時間切れ・基底の特異でクロスオーバーを諦めた印 ([`solve_ipm_crossover`] が元の問題で内点法をやり直さないため)。
    static XO_GAVE_UP: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

thread_local! {
    /// 診断用 (`ENOMOTO_MIP_ROOTLP_BOTH_DIAG`): このスレッドで最後に内点法 (与えた点でない) が終わった時刻。内点法とクロスオーバーの
    /// 時間を分けて測るのに使う (記録するだけで、求解の経路には使わない)。
    pub(super) static XO_IPM_END: std::cell::Cell<Option<Instant>> = const { std::cell::Cell::new(None) };
    /// 真の間は仕上げに非基底の向きを渡さない (`ENOMOTO_T_XO_CLEANUP_HINT`・`ENOMOTO_XO_MIP_CLEANUP_HINT` によらず)。MIP の LP が
    /// 尺度をそろえた写しで内点法 + クロスオーバーを解き、係数の幅が極端に大きいとき (`ENOMOTO_XO_MIP_SCALE`) に立てる。
    pub(super) static XO_NO_CLEANUP_HINT: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// 診断 `ENOMOTO_MIP_XOLAZY_LOG` (analysis/xolazy_20261111.md) の時刻の記録: (内点法の終わり, 押し出しの終わり = 仕上げの単体法の始め,
/// 仕上げの終わり)。同時実行の内点法側のスレッドが [`XO_STAMP`] に置き、呼び出し側が勝ち負けの時点で読む (記録するだけ)。
/// `y_ipm` は内点法の双対 (標準形の行。押し出しの前の値、双対化しない経路だけ)。
pub(crate) type XoStamp = std::sync::Arc<std::sync::Mutex<XoStampData>>;

#[derive(Default)]
pub(crate) struct XoStampData {
    pub(crate) t: [Option<Instant>; 3],
    pub(crate) y_ipm: Option<Vec<f64>>,
}

thread_local! {
    /// [`XoStamp`] の置き場 (このスレッドで解くクロスオーバーの時刻を書く。`None` なら書かない)。
    pub(crate) static XO_STAMP: std::cell::RefCell<Option<XoStamp>> = const { std::cell::RefCell::new(None) };
}

fn xo_stamp(k: usize) {
    XO_STAMP.with(|s| {
        if let Some(s) = s.borrow().as_ref() {
            if let Ok(mut a) = s.lock() {
                a.t[k] = Some(Instant::now());
            }
        }
    });
}

thread_local! {
    /// `ipm_point_only` で止めたときの内点法の点 `(x, y, 内点法の時間)`。
    static XO_IPM_POINT: std::cell::RefCell<Option<(Vec<f64>, Vec<f64>, f64)>> = const { std::cell::RefCell::new(None) };
}

thread_local! {
    /// `given_point` で解いたクロスオーバーの最後の基底 (`basis_pos`)。呼び出し側が元の問題の基底に戻すのに使う。
    static GIVEN_LAST_BASIS: std::cell::RefCell<Option<Vec<Option<usize>>>> = const { std::cell::RefCell::new(None) };
}

/// 固定列 (`lb == ub`) を除いた問題 (内点法に渡す形)。
struct Reduced {
    free_cols: Vec<usize>,
    a: crate::sparse::FaerCsr,
    b: Vec<f64>,
    l: Vec<f64>,
    u: Vec<f64>,
}

/// 内点法の前に行・列をそろえた問題 `(R A C, R b, C c, l/C, u/C)` と縮尺 `(dr, dc)` (`x = dc ∘ x'`、`y = dr ∘ y'`)。
/// `mode` 1: Pock–Chambolle (α = 1、行・列の絶対値の和の平方根で割る)、2: 幾何平均 (行・列の最大と最小の非零の
/// 絶対値の積の平方根で割る、`ENOMOTO_T_XO_IPM_GEO_PASSES` 回)、3: 幾何平均の後に平衡化 (行・列の最大絶対値を 1 に)、
/// 4: 平衡化だけ、5: Pock–Chambolle の行だけ、6: Pock–Chambolle の列だけ、7: 変数の値の大きさの見積もりで列を割り、行の最大を 1 に。
#[allow(clippy::type_complexity)]
fn ipm_prescaled(a: &FaerCsr, b: &[f64], c: &[f64], l: &[f64], u: &[f64], mode: u8) -> (FaerCsr, Vec<f64>, Vec<f64>, Vec<f64>, Vec<f64>, Vec<f64>, Vec<f64>) {
    let m = a.nrows();
    let n = a.ncols();
    let mut rows: Vec<Vec<(usize, f64)>> = (0..m).map(|i| csr_row_iter(a, i).filter(|&(_, v)| v != 0.0).collect()).collect();
    let mut dr = vec![1.0f64; m];
    let mut dc = vec![1.0f64; n];
    let fin = |v: f64| if v > 0.0 && v.is_finite() { v } else { 1.0 };
    // 行の縮尺を掛けてから列の縮尺を求めて掛ける (行 → 列の順)。`row_f`/`col_f` は非零の絶対値の列から縮尺を返す。
    let pass = |rows: &mut Vec<Vec<(usize, f64)>>, dr: &mut [f64], dc: &mut [f64], f: &dyn Fn(f64, f64, f64) -> f64| {
        let mut st = vec![(0.0f64, f64::INFINITY, 0.0f64); m];
        for (i, r) in rows.iter().enumerate() {
            for &(_, v) in r {
                let a = v.abs();
                st[i] = (st[i].0.max(a), st[i].1.min(a), st[i].2 + a);
            }
        }
        let rs: Vec<f64> = st.iter().map(|&(mx, mn, sm)| if mx > 0.0 { f(mx, mn, sm) } else { 1.0 }).collect();
        for (i, r) in rows.iter_mut().enumerate() {
            for e in r.iter_mut() {
                e.1 *= rs[i];
            }
            dr[i] *= rs[i];
        }
        let mut st = vec![(0.0f64, f64::INFINITY, 0.0f64); n];
        for r in rows.iter() {
            for &(j, v) in r {
                let a = v.abs();
                st[j] = (st[j].0.max(a), st[j].1.min(a), st[j].2 + a);
            }
        }
        let cs: Vec<f64> = st.iter().map(|&(mx, mn, sm)| if mx > 0.0 { f(mx, mn, sm) } else { 1.0 }).collect();
        for r in rows.iter_mut() {
            for e in r.iter_mut() {
                e.1 *= cs[e.0];
            }
        }
        for j in 0..n {
            dc[j] *= cs[j];
        }
    };
    match mode {
        1 | 5 | 6 => {
            // Pock–Chambolle は行・列とも元の行列の和で同時に求める (5: 行だけ、6: 列だけ)。
            let mut rsum = vec![0.0f64; m];
            let mut csum = vec![0.0f64; n];
            for (i, r) in rows.iter().enumerate() {
                for &(j, v) in r {
                    rsum[i] += v.abs();
                    csum[j] += v.abs();
                }
            }
            if mode != 6 {
                dr = rsum.iter().map(|&v| 1.0 / fin(v).sqrt()).collect();
            }
            if mode != 5 {
                dc = csum.iter().map(|&v| 1.0 / fin(v).sqrt()).collect();
            }
        }
        7 => {
            // 変数の値の大きさでそろえる: s_j = max(1, min(有限の上下限の大きさ, min_i |b_i| / |a_ij|)) で列を割り
            // (x = s ∘ x')、行の最大の絶対値を 1 にする (右辺が 5.7e8 に達する ns1688926 は、内点法の許容 (|b| などに対する
            // 相対値) では絶対値で 1 程度の残差が残り、終点から作った頂点の目的値が最適値から 18% ずれていた)。
            let mut est = vec![f64::INFINITY; n];
            for (i, r) in rows.iter().enumerate() {
                let bi = b[i].abs();
                if bi > 0.0 {
                    for &(j, v) in r {
                        est[j] = est[j].min(bi / v.abs());
                    }
                }
            }
            let cap = tunable!("ENOMOTO_T_XO_IPM_MAG_CAP", 1e8f64, f64);
            for j in 0..n {
                let bnd = [l[j], u[j]].iter().filter(|v| v.is_finite()).fold(0.0f64, |m, v| m.max(v.abs()));
                let e = if bnd > 0.0 { est[j].min(bnd) } else { est[j] };
                dc[j] = if e.is_finite() { e.clamp(1.0, cap) } else { 1.0 };
            }
            for (i, r) in rows.iter().enumerate() {
                let mx = r.iter().fold(0.0f64, |m, &(j, v)| m.max((v * dc[j]).abs()));
                dr[i] = 1.0 / fin(mx);
            }
        }
        _ => {
            if mode == 2 || mode == 3 {
                for _ in 0..tunable!("ENOMOTO_T_XO_IPM_GEO_PASSES", 4usize, usize) {
                    pass(&mut rows, &mut dr, &mut dc, &|mx, mn, _| 1.0 / fin(mx * mn).sqrt());
                }
            }
            if mode == 3 || mode == 4 {
                pass(&mut rows, &mut dr, &mut dc, &|mx, _, _| 1.0 / fin(mx));
            }
        }
    }
    drop(rows);
    let a_s = csr_from_row_fn(m, n, a.compute_nnz(), |i, r| r.extend(csr_row_iter(a, i).map(|(j, v)| (j, v * dr[i] * dc[j]))));
    let b_s = (0..m).map(|i| b[i] * dr[i]).collect();
    let c_s = (0..n).map(|j| c[j] * dc[j]).collect();
    let l_s = (0..n).map(|j| l[j] / dc[j]).collect();
    let u_s = (0..n).map(|j| u[j] / dc[j]).collect();
    (a_s, b_s, c_s, l_s, u_s, dr, dc)
}

fn reduce_fixed(std: &StdForm) -> Reduced {
    let n = std.n_total;
    let m = std.n_rows;
    let free_cols: Vec<usize> = (0..n).filter(|&j| std.lb[j] < std.ub[j]).collect();
    let mut new_idx = vec![usize::MAX; n];
    for (k, &j) in free_cols.iter().enumerate() {
        new_idx[j] = k;
    }
    let mut b = std.b.clone();
    let nnz = free_cols.iter().map(|&j| std.cols.col(j).len()).sum();
    let a = csr_from_row_fn(m, free_cols.len(), nnz, |i, r| {
        b[i] = std.b[i];
        for &(j, v) in std.rows.row(i) {
            if new_idx[j] != usize::MAX {
                r.push((new_idx[j], v));
            } else {
                b[i] -= v * std.lb[j];
            }
        }
    });
    let l = free_cols.iter().map(|&j| std.lb[j]).collect();
    let u = free_cols.iter().map(|&j| std.ub[j]).collect();
    Reduced { free_cols, a, b, l, u }
}

/// 分枝限定法のヒューリスティクス用の内点法の結果 ([`interior_point`])。
pub(crate) struct InteriorResult {
    /// 内点法の解 (標準形の全列。固定列はその値)。
    pub x: Vec<f64>,
    /// クロスオーバーの押し出しで作った (基底 (列番号、長さ m), 頂点 (全列、主実行可能でなければ `None`))。
    /// 基底は双対実行可能とは限らない (仕上げの単体法を走らせていない) ので、最適基底として扱わないこと。
    pub vertex: Option<(Vec<usize>, Option<Vec<f64>>)>,
    /// 費用つきのときの内点法の双対 (標準形の行、近似)。試作 `ENOMOTO_MIP_FIXMORE` の `u` (src/mip/fixmore.rs) が使う。
    pub y: Option<Vec<f64>>,
    /// 費用 0 のときの内点法の双対 (標準形の行、近似)。試作 `ENOMOTO_MIP_HO4_ACFIX` の `d` (src/mip/heur_ipm.rs) が使う。
    pub y0: Option<Vec<f64>>,
}

/// `std` を内点法で解き (`zero_cost` なら費用 0、つまり実行可能領域の中心付近の点)、`want_vertex` なら
/// その点からクロスオーバーの押し出しだけを行って頂点と基底も返す。内点法が最適 (または受理できる残差) に
/// 達しなければ `None`。時間の上限は呼び出し側が打ち切りトークン ([`crate::cancel`]) で掛ける。
pub(crate) fn interior_point(std: &StdForm, zero_cost: bool, want_vertex: bool) -> Option<InteriorResult> {
    let t0 = Instant::now();
    let r = reduce_fixed(std);
    let c: Vec<f64> = if zero_cost { vec![0.0; r.free_cols.len()] } else { r.free_cols.iter().map(|&j| std.c[j]).collect() };
    let max_iters = tunable!("ENOMOTO_T_IPM_MAX_ITERS", 200usize, usize);
    let warm = WarmStart { dual_feasible_known: zero_cost, ..Default::default() };
    let ipm = solve_box_lp_warm(&r.a, &r.b, &c, &r.l, &r.u, max_iters, Some(&warm));
    if crate::cancel::is_cancelled() {
        return None;
    }
    let accepted = ipm.rel_res.0.max(ipm.rel_res.1) <= prm::IPM_ACCEPT_REL;
    if !(ipm.status == Status::Optimal || (ipm.status == Status::NotSolved && accepted)) {
        return None;
    }
    let mut x = std.lb.clone();
    for (k, &j) in r.free_cols.iter().enumerate() {
        x[j] = ipm.x[k].clamp(std.lb[j], std.ub[j]);
    }
    let mut vertex = None;
    if want_vertex && !zero_cost {
        XO_VERTEX.with(|v| *v.borrow_mut() = None);
        let secs = t0.elapsed().as_secs_f64();
        let _ = solve_ipm_crossover_with(std, &XoOptions { given_point: Some((&x, &ipm.y, secs)), vertex_only: true, ..Default::default() });
        vertex = XO_VERTEX.with(|v| v.borrow_mut().take());
    }
    // 試作 `ENOMOTO_MIP_FIXMORE` の `u` (src/mip/fixmore.rs): 費用つきの点の双対 (行は標準形のまま。固定列を除いても行は同じ)
    let y = (!zero_cost && ipm.y.len() == std.n_rows).then(|| ipm.y.clone());
    let y0 = (zero_cost && ipm.y.len() == std.n_rows).then(|| ipm.y.clone());
    Some(InteriorResult { x, vertex, y, y0 })
}

/// 費用 0 の実行可能性問題を内点法で解く (`y = 0` が双対実行可能なので、結論は「実行可能」か「双対の発散
/// = 実行不能」)。`Some(true)` は実行可能、`Some(false)` は実行不能 (Farkas の証明つき)、`None` は不明。
pub(super) fn ipm_feasibility(std: &StdForm) -> Option<bool> {
    let r = reduce_fixed(std);
    let c0 = vec![0.0; r.free_cols.len()];
    let warm = WarmStart { dual_feasible_known: true, ..Default::default() };
    let max_iters = tunable!("ENOMOTO_T_IPM_MAX_ITERS", 200usize, usize);
    let ipm = solve_box_lp_warm(&r.a, &r.b, &c0, &r.l, &r.u, max_iters, Some(&warm));
    match ipm.status {
        Status::Optimal => Some(true),
        Status::Infeasible => Some(false),
        _ => None,
    }
}

/// 内点法 + クロスオーバー。単体法が双対化する問題 ([`super::dualize::build`] の判定、行数 ≫ 構造列数) は、
/// 内点法でも双対 LP を解き (Newton 系の次元が行数から構造列数に減る)、仕上げの単体法の最適基底の行の双対から
/// 元の解を戻す。双対 LP で解けなかったら元の問題で解く (`ENOMOTO_T_XO_DUALIZE=0` で双対化しない)。
pub(super) fn solve_ipm_crossover(std: &StdForm) -> Option<SimplexResult> {
    let _tk = crate::mip::tkscan::span2("xover");
    crate::ticks::debug_line("xo_start");
    if tunable!("ENOMOTO_T_XO_DUALIZE", 1u8, u8) != 0 {
        XO_GAVE_UP.with(|g| g.set(false));
        if let Some(r) = solve_ipm_crossover_dualized(std) {
            return Some(r);
        }
        // 双対 LP の押し出しが時間切れで諦めたなら、元の問題で内点法をやり直さず二段解法に任せる。
        if crate::cancel::is_cancelled() || XO_GAVE_UP.with(|g| g.get()) {
            return None;
        }
    }
    // 診断用 (`ENOMOTO_DEBUG_XO_POINT_LOAD=ファイル`): 双対化しない問題でも、前に書き出した点を読んで内点法を飛ばす
    // (`ENOMOTO_DEBUG_XO_POINT_SAVE` で書き出したもの。大きさが合わなければ普通に解く)。
    if let Some((x, y)) = env_str!("ENOMOTO_DEBUG_XO_POINT_LOAD").and_then(|f| load_point(&f, std.n_total, std.n_rows)) {
        let secs = env_str!("ENOMOTO_DEBUG_XO_POINT_SECS").and_then(|v| v.parse().ok()).unwrap_or(1e6);
        return solve_ipm_crossover_with(std, &XoOptions { given_point: Some((&x, &y, secs)), ..Default::default() });
    }
    let r = solve_ipm_crossover_with(std, &XoOptions::default());
    crate::ticks::debug_line("xo_end");
    r
}

/// 双対 LP を内点法 + クロスオーバーで解いて元の解を戻す。対象外・諦めたときは `None`。
///
/// 既定 (`ENOMOTO_T_XO_DUALIZE_BACK=1`) では、双対 LP の内点法の点から元の問題の主双対の点を戻し
/// ([`super::dualize::Dualized::primal_point`])、元の問題で内点法を飛ばしてクロスオーバーを続ける。双対 LP の頂点は
/// 内点法の解の退化 (双対 LP では元の問題の主の退化) で双対実行不能が多く、仕上げの単体法が長い (supportcase10:
/// 双対実行不能 13,339 本、仕上げ 75 秒以上)。元の問題では頂点を下界で確かめる判定が使える (双対の記録が要らない)。
/// 0 で従来どおり双対 LP でクロスオーバーと仕上げを行い、最適基底の双対から元の解を戻す。
fn solve_ipm_crossover_dualized(std: &StdForm) -> Option<SimplexResult> {
    let t0 = Instant::now();
    // 構造列の平均非零数の上限 (`ENOMOTO_T_XO_DUALIZE_MAX_COL_NNZ`、既定 100)。単体法の上限 45 は双対 LP の基底が密になって
    // 単体法が遅くなる分で決めたもの (ex10 は 65 で 151 → 222 秒)。内点法は Newton 系の次元が行数から構造列数に減る分が
    // 大きく (ex10: 拡大系 54 秒 → 双対 LP の 42 秒)、双対の押し出しも基底の小さい双対 LP のほうが速い。
    let d = super::dualize::build_with(std, tunable!("ENOMOTO_T_XO_DUALIZE_MAX_COL_NNZ", 100.0f64, f64))?;
    crate::phase_timing::mark("xo_dualized");
    if tunable!("ENOMOTO_T_XO_DUALIZE_BACK", 1u8, u8) != 0 {
        // 診断用 (`ENOMOTO_DEBUG_XO_POINT_LOAD=ファイル`): 前に書き出した元の問題の点を読み、内点法を飛ばす (同じ問題に限る)。
        if let Some((x, y)) = env_str!("ENOMOTO_DEBUG_XO_POINT_LOAD").and_then(|f| load_point(&f, std.n_total, std.n_rows)) {
            drop(d);
            // 内点法の時間は Megiddo 式の押し出しの締切に効くので、`ENOMOTO_DEBUG_XO_POINT_SECS` (既定 1e6 = 締切なし) で与える。
            let secs = env_str!("ENOMOTO_DEBUG_XO_POINT_SECS").and_then(|v| v.parse().ok()).unwrap_or(1e6);
            return solve_ipm_crossover_with(std, &XoOptions { given_point: Some((&x, &y, secs)), ..Default::default() });
        }
        let _ = solve_ipm_crossover_with(&d.dual, &XoOptions { ipm_point_only: true, ..Default::default() });
        let Some((xd, yd, secs)) = XO_IPM_POINT.with(|p| p.borrow_mut().take()) else {
            // 内点法が収束しなかった (または打ち切られた): 従来の経路も同じ内点法で諦めるので、ここで諦める。
            crate::phase_timing::mark("xo_dualized_failed");
            return None;
        };
        let (x, y) = d.primal_point(std, &xd, &yd);
        // 診断用 (`ENOMOTO_DEBUG_XO_POINT_SAVE=ファイル`): 元の問題の点を書き出す (クロスオーバーだけを繰り返し試すため)。
        if let Some(f) = env_str!("ENOMOTO_DEBUG_XO_POINT_SAVE") {
            let bytes: Vec<u8> = x.iter().chain(y.iter()).flat_map(|v| v.to_le_bytes()).collect();
            let _ = std::fs::write(f, bytes);
        }
        drop(d);
        crate::phase_timing::mark("xo_dualized_back");
        return solve_ipm_crossover_with(std, &XoOptions { given_point: Some((&x, &y, secs)), ..Default::default() });
    }
    super::slope_intercept_dual::request_duals(true);
    let res = solve_ipm_crossover_with(&d.dual, &XoOptions::default());
    let duals = super::slope_intercept_dual::take_duals();
    super::slope_intercept_dual::request_duals(false);
    let r = d.finish(std, res, duals.map(|(pi, _)| pi), t0);
    if r.is_none() {
        crate::phase_timing::mark("xo_dualized_failed");
    }
    r
}

/// 診断用: [`solve_ipm_crossover_dualized`] が書き出した点 (`x` が `n` 個、`y` が `m` 個の f64、リトルエンディアン) を読む。
fn load_point(f: &str, n: usize, m: usize) -> Option<(Vec<f64>, Vec<f64>)> {
    let bytes = std::fs::read(f).ok()?;
    if bytes.len() != 8 * (n + m) {
        return None;
    }
    let v: Vec<f64> = bytes.chunks_exact(8).map(|c| f64::from_le_bytes(c.try_into().unwrap())).collect();
    Some((v[..n].to_vec(), v[n..].to_vec()))
}

/// 頂点の非基底の側 (`-1`: 下限、`+1`: 上限、`0`: 基底・自由など) を、仕上げの単体法の開始状態に引き継ぐ希望として渡す
/// (`ENOMOTO_T_XO_CLEANUP_HINT`、既定 1)。基底から始める単体法は非基底列を被約費用の符号が好む側に置き直すので、双対退化した
/// 列 (被約費用がほぼ 0) を反対の境界へ飛ばし、主実行可能な頂点に主実行不能を大量に作ってから直していた。希望があると、ずれが
/// `ENOMOTO_T_WARM_NB_TOL` 以内の列は費用を少しずらして頂点の側に置く (分枝限定法の LP と同じ仕組み)。
/// `which` は 1 = 頂点の修復、2 = 仕上げ (`ENOMOTO_T_XO_CLEANUP_HINT` のビット)。
fn set_cleanup_hint(nb_status: &[Option<NbStatus>], which: u8) {
    // `which == 0` は設定によらず渡す ([`solve_ipm_crossover_with`] の試作 `ENOMOTO_XO_MIP_CLEANUP_HINT`)。
    if which != 0 && tunable!("ENOMOTO_T_XO_CLEANUP_HINT", 1u8, u8) & which == 0 {
        return;
    }
    let hint: Vec<i8> = nb_status
        .iter()
        .map(|st| match st {
            Some(NbStatus::Lower) => -1,
            Some(NbStatus::Upper) => 1,
            _ => 0,
        })
        .collect();
    super::slope_intercept_dual::set_warm_nb(Some(hint));
}

/// `ENOMOTO_XO_MIP_CLEANUP_HINT` (既定 1) を効かせる LP の大きさか (列 (スラックを含む) + 非零の数が
/// `ENOMOTO_T_XO_MIP_CLEANUP_HINT_MIN_SIZE` (既定 50000、0 で大きさによらず) 以上)。小さい LP (mc11: 約 1.1 万) では仕上げは
/// 向きがなくても数十ミリ秒で、向きを渡すと最適な頂点が変わるだけ (mc11 では根のカットの道が下界 11616 の遅い道に固まり、
/// 4 スレッド・60 秒で 3 回とも 40 秒以上か時間切れ。analysis/ipmx_harm_20261106.md)。効く例 (physiciansched6-2・chromaticindex512-7・
/// neos-933966 など) は 10 万以上
fn mip_cleanup_hint_size_ok(std: &StdForm) -> bool {
    let min = tunable!("ENOMOTO_T_XO_MIP_CLEANUP_HINT_MIN_SIZE", 50000.0, f64);
    let size = std.n_total + std.rows.nnz();
    let ok = (size as f64) >= min;
    if env_str!("ENOMOTO_DEBUG_CROSSOVER").is_some() || env_str!("ENOMOTO_DEBUG_RACE").is_some() {
        eprintln!("CROSSOVER ENOMOTO_XO_MIP_CLEANUP_HINT: size {size} (min {min}) -> {}", if ok { "hint" } else { "no hint" });
    }
    ok
}

/// 内点法 + クロスオーバー ([`XoOptions`] 付き)。
pub(super) fn solve_ipm_crossover_with(std: &StdForm, xo: &XoOptions) -> Option<SimplexResult> {
    let debug = env_str!("ENOMOTO_DEBUG_CROSSOVER").is_some();
    let t0 = Instant::now();
    let n = std.n_total;
    let m = std.n_rows;
    let mut st = Stats::default();

    // ---- 1. 内点法 (固定列 lb == ub を除いた問題) ----
    // 試作 `ENOMOTO_MIP_MEMGUARD_PRE` の `y` ([`crate::memguard::room_for`]): 縮めた問題を作る前。大きさは縮めた行列 (CSR: 非零ごとに番号 8 B・値 8 B、
    // 行の先頭 8 B) と列ごとの配列 6 本 (b・l・u・c・自由な列の番号と目的)
    if !crate::memguard::room_for("reduce_fixed", 16 * std.rows.nnz() as u64 + 8 * m as u64 + 48 * n as u64) {
        note_why("not enough memory for the interior-point method");
        return None;
    }
    let Reduced { free_cols, a: a_j, b: b_j, l: l_j, u: u_j } = reduce_fixed(std);
    let mut c_j: Vec<f64> = free_cols.iter().map(|&j| std.c[j]).collect();
    // 試験用 (`ENOMOTO_T_IPM_COST_PERTURB=δ`、0 でしない): 内点法だけを費用を微小にずらした問題で解く (双対退化を崩して
    // 主の最適解を 1 つの頂点にし、内点法の終点を頂点に近づける)。クロスオーバー (検出・押し出し・頂点の判定・仕上げ) は
    // 元の費用のまま。ずらし幅は `δ (|c_j| + ‖c‖∞) (0.5 + 0.5 r_j)` で、向きは下限だけの列は +、上限だけの列は −
    // (後退方向に沿って目的が下がらない向き)、箱型は乱数、自由列はずらさない。
    let cost_perturb = if xo.given_point.is_none() { tunable!("ENOMOTO_T_IPM_COST_PERTURB", 0.0f64, f64) } else { 0.0 };
    if cost_perturb > 0.0 {
        let cmax = c_j.iter().fold(0.0f64, |a, v| a.max(v.abs()));
        let cref = if cmax > 0.0 { cmax } else { 1.0 };
        for (k, &j) in free_cols.iter().enumerate() {
            let (l, u) = (std.lb[j], std.ub[j]);
            let r = rnd(j, 0x5eed);
            let sign = match (l.is_finite(), u.is_finite()) {
                (true, false) => 1.0,
                (false, true) => -1.0,
                (true, true) => if rnd(j, 0x51de) < 0.5 { -1.0 } else { 1.0 },
                (false, false) => 0.0,
            };
            c_j[k] += sign * cost_perturb * (c_j[k].abs() + cref) * (0.5 + 0.5 * r);
        }
    }
    let max_iters = tunable!("ENOMOTO_T_IPM_MAX_ITERS", 200usize, usize);
    // 試験用 (`ENOMOTO_T_XO_PDLP`): 先に PDLP で近似解を求め、
    //   1: 内点法の近接中心にする、2: 近接中心と初期点にする、3: 内点法を飛ばしてそのままクロスオーバーに渡す。
    let pdlp_mode = tunable!("ENOMOTO_T_XO_PDLP", 0u8, u8);
    // 試験用 (`ENOMOTO_T_XO_PDLP_GATE=R`、0 で振り分けない。課題 PDLG): 内点法の数値分解の演算量の見積もりが R × nnz(A) 未満なら
    // PDLP を使わない (PDLP 500 反復の手間は行列とベクトルの積およそ 1000 回で、分解が軽い小さな問題では内点法そのものと同じくらい
    // かかる)。見積もりのために作った KKT 系は内点法がそのまま使う。
    let pdlp_gate = tunable!("ENOMOTO_T_XO_PDLP_GATE", 0.0f64, f64);
    // 試験用 (`ENOMOTO_T_XO_PDLP_MIN_NNZ=k`、0 で使わない): 内点法に渡す行列の非零の数が k 未満なら PDLP を使わない (問題の大きさの下限)。
    let pdlp_min_nnz = tunable!("ENOMOTO_T_XO_PDLP_MIN_NNZ", 0usize, usize);
    let pdlp_mode = if pdlp_mode != 0 && pdlp_min_nnz > 0 && a_j.compute_nnz() < pdlp_min_nnz { 0 } else { pdlp_mode };
    let pdlp_mode = if pdlp_mode != 0 && pdlp_gate > 0.0 && xo.given_point.is_none() {
        let fl = crate::interior_point::boxed::prebuild_kkt_flops(&a_j).unwrap_or(0.0);
        let on = fl >= pdlp_gate * a_j.compute_nnz() as f64;
        crate::phase_timing::record("xo_pdlp_gate_ratio", fl / (a_j.compute_nnz().max(1) as f64));
        if debug {
            eprintln!("CROSSOVER pdlp gate: flops {fl:.2e} / nnz(A) {} = {:.1} -> {}", a_j.compute_nnz(), fl / (a_j.compute_nnz().max(1) as f64), if on { "PDLP" } else { "skip" });
        }
        if on { pdlp_mode } else { 0 }
    } else {
        pdlp_mode
    };
    // 同時実行の二段解法が共有する下界 (元の問題の単位) を、固定列の分を引いて内点法の問題の単位にする
    // (`ENOMOTO_T_XO_BOUND_GAP`、既定 1e-6 は第 11 回の比較で決めた。0 で使わない)。
    // 費用をずらしたとき (`ENOMOTO_T_IPM_COST_PERTURB`) は元の費用の下界と比べられないので使わない。
    let bound_gap = if cost_perturb > 0.0 { 0.0 } else { tunable!("ENOMOTO_T_XO_BOUND_GAP", 1e-6f64, f64) };
    // `ENOMOTO_XO_NO_BOUND_STOP_ZERO_COST` (既定 1、2026-11-22 から。`=0` で以前の形。analysis/rootlp_ipm_fail_20261105.md・analysis/shelved_20261122): 費用がすべて 0 の問題では
    // 共有の下界で内点法を止めない。目的値と下界がどちらも 0 で差が常に 0 になり、主残差が許容の 1e4 倍以内に入った途端に止まる
    // (cryptanalysiskb128n5obj16 の根の LP: 4 反復目、主残差が許容の 728 倍で止まり、頂点の主実行不能 16,419、仕上げ 9 万反復超)。
    let bound_gap = if bound_gap > 0.0 && env_def!("ENOMOTO_XO_NO_BOUND_STOP_ZERO_COST", "1").is_some() && c_j.iter().all(|&v| v == 0.0) { 0.0 } else { bound_gap };
    let shared = crate::cancel::bound().filter(|sb| bound_gap > 0.0 && sb.n_total == std.n_total && sb.n_rows == std.n_rows);
    let fixed_obj: f64 = (0..std.n_total).filter(|&j| !(std.lb[j] < std.ub[j])).map(|j| std.c[j] * std.lb[j]).sum();
    let lb_fn = move || shared.as_ref().map_or(f64::NEG_INFINITY, |sb| sb.get() - fixed_obj);
    // 試験用 (`ENOMOTO_T_XO_IPM_PC`): 内点法の前に行・列をそろえる ([`ipm_prescaled`] の `mode`、0 でしない)。
    // 試験用 (`ENOMOTO_T_XO_IPM_PC_MIN_NNZ`): 内点法に渡す行列の非零の数がこれ未満ならそろえない (小さな問題では
    // 反復が増える・手間が目立つ: degen3・greenbea・ken-13。第 49 回)。
    let pc_min_nnz = tunable!("ENOMOTO_T_XO_IPM_PC_MIN_NNZ", 0usize, usize);
    // 双対化した問題 (`ipm_point_only`) は `ENOMOTO_T_XO_DUALIZE_IPM_PC` (既定 3: 幾何平均の後に平衡化) でそろえる。双対 LP の
    // 行列は単体法向けに主の問題で最大値をそろえた行列の転置で、費用は元の右辺 (尺度をそろえていない) なので、そろえないと
    // Mehrotra 型の初期点 (全成分を同じ量だけ持ち上げる) が解から遠く、内点法が境界の近くを這う (physiciansched3-3:
    // 96 → 56 反復、IPX は同じ双対 LP で 70 反復)。
    let pc_setting = if xo.ipm_point_only { tunable!("ENOMOTO_T_XO_DUALIZE_IPM_PC", 3u8, u8) } else { tunable!("ENOMOTO_T_XO_IPM_PC", 0u8, u8) };
    let ipm_pc_requested = pc_setting != 0;
    let ipm_pc = if a_j.compute_nnz() >= pc_min_nnz { pc_setting } else { 0 };
    let pc = (ipm_pc != 0 && xo.given_point.is_none()).then(|| ipm_prescaled(&a_j, &b_j, &c_j, &l_j, &u_j, ipm_pc));
    crate::memguard::trace("crossover: reduced problem built, IPM start");
    // 試作 `ENOMOTO_MIP_MEMGUARD_PRE` の `y`: 内点法 (boxed の solve_box_lp_scaled) に入る前。大きさは転置した行列 (非零ごとに 16 B、列の先頭 8 B) と、
    // 内点法が作る長さ 行 + 列 の f64 の配列 37 本 (solve_box_lp_scaled の中で作る配列の数)
    if !crate::memguard::room_for("IPM", 16 * a_j.compute_nnz() as u64 + 8 * a_j.ncols() as u64 + 37 * 8 * (a_j.nrows() + a_j.ncols()) as u64) {
        note_why("not enough memory for the interior-point method");
        return None;
    }
    crate::phase_timing::mark("xo_ipm_start");
    let _ = (crate::interior_point::kkt::take_too_large(), crate::interior_point::kkt::take_no_room());
    // 下のやり直し (`ENOMOTO_XO_IPM_RETRY_PC`) をするか
    let retry_pc = if xo.given_point.is_none() && pc.is_none() && pdlp_mode == 0 && cost_perturb == 0.0 { tunable!("ENOMOTO_XO_IPM_RETRY_PC", 3u8, u8) } else { 0 };
    // 試作 `ENOMOTO_T_XO_IPM_RETRY_UNCONV=1` (既定 0、analysis/rootlp5_20261229 の 4・5 節): やり直しを「受理できないとき」でなく「収束しなかったとき」に
    // 走らせる。停滞は [`WarmStart::stale_stop`] で見つけ、受理できる点があれば、やり直しが収束したときだけ置き換える
    let retry_unconv = retry_pc != 0 && tunable!("ENOMOTO_T_XO_IPM_RETRY_UNCONV", 0u8, u8) != 0;
    // 試作 `ENOMOTO_IPM_PROGRESS` (既定オフ、analysis/lpcap_20270102): 反復の上限の代わりに進みで止め ([`WarmStart::progress_stop`])、止まったら
    // 行・列をそろえ、初期点も IPX の作り方に替えてやり直す。やり直しも同じ規則で止まる
    let progress = retry_pc != 0 && env_def!("ENOMOTO_IPM_PROGRESS", "0").is_some_and(|v| v == "1");
    let max_iters = if progress && env_str!("ENOMOTO_T_IPM_MAX_ITERS").is_none() { usize::MAX } else { max_iters };
    // 試作 `ENOMOTO_IPM_INIT_PICK` (既定オフ、同じ README): 初期点を IPX の作り方に替えるなら、行・列もそろえてから始める
    let pick = retry_pc != 0 && env_def!("ENOMOTO_IPM_INIT_PICK", "0").is_some_and(|v| v == "1");
    let _ = (crate::interior_point::boxed::take_no_progress(), crate::interior_point::boxed::take_rescale());
    let mut ipm = if let Some((gx, gy, _)) = xo.given_point {
        BoxIpmResult {
            status: Status::Optimal,
            x: free_cols.iter().map(|&j| gx[j]).collect(),
            y: gy.to_vec(),
            rc: Vec::new(),
            iters: 0,
            rel_res: (0.0, 0.0, 0.0),
        }
    } else if pdlp_mode == 0 && pc.is_some() {
        // 試験用 (`ENOMOTO_T_XO_IPM_PC`): 行・列をそろえた問題を内点法で解き、元の単位に戻す。
        let (a_s, b_s, c_s, l_s, u_s, dr, dc) = pc.as_ref().unwrap();
        let yc: Option<Vec<f64>> = xo.dual_center.map(|y| y.iter().zip(dr).map(|(v, d)| v / d).collect());
        let warm = WarmStart {
            y: yc.as_deref(),
            dual_feasible_known: xo.dual_feasible_known,
            lower_bound: if bound_gap > 0.0 { Some(&lb_fn) } else { None },
            bound_gap,
            bound_pres: tunable!("ENOMOTO_T_XO_BOUND_PRES", prm::IPM_ACCEPT_REL, f64),
            ..Default::default()
        };
        let mut r = solve_box_lp_warm(a_s, b_s, c_s, l_s, u_s, max_iters, Some(&warm));
        for (v, d) in r.x.iter_mut().zip(dc) {
            *v *= d;
        }
        for (v, d) in r.y.iter_mut().zip(dr) {
            *v *= d;
        }
        for (v, d) in r.rc.iter_mut().zip(dc) {
            *v /= d;
        }
        r
    } else if pdlp_mode == 0 {
        if xo.dual_center.is_some() || xo.dual_feasible_known || bound_gap > 0.0 || retry_unconv || progress || pick {
            let warm = WarmStart {
                y: xo.dual_center,
                dual_feasible_known: xo.dual_feasible_known,
                lower_bound: if bound_gap > 0.0 { Some(&lb_fn) } else { None },
                bound_gap,
                bound_pres: tunable!("ENOMOTO_T_XO_BOUND_PRES", prm::IPM_ACCEPT_REL, f64),
                stale_stop: retry_unconv.then(|| (prm::IPM_ACCEPT_REL, tunable!("ENOMOTO_T_XO_ACCEPT_GAP_REL", prm::IPM_ACCEPT_GAP_REL, f64))),
                progress_stop: progress,
                may_rescale: pick,
                ..Default::default()
            };
            solve_box_lp_warm(&a_j, &b_j, &c_j, &l_j, &u_j, max_iters, Some(&warm))
        } else {
            solve_box_lp(&a_j, &b_j, &c_j, &l_j, &u_j, max_iters)
        }
    } else {
        let opts = PdlpOptions {
            eps: tunable!("ENOMOTO_T_PDLP_EPS", if pdlp_mode == 3 { 1e-8 } else { 1e-4 }, f64),
            max_iters: tunable!("ENOMOTO_T_PDLP_MAX_ITERS", if pdlp_mode == 3 { 1_000_000 } else { 20_000 }, usize),
            time_limit: tunable!("ENOMOTO_T_PDLP_TIME", 1e9, f64),
            max_restarts: usize::MAX,
        };
        let pd = solve_pdlp(&a_j, &b_j, &c_j, &l_j, &u_j, &opts);
        crate::phase_timing::mark("pdlp_end");
        crate::phase_timing::record("xo_pdlp_iters", pd.iters as f64);
        crate::phase_timing::record("xo_pdlp_rel", pd.rel.0.max(pd.rel.1).max(pd.rel.2));
        if debug {
            eprintln!("CROSSOVER pdlp status={:?} iters={} rel={:?} t={:.3}s", pd.status, pd.iters, pd.rel, t0.elapsed().as_secs_f64());
        }
        if pdlp_mode == 3 {
            // PDLP の解をそのまま使う (収束しなければ呼び出し側で解き直す)。
            let mut aty = vec![0.0; free_cols.len()];
            crate::sparse::csr_mat_t_vec_into(&a_j, &pd.y, &mut aty);
            let rc: Vec<f64> = (0..free_cols.len()).map(|k| c_j[k] - aty[k]).collect();
            BoxIpmResult {
                status: if pd.status == Status::Optimal { Status::Optimal } else { Status::NotSolved },
                x: pd.x,
                y: pd.y,
                rc,
                iters: 0,
                rel_res: if pd.status == Status::Optimal { (0.0, 0.0, 0.0) } else { (f64::INFINITY, 0.0, 0.0) },
            }
        } else {
            let warm = WarmStart {
                x: Some(&pd.x),
                y: Some(xo.dual_center.unwrap_or(&pd.y)),
                point: pdlp_mode == 2,
                theta: tunable!("ENOMOTO_T_PDLP_WARM_THETA", 1e-2, f64),
                reg0: env_str!("ENOMOTO_T_PDLP_WARM_REG0").and_then(|v| v.parse().ok()),
                dual_feasible_known: xo.dual_feasible_known,
                // 同時実行の二段解法が共有する下界での打ち切りは PDLP を使わない経路と同じ (課題 PDLG で足した)。
                lower_bound: if bound_gap > 0.0 { Some(&lb_fn) } else { None },
                bound_gap,
                bound_pres: tunable!("ENOMOTO_T_XO_BOUND_PRES", prm::IPM_ACCEPT_REL, f64),
                ..Default::default()
            };
            solve_box_lp_warm(&a_j, &b_j, &c_j, &l_j, &u_j, max_iters, Some(&warm))
        }
    };
    // `ENOMOTO_XO_IPM_RETRY_PC=k` (既定 3、2026-11-22 から。`=0` でしない。analysis/rootlp_ipm_fail_20261105.md・analysis/shelved_20261122): そろえずに解いた内点法が受理できる点に
    // 達しなければ、行・列をそろえた問題 ([`ipm_prescaled`] の `mode` = k) で一度だけ解き直す。mas74 (MIP の根の LP) は上限 6.4e6 の
    // 列があり、そろえない内点法は相補性 1e-60 でもギャップ 0.25 のまま 172 反復で破綻したが、k = 2・3 なら数ミリ秒で収束した。
    let rescale = crate::interior_point::boxed::take_rescale();
    if !rescale {
        crate::interior_point::boxed::clear_prebuilt_kkt();
    }
    // メモリが尽きる前に止めたときも、やり直せば同じことになる
    let too_large = (crate::interior_point::kkt::take_too_large() && ipm.status == Status::NotSolved && ipm.iters == 0) || crate::interior_point::kkt::take_no_room();
    let stuck = crate::interior_point::boxed::take_no_progress();
    if retry_pc != 0 && !crate::cancel::is_cancelled() && !(xo.dual_feasible_known && ipm.status == Status::Infeasible) {
        let acc_gap = tunable!("ENOMOTO_T_XO_ACCEPT_GAP_REL", prm::IPM_ACCEPT_GAP_REL, f64);
        let ok = ipm.rel_res.0.max(ipm.rel_res.1) <= prm::IPM_ACCEPT_REL && ipm.rel_res.2 <= acc_gap;
        // `ENOMOTO_XO_IPM_RETRY_SAMEPAT=1` で前の形 (既定は切、analysis/rootheavy_20261228): 因子の大きさの上限で作れなかったなら、縮尺を変えても
        // パターンは同じで必ず同じ所で落ちるので、やり直さない (ns1644855 の根の LP で 11.6 秒)
        let same = too_large && env_str!("ENOMOTO_XO_IPM_RETRY_SAMEPAT").is_none_or(|v| v == "0");
        if same && debug {
            eprintln!("CROSSOVER ipm: KKT factor too large; not retrying with prescaling mode {retry_pc} (same pattern)");
        }
        if ipm.status != Status::Optimal && (retry_unconv || stuck || !(ipm.status == Status::NotSolved && ok)) && !same {
            if debug {
                eprintln!("CROSSOVER ipm status={:?} iters={} rel_res={:?}; retrying with prescaling mode {retry_pc}", ipm.status, ipm.iters, ipm.rel_res);
            }
            crate::phase_timing::mark(if rescale { "xo_ipm_rescale" } else { "xo_ipm_retry_pc" });
            let (a_s, b_s, c_s, l_s, u_s, dr, dc) = ipm_prescaled(&a_j, &b_j, &c_j, &l_j, &u_j, retry_pc);
            if rescale {
                crate::interior_point::boxed::rescale_prebuilt_kkt(&a_s, &dr, &dc);
            }
            let yc: Option<Vec<f64>> = xo.dual_center.map(|y| y.iter().zip(&dr).map(|(v, d)| v / d).collect());
            let warm = WarmStart {
                y: yc.as_deref(),
                dual_feasible_known: xo.dual_feasible_known,
                lower_bound: if bound_gap > 0.0 { Some(&lb_fn) } else { None },
                bound_gap,
                bound_pres: tunable!("ENOMOTO_T_XO_BOUND_PRES", prm::IPM_ACCEPT_REL, f64),
                progress_stop: progress,
                init_ipx: progress || rescale,
                ..Default::default()
            };
            let mut r = solve_box_lp_warm(&a_s, &b_s, &c_s, &l_s, &u_s, max_iters, Some(&warm));
            for (v, d) in r.x.iter_mut().zip(&dc) {
                *v *= d;
            }
            for (v, d) in r.y.iter_mut().zip(&dr) {
                *v *= d;
            }
            for (v, d) in r.rc.iter_mut().zip(&dc) {
                *v /= d;
            }
            r.iters += ipm.iters;
            if r.status != Status::Optimal && ipm.status == Status::NotSolved && ok {
                if debug {
                    eprintln!("CROSSOVER ipm retry status={:?} iters={} rel_res={:?}; keeping the first point", r.status, r.iters, r.rel_res);
                }
                ipm.iters = r.iters;
            } else {
                ipm = r;
            }
        }
    }
    // 取り消しでやり直しに入らなかったときも、残した系を持ち続けない
    crate::interior_point::boxed::clear_prebuilt_kkt();
    // 試験用 (`ENOMOTO_T_XO_IPM_RETRY_PDLP=k`、0 でしない。課題 PDLG): 内点法が受理できる点に達しなければ、PDLP を k 反復 (許容 1e-4)
    // 回してその解を近接中心と初期点にし、正則化の初期値 `ENOMOTO_T_XO_IPM_RETRY_PDLP_REG0` (既定 1e-8) で一度だけ解き直す
    // (二段解法への差し戻しの代わり。PDLP の解から始めると正則化の初期値 1e-4 の近接項が内点法を PDLP の点へ引き戻して進まず、
    // 1e-8 から始めると pilot.we は差し戻しなしで 47 反復で収束した)。
    let retry_pdlp = if xo.given_point.is_none() && pdlp_mode == 0 && cost_perturb == 0.0 { tunable!("ENOMOTO_T_XO_IPM_RETRY_PDLP", 0usize, usize) } else { 0 };
    if retry_pdlp > 0 && !crate::cancel::is_cancelled() && !(xo.dual_feasible_known && ipm.status == Status::Infeasible) {
        let acc_gap = tunable!("ENOMOTO_T_XO_ACCEPT_GAP_REL", prm::IPM_ACCEPT_GAP_REL, f64);
        let ok = ipm.rel_res.0.max(ipm.rel_res.1) <= prm::IPM_ACCEPT_REL && ipm.rel_res.2 <= acc_gap;
        // `ENOMOTO_T_XO_IPM_RETRY_PDLP_ANY=1`: 残差で受理できる未収束の点でも解き直す (pilot.we は受理された未収束の点からの頂点が
        // 主実行不能 371 本でクロスオーバーを諦め、二段解法へ戻っていた)。
        let any = tunable!("ENOMOTO_T_XO_IPM_RETRY_PDLP_ANY", 0u8, u8) != 0;
        if ipm.status != Status::Optimal && (any || !(ipm.status == Status::NotSolved && ok)) {
            if debug {
                eprintln!("CROSSOVER ipm status={:?} iters={} rel_res={:?}; retrying from a PDLP point ({retry_pdlp} iterations)", ipm.status, ipm.iters, ipm.rel_res);
            }
            crate::phase_timing::mark("xo_ipm_retry_pdlp");
            let opts = PdlpOptions { eps: 1e-4, max_iters: retry_pdlp, time_limit: 1e9, max_restarts: usize::MAX };
            let pd = solve_pdlp(&a_j, &b_j, &c_j, &l_j, &u_j, &opts);
            let warm = WarmStart {
                x: Some(&pd.x),
                y: Some(xo.dual_center.unwrap_or(&pd.y)),
                point: true,
                theta: tunable!("ENOMOTO_T_PDLP_WARM_THETA", 1e-2, f64),
                reg0: Some(tunable!("ENOMOTO_T_XO_IPM_RETRY_PDLP_REG0", 1e-8f64, f64)),
                dual_feasible_known: xo.dual_feasible_known,
                lower_bound: if bound_gap > 0.0 { Some(&lb_fn) } else { None },
                bound_gap,
                bound_pres: tunable!("ENOMOTO_T_XO_BOUND_PRES", prm::IPM_ACCEPT_REL, f64),
                ..Default::default()
            };
            let mut r = solve_box_lp_warm(&a_j, &b_j, &c_j, &l_j, &u_j, max_iters, Some(&warm));
            r.iters += ipm.iters;
            ipm = r;
        }
    }
    st.ipm_iters = ipm.iters;
    crate::phase_timing::record("xo_ipm_iters", ipm.iters as f64);
    if crate::cancel::is_cancelled() {
        return None;
    }
    // 試作 `ENOMOTO_MIP_MEMGUARD_PRE` の `b`・`x` ([`crate::memguard::room_for_lp`]): 根の LP の同時実行の内点法側では、クロスオーバーの前に
    // 今の使用量と LP の写し 1 つ分を上限と比べ、越えるならやめる (二段解法だけで続く)
    crate::memguard::trace("IPM end, crossover start");
    if !crate::memguard::room_for_lp(std.n_rows, std.n_total, std.rows.nnz()) {
        note_why("not enough memory for the crossover");
        return None;
    }
    crate::phase_timing::mark("ipm_end");
    if xo.given_point.is_none() {
        XO_IPM_END.with(|t| t.set(Some(Instant::now())));
        crate::ticks::debug_line("ipm_end");
        xo_stamp(0);
    }
    let ipm_secs = xo.given_point.map_or(t0.elapsed().as_secs_f64(), |g| g.2);
    if debug {
        eprintln!("CROSSOVER ipm status={:?} iters={} rel_res={:?} t={:.3}s", ipm.status, ipm.iters, ipm.rel_res, t0.elapsed().as_secs_f64());
    }
    // 収束しなかった場合も、最良の反復点が相対残差 `IPM_ACCEPT_REL` (各許容値の倍率) 以内なら
    // クロスオーバーに進む (最終段の単体法が残りの誤差を直す)。それ以外は呼び出し側で解き直す。
    // 双対実行可能と分かっていれば、内点法の実行不能の結論 (双対の発散と Farkas の証明) をそのまま採る。
    if xo.dual_feasible_known && ipm.status == Status::Infeasible {
        return Some(SimplexResult { status: Status::Infeasible, x: None });
    }
    // ギャップだけは別の (緩い) 倍率 `IPM_ACCEPT_GAP_REL` で受理する (`ENOMOTO_T_XO_ACCEPT_GAP_REL`)。
    let accept_gap = tunable!("ENOMOTO_T_XO_ACCEPT_GAP_REL", prm::IPM_ACCEPT_GAP_REL, f64);
    let accepted = ipm.rel_res.0.max(ipm.rel_res.1) <= prm::IPM_ACCEPT_REL && ipm.rel_res.2 <= accept_gap;
    if ipm.status != Status::Optimal && !(matches!(ipm.status, Status::NotSolved) && accepted) {
        note_why(match ipm.status {
            Status::NotSolved if too_large => "the factor of the interior-point method is too large",
            Status::NotSolved => "the interior-point method did not converge",
            _ => "the interior-point method suggests that the problem is infeasible or unbounded",
        });
        return None;
    }
    // 内点法が収束せず (残差で受理して) 進めているか (押し出しの後の頂点の判定で使う)。
    let ipm_unconverged = ipm.status != Status::Optimal;
    // 非基底の検出の比 γ を、PDLP の 1 歩の主の歩幅
    // `τ_j = (η/ω) dc_j²` (元の変数の単位) にする。検出規則 `x_j - l_j <= γ s_j` は、PDHG の 1 歩
    // `x⁺ = proj(x - τ s)` で境界に張り付く列と一致する。
    //   1: PDLP の前処理 (Ruiz + Pock–Chambolle) と初期の η, ω、
    //   2: PDLP を 0 から最初の再始動まで回した η, ω、
    //   3 (第 16・17 回〜第 47 回の既定): 1 の歩幅で内点法の点から PDHG を文字どおり 1 歩進め (x⁺, y⁺)、その点で検出する、
    //   4: 2 の歩幅で 3 と同じく 1 歩進める、
    //   5: 3 と同じだが、境界に切られなかった列は内点法の値のまま (x⁺ は張り付けだけ。歩幅 τ が大きいと
    //      基底の列が `τ s_j` だけ動いて `A x = b` が崩れる: pilot.ja)。
    //   0 (既定、第 48 回の比較。内点法の高精度化で終点が正確になり、尺度の補正が要らなくなった): 参照実装と同じ γ = 1
    //      (`ENOMOTO_T_XO_GAMMA_PDHG` で選ぶ)。
    // `ENOMOTO_T_XO_GAMMA_MULT` は γ に掛ける倍率。
    let gamma_mode = tunable!("ENOMOTO_T_XO_GAMMA_PDHG", 0u8, u8);
    // 6 (そろえた空間で γ = 1) は内点法の前にそろえなかった問題 (`ENOMOTO_T_XO_IPM_PC_MIN_NNZ` 未満) では元の単位の γ = 1。
    let gamma_mode = if gamma_mode == 6 && pc.is_none() && ipm_pc_requested { 0 } else { gamma_mode };
    let gamma_mult = tunable!("ENOMOTO_T_XO_GAMMA_MULT", 1.0f64, f64);
    let mut gamma = vec![prm::GAMMA * gamma_mult; n];
    let mut pdhg_sigma: Option<Vec<f64>> = None;
    if gamma_mode == 6 {
        // 試験用: Pock–Chambolle でそろえた空間 (内点法の内部の `x' = x/β`、`s' = s/γ` も含む) で γ = 1 にする:
        // `γ_j = dc_j² β / γ_c` (β = max(1, ‖b'‖∞)、γ_c = ‖c'‖∞)。
        let owned;
        let (_, b_s, c_s, _, _, _, dc) = match &pc {
            Some(p) => p,
            None => {
                owned = ipm_prescaled(&a_j, &b_j, &c_j, &l_j, &u_j, 1);
                &owned
            }
        };
        let beta = b_s.iter().fold(1.0f64, |m, v| m.max(v.abs()));
        let cmax = c_s.iter().fold(0.0f64, |m, v| m.max(v.abs()));
        let ratio = beta / if cmax > 0.0 { cmax } else { 1.0 };
        for (k, &j) in free_cols.iter().enumerate() {
            gamma[j] = dc[k] * dc[k] * ratio * gamma_mult;
        }
        if debug {
            eprintln!("CROSSOVER gamma mode=6 beta/gamma={ratio:.3e}");
        }
    } else if gamma_mode != 0 {
        let opts = PdlpOptions {
            eps: 0.0,
            max_iters: if gamma_mode == 2 || gamma_mode == 4 { 100_000 } else { 0 },
            time_limit: 1e9,
            max_restarts: 1,
        };
        // 0 反復なら PDLP を呼ばず、歩幅と縮尺だけ求める (転置や反復用の配列を作らない)。
        let pd = if opts.max_iters == 0 {
            let (eta, w, dr, dc) = crate::interior_point::pdlp::initial_step_params(&a_j, &b_j, &c_j);
            PdlpResult { status: Status::NotSolved, x: Vec::new(), y: Vec::new(), iters: 0, rel: (0.0, 0.0, 0.0), eta, w, dc, dr }
        } else {
            solve_pdlp(&a_j, &b_j, &c_j, &l_j, &u_j, &opts)
        };
        let tau = pd.eta / pd.w;
        // 試験用 (`ENOMOTO_T_XO_GAMMA_CAP`): 列ごとの歩幅 τ_j の上限 (大きすぎる τ_j は境界から離れた基底変数まで
        // 非基底にする: 80bau3b・pilot.ja。第 26 回)。
        let cap = tunable!("ENOMOTO_T_XO_GAMMA_CAP", f64::INFINITY, f64);
        for (k, &j) in free_cols.iter().enumerate() {
            gamma[j] = (tau * pd.dc[k] * pd.dc[k]).min(cap) * gamma_mult;
        }
        if gamma_mode >= 3 {
            pdhg_sigma = Some(pd.dr.iter().map(|d| pd.eta * pd.w * d * d).collect());
        }
        let mut d2: Vec<f64> = pd.dc.iter().map(|d| d * d).collect();
        d2.sort_by(|a, b| a.total_cmp(b));
        crate::phase_timing::record("xo_gamma_tau", tau);
        crate::phase_timing::record("xo_gamma_eta", pd.eta);
        crate::phase_timing::record("xo_gamma_w", pd.w);
        crate::phase_timing::record("xo_gamma_pdlp_iters", pd.iters as f64);
        if !d2.is_empty() {
            crate::phase_timing::record("xo_gamma_dc2_min", d2[0]);
            crate::phase_timing::record("xo_gamma_dc2_med", d2[d2.len() / 2]);
            crate::phase_timing::record("xo_gamma_dc2_max", d2[d2.len() - 1]);
        }
        if debug {
            eprintln!(
                "CROSSOVER gamma mode={gamma_mode} eta={:.3e} w={:.3e} tau={tau:.3e} dc2=[{:.2e}, {:.2e}, {:.2e}] pdlp_iters={}",
                pd.eta,
                pd.w,
                d2.first().copied().unwrap_or(0.0),
                d2.get(d2.len() / 2).copied().unwrap_or(0.0),
                d2.last().copied().unwrap_or(0.0),
                pd.iters
            );
        }
    }
    // 計測用 (`ENOMOTO_T_XO_DETECT_EVAL=1`): 検出の方式 (γ = 1、γ = τ_j、PDHG の 1 歩 + γ = τ_j) ごとに、同じ内点法の
    // 点での分類を作っておき、仕上げの後の最適基底と突き合わせる ([`record_detect_eval`])。
    let detect_eval = tunable!("ENOMOTO_T_XO_DETECT_EVAL", 0u8, u8) != 0;
    let mut eval_cls: Vec<Vec<i8>> = Vec::new();
    if detect_eval {
        let pd = solve_pdlp(&a_j, &b_j, &c_j, &l_j, &u_j, &PdlpOptions { eps: 0.0, max_iters: 0, time_limit: 1e9, max_restarts: 1 });
        let mut tau = vec![1.0; n];
        for (k, &j) in free_cols.iter().enumerate() {
            tau[j] = pd.eta / pd.w * pd.dc[k] * pd.dc[k];
        }
        let sig: Vec<f64> = pd.dr.iter().map(|d| pd.eta * pd.w * d * d).collect();
        let mut x0 = std.lb.clone();
        for (k, &j) in free_cols.iter().enumerate() {
            x0[j] = ipm.x[k].clamp(std.lb[j], std.ub[j]);
        }
        let s_of = |y: &[f64]| -> Vec<f64> {
            let mut aty = vec![0.0; n];
            at_y(std, y, &mut aty);
            (0..n).map(|j| std.c[j] - aty[j]).collect()
        };
        let s0 = s_of(&ipm.y);
        let classify = |x: &[f64], s: &[f64], g: &dyn Fn(usize) -> f64| -> Vec<i8> {
            (0..n)
                .map(|j| {
                    let (l, u) = (std.lb[j], std.ub[j]);
                    let at_l = l.is_finite() && x[j] - l <= (g(j) * s[j]).max(prm::TOL_BOUND);
                    let at_u = u.is_finite() && u - x[j] <= (-g(j) * s[j]).max(prm::TOL_BOUND);
                    match (at_l, at_u) {
                        (true, true) => if x[j] - l <= u - x[j] { -1 } else { 1 },
                        (true, false) => -1,
                        (false, true) => 1,
                        _ => 0,
                    }
                })
                .collect()
        };
        eval_cls.push(classify(&x0, &s0, &|_| 1.0));
        eval_cls.push(classify(&x0, &s0, &|j| tau[j]));
        let mut xp = x0.clone();
        for j in 0..n {
            if std.lb[j] < std.ub[j] {
                xp[j] = (x0[j] - tau[j] * s0[j]).clamp(std.lb[j], std.ub[j]);
            }
        }
        let mut r = std.b.clone();
        for j in 0..n {
            let e = 2.0 * xp[j] - x0[j];
            if e != 0.0 {
                for &(i, a) in col(std, j) {
                    r[i] -= a * e;
                }
            }
        }
        let yp: Vec<f64> = (0..m).map(|i| ipm.y[i] + sig[i] * r[i]).collect();
        eval_cls.push(classify(&xp, &s_of(&yp), &|j| tau[j]));
    }
    drop(a_j);
    let mut x = std.lb.clone(); // 固定列は lb
    for (k, &j) in free_cols.iter().enumerate() {
        x[j] = ipm.x[k].clamp(std.lb[j], std.ub[j]);
    }
    if debug {
        // 丸める前の内点法の点の残差と、上下限の違反 (丸めで増えた残差の目安)。
        let mut xr = std.lb.clone();
        let mut bviol = 0.0f64;
        for (k, &j) in free_cols.iter().enumerate() {
            xr[j] = ipm.x[k];
            bviol = bviol.max((std.lb[j] - ipm.x[k]).max(ipm.x[k] - std.ub[j]));
        }
        let bmax = std.b.iter().fold(0.0f64, |m, v| m.max(v.abs()));
        eprintln!(
            "CROSSOVER resid after ipm={:.3e} (before clamping {:.3e}, max bound violation {bviol:.3e}, |b|max={bmax:.3e})",
            primal_resid(std, &x),
            primal_resid(std, &xr)
        );
    }
    // 頂点の採用判定の射影 (`ENOMOTO_T_XO_ACCEPT_PROJ`) で最適分割を推定するのに使う内点法の主の点 (押し出しの前)。
    let x_ipm_saved = (tunable!("ENOMOTO_T_XO_ACCEPT_PROJ", 0u8, u8) != 0).then(|| x.clone());
    let mut y = ipm.y;
    if xo.given_point.is_none() && !xo.ipm_point_only && y.len() == std.n_rows {
        XO_STAMP.with(|s| {
            if let Some(s) = s.borrow().as_ref() {
                if let Ok(mut a) = s.lock() {
                    a.y_ipm = Some(y.clone());
                }
            }
        });
    }
    // 診断用 (`ENOMOTO_DEBUG_XO_POINT_SAVE=ファイル`): 双対化しない問題の内点法の点を書き出す (`ENOMOTO_DEBUG_XO_POINT_LOAD` で読む)。
    if xo.given_point.is_none() && !xo.ipm_point_only {
        if let Some(f) = env_str!("ENOMOTO_DEBUG_XO_POINT_SAVE") {
            let bytes: Vec<u8> = x.iter().chain(y.iter()).flat_map(|v| v.to_le_bytes()).collect();
            let _ = std::fs::write(f, bytes);
        }
    }
    if xo.ipm_point_only {
        XO_IPM_POINT.with(|p| *p.borrow_mut() = Some((x, y, ipm_secs)));
        return None;
    }
    // 頂点を内点法の双対の下界で確かめるとき (`ENOMOTO_T_XO_ACCEPT_GAP`、既定 1e-8 は第 37 回の比較で決めた。
    // 0 で使わない) に使う内点法の双対 (PDHG の 1 歩の前)。
    let accept_gap = tunable!("ENOMOTO_T_XO_ACCEPT_GAP", 1e-8f64, f64);
    let y_ipm = (accept_gap > 0.0 || debug).then(|| y.clone());
    // 境界にある列を固定して解き直すとき (`ENOMOTO_T_XO_FIX`) に使う内点法の点 (PDHG の 1 歩の前)。
    let fix_frac = tunable!("ENOMOTO_T_XO_FIX", 0.0f64, f64);
    let ipm_point = (fix_frac > 0.0 && xo.given_point.is_none()).then(|| (x.clone(), y.clone()));
    if let Some(sig) = &pdhg_sigma {
        // PDHG の 1 歩: x⁺ = proj(x - τ_j s)、y⁺ = y + σ_i (b - A(2x⁺ - x))。
        let mut aty = vec![0.0; n];
        at_y(std, &y, &mut aty);
        let mut x_new = x.clone();
        for j in 0..n {
            if std.lb[j] < std.ub[j] {
                let v = x[j] - gamma[j] * (std.c[j] - aty[j]);
                x_new[j] = if gamma_mode == 5 && std.lb[j] < v && v < std.ub[j] { x[j] } else { v.clamp(std.lb[j], std.ub[j]) };
            }
        }
        let mut r = std.b.clone();
        for j in 0..n {
            let e = 2.0 * x_new[j] - x[j];
            if e != 0.0 {
                for &(i, a) in col(std, j) {
                    r[i] -= a * e;
                }
            }
        }
        for i in 0..m {
            y[i] += sig[i] * r[i];
        }
        x = x_new;
    }
    drop(ipm.x);
    drop(ipm.rc);
    let mut s = vec![0.0; n];
    {
        let mut aty = vec![0.0; n];
        at_y(std, &y, &mut aty);
        for j in 0..n {
            s[j] = std.c[j] - aty[j];
        }
    }

    // ---- 拡大系 (全列の A) ----
    let mut bk = BorderedKkt::new(n, m);
    let dim = n + m;
    let mut rhs = vec![0.0; dim];

    // ---- 2. 主の押し出し ----
    let mut ps = vec![PStat::Basic; n];
    let tol = prm::TOL_BOUND;
    // 非基底の検出。新たに非基底になった列を返す。
    // 列 `j` (基底候補) が境界に十分近ければ非基底にする (値を境界に置き、`newly` に積む)。
    // 戻り値は `x_j` の変化量 (残差の増分更新用)。
    // 試作 `ENOMOTO_XO_DETECT_MAX_DIST=d` (既定 0 = 使わない。analysis/rootlp_ipm_fail_20261105.md): 境界からの距離が `d (1 + |境界|)` を
    // 超える列は、被約費用が大きくても非基底にしない (`x_j − l_j ≤ min(γ s_j, d (1 + |l_j|))`)。momentum1 の根の LP は双対の乗数が
    // 1e7〜1e12 で、境界から 0.5 離れた列まで境界に固定し、検出の前後で主残差が 1.4e-7 → 2.9e-3 に増えて頂点の主実行不能 580 本。
    let detect_max_dist = tunable!("ENOMOTO_XO_DETECT_MAX_DIST", 0.0f64, f64);
    let detect_one = |j: usize, ps: &mut [PStat], x: &mut [f64], s: &[f64], newly: &mut Vec<usize>| -> Option<f64> {
        let (l, u) = (std.lb[j], std.ub[j]);
        let stat = if l == u {
            Some(if s[j] >= 0.0 { PStat::Lower } else { PStat::Upper })
        } else {
            let cap = |b: f64, v: f64| if detect_max_dist > 0.0 { v.min(detect_max_dist * (1.0 + b.abs())) } else { v };
            let at_l = l.is_finite() && x[j] - l <= cap(l, gamma[j] * s[j]).max(tol);
            let at_u = u.is_finite() && u - x[j] <= cap(u, -gamma[j] * s[j]).max(tol);
            match (at_l, at_u) {
                (true, true) => Some(if x[j] - l <= u - x[j] { PStat::Lower } else { PStat::Upper }),
                (true, false) => Some(PStat::Lower),
                (false, true) => Some(PStat::Upper),
                _ => None,
            }
        };
        stat.map(|stv| {
            ps[j] = stv;
            let old = x[j];
            x[j] = if stv == PStat::Lower { l } else { u };
            newly.push(j);
            x[j] - old
        })
    };
    // 残差 `r = b - A x` (主の押し出しの間は増分で保ち、分解し直すたびに一から計算する)。
    let full_resid = |x: &[f64], r: &mut [f64]| {
        r.copy_from_slice(&std.b);
        for j in 0..n {
            if x[j] != 0.0 {
                for &(i, a) in col(std, j) {
                    r[i] -= a * x[j];
                }
            }
        }
    };
    if debug {
        eprintln!("CROSSOVER resid after ipm={:.3e}", primal_resid(std, &x));
    }
    let mut newly = Vec::new();
    for j in 0..n {
        detect_one(j, &mut ps, &mut x, &s, &mut newly);
    }
    // 基底候補の一覧 (押し出しの間は減る一方。以後の走査はこれだけ)。
    let mut basic_list: Vec<usize> = (0..n).filter(|&j| ps[j] == PStat::Basic).collect();
    if debug {
        eprintln!("CROSSOVER resid after detect={:.3e}", primal_resid(std, &x));
    }
    let mut n_basic = basic_list.len();
    st.basic_after_detect = n_basic;
    if let Some((x0, y0)) = &ipm_point {
        if let Some(r) = fix_and_resolve(std, &ps, &x, x0, y0, ipm_secs, fix_frac, debug) {
            return Some(r);
        }
    }
    if debug {
        eprintln!("CROSSOVER m={m} n={n} basic_after_detect={n_basic} t={:.3}s", t0.elapsed().as_secs_f64());
    }
    let cnorm = std.c.iter().fold(0.0f64, |a, v| a.max(v.abs()));
    let mut top = vec![0.0; n];
    let mut mid_p = vec![-tunable!("ENOMOTO_T_XO_EPS_PRIMAL", prm::EPS_PRIMAL, f64); m];
    // 試験用 (`ENOMOTO_T_XO_EPS_ESCALATE=K`): 射影が非有限 (分解の破綻: ns1688926) なら、正則化 ε を 1e3 倍に
    // 強めて分解し直す (K 回まで、ε は 1e-4 まで)。既定は摂動を引き直して 1 回だけ分解し直す。
    let mut eps_escalate_left = tunable!("ENOMOTO_T_XO_EPS_ESCALATE", 0usize, usize);
    let mut need_factor = true;
    let mut n_basic_last = usize::MAX;
    let mut round = 0usize;
    let mut epoch = 0usize;
    let mut v = vec![0.0; n];
    let max_primal = 10 * n + 10;
    let correct = tunable!("ENOMOTO_T_XO_CORRECT", 1u8, u8) != 0;
    let drift_tol = tunable!("ENOMOTO_T_XO_DRIFT_TOL", prm::DRIFT_TOL, f64);
    let mut resid = vec![0.0; m];
    let mut av = vec![0.0f64; m];
    // 主の残差の補正: 基底候補の列だけで `A_B δ = r` (`r = b - A x`) の最小ノルム解を足す (射影の正則化による
    // `A x = b` からのずれが歩を重ねて溜まり、最終基底で B^{-1} に増幅されるのを防ぐ)。
    // 縁 (非基底になった列の `v_j = 0`) を含む今の分解で解く。`r` は補正の分だけ更新する。
    let primal_correct = |bk: &mut BorderedKkt, x: &mut [f64], basic_list: &[usize], buf: &mut [f64], r: &mut [f64]| {
        buf[..n].fill(0.0);
        buf[n..].copy_from_slice(r);
        // [D A^T; A -εI][v; y'] = [0; r] で A v ≈ r (D = 1 の列のみ動く)
        let zeros = vec![0.0; bk.u.len()];
        bk.solve_general(buf, &zeros);
        for &j in basic_list {
            if buf[j] != 0.0 {
                let new = (x[j] + buf[j]).clamp(std.lb[j], std.ub[j]);
                let d = new - x[j];
                x[j] = new;
                if d != 0.0 {
                    for &(i, a) in col(std, j) {
                        r[i] -= a * d;
                    }
                }
            }
        }
    };
    let mut corr_buf = vec![0.0; dim];
    // 向きが見つからなかったとき、摂動を引き直して 1 回だけ分解し直したか。
    let mut retried = false;
    // Megiddo 式の押し出し (既定で有効、`ENOMOTO_T_XO_MEGIDDO=0` で無効)。
    // 試験用: 残りの超基底が少なくなったら (`|B| <= m + megiddo_switch`)、射影の押し出しを打ち切って
    // 基底の選択 + Megiddo 式の押し出しに任せる (`ENOMOTO_T_XO_MEGIDDO_SWITCH`、0 で無効。
    // Megiddo 式の押し出しが有効なときだけ効く)。
    let megiddo = tunable!("ENOMOTO_T_XO_MEGIDDO", 1u8, u8) != 0;
    // 射影による主・双対の押し出し (論文の `move_x_to_vertex!`・`move_y_to_vertex!`) は既定では行わず、基底の選択と
    // Megiddo 式の押し出しに任せる (`ENOMOTO_T_XO_PROJ_PUSH=1` で行う。第 25 回: 109 問で 0.739 倍、退行なし)。
    let proj_push = !megiddo || tunable!("ENOMOTO_T_XO_PROJ_PUSH", 0u8, u8) != 0;
    let megiddo_switch = if !proj_push {
        usize::MAX / 2
    } else if megiddo {
        tunable!("ENOMOTO_T_XO_MEGIDDO_SWITCH", 0usize, usize)
    } else {
        0
    };
    loop {
        if n_basic == 0 || (round >= 2 && n_basic <= m && n_basic >= n_basic_last) || round > max_primal {
            break;
        }
        if megiddo_switch > 0 && n_basic <= m + megiddo_switch {
            break;
        }
        n_basic_last = n_basic;
        round += 1;
        if crate::cancel::is_cancelled() {
            return None;
        }
        // 係数行列: 新たに非基底になった列を縁 (v_j = 0) に足すか、溜まっていれば分解し直す
        // (分解のたびに摂動費用 c̃ を引き直す。エポックの中では同じ c̃ を射影し続ける)。
        if need_factor || bk.should_refactor(newly.len()) {
            epoch += 1;
            for j in 0..n {
                top[j] = if ps[j] == PStat::Basic { 1.0 } else { prm::BIG };
                rhs[j] = if ps[j] == PStat::Basic {
                    let mut r = rnd(j, epoch);
                    if !std.lb[j].is_finite() && std.ub[j].is_finite() {
                        r = -r;
                    }
                    -(r + std.c[j] / (cnorm + 1.0))
                } else {
                    0.0
                };
            }
            rhs[n..].fill(0.0);
            bk.factor(std, &top, &mid_p, &rhs);
            need_factor = false;
            full_resid(&x, &mut resid);
            if correct {
                primal_correct(&mut bk, &mut x, &basic_list, &mut corr_buf, &mut resid);
            }
        } else {
            for &j in &newly {
                bk.add_border(vec![(j, 1.0)], 0.0);
            }
        }
        newly.clear();
        bk.solve_base(&mut rhs);
        // 射影の正則化 (ε) による雑音を向きとみなさないよう、摂動費用 (大きさ O(1)) に対する
        // 相対閾値 `V_REL_ZERO` 以下の成分は 0 にする (A_B が列フルランクなら v ≈ 0 で止まる)。
        let mut vnorm = 0.0f64;
        let mut finite = true;
        for &j in &basic_list {
            let r = rhs[j];
            finite &= r.is_finite();
            v[j] = if r.abs() > prm::V_REL_ZERO { r } else { 0.0 };
            vnorm = vnorm.max(v[j].abs());
        }
        // 向きが本当に null(A_B) に入っているか: `‖A v‖ ≤ NULL_REL ‖v‖`。A_B が列フルランクになった後の
        // 射影は丸め誤差だけで (blend で |v| ≈ 4e-7、‖A v‖ ≈ |v|)、それを向きとみなすと比率テストが
        // θ ≈ 1e7 で進んで `A x = b` を壊す。射影が非有限 (分解の破綻: pds-20) なら向きとみなさない
        // (`inf > 1e-6·inf` は偽なので、有限性を先に確かめる)。
        let mut avn = 0.0f64;
        let has_dir = finite && vnorm > prm::V_REL_ZERO && {
            av.fill(0.0);
            for &j in &basic_list {
                if v[j] != 0.0 {
                    for &(i, a) in col(std, j) {
                        av[i] += a * v[j];
                    }
                }
            }
            avn = av.iter().fold(0.0f64, |mm, t| mm.max(t.abs()));
            avn <= prm::NULL_REL * vnorm
        };
        if !has_dir {
            if debug {
                eprintln!(
                    "CROSSOVER primal push: no null-space direction (finite={finite} |v|={vnorm:.2e} |Av|={avn:.2e}, basic={n_basic}, m={m})"
                );
            }
            // A_B が列フルランクなら正常な終わり。|B| > m なのに向きが無いのは射影の数値的な失敗なので、
            // 摂動を引き直して 1 回だけ分解し直し、それでも駄目なら押し出しを終えて基底の選択に任せる
            // (以前は分解し直しを 10n 回まで繰り返していた: pds-20)。
            if !finite && eps_escalate_left > 0 && -mid_p[0] < 1e-4 {
                eps_escalate_left -= 1;
                let eps = (-mid_p[0] * 1e3).min(1e-4);
                mid_p.fill(-eps);
                if debug {
                    eprintln!("CROSSOVER primal push: non-finite projection; raising eps to {eps:.1e}");
                }
                need_factor = true;
                n_basic_last = usize::MAX;
                continue;
            }
            if n_basic > m && !retried {
                retried = true;
                need_factor = true;
                n_basic_last = usize::MAX;
                continue;
            }
            break;
        }
        retried = false;
        let ratio = |v: &[f64], x: &[f64], sign: f64| -> (f64, usize) {
            let mut best = (f64::INFINITY, usize::MAX);
            for &j in &basic_list {
                let vj = sign * v[j];
                if vj < -prm::EPS_ZERO && std.lb[j].is_finite() {
                    let t = (std.lb[j] - x[j]) / vj;
                    if t < best.0 {
                        best = (t, j);
                    }
                } else if vj > prm::EPS_ZERO && std.ub[j].is_finite() {
                    let t = (std.ub[j] - x[j]) / vj;
                    if t < best.0 {
                        best = (t, j);
                    }
                }
            }
            best
        };
        let mut sign = 1.0;
        let (mut theta, mut jb) = ratio(&v, &x, 1.0);
        if !theta.is_finite() {
            sign = -1.0;
            (theta, jb) = ratio(&v, &x, -1.0);
        }
        if !theta.is_finite() {
            break; // 両向きとも有界でない (自由列だけ): これ以上固定できない
        }
        let theta = theta.max(0.0);
        for &j in &basic_list {
            if v[j] != 0.0 {
                x[j] += theta * sign * v[j];
            }
        }
        // r -= θ·sign·A v
        let ts = theta * sign;
        for i in 0..m {
            resid[i] -= ts * av[i];
        }
        // ブロックした列は境界に置く
        let vj = sign * v[jb];
        let old = x[jb];
        if vj < 0.0 {
            x[jb] = std.lb[jb];
            ps[jb] = PStat::Lower;
        } else {
            x[jb] = std.ub[jb];
            ps[jb] = PStat::Upper;
        }
        let d = x[jb] - old;
        if d != 0.0 {
            for &(i, a) in col(std, jb) {
                resid[i] -= a * d;
            }
        }
        newly.push(jb);
        basic_list.retain(|&j| ps[j] == PStat::Basic);
        if correct && theta * avn > drift_tol {
            // この歩の `A x = b` からのずれを補正する (縁を足してから)。
            for &j in &newly {
                bk.add_border(vec![(j, 1.0)], 0.0);
            }
            newly.clear();
            primal_correct(&mut bk, &mut x, &basic_list, &mut corr_buf, &mut resid);
            st.primal_corrections += 1;
        }
        let r_move = if debug { primal_resid(std, &x) } else { 0.0 };
        let nbefore = newly.len();
        for k in 0..basic_list.len() {
            let j = basic_list[k];
            if let Some(d) = detect_one(j, &mut ps, &mut x, &s, &mut newly) {
                if d != 0.0 {
                    for &(i, a) in col(std, j) {
                        resid[i] -= a * d;
                    }
                }
            }
        }
        basic_list.retain(|&j| ps[j] == PStat::Basic);
        if debug {
            eprintln!(
                "CROSSOVER pstep theta={theta:.3e} |v|={vnorm:.3e} |Av|={avn:.3e} resid_move={r_move:.3e} resid_detect={:.3e} snapped={}",
                primal_resid(std, &x),
                newly.len() - nbefore
            );
        }
        n_basic = basic_list.len();
        st.primal_steps += 1;
    }
    if correct && !need_factor {
        for &j in &newly {
            bk.add_border(vec![(j, 1.0)], 0.0);
        }
        newly.clear();
        primal_correct(&mut bk, &mut x, &basic_list, &mut corr_buf, &mut resid);
    }
    st.basic_after_push = n_basic;
    crate::phase_timing::record("xo_excess", n_basic as f64 - m as f64);
    if debug {
        eprintln!("CROSSOVER resid after primal push={:.3e}", primal_resid(std, &x));
    }
    crate::phase_timing::mark("primal_push_end");
    if debug {
        eprintln!("CROSSOVER primal_push steps={} basic={} t={:.3}s", st.primal_steps, n_basic, t0.elapsed().as_secs_f64());
    }

    // ---- 3. 双対の押し出し ----
    // 固定列の非基底の向きは被約費用の符号で決める (値は変わらない)。
    let mut active = vec![false; n];
    // 列 `j` (非活性) を必要なら活性にする (固定列の非基底の向きも被約費用の符号で付け直す)。
    let activate_if = |j: usize, active: &mut [bool], ps: &mut [PStat], s: &[f64], added: &mut Vec<usize>| {
        if ps[j] != PStat::Basic && std.lb[j] == std.ub[j] {
            ps[j] = if s[j] >= 0.0 { PStat::Lower } else { PStat::Upper };
        }
        // 参照実装は下限だけの列を `s_j <= tol` で活性にする (負の s も入る) が、負に外れた列を D に
        // 入れると `A_D^T y = c_D` が両立しなくなり押し出しの不変条件が崩れる (degen3) ので、
        // 向きによらず `|s_j| <= tol` の列だけを加える (外れた列は仕上げの単体法が直す)。
        if ps[j] == PStat::Basic || s[j].abs() <= tol {
            active[j] = true;
            added.push(j);
        }
    };
    let mut added = Vec::new();
    for j in 0..n {
        activate_if(j, &mut active, &mut ps, &s, &mut added);
    }
    // 非活性の列 (比率テスト・被約費用の更新・活性化の判定の対象。活性になれば外す)。
    let mut cand: Vec<usize> = (0..n).filter(|&j| !active[j]).collect();
    // 各列が D に入った時点の被約費用 (押し出しは理論上これを保つ: A_D^T v_y = 0)。補正はこの値へ戻す
    // (0 へ戻すと、内点法の誤差で 0 でない基底候補の s があるとき D が m 列を超えた後に両立しない: ken-13)。
    let mut s_tgt = vec![0.0; n];
    for &j in &added {
        s_tgt[j] = s[j];
    }
    let mut n_active = added.len();
    st.dual_active_start = n_active;
    let bnorm = std.b.iter().fold(0.0f64, |a, v| a.max(v.abs()));
    let mid_d = vec![-1.0; m];
    let eps_dual = tunable!("ENOMOTO_T_XO_EPS_DUAL", prm::EPS_DUAL, f64);
    let mut need_factor = true;
    let mut n_active_last = 0usize;
    let mut round_d = 0usize;
    let mut w = vec![0.0; n];
    let mut vy = vec![0.0; m];
    let max_dual = 10 * m + 10;
    let mut is_border = vec![false; n];
    // 双対の補正: `A_D^T δ = s_D - s_tgt` の最小ノルム解 (`δ ∈ range(A_D)`) を `y` に足して `D` の被約費用を
    // 入った時点の値に戻す (射影の誤差で `y` がずれていくのを防ぐ)。縁の列 (後から `D` に加えた列) の
    // 右辺も同じ。`D` の列の `s` は歩ごとには更新しないので、補正の前後で `s = c - A^T y` を計算し直す。
    let dual_correct = |bk: &mut BorderedKkt, y: &mut [f64], s: &mut [f64], s_tgt: &[f64], active: &[bool], buf: &mut [f64], border_cols: &[usize], is_border: &[bool]| {
        let mut aty = vec![0.0; n];
        at_y(std, y, &mut aty);
        for j in 0..n {
            s[j] = std.c[j] - aty[j];
        }
        // [diag(h) A^T; A -I][x; q] = [f; 0] → A_D^T q ≈ f、q = A x ∈ range(A_D)
        for j in 0..n {
            buf[j] = if active[j] && !is_border[j] { s[j] - s_tgt[j] } else { 0.0 };
        }
        buf[n..].fill(0.0);
        let rb: Vec<f64> = border_cols.iter().map(|&j| s[j] - s_tgt[j]).collect();
        bk.solve_general(buf, &rb);
        for i in 0..m {
            y[i] += buf[n + i];
        }
        at_y(std, y, &mut aty);
        for j in 0..n {
            s[j] = std.c[j] - aty[j];
        }
    };
    let mut border_cols: Vec<usize> = Vec::new();
    // 試験用: |v_y| が初回の `vy_rel` 倍を下回ったら終える (`ENOMOTO_T_XO_VY_REL`、0 で無効)。終盤は射影の
    // 雑音の向きで列を D に入れて基底の質を壊すことがある (ken-13)。
    let vy_rel = tunable!("ENOMOTO_T_XO_VY_REL", 0.0f64, f64);
    let mut vn_first = f64::NAN;
    // 開始時の |D|/m が `skip_frac` 未満なら双対の押し出しを飛ばし (`ENOMOTO_T_XO_DUAL_SKIP_FRAC`)、
    // 押し出しの時間が内点法の時間の `time_factor` 倍を超えたら打ち切る (`ENOMOTO_T_XO_DUAL_TIME_FACTOR`)。
    // どちらも 0 で無効。残りの階数は仕上げの単体法が埋める (既定値は Netlib + Kennington の比較で
    // 決めた: docs/crossover.md)。
    let skip_frac = tunable!("ENOMOTO_T_XO_DUAL_SKIP_FRAC", prm::DUAL_SKIP_FRAC, f64);
    // 1 スレッドの交互 (`ENOMOTO_LP_ALT1T`) では壁時計の上限をかけない (相手の番の時間まで数えてしまい、走りごとに道筋が変わる。長引いても相手が受け持つ)
    let time_factor = if crate::cancel::alt_on() { 0.0 } else { tunable!("ENOMOTO_T_XO_DUAL_TIME_FACTOR", prm::DUAL_TIME_FACTOR, f64) };
    let t_dual0 = Instant::now();
    let skip_dual = !proj_push || (n_active as f64) < skip_frac * m as f64;
    if skip_dual && debug {
        eprintln!("CROSSOVER dual push skipped (|D|={n_active} < {skip_frac} m)");
    }
    let drift_tol = tunable!("ENOMOTO_T_XO_DRIFT_TOL", prm::DRIFT_TOL, f64);
    let noise_factor = tunable!("ENOMOTO_T_XO_NOISE_FACTOR", prm::NOISE_FACTOR, f64);
    loop {
        if skip_dual || (round_d >= 2 && n_active <= n_active_last) || round_d > max_dual {
            break;
        }
        if time_factor > 0.0 && t_dual0.elapsed().as_secs_f64() > time_factor * ipm_secs {
            if debug {
                eprintln!("CROSSOVER dual push: time cap ({time_factor} x ipm {ipm_secs:.2}s) reached");
            }
            break;
        }
        n_active_last = n_active;
        round_d += 1;
        if crate::cancel::is_cancelled() {
            return None;
        }
        if need_factor || bk.should_refactor(added.len()) {
            epoch += 1;
            for j in 0..n {
                top[j] = if active[j] { eps_dual } else { prm::BIG };
            }
            // [diag(h) A^T; A -I][x; q] = [0; b̃]、v_y = -q
            rhs[..n].fill(0.0);
            for i in 0..m {
                rhs[n + i] = rnd(i, epoch + 7919) + std.b[i] / (bnorm + 1.0);
            }
            bk.factor(std, &top, &mid_d, &rhs);
            for &j in &border_cols {
                is_border[j] = false;
            }
            border_cols.clear();
            need_factor = false;
            if correct {
                dual_correct(&mut bk, &mut y, &mut s, &s_tgt, &active, &mut corr_buf, &border_cols, &is_border);
            }
        } else {
            for &j in &added {
                bk.add_border(col(std, j).iter().map(|&(i, v)| (n + i, v)).collect(), eps_dual);
                border_cols.push(j);
                is_border[j] = true;
            }
        }
        added.clear();
        bk.solve_base(&mut rhs);
        let mut vn = 0.0f64;
        let mut finite = true;
        for i in 0..m {
            vy[i] = -rhs[n + i];
            finite &= vy[i].is_finite();
            vn = vn.max(vy[i].abs());
        }
        if !finite {
            if debug {
                eprintln!("CROSSOVER dual push: non-finite direction; stopping");
            }
            break;
        }
        if vn <= 1e-9 {
            break; // A_D が行フルランク
        }
        if vn_first.is_nan() {
            vn_first = vn;
        } else if vy_rel > 0.0 && vn < vy_rel * vn_first {
            if debug {
                eprintln!("CROSSOVER dual push: |v_y|={vn:.2e} < {vy_rel} x first {vn_first:.2e}; stopping");
            }
            break;
        }
        at_y(std, &vy, &mut w);
        // 射影の誤差の目安: `D` の列での `|a_j^T v_y|` (厳密には 0)。これと同程度の `|w_j|` は
        // `range(A_D)` の列と区別できない (加えても階数が増えない) ので比率テストで無視する。
        let noise = {
            use rayon::prelude::*;
            (0..n).into_par_iter().with_min_len(4096).filter(|&j| active[j]).map(|j| w[j].abs()).reduce(|| 0.0f64, f64::max)
        };
        let wtol = (noise_factor * noise).max(prm::EPS_ZERO);
        // 双対の向きも同様: `‖A_D^T v_y‖` が `|v_y|` に比べて小さくなければ (A_D が行フルランクで
        // 射影が丸め誤差だけ) 終わる。
        if noise > prm::NULL_REL_DUAL * vn {
            if debug {
                eprintln!("CROSSOVER dual push: |A_D^T v_y|={noise:.2e} vs |v_y|={vn:.2e}; no direction");
            }
            break;
        }
        if debug && (round_d % 50 == 1 || n_active + 5 >= m) {
            eprintln!("CROSSOVER dual round={round_d} |v_y|={vn:.3e} max|A_D^T v_y|={noise:.3e} active={n_active} borders={}", bk.u.len());
        }
        let ratio = |w: &[f64], s: &[f64], ps: &[PStat], sign: f64| -> (f64, usize) {
            let mut best = (f64::INFINITY, usize::MAX);
            for &j in &cand {
                let wj = sign * w[j];
                // s_j(θ) = s_j - θ w_j が 0 を横切る列 (非基底の向きに対して双対実行可能な側から)
                let t = match ps[j] {
                    PStat::Lower if wj > wtol && s[j] >= 0.0 => s[j] / wj,
                    PStat::Upper if wj < -wtol && s[j] <= 0.0 => s[j] / wj,
                    _ => f64::INFINITY,
                };
                if t < best.0 {
                    best = (t, j);
                }
            }
            best
        };
        let mut sign = 1.0;
        let (mut theta, mut jb) = ratio(&w, &s, &ps, 1.0);
        if !theta.is_finite() {
            sign = -1.0;
            (theta, jb) = ratio(&w, &s, &ps, -1.0);
        }
        if !theta.is_finite() {
            break;
        }
        let theta = theta.max(0.0) * sign;
        for i in 0..m {
            y[i] += theta * vy[i];
        }
        // 非活性の列の被約費用だけ更新する (D の列の s は補正の前に計算し直す)。
        for &j in &cand {
            s[j] -= theta * w[j];
        }
        // この歩で D の被約費用がずれた量 |θ|·max|a_j^T v_y| (j ∈ D) が許容を超えたら、その場で補正する
        // (ずれは range(A_D^T) に入るので正確に戻せる)。比率テストの分母が雑音に近い列でブロックすると θ が
        // 1e7 にもなり、放っておくと A_D^T y = c_D が両立しなくなる。
        let drift = theta.abs() * noise;
        active[jb] = true;
        s_tgt[jb] = 0.0;
        added.push(jb);
        if correct && drift > drift_tol {
            for &j in &added {
                bk.add_border(col(std, j).iter().map(|&(i, v)| (n + i, v)).collect(), eps_dual);
                border_cols.push(j);
                is_border[j] = true;
            }
            added.clear();
            dual_correct(&mut bk, &mut y, &mut s, &s_tgt, &active, &mut corr_buf, &border_cols, &is_border);
            st.dual_corrections += 1;
        }
        s[jb] = 0.0;
        let before = added.len();
        for &j in &cand {
            if !active[j] {
                activate_if(j, &mut active, &mut ps, &s, &mut added);
            }
        }
        for k in before..added.len() {
            s_tgt[added[k]] = s[added[k]];
        }
        n_active += 1 + (added.len() - before);
        cand.retain(|&j| !active[j]);
        st.dual_steps += 1;
    }
    if correct && !need_factor {
        for &j in &added {
            bk.add_border(col(std, j).iter().map(|&(i, v)| (n + i, v)).collect(), eps_dual);
            border_cols.push(j);
            is_border[j] = true;
        }
        added.clear();
        dual_correct(&mut bk, &mut y, &mut s, &s_tgt, &active, &mut corr_buf, &border_cols, &is_border);
    }
    st.dual_active_end = n_active;
    if debug {
        let (mut mx, mut neg, mut big) = (0.0f64, 0usize, 0usize);
        for j in 0..n {
            if active[j] {
                mx = mx.max(s[j].abs());
                if s[j].abs() > 1e-6 {
                    big += 1;
                }
            } else if (ps[j] == PStat::Lower && s[j] < -1e-9) || (ps[j] == PStat::Upper && s[j] > 1e-9) {
                if std.lb[j] != std.ub[j] {
                    neg += 1;
                }
            }
        }
        eprintln!("CROSSOVER after dual push: max|s_D|={mx:.2e} (#>1e-6: {big}) dual-infeasible non-D={neg}");
    }
    st.factors = bk.n_factor;
    st.solves = bk.n_solve;
    st.factor_secs = bk.total_factor_secs;
    drop(bk);
    crate::phase_timing::mark("dual_push_end");
    if debug {
        eprintln!("CROSSOVER dual_push steps={} active {}->{} t={:.3}s", st.dual_steps, st.dual_active_start, n_active, t0.elapsed().as_secs_f64());
    }

    // ---- 4. 一次独立な m 列の選択 ----
    let n_orig = n - m;
    let mut cand_b: Vec<usize> = (0..n).filter(|&j| ps[j] == PStat::Basic).collect();
    let mut cand_d: Vec<usize> = (0..n).filter(|&j| ps[j] != PStat::Basic && active[j]).collect();
    cand_b.sort_by_key(|&j| col(std, j).len());
    cand_d.sort_by_key(|&j| col(std, j).len());
    // 試験用 (`ENOMOTO_T_XO_LI_ORDER=1`): 基底の候補 B を、内点法の点で基底らしい順 (境界からの距離 / |s_j| の大きい順) に
    // 並べる (既定は非零の少ない順)。
    // 基底の候補の順: 0 = 非零の少ない順、1 = 距離 / |s_j| の大きい順、2 = 絶対のしきい値で 2 段、3 = 相対の 2 段 (候補が m を
    // 超える本数だけ、境界に近い候補を後ろへ)。既定は行数 `LI_PIV_REL_BIG_M` (5 万) 以上で 3、それ未満で 0 (qap15 (6,330 行)
    // は 3 で基底の選択のフィルが増えて 900 秒で終わらない。5 万行以上の Mittelmann 7 問では supportcase10 が 17.3 → 13.8 秒
    // (押し出しのピボット 6,308 → 4,052 本)、他は ±5% 以内)。`ENOMOTO_T_XO_LI_ORDER` で固定。
    // (`tunable!` は既定値ごと呼び出し箇所で覚えるので、行数で変わる既定は環境変数を別に読む。)
    let li_order = env_str!("ENOMOTO_T_XO_LI_ORDER").and_then(|v| v.parse::<u8>().ok()).unwrap_or(
        if m >= tunable!("ENOMOTO_T_XO_LI_PIV_REL_BIG_M", prm::LI_PIV_REL_BIG_M, usize) { 3 } else { 0 },
    );
    let li_score = |j: usize| -> f64 {
        let dist = (x[j] - std.lb[j]).min(std.ub[j] - x[j]);
        dist / s[j].abs().max(1e-12)
    };
    // 先に選びたい候補の数 (2 段の並びの前の段。段がなければ全部)
    let mut tier1 = cand_b.len();
    if li_order == 1 {
        cand_b.sort_by(|&a, &b| li_score(b).partial_cmp(&li_score(a)).unwrap_or(std::cmp::Ordering::Equal));
    } else if li_order == 2 {
        // 2 段: 境界からの距離 / |s_j| が `ENOMOTO_T_XO_LI_TIER` 以上の「明らかに内点」の候補を先に、残り (境界に近い候補) を
        // 後に。段の中は非零の少ない順のまま (安定な分割)。基底に入らずに残る超基底が境界に近い列になり、押し出しで基底変数が
        // ふさがりにくい (supportcase10: 全体を距離順 (=1) にすると押し出しのピボット 6,308 → 368 本だが、physiciansched3-3 は
        // フィルが増えて悪化した)。
        let thr = tunable!("ENOMOTO_T_XO_LI_TIER", 1e2f64, f64);
        let (mut t0, t1): (Vec<usize>, Vec<usize>) = cand_b.iter().partition(|&&j| li_score(j) >= thr);
        t0.extend(t1);
        cand_b = t0;
    } else if li_order == 3 && cand_b.len() > m {
        // 2 段の境を相対で決める: 候補が m を超える分 (どうせ基底に入れない本数) だけ、距離 / |s_j| の小さい候補を後ろへ。
        let excess = cand_b.len() - m;
        let mut sc: Vec<f64> = cand_b.iter().map(|&j| li_score(j)).collect();
        let (_, &mut thr, _) = sc.select_nth_unstable_by(excess, |a, b| a.total_cmp(b));
        let (mut t0, t1): (Vec<usize>, Vec<usize>) = cand_b.iter().partition(|&&j| li_score(j) >= thr);
        tier1 = t0.len();
        t0.extend(t1);
        cand_b = t0;
    }
    // 試作 `ENOMOTO_XO_INTFIRST` ([`xo_int_hint`]): 基底の候補 B・D の中で、連続の列 (スラックを含む) を前に、整数の列を後ろに
    // (段の中の並びはそのまま)。整数の列が基底に入りにくくなり、基底に選ばれなかった整数の列は境界へ押し出される (下の押し出しの順)
    let int_hint = xo_int_hint(n_orig);
    if let Some(h) = &int_hint {
        let is_int = |j: usize| j < n_orig && h[j];
        let (mut c0, c1): (Vec<usize>, Vec<usize>) = cand_b.iter().partition(|&&j| !is_int(j));
        c0.extend(c1);
        cand_b = c0;
        let (mut d0, d1): (Vec<usize>, Vec<usize>) = cand_d.iter().partition(|&&j| !is_int(j));
        d0.extend(d1);
        cand_d = d0;
    }
    // 基底の候補 B の列と行の二部マッチングから、B をブロック上三角に並べる順 (各列の非零の行にマッチした列を先に。強連結成分は
    // 1 かたまり) と、優先するピボット行 (マッチした行) を作る。三角の部分では消去もフィルも起きない。従来の順 (非零の少ない順)
    // で消去の手間が予算を超えたときだけ、この順で選び直す (下の `ENOMOTO_T_XO_LI_ELIM_BUDGET`)。
    // 探索 `mr` (候補ごとの非零の行の一覧と途中のマッチング) は呼び出しをまたいで続け、手間の累計が `limit` を超えたら `None`
    let mut matcher: Option<(Vec<Vec<usize>>, crate::graph::BipartiteMatcher)> = None;
    let matching_order = |mr: &mut Option<(Vec<Vec<usize>>, crate::graph::BipartiteMatcher)>, limit: u64| -> Option<(Vec<(usize, Option<usize>)>, usize)> {
        let (adj, mt) = mr.get_or_insert_with(|| {
            (cand_b.iter().map(|&j| col(std, j).iter().filter(|&&(_, v)| v != 0.0).map(|&(i, _)| i).collect()).collect(), crate::graph::BipartiteMatcher::new(m))
        });
        if !mt.run(adj, limit) {
            return None;
        }
        let mt = mt.match_rows(adj.len());
        // 行 → その行にマッチした候補 (の位置)。
        let mut owner = vec![usize::MAX; m];
        for (c, r) in mt.iter().enumerate() {
            if let Some(r) = *r {
                owner[r] = c;
            }
        }
        // 候補 c → c' (c が c' のマッチした行に非零を持つ = c' を先に足したい)。
        let g: Vec<Vec<usize>> = adj.iter().enumerate().map(|(c, rows)| rows.iter().map(|&r| owner[r]).filter(|&o| o != usize::MAX && o != c).collect()).collect();
        // Tarjan 法は到達先の成分を先に出すので、そのまま「先に足したい列が先」の順。
        let comps = crate::graph::tarjan_scc(&g);
        let mut ord: Vec<(usize, Option<usize>)> = Vec::with_capacity(cand_b.len());
        for comp in &comps {
            for &c in comp {
                if mt[c].is_some() {
                    ord.push((cand_b[c], mt[c]));
                }
            }
        }
        // マッチしなかった (構造的に従属な) 候補は最後に (従来の判定で落ちるか、空いた行で受理される)。
        ord.extend(cand_b.iter().zip(&mt).filter(|(_, r)| r.is_none()).map(|(&j, _)| (j, None)));
        let big = comps.iter().map(|c| c.len()).max().unwrap_or(0);
        if debug {
            eprintln!("CROSSOVER basis order by matching: matched {} / {}, blocks {} (largest {big}) t={:.3}s", mt.iter().filter(|r| r.is_some()).count(), cand_b.len(), comps.len(), t0.elapsed().as_secs_f64());
        }
        Some((ord, big))
    };
    let mut sel = BasisSelector::new(m, n);
    // `ENOMOTO_IPM_G5CANCEL` (既定で使う、`=0` で使わない): 基底の選択の候補のループでも 16 列ごとに止めの合図を見る ([`g5cancel_tick`])。
    // highschool1-aigio (HANG) では、根の LP の同時実行で負けた側の `BasisSelector::try_add` が期限の後も回り続けた
    let mut g5k = 0usize;
    if tunable!("ENOMOTO_T_XO_LI_MARKOWITZ", 1u8, u8) != 0 {
        // 行の非零の数は、基底の候補 (B と D) の列だけで数える (行列全体で数えると、候補にない列の非零で目安が
        // ずれてフィルが増える: qap15 で基底の選択が 22.7 秒、候補の列だけの小さな問題では 0.17 秒)。
        // 候補の列だけで数えるのは行数が `ENOMOTO_T_XO_LI_ROWCNT_CAND_MIN_M` (既定 5000) 以上のときだけ (小さな問題では
        // 行列全体で数える方が良い基底になった: dfl001 13 対 16 秒、pilot.ja 0.3 対 0.5 秒。第 36 回)。
        // (`ENOMOTO_T_XO_LI_ROWCNT_ALL=1` で常に行列全体で数える。比較用)。
        let cand_min_m = tunable!("ENOMOTO_T_XO_LI_ROWCNT_CAND_MIN_M", 5000usize, usize);
        sel.row_cnt = if tunable!("ENOMOTO_T_XO_LI_ROWCNT_ALL", 0u8, u8) != 0 || m < cand_min_m {
            (0..m).map(|i| std.rows.row(i).len() as u32).collect()
        } else {
            let mut cnt = vec![0u32; m];
            for &j in cand_b.iter().chain(cand_d.iter()) {
                for &(i, _) in col(std, j) {
                    cnt[i] += 1;
                }
            }
            cnt
        };
    }
    // 大きな問題 (`ENOMOTO_T_XO_LI_MATCH_MIN_M`、既定 5 万行以上、0 で使わない) で D が空なら、従来の順で消去の手間 (触れた L の非零の数) が
    // 候補の列の非零数の `ENOMOTO_T_XO_LI_ELIM_BUDGET` 倍 (既定 50) を超えた時点で、マッチングの順で選び直す。従来の順は列の順番が固定なので、
    // 早く足した列の L が長くなり、後の列がそれを何度もたどって消去する (rmine15: 358,395 行・候補 92,060 列で消去 153 億回・140〜500 秒、
    // マッチングの順なら 4 億回・4.6 秒)。マッチングの順を常に使うと、三角に近くない問題で基底が悪条件になる (physiciansched3-3: 候補の
    // 12% がマッチせず、頂点の値が 1.5e17 に達して採用されず、auto 171 → 300 秒)。従来の順で安く済む問題は経路を変えない。
    // ただしマッチングの順の最大の強連結成分が `ENOMOTO_T_XO_LI_MATCH_MAX_BLOCK` (既定 1000) 列を超えるなら、ブロック上三角に
    // ならず (成分の中は従来どおり消去する) 選んだ基底も悪くなるので、従来の順をそのまま続ける (cont11: 最大の成分 29,434 列、
    // 超基底が 19 → 112 本に増え、クロスオーバーが 900 秒で終わらなかった。rmine15 は 8 列)。
    let match_min_m = tunable!("ENOMOTO_T_XO_LI_MATCH_MIN_M", 50_000usize, usize);
    let match_max_block = tunable!("ENOMOTO_T_XO_LI_MATCH_MAX_BLOCK", 1000usize, usize);
    let mut li_match_ok = match_min_m > 0 && m >= match_min_m && cand_d.is_empty();
    let elim_budget = tunable!("ENOMOTO_T_XO_LI_ELIM_BUDGET", 50.0f64, f64) * cand_b.iter().map(|&j| col(std, j).len()).sum::<usize>() as f64;
    let mut switched: Option<Vec<(usize, Option<usize>)>> = None;
    let li_log_every = (cand_b.len() / 20).max(1);
    // 試作 `ENOMOTO_XO_LI_LU=1` (既定オフ、analysis/lpbasis_20270102): 列の順を先に決める消去の手間が膨らんだら、残りの詰まり具合で
    // ピボットを選ぶ Markowitz 消去 ([`sparse_lu::MarkowitzColumnSelector`]) を別に始め、2 つを手間の予算を倍々に増やしながら
    // 交互に進めて、先に終わった方を使う。どちらが速いかを大きさで決め打ちせず、遅い方に払う手間は速い方の定数倍で済む。
    // 順を先に決める消去は、塊の中の並びが偶然よい (帯状など) ときだけ安く、並べ替えると急に密になる (cont1・cont11)。
    // 上のマッチングの順は 3 つ目の相手で、三角に近い問題ではいちばん速い (rmine15・opm2-z10-s4)。大きな塊では増加路の探索だけで
    // 数秒かかる (cont11 で 4.9 秒) ので、これにも同じ手間の予算を掛ける。始める条件は今と同じで、Markowitz より先に試す。
    let li_lu_on = env_def!("ENOMOTO_XO_LI_LU", "0").is_some_and(|v| v != "0");
    let li_lu = li_lu_on && int_hint.is_none() && matches!(li_order, 0 | 3);
    let cand_nnz = cand_b[..tier1].iter().map(|&j| col(std, j).len()).sum::<usize>() as f64;
    // Markowitz 消去の用意 (行への並べ替え・次数のバケット・列の写し) の手間の見積もり。これを超えるまでは始めない
    let lu_setup = LI_LU_SETUP_WORK * (cand_nnz + m as f64);
    let mut lu_next = lu_setup;
    // 今の消去の手間が倍になるごとの (手間, 試した列の数)。残りの手間の見積もりに使う (前の半分の手間より後の 1 列の平均 × 残りの列数)
    let mut lu_marks = vec![(0.0f64, 0usize)];
    let mut lu: Option<sparse_lu::MarkowitzColumnSelector> = None;
    let mut lu_won = false;
    // マッチングの順の探索 (辺 1 本は離れた所を読むので、Markowitz の用意の非零 1 個と同じ重みで数える) に次に手間を掛ける、今の消去の手間 (試作だけ。既定では 1 回で最後まで探す)
    let mut match_next = 0.0f64;
    let mut lu_tick = 0usize;
    for (tried, &j) in cand_b.iter().enumerate() {
        if sel.full() {
            break;
        }
        if g5cancel_tick(&mut g5k) {
            return None;
        }
        let static_work = (sel.stat[0] + sel.stat[1] + sel.stat[3]) as f64;
        if li_match_ok && sel.stat[1] as f64 > elim_budget && static_work > match_next {
            match matching_order(&mut matcher, if li_lu { (static_work / LI_LU_SETUP_WORK) as u64 } else { u64::MAX }) {
                Some((ord, big)) if big <= match_max_block => {
                    switched = Some(ord);
                    break;
                }
                Some(_) => li_match_ok = false,
                None => {
                    if match_next == 0.0 {
                        crate::phase_timing::record("xo_li_lu_match_unfinished", static_work);
                    }
                    match_next = 2.0 * static_work;
                    if debug {
                        eprintln!("CROSSOVER basis order by matching: unfinished at work {static_work:.3e} t={:.3}s", t0.elapsed().as_secs_f64());
                    }
                }
            }
        }
        if li_lu && static_work > 2.0 * lu_marks[lu_marks.len() - 1].0 {
            lu_marks.push((static_work, tried));
        }
        // マッチングの順をまだ試していない間は、その始める条件の分だけ待つ。もうすぐ終わる (残りの見積もりが用意の手間に届かない) なら任せる
        let lu_due = li_lu && static_work > if li_match_ok && matcher.is_none() { elim_budget + lu_next } else { lu_next } && {
            let &(w0, k0) = lu_marks.iter().rev().find(|q| q.0 <= 0.5 * static_work).unwrap_or(&lu_marks[0]);
            (static_work - w0) / (tried - k0).max(1) as f64 * (cand_b.len() - tried) as f64 > lu_setup
        };
        if lu_due {
            let first = lu.is_none();
            let lt0 = Instant::now();
            let l = lu.get_or_insert_with(|| {
                let cols: Vec<&[(usize, f64)]> = cand_b[..tier1].iter().map(|&j| col(std, j)).collect();
                sparse_lu::MarkowitzColumnSelector::new(m, &cols, sel.piv_rel, tunable!("ENOMOTO_T_XO_LI_TOL", prm::LI_TOL, f64))
            });
            let fin = l.run(static_work, &mut || g5cancel_tick(&mut lu_tick));
            if fin.is_none_or(|f| f) || first {
                crate::phase_timing::record(if fin == Some(true) { "xo_li_lu_won" } else { "xo_li_lu_started" }, l.work() as f64);
            }
            if debug {
                eprintln!(
                    "CROSSOVER basis markowitz: static work={static_work} tried={g5k} | pivots={} rejected={} work={} done={fin:?} took={:.3}s t={:.3}s",
                    l.pivots.len(), l.rejected, l.work(), lt0.elapsed().as_secs_f64(), t0.elapsed().as_secs_f64()
                );
            }
            match fin {
                None => return None,
                Some(true) => {
                    lu_won = true;
                    break;
                }
                Some(false) => lu_next = 2.0 * static_work,
            }
        }
        if sel.try_add(j, col(std, j)) {
            st.li_from_b += 1;
        }
        if debug && g5k % li_log_every == 0 {
            eprintln!(
                "CROSSOVER basis progress: tried={g5k} chosen={} reach={} elim={} nnz(L)={} scanned={} t={:.3}s",
                sel.chosen.len(), sel.stat[0], sel.stat[1], sel.stat[2], sel.stat[3], t0.elapsed().as_secs_f64()
            );
        }
    }
    if let Some(l) = lu.take().filter(|_| lu_won) {
        let row_cnt = std::mem::take(&mut sel.row_cnt);
        sel = BasisSelector::new(m, n);
        sel.row_cnt = row_cnt;
        st.li_from_b = l.pivots.len();
        sel.preload(&cand_b, l);
        // 後の段の候補 (境界に近い方) は、選んだ列の L の続きで従来どおり 1 列ずつ試す
        for &j in &cand_b[tier1..] {
            if sel.full() {
                break;
            }
            if g5cancel_tick(&mut g5k) {
                return None;
            }
            if sel.try_add(j, col(std, j)) {
                st.li_from_b += 1;
            }
        }
    }
    if let Some(ord) = switched {
        let row_cnt = std::mem::take(&mut sel.row_cnt);
        sel = BasisSelector::new(m, n);
        sel.row_cnt = row_cnt;
        st.li_from_b = 0;
        // どの候補にもマッチしなかった行は、最後に足りない行のスラックで埋まる。そのスラックを先に入れておく
        // (`ENOMOTO_T_XO_LI_MATCH_SLACK_FIRST`、既定 1、0 で従来どおり最後に埋める)。後から埋めると、マッチしなかった行の候補の
        // 成分が消去のたびに L の列に残って積み上がる (neos3: 51 万行のうち 22.8 万行がマッチせず、消去 39 億回・nnz(L) 1.1 億で
        // 60 秒。先に入れると三角の部分の消去が要らない)。
        if tunable!("ENOMOTO_T_XO_LI_MATCH_SLACK_FIRST", crate::params::crossover::LI_MATCH_SLACK_FIRST, u8) != 0 {
            let mut matched = vec![false; m];
            for &(_, pref) in &ord {
                if let Some(r) = pref {
                    matched[r] = true;
                }
            }
            for i in 0..m {
                if g5cancel_tick(&mut g5k) {
                    return None;
                }
                if !matched[i] && sel.try_add(n_orig + i, col(std, n_orig + i)) {
                    st.li_slack += 1;
                }
            }
        }
        for &(j, pref) in &ord {
            if sel.full() {
                break;
            }
            if g5cancel_tick(&mut g5k) {
                return None;
            }
            sel.pref_row = pref;
            if sel.try_add(j, col(std, j)) {
                st.li_from_b += 1;
            }
        }
        sel.pref_row = None;
    }
    // 試験用 (`ENOMOTO_T_XO_FILL_BY_S=K`): 足りない列を、スラックで埋める前に、内点法の被約費用 |s_j| の小さい列
    // (スラックを含む) から試して埋める (足りない数の K 倍まで試す)。スラックを基底に入れるとその行の双対が 0 に
    // 固定され、内点法の y から離れて双対実行不能が増える (ken-18・pds-20)。
    let fill_k = tunable!("ENOMOTO_T_XO_FILL_BY_S", 0usize, usize).max(xo.fill_by_s);
    if fill_k > 0 && !sel.full() {
        let missing = m - sel.chosen.len();
        let mut cand_s: Vec<usize> = (0..n).filter(|&j| !sel.is_chosen[j] && std.lb[j] < std.ub[j]).collect();
        let take = (fill_k * missing).min(cand_s.len());
        if take < cand_s.len() {
            cand_s.select_nth_unstable_by(take, |&a, &b| s[a].abs().total_cmp(&s[b].abs()));
            cand_s.truncate(take);
        }
        cand_s.sort_by(|&a, &b| s[a].abs().total_cmp(&s[b].abs()));
        for &j in &cand_s {
            if sel.full() {
                break;
            }
            if g5cancel_tick(&mut g5k) {
                return None;
            }
            if sel.try_add(j, col(std, j)) {
                if j >= n_orig {
                    st.li_slack += 1;
                } else {
                    st.li_from_d += 1;
                }
            }
        }
    }
    for i in 0..m {
        if sel.full() {
            break;
        }
        if g5cancel_tick(&mut g5k) {
            return None;
        }
        if !sel.row_pivoted(i) {
            let j = n_orig + i;
            if !sel.is_chosen[j] && sel.try_add(j, col(std, j)) {
                st.li_slack += 1;
            }
        }
    }
    crate::phase_timing::mark("basis_end");
    if debug {
        eprintln!(
            "CROSSOVER basis from_B={} from_D={} slack={} (m={m}) t={:.3}s",
            st.li_from_b, st.li_from_d, st.li_slack, t0.elapsed().as_secs_f64()
        );
        eprintln!("CROSSOVER basis selector: reach={} elim={} nnz(L)={} scanned={}", sel.stat[0], sel.stat[1], sel.stat[2], sel.stat[3]);
    }
    if !sel.full() {
        note_why("the crossover could not find a basis (numerical trouble)");
        return None;
    }
    let mut basis = sel.chosen.clone();

    // ---- 5. 基底状態を作って仕上げ ----
    let mut basis_pos: Vec<Option<usize>> = vec![None; n];
    for (k, &j) in basis.iter().enumerate() {
        basis_pos[j] = Some(k);
    }
    let mut nb_status: Vec<Option<NbStatus>> = vec![None; n];
    for j in 0..n {
        if basis_pos[j].is_some() {
            continue;
        }
        let (l, u) = (std.lb[j], std.ub[j]);
        nb_status[j] = Some(match ps[j] {
            PStat::Lower => NbStatus::Lower,
            PStat::Upper => NbStatus::Upper,
            // 基底に選ばれなかった基底候補: 近い方の有限の境界 (自由列は 0)
            PStat::Basic => {
                if l.is_finite() && (!u.is_finite() || x[j] - l <= u - x[j]) {
                    NbStatus::Lower
                } else if u.is_finite() {
                    NbStatus::Upper
                } else {
                    NbStatus::Zero
                }
            }
        });
    }
    // ここから先で結論が出ないのは、下で別の理由を置かない限り、基底の分解か仕上げの単体法が数値的に続けられないとき
    note_why("the crossover failed numerically");
    let mut lu = factorize_basis(std, &basis_pos, None)?;
    // 基底に選ばれず、境界から離れたまま残った基底候補 (超基底変数)。今は上で近い方の境界へ移した
    // 扱いにしてあり、Megiddo 式の押し出しが有効なら、そこから主実行可能性を保って境界へ押し出す。
    let mut leftover: Vec<usize> = (0..n)
        .filter(|&j| {
            ps[j] == PStat::Basic
                && basis_pos[j].is_none()
                && match nb_status[j] {
                    Some(NbStatus::Lower) => x[j] - std.lb[j] > tol,
                    Some(NbStatus::Upper) => std.ub[j] - x[j] > tol,
                    _ => x[j].abs() > tol,
                }
        })
        .collect();
    // 押し出す順 (`ENOMOTO_T_XO_MEGIDDO_ORDER`): 0 = 列番号の順、1 = 境界までの距離の小さい順、2 = 大きい順、
    // 3 = 距離 / |s_j| の大きい順 (IPX は内点法の重みの大きい順に押し出す)、4 = 小さい順 (既定)。基底らしくない (境界に近く、
    // 被約費用の大きい) 列から押し出すと、自身の境界で止まる列が増え、基底を入れ替えても FTRAN が疎なまま進む (第 64 回:
    // savsched1 の超基底 20.4 万本で、列番号の順はピボット 12.5 万・FTRAN の平均非零 11,496、4 は 11.4 万・4,768 で押し出しが
    // 約 1.5 倍速い。3 は 15.7 万・14,155 で遅い。neos-5251015 では 1 が列番号の順より遅く (115 → 145 秒)、4 は 105 秒)。
    let order = tunable!("ENOMOTO_T_XO_MEGIDDO_ORDER", crate::params::crossover::MEGIDDO_ORDER, u8);
    match order {
        1 | 2 => {
            let dist = |j: usize| (x[j] - std.lb[j]).min(std.ub[j] - x[j]);
            let o = order;
            leftover.sort_by(|&a, &b| if o == 1 { dist(a).total_cmp(&dist(b)) } else { dist(b).total_cmp(&dist(a)) });
        }
        3 => leftover.sort_by(|&a, &b| li_score(b).total_cmp(&li_score(a))),
        4 => leftover.sort_by(|&a, &b| li_score(a).total_cmp(&li_score(b))),
        _ => {}
    }
    // 試作 `ENOMOTO_XO_INTFIRST`: 整数の列を先に押し出す (それぞれの中の順は上のまま)
    if let Some(h) = &int_hint {
        let (mut a, b): (Vec<usize>, Vec<usize>) = leftover.iter().partition(|&&j| j < n_orig && h[j]);
        a.extend(b);
        leftover = a;
    }
    crate::phase_timing::record("xo_leftover", leftover.len() as f64);
    if debug {
        eprintln!("CROSSOVER leftover superbasics={} (|B|-m after primal push={})", leftover.len(), st.basic_after_push as i64 - m as i64);
    }
    // 試作 `ENOMOTO_XO_DUALFIRST` (既定で切): いつもの押し出しで頂点を採れなかったとき、ここの基底に戻って双対から押し出す ([`dual_first`])
    // 内点法が収束しなかった点では使わない (相補にすると双対の残差が大きく、修復と仕上げが長引いた: neos-2987310-joes)
    let mut df_start = (env_def!("ENOMOTO_XO_DUALFIRST", "0").is_some_and(|v| v == "1") && !ipm_unconverged).then(|| (basis.clone(), basis_pos.clone(), nb_status.clone(), leftover.clone()));
    let mut df_done = false;
    if env_str!("ENOMOTO_DEBUG_XO_DUALCOUNT").is_some() {
        debug_dual_count("before", std, &y, &basis, &basis_pos, &nb_status, &lu, Some(&|j| ps[j] != PStat::Basic));
    }
    if megiddo && !leftover.is_empty() {
        // 押し出しの時間の上限: 内点法の時間の `ENOMOTO_T_XO_MEGIDDO_TIME_FACTOR` 倍 (既定 2) + 1 秒。超えたら残りは近い方の
        // 境界に置いたまま仕上げに任せる (qap15: 超基底 2,317 本、基底の LU の fill が多く 1 本ごとの FTRAN が重い)。
        // 既定 1 では ex10 (内点法 16 秒、押し出し 25 秒) が間に合わず諦めていた。
        // 二段解法と同時に解いているとき (共有の下界がある) は、上限の役目 (止まらないこと) を同時実行の二段解法が果たすので
        // 上限をかけない (`ENOMOTO_T_XO_MEGIDDO_TIME_FACTOR_RACE`、既定 0 = 上限なし。頂点の修復の上限と同じ考え方)。
        // neos-5251015 (auto 16 スレッド): 内点法 9 秒の後の超基底 9.3 万本の押し出しに 123 秒かかり、上限 19 秒で諦めると
        // 二段解法も解けず結論なし。上限なしなら 134 秒で最適 (HiGHS 376 秒)。
        let in_race = race_like();
        // 試作 `ENOMOTO_XO_PUSH_RACE`: 押し出しを始めたことを、同時に二段解法を一から解く側に知らせる
        PUSH_SIGNAL.with(|p| {
            if let Some(sg) = p.borrow().as_ref() {
                sg.set(1);
            }
        });
        let mfac = if in_race {
            tunable!("ENOMOTO_T_XO_MEGIDDO_TIME_FACTOR_RACE", 0.0f64, f64)
        } else {
            tunable!("ENOMOTO_T_XO_MEGIDDO_TIME_FACTOR", 2.0f64, f64)
        };
        // 小さな問題で打ち切らないよう 1 秒の下駄をはかせる (第 32 回: 下駄なしでは Netlib が 1.05 倍遅かった)。
        let secs = if in_race && mfac <= 0.0 { 1e6 } else { mfac * ipm_secs + if mfac > 0.0 { 1.0 } else { 0.0 } };
        // 試作 `ENOMOTO_XO_PUSH_TRIAL` ([`push_trial_on`]): 壁時計の上限の代わりに、同じ形 (内点法の倍数 + 1 秒) を手間で数えた所で二段解法を試す
        let trial_opts = if push_trial_on() && !in_race && !xo.vertex_only && mfac > 0.0 { PUSH_TRIAL_OPTS.with(|p| p.get()) } else { None };
        let secs = if trial_opts.is_some() || (XO_EXPLICIT.with(|e| e.get()) && explicit_full_on()) { 1e6 } else { secs };
        let mut trial_res: Option<SimplexResult> = None;
        let mut run_trial = |left: usize, used: f64, n_done: usize| -> bool {
            let Some((opts, _)) = trial_opts else { return false };
            let est = tunable!("ENOMOTO_T_XO_PUSH_TRIAL_CAP", 1.0f64, f64) * left as f64 * used / n_done.max(1) as f64;
            crate::phase_timing::mark("xo_push_trial_start");
            let tt = Instant::now();
            let w0 = crate::ticks::lp_work();
            let kinds = [crate::ticks::LP, crate::ticks::LPIT, crate::ticks::LU, crate::ticks::LUM];
            let k0 = kinds.map(crate::ticks::raw_one);
            // 押し出しの間だけの稠密切替の条件は、試しの二段解法には使わない
            let (r, hit) = sparse_lu::without_dense_switch_override(|| crate::cancel::with_lp_work_cap(est, || super::solve_simplex_block(std, &opts)));
            crate::phase_timing::mark("xo_push_trial_end");
            let ok = r.status != Status::NotSolved;
            if debug {
                eprintln!(
                    "CROSSOVER push trial: {left} superbasics left after {n_done} (work {used:.3e}); two-phase simplex with work {est:.3e}: {:?} (used {:.3e}, cap reached {hit}, {:.2}s; counts lp/lpit/lu/lum {:?})",
                    r.status,
                    crate::ticks::lp_work() - w0,
                    tt.elapsed().as_secs_f64(),
                    std::array::from_fn::<u64, 4, _>(|i| crate::ticks::raw_one(kinds[i]) - k0[i])
                );
            }
            if ok {
                trial_res = Some(r);
            }
            ok
        };
        if let (Some((_, ipm0)), true) = (trial_opts, debug) {
            eprintln!("CROSSOVER push trial: interior-point work {:.3e} for {ipm_secs:.2}s", crate::ticks::ipm_diag_weighted(ipm0));
        }
        let mut trial = trial_opts.map(|(_, ipm0)| PushTrial { start: mfac * crate::ticks::ipm_diag_weighted(ipm0) + tunable!("ENOMOTO_T_XO_PUSH_TRIAL_BASE", 1e9f64, f64), run: &mut run_trial });
        let t_push = Instant::now();
        let deadline = t_push + std::time::Duration::from_secs_f64(secs.clamp(0.0, 1e6));
        // 押し出しの間の再分解は、LU が密になった基底で稠密切替を早めに使う (行数 2000 以上・直前の LU が 1 行 16 要素以上・
        // 密度 0.1。qap15 で押し出しが 1,000 秒超 → 6 秒。二段解法全体に広げると maros-r7 が 25% 遅くなったのでここだけ。
        // `ENOMOTO_T_XO_MEGIDDO_DENSE=0` で使わない)。
        let ms = if tunable!("ENOMOTO_T_XO_MEGIDDO_DENSE", 1u8, u8) != 0 {
            sparse_lu::with_dense_switch_override((2000, 16, 0.1), || megiddo_push(std, &x, &leftover, &mut basis, &mut basis_pos, &mut nb_status, lu, deadline, trial.as_mut()))
        } else {
            megiddo_push(std, &x, &leftover, &mut basis, &mut basis_pos, &mut nb_status, lu, deadline, trial.as_mut())
        };
        if let Some(r) = trial_res {
            crate::phase_timing::mark("xo_push_trial_simplex_won");
            return Some(r);
        }
        // 押し出しの途中で基底が特異になったら、時間切れと同じく諦めた印を立てる (`ENOMOTO_T_XO_SINGULAR_GIVEUP`、既定 1):
        // 双対化した経路の失敗の後に元の問題で内点法をやり直しても、押し出しは同じ超基底の数を相手に時間切れで諦める
        // (ex10: 双対化の点で特異 → 元の問題の内点法 19 秒 + 押し出し 20 秒で諦める。その間、同時実行の二段解法と
        // 計算資源を取り合う: auto 16 スレッド 112 秒、やり直さなければ 103 秒)。
        let Some(ms) = ms else {
            crate::phase_timing::mark("xo_megiddo_singular");
            note_why("the basis became singular during the crossover push");
            if tunable!("ENOMOTO_T_XO_SINGULAR_GIVEUP", 1u8, u8) != 0 {
                XO_GAVE_UP.with(|g| g.set(true));
            }
            if debug {
                eprintln!("CROSSOVER megiddo: the basis became singular during the push; giving up the crossover");
            }
            return None;
        };
        crate::mip::dyncount_pre::wall(crate::mip::dyncount_pre::K::XO_PUSH_WALL, t_push, Some(deadline), ms.timed_out > 0);
        lu = ms.lu;
        crate::phase_timing::record("xo_megiddo_pivots", ms.pivots as f64);
        crate::phase_timing::record("xo_megiddo_bound", ms.to_bound as f64);
        crate::phase_timing::record("xo_megiddo_unresolved", ms.unresolved as f64);
        crate::phase_timing::mark("megiddo_end");
        crate::ticks::debug_line("megiddo_end");
        // 時間切れで押し出せなかった超基底が多ければ、クロスオーバーを諦めて二段解法で解き直す
        // (`ENOMOTO_T_XO_MEGIDDO_GIVEUP`、既定 100、0 で諦めない)。境界に置いた列が基底解を大きく動かし (ex10 を双対化せずに
        // 解いたとき: 残り 330 本で主実行不能 3.3 万)、そこからの修復・仕上げは二段解法を一から解くより遅い (600 秒で終わらない)。
        let giveup = tunable!("ENOMOTO_T_XO_MEGIDDO_GIVEUP", 100usize, usize);
        if giveup > 0 && ms.timed_out >= giveup && !push_finish_on() {
            crate::phase_timing::record("xo_megiddo_timed_out", ms.timed_out as f64);
            note_why("the crossover push reached its time limit");
            XO_GAVE_UP.with(|g| g.set(true));
            if debug {
                eprintln!("CROSSOVER megiddo: {} superbasics left at the deadline; giving up the crossover", ms.timed_out);
            }
            return None;
        }
        if ms.timed_out > 0 {
            // 試作 `ENOMOTO_XO_PUSH_FINISH` で諦めずに仕上げに進んだ (または諦める本数に届かなかった) 時間切れの本数
            crate::phase_timing::record("xo_megiddo_timed_out_kept", ms.timed_out as f64);
        }
        if debug {
            eprintln!(
                "CROSSOVER megiddo pivots={} to_bound={} unresolved={} t={:.3}s",
                ms.pivots,
                ms.to_bound,
                ms.unresolved,
                t0.elapsed().as_secs_f64()
            );
        }
        if crate::cancel::is_cancelled() {
            return None;
        }
    }
    if env_str!("ENOMOTO_DEBUG_XO_DUALCOUNT").is_some() {
        debug_dual_count("after", std, &y, &basis, &basis_pos, &nb_status, &lu, None);
    }
    // 収束しなかった内点法の点から作った頂点で、主実行不能が修復の対象 (`ENOMOTO_T_XO_REPAIR_MAX`) を超えるなら、クロスオーバーを
    // 諦めて二段解法に任せる (`ENOMOTO_T_XO_UNCONVERGED_GIVEUP`、既定 1)。pilot.we: 内点法はギャップ 2.2e4 で止まり、押し出しの
    // 頂点は主実行不能 300 (最大 1.35e11) で、修復できずに仕上げに回ると 0.26 秒 (二段解法を一から解けば 0.14 秒。押し出しの
    // ピボットの照合を入れる前は、押し出しの途中で基底が特異になって諦めていた)。
    if ipm_unconverged && !xo.vertex_only && tunable!("ENOMOTO_T_XO_UNCONVERGED_GIVEUP", 1u8, u8) != 0 {
        let np = vertex_primal_infeasible_count(std, &basis_pos, &nb_status, &lu);
        if np > tunable!("ENOMOTO_T_XO_REPAIR_MAX", (m / 50).max(20), usize) {
            crate::phase_timing::record("xo_unconverged_giveup", np as f64);
            note_why("the interior-point method did not converge (the vertex from its best point is far from feasible)");
            XO_GAVE_UP.with(|g| g.set(true));
            if debug {
                eprintln!("CROSSOVER vertex from an unconverged interior point has {np} primal infeasibilities; giving up the crossover");
            }
            return None;
        }
    }
    if xo.vertex_only {
        let xv = vertex_solution(std, &basis_pos, &nb_status, &lu);
        XO_VERTEX.with(|v| *v.borrow_mut() = Some((basis.clone(), xv)));
        return None;
    }
    // Megiddo 式の押し出しの後の基底解 (主実行可能な頂点) の目的値が、内点法の双対 `y` による弱双対の下界
    // `L(y) = b·y + Σ_j min_{l_j<=x_j<=u_j} (c - A^T y)_j x_j` から相対 `ENOMOTO_T_XO_ACCEPT_GAP` 以内なら、この頂点を
    // 最適解として返す (仕上げで最適な基底を探さない。qap15 は頂点の目的値が最適値と一致し、残りは退化した双対実行不能
    // だけだった)。
    // 双対の記録が要求されているとき (双対化した問題、[`solve_ipm_crossover_dualized`]) は使わない: 元の解は仕上げの
    // 単体法の最適基底の双対から戻すので、双対を記録しない近道で返すと、正しい頂点でも `Dualized::finish` が捨てて
    // 元の (行数の多い) 問題を解き直していた (rmine15・graph40-40 で正規方程式の因子が数十 GB になり落ちた)。
    // 頂点の基底は双対実行可能とは限らず、修復は費用をずらした問題を解くので、どちらの双対も記録には使えない。
    let mut repaired_start: Option<(Vec<usize>, Vec<i8>)> = None;
    if df_start.is_some() && vertex_solution(std, &basis_pos, &nb_status, &lu).is_none() {
        let (b, bp, nb, sup) = df_start.take().unwrap();
        if debug {
            eprintln!("CROSSOVER dual first: the vertex is primal infeasible t={:.3}s", t0.elapsed().as_secs_f64());
        }
        if let Some(q) = dual_first(std, &x, &y, &|j| ps[j] != PStat::Basic, b, bp, nb, sup) {
            (basis, basis_pos, nb_status, lu) = q;
            df_done = true;
        }
        crate::phase_timing::mark("dual_first_end");
        if crate::cancel::is_cancelled() {
            return None;
        }
    }
    // 試作 `ENOMOTO_XO_MIP_REPAIR=1` (既定では使わない。analysis/rootlp_ipm_fail_20261105.md): 双対の記録が要求されているとき (MIP の根の
    // LP) も頂点の修復だけは行い、修復した基底を仕上げの出発点にする (受け入れの近道は使わない。双対は仕上げの単体法が記録する)。
    // momentum1 の根の LP: LP 単独の入口では修復した基底からの仕上げで解ける (14.7 秒) が、MIP では修復が飛ばされ、主実行不能の
    // 頂点から仕上げて主単体法が発散していた。
    if let (Some(yi), true) = (&y_ipm, super::slope_intercept_dual::duals_requested() && env_str!("ENOMOTO_XO_MIP_REPAIR").is_some_and(|v| v != "0")) {
        if tunable!("ENOMOTO_T_XO_REPAIR", 1u8, u8) != 0 && vertex_solution(std, &basis_pos, &nb_status, &lu).is_none() {
            let rfac = if race_like() {
                tunable!("ENOMOTO_T_XO_REPAIR_TIME_FACTOR_RACE", 0.0f64, f64)
            } else {
                tunable!("ENOMOTO_T_XO_REPAIR_TIME_FACTOR", 2.0f64, f64)
            };
            let repair_deadline = (rfac > 0.0).then(|| Instant::now() + std::time::Duration::from_secs_f64((rfac * t0.elapsed().as_secs_f64()).clamp(10.0, 1e6)));
            // 受け入れの判定を通らないよう accept_gap に負を渡す (修復した基底を必ず返させる)
            if let Err(Some(rb)) = repair_vertex(std, yi, &basis, &basis_pos, &nb_status, &lu, -1.0, repair_deadline, debug) {
                crate::phase_timing::mark("xo_mip_vertex_repaired");
                repaired_start = Some(rb);
            }
        }
    }
    if let (Some(yi), false) = (&y_ipm, super::slope_intercept_dual::duals_requested()) {
        // 頂点が主実行不能 (少数) なら、費用をずらして基底を双対実行可能にしてから双対単体法で主実行不能だけを直し、
        // 直した頂点を元の費用で判定する (`ENOMOTO_T_XO_REPAIR`、既定 1 は第 61 回の比較で決めた。[`repair_vertex`])。
        if accept_gap > 0.0 && tunable!("ENOMOTO_T_XO_REPAIR", 1u8, u8) != 0 && vertex_solution(std, &basis_pos, &nb_status, &lu).is_none() {
            // 修復の時間の上限: ここまでのクロスオーバー (内点法を含む) の時間の `ENOMOTO_T_XO_REPAIR_TIME_FACTOR` 倍 (既定 2、
            // 0 で上限なし)、10 秒以上。超えたら修復をやめて仕上げに進む (cont11: 内点法の点のわずかな違いで修復が 18 秒から
            // 600 秒超に延びた)。
            // 二段解法と同時に解いているとき (共有の下界がある: `RootSolver::Auto` の同時実行) は、修復が長引いても二段解法が
            // 先に結論を出すので上限は要らない。打ち切ると修復した基底からの仕上げに進み、修復を続けるより遅いことがある
            // (irish-electricity、auto 16 スレッド: 修復 16.6 秒が上限 約 15 秒を超え、仕上げ 150 秒超で二段解法に負けた。
            // 上限なしなら 29 秒)。同時実行での倍率は `ENOMOTO_T_XO_REPAIR_TIME_FACTOR_RACE` (既定 0 = 上限なし)。
            let rfac = if race_like() {
                tunable!("ENOMOTO_T_XO_REPAIR_TIME_FACTOR_RACE", 0.0f64, f64)
            } else {
                tunable!("ENOMOTO_T_XO_REPAIR_TIME_FACTOR", 2.0f64, f64)
            };
            let repair_deadline = (rfac > 0.0).then(|| Instant::now() + std::time::Duration::from_secs_f64((rfac * t0.elapsed().as_secs_f64()).clamp(10.0, 1e6)));
            match repair_vertex(std, yi, &basis, &basis_pos, &nb_status, &lu, accept_gap, repair_deadline, debug) {
                Ok(r) => {
                    crate::phase_timing::mark("xo_vertex_repaired");
                    return Some(r);
                }
                // 修復した基底 (主実行可能、ずらした費用で最適) は、ギャップが足りなくても仕上げの開始点にする
                // (`ENOMOTO_T_XO_REPAIR_REUSE`、既定 1。irish-electricity: 捨てて元の基底から仕上げると 1.2 万ピボット)。
                Err(Some(rb)) if tunable!("ENOMOTO_T_XO_REPAIR_REUSE", 1u8, u8) != 0 => repaired_start = Some(rb),
                Err(_) => {}
            }
        }
        if let Some(xv) = vertex_solution(std, &basis_pos, &nb_status, &lu) {
            let obj: f64 = (0..n).map(|j| std.c[j] * xv[j]).sum();
            let lbv = lagrangian_lower_bound(std, yi);
            let mut gap = (obj - lbv) / (1.0 + std.obj_size(obj));
            crate::phase_timing::record("xo_vertex_gap", gap);
            if debug {
                eprintln!("CROSSOVER vertex obj={obj:.12e} L(y_ipm)={lbv:.12e} rel gap={gap:.3e}");
                eprintln!("CROSSOVER vertex gap breakdown y_ipm (interior basic, degenerate basic, nonbasic): {:?}", vertex_gap_breakdown(std, yi, &xv, &basis_pos));
            }
            // y_ipm では足りないとき、下界を測り直す (下界 `L` はどの y・どの「実行可能領域を含む箱」でも成り立つので、
            // 判定は厳密なまま)。頂点の目的値と L の差は変数ごとの `d_j x_j − min(d_j l_j, d_j u_j)` の和で、上下限の間に
            // ある変数は d_j が 0 でない限り `|d_j| ×` 境界までの距離だけ効く (箱の広い fome13 で y_ipm の小さな d_j が積み上がる)。
            // - `ENOMOTO_T_XO_ACCEPT_YFIX` (既定 1、第 59 回の比較で決めた。0 で行わない): 頂点で上下限の間にある (退化していない) 基底変数の被約費用を 0 にする
            //   ように y を補正する: `Bᵀ Δ = ρ` (ρ は、そのような基底変数の行で `d_j(y_ipm)`、退化した基底の行で 0)、
            //   `y' = y_ipm + θ Δ`。
            // - 試験用 `ENOMOTO_T_XO_ACCEPT_IMPLIED=1`: 上下限が無限の変数に、行 `Ax = b` から導いた有限の範囲を与えて
            //   下界を測る (Neumaier–Shcherbina の安全な下界の考え方。無限の側の d の符号違いで L = −∞ になるのを防ぐ)。
            //   このときは基底の双対 y_B も試す。
            let yfix = tunable!("ENOMOTO_T_XO_ACCEPT_YFIX", 1u8, u8) != 0;
            let implied = tunable!("ENOMOTO_T_XO_ACCEPT_IMPLIED", 0u8, u8) != 0;
            // - 試験用 `ENOMOTO_T_XO_ACCEPT_PROJ=1`: 最適面への射影 (Mehrotra–Ye)。内点法の点から上下限の間にあると推定した
            //   変数と、頂点で上下限の間にある基底変数の集合 S について、`A_Sᵀ (y_ipm + Δ) = c_S` を満たす最小ノルムの Δ
            //   (`Δ = A_S w`、`(A_Sᵀ A_S + εI) w = d_S`) で y を射影する。
            if accept_gap > 0.0 && gap > accept_gap && (yfix || implied || x_ipm_saved.is_some() || tunable!("ENOMOTO_T_XO_ACCEPT_YB", crate::params::crossover::ACCEPT_YB, u8) != 0) {
                let bnds = implied.then(|| implied_bounds(std, 3));
                let (lbs, ubs): (&[f64], &[f64]) = match &bnds {
                    Some((l, u)) => (l, u),
                    None => (&std.lb, &std.ub),
                };
                let try_y = |name: &str, y: &[f64], gap: &mut f64| {
                    let l = lagrangian_lower_bound_with(std, y, lbs, ubs);
                    let g = (obj - l) / (1.0 + std.obj_size(obj));
                    if debug {
                        eprintln!("CROSSOVER vertex L({name})={l:.12e} rel gap={g:.3e}");
                    }
                    if g < *gap {
                        *gap = g;
                    }
                };
                if implied {
                    try_y("y_ipm, implied bounds", yi, &mut gap);
                }
                let mut scratch = vec![0.0; m];
                if yfix && gap > accept_gap {
                    let dy = yfix_delta(std, yi, &xv, &basis, &lu);
                    let mut yt = vec![0.0; m];
                    for th in [1.0, 0.5, 0.1] {
                        for i in 0..m {
                            yt[i] = yi[i] + th * dy[i];
                        }
                        try_y(&format!("y_ipm + {th} dy"), &yt, &mut gap);
                        if debug && th == 1.0 {
                            eprintln!("CROSSOVER vertex gap breakdown y_fix: {:?}", vertex_gap_breakdown(std, &yt, &xv, &basis_pos));
                        }
                        if gap <= accept_gap {
                            break;
                        }
                    }
                }
                if let (Some(xi), true) = (&x_ipm_saved, gap > accept_gap) {
                    if let Some(dy) = dual_face_projection(std, yi, xi, &xv, &basis_pos, debug) {
                        let mut yt = vec![0.0; m];
                        for th in [1.0, 0.5] {
                            for i in 0..m {
                                yt[i] = yi[i] + th * dy[i];
                            }
                            try_y(&format!("y_ipm + {th} projection"), &yt, &mut gap);
                            if debug && th == 1.0 {
                                eprintln!("CROSSOVER vertex gap breakdown y_proj: {:?}", vertex_gap_breakdown(std, &yt, &xv, &basis_pos));
                            }
                            if gap <= accept_gap {
                                break;
                            }
                        }
                    }
                }
                // 頂点の基底の双対 y_B (`B^T y = c_B`) でも測る (`ENOMOTO_T_XO_ACCEPT_YB`、既定 1、0 で試験用の `IMPLIED` のときだけ)。
                // 基底が双対実行可能なら L(y_B) は頂点の目的値そのもので、最適な基底をそのまま受理できる。内点法が同時実行の
                // 二段解法の下界で早く打ち切られた (neos-5251015: 4 反復) ときは y_ipm の下界が粗く (判定ギャップ 286)、最適な基底でも
                // 受理されずに双対の押し出しに進み、それが基底を崩して仕上げが 900 秒で終わらないことがあった。
                if (implied || tunable!("ENOMOTO_T_XO_ACCEPT_YB", crate::params::crossover::ACCEPT_YB, u8) != 0) && gap > accept_gap {
                    let cb: Vec<f64> = basis.iter().map(|&j| std.c[j]).collect();
                    let mut yb = vec![0.0; m];
                    lu.solve_transpose_into(&cb, &mut scratch, &mut yb);
                    try_y(if implied { "y_B, implied bounds" } else { "y_B" }, &yb, &mut gap);
                }
                crate::phase_timing::record("xo_vertex_gap_fix", gap);
            }
            // ギャップが -accept_gap より小さい (頂点の目的値が正しい下界を下回る) なら、頂点は許容の範囲を超えて実行不能
            // なので採用しない (目的値の誤った解を返さない)。
            if accept_gap > 0.0 && gap <= accept_gap && gap >= -accept_gap {
                crate::phase_timing::mark("xo_vertex_accepted");
                let n_orig = n - m;
                return Some(SimplexResult { status: Status::Optimal, x: Some(xv[..n_orig].to_vec()) });
            }
        }
    }
    crate::phase_timing::record("xo_basic_after_detect", st.basic_after_detect as f64);
    // 仕上げ前の基底の主・双対実行不能の数を記録する (`ENOMOTO_T_XO_QUALITY=1`、計測用)。
    if debug || tunable!("ENOMOTO_T_XO_QUALITY", 0u8, u8) != 0 {
        if debug {
            eprintln!("CROSSOVER stats {st:?}");
        }
        // 仕上げ前の基底の主・双対実行不能の数と最大値。
        let mut xb = vec![0.0; m];
        let mut rhs_b = std.b.clone();
        for j in 0..n {
            if let Some(stv) = nb_status[j] {
                let v = match stv {
                    NbStatus::Lower => std.lb[j],
                    NbStatus::Upper => std.ub[j],
                    NbStatus::Zero => 0.0,
                };
                for &(i, a) in col(std, j) {
                    rhs_b[i] -= a * v;
                }
            }
        }
        let mut scratch = vec![0.0; m];
        lu.solve_into(&rhs_b, &mut scratch, &mut xb);
        let (mut np, mut mp) = (0usize, 0.0f64);
        for (k, &j) in basis.iter().enumerate() {
            let viol = (std.lb[j] - xb[k]).max(xb[k] - std.ub[j]);
            if viol > 1e-9 {
                np += 1;
                mp = mp.max(viol);
            }
        }
        let cb: Vec<f64> = basis.iter().map(|&j| std.c[j]).collect();
        let mut yb = vec![0.0; m];
        lu.solve_transpose_into(&cb, &mut scratch, &mut yb);
        let (mut nd, mut md) = (0usize, 0.0f64);
        for j in 0..n {
            if std.lb[j] == std.ub[j] {
                continue;
            }
            let d = std.c[j] - sparse_dot_dense(col(std, j), &yb);
            let viol = match nb_status[j] {
                Some(NbStatus::Lower) => -d,
                Some(NbStatus::Upper) => d,
                Some(NbStatus::Zero) => d.abs(),
                None => 0.0,
            };
            if viol > 1e-9 {
                nd += 1;
                md = md.max(viol);
            }
        }
        // 違反を行の大きさ (基底解での `Σ_j |a_ij x_j|`) に対する比で測る (スラックの列なら、その行の大きさ)。
        {
            let mut x_full = vec![0.0; n];
            for j in 0..n {
                x_full[j] = match nb_status[j] {
                    Some(NbStatus::Lower) => std.lb[j],
                    Some(NbStatus::Upper) => std.ub[j],
                    Some(NbStatus::Zero) => 0.0,
                    None => 0.0,
                };
            }
            for (k, &j) in basis.iter().enumerate() {
                x_full[j] = xb[k];
            }
            let mut act = vec![0.0f64; m];
            for j in 0..n {
                for &(i, a) in col(std, j) {
                    act[i] += (a * x_full[j]).abs();
                }
            }
            let (mut worst_rel, mut n_rel) = (0.0f64, 0usize);
            for (k, &j) in basis.iter().enumerate() {
                let viol = (std.lb[j] - xb[k]).max(xb[k] - std.ub[j]);
                if viol > 1e-9 {
                    let scale = col(std, j).iter().map(|&(i, _)| act[i]).fold(1.0 + xb[k].abs(), f64::max);
                    let rel = viol / scale;
                    worst_rel = worst_rel.max(rel);
                    n_rel += (rel > 1e-9) as usize;
                }
            }
            if debug {
                eprintln!("CROSSOVER basis quality: primal violations relative to row size: max {worst_rel:.2e}, #>1e-9: {n_rel}");
            }
        }
        crate::phase_timing::record("xo_primal_infeas", np as f64);
        crate::phase_timing::record("xo_dual_infeas", nd as f64);
        if debug {
            eprintln!("CROSSOVER basis quality: primal_infeas={np} (max {mp:.2e}) dual_infeas={nd} (max {md:.2e})");
        }
    }
    // IPX 式の双対の押し出し (`ENOMOTO_T_XO_DUAL_MEGIDDO`、既定 1): 頂点をそのまま採れず、修復もできずに仕上げの単体法を
    // この基底から始めるとき、被約費用が 0 でない基底変数を消して基底を双対実行可能に近づける ([`megiddo_dual_push`])。
    // 時間の上限は主の押し出しと同じ。頂点を採る問題 (Netlib・Kennington の多く) で先に押し出すと、その分だけ遅かった
    // (ken-18 5.4 → 6.3 秒)。双対化した問題 (双対 LP のままクロスオーバー) は頂点の判定を使わないので必ずここに来る
    // (ex10: 押し出し 14,618 本で主・双対とも実行可能になり、仕上げ 0.9 秒)。
    // 頂点が主実行可能なときだけ (押し出しは主の値を変えないので、仕上げは主単体法で済む見込み。主実行不能な頂点
    // (pilot.we: 押し出せなかった超基底 2 本) では押し出しても仕上げが速くならなかった)。
    if let (Some((b, bp, nb, sup)), true) = (df_start.take(), repaired_start.is_none()) {
        if debug {
            eprintln!("CROSSOVER dual first: the vertex was not accepted t={:.3}s", t0.elapsed().as_secs_f64());
        }
        if let Some(q) = dual_first(std, &x, &y, &|j| ps[j] != PStat::Basic, b, bp, nb, sup) {
            (basis, basis_pos, nb_status, lu) = q;
            df_done = true;
        }
        crate::phase_timing::mark("dual_first_end");
        if crate::cancel::is_cancelled() {
            return None;
        }
    }
    if repaired_start.is_none()
        && !df_done
        && tunable!("ENOMOTO_T_XO_CLEANUP_MAIN", 1u8, u8) != 0
        && tunable!("ENOMOTO_T_XO_DUAL_MEGIDDO", 1u8, u8) != 0
        && vertex_solution(std, &basis_pos, &nb_status, &lu).is_some()
    {
        let mfac = tunable!("ENOMOTO_T_XO_MEGIDDO_TIME_FACTOR", 1.0f64, f64);
        // 試作 `ENOMOTO_XO_DUAL_MEGIDDO_RACE_NOLIMIT=1` (既定では使わない。analysis/rootlp_ipm_fail_20261105.md): 二段解法と同時に解いている
        // とき (共有の下界がある) は、主の押し出し (`ENOMOTO_T_XO_MEGIDDO_TIME_FACTOR_RACE`) と同じく上限をかけない。opm2-z10-s4 の根の LP:
        // 上限 (内点法 13.5 秒の 1 倍 + 1 秒) で候補 12.3 万列のうち 10.6 万列を残し、双対実行不能 1,593 列から仕上げの主単体法が停滞して頂点なし。
        // 上限なしなら押し出し 88 秒で仕上げ 0 反復。
        // 1 スレッドの交互 (`ENOMOTO_LP_ALT1T`) も上限をかけない (壁時計は相手の番の時間まで数え、走りごとに道筋が変わる)
        let no_limit = crate::cancel::alt_on() || (crate::cancel::bound().is_some() && env_str!("ENOMOTO_XO_DUAL_MEGIDDO_RACE_NOLIMIT").is_some_and(|v| v != "0"));
        let secs = if no_limit { 1e6 } else { (mfac * ipm_secs + if mfac > 0.0 { 1.0 } else { 0.0 }).clamp(0.0, 1e6) };
        let deadline = Instant::now() + std::time::Duration::from_secs_f64(secs);
        let t_push = Instant::now();
        let mut yd = y.clone();
        let dp = megiddo_dual_push(std, &mut yd, &mut basis, &mut basis_pos, &mut nb_status, lu, deadline)?;
        crate::mip::dyncount_pre::wall(crate::mip::dyncount_pre::K::XO_DUAL_WALL, t_push, Some(deadline), dp.skipped > 0 && Instant::now() > deadline);
        lu = dp.lu;
        crate::phase_timing::record("xo_dual_megiddo_pushed", dp.pushed as f64);
        crate::phase_timing::record("xo_dual_megiddo_pivots", dp.pivots as f64);
        crate::phase_timing::record("xo_dual_megiddo_skipped", dp.skipped as f64);
        crate::phase_timing::mark("dual_megiddo_end");
        if crate::cancel::is_cancelled() {
            return None;
        }
    }
    // 仕上げは polish ではなく二段解法の主ループ (DSE・BFRT・超疎の経路) で行う (既定、第 13 回の比較。`ENOMOTO_T_XO_CLEANUP_MAIN=0` で polish)
    // でこの基底から始める (内点法の解が強く退化していて、基底の多くをスラックで埋めた問題: ns1688926)。
    let mut final_basis_pos: Option<Vec<Option<usize>>> = None;
    xo_stamp(1);
    let res = if tunable!("ENOMOTO_T_XO_CLEANUP_MAIN", 1u8, u8) != 0 {
        drop(lu);
        // 呼び出し側 (双対化した問題) が双対の記録を要求しているなら、それを取り出したり要求を消したりしない
        // (`Dualized::finish` が使う)。最終の基底は覗くだけにする。
        let outer = super::slope_intercept_dual::duals_requested();
        let want_basis = debug || detect_eval || xo.given_point.is_some();
        if want_basis && !outer {
            super::slope_intercept_dual::request_duals(true);
        }
        let start = match repaired_start.take() {
            Some((rb, hint)) => {
                if debug {
                    eprintln!("CROSSOVER cleanup from the repaired basis");
                }
                super::slope_intercept_dual::set_warm_nb(Some(hint));
                rb
            }
            None => {
                // `ENOMOTO_XO_MIP_CLEANUP_HINT` (既定 1、2026-11-22 から。`=0` で以前の形。analysis/rootlp_ipm_fail_20261105.md・analysis/shelved_20261122): 双対の記録が要求されている
                // とき (MIP の根の LP の競争・解き直し) に限って、仕上げにも非基底の向きを渡す (`ENOMOTO_T_XO_CLEANUP_HINT` のビット 2 と
                // 同じ。LP 単独 (irish-electricity) では仕上げが遅くなったので、MIP の根の LP だけに絞る)。向きなしでは押し出しで得た主・双対
                // 実行可能な基底からでも非基底の列を被約費用の符号で置き直し、主実行不能 1.7 万〜3.3 万本から解き直していた
                // (cryptanalysiskb128n5obj16・physiciansched6-2・chromaticindex512-7 など)。
                if XO_NO_CLEANUP_HINT.with(|f| f.get()) {
                    // 尺度をそろえた写しで解いていて係数の幅が極端に大きい (`ENOMOTO_XO_MIP_SCALE`): 仕上げに向きを渡さない
                    // (momentum1: 渡すと仕上げが 1.5 → 15.5 秒)
                } else if outer && env_def!("ENOMOTO_XO_MIP_CLEANUP_HINT", "1").is_some() && mip_cleanup_hint_size_ok(std) {
                    set_cleanup_hint(&nb_status, 0);
                } else {
                    set_cleanup_hint(&nb_status, 2);
                }
                basis.clone()
            }
        };
        let r = super::slope_intercept_dual::solve_slope_intercept_dual_from_basis(std, &Default::default(), start);
        super::slope_intercept_dual::set_warm_nb(None);
        if want_basis {
            if outer {
                final_basis_pos = super::slope_intercept_dual::last_duals_basis();
            } else {
                final_basis_pos = super::slope_intercept_dual::take_duals().map(|(_, bp)| bp);
                super::slope_intercept_dual::request_duals(false);
            }
        }
        r
    } else {
        polish_with_true_bounds(std, &mut basis, &mut basis_pos, &mut nb_status, lu, None)
    };
    crate::phase_timing::mark("cleanup_end");
    xo_stamp(2);
    if xo.given_point.is_some() {
        GIVEN_LAST_BASIS.with(|b| *b.borrow_mut() = final_basis_pos.clone());
    }
    if detect_eval {
        if let (Some(bp), Some(xr)) = (&final_basis_pos, res.as_ref().and_then(|r| r.x.as_ref())) {
            record_detect_eval(std, bp, xr, &eval_cls);
        }
    }
    if debug {
        eprintln!("CROSSOVER cleanup status={:?} total t={:.3}s", res.as_ref().map(|r| r.status.clone()), t0.elapsed().as_secs_f64());
        // 仕上げの解 (構造変数だけ) の前処理後の問題での実行可能性: 各行のスラックを `b - A x` から求め、
        // その境界の違反 (行の違反) と構造変数の境界の違反を見る。
        if let Some(xr) = res.as_ref().and_then(|r| r.x.as_ref()) {
            let ns = n - m;
            let mut act = vec![0.0; m];
            let (mut cviol, mut nc) = (0.0f64, 0usize);
            for j in 0..ns.min(xr.len()) {
                for &(i, a) in col(std, j) {
                    act[i] += a * xr[j];
                }
                let v = (std.lb[j] - xr[j]).max(xr[j] - std.ub[j]);
                nc += (v > 1e-9) as usize;
                cviol = cviol.max(v);
            }
            let (mut rviol, mut nr) = (0.0f64, 0usize);
            for i in 0..m {
                let k = ns + i;
                let Some(&(_, a)) = col(std, k).first() else { continue };
                let sv = (std.b[i] - act[i]) / a;
                let v = (std.lb[k] - sv).max(sv - std.ub[k]);
                nr += (v > 1e-9) as usize;
                rviol = rviol.max(v);
            }
            eprintln!(
                "CROSSOVER final x (presolved): len={} n_struct={ns} row viol max={rviol:.3e} (#>1e-9: {nr}) col viol max={cviol:.3e} (#>1e-9: {nc})",
                xr.len()
            );
            // 最後の基底で x_B を解き直す (非基底は返した値、非基底のスラックは近い方の境界)。反復改良つき。
            if let Some(bp) = &final_basis_pos {
                if let Some(lu) = super::basis_kernel::factorize_basis(std, bp, None) {
                    let mut z = vec![0.0; n];
                    for j in 0..ns {
                        z[j] = xr[j];
                    }
                    for i in 0..m {
                        let k = ns + i;
                        let a = col(std, k).first().map_or(1.0, |e| e.1);
                        let sv = (std.b[i] - act[i]) / a;
                        z[k] = if bp[k].is_some() { sv } else if (sv - std.lb[k]).abs() <= (sv - std.ub[k]).abs() { std.lb[k] } else { std.ub[k] };
                    }
                    let mut basic = vec![usize::MAX; m];
                    for j in 0..n {
                        if let Some(p) = bp[j] {
                            basic[p] = j;
                        }
                    }
                    // 非基底の構造列が境界から離れていないか。
                    let nb_off = (0..ns).filter(|&j| bp[j].is_none() && xr[j] != std.lb[j] && xr[j] != std.ub[j]).count();
                    let mut rhs = std.b.clone();
                    for j in 0..n {
                        if bp[j].is_none() && z[j] != 0.0 {
                            for &(i, a) in col(std, j) {
                                rhs[i] -= a * z[j];
                            }
                        }
                    }
                    let mut scratch = vec![0.0; m];
                    let mut xb = vec![0.0; m];
                    lu.solve_into(&rhs, &mut scratch, &mut xb);
                    let report = |tag: &str, xb: &[f64]| {
                        let mut r = rhs.clone();
                        for p in 0..m {
                            for &(i, a) in col(std, basic[p]) {
                                r[i] -= a * xb[p];
                            }
                        }
                        let res = r.iter().fold(0.0f64, |a, v| a.max(v.abs()));
                        let (mut bv, mut nv) = (0.0f64, 0usize);
                        let mut diff = 0.0f64;
                        for p in 0..m {
                            let j = basic[p];
                            let v = (std.lb[j] - xb[p]).max(xb[p] - std.ub[j]);
                            nv += (v > 1e-9) as usize;
                            bv = bv.max(v);
                            diff = diff.max((xb[p] - z[j]).abs());
                        }
                        let mut obj = 0.0;
                        for j in 0..n {
                            obj += std.c[j] * if let Some(p) = bp[j] { xb[p] } else { z[j] };
                        }
                        eprintln!("CROSSOVER final basis {tag}: |rhs - B x_B|={res:.3e} x_B bound viol max={bv:.3e} (#>1e-9: {nv}) max|x_B - returned|={diff:.3e} obj(presolved)={obj:.12e} nonbasic off-bound={nb_off}");
                        r
                    };
                    let mut r = report("LU", &xb);
                    for it in 0..3 {
                        let mut d = vec![0.0; m];
                        lu.solve_into(&r, &mut scratch, &mut d);
                        for p in 0..m {
                            xb[p] += d[p];
                        }
                        r = report(&format!("refine{it}"), &xb);
                    }
                }
            }
        }
    }
    res
}

/// CLP の Idiot クラッシュの後処理にならい、非基底と検出した構造列 (`ps`) を境界の値 (`x`) に固定して問題から除き、
/// 小さな問題で内点法の点 `(x0, y0)` からクロスオーバーを続け、その最後の基底を元の問題の基底として二段解法の主ループで
/// 仕上げ直す (固定が正しければ反復なしで終わる)。固定する列が構造列の `fix_frac` 未満、または小さな問題で失敗したら
/// `None` (呼び出し側は元の問題でそのまま続ける)。
#[allow(clippy::too_many_arguments)]
fn fix_and_resolve(std: &StdForm, ps: &[PStat], x: &[f64], x0: &[f64], y0: &[f64], ipm_secs: f64, fix_frac: f64, debug: bool) -> Option<SimplexResult> {
    let n = std.n_total;
    let m = std.n_rows;
    let n_orig = n - m;
    let nfix = (0..n_orig).filter(|&j| ps[j] != PStat::Basic).count();
    if nfix == 0 || (nfix as f64) < fix_frac * n_orig as f64 {
        return None;
    }
    let mut new_idx = vec![usize::MAX; n];
    let mut keep = Vec::with_capacity(n - nfix);
    for j in 0..n {
        if j >= n_orig || ps[j] == PStat::Basic {
            new_idx[j] = keep.len();
            keep.push(j);
        }
    }
    let nn = keep.len();
    let mut rows_r: Vec<Vec<(usize, f64)>> = Vec::with_capacity(m);
    let mut b_r = std.b.clone();
    for i in 0..m {
        let mut r = Vec::new();
        for &(j, v) in std.rows.row(i) {
            if new_idx[j] != usize::MAX {
                r.push((new_idx[j], v));
            } else {
                b_r[i] -= v * x[j];
            }
        }
        rows_r.push(r);
    }
    let (rows, cols) = super::freeze_std_matrices(&rows_r, nn);
    let rs = StdForm {
        n_total: nn,
        n_rows: m,
        c: keep.iter().map(|&j| std.c[j]).collect(),
        rows,
        cols,
        b: b_r,
        lb: keep.iter().map(|&j| std.lb[j]).collect(),
        ub: keep.iter().map(|&j| std.ub[j]).collect(),
        b_tol: Vec::new(),
        tags: None,
        off: {
            // 固定して除いた列の分は残りの定数に入れる
            let gone: f64 = (0..n_orig).filter(|&j| new_idx[j] == usize::MAX).map(|j| std.c[j] * x[j]).sum();
            super::ObjOffset { on: std.off.on, cols: Vec::new(), rest: std.off.total() + gone, split: std.off.split }
        },
    };
    let xr: Vec<f64> = keep.iter().map(|&j| x0[j]).collect();
    crate::phase_timing::record("xo_fix_cols", nfix as f64);
    if debug {
        eprintln!("CROSSOVER fix: {nfix} of {n_orig} structural columns fixed at bounds, reduced n={nn}");
    }
    GIVEN_LAST_BASIS.with(|b| *b.borrow_mut() = None);
    let inner = solve_ipm_crossover_with(&rs, &XoOptions { given_point: Some((&xr, y0, ipm_secs)), ..Default::default() });
    let bp = GIVEN_LAST_BASIS.with(|b| b.borrow_mut().take());
    crate::phase_timing::mark("xo_fix_inner_end");
    let (Some(r), Some(bp)) = (inner, bp) else { return None };
    if r.status != Status::Optimal {
        return None;
    }
    let mut basis = vec![usize::MAX; m];
    for (jr, p) in bp.iter().enumerate() {
        if let Some(p) = *p {
            basis[p] = keep[jr];
        }
    }
    if basis.iter().any(|&j| j == usize::MAX) {
        return None;
    }
    // 固定を外して元の問題で仕上げ直す。
    super::slope_intercept_dual::solve_slope_intercept_dual_from_basis(std, &Default::default(), basis)
}

/// 基底 (`basis_pos`、分解 `lu`) と非基底の状態 `nb_status` の基底解。基底変数が境界を `1e-9 (1 + |境界|)` より
/// 外れれば `None` (主実行可能でない)。
/// 基底解 (頂点) の主実行不能な基底変数の数 ([`vertex_solution`] と同じ許容誤差)。
fn vertex_primal_infeasible_count(std: &StdForm, basis_pos: &[Option<usize>], nb_status: &[Option<NbStatus>], lu: &sparse_lu::FtLu) -> usize {
    let n = std.n_total;
    let m = std.n_rows;
    let mut rhs = std.b.clone();
    for j in 0..n {
        if basis_pos[j].is_some() {
            continue;
        }
        let v = match nb_status[j] {
            Some(NbStatus::Lower) => std.lb[j],
            Some(NbStatus::Upper) => std.ub[j],
            _ => 0.0,
        };
        if v != 0.0 {
            for &(i, a) in col(std, j) {
                rhs[i] -= a * v;
            }
        }
    }
    let mut xb = vec![0.0; m];
    let mut scratch = vec![0.0; m];
    lu.solve_into(&rhs, &mut scratch, &mut xb);
    let ftol = tunable!("ENOMOTO_T_XO_VERTEX_FEAS_TOL", 1e-8f64, f64);
    (0..n)
        .filter(|&j| {
            basis_pos[j].is_some_and(|p| {
                let v = xb[p];
                let tl = ftol * (1.0 + std.lb[j].abs().min(1e12));
                let tu = ftol * (1.0 + std.ub[j].abs().min(1e12));
                !v.is_finite() || v < std.lb[j] - tl || v > std.ub[j] + tu
            })
        })
        .count()
}

fn vertex_solution(std: &StdForm, basis_pos: &[Option<usize>], nb_status: &[Option<NbStatus>], lu: &sparse_lu::FtLu) -> Option<Vec<f64>> {
    let n = std.n_total;
    let m = std.n_rows;
    let mut x = vec![0.0; n];
    let mut rhs = std.b.clone();
    for j in 0..n {
        if basis_pos[j].is_some() {
            continue;
        }
        let v = match nb_status[j] {
            Some(NbStatus::Lower) => std.lb[j],
            Some(NbStatus::Upper) => std.ub[j],
            _ => 0.0,
        };
        x[j] = v;
        if v != 0.0 {
            for &(i, a) in col(std, j) {
                rhs[i] -= a * v;
            }
        }
    }
    let mut xb = vec![0.0; m];
    let mut scratch = vec![0.0; m];
    lu.solve_into(&rhs, &mut scratch, &mut xb);
    // 主実行可能とみなす境界の違反 (`ENOMOTO_T_XO_VERTEX_FEAS_TOL`、既定 1e-8 は第 61 回の比較で決めた (pds-20 は違反 1.1e-9 の
    // 1 個で修復・仕上げに回っていた)、境界の大きさに比例)。
    let ftol = tunable!("ENOMOTO_T_XO_VERTEX_FEAS_TOL", 1e-8f64, f64);
    for j in 0..n {
        if let Some(p) = basis_pos[j] {
            let v = xb[p];
            let tl = ftol * (1.0 + std.lb[j].abs().min(1e12));
            let tu = ftol * (1.0 + std.ub[j].abs().min(1e12));
            if !v.is_finite() || v < std.lb[j] - tl || v > std.ub[j] + tu {
                return None;
            }
            x[j] = v.clamp(std.lb[j], std.ub[j]);
        }
    }
    Some(x)
}

/// 双対 `y` による弱双対の下界 `L(y) = b·y + Σ_j min_{l_j<=x_j<=u_j} (c - A^T y)_j x_j` (被約費用が無限の境界の向きに
/// 小さく (`1e-9 (1 + max|y|)` 以下) はみ出すのは 0 とみなす。それより大きければ `-inf`)。
/// 計測用: 頂点 `xv` の目的値と `L(y)` の差 (`Σ_j d_j x_j − min(d_j l_j, d_j u_j)`) を、上下限の間にある基底変数・
/// 境界にある (退化した) 基底変数・非基底変数に分けて返す (`ENOMOTO_DEBUG_CROSSOVER`)。
fn vertex_gap_breakdown(std: &StdForm, y: &[f64], xv: &[f64], basis_pos: &[Option<usize>]) -> [f64; 3] {
    let mut out = [0.0; 3];
    // 無限の境界の側の小さな d は [`lagrangian_lower_bound`] と同じく 0 とみなす。
    let tiny = 1e-9 * (1.0 + y.iter().fold(0.0f64, |a, v| a.max(v.abs())));
    for j in 0..std.n_total {
        let d = std.c[j] - sparse_dot_dense(col(std, j), y);
        let bound = if d > 0.0 { std.lb[j] } else { std.ub[j] };
        let t = if d == 0.0 { 0.0 } else if bound.is_finite() { d * (xv[j] - bound) } else if d.abs() <= tiny { 0.0 } else { f64::INFINITY };
        let v = xv[j];
        let tol = 1e-9 * (1.0 + v.abs());
        let k = match basis_pos[j] {
            Some(_) if v > std.lb[j] + tol && v < std.ub[j] - tol => 0,
            Some(_) => 1,
            None => 2,
        };
        out[k] += t;
    }
    out
}

fn lagrangian_lower_bound(std: &StdForm, y: &[f64]) -> f64 {
    lagrangian_lower_bound_with(std, y, &std.lb, &std.ub)
}

/// [`lagrangian_lower_bound`] を、実行可能領域 (`Ax = b` かつ元の上下限) を含む箱 `[lb, ub]` で測る。
fn lagrangian_lower_bound_with(std: &StdForm, y: &[f64], lbs: &[f64], ubs: &[f64]) -> f64 {
    let ymax = y.iter().fold(0.0f64, |a, v| a.max(v.abs()));
    let tiny = 1e-9 * (1.0 + ymax);
    let mut lb: f64 = std.b.iter().zip(y).map(|(b, y)| b * y).sum();
    for j in 0..std.n_total {
        let mut d = std.c[j];
        for &(i, a) in col(std, j) {
            d -= a * y[i];
        }
        if d > 0.0 {
            if lbs[j].is_finite() {
                lb += d * lbs[j];
            } else if d > tiny {
                return f64::NEG_INFINITY;
            }
        } else if d < 0.0 {
            if ubs[j].is_finite() {
                lb += d * ubs[j];
            } else if -d > tiny {
                return f64::NEG_INFINITY;
            }
        }
    }
    lb
}

/// 頂点の採用判定の y の補正量 Δ (`Bᵀ Δ = ρ`、ρ は頂点 `xv` で上下限の間にある基底変数の行で `d_j(y)`、他は 0)。
fn yfix_delta(std: &StdForm, y: &[f64], xv: &[f64], basis: &[usize], lu: &sparse_lu::FtLu) -> Vec<f64> {
    let m = std.n_rows;
    let mut rho = vec![0.0; m];
    for (k, &j) in basis.iter().enumerate() {
        let v = xv[j];
        let tol = 1e-9 * (1.0 + v.abs());
        if v > std.lb[j] + tol && v < std.ub[j] - tol {
            rho[k] = std.c[j] - sparse_dot_dense(col(std, j), y);
        }
    }
    let mut dy = vec![0.0; m];
    let mut scratch = vec![0.0; m];
    lu.solve_transpose_into(&rho, &mut scratch, &mut dy);
    dy
}

/// 主実行不能が少ない頂点を直す (`ENOMOTO_T_XO_REPAIR`): 基底の双対 `y_B` での被約費用の符号が非基底の位置と合わない
/// 列の費用をずらして基底を双対実行可能にし (仕上げの単体法が非基底を反対の境界へ置き換えて主実行不能を大量に作るのを
/// 防ぐ)、双対単体法で主実行不能だけを直す。直した頂点の元の費用での目的値が、`y_ipm` と補正した y による下界から
/// 相対 `accept_gap` 以内なら返す。主実行不能が `ENOMOTO_T_XO_REPAIR_MAX` (既定 m/50 と 20 の大きい方) を超えれば行わない。
#[allow(clippy::too_many_arguments)]
fn repair_vertex(
    std: &StdForm,
    yi: &[f64],
    basis: &[usize],
    basis_pos: &[Option<usize>],
    nb_status: &[Option<NbStatus>],
    lu: &sparse_lu::FtLu,
    accept_gap: f64,
    deadline: Option<Instant>,
    debug: bool,
) -> Result<SimplexResult, Option<(Vec<usize>, Vec<i8>)>> {
    let n = std.n_total;
    let m = std.n_rows;
    let n_orig = n - m;
    let t0 = std::time::Instant::now();
    // 頂点の値 (基底は丸めない) と主実行不能の数。
    let mut xv = vec![0.0; n];
    let mut rhs = std.b.clone();
    for j in 0..n {
        if basis_pos[j].is_some() {
            continue;
        }
        let v = match nb_status[j] {
            Some(NbStatus::Lower) => std.lb[j],
            Some(NbStatus::Upper) => std.ub[j],
            _ => 0.0,
        };
        xv[j] = v;
        if v != 0.0 {
            for &(i, a) in col(std, j) {
                rhs[i] -= a * v;
            }
        }
    }
    let mut xb = vec![0.0; m];
    let mut scratch = vec![0.0; m];
    lu.solve_into(&rhs, &mut scratch, &mut xb);
    let mut np = 0usize;
    for (k, &j) in basis.iter().enumerate() {
        xv[j] = xb[k];
        let ftol = tunable!("ENOMOTO_T_XO_VERTEX_FEAS_TOL", 1e-8f64, f64);
        let tl = ftol * (1.0 + std.lb[j].abs().min(1e12));
        let tu = ftol * (1.0 + std.ub[j].abs().min(1e12));
        if !xb[k].is_finite() {
            return Err(None);
        }
        if xb[k] < std.lb[j] - tl || xb[k] > std.ub[j] + tu {
            np += 1;
        }
    }
    let max_np = tunable!("ENOMOTO_T_XO_REPAIR_MAX", (m / 50).max(20), usize);
    if debug {
        eprintln!("CROSSOVER repair: start primal_infeas={np} (max {max_np})");
    }
    if np == 0 || np > max_np {
        return Err(None);
    }
    // 費用をずらす: 非基底の被約費用を、下限なら >= 0、上限なら <= -10 TOL、0 に置いた自由列なら 0 にする。
    let cb: Vec<f64> = basis.iter().map(|&j| std.c[j]).collect();
    let mut yb = vec![0.0; m];
    lu.solve_transpose_into(&cb, &mut scratch, &mut yb);
    let tol = crate::params::simplex::TOL;
    let mut c2 = std.c.clone();
    let mut shifted = 0usize;
    for j in 0..n {
        if basis_pos[j].is_some() {
            continue;
        }
        let d = std.c[j] - sparse_dot_dense(col(std, j), &yb);
        let target = match nb_status[j] {
            Some(NbStatus::Lower) => d.max(0.0),
            Some(NbStatus::Upper) => d.min(-10.0 * tol),
            _ => 0.0,
        };
        if target != d {
            c2[j] += target - d;
            shifted += 1;
        }
    }
    let std2 = StdForm {
        n_total: n,
        n_rows: m,
        c: c2,
        rows: std.rows.clone(),
        cols: std.cols.clone(),
        b: std.b.clone(),
        lb: std.lb.clone(),
        ub: std.ub.clone(),
        b_tol: std.b_tol.clone(),
        tags: std.tags.clone(),
        off: std.off.clone(),
    };
    set_cleanup_hint(nb_status, 1);
    use super::slope_intercept_dual::{ext_control, set_ext_control, ExtControl};
    let outer = ext_control();
    if let Some(d) = deadline {
        let c = outer.unwrap_or(ExtControl { iteration_limit: usize::MAX, cutoff: f64::INFINITY, deadline: None });
        set_ext_control(Some(ExtControl { deadline: Some(c.deadline.map_or(d, |o| o.min(d))), ..c }));
    }
    // 呼び出し側 (MIP の根の LP) が双対の記録を要求していれば、修復の後にその要求を戻す (`ENOMOTO_XO_MIP_REPAIR`)
    let outer_req = super::slope_intercept_dual::duals_requested();
    super::slope_intercept_dual::request_duals(true);
    let res = super::slope_intercept_dual::solve_slope_intercept_dual_from_basis(&std2, &Default::default(), basis.to_vec());
    let final_pos = super::slope_intercept_dual::take_duals().map(|(_, bp)| bp);
    super::slope_intercept_dual::request_duals(outer_req);
    if deadline.is_some() {
        if debug && super::slope_intercept_dual::ext_stop() == super::slope_intercept_dual::ExtStop::TimeLimit {
            eprintln!("CROSSOVER repair: time limit reached t={:.3}s", t0.elapsed().as_secs_f64());
        }
        set_ext_control(outer);
    }
    super::slope_intercept_dual::set_warm_nb(None);
    if debug && res.as_ref().map_or(true, |r| r.status != Status::Optimal) {
        eprintln!("CROSSOVER repair: gave up (status {:?}) t={:.3}s", res.as_ref().map(|r| format!("{:?}", r.status)), t0.elapsed().as_secs_f64());
    }
    let Some(res) = res else { return Err(None) };
    if res.status != Status::Optimal {
        return Err(None);
    }
    if debug && res.x.is_none() {
        eprintln!("CROSSOVER repair: optimal without x");
    }
    let Some(x) = res.x.as_ref() else { return Err(None) };
    let obj: f64 = (0..n_orig.min(x.len())).map(|j| std.c[j] * x[j]).sum();
    // 下界: y_ipm と、元の頂点の基底で補正した y。
    let mut best = lagrangian_lower_bound(std, yi);
    let dy = yfix_delta(std, yi, &xv, basis, lu);
    let yt: Vec<f64> = (0..m).map(|i| yi[i] + dy[i]).collect();
    best = best.max(lagrangian_lower_bound(std, &yt));
    let gap = (obj - best) / (1.0 + std.obj_size(obj));
    crate::phase_timing::record("xo_repair_gap", gap);
    if debug {
        eprintln!(
            "CROSSOVER repair: primal_infeas={np} cost shifts={shifted} obj={obj:.12e} lower bound={best:.12e} rel gap={gap:.3e} t={:.3}s",
            t0.elapsed().as_secs_f64()
        );
    }
    if gap <= accept_gap && gap >= -accept_gap {
        return Ok(res);
    }
    // 採用しないときは、修復した基底と非基底の位置 (±2 = 被約費用の符号によらずその側に置く) を返す。
    let Some(bp) = final_pos.filter(|bp| bp.len() == n && x.len() == n) else { return Err(None) };
    let mut rb = vec![usize::MAX; m];
    let mut hint = vec![0i8; n];
    for j in 0..n {
        match bp[j] {
            Some(k) if k < m => rb[k] = j,
            Some(_) => return Err(None),
            None => {
                let (lo, hi) = (std.lb[j], std.ub[j]);
                let tl = 1e-9 * (1.0 + lo.abs().min(1e12));
                let tu = 1e-9 * (1.0 + hi.abs().min(1e12));
                hint[j] = if lo.is_finite() && (x[j] - lo).abs() <= tl {
                    -2
                } else if hi.is_finite() && (x[j] - hi).abs() <= tu {
                    2
                } else {
                    0
                };
            }
        }
    }
    if rb.contains(&usize::MAX) {
        return Err(None);
    }
    Err(Some((rb, hint)))
}

/// 双対の最適面への射影の補正量 Δ を返す (`ENOMOTO_T_XO_ACCEPT_PROJ`)。S は、内点法の点 `xi` で境界までの距離が
/// 被約費用 `|d_j(y)|` 以上の変数 (上下限の間にあると推定した変数) と、頂点 `xv` で上下限の間にある基底変数 (固定列は除く)。
/// `(A_Sᵀ A_S + εI) w = d_S` を疎 Cholesky で解き (反復改良 3 回)、`Δ = A_S w` とする。
fn dual_face_projection(std: &StdForm, y: &[f64], xi: &[f64], xv: &[f64], basis_pos: &[Option<usize>], debug: bool) -> Option<Vec<f64>> {
    use faer::prelude::SpSolver;
    let m = std.n_rows;
    let n = std.n_total;
    let mut s_cols = Vec::new();
    let mut d_s = Vec::new();
    let proj_set = tunable!("ENOMOTO_T_XO_PROJ_SET", 0u8, u8);
    for j in 0..n {
        if !(std.lb[j] < std.ub[j]) {
            continue;
        }
        let d = std.c[j] - sparse_dot_dense(col(std, j), y);
        let dist = (xi[j] - std.lb[j]).min(std.ub[j] - xi[j]);
        let v = xv[j];
        let tol = 1e-9 * (1.0 + v.abs());
        let vertex_inner = basis_pos[j].is_some() && v > std.lb[j] + tol && v < std.ub[j] - tol;
        // 試験用 `ENOMOTO_T_XO_PROJ_SET=1`: 頂点で上下限の間にある基底変数だけにする (内点法の推定は頂点と食い違うと
        // 方程式が矛盾する)。
        let from_ipm = proj_set == 0 && dist >= d.abs();
        if from_ipm || vertex_inner {
            s_cols.push(j);
            d_s.push(d);
        }
    }
    // S の側で解く: (A_Sᵀ A_S + εI) w = d_S、Δ = A_S w (A_S A_Sᵀ は階数が |S| 以下で特異になりうる)。
    let ns = s_cols.len();
    let mut local = vec![usize::MAX; n];
    for (k, &j) in s_cols.iter().enumerate() {
        local[j] = k;
    }
    let mut trip: Vec<(usize, usize, f64)> = Vec::new();
    for i in 0..m {
        let row: Vec<(usize, f64)> = std.rows.row(i).iter().filter(|&&(j, _)| local[j] != usize::MAX).map(|&(j, a)| (local[j], a)).collect();
        for &(k1, a1) in &row {
            for &(k2, a2) in &row {
                if k1 <= k2 {
                    trip.push((k1, k2, a1 * a2));
                }
            }
        }
    }
    for k in 0..ns {
        trip.push((k, k, 0.0));
    }
    let mut mat = faer::sparse::SparseColMat::<usize, f64>::try_new_from_triplets(ns, ns, &trip).ok()?;
    {
        let cp = mat.col_ptrs().to_vec();
        let ri = mat.row_indices().to_vec();
        let vals = mat.values_mut();
        let mut diag_max = 0.0f64;
        for c in 0..ns {
            for k in cp[c]..cp[c + 1] {
                if ri[k] == c {
                    diag_max = diag_max.max(vals[k]);
                }
            }
        }
        let eps = tunable!("ENOMOTO_T_XO_PROJ_EPS", 1e-14f64, f64) * diag_max.max(1.0);
        for c in 0..ns {
            for k in cp[c]..cp[c + 1] {
                if ri[k] == c {
                    vals[k] += eps;
                }
            }
        }
    }
    let chol = mat.as_ref().sp_cholesky(faer::Side::Upper).ok()?;
    let mul = |x: &[f64], out: &mut [f64]| {
        out.fill(0.0);
        let (cp, ri, vals) = (mat.col_ptrs(), mat.row_indices(), mat.values());
        for c in 0..ns {
            for k in cp[c]..cp[c + 1] {
                let r = ri[k];
                out[r] += vals[k] * x[c];
                if r != c {
                    out[c] += vals[k] * x[r];
                }
            }
        }
    };
    let mut w = d_s.clone();
    chol.solve_in_place(faer::mat::from_column_major_slice_mut::<f64, usize, usize>(&mut w, ns, 1));
    let mut r = vec![0.0; ns];
    for _ in 0..3 {
        mul(&w, &mut r);
        for k in 0..ns {
            r[k] = d_s[k] - r[k];
        }
        chol.solve_in_place(faer::mat::from_column_major_slice_mut::<f64, usize, usize>(&mut r, ns, 1));
        for k in 0..ns {
            w[k] += r[k];
        }
    }
    let mut dy = vec![0.0; m];
    for (k, &j) in s_cols.iter().enumerate() {
        for &(i, a) in col(std, j) {
            dy[i] += a * w[k];
        }
    }
    if debug {
        // A_Sᵀ Δ − d_S の大きさ (射影がどれだけ等式を満たしたか)。
        let mut worst = 0.0f64;
        for (k, &j) in s_cols.iter().enumerate() {
            worst = worst.max((sparse_dot_dense(col(std, j), &dy) - d_s[k]).abs());
        }
        let dmax = d_s.iter().fold(0.0f64, |a, v| a.max(v.abs()));
        eprintln!("CROSSOVER projection |S|={} m={m} max|d_S|={dmax:.2e} max|A_S^T dy - d_S|={worst:.2e} |dy|max={:.2e}", s_cols.len(), dy.iter().fold(0.0f64, |a, v| a.max(v.abs())));
    }
    dy.iter().all(|v| v.is_finite()).then_some(dy)
}

/// 上下限が無限の変数に、行 `Σ_j a_ij x_j = b_i` と他の変数の範囲から導いた有限の範囲を与える (`passes` 回くり返す)。
/// 有限の上下限は変えない。導いた範囲は丸め誤差の分だけ外側に広げる (広げても下界の正しさは崩れない)。
fn implied_bounds(std: &StdForm, passes: usize) -> (Vec<f64>, Vec<f64>) {
    let mut lb = std.lb.clone();
    let mut ub = std.ub.clone();
    let widen = |v: f64| 1e-9 * (1.0 + v.abs());
    for _ in 0..passes {
        let mut changed = false;
        for i in 0..std.n_rows {
            let row = std.rows.row(i);
            // 行の活動量の最小・最大 (有限の項の和と、無限の項の数)。
            let (mut smin, mut nmin, mut smax, mut nmax) = (0.0f64, 0usize, 0.0f64, 0usize);
            let lo = |a: f64, j: usize| if a > 0.0 { a * lb[j] } else { a * ub[j] };
            let hi = |a: f64, j: usize| if a > 0.0 { a * ub[j] } else { a * lb[j] };
            for &(j, a) in row {
                let (l, h) = (lo(a, j), hi(a, j));
                if l.is_finite() { smin += l } else { nmin += 1 }
                if h.is_finite() { smax += h } else { nmax += 1 }
            }
            if nmin > 1 && nmax > 1 {
                continue;
            }
            let bi = std.b[i];
            let mut upd: Vec<(usize, f64, f64)> = Vec::new();
            for &(j, a) in row {
                if lb[j].is_finite() && ub[j].is_finite() {
                    continue;
                }
                let (l, h) = (lo(a, j), hi(a, j));
                // 他の変数の活動量の最小・最大。
                let rest_min = if l.is_finite() { (nmin == 0).then(|| smin - l) } else { (nmin == 1).then_some(smin) };
                let rest_max = if h.is_finite() { (nmax == 0).then(|| smax - h) } else { (nmax == 1).then_some(smax) };
                // a x_j = b − (他) なので a x_j ∈ [b − rest_max, b − rest_min]。
                let (mut nl, mut nu) = (f64::NEG_INFINITY, f64::INFINITY);
                if let Some(rm) = rest_min {
                    let v = (bi - rm) / a;
                    if a > 0.0 { nu = v + widen(v) } else { nl = v - widen(v) }
                }
                if let Some(rx) = rest_max {
                    let v = (bi - rx) / a;
                    if a > 0.0 { nl = v - widen(v) } else { nu = v + widen(v) }
                }
                upd.push((j, nl, nu));
            }
            for (j, nl, nu) in upd {
                if !lb[j].is_finite() && nl.is_finite() && nl.abs() < 1e15 {
                    lb[j] = nl;
                    changed = true;
                }
                if !ub[j].is_finite() && nu.is_finite() && nu.abs() < 1e15 {
                    ub[j] = nu;
                    changed = true;
                }
            }
        }
        if !changed {
            break;
        }
    }
    (lb, ub)
}

/// 検出の分類 `cls` (列ごとに 0: 基底候補、-1: 下限、+1: 上限) を、仕上げの後の最適基底 `bp` と解 `xr` (構造変数) と
/// 突き合わせて記録する (`xo_eval{k}_*`、k は 0: γ = 1、1: γ = τ_j、2: PDHG の 1 歩 + γ = τ_j)。固定列は数えない。
/// - `bdet`: 基底候補にした列の数、`bhit`: そのうち最適基底で基底の列、
/// - `nbdet`: 非基底にした列の数、`nbwrong`: そのうち最適基底で基底の列 (取りこぼし)、`side`: 最適基底でも非基底だが境界が逆。
/// - `nbinner`: 取りこぼしのうち、最適解で値が境界から離れている列 (退化した基底変数を除いた、本当の誤り)。
/// `opt_basic` は最適基底の (固定でない) 基底の列の数、`opt_inner` はそのうち値が境界から離れている列の数。
fn record_detect_eval(std: &StdForm, bp: &[Option<usize>], xr: &[f64], cls: &[Vec<i8>]) {
    let n = std.n_total;
    let m = std.n_rows;
    let ns = n - m;
    let mut act = vec![0.0; m];
    for j in 0..ns.min(xr.len()) {
        for &(i, a) in col(std, j) {
            act[i] += a * xr[j];
        }
    }
    let val = |j: usize| -> f64 {
        if j < ns {
            xr[j]
        } else {
            let i = j - ns;
            let a = col(std, j).first().map_or(1.0, |e| e.1);
            (std.b[i] - act[i]) / a
        }
    };
    // 最適基底での状態。
    let fin: Vec<i8> = (0..n)
        .map(|j| {
            if bp[j].is_some() {
                0
            } else {
                let v = val(j);
                if (v - std.lb[j]).abs() <= (v - std.ub[j]).abs() { -1 } else { 1 }
            }
        })
        .collect();
    let free = |j: usize| std.lb[j] < std.ub[j];
    crate::phase_timing::record("xo_eval_opt_basic", (0..n).filter(|&j| free(j) && fin[j] == 0).count() as f64);
    // 最適基底で基底かつ値が境界から離れている (退化していない) 列。
    let inner: Vec<bool> = (0..n)
        .map(|j| {
            let v = val(j);
            let t = 1e-7 * (1.0 + v.abs());
            fin[j] == 0 && v - std.lb[j] > t && std.ub[j] - v > t
        })
        .collect();
    crate::phase_timing::record("xo_eval_opt_inner", (0..n).filter(|&j| free(j) && inner[j]).count() as f64);
    const NAMES: [[&str; 6]; 3] = [
        ["xo_eval0_bdet", "xo_eval0_bhit", "xo_eval0_nbdet", "xo_eval0_nbwrong", "xo_eval0_side", "xo_eval0_nbinner"],
        ["xo_eval1_bdet", "xo_eval1_bhit", "xo_eval1_nbdet", "xo_eval1_nbwrong", "xo_eval1_side", "xo_eval1_nbinner"],
        ["xo_eval2_bdet", "xo_eval2_bhit", "xo_eval2_nbdet", "xo_eval2_nbwrong", "xo_eval2_side", "xo_eval2_nbinner"],
    ];
    for (k, c) in cls.iter().enumerate().take(3) {
        let (mut bdet, mut bhit, mut nbdet, mut nbwrong, mut side, mut nbinner) = (0usize, 0usize, 0usize, 0usize, 0usize, 0usize);
        for j in (0..n).filter(|&j| free(j)) {
            if c[j] == 0 {
                bdet += 1;
                bhit += (fin[j] == 0) as usize;
            } else {
                nbdet += 1;
                if fin[j] == 0 {
                    nbwrong += 1;
                    nbinner += inner[j] as usize;
                } else if fin[j] != c[j] {
                    side += 1;
                }
            }
        }
        for (name, v) in NAMES[k].iter().zip([bdet, bhit, nbdet, nbwrong, side, nbinner]) {
            crate::phase_timing::record(name, v as f64);
        }
    }
}

/// [`megiddo_push`] の結果。
struct MegiddoResult {
    /// 最後の基底の分解 (押し出しの後で分解し直したもの)。
    lu: sparse_lu::FtLu,
    /// 超基底変数を基底に入れ、塞いだ基底変数を境界へ出した回数。
    pivots: usize,
    /// 超基底変数自身が境界に達した数。
    to_bound: usize,
    /// どちら向きにも塞がれず押し出せなかった数 (呼び出し側が先に決めた境界に置いたまま)。
    unresolved: usize,
    /// そのうち時間切れで押し出さなかった数。
    timed_out: usize,
}

/// 試作 `ENOMOTO_XO_BUMP_LU_RATIO` (analysis/scipsym_20261120/ 12 節、既定では使わない): クロスオーバーの Megiddo の押し出し (主・双対) の
/// 基底の核で、eta の fill の上限を双対単体法と同じく `FT_BUMP_LU_RATIO · nnz(LU)` まで広げる (値は双対単体法の
/// `ENOMOTO_T_FT_BUMP_LU_RATIO` を共有)。密な基底 (cod105) では従来の `64 m` に更新 5 回ごとに当たり、押し出しの大半が再分解になる。
fn xo_kernel(m: usize, ft: usize) -> BasisKernel {
    let k = BasisKernel::new(m, ft);
    if env_str!("ENOMOTO_XO_BUMP_LU_RATIO").is_some_and(|v| v != "0") {
        k.with_bump_lu_ratio(tunable!("ENOMOTO_T_FT_BUMP_LU_RATIO", crate::params::slope_intercept_dual::FT_BUMP_LU_RATIO, f64))
    } else {
        k
    }
}

/// 押し出しの比率テストを密な `d` で行うときの塊の大きさ ([`DenseRatio`])
const DR: usize = 64;

/// 主の押し出し ([`megiddo_push`]) で FTRAN の結果 `d` が密なとき、非零行の一覧を作らずに全行を順に回す比率テスト (`ENOMOTO_XO_PUSH_DENSE`)。
/// 上下限は基底の位置の順に並べた写し `lo`・`hi` から読む。塊ごとに「歩幅の上限を縮め得る行・塞ぐ候補になり得る行があるか」を割り算なしで先に
/// 見て (丸めの分だけ緩めた判定なので取りこぼさない)、ある塊だけ一覧で回す版と同じ式で計算する。答えは一覧の版と同じ
struct DenseRatio<'a> {
    d: &'a [f64],
    xb: &'a [f64],
    lo: &'a [f64],
    hi: &'a [f64],
}

impl DenseRatio<'_> {
    /// `|d|` の最大
    #[inline(always)]
    fn dmax_body(&self) -> f64 {
        let mut acc = [0.0f64; 8];
        let mut it = self.d.chunks_exact(8);
        for c in &mut it {
            for i in 0..8 {
                let a = c[i].abs();
                acc[i] = if a > acc[i] { a } else { acc[i] };
            }
        }
        it.remainder().iter().map(|v| v.abs()).chain(acc).fold(0.0f64, f64::max)
    }
    /// 塊 `[a, b)` の 1 段目: (`tol` を足した距離で `lim · |d|` 以下の行があるか、足さない距離であるか)。向き `s` は `-σ`、`piv` 以下の `|d|` は見ない
    #[inline(always)]
    fn any(&self, a: usize, b: usize, s: f64, piv: f64, tol: f64, lim: f64) -> (bool, bool) {
        let (d, xb, lo, hi) = (&self.d[a..b], &self.xb[a..b], &self.lo[a..b], &self.hi[a..b]);
        let (mut h1, mut h0) = (0u64, 0u64);
        for i in 0..d.len() {
            let dk = s * d[i];
            let ab = dk.abs();
            let g = if dk < 0.0 { xb[i] - lo[i] } else { hi[i] - xb[i] };
            let big = ab > piv;
            h1 |= (big & !(g + tol > lim * ab)) as u64;
            h0 |= (big & !(g > lim * ab)) as u64;
        }
        (h1 != 0, h0 != 0)
    }
    /// 塊 `[a, b)` の行の (緩めた) 歩幅の最小。最小は順によらないので、行ごとに `min` を取るのと同じ値 (無限の境界の行は無限大になり効かない)
    #[inline(always)]
    fn tmin(&self, a: usize, b: usize, s: f64, piv: f64, tol: f64) -> f64 {
        let (d, xb, lo, hi) = (&self.d[a..b], &self.xb[a..b], &self.lo[a..b], &self.hi[a..b]);
        let mut acc = [f64::INFINITY; 4];
        let mut put = |i: usize, l: usize| {
            let dk = s * d[i];
            let ab = dk.abs();
            let g = if dk < 0.0 { xb[i] - lo[i] } else { hi[i] - xb[i] } + tol;
            let g = if g > 0.0 { g } else { 0.0 };
            let t = if ab > piv { g / ab } else { f64::INFINITY };
            acc[l] = if t < acc[l] { t } else { acc[l] };
        };
        let n4 = d.len() / 4 * 4;
        let mut i = 0;
        while i < n4 {
            for l in 0..4 {
                put(i + l, l);
            }
            i += 4;
        }
        for i in n4..d.len() {
            put(i, 0);
        }
        acc.into_iter().fold(f64::INFINITY, f64::min)
    }
    #[inline(always)]
    fn run_body(&self, sigma: f64, own: f64, tol_p: f64, piv_rel: f64, cand: &mut Vec<u32>) -> (f64, Option<(usize, f64, bool)>) {
        const SLACK: f64 = 1.0 + 1e-12;
        let m = self.d.len();
        let piv_tol = (piv_rel * self.dmax_body()).max(1e-11);
        let mut tmax = own.max(0.0) + tol_p;
        // 上限は縮むだけなので、途中の上限で候補になり得ない塊は、終わりの上限でも候補にならない
        cand.clear();
        let mut a = 0;
        while a < m {
            let b = (a + DR).min(m);
            let (h1, h0) = self.any(a, b, -sigma, piv_tol, tol_p, tmax * SLACK);
            if h1 {
                tmax = tmax.min(self.tmin(a, b, -sigma, piv_tol, tol_p));
            }
            if h0 {
                cand.push(a as u32);
            }
            a = b;
        }
        if !tmax.is_finite() {
            return (tmax, None);
        }
        let mut best: Option<(usize, f64, bool)> = None;
        let mut best_piv = 0.0f64;
        for &a in cand.iter() {
            let a = a as usize;
            let b = (a + DR).min(m);
            if !self.any(a, b, -sigma, piv_tol.max(best_piv), 0.0, tmax * SLACK).1 {
                continue;
            }
            for k in a..b {
                let dk = -sigma * self.d[k];
                if dk.abs() <= piv_tol || dk.abs() <= best_piv {
                    continue;
                }
                let (t, up) = if dk < 0.0 {
                    if !self.lo[k].is_finite() {
                        continue;
                    }
                    ((self.xb[k] - self.lo[k]).max(0.0) / -dk, false)
                } else {
                    if !self.hi[k].is_finite() {
                        continue;
                    }
                    ((self.hi[k] - self.xb[k]).max(0.0) / dk, true)
                };
                if t <= tmax {
                    best_piv = dk.abs();
                    best = Some((k, t, up));
                }
            }
        }
        (tmax, best)
    }
    #[cfg(target_arch = "x86_64")]
    #[target_feature(enable = "avx2")]
    unsafe fn run_avx2(&self, sigma: f64, own: f64, tol_p: f64, piv_rel: f64, cand: &mut Vec<u32>) -> (f64, Option<(usize, f64, bool)>) {
        self.run_body(sigma, own, tol_p, piv_rel, cand)
    }
    /// (歩幅の上限, 塞ぐ候補)。`cand` は作業用
    fn run(&self, sigma: f64, own: f64, tol_p: f64, piv_rel: f64, cand: &mut Vec<u32>) -> (f64, Option<(usize, f64, bool)>) {
        #[cfg(target_arch = "x86_64")]
        if std::arch::is_x86_feature_detected!("avx2") {
            // SAFETY: 直前に avx2 があることを確かめた
            return unsafe { self.run_avx2(sigma, own, tol_p, piv_rel, cand) };
        }
        self.run_body(sigma, own, tol_p, piv_rel, cand)
    }
}

/// Megiddo (1991) 式の超基底変数の押し出し。
///
/// 正則な基底 `B` (`basis`/`basis_pos`、分解 `lu`) と、基底に選ばれず境界から離れたまま残った
/// 列 `sup` (値は `x`) を受け取り、主実行可能性を保ったまま `sup` を 1 本ずつ消す。`j ∈ sup` を
/// 向き `σ` に動かすと `x_B` は `-σ B^{-1} a_j` の向きに動く (`A x = b` は厳密に保たれる)。
/// 比率テストで
///
/// - `x_j` 自身が先に境界に達したら、`j` はその境界の非基底になる。
/// - 基底変数 `x_r` が先に境界に達したら、`j` を基底位置 `r` に入れ、`x_r` をその境界の非基底に出す。
///
/// どちらでも超基底変数は 1 本減るので、`|sup|` 回で終わる。`σ` は被約費用 `d_j` が目的を
/// 悪化させない向き (`d_j ≈ 0` なら近い方の境界の向き) を選ぶ。比率テストは Harris の 2 段で、
/// 既に僅かに外れている基底変数は外向きには動かさない (歩幅 0 で塞ぐ)。両向きとも塞がれない列
/// (自由列だけの向き) は、`nb_status` に入っている境界 (呼び出し側が決めた近い方) のまま残す。
///
/// 呼び出し側の `nb_status` は、`sup` の列も含めて全非基底列に入っていること。終わりに分解し
/// 直した `lu` を返す。基底が特異になったら `None` (呼び出し側は解き直す)。
fn megiddo_push(
    std: &StdForm,
    x: &[f64],
    sup: &[usize],
    basis: &mut [usize],
    basis_pos: &mut [Option<usize>],
    nb_status: &mut [Option<NbStatus>],
    mut lu: sparse_lu::FtLu,
    deadline: Instant,
    mut trial: Option<&mut PushTrial>,
) -> Option<MegiddoResult> {
    let m = std.n_rows;
    let n = std.n_total;
    let tol_p = tunable!("ENOMOTO_T_XO_MEGIDDO_TOL", 1e-9f64, f64);
    let piv_rel = tunable!("ENOMOTO_T_XO_MEGIDDO_PIV", 1e-7f64, f64);
    // 非基底の値: `sup` は `x` の値、それ以外は `nb_status` の境界 (自由列は 0)。
    let mut is_sup = vec![false; n];
    for &j in sup {
        is_sup[j] = true;
    }
    let mut xs: Vec<f64> = sup.iter().map(|&j| x[j]).collect();
    let nb_value = |j: usize, st: Option<NbStatus>| match st {
        Some(NbStatus::Lower) => std.lb[j],
        Some(NbStatus::Upper) => std.ub[j],
        _ => 0.0,
    };
    // `x_B = B^{-1} (b - Σ_{非基底} a_j x_j)`。`sup` の値は `vals` (添字は `sup` の位置) から取る。
    let recompute_xb = |lu: &sparse_lu::FtLu, basis_pos: &[Option<usize>], nb_status: &[Option<NbStatus>], is_sup: &[bool], sup_val: &dyn Fn(usize) -> f64, xb: &mut [f64]| {
        let mut rhs = std.b.clone();
        for j in 0..n {
            if basis_pos[j].is_some() {
                continue;
            }
            let v = if is_sup[j] { sup_val(j) } else { nb_value(j, nb_status[j]) };
            if v != 0.0 {
                for &(i, a) in col(std, j) {
                    rhs[i] -= a * v;
                }
            }
        }
        let mut scratch = vec![0.0; m];
        lu.solve_into(&rhs, &mut scratch, xb);
    };
    let mut sup_idx = vec![usize::MAX; n];
    for (k, &j) in sup.iter().enumerate() {
        sup_idx[j] = k;
    }
    let mut xb = vec![0.0; m];
    {
        let xs_ref = &xs;
        let sv = |j: usize| xs_ref[sup_idx[j]];
        recompute_xb(&lu, basis_pos, nb_status, &is_sup, &sv, &mut xb);
    }
    let mut cb: Vec<f64> = basis.iter().map(|&j| std.c[j]).collect();
    // [`DenseRatio`] 用の写し (基底の位置の順の上下限) と、費用が 0 でない基底の位置 (昇順)
    let dense_loop = env_def!("ENOMOTO_XO_PUSH_DENSE", "1").is_some();
    // 直前に数えた FTRAN の結果の非零の数
    let mut last_nz = m;
    let blocks = std::cell::RefCell::new(Vec::new());
    let mut lob: Vec<f64> = basis.iter().map(|&j| std.lb[j]).collect();
    let mut hib: Vec<f64> = basis.iter().map(|&j| std.ub[j]).collect();
    let mut cnz: Vec<usize> = (0..m).filter(|&k| cb[k] != 0.0).collect();
    // FT 更新の回数の上限 (`ENOMOTO_T_XO_MEGIDDO_FT_MAX`、既定 300)。単体法の主ループは合成クロックで再分解するが、
    // 押し出しでは入る列の FTRAN 結果が密でも疎の区分の時計で数えるので、上限 `3 m` まで再分解しないことがあった
    // (ex10 を双対化せずに解いたとき: m = 63K で 687 回更新した LU の誤差で比率テストを誤り、超基底 14,618 本の 4,840 本目で
    // 基底が特異になって押し出し全体を捨て、二段解法で解き直していた。上限 300 で特異にならない。graph40-40 でも同じ時間で
    // 押し出せる本数が 3,392 → 5,776 本)。
    let ft_max = ft_max_updates(m).min(tunable!("ENOMOTO_T_XO_MEGIDDO_FT_MAX", 300usize, usize).max(1));
    let verify = tunable!("ENOMOTO_T_XO_MEGIDDO_VERIFY", 1u8, u8) != 0;
    let xb_check = tunable!("ENOMOTO_T_XO_MEGIDDO_XB_CHECK", 200usize, usize);
    // 許容誤差は双対単体法の主ループの `x_B` のずれの検査の緩和の上限 (`XB_DRIFT_TOL_MAX`、`ENOMOTO_T_XO_MEGIDDO_XB_TOL`)。
    // 主ループの出発点の `XB_DRIFT_TOL` (1e-8) では pds-100 の押し出しで 26 回余計に再分解し、16.0 → 19.7 秒になった
    // (照合でも x_B の誤差は拾えるので、こちらは誤差が大きいときの安全網)。
    let xb_tol = tunable!("ENOMOTO_T_XO_MEGIDDO_XB_TOL", crate::params::slope_intercept_dual::XB_DRIFT_TOL_MAX, f64);
    let (mut nverify, mut nxb) = (0usize, 0usize);
    let btran_u_only = tunable!("ENOMOTO_T_XO_MEGIDDO_BTRAN_U", crate::params::crossover::MEGIDDO_BTRAN_U, u8) != 0;
    // 診断用 (`ENOMOTO_DEBUG_XO_TILDE=k`): 最初の k 回のピボットで、`e_tilde · a_tilde` と BTRAN 全体の行の値を並べて出す。
    let mut tilde_check: usize = env_str!("ENOMOTO_DEBUG_XO_TILDE").and_then(|v| v.parse().ok()).unwrap_or(0);
    // FT 更新の回数が `ft_max` に達しても、前回の再分解からの求解 (FTRAN・BTRAN・更新) の手間がその再分解の手間に届かない間は
    // `ft_max` の `ENOMOTO_T_XO_MEGIDDO_FT_ADAPT` 倍まで更新を続ける (既定 `MEGIDDO_FT_ADAPT`、1 以下で従来どおり `ft_max` で再分解)。
    // stormG2_1000 (52.8 万行) の押し出しは FTRAN の結果が平均 12 非零と疎で、FTRAN 0.5 秒に対して 300 回ごとの再分解が 128 回・19.6 秒。
    let ft_adapt = tunable!("ENOMOTO_T_XO_MEGIDDO_FT_ADAPT", crate::params::crossover::MEGIDDO_FT_ADAPT, f64);
    let ft_hi = if ft_adapt > 1.0 { ((ft_max as f64 * ft_adapt) as usize).min(ft_max_updates(m)).max(ft_max) } else { ft_max };
    // 求解と再分解の手間は、二段解法の `CLOCK` 再分解と同じ LU の手間の数え (`FtLu::synth_tick`・`build_tick`) で比べる。
    // `solve_mark` は直近の再分解の後 (`x_B` の計算し直しの後) の `synth_tick`。以前は壁時計の秒で比べていて、再分解の時期が走るたびに
    // 変わり、1 スレッドでも頂点と道筋が変わっていた (radiationm40-10-02。analysis/wallclock_20261225)
    let mut solve_mark = lu.synth_tick();
    let mut kernel = xo_kernel(m, ft_hi);
    let mut d = vec![0.0; m];
    let mut rho = vec![0.0; m];
    let mut nz: Vec<usize> = Vec::new();
    // 診断用 (`ENOMOTO_DEBUG_XO_PROBE=k`): 出発の基底で、等間隔に選んだ k 本の超基底の FTRAN の結果の非零の数を出す (道筋は変えない)
    if let Some(k) = env_str!("ENOMOTO_DEBUG_XO_PROBE").and_then(|v| v.parse::<usize>().ok()).filter(|&k| k > 0) {
        let t = Instant::now();
        let step = sup.len().div_ceil(k).max(1);
        let c: Vec<usize> = sup.iter().step_by(step).map(|&j| {
            kernel.ftran_col(&lu, col(std, j), &mut d);
            d.iter().filter(|v| **v != 0.0).count()
        }).collect();
        eprintln!("CROSSOVER probe: {} of {} superbasics, mean nz={:.1} (m={m}, nnz(LU)={}) t={:.3}s", c.len(), sup.len(), c.iter().sum::<usize>() as f64 / c.len().max(1) as f64, lu.lu_nnz(), t.elapsed().as_secs_f64());
        solve_mark = lu.synth_tick();
        kernel = xo_kernel(m, ft_hi);
    }
    let (mut pivots, mut to_bound, mut unresolved) = (0usize, 0usize, 0usize);
    let repair = tunable!("ENOMOTO_T_XO_MEGIDDO_REPAIR", 0u8, u8) != 0;
    let mut timed_out = 0usize;
    let mut repaired = 0usize;
    let mut prof = [0.0f64; 6];
    let (mut nz_sum, mut nrefac) = (0usize, 0usize);
    // FTRAN の結果の非零行の一覧を、記録が行数のこの割合を超えたら並べ替えずに走査で作る (`ENOMOTO_T_XO_MEGIDDO_ROWS_DENSE`、
    // 0 で常に記録を並べ替える。結果はビット一致)。
    let rows_dense_frac = tunable!("ENOMOTO_T_XO_MEGIDDO_ROWS_DENSE", crate::params::crossover::MEGIDDO_ROWS_DENSE, f64);
    let t_push = Instant::now();
    // 向き `σ` での比率テスト。(歩幅, 塞ぐ基底位置 (自身なら None), 塞いだ境界は上限か)。
    // `nz` は `d` の非零の位置 (基底のほとんどがスラックの問題では `d` が疎で、長さ `m` の走査が手間の大半になる)。
    let ratio = |sigma: f64, j: usize, xj: f64, d: &[f64], nz: &[usize], xb: &[f64], basis: &[usize], dense: Option<DenseRatio>| -> (f64, Option<usize>, bool) {
        let own = if sigma > 0.0 { std.ub[j] - xj } else { xj - std.lb[j] };
        // 一覧の版の終わりの選び方と同じ
        let pick = |best: Option<(usize, f64, bool)>| match best {
            // 自身の境界が基底変数より手前 (または同じ) なら自身を境界へ。
            Some((k, t, up)) if t < own => (t, Some(k), up),
            _ if own.is_finite() => (own.max(0.0), None, sigma > 0.0),
            Some((k, t, up)) => (t, Some(k), up),
            None => (f64::INFINITY, None, false),
        };
        if let Some(q) = dense {
            let (tmax, best) = q.run(sigma, own, tol_p, piv_rel, &mut blocks.borrow_mut());
            return if tmax.is_finite() { pick(best) } else { (f64::INFINITY, None, false) };
        }
        let dmax = nz.iter().fold(0.0f64, |a, &k| a.max(d[k].abs()));
        let piv_tol = (piv_rel * dmax).max(1e-11);
        // 1 段目: 許容誤差 tol_p だけ緩めた歩幅の上限。
        let mut tmax = own.max(0.0) + tol_p;
        for &k in nz {
            let dk = -sigma * d[k];
            if dk.abs() <= piv_tol {
                continue;
            }
            let q = basis[k];
            let t = if dk < 0.0 {
                if !std.lb[q].is_finite() {
                    continue;
                }
                (xb[k] - std.lb[q] + tol_p).max(0.0) / -dk
            } else {
                if !std.ub[q].is_finite() {
                    continue;
                }
                (std.ub[q] - xb[k] + tol_p).max(0.0) / dk
            };
            tmax = tmax.min(t);
        }
        if !tmax.is_finite() {
            return (f64::INFINITY, None, false);
        }
        // 2 段目: 上限以内で塞ぐ候補のうち |d_k| が最大の基底変数 (自身の境界は上限以内なら優先しない)。
        let mut best: Option<(usize, f64, bool)> = None;
        let mut best_piv = 0.0;
        for &k in nz {
            let dk = -sigma * d[k];
            if dk.abs() <= piv_tol {
                continue;
            }
            let q = basis[k];
            let (t, up) = if dk < 0.0 {
                if !std.lb[q].is_finite() {
                    continue;
                }
                ((xb[k] - std.lb[q]).max(0.0) / -dk, false)
            } else {
                if !std.ub[q].is_finite() {
                    continue;
                }
                ((std.ub[q] - xb[k]).max(0.0) / dk, true)
            };
            if t <= tmax && dk.abs() > best_piv {
                best_piv = dk.abs();
                best = Some((k, t, up));
            }
        }
        pick(best)
    };
    // [`push_trial_on`]: 押し出しの手間は LU の数え (スレッドの手間に入っている) + 比率テストと `x_B` の更新で見た行 (下で足す)
    let count_work = trial.is_some();
    let work0 = crate::ticks::lp_work();
    for (si, &j) in sup.iter().enumerate() {
        if si % 64 == 0 && crate::cancel::is_cancelled() {
            break;
        }
        if si % 16 == 0 && si > 0 && trial.is_some() {
            let used = crate::ticks::lp_work() - work0;
            if used > trial.as_ref().map_or(f64::INFINITY, |t| t.start) {
                // 1 回だけ
                if let Some(t) = trial.take() {
                    if (t.run)(sup.len() - si, used, si) {
                        return Some(MegiddoResult { lu, pivots, to_bound, unresolved, timed_out });
                    }
                }
                if crate::cancel::is_cancelled() {
                    break;
                }
            }
        }
        if si % 16 == 0 && Instant::now() > deadline {
            // 時間切れ: 残りは呼び出し側が置いた境界のまま (仕上げが直す)。
            unresolved += sup.len() - si;
            timed_out = sup.len() - si;
            for &jr in &sup[si..] {
                is_sup[jr] = false;
            }
            break;
        }
        if basis_pos[j].is_some() {
            // 特異の救済でスラックとして基底に入った列。
            continue;
        }
        let xj = xs[si];
        // FTRAN → 比率テスト → (基底変数が塞ぐなら) ピボット行の BTRAN と照合。照合が合わなければ (`ENOMOTO_T_XO_MEGIDDO_VERIFY`、
        // 既定 1、[`BasisKernel::pivot_agrees`])、このピボットを確定せずに今の基底を再分解して同じ列をやり直す (1 回まで)。
        // 双対単体法の主ループと同じく確定の前に照合する: 入れ替えてから再分解すると不正確なピボットで動かした `x_B` が残り、
        // pilot.ja では頂点が主実行不能 59 (最大 4.5e4) になって修復と仕上げに回った (0.08 → 0.37 秒)。ex10 を双対化して
        // 解いた点では、照合なしだと 300 回まで更新した LU で基底が特異と判定され、押し出し全体を捨てていた。
        let mut retried = false;
        let mut dense = false;
        let (dj, sigma, t, blk, up) = loop {
            let tq = Instant::now();
            kernel.ftran_col(&lu, col(std, j), &mut d);
            prof[0] += tq.elapsed().as_secs_f64();
            let tq = Instant::now();
            // 位置の記録がない (密な求解だった) ときは一覧を作らず全行を回す。`count_work` は一覧の長さを手間に数えるので、そのままにする
            // 記録がなくても非零が少ないことはあり (gfd-schedulen180f7d50m30k18)、そのときは一覧の方が速い。直前に数えた非零の数で選ぶ
            // (どちらで回しても結果は同じ)。
            dense = dense_loop && !count_work && !kernel.ftran_has_rows() && last_nz as f64 > sparse_lu::hyper_density() * m as f64;
            if dense {
                nz.clear();
            } else if rows_dense_frac > 0.0 {
                kernel.ftran_rows_into_dense_aware(&d, &mut nz, rows_dense_frac);
            } else {
                kernel.ftran_rows_into(&d, &mut nz);
            }
            if !dense {
                last_nz = nz.len();
            }
            prof[4] += tq.elapsed().as_secs_f64();
            nz_sum += if dense { m } else { nz.len() };
            let mut dj = std.c[j];
            if dense {
                // 0 の項は和を変えないので、費用が 0 でない位置だけを同じ順で足す
                for &k in &cnz {
                    dj -= cb[k] * d[k];
                }
            } else {
                for &k in &nz {
                    dj -= cb[k] * d[k];
                }
            }
            let tq = Instant::now();
            let dtol = 1e-9 * (1.0 + std.c[j].abs());
            // 目的を悪化させない向き。d_j ≈ 0 なら近い方の有限の境界の向き。
            let pref = if dj > dtol {
                -1.0
            } else if dj < -dtol {
                1.0
            } else {
                let dl = xj - std.lb[j];
                let du = std.ub[j] - xj;
                if dl <= du { -1.0 } else { 1.0 }
            };
            let mut sigma = pref;
            let (mut t, mut blk, mut up) = ratio(sigma, j, xj, &d, &nz, &xb, basis, dense.then(|| DenseRatio { d: &d, xb: &xb, lo: &lob, hi: &hib }));
            if !t.is_finite() && dj.abs() <= dtol {
                sigma = -pref;
                (t, blk, up) = ratio(sigma, j, xj, &d, &nz, &xb, basis, dense.then(|| DenseRatio { d: &d, xb: &xb, lo: &lob, hi: &hib }));
            }
            prof[5] += tq.elapsed().as_secs_f64();
            if let (Some(r), true) = (blk, t.is_finite()) {
                // `rho` は FT 更新の `e_tilde` の記録にも使う (この後で因子を変えないので、そのまま更新に使える)。
                let tq = Instant::now();
                // 照合の行の値は `e_tilde · a_tilde` で求め、BTRAN は FT 更新に要る `U^T` 段だけにする
                // (`ENOMOTO_T_XO_MEGIDDO_BTRAN_U`、既定 1、0 で従来の BTRAN 全体。値は丸め誤差の範囲で同じ)。
                let ok = if btran_u_only {
                    kernel.btran_row_e_tilde(&lu, r);
                    if tilde_check > 0 {
                        tilde_check -= 1;
                        let at = kernel.alpha_row_tilde();
                        kernel.btran_row(&lu, r, &mut rho);
                        let ar: f64 = col(std, j).iter().map(|&(i, a)| a * rho[i]).sum();
                        eprintln!("CROSSOVER megiddo tilde check: alpha_col={:.6e} rho.a={ar:.6e} e~.a~={at:.6e} upd={}", d[r], lu.update_count());
                    }
                    !verify || retried || kernel.pivot_agrees_tilde(&lu, d[r])
                } else {
                    kernel.btran_row(&lu, r, &mut rho);
                    !verify || retried || kernel.pivot_agrees(&lu, col(std, j), &rho, d[r])
                };
                prof[1] += tq.elapsed().as_secs_f64();
                if !ok {
                    let tq = Instant::now();
                    nrefac += 1;
                    nverify += 1;
                    lu = match factorize_basis(std, basis_pos, Some(&lu)) {
                        Some(f) => f,
                        None => return None,
                    };
                    kernel = xo_kernel(m, ft_hi);
                    let xs_ref = &xs;
                    let sv = |jj: usize| xs_ref[sup_idx[jj]];
                    recompute_xb(&lu, basis_pos, nb_status, &is_sup, &sv, &mut xb);
                    prof[3] += tq.elapsed().as_secs_f64();
                    solve_mark = lu.synth_tick();
                    retried = true;
                    continue;
                }
            }
            break (dj, sigma, t, blk, up);
        };
        let _ = dj;
        if !t.is_finite() {
            // 押し出せない (自由列だけの向き、または目的が下がり続ける向き): 呼び出し側の境界のまま。
            unresolved += 1;
            is_sup[j] = false;
            continue;
        }
        if count_work {
            crate::ticks::add(crate::ticks::LP, nz.len() as u64);
        }
        // x_B ← x_B - t σ d
        let ts = t * sigma;
        if ts != 0.0 {
            if dense {
                last_nz = 0;
                for (v, &dk) in xb.iter_mut().zip(&d) {
                    last_nz += (dk != 0.0) as usize;
                    *v -= ts * dk;
                }
            } else {
                for &k in &nz {
                    xb[k] -= ts * d[k];
                }
            }
        }
        is_sup[j] = false;
        match blk {
            None => {
                nb_status[j] = Some(if up { NbStatus::Upper } else { NbStatus::Lower });
                to_bound += 1;
            }
            Some(r) => {
                let q = basis[r];
                basis[r] = j;
                basis_pos[j] = Some(r);
                basis_pos[q] = None;
                nb_status[j] = None;
                nb_status[q] = Some(if up { NbStatus::Upper } else { NbStatus::Lower });
                xb[r] = xj + ts;
                match (cb[r] != 0.0, std.c[j] != 0.0) {
                    (true, false) => cnz.retain(|&k| k != r),
                    (false, true) => cnz.insert(cnz.partition_point(|&k| k < r), r),
                    _ => {}
                }
                cb[r] = std.c[j];
                (lob[r], hib[r]) = (std.lb[j], std.ub[j]);
                pivots += 1;
                let tq = Instant::now();
                let mut due = kernel.update_and_check(&mut lu, r).is_due();
                if !due && ft_hi > ft_max && lu.update_count() >= ft_max && lu.synth_tick().saturating_sub(solve_mark) >= lu.build_tick() {
                    due = true;
                }
                // `x_B` の残差の検査 (`ENOMOTO_T_XO_MEGIDDO_XB_CHECK` 回の更新ごと、既定 200、0 で行わない。1 回の手間は `A` の非零の数で、pds-100 では 50 回ごとで計 0.75 秒): 実際の行列で
                // `b - A_N x_N - B x_B` を測り、`xb_tol` を超えたら再分解する ([`super::basis_kernel::basic_residual`])。
                // 照合はピボットの 1 要素しか見ないので、`x_B` の差分更新に溜まった誤差はこちらで拾う。
                if !due && xb_check > 0 && lu.update_count() > 0 && lu.update_count() % xb_check == 0 {
                    let mut rhs = std.b.clone();
                    for jj in 0..n {
                        if basis_pos[jj].is_some() {
                            continue;
                        }
                        let v = if is_sup[jj] { xs[sup_idx[jj]] } else { nb_value(jj, nb_status[jj]) };
                        if v != 0.0 {
                            for &(i, a) in col(std, jj) {
                                rhs[i] -= a * v;
                            }
                        }
                    }
                    if super::basis_kernel::basic_residual(std, basis, &xb, &rhs) > xb_tol {
                        due = true;
                        nxb += 1;
                    }
                }
                prof[2] += tq.elapsed().as_secs_f64();
                if due {
                    let tq = Instant::now();
                    nrefac += 1;
                    lu = match factorize_basis(std, basis_pos, Some(&lu)) {
                        Some(f) => f,
                        // 基底が数値的に特異になった: 一次従属な列を空いた行のスラックに差し替えて続ける
                        // (`ENOMOTO_T_XO_MEGIDDO_REPAIR`、既定 0: ex10 では 300 本を差し替えて頂点の主実行不能が 3 万になり、
                        // 仕上げが終わらない)。既定では押し出し全体を捨てて二段解法で解き直す。
                        None if repair => {
                            let (f, replaced) = super::basis_kernel::factorize_basis_repair(std, basis, basis_pos, None)?;
                            for &(pos, old) in &replaced {
                                nb_status[old] = Some(nearest_bound(std, old, xb[pos]));
                                nb_status[basis[pos]] = None;
                                // 基底に入ったスラックが押し出し待ちの超基底なら、もう押し出さない。
                                is_sup[basis[pos]] = false;
                                cb[pos] = std.c[basis[pos]];
                                (lob[pos], hib[pos]) = (std.lb[basis[pos]], std.ub[basis[pos]]);
                            }
                            cnz = (0..m).filter(|&k| cb[k] != 0.0).collect();
                            unresolved += replaced.len();
                            repaired += replaced.len();
                            f
                        }
                        None => return None,
                    };
                    kernel = xo_kernel(m, ft_hi);
                    let xs_ref = &xs;
                    let sv = |jj: usize| xs_ref[sup_idx[jj]];
                    recompute_xb(&lu, basis_pos, nb_status, &is_sup, &sv, &mut xb);
                    prof[3] += tq.elapsed().as_secs_f64();
                    solve_mark = lu.synth_tick();
                }
            }
        }
        xs[si] = f64::NAN; // 使い終わり (is_sup が偽なので読まれない)
    }
    if repaired > 0 && env_str!("ENOMOTO_DEBUG_CROSSOVER").is_some() {
        eprintln!("CROSSOVER megiddo: singular basis repaired ({repaired} columns replaced by slacks)");
    }
    if env_str!("ENOMOTO_DEBUG_CROSSOVER").is_some() {
        if count_work {
            eprintln!("CROSSOVER megiddo work: {:.3e} (with the trial, if any)", crate::ticks::lp_work() - work0);
        }
        eprintln!("CROSSOVER megiddo prof: total={:.2}s ftran={:.2} rows={:.2} ratio={:.2} btran={:.2} update={:.2} refactor={:.2} ({nrefac}x, {nverify} by verify, {nxb} by x_B residual) avg_nz={:.0}", t_push.elapsed().as_secs_f64(), prof[0], prof[4], prof[5], prof[1], prof[2], prof[3], nz_sum as f64 / (pivots + to_bound).max(1) as f64);
    }
    let lu = match factorize_basis(std, basis_pos, Some(&lu)) {
        Some(f) => f,
        None if repair => {
            let (f, replaced) = super::basis_kernel::factorize_basis_repair(std, basis, basis_pos, None)?;
            for &(pos, old) in &replaced {
                nb_status[old] = Some(nearest_bound(std, old, xb[pos]));
                nb_status[basis[pos]] = None;
            }
            unresolved += replaced.len();
            f
        }
        None => return None,
    };
    Some(MegiddoResult { lu, pivots, to_bound, unresolved, timed_out })
}

/// 試作 `ENOMOTO_XO_DUALFIRST`: IPX の順の押し出し (HiGHS 1.16.1 の `ipx/crossover.cc`・`ipx/lp_solver.cc` (MIT) の考え方。
/// コードは写していない)。点を相補にし (`at(j)` = 境界に置いた列は被約費用の境界に合う側だけを残し、境界の間の列は 0)、
/// 被約費用が 0 でない基底変数を双対の比率テストで消してから、残りの超基底を主の押し出し ([`megiddo_push`]) で消す。
/// 境界に置くか被約費用を 0 とみなすかは、内点法の点の検出 (`detect_one`) が距離と被約費用の比で既に決めている (IPX の
/// `DropToComplementarity` と同じ考え方)。対象は境界にある基底変数だけなので、塞がれたら必ず基底から出せる。
/// 境界の間の非基底は被約費用を 0 に保つ (歩幅 0 で塞ぎ、基底に入る) ので、主の押し出しの本数も減る。
/// 途中で失敗したら `None` (呼び出し側は今までの基底で続ける)。
#[allow(clippy::type_complexity)]
fn dual_first(
    std: &StdForm,
    x: &[f64],
    y0: &[f64],
    at: &dyn Fn(usize) -> bool,
    mut basis: Vec<usize>,
    mut basis_pos: Vec<Option<usize>>,
    mut nb_status: Vec<Option<NbStatus>>,
    mut sup: Vec<usize>,
) -> Option<(Vec<usize>, Vec<Option<usize>>, Vec<Option<NbStatus>>, sparse_lu::FtLu)> {
    let (m, n) = (std.n_rows, std.n_total);
    let debug = env_str!("ENOMOTO_DEBUG_CROSSOVER").is_some();
    let t_start = Instant::now();
    let tol_d = tunable!("ENOMOTO_T_XO_DUAL_MEGIDDO_TOL", 1e-9f64, f64);
    let piv_rel = tunable!("ENOMOTO_T_XO_MEGIDDO_PIV", 1e-7f64, f64);
    let ft_max = ft_max_updates(m).min(tunable!("ENOMOTO_T_XO_MEGIDDO_FT_MAX", 300usize, usize).max(1));
    let mut lu = factorize_basis(std, &basis_pos, None)?;
    // 相補な被約費用 `z` と、守る符号 (1 = 非負、2 = 非正、3 = 0、0 = 自由)
    let mut z = vec![0.0; n];
    at_y(std, y0, &mut z);
    let mut sign = vec![0u8; n];
    let mut resid = 0.0f64;
    for j in 0..n {
        let s = std.c[j] - z[j];
        let (l, u) = (std.lb[j], std.ub[j]);
        (z[j], sign[j]) = if !at(j) {
            (0.0, 3)
        } else if l == u {
            (s, 0)
        } else if x[j] == l {
            (s.max(0.0), 1)
        } else {
            (s.min(0.0), 2)
        };
        resid = resid.max((s - z[j]).abs());
    }
    let mut cand: Vec<usize> = basis.iter().copied().filter(|&j| z[j].abs() > tol_d * (1.0 + std.c[j].abs())).collect();
    // IPX は内点法の尺度 x/z の小さい順。境界に置いた列では x z ≒ μ なので |z| の大きい順にあたる
    cand.sort_by(|&a, &b| z[b].abs().total_cmp(&z[a].abs()));
    let n_cand = cand.len();
    let mut kernel = xo_kernel(m, ft_max);
    let (mut rho, mut d, mut alpha) = (vec![0.0; m], vec![0.0; m], vec![0.0; n]);
    let (mut nzr, mut touched): (Vec<usize>, Vec<usize>) = (Vec::new(), Vec::new());
    let mut is_touched = vec![false; n];
    let mut blockers: Vec<(usize, f64, f64)> = Vec::new();
    let (mut pivots, mut nrefac, mut undone) = (0usize, 0usize, 0usize);
    // 内訳 (診断): [BTRAN, PRICE, 比率テストと z, FTRAN, 更新, 再分解]、[ρ の非零, 触れた列, 入る列の FTRAN の非零]
    let (mut prof, mut cnt, mut npush) = ([0.0f64; 6], [0usize; 3], 0usize);
    crate::phase_timing::record("xo_dual_first", n_cand as f64);
    for (ci, &j) in cand.iter().enumerate() {
        if ci % 64 == 0 && crate::cancel::is_cancelled() {
            return None;
        }
        let Some(r) = basis_pos[j] else { continue };
        let zj = z[j];
        if zj.abs() <= tol_d * (1.0 + std.c[j].abs()) {
            continue;
        }
        let sigma = zj.signum();
        npush += 1;
        let tq = Instant::now();
        kernel.btran_row(&lu, r, &mut rho);
        kernel.btran_rows_into(&rho, &mut nzr);
        prof[0] += tq.elapsed().as_secs_f64();
        cnt[0] += nzr.len();
        let tq = Instant::now();
        for &i in &nzr {
            let ri = rho[i];
            if ri == 0.0 {
                continue;
            }
            for &(k, a) in std.rows.row(i) {
                if basis_pos[k].is_some() {
                    continue;
                }
                if !is_touched[k] {
                    is_touched[k] = true;
                    touched.push(k);
                }
                alpha[k] += ri * a;
            }
        }
        prof[1] += tq.elapsed().as_secs_f64();
        cnt[1] += touched.len();
        let tq = Instant::now();
        // Harris の 2 段。`z_k - t σ α_k` の符号を守れなくなる列が塞ぐ
        let mut amax = 0.0f64;
        blockers.clear();
        for &k in &touched {
            let ak = sigma * alpha[k];
            let aa = ak.abs();
            amax = amax.max(aa);
            if aa > 1e-11 && (sign[k] == 3 || sign[k] == 1 && ak > 0.0 || sign[k] == 2 && ak < 0.0) {
                blockers.push((k, z[k].abs(), aa));
            }
        }
        let piv_tol = (piv_rel * amax).max(1e-11);
        let tmax = blockers.iter().filter(|b| b.2 > piv_tol).fold(zj.abs(), |t, b| t.min((b.1 + tol_d) / b.2));
        let mut best: Option<(usize, f64)> = None;
        let mut best_piv = 0.0;
        for &(k, num, aa) in &blockers {
            if aa > piv_tol && num / aa <= tmax && aa > best_piv {
                best_piv = aa;
                best = Some((k, num / aa));
            }
        }
        let (t, enter) = match best {
            Some((k, t)) if t < zj.abs() => (t, Some(k)),
            _ => (zj.abs(), None),
        };
        let theta = sigma * t;
        if theta != 0.0 {
            for &k in &touched {
                let v = z[k] - theta * alpha[k];
                z[k] = match sign[k] {
                    1 => v.max(0.0),
                    2 => v.min(0.0),
                    3 => 0.0,
                    _ => v,
                };
            }
        }
        for &k in &touched {
            alpha[k] = 0.0;
            is_touched[k] = false;
        }
        touched.clear();
        z[j] = if enter.is_some() { zj - theta } else { 0.0 };
        prof[2] += tq.elapsed().as_secs_f64();
        let Some(k) = enter else { continue };
        z[k] = 0.0;
        let tq = Instant::now();
        cnt[2] += kernel.ftran_col(&lu, col(std, k), &mut d);
        prof[3] += tq.elapsed().as_secs_f64();
        let old_k = nb_status[k];
        basis[r] = k;
        basis_pos[k] = Some(r);
        basis_pos[j] = None;
        nb_status[k] = None;
        nb_status[j] = Some(if x[j] == std.lb[j] && (std.lb[j] != std.ub[j] || sigma > 0.0) { NbStatus::Lower } else { NbStatus::Upper });
        pivots += 1;
        let tq = Instant::now();
        let due = kernel.update_and_check(&mut lu, r).is_due();
        prof[4] += tq.elapsed().as_secs_f64();
        if due {
            nrefac += 1;
            let tq = Instant::now();
            lu = match factorize_basis(std, &basis_pos, Some(&lu)) {
                Some(f) => f,
                None => {
                    // この入れ替えだけを取り消す
                    basis[r] = j;
                    basis_pos[j] = Some(r);
                    basis_pos[k] = None;
                    nb_status[j] = None;
                    nb_status[k] = old_k;
                    undone += 1;
                    factorize_basis(std, &basis_pos, None)?
                }
            };
            kernel = xo_kernel(m, ft_max);
            prof[5] += tq.elapsed().as_secs_f64();
        }
    }
    if debug {
        eprintln!(
            "CROSSOVER dual first prof: pushes={npush} btran={:.2} price={:.2} ratio={:.2} ftran={:.2} update={:.2} refactor={:.2}; avg |rho|={:.0} touched={:.0} ftran nnz={:.0} (m={m} n={n})",
            prof[0], prof[1], prof[2], prof[3], prof[4], prof[5],
            cnt[0] as f64 / npush.max(1) as f64, cnt[1] as f64 / npush.max(1) as f64, cnt[2] as f64 / pivots.max(1) as f64
        );
    }
    let lu = factorize_basis(std, &basis_pos, Some(&lu))?;
    let t_dual = t_start.elapsed().as_secs_f64();
    let n_sup0 = sup.len();
    sup.retain(|&j| basis_pos[j].is_none());
    let n_sup = sup.len();
    let far = Instant::now() + std::time::Duration::from_secs(1_000_000);
    let lu = if sup.is_empty() {
        lu
    } else {
        let ms = sparse_lu::with_dense_switch_override((2000, 16, 0.1), || megiddo_push(std, x, &sup, &mut basis, &mut basis_pos, &mut nb_status, lu, far, None))?;
        if debug {
            eprintln!("CROSSOVER dual first: primal pivots={} to_bound={} unresolved={}", ms.pivots, ms.to_bound, ms.unresolved);
        }
        ms.lu
    };
    if debug {
        let (np, left) = (vertex_primal_infeasible_count(std, &basis_pos, &nb_status, &lu), basis.iter().filter(|&&j| z[j] != 0.0).count());
        eprintln!(
            "CROSSOVER dual first: complementarity residual={resid:.2e} dual pushes={n_cand} pivots={pivots} undone={undone} refactors={nrefac} t={t_dual:.2}s; primal superbasics {n_sup0}->{n_sup}; primal_infeas={np} basics with z!=0 {left} total={:.2}s",
            t_start.elapsed().as_secs_f64()
        );
    }
    Some((basis, basis_pos, nb_status, lu))
}

/// 基底の値 `x_B = B^{-1} (b - Σ_{非基底} a_j x_j)` (基底の位置の順。非基底は境界の値)
fn basic_values(std: &StdForm, basis_pos: &[Option<usize>], nb_status: &[Option<NbStatus>], lu: &sparse_lu::FtLu) -> Vec<f64> {
    let mut rhs = std.b.clone();
    for j in 0..std.n_total {
        let v = match (basis_pos[j], nb_status[j]) {
            (None, Some(NbStatus::Lower)) => std.lb[j],
            (None, Some(NbStatus::Upper)) => std.ub[j],
            _ => continue,
        };
        if v != 0.0 {
            for &(i, a) in col(std, j) {
                rhs[i] -= a * v;
            }
        }
    }
    let (mut scratch, mut xb) = (vec![0.0; std.n_rows], vec![0.0; std.n_rows]);
    lu.solve_into(&rhs, &mut scratch, &mut xb);
    xb
}

/// 診断用 (`ENOMOTO_DEBUG_XO_DUALCOUNT`): 被約費用が 0 でない基底変数 (双対の押し出しの対象) と、そのうち境界にない (押し出しで
/// 塞がれたら基底から出せない) 数を出す。`at` は境界にあるかの判定で、なければ基底解の値で見る
fn debug_dual_count(when: &str, std: &StdForm, y: &[f64], basis: &[usize], basis_pos: &[Option<usize>], nb_status: &[Option<NbStatus>], lu: &sparse_lu::FtLu, at: Option<&dyn Fn(usize) -> bool>) {
    let mut aty = vec![0.0; std.n_total];
    at_y(std, y, &mut aty);
    let xb = basic_values(std, basis_pos, nb_status, lu);
    for tol in [1e-9, 1e-6] {
        let (mut c, mut off, mut off_xb) = (0usize, 0usize, 0usize);
        for (r, &j) in basis.iter().enumerate() {
            let sj = std.c[j] - aty[j];
            if sj.abs() <= tol * (1.0 + std.c[j].abs()) {
                continue;
            }
            c += 1;
            let bnd = if sj > 0.0 { std.lb[j] } else { std.ub[j] };
            let o = !(bnd.is_finite() && (xb[r] - bnd).abs() <= 1e-9 * (1.0 + bnd.abs()));
            off_xb += o as usize;
            off += at.map_or(o, |f| !f(j)) as usize;
        }
        eprintln!("CROSSOVER dual count {when}: tol={tol:.0e} basics with nonzero reduced cost {c}, off their bound {off} (by the basic solution {off_xb})");
    }
}

/// [`megiddo_dual_push`] の結果。
struct DualPushResult {
    lu: sparse_lu::FtLu,
    /// 押し出した基底変数の数 (被約費用を 0 にした数)。
    pushed: usize,
    /// そのうち非基底列に塞がれて基底を入れ替えた数。
    pivots: usize,
    /// 塞がれたが自身が境界になく、基底から出せなかった数 (仕上げが直す)。
    skipped: usize,
}

/// IPX (Schork–Gondzio) 式の双対の押し出し: 被約費用 `s_j = c_j - a_jᵀ y` が 0 でない基底変数 `j` を 1 本ずつ消す。
///
/// 基底の位置 `r` の行 `ρ = B^{-T} e_r` の向きに `y ← y + θ ρ` と動かすと、`s_j` は `θ` だけ、非基底列 `k` の `s_k` は
/// `θ α_k` (`α_k = ρᵀ a_k`) だけ減る。`s_j` を 0 にする手前で非基底列の被約費用が符号を変える (双対実行不能になる) なら、
/// その列 `k` を位置 `r` に入れ、`j` を `s_j` の符号の側の境界の非基底にする。`k` は境界の値のまま入り、`j` が
/// その境界にあれば主の値は変わらない (`j` が境界にないときは入れ替えず、`skipped` に数えて仕上げに任せる)。
/// 主の押し出し ([`megiddo_push`]) の双対版で、双対化した問題では元の問題の超基底変数の押し出しにあたる
/// (ex10: 元の問題の基底 6.3 万行で 1 本 5〜11 ms の押し出し 14,618 本が、双対 LP の基底 1.6 万行 (ほとんどスラック) の
/// 押し出しになる)。比率テストは Harris の 2 段。
fn megiddo_dual_push(
    std: &StdForm,
    y: &mut [f64],
    basis: &mut [usize],
    basis_pos: &mut [Option<usize>],
    nb_status: &mut [Option<NbStatus>],
    mut lu: sparse_lu::FtLu,
    deadline: Instant,
) -> Option<DualPushResult> {
    let m = std.n_rows;
    let n = std.n_total;
    let debug = env_str!("ENOMOTO_DEBUG_CROSSOVER").is_some();
    let t_push = Instant::now();
    let tol_d = tunable!("ENOMOTO_T_XO_DUAL_MEGIDDO_TOL", 1e-9f64, f64);
    let piv_rel = tunable!("ENOMOTO_T_XO_MEGIDDO_PIV", 1e-7f64, f64);
    let ft_max = ft_max_updates(m).min(tunable!("ENOMOTO_T_XO_MEGIDDO_FT_MAX", 300usize, usize).max(1));
    let nb_value = |j: usize, st: Option<NbStatus>| match st {
        Some(NbStatus::Lower) => std.lb[j],
        Some(NbStatus::Upper) => std.ub[j],
        _ => 0.0,
    };
    let compute_s = |y: &[f64], s: &mut [f64]| {
        let mut aty = vec![0.0; n];
        at_y(std, y, &mut aty);
        for j in 0..n {
            s[j] = std.c[j] - aty[j];
        }
    };
    let compute_xb = |lu: &sparse_lu::FtLu, basis_pos: &[Option<usize>], nb_status: &[Option<NbStatus>], xb: &mut [f64]| {
        let mut rhs = std.b.clone();
        for j in 0..n {
            if basis_pos[j].is_some() {
                continue;
            }
            let v = nb_value(j, nb_status[j]);
            if v != 0.0 {
                for &(i, a) in col(std, j) {
                    rhs[i] -= a * v;
                }
            }
        }
        let mut scratch = vec![0.0; m];
        lu.solve_into(&rhs, &mut scratch, xb);
    };
    let mut s = vec![0.0; n];
    compute_s(y, &mut s);
    let mut xb = vec![0.0; m];
    compute_xb(&lu, basis_pos, nb_status, &mut xb);
    // 押し出す基底変数 (被約費用が許容誤差を超える)。
    let mut cand: Vec<usize> = basis.iter().copied().filter(|&j| s[j].abs() > tol_d * (1.0 + std.c[j].abs())).collect();
    // 試作 `ENOMOTO_T_XO_DUAL_PUSH_ORDER` (既定 0 = 基底の並び。analysis/rootlp_ipm_fail_20261105.md): 押し出す順。
    // 1: |s_j| の大きい順、2: |s_j| の小さい順、3: 構造列を先に (スラックを後に)、4: スラックを先に、5: 列の非零の多い順。
    match tunable!("ENOMOTO_T_XO_DUAL_PUSH_ORDER", 0u8, u8) {
        1 => cand.sort_by(|&a, &b| s[b].abs().total_cmp(&s[a].abs())),
        2 => cand.sort_by(|&a, &b| s[a].abs().total_cmp(&s[b].abs())),
        3 => cand.sort_by_key(|&j| (j >= n - m) as u8),
        4 => cand.sort_by_key(|&j| (j < n - m) as u8),
        5 => cand.sort_by_key(|&j| std::cmp::Reverse(col(std, j).len())),
        _ => {}
    }
    let mut kernel = xo_kernel(m, ft_max);
    let mut rho = vec![0.0; m];
    let mut nzr: Vec<usize> = Vec::new();
    let mut alpha = vec![0.0; n];
    let mut touched: Vec<usize> = Vec::new();
    let mut is_touched = vec![false; n];
    let mut d = vec![0.0; m];
    let mut blockers: Vec<(usize, f64, f64)> = Vec::new();
    let (mut pushed, mut pivots, mut skipped) = (0usize, 0usize, 0usize);
    let mut nrefac = 0usize;
    let mut prof = [0.0f64; 4];
    // 更新の内訳 (診断): [FTRAN, 再分解, 被約費用と x_B の計算し直し]
    let mut prof_u = [0.0f64; 3];
    let mut ftran_nnz = 0usize;
    let (mut nzr_sum, mut touched_sum) = (0usize, 0usize);
    // 試作 `ENOMOTO_XO_DUAL_PUSH_FAST=1` (既定では使わない。analysis/rootlp_ipm_fail_20261105.md): (1) 候補の行 `ρ = B^-T e_r` と
    // 非基底列の `α = A_Nᵀ ρ` は基底だけで決まるので、続く `ENOMOTO_T_XO_DUAL_PUSH_BLOCK` 本の分を並列に先に求め、
    // 順に比率テストと更新をする (ピボットが起きたら残りを捨てて求め直す。ピボットは候補の 1 割ほど)。(2) ピボットでは
    // 入る列の `B^-1 a_k` を求めず、FT 更新に要る `a_tilde` (U 段の手前) と `e_tilde` だけを求める。
    // opm2-z10-s4 の根の LP: 候補 12.3 万本の BTRAN・PRICE 52 秒、入る列の FTRAN (結果がほぼ密) 18 秒。
    let fast = env_str!("ENOMOTO_XO_DUAL_PUSH_FAST").is_some_and(|v| v != "0");
    if fast {
        use rayon::prelude::*;
        let block = tunable!("ENOMOTO_T_XO_DUAL_PUSH_BLOCK", 2 * rayon::current_num_threads(), usize).max(1);
        let use_sparse = m >= sparse_lu::sparse_path_min_m();
        // 先読みの枠ごとの作業領域 (一度だけ作って使い回す)
        struct DualWs {
            out: Vec<f64>,
            et: Vec<f64>,
            work: sparse_lu::UnitBtranWork,
            acc: Vec<f64>,
            touched: Vec<usize>,
            rows: Vec<usize>,
        }
        let mut ws: Vec<DualWs> = (0..block)
            .map(|_| DualWs { out: vec![0.0; m], et: vec![0.0; m], work: sparse_lu::UnitBtranWork::new(m), acc: vec![0.0; n], touched: Vec::new(), rows: Vec::new() })
            .collect();
        type Pre = Option<(Vec<(usize, f64)>, Vec<(usize, f64)>)>;
        let mut ci = 0usize;
        let mut nchecks = 0usize;
        while ci < cand.len() {
            nchecks += 1;
            if crate::cancel::is_cancelled() {
                break;
            }
            if Instant::now() > deadline {
                skipped += cand.len() - ci;
                break;
            }
            let hi = (ci + block).min(cand.len());
            let tq = Instant::now();
            let pre: Vec<Pre> = {
                let (lu_r, bp, sr): (&sparse_lu::FtLu, &[Option<usize>], &[f64]) = (&lu, &*basis_pos, &s);
                let len = hi - ci;
                ws[..len]
                    .par_iter_mut()
                    .zip(cand[ci..hi].par_iter())
                    .map(|(w, &j)| {
                        let DualWs { out, et, work, acc, touched, rows } = w;
                        let r = bp[j]?;
                        if sr[j].abs() <= tol_d * (1.0 + std.c[j].abs()) {
                            return None;
                        }
                        if use_sparse {
                            // 非零の行だけを使うので、決定的な手間の時計に長さ m の固定の分を数えない (`ENOMOTO_DSE_UNIT_TICK` の `c`)
                            let _ut = sparse_lu::UnitTickGuard::new('c');
                            lu_r.solve_transpose_unit_work_sparse(r, out, et, work, None);
                        } else {
                            lu_r.solve_transpose_unit_work(r, out, et, work, None);
                        }
                        rows.clear();
                        match work.nonzero_rows() {
                            Some(ix) => rows.extend_from_slice(ix),
                            None => rows.extend((0..m).filter(|&i| out[i] != 0.0)),
                        }
                        let mut rho_l = Vec::with_capacity(rows.len());
                        for &i in rows.iter() {
                            let ri = out[i];
                            if ri == 0.0 {
                                continue;
                            }
                            rho_l.push((i, ri));
                            for &(k, a) in std.rows.row(i) {
                                if bp[k].is_some() {
                                    continue;
                                }
                                if acc[k] == 0.0 {
                                    touched.push(k);
                                }
                                acc[k] += ri * a;
                                if acc[k] == 0.0 {
                                    acc[k] = f64::MIN_POSITIVE; // 打ち消しで 0 になっても一覧から漏らさない
                                }
                            }
                        }
                        let mut al = Vec::with_capacity(touched.len());
                        for &k in touched.iter() {
                            al.push((k, acc[k]));
                            acc[k] = 0.0;
                        }
                        touched.clear();
                        Some((rho_l, al))
                    })
                    .collect()
            };
            prof[0] += tq.elapsed().as_secs_f64();
            let mut next = hi;
            for (off, pr) in pre.into_iter().enumerate() {
                let j = cand[ci + off];
                let Some((rho_l, al)) = pr else { continue };
                let Some(r) = basis_pos[j] else { continue };
                let sj = s[j];
                if sj.abs() <= tol_d * (1.0 + std.c[j].abs()) {
                    continue;
                }
                nzr_sum += rho_l.len();
                touched_sum += al.len();
                let tq = Instant::now();
                let sigma = if sj > 0.0 { 1.0 } else { -1.0 };
                let mut amax = 0.0f64;
                blockers.clear();
                for &(k, a) in &al {
                    let ak = sigma * a;
                    let aa = ak.abs();
                    amax = amax.max(aa);
                    if aa <= 1e-11 {
                        continue;
                    }
                    let num = match nb_status[k] {
                        Some(NbStatus::Lower) if ak > 0.0 => s[k].max(0.0),
                        Some(NbStatus::Upper) if ak < 0.0 => (-s[k]).max(0.0),
                        Some(NbStatus::Zero) => if s[k] * ak > 0.0 { s[k].abs() } else { 0.0 },
                        _ => continue,
                    };
                    if std.lb[k] == std.ub[k] {
                        continue;
                    }
                    blockers.push((k, num, aa));
                }
                let piv_tol = (piv_rel * amax).max(1e-11);
                let mut tmax = sj.abs();
                for &(_, num, aa) in &blockers {
                    if aa > piv_tol {
                        tmax = tmax.min((num + tol_d) / aa);
                    }
                }
                let mut best: Option<(usize, f64)> = None;
                let mut best_piv = 0.0;
                for &(k, num, aa) in &blockers {
                    if aa > piv_tol {
                        let t = num / aa;
                        if t <= tmax && aa > best_piv {
                            best_piv = aa;
                            best = Some((k, t));
                        }
                    }
                }
                let (t, enter) = match best {
                    Some((k, t)) if t < sj.abs() => (t.max(0.0), Some(k)),
                    _ => (sj.abs(), None),
                };
                let leave_status = if sigma > 0.0 { NbStatus::Lower } else { NbStatus::Upper };
                let at_bound = {
                    let bnd = nb_value(j, Some(leave_status));
                    bnd.is_finite() && (xb[r] - bnd).abs() <= 1e-9 * (1.0 + bnd.abs())
                };
                prof[2] += tq.elapsed().as_secs_f64();
                let tq = Instant::now();
                if enter.is_some() && !at_bound {
                    skipped += 1;
                    prof[3] += tq.elapsed().as_secs_f64();
                    continue;
                }
                let theta = sigma * t;
                if theta != 0.0 {
                    for &(i, ri) in &rho_l {
                        y[i] += theta * ri;
                    }
                    for &(k, a) in &al {
                        s[k] -= theta * a;
                    }
                }
                pushed += 1;
                match enter {
                    None => s[j] = 0.0,
                    Some(k) => {
                        s[j] -= theta;
                        s[k] = 0.0;
                        let tu = Instant::now();
                        kernel.btran_row_e_tilde(&lu, r);
                        kernel.ftran_a_tilde_only(&lu, col(std, k));
                        prof_u[0] += tu.elapsed().as_secs_f64();
                        let xk = nb_value(k, nb_status[k]);
                        basis[r] = k;
                        basis_pos[k] = Some(r);
                        basis_pos[j] = None;
                        nb_status[k] = None;
                        nb_status[j] = Some(leave_status);
                        xb[r] = xk;
                        pivots += 1;
                        if kernel.update_and_check(&mut lu, r).is_due() {
                            nrefac += 1;
                            let tu = Instant::now();
                            lu = match factorize_basis(std, basis_pos, Some(&lu)) {
                                Some(f) => f,
                                None => {
                                    basis[r] = j;
                                    basis_pos[j] = Some(r);
                                    basis_pos[k] = None;
                                    nb_status[j] = None;
                                    nb_status[k] = Some(if s[k] >= 0.0 && std.lb[k].is_finite() { NbStatus::Lower } else { nearest_bound(std, k, xk) });
                                    pivots -= 1;
                                    skipped += 1;
                                    factorize_basis(std, basis_pos, None)?
                                }
                            };
                            kernel = xo_kernel(m, ft_max);
                            prof_u[1] += tu.elapsed().as_secs_f64();
                            let tu = Instant::now();
                            compute_s(y, &mut s);
                            compute_xb(&lu, basis_pos, nb_status, &mut xb);
                            prof_u[2] += tu.elapsed().as_secs_f64();
                        }
                        // 基底が変わった: 先に求めた残りは使えない
                        next = ci + off + 1;
                        prof[3] += tq.elapsed().as_secs_f64();
                        break;
                    }
                }
                prof[3] += tq.elapsed().as_secs_f64();
            }
            ci = next;
        }
        if debug {
            let ns = cand.iter().filter(|&&j| j >= n - m).count();
            eprintln!("CROSSOVER dual push fast: blocks={nchecks} block={block} candidates: slack {ns} structural {}", cand.len() - ns);
        }
    }
    for (ci, &j) in cand.iter().enumerate() {
        if fast {
            break;
        }
        if ci % 64 == 0 && crate::cancel::is_cancelled() {
            break;
        }
        if ci % 16 == 0 && Instant::now() > deadline {
            skipped += cand.len() - ci;
            break;
        }
        let Some(r) = basis_pos[j] else { continue };
        let sj = s[j];
        if sj.abs() <= tol_d * (1.0 + std.c[j].abs()) {
            continue;
        }
        let sigma = if sj > 0.0 { 1.0 } else { -1.0 };
        let tq = Instant::now();
        kernel.btran_row(&lu, r, &mut rho);
        kernel.btran_rows_into(&rho, &mut nzr);
        prof[0] += tq.elapsed().as_secs_f64();
        nzr_sum += nzr.len();
        let tq = Instant::now();
        // PRICE: 非基底列の α_k = ρᵀ a_k (行形式で ρ の非零の行だけ)。
        for &i in &nzr {
            let ri = rho[i];
            if ri == 0.0 {
                continue;
            }
            for &(k, a) in std.rows.row(i) {
                if basis_pos[k].is_some() {
                    continue;
                }
                if !is_touched[k] {
                    is_touched[k] = true;
                    touched.push(k);
                }
                alpha[k] += ri * a;
            }
        }
        prof[1] += tq.elapsed().as_secs_f64();
        touched_sum += touched.len();
        let tq = Instant::now();
        // 比率テスト: 1 回の走査で塞ぎうる列 (`s_k` が符号を変える向きの列) と歩幅を集め、その一覧で Harris の 2 段を行う。
        // 非基底列 `k` は `θ = σ t` の動きで `s_k - t σ α_k` になる。
        let mut amax = 0.0f64;
        blockers.clear();
        for &k in &touched {
            let ak = sigma * alpha[k];
            let aa = ak.abs();
            amax = amax.max(aa);
            if aa <= 1e-11 {
                continue;
            }
            // (そのままの歩幅の分子, |α|)。上下限が等しい列は塞がない。
            let num = match nb_status[k] {
                Some(NbStatus::Lower) if ak > 0.0 => s[k].max(0.0),
                Some(NbStatus::Upper) if ak < 0.0 => (-s[k]).max(0.0),
                Some(NbStatus::Zero) => if s[k] * ak > 0.0 { s[k].abs() } else { 0.0 },
                _ => continue,
            };
            if std.lb[k] == std.ub[k] {
                continue;
            }
            blockers.push((k, num, aa));
        }
        let piv_tol = (piv_rel * amax).max(1e-11);
        let mut tmax = sj.abs();
        for &(_, num, aa) in &blockers {
            if aa > piv_tol {
                tmax = tmax.min((num + tol_d) / aa);
            }
        }
        let mut best: Option<(usize, f64)> = None;
        let mut best_piv = 0.0;
        for &(k, num, aa) in &blockers {
            if aa > piv_tol {
                let t = num / aa;
                if t <= tmax && aa > best_piv {
                    best_piv = aa;
                    best = Some((k, t));
                }
            }
        }
        let (t, enter) = match best {
            Some((k, t)) if t < sj.abs() => (t.max(0.0), Some(k)),
            _ => (sj.abs(), None),
        };
        // 入れ替えるなら `j` は `σ` の側の境界にあること (主の値を変えないため)。
        let leave_status = if sigma > 0.0 { NbStatus::Lower } else { NbStatus::Upper };
        let at_bound = {
            let bnd = nb_value(j, Some(leave_status));
            bnd.is_finite() && (xb[r] - bnd).abs() <= 1e-9 * (1.0 + bnd.abs())
        };
        prof[2] += tq.elapsed().as_secs_f64();
        let tq = Instant::now();
        if enter.is_some() && !at_bound {
            skipped += 1;
        } else {
            let theta = sigma * t;
            if theta != 0.0 {
                for &i in &nzr {
                    y[i] += theta * rho[i];
                }
                for &k in &touched {
                    s[k] -= theta * alpha[k];
                }
            }
            pushed += 1;
            match enter {
                None => s[j] = 0.0,
                Some(k) => {
                    s[j] -= theta;
                    s[k] = 0.0;
                    let tu = Instant::now();
                    ftran_nnz += kernel.ftran_col(&lu, col(std, k), &mut d);
                    prof_u[0] += tu.elapsed().as_secs_f64();
                    let xk = nb_value(k, nb_status[k]);
                    basis[r] = k;
                    basis_pos[k] = Some(r);
                    basis_pos[j] = None;
                    nb_status[k] = None;
                    nb_status[j] = Some(leave_status);
                    xb[r] = xk;
                    pivots += 1;
                    if kernel.update_and_check(&mut lu, r).is_due() {
                        nrefac += 1;
                        let tu = Instant::now();
                        lu = match factorize_basis(std, basis_pos, Some(&lu)) {
                            Some(f) => f,
                            None => {
                                // 入れた列で基底が特異になった: この入れ替えだけを取り消す (`j` を基底に戻す)。
                                basis[r] = j;
                                basis_pos[j] = Some(r);
                                basis_pos[k] = None;
                                nb_status[j] = None;
                                nb_status[k] = Some(if s[k] >= 0.0 && std.lb[k].is_finite() { NbStatus::Lower } else { nearest_bound(std, k, xk) });
                                pivots -= 1;
                                skipped += 1;
                                factorize_basis(std, basis_pos, None)?
                            }
                        };
                        kernel = xo_kernel(m, ft_max);
                        prof_u[1] += tu.elapsed().as_secs_f64();
                        let tu = Instant::now();
                        // 増分の誤差を消す。
                        compute_s(y, &mut s);
                        compute_xb(&lu, basis_pos, nb_status, &mut xb);
                        prof_u[2] += tu.elapsed().as_secs_f64();
                    }
                }
            }
        }
        prof[3] += tq.elapsed().as_secs_f64();
        for &k in &touched {
            alpha[k] = 0.0;
            is_touched[k] = false;
        }
        touched.clear();
    }
    let lu = factorize_basis(std, basis_pos, Some(&lu))?;
    if debug {
        eprintln!(
            "CROSSOVER dual megiddo: candidates={} pushed={pushed} pivots={pivots} skipped={skipped} refactors={nrefac} t={:.2}s (btran {:.2} price {:.2} ratio {:.2} update {:.2} (ftran {:.2} refactor {:.2} recompute {:.2}); avg |rho| {:.0} touched {:.0} ftran nnz {:.0})",
            cand.len(),
            t_push.elapsed().as_secs_f64(), prof[0], prof[1], prof[2], prof[3], prof_u[0], prof_u[1], prof_u[2], nzr_sum as f64 / pushed.max(1) as f64, touched_sum as f64 / pushed.max(1) as f64,
            ftran_nnz as f64 / pivots.max(1) as f64
        );
    }
    Some(DualPushResult { lu, pushed, pivots, skipped })
}

/// 値 `v` に近い方の有限の境界 (自由列は 0)。基底から外した列の非基底の状態に使う。
fn nearest_bound(std: &StdForm, j: usize, v: f64) -> NbStatus {
    let (l, u) = (std.lb[j], std.ub[j]);
    if l.is_finite() && (!u.is_finite() || v - l <= u - v) {
        NbStatus::Lower
    } else if u.is_finite() {
        NbStatus::Upper
    } else {
        NbStatus::Zero
    }
}

/// 優先順に列を受け取り、一次独立なら基底に加える左から順の疎 LU (Gilbert–Peierls)。
/// `L` の列 `k` はピボット行 `piv[k]` と、受理時点の未ピボット行での乗数を持つ。
/// `ENOMOTO_IPM_G5CANCEL` (src/interior_point/kkt.rs と同じ環境変数、既定で使う): `k` を数え、16 回ごとに止めの合図
/// ([`crate::cancel::is_cancelled`]) を見る。立っていれば `true` (呼び手はクロスオーバーを諦める)
fn g5cancel_tick(k: &mut usize) -> bool {
    *k += 1;
    let hit = *k % 16 == 0 && env_def!("ENOMOTO_IPM_G5CANCEL", "1").is_some() && crate::cancel::is_cancelled();
    if hit {
        crate::interior_point::kkt::g5cancel_note("the crossover basis selection");
    }
    hit
}

/// 試作 `ENOMOTO_XO_LI_LU`: Markowitz 消去の用意の手間の見積もり (候補の非零 1 個・行 1 本あたり、消去で触れる L の非零の数に直した値)。
const LI_LU_SETUP_WORK: f64 = 20.0;

struct BasisSelector {
    m: usize,
    /// しきい値つきの部分ピボットの比 ([`prm::LI_PIV_REL`])。
    piv_rel: f64,
    /// 次の [`Self::try_add`] で優先するピボット行 (数値的に十分大きいとき。マッチングで決めた行)。
    pref_row: Option<usize>,
    /// 診断用の数え上げ (`ENOMOTO_DEBUG_CROSSOVER`): 三角求解でたどった L の列の数、消去で触れた L の非零の数、
    /// 作った L の非零の数、未ピボット行の走査の長さ。
    stat: [u64; 4],
    chosen: Vec<usize>,
    is_chosen: Vec<bool>,
    piv: Vec<usize>,
    lcols: Vec<Vec<(usize, f64)>>,
    pivot_of_row: Vec<usize>,
    // 作業領域
    xw: Vec<f64>,
    mark_row: Vec<bool>,
    nz_rows: Vec<usize>,
    visited: Vec<u32>,
    epoch: u32,
    /// 行の非零の数 (ピボット行の選択でフィルを抑える目安。空なら最大成分の行を選ぶ)。
    row_cnt: Vec<u32>,
    topo: Vec<usize>,
    stack: Vec<(usize, usize)>,
}

impl BasisSelector {
    fn new(m: usize, n: usize) -> Self {
        let piv_rel = if m >= tunable!("ENOMOTO_T_XO_LI_PIV_REL_BIG_M", prm::LI_PIV_REL_BIG_M, usize) {
            tunable!("ENOMOTO_T_XO_LI_PIV_REL_BIG", prm::LI_PIV_REL_BIG, f64)
        } else {
            tunable!("ENOMOTO_T_XO_LI_PIV_REL", prm::LI_PIV_REL, f64)
        };
        BasisSelector {
            m,
            piv_rel,
            pref_row: None,
            stat: [0; 4],
            chosen: Vec::with_capacity(m),
            is_chosen: vec![false; n],
            piv: Vec::with_capacity(m),
            lcols: Vec::with_capacity(m),
            pivot_of_row: vec![usize::MAX; m],
            xw: vec![0.0; m],
            mark_row: vec![false; m],
            nz_rows: Vec::new(),
            visited: Vec::new(),
            epoch: 0,
            row_cnt: Vec::new(),
            topo: Vec::new(),
            stack: Vec::new(),
        }
    }

    /// Markowitz 消去で選んだ列 (候補 `cand` の番号) とその L を、ここまでに受理した列として引き継ぐ (空の状態で呼ぶ)。
    fn preload(&mut self, cand: &[usize], l: sparse_lu::MarkowitzColumnSelector) {
        debug_assert!(self.chosen.is_empty());
        for (k, &(i, c)) in l.pivots.iter().enumerate() {
            self.chosen.push(cand[c]);
            self.is_chosen[cand[c]] = true;
            self.piv.push(i);
            self.pivot_of_row[i] = k;
        }
        self.stat[2] = l.l_cols.iter().map(|c| c.len() as u64).sum();
        self.lcols = l.l_cols;
    }

    fn full(&self) -> bool {
        self.chosen.len() >= self.m
    }

    fn row_pivoted(&self, i: usize) -> bool {
        self.pivot_of_row[i] != usize::MAX
    }

    fn touch(&mut self, i: usize) {
        if !self.mark_row[i] {
            self.mark_row[i] = true;
            self.nz_rows.push(i);
        }
    }

    /// 列 `a` (変数 `j`) を試し、一次独立なら受理して `true`。
    fn try_add(&mut self, j: usize, a: &[(usize, f64)]) -> bool {
        // 単位列などで、触れる行がどれもピボット済みでなければ消去は不要。
        self.epoch += 1;
        if self.visited.len() < self.lcols.len() {
            self.visited.resize(self.lcols.len(), 0);
        }
        // DFS で到達する L の列を求め、逆後順 (位相順) に並べる。
        self.topo.clear();
        for &(i, _) in a {
            let k0 = self.pivot_of_row[i];
            if k0 == usize::MAX || self.visited[k0] == self.epoch {
                continue;
            }
            self.visited[k0] = self.epoch;
            self.stack.push((k0, 0));
            while let Some(&mut (k, ref mut pos)) = self.stack.last_mut() {
                let lc = &self.lcols[k];
                let mut pushed = false;
                while *pos < lc.len() {
                    let r = lc[*pos].0;
                    *pos += 1;
                    let k2 = self.pivot_of_row[r];
                    if k2 != usize::MAX && self.visited[k2] != self.epoch {
                        self.visited[k2] = self.epoch;
                        self.stack.push((k2, 0));
                        pushed = true;
                        break;
                    }
                }
                if !pushed {
                    self.topo.push(k);
                    self.stack.pop();
                }
            }
        }
        let mut amax = 0.0f64;
        for &(i, v) in a {
            self.xw[i] += v;
            self.touch(i);
            amax = amax.max(v.abs());
        }
        self.stat[0] += self.topo.len() as u64;
        // 位相順 (逆後順) に消去
        for t in (0..self.topo.len()).rev() {
            let k = self.topo[t];
            let xp = self.xw[self.piv[k]];
            if xp == 0.0 {
                continue;
            }
            self.stat[1] += self.lcols[k].len() as u64;
            for idx in 0..self.lcols[k].len() {
                let (r, l) = self.lcols[k][idx];
                self.xw[r] -= l * xp;
                self.touch(r);
            }
        }
        self.stat[3] += self.nz_rows.len() as u64;
        // 未ピボット行での最大成分
        let mut best = (0.0f64, usize::MAX);
        for &i in &self.nz_rows {
            if self.pivot_of_row[i] == usize::MAX && self.xw[i].abs() > best.0 {
                best = (self.xw[i].abs(), i);
            }
        }
        let ok = best.1 != usize::MAX && best.0 > tunable!("ENOMOTO_T_XO_LI_TOL", prm::LI_TOL, f64) * amax.max(1.0);
        if ok {
            // しきい値つきの部分ピボット: 最大成分の `LI_PIV_REL` 倍以上の行のうち、非零の少ない行を選ぶ (フィルを抑える。
            // 最大成分の行だけでは qap15 で基底の選択に 26 秒かかった)。
            let mut p = best.1;
            let thr_pref = self.piv_rel * best.0;
            if let Some(r) = self.pref_row.filter(|&r| self.pivot_of_row[r] == usize::MAX && self.xw[r].abs() >= thr_pref && self.mark_row[r]) {
                p = r;
            } else if !self.row_cnt.is_empty() {
                let thr = self.piv_rel * best.0;
                let mut bc = self.row_cnt[p];
                for &i in &self.nz_rows {
                    if self.pivot_of_row[i] == usize::MAX && self.xw[i].abs() >= thr && self.row_cnt[i] < bc {
                        bc = self.row_cnt[i];
                        p = i;
                    }
                }
            }
            let pv = self.xw[p];
            let mut lc = Vec::new();
            for &i in &self.nz_rows {
                if i != p && self.pivot_of_row[i] == usize::MAX {
                    let v = self.xw[i] / pv;
                    if v.abs() > 1e-14 {
                        lc.push((i, v));
                    }
                }
            }
            let k = self.lcols.len();
            self.stat[2] += lc.len() as u64;
            self.lcols.push(lc);
            self.piv.push(p);
            self.pivot_of_row[p] = k;
            self.chosen.push(j);
            self.is_chosen[j] = true;
        }
        for &i in &self.nz_rows {
            self.xw[i] = 0.0;
            self.mark_row[i] = false;
        }
        self.nz_rows.clear();
        ok
    }
}

#[cfg(test)]
mod dense_ratio_tests {
    use super::DenseRatio;

    /// [`DenseRatio::run`] は、非零行の一覧を順に回す比率テスト ([`super::megiddo_push`] の `ratio` の 2 段) と同じ上限・同じ候補を返す
    /// (無限の境界・僅かに外れた基底・同じ歩幅の並び・許容の境目を混ぜる)
    #[test]
    fn matches_the_row_by_row_ratio_test() {
        let mut st = 0x9e3779b97f4a7c15u64;
        let mut rnd = |n: u64| {
            st ^= st << 13;
            st ^= st >> 7;
            st ^= st << 17;
            (st >> 11) % n
        };
        let (tol_p, piv_rel, inf) = (1e-9, 1e-7, f64::INFINITY);
        let mut found = 0;
        for _ in 0..4000 {
            let m = 1 + rnd(400) as usize;
            let dv = [0.0, -0.0, 1.0, -1.0, 0.5, -0.25, 1e-12, -3e-8, 7.0, -1e3, 1e-3];
            let gv = [0.0, 1.0, 2.0, 1e-9, 5e-10, -1e-9, -1e-10, 1e-15, 0.3, 40.0, inf];
            let zeros = rnd(10);
            let near = rnd(12);
            let d: Vec<f64> = (0..m).map(|_| if rnd(10) < zeros { 0.0 } else { dv[rnd(11) as usize] * (1.0 + rnd(3) as f64 * 1e-9) }).collect();
            let xb: Vec<f64> = (0..m).map(|_| rnd(5) as f64 * 0.1).collect();
            let mut gap = |rnd: &mut dyn FnMut(u64) -> u64| if rnd(12) < near { gv[rnd(11) as usize] } else { 100.0 + rnd(50) as f64 };
            let lo: Vec<f64> = xb.iter().map(|x| x - gap(&mut rnd)).collect();
            let hi: Vec<f64> = xb.iter().map(|x| x + gap(&mut rnd)).collect();
            let own = [0.0, 1.0, inf, 1e-10, 25.0][rnd(5) as usize];
            for sigma in [1.0, -1.0] {
                let dmax = d.iter().fold(0.0f64, |a, v| a.max(v.abs()));
                let piv = (piv_rel * dmax).max(1e-11);
                let mut tmax = f64::max(own, 0.0) + tol_p;
                let bnd = |k: usize, tol: f64| {
                    let dk = -sigma * d[k];
                    let (b, g) = if dk < 0.0 { (lo[k], xb[k] - lo[k]) } else { (hi[k], hi[k] - xb[k]) };
                    (dk.abs() > piv && b.is_finite()).then(|| ((g + tol).max(0.0) / dk.abs(), dk.abs(), dk > 0.0))
                };
                for k in 0..m {
                    if let Some((t, ..)) = bnd(k, tol_p) {
                        tmax = tmax.min(t);
                    }
                }
                let mut best: Option<(usize, f64, bool)> = None;
                let mut bp = 0.0;
                if tmax.is_finite() {
                    for k in 0..m {
                        if let Some((t, a, up)) = bnd(k, 0.0) {
                            if t <= tmax && a > bp {
                                bp = a;
                                best = Some((k, t, up));
                            }
                        }
                    }
                }
                let q = DenseRatio { d: &d, xb: &xb, lo: &lo, hi: &hi };
                for got in [q.run(sigma, own, tol_p, piv_rel, &mut Vec::new()), q.run_body(sigma, own, tol_p, piv_rel, &mut Vec::new())] {
                    assert_eq!(got.0.to_bits(), tmax.to_bits());
                    assert_eq!(got.1.map(|(k, t, u)| (k, t.to_bits(), u)), best.map(|(k, t, u)| (k, t.to_bits(), u)));
                }
                found += best.is_some() as usize;
            }
        }
        assert!(found > 1000);
    }
}
