//! 試作 `ENOMOTO_MIP_LBBOARD` (既定オフ、analysis/core_20261202 の 3.5 節の段 2): 厳密な下界の共有の口。
//!
//! 木の外で「目的値がこの値未満の解はない」を示す役 (core の役、目的値の削り込み `OBJSHAVE`、目的値の二分探索、
//! 性格の違う木の作業者など) が、出どころの名前を付けて下界を書き、木と他の役が全体の下界
//! `max(木, 役が示した下界)` を読む。
//!
//! 約束:
//! - 値は一番外の求解の B&B の目的の空間 (最小化形、定数項込み)。この空間は再スタートの前後で同じ
//!   (`OBJSHAVE_CARRY` と同じ前提)。サブ MIP (`params.submip`) は空間が違うので、書きも読みもしない。
//! - 書けるのは、その値未満の解が問題全体に無いと証明できた値だけ。打ち切り値に頼る証明 (「暫定解 z より良い解は
//!   v 未満に無い」) は、`min(v, z)` にして書く (z 以上の解は z の暫定解で既に足りるので、全体の下界として正しい)。
//! - 木の下界 (未処理のノードの下界の最小) は出どころ [`TREE`] として書く。木はこれを自分では読み戻さず
//!   ([`LbBoard::proven`] は [`TREE`] を除いた最大)、役が層分けや締めに使う全体の下界は [`LbBoard::global`] で読む。
//! - 新しい閾値は無い。読み書きは原子的な比較交換だけで、スレッドの数によらず同じ働きをする (1T でも同じ口に書く)。
//!
//! 新しい役の使い方: `solver::thread_lb_board()` (その役を立てたスレッドで呼ぶ) か、木の `Solver::board` の写しを
//! 受け取り、示せた値ごとに `board.publish("名前", v)` を呼ぶ。名前は `'static` の短い文字列 (要約の表示に使う)。

use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Instant;

/// 木の下界の出どころの名前。
pub(crate) const TREE: &str = "tree";

/// 既定オフ。`ENOMOTO_MIP_LBBOARD=1` で口を作る (`0`・`off` は作らない)。
pub(crate) fn lbboard_on() -> bool {
    super::core2::on() || env_str!("ENOMOTO_MIP_LBBOARD").is_some_and(|v| v != "0" && v != "off")
}

/// 出どころごとの記録: (名前, 値, 最後に上がった時刻 [秒], 上がった回数)。
type Entry = (&'static str, f64, f64, u64);

pub(crate) struct LbBoard {
    /// 役が示した下界 ([`TREE`] を除く) の最大。
    proven: AtomicU64,
    /// 木を含む全部の最大。
    global: AtomicU64,
    /// 値が上がった回数 (役が「全体の下界が変わった」を知るのに使う)。
    generation: AtomicU64,
    entries: Mutex<Vec<Entry>>,
    start: Instant,
}

fn raise(a: &AtomicU64, v: f64) -> bool {
    let mut cur = a.load(Ordering::Relaxed);
    while v > f64::from_bits(cur) {
        match a.compare_exchange_weak(cur, v.to_bits(), Ordering::AcqRel, Ordering::Relaxed) {
            Ok(_) => return true,
            Err(c) => cur = c,
        }
    }
    false
}

impl LbBoard {
    pub(crate) fn new() -> Self {
        LbBoard {
            proven: AtomicU64::new(f64::NEG_INFINITY.to_bits()),
            global: AtomicU64::new(f64::NEG_INFINITY.to_bits()),
            generation: AtomicU64::new(0),
            entries: Mutex::new(Vec::new()),
            start: Instant::now(),
        }
    }

    /// 出どころ `src` が示した下界 `v` を書く (今の値より大きいときだけ上げる)。NaN と -inf は無視する。
    /// +inf (問題全体に解が無い) は、そう証明した役だけが書く。戻り値は全体の下界が上がったか。
    pub(crate) fn publish(&self, src: &'static str, v: f64) -> bool {
        if v.is_nan() || v == f64::NEG_INFINITY {
            return false;
        }
        {
            let t = self.start.elapsed().as_secs_f64();
            let mut g = self.entries.lock().unwrap();
            match g.iter_mut().find(|e| e.0 == src) {
                Some(e) => {
                    if v <= e.1 {
                        return false;
                    }
                    e.1 = v;
                    e.2 = t;
                    e.3 += 1;
                }
                None => g.push((src, v, t, 1)),
            }
        }
        if src != TREE {
            raise(&self.proven, v);
        }
        let up = raise(&self.global, v);
        if up {
            self.generation.fetch_add(1, Ordering::Relaxed);
        }
        up
    }

    /// 役が示した下界の最大 ([`TREE`] を除く)。木はこれを `bisect_lb` に入れる。
    pub(crate) fn proven(&self) -> f64 {
        f64::from_bits(self.proven.load(Ordering::Acquire))
    }

    /// 木を含む全体の下界。
    pub(crate) fn global(&self) -> f64 {
        f64::from_bits(self.global.load(Ordering::Acquire))
    }

    /// 役の API (core の役などが「全体の下界が変わったか」を見る)。今はまだ呼ぶ役が無い
    #[allow(dead_code)]
    pub(crate) fn generation(&self) -> u64 {
        self.generation.load(Ordering::Relaxed)
    }

    /// 出どころ `src` の今の値 (書いていなければ -inf)。役の API (今は試験だけが呼ぶ)
    #[allow(dead_code)]
    pub(crate) fn of(&self, src: &str) -> f64 {
        self.entries.lock().unwrap().iter().find(|e| e.0 == src).map_or(f64::NEG_INFINITY, |e| e.1)
    }

    /// 要約 (診断の表示用): 出どころごとの 値・最後に上がった時刻・回数と、全体の下界を出した出どころ。
    pub(crate) fn summary(&self) -> String {
        let g = self.entries.lock().unwrap();
        let mut s = String::new();
        let best = g.iter().fold(None::<&Entry>, |b, e| if b.is_none_or(|b| e.1 > b.1) { Some(e) } else { b });
        for e in g.iter() {
            s.push_str(&format!("{} {:.10e} ({:.2}s, {} raises); ", e.0, e.1, e.2, e.3));
        }
        s.push_str(&format!("best {}", best.map_or("-", |e| e.0)));
        s
    }
}

thread_local! {
    /// このスレッドの一番外の求解の口 ([`super::solve_problem`] が置く。サブ MIP では読まない)。
    pub(crate) static BOARD: std::cell::RefCell<Option<Arc<LbBoard>>> = const { std::cell::RefCell::new(None) };
}

/// このスレッドの口。
pub(crate) fn thread_board() -> Option<Arc<LbBoard>> {
    BOARD.with(|b| b.borrow().clone())
}

/// 一番外の求解の間だけ口を置き、抜けたら前の値に戻す。
pub(crate) struct BoardScope(Option<Arc<LbBoard>>);

impl BoardScope {
    pub(crate) fn enter(b: Option<Arc<LbBoard>>) -> Self {
        BoardScope(BOARD.with(|t| std::mem::replace(&mut *t.borrow_mut(), b)))
    }
}

impl Drop for BoardScope {
    fn drop(&mut self) {
        let prev = self.0.take();
        BOARD.with(|t| *t.borrow_mut() = prev);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn board_max_and_tree_excluded() {
        let b = LbBoard::new();
        assert_eq!(b.proven(), f64::NEG_INFINITY);
        assert!(b.publish(TREE, 5.0));
        assert_eq!(b.proven(), f64::NEG_INFINITY);
        assert_eq!(b.global(), 5.0);
        assert!(!b.publish("core", 3.0));
        assert_eq!(b.proven(), 3.0);
        assert_eq!(b.global(), 5.0);
        assert!(b.publish("core", 7.0));
        assert!(!b.publish("core", 6.0));
        assert_eq!(b.of("core"), 7.0);
        assert_eq!(b.proven(), 7.0);
        assert_eq!(b.global(), 7.0);
        assert!(!b.publish("x", f64::NAN));
        assert!(!b.publish("x", f64::NEG_INFINITY));
        assert!(b.summary().ends_with("best core"));
    }

    #[test]
    fn board_concurrent() {
        let b = Arc::new(LbBoard::new());
        std::thread::scope(|s| {
            for k in 0..4 {
                let b = b.clone();
                s.spawn(crate::mip::domain::own(move || {
                    for i in 0..1000 {
                        b.publish(if k == 3 { TREE } else { "r" }, (i * 4 + k) as f64);
                    }
                }));
            }
        });
        assert_eq!(b.global(), 3999.0);
        assert_eq!(b.proven(), 3998.0);
    }
}
