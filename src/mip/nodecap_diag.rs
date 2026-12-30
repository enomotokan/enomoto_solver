//! 診断 `ENOMOTO_MIP_NODECAP_DIAG=1` (既定は切、解き方は変えない、analysis/boundlose_20261229/README.md の 14 節、HEAD5 の依頼 2026-12-30):
//! 木のノードの LP が 1 回の上限に当たった (切られた) 数、全スラック基底からの解き直しも切られた数、それが続いた列と、使った手間を数える。
//! 外側の求解の木だけ (サブ MIP は入れない)。スレッドごとの数え (1 スレッドで使う)。

use std::cell::RefCell;

#[derive(Default)]
struct Cnt {
    /// ノードの LP・最初の解きが切られた・切られて解き直した・解き直しも切られた・上限でない失敗 (Error) で解き直した
    n: u64,
    cut: u64,
    retry: u64,
    cut2: u64,
    err: u64,
    /// ノードの LP 全部・切られた LP (解き直しこみ)・解き直しも切られた LP・2 つ以上続いた列の中の LP の (手間, 秒)
    all: (f64, f64),
    w_cut: (f64, f64),
    w_cut2: (f64, f64),
    w_run: (f64, f64),
    /// 今の列 (解き直しも切られた LP が続いた数と手間・秒)、最長の列、2 つ以上続いた列の数
    run: u64,
    run_w: (f64, f64),
    longest: u64,
    runs: u64,
}

thread_local! {
    static C: RefCell<Cnt> = RefCell::new(Cnt::default());
}

pub(super) fn on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_NODECAP_DIAG").is_some_and(|v| v == "1"))
}

/// 試作 `ENOMOTO_MIP_NODECAP_FIX` (既定は切、analysis/boundlose_20261229/README.md の 15 節、HEAD5 の依頼 2026-12-30)。外側の木のノードの LP だけ:
/// `r` = 全スラック基底から始めて切られた LP を、もう一度全スラック基底から解き直さない (同じ計算の繰り返しになる)。
/// `b` = 解き直しも切られたら、1 回目の出発の基底に戻してから分枝する (子に全スラック基底を渡さない)。
/// `x` = 確認用 (fuzz): 6 回に 3 回、1 反復でわざと切る (そのうち続く 2 回は解き直しも切るので、全スラック基底から始まる LP も切られる)
pub(super) fn fix(c: char) -> bool {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_NODECAP_FIX").unwrap_or_default().to_string()).contains(c)
}

fn add(a: &mut (f64, f64), w: (f64, f64)) {
    a.0 += w.0;
    a.1 += w.1;
}

/// ノードの LP 1 回分: `first` = 最初の解きが切られた、`retry` = 解き直した、`second` = 解き直しも切られた、`w` = 合わせた (手間, 秒)
pub(super) fn note(first: bool, retry: bool, second: bool, w: (f64, f64)) {
    C.with(|c| {
        let c = &mut *c.borrow_mut();
        c.n += 1;
        add(&mut c.all, w);
        c.err += (retry && !first) as u64;
        if first {
            c.cut += 1;
            c.retry += retry as u64;
            add(&mut c.w_cut, w);
        }
        if first && second {
            c.cut2 += 1;
            add(&mut c.w_cut2, w);
            c.run += 1;
            add(&mut c.run_w, w);
            c.longest = c.longest.max(c.run);
            if c.run == 2 {
                c.runs += 1;
                let r = c.run_w;
                add(&mut c.w_run, r);
            } else if c.run > 2 {
                add(&mut c.w_run, w);
            }
        } else {
            c.run = 0;
            c.run_w = (0.0, 0.0);
        }
    });
}

/// 求解の終わりに 1 行 (JSON) 出す。`total` = 求解全体の (手間, 秒)
pub(super) fn report(total: (f64, f64)) {
    C.with(|c| {
        let c = c.borrow();
        let p = |w: (f64, f64)| format!("[{:.6},{:.3}]", w.0 * 1e-9, w.1);
        eprintln!(
            "NODECAP {{\"n\":{},\"cut\":{},\"retry\":{},\"cut2\":{},\"err\":{},\"longest\":{},\"runs\":{},\"w_all\":{},\"w_cut\":{},\"w_cut2\":{},\"w_run\":{},\"total\":{}}}",
            c.n, c.cut, c.retry, c.cut2, c.err, c.longest, c.runs, p(c.all), p(c.w_cut), p(c.w_cut2), p(c.w_run), p(total)
        );
    });
}

#[cfg(test)]
mod tests {
    #[test]
    fn runs_of_cut_lps() {
        for (f, s) in [(true, true), (true, true), (true, true), (false, false), (true, true), (true, false)] {
            super::note(f, f, s, (1.0, 0.5));
        }
        super::C.with(|c| {
            let c = c.borrow();
            assert_eq!((c.n, c.cut, c.retry, c.cut2, c.longest, c.runs), (6, 5, 5, 4, 3, 1));
            assert_eq!((c.w_run, c.w_cut2, c.w_cut, c.all), ((3.0, 1.5), (4.0, 2.0), (5.0, 2.5), (6.0, 3.0)));
        });
    }
}
