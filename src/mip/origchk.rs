//! 暫定解を元の問題の空間で確かめる (HIGHSFIX、analysis/highsfix_20261211、利用者の判断 2026-12-11)。
//!
//! 前処理は許容の内で問題を少し緩めることがあり、前処理の後の問題 (木の問題) では違反のない解が、元の問題へ戻すと許容の内でも
//! 丸めでは説明できない量だけ行を破ることがある (fuzz_smallcoef 種 1111: 木の問題で違反 0 の −16.999 が、元の問題では行 1 を
//! 絶対 4.6e-4 破り、元の問題で研磨すると 99981。この解が暫定解として木を刈り、正しい −12.999 を失った)。
//!
//! 外側の求解 (サブ MIP でない) ごとに番号 ([`super::solver::MipParams::chain_id`]) を振り、前処理の段ごとに「その段の前処理前の問題と、
//! 後処理の手順・尺度」を、再スタートで固定列を落とした問題を解くときは「展開 (落とした列を戻す)」を、番号ごとの鎖に積む。
//! 受け取る暫定解は鎖を内側から外側へたどって元の問題の点に戻し ([`to_orig`])、元の問題での違反 (行の尺度で割った相対) が木の問題での違反に
//! 丸めを足した量を越えるときだけ、元の問題で研磨する ([`check`])。研磨して実行可能ならその値で比べ、直らなければ暫定解にしない。
//! 写しが確かでないとき (成分の求解・HNF の置き換え・列の数が合わない・目的値が合わない) は確かめずに受け取る (以前の動き)。
//! 鎖は全体の表に置くので、木を分け合うほかのスレッドからも読める。`ENOMOTO_T_MIP_ORIGCHK=0` で使わない。

use super::problem::MipProblem;
use crate::presolve::scaling::Scaling;
use crate::presolve::PostsolveStep;
use crate::fixhash::HashMap;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Mutex, OnceLock};

/// 鎖の 1 つの環 (外側から内側の順に積む)
#[derive(Clone)]
enum Link {
    /// 前処理の段: その段の前処理前の問題と、後処理の手順・尺度 (前処理しなかった段は `None`)
    Level { p: Arc<MipProblem>, ps: Option<Arc<(Vec<PostsolveStep>, Scaling)>> },
    /// 再スタートで固定列を落とした問題: 落とした問題の列 `k` は外側の列 `keep[k]`、ほかの列は `base` の値
    Expand { base: Arc<Vec<f64>>, keep: Arc<Vec<usize>> },
    /// ここから内側は元の空間へ戻せない (成分の求解・HNF の置き換えなど。理由は診断 `ENOMOTO_DEBUG_FEASABS` で出す)
    Barrier(&'static str),
}

static NEXT_ID: AtomicU64 = AtomicU64::new(1);
/// 求解の番号ごとの、確かめで暫定解にしなかった解の数 ([`rejected`])
fn rejects() -> &'static Mutex<HashMap<u64, u64>> {
    static R: OnceLock<Mutex<HashMap<u64, u64>>> = OnceLock::new();
    R.get_or_init(|| Mutex::new(HashMap::default()))
}

/// 求解 `id` で、確かめで暫定解にしなかった解があったか。木が解なしで終わったとき、前処理の後の問題が元の問題と食い違う
/// (前処理の誤り) とみて、前処理なしで解き直す合図にする (以前は暫定解として受け取り、後処理した解が元の問題で実行不能なので
/// 前処理なしで解き直していた。fuzz_smallcoef 種 28)
pub(crate) fn rejected(id: u64) -> bool {
    id != 0 && rejects().lock().unwrap().get(&id).is_some_and(|&n| n > 0)
}

/// 求解の番号ごとの、期限に間に合わず確かめられないまま暫定解にしなかった点の値の最小 (最小化形)。LP で「直らない」と分かって退けた点と違い、
/// 本当に良い解かもしれない ([`late_min`])
fn lates() -> &'static Mutex<HashMap<u64, f64>> {
    static L: OnceLock<Mutex<HashMap<u64, f64>>> = OnceLock::new();
    L.get_or_init(|| Mutex::new(HashMap::default()))
}

/// 求解 `id` で、確かめる時間がなくて退けた点の値の最小 (なければ `None`、控えは消える)。その点は木に戻らないので、これがある求解は
/// 「最適」・「実行不能」と言えず、下界もこの値を越えられない
pub(crate) fn late_min(id: u64) -> Option<f64> {
    lates().lock().unwrap().remove(&id)
}

fn chains() -> &'static Mutex<HashMap<u64, Vec<Link>>> {
    static C: OnceLock<Mutex<HashMap<u64, Vec<Link>>>> = OnceLock::new();
    C.get_or_init(|| Mutex::new(HashMap::default()))
}

/// 集計: [0] 確かめた解, [1] 元の問題で丸めを越えて破り研磨した解, [2] 研磨して値を取り替えた解, [3] 直らず暫定解にしなかった解,
/// [4] 写しが確かでなく確かめなかった解, [5] 確かめにかかった時間 (ナノ秒)
pub(crate) static STATS: [AtomicU64; 6] = [const { AtomicU64::new(0) }; 6];

/// 戻し方: 外側の問題の点を元の問題の点に戻し、元の問題で実行可能なら (値 (最小化形), 点) を返す
pub(crate) type Lifter = Arc<dyn Fn(&[f64]) -> Option<(f64, Vec<f64>)> + Send + Sync>;

/// 畳み込みの安全網の控え ([`capture_begin`]): 外側の問題の大きさ (列, 行)・戻し方と、戻して一番良い解
struct Capture {
    n: usize,
    m: usize,
    lift: Lifter,
    best: Option<(f64, Vec<f64>)>,
}
static CAPTURE: crate::solve_id::Slots<Option<Capture>> = crate::solve_id::Slots::new(|| None);

/// 畳み込み (`super::fold`) の安全網の控えを始める: これから外側の問題 `q` を解く求解が暫定解として受け取る解を、[`check`] が `q` の点に
/// 戻したときに、`lift` で元の問題に戻して確かめ、戻して一番良いものを 1 つ持つ (`q` と大きさの合う点だけ)。整数の組で畳んだ問題は
/// 元の問題の緩和になりうるので、最後の暫定解を戻すと値が悪くなることがある。途中の解の方が良ければそれを使えるようにする
/// (neos-3083784-nive、analysis/slow_coll_20261219/neos-3083784-nive.md)。戻した値は診断 `MIP-INC` にも出す ([`super::trace_inc_at`])。
/// 戻り値を [`capture_end`] に渡すと一番良い解を受け取り、前の控え (入れ子) を戻す
pub(crate) fn capture_begin(q: &MipProblem, lift: Lifter) -> CaptureToken {
    let prev = CAPTURE.lock().unwrap().replace(Capture { n: q.n, m: q.m, lift, best: None });
    CaptureToken(prev)
}

/// [`capture_begin`] の戻り値 (前の控え)
pub(crate) struct CaptureToken(Option<Capture>);

/// 控えを終えて、戻して一番良い (値, 点) を返す
pub(crate) fn capture_end(tok: CaptureToken) -> Option<(f64, Vec<f64>)> {
    let mut g = CAPTURE.lock().unwrap();
    let cur = std::mem::replace(&mut *g, tok.0);
    cur.and_then(|c| c.best)
}

/// 外側の問題の点 `xo` (問題 `op`) を戻して確かめ、一番良ければ控える (控えていなければ・大きさが合わなければ何もしない)。
/// 戻す LP は錠の外で解く
fn capture_push(op: &MipProblem, xo: &[f64]) {
    let lift = {
        let g = CAPTURE.lock().unwrap();
        match g.as_ref() {
            Some(c) if c.n == op.n && c.m == op.m && xo.len() == op.n => c.lift.clone(),
            _ => return,
        }
    };
    let t = super::run_elapsed();
    let Some((z, x)) = lift(xo) else { return };
    let mut g = CAPTURE.lock().unwrap();
    // 錠を離している間に控えが替わっていれば捨てる
    let Some(c) = g.as_mut().filter(|c| Arc::ptr_eq(&c.lift, &lift)) else { return };
    if c.best.as_ref().is_none_or(|(zb, _)| z < *zb) {
        c.best = Some((z, x));
        drop(g);
        super::trace_inc_at(t, z);
    }
}

pub(crate) fn on() -> bool {
    tunable!("ENOMOTO_T_MIP_ORIGCHK", 1usize, usize) != 0
}

/// 外側の求解の番号を振る (0 は「確かめない」)
pub(crate) fn new_id() -> u64 {
    if on() {
        NEXT_ID.fetch_add(1, Ordering::Relaxed)
    } else {
        0
    }
}

/// 成分に分けて解く子に自分の番号を振るか (`ENOMOTO_T_MIP_ORIGCHK_COMP`、既定 0 = 外側と同じ番号で、子の解は写せないので確かめない)。
/// 振ると、子の鎖の一番外の段が成分の問題 (外側の前処理の後の行) になり、子の前処理が緩めた分を成分の問題で確かめる
/// (analysis/widecoef_20261224 の 17 節)
pub(crate) fn child_on() -> bool {
    tunable!("ENOMOTO_T_MIP_ORIGCHK_COMP", 0usize, usize) != 0
}

/// 成分の子の番号 (並行に走る子の鎖が混ざらないよう、子ごとに振る)
pub(crate) fn child_id(outer: u64) -> u64 {
    if outer != 0 && child_on() { new_id() } else { outer }
}

/// 鎖に環を積み、落ちるときに降ろす。番号 0 (確かめない) なら何もしない
pub(crate) struct Guard(u64);
impl Guard {
    /// 何も積まない
    pub(crate) fn none() -> Guard {
        Guard(0)
    }
}
impl Drop for Guard {
    fn drop(&mut self) {
        if self.0 != 0 {
            let mut c = chains().lock().unwrap();
            if let Some(v) = c.get_mut(&self.0) {
                v.pop();
                if v.is_empty() {
                    c.remove(&self.0);
                }
            }
        }
    }
}
fn push(id: u64, l: Link) -> Guard {
    if id == 0 {
        return Guard(0);
    }
    chains().lock().unwrap().entry(id).or_default().push(l);
    Guard(id)
}

/// 前処理の段を積む (`p` はその段の前処理前の問題)。`block` は写せない理由 (成分の求解・HNF の置き換えなど)。あれば壁を積む
pub(crate) fn push_level(id: u64, p: &MipProblem, ps: Option<(&[PostsolveStep], &Scaling)>, block: Option<&'static str>) -> Guard {
    if id == 0 {
        return Guard(0);
    }
    if let Some(why) = block {
        return push(id, Link::Barrier(why));
    }
    push(id, Link::Level { p: Arc::new(p.clone()), ps: ps.map(|(s, sc)| Arc::new((s.to_vec(), sc.clone()))) })
}

/// 再スタートで固定列を落とした問題の展開を積む
pub(crate) fn push_expand(id: u64, base: &[f64], keep: &[usize]) -> Guard {
    if id == 0 {
        return Guard(0);
    }
    push(id, Link::Expand { base: Arc::new(base.to_vec()), keep: Arc::new(keep.to_vec()) })
}

/// 木の問題の点 `x` を元の問題の点に戻す。戻せなければ `None`
fn to_orig(id: u64, x: &[f64]) -> Option<(Arc<MipProblem>, Vec<f64>)> {
    let chain = chains().lock().unwrap().get(&id)?.clone();
    let mut x = x.to_vec();
    let mut orig: Option<Arc<MipProblem>> = None;
    for l in chain.iter().rev() {
        match l {
            Link::Barrier(_) => return None,
            Link::Level { p, ps } => {
                if let Some(ps) = ps {
                    for step in ps.0.iter().rev() {
                        step.apply(&mut x);
                    }
                    x = crate::presolve::scaling::unscale_x(&ps.1, &x);
                }
                if x.len() != p.n {
                    return None;
                }
                // 解を返すときの後処理と同じく、境界の外に出た列を境界へ切り詰める ([`super::postsolve_clip`])
                if ps.is_some() {
                    super::postsolve_clip(p, &mut x, false);
                }
                orig = Some(p.clone());
            }
            Link::Expand { base, keep } => {
                if x.len() != keep.len() {
                    return None;
                }
                let mut y = base.as_ref().clone();
                for (k, &j) in keep.iter().enumerate() {
                    *y.get_mut(j)? = x[k];
                }
                x = y;
            }
        }
    }
    // 一番外の環は前処理の段 (元の問題) でなければならない
    match chain.first() {
        Some(Link::Level { .. }) => orig.map(|p| (p, x)),
        _ => None,
    }
}

/// 点 `x` の `p` での最大の違反を、行の尺度 `max(|右辺|, Σ|a_j x_j|)` (境界は `max(|境界|, |x_j|)`) で割った相対で
pub(super) fn rel_viol(p: &MipProblem, x: &[f64]) -> f64 {
    let mut v = 0.0f64;
    for j in 0..p.n {
        let d = (p.col_lo[j] - x[j]).max(x[j] - p.col_up[j]);
        if d > 0.0 {
            let sc = p.col_lo[j].abs().max(p.col_up[j].abs()).max(x[j].abs());
            v = v.max(if sc > 0.0 && sc.is_finite() { d / sc } else { d });
        }
    }
    for i in 0..p.m {
        let (mut a, mut mag) = (0.0f64, 0.0f64);
        for &(j, c) in &p.rows[i] {
            a += c * x[j];
            mag += (c * x[j]).abs();
        }
        let d = (p.row_lo[i] - a).max(a - p.row_up[i]);
        if d > 0.0 {
            let sc = mag.max(if p.row_lo[i].is_finite() { p.row_lo[i].abs() } else { 0.0 }).max(if p.row_up[i].is_finite() { p.row_up[i].abs() } else { 0.0 });
            v = v.max(if sc > 0.0 { d / sc } else { d });
        }
    }
    v
}

/// 求解の番号ごとの、元の問題で破れが丸めの内と確かめた一番良い解 (最小化形の値, 点)。返す直前の守り ([`take_best`]) に使う
fn best() -> &'static Mutex<HashMap<u64, (f64, Vec<f64>)>> {
    static B: OnceLock<Mutex<HashMap<u64, (f64, Vec<f64>)>>> = OnceLock::new();
    B.get_or_init(|| Mutex::new(HashMap::default()))
}

/// 元の問題 `op` の点 `xo` (値 `z`) を、今までで一番良く、列の境界と整数を厳密に守り、行の破れが丸めの幅 `8ε Σ|a x|` の内なら控える。
/// 許容の内でも丸めを越えて破る点は、許容を使って良く見えているだけかもしれない (種 1111 の −16.999) ので控えない
pub(super) fn keep_best(id: u64, op: &MipProblem, xo: &[f64], z: f64) {
    if best().lock().unwrap().get(&id).is_some_and(|b| z >= b.0) {
        return;
    }
    let cols = (0..op.n).all(|j| xo[j] >= op.col_lo[j] && xo[j] <= op.col_up[j] && (!op.is_int[j] || xo[j] == xo[j].round()));
    if !cols || abs_viol(op, xo).1 > 0.0 {
        return;
    }
    let mut b = best().lock().unwrap();
    if b.get(&id).is_none_or(|b| z < b.0) {
        b.insert(id, (z, xo.to_vec()));
    }
}

/// 求解の番号ごとの、受け取りの場で元の問題で研磨して値を直した (`Raised`) 解の、元の問題の点 (最小化形の値, 点)。`Raised` は値だけを直し、
/// 暫定解の点は木の問題の点のまま持つので、返す解の点と値が別の解のものになりうる (前処理なしの解き直しの根の FJ の点。返す点が右辺の大きい行を
/// 絶対 4.95e-6 破り、最後の確かめで落ちて「結論なし」。scripts/lp_fuzz_wide.py の MIP の種 9064360、analysis/midfuzz_20261225/wide_9000000_JJTM.md)。
/// 返す所 ([`take_raised`]) で、値の合う研磨した点に替える。控えは求解ごとに値の良い順に [`RAISED_KEEP`] 個まで
fn raised() -> &'static Mutex<HashMap<u64, Vec<(f64, Vec<f64>)>>> {
    static R: OnceLock<Mutex<HashMap<u64, Vec<(f64, Vec<f64>)>>>> = OnceLock::new();
    R.get_or_init(|| Mutex::new(HashMap::default()))
}

/// 求解ごとに控える研磨した点の数
const RAISED_KEEP: usize = 8;

/// `ENOMOTO_T_MIP_ORIGCHK_PAIR` (既定 1、0 で前の形): 研磨した点を控えて、返す所で値の合う点に替えるか
pub(crate) fn pair_on() -> bool {
    tunable!("ENOMOTO_T_MIP_ORIGCHK_PAIR", 1usize, usize) != 0
}

/// `Raised` で返す値 `z` の研磨した点 `xo` (元の問題で `is_feasible(FEASTOL)` を通るもの) を控える
fn keep_raised(id: u64, z: f64, xo: &[f64]) {
    if !pair_on() {
        return;
    }
    let mut m = raised().lock().unwrap();
    let v = m.entry(id).or_default();
    if v.iter().any(|(zr, _)| (zr - z).abs() <= 1e-12 * z.abs().max(1.0)) {
        return;
    }
    v.push((z, xo.to_vec()));
    v.sort_by(|a, b| a.0.total_cmp(&b.0));
    v.truncate(RAISED_KEEP);
}

/// 求解 `id` の研磨した点のうち、値が `z` に合う (相対 1e-9) ものを取り出す。控えは全部消える
pub(crate) fn take_raised(id: u64, z: f64) -> Option<Vec<f64>> {
    let v = raised().lock().unwrap().remove(&id)?;
    v.into_iter().find(|(zr, _)| (zr - z).abs() <= 1e-9 * z.abs().max(1.0)).map(|(_, x)| x)
}

/// 求解 `id` で控えた一番良い解を取り出す (控えは消える)
pub(crate) fn take_best(id: u64) -> Option<(f64, Vec<f64>)> {
    best().lock().unwrap().remove(&id)
}

/// 求解 `id` の控え (一番良い解・拒んだ数) を捨てる (内側の別の問題の求解が終わったとき)
pub(crate) fn forget(id: u64) {
    best().lock().unwrap().remove(&id);
    rejects().lock().unwrap().remove(&id);
    raised().lock().unwrap().remove(&id);
    lates().lock().unwrap().remove(&id);
}

/// 確かめの結果
pub(crate) enum Check {
    /// 元の問題でも破れは丸めの内 (または確かめなかった): そのまま受け取る
    Ok,
    /// 元の問題で研磨した値 (最小化形、木の問題と同じ目的) で比べる
    Raised(f64),
    /// 元の問題で研磨しても直らない: 暫定解にしない
    Reject,
}

/// 木の問題 `tp` の暫定解 `x` (目的値 `z`) を、求解の番号 `id` の鎖で元の問題に戻して確かめる
pub(crate) fn check(id: u64, tp: &MipProblem, x: &[f64], z: f64, dl: Option<std::time::Instant>) -> Check {
    if id == 0 || !on() {
        return Check::Ok;
    }
    let t = std::time::Instant::now();
    let r = check_inner(id, tp, x, z, dl);
    if env_str!("ENOMOTO_DEBUG_ORIGCHK").is_some() {
        if let Some((op, xo)) = to_orig(id, x) {
            eprintln!("ORIGCHK: mapped: obj {:.10e} rel viol tree {:.3e} orig {:.3e} feasible {}", op.objective(&xo), rel_viol(tp, x), rel_viol(&op, &xo), op.is_feasible(&xo, super::domain::FEASTOL));
        }
        eprintln!("ORIGCHK: z {z:.10e} -> {}", match &r { Check::Ok => "ok".to_string(), Check::Raised(v) => format!("raised {v:.10e}"), Check::Reject => "reject".to_string() });
    }
    STATS[0].fetch_add(1, Ordering::Relaxed);
    STATS[5].fetch_add(t.elapsed().as_nanos() as u64, Ordering::Relaxed);
    r
}

/// 行の破れの最大: (絶対値、丸めの幅 `8ε Σ|a x|` を引いた残り)
fn abs_viol(p: &MipProblem, x: &[f64]) -> (f64, f64) {
    let (mut v, mut net) = (0.0f64, 0.0f64);
    for i in 0..p.m {
        let (mut a, mut mag) = (0.0f64, 0.0f64);
        for &(j, c) in &p.rows[i] {
            a += c * x[j];
            mag += (c * x[j]).abs();
        }
        let d = (p.row_lo[i] - a).max(a - p.row_up[i]);
        v = v.max(d);
        net = net.max(d - 8.0 * f64::EPSILON * mag);
    }
    (v, net)
}

/// 元の問題 `p` の点 `x` が、行を絶対値の許容 ([`super::domain::FEASTOL`]、丸めの幅を除く) の内で守るか。研磨の LP で確かめる時間がないときの判定。
/// [`MipProblem::is_feasible`] は札 (`ENOMOTO_T_MIP_FEASABS`) によっては行の大きさに比例する許容なので、ここでは絶対の破れも必ず見る (fuzz_smallcoef 種 1111 の偽の値の点は、比例の許容の内で絶対 4.6e-4 破る)
pub(crate) fn abs_ok(p: &MipProblem, x: &[f64]) -> bool {
    p.is_feasible(x, super::domain::FEASTOL) && abs_viol(p, x).1 <= super::domain::FEASTOL
}

/// 期限までの研磨 ([`polish_until`]) の結果
pub(crate) enum Timed {
    /// 期限までに終わった (中身は [`super::polish_in_problem`] の戻り値)
    Done(Option<f64>),
    /// 期限に間に合わず、確かめていない
    Late,
}

/// 期限に間に合わず確かめられなかった数 ([`polish_until`])
static LATE: AtomicU64 = AtomicU64::new(0);

/// [`super::polish_in_problem`] を求解の期限 `dl` までに限って解く (期限を過ぎていれば解かない)。`ENOMOTO_T_MIP_CHK_DL=0` で期限なし
/// (前の形)、`2` は診断 (いつも「間に合わない」とみなす。確かめる時間がないときの道を fuzz で通すため)
pub(crate) fn polish_until(p: &MipProblem, x: &mut Vec<f64>, z: f64, dl: Option<std::time::Instant>) -> Timed {
    let mode = tunable!("ENOMOTO_T_MIP_CHK_DL", 1usize, usize);
    let Some(dl) = dl.or((mode == 2).then(std::time::Instant::now)).filter(|_| mode != 0) else {
        return Timed::Done(super::polish_in_problem(p, x, z));
    };
    if mode != 2 && std::time::Instant::now() < dl {
        let r = crate::cancel::with_deadline(Some(dl), || super::polish_in_problem(p, x, z));
        if r.is_some() || std::time::Instant::now() < dl {
            return Timed::Done(r);
        }
    }
    LATE.fetch_add(1, Ordering::Relaxed);
    Timed::Late
}

/// 診断 `ENOMOTO_DEBUG_FEASABS` (解の受け取りは変えない。analysis/widecoef_20261224 の 10 節): 受け取る暫定解が、元の問題の行を絶対値で
/// 1e-6 (と丸めの幅) より大きく破るかと、破るなら整数を固定した LP の解き直しで直るか・その秒を 1 行ずつ出す
fn feasabs(op: &MipProblem, xo: &[f64]) {
    let tol = super::domain::FEASTOL;
    let (v, net) = abs_viol(op, xo);
    if net <= tol {
        eprintln!("FEASABS: ok viol {v:.3e}");
        return;
    }
    let t = std::time::Instant::now();
    let mut y = xo.to_vec();
    let _ = super::polish_in_problem(op, &mut y, op.objective(xo));
    let (v2, net2) = abs_viol(op, &y);
    eprintln!("FEASABS: over viol {v:.3e} polished {v2:.3e} fixed {} obj {:.10e} -> {:.10e} {:.4}s", net2 <= tol, op.objective(xo), op.objective(&y), t.elapsed().as_secs_f64());
}

/// `ENOMOTO_T_MIP_FEASABS`: 受け取られなかった葉の点 `x` を元の問題へ写し、整数の組を決めて解き直す ([`super::refine_fixed`])。
/// 返す 2 つ目は、実行可能なときの元の問題での目的値。写せなければ `None`
pub(super) fn leaf_refine(id: u64, x: &[f64]) -> Option<(super::Refined, f64)> {
    let (op, xo) = to_orig(id, x)?;
    let r = super::refine_fixed(&op, &xo);
    let z = if let super::Refined::Feas(y) = &r { op.objective(y) } else { f64::NAN };
    Some((r, z))
}

/// 診断: 元の問題へ写せない理由
fn unmapped_why(id: u64) -> &'static str {
    match chains().lock().unwrap().get(&id) {
        None => "no-chain",
        Some(c) => match c.iter().rev().find_map(|l| if let Link::Barrier(w) = l { Some(*w) } else { None }) {
            Some(w) => w,
            None if !matches!(c.first(), Some(Link::Level { .. })) => "no-outer-level",
            None => "size",
        },
    }
}

fn check_inner(id: u64, tp: &MipProblem, x: &[f64], z: f64, dl: Option<std::time::Instant>) -> Check {
    let Some((op, mut xo)) = to_orig(id, x) else {
        STATS[4].fetch_add(1, Ordering::Relaxed);
        if env_str!("ENOMOTO_DEBUG_FEASABS").is_some() {
            eprintln!("FEASABS: unmapped {}", unmapped_why(id));
        }
        return Check::Ok;
    };
    capture_push(&op, &xo);
    if env_str!("ENOMOTO_DEBUG_FEASABS").is_some() {
        feasabs(&op, &xo);
    }
    let zo = op.objective(&xo);
    // 元の問題での目的値が木から渡された値 `z` と丸めの内で合わない場合。`z` には許容の漏れの見積りが乗っていることがあり、合わなくても
    // 写しは正しいことが多い (広い係数の種 804: 元の問題の行を絶対 9.9 破る点が、ここを確かめなしで通って木を刈っていた。
    // analysis/widecoef_20261224 の 11 節)。元の問題で実行可能ならそのまま受け取り、破っていれば下の研磨に回し、直らなければ拒む。
    // `ENOMOTO_T_MIP_ORIGCHK_MIS=0` で前の形 (どちらも確かめずに受け取る)
    let mag = op.offset.abs() + (0..op.n).map(|j| (op.cost[j] * xo[j]).abs()).sum::<f64>();
    if (zo - z).abs() > 1e-9 * mag.max(1.0) {
        STATS[4].fetch_add(1, Ordering::Relaxed);
        if env_str!("ENOMOTO_DEBUG_FEASABS").is_some() {
            let (v, net) = abs_viol(&op, &xo);
            eprintln!(
                "FEASABS: mismatch z {z:.10e} tree {:.10e} orig {zo:.10e} mag {mag:.3e} viol {v:.3e} net {net:.3e} rel {:.3e} feasible {} n {} {}",
                tp.objective(x), rel_viol(&op, &xo), op.is_feasible(&xo, super::domain::FEASTOL), tp.n, op.n
            );
        }
        if tunable!("ENOMOTO_T_MIP_ORIGCHK_MIS", 1usize, usize) == 0 || op.is_feasible(&xo, super::domain::FEASTOL) {
            return Check::Ok;
        }
    }
    keep_best(id, &op, &xo, zo);
    // 元の問題での破れが、木の問題での破れに丸めを足した量以内なら、前処理は破れを増やしていない
    let (vt, vo) = (rel_viol(tp, x), rel_viol(&op, &xo));
    if vo <= vt + 4.0 * f64::EPSILON * (op.n.max(1) as f64).sqrt() {
        return Check::Ok;
    }
    STATS[1].fetch_add(1, Ordering::Relaxed);
    // 元の問題で整数を固定して研磨する ([`super::polish_in_problem`]、取り替えの規則も同じ)
    let before = xo.clone();
    // 求解の期限までに終わらなければ、元の行を絶対の許容の内で守る点だけを受け取る ([`abs_ok`])
    let zn = match polish_until(&op, &mut xo, zo, dl) {
        Timed::Done(zn) => zn,
        Timed::Late if abs_ok(&op, &before) => return Check::Ok,
        Timed::Late => {
            STATS[3].fetch_add(1, Ordering::Relaxed);
            *rejects().lock().unwrap().entry(id).or_default() += 1;
            let zl = zo.min(z);
            lates().lock().unwrap().entry(id).and_modify(|v| *v = v.min(zl)).or_insert(zl);
            return Check::Reject;
        }
    };
    // 直った: 研磨の LP が解け (点が変わり)、元の問題で実行可能。LP の頂点の解の誤差は条件数による (丸めの量とは比べない)
    if xo != before && op.is_feasible(&xo, super::domain::FEASTOL) {
        STATS[2].fetch_add(1, Ordering::Relaxed);
        keep_best(id, &op, &xo, op.objective(&xo));
        keep_raised(id, zn.unwrap_or(zo), &xo);
        return Check::Raised(zn.unwrap_or(zo));
    }
    // 直らない: 研磨の LP が解けないのは解がないからとは限らない (前処理つきの LP の失敗など、fuzz_smallcoef 種 28 で正しい解を拒んだ)。
    // 元の点が元の問題で許容の内なら以前どおり受け取り、許容の外のときだけ暫定解にしない
    if before.len() == op.n && op.is_feasible(&before, super::domain::FEASTOL) {
        return Check::Ok;
    }
    STATS[3].fetch_add(1, Ordering::Relaxed);
    *rejects().lock().unwrap().entry(id).or_default() += 1;
    Check::Reject
}

/// 終わりの直接の確かめ (`ENOMOTO_MIP_FINALCHK`、analysis/primal4t_20261211 §7): 木の問題 `tp` の点 `x` を、LP を解かずに確かめる。
/// 戻り値は (許容 (FEASTOL) の内で実行可能か、破れが丸めの内か)。元の問題へ戻せれば元の問題で、戻せなければ木の問題で確かめる
/// (`check` が写しを確かでないとみて確かめない場合と同じく、木の問題の判定に任せる)。整数性は木の問題の点で見る
pub(crate) fn direct(id: u64, tp: &MipProblem, x: &[f64]) -> (bool, bool) {
    let r = 4.0 * f64::EPSILON * (tp.n.max(1) as f64).sqrt();
    let int_ok = (0..tp.n).all(|j| !tp.is_int[j] || (x[j] - x[j].round()).abs() <= r);
    let feas_t = tp.is_feasible(x, super::domain::FEASTOL);
    let strict_t = int_ok && rel_viol(tp, x) <= r;
    match (id != 0 && on()).then(|| to_orig(id, x)).flatten() {
        Some((op, xo)) => {
            let r = 4.0 * f64::EPSILON * (op.n.max(1) as f64).sqrt();
            (feas_t && op.is_feasible(&xo, super::domain::FEASTOL), strict_t && rel_viol(&op, &xo) <= r)
        }
        None => (feas_t, strict_t),
    }
}

/// 集計の 1 行 (経過を出すとき)
pub(crate) fn stats_line() -> String {
    let g = |k: usize| STATS[k].load(Ordering::Relaxed);
    format!(
        "MIP: ORIGCHK: checked {} incumbents in the original problem, {} violated it beyond rounding, {} polished there (value replaced), {} rejected, {} not checked before the deadline, {} not mappable, {:.3}s; integral node LPs branched instead of closed {}",
        g(0),
        g(1),
        g(2),
        g(3),
        LATE.load(Ordering::Relaxed),
        g(4),
        g(5) as f64 / 1e9,
        super::solver::INTNODE_BRANCH.load(Ordering::Relaxed)
    )
}
