//! 診断 `ENOMOTO_MIP_DIAG_CARRY=1` (既定は切、解き方は変えない。analysis/carrycount_20261229): 再スタートで捨てる情報と、その作り直しの手間を数える。
//!
//! - LCG の探索役 (4 スレッドは専用のスレッド、1 スレッドは取り分の LCG) の長さ 3 以上の節: 再スタートの時点の本数、行と境界だけの伝播で出る
//!   (打ち切り値に頼らないと確かめられた) 本数、再スタートの後の列へ写せた本数。再スタートの後に学んだ節が、捨てた節に含まれていた
//!   (捨てた節がその節と同じか、より強い) 数と、足した本数が捨てた本数に届くまでの衝突の数・秒
//! - 列生成の下界 ([`super::solver::dwbound`]): 捨てた列の数・手間・下界と、前の下界に戻るまでの手間・秒
//!
//! 行は `CARRYDIAG` で始まる。確かめと写しの秒は求解の時計から引かないので、この診断を付けた走の時間は速さの比べに使わない。
use super::conflict_pool::Lit;
use std::cell::RefCell;
use std::sync::Mutex;

pub(crate) fn on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_DIAG_CARRY").is_some_and(|v| !matches!(v, "" | "0" | "off")))
}

fn now() -> f64 {
    super::outer_elapsed().unwrap_or(f64::NAN)
}

thread_local! {
    /// 再スタートの子へ写している途中の節 ([`super::map_restart_lits`] が `RESTART_LITS` と同じ決まりで写す)
    static CL: RefCell<Option<Vec<Vec<Lit>>>> = const { RefCell::new(None) };
}

/// 今の求解の列に写した、前の求解の節
static OLD: Mutex<Option<Vec<Vec<Lit>>>> = Mutex::new(None);
/// 専用のスレッドの探索役が終わるときに置く、生きている節と数え
static END: Mutex<Option<(Vec<Vec<Lit>>, Box<Eng>)>> = Mutex::new(None);

pub(crate) fn pending() -> bool {
    on() && CL.with(|c| c.borrow().is_some())
}

pub(crate) fn drop_pending() {
    CL.with(|c| {
        if let Some(v) = c.borrow_mut().as_mut() {
            v.clear();
        }
    });
}

pub(crate) fn map(f: &impl Fn(usize, bool, f64) -> Result<Option<Lit>, ()>) {
    if !on() {
        return;
    }
    CL.with(|c| {
        if let Some(cs) = c.borrow_mut().as_mut() {
            *cs = std::mem::take(cs)
                .into_iter()
                .filter_map(|c| {
                    let mut out = Vec::with_capacity(c.len());
                    for (j, u, v) in c {
                        if let Some(l) = f(j, u, v).ok()? {
                            out.push(l);
                        }
                    }
                    (!out.is_empty()).then_some(out)
                })
                .collect();
        }
    });
}

/// 再スタートの後の求解の始め (列の写しが済んだところ)
pub(crate) fn arrive(n: usize) {
    if let Some(v) = CL.with(|c| c.borrow_mut().take()) {
        let k = v.iter().filter(|c| c.len() >= 3).count();
        eprintln!("CARRYDIAG lcg mapped: clauses {} len3+ {k} columns {n} t {:.3}", v.len(), now());
        *OLD.lock().unwrap() = Some(v.into_iter().filter(|c| c.iter().all(|l| l.0 < n)).collect());
    }
}

/// 探索役 1 つの数え
#[derive(Default)]
pub(crate) struct Eng {
    /// 前の節 (文字の 1 つ (列 × 2 + 上限か) を鍵に引く)
    old: Vec<Vec<Lit>>,
    idx: crate::fixhash::HashMap<usize, Vec<u32>>,
    seen: Vec<bool>,
    /// 前の節のうち長さ 3 以上の本数
    old3: u64,
    pub(crate) secs: f64,
    pub(crate) ticks: f64,
    pub(crate) conf: u64,
    /// 学んだ長さ 3 以上の節: [本数, 前の節に含まれていた本数, 見つけ直した前の節の本数, 打ち切り値のない間に学んだ本数]
    n: [u64; 4],
    /// 足した本数が前の本数に届いたときの (衝突の数, 秒)
    back: Option<(u64, f64)>,
    quiet: bool,
}

impl Eng {
    pub(crate) fn note(&mut self, c: &[Lit], free: bool) {
        self.conf += 1;
        if c.len() < 3 {
            return;
        }
        self.n[0] += 1;
        self.n[3] += u64::from(free);
        if self.back.is_none() && self.old3 > 0 && self.n[0] >= self.old3 {
            self.back = Some((self.conf, self.secs));
        }
        if self.old.is_empty() {
            return;
        }
        let m: crate::fixhash::HashMap<usize, f64> = c.iter().map(|&(j, u, v)| (2 * j + usize::from(u), v)).collect();
        let mut hit = false;
        for &(j, u, _) in c {
            for &i in self.idx.get(&(2 * j + usize::from(u))).map_or(&[][..], |v| &v[..]) {
                let o = &self.old[i as usize];
                if o.len() <= c.len() && o.iter().all(|&(j, u, v)| m.get(&(2 * j + usize::from(u))).is_some_and(|&w| if u { w <= v + 1e-9 } else { w >= v - 1e-9 })) {
                    hit = true;
                    self.n[2] += u64::from(!std::mem::replace(&mut self.seen[i as usize], true));
                }
            }
        }
        self.n[1] += u64::from(hit);
    }

    fn line(&self) -> String {
        format!(
            "conflicts {} secs {:.3} ticks {:.4e} learned3 {} covered_by_old {} old_refound {} learned_without_cutoff {} old3 {} back {:?}",
            self.conf, self.secs, self.ticks, self.n[0], self.n[1], self.n[2], self.n[3], self.old3, self.back
        )
    }
}

impl Drop for Eng {
    fn drop(&mut self) {
        if !self.quiet {
            eprintln!("CARRYDIAG lcg end: {} t {:.3}", self.line(), now());
        }
    }
}

/// 主の求解の全体の探索役に付ける
pub(crate) fn attach(e: &mut super::lcg::Engine) {
    if !on() || e.cdiag.is_some() {
        return;
    }
    let old = OLD.lock().unwrap().take().unwrap_or_default();
    // 一番少ない文字を鍵にする
    let mut cnt: crate::fixhash::HashMap<usize, u32> = Default::default();
    for c in &old {
        for &(j, u, _) in c {
            *cnt.entry(2 * j + usize::from(u)).or_default() += 1;
        }
    }
    let mut idx: crate::fixhash::HashMap<usize, Vec<u32>> = Default::default();
    for (i, c) in old.iter().enumerate() {
        if let Some(k) = c.iter().map(|&(j, u, _)| 2 * j + usize::from(u)).min_by_key(|k| (cnt[k], *k)) {
            idx.entry(k).or_default().push(i as u32);
        }
    }
    let old3 = old.iter().filter(|c| c.len() >= 3).count() as u64;
    e.cdiag = Some(Box::new(Eng { seen: vec![false; old.len()], old, idx, old3, ..Default::default() }));
}

/// 専用のスレッドの終わり
pub(crate) fn finish(e: &mut super::lcg::Engine) {
    if let Some(mut d) = e.cdiag.take() {
        d.quiet = true;
        eprintln!("CARRYDIAG lcg end: {} t {:.3}", d.line(), now());
        *END.lock().unwrap() = Some((e.live_clauses(), d));
    }
}

/// 再スタートの時点 (LCG のスレッドを止めた後)。`eng` は 1 スレッドの探索役、`tree` は木の衝突の溜め、`rup` は節が行と境界だけの伝播で出るか
pub(crate) fn at_restart(eng: Option<&mut super::lcg::Engine>, tree: Vec<Vec<Lit>>, proofs: usize, tree_restart: bool, k: u32, nodes: u64, mut rup: impl FnMut(&[Lit]) -> bool) {
    if !on() {
        return;
    }
    if let Some(e) = eng {
        finish(e);
    }
    let (cl, tainted) = match END.lock().unwrap().take() {
        Some((c, _)) => (c, false),
        None => (Vec::new(), true),
    };
    let hist = |v: &[Vec<Lit>]| {
        let mut h = [0usize; 5];
        for c in v {
            h[match c.len() {
                0..=1 => 0,
                2 => 1,
                3..=8 => 2,
                9..=32 => 3,
                _ => 4,
            }] += 1;
        }
        h
    };
    // 打ち切り値に頼らないかの確かめ: 等間隔に抜き出し、2 秒で止める
    let mut check = |v: &[Vec<Lit>]| -> (usize, usize) {
        let l: Vec<&Vec<Lit>> = v.iter().filter(|c| c.len() >= 3).collect();
        let t = std::time::Instant::now();
        let (mut n, mut ok) = (0, 0);
        let step = (l.len() / 2000).max(1);
        for c in l.iter().step_by(step) {
            if t.elapsed().as_secs_f64() > 2.0 {
                break;
            }
            n += 1;
            ok += usize::from(rup(c));
        }
        (n, ok)
    };
    let (g1, g2) = (check(&cl), check(&tree));
    eprintln!(
        "CARRYDIAG restart {k} {}: nodes {nodes} t {:.3} lcg len[1, 2, 3-8, 9-32, 33+] {:?} no_engine {tainted} rowonly {}/{} tree len {:?} rowonly {}/{} dual_proofs {proofs}",
        if tree_restart { "tree" } else { "root" },
        now(),
        hist(&cl),
        g1.1,
        g1.0,
        hist(&tree),
        g2.1,
        g2.0
    );
    CL.with(|c| *c.borrow_mut() = Some(cl));
    if let Some(d) = DW.lock().unwrap().as_mut() {
        if d.cur.work > 0.0 {
            eprintln!("CARRYDIAG dw drop: {} t {:.3}", d.cur.line(), now());
            // 前の下界に戻らないまま次の再スタートになったら、良い方を目標に残す
            if d.prev.is_none_or(|v| d.cur.bound > v) && d.cur.bound.is_finite() {
                d.prev = Some(d.cur.bound);
            }
            d.cur = Dw1::default();
        }
    }
}

#[derive(Clone, Copy)]
struct Dw1 {
    work: f64,
    secs: f64,
    bound: f64,
    limit: f64,
    cols: u64,
    prices: u64,
}

impl Default for Dw1 {
    fn default() -> Self {
        Dw1 { work: 0.0, secs: 0.0, bound: f64::NEG_INFINITY, limit: f64::INFINITY, cols: 0, prices: 0 }
    }
}

impl Dw1 {
    fn line(&self) -> String {
        format!("columns {} prices {} work {:.4} secs {:.3} bound {:.10e} limit {:.10e}", self.cols, self.prices, self.work * 1e-9, self.secs, self.bound, self.limit)
    }
}

#[derive(Default)]
struct DwC {
    cur: Dw1,
    prev: Option<f64>,
}

static DW: Mutex<Option<DwC>> = Mutex::new(None);

/// 列生成の番の終わりごと。`glb` は全体の下界
pub(crate) fn dw_note(work: f64, secs: f64, bound: f64, limit: f64, cols: u64, prices: u64, glb: f64) {
    let mut g = DW.lock().unwrap();
    let d = g.get_or_insert_with(Default::default);
    let secs = d.cur.secs + secs;
    d.cur = Dw1 { work, secs, bound, limit, cols, prices };
    if let Some(v) = d.prev.filter(|v| bound >= v - 1e-9 * v.abs().max(1.0)) {
        eprintln!("CARRYDIAG dw back: to {v:.10e} global {glb:.10e} {} t {:.3}", d.cur.line(), now());
        d.prev = None;
    }
}

/// 再スタートの後の求解が戻ったとき: 列生成の最後の状態
pub(crate) fn dw_end() {
    if !on() {
        return;
    }
    if let Some(d) = DW.lock().unwrap().take() {
        eprintln!("CARRYDIAG dw end: {} not_back {:?} t {:.3}", d.cur.line(), d.prev, now());
    }
}
