//! 診断 `ENOMOTO_MIP_DEBUG_LEAFROW` (既定は切、解き方は変えない。analysis/leafrow_20261229): LCG の葉の LP の証明の行 (目的の双対証明か Farkas) を
//! そのままの形で別に溜め、後の LCG の節点で「今の道に足したら新しく何が出たか」を影で数える。
//!
//! - 今の既定の道 (LINLEARN `1cdrg`) は、証明の行を c-MIR で強めた行を [`super::linlearn::LinPool`] に残す。強められなかった行は 1-UIP の節の元に
//!   使うだけで捨て、強めた行も右辺は学んだときの打ち切り値のまま (外の行 RCROW と違い、締め直さない)。ここで数えるのは、
//!   元の行を残し、目的の証明の行の右辺を `打ち切り値 − base` で締め直した場合の上乗せ。
//! - 調べ方: 今ある伝播 (行・目的・受け取った行・学んだ線形の行・節) が全部固定点に着いた節点で、境界の変わった列を含む行・新しい行・右辺の締まった
//!   行だけを調べる。定義域は変えない。矛盾・締めが出たら、それは今の道にない情報。
//! - 同じ情報の数え直しを避ける: 矛盾は、出た節点より上へ戻るまで 1 回だけ数え、その下で探索が使った節点・衝突・葉の LP を「避けられたはずの仕事」と
//!   数える。締めは、列と向きごとに、前の締めより良いときだけ数える (後戻りで戻す)。
//! - 連鎖: 新しい整数列の締めが出たとき、締めを写しに入れて行だけの伝播をし、矛盾するかも見る (使った秒が LCG の秒の 1 割までの間だけ)。
//!   別のスレッドで回すので、手間の時計などスレッドごとの数には入らない。
//! - 値 `K` (整数): LCG の呼び出し (区切り) K 回に 1 回だけ調べる (1 なら全部)。行は毎回溜める。
//! - 影の手間は壁時計には乗る (4 スレッドと、時間の上限のある走では、進む量が少し減る)。手間の時計 ([`crate::ticks`]) には乗らない。
use super::conflict_pool::Lit;
use super::domain::{Domain, FEASTOL};
use super::problem::MipProblem;
use crate::fixhash::{HashMap, HashSet};
use std::cell::Cell;
use std::sync::atomic::{AtomicU64, Ordering::Relaxed};
use std::time::Instant;

/// 抜き取りの間隔 (0 なら切)
pub(crate) fn every() -> u64 {
    static V: std::sync::OnceLock<u64> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_DEBUG_LEAFROW").and_then(|v| v.parse().ok()).unwrap_or(0))
}

thread_local! {
    /// このスレッドで最後に作った証明の行の種類
    static LAST: Cell<Kind> = const { Cell::new(Kind { limit: None, rhs: 0.0, tol: 0.0 }) };
}

/// 証明の行の種類: 目的の証明ならその打ち切り値 (Farkas なら `None`)、右辺 (誤差の余裕を足す前) と数値誤差の見積もり
#[derive(Clone, Copy, Debug)]
pub(crate) struct Kind {
    pub limit: Option<f64>,
    pub rhs: f64,
    pub tol: f64,
}

/// 最後に作った証明の行の種類を読む (作った側と同じスレッドで、作った直後に)
pub(crate) fn last_kind() -> Kind {
    LAST.with(|l| l.get())
}

/// 試作 `ENOMOTO_MIP_LEAFROW` (既定は切、analysis/leafrow_20261229 の 9 節): LCG の葉の LP の証明の行を元の形で残し ([`super::linlearn::LinPool::add_leaf`])、
/// ほかの伝播が全部止まった節点で伝播に使う。値 `1` (`k` を含めば、捨てず・間引かない比べ用)
pub(crate) fn mode() -> Option<&'static str> {
    env_str!("ENOMOTO_MIP_LEAFROW").filter(|v| !matches!(*v, "" | "0" | "off"))
}

/// 証明の行を作る側 (`proof_row`) が、行の種類を置く
#[inline]
pub(crate) fn note_kind(obj: bool, limit: f64, rhs: f64, tol: f64) {
    if every() > 0 || mode().is_some() {
        LAST.with(|l| l.set(Kind { limit: obj.then_some(limit), rhs, tol }));
    }
}

struct Row {
    coefs: Box<[(usize, f64)]>,
    /// 作ったときの右辺
    rhs0: f64,
    /// 目的の証明の行 (σ, base, 右辺を切り下げてよいか): 右辺は `σ 打ち切り値 − base` ([`super::rcrow::rhs_at`])
    base: Option<(f64, f64, bool)>,
    /// 今の道が c-MIR で強めた行を溜めに入れたか (重なりを含む)
    learned: bool,
    /// 初めて調べた節点 (葉の行なら、葉の節を足して戻った直後) で新しい矛盾か整数列の締めを出した (「出した行だけ残す」形で残る行)
    keep: bool,
    ever: bool,
    uses: u32,
    age: u64,
}

impl Row {
    fn rhs(&self, u: f64) -> f64 {
        self.base.map_or(self.rhs0, |(s, b, i)| self.rhs0.min(super::rcrow::rhs_at(s, b, i, u)))
    }
}

/// 数え
#[derive(Default)]
struct St {
    leaves: u64,
    runs: u64,
    active_runs: u64,
    /// 目的の証明・Farkas の証明
    made: [u64; 2],
    /// c-MIR で強めた行が今の道の溜めに入った数 (目的・Farkas)
    learned: [u64; 2],
    dup: u64,
    evicted: u64,
    max_rows: u64,
    max_nnz: u64,
    /// 行の整数列の数の和・最大、項の数の和
    ints: u64,
    ints_max: u64,
    terms: u64,
    /// 連続列が残る行の数、残る連続列の数の和、そのうち大域の境界が無限で右辺に移せない行、右辺に移しても葉で破れたままの行
    cont_rows: u64,
    conts: u64,
    cont_inf: u64,
    proj_ok: u64,
    /// 葉の証明から作った節の数・長さの和・最大
    cl: u64,
    cl_len: u64,
    cl_max: u64,
    /// 今の道: 全部の衝突、葉の節の矛盾、葉の行 (c-MIR) の矛盾、葉の証明そのもの、節の締め、葉の節の締め
    conf: u64,
    conf_leafcl: u64,
    conf_proof: u64,
    prop_cl: u64,
    prop_leafcl: u64,
    /// 影で調べた節点
    fix: u64,
    /// 影の矛盾: [目的・Farkas][元の右辺で出た・締め直して初めて出た]
    sc: [[u64; 2]; 2],
    /// 影の矛盾の行が触れた訳: 境界の変化・新しい行・戻った後の見直し・右辺の締め直し
    sc_src: [u64; 4],
    /// 影の矛盾のうち、c-MIR の行が今の道の溜めに入っていた葉の行・連続列を大域の境界で右辺に移しても出たもの
    sc_learned: u64,
    sc_proj: u64,
    /// 「新しい締めを出した行だけ残す」形: 残る行、その行で出た矛盾、整数列の締め、その行を調べた項の数
    kept: u64,
    keep_sc: u64,
    keep_st: u64,
    keep_terms: u64,
    /// 一度でも何か出した行
    ever: u64,
    /// 影の矛盾の下で使った節点・衝突・葉の LP
    dead_fix: u64,
    dead_conf: u64,
    dead_leaf: u64,
    /// 見張り: 影の矛盾 (連鎖を含む) の下で、打ち切り値より良い解が実際に出た数 (行が正しければ 0)
    bad_sol: u64,
    /// 見張り: 既知の解 (`ENOMOTO_MIP_DEBUG_SOL` + `ENOMOTO_MIP_LINLEARN_CHECK`) で確かめた行 (目的の行は、解が打ち切り値より良いときだけ) と、解が破った行
    chk: [u64; 2],
    /// 影の締め (整数列): [目的・Farkas][元の右辺・締め直し]、連続列の締め、整数列の締めが出た節点
    st: [[u64; 2]; 2],
    st_cont: u64,
    st_fix: u64,
    st_learned: u64,
    /// 連鎖: 試した数、矛盾した数、締め直しだけの締めから矛盾した数、連鎖の矛盾の下の節点・衝突・葉の LP
    cas: u64,
    cas_conf: u64,
    cas_conf_rt: u64,
    casd: [u64; 3],
    /// 打ち切り値が締まって右辺を締め直した回数
    retarget: u64,
    /// 調べた行の延べ数と項の数
    checks: u64,
    check_terms: u64,
    ns: u64,
    cas_ns: u64,
    run_ns: u64,
    /// 根のカットの溜め ([`super::cutrow`]): 影の矛盾・整数列の締めが出たときの決定の数 (0, 1, 2〜4, 5 以上)
    sc_dep: [u64; 4],
    st_dep: [u64; 4],
    /// 影の矛盾を今の道と同じ解析にかけた数、学ぶ節の長さの和・段の数 (LBD) の和、長さの上限を越えた (決定の否定になる) 数
    sh: [u64; 4],
    /// 影の矛盾のすぐ下で実際に起きた最初の衝突と組にした数、影の節の長さ・段の和、実際の節の長さ・段の和、影の方が短い数・長い数
    pair: [u64; 7],
}

/// 影の溜め 1 つ (葉の行、または木の行)
struct Pool {
    rows: Vec<Row>,
    /// 列 → 行の番号 × 2 + (係数が負なら 1)
    cols: Vec<Vec<u32>>,
    nnz: usize,
    keys: HashSet<u64>,
    clock: u64,
    /// 葉の証明から作った節
    clauses: HashSet<u64>,
    tag: [AtomicU64; 2],
    fresh: Vec<u32>,
    /// 新しい行を初めて調べた位置 (そこより上へ戻ったら調べ直す)
    first: Vec<(usize, u32)>,
    recheck: Vec<u32>,
    u: f64,
    u_at: Option<usize>,
    pos: usize,
    dead: Option<usize>,
    cdead: Option<usize>,
    memo: HashMap<(usize, bool), f64>,
    undo: Vec<(usize, (usize, bool), Option<f64>)>,
    stamp: Vec<u64>,
    now: u64,
    active: bool,
    t_run: Option<Instant>,
    /// 影の矛盾の節の (長さ, 段の数) (下の実際の衝突を待っている)、いまの衝突がその相手か
    wait: Option<(u64, u64)>,
    hit: bool,
    s: St,
}

const CAP_ROWS: usize = 10_000;
const CAP_NNZ: usize = 30_000_000;

/// [`Domain::tighten_le_row`] と同じ判定を、定義域を変えずにする。矛盾なら真。締めは `out` に入れる
fn probe(d: &Domain, p: &MipProblem, row: &[(usize, f64)], u: f64, cf: f64, out: &mut Vec<(usize, bool, f64)>) -> bool {
    out.clear();
    let (mut minact, mut mag, mut ninf, mut infj) = (0.0f64, 0.0f64, 0usize, usize::MAX);
    for &(j, c) in row {
        let t = c * if c > 0.0 { d.lo[j] } else { d.up[j] };
        if t.is_finite() && t.abs() < 1e100 {
            minact += t;
            mag += t.abs();
        } else {
            ninf += 1;
            infj = j;
            if ninf >= 2 {
                return false;
            }
        }
    }
    let round = 8.0 * f64::EPSILON * (mag + u.abs());
    if ninf == 0 && minact > u + 1e-6 * (1.0 + u.abs()) + round {
        return true;
    }
    let gap = u - minact;
    for &(j, c) in row {
        if ninf == 1 && j != infj {
            continue;
        }
        let (lo, up) = (d.lo[j], d.up[j]);
        if ninf == 0 && c.abs() * (up - lo) <= gap + 1e-9 * (1.0 + gap.abs()) {
            continue;
        }
        let need = |b: f64| {
            let base = 1e-6 * (1.0 + b.abs().min(1e6));
            if cf > 0.0 && !p.is_int[j] { (cf * (up - lo)).max(base) } else { base }
        };
        let s = (round / c).abs();
        if c > 0.0 {
            let v = if ninf == 0 { lo + gap / c } else { gap / c } + s;
            if v < up - need(up) {
                let v = if p.is_int[j] { (v + FEASTOL).floor() } else { v };
                if v < up {
                    out.push((j, true, v));
                }
            }
        } else {
            let v = if ninf == 0 { up + gap / c } else { gap / c } - s;
            if v > lo + need(lo) {
                let v = if p.is_int[j] { (v - FEASTOL).ceil() } else { v };
                if v > lo {
                    out.push((j, false, v));
                }
            }
        }
    }
    false
}

impl Pool {
    fn make() -> Pool {
            Pool {
                rows: Vec::new(),
                cols: Vec::new(),
                nnz: 0,
                keys: Default::default(),
                clock: 0,
                clauses: Default::default(),
                tag: Default::default(),
                fresh: Vec::new(),
                first: Vec::new(),
                recheck: Vec::new(),
                u: f64::INFINITY,
                u_at: None,
                pos: 0,
                dead: None,
                cdead: None,
                memo: Default::default(),
                undo: Vec::new(),
                stamp: Vec::new(),
                now: 0,
                active: false,
                t_run: None,
                wait: None,
                hit: false,
                s: St::default(),
            }
    }

    fn begin_run(&mut self, p: &MipProblem) {
        if self.cols.len() < p.n {
            self.cols.resize(p.n, Vec::new());
        }
        let a = self.s.runs % every() == 0;
        self.s.runs += 1;
        self.s.active_runs += a as u64;
        if a && !self.active {
            self.reset_all();
        }
        self.active = a;
        self.t_run = Some(Instant::now());
    }

    fn end_run(&mut self) {
        if let Some(t) = self.t_run.take() {
            self.s.run_ns += t.elapsed().as_nanos() as u64;
        }
    }

    /// 覚えを全部捨て、次に全部の行を調べる
    fn reset_all(&mut self) {
        self.pos = 0;
        self.dead = None;
        self.cdead = None;
        self.memo.clear();
        self.undo.clear();
        self.first.clear();
        self.recheck.clear();
        self.fresh = (0..self.rows.len() as u32).collect();
        self.u_at = None;
    }

    /// 前に見てからの後戻りを取り込む
    fn sync(&mut self, low: usize) {
        self.pos = self.pos.min(low);
        if self.dead.is_some_and(|a| a > low) {
            self.dead = None;
            self.wait = None;
        }
        if self.cdead.is_some_and(|a| a > low) {
            self.cdead = None;
        }
        while self.undo.last().is_some_and(|e| e.0 > low) {
            let (_, k, old) = self.undo.pop().unwrap();
            match old {
                Some(v) => self.memo.insert(k, v),
                None => self.memo.remove(&k),
            };
        }
        while self.first.last().is_some_and(|e| e.0 > low) {
            self.recheck.push(self.first.pop().unwrap().1);
        }
        if self.u_at.is_some_and(|a| a > low) {
            self.u_at = None;
            for (r, w) in self.rows.iter().enumerate() {
                if w.base.is_some() && w.rhs(self.u) < w.rhs0 {
                    self.recheck.push(r as u32);
                }
            }
        }
    }

    /// 葉の LP を解いた
    fn on_leaf(&mut self, low: usize) {
        self.sync(low);
        self.s.leaves += 1;
        if self.active {
            self.s.dead_leaf += self.dead.is_some() as u64;
            self.s.casd[2] += (self.dead.is_none() && self.cdead.is_some()) as u64;
        }
    }

    /// 打ち切り値より良い解が出た
    fn on_sol(&mut self, low: usize) {
        self.sync(low);
        self.s.bad_sol += (self.active && (self.dead.is_some() || self.cdead.is_some())) as u64;
    }

    /// 葉の証明の行 `c x <= rhs` (今の境界で破れている) を溜める。`learned` は今の道が c-MIR の行を溜めに入れたか
    fn add(&mut self, p: &MipProblem, d: &Domain, c: Vec<(usize, f64)>, rhs: f64, learned: bool) {
        let t = Instant::now();
        let base = last_kind().limit.map(|lim| lim - rhs);
        let k = base.is_none() as usize;
        if let Some(x) = super::linlearn::check_sol().filter(|x| x.len() == p.n && base.is_none_or(|b| p.objective(x) - p.offset < b + rhs)) {
            let (a, m) = c.iter().fold((0.0f64, 0.0f64), |(a, m), &(j, v)| (a + v * x[j], m + (v * x[j]).abs()));
            self.s.chk[0] += 1;
            self.s.chk[1] += (a > rhs + 1e-6 * (1.0 + rhs.abs() + m)) as u64;
        }
        self.s.made[k] += 1;
        self.s.learned[k] += learned as u64;
        let (mut ni, mut nc, mut inf, mut proj) = (0u64, 0u64, false, 0.0f64);
        for &(j, a) in &c {
            if p.is_int[j] {
                ni += 1;
                proj += a * if a > 0.0 { d.lo[j] } else { d.up[j] };
            } else {
                nc += 1;
                let b = if a > 0.0 { p.col_lo[j] } else { p.col_up[j] };
                inf |= !b.is_finite();
                proj += a * b;
            }
        }
        self.s.ints += ni;
        self.s.ints_max = self.s.ints_max.max(ni);
        self.s.terms += c.len() as u64;
        self.s.conts += nc;
        self.s.cont_rows += (nc > 0) as u64;
        self.s.cont_inf += inf as u64;
        self.s.proj_ok += (nc > 0 && !inf && proj > rhs + 1e-6 * (1.0 + rhs.abs())) as u64;
        self.insert(c, rhs, base.map(|b| (1.0, b, false)), learned);
        self.s.ns += t.elapsed().as_nanos() as u64;
    }

    /// 根のカット ([`super::cutrow`]) を溜める
    fn add_cut(&mut self, p: &MipProblem, c: super::cutrow::Item) {
        if let Some(x) = super::linlearn::check_sol().filter(|x| x.len() == p.n && p.is_feasible(x, 1e-9) && p.objective(x) - p.offset < c.limit) {
            let (a, m) = c.coefs.iter().fold((0.0f64, 0.0f64), |(a, m), &(j, v)| (a + v * x[j], m + (v * x[j]).abs()));
            self.s.chk[0] += 1;
            self.s.chk[1] += (a > c.rhs + 1e-6 * (1.0 + c.rhs.abs() + m)) as u64;
        }
        let ni = c.coefs.iter().filter(|e| p.is_int[e.0]).count() as u64;
        self.s.made[1] += 1;
        self.s.ints += ni;
        self.s.ints_max = self.s.ints_max.max(ni);
        self.s.terms += c.coefs.len() as u64;
        self.s.conts += c.coefs.len() as u64 - ni;
        self.s.cont_rows += (ni < c.coefs.len() as u64) as u64;
        self.insert(c.coefs.to_vec(), c.rhs, None, false);
    }

    fn insert(&mut self, c: Vec<(usize, f64)>, rhs: f64, base: Option<(f64, f64, bool)>, learned: bool) {
        use std::hash::{Hash, Hasher};
        let mut hs = std::collections::hash_map::DefaultHasher::new();
        for &(j, a) in &c {
            (j, a.to_bits()).hash(&mut hs);
        }
        base.map_or(rhs, |b| b.1).to_bits().hash(&mut hs);
        if !self.keys.insert(hs.finish()) {
            self.s.dup += 1;
            return;
        }
        if self.rows.len() >= CAP_ROWS || self.nnz + c.len() > CAP_NNZ {
            self.reduce();
        }
        self.clock += 1;
        let r = self.rows.len() as u32;
        for &(j, a) in &c {
            self.cols[j].push(r << 1 | (a < 0.0) as u32);
        }
        self.nnz += c.len();
        self.rows.push(Row { coefs: c.into(), rhs0: rhs, base, learned, keep: false, ever: false, uses: 0, age: self.clock });
        self.fresh.push(r);
        self.s.max_rows = self.s.max_rows.max(self.rows.len() as u64);
        self.s.max_nnz = self.s.max_nnz.max(self.nnz as u64);
    }

    /// 使われた数の少ない (同じなら古い) 半分を捨てる
    fn reduce(&mut self) {
        let mut v = std::mem::take(&mut self.rows);
        v.sort_by(|a, b| b.uses.cmp(&a.uses).then(b.age.cmp(&a.age)));
        let k = v.len() / 2;
        self.s.evicted += (v.len() - k) as u64;
        v.truncate(k);
        self.nnz = 0;
        self.cols.iter_mut().for_each(Vec::clear);
        for (r, w) in v.iter_mut().enumerate() {
            w.uses = 0;
            self.nnz += w.coefs.len();
            for &(j, a) in w.coefs.iter() {
                self.cols[j].push((r as u32) << 1 | (a < 0.0) as u32);
            }
        }
        self.rows = v;
        self.first.clear();
        self.recheck.clear();
        self.fresh = (0..self.rows.len() as u32).collect();
    }

    /// 葉の証明の解析で学んだ節
    fn note_clause(&mut self, c: &[Lit]) {
        self.s.cl += 1;
        self.s.cl_len += c.len() as u64;
        self.s.cl_max = self.s.cl_max.max(c.len() as u64);
        self.clauses.insert(super::conflict_pool::clause_key(c));
    }

    fn is_leaf_clause(&self, c: &[Lit]) -> bool {
        self.clauses.contains(&super::conflict_pool::clause_key(c))
    }

    /// 節が 1 つ締めた (`leaf`: 葉の証明の節)
    fn note_prop(&self, leaf: bool) {
        self.tag[0].fetch_add(1, Relaxed);
        self.tag[1].fetch_add(leaf as u64, Relaxed);
    }

    /// 今の道の衝突。`proof`: 葉の証明の行そのもの、`clause`: 破れた節
    fn on_conflict(&mut self, low: usize, proof: bool, clause: Option<&[Lit]>) {
        self.sync(low);
        self.s.conf += 1;
        self.s.conf_proof += proof as u64;
        self.s.conf_leafcl += clause.is_some_and(|c| self.is_leaf_clause(c)) as u64;
        if self.active {
            self.s.dead_conf += self.dead.is_some() as u64;
            self.hit = self.dead.is_some() && self.wait.is_some();
            self.s.casd[1] += (self.dead.is_none() && self.cdead.is_some()) as u64;
        }
    }

    /// 今の道の伝播が固定点に着いた節点 (矛盾なし) で、溜めた行を調べる。`u` は今の打ち切り値
    fn check(&mut self, d: &Domain, low: usize, p: &MipProblem, u: f64, dep: usize) -> Option<(Vec<(usize, f64)>, f64)> {
        let dep = match dep {
            0 | 1 => dep,
            2..=4 => 2,
            _ => 3,
        };
        let t0 = Instant::now();
        self.sync(low);
        if !self.active {
            return None;
        }
        self.s.fix += 1;
        if self.dead.is_some() {
            self.s.dead_fix += 1;
            return None;
        }
        self.s.casd[0] += self.cdead.is_some() as u64;
        let at = d.stack_len();
        self.now += 1;
        let now = self.now;
        self.stamp.resize(self.rows.len(), 0);
        let mut cand: Vec<(u32, u8)> = Vec::new();
        let fresh = std::mem::take(&mut self.fresh);
        let re = std::mem::take(&mut self.recheck);
        let mut push = |stamp: &mut Vec<u64>, r: u32, src: u8| {
            if stamp[r as usize] != now {
                stamp[r as usize] = now;
                cand.push((r, src));
            }
        };
        for (j, up, _) in d.changes_since(self.pos) {
            if let Some(rs) = self.cols.get(j) {
                for &e in rs {
                    if (e & 1 == 1) == up {
                        push(&mut self.stamp, e >> 1, 0);
                    }
                }
            }
        }
        for &r in &fresh {
            push(&mut self.stamp, r, 1);
        }
        for &r in &re {
            push(&mut self.stamp, r, 2);
        }
        if u < self.u {
            if self.u.is_finite() && self.rows.iter().any(|w| w.base.is_some()) {
                self.s.retarget += 1;
                for (r, w) in self.rows.iter().enumerate() {
                    if w.base.is_some() {
                        push(&mut self.stamp, r as u32, 3);
                    }
                }
                self.u_at = Some(at);
            }
            self.u = u;
        }
        for r in fresh.into_iter().chain(re) {
            self.first.push((at, r));
        }
        let u = self.u;
        let cf = d.cont_step();
        let (mut out, mut out0) = (Vec::new(), Vec::new());
        // 矛盾: (締め直しが要るか, 行, 触れた訳)
        let mut conf: Option<(bool, u32, u8)> = None;
        let mut conf_keep = false;
        let mut tight: Vec<(usize, bool, f64, bool, u32, u8)> = Vec::new();
        for (r, src) in cand {
            let w = &self.rows[r as usize];
            let rhs = w.rhs(u);
            self.s.checks += 1;
            self.s.check_terms += w.coefs.len() as u64;
            // 残す形では、初めて調べる手間と、残った行の手間だけがかかる
            if w.keep || src == 1 {
                self.s.keep_terms += w.coefs.len() as u64;
            }
            let bad = probe(d, p, &w.coefs, rhs, cf, &mut out);
            if !bad && out.is_empty() {
                continue;
            }
            let moved = rhs < w.rhs0;
            let bad0 = moved && probe(d, p, &w.coefs, w.rhs0, cf, &mut out0);
            if bad {
                let rt = moved && !bad0;
                if conf.is_none_or(|c| c.0 && !rt) {
                    conf = Some((rt, r, src));
                }
                conf_keep |= w.keep || src == 1;
                if !rt && conf_keep {
                    break;
                }
                continue;
            }
            for &(j, up, v) in &out {
                let rt = moved && !out0.iter().any(|&(k, q, v0)| k == j && q == up && if up { v0 <= v + 1e-9 } else { v0 >= v - 1e-9 });
                tight.push((j, up, v, rt, r, src));
            }
        }
        self.pos = at;
        if let Some((rt, r, src)) = conf {
            let w = &mut self.rows[r as usize];
            w.uses += 1;
            self.s.ever += !w.ever as u64;
            w.ever = true;
            self.s.kept += (src == 1 && !w.keep) as u64;
            w.keep |= src == 1;
            self.s.keep_sc += conf_keep as u64;
            self.s.sc[w.base.is_none() as usize][rt as usize] += 1;
            self.s.sc_src[src as usize] += 1;
            self.s.sc_learned += w.learned as u64;
            let rhs = w.rhs(u);
            let proj: f64 = w.coefs.iter().map(|&(j, a)| a * match (p.is_int[j], a > 0.0) { (true, true) => d.lo[j], (true, false) => d.up[j], (false, true) => p.col_lo[j], (false, false) => p.col_up[j] }).sum();
            self.s.sc_proj += (proj > rhs + 1e-6 * (1.0 + rhs.abs())) as u64;
            self.dead = Some(at);
            self.wait = None;
            self.s.sc_dep[dep] += 1;
            let row = self.rows[r as usize].coefs.to_vec();
            self.s.ns += t0.elapsed().as_nanos() as u64;
            return Some((row, rhs));
        }
        let (mut any, mut any0) = (false, false);
        // 同じ境界を締める行のうち、残す形の行でも同じだけ締まるもの
        let mut kb: HashMap<(usize, bool), f64> = Default::default();
        for &(j, up, v, _, r, src) in &tight {
            if self.rows[r as usize].keep || src == 1 {
                let e = kb.entry((j, up)).or_insert(v);
                *e = if up { e.min(v) } else { e.max(v) };
            }
        }
        for (j, up, v, rt, r, src) in tight {
            let old = self.memo.get(&(j, up)).copied();
            if old.is_some_and(|o| if up { v >= o - 1e-9 } else { v <= o + 1e-9 }) {
                continue;
            }
            self.undo.push((at, (j, up), old));
            self.memo.insert((j, up), v);
            let w = &mut self.rows[r as usize];
            w.uses += 1;
            if p.is_int[j] {
                self.s.ever += !w.ever as u64;
                w.ever = true;
                self.s.kept += (src == 1 && !w.keep) as u64;
                w.keep |= src == 1;
                self.s.keep_st += kb.get(&(j, up)).is_some_and(|&b| if up { b <= v + 1e-9 } else { b >= v - 1e-9 }) as u64;
                self.s.st[w.base.is_none() as usize][rt as usize] += 1;
                self.s.st_learned += w.learned as u64;
                self.s.st_dep[dep] += 1;
                any = true;
                any0 |= !rt;
            } else {
                self.s.st_cont += 1;
            }
        }
        self.s.st_fix += any as u64;
        self.s.ns += t0.elapsed().as_nanos() as u64;
        let run = self.s.run_ns + self.t_run.map_or(0, |t| t.elapsed().as_nanos() as u64);
        if any && self.cdead.is_none() && self.s.cas_ns * 10 <= run {
            let t = Instant::now();
            let mut d2 = d.clone();
            let memo = &self.memo;
            let f = super::domain::own(move || {
                d2.set_external(true);
                let mut m: Vec<(&(usize, bool), &f64)> = memo.iter().collect();
                m.sort_by_key(|e| *e.0);
                for (&(j, up), &v) in m {
                    if up {
                        d2.tighten_upper(p, j, v);
                    } else {
                        d2.tighten_lower(p, j, v);
                    }
                }
                d2.infeasible || !d2.propagate(p)
            });
            let bad = std::thread::scope(|s| s.spawn(f).join().unwrap_or(false));
            self.s.cas += 1;
            if bad {
                self.s.cas_conf += 1;
                self.s.cas_conf_rt += !any0 as u64;
                self.cdead = Some(at);
            }
            self.s.cas_ns += t.elapsed().as_nanos() as u64;
        }
        None
    }

    fn report(&self, kind: &str, lin: [u64; 3]) {
        let s = &self.s;
        if s.leaves == 0 && self.clock == 0 {
            return;
        }
        let t = [self.tag[0].load(Relaxed), self.tag[1].load(Relaxed)];
        eprintln!(
            "LEAFROW: {{\"kind\": \"{kind}\", \"who\": \"{}\", \"rows\": {}, \"kept\": {}, \"keep_sc\": {}, \"keep_st\": {}, \"keep_terms\": {}, \"ever\": {}, \"leaves\": {}, \"runs\": {}, \"active_runs\": {}, \"made\": {:?}, \"learned\": {:?}, \"dup\": {}, \"evicted\": {}, \"max_rows\": {}, \"max_nnz\": {}, \"ints\": {}, \"ints_max\": {}, \"terms\": {}, \"cont_rows\": {}, \"conts\": {}, \"cont_inf\": {}, \"proj_ok\": {}, \"cl\": {}, \"cl_len\": {}, \"cl_max\": {}, \"conf\": {}, \"conf_leafcl\": {}, \"conf_proof\": {}, \"lin_leaf\": {:?}, \"prop_cl\": {}, \"prop_leafcl\": {}, \"fix\": {}, \"sc\": {:?}, \"sc_src\": {:?}, \"sc_learned\": {}, \"sc_proj\": {}, \"dead\": [{}, {}, {}], \"bad_sol\": {}, \"chk\": {:?}, \"st\": {:?}, \"st_cont\": {}, \"st_fix\": {}, \"st_learned\": {}, \"cas\": [{}, {}, {}], \"cas_dead\": {:?}, \"retarget\": {}, \"checks\": {}, \"check_terms\": {}, \"secs\": {:.4}, \"cas_secs\": {:.4}, \"run_secs\": {:.4}, \"sc_dep\": {:?}, \"st_dep\": {:?}, \"sh\": {:?}, \"pair\": {:?}}}",
            std::thread::current().name().unwrap_or("?"), self.clock, s.kept, s.keep_sc, s.keep_st, s.keep_terms, s.ever, s.leaves, s.runs, s.active_runs, s.made, s.learned, s.dup, s.evicted, s.max_rows, s.max_nnz, s.ints, s.ints_max, s.terms,
            s.cont_rows, s.conts, s.cont_inf, s.proj_ok, s.cl, s.cl_len, s.cl_max, s.conf, s.conf_leafcl, s.conf_proof, lin, t[0], t[1], s.fix, s.sc, s.sc_src, s.sc_learned, s.sc_proj,
            s.dead_fix, s.dead_conf, s.dead_leaf, s.bad_sol, s.chk, s.st, s.st_cont, s.st_fix, s.st_learned, s.cas, s.cas_conf, s.cas_conf_rt, s.casd, s.retarget, s.checks, s.check_terms,
            s.ns as f64 * 1e-9, s.cas_ns as f64 * 1e-9, s.run_ns as f64 * 1e-9, s.sc_dep, s.st_dep, s.sh, s.pair
        );
    }
}

/// 探索役が持つ影の溜め: 葉の行と、比べる相手の木の行 (刈ったノードの LP の被約費用の行。`ENOMOTO_MIP_DEBUG_LEAFROW_TREE`)
pub(crate) struct LeafRow {
    leaf: Pool,
    tree: Option<Pool>,
    /// 根のカットの種類ごとの溜め ([`super::cutrow`])。あるときは葉の行を溜めない
    cuts: Vec<Pool>,
    /// 問題の (番地, 列, 行) とその指紋、取り込んだ数
    sig: Option<((usize, usize, usize), u64)>,
    from: usize,
    /// 今の道の学んだ節の [数, 長さの和, 段の和]、影の矛盾の解析に使った秒
    cl: [u64; 3],
    ana_ns: u64,
    /// 今の道の知識の [手間, 成果] ([`Self::set_others`])
    others: [u64; 2],
}

/// 木の行も影で溜めるか (複数スレッドだけ。既定の `RCROW=re` は根の LP の行しか作らないので、`=1` と同じ所で作って影の溜めだけに入れる)
pub(crate) fn tree_on() -> bool {
    every() > 0 && env_str!("ENOMOTO_MIP_DEBUG_LEAFROW_TREE").is_some_and(|v| !matches!(v, "" | "0" | "off"))
}

impl LeafRow {
    pub(crate) fn make() -> Option<Box<LeafRow>> {
        // 試作とは同じ後戻りの印 ([`Domain::take_low_water_lr`]) を使うので、一緒には回さない
        (every() > 0 && mode().is_none()).then(|| Box::new(LeafRow { leaf: Pool::make(), tree: tree_on().then(Pool::make), cuts: if super::cutrow::on() { super::cutrow::NAMES.iter().map(|_| Pool::make()).collect() } else { Vec::new() }, sig: None, from: 0, cl: [0; 3], ana_ns: 0, others: [0; 2] }))
    }
    fn each(&mut self) -> impl Iterator<Item = &mut Pool> {
        std::iter::once(&mut self.leaf).chain(self.tree.as_mut()).chain(self.cuts.iter_mut())
    }
    pub(crate) fn begin_run(&mut self, p: &MipProblem) {
        self.each().for_each(|q| q.begin_run(p));
        if self.cuts.is_empty() {
            return;
        }
        let k = (p as *const MipProblem as usize, p.n, p.m);
        if self.sig.is_none_or(|s| s.0 != k) {
            let s = super::cutrow::sig(p);
            if self.sig.is_some_and(|o| o.1 != s) {
                self.from = 0;
                for q in self.cuts.iter_mut() {
                    let s = std::mem::take(&mut q.s);
                    *q = Pool::make();
                    q.s = s;
                    q.begin_run(p);
                }
            }
            self.sig = Some((k, s));
        }
        let v = super::cutrow::since(self.sig.unwrap().1, self.from);
        self.from += v.len();
        for c in v {
            self.cuts[c.kind as usize].add_cut(p, c);
        }
    }
    pub(crate) fn end_run(&mut self) {
        self.each().for_each(Pool::end_run);
    }
    pub(crate) fn on_leaf(&mut self, d: &mut Domain) {
        let low = d.take_low_water_lr();
        self.each().for_each(|q| q.on_leaf(low));
    }
    pub(crate) fn on_sol(&mut self, d: &mut Domain) {
        let low = d.take_low_water_lr();
        self.each().for_each(|q| q.on_sol(low));
    }
    pub(crate) fn add(&mut self, p: &MipProblem, d: &Domain, c: Vec<(usize, f64)>, rhs: f64, learned: bool) {
        if self.cuts.is_empty() {
            self.leaf.add(p, d, c, rhs, learned);
        }
    }
    /// 木の行を足す (`u` は今の打ち切り値)。足した後の、影の溜めが何か出した回数を返す (行を作る取り分の勘定用)
    pub(crate) fn add_tree(&mut self, rows: Vec<super::rcrow::RcRow>, u: f64) -> u64 {
        let Some(q) = self.tree.as_mut() else { return 0 };
        for r in rows {
            let rhs = super::rcrow::rhs_at(r.scale, r.base, r.int_rhs, u);
            if rhs.is_finite() && r.coefs.iter().all(|&(j, _)| j < q.cols.len()) {
                q.insert(r.coefs, rhs, Some((r.scale, r.base, r.int_rhs)), false);
            }
        }
        q.s.sc.iter().chain(q.s.st.iter()).flatten().sum()
    }
    pub(crate) fn note_clause(&mut self, c: &[Lit]) {
        self.leaf.note_clause(c);
    }
    pub(crate) fn is_leaf_clause(&self, c: &[Lit]) -> bool {
        self.leaf.is_leaf_clause(c)
    }
    pub(crate) fn note_prop(&self, leaf: bool) {
        self.leaf.note_prop(leaf);
    }
    pub(crate) fn on_conflict(&mut self, d: &mut Domain, proof: bool, clause: Option<&[Lit]>) {
        let low = d.take_low_water_lr();
        self.each().for_each(|q| q.on_conflict(low, proof, clause));
    }
    /// 返すのは、根のカットの影の矛盾の (種類, 行, 右辺)
    pub(crate) fn check(&mut self, d: &mut Domain, p: &MipProblem, u: f64, dep: usize) -> Vec<(usize, Vec<(usize, f64)>, f64)> {
        let low = d.take_low_water_lr();
        let k0 = 1 + self.tree.is_some() as usize;
        self.each().enumerate().filter_map(|(k, q)| q.check(d, low, p, u, dep).filter(|_| k >= k0).map(|(c, r)| (k - k0, c, r))).collect()
    }
    /// 影の矛盾の解析に、LCG の秒の 1 割まで使ってよいか
    pub(crate) fn ana_ok(&self) -> bool {
        self.ana_ns * 10 <= self.leaf.s.run_ns + self.leaf.t_run.map_or(0, |t| t.elapsed().as_nanos() as u64)
    }
    /// 影の矛盾 `k` を解析した: 節の長さ・段の数 (上限を越えたら決定の否定で `over`)
    pub(crate) fn note_shadow(&mut self, k: usize, len: u64, lbd: u64, over: bool, ns: u64) {
        self.ana_ns += ns;
        let q = &mut self.cuts[k];
        for (a, b) in q.s.sh.iter_mut().zip([1, len, lbd, over as u64]) {
            *a += b;
        }
        q.wait = Some((len, lbd));
    }
    /// 今の道の衝突から学んだ節 (長さ・段の数)
    pub(crate) fn note_learned(&mut self, len: u64, lbd: u64) {
        for (a, b) in self.cl.iter_mut().zip([1, len, lbd]) {
            *a += b;
        }
        for q in self.cuts.iter_mut() {
            if std::mem::take(&mut q.hit) {
                let (l, b) = q.wait.take().unwrap();
                for (a, v) in q.s.pair.iter_mut().zip([1, l, b, len, lbd, (l < len) as u64, (l > len) as u64]) {
                    *a += v;
                }
            }
        }
    }
    pub(crate) fn set_others(&mut self, work: u64, gain: u64) {
        self.others[0] += work;
        self.others[1] = gain;
    }
    pub(crate) fn report(&self, lin: [u64; 3]) {
        self.leaf.report("leaf", lin);
        if let Some(q) = &self.tree {
            q.report("tree", [0; 3]);
        }
        for (k, q) in self.cuts.iter().enumerate() {
            if q.clock > 0 {
                q.report(super::cutrow::NAMES[k], [0; 3]);
            }
        }
        if self.cuts.iter().any(|q| q.clock > 0) {
            eprintln!(
                "CUTROW: {{\"who\": \"{}\", \"cl\": {:?}, \"others\": {:?}, \"ana_secs\": {:.4}, \"run_secs\": {:.4}, \"conf\": {}, \"fix\": {}}}",
                std::thread::current().name().unwrap_or("?"), self.cl, self.others, self.ana_ns as f64 * 1e-9, self.leaf.s.run_ns as f64 * 1e-9, self.leaf.s.conf, self.leaf.s.fix
            );
        }
    }
}
