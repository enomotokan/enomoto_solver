//! 試作 `ENOMOTO_MIP_NODELPTS` (既定は切。HEAD5 経由の利用者の案、analysis/nodelpts_20261211): 木のノードごとに LP の強さの段を選び、
//! 手間あたりの成果の多い段に寄せていく (Thompson 抽出)。スレッド数によらず、木のスレッドごとに 1 つの選び手を持つ (1T でも働く)。
//!
//! 段 (腕):
//! - 0 = LP を解かず、伝播だけで分枝する (CP-SAT の no_lp に近い)。分枝の列は擬費用の点数 (小数部 0.5 とみなす) の最大、同点は伝播の数
//!   ([`super::pseudocost::Pseudocost::inference`]) の多い列。値は定義域の真ん中。整数列が全部決まった葉は分けられないので段 1 に回す。
//!   親の LP 値がないので、子の LP で擬費用は更新しない (親の LP 値 −∞ の分枝は今も擬費用の観測にしない)。
//! - 1 = LP だけ (木の中の分離をしない。溜め場から戻すのは今のまま)。
//! - 2 = 今の既定のノードの処理。
//! - 3 = LP + 強い分離 (試作 `STRONGLP1` の `s` と同じ形: 溜め場のカットを本数の制限なしに戻し、根と同じラウンド数まで LP の値が伸びる間
//!   分離する。潜りの子でも)。
//!
//! 選び方: 段 k の成果の率 λ_k (成果 ÷ 手間) を、出来事 (成果が正のノード) の率 ν_k と 1 回の大きさ m_k の積とみて (複合ポアソン)、
//! ν_k ~ Gamma(1 + 出来事の数, β0 + 手間)、m_k ~ Gamma(1 + 出来事の数, (1 + 出来事の数) / 平均の大きさ) から引き、λ_k の最大の段を選ぶ
//! (率の事後から引く形。成果 0 の段も事後の広がりで選ばれ続ける)。事前は 1 つの出来事: β0 = (全段の手間 + 1 ノードの平均の手間) ÷
//! (全段の出来事 + 1)、平均の大きさに全段の平均の大きさを 1 回分混ぜる。成果の和をそのまま形に入れる形は、暫定解の改善 (1 回で 0.1〜1、
//! ノードを閉じる成果は 0.5^深さ) を 1 回で数千回分の確かさに数え、偶然その時の段に選びが張り付いた (misc07 1T 60 秒で段 1 が半分)。
//! 文脈は深さ: 観測を深さごとに積み、深さのガウス核 (幅は Silverman の規則 1.06 σ n^(−1/5)、σ は観測した深さの標準偏差) で
//! 重みを付けて和を取る (深さの帯の閾値を置かない、核回帰の形)。
//! 忘却: 手間の単位で、時刻 s (木に入ってからの手間) の観測の今 (t) の重みを s / t にする (古い観測ほど軽い。定数を置かない)。
//!
//! 成果 (すぐ分かるものだけ): そのノードで閉じたら 0.5^深さ。分枝したら 0.5^深さ × (LP 値 − 親の下界) ÷ (打ち切り値 − 親の下界)
//! (0〜1、打ち切り値が無限なら 0)。このスレッドの暫定解が良くなったら、(前の値 − 新しい値) ÷ (前の値 − 全体の下界) (0〜1、最初の解は 1) を足す。
//! 手間は、ノードの取り出しから次のノードの取り出しまでのこのスレッドの手間 ([`crate::ticks::total`])。乱数は種とスレッド番号だけから
//! (壁時計を使わない。1T は手間も決定的なので同じ道筋になる)。

/// 段の数
pub(crate) const NARM: usize = 4;
const NAMES: [&str; NARM] = ["nolp", "lp", "default", "strong"];

fn val() -> &'static str {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_NODELPTS").filter(|v| !v.is_empty() && *v != "0" && *v != "off").unwrap_or("").to_string())
}

/// 使うか (`ENOMOTO_MIP_NODELPTS` が空でなく `0`・`off` でない)
pub(crate) fn on() -> bool {
    !val().is_empty()
}

/// 比べる用の腕 `ENOMOTO_MIP_NODELPTS_FIX=<p>` (0 < p < 1): Thompson sampling で選ばず、深さ 1 以上のノードで段 1 (lp) を確率 p、段 2 (既定) を 1 − p で選ぶ
/// (乱数は Thompson sampling と同じ種から。1T は決定的)。`ENOMOTO_MIP_NODELPTS` も要る (使う段の指定は見ない)。Thompson sampling の効き目を切り分ける
fn fix_p() -> Option<f64> {
    static V: std::sync::OnceLock<Option<f64>> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_NODELPTS_FIX").and_then(|v| v.parse::<f64>().ok()).filter(|p| *p > 0.0 && *p < 1.0))
}

/// 選べる段 (値に数字があればその数字の段だけ。`1` だけなら全部。例 `023` = 段 1 を除く)
fn allowed() -> [bool; NARM] {
    let v = val();
    let ds: Vec<usize> = v.chars().filter_map(|c| c.to_digit(10)).map(|d| d as usize).filter(|&d| d < NARM).collect();
    if ds.is_empty() || v == "1" {
        return [true; NARM];
    }
    let mut a = [false; NARM];
    for d in ds {
        a[d] = true;
    }
    a
}

/// 今のノード
#[derive(Clone, Copy, Debug)]
struct Cur {
    arm: usize,
    tk0: f64,
    depth: usize,
    inc0: Option<f64>,
    /// 分枝したときの下界の伸びの割合 (0〜1)。分枝しなければ None (閉じた)
    branched: Option<f64>,
}

pub(crate) struct NodeLpTs {
    /// 段ごと・深さごとの、重み (観測の時刻 s) を掛けた成果の和・手間の和
    g: [Vec<f64>; NARM],
    t: [Vec<f64>; NARM],
    /// 同じ重みの、成果が正だったノードの数 (出来事の数)
    c: [Vec<f64>; NARM],
    /// 木に入った時の手間 (時刻の起点)
    tk_start: f64,
    rng: u64,
    ok: [bool; NARM],
    cur: Option<Cur>,
    /// 全ノードの手間の和・数 (事前の手間)
    tall: (f64, f64),
    /// 深さの和・2 乗の和・数 (核の幅)
    dsum: (f64, f64, f64),
    /// 数え: 段ごとの選ばれた回数・成果の和・手間の和、段 0 から段 1 に回した数
    pub n: [u64; NARM],
    pub gain: [f64; NARM],
    pub ticks: [f64; NARM],
    pub nolp_leaf: u64,
    /// 推移の行を次に出すノード数
    next_line: u64,
}

impl NodeLpTs {
    pub(crate) fn new(seed: u64) -> Self {
        NodeLpTs {
            g: Default::default(),
            t: Default::default(),
            c: Default::default(),
            tk_start: crate::ticks::total(),
            rng: (seed ^ 0x6A09_E667_F3BC_C909).max(1),
            ok: allowed(),
            cur: None,
            tall: (0.0, 0.0),
            dsum: (0.0, 0.0, 0.0),
            n: [0; NARM],
            gain: [0.0; NARM],
            ticks: [0.0; NARM],
            nolp_leaf: 0,
            next_line: 64,
        }
    }

    /// 時刻 (木に入ってからの手間、1 以上)
    fn now(&self) -> f64 {
        (crate::ticks::total() - self.tk_start).max(1.0)
    }

    /// 深さ `d` の核で重みを付けた段 `k` の (成果, 出来事の数, 手間) の和 (忘却の重み s / t を含む)。`k == NARM` は全段の和
    fn kern(&self, k: usize, d: usize, h: f64, now: f64) -> (f64, f64, f64) {
        let get = |v: &Vec<f64>, i: usize| v.get(i).copied().unwrap_or(0.0);
        let sum_at = |i: usize| -> (f64, f64, f64) {
            if k == NARM {
                (0..NARM).fold((0.0, 0.0, 0.0), |a, j| (a.0 + get(&self.g[j], i), a.1 + get(&self.c[j], i), a.2 + get(&self.t[j], i)))
            } else {
                (get(&self.g[k], i), get(&self.c[k], i), get(&self.t[k], i))
            }
        };
        let (mut gs, mut cs, mut ts) = (0.0, 0.0, 0.0);
        if h < 0.5 {
            let (a, c, b) = sum_at(d);
            gs += a;
            cs += c;
            ts += b;
        } else {
            let len = (0..NARM).map(|j| self.g[j].len()).max().unwrap_or(0);
            let lo = (d as f64 - 3.0 * h).floor().max(0.0) as usize;
            let hi = ((d as f64 + 3.0 * h).ceil() as usize).min(len.saturating_sub(1));
            for i in lo..=hi.max(lo) {
                let z = (i as f64 - d as f64) / h;
                let w = (-0.5 * z * z).exp();
                let (a, c, b) = sum_at(i);
                gs += w * a;
                cs += w * c;
                ts += w * b;
            }
        }
        (gs / now, cs / now, ts / now)
    }

    /// 核の幅 (Silverman の規則)
    fn bandwidth(&self) -> f64 {
        let (s, s2, n) = self.dsum;
        if n < 2.0 {
            return 0.0;
        }
        let m = s / n;
        let var = (s2 / n - m * m).max(0.0);
        1.06 * var.sqrt() * n.powf(-0.2)
    }

    /// ノードの始め: 前のノードを記して、このノード (深さ `depth`) の段を選ぶ。`inc` はこのスレッドの暫定解の値
    pub(crate) fn begin(&mut self, depth: usize, inc: Option<f64>, glb: f64) -> usize {
        self.finish(inc, glb);
        let arm = if depth == 0 { 2 } else { self.pick(depth) };
        self.n[arm] += 1;
        self.cur = Some(Cur { arm, tk0: crate::ticks::total(), depth, inc0: inc, branched: None });
        arm
    }

    fn pick(&mut self, d: usize) -> usize {
        if let Some(p) = fix_p() {
            return if super::gapalloc::unif(&mut self.rng) < p { 1 } else { 2 };
        }
        let ok = self.ok;
        // まだ選んでいない段を先に (番号の順)
        for k in 0..NARM {
            if ok[k] && self.n[k] == 0 {
                return k;
            }
        }
        let now = self.now();
        let h = self.bandwidth();
        let tnode = if self.tall.1 > 0.0 { self.tall.0 / self.tall.1 } else { 1.0 };
        // 全段を合わせた深さ d の出来事の率・1 回の大きさ (事前、重み 1 回分)
        let (ga, ca, ta) = self.kern(NARM, d, h, now);
        let beta0 = (ta + tnode) / (ca + 1.0);
        let m0 = if ca > 0.0 { ga / ca } else { 1.0 };
        let mut best = (2usize, f64::NEG_INFINITY);
        for k in 0..NARM {
            if !ok[k] {
                continue;
            }
            let (gk, ck, tk) = self.kern(k, d, h, now);
            // 出来事の率 ν ~ Gamma(1 + 回数, β0 + 手間)、1 回の大きさ m ~ Gamma(1 + 回数, (1 + 回数) / 平均) (平均は事前の大きさを 1 回分混ぜる)。
            // 率 λ = ν · m の対数で比べる
            let mk = (gk + m0) / (ck + 1.0);
            let ln_nu = super::gapalloc::ln_gamma_s(1.0 + ck, &mut self.rng) - (beta0 + tk).ln();
            let ln_m = mk.max(f64::MIN_POSITIVE).ln() + super::gapalloc::ln_gamma_s(1.0 + ck, &mut self.rng) - (1.0 + ck).ln();
            let s = ln_nu + ln_m;
            if s > best.1 {
                best = (k, s);
            }
        }
        best.0
    }

    /// 段 0 を選んだが分けられない (整数列が全部決まった) ので段 1 に回す
    pub(crate) fn to_lp(&mut self) {
        if let Some(c) = self.cur.as_mut().filter(|c| c.arm == 0) {
            c.arm = 1;
            self.n[0] -= 1;
            self.n[1] += 1;
            self.nolp_leaf += 1;
        }
    }

    /// このノードで分枝した: 下界の伸びの割合 (LP 値 `obj`、親の下界 `lb0`、打ち切り値 `lim`)
    pub(crate) fn branched(&mut self, obj: f64, lb0: f64, lim: f64) {
        if let Some(c) = self.cur.as_mut() {
            let r = if obj.is_finite() && lb0.is_finite() && lim.is_finite() && lim > lb0 { ((obj - lb0) / (lim - lb0)).clamp(0.0, 1.0) } else { 0.0 };
            c.branched = Some(r);
        }
    }

    /// 前のノードの成果と手間を記す (`inc` はこのスレッドの暫定解の値、`glb` は全体の下界)
    pub(crate) fn finish(&mut self, inc: Option<f64>, glb: f64) {
        let Some(c) = self.cur.take() else { return };
        let w = crate::mip::half_pow(c.depth.min(2000) as i32);
        let mut g = w * c.branched.unwrap_or(1.0);
        g += match (c.inc0, inc) {
            (None, Some(_)) => 1.0,
            (Some(z0), Some(z1)) if z1 < z0 => {
                let den = z0 - glb;
                if glb.is_finite() && den > 0.0 { ((z0 - z1) / den).clamp(0.0, 1.0) } else { 1.0 }
            }
            _ => 0.0,
        };
        let tk = (crate::ticks::total() - c.tk0).max(1.0);
        let s = self.now();
        let d = c.depth;
        let k = c.arm;
        if self.g[k].len() <= d {
            for j in 0..NARM {
                if self.g[j].len() <= d {
                    self.g[j].resize(d + 1, 0.0);
                    self.c[j].resize(d + 1, 0.0);
                    self.t[j].resize(d + 1, 0.0);
                }
            }
        }
        self.g[k][d] += s * g;
        self.t[k][d] += s * tk;
        if g > 0.0 {
            self.c[k][d] += s;
        }
        self.tall.0 += tk;
        self.tall.1 += 1.0;
        self.dsum.0 += d as f64;
        self.dsum.1 += (d * d) as f64;
        self.dsum.2 += 1.0;
        self.gain[k] += g;
        self.ticks[k] += tk;
    }

    /// 推移の行 (ノード数が 2 倍になるごと) を出すか
    pub(crate) fn line_due(&mut self, nodes: u64) -> bool {
        if nodes >= self.next_line {
            self.next_line = self.next_line.saturating_mul(2);
            true
        } else {
            false
        }
    }

    pub(crate) fn line(&self) -> String {
        let s: Vec<String> = (0..NARM).map(|k| format!("{} {} gain {:.4e} ticks {:.3e}", NAMES[k], self.n[k], self.gain[k], self.ticks[k])).collect();
        format!("{}; nolp leaf -> lp {}; bandwidth {:.2}", s.join(", "), self.nolp_leaf, self.bandwidth())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn picks_better_arm_more_often() {
        let mut a = NodeLpTs::new(7);
        a.ok = [true; NARM];
        // 段 2 だけ成果が出る (同じ手間)
        let mut cnt = [0u64; NARM];
        for i in 0..4000 {
            let arm = a.pick(3);
            a.n[arm] += 1;
            cnt[arm] += 1;
            a.cur = Some(Cur { arm, tk0: crate::ticks::total(), depth: 3, inc0: None, branched: Some(if arm == 2 { 0.5 } else { 0.0 }) });
            let _ = i;
            a.finish(None, f64::NEG_INFINITY);
        }
        assert!(cnt[2] > cnt[0] && cnt[2] > cnt[1] && cnt[2] > cnt[3], "{cnt:?}");
        // 成果 0 の段も選ばれ続ける
        assert!(cnt[0] > 0 && cnt[1] > 0 && cnt[3] > 0, "{cnt:?}");
    }

    #[test]
    fn deterministic_with_seed() {
        let run = || {
            let mut a = NodeLpTs::new(11);
            a.ok = [true; NARM];
            (0..200).map(|i| a.begin(1 + i % 5, None, 0.0)).collect::<Vec<_>>()
        };
        assert_eq!(run(), run());
    }
}
