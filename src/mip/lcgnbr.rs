//! 試作 `LCGNBR` (`ENOMOTO_MIP_ALNS_ARMS` の文字 `k`、既定は切。利用者の承認・HEAD5 の依頼、analysis/lcgnbr_20261213):
//! LCG の探索役が学んだ衝突の情報を、ALNS-CP の近傍に使う。活動度 (VSIDS。衝突の節に出た列ほど高い) の高い整数列を優先して外し、
//! 残りの整数列は暫定解の値に固定してサブ MIP で解き直す。外す列の数は ALNS-CP の難しさ d で決まる (新しい閾値は置かない)。
//! 情報の出どころは主の LCG の探索役 (1T は LCGBANK の探索役、PRELCG から持ち越したものを含む。4T は LCGTHREAD の専用のスレッドが
//! 区切りごとに置く活動度の写し)。読むだけで、探索役の状態は変えない。tainted な探索役・衝突のない探索役の情報は使わない
//! ([`super::solver::Solver::lcgnbr_act`])。

/// 情報を見に行った回の分け: [1T の探索役なし, 1T の探索役が tainted, 1T の探索役の衝突 0, 4T の写しなし, 使えた]
pub(crate) static WHY: [std::sync::atomic::AtomicU64; 5] = [const { std::sync::atomic::AtomicU64::new(0) }; 5];

pub(crate) fn why(k: usize) {
    WHY[k].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
}

/// `ENOMOTO_MIP_ALNS_ARMS` に `k` があるか
pub(crate) fn on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_ALNS_ARMS").is_some_and(|v| v.contains('k')))
}

/// 外す整数列: `free` (動ける整数列、呼び手が乱数の順に並べたもの) を活動度の高い順に安定に並べ替え、上から `target` 個。
/// 活動度が同じ列 (0 の列を含む) は乱数の順のまま (活動度が正の列が `target` に足りなければ、残りは乱数で埋まる)
pub(crate) fn relax(act: &[f64], mut free: Vec<usize>, target: usize) -> Vec<usize> {
    let a = |j: usize| act.get(j).copied().unwrap_or(0.0);
    free.sort_by(|&i, &j| a(j).partial_cmp(&a(i)).unwrap_or(std::cmp::Ordering::Equal));
    free.truncate(target);
    free
}

#[cfg(test)]
mod tests {
    #[test]
    fn relax_takes_most_active_first() {
        let act = [0.0, 5.0, 1.0, 0.0, 3.0];
        let r = super::relax(&act, vec![0, 3, 2, 4, 1], 3);
        assert_eq!(r, vec![1, 4, 2]);
        // 活動度が 0 の列は与えた順で埋まる
        let r = super::relax(&act, vec![3, 0, 1], 2);
        assert_eq!(r, vec![1, 3]);
    }
}
