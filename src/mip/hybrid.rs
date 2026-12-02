//! 試作 `ENOMOTO_MIP_HYBRID` (既定では使わない、analysis/hybrid_20261202): CP-SAT 型の「役」を、LP の分枝限定法の木と時間を分けて回す。
//! 値の文字:
//! - `l`: 局所探索の役 (FJ + Local-MIP、[`super::t1primal`] の補助のスレッド) を、スレッド数によらず木の間も回す。
//!   1 スレッドの試作 `ENOMOTO_MIP_T1PRIMAL` と同じ時分けを、主と従の木のスレッドがそれぞれ自分の分として持つ。
//!   そのため、局所探索に回る CPU の割合はスレッド数によらず取り分 s になる。
//!   木の暫定解が変わったら補助のスレッドに渡し、Local-MIP はそこから探し直す。
//! - `r`: 局所探索の役を、根のカットのラウンドの合間にも回す (`l` と同じ時分け・同じ補助のスレッド)。60 秒で木に入らない問題が多いため
//!   (analysis/hybrid_20261202 10 節)。4 スレッド以上の根では FJ のスレッドが回っている間は回さない (その分が役に当たる)。
//! - `a`: ALNS-CP の役 (FnawUU の [`super::solver::Solver::alns_cp_timed`]) を、根のカットのラウンドの合間に回す。最初の暫定解が出た直後から
//!   LNS を回すため (60 秒で ALNS-CP が一度も呼ばれない問題が多い、analysis/cuopt_20261202 §5)。貯えは役ごとの [`Bank`] で、取り分は下と同じ式。
//! - `s`: 目的値の shaving の役 (試作 `ENOMOTO_MIP_OBJSHAVE` の [`super::solver`] の `ShaveShared::try_once`) を、主の木のスレッドが時分けで回す。
//!   貯えは取り分 s × 木のスレッドの数 × 木に入ってからの秒で数え、全 CPU の手間の s の割合を当てる (スレッド数によらない)。
//!
//! 取り分はどちらも s = 役の割合の上限 × h × (f + g) / 2 (T1PRIMAL の 5 版目の形)。違いは h の事前だけ:
//! - h = (当たった回 + 2 p0) / (回した回 + 2)。p0 は整数の部分の割合 ([`p0`])。p0 = 1/2 なら T1PRIMAL の h と同じになる。
//!   README の w = σ(logit p0 + logit 実績) は p0 = 1 (連続のない問題) で 1 に張り付き、外れが続いても下がらない。
//!   そこで、事前の平均 p0・重み 2 のベータ分布の事後平均にした。連続のない問題では当たる前提から始め、外れが続けば 2/(n + 2) で下がる。
//!   連続の多い問題では 0 に近い所から始まり、ほとんど回らない。
//! - f・g は T1PRIMAL と同じ「要る度合い」。f は改善の止まった時間の割合、g はギャップ。どちらも回数 n でならす。
//!
//! 新しい閾値は置かない。役の割合の上限は既存の `ENOMOTO_T_MIP_HEUR_ROLE_FRAC` (0.25) で、4 スレッドのヒューリスティクス役と同じ。

use super::problem::MipProblem;

/// `ENOMOTO_MIP_HYBRID` に文字 `c` が含まれるか
pub(super) fn has(c: char) -> bool {
    env_str!("ENOMOTO_MIP_HYBRID").is_some_and(|v| v.contains(c))
}

/// 整数の部分の割合 p0 (0〜1)。
/// - 目的に連続列が入らない問題: 整数列の数 / 全列の数。
/// - 目的に連続列が入る問題: 目的の係数の絶対値で数えた整数列の割合を、さらに掛ける (整数を固めても目的の多くが連続で決まる問題では下がる)。
pub(super) fn p0(p: &MipProblem) -> f64 {
    if p.n == 0 {
        return 0.0;
    }
    let nint = p.is_int.iter().filter(|&&b| b).count() as f64;
    let share = nint / p.n as f64;
    let (ci, ca) = (0..p.n).fold((0.0, 0.0), |(ci, ca), j| {
        let a = p.cost[j].abs();
        if p.is_int[j] {
            (ci + a, ca + a)
        } else {
            (ci, ca + a)
        }
    });
    if ca > 0.0 && ci < ca {
        share * ci / ca
    } else {
        share
    }
}

/// 当たる見込み h = (当たった回 + 2 p0) / (回した回 + 2)。事前の平均 p0・重み 2 のベータ分布の事後平均
pub(super) fn hit_rate(hits: f64, n: f64, p0: f64) -> f64 {
    (hits + 2.0 * p0.clamp(0.0, 1.0)) / (n + 2.0)
}

/// 役ごとの時間の貯え (`a` の役が使う。`l`・`r` は [`super::t1primal`]、`s` は solver の `HyShave` が同じ形を持つ)。
/// 貯え = 取り分 s × 求解の始めからの秒 − 使った秒。s = 役の割合の上限 × h × (f + g)/2 (h は [`hit_rate`]、f は改善の止まった時間の割合、
/// g はギャップ。f・g は回数でならす)
#[derive(Default)]
pub(super) struct Bank {
    pub(super) spent: f64,
    pub(super) slices: u32,
    pub(super) hits: u32,
    last_z: Option<f64>,
    last_imp: f64,
    /// 直前の 1 回が実際に使った秒 (呼べなかった回は、その試しに掛かった秒)。次の 1 回は貯えがこれ以上たまってから回す
    last_used: f64,
}

impl Bank {
    pub(super) fn new(now: f64, z: Option<f64>) -> Self {
        Bank { last_z: z, last_imp: if z.is_some() { now } else { 0.0 }, ..Default::default() }
    }

    /// 取り分 (s, h, f, g)。`z` は今の暫定解の値、`gap` はそのギャップの割合 (0〜1、暫定解なしなら 1)
    pub(super) fn share(&mut self, now: f64, z: Option<f64>, p0: f64, gap: f64) -> (f64, f64, f64, f64) {
        if z != self.last_z {
            self.last_z = z;
            self.last_imp = now;
        }
        let n = self.slices as f64;
        let h = hit_rate(self.hits as f64, n, p0);
        let f = super::adapt::laplace(if now > 0.0 { (now - self.last_imp) / now } else { 1.0 }, n);
        let g = super::adapt::laplace(gap, n);
        let s = tunable!("ENOMOTO_T_MIP_HEUR_ROLE_FRAC", 0.25, f64) * h * 0.5 * (f + g);
        (s, h, f, g)
    }

    /// 今回せる秒: min(貯え, 残り時間の半分)。貯えが正で、直前の 1 回が実際に使った秒以上たまっている時だけ回す
    /// (最短の秒を定数で置かない。1 回の長さは役そのものの手間から決まり、最初の 1 回はたまった分だけで回す)
    pub(super) fn due(&self, now: f64, s: f64, secs_left: f64) -> Option<f64> {
        let bank = s * now - self.spent;
        let secs = bank.min(0.5 * secs_left);
        (bank > 0.0 && secs > 0.0 && bank >= self.last_used).then_some(secs)
    }

    /// 1 回回した結果を記録する
    pub(super) fn record(&mut self, used: f64, hit: bool) {
        self.spent += used;
        self.last_used = used;
        self.slices += 1;
        self.hits += hit as u32;
    }

    /// 呼べなかった (近傍が作れない等): 試しに掛かった秒を使ったとして数える (同じ所で空回りしない)
    pub(super) fn charge(&mut self, secs: f64) {
        self.spent += secs;
        self.last_used = secs;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn hit_rate_prior() {
        // p0 = 1/2 なら T1PRIMAL の (hits + 1) / (n + 2) と同じ
        assert_eq!(hit_rate(3.0, 7.0, 0.5), 4.0 / 9.0);
        // 連続のない問題 (p0 = 1) は 1 から始まり、外れが続けば 2/(n + 2) で下がる
        assert_eq!(hit_rate(0.0, 0.0, 1.0), 1.0);
        assert!((hit_rate(0.0, 8.0, 1.0) - 0.2).abs() < 1e-12);
        // 連続ばかりの問題 (p0 = 0) は 0 から始まる
        assert_eq!(hit_rate(0.0, 0.0, 0.0), 0.0);
    }

    #[test]
    fn bank_due() {
        let mut b = Bank::new(0.0, None);
        // 暫定解なし: h = p0 = 1、f = g = 1/2 (n = 0) → s = 0.25 × 1 × 1/2
        let (s, ..) = b.share(10.0, None, 1.0, 1.0);
        assert!((s - 0.125).abs() < 1e-12);
        assert_eq!(b.due(10.0, s, 100.0), Some(1.25));
        b.record(1.0, false);
        // 貯え 0.25 < 直前の 1 回 1.0 秒: まだ回さない
        assert_eq!(b.due(10.0, s, 100.0), None);
        // 20 秒: 貯え 2.5 − 1.0 = 1.5 ≥ 1.0
        assert_eq!(b.due(20.0, s, 100.0), Some(1.5));
        b.charge(0.01);
        assert!((b.spent - 1.01).abs() < 1e-12);
    }
}
