//! 試作 `ENOMOTO_MIP_FORMUP` (既定は切、記録と証明は analysis/formsrc_20270102): 定式化を強める書き換えの枠。1 つの手を 1 つのファイルに置き、
//! 値の文字 1 つで 1 つの手を入れる (`all` で全部、`0`・`off` で切)。
//!
//! 手には 2 つの型がある。
//! - **足すだけの手**: 元の行からどの整数解も満たすと言える行 [`Row`] を出す。前処理では足さず、外側の根で、カットのループの前
//!   ([`super::separation`] の `formup_front`) に LP 解が破る行だけを LP に足す。根の LP の値が上がらなければ足した行も手間の数えも元に戻す。
//!   LP の上ではカットの行なので、効かなくなれば既存のカットの年齢の規則で外れ、再スタートでも既存のカットの持ち越しで写る
//!   (= 「いらなければ後で外せる」印を別に持たない)。破る行がなければ、問題も道筋も 1 ビットも変わらない
//! - **置き換える手** (行を外す・列を消すもの): 前処理の終わり (縮約の後・構造と対称性の検出の前) の [`presolve_step`] で問題を作り直す
//!
//! 大文字は、足すだけの手の行を前処理の終わりに全部の行として足す比べ用の形 (`K`)。
use super::problem::MipProblem;

mod knap;
mod merge;
mod node;
mod prod;

/// 足す行 `Σ c x ≥ b` (列の昇順)
#[derive(Clone, Debug, PartialEq)]
pub(crate) struct Row {
    pub c: Vec<(usize, f64)>,
    pub b: f64,
}

/// 置き換える手の結果: 外す行の印と、足す行 (列の昇順, 下限, 上限)
pub(crate) struct Edit {
    pub dead: Vec<bool>,
    pub add: Vec<(Vec<(usize, f64)>, f64, f64)>,
}

/// 手間の見張り: 何も見つからないまま使った手間 (見た非零の数) が `cap` を越えたら止める。見つかるたびに数え直すので、見つかり続ける間は続く。
/// `cap` は、根では見つけた行で LP を解き直す手間 (根の LP の手間を非零の数に直したもの)、前処理では問題を 1 回なめる手間 (非零の数)
struct Budget {
    idle: usize,
    cap: usize,
}

impl Budget {
    fn new(cap: usize) -> Self {
        Budget { idle: 0, cap }
    }

    /// 手間 `k` の仕事を始めてよいか (枠を使い切るまでは始めてよい)
    fn spend(&mut self, k: usize) -> bool {
        let ok = self.idle <= self.cap;
        self.idle += k;
        ok
    }

    fn found(&mut self) {
        self.idle = 0;
    }
}

fn val() -> Option<&'static str> {
    env_str!("ENOMOTO_MIP_FORMUP").filter(|v| *v != "0" && *v != "off" && !v.is_empty())
}

/// 手の文字 `c` が入っているか (`all` は小文字の手の全部)
pub(crate) fn has(c: char) -> bool {
    val().is_some_and(|v| if v == "all" { c.is_ascii_lowercase() } else { v.contains(c) })
}

/// 足すだけの手がどれか入っているか
pub(crate) fn soft_on() -> bool {
    has('k') || has('p')
}

/// 足すだけの手の行の元 (問題ごとに 1 回作り、LP 解ごとに [`Soft::violated`] で破れた行を出す)
pub(crate) struct Soft<'a> {
    p: &'a MipProblem,
    cap: usize,
    knap: Option<knap::Data>,
    prod: Option<prod::Data>,
}

impl<'a> Soft<'a> {
    /// どの手の形もなければ `None`。`lp` は根の LP の手間 (ns)
    pub(crate) fn new(p: &'a MipProblem, lp: f64) -> Option<Self> {
        let cap = ((lp / crate::ticks::weight(crate::ticks::LU)) as usize).max(p.nnz);
        let knap = if has('k') { knap::Data::new(p) } else { None };
        let prod = if has('p') { prod::Data::new(p, cap) } else { None };
        (knap.is_some() || prod.is_some()).then_some(Soft { p, cap, knap, prod })
    }

    /// 全部の行 (診断)
    fn all(&self) -> Vec<Row> {
        let mut r = self.knap.as_ref().map_or_else(Vec::new, |k| k.rows(self.p, None, usize::MAX));
        r.extend(self.prod.as_ref().into_iter().flat_map(|d| d.rows(None, usize::MAX)));
        r
    }

    /// LP 解 `x` が破る行
    pub(crate) fn violated(&self, x: &[f64]) -> Vec<Row> {
        let mut r = self.knap.as_ref().map_or_else(Vec::new, |k| k.rows(self.p, Some(x), self.cap));
        r.extend(self.prod.as_ref().into_iter().flat_map(|d| d.rows(Some(x), self.cap)));
        r
    }
}

/// 前処理の終わりの段。何も当たらなければ `prob` をそのまま返す
pub(crate) fn presolve_step(mut prob: MipProblem, verbose: bool) -> MipProblem {
    if has('p') {
        prob = edit(&prob, "p", prod::replace, verbose).unwrap_or(prob);
    }
    if has('K') {
        let f = |p: &MipProblem| {
            let add: Vec<_> = knap::Data::new(p)?.rows(p, None, p.nnz).into_iter().map(|r| (r.c, r.b, f64::INFINITY)).collect();
            (!add.is_empty()).then(|| Edit { dead: vec![false; p.m], add })
        };
        prob = edit(&prob, "K", f, verbose).unwrap_or(prob);
    }
    prob
}

/// 前処理の一番始めの段 (最初の求解だけ)。置き換えた後の形を縮約・集約がさらに減らせる手を置く
pub(crate) fn entry_step(p: &MipProblem, verbose: bool) -> Option<MipProblem> {
    let mut q = None;
    for (c, name, f) in [('p', "p entry", prod::replace as fn(&MipProblem) -> Option<Edit>), ('n', "n", node::run), ('m', "m", merge::run)] {
        if has(c) {
            q = edit(q.as_ref().unwrap_or(p), name, f, verbose).or(q);
        }
    }
    q
}

/// 診断 `ENOMOTO_MIP_FORMUP_CHECK_INPUT`: 読んだままの問題に入っている手をかけ、点 `s` (列の順の値) が足す行・置き換えた問題を破らないかを出す
pub(crate) fn check_input(p: &MipProblem, s: &str) {
    let x: Vec<f64> = s.split_whitespace().filter_map(|v| v.parse().ok()).collect();
    let same = x.len() == p.n;
    let viol = |r: &[(usize, f64)], l: f64, u: f64| {
        let (t, m) = r.iter().fold((0.0, 1.0f64), |(t, m), &(j, a)| (t + a * x[j], m.max((a * x[j]).abs())));
        (l - t).max(t - u) / m.max(if l.is_finite() { l.abs() } else { u.abs() })
    };
    let worst = |q: &MipProblem| (0..q.m).map(|i| viol(&q.rows[i], q.row_lo[i], q.row_up[i])).fold(0.0f64, f64::max);
    let t0 = std::time::Instant::now();
    let q = entry_step(p, true);
    let q1 = presolve_step(q.clone().unwrap_or_else(|| p.clone()), true);
    let t1 = t0.elapsed().as_secs_f64();
    let hard = q.is_some() || q1.m != p.m;
    let soft = Soft::new(&q1, 0.0).map_or_else(Vec::new, |d| d.all());
    let w = if same { soft.iter().map(|r| viol(&r.c, r.b, f64::INFINITY)).fold(0.0f64, f64::max) } else { f64::NAN };
    let (a, b) = if same { (worst(p), worst(&q1)) } else { (f64::NAN, f64::NAN) };
    eprintln!("FORMUP_INPUT: 同じ {same} 元の破れ {a:.1e} 置き換え {hard} 破れ {b:.1e} 足す行 {} 破れ {w:.1e} 秒 {t1:.3} {:.3}", soft.len(), t0.elapsed().as_secs_f64() - t1);
}

fn edit(p: &MipProblem, name: &str, f: impl Fn(&MipProblem) -> Option<Edit>, verbose: bool) -> Option<MipProblem> {
    let t0 = std::time::Instant::now();
    let e = f(p)?;
    let (k, a) = (e.dead.iter().filter(|d| **d).count(), e.add.len());
    let q = rebuild(p, e);
    if verbose {
        eprintln!("MIP: FORMUP {name}: rows {} - {k} + {a}, nonzeros {} -> {} ({:.3}s)", p.m, p.nnz, q.nnz, t0.elapsed().as_secs_f64());
    }
    Some(q)
}

/// 印の行を外し、行 (列の昇順, 下限, 上限) を足した問題 (列と、列の番号で持つ知識は同じ)
fn rebuild(p: &MipProblem, Edit { dead, add }: Edit) -> MipProblem {
    let keep: Vec<usize> = (0..p.m).filter(|&i| !dead[i]).collect();
    let mut rows: Vec<Vec<(usize, f64)>> = keep.iter().map(|&i| p.rows[i].clone()).collect();
    let (mut lo, mut up): (Vec<f64>, Vec<f64>) = (keep.iter().map(|&i| p.row_lo[i]).collect(), keep.iter().map(|&i| p.row_up[i]).collect());
    for (r, l, u) in add {
        rows.push(r);
        lo.push(l);
        up.push(u);
    }
    let mut q = MipProblem::from_rows(p.col_lo.clone(), p.col_up.clone(), p.cost.clone(), p.offset, p.sense_sign, p.is_int.clone(), rows, lo, up);
    q.conflict_edges.clone_from(&p.conflict_edges);
    q.implied_bounds.clone_from(&p.implied_bounds);
    q.col_tags.clone_from(&p.col_tags);
    q.lost_int = p.lost_int;
    q
}
