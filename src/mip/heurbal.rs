//! 試作 `ENOMOTO_MIP_HEURBAL` (既定では使わない、analysis/infeas_20261224 の案 1): 解がまだない間、根までの解探しの手間を、証明の側
//! (前処理・根の LP・カット) が使った手間と釣り合わせる。実行不能の問題では、証明に 1 秒もかからないのに解探しが時間の 8 割以上を使っていた。
//!
//! 手間はこのスレッドの決定的な数え ([`crate::ticks::total`])。証明の側の手間 = 求解の始めからの合計 − 解探しの合計。解探しは 2 つに分けて、
//! それぞれを証明の側の手間までにする (上限の値は置かない):
//! - FJ + Local-MIP (前処理の後の 1 スレッドの組、[`super::prechain`] の `pre1t_fj`): その時点の証明の手間で切る。切られて解がなければ、根のカットの
//!   後に、そこまでの証明の手間の残りでもう 1 度回す ([`super::solver`])
//! - 根の発見法 (`heur!` で回すもの): 1 本ごとに残りを手間の期限にし、使い切ったら残りは飛ばして木に入る (木の中の発見法は今までどおり)
//!
//! 文字: `f` は FJ だけ、`h` は根の発見法だけ、`1` は両方。暫定解が 1 つでも見つかれば何もしない。

use std::cell::Cell;

/// 解探しの種類
#[derive(Clone, Copy, PartialEq)]
pub(super) enum Kind {
    Fj = 0,
    Heur = 1,
}

thread_local! {
    /// 求解の始めの手間 (外側の求解の間だけ有限)
    static BASE: Cell<f64> = const { Cell::new(f64::NAN) };
    /// 解探しが使った手間 ([`Kind`] ごと)
    static USED: Cell<[f64; 2]> = const { Cell::new([0.0; 2]) };
    /// FJ が釣り合いの上限で切られて解がなかったか (根でもう 1 度回す)
    static FJ_CUT: Cell<bool> = const { Cell::new(false) };
}

fn has(k: Kind) -> bool {
    let c = if k == Kind::Fj { 'f' } else { 'h' };
    env_str!("ENOMOTO_MIP_HEURBAL").is_some_and(|v| v == "1" || v.contains(c))
}

/// 外側の求解の始めに呼ぶ
pub(super) fn begin() {
    BASE.with(|b| b.set(crate::ticks::total_quiet()));
    USED.with(|u| u.set([0.0; 2]));
    FJ_CUT.with(|c| c.set(false));
}

/// 種類 `k` の解探しに今から使ってよい手間 (証明の側の手間 − この種類が使った手間)。使わない設定・求解の外なら `None`
pub(super) fn left(k: Kind) -> Option<f64> {
    let base = BASE.with(|b| b.get());
    if !has(k) || !base.is_finite() {
        return None;
    }
    let u = USED.with(|u| u.get());
    let proof = crate::ticks::total_quiet() - base - u[0] - u[1];
    Some((proof - u[k as usize]).max(0.0))
}

/// 種類 `k` の解探しが、手間の合計が `t0` の時から今まで回った
pub(super) fn note(k: Kind, t0: f64) {
    USED.with(|u| {
        let mut v = u.get();
        v[k as usize] += crate::ticks::total_quiet() - t0;
        u.set(v);
    });
}

/// FJ が釣り合いの上限で切られた (`cut`) かを覚える
pub(super) fn set_fj_cut(cut: bool) {
    FJ_CUT.with(|c| c.set(cut));
}

/// FJ をもう 1 度回すべきか (読んだら消す)
pub(super) fn take_fj_cut() -> bool {
    FJ_CUT.with(|c| c.replace(false))
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 札がなければ何も制限しない (既定の道筋を変えない)
    #[test]
    fn off_by_default() {
        begin();
        if std::env::var("ENOMOTO_MIP_HEURBAL").is_err() {
            assert!(left(Kind::Fj).is_none() && left(Kind::Heur).is_none());
        }
        assert!(!take_fj_cut());
        set_fj_cut(true);
        assert!(take_fj_cut() && !take_fj_cut());
    }
}
