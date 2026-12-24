//! 試作 `ENOMOTO_MIP_OUTCOME_PRE` (既定は切、analysis/outcomepre_20261224): 前処理・根・解探しの決め打ちの値を、成果 ÷ 手間の比べに置き換える。
//! 値は `,` 区切りの札 ([`Op`])、`all` は全部、`all-名前` で抜く。知らない札は無視する。値ごとの環境変数 (`ENOMOTO_T_*`) は、
//! 置き換えた値については読まない。
//!
//! 部品は 3 つで、どれも決め打ちの閾値を持たない。手間は手間の時計か LP の反復で数えるので、1 スレッドの道筋は決まる。
//! - [`Yield`]: 単位 (巡) ごとの (成果, 手間) を足し、最後の単位の成果 ÷ 手間が全部の平均を下回ったら止める。
//! - [`share_ok`]: 当たり外れだけが分かる試し。手間の取り分が、当たる見込み (Jeffreys の事前の事後平均) を越えない間だけ続ける。
//! - [`Price`]: 1 つの成果に今までかかった手間の平均を、次の 1 本に払う上限にする (外れが続けば上がり、当たれば下がる)。

use std::sync::OnceLock;

#[derive(Clone, Copy, PartialEq, Eq)]
pub(crate) enum Op {
    /// `probe`: プロービングの次の巡 (`PROBE_PASS_FRAC` 0.01、前処理の LCG の側も)
    Probe,
    /// `gap1`: LP プロービングの子の反復の上限 (`GAP1_PROBE_ITERMULT` 2.0)
    Gap1,
    /// `objr`: 根のカットのループの乱択丸め (`OBJPROBE_RR_GAP`・`_RR_ROUNDS`・`_RR_TIME_FRAC`)
    ObjR,
    /// `sub`: 解を見つけた外側のサブ MIP をノード数の上限で止めず、成果 (OUTCOME) で止める (`SUBMIP_NODES_ROOT`・`_TREE`)
    Sub,
}

const NAMES: &[(&str, Op)] = &[("probe", Op::Probe), ("gap1", Op::Gap1), ("objr", Op::ObjR), ("sub", Op::Sub)];

fn parse(v: &str) -> u32 {
    let bit = |n: &str| NAMES.iter().filter(|e| e.0 == n).fold(0u32, |a, e| a | 1 << e.1 as u32);
    v.split(',').map(str::trim).fold(0, |acc, item| {
        let mut parts = item.split('-').map(str::trim);
        let head = match parts.next().unwrap_or("") {
            "all" => NAMES.iter().fold(0, |a, e| a | 1 << e.1 as u32),
            n => bit(n),
        };
        acc | parts.fold(head, |a, n| a & !bit(n))
    })
}

/// この値を成果型にするか
#[inline]
pub(crate) fn on(o: Op) -> bool {
    static M: OnceLock<u32> = OnceLock::new();
    *M.get_or_init(|| std::env::var("ENOMOTO_MIP_OUTCOME_PRE").map_or(0, |v| parse(&v))) >> (o as u32) & 1 != 0
}

/// 単位ごとの成果と手間の和
#[derive(Default)]
pub(crate) struct Yield {
    gain: f64,
    cost: f64,
}

impl Yield {
    /// 単位 1 つ分の成果 `g` と手間 `c` を足し、次の単位へ進むか (成果が 0 でなく、この単位の成果 ÷ 手間が全部の平均以上) を返す
    pub(crate) fn more(&mut self, g: f64, c: f64) -> bool {
        let c = c.max(1.0);
        self.gain += g;
        self.cost += c;
        g > 0.0 && g * self.cost >= self.gain * c
    }
}

/// `n` 回試して `hit` 回当たった試しに手間 `t`、ほかの仕事に `t_other` を使ったとき、もう 1 回試すか:
/// 手間の取り分 t / (t + t_other) が当たる見込み (hit + ½) / (n + 1) 以下
pub(crate) fn share_ok(n: usize, hit: usize, t: f64, t_other: f64) -> bool {
    t * (n as f64 + 1.0) <= (hit as f64 + 0.5) * (t + t_other.max(0.0))
}

/// 成果 1 つあたりの手間。`spent` の始めは、成果がまだないときの見積り (根の LP の反復)
pub(crate) struct Price {
    spent: u64,
    hits: u64,
}

impl Price {
    pub(crate) fn new(prior: u64) -> Self {
        Price { spent: prior.max(1), hits: 0 }
    }

    /// 次の 1 本に払う上限
    pub(crate) fn cap(&self) -> u64 {
        (self.spent / self.hits.max(1)).max(1)
    }

    pub(crate) fn note(&mut self, spent: u64, hit: bool) {
        self.spent += spent;
        self.hits += hit as u64;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn flags() {
        assert_eq!(parse(""), 0);
        assert_eq!(parse("foo"), 0);
        assert_eq!(parse("probe,sub"), parse("probe") | parse("sub"));
        assert_eq!(parse("all-sub"), parse("probe,gap1,objr"));
    }

    #[test]
    fn yield_stops_below_the_mean() {
        let mut y = Yield::default();
        assert!(y.more(10.0, 100.0)); // 1 つ目は平均そのもの
        assert!(!y.more(5.0, 100.0));
        assert!(!Yield::default().more(0.0, 100.0));
    }

    #[test]
    fn share_shrinks_with_misses() {
        assert!(share_ok(0, 0, 0.0, 0.0));
        assert!(share_ok(1, 0, 1.0, 3.0));
        assert!(!share_ok(9, 0, 1.0, 3.0));
        assert!(share_ok(9, 9, 1.0, 3.0));
    }

    #[test]
    fn price_follows_misses_and_hits() {
        let mut p = Price::new(100);
        assert_eq!(p.cap(), 100);
        p.note(20, true);
        p.note(0, true);
        assert_eq!(p.cap(), 60);
        p.note(60, false);
        assert_eq!(p.cap(), 90);
    }
}
