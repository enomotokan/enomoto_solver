//! 試作 `ENOMOTO_MIP_LCGLPARM` (既定は切。HEAD5 経由の利用者の案、analysis/lcglparm_20261213):
//! 木と並行して走る LCG (4T の LCGTHREAD の専用のスレッド・入れ替わりのスレッド、1T の LCGBANK の切れ) を、
//! 「途中の段で LP を解く形」と「LP なしの形 (伝播と衝突だけ、今の形)」の 2 つの腕から、区切りごとに成果 ÷ 手間の Thompson 抽出で選ぶ。
//!
//! - 腕 0 = LP なし (今の形)。腕 1 = 途中の段の LP: 決定が 1 つ以上あり伝播が矛盾なく終わった定義域で LP を解き、実行不能なら
//!   Farkas の射線から、打ち切り値以上なら双対値から証明の行を作って返す ([`super::lcg::Host::node_lp`]。試作 `PRELCG` の `M` と同じ形。
//!   ただし `M` の「LP の手の成果 ÷ 手間が探索の手以上の間だけ」「回の手間の半分まで」の止めは置かず、腕を引いた区切りは毎ノードで解く)。
//! - 葉 (整数列が全部決まった定義域) の LP は、連続列のある問題で正しさのために、どちらの腕でも今のまま (LCGTHREAD の `f`・`LCGF`)。
//!   2 腕の差が出るのは途中の段の LP の有無だけなので、0-1 だけの問題 (chromaticindex・bnatt など) でも差が出る。
//! - 探索役は 1 つのまま。学んだ節はどちらの腕でも大域的に正しい (証明の行は問題の行の足し合わせ) ので、そのまま持ち越す。
//! - 成果は LCGTHREAD の `g`・`u` の物差し (学んだ節の除いた割合の和集合の見積りの増分、閉じたら残り全部。[`super::lcgthread::GainW`])。
//!   4T の既定 (`efizow`) は `g`・`u` を使わないが、この選びはいつもこの物差しで測る。手間はこのスレッドの手間の時計
//!   ([`crate::ticks::total`]、LP の手間を含む)。事前は 2 腕で同じ ([`super::gapalloc::ShareAlloc`] の事前)。
//! - 新しい決め打ちの閾値は置かない。選びは区切りの頭で、種を決めた乱数で引く (同じ道筋なら同じ選び)。
//! - 区切りは今のまま: 4T は LCG のスレッドの普通の探索の 1 区切り (`solve_under` の 1 回。依頼・仮定つきの回は数えず LP なし)、
//!   1T は LCGBANK の 1 回の中の `run1` の 1 回。
use super::domain::Domain;
use super::lcg::{Leaf, Out};
use super::lp::{LpStatus, SolveLimits};
use super::problem::MipProblem;
use crate::simplex::mip_lp::TwoStageLp;
use std::time::Instant;

/// 使うか (`ENOMOTO_MIP_LCGLPARM` が空でなく `0`・`off` でない)
pub(crate) fn on() -> bool {
    use std::sync::OnceLock;
    static V: OnceLock<bool> = OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_LCGLPARM").is_some_and(|v| !v.is_empty() && v != "0" && v != "off"))
}

/// 腕の名前 (記録用)
const NAMES: [&str; 2] = ["nolp", "lp"];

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

    /// 区切りの頭: 腕を選ぶ (`true` なら途中の段の LP を使う)。割り引きはしない
    pub(crate) fn begin(&mut self) -> bool {
        self.cur = self.ga.pick(&[true, true], f64::INFINITY);
        self.tk0 = crate::ticks::total();
        self.cur == 1
    }

    /// 区切りの終わり: 学んだ節 (木へ出す節) の成果と、閉じたなら残り全部を、選んだ腕に記す
    pub(crate) fn end(&mut self, p: &MipProblem, out: &Out, closed: bool) {
        let mut g: f64 = out.learned.iter().chain(out.learned_img.iter()).map(|c| self.gw.weight(p, c)).sum();
        if closed {
            g += self.gw.close();
            self.closed_by = Some(self.cur);
        }
        let tk = (crate::ticks::total() - self.tk0).max(1.0);
        let i = self.cur;
        self.n[i] += 1;
        self.gain[i] += g;
        self.ticks[i] += tk;
        self.ga.note(i, g, tk);
    }

    /// 記録の 1 行 (JSON)。`lp` は途中の段の LP の数え ([`NodeLp::st`]) と手間
    pub(crate) fn line(&self, who: &str, lp: &NodeLp) -> String {
        let arms: Vec<String> = (0..2).map(|i| format!("\"{}\": {{\"n\": {}, \"gain\": {:.6e}, \"ticks\": {:.6e}}}", NAMES[i], self.n[i], self.gain[i], self.ticks[i])).collect();
        format!(
            "LCGLPARM: {{\"who\": \"{who}\", {}, \"closed_by\": {}, \"node_lp\": {{\"calls\": {}, \"proofs\": {}, \"noproof\": {}, \"below\": {}, \"other\": {}, \"ticks\": {:.6e}}}}}",
            arms.join(", "),
            self.closed_by.map_or("null".to_string(), |i| format!("\"{}\"", NAMES[i])),
            lp.st[0], lp.st[1], lp.st[2], lp.st[3], lp.st[4], lp.tk
        )
    }
}

/// 途中の段の LP ([`super::lcg::Host::node_lp`]) の状態。LP そのものは呼び手が持つ (4T は葉の LP と同じ置き場を使う)
#[derive(Default)]
pub(crate) struct NodeLp {
    /// この区切りで解くか (腕 1)
    pub on: bool,
    /// この区切りの手間の終わり ([`crate::ticks::total`] の値)。LP はここまでの残りの手間で止める
    pub tick_end: f64,
    /// [呼んだ, 証明の行あり, 証明が作れない, 打ち切り値未満の最適, ほか (手間切れなど)]
    pub st: [u64; 5],
    /// LP に使った手間
    pub tk: f64,
}

impl NodeLp {
    /// 定義域 `d` で LP を解く (打ち切り値 `lim` は定数項を除いた目的の上界)。実行不能・打ち切り以上で証明の行が作れれば
    /// `Infeasible(Some)`、ほかは `Unknown` (探索役は何もせず先へ進む)
    pub(crate) fn run(&mut self, slot: &mut Option<TwoStageLp>, p: &MipProblem, d: &Domain, lim: f64, deadline: Option<Instant>) -> Leaf {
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
        let lp = slot.get_or_insert_with(|| {
            crate::ticks::add(crate::ticks::LP, (p.nnz + p.n + p.m) as u64);
            TwoStageLp::new(&p.col_lo, &p.col_up, &p.cost, &p.rows, &p.row_lo, &p.row_up)
        });
        self.st[0] += 1;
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
