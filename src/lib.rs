//! ENOMOTO-Solver の Rust コア (Python 拡張モジュール `enomoto_solver._core`)。
//!
//! 線形最適化問題 (LP) と混合整数最適化問題 (MIP) を解く。モジュール構成:
//!
//!   - `types` — 各層で共有するデータ型 (変数・目的関数・制約・求解結果など)。
//!   - `model` — PyO3 の入口 `PyModel`。Python 側 `Model` からの入力を検証して保持する。
//!   - `solver` — LP を選択されたエンジンへ振り分け、目的関数値を復元する薄い層。
//!   - `mip` — 整数変数を含む問題のための深さ優先の分枝限定法 (`solver` の上に乗る)。
//!   - `simplex` (+ `simplex::lu`, `simplex::slope_intercept_dual`) — 既定の LP エンジン。
//!     現在は傾き・切片二段解法のエンジンだけを含む (古典的な双対単体法は削除済み)。
//!   - `presolve` (+ `presolve/*`) — 前処理 (スケーリング、冗長行の除去、制約伝播、
//!     各種の変数消去) と、その後処理 (消去した変数の値の復元)。
//!   - `interior_point` (+ `qp`, `kkt`) — IP-PMM 内点法。既定では使われず、
//!     `Model.solve(lp_solver="interior")` を指定したときだけ呼ばれる。
//!   - `sparse` — 疎行列 (CSR/CSC)・疎ベクトル・疎アキュムレータなど疎データ構造の一式。
//!   - `graph` — 二部マッチング・強連結成分分解などのグラフアルゴリズム。
//!   - `params` — 閾値・許容誤差・反復上限などの調整用定数をすべて集約したもの。
//!   - `phase_timing` — 求解の節目 (前処理の終わり、段階 A/B の結論) の時刻の記録 (計測用)。
//!
//! `src/legacy/` は最初期の実装の残骸で、コンパイル対象外 (`mod` 宣言なし)。
//! 開発経緯は `docs/improvement_history.md` などを参照。

/// 数値の調整用パラメータを環境変数から読む (プロセスごとに 1 回だけ読み、
/// `OnceLock` にキャッシュする)。未設定・解釈不能なら `$default` を返す。
/// 再ビルドなしで閾値の A/B 比較をするためのもの。既定値は調整済みの値。
macro_rules! tunable {
    ($name:literal, $default:expr, $t:ty) => {{
        // 呼び出し箇所ごとの、環境変数の値のキャッシュ。既定の値は覚えない: 引数や問題の大きさで決まる既定 (`tries`・`m / 50` など) を覚えると、
        // プロセスで最初に解いた問題の値が次の問題に残る (scripts/lp_fuzz_wide.py の MIP の種 802 → 804、analysis/widecoef_20261224 の 34 節)
        static V: std::sync::OnceLock<Option<$t>> = std::sync::OnceLock::new();
        match *V.get_or_init(|| std::env::var($name).ok().and_then(|s| s.parse::<$t>().ok())) {
            Some(v) => v,
            None => $default,
        }
    }};
}

thread_local! {
    /// Feasibility Jump 用の問題を作る前処理の中か (`ENOMOTO_MIP_FJ_P3`、既定): このスレッドだけで不等式行の列シングルトン・
    /// 目的を定める連続列の消去・FJ の点の LP 修復・双対の推論による境界の締め付けを使う (それぞれを全体で使う試作
    /// `ENOMOTO_MIP_INEQ_SINGLETON`・`_CS_OBJ_PIVOT`・`_FJ_LP_REPAIR`・`_DUAL_UB` は 2026-11-18 に削除)
    static FJ_P3_FORCE: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// [`FJ_P3_FORCE`] が立っているか。
pub(crate) fn fj_p3_force() -> bool {
    FJ_P3_FORCE.with(|c| c.get())
}

/// [`FJ_P3_FORCE`] を立てる・下ろす。
pub(crate) fn set_fj_p3_force(on: bool) {
    FJ_P3_FORCE.with(|c| c.set(on));
}

/// 環境変数 (フラグや文字列設定) をプロセスごとに 1 回だけ読み、`OnceLock` に
/// キャッシュして `Option<&'static str>` で返す。求解中に何度も参照される
/// `ENOMOTO_*` フラグの読み取りコストを避けるため。
/// 初回読み取り後に `std::env::set_var` で変えても反映されない
/// (フラグはプロセス起動前に設定すること)。
macro_rules! env_str {
    ($name:literal) => {{
        // 呼び出し箇所ごとの値のキャッシュ
        static V: std::sync::OnceLock<Option<String>> = std::sync::OnceLock::new();
        V.get_or_init(|| std::env::var($name).ok()).as_deref()
    }};
}

/// 既定で入っている切り替えの環境変数を読む ([`env_str!`] と同じくキャッシュする)。付けていなければ `$default`、
/// `0` か `off` なら `None` (切る)、それ以外ならその値。既定が `0`・`off` のときも、付けなければ `None` (付けて切るのと同じ)。
/// 2026-12-28 より前は、既定が `0` でも付けなければ `Some("0")` を返していて、承認した形と違う動きになることがあった
/// (`ENOMOTO_MIP_ALNS_ARMS`、analysis/alnsarms_20261226/README.md)。既定にした切り替え (fix9pe、2026-10-24。
/// analysis/heur_ls_20261023/bench10_results.md) に使う
macro_rules! env_def {
    ($name:literal, $default:literal) => {{
        static V: std::sync::OnceLock<Option<String>> = std::sync::OnceLock::new();
        V.get_or_init(|| match std::env::var($name) {
            Ok(v) if v == "0" || v == "off" => None,
            Ok(v) => Some(v),
            Err(_) if $default == "0" || $default == "off" => None,
            Err(_) => Some($default.to_string()),
        })
        .as_deref()
    }};
}

/// 試作 `ENOMOTO_IPM_ADAPT=1` (既定オフ、analysis/lpcap_20270102): 内点法の系・初期点・止め方・因子の上限を固定値でなく手間と空きメモリで決める
/// 6 つの切り替え (`ENOMOTO_IPM_FACTOR_FIT`・`INIT_PICK`・`KKT_WORK`・`LDLT_BLOCK`・`AUG_LB`・`PROGRESS`) をまとめて入れる
pub(crate) fn ipm_adapt() -> bool {
    env_def!("ENOMOTO_IPM_ADAPT", "0").is_some_and(|v| v == "1")
}

/// [`ipm_adapt`] の中の 1 つを読む。個別の環境変数は診断用で、付ければそちらが勝つ (`1` で入、ほかは切)
macro_rules! ipm_switch {
    ($name:literal) => {
        env_str!($name).map_or_else($crate::ipm_adapt, |v| v == "1")
    };
}

/// 開発用の診断の行 (標準エラー) を出すか: `ENOMOTO_MIP_LOG` を付けたときだけ
pub(crate) fn diag_on() -> bool {
    env_str!("ENOMOTO_MIP_LOG").is_some()
}

/// 既定で入っている機能の診断の行を標準エラーに出す ([`diag_on`] のときだけ。書式は `eprintln!` と同じ)。
/// 前は環境変数なしでも、`Model.solve(log=False)` でも画面に出ていた
macro_rules! diag_log {
    ($($t:tt)*) => {{
        if $crate::diag_on() {
            eprintln!($($t)*);
        }
    }};
}

/// 利用者向けのログを 1 行出す ([`log::line`]。`Model.solve(log=True)` のときだけ。書式は `format!` と同じ)。
macro_rules! user_log {
    ($($t:tt)*) => {{
        if $crate::log::enabled() {
            $crate::log::line(&format!($($t)*));
        }
    }};
}

pub mod fixhash;
mod cancel;
mod graph;
mod log;
mod memguard;
mod interior_point;
mod mip;
mod model;
mod mps;
mod noconst;
mod noconst_pre;
mod params;
mod phase_timing;
mod presolve;
mod simplex;
mod solve_id;
mod solver;
mod solvestack;
mod sparse;
mod ticks;
mod tinycoef;
mod types;

use pyo3::prelude::*;
use crate::params::alloc::MIMALLOC_SIZE_LIMIT;

/// Rust 側のグローバルアロケータ。小さいブロック (`MIMALLOC_SIZE_LIMIT` バイト未満) は
/// mimalloc、大きいブロックはシステムアロケータに割り当てる。
///
/// 前処理が短命の小さな確保を大量に行うため、それを mimalloc で安くしつつ、
/// 単体法の大きな密作業ベクトルはシステムアロケータのままにしている (Linux。Windows は
/// システムアロケータの錠で MIP の木のスレッドが並ぶので全部 mimalloc、`MIMALLOC_SIZE_LIMIT` を参照)。
/// 振り分けはレイアウトのサイズだけで決まるので、`dealloc` は必ず確保した側に届く。
/// しきい値をまたぐ `realloc` は、新しい側で確保 → コピー → 古い側で解放する。
/// 数値結果はアドレスに依存しないので影響しない。
struct SplitAlloc;

unsafe impl std::alloc::GlobalAlloc for SplitAlloc {
    /// サイズに応じて mimalloc かシステムアロケータで確保する。
    #[inline]
    unsafe fn alloc(&self, layout: std::alloc::Layout) -> *mut u8 {
        if layout.size() < MIMALLOC_SIZE_LIMIT {
            mimalloc::MiMalloc.alloc(layout)
        } else {
            std::alloc::System.alloc(layout)
        }
    }
    /// ゼロ初期化付きの確保。振り分けは `alloc` と同じ。
    #[inline]
    unsafe fn alloc_zeroed(&self, layout: std::alloc::Layout) -> *mut u8 {
        if layout.size() < MIMALLOC_SIZE_LIMIT {
            mimalloc::MiMalloc.alloc_zeroed(layout)
        } else {
            std::alloc::System.alloc_zeroed(layout)
        }
    }
    /// 解放。確保時と同じ基準でアロケータを選ぶので、必ず確保した側に返る。
    #[inline]
    unsafe fn dealloc(&self, ptr: *mut u8, layout: std::alloc::Layout) {
        if layout.size() < MIMALLOC_SIZE_LIMIT {
            mimalloc::MiMalloc.dealloc(ptr, layout)
        } else {
            std::alloc::System.dealloc(ptr, layout)
        }
    }
    /// 再確保。新旧サイズが同じ側なら、そのアロケータの `realloc` をそのまま使う。
    /// しきい値をまたぐ場合は新しい側で確保し、内容をコピーして古い側で解放する。
    #[inline]
    unsafe fn realloc(&self, ptr: *mut u8, layout: std::alloc::Layout, new_size: usize) -> *mut u8 {
        // 旧/新ブロックがそれぞれ mimalloc 側 (小) かどうか
        let old_small = layout.size() < MIMALLOC_SIZE_LIMIT;
        let new_small = new_size < MIMALLOC_SIZE_LIMIT;
        if old_small && new_small {
            return mimalloc::MiMalloc.realloc(ptr, layout, new_size);
        }
        if !old_small && !new_small {
            return std::alloc::System.realloc(ptr, layout, new_size);
        }
        let new_layout = std::alloc::Layout::from_size_align_unchecked(new_size, layout.align());
        let new_ptr = self.alloc(new_layout);
        if !new_ptr.is_null() {
            std::ptr::copy_nonoverlapping(ptr, new_ptr, layout.size().min(new_size));
            self.dealloc(ptr, layout);
        }
        new_ptr
    }
}

/// このクレート全体で使うグローバルアロケータ (`SplitAlloc`)。
#[global_allocator]
static GLOBAL: SplitAlloc = SplitAlloc;

use model::PyModel;

/// 直近の LP 求解の節目の時刻 `[(名前, 開始からの秒), ...]` (`phase_timing` 参照)。
#[pyfunction]
fn last_solve_events() -> Vec<(&'static str, f64)> {
    phase_timing::events()
}

/// 整数最適化の木の探索に使えるスレッドの数の上限 (このプロセスが使える CPU の数。環境変数
/// `ENOMOTO_MIP_MAX_THREADS` でさらに小さくできる)。
#[pyfunction]
fn max_threads() -> usize {
    mip::max_threads()
}

/// `Model.solve` で `threads` を指定しないときのスレッドの数 (使える CPU の数 + 1 の半分)。
#[pyfunction]
fn default_threads() -> usize {
    mip::default_threads()
}

/// この CPU が x86-64-v3 (AVX2・FMA・BMI1/2・LZCNT・MOVBE・F16C と、v2 の SSE3〜SSE4.2・POPCNT・CMPXCHG16B) を
/// 実行時に使えるか。`is_x86_feature_detected!` は OS が AVX のレジスタを保存するか (OSXSAVE・XCR0) も見る。
/// x86-64 以外では常に false。`__init__.py` がこれを見て、wheel に v3 向けの `_core_v3` があればそちらを読む
/// (analysis/buildopt_20261122)。この関数のある .so 自体は基本の命令だけで作るので、どの CPU でも呼べる。
#[pyfunction]
fn cpu_x86_64_v3() -> bool {
    #[cfg(target_arch = "x86_64")]
    {
        std::arch::is_x86_feature_detected!("sse3")
            && std::arch::is_x86_feature_detected!("ssse3")
            && std::arch::is_x86_feature_detected!("sse4.1")
            && std::arch::is_x86_feature_detected!("sse4.2")
            && std::arch::is_x86_feature_detected!("popcnt")
            && std::arch::is_x86_feature_detected!("cmpxchg16b")
            && std::arch::is_x86_feature_detected!("avx")
            && std::arch::is_x86_feature_detected!("avx2")
            && std::arch::is_x86_feature_detected!("bmi1")
            && std::arch::is_x86_feature_detected!("bmi2")
            && std::arch::is_x86_feature_detected!("fma")
            && std::arch::is_x86_feature_detected!("f16c")
            && std::arch::is_x86_feature_detected!("lzcnt")
            && std::arch::is_x86_feature_detected!("movbe")
    }
    #[cfg(not(target_arch = "x86_64"))]
    {
        false
    }
}

/// この .so を作ったときの命令の水準: AVX2・FMA・BMI2 を前提に作っていれば "x86-64-v3"、そうでなければ "base"
/// (読み分けの確かめ用)。
#[pyfunction]
fn build_cpu_level() -> &'static str {
    if cfg!(all(target_feature = "avx2", target_feature = "fma", target_feature = "bmi2")) {
        "x86-64-v3"
    } else {
        "base"
    }
}

/// Python 拡張モジュール `enomoto_solver._core` の初期化。`PyModel` クラスと
/// `last_solve_events` を登録し、`__version__` に Cargo.toml の版 (ビルドしたときの値) を入れる。
#[pymodule]
fn _core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add("__version__", env!("CARGO_PKG_VERSION"))?;
    m.add_class::<PyModel>()?;
    m.add_class::<model::ColumnNames>()?;
    m.add_function(wrap_pyfunction!(last_solve_events, m)?)?;
    m.add_function(wrap_pyfunction!(max_threads, m)?)?;
    m.add_function(wrap_pyfunction!(default_threads, m)?)?;
    m.add_function(wrap_pyfunction!(cpu_x86_64_v3, m)?)?;
    m.add_function(wrap_pyfunction!(build_cpu_level, m)?)?;
    Ok(())
}

#[cfg(test)]
mod tunable_tests {
    /// 引数で決まる既定を、最初の呼び出しの値のまま覚えない (続けて解いたとき、前の問題の値が残っていた)
    #[test]
    fn tunable_does_not_remember_a_runtime_default() {
        let f = |d: usize| tunable!("ENOMOTO_T_TEST_RUNTIME_DEFAULT", d, usize);
        assert_eq!((f(3), f(1), f(2)), (3, 1, 2));
    }
}
