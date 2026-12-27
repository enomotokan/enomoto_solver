//! 木の問題に対称性の扱いがあるかの印 (2026-12-13、中央の知識の倉庫 `know` と、再スタートの含意の持ち越し `ENOMOTO_MIP_IBCARRY` を
//! 外した残り。analysis/globalshare_20261213 の 5・8・10 節、HEAD5 の依頼・利用者の方針「要らない機構は消す」)。
//!
//! 前は中央の知識の倉庫が求解の間に分かった知識を 1 か所に溜め、外した後も IBCARRY のプロービングの含意の持ち越しと、その列の写し
//! (再スタートで列を詰める `map_cols`、子の前処理の後の `rebase`) をここに置いていた。IBCARRY は P58・lcgproof の 1350 回で足した含意が
//! 0 だったので外し、写しも使う所が無くなったので外した。残すのは、木の問題に対称性の扱いがあるかの印 ([`sym_active`]) だけ
//! (対称性で除いた解に頼る知識を使わないための印。lrncut が読む)。
//!
//! - 区切り: [`reset`] (一番外の求解の始め、前処理の前。空にする)、[`begin`] (木の問題が決まったところで使い始める)。

#[derive(Default)]
struct Carry {
    /// 使い始めた ([`begin`] の後)
    on: bool,
    /// 木の問題に対称性の扱いがある
    sym_active: bool,
}

static CARRY: crate::solve_id::Slots<Option<Carry>> = crate::solve_id::Slots::new(|| None);

fn with<R>(f: impl FnOnce(&mut Carry) -> R) -> Option<R> {
    let mut g = CARRY.lock().unwrap_or_else(|e| e.into_inner());
    g.as_mut().filter(|s| s.on).map(f)
}

/// 一番外の求解の始め (前処理の前) に空にする ([`begin`] までは何もしない)
pub(crate) fn reset() {
    let mut g = CARRY.lock().unwrap_or_else(|e| e.into_inner());
    *g = Some(Carry::default());
}

/// 木の問題 (前処理と対称性の扱いの後) が決まったところで使い始める。[`reset`] の後の最初の 1 回だけ効く
/// (成分分解の子・サブ MIP が後から呼んでも置き直さない)
pub(crate) fn begin() {
    let mut g = CARRY.lock().unwrap_or_else(|e| e.into_inner());
    if let Some(s) = g.as_mut() {
        s.on = true;
    }
}

/// 木の問題に対称性の扱いを足したか ([`set_sym_active`] が立てた印)
pub(crate) fn sym_active() -> bool {
    with(|s| s.sym_active).unwrap_or(false)
}

/// 木の問題に対称性の扱い (lex・orbitope の行、orbital fixing など) を足した
pub(crate) fn set_sym_active() {
    with(|s| s.sym_active = true);
}
