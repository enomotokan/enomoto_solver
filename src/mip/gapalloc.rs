//! 試作 `ENOMOTO_MIP_GAPALLOC` (既定は切、analysis/lcgprimal_20261211 の 14 節。HEAD5 経由の利用者の案・承認): 解の側 (U を下げる) と証明の側
//! (L を上げる・閉じる) の腕を、ギャップ g = (U − L) / max(|U|, |L|) の縮み ÷ 手間 (ticks) の 1 つの Thompson 抽出で比べて、次の 1 切れを配る。
//!
//! 段 1 (1 スレッド): 木のノードの区切り (今の `LCGBANK` の呼び口) で、木・LCG の探索・RUINLM・木の中の大近傍探索 (ALNS-CP のサブ MIP) から選ぶ
//! ([`super::solver::Solver::gap_tick`])。`LCGBANK` の取り分と大近傍探索の時間の割合の代わりになる。
//!
//! - 成果: 1 切れの前後の g の縮み (0〜1)。暫定解がない間は g = ∞ で、最初の解は成果 1、閉じたら (g = 0) 前の g (∞ なら 1)。
//! - 事前: 重み 1 切れ分の Beta(m, 1 − m)。証明の側の平均 m = (全部の腕の成果の和 + min(今の g, 1)) / (全部の切れの数 + 1)、解の側は
//!   楽観の項なしの (全部の腕の成果の和) / (全部の切れの数 + 1) (楽観を両側に置くと、beasleyC3 1T で成果 0 の解の側の腕が切れの 2〜4 割を
//!   取った)。証明の側の m は、成果の大きさ
//!   (1 切れの g の縮みは小さい) に合わせた経験の平均に、まだ閉じていない g を 1 切れ分の楽観として足したもの (突然閉じる型の証明の側の腕も
//!   0 に張り付かない。切れが増えると楽観は薄まる)。腕ごとに θ ~ Beta(m + 成果の和, 1 − m + 回数 − 成果の和) を引き、θ ÷ (1 切れの手間の
//!   平均) の最大を選ぶ。まだ一度も回していない腕を先に (木は最後)。
//!   (始めの形の Beta(2, 1) は、1 切れの成果 (0.001 ほど) に比べて重すぎ、beasleyC3 1T で成果 0 の腕にも時間がほぼ等分に配られた)
//! - 割り引き: 全部の腕で、成果を積んだ時の g に比べて今の g が小さくなった比で、それまでの成果を軽くする (新しい暫定解で g が縮めば
//!   解の側も同じに軽くなる)。率・閾値は置かない。
//! - 帰属: 1 切れの間の g の縮みはその切れの腕のもの (木・LCG が出した解も木・LCG の成果)。木の切れは、g の縮みと、開いたノードの重み
//!   (Σ 0.5^深さ) が減った割合 × 前の g の大きい方 (下界は最後にまとめて上がるので、閉じた探索空間の割合で見積もる)。
//! - 木の切れの長さ: ほかの腕の 1 切れの手間の平均 (まだなければ、木に入るまでの手間を腕の数で等分した量)。
use super::hybrid::ArmStats;

/// `ENOMOTO_MIP_GAPALLOC` (既定は切)
pub(crate) fn on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_GAPALLOC").is_some_and(|v| v != "0" && v != "off"))
}

pub(crate) const G_TREE: usize = 0;
pub(crate) const G_LCG: usize = 1;
pub(crate) const G_RUIN: usize = 2;
pub(crate) const G_LNS: usize = 3;
/// 改善の役の LCG (HEAD5 の依頼、CPSATGAP の見立て): 打ち切り値 (暫定解) の下で、phase を毎回暫定解に置き直して回す (暫定解の周り)
pub(crate) const G_LCGI: usize = 4;
pub(crate) const N: usize = 5;
const NAMES: [&str; N] = ["tree", "LCG", "RUINLM", "LNS", "LCG-improve"];
/// 証明の側か
const PROOF: [bool; N] = [true, true, false, false, false];

/// ギャップ (暫定解がない・下界が有限でないなら +∞)
pub(crate) fn gap(z: Option<f64>, lb: f64) -> f64 {
    super::hybrid::rel_gap01_opt(z, lb).unwrap_or(f64::INFINITY)
}

pub(crate) struct GapAlloc {
    st: [ArmStats; N],
    ticks: [f64; N],
    /// 証明の側: 成果を最後に積み直した時の g
    g_at: [f64; N],
    rng: u64,
    /// 今の切れ: (腕, 始めの手間, 始めの g, 始めの開いたノードの重み)
    pub cur: Option<(usize, f64, f64, f64)>,
    /// 大近傍探索の腕を選んだ (次のノードの大近傍探索の呼び口で 1 回回す)
    pub lns_grant: bool,
    /// 見込みを戻した時の暫定解の値
    z_seen: Option<f64>,
    /// 木の切れの初めの長さ (手間)
    slice0: f64,
    /// 最後に見た g (事前の楽観に使う)
    g_last: f64,
    /// 通しの記録: 腕ごとの [切れ, 縮めた切れ]、g の縮みの和、手間
    pub n: [[u64; 2]; N],
    pub tgain: [f64; N],
    pub tticks: [f64; N],
}

impl GapAlloc {
    pub(crate) fn new(seed: u64, slice0: f64) -> Self {
        GapAlloc {
            st: Default::default(),
            ticks: [0.0; N],
            g_at: [f64::INFINITY; N],
            rng: seed | 1,
            cur: None,
            lns_grant: false,
            z_seen: None,
            slice0: slice0.max(1.0),
            g_last: f64::INFINITY,
            n: [[0; 2]; N],
            tgain: [0.0; N],
            tticks: [0.0; N],
        }
    }

    /// 木の切れの長さ (手間): 木でない腕の 1 切れの手間の平均
    pub(crate) fn slice(&self) -> f64 {
        let (mut t, mut c) = (0.0, 0u64);
        for k in [G_LCG, G_RUIN, G_LNS, G_LCGI] {
            t += self.tticks[k];
            c += self.n[k][0];
        }
        if c > 0 {
            (t / c as f64).max(1.0)
        } else {
            self.slice0
        }
    }

    /// 割り引き: 証明の側は g の比で軽くし、解の側は新しい暫定解で事前に戻す
    pub(crate) fn refresh(&mut self, g: f64, z: Option<f64>) {
        self.g_last = g;
        // 全部の腕で同じ割り引き: g が小さくなった比で、それまでの成果を軽くする (成果は g の縮みの絶対量なので、g が小さくなると同じ働きでも
        // 縮みは同じ比で小さくなる)。解の側を新しい暫定解で事前に戻す形は、成果の記録が毎回消えて、1 切れの成果が木の 5 倍ある大近傍探索が
        // ほとんど選ばれなかった (beasleyC3 1T 59 秒、既定 30 秒)
        for k in 0..N {
            if g.is_finite() && self.g_at[k].is_finite() && g < self.g_at[k] && self.g_at[k] > 0.0 {
                let f = g / self.g_at[k];
                self.st[k].hits *= f;
            }
            if g.is_finite() {
                self.g_at[k] = g;
            }
        }
        self.z_seen = z;
    }

    /// 使える腕 (`ok`) から 1 つ選ぶ
    pub(crate) fn pick(&mut self, ok: &[bool; N]) -> usize {
        // まだ一度も回していない腕を先に (見込みを戻した後は事前から引くだけ。戻すたびに試し直すと、暫定解の多い問題 (timtab1 1T) で
        // 解の側の腕に切れが回りすぎた)
        for k in [G_LCG, G_RUIN, G_LNS, G_LCGI, G_TREE] {
            if ok[k] && self.n[k][0] == 0 {
                return k;
            }
        }
        let (mut tt, mut tn) = (0.0, 0.0);
        for k in 0..N {
            if ok[k] {
                tt += self.ticks[k];
                tn += self.st[k].n;
            }
        }
        let mean = if tn > 0.0 { tt / tn } else { 1.0 };
        let hs: f64 = (0..N).filter(|&k| ok[k]).map(|k| self.st[k].hits).sum();
        // 解の側は経験の平均だけ、証明の側は (突然閉じる型があるので) まだ閉じていない g を 1 切れ分の楽観として足す
        let m_sol = (hs / (tn + 1.0)).clamp(1e-12, 1.0 - 1e-12);
        let m_proof = ((hs + self.g_last.min(1.0)) / (tn + 1.0)).clamp(1e-12, 1.0 - 1e-12);
        let mut best = (G_TREE, f64::NEG_INFINITY);
        for k in 0..N {
            if !ok[k] {
                continue;
            }
            let m = if PROOF[k] { m_proof } else { m_sol };
            let a = m + self.st[k].hits;
            let b = (1.0 - m) + (self.st[k].n - self.st[k].hits).max(0.0);
            let x = gamma(a, &mut self.rng);
            let y = gamma(b, &mut self.rng);
            let th = if x + y > 0.0 { x / (x + y) } else { 0.0 };
            let per = ((self.ticks[k] + mean) / (self.st[k].n + 1.0)).max(1.0);
            let sc = th / per;
            if sc > best.1 {
                best = (k, sc);
            }
        }
        best.0
    }

    /// 腕 `k` の 1 切れ: 前の g `g0`、後の g `g1`、手間 `tk`。`w` は木の切れの (前, 後) の開いたノードの重み (木だけ)
    pub(crate) fn note(&mut self, k: usize, g0: f64, g1: f64, tk: f64, w: Option<(f64, f64)>) {
        let r = if !g0.is_finite() {
            if g1.is_finite() {
                1.0
            } else {
                0.0
            }
        } else if g1.is_finite() {
            (g0 - g1).clamp(0.0, 1.0)
        } else {
            0.0
        };
        // 木: 下界は最後にまとめて上がることが多く、g の縮みでは木の働きがほとんど見えない (beasleyC3・timtab1 1T で、木の切れの成果が
        // 大近傍探索の 1/5 に見えた)。残りの探索空間 (開いたノードの重み) を閉じた割合 × 前の g を、g の縮みの見積もりとして使う (大きい方)
        let r = match w {
            Some((w0, w1)) if g0.is_finite() && w0 > 0.0 && w1 < w0 => r.max((g0.min(1.0) * (w0 - w1) / w0).clamp(0.0, 1.0)),
            _ => r,
        };
        self.st[k].n += 1.0;
        self.st[k].hits += r;
        self.ticks[k] += tk.max(1.0);
        self.n[k][0] += 1;
        self.n[k][1] += u64::from(r > 0.0);
        self.tgain[k] += r;
        self.tticks[k] += tk.max(0.0);
    }

    pub(crate) fn line(&self) -> String {
        let s: Vec<String> = (0..N).map(|k| format!("{} {}/{} gain {:.4} ticks {:.3e}", NAMES[k], self.n[k][1], self.n[k][0], self.tgain[k], self.tticks[k])).collect();
        format!("{}; tree slice {:.3e}", s.join(", "), self.slice())
    }
}

fn unif(s: &mut u64) -> f64 {
    *s ^= *s << 13;
    *s ^= *s >> 7;
    *s ^= *s << 17;
    ((*s >> 11) as f64 + 0.5) / (1u64 << 53) as f64
}

/// Gamma(k, 1) (Marsaglia–Tsang。k < 1 は Gamma(k + 1) × U^(1/k))
fn gamma(k: f64, s: &mut u64) -> f64 {
    if k <= 0.0 {
        return 0.0;
    }
    if k < 1.0 {
        let u = unif(s);
        return gamma(k + 1.0, s) * u.powf(1.0 / k);
    }
    let d = k - 1.0 / 3.0;
    let c = 1.0 / (9.0 * d).sqrt();
    loop {
        let (u1, u2) = (unif(s), unif(s));
        let x = (-2.0 * u1.ln()).sqrt() * (std::f64::consts::TAU * u2).cos();
        let v = 1.0 + c * x;
        if v <= 0.0 {
            continue;
        }
        let v = v * v * v;
        let u = unif(s);
        if u.ln() < 0.5 * x * x + d - d * v + d * v.ln() {
            return d * v;
        }
    }
}
