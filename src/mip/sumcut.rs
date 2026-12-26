//! 試作 `ENOMOTO_MIP_SUMCUT` (既定では使わない、analysis/sumfold_20261225 の P6、利用者の承認 2026-12-26): 「和だけ整数」で畳んだ問題
//! ([`super::sumfold::fold`]) の根でカットを回し、最後の LP で効いている行だけを元の変数の和に戻して、本体の根の LP にカットとして足す。
//!
//! 正しさ: 畳んだ問題 (子) は元の MIP の緩和なので、子で妥当な不等式 Σ g_q y_q ≤ h に y_q = 倍率 × Σ λ_w (x_w − δ_w) を代入した行は、
//! 元のどの整数解でも成り立つ。そのために子では
//! - 「どの最適解かは残すが、解は失う」縮小 (双対の固定・支配・対称性の破り・平行列の併合など) を切る ([`lossless`] を読む所)
//! - 自分の暫定解を打ち切り値に使わない (子の解は元の解とは限らず、元の最適値より良いことがある。[`super::solver::prune_limit_of`])
//! - 独立な成分に分けない (列の番号が振り直される)
//! 前処理の前で畳んだとき (`o`) は、戻した行を前処理の記録に沿って前処理の後の列に直す ([`to_presolved`])。一次式で書けない段 (強制列・スラック列・
//! 係数の比の合わない平行列) に当たる行は捨てる。
//!
//! 番: 1 スレッドでは、本体の根のカットのループが終わった所で子を始め、手間の時計だけで止める (走るたびに同じ)。2 スレッド以上では
//! 前処理の後に子を 1 本で始め、同じ所で待つ。止め方は [`go_on`] (両方の (手間, 下界) の折れ線だけで決める。秒の決め打ちはない)。
//! 止めたときの、一番良い回の行を使う。子とは [`Share`] の箱で受け渡す (消した試作 `ENOMOTO_MIP_SUMSIDE` から移したもの)。
//!
//! 文字: `p` 前処理の後の問題を畳む (`1` も同じ)、`o` 前処理の前の問題を畳む。`x` 確かめ用 (止め方を見ずに子のカットを終わりまで回す)、
//! `y` 本体のカットのループを後に回す (子 → 行を足す → 本体のカット)、`q` 経過を出さない、`v` 子の経過も出す、
//! `w` 足した後の LP が重いとき、全スラック基底から解き直す代わりに、足す前の LP の点が破る行だけを何回かに分けて足す。

use super::problem::MipProblem;
use super::solver::MipParams;
use crate::fixhash::{HashMap, HashSet};
use crate::presolve::PostsolveStep;
use crate::simplex::lp_fold::Fold;
use std::cell::{Cell, RefCell};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Condvar, Mutex};

pub(crate) type Row = (Vec<(usize, f64)>, f64, f64);

pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_SUMCUT").is_some_and(|v| v != "0" && v != "off")
}

pub(crate) fn has(c: char) -> bool {
    env_str!("ENOMOTO_MIP_SUMCUT").is_some_and(|v| v.contains(c))
}

/// `y`: 本体の最初のカットのループを飛ばすか (子を用意できたときだけ)
pub(crate) fn first() -> bool {
    on() && has('y') && MAIN.with(|m| m.borrow().is_some())
}

/// 折れ線の点: (始めからの手間, 下界)
type Pt = (f64, f64);

#[derive(Default)]
struct St {
    /// 子に許した手間
    granted: f64,
    /// 子が止まった (終わった) ときの手間
    used: f64,
    paused: bool,
    done: bool,
    /// 子の下界の折れ線 (上がったときだけ足す)
    hist: Vec<Pt>,
    /// 子の一番良い回の行
    snap: Option<Snap>,
}

/// 子のスレッドの始めと終わり: 受け渡しの箱と止めの合図を置き、番が来てから `f` を動かし、終わったら知らせる
fn run_child(sh: Arc<Share>, f: impl FnOnce()) {
    struct Done(Arc<Share>);
    impl Drop for Done {
        fn drop(&mut self) {
            KID_ON.with(|c| c.set(false));
            let mut g = self.0.lock();
            g.used = crate::ticks::total();
            g.done = true;
            self.0.cv.notify_all();
        }
    }
    super::solver::MIP_THREADS_SOLVE.with(|c| c.set(1));
    let _done = Done(sh.clone());
    CHILD.with(|c| *c.borrow_mut() = Some(sh.clone()));
    crate::cancel::install_halt(sh.stop.clone());
    if !pause() {
        f();
    }
}

/// 子: 受け渡しの箱を渡す
fn with_share(f: impl FnOnce(&Share)) {
    CHILD.with(|c| {
        if let Some(sh) = c.borrow().as_ref() {
            f(sh);
        }
    });
}

/// 本体と子が共有するもの
struct Share {
    st: Mutex<St>,
    cv: Condvar,
    stop: Arc<AtomicBool>,
}

impl Share {
    fn new(st: St) -> Self {
        Share { st: Mutex::new(st), cv: Condvar::new(), stop: Arc::new(AtomicBool::new(false)) }
    }

    fn lock(&self) -> std::sync::MutexGuard<'_, St> {
        self.st.lock().unwrap_or_else(|e| e.into_inner())
    }
}

/// 折れ線の、手間 `w` のときの下界 (まだなければ -inf)
fn at(h: &[Pt], w: f64) -> f64 {
    h.iter().rev().find(|p| p.0 <= w).map_or(f64::NEG_INFINITY, |p| p.1)
}

/// 手間の後ろ半分での伸び ÷ 手間 (半分の所で下界がまだなければ、最初の点から)
fn rate(h: &[Pt], w: f64) -> Option<f64> {
    let first = h.first()?;
    let a = (w * 0.5).max(first.0);
    (w > a).then(|| (h[h.len() - 1].1 - at(h, a)) / (w - a))
}

fn add(h: &mut Vec<Pt>, w: f64, lb: f64) {
    if h.last().is_none_or(|p| lb > p.1) {
        h.push((w, lb));
    }
}

fn push(sh: &Share, lb: f64) {
    let w = crate::ticks::total();
    let mut g = sh.lock();
    g.used = w;
    add(&mut g.hist, w, lb);
}

/// 子: 今の下界を渡す (子の暫定解の値で抑えたもの)
pub(crate) fn child_note(lb: f64) {
    if lossless() && lb.is_finite() {
        CHILD.with(|c| {
            if let Some(sh) = c.borrow().as_ref() {
                push(sh, lb);
            }
        });
    }
}

/// 子: 許された手間に着いていたら、次の番まで止まって待つ。止めの合図なら真
#[cold]
pub(crate) fn pause() -> bool {
    CHILD.with(|c| {
        let c = c.borrow();
        let Some(sh) = c.as_ref() else { return false };
        if sh.stop.load(Ordering::Relaxed) {
            return true;
        }
        let w = crate::ticks::total();
        let mut g = sh.lock();
        g.used = w;
        if w < g.granted {
            return false;
        }
        g.paused = true;
        sh.cv.notify_all();
        while w >= g.granted && !sh.stop.load(Ordering::Relaxed) {
            g = sh.cv.wait(g).unwrap_or_else(|e| e.into_inner());
        }
        g.paused = false;
        sh.stop.load(Ordering::Relaxed)
    })
}

/// 子の一番良い回の行 (畳んだ問題の列)
#[derive(Default)]
pub(crate) struct Snap {
    pub obj: f64,
    pub rows: Vec<Row>,
}

/// 子のスレッドの側
struct Kid {
    q: Arc<MipProblem>,
    /// 子の前処理の列の尺度 (y = d ∘ y')
    d: Vec<f64>,
    /// 畳んだ問題に元からある行の鍵 (戻しても元の行から出るだけなので渡さない)
    base: HashSet<u64>,
}

/// 本体の側 (子を始める前から、行を受け取るまで)
struct Main {
    fold: Fold,
    q: Arc<MipProblem>,
    /// 前処理の前で畳んだときの、前処理の記録と列の尺度
    pre: Option<(Vec<PostsolveStep>, Vec<f64>)>,
    lo: Vec<f64>,
    up: Vec<f64>,
    params: MipParams,
    base: f64,
    hist: Vec<Pt>,
    sh: Arc<Share>,
    handle: Option<std::thread::JoinHandle<()>>,
    par: bool,
    log: bool,
    t0: std::time::Instant,
}

thread_local! {
    static KID_ON: Cell<bool> = const { Cell::new(false) };
    static KID: RefCell<Option<Kid>> = const { RefCell::new(None) };
    static MAIN: RefCell<Option<Main>> = const { RefCell::new(None) };
    /// 子のスレッドの側の受け渡しの箱
    static CHILD: RefCell<Option<Arc<Share>>> = const { RefCell::new(None) };
}

/// 子のスレッドか: 解を失う縮小・自分の暫定解の打ち切り値・成分の分割を切り、CPU 時間の時計を手間にする所が読む
#[inline]
pub(crate) fn lossless() -> bool {
    KID_ON.with(|c| c.get())
}

/// 行の鍵 (最大の係数で割って丸めたもの)
fn key(c: &[(usize, f64)], lo: f64, up: f64) -> u64 {
    use std::hash::{Hash, Hasher};
    let mut v: Vec<(usize, f64)> = c.iter().copied().filter(|x| x.1 != 0.0).collect();
    v.sort_unstable_by_key(|x| x.0);
    let s = v.iter().fold(0.0f64, |m, x| m.max(x.1.abs())).max(f64::MIN_POSITIVE);
    let r = |x: f64| if x.is_finite() { (x / s * 1e8).round() as i64 } else if x > 0.0 { i64::MAX } else { i64::MIN };
    let mut h = std::collections::hash_map::DefaultHasher::new();
    for (j, a) in v {
        (j, r(a)).hash(&mut h);
    }
    (r(lo), r(up)).hash(&mut h);
    h.finish()
}

/// 畳んだ問題の行を元の列に戻す (`fold::write_map` と同じ式)
fn pull(f: &Fold, (c, lo, up): &Row) -> Row {
    let mut g: HashMap<usize, f64> = HashMap::default();
    let mut sh = 0.0;
    for &(q, a) in c {
        let mem = &f.red_members[q];
        let s = a * f.red_scale[q] / mem.len().max(1) as f64;
        for &w in mem {
            let w = w as usize;
            let v = s * f.col_sign[w];
            *g.entry(w).or_insert(0.0) += v;
            sh += v * f.col_off[w];
        }
    }
    let mut out: Vec<(usize, f64)> = g.into_iter().filter(|x| x.1 != 0.0).collect();
    out.sort_unstable_by_key(|x| x.0);
    (out, lo + sh, up + sh)
}

/// 前処理の前の列の行を、前処理の記録に沿って前処理の後の列に直す (x = d ∘ x' の後、記録の順に代入する)。書けない段に当たったら `None`
fn to_presolved((c, lo, up): Row, post: &[PostsolveStep], d: &[f64]) -> Option<Row> {
    let mut g: HashMap<usize, f64> = c.into_iter().map(|(j, a)| (j, a * d.get(j).copied().unwrap_or(1.0))).collect();
    // `mag`: 代入で動かした右辺の大きさの和 (丸めの誤差の分だけ緩める)
    let (mut sh, mut mag) = (0.0, 0.0);
    let hit = |g: &HashMap<usize, f64>, j: usize| g.get(&j).is_some_and(|&a| a != 0.0);
    for s in post {
        match s {
            PostsolveStep::Sub(s) => {
                let Some(a) = g.remove(&s.var).filter(|&a| a != 0.0) else { continue };
                let f = a / s.coeff;
                sh += f * s.rhs;
                mag += (f * s.rhs).abs();
                for &(k, v) in &s.terms {
                    *g.entry(k).or_insert(0.0) -= f * v;
                }
            }
            PostsolveStep::ParallelCol(s) => {
                // a_k x_k + a_j x_j = a_k z となるのは a_j = s a_k のときだけ (片方だけを含む行も書けない)
                let (aj, ak) = (g.remove(&s.var).unwrap_or(0.0), g.get(&s.kept).copied().unwrap_or(0.0));
                if (aj - s.s * ak).abs() > 1e-12 * aj.abs().max((s.s * ak).abs()) {
                    return None;
                }
            }
            PostsolveStep::Forcing(s) if hit(&g, s.var) => return None,
            PostsolveStep::Slack(s) if hit(&g, s.var) => return None,
            _ => {}
        }
    }
    let e = 1e-12 * mag;
    let mut out: Vec<(usize, f64)> = g.into_iter().filter(|x| x.1 != 0.0).collect();
    out.sort_unstable_by_key(|x| x.0);
    Some((out, lo - sh - e, up - sh + e))
}

/// 固定された列を右辺に移し、ごく小さい係数を緩む側の境界で除く。両側とも無限か、項が残らなければ `None`
fn clean((c, mut lo, mut up): Row, clo: &[f64], cup: &[f64]) -> Option<Row> {
    let s = c.iter().fold(0.0f64, |m, x| m.max(x.1.abs()));
    let mut out = Vec::with_capacity(c.len());
    for (j, a) in c {
        if clo[j] >= cup[j] {
            lo -= a * clo[j];
            up -= a * clo[j];
        } else if a.abs() > 1e-9 * s {
            out.push((j, a));
        } else {
            let (x, y) = (a * clo[j], a * cup[j]);
            lo -= x.max(y);
            up -= x.min(y);
        }
    }
    let (lo, up) = (if lo.is_finite() { lo } else { f64::NEG_INFINITY }, if up.is_finite() { up } else { f64::INFINITY });
    (!out.is_empty() && (lo.is_finite() || up.is_finite())).then_some((out, lo, up))
}

/// 子を続けるか。`c`・`m` は子と本体の折れ線、`wc`・`wm` は手間。
/// - 本体が根に使った手間までは続ける (同じだけ賭ける。子の途中の平らな所で止めない)
/// - その先、本体の下界を超えていない間: 後ろ半分の伸びのまま進んで、もう同じだけの手間のうちに届く見込みがあるときだけ
/// - 超えた後: 伸び ÷ 手間が、本体のカットのループの後ろ半分のものを上回る間だけ
fn go_on(c: &[Pt], wc: f64, m: &[Pt], wm: f64) -> bool {
    if wc < wm {
        return true;
    }
    let (Some(&(_, lc)), Some(&(_, lm)), Some(rc)) = (c.last(), m.last(), rate(c, wc)) else { return false };
    let tol = 1e-6 * lm.abs().max(1.0);
    if lc <= lm + tol {
        rc > 0.0 && wc + (lm - lc).max(0.0) / rc <= 2.0 * wm
    } else {
        rc > rate(m, wm).unwrap_or(0.0).max(0.0)
    }
}

/// 本体: 畳んで用意する (`orig` は前処理の前の問題、`prob` は後で対称性の行を足す前)。2 スレッド以上なら子を始める
pub(crate) fn start(orig: &MipProblem, prob: &MipProblem, post: &[PostsolveStep], d: &[f64], params: &MipParams) -> Option<Guard> {
    if !on() || lossless() || MAIN.with(|m| m.borrow().is_some()) {
        return None;
    }
    let t0 = std::time::Instant::now();
    let log = params.verbose && !has('q');
    let pre = has('o');
    let r = super::sumfold::fold(if pre { orig } else { prob });
    let secs = t0.elapsed().as_secs_f64();
    let Some((fold, q, relaxed)) = r else {
        if log {
            eprintln!("MIP: SUMCUT: no fold ({secs:.3}s)");
        }
        return None;
    };
    if log {
        eprintln!(
            "MIP: SUMCUT: n {} m {} -> n {} m {}; {} integer groups with {} columns, {relaxed} relaxed ({secs:.3}s)",
            prob.n, prob.m, q.n, q.m, fold.stats.int_groups, fold.stats.int_grouped_cols
        );
    }
    // 列がまとまらず行だけが減るとき (netdiversion) は、子を解いても本体の根をやり直すだけになる
    if fold.stats.int_groups == 0 {
        return None;
    }
    let par = params.threads >= 2;
    let mut m = Main {
        fold,
        q: Arc::new(q),
        pre: pre.then(|| (post.to_vec(), d.to_vec())),
        lo: prob.col_lo.clone(),
        up: prob.col_up.clone(),
        params: *params,
        base: crate::ticks::total(),
        hist: Vec::new(),
        sh: Arc::new(Share::new(St { granted: if par { f64::INFINITY } else { 0.0 }, ..Default::default() })),
        handle: None,
        par,
        log,
        t0,
    };
    if par {
        m.spawn();
    }
    MAIN.with(|s| *s.borrow_mut() = Some(m));
    Some(Guard)
}

/// 落ちるときに子を止めて待つ
pub(crate) struct Guard;

impl Drop for Guard {
    fn drop(&mut self) {
        if let Some(mut m) = MAIN.with(|s| s.borrow_mut().take()) {
            m.stop();
        }
    }
}

impl Main {
    /// 子を始める (残りの時間いっぱい、根だけ)
    fn spawn(&mut self) {
        let (q, sh, t0) = (self.q.clone(), self.sh.clone(), self.t0);
        let tl = self.params.time_limit;
        let child = MipParams {
            tl_base: f64::NAN,
            node_limit: 1,
            rel_gap: 0.0,
            abs_gap: 1e-9,
            verbose: self.log && has('v'),
            threads: 1,
            restarts: 0,
            cutoff: f64::INFINITY,
            sub_outer: true,
            skip_heurs: u64::MAX,
            chain_id: 0,
            wall_end: None,
            ..self.params
        };
        self.handle = std::thread::Builder::new()
            .name("enomoto-sumcut".into())
            .stack_size(64 << 20)
            .spawn(super::domain::own(move || {
                KID_ON.with(|c| c.set(true));
                let base = (0..q.m).map(|i| key(&q.rows[i], q.row_lo[i], q.row_up[i])).collect();
                KID.with(|c| *c.borrow_mut() = Some(Kid { q: q.clone(), d: vec![1.0; q.n], base }));
                run_child(sh.clone(), || {
                    let child = MipParams { time_limit: (tl - t0.elapsed().as_secs_f64()).max(0.0), ..child };
                    super::compsplit::solve_side(&q, child, sh.stop.clone());
                });
            }))
            .ok();
        if self.handle.is_none() {
            self.sh.lock().done = true;
        }
    }

    fn stop(&mut self) {
        {
            let mut g = self.sh.lock();
            self.sh.stop.store(true, Ordering::Release);
            g.granted = f64::INFINITY;
            self.sh.cv.notify_all();
        }
        if let Some(h) = self.handle.take() {
            let _ = h.join();
        }
    }
}

/// 本体: 今の下界を折れ線に足す (根の LP・根のカットの回ごと)
pub(crate) fn main_note(lb: f64) {
    if !on() || lossless() || !lb.is_finite() {
        return;
    }
    let now = crate::ticks::total();
    MAIN.with(|s| {
        if let Some(m) = s.borrow_mut().as_mut() {
            let w = now - m.base;
            add(&mut m.hist, w, lb);
        }
    });
}

/// 本体: 根のカットのループの後で 1 度だけ呼ぶ。子を見込みがある間だけ回し、今の下界 `lb` を超えていれば、戻した行を返す (`n` は解く問題の列の数)
pub(crate) fn collect(n: usize, lb: f64, left: impl Fn() -> f64) -> Option<Vec<Row>> {
    let mut m = MAIN.with(|s| s.borrow_mut().take())?;
    if n != m.lo.len() {
        m.stop();
        return None;
    }
    main_hist_end(&mut m, lb);
    let wm = crate::ticks::total() - m.base;
    if !m.par {
        m.spawn();
    }
    let (sh, t1) = (m.sh.clone(), std::time::Instant::now());
    let why = loop {
        let mut g = sh.lock();
        if g.done {
            break "the child ended";
        }
        // 行を足して解く時間を残す: 残りの時間を子と半分ずつにする
        if t1.elapsed().as_secs_f64() >= left() {
            break "half of the time left";
        }
        if !has('x') && !go_on(&g.hist, g.used, &m.hist, wm) {
            break "not worth the work";
        }
        if m.par {
            let _ = sh.cv.wait_timeout(g, std::time::Duration::from_millis(20));
        } else {
            // 番の間隔 (受け渡しの粗さ): 今までの手間の 1/16 ずつ、短くても 1e7
            g.granted = if has('x') { f64::INFINITY } else { g.used + (g.used / 16.0).max(1e7) };
            sh.cv.notify_all();
            while !(g.done || g.paused && g.used >= g.granted) {
                g = sh.cv.wait(g).unwrap_or_else(|e| e.into_inner());
            }
        }
    };
    m.stop();
    let mut g = sh.lock();
    let (used, last) = (g.used, g.hist.last().map_or(f64::NEG_INFINITY, |p| p.1));
    let snap = std::mem::take(&mut g.snap).filter(|s| s.obj > lb + 1e-6 * lb.abs().max(1.0));
    drop(g);
    let got = snap.as_ref().map_or(0, |s| s.rows.len());
    let rows: Vec<Row> = snap.map_or(Vec::new(), |s| {
        s.rows
            .iter()
            .filter_map(|r| {
                let r = pull(&m.fold, r);
                let r = match &m.pre {
                    Some((post, d)) => to_presolved(r, post, d)?,
                    None => r,
                };
                clean(r, &m.lo, &m.up)
            })
            .collect()
    });
    if m.log {
        eprintln!(
            "MIP: SUMCUT: stopped ({why}): child bound {last:.10e}, main bound {lb:.10e}, child work {:.3}s of main {:.3}s; {got} active rows, {} pulled back, {} nonzeros ({:.2}s)",
            used * 1e-9,
            wm * 1e-9,
            rows.len(),
            rows.iter().map(|r| r.0.len()).sum::<usize>(),
            m.t0.elapsed().as_secs_f64()
        );
    }
    (!rows.is_empty()).then_some(rows)
}

fn main_hist_end(m: &mut Main, lb: f64) {
    if m.hist.is_empty() && lb.is_finite() {
        m.hist.push((crate::ticks::total() - m.base, lb));
    }
}

/// 子: 前処理の列の尺度を覚える
pub(crate) fn child_scale(d: &[f64]) {
    KID.with(|c| {
        if let Some(k) = c.borrow_mut().as_mut() {
            let n = k.d.len();
            k.d.copy_from_slice(&d[..n]);
        }
    });
}

/// 子: カットの回の LP (最適、値 `obj`) で効いている行を渡す。`row(i)` は行、`y`・`rc` は行の双対値と被約費用、`bd` は列の今の境界
pub(crate) fn child_rows<'a>(obj: f64, y: &[f64], rc: &[f64], row: impl Fn(usize) -> (&'a [(usize, f64)], f64, f64), bd: impl Fn(usize) -> (f64, f64)) {
    const EPS: f64 = 1e-9;
    KID.with(|c| {
        let c = c.borrow();
        let Some(k) = c.as_ref() else { return };
        with_share(|sh| {
            if sh.lock().snap.as_ref().is_some_and(|s| s.obj >= obj) {
                return;
            }
            let n = k.q.n;
            let mut rows = Vec::new();
            for (i, _) in y.iter().enumerate().filter(|v| v.1.abs() > EPS) {
                let (c, lo, up) = row(i);
                // 子の前処理が足した列は畳んだ問題の列で書けない
                if c.iter().all(|e| e.0 < n) {
                    let c: Vec<(usize, f64)> = c.iter().map(|&(j, a)| (j, a / k.d[j])).collect();
                    if !k.base.contains(&key(&c, lo, up)) {
                        rows.push((c, lo, up));
                    }
                }
            }
            for j in (0..n).filter(|&j| rc[j].abs() > EPS) {
                let (lo, up) = bd(j);
                let (lo, up) = (lo * k.d[j], up * k.d[j]);
                let e = |v: f64| 1e-9 * v.abs().max(1.0);
                if rc[j] > 0.0 && lo.is_finite() && lo > k.q.col_lo[j] + e(lo) {
                    rows.push((vec![(j, 1.0)], lo, f64::INFINITY));
                } else if rc[j] < 0.0 && up.is_finite() && up < k.q.col_up[j] - e(up) {
                    rows.push((vec![(j, 1.0)], f64::NEG_INFINITY, up));
                }
            }
            sh.lock().snap = Some(Snap { obj, rows });
        });
    });
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::presolve::{colsingleton, parallelcols};

    fn sub(var: usize, coeff: f64, rhs: f64, terms: Vec<(usize, f64)>) -> PostsolveStep {
        PostsolveStep::Sub(colsingleton::Substitution { var, terms, rhs, coeff, lb: f64::NEG_INFINITY, ub: f64::INFINITY })
    }

    #[test]
    fn translate_sub_and_parallel() {
        // 2 x0 + x1 − x2 = 4 で x0 を消す: 3 x0 + x1 <= 5 → −0.5 x1 + 1.5 x2 <= −1
        let r = to_presolved((vec![(0, 3.0), (1, 1.0)], f64::NEG_INFINITY, 5.0), &[sub(0, 2.0, 4.0, vec![(1, 1.0), (2, -1.0)])], &[1.0; 3]).unwrap();
        assert_eq!(r.0, vec![(1, -0.5), (2, 1.5)]);
        assert!((r.2 + 1.0).abs() < 1e-9 && r.2 >= -1.0 && r.1 == f64::NEG_INFINITY);
        // 平行列 z = x0 + 2 x1: 係数の比が合うときだけ。残す列だけ・消した列だけの行は書けない
        let p = |c: Vec<(usize, f64)>| {
            to_presolved((c, f64::NEG_INFINITY, 5.0), &[PostsolveStep::ParallelCol(parallelcols::Substitution { var: 1, kept: 0, s: 2.0, var_lb: 0.0, var_ub: 1.0, kept_lb: 0.0 })], &[1.0; 2])
        };
        assert_eq!(p(vec![(0, 3.0), (1, 6.0)]).unwrap().0, vec![(0, 3.0)]);
        assert!(p(vec![(0, 3.0)]).is_none() && p(vec![(1, 3.0)]).is_none() && p(vec![(0, 3.0), (1, 3.0)]).is_none());
    }

    #[test]
    fn stop_rules() {
        let m = [(1.0, 0.0), (5.0, 8.0)];
        // 本体の手間までは、点がなくても平らでも続ける
        assert!(go_on(&[], 9.0, &m, 10.0) && !go_on(&[], 10.0, &m, 10.0));
        assert!(go_on(&[(1.0, 0.0)], 9.0, &m, 10.0) && !go_on(&[(1.0, 0.0)], 10.0, &m, 10.0));
        // その先は届く見込みがあるときだけ
        assert!(go_on(&[(1.0, 0.0), (10.0, 7.0)], 10.0, &m, 10.0));
        assert!(!go_on(&[(1.0, 0.0), (10.0, 1.0)], 10.0, &m, 10.0));
        // 超えた後は、本体の伸びを下回るまで
        assert!(go_on(&[(1.0, 0.0), (12.0, 20.0)], 12.0, &m, 10.0));
        assert!(go_on(&[(1.0, 0.0), (2.0, 20.0)], 9.0, &m, 10.0) && !go_on(&[(1.0, 0.0), (2.0, 20.0)], 12.0, &m, 10.0));
    }
}
