//! 試作 `ENOMOTO_MIP_LCGLPARM` (既定は切。HEAD5 経由の利用者の案、analysis/lcglparm_20261213):
//! 木と並行して走る LCG (4T の LCGTHREAD の専用のスレッド・入れ替わりのスレッド、1T の LCGBANK の切れ) を、
//! 「途中の段で LP を解く形」と「LP なしの形 (伝播と衝突だけ、今の形)」の 2 つの腕から、区切りごとに成果 ÷ 手間の Thompson 抽出で選ぶ。
//!
//! 値の文字 (空・`0`・`off` で切):
//! - (いつも) 腕 0 = LP なし (今の形)。腕 1 = 途中の段の LP: 決定が 1 つ以上あり伝播が矛盾なく終わったノード (次の決定の前) で LP を解き、
//!   実行不能なら Farkas の射線から、打ち切り値以上なら双対値から証明の行を作って返す ([`super::lcg::Host::node_lp`]。試作 `PRELCG` の `M`
//!   と同じ証明の作り)。どの深さで解くかの規則は「決定が 1 つ以上ある全部のノード」(`1` の形) か、下の `g` の間引き。
//! - `g` (HEAD5 経由の利用者の依頼、README の 5 節): 腕 1 の区切りの中で、ノードごとに LP の手と探索の手の成果 ÷ 手間を比べ、
//!   LP の率 ~ Gamma(LP の証明の数 + 1) / LP の手間 を、探索の率 ~ Gamma(探索の矛盾の数 + 1) / 探索の手間 と引き比べ (Thompson 抽出、
//!   種を決めた乱数)、LP の率が大きいノードだけ LP を解く (`M` の (成果 + 1) ÷ 手間 の比べを引く形にしたもの。`M` の「回の手間の半分まで」の
//!   上限は置かない)。数えはこの探索役の全部の区切り (両方の腕) の通し: LP の手間・証明は腕 1 の LP の分、探索の手間は LCG の手間から LP の手間を
//!   引いたもの、探索の矛盾は探索役の矛盾の数から LP の証明の数を引いたもの。
//! - 葉 (整数列が全部決まった定義域) の LP は、連続列のある問題で正しさのために、どちらの腕でも今のまま (LCGTHREAD の `f`・`LCGF`)。
//! - 探索役は 1 つのまま。学んだ節はどちらの腕でも大域的に正しい (証明の行は問題の行の足し合わせ) ので、そのまま持ち越す。
//! - 成果は LCGTHREAD の `g`・`u` の物差し (学んだ節の除いた割合の和集合の見積りの増分、閉じたら残り全部。[`super::lcgthread::GainW`])。
//!   手間はこのスレッドの手間の時計 ([`crate::ticks::total`]、LP の手間を含む)。事前は 2 腕で同じ ([`super::gapalloc::ShareAlloc`] の事前)。
//! - 新しい決め打ちの閾値は置かない。選びは区切りの頭で、種を決めた乱数で引く (同じ道筋なら同じ選び)。
//! - 区切りは今のまま: 4T は LCG のスレッドの普通の探索の 1 区切り (`solve_under` の 1 回。依頼・仮定つきの回は数えず LP なし)、
//!   1T は LCGBANK の 1 回の中の `run1` の 1 回。
//! - 数え (解き方は変えない): 途中の LP の深さ (決定の数) ごとの回数・切れた数、ノードの数と葉の LP の数 (腕ごと)、
//!   途中の LP の証明から学んだ節が木で矛盾・締めに使われた数 ([`note_lp_clause`]・[`is_lp_clause`]、木の衝突の溜めの印)。
use super::conflict_pool::Lit;
use super::domain::Domain;
use super::lcg::{Leaf, Out};
use super::lp::{LpStatus, SolveLimits};
use super::problem::MipProblem;
use crate::simplex::mip_lp::TwoStageLp;
use std::cell::Cell;
use crate::fixhash::HashSet;
use std::sync::{Mutex, OnceLock};
use std::time::Instant;

fn val() -> &'static str {
    static V: OnceLock<String> = OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_LCGLPARM").filter(|v| !v.is_empty() && *v != "0" && *v != "off").map(|v| v.to_string()).unwrap_or_default())
}

/// 使うか (`ENOMOTO_MIP_LCGLPARM` が空でなく `0`・`off` でない)
pub(crate) fn on() -> bool {
    !val().is_empty()
}

/// 値に文字 `c` があるか
pub(crate) fn has(c: char) -> bool {
    on() && val().contains(c)
}

thread_local! {
    /// 探索役が [`super::lcg::Host::node_lp`] を呼ぶ直前に置く決定の数 (深さ)
    static DEPTH: Cell<usize> = const { Cell::new(0) };
}

/// 探索役から: 次の `node_lp` の呼び出しの深さ (決定の数)
pub(crate) fn set_depth(k: usize) {
    DEPTH.with(|c| c.set(k));
}

/// 途中の LP の証明から学んだ節 (文字を並べたもののハッシュ)。木の衝突の溜めが足すときに引いて印を付ける (数えるだけ)
fn lp_clauses() -> &'static Mutex<HashSet<u64>> {
    static S: OnceLock<Mutex<HashSet<u64>>> = OnceLock::new();
    S.get_or_init(Default::default)
}

fn clause_hash(c: &[Lit]) -> u64 {
    use std::hash::{Hash, Hasher};
    let mut ks: Vec<(usize, bool, u64)> = c.iter().map(|&(j, u, v)| (j, u, v.to_bits())).collect();
    ks.sort_unstable();
    ks.dedup();
    let mut h = std::collections::hash_map::DefaultHasher::new();
    ks.hash(&mut h);
    h.finish()
}

/// 探索役から: 途中の LP の証明から学んだ節を覚える
pub(crate) fn note_lp_clause(c: &[Lit]) {
    lp_clauses().lock().unwrap().insert(clause_hash(c));
}

/// 木の衝突の溜めから: 足す節が途中の LP の証明から学んだ節か (木が文字を落とした・締めた節は別の節として数えない)
pub(crate) fn is_lp_clause(c: &[Lit]) -> bool {
    on() && lp_clauses().lock().unwrap().contains(&clause_hash(c))
}

/// 腕の名前 (記録用)
const NAMES: [&str; 2] = ["nolp", "lp"];

/// 深さの区分の数 (区分 k は決定の数が [2^k, 2^(k+1)))
const NB: usize = 16;

fn bucket(k: usize) -> usize {
    (usize::BITS - k.max(1).leading_zeros() - 1).min(NB as u32 - 1) as usize
}

/// 2 腕の選びと、腕ごとの勘定 (選ばれた回数・成果・手間)
pub(crate) struct Arm {
    ga: super::gapalloc::ShareAlloc,
    gw: super::lcgthread::GainW,
    cur: usize,
    tk0: f64,
    /// 腕ごとの選ばれた回数・成果の和・手間の和
    pub n: [u64; 2],
    pub gain: [f64; 2],
    pub ticks: [f64; 2],
    /// 閉じた区切りの腕 (なければ None)
    pub closed_by: Option<usize>,
}

impl Arm {
    pub(crate) fn new(p: &MipProblem, seed: u64) -> Self {
        Arm { ga: super::gapalloc::ShareAlloc::new(2, seed), gw: super::lcgthread::GainW::new_union(p), cur: 0, tk0: 0.0, n: [0; 2], gain: [0.0; 2], ticks: [0.0; 2], closed_by: None }
    }

    /// 区切りの頭: 腕を選び、途中の LP の状態 `nl` に置く (LP はこの区切りの手間の予算 `budget` の中で解く)。割り引きはしない
    pub(crate) fn begin(&mut self, nl: &mut NodeLp, budget: f64) {
        self.cur = self.ga.pick(&[true, true], f64::INFINITY);
        self.tk0 = crate::ticks::total();
        nl.on = self.cur == 1;
        nl.arm = self.cur;
        nl.in_seg = true;
        nl.tick_end = self.tk0 + budget;
        nl.seg_t0 = self.tk0;
    }

    /// 区切りの終わり: 学んだ節 (木へ出す節) の成果と、閉じたなら残り全部を、選んだ腕に記す
    pub(crate) fn end(&mut self, nl: &mut NodeLp, p: &MipProblem, out: &Out, closed: bool) {
        nl.on = false;
        nl.in_seg = false;
        let mut g: f64 = out.learned.iter().chain(out.learned_img.iter()).map(|c| self.gw.weight(p, c)).sum();
        if closed {
            g += self.gw.close();
            self.closed_by = Some(self.cur);
        }
        let tk = (crate::ticks::total() - self.tk0).max(1.0);
        nl.lcg_tk += tk;
        let i = self.cur;
        self.n[i] += 1;
        self.gain[i] += g;
        self.ticks[i] += tk;
        self.ga.note(i, g, tk);
    }

    /// 記録の 1 行 (JSON)。`lp` は途中の LP の数え ([`NodeLp`]) と手間
    pub(crate) fn line(&self, who: &str, lp: &NodeLp) -> String {
        let arms: Vec<String> = (0..2).map(|i| format!("\"{}\": {{\"n\": {}, \"gain\": {:.6e}, \"ticks\": {:.6e}, \"nodes\": {}, \"leaves\": {}}}", NAMES[i], self.n[i], self.gain[i], self.ticks[i], lp.nodes[i], lp.leaves[i])).collect();
        let hist = |v: &[u64; NB]| v.iter().map(|x| x.to_string()).collect::<Vec<_>>().join(", ");
        format!(
            "LCGLPARM: {{\"who\": \"{who}\", {}, \"closed_by\": {}, \"node_lp\": {{\"calls\": {}, \"proofs\": {}, \"noproof\": {}, \"below\": {}, \"other\": {}, \"ticks\": {:.6e}, \"skipped\": {}, \"by_depth\": [{}], \"cut_by_depth\": [{}]}}}}",
            arms.join(", "),
            self.closed_by.map_or("null".to_string(), |i| format!("\"{}\"", NAMES[i])),
            lp.st[0],
            lp.st[1],
            lp.st[2],
            lp.st[3],
            lp.st[4],
            lp.tk,
            lp.skipped,
            hist(&lp.depth),
            hist(&lp.depth_cut)
        )
    }
}

/// 途中の段の LP ([`super::lcg::Host::node_lp`]) の状態。LP そのものは呼び手が持つ (4T は葉の LP と同じ置き場を使う)
#[derive(Default)]
pub(crate) struct NodeLp {
    /// この区切りで解くか (腕 1)
    pub on: bool,
    /// この区切りの腕と、区切りの中か (数え用。区切りの外の呼び出しは数えない)
    pub arm: usize,
    in_seg: bool,
    /// この区切りの手間の終わり ([`crate::ticks::total`] の値)。LP はここまでの残りの手間で止める
    pub tick_end: f64,
    /// [呼んだ, 証明の行あり, 証明が作れない, 打ち切り値未満の最適, ほか (手間切れなど)]
    pub st: [u64; 5],
    /// LP に使った手間
    pub tk: f64,
    /// `g`: 比べで LP を解かなかったノードの数と、比べの乱数の状態 (0 なら始めに種を置く)
    pub skipped: u64,
    rng: u64,
    /// 終わった区切りの LCG の手間の和 (両方の腕) と、今の区切りの始めの手間の時計
    lcg_tk: f64,
    seg_t0: f64,
    /// 深さ (決定の数) の区分ごとの、LP を解いた数と、そのうち証明の行で切れた数
    pub depth: [u64; NB],
    pub depth_cut: [u64; NB],
    /// 腕ごとの、決定が 1 つ以上あるノードの数 (`node_lp` の呼び出し) と、葉の LP の数 ([`Self::leaf`])
    pub nodes: [u64; 2],
    pub leaves: [u64; 2],
}

impl NodeLp {
    /// 葉の LP を 1 回解いた (数えるだけ)
    pub(crate) fn leaf(&mut self) {
        if self.in_seg {
            self.leaves[self.arm] += 1;
        }
    }

    /// 定義域 `d` で LP を解く (打ち切り値 `lim` は定数項を除いた目的の上界、`conflicts` は探索役の矛盾の通しの数)。
    /// 実行不能・打ち切り以上で証明の行が作れれば `Infeasible(Some)`、ほかは `Unknown` (探索役は何もせず先へ進む)
    pub(crate) fn run(&mut self, slot: &mut Option<TwoStageLp>, p: &MipProblem, d: &Domain, lim: f64, deadline: Option<Instant>, conflicts: u64) -> Leaf {
        if self.in_seg {
            self.nodes[self.arm] += 1;
        }
        if !self.on {
            return Leaf::Unknown;
        }
        let now = crate::ticks::total();
        let rest = self.tick_end - now;
        if !(rest > 0.0) {
            return Leaf::Unknown;
        }
        if deadline.is_some_and(|t| Instant::now() >= t) {
            return Leaf::Unknown;
        }
        // `g`: LP の手と探索の手の成果 ÷ 手間を比べる。率は (成果 + 1) を形にした Gamma から引き (Thompson 抽出、種を決めた乱数)、
        // 手間で割る。決めつけの比べ (平均どうし) にすると、最初の 1 回の LP (基底のない始めの LP で重い) で LP の率が低く固まり、
        // 以後は LP を解かず率も直らなかった (misc07 で LP の証明が 2000 本 → 0 本)。最初の 1 回は LP の手間 0 なので解く
        if has('g') && self.st[0] > 0 {
            let lcg = self.lcg_tk + (now - self.seg_t0);
            let search_tk = (lcg - self.tk).max(1.0);
            let search_c = conflicts.saturating_sub(self.st[1]) as f64;
            if self.rng == 0 {
                self.rng = 0x4C50_4741_5445_0001;
            }
            let l_lp = super::gapalloc::ln_gamma_s(self.st[1] as f64 + 1.0, &mut self.rng) - self.tk.max(1.0).ln();
            let l_se = super::gapalloc::ln_gamma_s(search_c + 1.0, &mut self.rng) - search_tk.ln();
            if l_lp < l_se {
                self.skipped += 1;
                return Leaf::Unknown;
            }
        }
        let lp = slot.get_or_insert_with(|| {
            crate::ticks::add(crate::ticks::LP, (p.nnz + p.n + p.m) as u64);
            let mut lp = TwoStageLp::new_arc(&p.col_lo, &p.col_up, &p.cost, p.rows.arc(), &p.row_lo, &p.row_up);
            lp.set_objective_offset(p.offset);
            lp
        });
        self.st[0] += 1;
        let b = bucket(DEPTH.with(|c| c.get()));
        self.depth[b] += 1;
        // 境界を今の定義域に置く (置く手間 = 列の数)
        crate::ticks::add(crate::ticks::LP, p.n as u64);
        for j in 0..p.n {
            lp.set_col_bounds(j, d.lo[j], d.up[j]);
        }
        let st = crate::ticks::with_budget(rest, || lp.solve(&SolveLimits { cutoff: lim, deadline, ..Default::default() }));
        let proof = match st {
            LpStatus::Infeasible => Some(lp.farkas_ray().and_then(|y| {
                let neg: Vec<f64> = y.iter().map(|v| -v).collect();
                super::lcgthread::proof_row(lp, p, &y, false, lim, &d.lo, &d.up).or_else(|| super::lcgthread::proof_row(lp, p, &neg, false, lim, &d.lo, &d.up))
            })),
            LpStatus::ObjectiveBound => Some(super::lcgthread::proof_row(lp, p, &lp.row_duals(), true, lim, &d.lo, &d.up)),
            LpStatus::Optimal if lp.objective() >= lim => Some(super::lcgthread::proof_row(lp, p, &lp.row_duals(), true, lim, &d.lo, &d.up)),
            LpStatus::Optimal => {
                self.st[3] += 1;
                None
            }
            _ => {
                self.st[4] += 1;
                None
            }
        };
        self.tk += (crate::ticks::total() - now).max(0.0);
        match proof {
            Some(Some((c, rhs, tol))) => {
                self.st[1] += 1;
                self.depth_cut[b] += 1;
                // 試作 `ENOMOTO_MIP_LINLEARN`: 学ぶ行を安全側にするため、右辺に数値誤差の見積もりを足す (葉の LP と同じ)
                Leaf::Infeasible(Some((c, if super::linlearn::on() { rhs + tol } else { rhs })))
            }
            Some(None) => {
                self.st[2] += 1;
                Leaf::Unknown
            }
            None => Leaf::Unknown,
        }
    }
}

#[cfg(test)]
mod tests {
    #[test]
    fn bucket_bounds() {
        assert_eq!(super::bucket(1), 0);
        assert_eq!(super::bucket(2), 1);
        assert_eq!(super::bucket(3), 1);
        assert_eq!(super::bucket(4), 2);
        assert_eq!(super::bucket(1 << 30), super::NB - 1);
    }
}
