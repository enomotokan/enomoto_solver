//! IP-PMM の Newton 方程式 (KKT 系) の疎な組み立てと求解。
//!
//! `A` と `G` は faer の CSR (`SparseRowMat`) のまま扱い、密行列には変換しない。
//! 初期化と各 Newton 反復で解く KKT 系はすべて同じブロック形
//!
//!   [ top_diag*I      A^T          G^T         ]
//!   [   A          mid_diag*I       0          ]
//!   [   G              0       diag(bottom)    ]
//!
//! で、対称準定値 (Vanderbei) なので faer の疎 Cholesky 系 (記号分解
//! `factorize_symbolic_cholesky` + 数値 LDLᵀ `factorize_numeric_ldlt`) で分解する。
//! simplicial/supernodal の選択と AMD 順序付けは faer が自動で行う。
//!
//! 呼び出しごとに変わるのは対角ブロックの値だけなので、非零パターン・AMD 順序・
//! 記号分解・作業バッファは最初の `solve_into` で一度だけ作って `Setup` に保持し、
//! 以後は値の上書きと数値分解・求解だけを行う (呼び出しごとの確保は
//! `symbolic_base` の軽い clone のみ)。

use std::ops::Range;

use faer::dyn_stack::{GlobalPodBuffer, PodStack};
use faer::mat::from_column_major_slice_mut;
use faer::sparse::linalg::cholesky::{factorize_symbolic_cholesky, LdltRegularization, SymbolicCholesky, SymmetricOrdering};
use faer::sparse::{SparseColMat, SymbolicSparseColMat, ValuesOrder};
use faer::{Conj, Side};

pub use crate::sparse::{FaerCsr, csr_row_iter, csr_mat_t_vec, csr_mat_t_vec_into, csr_mat_vec, csr_mat_vec_into, csr_transpose};
use crate::params::interior_point::{FACTOR_PAR_NNZ, KKT_PARALLELISM, MAX_FACTOR_NNZ};

/// 因子の非零数の上限 ([`MAX_FACTOR_NNZ`]、試験用 `ENOMOTO_T_IPM_MAX_FACTOR_NNZ`)。
/// 試作 `ENOMOTO_IPM_FACTOR_FIT` では、値 (8 バイト) だけで今の空きメモリを越える個数 (これを越えれば必ず入らない。入るかどうかは形が
/// 決まってから [`factor_fits`] で見る)。空きが読めなければ固定の上限
fn max_factor_nnz() -> usize {
    if crate::memguard::factor_fit() && env_str!("ENOMOTO_T_IPM_MAX_FACTOR_NNZ").is_none() {
        if let Some(f) = crate::memguard::free_now() {
            return (f / 8) as usize;
        }
    }
    tunable!("ENOMOTO_T_IPM_MAX_FACTOR_NNZ", MAX_FACTOR_NNZ, usize)
}

/// 正規方程式の記号分解の設定 (試験用)。`ENOMOTO_T_CHOL_RELAX`: 0 = faer の既定 (小さな supernode を、明示的な 0 を許して
/// 併合する: 4 列以下は 100%、16 列以下は 80%、48 列以下は 10%、それ以上は 5% まで)、1 = 併合しない (因子は最も疎)、
/// 2 = 控えめに併合 (4 列以下 50%、16 列以下 20%、それ以上 2%)。`ENOMOTO_T_CHOL_AMD_DENSE`: AMD が密な行とみなす
/// 次数の倍率 (既定 10、次数 > 倍率 √n)。`ENOMOTO_T_CHOL_SUPERNODAL`: supernodal を選ぶ閾値 (既定 1)。
fn chol_symbolic_params() -> faer::sparse::linalg::cholesky::CholeskySymbolicParams<'static> {
    chol_symbolic_params_with(FORCE_SUPERNODAL.with(|c| c.get()))
}

thread_local! {
    /// 記号分解で必ず supernodal にする (マルチフロンタル法の分解のため)。
    static FORCE_SUPERNODAL: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

fn chol_symbolic_params_with(force_supernodal: bool) -> faer::sparse::linalg::cholesky::CholeskySymbolicParams<'static> {
    use faer::sparse::linalg::{amd::Control, cholesky::CholeskySymbolicParams, SupernodalThreshold, SymbolicSupernodalParams};
    static RELAX_TIGHT: [(usize, f64); 3] = [(4, 0.5), (16, 0.2), (usize::MAX, 0.02)];
    let relax: Option<&'static [(usize, f64)]> = match tunable!("ENOMOTO_T_CHOL_RELAX", 0u8, u8) {
        1 => None,
        2 => Some(&RELAX_TIGHT),
        _ => SymbolicSupernodalParams::default().relax,
    };
    CholeskySymbolicParams {
        amd_params: Control { dense: tunable!("ENOMOTO_T_CHOL_AMD_DENSE", 10.0f64, f64), ..Default::default() },
        supernodal_flop_ratio_threshold: SupernodalThreshold(if force_supernodal { 0.0 } else { tunable!("ENOMOTO_T_CHOL_SUPERNODAL", 1.0f64, f64) }),
        supernodal_params: SymbolicSupernodalParams { relax },
    }
}

/// METIS の nested dissection による並べ替え (上三角の非零の形 `pat` から隣接グラフを作る)。`(perm, perm_inv)` を返す
/// (`perm[新] = 旧`)。失敗したら `None`。
fn metis_ordering(pat: &SymbolicSparseColMat<usize>) -> Option<(Vec<usize>, Vec<usize>)> {
    let n = pat.nrows();
    if n == 0 || n > i32::MAX as usize {
        return None;
    }
    let cp = pat.col_ptrs();
    let ri = pat.row_indices();
    let mut deg = vec![0usize; n];
    for c in 0..n {
        for &r in &ri[cp[c]..cp[c + 1]] {
            if r != c {
                deg[r] += 1;
                deg[c] += 1;
            }
        }
    }
    let mut xadj = vec![0i32; n + 1];
    for v in 0..n {
        xadj[v + 1] = xadj[v] + deg[v] as i32;
    }
    drop(deg);
    let mut fill: Vec<usize> = xadj[..n].iter().map(|&v| v as usize).collect();
    let mut adj = vec![0i32; xadj[n] as usize];
    for c in 0..n {
        for &r in &ri[cp[c]..cp[c + 1]] {
            if r != c {
                adj[fill[r]] = c as i32;
                fill[r] += 1;
                adj[fill[c]] = r as i32;
                fill[c] += 1;
            }
        }
    }
    drop(fill);
    let mut nv = n as i32;
    let mut perm = vec![0i32; n];
    let mut iperm = vec![0i32; n];
    let mut options = [0i32; metis_sys::METIS_NOPTIONS as usize];
    // METIS (GKlib) はスレッドどうしで共有する状態 (乱数など) を持ち、複数のスレッドから同時に呼ぶと並べ替えが実行ごとに
    // 変わる (fome13 の同じ形の 8 成分を 4 スレッドで並列に解くと nnz(L) が 131 万〜140 万にばらつき、順に呼べば 8 成分とも
    // 135 万で毎回同じ)。並べ替えが変わると内点法・クロスオーバー・仕上げの単体法の経路が変わり、まれに止まる・誤った結論を
    // 返す経路に当たっていた。1 つずつ呼ぶ。
    static METIS_LOCK: std::sync::Mutex<()> = std::sync::Mutex::new(());
    let _guard = METIS_LOCK.lock().unwrap_or_else(|e| e.into_inner());
    // SAFETY: 配列の長さは METIS の要求どおり (xadj は n+1、adjncy は xadj[n]、perm・iperm は n、options は METIS_NOPTIONS)。
    unsafe {
        metis_sys::METIS_SetDefaultOptions(options.as_mut_ptr());
        let st = metis_sys::METIS_NodeND(
            &mut nv,
            xadj.as_mut_ptr(),
            adj.as_mut_ptr(),
            std::ptr::null_mut(),
            options.as_mut_ptr(),
            perm.as_mut_ptr(),
            iperm.as_mut_ptr(),
        );
        if st != metis_sys::rstatus_et_METIS_OK as i32 {
            return None;
        }
    }
    Some((perm.into_iter().map(|v| v as usize).collect(), iperm.into_iter().map(|v| v as usize).collect()))
}

/// 正規方程式の記号分解。並べ替えは `ENOMOTO_T_CHOL_ORDER`: 0 = AMD、1 = METIS (nested dissection)、
/// 2 (既定) = AMD の演算量が大きいときだけ METIS も試し、演算量の少ない方 (行数 `ENOMOTO_T_CHOL_ORDER_MIN_N` 以上のときだけ)。
/// 2 は 2026-10-09 の比較 (auto の内点法を成分ごとに解くのと合わせて) で既定にした: Mittelmann 9 問のシフト付き幾何平均
/// 0.818 倍 (nug08-3rd 425 → 160 秒、supportcase10 26 → 18 秒)、Netlib + Kennington 0.998 倍。以前 METIS で悪化した
/// fome13 は、auto で 8 成分をまとめて 1 つの内点法で解いていたのが原因で、成分ごとに解けば悪化しない。
fn symbolic_with_ordering(pat: &std::sync::Arc<SymbolicSparseColMat<usize>>, dbg: bool, limit: usize) -> Option<SymbolicCholesky<usize>> {
    crate::memguard::trace(&format!("IPM symbolic start (pattern nnz {}, dim {})", pat.compute_nnz(), pat.nrows()));
    // 試作 `ENOMOTO_MIP_MEMGUARD_PRE` の `y`: 並べ替え・記号分解の前。大きさは AMD の作業の配列 (対称にしたパターンの番号 8 B × 2 + 消去の木の
    // 並び 8 B、次元あたり 8 B の配列 10 本) と記号分解の結果 (列の先頭 8 B × 次元)
    if !crate::memguard::room_for("ordering", 24 * pat.compute_nnz() as u64 + 88 * pat.nrows() as u64) {
        return None;
    }
    let s = symbolic_with_ordering_inner(pat, dbg, limit);
    crate::memguard::trace(&format!("IPM symbolic end (factor nnz {:?})", s.as_ref().map(|s| s.len_values())));
    let s = s?;
    // 試作 `ENOMOTO_MIP_MEMGUARD_PRE` の `b` ([`crate::memguard::factor_room`]): 根の LP の同時実行の内点法側では、数値分解の前に
    // 今の使用量と因子の大きさを上限と比べ、越えるなら分解しない (内点法は失敗として戻り、二段解法だけで続く)
    if !crate::memguard::factor_room(s.len_values()) {
        return None;
    }
    Some(s)
}

thread_local! {
    /// 大きな並べ替えを待つのを、見込みの手間の 10 倍の秒までにするか ([`with_order_wall`])
    static ORDER_WALL: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// `on` なら `f` の間、別スレッドで計算する大きな並べ替え (`ENOMOTO_IPM_ORDER_DETACH`) を待つのを、その並べ替えの見込みの手間
/// ([`crate::ticks::ic_weights`]、METIS の分は METIS を始めてから足す) の 10 倍の秒までにする。反復を手間で止める内点法 (`ENOMOTO_MIP_DET1T` の `N`)
/// で、手間に正しく数えられない並べ替え (neos-3402454-bohle の AMD は見込み 4 秒に対し 140 秒以上) だけを秒で止めるためのもの。予算の秒で
/// 止めると、見込みどおりの並べ替えも混んだ台で切れる。小さい並べ替えはもともと途中で止められないので、ここでも待つ
pub(crate) fn with_order_wall<R>(on: bool, f: impl FnOnce() -> R) -> R {
    let prev = ORDER_WALL.with(|c| c.replace(on));
    let r = f();
    ORDER_WALL.with(|c| c.set(prev));
    r
}

fn symbolic_with_ordering_inner(pat: &std::sync::Arc<SymbolicSparseColMat<usize>>, dbg: bool, limit: usize) -> Option<SymbolicCholesky<usize>> {
    let size = (pat.compute_nnz() + pat.nrows()) as f64;
    crate::cancel::alt_chunk(crate::ticks::IC_AMD, size);
    // `ENOMOTO_IPM_ORDER_DETACH` (既定オン、2026-11-29、`0` か `off` で前の形): 並べ替え (AMD・METIS) と記号分解は faer・METIS の中で
    // 止めの合図を見ないので、パターンの非零が `ENOMOTO_T_CHOL_ORDER_DETACH_NNZ` (既定 200 万) 以上で、このスレッドに止めの合図
    // (トークンか期限) があるときは、別スレッドで計算して 5 ms ごとに [`crate::cancel::is_cancelled`] を見ながら待つ。合図が立ったら結果を
    // 待たずに `None` を返す (別スレッドは計算を終えてから結果を捨てる)。計算の中身・選び方は同じなので、結果は前の形と同じ。
    // neos-3402454-bohle (288 万行) の 1 スレッドでは、根の interior rounding の拡大系 (288 万 + 2904 次) の AMD に 140 秒以上、続く METIS に
    // 数百秒かかって 600 秒の上限で止まらず、900 秒で止められていた (analysis/hang_20261129)
    let detach_nnz = tunable!("ENOMOTO_T_CHOL_ORDER_DETACH_NNZ", 2_000_000usize, usize);
    let stoppable = crate::cancel::current().is_some() || crate::cancel::deadline().is_some();
    if env_def!("ENOMOTO_IPM_ORDER_DETACH", "1").is_some() && detach_nnz > 0 && stoppable && !FORCE_SUPERNODAL.with(|c| c.get()) && pat.compute_nnz() >= detach_nnz {
        if crate::cancel::is_cancelled() {
            g5cancel_note("ordering");
            return None;
        }
        // `ENOMOTO_IPM_ORDER_BUSY` (既定オン、2026-11-29、`0` か `off` で使わない): 前に待つのをやめた大きな並べ替えがまだ別スレッドで回っていれば、
        // 新しく始めずに `None` (内点法は失敗として戻る)。neos-3402454-bohle の 4 スレッドでは、前処理の LP プロービングの同時実行で捨てた
        // 拡大系 (288 万次) の並べ替えが回っている間に根の LP の同時実行の内点法が同じ大きさの並べ替えを始め、RSS が 90 秒で 12 GB を越えて
        // OOM で落ちていた (analysis/hang_20261129 の 5 節)
        if order_busy(usize::MAX) {
            g5cancel_note("ordering (an abandoned ordering is still running)");
            return None;
        }
        // 同時に計算するか (下の `rayon::join`) は、呼んだスレッドの rayon のスレッド数で決める (別スレッドは rayon の外なので)
        let par = rayon::current_num_threads() > 1;
        // パターンは共有する (写さない)。待つのをやめた後も別スレッドが使い終わるまで生きている
        let pat = std::sync::Arc::clone(pat);
        let (tx, rx) = std::sync::mpsc::channel();
        // 0: 計算中、1: 終わった、2: 呼び手が待つのをやめた ([`ORDER_ABANDONED`] に数えてある)
        let state = std::sync::Arc::new(std::sync::atomic::AtomicU8::new(0));
        let st = state.clone();
        let metis_on = std::sync::Arc::new(std::sync::atomic::AtomicBool::new(false));
        let mo = metis_on.clone();
        let (t0, w) = (std::time::Instant::now(), crate::ticks::ic_weights());
        let over = || {
            let k = w[crate::ticks::IC_AMD] + if metis_on.load(std::sync::atomic::Ordering::Acquire) { w[crate::ticks::IC_METIS] } else { 0.0 };
            ORDER_WALL.with(|c| c.get()) && t0.elapsed().as_secs_f64() > 10.0 * 1e-9 * k * size
        };
        std::thread::spawn(move || {
            let r = symbolic_with_ordering_core(&pat, dbg, limit, par, &mo);
            let metis = mo.load(std::sync::atomic::Ordering::Acquire);
            if st.swap(1, std::sync::atomic::Ordering::AcqRel) == 2 {
                ORDER_ABANDONED.fetch_sub(1, std::sync::atomic::Ordering::AcqRel);
            }
            let _ = tx.send((r, metis));
        });
        loop {
            match rx.recv_timeout(std::time::Duration::from_millis(5)) {
                Ok((r, metis)) => {
                    count_metis(size, metis);
                    return r;
                }
                Err(std::sync::mpsc::RecvTimeoutError::Timeout) => {
                    if crate::cancel::is_cancelled() || over() {
                        if state.compare_exchange(0, 2, std::sync::atomic::Ordering::AcqRel, std::sync::atomic::Ordering::Acquire).is_ok() {
                            ORDER_ABANDONED.fetch_add(1, std::sync::atomic::Ordering::AcqRel);
                        }
                        g5cancel_note("ordering");
                        return None;
                    }
                }
                Err(std::sync::mpsc::RecvTimeoutError::Disconnected) => return None,
            }
        }
    }
    let metis = std::sync::atomic::AtomicBool::new(false);
    let r = symbolic_with_ordering_core(pat, dbg, limit, rayon::current_num_threads() > 1, &metis);
    count_metis(size, metis.into_inner());
    r
}

/// METIS を試したら、その仕事の量を数える ([`crate::ticks::ipmc`]。別スレッドで並べ替えたときも、待っていたスレッドで数える)
fn count_metis(size: f64, tried: bool) {
    if tried {
        crate::ticks::ipmc(crate::ticks::IC_METIS, size);
    }
}

/// 呼び手が待つのをやめて、まだ別スレッドで回っている並べ替え ([`symbolic_with_ordering`]) の数
static ORDER_ABANDONED: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);

/// 待つのをやめた並べ替えがまだ別スレッドで回っているか (試作 `ENOMOTO_MIP_MEMGUARD_PRE` の `y`、[`crate::memguard::race_blocked`])
pub(crate) fn ordering_abandoned() -> bool {
    ORDER_ABANDONED.load(std::sync::atomic::Ordering::Acquire) > 0
}

/// `ENOMOTO_IPM_ORDER_BUSY` (既定オン、`0` か `off` で使わない): 待つのをやめた並べ替えがまだ回っていて、大きさ `size` (パターンの非零の目安) が
/// 別スレッドで並べ替える下限 (`ENOMOTO_T_CHOL_ORDER_DETACH_NNZ`) 以上か
fn order_busy(size: usize) -> bool {
    ORDER_ABANDONED.load(std::sync::atomic::Ordering::Acquire) > 0
        && env_def!("ENOMOTO_IPM_ORDER_BUSY", "1").is_some()
        && size >= tunable!("ENOMOTO_T_CHOL_ORDER_DETACH_NNZ", 2_000_000usize, usize).max(1)
}

fn symbolic_with_ordering_core(pat: &SymbolicSparseColMat<usize>, dbg: bool, limit: usize, par: bool, metis: &std::sync::atomic::AtomicBool) -> Option<SymbolicCholesky<usize>> {
    let mode = tunable!("ENOMOTO_T_CHOL_ORDER", 2u8, u8);
    let min_n = tunable!("ENOMOTO_T_CHOL_ORDER_MIN_N", 1000usize, usize);
    let amd = || factorize_symbolic_cholesky::<usize>(pat.as_ref(), Side::Upper, SymmetricOrdering::Amd, chol_symbolic_params()).ok();
    if mode == 0 || pat.nrows() < min_n {
        return amd();
    }
    let metis_symbolic = || {
        let t0 = std::time::Instant::now();
        let nd = metis_ordering(pat).and_then(|(perm, perm_inv)| {
            let p = faer::perm::PermRef::<usize>::new_checked(&perm, &perm_inv, pat.nrows());
            factorize_symbolic_cholesky::<usize>(pat.as_ref(), Side::Upper, SymmetricOrdering::Custom(p), chol_symbolic_params()).ok()
        });
        (nd, t0.elapsed().as_secs_f64())
    };
    // パターンの非零が `ENOMOTO_T_CHOL_ORDER_PAR_NNZ` (既定 `CHOL_ORDER_PAR_NNZ`、0 で使わない) 以上なら、AMD と METIS を同時に計算する
    // (下の規則で METIS を使わないことになれば捨てる。選ぶ規則と結果は逐次と同じ)。neos-3025225 の拡大系は METIS 9.2 秒 + AMD。
    let par_nnz = tunable!("ENOMOTO_T_CHOL_ORDER_PAR_NNZ", crate::params::interior_point::CHOL_ORDER_PAR_NNZ, usize);
    let mut pre_nd: Option<(Option<SymbolicCholesky<usize>>, f64)> = None;
    // 2: まず AMD。演算量の見積もりが `ENOMOTO_T_CHOL_ORDER_MIN_FLOPS` 未満なら METIS は試さない (並べ替えの時間が割に合わない)。
    // 両方の作業の配列を同時に持つと上限を越えるなら、順に計算する (選ぶ規則と結果は同じで、頂だけが下がる。AMD の因子で METIS を
    // 飛ばすと決まれば METIS の分は作らずに済む)。大きさは作る配列のバイト数: AMD と記号分解はパターンの非零あたり 24・次元あたり 88
    // ([`symbolic_with_ordering`] の見積りと同じ)、METIS は隣接 (両向き) とその番号・頂点の配列で非零あたり 8・次元あたり 24、
    // 中で粗くした写しの列 (大きさの和は元の 2 倍まで) の隣接・辺の重み・頂点の配列 5 本で非零あたり 32・次元あたり 40
    // (thk_48・thk_63 は並べ替えの間に落ちていた。analysis/memlp_20270101)
    let both = || {
        let (z, d) = (pat.compute_nnz() as u64, pat.nrows() as u64);
        // 同時実行では、同じ間に二段解法の側も育つ (見張りの式)
        crate::memguard::fits((24 + 40) * z + (88 + 64) * d + crate::memguard::est_lp(pat.nrows(), 0, pat.compute_nnz()))
    };
    let a = if mode == 2 && par_nnz > 0 && pat.compute_nnz() >= par_nnz && par && both() {
        let (a, nd) = rayon::join(amd, metis_symbolic);
        pre_nd = Some(nd);
        a
    } else if mode == 2 {
        amd()
    } else {
        None
    };
    let a_flops = a.as_ref().map_or(f64::INFINITY, chol_flops);
    if mode == 2 && a_flops < tunable!("ENOMOTO_T_CHOL_ORDER_MIN_FLOPS", 1e8f64, f64) {
        return a;
    }
    // AMD の因子が分解の上限 (`limit`、上限なしは `usize::MAX`) の `ENOMOTO_T_CHOL_SKIP_METIS_RATIO` 倍 (既定 4、0 で使わない) を超えるなら、
    // METIS でも上限に収まらないので試さない (METIS の nnz(L) はこれまで AMD の 0.3〜0.5 倍。ex10 の正規方程式は AMD 7.5 億・
    // METIS 3.6 億で、どちらも上限 1 億を超えて捨てるのに METIS に 7.7 秒かけていた)。
    let skip_ratio = tunable!("ENOMOTO_T_CHOL_SKIP_METIS_RATIO", 4.0f64, f64);
    if mode == 2 && skip_ratio > 0.0 && limit < usize::MAX && a.as_ref().is_some_and(|c| c.len_values() as f64 > skip_ratio * limit as f64) {
        if dbg {
            eprintln!("NormalKkt: AMD nnz(L)={:?} exceeds {skip_ratio} x the factor limit; METIS skipped", a.as_ref().map(|c| c.len_values()));
        }
        return a;
    }
    metis.store(true, std::sync::atomic::Ordering::Release);
    let (nd, t_nd) = pre_nd.unwrap_or_else(metis_symbolic);
    if mode == 1 {
        if dbg {
            eprintln!("NormalKkt: METIS nnz(L)={:?} in {t_nd:.2}s", nd.as_ref().map(|c| c.len_values()));
        }
        return nd.or_else(amd);
    }
    let nd_flops = nd.as_ref().map_or(f64::INFINITY, chol_flops);
    if dbg {
        eprintln!(
            "NormalKkt: AMD nnz(L)={:?} flops={a_flops:.3e}, METIS nnz(L)={:?} flops={nd_flops:.3e} (METIS {t_nd:.2}s)",
            a.as_ref().map(|c| c.len_values()),
            nd.as_ref().map(|c| c.len_values())
        );
    }
    // 演算量の少ない方 (METIS は AMD の `ENOMOTO_T_CHOL_ORDER_METIS_RATIO` 倍 (既定 0.9) 未満のときだけ。0.8 では
    // physiciansched3-3 (0.856 倍) が AMD になり、METIS なら因子の非零 2,900 万 → 2,200 万、内点法 + クロスオーバー 87 → 79 秒)。
    let ratio = tunable!("ENOMOTO_T_CHOL_ORDER_METIS_RATIO", 0.9f64, f64);
    match (a, nd) {
        (Some(a), Some(nd)) => Some(if nd_flops < ratio * a_flops { nd } else { a }),
        (a, nd) => a.or(nd),
    }
}

/// 因子を持って内点法を回す余地があるか (analysis/lpcap_20270102)。`l`・`extra`: 因子と、それと一緒に持つ配列の値の数。多前線法 (`mf`) なら、
/// 更新行列が空きに収まるように処理の順を決める ([`super::multifrontal::Multifrontal::fit`])。それでも越えるなら分解しない
/// (内点法は失敗として戻り、二段解法だけで続く)。空きが読めなければ常に真。
///
/// 既定では因子と作業の配列だけを数える (これだけで越えるなら、始めれば必ずメモリが尽きる)。試作 `ENOMOTO_IPM_FACTOR_FIT` では、
/// 内点法の配列 (転置した行列 16 B/非零、長さ 行 + 列 の配列 37 本) か、因子を返した後のクロスオーバー (LP の写し 1 つ分) の大きい方と、同じ間に
/// 並んで走る二段解法が育つ分 (LP の写し 1 つ分) も足し、数値分解 1 回が残り時間に収まるかも見る
fn factor_fits(what: &str, a: &FaerCsr, l: usize, extra: usize, mf: Option<&mut super::multifrontal::Multifrontal>, flops: f64) -> bool {
    // 読む手間 (0.1 ms ほど) が分解に比べて見えない大きさだけ (多前線法を使う下限と同じ)
    if flops < tunable!("ENOMOTO_T_MF_MIN_FLOPS", 2e7f64, f64) {
        return true;
    }
    let Some(free) = crate::memguard::free_now() else { return true };
    let mut other = 8 * (l + extra) as u64;
    let (mut after, mut secs, mut left) = (0, 0.0, f64::INFINITY);
    if crate::memguard::factor_fit() {
        let (m, n, z) = (a.nrows(), a.ncols(), a.compute_nnz());
        let lp = crate::memguard::est_lp(m, n, z);
        other += 16 * z as u64 + 37 * 8 * (m + n) as u64 + lp;
        after = 2 * lp;
        secs = crate::ticks::ic_weights()[crate::ticks::IC_FLOPS] * flops * 1e-9 / rayon::current_num_threads() as f64;
        left = crate::cancel::deadline().map_or(f64::INFINITY, |d| d.saturating_duration_since(std::time::Instant::now()).as_secs_f64());
    }
    let budget = free.checked_sub(other);
    let work = match (mf, budget) {
        (Some(mf), Some(b)) => mf.fit(b as usize / 8),
        (_, b) => b.map(|_| 0).ok_or(0),
    };
    let ok = work.is_ok() && after <= free && secs < left;
    if env_str!("ENOMOTO_DEBUG_IPM").is_some() {
        let (Ok(w) | Err(w)) = work;
        eprintln!("{what}: factor {:.2} GB + work {:.2} GB, {:.2} GB without the work of {:.2} GB free, {secs:.1}s per factorization: {}", l as f64 * 8e-9, w as f64 * 8e-9, other as f64 * 1e-9, free as f64 * 1e-9, if ok { "fits" } else { "giving up" });
    }
    if !ok {
        crate::phase_timing::mark("ipm_factor_no_room");
    }
    ok
}

/// 記号分解から数値分解の演算量を見積もる (各列の非零の数の 2 乗の和)。
fn chol_flops(c: &SymbolicCholesky<usize>) -> f64 {
    use faer::sparse::linalg::cholesky::SymbolicCholeskyRaw;
    match c.raw() {
        SymbolicCholeskyRaw::Simplicial(s) => {
            let cp = s.col_ptrs();
            (0..s.ncols()).map(|j| ((cp[j + 1] - cp[j]) as f64).powi(2)).sum()
        }
        SymbolicCholeskyRaw::Supernodal(s) => {
            let mut f = 0.0;
            for k in 0..s.n_supernodes() {
                let nc = s.supernode_end()[k] - s.supernode_begin()[k];
                let r = s.supernode(k).pattern().len();
                for j in 0..nc {
                    f += ((nc - j + r) as f64).powi(2);
                }
            }
            f
        }
    }
}

/// 診断 (`ENOMOTO_DEBUG_IPM` のときだけ、analysis/ipmprof_20261204): [`IpmKkt`] の数値分解・三角の代入・反復改良の `K x` の
/// 回数と累計秒、1 回目の数値分解の秒。[`take_ipm_prof`] で取り出して 0 に戻す。既定の道筋では時刻を取らない
#[derive(Clone, Copy, Default, Debug)]
pub struct IpmProf {
    pub n_factor: usize,
    pub t_factor: f64,
    pub t_factor_first: f64,
    pub n_tri: usize,
    pub t_tri: f64,
    pub n_kx: usize,
    pub t_kx: f64,
}

fn ipm_prof_on() -> bool {
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *ON.get_or_init(|| env_str!("ENOMOTO_DEBUG_IPM").is_some())
}

thread_local! {
    static IPM_PROF: std::cell::Cell<IpmProf> = const { std::cell::Cell::new(IpmProf { n_factor: 0, t_factor: 0.0, t_factor_first: 0.0, n_tri: 0, t_tri: 0.0, n_kx: 0, t_kx: 0.0 }) };
}

/// [`IpmProf`] を取り出して 0 に戻す (この内点法を回したスレッドの分)。
pub fn take_ipm_prof() -> IpmProf {
    IPM_PROF.with(|c| c.replace(IpmProf::default()))
}

fn ipm_prof_add(f: impl FnOnce(&mut IpmProf)) {
    IPM_PROF.with(|c| {
        let mut v = c.get();
        f(&mut v);
        c.set(v);
    });
}

thread_local! {
    /// 計測用: 正規方程式の組み立てと数値分解の累計時間 (秒)。[`take_factor_prof`] で取り出して 0 に戻す。
    static FACTOR_PROF: std::cell::Cell<(f64, f64)> = const { std::cell::Cell::new((0.0, 0.0)) };
}

/// 正規方程式の組み立てと数値分解の累計時間 (秒) を取り出して 0 に戻す (計測用)。
pub fn take_factor_prof() -> (f64, f64) {
    FACTOR_PROF.with(|c| c.replace((0.0, 0.0)))
}

/// `Aᵀ y` を `out` に書く。試験用 `ENOMOTO_T_IPM_AT_PAR=1` で `Aᵀ` の行圧縮 `at` を使い行ごとに並列に計算する (既定は従来の
/// `A` の行圧縮のまま逐次に足し込む。比較用)。
pub fn at_mul(a: &FaerCsr, at: &FaerCsr, y: &[f64], out: &mut [f64]) {
    if tunable!("ENOMOTO_T_IPM_AT_PAR", 0u8, u8) != 0 {
        csr_mat_vec_into(at, y, out);
    } else {
        csr_mat_t_vec_into(a, y, out);
    }
}

thread_local! {
    /// このスレッドで分解を並列にしない ([`with_inner_seq`])。
    static INNER_SEQ: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// `seq` なら `f` の間、このスレッドの分解 (faer・マルチフロンタル法) を並列にしない (独立な成分を外側で並列に解くとき)。
pub fn with_inner_seq<R>(seq: bool, f: impl FnOnce() -> R) -> R {
    let prev = INNER_SEQ.with(|c| c.replace(seq));
    let r = f();
    INNER_SEQ.with(|c| c.set(prev));
    r
}

/// このスレッドで分解を並列にしないか。
pub fn inner_seq() -> bool {
    INNER_SEQ.with(|c| c.get())
}

/// 数値分解に使う並列度。因子の非零数 `nnz_l` が `ENOMOTO_T_FACTOR_PAR_NNZ` (既定 [`FACTOR_PAR_NNZ`]、0 で使わない) 以上なら
/// 並列、それ未満は逐次 (Fable の調査と Netlib + Kennington の比較で、小さな疎 Cholesky では faer の並列分解の分割の手間が
/// 計算を上回った。一方 qap15 (nnz(L) 1,770 万) では 1 回の分解が 1.3 秒かかり、逐次では内点法の 9 割を占める)。
/// 試験用 `ENOMOTO_T_FACTOR_SEQ=0` で常に並列。作業領域の見積もり (`_req`) にも同じ値を使う。
fn factor_par(nnz_l: usize) -> faer::Parallelism<'static> {
    if inner_seq() {
        return faer::Parallelism::None;
    }
    let par_nnz = tunable!("ENOMOTO_T_FACTOR_PAR_NNZ", FACTOR_PAR_NNZ, usize);
    if tunable!("ENOMOTO_T_FACTOR_SEQ", 1u8, u8) == 0 || (par_nnz > 0 && nnz_l >= par_nnz) {
        KKT_PARALLELISM
    } else {
        faer::Parallelism::None
    }
}

/// `A`/`G` の非零パターンごとに一度だけ計算して使い回すもの一式:
/// 記号 Cholesky 分解 (AMD 順序と消去構造。数値には依存しない) と、
/// 数値分解・求解の作業バッファ (反復中に確保しないよう事前に確保)。
struct Setup {
    /// KKT 行列の次元 `n + p + m`。
    dim: usize,
    /// `values` 内で上段対角ブロック (主変数 `x`) の値が並ぶ範囲。
    top_range: Range<usize>,
    /// `values` 内で中段対角ブロック (等式の乗数 `y`) の値が並ぶ範囲。
    mid_range: Range<usize>,
    /// `values` 内で下段対角ブロック (不等式の乗数 `z`) の値が並ぶ範囲。
    bottom_range: Range<usize>,
    /// KKT 行列の非零値 (挿入順)。構造は固定で、毎回値だけ上書きする。
    values: Vec<f64>,
    /// 固定の非零パターン (faer の Cholesky 系が要求する上三角のみ)。
    symbolic_base: SymbolicSparseColMat<usize>,
    /// 三つ組の並べ替え・重複除去の順序。新しい `values` をソートし直さずに行列化できる。
    order: ValuesOrder<usize>,
    /// `symbolic_base` から一度だけ計算した AMD 順序付きの記号分解。
    chol_symbolic: SymbolicCholesky<usize>,
    /// 数値分解 `L` の値。毎回再計算するが、領域の確保は一度だけ。
    l_values: Vec<f64>,
    /// 数値 LDLᵀ 分解の作業領域。
    numeric_buf: GlobalPodBuffer,
    /// 三角求解の作業領域。
    solve_buf: GlobalPodBuffer,
}

/// KKT 系の寸法 (`n` 主変数 + `p` 等式乗数 + `m` 不等式乗数) と、最初の
/// `solve_into` 以降に使い回す `Setup`。問題ごとに 1 つ作り、Newton 反復全体で共有する。
pub struct SparseKkt {
    /// 主変数の数。
    pub n: usize,
    /// 等式制約の数。
    pub p: usize,
    /// 不等式制約の数。
    pub m: usize,
    /// 使い回す記号分解と作業領域 (最初の求解で作る)。
    setup: Option<Setup>,
}

impl SparseKkt {
    /// 寸法だけを持つ空の `SparseKkt` を作る (`Setup` は最初の求解時に作る)。
    pub fn new(n: usize, p: usize, m: usize) -> Self {
        SparseKkt { n, p, m, setup: None }
    }

    /// KKT 行列の次元 `n + p + m`。
    pub fn dim(&self) -> usize {
        self.n + self.p + self.m
    }

    /// 非零パターン (上三角) と初期値を組み立て、記号分解と作業領域を用意する。
    fn build_setup(&self, a: &FaerCsr, g: &FaerCsr, top_diag: f64, mid_diag: f64, bottom_diag: &[f64]) -> Setup {
        let (n, p, m) = (self.n, self.p, self.m);
        let dim = self.dim();

        // 非零の (行, 列) 位置と値 (挿入順)
        let mut positions: Vec<(usize, usize)> = Vec::new();
        let mut values: Vec<f64> = Vec::new();

        for i in 0..n {
            positions.push((i, i));
            values.push(top_diag);
        }
        let top_range = 0..n;

        for i in 0..p {
            for (j, v) in csr_row_iter(a, i) {
                if v != 0.0 {
                    // 行 = j < n <= n+i = 列 なので常に上三角
                    positions.push((j, n + i));
                    values.push(v);
                }
            }
        }
        for i in 0..m {
            for (j, v) in csr_row_iter(g, i) {
                if v != 0.0 {
                    positions.push((j, n + p + i));
                    values.push(v);
                }
            }
        }

        let mid_start = positions.len();
        for i in 0..p {
            positions.push((n + i, n + i));
            values.push(mid_diag);
        }
        let mid_range = mid_start..positions.len();

        let bottom_start = positions.len();
        for i in 0..m {
            positions.push((n + p + i, n + p + i));
            values.push(bottom_diag[i]);
        }
        let bottom_range = bottom_start..positions.len();

        let (symbolic_base, order) = SymbolicSparseColMat::<usize>::try_new_from_indices(dim, dim, &positions)
            .expect("valid KKT sparsity pattern");

        // 一度だけ: AMD 順序付けと simplicial/supernodal の記号解析 (faer が自動選択)。
        // パターンだけで決まるので、値がまだ本物でなくても実行できる。
        let chol_symbolic = factorize_symbolic_cholesky::<usize>(
            symbolic_base.as_ref(),
            Side::Upper,
            SymmetricOrdering::Amd,
            Default::default(),
        )
        .expect("symbolic factorization failed");

        let l_values = vec![0.0f64; chol_symbolic.len_values()];
        // `_req` が返す作業量は並列度に依存するので、`solve_into` の実際の呼び出しと
        // 同じ `KKT_PARALLELISM` を渡す (食い違うと作業領域が不足する)。
        let numeric_buf = GlobalPodBuffer::new(
            chol_symbolic.factorize_numeric_ldlt_req::<f64>(false, KKT_PARALLELISM).unwrap(),
        );
        let solve_buf = GlobalPodBuffer::new(chol_symbolic.solve_in_place_req::<f64>(1).unwrap());

        Setup {
            dim,
            top_range,
            mid_range,
            bottom_range,
            values,
            symbolic_base,
            order,
            chol_symbolic,
            l_values,
            numeric_buf,
            solve_buf,
        }
    }

    /// 上記ブロック形の KKT 系 `K x = rhs` を解き、長さ `dim()` の解を `out` に書く。
    /// `top_diag` / `mid_diag` は上段・中段の対角値 (スカラー)、`bottom_diag` は下段の対角。
    pub fn solve_into(&mut self, a: &FaerCsr, g: &FaerCsr, top_diag: f64, mid_diag: f64, bottom_diag: &[f64], rhs: &[f64], out: &mut [f64]) {
        if self.setup.is_none() {
            self.setup = Some(self.build_setup(a, g, top_diag, mid_diag, bottom_diag));
        }
        let setup = self.setup.as_mut().unwrap();

        // 呼び出しごとに変わるのは対角ブロックだけ。A/G 由来の非対角要素は
        // `build_setup` で書いたまま。
        for v in &mut setup.values[setup.top_range.clone()] {
            *v = top_diag;
        }
        for v in &mut setup.values[setup.mid_range.clone()] {
            *v = mid_diag;
        }
        setup.values[setup.bottom_range.clone()].copy_from_slice(bottom_diag);

        // `build_setup` で計算済みの並べ替え順序を再適用して行列化する (再ソートしない)。
        let a_upper = SparseColMat::<usize, f64>::new_from_order_and_values(
            setup.symbolic_base.clone(),
            &setup.order,
            &setup.values,
        )
        .expect("value reorder failed");

        let ldlt = setup.chol_symbolic.factorize_numeric_ldlt::<f64>(
            &mut setup.l_values,
            a_upper.as_ref(),
            Side::Upper,
            LdltRegularization::default(),
            KKT_PARALLELISM,
            PodStack::new(&mut setup.numeric_buf),
        );

        out.copy_from_slice(rhs);
        ldlt.solve_in_place_with_conj(
            Conj::No,
            from_column_major_slice_mut(out, setup.dim, 1),
            KKT_PARALLELISM,
            PodStack::new(&mut setup.solve_buf),
        );
    }
}

/// 対角ブロックがベクトルの拡大系 (augmented system)
///
///   [ diag(top)   A^T       ]
///   [   A       diag(mid)   ]
///
/// の疎 LDLᵀ。`A` は `p x n` (`FaerCsr`)。[`SparseKkt`] と違い、対角の値を要素ごとに
/// 与えられ、分解 ([`AugKkt::factor`]) と求解 ([`AugKkt::solve_in_place`]) を分けている
/// (1 回の分解で予測子・修正子など複数の右辺を解く)。箱型制約付きの内点法
/// (`interior_point::boxed`) と、クロスオーバーの射影 (`simplex::crossover`) が共有する。
/// 非零パターン・AMD 順序・記号分解は構築時に一度だけ作り、以後は値の上書きと数値分解だけ。
pub struct AugKkt {
    /// 主変数 (上段) の数。
    pub n: usize,
    /// 等式乗数 (下段) の数。
    pub p: usize,
    /// 非零値 (`symbolic_base` の順)。上段対角は先頭の `n` 個、下段対角は各列の最後。対角以外 (`A`) は構築時のまま。
    values: Vec<f64>,
    /// 固定の非零パターン (上三角)。
    symbolic_base: std::sync::Arc<SymbolicSparseColMat<usize>>,
    /// AMD 順序付きの記号分解。
    chol_symbolic: SymbolicCholesky<usize>,
    /// 数値分解 `L D Lᵀ` の値。
    l_values: Vec<f64>,
    /// 数値分解の作業領域。
    numeric_buf: GlobalPodBuffer,
    /// 三角求解の作業領域。
    solve_buf: GlobalPodBuffer,
    /// 直近の [`Self::factor`] で使った上段対角 (反復改良の残差計算用)。
    top: Vec<f64>,
    /// 直近の [`Self::factor`] で使った下段対角。
    mid: Vec<f64>,
    /// 分解済みか。
    factored: bool,
    /// 動的正則化で期待するピボットの符号 (上段 +1、下段 -1)。準定値系の LDLᵀ が
    /// 丸め誤差でほぼ 0・逆符号のピボットに出会ったとき、`±PIVOT_DELTA` に置き換える。
    signs: Vec<i8>,
    /// 直近の分解で置き換えたピボットの数。
    pub n_regularized: usize,
    /// 自前のマルチフロンタル法 (LDLᵀ) で分解するとき (`ENOMOTO_T_AUG_BACKEND=2`、faer が supernodal を選び演算量の見積もりが
    /// `ENOMOTO_T_MF_MIN_FLOPS` 以上のとき)。
    mf: Option<super::multifrontal::Multifrontal>,
}

/// 診断用 (`ENOMOTO_DEBUG_WOODBURY`): 正規方程式の求解の回数と、その内訳の時間 (ナノ秒: A·D^{-1}r と A^T、M^{-1} の求解)。
static NK_SOLVE_STAT: [std::sync::atomic::AtomicU64; 4] = [const { std::sync::atomic::AtomicU64::new(0) }; 4];

/// 反復改良を打ち切る残差 (右辺の無限大ノルム (1 以上) に対する相対値)。
const REFINE_TOL: f64 = 1e-13;

/// [`AugKkt`] の動的正則化: 期待符号側の値がこれ以下のピボットを置き換える。
const PIVOT_EPS: f64 = 1e-13;
/// [`AugKkt`] の動的正則化で置き換える値の大きさ。
const PIVOT_DELTA: f64 = 1e-9;

impl AugKkt {
    /// `A` の非零パターンから記号分解までを作る (数値はまだ分解しない)。
    pub fn new(a: &FaerCsr) -> Self {
        Self::build(a, usize::MAX, false).expect("symbolic factorization failed")
    }

    /// [`AugKkt::new`] と同じだが、因子の非零数が `max_nnz` を超えたら `None`。
    pub fn try_new(a: &FaerCsr, max_nnz: usize) -> Option<Self> {
        Self::build(a, max_nnz, true)
    }

    /// `check` なら、因子を持つ余地 ([`factor_fits`]) がなければ `None`
    fn build(a: &FaerCsr, max_nnz: usize, check: bool) -> Option<Self> {
        crate::memguard::trace("AugKkt::build start");
        let p = a.nrows();
        let n = a.ncols();
        let dim = n + p;
        // 上三角のパターンと値を列の順に直接書く: 列 `j < n` は対角だけ、列 `n + i` は `A` の行 `i` (列番号の昇順) と対角。
        // 前は (行, 列) の組を全部並べて faer に並べ替えさせていたので、非零ごとに一時で 48 B、終わりまで 8 B (順序) 余計に持っていた
        // (analysis/memlp_20270101)
        let cap = dim + a.compute_nnz();
        let (mut col_ptr, mut row_ind, mut values) = (Vec::with_capacity(dim + 1), Vec::with_capacity(cap), Vec::with_capacity(cap));
        col_ptr.extend(0..=n);
        row_ind.extend(0..n);
        values.resize(n, 1.0);
        for i in 0..p {
            for (j, v) in csr_row_iter(a, i) {
                if v != 0.0 {
                    row_ind.push(j);
                    values.push(v);
                }
            }
            row_ind.push(n + i);
            values.push(-1.0);
            col_ptr.push(row_ind.len());
        }
        crate::memguard::trace(&format!("AugKkt: pattern built ({} entries, dim {dim})", row_ind.len()));
        let symbolic_base = std::sync::Arc::new(SymbolicSparseColMat::<usize>::new_checked(dim, dim, col_ptr, None, row_ind));
        // `ENOMOTO_T_AUG_ORDER=1` (既定): 正規方程式と同じ並べ替えの選び方 (AMD と METIS の演算量の少ない方)。0 は AMD だけ。
        let chol_symbolic = if tunable!("ENOMOTO_T_AUG_ORDER", 1u8, u8) == 1 {
            symbolic_with_ordering(&symbolic_base, env_str!("ENOMOTO_DEBUG_IPM").is_some(), max_nnz)?
        } else {
            factorize_symbolic_cholesky::<usize>((*symbolic_base).as_ref(), Side::Upper, SymmetricOrdering::Amd, Default::default()).ok()?
        };
        if chol_symbolic.len_values() > max_nnz {
            if env_str!("ENOMOTO_DEBUG_IPM").is_some() {
                eprintln!("AugKkt: nnz(L)={} exceeds {max_nnz} (flops {:.2e}); giving up", chol_symbolic.len_values(), chol_flops(&chol_symbolic));
            }
            AUG_TOO_LARGE.with(|c| c.set(true));
            return None;
        }
        let signs: Vec<i8> = (0..dim).map(|i| if i < n { 1i8 } else { -1i8 }).collect();
        // `ENOMOTO_T_AUG_BACKEND=2` (既定): 自前のマルチフロンタル法 (LDLᵀ) で分解する。0 は faer。
        let mut mf = if tunable!("ENOMOTO_T_AUG_BACKEND", 2u8, u8) == 2 && chol_flops(&chol_symbolic) >= tunable!("ENOMOTO_T_MF_MIN_FLOPS", 2e7f64, f64) {
            super::multifrontal::Multifrontal::new_ldlt(&symbolic_base, &chol_symbolic, &signs)
        } else {
            None
        };
        if env_str!("ENOMOTO_DEBUG_IPM").is_some() {
            eprintln!("AugKkt: backend={} nnz(L)={} flops={:.2e}", if mf.is_some() { "multifrontal" } else { "faer" }, chol_symbolic.len_values(), chol_flops(&chol_symbolic));
        }
        if check {
            let l = mf.as_ref().map_or(chol_symbolic.len_values(), |m| m.len_values());
            if !factor_fits("AugKkt", a, l, 0, mf.as_mut(), chol_flops(&chol_symbolic)) {
                AUG_TOO_LARGE.with(|c| c.set(true));
                return None;
            }
        }
        let l_values = if mf.is_some() { Vec::new() } else { vec![0.0f64; chol_symbolic.len_values()] };
        let numeric_buf = if mf.is_some() {
            GlobalPodBuffer::new(faer::dyn_stack::StackReq::empty())
        } else {
            GlobalPodBuffer::new(chol_symbolic.factorize_numeric_ldlt_req::<f64>(true, factor_par(chol_symbolic.len_values())).unwrap())
        };
        let solve_buf = GlobalPodBuffer::new(chol_symbolic.solve_in_place_req::<f64>(1).unwrap());
        Some(AugKkt {
            n,
            p,
            values,
            symbolic_base,
            chol_symbolic,
            l_values,
            numeric_buf,
            solve_buf,
            top: vec![1.0; n],
            mid: vec![-1.0; p],
            factored: false,
            signs,
            n_regularized: 0,
            mf,
        })
    }

    /// 系の次元 `n + p`。
    pub fn dim(&self) -> usize {
        self.n + self.p
    }

    /// `L` の非零数 (分解の手間の目安)。
    pub fn factor_nnz(&self) -> usize {
        self.chol_symbolic.len_values()
    }

    /// 対角 `top` (長さ n)・`mid` (長さ p) で数値分解する。
    pub fn factor(&mut self, top: &[f64], mid: &[f64]) {
        debug_assert_eq!(top.len(), self.n);
        debug_assert_eq!(mid.len(), self.p);
        self.values[..self.n].copy_from_slice(top);
        for (&end, &v) in self.symbolic_base.col_ptrs()[self.n + 1..].iter().zip(mid) {
            self.values[end - 1] = v;
        }
        self.top.copy_from_slice(top);
        self.mid.copy_from_slice(mid);
        let reg = LdltRegularization {
            dynamic_regularization_signs: Some(&self.signs),
            dynamic_regularization_delta: tunable!("ENOMOTO_T_KKT_PIVOT_DELTA", PIVOT_DELTA, f64),
            dynamic_regularization_epsilon: tunable!("ENOMOTO_T_KKT_PIVOT_EPS", PIVOT_EPS, f64),
        };
        if let Some(mf) = self.mf.as_mut() {
            let t_aug = std::time::Instant::now();
            let ok = mf.factor(&self.values, reg.dynamic_regularization_delta, reg.dynamic_regularization_epsilon);
            if let Some((work, crit, bigsum, critb)) = mf.trace_summary() {
                eprintln!("MFTRACE wall={:.4} work={work:.4} crit={crit:.4} big={bigsum:.4} crit_big={critb:.4} threads={}", t_aug.elapsed().as_secs_f64(), rayon::current_num_threads());
            }
            self.n_regularized = super::multifrontal::DYNREG.swap(0, std::sync::atomic::Ordering::Relaxed);
            if env_str!("ENOMOTO_DEBUG_REFINE").is_some() {
                let vmax = self.values.iter().fold(0.0f64, |m, v| m.max(v.abs()));
                eprintln!("FACTOR aug mf ok={ok} dynreg={} max|value|={vmax:.2e} top[min,max]=[{:.2e},{:.2e}] mid[min,max]=[{:.2e},{:.2e}]", self.n_regularized,
                    top.iter().cloned().fold(f64::INFINITY, f64::min), top.iter().cloned().fold(0.0, f64::max),
                    mid.iter().cloned().fold(f64::INFINITY, f64::min), mid.iter().cloned().fold(f64::NEG_INFINITY, f64::max));
                eprintln!("FACTOR mf ok={ok} t={:.3}s prof={:?} dynreg=0", t_aug.elapsed().as_secs_f64(), super::multifrontal::take_prof());
                for (b, (cnt, t, fl)) in super::multifrontal::take_bucket_prof().into_iter().enumerate() {
                    if cnt > 0 {
                        eprintln!("MFBUCKET b={b} n={cnt} t={t:?} flops={fl:?}");
                    }
                }
            }
            self.factored = true;
            return;
        }
        let _ = self.chol_symbolic.factorize_numeric_ldlt::<f64>(
            &mut self.l_values,
            faer::sparse::SparseColMatRef::new((*self.symbolic_base).as_ref(), self.values.as_slice()),
            Side::Upper,
            reg,
            factor_par(self.chol_symbolic.len_values()),
            PodStack::new(&mut self.numeric_buf),
        );
        self.factored = true;
    }

    /// 直近の分解で `K x = rhs` を解き、`rhs` を解で上書きする。
    pub fn solve_in_place(&mut self, rhs: &mut [f64]) {
        assert!(self.factored, "AugKkt::solve_in_place before factor");
        if let Some(mf) = self.mf.as_ref() {
            mf.solve_in_place(rhs);
            return;
        }
        let dim = self.dim();
        let ldlt = faer::sparse::linalg::cholesky::LdltRef::<usize, f64>::new(&self.chol_symbolic, &self.l_values);
        ldlt.solve_in_place_with_conj(Conj::No, from_column_major_slice_mut(rhs, dim, 1), KKT_PARALLELISM, PodStack::new(&mut self.solve_buf));
    }

    /// `out = K v` (直近の分解の対角を使う)。
    pub fn matvec(&self, a: &FaerCsr, v: &[f64], out: &mut [f64]) {
        let (n, p) = (self.n, self.p);
        let (vx, vy) = v.split_at(n);
        let (ox, oy) = out.split_at_mut(n);
        csr_mat_t_vec_into(a, vy, ox);
        for j in 0..n {
            ox[j] += self.top[j] * vx[j];
        }
        csr_mat_vec_into(a, vx, oy);
        for i in 0..p {
            oy[i] += self.mid[i] * vy[i];
        }
    }

    /// 反復改良付きの求解: `rhs` を解で上書きする (`refine` 回まで、残差が減らなくなれば止める)。
    pub fn solve_refined(&mut self, a: &FaerCsr, rhs: &mut [f64], refine: usize, work: &mut Vec<f64>) {
        if refine == 0 {
            self.solve_in_place(rhs);
            return;
        }
        let dim = self.dim();
        work.resize(3 * dim, 0.0);
        let (b, rest) = work.split_at_mut(dim);
        let (r, kx) = rest.split_at_mut(dim);
        b.copy_from_slice(rhs);
        self.solve_in_place(rhs);
        let mut prev = f64::INFINITY;
        for _ in 0..refine {
            self.matvec(a, rhs, kx);
            let mut nrm = 0.0f64;
            for i in 0..dim {
                r[i] = b[i] - kx[i];
                nrm = nrm.max(r[i].abs());
            }
            if !(nrm < prev * 0.5) || nrm == 0.0 {
                break;
            }
            prev = nrm;
            self.solve_in_place(r);
            for i in 0..dim {
                rhs[i] += r[i];
            }
        }
    }
}

/// [`NormalKkt::v_gram`] の詰め直し先。
struct VGramMap {
    /// 密にする行の数。
    nd: usize,
    /// V の列 q の非零ごとの行き先: 上位ビットが 0 なら密な行列 (列優先、nd x k) の位置、1 なら疎な行の並び (`sq`) の位置。
    dest: Vec<Vec<u32>>,
    /// 疎な行の CSR の行の始まりと、並びの各要素の列 q。
    sptr: Vec<usize>,
    sq: Vec<u32>,
    /// 値の詰め直し先 (使い回す。V の非零の位置は変わらないので、書かれない位置は 0 のまま)。
    vdata: Vec<f64>,
    sval: Vec<f64>,
}


/// 正規方程式 `(A diag(d)^{-1} A^T + δ I) dy = A diag(d)^{-1} r_x - r_y` による拡大系
/// `[diag(d) A^T; A -δI] [dx; dy] = [r_x; r_y]` の求解 (`dx = (r_x - A^T dy) / d`)。
///
/// 正規方程式の行列は正定値なので、疎 Cholesky (`L Lᵀ`、AMD 順序) で分解する。準定値の
/// 拡大系の LDLᵀ は正則化 δ が小さい (1e-10) と順序によってはピボットが崩れる (greenbea、
/// pilot4 で NaN) が、こちらは列を先に消去する順序に固定されるので安定。
///
/// - **稠密な列**: 非零の多い列 (`dense_threshold` 超) が 1 本でもあると `A A^T` は密になる (fit2p は
///   3000 行に対し 25 本の列で L が完全に密)。そうした列 `A_d` は正規方程式から外し、
///   `M = M_s + U U^T` (`U = A_d D_d^{-1/2}`) を Sherman–Morrison–Woodbury で解く:
///   `M^{-1} r = M_s^{-1} r - W (I + U^T W)^{-1} U^T M_s^{-1} r`、`W = M_s^{-1} U` (分解ごとに k 回の求解)。
/// - **組み立て**: 疎な列の要素の組 `(i, k)` が CSC の値の配列のどこへ足されるか (`dest`) を最初に一度だけ
///   求め、毎回は値の配列に直接足し込む (並べ替えや非零パターンの複製をしない)。
/// - 組の数が多すぎる (稠密な列を外しても)、または因子の非零数が [`MAX_FACTOR_NNZ`] を超えるなら
///   [`NormalKkt::new`] は `None` を返し、呼び出し側は
///   [`AugKkt`] を使う。
pub struct NormalKkt {
    n: usize,
    p: usize,
    /// 列 `j` の要素 (行, 値) (CSC)。
    col_ptr: Vec<usize>,
    col_ent: Vec<(usize, f64)>,
    /// 正規方程式に入れる (疎な) 列と、外して Woodbury で扱う稠密な列。
    sparse_cols: Vec<usize>,
    dense_cols: Vec<usize>,
    /// 疎な列の組 (列ごとに連続、列 `sparse_cols[c]` の組は `dest[trip_start[c]..trip_start[c+1]]`) の行き先。
    trip_start: Vec<usize>,
    dest: Vec<u32>,
    /// 疎な列の非零がどれも行の昇順 (重複なし) か (組み立てを出力の列の範囲で並列に分けられる条件)。
    cols_sorted: bool,
    /// 対角 `(i, i)` の行き先。
    diag_dest: Vec<u32>,
    /// CSC の値 (上三角)。
    values: Vec<f64>,
    symbolic_base: std::sync::Arc<SymbolicSparseColMat<usize>>,
    chol_symbolic: SymbolicCholesky<usize>,
    l_values: Vec<f64>,
    numeric_buf: GlobalPodBuffer,
    solve_buf: GlobalPodBuffer,
    /// 直近の分解の `d` の逆数。
    dinv: Vec<f64>,
    /// Woodbury: `W = M_s^{-1} U` (列優先 `p x k`) と `C = I + U^T W` の Cholesky 因子 (下三角、行優先 `k x k`)。
    w_mat: Vec<f64>,
    c_chol: Vec<f64>,
    /// Woodbury を V = L^{-1} P U (疎) で扱うときの V の列 (並べ替えた番号の昇順の位置と値)。`use_v` の間だけ有効。
    v_cols: Vec<(Vec<u32>, Vec<f64>)>,
    /// 直近の分解で V の形を使ったか。
    use_v: bool,
    /// V の形で使う、因子の消去木の親 (並べ替えた番号、根は `usize::MAX`) と並べ替え (`fwd`、`inv`)。
    etree: Vec<usize>,
    perm_fwd: Vec<usize>,
    perm_inv: Vec<usize>,
    /// V の形の求解の作業領域 (長さ p)。
    tmp_v: Vec<f64>,
    /// C = I + V^T V を作るときの詰め直し先 (V の非零の位置は分解ごとに変わらないので最初に作る)。
    v_gram_map: Option<VGramMap>,
    /// 作業領域。
    tmp_n: Vec<f64>,
    tmp_p: Vec<f64>,
    factored: bool,
    /// 対角スケーリングの係数 `S = diag(M)^{-1/2}` (使わないなら空)。
    dscale: Vec<f64>,
    /// MKL PARDISO で分解するとき (試験用 `ENOMOTO_T_CHOL_BACKEND=1`、MKL を読み込めたとき)。
    pardiso: Option<super::pardiso::Pardiso>,
    /// 自前のマルチフロンタル法で分解するとき (既定の `ENOMOTO_T_CHOL_BACKEND=2`、演算量の見積もりが下限以上のとき)。
    mf: Option<super::multifrontal::Multifrontal>,
}

/// [`NormalKkt`] を使う三つ組の数の上限 (これを超えるなら拡大系を使う)。
/// (組 1 つにつき行き先の `u32` 4 バイト。1.5 億で 600 MB。scpm1 は 5000 行・50 万列で約 4,200 万組だが、正規方程式は
/// 5000 x 5000 で済み、拡大系 (記号分解 105 秒、数値分解 1 回 3.6 秒) よりはるかに軽い。試験用 `ENOMOTO_T_NORMAL_MAX_TRIPLETS`)。
const NORMAL_MAX_TRIPLETS: usize = 150_000_000;
/// `ENOMOTO_IPM_G5CANCEL` (2026-11-18 から既定、`=0` で使わない。analysis/vsscip_slow_20261118/g5/README.md): 正規方程式・拡大系を作る途中でも止めの合図
/// ([`crate::cancel::is_cancelled`]) を見て、立っていれば作るのをやめる (`None`)。sorrell3 の前処理の LP プロービングの根の LP の同時実行では、
/// 二段解法が 0.9 秒で勝った後も内点法側が 169162 行の正規方程式 (型の非零 6000 万) を作って並べ替え続け、RSS が 5.3 GB に達していた
fn g5cancel() -> bool {
    let hit = env_def!("ENOMOTO_IPM_G5CANCEL", "1").is_some() && crate::cancel::is_cancelled();
    if hit {
        g5cancel_note("kkt");
    }
    hit
}

/// 診断 `ENOMOTO_IPM_G5CANCEL_LOG` (振る舞いは変えない): `G5CANCEL` で作るのをやめた所を標準エラーへ 1 行出す
pub(crate) fn g5cancel_note(at: &str) {
    if env_str!("ENOMOTO_IPM_G5CANCEL_LOG").is_some() {
        eprintln!("G5CANCEL: stopped in {at}");
    }
}
/// 正規方程式の三つ組の行き先を p x p の位置表で引く行数の上限 (p^2 の要素数、`u32` で 128 MB)。
const DENSE_POS_MAX: usize = 32_000_000;
/// 稠密な列とみなす非零数: `max(DENSE_COL_MIN, DENSE_COL_AVG_FACTOR * 平均)` を超える列。
const DENSE_COL_MIN: usize = 50;
const DENSE_COL_AVG_FACTOR: f64 = 10.0;
/// Woodbury で扱う稠密な列の数の上限 (`W` の大きさ `p * k` とも比べる)。
const DENSE_COL_MAX: usize = 1000;
/// 稠密な列を外すのは行数がこれ以上で、稠密な列の組の数が他の列の組の数のこの倍以上のときだけ。
const DENSE_COL_MIN_ROWS: usize = 1000;
const DENSE_PAIR_RATIO: usize = 4;
const DENSE_W_MAX_ENTRIES: usize = 50_000_000;

/// 正規方程式から外す稠密な列 (Woodbury で扱う)。`col_ptr` は列ごとの非零の数の累計、`p` は行数。
fn dense_cols_of(col_ptr: &[usize], p: usize) -> Vec<usize> {
    let n = col_ptr.len() - 1;
    // 稠密な列の判定
    let avg = col_ptr[n] as f64 / n.max(1) as f64;
    // 試作 `ENOMOTO_IPM_DENSE_AVG_NOSINGLE=1` (既定では使わない。analysis/rootlp_ipm_fail_20261105.md): 平均の非零数を、非零が 1 個の列
    // (スラック) を除いて数える。行の多い問題 (sorrell3: 構造列 1,024 本、行 52,801) ではスラックが平均を下げ、構造列の 2 割が
    // 「稠密でない」側に残って正規方程式の分解が 1 反復 15 秒かかる。
    let avg = if env_str!("ENOMOTO_IPM_DENSE_AVG_NOSINGLE").is_some_and(|v| v != "0") {
        let multi: Vec<usize> = (0..n).map(|j| col_ptr[j + 1] - col_ptr[j]).filter(|&k| k > 1).collect();
        if multi.is_empty() { avg } else { multi.iter().sum::<usize>() as f64 / multi.len() as f64 }
    } else {
        avg
    };
    let thr = (DENSE_COL_MIN as f64).max(tunable!("ENOMOTO_IPM_DENSE_COL_AVG_FACTOR", DENSE_COL_AVG_FACTOR, f64) * avg);
    let mut dense_cols: Vec<usize> = (0..n).filter(|&j| (col_ptr[j + 1] - col_ptr[j]) as f64 > thr).collect();
    // 外すのは、行数が大きく (密な分解が重い) しかも稠密な列が組の大半を占めるときだけ。小さな問題
    // (fit1p、627 行) では密な分解でも安く、外すと残りの M_s の条件が悪くなって Woodbury の精度が落ちる。
    let pairs = |j: usize| {
        let k = col_ptr[j + 1] - col_ptr[j];
        k * (k + 1) / 2
    };
    let dense_pairs: usize = dense_cols.iter().map(|&j| pairs(j)).sum();
    let all_pairs: usize = (0..n).map(pairs).sum();
    if p < DENSE_COL_MIN_ROWS
        || dense_pairs < DENSE_PAIR_RATIO * (all_pairs - dense_pairs)
        || dense_cols.len() > tunable!("ENOMOTO_IPM_DENSE_COL_MAX", DENSE_COL_MAX, usize)
        || dense_cols.len() * p > tunable!("ENOMOTO_IPM_DENSE_W_MAX", DENSE_W_MAX_ENTRIES, usize)
    {
        dense_cols.clear();
    }
    dense_cols
}

/// `ENOMOTO_IPM_NORMAL_LB2` (2026-12-29 から既定、`0`・`off` で切る。analysis/rootheavy_20261228): 正規方程式のパターンができた所で、並べ替えの前に、因子が上限を
/// 越える・拡大系に負けると分かるものをやめる。選ばれる系は前と同じ。sorrell3 (21 秒)・gfd-schedulen180f7d50m30k18 (29 秒) は捨てる系の並べ替えに
/// 内点法のほとんどの時間を使っていた
fn normal_lb2() -> bool {
    env_def!("ENOMOTO_IPM_NORMAL_LB2", "1").is_some()
}

/// 正規方程式の分解の演算量 ([`chol_flops`] と同じ数え方) の下限。外さない列 1 本に非零が `k` 個あれば、`M = A D Aᵀ` はその `k` 行の間が全部埋まる
/// (`k` 本の団) ので、並べ替えによらず、因子にはその行の列が少なくとも `k, k-1, …, 1` 個の非零で入る。パターンを組み立てずに求まる
fn normal_flops_lower_bound(a: &FaerCsr) -> f64 {
    let (p, n) = (a.nrows(), a.ncols());
    let mut col_ptr = vec![0usize; n + 1];
    for i in 0..p {
        for (j, v) in csr_row_iter(a, i) {
            if v != 0.0 {
                col_ptr[j + 1] += 1;
            }
        }
    }
    for j in 0..n {
        col_ptr[j + 1] += col_ptr[j];
    }
    let mut dense = vec![false; n];
    for j in dense_cols_of(&col_ptr, p) {
        dense[j] = true;
    }
    let k = (0..n).filter(|&j| !dense[j]).map(|j| col_ptr[j + 1] - col_ptr[j]).max().unwrap_or(0) as f64;
    k * (k + 1.0) * (2.0 * k + 1.0) / 6.0
}

thread_local! {
    /// このスレッドの直近の [`IpmKkt::new`] が、行列のパターンだけで決まる理由 (組の数・因子の非零数の上限) で作れなかったか
    static TOO_LARGE: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// 正規方程式・拡大系それぞれの同じ印 (拡大系を先に作ることもあるので分けて持ち、[`IpmKkt::new`] の終わりで合わせる)
    static NORMAL_TOO_LARGE: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    static AUG_TOO_LARGE: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// [`note_no_room`]
    static NO_ROOM: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// 内点法の反復の途中で、メモリが尽きる前に止めた印 ([`TOO_LARGE`] と同じく、縮尺を変えてやり直さない) を立てる
pub(crate) fn note_no_room() {
    NO_ROOM.with(|c| c.set(true));
}

/// [`note_no_room`] の印を取り出して下ろす
pub(crate) fn take_no_room() -> bool {
    NO_ROOM.with(|c| c.replace(false))
}

/// [`TOO_LARGE`] を取り出して下ろす。同じパターンの行列 (値の縮尺だけが違う) でもう一度作っても、必ず同じ理由で作れない
pub(crate) fn take_too_large() -> bool {
    TOO_LARGE.with(|c| c.replace(false))
}

/// 次元 `p`、三角の非零 `z` 個のパターンを含む因子の演算量 (列の非零の 2 乗の和) の下限。列 `i` の非零は `p - i` 以下、和は `z` 以上なので、
/// 2 乗の和が最小になるのは `min(t, p - i)` (和がちょうど `z`) のとき
fn chordal_flops_lower_bound(p: usize, z: usize) -> f64 {
    let (pf, full) = (p as f64, p as f64 * (p as f64 + 1.0) / 2.0);
    let rest = (2.0 * (full - z as f64).max(0.0)).sqrt();
    let t = (pf - rest).max(0.0);
    (pf - t) * t * t + t * t * t / 3.0
}

impl NormalKkt {
    /// `A` (`p x n`) から作る。組の数が多すぎれば `None`。
    pub fn new(a: &FaerCsr) -> Option<Self> {
        Self::new_unless(a, &mut |_, _| false)
    }

    /// [`Self::new`] と同じ。ただし、パターンができたら並べ替えの前に、演算数の下限を `lost` に渡し、真なら `None` で返る
    /// (`ENOMOTO_IPM_NORMAL_LB2`、[`normal_lb2`])。下限: 因子の列ごとの非零の和はパターンの三角の非零の数 `z` 以上なので、2 乗の和は `z² / p` 以上
    fn new_unless(a: &FaerCsr, lost: &mut dyn FnMut(f64, f64) -> bool) -> Option<Self> {
        let p = a.nrows();
        let n = a.ncols();
        let mut cnt = vec![0usize; n + 1];
        for i in 0..p {
            for (j, v) in csr_row_iter(a, i) {
                if v != 0.0 {
                    cnt[j + 1] += 1;
                }
            }
        }
        for j in 0..n {
            cnt[j + 1] += cnt[j];
        }
        // `col_ptr[j]` を列 `j` の次の書き込み位置に使い、後で 1 つずらして戻す
        let mut col_ptr = cnt;
        let mut col_ent = vec![(0usize, 0.0f64); col_ptr[n]];
        for i in 0..p {
            for (j, v) in csr_row_iter(a, i) {
                if v != 0.0 {
                    col_ent[col_ptr[j]] = (i, v);
                    col_ptr[j] += 1;
                }
            }
        }
        for j in (1..=n).rev() {
            col_ptr[j] = col_ptr[j - 1];
        }
        col_ptr[0] = 0;
        let dense_cols = dense_cols_of(&col_ptr, p);
        let mut is_dense = vec![false; n];
        for &j in &dense_cols {
            is_dense[j] = true;
        }
        let mut n_trip = 0usize;
        for j in (0..n).filter(|&j| !is_dense[j]) {
            let k = col_ptr[j + 1] - col_ptr[j];
            n_trip += k * (k + 1) / 2;
            if n_trip + p > tunable!("ENOMOTO_T_NORMAL_MAX_TRIPLETS", NORMAL_MAX_TRIPLETS, usize) {
                if env_str!("ENOMOTO_DEBUG_IPM").is_some() {
                    eprintln!("NormalKkt: too many triplets (columns of {k} nonzeros); giving up");
                }
                NORMAL_TOO_LARGE.with(|c| c.set(true));
                return None;
            }
        }
        let dbg = env_str!("ENOMOTO_DEBUG_IPM").is_some();
        let t0 = std::time::Instant::now();
        crate::cancel::alt_chunk(crate::ticks::IC_TRIP, (n_trip + p) as f64);
        // `M = Σ_j a_j a_j^T + I` (疎な列だけ) の上三角のパターンを、組を並べ替えずに列ごとに作る (Gustavson)。
        // 列 `c` の行 `r <= c` は、行 `c` に非零を持つ疎な列 `j` の非零の行のうち `c` 以下のもの。
        let mut m_ptr = vec![0usize; p + 1];
        let mut m_rows: Vec<usize> = Vec::new();
        {
            let mut mark = vec![usize::MAX; p];
            for c in 0..p {
                if c % 1024 == 0 && g5cancel() {
                    return None;
                }
                let start = m_rows.len();
                mark[c] = c;
                m_rows.push(c);
                for (j, v) in csr_row_iter(a, c) {
                    if v == 0.0 || is_dense[j] {
                        continue;
                    }
                    for &(r, _) in &col_ent[col_ptr[j]..col_ptr[j + 1]] {
                        if r <= c && mark[r] != c {
                            mark[r] = c;
                            m_rows.push(r);
                        }
                    }
                }
                m_rows[start..].sort_unstable();
                m_ptr[c + 1] = m_rows.len();
            }
        }
        // 伸ばした余りを返す
        m_rows.shrink_to_fit();
        let symbolic_base = std::sync::Arc::new(SymbolicSparseColMat::<usize>::new_checked(p, p, m_ptr, None, m_rows));
        if normal_lb2() {
            let z = symbolic_base.compute_nnz();
            if z > max_factor_nnz() {
                // 因子の非零はパターンの非零以上なので、並べ替えても上限を越える
                if dbg {
                    eprintln!("NormalKkt: pattern nnz={z} exceeds {} already ({:.2}s); giving up before the ordering", max_factor_nnz(), t0.elapsed().as_secs_f64());
                }
                NORMAL_TOO_LARGE.with(|c| c.set(true));
                return None;
            }
            // 拡大系の側の下限の目安: 最長の (疎な) 列より短い行は列より先に消せるので除き、残りの行どうしのパターンの非零から同じ式で出す
            // (残りの行は、次数の小さい順に消せば必ずどの列より後に来て、そのとき正規方程式のパターンになっている)
            let longest = (0..n).filter(|&j| !is_dense[j]).map(|j| col_ptr[j + 1] - col_ptr[j]).max().unwrap_or(0);
            let late: Vec<bool> = (0..p).map(|i| csr_row_iter(a, i).filter(|&(_, v)| v != 0.0).count() >= longest).collect();
            let pl = late.iter().filter(|&&x| x).count();
            let zl = (0..p).filter(|&c| late[c]).map(|c| symbolic_base.row_indices_of_col_raw(c).iter().filter(|&&r| late[r]).count()).sum::<usize>();
            if lost(z as f64 * z as f64 / p.max(1) as f64, chordal_flops_lower_bound(pl, zl)) {
                return None;
            }
        }
        drop(is_dense);
        if dbg {
            eprintln!(
                "NormalKkt: dense_cols={} triplets={n_trip} pattern nnz={} built in {:.2}s",
                dense_cols.len(),
                symbolic_base.compute_nnz(),
                t0.elapsed().as_secs_f64()
            );
        }
        // 0: faer、1: MKL PARDISO (試験用)、2: 自前のマルチフロンタル法 (既定、第 61 回の比較で決めた)。
        let backend = tunable!("ENOMOTO_T_CHOL_BACKEND", 2u8, u8);
        if g5cancel() {
            return None;
        }
        let chol_symbolic = symbolic_with_ordering(&symbolic_base, dbg, max_factor_nnz())?;
        if g5cancel() {
            return None;
        }
        if dbg {
            eprintln!("NormalKkt: symbolic (AMD) nnz(L)={} at {:.2}s", chol_symbolic.len_values(), t0.elapsed().as_secs_f64());
        }
        // 因子の大きさの判定はマルチフロンタル法の準備 (因子の値の配列 `nnz(L)` 個を確保する) より前に行う
        // (後で判定していたので、rmine15 の元の問題で 61 億個 = 48.8 GB を確保しようとして落ちた)。
        if chol_symbolic.len_values() > max_factor_nnz() {
            if dbg {
                eprintln!("NormalKkt: nnz(L)={} exceeds {} (flops {:.2e}); giving up", chol_symbolic.len_values(), max_factor_nnz(), chol_flops(&chol_symbolic));
            }
            NORMAL_TOO_LARGE.with(|c| c.set(true));
            return None;
        }
        // 疎な列の一覧・列ごとの組の始まり・行き先の表は並べ替えの間は使わないので、因子の大きさが決まってから作る (並べ替えの頂に重ねない)
        let mut sparse_cols = Vec::with_capacity(n - dense_cols.len());
        let mut trip_start = Vec::with_capacity(n - dense_cols.len() + 1);
        let (mut at, mut next_dense) = (0usize, dense_cols.iter().peekable());
        for j in 0..n {
            if next_dense.next_if_eq(&&j).is_some() {
                continue;
            }
            sparse_cols.push(j);
            trip_start.push(at);
            let k = col_ptr[j + 1] - col_ptr[j];
            at += k * (k + 1) / 2;
        }
        trip_start.push(at);
        debug_assert_eq!(at, n_trip);
        // 各組の行き先 (CSC の値の位置) を列内の二分探索で求める (組の順は `trip_start` と同じ)。
        let col_ptrs = symbolic_base.col_ptrs();
        let row_idx = symbolic_base.row_indices();
        // 行数が小さい (p^2 <= DENSE_POS_MAX) なら p x p の位置表を引く (scpm1: 4,500 万組の二分探索に 18 秒かかっていた)。
        let pos_table: Option<Vec<u32>> = (p.checked_mul(p).is_some_and(|pp| pp <= DENSE_POS_MAX)).then(|| {
            let mut t = vec![u32::MAX; p * p];
            for c in 0..p {
                for k in col_ptrs[c]..col_ptrs[c + 1] {
                    t[c * p + row_idx[k]] = k as u32;
                }
            }
            t
        });
        let find = |r: usize, c: usize| -> u32 {
            if let Some(t) = &pos_table {
                return t[c * p + r];
            }
            let seg = &row_idx[col_ptrs[c]..col_ptrs[c + 1]];
            (col_ptrs[c] + seg.binary_search(&r).expect("entry in pattern")) as u32
        };
        if g5cancel() {
            return None;
        }
        let mut dest: Vec<u32> = Vec::with_capacity(n_trip);
        for &j in &sparse_cols {
            let e = &col_ent[col_ptr[j]..col_ptr[j + 1]];
            for a_ in 0..e.len() {
                for b_ in a_..e.len() {
                    let (r1, r2) = (e[a_].0, e[b_].0);
                    dest.push(find(r1.min(r2), r1.max(r2)));
                }
            }
        }
        let diag_dest: Vec<u32> = (0..p).map(|i| find(i, i)).collect();
        drop(pos_table);
        // 2: faer が supernodal を選び、演算量の見積もりが `ENOMOTO_T_MF_MIN_FLOPS` 以上なら自前のマルチフロンタル法で
        // 分解する (小さな・simplicial 向きの因子は faer のまま: osa-60 は因子が 3.2 万で、supernodal にすると遅い)。
        let mut mf = if backend == 2 && chol_flops(&chol_symbolic) >= tunable!("ENOMOTO_T_MF_MIN_FLOPS", 2e7f64, f64) {
            super::multifrontal::Multifrontal::new(&symbolic_base, &chol_symbolic)
        } else {
            None
        };
        // 試験用 (`ENOMOTO_T_CHOL_BACKEND=1`): MKL PARDISO で分解する (読み込めなければ faer)。faer の因子の配列は作らない。
        let pardiso = if backend == 1 {
            super::pardiso::Pardiso::new(p, symbolic_base.col_ptrs(), symbolic_base.row_indices())
        } else {
            None
        };
        if dbg {
            eprintln!("NormalKkt: backend={} flops={:.2e}", if pardiso.is_some() { "pardiso" } else if mf.is_some() { "multifrontal" } else { "faer" }, chol_flops(&chol_symbolic));
        }
        {
            let l = mf.as_ref().map_or(chol_symbolic.len_values(), |m| m.len_values());
            // 密な列を Woodbury で扱うときの行列 (行 × 密な列)
            if !factor_fits("NormalKkt", a, l, p * dense_cols.len(), mf.as_mut(), chol_flops(&chol_symbolic)) {
                NORMAL_TOO_LARGE.with(|c| c.set(true));
                return None;
            }
        }
        let l_values = if pardiso.is_some() || mf.is_some() { Vec::new() } else { vec![0.0f64; chol_symbolic.len_values()] };
        let numeric_buf = if pardiso.is_some() || mf.is_some() {
            GlobalPodBuffer::new(faer::dyn_stack::StackReq::empty())
        } else {
            GlobalPodBuffer::new(chol_symbolic.factorize_numeric_llt_req::<f64>(factor_par(chol_symbolic.len_values())).ok()?)
        };
        let solve_buf = GlobalPodBuffer::new(chol_symbolic.solve_in_place_req::<f64>(1).ok()?);
        let nnz = symbolic_base.compute_nnz();
        let k = dense_cols.len();
        let cols_sorted = sparse_cols.iter().all(|&j| col_ent[col_ptr[j]..col_ptr[j + 1]].windows(2).all(|w| w[0].0 < w[1].0));
        Some(NormalKkt {
            n,
            p,
            col_ptr,
            col_ent,
            sparse_cols,
            dense_cols,
            trip_start,
            dest,
            cols_sorted,
            diag_dest,
            values: vec![0.0; nnz],
            symbolic_base,
            chol_symbolic,
            l_values,
            numeric_buf,
            solve_buf,
            dinv: vec![0.0; n],
            w_mat: vec![0.0; p * k],
            c_chol: vec![0.0; k * k],
            v_cols: Vec::new(),
            use_v: false,
            etree: Vec::new(),
            perm_fwd: Vec::new(),
            perm_inv: Vec::new(),
            tmp_v: Vec::new(),
            v_gram_map: None,
            tmp_n: vec![0.0; n],
            tmp_p: vec![0.0; p],
            factored: false,
            dscale: Vec::new(),
            pardiso,
            mf,
        })
    }

    /// `L` の非零数。
    pub fn factor_nnz(&self) -> usize {
        self.chol_symbolic.len_values()
    }

    /// Woodbury を V の形で扱えるか ([`Self::factor`] の `ENOMOTO_T_WOODBURY_SPARSE_V`)。
    fn sparse_v_ok(&self) -> bool {
        use faer::sparse::linalg::cholesky::SymbolicCholeskyRaw;
        tunable!("ENOMOTO_T_WOODBURY_SPARSE_V", crate::params::interior_point::WOODBURY_SPARSE_V, u8) != 0
            && self.mf.is_none()
            && self.pardiso.is_none()
            && self.dscale.is_empty()
            && matches!(self.chol_symbolic.raw(), SymbolicCholeskyRaw::Simplicial(_))
    }

    /// V = L^{-1} P U の列を到達集合の前進代入で作る (列どうしは並列)。
    fn build_sparse_v(&mut self) {
        use faer::sparse::linalg::cholesky::SymbolicCholeskyRaw;
        use rayon::prelude::*;
        let p = self.p;
        let SymbolicCholeskyRaw::Simplicial(sl) = self.chol_symbolic.raw() else { unreachable!() };
        let (cp, ri) = (sl.col_ptrs(), sl.row_indices());
        if self.etree.len() != p {
            // simplicial の L は列ごとに対角が先頭で、残りの行の最小のものが消去木の親。
            self.etree = (0..p).map(|j| if cp[j + 1] > cp[j] + 1 { ri[cp[j] + 1] } else { usize::MAX }).collect();
            match self.chol_symbolic.perm() {
                Some(pm) => {
                    let (f, i) = pm.arrays();
                    self.perm_fwd = f.to_vec();
                    self.perm_inv = i.to_vec();
                }
                None => {
                    self.perm_fwd = (0..p).collect();
                    self.perm_inv = (0..p).collect();
                }
            }
        }
        let (lv, parent, inv) = (&self.l_values, &self.etree, &self.perm_inv);
        let (dense_cols, dinv, col_ent, col_ptr) = (&self.dense_cols, &self.dinv, &self.col_ent, &self.col_ptr);
        // 2 回目からは到達集合 (V の非零の位置) を使い回し、値だけを前進代入で求める。
        if self.v_cols.len() == dense_cols.len() && !self.v_cols.is_empty() {
            self.v_cols.par_iter_mut().enumerate().for_each_init(
                || vec![0.0f64; p],
                |w, (q, (idx, val))| {
                    let j = dense_cols[q];
                    let sq = dinv[j].sqrt();
                    for &(i, v) in &col_ent[col_ptr[j]..col_ptr[j + 1]] {
                        w[inv[i]] += v * sq;
                    }
                    for &jj in idx.iter() {
                        let jj = jj as usize;
                        let x = w[jj] / lv[cp[jj]];
                        w[jj] = x;
                        if x != 0.0 {
                            for t in cp[jj] + 1..cp[jj + 1] {
                                w[ri[t]] -= lv[t] * x;
                            }
                        }
                    }
                    for (o, &jj) in val.iter_mut().zip(idx.iter()) {
                        *o = w[jj as usize];
                        w[jj as usize] = 0.0;
                    }
                },
            );
            return;
        }
        self.v_gram_map = None;
        self.v_cols = (0..dense_cols.len())
            .into_par_iter()
            .map_init(
                || (vec![0.0f64; p], vec![false; p]),
                |(w, mk), q| {
                    let j = dense_cols[q];
                    let sq = dinv[j].sqrt();
                    let mut reach: Vec<usize> = Vec::new();
                    for &(i, v) in &col_ent[col_ptr[j]..col_ptr[j + 1]] {
                        let mut t = inv[i];
                        w[t] += v * sq;
                        while t != usize::MAX && !mk[t] {
                            mk[t] = true;
                            reach.push(t);
                            t = parent[t];
                        }
                    }
                    // 子の番号は親より小さいので、昇順が前進代入の順。列 jj の L の行はどれも jj の祖先 (到達集合の中)。
                    reach.sort_unstable();
                    for &jj in &reach {
                        let x = w[jj] / lv[cp[jj]];
                        w[jj] = x;
                        if x != 0.0 {
                            for t in cp[jj] + 1..cp[jj + 1] {
                                w[ri[t]] -= lv[t] * x;
                            }
                        }
                    }
                    let vals: Vec<f64> = reach.iter().map(|&jj| w[jj]).collect();
                    for &jj in &reach {
                        w[jj] = 0.0;
                        mk[jj] = false;
                    }
                    (reach.into_iter().map(|v| v as u32).collect(), vals)
                },
            )
            .collect();
    }

    /// C = I + V^T V (行優先、k x k)。V の行のうち非零が `k` の `ENOMOTO_T_WOODBURY_GRAM_DENSE` 倍 (既定 0.5、0 で使わない) 以上の行は
    /// 密な行列にして行列積で、残りの行は行ごとの外積で足す (stormG2_1000: 100 列以上で非零の行 3.7 万が Σ(行の非零)² 5.2e8 の
    /// 9 割を占める。列どうしの内積で作ると 1 回 0.2 秒)。
    fn v_gram(&mut self) -> Vec<f64> {
        use rayon::prelude::*;
        let (p, k) = (self.p, self.dense_cols.len());
        let frac = tunable!("ENOMOTO_T_WOODBURY_GRAM_DENSE", 0.5f64, f64);
        if frac <= 0.0 {
            return self.v_gram_cols();
        }
        let dbg = env_str!("ENOMOTO_DEBUG_WOODBURY").is_some();
        let t0 = std::time::Instant::now();
        if self.v_gram_map.is_none() {
            let vc = &self.v_cols;
            let mut cnt = vec![0u32; p];
            for (idx, _) in vc {
                for &i in idx {
                    cnt[i as usize] += 1;
                }
            }
            let thr = ((frac * k as f64).ceil() as u32).max(1);
            // 密にする行の番号。
            let mut dpos = vec![u32::MAX; p];
            let mut nd = 0usize;
            for i in 0..p {
                if cnt[i] >= thr {
                    dpos[i] = nd as u32;
                    nd += 1;
                }
            }
            // 残りの行の CSR (行 -> 列 q)。
            let mut sptr = vec![0usize; p + 1];
            for i in 0..p {
                sptr[i + 1] = sptr[i] + if dpos[i] == u32::MAX { cnt[i] as usize } else { 0 };
            }
            let mut sq = vec![0u32; sptr[p]];
            let mut fill = sptr.clone();
            let dest: Vec<Vec<u32>> = vc
                .iter()
                .enumerate()
                .map(|(q, (idx, _))| {
                    idx.iter()
                        .map(|&i| {
                            let i = i as usize;
                            if dpos[i] != u32::MAX {
                                (q * nd + dpos[i] as usize) as u32
                            } else {
                                let t = fill[i];
                                fill[i] += 1;
                                sq[t] = q as u32;
                                (t as u32) | 0x8000_0000
                            }
                        })
                        .collect()
                })
                .collect();
            let (nv, ns) = (nd * k, sptr[p]);
            self.v_gram_map = Some(VGramMap { nd, dest, sptr, sq, vdata: vec![0.0; nv], sval: vec![0.0; ns] });
        }
        let vc = &self.v_cols;
        let map = self.v_gram_map.as_mut().unwrap();
        let nd = map.nd;
        {
            // 列 q ごとの行き先は互いに重ならないので、列を並列に詰め直す。
            struct Ptr(*mut f64, *mut f64);
            unsafe impl Sync for Ptr {}
            let ptr = Ptr(map.vdata.as_mut_ptr(), map.sval.as_mut_ptr());
            let ptr = &ptr;
            vc.par_iter().zip(map.dest.par_iter()).for_each(|((_, val), dst)| {
                for (&v, &d) in val.iter().zip(dst) {
                    // SAFETY: 行き先は列どうしで重ならず、配列の長さの内 (詰め直し先を作ったときの位置)。
                    unsafe {
                        if d & 0x8000_0000 == 0 {
                            *ptr.0.add(d as usize) = v;
                        } else {
                            *ptr.1.add((d & 0x7fff_ffff) as usize) = v;
                        }
                    }
                }
            });
        }
        let map = self.v_gram_map.as_ref().unwrap();
        let vd = faer::mat::from_column_major_slice::<f64, usize, usize>(&map.vdata, nd, k);
        let (sq_, sval, sptr) = (&map.sq, &map.sval, &map.sptr);
        let t1 = t0.elapsed().as_secs_f64();
        let gd = if nd > 0 { vd.transpose() * vd } else { faer::Mat::<f64>::zeros(k, k) };
        let t2 = t0.elapsed().as_secs_f64();
        // 外積は行を束ねて並列に足し、束ごとの k x k を合わせる。
        let chunk = p.div_ceil(4 * rayon::current_num_threads().max(1)).max(1);
        let gs = (0..p.div_ceil(chunk))
            .into_par_iter()
            .map(|b| {
                let mut acc = vec![0.0f64; k * k];
                for i in b * chunk..((b + 1) * chunk).min(p) {
                    let (rq, rv) = (&sq_[sptr[i]..sptr[i + 1]], &sval[sptr[i]..sptr[i + 1]]);
                    for a_ in 0..rq.len() {
                        let (qa, va) = (rq[a_], rv[a_]);
                        for b_ in 0..=a_ {
                            let (qb, vb) = (rq[b_], rv[b_]);
                            let (r, c) = if qa >= qb { (qa as usize, qb as usize) } else { (qb as usize, qa as usize) };
                            acc[r * k + c] += va * vb;
                        }
                    }
                }
                acc
            })
            .reduce(|| vec![0.0f64; k * k], |mut x, y| {
                for (a, b) in x.iter_mut().zip(&y) {
                    *a += b;
                }
                x
            });
        if dbg {
            eprintln!("WOODBURY gram parts: build={t1:.3} gemm={:.3} (nd={nd}) outer={:.3} (sparse entries {})", t2 - t1, t0.elapsed().as_secs_f64() - t2, sptr[p]);
        }
        let mut cm = vec![0.0f64; k * k];
        for r in 0..k {
            for c in 0..=r {
                let v = gd.read(r, c) + gs[r * k + c] + if r == c { 1.0 } else { 0.0 };
                cm[r * k + c] = v;
                cm[c * k + r] = v;
            }
        }
        cm
    }

    /// [`Self::v_gram`] の列どうしの内積の版。
    fn v_gram_cols(&self) -> Vec<f64> {
        use rayon::prelude::*;
        let (p, k) = (self.p, self.dense_cols.len());
        let vc = &self.v_cols;
        let rows: Vec<Vec<f64>> = (0..k)
            .into_par_iter()
            .map_init(
                || vec![0.0f64; p],
                |w, r| {
                    for (&i, &v) in vc[r].0.iter().zip(&vc[r].1) {
                        w[i as usize] = v;
                    }
                    let row: Vec<f64> = (0..=r).map(|c| vc[c].0.iter().zip(&vc[c].1).map(|(&i, &v)| v * w[i as usize]).sum::<f64>()).collect();
                    for &i in &vc[r].0 {
                        w[i as usize] = 0.0;
                    }
                    row
                },
            )
            .collect();
        let mut cm = vec![0.0f64; k * k];
        for r in 0..k {
            for c in 0..=r {
                let v = rows[r][c] + if r == c { 1.0 } else { 0.0 };
                cm[r * k + c] = v;
                cm[c * k + r] = v;
            }
        }
        cm
    }

    /// V の形で `rhs ← (M_s + U U^T)^{-1} rhs` を解く ([`Self::factor`] の `ENOMOTO_T_WOODBURY_SPARSE_V`)。
    fn solve_woodbury_v(&mut self, rhs: &mut [f64]) {
        use faer::sparse::linalg::cholesky::SymbolicCholeskyRaw;
        let (p, k) = (self.p, self.dense_cols.len());
        let SymbolicCholeskyRaw::Simplicial(sl) = self.chol_symbolic.raw() else { unreachable!() };
        let (cp, ri) = (sl.col_ptrs(), sl.row_indices());
        let lv = &self.l_values;
        let z = &mut self.tmp_v;
        z.resize(p, 0.0);
        for t in 0..p {
            z[t] = rhs[self.perm_fwd[t]];
        }
        for j in 0..p {
            let x = z[j] / lv[cp[j]];
            z[j] = x;
            if x != 0.0 {
                for t in cp[j] + 1..cp[j + 1] {
                    z[ri[t]] -= lv[t] * x;
                }
            }
        }
        let mut g: Vec<f64> = self.v_cols.iter().map(|(idx, val)| idx.iter().zip(val).map(|(&i, &v)| v * z[i as usize]).sum()).collect();
        let l = &self.c_chol;
        for r in 0..k {
            let mut v = g[r];
            for t in 0..r {
                v -= l[r * k + t] * g[t];
            }
            g[r] = v / l[r * k + r];
        }
        for r in (0..k).rev() {
            let mut v = g[r];
            for t in r + 1..k {
                v -= l[t * k + r] * g[t];
            }
            g[r] = v / l[r * k + r];
        }
        for (q, (idx, val)) in self.v_cols.iter().enumerate() {
            let gq = g[q];
            if gq != 0.0 {
                for (&i, &v) in idx.iter().zip(val) {
                    z[i as usize] -= gq * v;
                }
            }
        }
        for j in (0..p).rev() {
            let mut x = z[j];
            for t in cp[j] + 1..cp[j + 1] {
                x -= lv[t] * z[ri[t]];
            }
            z[j] = x / lv[cp[j]];
        }
        for t in 0..p {
            rhs[self.perm_fwd[t]] = z[t];
        }
    }

    /// `M_s` (疎な列だけの正規方程式) の Cholesky で `rhs` を上書きして解く。
    fn solve_ms(&mut self, rhs: &mut [f64]) {
        // 対角スケーリングして分解したなら M^{-1} r = S (S M S)^{-1} S r。
        let scaled = !self.dscale.is_empty();
        if scaled {
            for (v, s) in rhs.iter_mut().zip(&self.dscale) {
                *v *= s;
            }
        }
        if let Some(pd) = self.pardiso.as_mut() {
            pd.solve_in_place(rhs);
        } else if let Some(mf) = self.mf.as_ref() {
            mf.solve_in_place(rhs);
        } else {
            let llt = faer::sparse::linalg::cholesky::LltRef::<usize, f64>::new(&self.chol_symbolic, &self.l_values);
            llt.solve_in_place_with_conj(Conj::No, from_column_major_slice_mut(rhs, self.p, 1), KKT_PARALLELISM, PodStack::new(&mut self.solve_buf));
        }
        if scaled {
            for (v, s) in rhs.iter_mut().zip(&self.dscale) {
                *v *= s;
            }
        }
    }

    /// `d` (上段対角、正) と `δ` で分解する。分解に失敗すれば `false`。
    pub fn factor(&mut self, d: &[f64], delta: f64) -> bool {
        use rayon::prelude::*;
        let (n, p) = (self.n, self.p);
        let t_asm = std::time::Instant::now();
        self.dinv.par_iter_mut().zip(d.par_iter()).for_each(|(o, &v)| *o = 1.0 / v);
        // 疎な列の組の値を CSC の値の配列に直接足し込む。
        self.values.fill(0.0);
        // 組の数が `ENOMOTO_T_NORMAL_ASM_PAR` (既定 `NORMAL_ASM_PAR_MIN_TRIPLETS`、0 で使わない) 以上なら、出力 (上三角の CSC)
        // の列の範囲ごとにスレッドへ分けて足し込む。列の非零が行の昇順なら組 (a, b) (a <= b) の行き先は行 `b` の列なので、各スレッドは
        // 全ての列を同じ順に見て、自分の範囲に行き先を持つ組だけを足す。各値への足し込みの順は逐次と同じで、結果はビット一致
        // (scpm1: 5000 x 5000 の密な正規方程式に 1 反復 7,800 万組、逐次で 0.56 秒)。
        let par_min = tunable!("ENOMOTO_T_NORMAL_ASM_PAR", crate::params::interior_point::NORMAL_ASM_PAR_MIN_TRIPLETS, usize);
        let nthr = rayon::current_num_threads();
        if par_min > 0 && self.dest.len() >= par_min && nthr > 1 && self.cols_sorted {
            let p_ = self.p;
            let cp = self.symbolic_base.col_ptrs();
            let total = cp[p_];
            let nb = (2 * nthr).min(p_.max(1));
            // 値の数がほぼ等しくなる列の境 (出力の列の範囲)。
            let mut bounds = vec![0usize];
            for k in 1..nb {
                let target = total * k / nb;
                let c = cp.partition_point(|&v| v < target).min(p_);
                if c > *bounds.last().unwrap() {
                    bounds.push(c);
                }
            }
            bounds.push(p_);
            let mut slices: Vec<(usize, usize, &mut [f64])> = Vec::with_capacity(bounds.len());
            let mut rest: &mut [f64] = &mut self.values;
            let mut consumed = 0usize;
            for w in bounds.windows(2) {
                let (lo, hi) = (cp[w[0]], cp[w[1]]);
                let (head, tail) = std::mem::take(&mut rest).split_at_mut(hi - consumed);
                slices.push((w[0], w[1], head));
                debug_assert_eq!(lo, consumed);
                consumed = hi;
                rest = tail;
            }
            let (sparse_cols, col_ent, col_ptr, trip_start, dest, dinv) = (&self.sparse_cols, &self.col_ent, &self.col_ptr, &self.trip_start, &self.dest, &self.dinv);
            slices.into_par_iter().for_each(|(clo, chi, slice)| {
                let vbase = cp[clo];
                for (c, &j) in sparse_cols.iter().enumerate() {
                    let e = &col_ent[col_ptr[j]..col_ptr[j + 1]];
                    let blo = e.partition_point(|x| x.0 < clo);
                    let bhi = e.partition_point(|x| x.0 < chi);
                    if blo == bhi {
                        continue;
                    }
                    let dst = &dest[trip_start[c]..trip_start[c + 1]];
                    let di = dinv[j];
                    let len = e.len();
                    for a_ in 0..bhi {
                        // 組の並び (a_ が外側、b_ = a_.. が内側) での (a_, a_) の位置。
                        let off = a_ * len - if a_ == 0 { 0 } else { a_ * (a_ - 1) / 2 };
                        let va = e[a_].1 * di;
                        for b_ in blo.max(a_)..bhi {
                            slice[dst[off + b_ - a_] as usize - vbase] += va * e[b_].1;
                        }
                    }
                }
            });
        } else {
        let vals = &mut self.values;
        for (c, &j) in self.sparse_cols.iter().enumerate() {
            let e = &self.col_ent[self.col_ptr[j]..self.col_ptr[j + 1]];
            let dst = &self.dest[self.trip_start[c]..self.trip_start[c + 1]];
            let di = self.dinv[j];
            let mut t = 0usize;
            for a_ in 0..e.len() {
                let va = e[a_].1 * di;
                for b_ in a_..e.len() {
                    vals[dst[t] as usize] += va * e[b_].1;
                    t += 1;
                }
            }
        }
        }
        let vals = &mut self.values;
        for &q in &self.diag_dest {
            vals[q as usize] += delta;
        }
        // 試験用 (`ENOMOTO_T_NORMAL_DIAG_SCALE=1`): 対角が 1 になるよう S M S (S = diag(M)^{-1/2}) にしてから分解する
        // (動的正則化の閾値は絶対値なので、終盤に対角の幅が広がると、どのピボットを置き換えるかが行の尺度に左右される)。
        if tunable!("ENOMOTO_T_NORMAL_DIAG_SCALE", 0u8, u8) != 0 {
            let p_ = self.p;
            self.dscale.resize(p_, 1.0);
            for i in 0..p_ {
                let dg = vals[self.diag_dest[i] as usize];
                self.dscale[i] = if dg > 0.0 && dg.is_finite() { 1.0 / dg.sqrt() } else { 1.0 };
            }
            let cp = self.symbolic_base.col_ptrs();
            let ri = self.symbolic_base.row_indices();
            for c in 0..p_ {
                let sc = self.dscale[c];
                for k in cp[c]..cp[c + 1] {
                    vals[k] *= sc * self.dscale[ri[k]];
                }
            }
        } else {
            self.dscale.clear();
        }
        let t_num = std::time::Instant::now();
        FACTOR_PROF.with(|c| {
            let (a, n_) = c.get();
            c.set((a + t_asm.elapsed().as_secs_f64(), n_));
        });
        let m = faer::sparse::SparseColMatRef::<usize, f64>::new((*self.symbolic_base).as_ref(), &self.values);
        let reg = faer::sparse::linalg::cholesky::LltRegularization {
            dynamic_regularization_delta: tunable!("ENOMOTO_T_NORMAL_PIVOT_DELTA", 1e-8, f64),
            dynamic_regularization_epsilon: tunable!("ENOMOTO_T_NORMAL_PIVOT_EPS", 1e-14, f64),
        };
        let ok = if let Some(pd) = self.pardiso.as_mut() {
            let _ = (m, reg);
            pd.factor(&self.values)
        } else if let Some(mf) = self.mf.as_mut() {
            let _ = m;
            let ok = mf.factor(&self.values, reg.dynamic_regularization_delta, reg.dynamic_regularization_epsilon);
            if let Some((work, crit, bigsum, critb)) = mf.trace_summary() {
                eprintln!("MFTRACE wall={:.4} work={work:.4} crit={crit:.4} big={bigsum:.4} crit_big={critb:.4} threads={}", t_num.elapsed().as_secs_f64(), rayon::current_num_threads());
            }
            if env_str!("ENOMOTO_DEBUG_REFINE").is_some() {
                eprintln!("FACTOR mf ok={ok} t={:.3}s prof={:?} dynreg={}", t_num.elapsed().as_secs_f64(), super::multifrontal::take_prof(), super::multifrontal::DYNREG.swap(0, std::sync::atomic::Ordering::Relaxed));
                for (b, (cnt, t, fl)) in super::multifrontal::take_bucket_prof().into_iter().enumerate() {
                    if cnt > 0 {
                        eprintln!("MFBUCKET b={b} n={cnt} t={t:?} flops={fl:?}");
                    }
                }
            }
            ok
        } else {
            let r = self.chol_symbolic
                .factorize_numeric_llt::<f64>(&mut self.l_values, m, Side::Upper, reg, factor_par(self.chol_symbolic.len_values()), PodStack::new(&mut self.numeric_buf));
            if env_str!("ENOMOTO_DEBUG_REFINE").is_some() {
                match &r {
                    Ok(_) => eprintln!("FACTOR faer ok"),
                    Err(e) => eprintln!("FACTOR faer err minor={} nan_in_values={}", e.non_positive_definite_minor, self.values.iter().any(|v| !v.is_finite())),
                }
            }
            r.is_ok()
        };
        self.factored = ok;
        FACTOR_PROF.with(|c| {
            let (a, n_) = c.get();
            c.set((a, n_ + t_num.elapsed().as_secs_f64()));
        });
        if !ok {
            if env_str!("ENOMOTO_DEBUG_REFINE").is_some() {
                let nf = self.values.iter().filter(|v| !v.is_finite()).count();
                let (dmin, dmax) = d.iter().fold((f64::INFINITY, 0.0f64), |(a, b), &v| (a.min(v), b.max(v)));
                let (vmin, vmax) = self.values.iter().fold((f64::INFINITY, 0.0f64), |(a, b), &v| (a.min(v.abs()), b.max(v.abs())));
                let ds = self.dscale.iter().fold((f64::INFINITY, 0.0f64), |(a, b), &v| (a.min(v), b.max(v)));
                eprintln!("FACTOR fail: nonfinite values={nf} d=[{dmin:.2e},{dmax:.2e}] |values|=[{vmin:.2e},{vmax:.2e}] dscale=[{:.2e},{:.2e}] delta={delta:.2e}", ds.0, ds.1);
            }
            return false;
        }
        // Woodbury: W = M_s^{-1} U (U の列 q = a_q * sqrt(dinv_q))、C = I + U^T W の Cholesky。
        let k = self.dense_cols.len();
        if env_str!("ENOMOTO_DEBUG_WOODBURY").is_some() {
            use std::sync::atomic::Ordering::Relaxed;
            let st: Vec<u64> = NK_SOLVE_STAT.iter().map(|a| a.swap(0, Relaxed)).collect();
            eprintln!("NKSOLVE since last factor: n={} rhs={:.3}s ms={:.3}s at={:.3}s", st[0], st[1] as f64 * 1e-9, st[2] as f64 * 1e-9, st[3] as f64 * 1e-9);
        }
        if k > 0 {
            let t_w = std::time::Instant::now();
            // `ENOMOTO_T_WOODBURY_SPARSE_V` (既定 `WOODBURY_SPARSE_V`): faer の simplicial の因子なら、W = M_s^{-1} U (密な p x k) の代わりに
            // V = L^{-1} P U を疎のまま持つ (M_s = P^T L L^T P)。C = I + V^T V、求解は
            // `M^{-1} r = P^T L^{-T} (z - V C^{-1} V^T z)`、`z = L^{-1} P r`。V の列は u_q の非零から消去木を根までたどった到達集合だけで、
            // stormG2_1000 (p = 37.8 万、稠密な列 119 本) では p x k の 14.8%。毎回の求解の稠密な積和 (2 p k) と、W を作る 119 本の
            // 全体の求解がなくなる。
            self.use_v = self.sparse_v_ok();
            let mut cm = if self.use_v {
                self.build_sparse_v();
                if env_str!("ENOMOTO_DEBUG_WOODBURY").is_some() {
                    let nnz: usize = self.v_cols.iter().map(|c| c.0.len()).sum();
                    eprintln!("WOODBURY sparse V: p={p} k={k} nnz(V)={nnz} ({:.3} of p k) built in {:.3}s", nnz as f64 / (p * k) as f64, t_w.elapsed().as_secs_f64());
                }
                if env_str!("ENOMOTO_DEBUG_WOODBURY_ROWS").is_some() {
                    let mut cnt = vec![0u32; p];
                    for (idx, _) in &self.v_cols {
                        for &i in idx {
                            cnt[i as usize] += 1;
                        }
                    }
                    let mut hist = [0usize; 8];
                    let mut sq = 0.0f64;
                    for &c in &cnt {
                        sq += (c as f64) * (c as f64);
                        let b = match c { 0 => 0, 1 => 1, 2..=3 => 2, 4..=15 => 3, 16..=59 => 4, 60..=99 => 5, 100..=118 => 6, _ => 7 };
                        hist[b] += 1;
                    }
                    eprintln!("WOODBURY V rows: hist(0,1,2-3,4-15,16-59,60-99,100-118,119+)={hist:?} sum(rownnz^2)={sq:.3e}");
                }
                let t_g = std::time::Instant::now();
                let g = self.v_gram();
                if env_str!("ENOMOTO_DEBUG_WOODBURY").is_some() {
                    eprintln!("WOODBURY sparse V gram {:.3}s", t_g.elapsed().as_secs_f64());
                }
                g
            } else {
            let mut w = std::mem::take(&mut self.w_mat);
            for q in 0..k {
                let j = self.dense_cols[q];
                let col = &mut w[q * p..(q + 1) * p];
                col.fill(0.0);
                let sq = self.dinv[j].sqrt();
                for &(i, v) in &self.col_ent[self.col_ptr[j]..self.col_ptr[j + 1]] {
                    col[i] = v * sq;
                }
            }
            // multifrontal なら列を束ねて行列積で解き、束どうしは並列に回す。束の大きさは列をスレッドに
            // 等分した数 (4 本以上、`ENOMOTO_T_WOODBURY_BLOCK` (既定 64) 本以下、0 なら 1 本ずつ)。
            let block_max = tunable!("ENOMOTO_T_WOODBURY_BLOCK", 64usize, usize);
            let block = k.div_ceil(rayon::current_num_threads().max(1)).max(4).min(block_max);
            if block > 0 && self.pardiso.is_none() && self.mf.is_some() {
                use rayon::prelude::*;
                let mf = self.mf.as_ref().unwrap();
                let dscale = &self.dscale;
                w.par_chunks_mut(p * block).for_each(|cols| {
                    if !dscale.is_empty() {
                        for col in cols.chunks_mut(p) {
                            for (v, s) in col.iter_mut().zip(dscale) {
                                *v *= s;
                            }
                        }
                    }
                    mf.solve_multi_in_place(cols, cols.len() / p);
                    if !dscale.is_empty() {
                        for col in cols.chunks_mut(p) {
                            for (v, s) in col.iter_mut().zip(dscale) {
                                *v *= s;
                            }
                        }
                    }
                });
            } else if block > 0 && self.pardiso.is_none() && tunable!("ENOMOTO_T_WOODBURY_FAER_PAR", 1u8, u8) != 0 {
                // faer の分解 (simplicial を選んだ小さな因子) でも、列を束ねて複数の右辺を 1 回で解き (因子を 1 回読むだけで
                // 済む)、束どうしは並列に回す。従来は 1 本ずつ逐次に解いていて、stormG2_1000 (行 37.8 万、稠密な列 119 本、
                // nnz(L) 458 万) では分解そのものは 8.6e7 flops なのに Woodbury の求解で 1 反復 1.7 秒かかっていた。
                use rayon::prelude::*;
                let llt = faer::sparse::linalg::cholesky::LltRef::<usize, f64>::new(&self.chol_symbolic, &self.l_values);
                let req = self.chol_symbolic.solve_in_place_req::<f64>(block).unwrap();
                let dscale = &self.dscale;
                w.par_chunks_mut(p * block).for_each(|cols| {
                    let nc = cols.len() / p;
                    if !dscale.is_empty() {
                        for col in cols.chunks_mut(p) {
                            for (v, s) in col.iter_mut().zip(dscale) {
                                *v *= s;
                            }
                        }
                    }
                    let mut buf = GlobalPodBuffer::new(req);
                    llt.solve_in_place_with_conj(Conj::No, from_column_major_slice_mut(cols, p, nc), faer::Parallelism::None, PodStack::new(&mut buf));
                    if !dscale.is_empty() {
                        for col in cols.chunks_mut(p) {
                            for (v, s) in col.iter_mut().zip(dscale) {
                                *v *= s;
                            }
                        }
                    }
                });
            } else {
                for q in 0..k {
                    self.solve_ms(&mut w[q * p..(q + 1) * p]);
                }
            }
            self.w_mat = w;
            if env_str!("ENOMOTO_DEBUG_WOODBURY_REACH").is_some() && self.mf.is_none() {
                use faer::sparse::linalg::cholesky::SymbolicCholeskyRaw;
                if let SymbolicCholeskyRaw::Simplicial(sl) = self.chol_symbolic.raw() {
                    let cp = sl.col_ptrs();
                    let ri = sl.row_indices();
                    let parent: Vec<usize> = (0..p).map(|j| if cp[j + 1] > cp[j] + 1 { ri[cp[j] + 1] } else { usize::MAX }).collect();
                    let diag_first = (0..p).all(|j| cp[j + 1] == cp[j] || ri[cp[j]] == j);
                    let inv: Vec<usize> = match self.chol_symbolic.perm() {
                        Some(pm) => pm.arrays().1.to_vec(),
                        None => (0..p).collect(),
                    };
                    let mut mark = vec![usize::MAX; p];
                    let mut total = 0usize;
                    for q in 0..k {
                        let j = self.dense_cols[q];
                        for &(i, _) in &self.col_ent[self.col_ptr[j]..self.col_ptr[j + 1]] {
                            let mut v = inv[i];
                            while v != usize::MAX && mark[v] != q {
                                mark[v] = q;
                                total += 1;
                                v = parent[v];
                            }
                        }
                    }
                    eprintln!("WOODBURY reach: diag_first={diag_first} sum|reach|={total} p*k={} ratio={:.4}", p * k, total as f64 / (p * k) as f64);
                }
            }
            if env_str!("ENOMOTO_DEBUG_WOODBURY").is_some() {
                eprintln!("WOODBURY p={p} k={k} block={block} solve={:.3}s", t_w.elapsed().as_secs_f64());
            }
            let mut cm = vec![0.0f64; k * k];
            for r in 0..k {
                let jr = self.dense_cols[r];
                let sq = self.dinv[jr].sqrt();
                for c in 0..k {
                    let wc = &self.w_mat[c * p..(c + 1) * p];
                    let mut acc = 0.0;
                    for &(i, v) in &self.col_ent[self.col_ptr[jr]..self.col_ptr[jr + 1]] {
                        acc += v * wc[i];
                    }
                    cm[r * k + c] = sq * acc + if r == c { 1.0 } else { 0.0 };
                }
            }
            cm
            };
            // 対称化してから密 Cholesky (行優先の下三角)
            for r in 0..k {
                for c in 0..r {
                    let v = 0.5 * (cm[r * k + c] + cm[c * k + r]);
                    cm[r * k + c] = v;
                    cm[c * k + r] = v;
                }
            }
            for c in 0..k {
                let mut dg = cm[c * k + c];
                for t in 0..c {
                    dg -= cm[c * k + t] * cm[c * k + t];
                }
                if !(dg > 0.0) {
                    self.factored = false;
                    return false;
                }
                let dg = dg.sqrt();
                cm[c * k + c] = dg;
                for r in c + 1..k {
                    let mut v = cm[r * k + c];
                    for t in 0..c {
                        v -= cm[r * k + t] * cm[c * k + t];
                    }
                    cm[r * k + c] = v / dg;
                }
            }
            self.c_chol = cm;
        }
        let _ = n;
        true
    }

    /// `[dx; dy]` を `rhs = [r_x; r_y]` に上書きする (`δ` は直近の分解のもの)。
    pub fn solve_in_place(&mut self, a: &FaerCsr, at: &FaerCsr, rhs: &mut [f64]) {
        use rayon::prelude::*;
        assert!(self.factored, "NormalKkt::solve_in_place before factor");
        let (n, p) = (self.n, self.p);
        let (rx, ry) = rhs.split_at_mut(n);
        let t_s0 = std::time::Instant::now();
        // dy の右辺 = A D^{-1} r_x - r_y
        self.tmp_n.par_iter_mut().zip(rx.par_iter()).zip(self.dinv.par_iter()).for_each(|((t, &r), &di)| *t = r * di);
        csr_mat_vec_into(a, &self.tmp_n, &mut self.tmp_p);
        ry.par_iter_mut().zip(self.tmp_p.par_iter()).for_each(|(y, &t)| *y = t - *y);
        let k = self.dense_cols.len();
        let t_s1 = std::time::Instant::now();
        if k > 0 && self.use_v {
            self.solve_woodbury_v(ry);
        } else {
            self.solve_ms(ry);
        }
        // Woodbury の補正: dy -= W C^{-1} U^T dy0
        if k > 0 && !self.use_v {
            let mut g = vec![0.0f64; k];
            for (q, &j) in self.dense_cols.iter().enumerate() {
                let sq = self.dinv[j].sqrt();
                g[q] = sq * self.col_ent[self.col_ptr[j]..self.col_ptr[j + 1]].iter().map(|&(i, v)| v * ry[i]).sum::<f64>();
            }
            // C t = g (C = L L^T)
            let l = &self.c_chol;
            for r in 0..k {
                let mut v = g[r];
                for t in 0..r {
                    v -= l[r * k + t] * g[t];
                }
                g[r] = v / l[r * k + r];
            }
            for r in (0..k).rev() {
                let mut v = g[r];
                for t in r + 1..k {
                    v -= l[t * k + r] * g[t];
                }
                g[r] = v / l[r * k + r];
            }
            for q in 0..k {
                let gq = g[q];
                if gq != 0.0 {
                    let wq = &self.w_mat[q * p..(q + 1) * p];
                    ry.par_iter_mut().zip(wq.par_iter()).for_each(|(y, &w)| *y -= gq * w);
                }
            }
        }
        let t_s2 = std::time::Instant::now();
        // dx = D^{-1} (r_x - A^T dy)
        at_mul(a, at, ry, &mut self.tmp_n);
        rx.par_iter_mut().zip(self.tmp_n.par_iter()).zip(self.dinv.par_iter()).for_each(|((x, &t), &di)| *x = (*x - t) * di);
        {
            use std::sync::atomic::Ordering::Relaxed;
            NK_SOLVE_STAT[0].fetch_add(1, Relaxed);
            NK_SOLVE_STAT[1].fetch_add((t_s1 - t_s0).as_nanos() as u64, Relaxed);
            NK_SOLVE_STAT[2].fetch_add((t_s2 - t_s1).as_nanos() as u64, Relaxed);
            NK_SOLVE_STAT[3].fetch_add(t_s2.elapsed().as_nanos() as u64, Relaxed);
        }
    }
}

/// 拡大系の分解 (LDLᵀ、`ENOMOTO_IPM_LDLT_BLOCK` あり) の演算 1 つの時間が、正規方程式の分解 (LLᵀ) の何倍か (`ENOMOTO_IPM_KKT_WORK` の比べで使う)。
/// 初めの分解 5 回の秒を演算量で割った比の中央値: qap15 0.82・triptim1 1.18・nug08-3rd 1.19 (4 スレッド)・supportcase10 1.31・opm2-z10-s4 1.31
/// (analysis/lpcap_20270102)
const LDLT_FLOP_COST: f64 = 1.19;

/// 内点法の Newton 系 `[diag(top) A^T; A -δI]` の解法: 正規方程式 (既定) か拡大系。
pub enum IpmKkt {
    Normal(NormalKkt),
    Aug(AugKkt),
}

impl IpmKkt {
    /// 行列 `A` を `diag(dr) A diag(dc)` に替える。非零の位置は同じなので、並べ替えと記号分解はそのまま使える (次に分解するまで求解はできない)
    pub fn rescale(&mut self, dr: &[f64], dc: &[f64]) {
        match self {
            IpmKkt::Normal(k) => {
                for j in 0..k.n {
                    for e in &mut k.col_ent[k.col_ptr[j]..k.col_ptr[j + 1]] {
                        e.1 *= dr[e.0] * dc[j];
                    }
                }
                k.factored = false;
            }
            IpmKkt::Aug(k) => {
                let sym = k.symbolic_base.clone();
                for (i, r) in dr.iter().enumerate() {
                    // 各列の最後は下段の対角
                    let rg = sym.col_range(k.n + i);
                    for e in rg.start..rg.end - 1 {
                        k.values[e] *= r * dc[sym.row_indices()[e]];
                    }
                }
                k.factored = false;
            }
        }
    }

    /// 診断用 (`ENOMOTO_DEBUG_IPM`): 多前線法を使っていれば (因子の配列の要素数、使い回しの置き場の要素数の合計、その本数)。
    pub fn mf_stats(&self) -> Option<(usize, usize, usize)> {
        let mf = match self {
            IpmKkt::Normal(k) => k.mf.as_ref(),
            IpmKkt::Aug(k) => k.mf.as_ref(),
        }?;
        let (pv, pn) = mf.pool_values();
        Some((mf.len_values(), pv, pn))
    }

    /// 正規方程式を作れればそれを、だめ (稠密な列・因子が大きすぎる) なら拡大系を使う。
    /// `ENOMOTO_IPM_AUGMENTED=1` で常に拡大系。どちらも因子の非零数が [`MAX_FACTOR_NNZ`] を超えるなら
    /// `None` (内点法を諦める)。
    pub fn new(a: &FaerCsr) -> Option<Self> {
        // `ENOMOTO_IPM_ORDER_BUSY` ([`symbolic_with_ordering`]): 前に待つのをやめた大きな並べ替えがまだ回っていれば、大きな系は組み立てる前にやめる
        // (bohle の 4 スレッドでは、拡大系の組み立て (位置の並べ替え) だけで RSS が 5 GB → 11 GB に増えていた)
        if order_busy(a.compute_nnz() + a.nrows() + a.ncols()) {
            g5cancel_note("kkt (an abandoned ordering is still running)");
            return None;
        }
        crate::memguard::trace(&format!("IpmKkt::new start (rows {}, columns {}, nonzeros {})", a.nrows(), a.ncols(), a.compute_nnz()));
        // 試作 `ENOMOTO_MIP_MEMGUARD_PRE` の `y`: KKT 系の組み立ての前。拡大系の組 (非零 + 次元) ごとに、位置の組 16 B・値 8 B・
        // パターンの行の番号 8 B・並べ替えの順 8 B と並べ替えの一時領域 24 B、次元ごとに列の先頭 8 B
        {
            let (e, d) = ((a.compute_nnz() + a.nrows() + a.ncols()) as u64, (a.nrows() + a.ncols()) as u64);
            if !crate::memguard::room_for("KKT assembly", 64 * e + 8 * d) {
                return None;
            }
        }
        TOO_LARGE.with(|c| c.set(false));
        NORMAL_TOO_LARGE.with(|c| c.set(false));
        AUG_TOO_LARGE.with(|c| c.set(false));
        // 先に作った拡大系 (`Some(None)` は作れなかった)
        let mut aug: Option<Option<IpmKkt>> = None;
        if env_str!("ENOMOTO_IPM_AUGMENTED").is_none() {
            // `ENOMOTO_IPM_KKT_AUG_RATIO=r` (既定 4、2026-11-22 から。`=0` で比べない。analysis/rootlp_ipm_fail_20261105.md・analysis/shelved_20261122): 正規方程式の分解の演算量が
            // 1e9 以上なら拡大系の記号分解もして、正規方程式が拡大系の r 倍より重ければ拡大系を使う。sorrell3 の根の LP
            // (構造列 1,024 本・行 52,801) は正規方程式 1.8e10 flops (1 反復 15 秒、15 反復で期限)、拡大系 3.5e8 flops (49 反復 38 秒)。
            let r = tunable!("ENOMOTO_IPM_KKT_AUG_RATIO", 4.0f64, f64);
            // `ENOMOTO_IPM_NORMAL_LB` (既定オン、`0` か `off` で前の順。analysis/rootheavy_20261228): 正規方程式の演算量の下限
            // ([`normal_flops_lower_bound`]) だけで下の比べに負けると分かれば、正規方程式を組み立てない (選ばれる系は前の順と同じ)。
            // supportcase42 の根の LP は最長の列が 8886 行で、組み立てと並べ替えに 28 秒かけて捨てていた (拡大系の分解は 3.2e7 flops)
            //
            // 試作 `ENOMOTO_IPM_KKT_WORK` (既定オフ、analysis/lpcap_20270102): r 倍という固定の比の代わりに、反復 1 回の手間の見込み
            // ([`Self::iter_work`]、分解と求解の仕事の量に実測の重みを掛けたもの) を比べ、軽い方を使う。下限での打ち切りも、分解の演算量の下限だけで
            // 拡大系の 1 反復より重いときだけにする (選ばれる系は全部作って比べたときと同じ)
            let by_work = env_def!("ENOMOTO_IPM_KKT_WORK", "0").is_some_and(|v| v == "1");
            let (nz, nc) = (a.compute_nnz(), a.ncols());
            // LDLᵀ の演算 1 つは LLᵀ の [`LDLT_FLOP_COST`] 倍かかるので、その分を拡大系に足して比べる (手間の時計 `iter_work` の数え方は変えない)
            let w_fl = crate::ticks::ic_weights()[crate::ticks::IC_FLOPS];
            let aug_work = |ak: &IpmKkt| ak.iter_work(nz, nc) + (LDLT_FLOP_COST - 1.0) * w_fl * ak.factor_flops();
            let heavier = |fl_n: f64, ak: &IpmKkt| {
                if by_work {
                    w_fl * fl_n > aug_work(ak)
                } else {
                    fl_n > r * ak.factor_flops()
                }
            };
            let lb = if r > 0.0 && env_def!("ENOMOTO_IPM_NORMAL_LB", "1").is_some() { normal_flops_lower_bound(a) } else { 0.0 };
            if lb >= 1e9 {
                let ak = Self::try_augmented(a);
                if let Some(k) = &ak {
                    let fl_a = k.factor_flops();
                    if heavier(lb, k) {
                        if env_str!("ENOMOTO_DEBUG_IPM").is_some() {
                            eprintln!("IpmKkt: normal flops >= {lb:.2e} (longest column) vs augmented {fl_a:.2e} (ratio {r}): normal equations not built");
                        }
                        return ak;
                    }
                }
                aug = Some(ak);
            }
            // `ENOMOTO_IPM_NORMAL_LB2`: パターンから出した演算数の下限だけで下の比べに負けると分かれば、並べ替えをしない (選ばれる系は同じ)
            //
            // 試作 `ENOMOTO_IPM_AUG_LB` (既定オフ、analysis/lpcap_20270102): 正規方程式を密に分解しても (`p³/3`) 拡大系の下限の目安の r 倍に届かないなら、
            // 比べる結果は決まっているので拡大系を組まない。scpm1 (5,000 行 × 50 万列、正規方程式はほぼ密) は、組んで捨てる拡大系の AMD が
            // 内点法の反復 35 回とほぼ同じ時間だった
            let aug_lb_on = env_def!("ENOMOTO_IPM_AUG_LB", "0").is_some_and(|v| v == "1");
            let mut skip_aug = false;
            let mut lost = false;
            let nk = NormalKkt::new_unless(a, &mut |lb, lb_aug| {
                skip_aug = aug_lb_on && aug.is_none() && (a.nrows() as f64).powi(3) / 3.0 <= r * lb_aug;
                if skip_aug {
                    if env_str!("ENOMOTO_DEBUG_IPM").is_some() {
                        eprintln!("IpmKkt: augmented flops >= {lb_aug:.2e} (rows no shorter than the longest column) vs dense normal {:.2e} (ratio {r}): augmented system not built", (a.nrows() as f64).powi(3) / 3.0);
                    }
                    return false;
                }
                if r > 0.0 && lb >= 1e9 {
                    if let Some(k) = aug.get_or_insert_with(|| Self::try_augmented(a)) {
                        let fl_a = k.factor_flops();
                        lost = heavier(lb, k);
                        if lost && env_str!("ENOMOTO_DEBUG_IPM").is_some() {
                            eprintln!("IpmKkt: normal flops >= {lb:.2e} (pattern) vs augmented {fl_a:.2e} (ratio {r}): normal equations not ordered");
                        }
                    }
                }
                lost
            });
            if lost {
                return aug.flatten();
            }
            crate::memguard::trace(&format!("IpmKkt::new: NormalKkt::new returned {}", nk.is_some()));
            if let Some(nk) = nk.map(IpmKkt::Normal) {
                let fl_n = nk.factor_flops();
                if r > 0.0 && fl_n >= 1e9 && !skip_aug {
                    if let Some(ak) = aug.take().unwrap_or_else(|| Self::try_augmented(a)) {
                        let fl_a = ak.factor_flops();
                        if env_str!("ENOMOTO_DEBUG_IPM").is_some() {
                            eprintln!("IpmKkt: normal flops {fl_n:.2e} vs augmented {fl_a:.2e} (ratio {r}), work per iteration {:.2e} vs {:.2e}", nk.iter_work(nz, nc), aug_work(&ak));
                        }
                        if if by_work { nk.iter_work(nz, nc) > aug_work(&ak) } else { heavier(fl_n, &ak) } {
                            return Some(ak);
                        }
                    }
                }
                return Some(nk);
            }
        }
        if g5cancel() {
            return None;
        }
        let r = aug.unwrap_or_else(|| Self::try_augmented(a));
        TOO_LARGE.with(|c| c.set(r.is_none() && NORMAL_TOO_LARGE.with(|c| c.get()) && AUG_TOO_LARGE.with(|c| c.get())));
        r
    }

    /// 拡大系 (`A` から新たに作る。正規方程式が停滞したときの切り替え用)。因子の個数の上限は見ないが、空きメモリに入らなければ `None`
    pub fn augmented(a: &FaerCsr) -> Option<Self> {
        AugKkt::try_new(a, usize::MAX).map(IpmKkt::Aug)
    }

    /// [`Self::augmented`] と同じだが、因子の非零数が上限を超えたら `None`。
    pub fn try_augmented(a: &FaerCsr) -> Option<Self> {
        AugKkt::try_new(a, max_factor_nnz()).map(IpmKkt::Aug)
    }

    pub fn is_normal(&self) -> bool {
        matches!(self, IpmKkt::Normal(_))
    }

    /// 正規方程式で、稠密な列を外して Woodbury で扱っているか。
    pub fn has_dense_cols(&self) -> bool {
        matches!(self, IpmKkt::Normal(k) if !k.dense_cols.is_empty())
    }

    pub fn factor_nnz(&self) -> usize {
        match self {
            IpmKkt::Normal(k) => k.factor_nnz(),
            IpmKkt::Aug(k) => k.factor_nnz(),
        }
    }

    /// 求解 1 回の仕事の量 (種類、量) ([`crate::ticks::ipmc`])
    pub fn solve_work(&self, nnz: usize, dim: usize) -> [(usize, f64); 4] {
        use crate::ticks::*;
        // 密な列: 右辺ごとに `W` (か疎な `V`) を 2 度かけ、k 次の密な三角求解を 2 度
        let wood = match self {
            IpmKkt::Normal(k) => {
                let kd = k.dense_cols.len();
                2 * if k.use_v { k.v_cols.iter().map(|c| c.0.len()).sum::<usize>() } else { k.p * kd } + kd * kd
            }
            IpmKkt::Aug(_) => 0,
        };
        [(IC_TRI, 2.0 * self.factor_nnz() as f64), (IC_VEC, (2 * nnz + dim) as f64), (IC_NSOL, 1.0), (IC_WOOD, wood as f64)]
    }

    /// 数値分解 1 回 (内点法の反復 1 回) の仕事の量 (種類、量) ([`crate::ticks::ipmc`])。`n` は列の数。疎な `V` を使うかは作るまで分からないので、
    /// 前の分解で使っていればその非零で数える
    pub fn factor_work(&self, n: usize) -> [(usize, f64); 6] {
        use crate::ticks::*;
        let [fl, asm, btri, wood] = match self {
            IpmKkt::Normal(k) => {
                let kd = k.dense_cols.len();
                let nz: usize = k.dense_cols.iter().map(|&j| k.col_ptr[j + 1] - k.col_ptr[j]).sum();
                let (tri, wood) = if k.use_v {
                    let v = k.v_cols.iter().map(|c| c.0.len()).sum::<usize>() as f64;
                    (v * k.factor_nnz() as f64 / k.p.max(1) as f64, v * v / k.p.max(1) as f64)
                } else {
                    ((2 * kd) as f64 * k.factor_nnz() as f64, (kd * nz) as f64)
                };
                [chol_flops(&k.chol_symbolic), (k.dest.len() + k.values.len()) as f64, tri, wood + (kd as f64).powi(3) / 3.0]
            }
            IpmKkt::Aug(k) => [chol_flops(&k.chol_symbolic), 0.0, 0.0, 0.0],
        };
        let dim = n + match self {
            IpmKkt::Normal(k) => k.p,
            IpmKkt::Aug(k) => k.dim() - n,
        };
        [(IC_FLOPS, fl), (IC_ASM, asm), (IC_BTRI, btri), (IC_WOOD, wood), (IC_FNZ, self.factor_nnz() as f64), (IC_DIM, dim as f64)]
    }

    /// 内点法の反復 1 回 (数値分解 1 回と求解 `LP_ALT_IPM_SOLVES` 回) の手間の見込み (ナノ秒。仕事の量に [`crate::ticks::ic_weights`] を掛けた和)。
    /// `nnz`・`n`: 行列の非零と列の数
    pub fn iter_work(&self, nnz: usize, n: usize) -> f64 {
        let sol = tunable!("ENOMOTO_T_LP_ALT_SOLVES", crate::params::simplex::LP_ALT_IPM_SOLVES, f64);
        let w = crate::ticks::ic_weights();
        let p = match self {
            IpmKkt::Normal(k) => k.p,
            IpmKkt::Aug(k) => k.p,
        };
        self.factor_work(n).iter().map(|&(i, v)| w[i] * v).sum::<f64>() + sol * self.solve_work(nnz, n + p).iter().map(|&(i, v)| w[i] * v).sum::<f64>()
    }

    fn count_factor(&self, n: usize) {
        for (k, v) in self.factor_work(n) {
            crate::ticks::ipmc(k, v);
        }
    }

    /// 数値分解の演算量の見積もり (記号分解から決まる)。
    pub fn factor_flops(&self) -> f64 {
        match self {
            IpmKkt::Normal(k) => chol_flops(&k.chol_symbolic),
            IpmKkt::Aug(k) => chol_flops(&k.chol_symbolic),
        }
    }

    /// 上段 `top`、下段 `-delta` で分解する。
    pub fn factor(&mut self, top: &[f64], delta: f64, mid_buf: &mut [f64]) -> bool {
        let _tk = crate::mip::tkscan::span2("ipm_fac");
        // 試作 `ENOMOTO_MIP_PARHOLD` の `r` ([`crate::mip::fj::ParHold`]): 並列の分解の間は解探しのスレッドを休ませる
        // 分解は rayon のプールの全部を使う (主のほか プールの数 − 1 本)
        let _hold = crate::mip::fj::ParHold::enter(if !inner_seq() && crate::mip::fj::parhold('r') { rayon::current_num_threads().saturating_sub(1) } else { 0 });
        let t0 = ipm_prof_on().then(std::time::Instant::now);
        self.count_factor(top.len());
        let ok = match self {
            IpmKkt::Normal(k) => k.factor(top, delta),
            IpmKkt::Aug(k) => {
                mid_buf.fill(-delta);
                k.factor(top, mid_buf);
                true
            }
        };
        if let Some(t0) = t0 {
            let dt = t0.elapsed().as_secs_f64();
            if IPM_PROF.with(|c| c.get().n_factor) == 0 {
                if let Some((lv, pv, pn)) = self.mf_stats() {
                    eprintln!("IPM first factor: multifrontal factor array {lv} values ({:.0} MB), pool {pn} buffers {pv} values ({:.0} MB), {dt:.2}s", lv as f64 * 8.0 / 1048576.0, pv as f64 * 8.0 / 1048576.0);
                }
            }
            ipm_prof_add(|p| {
                if p.n_factor == 0 {
                    p.t_factor_first = dt;
                }
                p.n_factor += 1;
                p.t_factor += dt;
            });
        }
        ok
    }

    /// 反復改良付きで解く (`top`, `delta` は直近の分解のもの)。
    /// 戻り値は最後の (改良後の) 相対残差の目安 `‖b - K x‖∞ / max(1, ‖b‖∞)`。
    pub fn solve_refined(&mut self, a: &FaerCsr, at: &FaerCsr, top: &[f64], delta: f64, rhs: &mut [f64], refine: usize, work: &mut Vec<f64>) -> f64 {
        let _tk = crate::mip::tkscan::span2("ipm_sol");
        let n = top.len();
        let dim = rhs.len();
        work.resize(3 * dim, 0.0);
        let (b, rest) = work.split_at_mut(dim);
        let (r, kx) = rest.split_at_mut(dim);
        b.copy_from_slice(rhs);
        let bnorm = b.iter().fold(1.0f64, |m, v| m.max(v.abs()));
        self.solve_plain(a, at, rhs);
        let mut prev = f64::INFINITY;
        let mut last_rel = 0.0f64;
        let mut steps = 0usize;
        let refine = tunable!("ENOMOTO_T_IPM_REFINE_STEPS", refine, usize);
        for _ in 0..refine {
            // kx = K rhs
            let t0 = ipm_prof_on().then(std::time::Instant::now);
            {
                let (vx, vy) = rhs.split_at(n);
                let (ox, oy) = kx.split_at_mut(n);
                at_mul(a, at, vy, ox);
                for j in 0..n {
                    ox[j] += top[j] * vx[j];
                }
                csr_mat_vec_into(a, vx, oy);
                for i in 0..oy.len() {
                    oy[i] -= delta * vy[i];
                }
            }
            if let Some(t0) = t0 {
                let dt = t0.elapsed().as_secs_f64();
                ipm_prof_add(|p| {
                    p.n_kx += 1;
                    p.t_kx += dt;
                });
            }
            let mut nrm = 0.0f64;
            for i in 0..dim {
                r[i] = b[i] - kx[i];
                nrm = nrm.max(r[i].abs());
            }
            // 残差が十分小さければ追加の求解をしない (以前は 1 回目に必ず解き直していた)。
            // 試験用 `ENOMOTO_T_IPM_REFINE_RATIO`: 前回からこの倍率以下に減らなければやめる (既定 0.5)。
            last_rel = nrm / bnorm;
            if !(nrm < prev * tunable!("ENOMOTO_T_IPM_REFINE_RATIO", 0.5f64, f64)) || nrm <= REFINE_TOL * bnorm {
                break;
            }
            prev = nrm;
            steps += 1;
            self.solve_plain(a, at, r);
            for i in 0..dim {
                rhs[i] += r[i];
            }
        }
        if env_str!("ENOMOTO_DEBUG_REFINE").is_some() {
            eprintln!("REFINE rel_residual={last_rel:.2e} steps={steps}");
        }
        last_rel
    }

    fn solve_plain(&mut self, a: &FaerCsr, at: &FaerCsr, rhs: &mut [f64]) {
        let t0 = ipm_prof_on().then(std::time::Instant::now);
        for (k, v) in self.solve_work(a.compute_nnz(), rhs.len()) {
            crate::ticks::ipmc(k, v);
        }
        match self {
            IpmKkt::Normal(k) => k.solve_in_place(a, at, rhs),
            IpmKkt::Aug(k) => k.solve_in_place(rhs),
        }
        if let Some(t0) = t0 {
            let dt = t0.elapsed().as_secs_f64();
            ipm_prof_add(|p| {
                p.n_tri += 1;
                p.t_tri += dt;
            });
        }
    }
}

#[cfg(test)]
mod chol_bench {
    use faer::dyn_stack::{GlobalPodBuffer, PodStack};
    use faer::sparse::linalg::cholesky::LltRegularization;
    use faer::sparse::SymbolicSparseColMat;
    use faer::{Parallelism, Side};

    /// 計測用 (`cargo test --release chol_bench -- --ignored --nocapture`): `ENOMOTO_CHOL_BENCH_FILE` の対称行列
    /// (Matrix Market、下三角) を faer の疎 Cholesky (AMD、既定の設定) で分解し、記号分解と数値分解の時間を出す
    /// (他の実装との比較用)。
    #[test]
    #[ignore]
    fn chol_bench() {
        let Ok(path) = std::env::var("ENOMOTO_CHOL_BENCH_FILE") else { return };
        let text = std::fs::read_to_string(&path).unwrap();
        let mut lines = text.lines().filter(|l| !l.starts_with('%'));
        let hdr: Vec<usize> = lines.next().unwrap().split_whitespace().map(|v| v.parse().unwrap()).collect();
        let n = hdr[0];
        // 上三角 (列優先) にする: 下三角の (i, j) (i >= j) を (j, i) に。
        let mut cols: Vec<Vec<(usize, f64)>> = vec![Vec::new(); n];
        for l in lines {
            let mut it = l.split_whitespace();
            let i: usize = it.next().unwrap().parse::<usize>().unwrap() - 1;
            let j: usize = it.next().unwrap().parse::<usize>().unwrap() - 1;
            let v: f64 = it.next().unwrap().parse().unwrap();
            let (r, c) = if i <= j { (i, j) } else { (j, i) };
            cols[c].push((r, v));
        }
        let mut ptr = vec![0usize; n + 1];
        let mut idx = Vec::new();
        let mut val = Vec::new();
        for c in 0..n {
            cols[c].sort_by_key(|e| e.0);
            for &(r, v) in &cols[c] {
                idx.push(r);
                val.push(v);
            }
            ptr[c + 1] = idx.len();
        }
        let sym = SymbolicSparseColMat::<usize>::new_checked(n, n, ptr, None, idx);
        let t0 = std::time::Instant::now();
        let mf_mode = std::env::var("ENOMOTO_T_CHOL_BACKEND").map_or(false, |v| v == "2");
        super::FORCE_SUPERNODAL.with(|c| c.set(mf_mode));
        let chol = super::symbolic_with_ordering(&std::sync::Arc::new(sym.clone()), false, usize::MAX).unwrap();
        super::FORCE_SUPERNODAL.with(|c| c.set(false));
        if mf_mode {
            let t0 = std::time::Instant::now();
            let mut mf = super::super::multifrontal::Multifrontal::new(&sym, &chol).unwrap();
            let t_sym = t0.elapsed().as_secs_f64();
            let mut best = f64::INFINITY;
            for _ in 0..3 {
                let t = std::time::Instant::now();
                assert!(mf.factor(&val, 1e-8, 1e-14));
                best = best.min(t.elapsed().as_secs_f64());
            }
            // 残差: M x = 1 (上三角の列圧縮から対称に掛ける)。
            let b = vec![1.0f64; n];
            let mut x = b.clone();
            mf.solve_in_place(&mut x);
            let mut mx = vec![0.0f64; n];
            let (cp, ri) = (sym.col_ptrs(), sym.row_indices());
            for c in 0..n {
                for k in cp[c]..cp[c + 1] {
                    let r = ri[k];
                    mx[r] += val[k] * x[c];
                    if r != c {
                        mx[c] += val[k] * x[r];
                    }
                }
            }
            let res = mx.iter().zip(&b).map(|(a, b)| (a - b).abs()).fold(0.0f64, f64::max);
            let t = std::time::Instant::now();
            for _ in 0..10 {
                let mut x = b.clone();
                mf.solve_in_place(&mut x);
            }
            println!("solve={:.4}s", t.elapsed().as_secs_f64() / 10.0);
            let _ = super::super::multifrontal::take_prof();
            let t = std::time::Instant::now();
            mf.factor(&val, 1e-8, 1e-14);
            println!("one={:.3}s prof(asm+ea, chol, trsm, syrk)={:?}", t.elapsed().as_secs_f64(), super::super::multifrontal::take_prof());
            println!("CHOLBENCH multifrontal threads={} n={n} ns={} nnz(L)={} setup={t_sym:.3}s numeric={best:.3}s resid={res:.2e}", rayon::current_num_threads(), mf.n_supernodes(), mf.len_values());
            return;
        }
        let t_sym = t0.elapsed().as_secs_f64();
        let mat = faer::sparse::SparseColMatRef::<usize, f64>::new(sym.as_ref(), &val);
        for (name, par) in [("seq", Parallelism::None), ("par", Parallelism::Rayon(0))] {
            let mut l_values = vec![0.0f64; chol.len_values()];
            let mut buf = GlobalPodBuffer::new(chol.factorize_numeric_llt_req::<f64>(par).unwrap());
            let mut best = f64::INFINITY;
            for _ in 0..3 {
                let t = std::time::Instant::now();
                chol.factorize_numeric_llt::<f64>(&mut l_values, mat, Side::Upper, LltRegularization::default(), par, PodStack::new(&mut buf)).unwrap();
                best = best.min(t.elapsed().as_secs_f64());
            }
            let kind = match chol.raw() {
                faer::sparse::linalg::cholesky::SymbolicCholeskyRaw::Supernodal(_) => "supernodal",
                _ => "simplicial",
            };
            println!("CHOLBENCH faer {name} n={n} nnz(L)={} kind={kind} symbolic={t_sym:.3}s numeric={best:.3}s", chol.len_values());
        }
    }
}

#[cfg(test)]
mod mf_variants {
    use faer::sparse::linalg::cholesky::{factorize_symbolic_cholesky, SymmetricOrdering};
    use faer::sparse::SymbolicSparseColMat;
    use faer::Side;

    use super::super::multifrontal::Multifrontal;

    /// 3 次元の格子 (`k^3` 点) のラプラシアン風の対称行列に、遠い点どうしの結合を少し足したもの
    /// (子の更新行列の行が親の前線で飛び飛びになるように)。上三角の列圧縮 `(列の始まり, 行, 値)`。
    fn grid(k: usize, extra: usize, seed: u64) -> (usize, Vec<usize>, Vec<usize>, Vec<f64>) {
        let n = k * k * k;
        let mut s = seed;
        let mut rnd = move || {
            s = s.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (s >> 11) as f64 / (1u64 << 53) as f64
        };
        let mut cols: Vec<Vec<(usize, f64)>> = vec![Vec::new(); n];
        let id = |x: usize, y: usize, z: usize| (z * k + y) * k + x;
        for z in 0..k {
            for y in 0..k {
                for x in 0..k {
                    let i = id(x, y, z);
                    cols[i].push((i, 8.0 + rnd()));
                    for (dx, dy, dz) in [(1, 0, 0), (0, 1, 0), (0, 0, 1)] {
                        let (a, b, c) = (x + dx, y + dy, z + dz);
                        if a < k && b < k && c < k {
                            let j = id(a, b, c);
                            cols[j].push((i, -1.0 + 0.1 * rnd()));
                        }
                    }
                }
            }
        }
        for _ in 0..extra {
            let (a, b) = ((rnd() * n as f64) as usize % n, (rnd() * n as f64) as usize % n);
            if a != b {
                let (r, c) = (a.min(b), a.max(b));
                if !cols[c].iter().any(|e| e.0 == r) {
                    cols[c].push((r, 0.3 * (rnd() - 0.5)));
                    cols[c][0].1 += 0.2;
                    cols[r][0].1 += 0.2;
                }
            }
        }
        let mut ptr = vec![0usize; n + 1];
        let (mut idx, mut val) = (Vec::new(), Vec::new());
        for c in 0..n {
            cols[c].sort_by_key(|e| e.0);
            for &(r, v) in &cols[c] {
                idx.push(r);
                val.push(v);
            }
            ptr[c + 1] = idx.len();
        }
        (n, ptr, idx, val)
    }

    /// 上三角の列圧縮の対称行列 `M` と `x` の積。
    fn sym_mul(n: usize, ptr: &[usize], idx: &[usize], val: &[f64], x: &[f64]) -> Vec<f64> {
        let mut y = vec![0.0; n];
        for c in 0..n {
            for k in ptr[c]..ptr[c + 1] {
                let r = idx[k];
                y[r] += val[k] * x[c];
                if r != c {
                    y[c] += val[k] * x[r];
                }
            }
        }
        y
    }

    /// 更新行列の形 (正方形・台形、半端なかたまりの幅)・親の前線へ直接書くか・区切りの幅・並列にするか・
    /// 逐次の部分木の大きさの組み合わせで、分解して解いた結果が既定の版と (丸め誤差の範囲で) 一致し、残差が小さいこと。
    fn check(n: usize, ptr: Vec<usize>, idx: Vec<usize>, val: Vec<f64>, signs: Option<Vec<i8>>) {
        let sym = SymbolicSparseColMat::<usize>::new_checked(n, n, ptr.clone(), None, idx.clone());
        let chol = factorize_symbolic_cholesky::<usize>(sym.as_ref(), Side::Upper, SymmetricOrdering::Amd, super::chol_symbolic_params_with(true)).unwrap();
        let make = || match &signs {
            Some(sg) => Multifrontal::new_ldlt(&sym, &chol, sg).unwrap(),
            None => Multifrontal::new(&sym, &chol).unwrap(),
        };
        let b: Vec<f64> = (0..n).map(|i| 1.0 + (i % 7) as f64).collect();
        let solve = |mf: &mut Multifrontal, seq: bool| {
            assert!(super::with_inner_seq(seq, || mf.factor(&val, 1e-12, 1e-30)));
            let mut x = b.clone();
            super::with_inner_seq(seq, || mf.solve_in_place(&mut x));
            x
        };
        let mut base = make();
        let (max_r, multi, leaves) = base.shape_stats();
        // 台形のかたまり (幅 64) を複数持つ更新行列・飛び飛びの写像・葉があること。
        assert!(max_r > 128 && multi > 0 && leaves > 0, "max_r={max_r} multi={multi} leaves={leaves} ns={}", base.n_supernodes());
        base.set_variant(0, false, 0, 128, 5e7, 2e6);
        let x0 = solve(&mut base, false);
        let res = sym_mul(n, &ptr, &idx, &val, &x0).iter().zip(&b).map(|(a, b)| (a - b).abs()).fold(0.0f64, f64::max);
        assert!(res < 1e-8, "residual {res:e}");
        let xmax = x0.iter().fold(0.0f64, |m, v| m.max(v.abs()));
        let mut n_cases = 0;
        for pack_bw in [0usize, 5, 64] {
            for (direct, runs) in [(false, 0usize), (true, 1), (true, 4), (true, usize::MAX)] {
                for chunk in [3usize, 128] {
                    for (par_flops, seq_flops) in [(5e7, 2e6), (0.0, 0.0), (0.0, 1e4)] {
                        for seq in [false, true] {
                            let mut mf = make();
                            mf.set_variant(pack_bw, direct, runs, chunk, par_flops, seq_flops);
                            // 2 回分解して、使い回した配列の残りが結果に混ざらないことも見る。
                            let _ = solve(&mut mf, seq);
                            let x = solve(&mut mf, seq);
                            let d = x.iter().zip(&x0).map(|(a, b)| (a - b).abs()).fold(0.0f64, f64::max);
                            assert!(d <= 1e-9 * xmax, "pack_bw={pack_bw} direct={direct} runs={runs} chunk={chunk} par={par_flops} seq_flops={seq_flops} seq={seq}: diff {d:e}");
                            n_cases += 1;
                        }
                    }
                }
            }
        }
        assert_eq!(n_cases, 3 * 4 * 2 * 3 * 2);
        // 子の更新行列を親の前線へ子の順に足していく版 (`ENOMOTO_T_MF_STREAM`、台形の幅 5 以外は置き場の配列を広げて使う
        // `ENOMOTO_T_MF_POOL_GROW` と組み合わせる): 積んでおく版と因子がビットまで同じ
        // (並列の部分・逐次の部分・その混ざり、台形・正方形、2 回目の分解 (使い回した配列) でも)。
        for pack_bw in [0usize, 5, 64] {
            for (par_flops, seq_flops) in [(5e7, 2e6), (0.0, 0.0), (0.0, 1e4)] {
                for seq in [false, true] {
                    let mut a = make();
                    a.set_variant(pack_bw, false, 0, 128, par_flops, seq_flops);
                    a.set_stream(false);
                    a.set_pool_grow(false);
                    let mut b = make();
                    b.set_variant(pack_bw, false, 0, 128, par_flops, seq_flops);
                    b.set_stream(true);
                    if par_flops == 0.0 {
                        // 子の更新行列を親の列で区切って並列に足す道 (小さな試験の行列では既定の下限に届かない) も通す
                        b.set_ea_par(0.0);
                    }
                    b.set_pool_grow(pack_bw != 5);
                    for rep in 0..2 {
                        let xa = solve(&mut a, seq);
                        let xb = solve(&mut b, seq);
                        let same = a.factor_values().iter().zip(b.factor_values()).all(|(u, v)| u.to_bits() == v.to_bits());
                        assert!(same && a.factor_values().len() == b.factor_values().len(), "stream pack_bw={pack_bw} par={par_flops} seq_flops={seq_flops} seq={seq} rep={rep}: factor differs");
                        assert!(xa.iter().zip(&xb).all(|(u, v)| u.to_bits() == v.to_bits()), "stream: solution differs");
                    }
                }
            }
        }
        // 空きに合わせて子を 1 本ずつ処理する版 ([`Multifrontal::fit`]): 因子がビットまで同じで、置き場の配列が山の押さえに収まる
        for (par_flops, seq_flops) in [(0.0, 0.0), (0.0, 1e4)] {
            let mut a = make();
            a.set_variant(64, false, 0, 128, par_flops, seq_flops);
            let mut b = make();
            b.set_variant(64, false, 0, 128, par_flops, seq_flops);
            let full = b.fit(usize::MAX).unwrap();
            let least = b.fit(0).unwrap_err();
            assert!(least > 0 && least <= full, "least={least} full={full}");
            assert_eq!(b.fit(least), Ok(least));
            for _ in 0..2 {
                let (xa, xb) = (solve(&mut a, false), solve(&mut b, false));
                assert!(a.factor_values().iter().zip(b.factor_values()).all(|(u, v)| u.to_bits() == v.to_bits()), "fit: factor differs");
                assert!(xa.iter().zip(&xb).all(|(u, v)| u.to_bits() == v.to_bits()), "fit: solution differs");
                assert!(b.pool_values().0 <= least, "fit: pool {} > {least}", b.pool_values().0);
            }
        }
        // 大きな前線の三角行列の解法を行のかたまりごとに並列に・L のかたまりの 0 埋めを並列に。
        for pack_bw in [0usize, 64] {
            for seq in [false, true] {
                let mut mf = make();
                mf.set_variant(pack_bw, false, 0, 128, 0.0, 0.0);
                mf.set_par_extra(true, true);
                let x = solve(&mut mf, seq);
                let d = x.iter().zip(&x0).map(|(a, b)| (a - b).abs()).fold(0.0f64, f64::max);
                assert!(d <= 1e-9 * xmax, "par_trsm pack_bw={pack_bw} seq={seq}: diff {d:e}");
            }
        }
        // 右辺 1 本の求解の核: 答えが丸めの範囲で同じで、並列にしない道ともビットまで同じ
        {
            let mut mf = make();
            mf.set_solve_kernel(true);
            let (x, mut xs) = (solve(&mut mf, false), b.clone());
            super::with_inner_seq(true, || mf.solve_in_place(&mut xs));
            let d = x.iter().zip(&x0).map(|(a, b)| (a - b).abs()).fold(0.0f64, f64::max);
            assert!(d <= 1e-9 * xmax, "solve kernel: diff {d:e}");
            assert!(x.iter().zip(&xs).all(|(u, v)| u.to_bits() == v.to_bits()), "solve kernel: sequential differs");
        }
        // 大きな前線の対角ブロックをかたまりごとに分解する版 (LLᵀ・LDLᵀ)。
        for (bs, min) in [(7usize, 0usize), (64, 0), (16, 100)] {
            for pack_bw in [0usize, 64] {
                let mut mf = make();
                mf.set_variant(pack_bw, false, 0, 128, 0.0, 0.0);
                mf.set_bchol(bs, min);
                let x = solve(&mut mf, false);
                let d = x.iter().zip(&x0).map(|(a, b)| (a - b).abs()).fold(0.0f64, f64::max);
                assert!(d <= 1e-9 * xmax, "bchol bs={bs} min={min} pack_bw={pack_bw}: diff {d:e}");
            }
        }
    }

    #[test]
    fn llt_variants_match() {
        let (n, ptr, idx, val) = grid(11, 200, 1);
        check(n, ptr, idx, val, None);
    }

    #[test]
    fn ldlt_variants_match() {
        // 準定値の拡大系 [H Aᵀ; A -δI] (H は格子、A は疎な乱数)。
        let (n1, ptr1, idx1, val1) = grid(9, 50, 2);
        let m = 200;
        let mut s = 7u64;
        let mut rnd = move || {
            s = s.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (s >> 11) as f64 / (1u64 << 53) as f64
        };
        let (mut ptr, mut idx, mut val) = (ptr1, idx1, val1);
        for i in 0..m {
            let mut rows: Vec<usize> = (0..4).map(|_| (rnd() * n1 as f64) as usize % n1).collect();
            rows.sort_unstable();
            rows.dedup();
            for r in rows {
                idx.push(r);
                val.push(rnd() - 0.5);
            }
            idx.push(n1 + i);
            val.push(-1e-2);
            ptr.push(idx.len());
        }
        let n = n1 + m;
        let signs: Vec<i8> = (0..n).map(|i| if i < n1 { 1 } else { -1 }).collect();
        check(n, ptr, idx, val, Some(signs));
    }
}

#[cfg(test)]
mod woodbury_tests {
    use super::*;
    use crate::sparse::csr_from_rows;

    /// 稠密な列を Woodbury で扱う正規方程式 (既定では V = L^{-1} P U の形) の解が、拡大系
    /// `[diag(d) A^T; A -δI] [dx; dy] = [r_x; r_y]` を満たす。
    #[test]
    fn normal_with_dense_columns_solves_augmented_system() {
        let p = 1200usize;
        let n_sparse = 2000usize;
        let n_dense = 5usize;
        let n = n_sparse + n_dense;
        let mut rng = 12345u64;
        let mut next = || {
            rng ^= rng << 13;
            rng ^= rng >> 7;
            rng ^= rng << 17;
            rng
        };
        let mut rows: Vec<Vec<(usize, f64)>> = vec![Vec::new(); p];
        for j in 0..n_sparse {
            let r1 = (next() as usize) % p;
            let mut r2 = (next() as usize) % p;
            if r2 == r1 {
                r2 = (r1 + 1) % p;
            }
            rows[r1].push((j, 1.0 + (next() % 7) as f64 * 0.1));
            rows[r2].push((j, -1.0));
        }
        // 各行に必ず非零を置く (疎な列でつないで M_s を正則に近づける。δ でも正則)。
        for q in 0..n_dense {
            let j = n_sparse + q;
            for i in 0..p {
                if (i + q) % 2 == 0 {
                    rows[i].push((j, 0.5 + (next() % 5) as f64 * 0.1));
                }
            }
        }
        for r in rows.iter_mut() {
            r.sort_by_key(|e| e.0);
        }
        let a = csr_from_rows(&rows, n);
        let at = crate::sparse::csr_transpose(&a);
        let mut kkt = NormalKkt::new(&a).expect("normal equations");
        assert_eq!(kkt.dense_cols.len(), n_dense, "dense columns should be split off");
        let d: Vec<f64> = (0..n).map(|_| 0.5 + (next() % 100) as f64 * 0.05).collect();
        let delta = 1e-6;
        assert!(kkt.factor(&d, delta));
        let mut rhs: Vec<f64> = (0..n + p).map(|_| (next() % 2001) as f64 / 1000.0 - 1.0).collect();
        let b = rhs.clone();
        kkt.solve_in_place(&a, &at, &mut rhs);
        let (dx, dy) = rhs.split_at(n);
        // 残差: d dx + A^T dy - r_x、A dx - δ dy - r_y。
        let mut atdy = vec![0.0; n];
        crate::sparse::csr_mat_t_vec_into(&a, dy, &mut atdy);
        let mut adx = vec![0.0; p];
        crate::sparse::csr_mat_vec_into(&a, dx, &mut adx);
        let mut worst = 0.0f64;
        for j in 0..n {
            worst = worst.max((d[j] * dx[j] + atdy[j] - b[j]).abs());
        }
        for i in 0..p {
            worst = worst.max((adx[i] - delta * dy[i] - b[n + i]).abs());
        }
        assert!(worst < 1e-7, "residual {worst:e}");
        // 行・列をそろえた行列へ値だけ直した系 ([`IpmKkt::rescale`]) は、そろえた行列から作った系と同じ答えを出す (縮尺を 2 のべきにして、ビットまで同じ)
        let dr: Vec<f64> = (0..p).map(|i| [0.25, 1.0, 8.0][i % 3]).collect();
        let dc: Vec<f64> = (0..n).map(|j| [2.0, 0.5, 1.0, 4.0][j % 4]).collect();
        let rows_s: Vec<Vec<(usize, f64)>> = rows.iter().enumerate().map(|(i, r)| r.iter().map(|&(j, v)| (j, v * dr[i] * dc[j])).collect()).collect();
        let a_s = csr_from_rows(&rows_s, n);
        let at_s = crate::sparse::csr_transpose(&a_s);
        let make = |a: &FaerCsr| [IpmKkt::Normal(NormalKkt::new(a).unwrap()), IpmKkt::Aug(AugKkt::new(a))];
        for (mut old, mut new) in make(&a).into_iter().zip(make(&a_s)) {
            old.rescale(&dr, &dc);
            let mut mid = vec![0.0; p];
            let mut work = Vec::new();
            let mut sol = |k: &mut IpmKkt| {
                assert!(k.factor(&d, delta, &mut mid));
                let mut x = b.clone();
                k.solve_refined(&a_s, &at_s, &d, delta, &mut x, 1, &mut work);
                x
            };
            let (x, y) = (sol(&mut old), sol(&mut new));
            assert!(x.iter().zip(&y).all(|(u, v)| u.to_bits() == v.to_bits()), "rescaled KKT differs");
        }
    }
}
