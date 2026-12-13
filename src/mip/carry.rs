//! 再スタートの持ち越しの列の写し (2026-12-13、中央の知識の倉庫 `know` を外した残り。analysis/globalshare_20261213 の 5・8 節、
//! HEAD5 の依頼・利用者の方針「要らない機構は消す」)。
//!
//! 前は中央の知識の倉庫 (K1 の境界・K2 の衝突の組・札つき、読み手 `ENOMOTO_MIP_KNOWREAD`) が、求解の間に分かった知識を 1 か所に溜めていた。
//! 既定の道では書くだけで読む所がなく (analysis/knowbc_20261211 の 3 節)、受け渡しは持ち主どうしの直接の口 (大域的な境界・衝突のプール・
//! 共有の最良値) で足りるので外した。残すのは、再スタートの前後で列の意味が変わった知識を捨てる決まり (列を詰める [`map_cols`]、
//! 子の前処理の後の [`rebase`]) と、それを使う持ち越し (試作 `ENOMOTO_MIP_IBCARRY` のプロービングの含意) と、木の問題に対称性の扱いが
//! あるかの印 ([`sym_active`]) だけ。
//!
//! - 区切り: [`reset`] (一番外の求解の始め、前処理の前。空にする)、[`begin`] (木の問題が決まったところで列の数を置く)。
//! - 持ち越しを置く・取り出すのは列の数 [`cols`] が自分の問題の列の数と同じときだけ。
use std::sync::Mutex;

#[derive(Default)]
struct Carry {
    /// 列の数 (0 なら使っていない)
    n: usize,
    /// 木の問題に対称性の扱いがある
    sym_active: bool,
    /// 試作 `ENOMOTO_MIP_IBCARRY` ([`ib_set`]): 前の木の問題のプロービングの含意 (y, v, k, 上限か, b) (`MipProblem::implied_bounds` と同じ形)。
    /// `map_cols`・`rebase`・`clear` で写す
    ib: Vec<(u32, bool, u32, bool, f64)>,
}

static CARRY: Mutex<Option<Carry>> = Mutex::new(None);

fn with<R>(f: impl FnOnce(&mut Carry) -> R) -> Option<R> {
    let mut g = CARRY.lock().unwrap_or_else(|e| e.into_inner());
    g.as_mut().filter(|s| s.n > 0).map(f)
}

/// 一番外の求解の始め (前処理の前) に空にする。列の数はまだ置かない ([`begin`] までは何もしない)
pub(crate) fn reset() {
    let mut g = CARRY.lock().unwrap_or_else(|e| e.into_inner());
    *g = Some(Carry::default());
}

/// 木の問題 (前処理と対称性の扱いの後) が決まったところで列の数 `n` を置く。[`reset`] の後の最初の 1 回だけ効く
/// (成分分解の子・サブ MIP が後から呼んでも上書きしない)
pub(crate) fn begin(n: usize) {
    let mut g = CARRY.lock().unwrap_or_else(|e| e.into_inner());
    if let Some(s) = g.as_mut().filter(|s| s.n == 0) {
        s.n = n;
    }
}

/// 列の数 (使っていなければ 0)
pub(crate) fn cols() -> usize {
    with(|s| s.n).unwrap_or(0)
}

/// 木の問題に対称性の扱いを足したか ([`set_sym_active`] が立てた印)
pub(crate) fn sym_active() -> bool {
    with(|s| s.sym_active).unwrap_or(false)
}

/// 木の問題に対称性の扱い (lex・orbitope の行、orbital fixing など) を足した
pub(crate) fn set_sym_active() {
    with(|s| s.sym_active = true);
}

/// 試作 `ENOMOTO_MIP_IBCARRY` (既定は切、HEAD5 の依頼、analysis/ibcarry_20261210): 再スタートの子へプロービングの含意を持ち越す
pub(crate) fn ibcarry_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_IBCARRY").is_some_and(|v| v != "0" && v != "off"))
}

/// 木の問題の含意を置く (前の物は置き換える)。列の数が `n` と違えば何もしない
pub(crate) fn ib_set(n: usize, ib: &[(u32, bool, u32, bool, f64)]) {
    with(|s| {
        if s.n == n {
            s.ib = ib.to_vec();
        }
    });
}

/// 置いた含意 (写した後) を取り出す (列の数が `n` と違えば空)
pub(crate) fn ib_take(n: usize) -> Vec<(u32, bool, u32, bool, f64)> {
    with(|s| if s.n == n { std::mem::take(&mut s.ib) } else { Vec::new() }).unwrap_or_default()
}

/// 再スタートで列を詰めたとき (`keep` は新しい列 → 元の列、`n` は元の列の数): 持ち越しを詰めた番号に写し、消えた列に触れるものは捨てる
pub(crate) fn map_cols(n: usize, keep: &[usize]) {
    with(|s| {
        if s.n != n {
            return;
        }
        let mut map = vec![u32::MAX; n];
        for (k, &j) in keep.iter().enumerate() {
            if j < n {
                map[j] = k as u32;
            }
        }
        // 含意は両方の列が残るものだけ (消えた列は固定された列)
        s.ib = s
            .ib
            .iter()
            .filter_map(|&(y, v, k, u, b)| {
                let (my, mk) = (map[y as usize], map[k as usize]);
                (my != u32::MAX && mk != u32::MAX).then_some((my, v, mk, u, b))
            })
            .collect();
        s.n = keep.len();
    });
}

/// 再スタートの子の前処理の後 (列の番号は保つ前処理): 列 `j` の持ち越しを、`col(j)` が `Some(d)` なら尺度 d で写し (x = d x' なので値を d で割る)、
/// `None` なら捨てる (前処理で固定・消去された列、平行列の併合で残した列 (意味が変わる)、整数列で尺度が 1 でない列など。呼び手が決める)。
/// `n` は前処理の前後の列の数 (列の数と違えば何もしない)
pub(crate) fn rebase(n: usize, col: impl Fn(usize) -> Option<f64>) {
    with(|s| {
        if s.n != n {
            return;
        }
        let d: Vec<Option<f64>> = (0..n).map(&col).collect();
        // 含意: y は 0-1 の文字なので尺度 1 だけ、x_k は値を尺度で割る (尺度は正: 呼び手が正でない尺度を None にする)
        s.ib = s
            .ib
            .iter()
            .filter_map(|&(y, v, k, u, b)| {
                (d[y as usize] == Some(1.0)).then_some(())?;
                let dk = d[k as usize]?;
                Some((y, v, k, u, b / dk))
            })
            .collect();
    });
}

/// 列の意味の対応が分からない書き換え (列の番号を保たない前処理など) の後: 持ち越しを全部捨て、列の数を `n` に置き直す
pub(crate) fn clear(n: usize) {
    with(|s| {
        s.ib.clear();
        s.n = n;
    });
}
