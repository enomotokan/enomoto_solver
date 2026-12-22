//! `ENOMOTO_MIP_CLAUSELEN` (既定は 1 スレッドだけ `lt` (2026-12-22 に既定化、利用者の承認)、analysis/clauselen_20261211。HEAD5 の依頼・利用者の案): LCG と木のあいだで渡す節を、
//! 長さの群ごとの成果と手間で自動で選ぶ (決め打ちの長さで切らない)。
//! - 群: (出どころ, 長さの区切り)。長さの区切りは 2 の冪 ([`class`]: 1 → 0、2 → 1、3〜4 → 2、5〜8 → 3、…)。閾値は置かない。
//!   出どころは [`ORG_OWN`] (受け手の溜めが自分で学んだ節、物差し)・[`ORG_LCG`] (LCG → 木)・[`ORG_TREE`] (木 → LCG)・[`ORG_HEUR`] (ヒューリスティクスの中の LCG)。
//! - 成果と手間は受け手の溜め ([`super::conflict_pool::LitConflictPool`] の `grp`) で数える: 成果 = 矛盾・締めに使われた回数、
//!   手間 = 伝播で調べられた回数 + 入れた文字の数。
//! - 渡す長さの上限を、群ごとの (成果 / 手間) の事後分布 (ガンマ) からのトンプソン抽出で選び続ける ([`Ctl::decide`]): 受け手の溜めが自分で
//!   学んだ節の (成果 / 手間) を引いた値を物差しに、短い区切りから順に引いて、物差しを下回った最初の区切りの手前まで渡す
//!   (差し出されたことのない区切りは飛ばす)。成果は渡した節の群に帰属する
//!   (遅れて出た成果も、その節を入れた群のもの)。
//! - 古い観測は忘れる: 前に半分にしてから見た手間が、覚えている手間の半分に届いたら、覚えている成果と手間を全部半分にする (尺度によらない)。
//! - 1 スレッドで決まった道筋になるよう、乱数は木の種と選んだ回数だけから作る。
//! - 文字: `l` = LCG → 木、`t` = 木 → LCG (Global と確かめた節だけ。TREEGIVE `g` の一般の長さ版)、`h` = ヒューリスティクスの節 (EwwjY・FK7C の共通の口 `give_heur_clauses`): 木の溜めへ入れる長さと、Global のものを LCG へ回す長さを別々に選ぶ。

/// 受け手の溜めが自分で学んだ節 (物差し)
pub(crate) const ORG_OWN: usize = 0;
/// LCG の探索役が学んで木へ渡した節
pub(crate) const ORG_LCG: usize = 1;
/// 木が学んで LCG へ渡した節 (Global と確かめたもの)
pub(crate) const ORG_TREE: usize = 2;
/// ヒューリスティクスの中の LCG が学んだ節
pub(crate) const ORG_HEUR: usize = 3;
/// 出どころの数
pub(crate) const NORG: usize = 4;
/// 長さの区切りの数 (2^15 文字を超える節は最後の区切り)
pub(crate) const NCLS: usize = 16;
/// 群の数
pub(crate) const NGRP: usize = NORG * NCLS;

/// 旗 `ENOMOTO_MIP_CLAUSELEN` の文字 `c` が入っているか。
/// 既定 (2026-12-22 に既定化、利用者の承認。analysis/clauselen_20261211 の 3・4 節): 旗を付けていなければ、1 スレッドのとき
/// ([`super::solver::mip_threads`] が 1) だけ `lt`。2 スレッド以上では切 (4T の lcgproof の noswot・mik-250-20-75-4 の遅れが運か
/// どうかをまだ言い切れないため)。`0`・`off` でスレッド数によらず切。値を付ければスレッド数によらずその値 (4T で試すときは `lt` を付ける)。
/// スレッド数は呼んだスレッドの [`super::solver::mip_threads`] で見る (4T の木・LCG のスレッドは 4、1T の主スレッドは 1。
/// 同じ求解の中でスレッドごとに食い違うのは、PERMRACE で 1 スレッドを受け持つ側の外へ出たスレッドだけ)。
pub(crate) fn has(c: char) -> bool {
    match env_str!("ENOMOTO_MIP_CLAUSELEN") {
        Some("0") | Some("off") => false,
        Some(v) => v.contains(c),
        None => matches!(c, 'l' | 't') && super::solver::mip_threads() == 1,
    }
}

/// 長さの区切り: ceil(log2(長さ))
#[inline]
pub(crate) fn class(len: usize) -> usize {
    let k = if len <= 1 { 0 } else { (usize::BITS - (len - 1).leading_zeros()) as usize };
    k.min(NCLS - 1)
}

#[inline]
pub(crate) fn grp(org: usize, len: usize) -> usize {
    org * NCLS + class(len)
}

/// 群ごとの数: [入れた本数, 入れた文字の数, 伝播で調べられた回数, 矛盾・締めに使われた回数]
pub(crate) type Cnt = [u64; 4];

fn splitmix(z: &mut u64) -> u64 {
    *z = z.wrapping_add(0x9E37_79B9_7F4A_7C15);
    let mut x = *z;
    x = (x ^ (x >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
    x = (x ^ (x >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
    x ^ (x >> 31)
}

fn unif(z: &mut u64) -> f64 {
    ((splitmix(z) >> 11) as f64 + 0.5) / (1u64 << 53) as f64
}

fn normal(z: &mut u64) -> f64 {
    let (a, b) = (unif(z), unif(z));
    (-2.0 * a.ln()).sqrt() * (std::f64::consts::TAU * b).cos()
}

/// Gamma(形 `k` >= 1, 尺度 1) の抽出 (Marsaglia–Tsang)
fn gamma1(z: &mut u64, k: f64) -> f64 {
    let d = k - 1.0 / 3.0;
    let c = 1.0 / (9.0 * d).sqrt();
    loop {
        let x = normal(z);
        let v = 1.0 + c * x;
        if v <= 0.0 {
            continue;
        }
        let v = v * v * v;
        let u = unif(z);
        if u.ln() < 0.5 * x * x + d - d * v + d * v.ln() {
            return d * v;
        }
    }
}

/// 1 つの向き (送り手) の調節
#[derive(Default)]
pub(crate) struct Ctl {
    /// 送る節の出どころ
    pub org: usize,
    /// 覚えている成果・手間 (群ごと、忘れた後)。物差しは受け手の [`ORG_OWN`] の全区切りの和
    r: Vec<f64>,
    c: Vec<f64>,
    rb: f64,
    cb: f64,
    /// 前に半分にしてから見た手間
    since: f64,
    /// 受け手の数の前回の写し (差を足す)
    last: Vec<Cnt>,
    /// 今の上限の区切り (この区切りまで渡す。0 は長さ 1 だけ。始めは -1 で、選ぶまでは長さ 1 だけ)
    pub cap: i32,
    pub decided: bool,
    z: u64,
    /// 区切りごとの [渡した, 渡さなかった]
    pub pass: [[u64; 2]; NCLS],
    /// 上限ごとの選ばれた回数 (添字 = 上限 + 1)
    pub cap_n: [u64; NCLS + 1],
    /// 上限が変わった時刻と値 (多すぎたら間を引く)
    pub hist: Vec<(f64, i32)>,
    /// 受け手の数の最後の写し (報告用)
    pub seen: Vec<Cnt>,
}

impl Ctl {
    pub(crate) fn new(org: usize, seed: u64) -> Self {
        Ctl { org, r: vec![0.0; NCLS], c: vec![0.0; NCLS], cap: -1, z: seed ^ (0xC1A5_E1E0 ^ org as u64).wrapping_mul(0x9E37_79B9_7F4A_7C15), ..Default::default() }
    }

    /// 受け手の溜めの数 (累計、`grp` の全群) を取り込む
    pub(crate) fn update(&mut self, now: &[Cnt]) {
        if now.len() < NGRP {
            return;
        }
        if self.last.len() < NGRP {
            self.last = vec![[0; 4]; NGRP];
        }
        let mut dc_all = 0.0;
        for g in 0..NGRP {
            let (o, k) = (g / NCLS, g % NCLS);
            // 数が減ったら (溜めを作り直した) 今の値をそのまま差とする
            let d = |i: usize| (if now[g][i] >= self.last[g][i] { now[g][i] - self.last[g][i] } else { now[g][i] }) as f64;
            let dr = d(3);
            let dc = d(2) + d(1);
            if o == ORG_OWN {
                self.rb += dr;
                self.cb += dc;
                dc_all += dc;
            } else if o == self.org {
                self.r[k] += dr;
                self.c[k] += dc;
                dc_all += dc;
            }
        }
        self.last.copy_from_slice(&now[..NGRP]);
        self.seen = now[..NGRP].to_vec();
        self.since += dc_all;
        let total = self.cb + self.c.iter().sum::<f64>();
        if self.since > 0.0 && 2.0 * self.since >= total {
            self.rb *= 0.5;
            self.cb *= 0.5;
            for k in 0..NCLS {
                self.r[k] *= 0.5;
                self.c[k] *= 0.5;
            }
            self.since = 0.0;
        }
    }

    /// 上限をトンプソン抽出で選び直す。`t` は時刻 (報告用だけ)。乱数は種と選んだ回数だけから続ける
    /// (手間 (ticks) を混ぜた初めの形は 1T の bnatt500 で道筋が回ごとに変わった: ticks の合計には 1T でも決まらない分がある)
    pub(crate) fn decide(&mut self, t: f64) {
        let mut z = self.z;
        // 物差し: 受け手が自分で学んだ節の (成果 / 手間)。事前は成果 1・手間 1
        let tb = gamma1(&mut z, 1.0 + self.rb) / (1.0 + self.cb);
        // 群の事前は、物差しの点推定を平均に持つ (成果 1 本分の重み)
        let rho = (1.0 + self.rb) / (1.0 + self.cb);
        // 短い区切りから順に引き、物差しを下回った最初の区切りの手前までを上限にする (全部上回れば全部渡す)。
        // 差し出されたことのない区切り (その長さの節がまだない) は飛ばす。
        // (一番長い「上回った区切り」までにする形は、ほとんど差し出されない長い区切りがデータなしの事前で半々に上回り、
        // 効かないと分かった中くらいの区切りまで渡してしまった: noswot 4T の 1 回目の試し、analysis/clauselen_20261211)
        let mut cap = (NCLS - 1) as i32;
        for k in 1..NCLS {
            if self.c[k] == 0.0 && self.pass[k] == [0, 0] {
                continue;
            }
            let th = gamma1(&mut z, 1.0 + self.r[k]) / (1.0 / rho + self.c[k]);
            if th < tb {
                cap = k as i32 - 1;
                break;
            }
        }
        self.z = splitmix(&mut z);
        if !self.decided || cap != self.cap {
            self.hist.push((t, cap));
            if self.hist.len() > 4096 {
                // 間を引く (偶数番目を残す)
                let h: Vec<(f64, i32)> = self.hist.iter().copied().step_by(2).collect();
                self.hist = h;
            }
        }
        self.cap = cap;
        self.decided = true;
        self.cap_n[(cap + 1) as usize] += 1;
    }

    /// 長さ `len` の節を渡すか (長さ 1 はいつも渡す)。数える
    pub(crate) fn pass(&mut self, len: usize) -> bool {
        let k = class(len);
        let ok = k == 0 || (k as i32) <= self.cap;
        self.pass[k][usize::from(!ok)] += 1;
        ok
    }

    /// 報告の 1 行
    pub(crate) fn line(&self, name: &str) -> String {
        let mut s = format!("CLAUSELEN {name}: cap_now {} decisions {}", self.cap, self.cap_n.iter().sum::<u64>());
        s += " caps [";
        s += &self.cap_n.iter().enumerate().filter(|(_, &n)| n > 0).map(|(i, n)| format!("{}:{n}", i as i32 - 1)).collect::<Vec<_>>().join(" ");
        s += "] class(pass/skip; recv added lits visits uses | own added visits uses) [";
        let mut parts = Vec::new();
        for k in 0..NCLS {
            let [a, b] = self.pass[k];
            let g = self.seen.get(self.org * NCLS + k).copied().unwrap_or([0; 4]);
            let o = self.seen.get(ORG_OWN * NCLS + k).copied().unwrap_or([0; 4]);
            if a + b + g[0] + o[0] == 0 {
                continue;
            }
            parts.push(format!("{k}:{a}/{b};{} {} {} {}|{} {} {}", g[0], g[1], g[2], g[3], o[0], o[2], o[3]));
        }
        s += &parts.join(" ");
        s += "] hist [";
        let n = self.hist.len();
        let step = n.div_ceil(40).max(1);
        s += &self.hist.iter().step_by(step).map(|(t, c)| format!("{t:.1}:{c}")).collect::<Vec<_>>().join(" ");
        s += "]";
        s
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn class_is_ceil_log2() {
        assert_eq!(class(1), 0);
        assert_eq!(class(2), 1);
        assert_eq!(class(3), 2);
        assert_eq!(class(4), 2);
        assert_eq!(class(5), 3);
        assert_eq!(class(8), 3);
        assert_eq!(class(9), 4);
        assert_eq!(class(1 << 20), NCLS - 1);
    }

    #[test]
    fn gamma_mean_is_shape() {
        let mut z = 7u64;
        for k in [1.0, 3.0, 50.0] {
            let m: f64 = (0..20000).map(|_| gamma1(&mut z, k)).sum::<f64>() / 20000.0;
            assert!((m - k).abs() < 0.05 * k + 0.05, "{k} {m}");
        }
    }

    #[test]
    fn useless_long_class_is_mostly_cut() {
        // 物差し: 手間 1000 で成果 100。区切り 3 は手間 1000 で成果 0、区切り 1 は手間 100 で成果 50
        let mut c = Ctl::new(ORG_LCG, 1);
        let mut now = vec![[0u64; 4]; NGRP];
        now[ORG_OWN * NCLS + 2] = [10, 30, 970, 100];
        now[ORG_LCG * NCLS + 1] = [10, 20, 80, 50];
        now[ORG_LCG * NCLS + 3] = [10, 80, 920, 0];
        c.update(&now);
        let mut n3 = 0;
        for i in 0..1000 {
            c.decide(0.0);
            if c.cap >= 3 {
                n3 += 1;
            }
        }
        assert!(c.pass(2) || c.cap < 2);
        assert!(n3 < 600, "{n3}");
    }
}
