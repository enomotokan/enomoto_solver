//! 試作 `ENOMOTO_MIP_UTRY` (既定は切。記録は analysis/boundtry_20261229 の 12・13 節): 今の下界のすぐ上の値 U について
//! 「目的 ≤ U の解はない」を、**元の問題に行「目的 ≤ U」を足して前処理からやり直す**短い求解で示し、下界を上げる。
//!
//! - 1 回の試し ([`run`]) は別のスレッドで回して終わりを待つ (スレッドごとの状態を本体と混ぜない)。前処理 → 根の LP → 根のカット →
//!   素直なカットの繰り返し (`FORMSTAGE` の `S`) → LCG (同 `L`) で終わり、木には入らない。
//! - 示せたのは「目的 ≤ U の解はない」だけで、試しの中の固定・カット・学んだ節は本体に持ち帰らない。見つけた解は元の問題で確かめて持ち帰る。
//! - いつ・どの幅で試すかは本体の木の切れ目で決める ([`super::solver::Solver`] の `utry_tick`)。
//! - 最初の 1 回は最初の根のカットのループの直後 (手間はそこまでの求解の手間まで)、後は木の切れ目。試しの手間の合計は本体の手間までで、
//!   暫定解がない間は最初の 1 回だけ (12.6 節)。
//! - 複数スレッドの形 ([`Shared`]、13 節): 決まった番号の従 1 本が、木の下界が動かない間だけ役に就いて試しを回す。残りは木と解探しを続ける。
//!   示した下界は全スレッドが行「目的 ≥ L」として伝播と刈り込みに使う。
//! - 値の文字: `h` = 試しの中で根のヒューリスティクスも回す、`v` = 試しの中のログも出す、`F` = 待ちと比べを飛ばして必ず試す (fuzz 用)。ほかの値は印だけ。

use super::problem::MipProblem;
use super::solver::{MipParams, MipResult, MipStatus};
use std::cell::{Cell, RefCell};
use std::sync::atomic::AtomicU64;
use std::sync::{Arc, Mutex, OnceLock};
use std::time::Instant;

fn val() -> Option<&'static str> {
    env_str!("ENOMOTO_MIP_UTRY").filter(|v| !matches!(*v, "" | "0" | "off"))
}

pub(super) fn on() -> bool {
    val().is_some()
}

pub(super) fn has(c: char) -> bool {
    val().is_some_and(|v| v.contains(c))
}

/// 試しの中の求解が見る値
#[derive(Clone, Copy)]
pub(super) struct Kid {
    /// 予算 (手間の秒)
    pub b: f64,
    pub u: f64,
    /// 試しの手間の合計を b までに抑えるか (最初の 1 回)
    pub cap: bool,
}

/// 1 回の試しの結果
#[derive(Default)]
pub(super) struct Out {
    pub proved: bool,
    pub sol: Option<(f64, Vec<f64>)>,
    /// 手間の秒と壁時計の秒
    pub work: f64,
    pub secs: f64,
    /// 終わった段 (`P` 前処理から根のカットまで・`S`・`L`)
    pub stage: char,
}

/// 本体の勘定 (再スタートを越えて持ち越す)。手間はどれも 1e9 手間 = 1 秒
pub(super) struct St {
    pub orig: Arc<MipProblem>,
    /// 求解の始めの手間
    pub base: f64,
    pub init: bool,
    /// 木に入ったか
    pub in_tree: bool,
    /// 予算、1 回の手間の見込み、試しに使った手間の合計、そのうち最後に当たるまでの分
    pub b: f64,
    pub c: f64,
    pub spent: f64,
    pub t_hit: f64,
    /// 試した数・当たった数・続けて外れた数
    pub n: f64,
    pub h: f64,
    pub k: i32,
    /// 今の幅、外れた U の最小、解のある U の最小
    pub w: f64,
    /// 最後に当たった幅
    pub w_hit: f64,
    pub fail: f64,
    pub hard: f64,
    /// 前の試しの後 (か木の始め) の、木の手間と下界
    pub mark: (f64, f64),
    /// 木の伸びを測る区切り 2 つ (手間, 下界): 1 つ前と今
    pub win: [(f64, f64); 2],
    /// 木の重みの減りを測る起点 (手間, 残りの重み) と、前に見た重み
    pub tree: (f64, f64, f64),
    /// 示した下界の最大、もう試すものがないか
    pub lb: f64,
    pub done: bool,
    pub best: Option<(f64, Vec<f64>)>,
}

impl St {
    /// 次の試しの前に木を回す手間: 空振りが続くほど倍々に延び、当たりを出した分 `t_hit` は差し引く
    pub fn wait(&self) -> f64 {
        (self.c * f64::from(2.0f32.powi(self.k.min(60))) - self.t_hit).max(0.0)
    }

    /// 当たりの見込み
    pub fn p(&self) -> f64 {
        (self.h + 1.0) / (self.n + 2.0)
    }

    /// 試しの結果を勘定に入れる。`u` は試した U、`got` は示せたときの下界、`l` は試す前の下界、`mn` は最小の幅、`z` は暫定解の値
    /// (なければ +inf)。幅は対数の目盛りで動かす: 当たれば max(2 倍, 暫定解までの差との相乗平均)、外れれば min(半分, 前に当たった幅との相乗平均)
    pub fn note(&mut self, o: &Out, u: f64, got: f64, l: f64, mn: f64, z: f64) {
        self.n += 1.0;
        self.spent += o.work;
        self.c = o.work.max(1e-9);
        let least = self.w <= mn * (1.0 + 1e-9);
        if o.proved {
            self.h += 1.0;
            self.k = 0;
            self.t_hit = self.spent;
            self.lb = self.lb.max(got);
            self.w_hit = self.w;
            let gap = z - got;
            let far = if gap.is_finite() && gap > 0.0 { (self.w * gap).sqrt() } else { 0.0 };
            self.w = if self.fail == f64::INFINITY { (self.w * 2.0).max(far) } else { ((self.fail - got) / 2.0).max(mn) };
            return;
        }
        self.k += 1;
        if o.sol.is_some() {
            self.hard = self.hard.min(u);
            self.fail = self.fail.min(u);
        }
        if least {
            // 最小の幅で外れた: 予算を 2 倍にして同じ U をもう一度 (次の 1 回の手間の見込みも 2 倍)。解があるなら終わり
            if self.hard <= u {
                self.done = true;
            }
            self.b *= 2.0;
            self.c *= 2.0;
        } else {
            self.fail = self.fail.min(u);
            self.w = ((u - l) / 2.0).min((self.w * self.w_hit.max(mn)).sqrt()).max(mn);
        }
    }
}

/// 複数スレッドの本体の勘定と、示した下界・見つけた解の口。手間の単位はスレッドの秒 (壁時計の秒 × 回しているスレッドの数)。
/// 主が求解の始めに作り、再スタートを越えて同じものを使う
pub(super) struct Shared {
    pub st: Mutex<St>,
    pub t0: Instant,
    /// 木を最初に始めた時刻と木のスレッドの数
    pub tree: OnceLock<(Instant, f64)>,
    pub deadline: Option<Instant>,
    /// 示した下界と、見つけた解の値 (f64 のビット)
    pub lb: AtomicU64,
    pub z: AtomicU64,
    pub verbose: bool,
}

impl Shared {
    /// 木が使った手間: 木を始めてからの全スレッドの秒から、試しの秒を引く
    pub fn tree_work(&self, spent: f64) -> f64 {
        self.tree.get().map_or(0.0, |(t, k)| (t.elapsed().as_secs_f64() * k - spent).max(0.0))
    }
}

thread_local! {
    pub(super) static SH: RefCell<Option<Arc<Shared>>> = const { RefCell::new(None) };
    pub(super) static ST: RefCell<Option<Box<St>>> = const { RefCell::new(None) };
    static KID: Cell<Option<Kid>> = const { Cell::new(None) };
    static STAGE: Cell<char> = const { Cell::new('P') };
}

/// 試しの中の求解か
#[inline]
pub(super) fn kid() -> Option<Kid> {
    if on() { KID.with(|k| k.get()) } else { None }
}

/// 試しの中: 着いた段
pub(super) fn stage(c: char) {
    STAGE.with(|s| s.set(c));
}

/// 本体の求解の始めと終わり (一番外の [`super::solve_problem`]) に置く
pub(super) fn begin(p: &MipProblem) {
    ST.with(|s| *s.borrow_mut() = Some(Box::new(fresh(p))));
}

/// 複数スレッドの形の [`begin`]
pub(super) fn begin_mt(p: &MipProblem, deadline: Option<Instant>, verbose: bool) {
    let sh = Shared {
        st: Mutex::new(fresh(p)),
        t0: Instant::now(),
        tree: OnceLock::new(),
        deadline,
        lb: AtomicU64::new(f64::NEG_INFINITY.to_bits()),
        z: AtomicU64::new(f64::INFINITY.to_bits()),
        verbose,
    };
    SH.with(|s| *s.borrow_mut() = Some(Arc::new(sh)));
}

fn fresh(p: &MipProblem) -> St {
    St {
        orig: Arc::new(p.clone()),
        base: crate::ticks::total(),
        init: false,
        in_tree: false,
        b: 0.0,
        c: 0.0,
        spent: 0.0,
        t_hit: 0.0,
        n: 0.0,
        h: 0.0,
        k: 0,
        w: 0.0,
        w_hit: 0.0,
        fail: f64::INFINITY,
        hard: f64::INFINITY,
        mark: (0.0, f64::NEG_INFINITY),
        win: [(0.0, f64::NEG_INFINITY); 2],
        tree: (0.0, 0.0, 0.0),
        lb: f64::NEG_INFINITY,
        done: false,
        best: None,
    }
}

/// 本体の終わり: 示した下界と、見つけた一番良い解 (値, 元の空間の点)
pub(super) fn end() -> Option<(f64, Option<(f64, Vec<f64>)>)> {
    if let Some(sh) = SH.with(|s| s.borrow_mut().take()) {
        let mut st = sh.st.lock().unwrap();
        return Some((st.lb, st.best.take()));
    }
    ST.with(|s| s.borrow_mut().take()).map(|st| (st.lb, st.best))
}

/// 元の問題 `p` に行「目的 ≤ u」を足した問題
pub(super) fn with_row(p: &MipProblem, u: f64) -> MipProblem {
    let (mut rows, mut lo, mut up) = (p.rows.clone(), p.row_lo.clone(), p.row_up.clone());
    rows.push((0..p.n).filter(|&j| p.cost[j] != 0.0).map(|j| (j, p.cost[j])).collect());
    lo.push(f64::NEG_INFINITY);
    up.push(u - p.offset);
    MipProblem::from_rows(p.col_lo.clone(), p.col_up.clone(), p.cost.clone(), p.offset, p.sense_sign, p.is_int.clone(), rows, lo, up)
}

/// 1 回の試し: 「目的 ≤ `k.u`」を足した問題を、打ち切り値 `cut` で根だけ解く。`left` は残りの壁時計の秒。
/// `pool` は複数スレッドの本体の木 (終われば試しも止める)
pub(super) fn run(p: &MipProblem, k: Kid, cut: f64, params: &MipParams, left: f64, pool: Option<Arc<super::solver::WorkPool>>) -> Out {
    let t = Instant::now();
    let q = with_row(p, k.u);
    let child = MipParams {
        time_limit: left,
        tl_base: left,
        wall_end: None,
        node_limit: u64::MAX,
        rel_gap: 0.0,
        abs_gap: 1e-9,
        verbose: has('v'),
        threads: 1,
        restarts: 0,
        cutoff: cut,
        sub_outer: true,
        skip_heurs: if has('h') { params.skip_heurs } else { u64::MAX },
        chain_id: 0,
        ..*params
    };
    let (token, deadline, ih) = (crate::cancel::current(), crate::cancel::deadline(), crate::cancel::inherit());
    let job = move || {
        super::solver::set_role_pool(pool);
        crate::solvestack::enter(super::SOLVE_STACK);
        KID.with(|c| c.set(Some(k)));
        super::solver::MIP_THREADS_SOLVE.with(|c| c.set(1));
        let r: MipResult = crate::cancel::with_deadline(deadline, || crate::cancel::with_token(token, || ih.run(|| super::compsplit::with_one_thread_lp(|| super::solve_problem(&q, child, true)))));
        KID.with(|c| c.set(None));
        // 止められた求解の「実行不能」は使わない
        let cut_short = crate::cancel::is_cancelled() || crate::cancel::halt_requested();
        (r, crate::ticks::total() * 1e-9, STAGE.with(|s| s.get()), cut_short)
    };
    let h = std::thread::Builder::new().name("enomoto-utry".into()).stack_size(super::SOLVE_STACK).spawn(super::domain::own(job));
    let mut o = Out { stage: '-', ..Default::default() };
    if let Some((r, work, stage, cut_short)) = h.ok().and_then(|h| h.join().ok()) {
        o.proved = !cut_short && (r.status == MipStatus::Infeasible || (r.status == MipStatus::Optimal && r.objective.is_none_or(|z| z >= cut)));
        // 解は元の問題で確かめる
        o.sol = r.x.filter(|x| x.len() == p.n && p.is_feasible(x, 1e-6)).map(|x| (p.objective(&x), x));
        // 示したと言いながら U 以下の解があるなら、示したことにしない
        if o.sol.as_ref().is_some_and(|(z, _)| *z <= k.u) {
            o.proved = false;
        }
        (o.work, o.stage) = (work, stage);
    }
    o.secs = t.elapsed().as_secs_f64();
    o
}

#[cfg(test)]
mod tests {
    use super::*;

    fn st() -> St {
        begin(&MipProblem::from_rows(vec![0.0], vec![1.0], vec![2.0], 3.0, 1.0, vec![true], vec![], vec![], vec![]));
        let mut s = *ST.with(|s| s.borrow_mut().take()).unwrap();
        (s.b, s.c, s.w) = (4.0, 4.0, 1.0);
        s
    }

    fn out(proved: bool, work: f64) -> Out {
        Out { proved, work, ..Default::default() }
    }

    #[test]
    fn the_objective_row_uses_the_offset() {
        let s = st();
        let q = with_row(&s.orig, 4.0);
        assert_eq!((q.m, q.rows[0].to_vec(), q.row_up[0]), (1, vec![(0, 2.0)], 1.0));
    }

    /// 当たった直後は待たず幅は 2 倍、最小の幅の空振りは待ちが 1 回ごとに 4 倍 (手間の見込みと指数がそれぞれ 2 倍)
    #[test]
    fn waiting_grows_only_with_misses() {
        let mut s = st();
        assert_eq!(s.wait(), 4.0);
        s.note(&out(true, 3.0), 10.0, 11.0, 10.0, 1.0, f64::INFINITY);
        assert_eq!((s.wait(), s.w, s.lb), (0.0, 2.0, 11.0));
        // 広げた幅の空振り: 幅を半分に、当たりに使った 3 秒を待ちから引く
        s.note(&out(false, 3.0), 13.0, 13.0, 11.0, 1.0, f64::INFINITY);
        assert_eq!((s.w, s.fail, s.wait()), (1.0, 13.0, 3.0));
        s.note(&out(false, 3.0), 12.0, 12.0, 11.0, 1.0, f64::INFINITY);
        assert_eq!((s.b, s.wait()), (8.0, 21.0));
        s.note(&out(false, 6.0), 12.0, 12.0, 11.0, 1.0, f64::INFINITY);
        assert_eq!((s.b, s.wait()), (16.0, 93.0));
    }

    /// 最小の幅の U に解があれば、もう試さない
    #[test]
    fn a_solution_at_the_least_width_ends_the_tries() {
        let mut s = st();
        s.note(&Out { sol: Some((10.0, vec![])), ..out(false, 1.0) }, 10.0, 11.0, 10.0, 1.0, f64::INFINITY);
        assert!(s.done);
    }

    /// 暫定解までの差が大きければ、幅は相乗平均で一気に広がり、外れたら前に当たった幅との相乗平均に戻る
    #[test]
    fn the_width_moves_on_a_log_scale() {
        let mut s = st();
        s.note(&out(true, 1.0), 10.0, 11.0, 10.0, 1.0, 10011.0);
        assert_eq!(s.w, 100.0);
        s.note(&out(false, 1.0), 111.0, 111.0, 11.0, 1.0, 10011.0);
        assert_eq!((s.w, s.fail), (10.0, 111.0));
    }
}
