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

/// `ENOMOTO_MIP_GAPALLOC` の値 (既定は空 = 切)。`1` = 段 1 (木と腕を g の縮みで時分け)、`a` = 取り分の中の腕の選び ([`ShareAlloc`])、
/// `b` = 木の残りの重みの減りで木と腕を時分け、`u` = (a・b の) 改善の成果に、刈れない残りの重み × 縮めた差の割合を足す、
/// `h` = (b の) 1 回の成果を、ギャップの縮みの割合と木の残りの重みの減りの半分ずつにする、
/// `m` = 段 2 の始め (多スレッドの木の段): LCGTHREAD の入れ替わりのスレッドの使い道を、木・LCG の 2 腕の Thompson 抽出で選ぶ
/// ([`super::lcgthread::Shared::account`]、analysis/lcgprimal_20261211 の 17 節)、
/// `l` = (b の) 改善の手の腕に Local-MIP 単独を足す (改善の手を一つの腕の集まりにする段の始め、17 節)、
/// `2` = (b の) 2 段の選び: 上の段で木と改善の集まりを残りの重みで、下の段で改善の腕 (LCG の探索・RUINLM・大近傍探索・改善の役の LCG・
/// Local-MIP・FJLCG の磨き) を相対改善 ÷ 手間で選ぶ (17 節)、
/// `r` = (`2` の) 上の段の改善の集まりの成果に、下の段の相対改善を足す (最初の解は 1 と同じ尺度)、
/// `n` = (`m` と) 段 2 の 2 段の選び: 入れ替わりのスレッドの使い道を、上の段 木 / 改善の集まり、下の段 LCG・Local-MIP・FJLCG の磨きで選ぶ
/// (Local-MIP・磨きは入れ替わりのスレッドが自分で回す、17 節)、
/// `i` = (`mn` と) ノードを取れない木のスレッドが、待たずに下の段の改善の腕 (Local-MIP・磨き) を 1 切れ回す (17 節)
/// `f` = (`b2` と) 下の段に腕 7「前段つき大近傍探索」を足す: 大近傍探索 (腕 3) と同じ 1 回に、FK7C の SUBLCG の前段を付ける
///   (その 1 回だけ `Solver::submip_front` を立てる。暫定解があるときだけ)。木の最初の切れは根の LP 1 回分の手間、2 回目からは直前の 1 回 × 2 ×
///   効率の取り分 (b 系すべて、2026-12-13 の直し)
/// `w` = (`b`・`m` と) 成果を、その時の残りの重み (根 = 1、今までの最小) に対する割合で記す (1 で頭打ち、割り引きなし)。物差しは同じで
///   単位だけ揃える (HEAD5 の了承、17 節)
/// `c` = 腕の選びを、成果を 1 回の平均の成果で数え直した率の事後 Gamma(換算 + k, 回数 + k) (k = 腕の回数の平均) から引く形にする、
/// `d` = 暫定解が良くなった時に、成果 0 の腕を 1 回ずつ試し直す (17 節)、
/// `s` = (`m` と) 4T の木の切れを、1T の直しと同じく直前の木の 1 回 × 2 × 効率の取り分で伸び縮みさせる (最初は LCG の 1 区切りの平均、17 節)
/// `e` = (`b` と) LCG を回す腕 (LCG の探索・RUINLM・改善の役の LCG) の 1 回の成果に、その回に学んだ節の除いた空間 Σ (1/2)^長さ を足す
///   (回の始めの残りの重みで頭打ち。閉じる前の証明の進み。net12・bnatt500 の 1T で LCG の腕が成果 0 のまま縮んだ件、17 節)
fn val() -> &'static str {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_GAPALLOC").filter(|v| *v != "0" && *v != "off").unwrap_or("").to_string())
}

/// 値が文字 `c` を含むか
pub(crate) fn has(c: char) -> bool {
    val().contains(c)
}

/// 段 1 (`1`)
pub(crate) fn on() -> bool {
    has('1')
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

pub(crate) fn unif(s: &mut u64) -> f64 {
    *s ^= *s << 13;
    *s ^= *s >> 7;
    *s ^= *s << 17;
    ((*s >> 11) as f64 + 0.5) / (1u64 << 53) as f64
}

/// ln Gamma(k, 1) の標本 ([`gamma`] の対数。k < 1 の U^(1/k) が 0 に潰れて、腕どうしが同点 (番号の小さい腕の勝ち) にならないように)
pub(crate) fn ln_gamma_s(k: f64, s: &mut u64) -> f64 {
    if k <= 0.0 {
        return f64::NEG_INFINITY;
    }
    if k < 1.0 {
        let u = unif(s);
        return gamma(k + 1.0, s).ln() + u.ln() / k;
    }
    gamma(k, s).ln()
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

/// `a` (HEAD5 経由の利用者の判断 (a)、14 節): 取り分の大きさは今の決め方のまま、取り分の中の腕の選びだけに配分を使う。物差しは (b) の
/// 「木の残りの重みの減り」(根 1、深さ d の開いたノード 2^−d): 1 回の成果 = 暫定解が良くなった瞬間に刈れる開いたノードの重み (改善の前後の
/// 打ち切り値の間に下界がある開いたノード。最初の解はそれに 1 を足す) + 閉じたら残りの重みの全部。費用は手間。
/// 事前は段 1 と同じ重み 1 回分の Beta(m, 1 − m) (m は全部の腕の成果の平均)。割り引きは、残りの重みが減った比で古い成果を軽くする
#[derive(Clone, Debug)]
pub(crate) struct ShareAlloc {
    st: Vec<ArmStats>,
    ticks: Vec<f64>,
    w_at: f64,
    rng: u64,
    pub n: Vec<[u64; 2]>,
    pub tgain: Vec<f64>,
    pub tticks: Vec<f64>,
    /// `w` (試作): 成果を記す時に、残りの重み (`w_at`、今までの最小) に対する割合 r / w にする (1 で頭打ち)。割り引きはしない
    rel: bool,
    /// `d` (試作): 暫定解が良くなった時 ([`Self::reset_zero`]) に、成果 0 の腕を「まだ回していない腕」と同じ扱いに戻した印
    retry: Vec<bool>,
}

impl ShareAlloc {
    pub(crate) fn new(k: usize, seed: u64) -> Self {
        ShareAlloc { st: vec![ArmStats::default(); k], ticks: vec![0.0; k], w_at: f64::INFINITY, rng: seed | 1, n: vec![[0; 2]; k], tgain: vec![0.0; k], tticks: vec![0.0; k], rel: has('w'), retry: vec![false; k] }
    }

    /// 残りの重み `w` で割り引き、使える腕 (`ok`) から 1 つ選ぶ (まだ一度も回していない腕を先に、番号の順)
    pub(crate) fn pick(&mut self, ok: &[bool], w: f64) -> usize {
        // 割り引きは、残りの重みの今までの最小 (`w_at`) を下回った分だけ。本当の残りの重みは減るだけ (枝分かれは重みを保ち、刈りは減らす)
        // なので、見かけの増え (多スレッドで処理中のノードが待ち行列の重みに入らない間) は無視する。前の形は w を毎回そのまま記したので、
        // 減り → 戻り → 減りの揺れのたびに割り引きが重なり、w = 0 (待ち行列が一瞬空) では成果が全部 0 に消えて「成果 0 なら手間の少ない腕」
        // の規則で腕を交互に選んだ (mas74 4T の mn で、成果 0 の改善の腕に入れ替わりのスレッドの手間の半分以上が回った)
        if w.is_finite() && w > 0.0 && w < self.w_at {
            if self.w_at.is_finite() && !self.rel {
                let f = w / self.w_at;
                for a in &mut self.st {
                    a.hits *= f;
                }
            }
            self.w_at = w;
        }
        let k = self.st.len();
        for i in 0..k {
            if ok[i] && self.n[i][0] == 0 {
                return i;
            }
        }
        // `d`: 暫定解が良くなった後、成果 0 の腕を 1 回ずつ試し直す (番号の順)
        for i in 0..k {
            if ok[i] && self.retry[i] {
                self.retry[i] = false;
                return i;
            }
        }
        let (mut tt, mut tn, mut hs) = (0.0, 0.0, 0.0);
        for i in 0..k {
            if ok[i] {
                tt += self.ticks[i];
                tn += self.st[i].n;
                hs += self.st[i].hits;
            }
        }
        let mean = if tn > 0.0 { tt / tn } else { 1.0 };
        // どの腕もまだ成果 0 なら、どの腕の事後も同じ情報しかないので、手間の最も少ない腕を回す (前は事前がほぼ 0 に潰れ、抽いた値が全部 0 の
        // 同点で番号 0 (木) がいつも勝ち、gapb2 の trento1・brazil3 で解の側の腕が 1 回ずつしか回らず、既定では ALNS・LCG が出した改善が出なかった)。
        // 継起の規則 (成果 + 1) / (回数 + 2) で事前を持ち上げる形は、成果 (割り引いた重みの単位、1 切れ 1e-3 ほど) に比べて + 1 が大きすぎ、
        // 成果 0 の腕に timtab1 で手間の 4 割を配った (113 秒、前は 70〜80 秒)
        if hs <= 0.0 {
            let mut best = (0usize, f64::INFINITY);
            for i in 0..k {
                if ok[i] && self.ticks[i] < best.1 {
                    best = (i, self.ticks[i]);
                }
            }
            return best.0;
        }
        // `c` (試作): 成果を「1 回の平均の成果」ḡ = 成果の和 ÷ 回数 を単位に数え直し (単位によらない)、1 回あたりの率の事後
        // Gamma(当たりの換算 + k, 回数 + k) から引いて、1 回の手間 (同じ k で事前を混ぜる) で割る。k = 全部の腕の回数の平均 (事前の平均は
        // 「平均の腕」)。Beta(m + 当たり, …) は成果の単位が小さいと m が潰れ、形の小さい標本がほぼ 0 になって、最初の数回で成果 0 だった腕が
        // 二度と勝てなかった (pk1 4T の木の腕)
        if has('c') {
            let nk = (0..k).filter(|&i| ok[i]).count().max(1) as f64;
            let gbar = hs / tn.max(1.0);
            let kk = tn / nk;
            let mean_t = tt / tn.max(1.0);
            let mut best = (0usize, f64::NEG_INFINITY);
            for i in 0..k {
                if !ok[i] {
                    continue;
                }
                let shape = self.st[i].hits / gbar + kk;
                let rate = self.st[i].n + kk;
                let per = ((self.ticks[i] + mean_t * kk) / (self.st[i].n + kk)).max(1.0);
                let sc = ln_gamma_s(shape, &mut self.rng) - rate.ln() - per.ln();
                if sc > best.1 {
                    best = (i, sc);
                }
            }
            return best.0;
        }
        // 比べは対数で (小さい形の Gamma の標本が 0 に潰れて同点にならないように)
        let m = (hs / (tn + 1.0)).clamp(1e-300, 1.0 - 1e-12);
        let mut best = (0usize, f64::NEG_INFINITY);
        for i in 0..k {
            if !ok[i] {
                continue;
            }
            let a = m + self.st[i].hits;
            let b = (1.0 - m) + (self.st[i].n - self.st[i].hits).max(0.0);
            let lx = ln_gamma_s(a, &mut self.rng);
            let ly = ln_gamma_s(b, &mut self.rng);
            let hi = lx.max(ly);
            let lth = if hi.is_finite() { lx - (hi + ((lx - hi).exp() + (ly - hi).exp()).ln()) } else { f64::NEG_INFINITY };
            let per = ((self.ticks[i] + mean) / (self.st[i].n + 1.0)).max(1.0);
            let sc = lth - per.ln();
            if sc > best.1 {
                best = (i, sc);
            }
        }
        best.0
    }

    /// `d` (試作): 暫定解が良くなった時に呼ぶ。成果 0 (割り引いた成果が 0) の腕を、次の選びで 1 回ずつ試し直す
    pub(crate) fn reset_zero(&mut self) {
        if !has('d') {
            return;
        }
        for i in 0..self.st.len() {
            if self.n[i][0] > 0 && self.st[i].hits <= 0.0 {
                self.retry[i] = true;
            }
        }
    }

    pub(crate) fn note(&mut self, i: usize, r: f64, tk: f64) {
        // `w`: 根 = 1 の絶対の単位の成果は、木が深くなると 1 切れ 1e-7 などになり、事前 m も潰れて Beta の標本が形に支配されて 0 に張り付く
        // (pk1 4T の mn で、最初の 3 切れで成果 0 だった木の腕が二度と選ばれなかった)。その時の残りの重みに対する割合にして単位を揃える
        let r = if self.rel && self.w_at.is_finite() && self.w_at > 0.0 { r / self.w_at } else { r };
        let r = r.clamp(0.0, 1.0);
        self.st[i].n += 1.0;
        self.st[i].hits += r;
        self.ticks[i] += tk.max(1.0);
        self.n[i][0] += 1;
        self.n[i][1] += u64::from(r > 0.0);
        self.tgain[i] += r;
        self.tticks[i] += tk.max(0.0);
    }

    pub(crate) fn line(&self, names: &[&str]) -> String {
        (0..self.st.len()).map(|i| format!("{} {}/{} gain {:.4e} (discounted {:.3e}) ticks {:.3e}", names[i], self.n[i][1], self.n[i][0], self.tgain[i], self.st[i].hits, self.tticks[i])).collect::<Vec<_>>().join(", ")
    }
}

// ---- 配分の口 (14 節の段 3、FK7C・Fd1i との取り決め。2026-12-12。まだ配分からは呼ばない) ----
//
// 近傍の決め方 ([`Neigh`]: RINS・RENS・ALNS の固定・RUINLM の壊し方) と、近傍の解き方 ([`Solve`]: proprepair の伝播 → FJ・Local-MIP、
// LCG → 部分 MIP、LCG → Local-MIP (RUINLM の直し) など) を分ける。配分 (この口の持ち主、EwwjY) が、近傍の決め方と解き方の組を腕として選び、
// LCG の探索役を 1 つ持って腕どうしで持ち回る (解き方には、仮定つきの LCG を回す口 `lcg` だけを渡す。tainted の扱いは口の側で
// [`super::lcgprimal::untaint`] を当ててから返す)。

/// 1 回の入力
#[allow(dead_code)]
pub(crate) struct Ctx<'a> {
    pub p: &'a super::problem::MipProblem,
    /// 今の大域の境界
    pub lo: &'a [f64],
    pub up: &'a [f64],
    /// 暫定解 (目的値は定数項込み、この問題の列の値)。なければ `None`
    pub inc: Option<(f64, &'a [f64])>,
    /// 近傍: 固定・締める (列, 下限, 上限)。[`Neigh::pick`] の結果
    pub fix: &'a [(usize, f64, f64)],
    /// 打ち切り値 (定数項込み。暫定解がなければ +∞)
    pub u: f64,
    /// 手間の予算 (1e9 = 1 秒、`crate::ticks::total` の単位)
    pub work: f64,
    pub seed: u64,
    pub stop: Option<&'a std::sync::atomic::AtomicBool>,
}

/// 1 回の結果
#[allow(dead_code)]
#[derive(Default)]
pub(crate) struct Res {
    /// 見つけた解 (この問題の列の値)。暫定解にするかは配分の側が決める (つなぎの腕の種にも使う)
    pub sol: Option<Vec<f64>>,
    /// 近傍に打ち切り値より良い解はないと示した (探索役が tainted なら立てない)
    pub no_better: bool,
    /// 出どころ「heur」の節 (定数項を除いた打ち切り値の印つき。`conflict_pool::HeurClauses` で木へ)
    pub clauses: Option<super::conflict_pool::HeurClauses>,
    /// 使った手間
    pub ticks: f64,
}

/// 近傍の解き方 (FK7C の SUBLCG の軽い腕・重い腕・つなぎの腕、Fd1i の proprepair、RUINLM の直し方)
#[allow(dead_code)]
pub(crate) trait Solve {
    fn name(&self) -> &'static str;
    /// `lcg` は (仮定, 手間の予算, 伝播だけか) を受けて、配分が持つ探索役で仮定つきの LCG を回す口
    /// (`lcgprimal::UnderRes` を返す。untaint 済み)
    fn solve(&mut self, ctx: &Ctx, lcg: &mut dyn FnMut(&[super::conflict_pool::Lit], f64, bool) -> super::lcgprimal::UnderRes) -> Res;
}

/// 近傍の決め方 (RINS・RENS・ALNS の固定、RUINLM の壊し方)
#[allow(dead_code)]
pub(crate) trait Neigh {
    fn name(&self) -> &'static str;
    /// 固定・締める (列, 下限, 上限) の並び。`lp` は今の LP 解 (あれば)
    fn pick(&mut self, ctx: &Ctx, lp: Option<&[f64]>) -> Vec<(usize, f64, f64)>;
}

// ---- 試作 `ENOMOTO_MIP_ROOTHEUR_ALLOC` (既定は切、analysis/rootheur_20261213): 根のヒューリスティクスの重い腕を空いたコアに配る ----

/// `ENOMOTO_MIP_ROOTHEUR_ALLOC` (既定は切)
pub(crate) fn rootheur_alloc_on() -> bool {
    env_str!("ENOMOTO_MIP_ROOTHEUR_ALLOC").is_some()
}

/// 根のヒューリスティクスの配分 (HEAD5 経由の利用者の承認、2026-12-13 の (B) の形)。
/// - 腕は根のヒューリスティクスの 1 本 1 本。並びは腕ごとの Beta(1 + 成果, 1 + 回数 − 成果) の Thompson で決めるが、根の段ではどの腕も
///   1 回しか引かれず事前も同じなので、同点を既定の並びで破る形がそのまま既定の並びになる (1T の道筋は既定と同じ)。
/// - 4T 以上では、主が順に回していた重い腕 (interior rounding・Feasibility Pump の間のダイビング 3 種) を、空いたコア
///   (min(`free_cores()`, スレッド数 − 1)、`ENOMOTO_MIP_PARHOLD` の `c` の口では区間 `rheur` で数える) に配る。
///   腕を出す所と結果を受け取る所は主の流れの決まった位置 (決定的)。
/// - 「成果に応じて根の段を打ち切る」部分は、木の手間の目盛が決まらないので入れない (机上の試し、analysis/rootheur_20261213 の sim*.py)。
/// この構造体は数えだけを持つ (まとめの行)。
#[derive(Clone, Debug, Default)]
pub(crate) struct RootHeurAlloc {
    /// 主で回した腕の数・成果の和・手間の和 (`crate::ticks::total` の単位)
    pub n: f64,
    pub gain: f64,
    pub ticks: f64,
    /// 手伝いに出した腕の数・そのうち解を受け取って暫定解が良くなった数
    pub sent: usize,
    pub sent_found: usize,
    /// 出していて、まだ受け取っていない手伝いの数 (空きの数え。口を使わないとき)
    pub live: usize,
}

impl RootHeurAlloc {
    /// 回した腕の成果 (0〜1) と手間
    pub(crate) fn note(&mut self, gain: f64, ticks: f64) {
        self.n += 1.0;
        self.gain += gain.clamp(0.0, 1.0);
        self.ticks += ticks.max(0.0);
    }

    /// 今、腕を出せる空きの数: 口 (`PARHOLD` の `c`) を使うなら `free_cores()` (自分の区間はそこで引かれている)、
    /// 使わないならスレッド数 − 1 から出していて受け取っていない数を引く
    pub(crate) fn room(&self, threads: usize) -> usize {
        let t1 = threads.saturating_sub(1);
        if super::fj::root_on() {
            super::fj::free_cores().min(t1)
        } else {
            t1.saturating_sub(self.live)
        }
    }

    pub(crate) fn line(&self) -> String {
        format!(
            "main pulls {} gain {:.4} ticks {:.3e}, sent to helpers {} (improved {})",
            self.n, self.gain, self.ticks, self.sent, self.sent_found
        )
    }
}

// ---- 試作 `ENOMOTO_MIP_SUBMIP_EARLY` (既定は切、analysis/rootheur_20261213): 根のヒューリスティクスの段のサブ MIP を空いたコアに前倒しで出す ----

/// `ENOMOTO_MIP_SUBMIP_EARLY=文字` (既定は切。HEAD5 経由の利用者の承認、2026-12-13): 2 スレッド以上の外側の根で、
/// 別スレッドに出すサブ MIP ([`super::solver::Solver::parallel_submips`]) の出し方を変える。
/// - `a`: 段の始め (丸めなどの安い腕の前) に、根の被約費用・LP face・RENS を、空いているコアの数まで既定の並びで先に出す
///   (主はその間に残りの腕を回す)。出したものは元の位置では回さない。空きがなくなったら残りは元の位置で回す。
/// - `w`: 段の終わりで全部を待つ前に、その後で主が順に回す RINS を、空きがあれば並列のサブ MIP として出し、一緒に待つ
///   (後の RINS は回さない)。
/// - `s`: RENS の SUBFIX のダイブ (`ENOMOTO_MIP_SUBFIX` の `r`) が主のスレッドで順に解いていたサブ MIP を、空きがあれば `p` と同じく
///   並列のサブ MIP として出す (根で実行不能だったときのやり直しは、受け取りの後に主で)。30n20b8 の 4T では主で 5.6 秒解いていた。
/// - `r`: 並列のサブ MIP と ROOTHEUR_ALLOC の手伝いの区間 (空きの数え) を、受け取る所ではなくスレッドの終わりで下ろす
///   (早く終わった手伝いの分のコアを解探しのスレッドがすぐ使える。空きの数が時刻で決まるので、4T の根の流れは決定的でなくなる。
///   HEAD5 の判断 2026-12-14: 空いたコアを埋める方を優先)。1 スレッドでは何もしない。
/// - 空きの数: `ENOMOTO_MIP_PARHOLD` の `c` の口を使うなら `free_cores()` (並列のサブ MIP は区間 `submip` に本数で数える)、
///   使わないなら同時の上限 ([`super::solver::submip_par_limit`]) から走っている本数を引いた数。どちらも同時の上限を超えない
///   (超えると出す所で古いものを待つので、主が止まる)。固定の数は足さない。
/// 前倒しにしたサブ MIP は、早い時点の暫定解 (打ち切り値) で解く。LP 解とカットは段の始めと同じ。
pub(crate) fn submip_early(c: char) -> bool {
    env_str!("ENOMOTO_MIP_SUBMIP_EARLY").is_some_and(|v| v.contains(c))
}
