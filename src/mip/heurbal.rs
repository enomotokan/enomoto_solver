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
//!
//! 2 スレッド以上向けの文字 (analysis/infeas_20261224 の 10.3・15 節。例 `fh4`・`fh4e`):
//! - `4`: 主が待つ間に別のスレッドで回る FJ・Local-MIP ([`super::feas_fj_lmip_early_from`]: robust FJ と Feasibility Pump の第 3 段) の手間も数える。
//!   残りを各スレッドの手間の期限にし、終わったら一番多く使った 1 本の分 (主が待った長さに当たる) を解探しの手間に足す。局所探索にも残りを上限として渡す
//! - `e`: 前処理の中の早めの FJ (目的が全部 0 の問題、`ENOMOTO_MIP_FEAS_FJ_EARLY`) も `f` の予算で切る。切られて解がなければ、根の後の robust FJ が
//!   続きを受け持つ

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
    /// 解探しの手間のうち、別のスレッドで使った分 (このスレッドの合計には入っていない)
    static EXT: Cell<f64> = const { Cell::new(0.0) };
    /// 今回っている解探しの種類と、このスレッドの手間の合計で数えた期限 ([`Outside`])
    static NOW: Cell<Option<(Kind, f64)>> = const { Cell::new(None) };
}

/// 別のスレッドの手間も数えるか (`4`)
pub(super) fn outside_on() -> bool {
    env_str!("ENOMOTO_MIP_HEURBAL").is_some_and(|v| v.contains('4'))
}

/// 前処理の早めの FJ も対象にするか (`4` と `e`)
pub(super) fn early_on() -> bool {
    outside_on() && env_str!("ENOMOTO_MIP_HEURBAL").is_some_and(|v| v.contains('e'))
}

/// 種類 `k` の解探しが回る範囲。中で別のスレッドを使う探索が、残りの手間 ([`outside_left`]) を読めるようにする
pub(super) struct Outside(Option<(Kind, f64)>);

impl Outside {
    /// 残り `left` ([`left`]) で始める。`None` や `4` がないときは何もしない
    pub(super) fn enter(k: Kind, left: Option<f64>) -> Self {
        let v = left.filter(|_| outside_on()).map(|l| (k, crate::ticks::total_quiet() + l));
        Outside(NOW.with(|c| c.replace(v)))
    }
}

impl Drop for Outside {
    fn drop(&mut self) {
        NOW.with(|c| c.set(self.0));
    }
}

/// 今の解探し ([`Outside`]) が、別のスレッドの 1 本ごとに使ってよい手間。範囲の外なら `None`
pub(super) fn outside_left() -> Option<f64> {
    NOW.with(|c| c.get()).map(|(_, d)| (d - crate::ticks::total_quiet()).max(0.0))
}

/// 別のスレッドで使った手間 `t` (一番多い 1 本の分) を、今の解探しの手間に足す
pub(super) fn note_outside(t: f64) {
    let Some((k, d)) = NOW.with(|c| c.get()) else { return };
    NOW.with(|c| c.set(Some((k, d - t))));
    EXT.with(|e| e.set(e.get() + t));
    USED.with(|u| {
        let mut v = u.get();
        v[k as usize] += t;
        u.set(v);
    });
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
    EXT.with(|e| e.set(0.0));
    NOW.with(|c| c.set(None));
}

/// 種類 `k` の解探しに今から使ってよい手間 (証明の側の手間 − この種類が使った手間)。使わない設定・求解の外なら `None`
pub(super) fn left(k: Kind) -> Option<f64> {
    let base = BASE.with(|b| b.get());
    if !has(k) || !base.is_finite() {
        return None;
    }
    let u = USED.with(|u| u.get());
    let proof = crate::ticks::total_quiet() - base - (u[0] + u[1] - EXT.with(|e| e.get()));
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
        // 範囲の外では別のスレッドの手間を数えない
        assert!(outside_left().is_none());
        note_outside(1e9);
        assert_eq!(USED.with(|u| u.get()), [0.0; 2]);
        // 範囲の中では、残りから引き、解探しの手間にだけ足す (証明の側の手間は変わらない)
        NOW.with(|c| c.set(Some((Kind::Heur, crate::ticks::total_quiet() + 3e9))));
        note_outside(1e9);
        assert!((outside_left().unwrap() - 2e9).abs() < 1.0 && USED.with(|u| u.get()) == [0.0, 1e9] && EXT.with(|e| e.get()) == 1e9);
        begin();
        assert!(outside_left().is_none());
        assert!(!take_fj_cut());
        set_fj_cut(true);
        assert!(take_fj_cut() && !take_fj_cut());
    }
}
