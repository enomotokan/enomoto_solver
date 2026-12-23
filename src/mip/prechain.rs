//! 試作 `ENOMOTO_MIP_PRECHAIN` (既定では使わない。analysis/prechain_20261110.md): 前処理と FJ・Local-MIP を並べて回し、暫定解と境界を
//! 互いに渡し続ける (docs/backlog.md の「根の前のスレッドの割り当て」の案 1〜3)。
//!
//! 流れ (値の文字で段を選ぶ。`1` は `ebi`):
//! - `e`: 前処理の軽い縮約の後、プロービングなど重い前処理の前に ([`super::presolve_mip_depth`] の LP による固定の前)、
//!   与えられたスレッド数 − 1 本で FJ・Local-MIP を回し始める (種を変えて複数本)。根に入ったら主の根の FJ・Local-MIP のスレッドは
//!   立てず、このスレッドを `ENOMOTO_T_MIP_PRECHAIN_ROOT_KEEP` (1) 本に減らして続ける。根の問題 (対称性の行を足す前の問題) が届いたら
//!   次の区切りで乗り換える (前処理は列の番号を保つので、解は固定された列を根の問題の値にそろえて写す)。
//! - `b`: 暫定解が良くなったら目的の行 `c x <= z - δ` を足した伝播で境界を締め、FJ の範囲を狭める。根に入ってからは主の大域的な
//!   境界 (被約費用による固定など) も渡す。締めた範囲は今の暫定解を外すので、FJ にだけ使い、暫定解から磨く Local-MIP には渡さない。
//! - `i`: スレッドの間と、主 → スレッドの向きに暫定解を渡す (Local-MIP の [`super::localmip::LocalMip::inject`])。
//! - `r`: 根のカットのループの終わりで止めず、再スタートの後の根でも続ける (再スタートの前処理で縮んだ問題に乗り換え、主の
//!   大域的な境界・暫定解を受け取り続ける)。木に入ったら止める。
//! - `R` (`r` を含む。RESTCHAIN、analysis/restchain_20261111.md): `r` に加えて、(1) 根のカットのループの後も打ち切りを延ばして
//!   再スタートの判定 (木に入る直前) まで回し、木に入るときに止める。(2) 再スタートの後の根でスレッドが終わっていれば (打ち切りに
//!   達した・木の中の再スタート)、再スタートの前処理で縮んだ問題で立て直す。(3) 根の終わりの被約費用による固定の後にも主の大域的な
//!   境界・暫定解を渡す。
//! - `K` (COMP07、analysis/comp07_20261111.md、`R` と使う): `R` の延長を、主の暫定解が連鎖 (FJ のスレッド) の解だけの間に限る。主が根の
//!   ヒューリスティクスなどから暫定解を得たら、根のカットのループの後の連鎖を止める (comp07-2idx は Local-MIP しか解を出さないので続き、
//!   mc11 のように根の RENS が解を出す問題では裏のカット・サブ MIP と CPU を取り合わない)。
//! - `W` (RESTCHAIN): 根の終わりの被約費用による固定の後、再スタートの判定の前に、締めた範囲の上で Local-MIP を主の暫定解から短く回し、
//!   良くなったら被約費用による固定をやり直す (`Solver::restchain_w`。連鎖のスレッドとは別に主のスレッドで回す。`e` なしでも動く)。
//! - `p`: 並列のプロービング (`ENOMOTO_MIP_PREPAR`) と分け合う (FJ・Local-MIP をスレッド数 − 2 本、プロービングに 2 本)。
//!
//! - `L` (`i`・`b` を含む。PRELCG と組む、analysis/prelcg_fj_20261206): 前処理の LCG ([`super::prelcg`]) と回の区切りで教え合う。
//!   FJ・Local-MIP の暫定解 → LCG の打ち切り値・phase ([`lcg_take_incumbent`]) と LP による固定の打ち切り値 ([`lpprobe_cutoff`])、
//!   LCG の解 → Local-MIP に inject、LCG の打ち切り値に頼る締め → FJ の範囲だけ ([`lcg_give`])。1 スレッドでは連鎖を立てず、
//!   最初の LCG の回の前に FJ・Local-MIP を短く回す (ROOTFJ p の窓と同じ: 0.05 × 時間上限・5 秒まで、最初の解で止める)。
//!
//! - `Y` (試作、既定では使わない。`L` と使う。docs/backlog.md の 2026-12-09 の承認): 前処理の途中の縮みで FJ・Local-MIP を乗り換えさせる。
//!   - 2 スレッド以上: [`refresh`] の乗り換えの判定を、決め打ちの比 (`ENOMOTO_T_MIP_PRECHAIN_REFRESH`) から、縮んだ量と乗り換えの手間の比に
//!     替える。縮み `s` = 1 − (新しい問題の自由な列の非零) / (今の版の問題の自由な列の非零)、手間 `c` = スレッドが版を替えて探し始めるまでの
//!     用意の秒 (これまでの最大)。今の版で回った秒 `t` に対し `s t >= c` なら乗り換える (今の版の残りの秒を、ここまでの秒で見積もる
//!     「借りるか買うか」の形。閾値なし)。前処理の LCG の各回の終わりにも判定する ([`lcg_give`])。
//!   - 1 スレッド: 前処理の LCG の各回の終わりに、今の問題の上で Local-MIP (暫定解がなければ FJ・Local-MIP) を一切れ回す。一切れの秒は
//!     「直前の回の秒 × θ」、θ は一切れが暫定解を良くした・良くしなかった数のベータ分布 (始めは Beta(1, 1)) から引く (Thompson 抽出の
//!     時分け)。使う秒の総量は最初の FJ の窓 (0.05 × 時間上限・5 秒まで) に収める。良くなった解は前処理の LCG と LP による固定の打ち切り値に
//!     使う (今の `L` と同じ渡し方)。
//!
//! 主への解の受け渡しは今の根の FJ のスレッドと同じ受け渡し箱 (根のカットのループの各ラウンドで受け取る) なので、前処理の結果は
//! スレッドの解に左右されない (前処理は決定的なまま)。
use super::problem::MipProblem;
use std::sync::atomic::{AtomicBool, AtomicU64, AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

/// 値 (`1` は `ebi`)
fn val() -> &'static str {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| match env_str!("ENOMOTO_MIP_PRECHAIN") {
        // 試作 `ENOMOTO_MIP_PRELCG` の `A` (まとめた形、[`super::prelcg`]) は `ebL` を含む (この口だけ PRELCG の担当が足した)
        None if super::prelcg::value().is_some_and(|v| v.contains('A')) => "ebLib".to_string(),
        None | Some("0") => String::new(),
        Some("1") => "ebi".to_string(),
        // `R` は `r` を含む
        Some(v) if v.contains('R') => format!("{v}r"),
        // `L` は `i`・`b` を含む (LCG の解を Local-MIP へ、LCG の締めを FJ の範囲へ)
        Some(v) if v.contains('L') => format!("{v}ib"),
        Some(v) => v.to_string(),
    })
}

/// `ENOMOTO_MIP_PRECHAIN` が文字 `c` を含むか
pub(crate) fn has(c: char) -> bool {
    val().contains(c)
}

/// 段 (a) を使うか
pub(crate) fn on() -> bool {
    has('e')
}

/// 問題とその版。版 0 は連鎖を立てたときの前処理の途中の問題、前処理で縮むたびに 1 つ増え、最後が根の問題 (`root_ver`)
struct Epoch {
    ver: u64,
    prob: Arc<MipProblem>,
}

/// スレッドの間で分け合う状態
pub(crate) struct Shared {
    /// 作ったときの暫定解の記録の文脈 ([`super::inc_ctx`])。作業スレッドは成分分解の後も動き続け、出す値は作ったときの問題の値
    inc_ctx: u64,
    stop: Arc<AtomicBool>,
    /// 番号がこれ以上のスレッドは次の区切りで抜ける (根に入ったら減らす)
    active: AtomicUsize,
    /// 走っているスレッドの数 (抜けるときに減らす)
    running: AtomicUsize,
    /// 試作 PRELCG の `N` (前処理の LCG のポートフォリオ型、[`lend`]): 前処理の LCG の回の間、補助の探索役に貸しているスレッドの数。
    /// 番号が `active − lent` 以上のスレッドは、区切りごとに休んで待つ
    lent: AtomicUsize,
    /// スレッドごとの止める合図 (全体を止めるときと、根に入って減らすときに立てる。FJ・Local-MIP・FJ_P3 の前処理に渡す)
    wstop: Vec<Arc<AtomicBool>>,
    /// 打ち切りの時刻 (根に入るまでは求解の時間の上限、根に入ったら今の FJ のスレッドと同じ秒数)
    deadline: Mutex<(Instant, Instant)>,
    /// 求解の期限 ([`start`] の時点の時間の上限。[`SOLVE_DL`])。止めて待つ ([`Chain::stop_join`]) ときにこれを過ぎていれば `late` を立てる
    solve_dl: Option<Instant>,
    /// 求解の期限の後に止めた印。worker はこれを止める合図 ([`crate::cancel::with_halt`]) にして走り、Local-MIP は毎手これを見る
    /// ([`super::localmip::HALT_STEP`])。期限の前に止めるとき (根のカットのループの終わりなど) は立てないので、道筋は前と同じ
    /// (neos-848589 4T・60 秒で、止めの合図の後も Local-MIP の 16 手ごとの確かめの間に掃引と LP の磨きが続き 3 秒越えた。analysis/tlover_20261222)
    late: Arc<AtomicBool>,
    epoch: Mutex<Epoch>,
    epoch_ver: AtomicU64,
    /// 根の問題の版 (根に入るまでは `u64::MAX`)
    root_ver: AtomicU64,
    /// スレッドの最良の解 (版, 目的値, 解)。`best_ser` は変わるたびに増える
    best: Mutex<Option<(u64, f64, Arc<Vec<f64>>)>>,
    /// 連鎖のスレッドが見つけた解のうち、見つけた問題での目的値 (写さない値) が一番良いもの ([`take_orig_best`])
    orig_best: Mutex<Option<(f64, Vec<f64>)>>,
    best_ser: AtomicU64,
    /// 主から届いた暫定解 (根の問題の空間)
    main_inc: Mutex<Option<(f64, Arc<Vec<f64>>)>>,
    main_ser: AtomicU64,
    /// FJ の範囲 (版, 下限, 上限)。`bnd_ser` は変わるたびに増える
    bounds: Mutex<Option<(u64, Arc<(Vec<f64>, Vec<f64>)>)>>,
    bnd_ser: AtomicU64,
    bnd_busy: AtomicBool,
    /// 試作 `ENOMOTO_MIP_HEURCL` の `f`: 前処理の LCG の学んだ長さ 2 以上の節と、その印 `u` (無限なら Global、有限なら Below(u)、定数項を含む目的値)。
    /// 鍵で重複を除いて足していく。`cl_ser` は足すたびに増える
    clauses: Mutex<(Vec<(Vec<super::conflict_pool::Lit>, f64)>, std::collections::HashSet<u64>)>,
    cl_ser: AtomicU64,
    /// 根の問題の FJ_P3 の問題 (版, 作れなければ `None`)。`p3_ser` は置くたびに増える
    p3: Mutex<Option<(u64, Option<P3>)>>,
    p3_ser: AtomicU64,
    /// 主への受け渡し箱 (根の問題の空間の解)
    pub(crate) mailbox: Arc<Mutex<Vec<Vec<f64>>>>,
    /// 主が FJ のスレッド以外から暫定解を得たか (立てば延長をやめる)
    pub(crate) has_inc: Arc<AtomicBool>,
    t0: Instant,
    /// 計測: 最初の解の時刻 (前処理の始めから, 秒) と、写しで捨てた解の数、締めた境界の数
    first_at: Mutex<Option<f64>>,
    n_found: AtomicU64,
    n_drop: AtomicU64,
    /// 試作 `ENOMOTO_MIP_BLOCKLNS`: 塊の腕がスレッドの最良を良くした回数 (全スレッド)
    n_blk_sol: AtomicU64,
    n_tight: AtomicU64,
    n_inject: AtomicU64,
    /// `R`: 範囲の外の主の暫定解から探し直させた数
    n_seed: AtomicU64,
    /// `Y`: 今の版を置いた時刻と、スレッドが版を替えて探し始めるまでの用意の秒 (ナノ秒、これまでの最大。0 なら未だ測っていない)
    ep_t: Mutex<Instant>,
    setup_ns: AtomicU64,
    verbose: bool,
    /// 試作 DET1T の `C` ([`Lock`]): 前処理の間の歩調合わせ (立てたときだけ)
    ls: Option<Lock>,
    /// 試作 `ENOMOTO_MIP_FJLCG1T` ([`Baton`]): 1 スレッドで、主と worker を交互に動かす (立てたときだけ)
    baton: Option<Baton>,
}

/// 試作 `ENOMOTO_MIP_FJLCG1T` (既定は切、analysis/structheur_20261218 の 9 節。HEAD5 経由の利用者の判断 (i)): 1 スレッドの求解で、
/// PRECHAIN の worker を 1 本立て、主と交互に動かす (同時に動く CPU は常に 1 本)。主が [`baton_give`] で秒を渡すと、worker はその期限まで
/// 腕を回し (腕の期限 `t_end` もその期限で切る)、区切りで休んで主に返す。主はその間待つ。いつ・何秒渡すかは [`super::fjlcg1t`] が決める
pub(crate) struct Baton {
    m: Mutex<BatonSt>,
    cv: std::sync::Condvar,
}

#[derive(Default)]
struct BatonSt {
    /// 渡した回の通し番号と、worker が休みに入った回の番号 (同じなら worker は休んでいる)
    gen: u64,
    parked: u64,
    /// 今の回の期限
    until: Option<Instant>,
}

impl Baton {
    fn new() -> Self {
        Baton { m: Mutex::new(BatonSt::default()), cv: std::sync::Condvar::new() }
    }

    /// worker の区切り: 期限を過ぎていれば休み、次に渡されるまで (か抜けるまで) 待つ。抜けるなら偽
    fn park(&self, quit: &dyn Fn() -> bool) -> bool {
        let mut g = self.m.lock().unwrap();
        if g.until.is_some_and(|u| Instant::now() < u) && g.parked < g.gen {
            return true;
        }
        g.parked = g.gen;
        self.cv.notify_all();
        loop {
            if quit() {
                return false;
            }
            if g.parked < g.gen && g.until.is_some_and(|u| Instant::now() < u) {
                return true;
            }
            g = self.cv.wait_timeout(g, Duration::from_millis(5)).unwrap().0;
        }
    }

    /// 今の回の期限 (worker の腕の期限を切る)
    fn until(&self) -> Option<Instant> {
        self.m.lock().unwrap().until
    }
}

/// 試作 `ENOMOTO_MIP_DET1T` の `C` (既定では使わない、analysis/parlcg_20261213 の 10 節): 前処理の間、主 (番号 0) と連鎖のスレッド
/// (番号 1〜k) が手間の時計で歩調を合わせ、受け渡しを実行ごとに同じにする。
/// - 時計: 各自の手間 ([`crate::ticks::set_publish`]、立てたときからの [`crate::ticks::total`] の増え)。連鎖のスレッドは FJ・Local-MIP を
///   手間で数える ([`crate::ticks::vclock`]) ので、どこで止まるかも手間だけで決まる。
/// - 受け渡し (解・問題の版・FJ の範囲) は、出したときの時計 `c` と出した者の番号 `j` の印を付けて記録に積む ([`Lock::post`])。
/// - 読む者 `i` は、時計 `r` で、ほかの全員の (時計, 番号) が (r, i) を越えるまで待ち ([`Lock::sync`])、印が (r, i) より前の記録と自分の記録だけを
///   印の順に再生して見る ([`Lock::view`])。時計は減らないので、越えた者がこの後に (r, i) より前の印を積むことはない。一番遅れた者は待たないので
///   止まらない。
/// - 主が根に入る (`attach`)・連鎖を止めると終わる ([`Lock::end`]。その後は今までの受け渡し)。
pub(crate) struct Lock {
    on: AtomicBool,
    /// 各自の時計 (f64 のビット)。終わった者は無限大
    clk: Vec<Arc<AtomicU64>>,
    log: Mutex<Vec<(f64, usize, Msg)>>,
    /// 版 0 の問題
    ep0: Arc<MipProblem>,
    /// 診断: 各自の待った回数と秒
    waits: Vec<AtomicU64>,
    wait_ns: Vec<AtomicU64>,
}

#[derive(Clone)]
enum Msg {
    /// 解 (版, 版の問題の空間の解)
    Sol(u64, Arc<Vec<f64>>),
    /// 主が問題を縮めた (新しい版)
    Ep(Arc<MipProblem>),
    /// FJ の範囲 (版, 下限・上限)
    Bnd(u64, Arc<(Vec<f64>, Vec<f64>)>),
}

/// [`Lock::view`] の結果: その時点の版と問題、最良 (版, 目的値, 解)、見つけた問題での目的値が一番良い解、FJ の範囲
#[derive(Clone)]
struct View {
    ver: u64,
    prob: Arc<MipProblem>,
    best: Option<(u64, f64, Arc<Vec<f64>>)>,
    orig_best: Option<(f64, Arc<Vec<f64>>)>,
    bounds: Option<(u64, Arc<(Vec<f64>, Vec<f64>)>)>,
}

impl View {
    /// [`Shared::offer`] と同じ規則で解を足す。最良が替わったら真
    fn offer(&mut self, ver: u64, x: &Arc<Vec<f64>>) -> bool {
        if ver > self.ver {
            return false;
        }
        if ver < self.ver {
            return match map_to(&self.prob, x) {
                Some(y) => self.offer(self.ver, &Arc::new(y)),
                None => false,
            };
        }
        let z = self.prob.objective(x);
        if self.best.as_ref().is_some_and(|(bv, bz, _)| *bv == ver && z >= *bz - 1e-9 * bz.abs().max(1.0)) {
            return false;
        }
        if self.best.as_ref().is_some_and(|(bv, _, _)| *bv > ver) {
            return false;
        }
        self.best = Some((ver, z, x.clone()));
        if self.orig_best.as_ref().is_none_or(|(bz, _)| better(z, *bz)) {
            self.orig_best = Some((z, x.clone()));
        }
        true
    }

    /// [`Shared::publish`] (根でない) と同じ規則で版を進める
    fn publish(&mut self, q: &Arc<MipProblem>) {
        self.ver += 1;
        self.prob = q.clone();
        if let Some((_, _, x)) = self.best.take() {
            if let Some(y) = map_to(q, &x) {
                let z = q.objective(&y);
                self.best = Some((self.ver, z, Arc::new(y)));
            }
        }
    }
}

impl Lock {
    fn new(k: usize, ep0: Arc<MipProblem>) -> Lock {
        Lock {
            on: AtomicBool::new(true),
            clk: (0..=k).map(|_| Arc::new(AtomicU64::new(0))).collect(),
            log: Mutex::new(Vec::new()),
            ep0,
            waits: (0..=k).map(|_| AtomicU64::new(0)).collect(),
            wait_ns: (0..=k).map(|_| AtomicU64::new(0)).collect(),
        }
    }

    fn on(&self) -> bool {
        self.on.load(Ordering::Acquire)
    }

    /// このスレッドの今の時計 ([`crate::ticks::set_publish`] で出している値)
    fn now(&self) -> f64 {
        crate::ticks::published()
    }

    /// 歩調合わせを終える (主が根に入る・連鎖を止める): 主の時計を無限大にして、待っている者を放す
    fn end(&self) {
        self.on.store(false, Ordering::Release);
        self.clk[0].store(f64::INFINITY.to_bits(), Ordering::Release);
    }

    /// 自分 `me` が抜ける (連鎖のスレッドの終わり): 時計を無限大にする
    fn leave(&self, me: usize) {
        self.clk[me].store(f64::INFINITY.to_bits(), Ordering::Release);
    }

    /// ほかの全員の (時計, 番号) が (自分の時計, `me`) を越えるまで待ち、自分の時計を返す。終わった・`quit` なら待たない
    fn sync(&self, me: usize, quit: &dyn Fn() -> bool) -> f64 {
        let r = self.now();
        let t = Instant::now();
        let (mut waited, mut n_spin) = (false, 0u32);
        loop {
            if !self.on() || quit() {
                break;
            }
            let ok = self.clk.iter().enumerate().all(|(j, c)| {
                if j == me {
                    return true;
                }
                let cj = f64::from_bits(c.load(Ordering::Acquire));
                cj > r || (cj == r && j > me)
            });
            if ok {
                break;
            }
            // 少しの間は譲るだけで回り、長く待つときは眠る (待つ者がコアを取り合わないように)
            n_spin += 1;
            waited = true;
            if n_spin < 256 {
                std::thread::yield_now();
            } else {
                std::thread::sleep(Duration::from_micros(50));
            }
        }
        if waited {
            self.waits[me].fetch_add(1, Ordering::Relaxed);
            self.wait_ns[me].fetch_add(t.elapsed().as_nanos() as u64, Ordering::Relaxed);
        }
        r
    }

    /// 自分 `me` の今の時計の印を付けて積む (印を取ってから積むまでの間に手間を数えない)
    fn post(&self, me: usize, m: Msg) {
        let c = self.now();
        self.log.lock().unwrap().push((c, me, m));
    }

    /// 時計 `r` の自分 `me` から見える状態: 印が (r, me) より前の記録と自分の記録を、印の順に再生する
    fn view(&self, r: f64, me: usize) -> View {
        let mut ms: Vec<(f64, usize, Msg)> = self.log.lock().unwrap().iter().filter(|(c, j, _)| *j == me || *c < r || (*c == r && *j < me)).cloned().collect();
        ms.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)));
        let mut v = View { ver: 0, prob: self.ep0.clone(), best: None, orig_best: None, bounds: None };
        for (_, _, m) in &ms {
            match m {
                Msg::Sol(ver, x) => {
                    v.offer(*ver, x);
                }
                Msg::Ep(q) => v.publish(q),
                Msg::Bnd(ver, b) => v.bounds = Some((*ver, b.clone())),
            }
        }
        v
    }

    fn line(&self) -> String {
        (0..self.clk.len()).map(|j| format!("{} {}/{:.2}s", if j == 0 { "main".to_string() } else { format!("t{}", j - 1) }, self.waits[j].load(Ordering::Relaxed), self.wait_ns[j].load(Ordering::Relaxed) as f64 * 1e-9)).collect::<Vec<_>>().join(", ")
    }
}

/// 試作 DET1T の `C` を使うか (2 スレッド以上で前処理の連鎖を立てるとき)
fn lockstep() -> bool {
    super::solver::det1t('C')
}

/// 目的値 `z` が `b` より良いか (`b` が無限大なら真。`b - 1e-9 |b|` は無限大で NaN になるので分ける)
fn better(z: f64, b: f64) -> bool {
    !b.is_finite() || super::solver::better_obj(z, b, b)
}

/// 前処理の途中の解 `x` を根の問題 `q` に写す: `q` で固定された列は `q` の値にそろえ、整数列は丸める。`q` で実行可能でなければ `None`
fn map_to(q: &MipProblem, x: &[f64]) -> Option<Vec<f64>> {
    if x.len() != q.n {
        return None;
    }
    let y: Vec<f64> = (0..q.n).map(|j| if q.col_lo[j] == q.col_up[j] { q.col_lo[j] } else if q.is_int[j] { x[j].round() } else { x[j] }).collect();
    q.is_feasible(&y, 1e-6).then_some(y)
}

impl Shared {
    fn epoch(&self) -> (u64, Arc<MipProblem>) {
        let e = self.epoch.lock().unwrap();
        (e.ver, e.prob.clone())
    }

    fn deadline(&self) -> Instant {
        let (t_end, t_ext) = *self.deadline.lock().unwrap();
        if self.has_inc.load(Ordering::Relaxed) { t_end } else { t_ext }
    }

    fn quit(&self, id: usize) -> bool {
        self.stop.load(Ordering::Relaxed) || id >= self.active.load(Ordering::Relaxed) || Instant::now() >= self.deadline() || crate::cancel::is_cancelled()
    }

    /// スレッドが見つけた解 (版 `ver` の問題の空間) を出す。最良より良ければ置き、根の問題の版なら主の受け渡し箱にも入れる。良くなったら真
    fn offer(&self, ver: u64, q: &MipProblem, x: &[f64]) -> bool {
        // 根の問題が届いた後に前処理の途中の問題で見つけた解は、根の問題に写す
        let (cur, qc) = self.epoch();
        if ver < cur {
            return match map_to(&qc, x) {
                Some(y) => self.offer(cur, &qc, &y),
                None => {
                    self.n_drop.fetch_add(1, Ordering::Relaxed);
                    false
                }
            };
        }
        let z = q.objective(x);
        {
            let mut b = self.best.lock().unwrap();
            if b.as_ref().is_some_and(|(bv, bz, _)| *bv == ver && z >= *bz - 1e-9 * bz.abs().max(1.0)) {
                return false;
            }
            // 版が古い最良 (前処理の途中の問題) より新しい版の解を優先する
            if b.as_ref().is_some_and(|(bv, _, _)| *bv > ver) {
                return false;
            }
            *b = Some((ver, z, Arc::new(x.to_vec())));
            self.best_ser.fetch_add(1, Ordering::Release);
        }
        {
            let mut o = self.orig_best.lock().unwrap();
            if o.as_ref().is_none_or(|(bz, _)| better(z, *bz)) {
                *o = Some((z, x.to_vec()));
            }
        }
        self.n_found.fetch_add(1, Ordering::Relaxed);
        self.first_at.lock().unwrap().get_or_insert(self.t0.elapsed().as_secs_f64());
        super::phase_inc("chain_first", Some(z));
        // 全体の暫定解の記録にもその時点で入れる (前処理の終わりまで遅れて見えた、analysis/lockfill_20261213。記録だけで道筋は変えない)。
        // 作ったときの文脈で入れる (成分分解の後に全体の値を成分の値として入れていた、analysis/mzzv42z_inc_20261219)
        super::record_incumbent_from(self.inc_ctx, z);
        if ver == self.root_ver.load(Ordering::Acquire) {
            self.mailbox.lock().unwrap().push(x.to_vec());
        }
        true
    }

    /// 新しい問題を置く (主のスレッドから、前処理で問題が縮んだとき (`root` が偽) と根に入るとき (`root` が真) に呼ぶ)。
    /// 今までの最良の解を写し、根の問題なら主の受け渡し箱にも入れる
    fn publish(&self, q: Arc<MipProblem>, root: bool) {
        // `C`: 主が問題を縮めたことを記録に積む (根に入るときは歩調合わせを終えてから呼ぶ)
        if let Some(ls) = self.ls.as_ref().filter(|l| l.on() && !root) {
            ls.post(0, Msg::Ep(q.clone()));
        }
        let old = self.best.lock().unwrap().clone();
        let ver = {
            let mut e = self.epoch.lock().unwrap();
            e.ver += 1;
            e.prob = q.clone();
            e.ver
        };
        if root {
            self.root_ver.store(ver, Ordering::Release);
            // 主の暫定解は根の問題ごとに渡し直す (再スタートの後の主は新しい問題の空間で渡す)
            *self.main_inc.lock().unwrap() = None;
        }
        *self.ep_t.lock().unwrap() = Instant::now();
        self.epoch_ver.store(ver, Ordering::Release);
        if let Some((_, _, x)) = old {
            match map_to(&q, &x) {
                Some(y) => {
                    let z = q.objective(&y);
                    *self.best.lock().unwrap() = Some((ver, z, Arc::new(y.clone())));
                    self.best_ser.fetch_add(1, Ordering::Release);
                    if root {
                        self.mailbox.lock().unwrap().push(y);
                    }
                }
                None => {
                    self.n_drop.fetch_add(1, Ordering::Relaxed);
                }
            }
        }
    }

    /// `b`: 目的値 `z` の解が出たので、`c x <= z - δ` を足した伝播で境界を締め、FJ の範囲として置く (ほかのスレッドが締めている間は飛ばす)
    fn tighten(&self, ver: u64, q: &MipProblem, z: f64) {
        self.tighten_on(ver, q, z, None);
    }

    /// [`Self::tighten`] の本体。`lsb` (`C` の連鎖のスレッド `me` と、見た記録の範囲) なら、重ねる元をその範囲にし、ほかのスレッドが締めている
    /// 間も飛ばさず、締めた範囲を記録に積む
    fn tighten_on(&self, ver: u64, q: &MipProblem, z: f64, lsb: Option<(usize, Option<(u64, Arc<(Vec<f64>, Vec<f64>)>)>)>) {
        if lsb.is_none() && self.bnd_busy.swap(true, Ordering::Acquire) {
            return;
        }
        let t = Instant::now();
        // 目的値の刻み (目的が整数値なら 1 刻み) で少し良い値を求める
        let step = q.objective_step().unwrap_or(0.0);
        let delta = if step > 0.0 { step - 1e-6 * step.max(1.0) } else { 1e-6 * z.abs().max(1.0) };
        let mut rows = q.rows.clone();
        let mut row_lo = q.row_lo.clone();
        let mut row_up = q.row_up.clone();
        rows.push((0..q.n).filter(|&j| q.cost[j] != 0.0).map(|j| (j, q.cost[j])).collect());
        row_lo.push(f64::NEG_INFINITY);
        row_up.push(z - q.offset - delta);
        let (mut lo, mut up) = (q.col_lo.clone(), q.col_up.clone());
        // 主から届いた大域的な境界があれば重ねる
        let base = match &lsb {
            Some((_, b)) => b.clone(),
            None => self.bounds.lock().unwrap().clone(),
        };
        if let Some((bv, b)) = base {
            if bv == ver {
                for j in 0..q.n {
                    lo[j] = lo[j].max(b.0[j]);
                    up[j] = up[j].min(b.1[j]);
                }
            }
        }
        let q2 = MipProblem::from_rows(lo, up, q.cost.clone(), q.offset, q.sense_sign, q.is_int.clone(), rows, row_lo, row_up);
        let mut d = super::domain::Domain::new(&q2);
        let ok = d.propagate(&q2);
        let k = (0..q.n).filter(|&j| d.lo[j] > q.col_lo[j] || d.up[j] < q.col_up[j]).count();
        if self.verbose {
            eprintln!("MIP: PRECHAIN: cutoff {z:.6e} propagation: {} bounds tightened{} ({:.3}s)", k, if ok { "" } else { ", infeasible" }, t.elapsed().as_secs_f64());
        }
        // 実行不能 (今の暫定解より良い解がない) なら範囲は置かない (FJ は今の範囲のまま。主の木が最適性を示す)
        if ok && k > 0 {
            self.n_tight.store(k as u64, Ordering::Relaxed);
            let nb = Arc::new((d.lo.clone(), d.up.clone()));
            if let (Some((me, _)), Some(ls)) = (&lsb, self.ls.as_ref().filter(|l| l.on())) {
                ls.post(*me, Msg::Bnd(ver, nb.clone()));
            }
            *self.bounds.lock().unwrap() = Some((ver, nb));
            self.bnd_ser.fetch_add(1, Ordering::Release);
        }
        if lsb.is_none() {
            self.bnd_busy.store(false, Ordering::Release);
        }
    }
}

/// FJ_P3 の問題 (FJ 用にかけ直した問題) と、その解を元の問題に戻す後処理
type P3 = Arc<super::FjP3>;

/// 1 本のスレッド: FJ (種を変えた FJ2) と Local-MIP + 連鎖に時間を分け合う ([`super::heuristics::fj_lmip_mix`] と同じ配分)。
/// 区切りごとに、止める合図・問題の乗り換え・ほかのスレッドと主の解・FJ の範囲を見る。根の問題では、今の根の FJ のスレッドと同じく
/// FJ_P3 の問題 ([`super::fj_p3_problem`]) で探す (番号 0 のスレッドが作り、ほかのスレッドはできたら乗り換える)
fn worker(sh: Arc<Shared>, id: usize, seed: u64) {
    super::fj::SKIP_REPAIR_ON_STOP.with(|c| c.set(true));
    // 試作 `ENOMOTO_MIP_PARHOLD` ([`super::fj::free_cores`]): 解探しのスレッドの番号 (番号が空きの数以上の間は休む)
    // (`FJLCG1T` の交互の連鎖では休みは [`Baton`] が決める。1 スレッドでは空きが 0 なので、印を付けると休んだまま主を待たせる)
    if sh.baton.is_none() {
        super::fj::SEARCH_ID.with(|f| f.set(Some(id)));
    }
    let sh2 = sh.clone();
    super::fj::HOLD_STOP.with(|h| *h.borrow_mut() = Some(Box::new(move || sh2.stop.load(Ordering::Relaxed) || sh2.wstop.get(id).is_some_and(|w| w.load(Ordering::Relaxed)))));
    let slice = tunable!("ENOMOTO_T_MIP_FJ_MIX_SLICE", 0.2, f64).max(0.01);
    // `MIXSLICE` ([`super::heuristics::mixslice_on`]): Local-MIP の 1 切れを直前の FJ の 1 回が使った秒にする
    let (mixs, mut last_fj) = (super::heuristics::mixslice_on(), None::<f64>);
    let lead = tunable!("ENOMOTO_T_MIP_FJ_MIX_LEAD", 0.75, f64).clamp(0.0, 1.0);
    let fj_p3 = super::fj_p3_on();
    let mut k = 0u64;
    let (mut n_fj, mut n_lm, mut n_ep) = (0u64, 0u64, 0u64);
    let mut cl_round = 0u64;
    // 試作 `ENOMOTO_MIP_FJLCG` の `l`: 腕の配分 (版が替わったら見込みを戻す) と、LCG の腕の通しの数 [回, 解, 閉じた]
    let mut alloc = super::fjlcg::Alloc::new(seed ^ 0xF11C_6700);
    let mut lcg_tot = [0u64; 3];
    // `FJLCG` の `i`・`j`: 推論だけの腕の [捨てた近傍 (核), 推論だけで回した回]
    let mut inf_tot = [0u64; 2];
    // 試作 `ENOMOTO_MIP_FJLCG` の `c` ([`super::fjlcg`] の `c`): 磨きの巡の通しの数 [巡, 良くなった巡, 磨き終えた解]
    let mut pol_tot = [0u64; 3];
    // `C` ([`Lock`]): このスレッド (番号 `me`) の時計を出し、FJ・Local-MIP を手間で数える (歩調合わせの間だけ)
    let me = id + 1;
    let quit_ls = || sh.quit(id);
    let ls_on = || sh.ls.as_ref().filter(|l| l.on());
    if let Some(ls) = ls_on() {
        crate::ticks::set_publish(Some(ls.clk[me].clone()));
        crate::ticks::set_vclock(true);
    }
    // 抜けるときは (途中で戻っても) 時計を無限大にして、待っている者を放す
    struct Leave<'a>(Option<&'a Lock>, usize);
    impl Drop for Leave<'_> {
        fn drop(&mut self) {
            if let Some(ls) = self.0 {
                ls.leave(self.1);
                crate::ticks::set_publish(None);
                crate::ticks::set_vclock(false);
            }
        }
    }
    let _leave = Leave(sh.ls.as_ref(), me);
    'epochs: loop {
        // `FJLCG1T` ([`Baton`]): 版を替えて探し始める用意も、渡された秒の中で行う
        if let Some(b) = &sh.baton {
            if !b.park(&|| sh.quit(id)) {
                break 'epochs;
            }
        }
        n_ep += 1;
        let t_setup = Instant::now();
        let (ver, q) = match ls_on() {
            Some(ls) => {
                let v = ls.view(ls.sync(me, &quit_ls), me);
                (v.ver, v.prob)
            }
            None => sh.epoch(),
        };
        let is_root = ver == sh.root_ver.load(Ordering::Acquire);
        // 根の問題: 番号 0 のスレッドが FJ_P3 の問題を作る (止める合図・求解の期限で打ち切る)
        // `FJLCG1T` の `p` ([`super::fjlcg1t::skip_p3`]): 交互の連鎖では FJ_P3 の問題を作らず、根の問題のまま探す (作るのに air03 で 2.3 秒、
        // 渡した秒を越えて使われ、易しい問題の上乗せの元になった)
        if is_root && fj_p3 && id == 0 && !(sh.baton.is_some() && super::fjlcg1t::skip_p3()) && sh.p3.lock().unwrap().as_ref().is_none_or(|(v, _)| *v != ver) {
            let dl = Some(sh.deadline());
            // 止める合図 (主の根のカットのループの終わり) と求解の期限で打ち切る (今の根の FJ のスレッドと同じ)
            let r = crate::cancel::with_halt(Some(sh.wstop[id].clone()), || super::with_presolve_deadline(dl, || super::fj_p3_problem(&q)));
            if sh.verbose {
                if let Some((q3, _, _)) = &r {
                    eprintln!("MIP: PRECHAIN: FJ problem (FJ_P3): rows {} -> {}, free columns {} -> {} ({:.2}s)", q.m, q3.m, (0..q.n).filter(|&j| q.col_lo[j] < q.col_up[j]).count(), (0..q3.n).filter(|&j| q3.col_lo[j] < q3.col_up[j]).count(), sh.t0.elapsed().as_secs_f64());
                }
            }
            *sh.p3.lock().unwrap() = Some((ver, r.map(Arc::new)));
            sh.p3_ser.fetch_add(1, Ordering::Release);
        }
        if sh.quit(id) {
            break 'epochs;
        }
        let seen_p3 = sh.p3_ser.load(Ordering::Acquire);
        let p3: Option<P3> = if is_root { sh.p3.lock().unwrap().as_ref().filter(|(v, _)| *v == ver).and_then(|(_, p)| p.clone()) } else { None };
        // 探す問題 `sp` (FJ_P3 があればそれ) と、その解を版 `ver` の問題 `q` に戻す写し
        let sp: &MipProblem = p3.as_ref().map_or(&*q, |t| &t.0);
        // 試作 `ENOMOTO_MIP_HEURCL` の `f`: 前処理の LCG の節を行にして足した写しで探す (区切りで節が増えたら作り直す。足す本数は作り直すたびに倍)。
        // FJ_P3 の問題は目的の定数が変わりうるので Global の節だけ
        let seen_cl = sh.cl_ser.load(Ordering::Acquire);
        let sp_cl: Option<MipProblem> = if super::solver::heurcl('f') && seen_cl > 0 {
            let best = if p3.is_some() { f64::INFINITY } else { sh.best.lock().unwrap().as_ref().filter(|(bv, _, _)| *bv == ver).map_or(f64::INFINITY, |(_, z, _)| *z) };
            let k = 1usize.checked_shl(cl_round.min(62) as u32).unwrap_or(usize::MAX);
            cl_round += 1;
            let g = sh.clauses.lock().unwrap();
            clause_rows(sp, &g.0, best, k)
        } else {
            None
        };
        let sp: &MipProblem = sp_cl.as_ref().unwrap_or(sp);
        let to_q = |x: Vec<f64>| match &p3 {
            Some(t) => super::fj_p3_solution(x, &t.1, &t.2),
            None => x,
        };
        let to_sp = |x: &[f64]| -> Option<Vec<f64>> {
            match &p3 {
                Some(t) => map_to(&t.0, x),
                None => Some(x.to_vec()),
            }
        };
        let (lo0, up0) = (sp.col_lo.clone(), sp.col_up.clone());
        let mut lm = super::localmip::LocalMip::new(sp, &lo0, &up0, seed ^ 0x6A09_E667_F3BC_C909 ^ ver, true);
        // `Y`: 版を替えて探し始めるまでの秒 (乗り換えの手間の見積もり、[`refresh`])
        sh.setup_ns.fetch_max(t_setup.elapsed().as_nanos().min(u64::MAX as u128) as u64, Ordering::Relaxed);
        let (mut fj_lo, mut fj_up) = (lo0.clone(), up0.clone());
        let (mut seen_best, mut seen_main, mut seen_bnd) = (u64::MAX, u64::MAX, u64::MAX);
        // `C`: 前の区切りで見た記録の最良・範囲 (同じなら受け取り直さない) と、今の区切りの見た状態
        let (mut seen_lbest, mut seen_lbnd): (Option<(u64, u64)>, Option<usize>) = (None, None);
        let mut cur_view: Option<View> = None;
        let mut my_best = f64::INFINITY;
        let (mut t_fj, mut t_lm) = (0.0f64, 0.0f64);
        let mut leader = 0u8;
        // 試作 `ENOMOTO_MIP_BLOCKLNS` ([`super::blocklns`]): 3 本目の腕 (行の塊に沿った違反を許す大近傍探索)。版ごとに、初めて回すときに塊を作る。
        // 配分は [`super::heuristics::fj_lmip_mix`] と同じ (解がないうちは 1/3 ずつ、解が出たら先導に `lead`、ほかの 2 本に残りを半分ずつ)
        let blk_on = super::blocklns::on();
        let mut blk: Option<super::blocklns::BlockLns> = None;
        let mut blk_dead = !blk_on;
        let mut t_blk = 0.0f64;
        let mut my_best_x: Option<Vec<f64>> = None;
        // 試作 `ENOMOTO_MIP_FJLCG` の `l` ([`super::fjlcg`]): 解探し向きの LCG の腕を足し、腕を成果 ÷ 秒の Thompson 抽出で選ぶ (版ごとに作り直す)
        let fjl = super::fjlcg::has('l');
        // `FJLCG` の `c`: 暫定解が出たらこのスレッドを FJLCG に移す (腕の配分を `l` の形にし、最良の解を磨く巡を先にする)
        let cpol = super::fjlcg::has('c');
        alloc.reset();
        let mut plcg: Option<super::fjlcg::PLcg> = None;
        // `FJLCG` の `i`・`j`: LCG の腕を推論だけにする (近傍の固定を伝播で締めて直す。葉の LP を解かない)。壊し方・直し方の選びは RUINLM と同じ
        let infer = super::fjlcg::lcg_infer(sp);
        let mut ruin = infer.then(|| {
            let mut r = super::lcgprimal::Ruin::new(seed ^ 0x494E_4645_525F_4C43 ^ ver);
            let mut m = [false; super::lcgprimal::RMODES];
            m[3] = true;
            m[4] = true;
            r.mode_mask = Some(m);
            r
        });
        let mut lcg_dead = !(fjl || cpol);
        // `c`: 磨き終えた解の印 ([`super::fjlcg::sol_hash`]、探す問題 `sp` の空間) と、磨きの Local-MIP (探しの Local-MIP とは別)
        let mut pol_done: Option<u64> = None;
        let mut pol_lm: Option<super::localmip::LocalMip> = None;
        let mut seen_my = f64::INFINITY;
        // 構造を使う解探しの腕 ([`super::fjlcg::XArm`]、[`super::fjlcg::xarms`] に登録したもの): 版ごとに作り、型の割合を点数の重みにする。
        // `x_cons`: 暫定解がなくても回せる (組み立ての) 腕があれば、解が出る前から腕の配分 (`l` の形) で選ぶ
        let mut xa: Vec<Option<Box<dyn super::fjlcg::XArm>>> = (0..super::fjlcg::NARM).map(|_| None).collect();
        let mut x_cons = false;
        let mut x_n = 0u64;
        if fjl || cpol {
            for (ka, a, w) in super::fjlcg::xarms(sp, seed ^ 0x5841_524D ^ ver) {
                alloc.set_weight(ka, w);
                x_cons |= !a.needs_best();
                xa[ka] = Some(a);
            }
        }
        loop {
            if sh.quit(id) {
                break 'epochs;
            }
            // `FJLCG1T` ([`Baton`]): 渡された秒が尽きたら休んで主に返す
            if let Some(b) = &sh.baton {
                if !b.park(&|| sh.quit(id)) {
                    break 'epochs;
                }
            }
            // 試作 PRELCG の `N` ([`lend`]): 前処理の LCG の補助の探索役にスレッドを貸している間は休む
            while id + sh.lent.load(Ordering::Relaxed) >= sh.active.load(Ordering::Relaxed) && !sh.quit(id) {
                std::thread::sleep(Duration::from_millis(2));
            }
            // 試作 `ENOMOTO_MIP_PARHOLD`: 番号が空きの数以上の間は休む
            super::fj::hold_point();
            if sh.quit(id) {
                break 'epochs;
            }
            // `C`: ほかの全員がこの区切りの手間を越えるまで待ち、それより前の記録だけを見る。歩調合わせが終わったら手間で数えるのもやめる
            cur_view = match ls_on() {
                Some(ls) => Some(ls.view(ls.sync(me, &quit_ls), me)),
                None => {
                    if cur_view.is_some() {
                        crate::ticks::set_vclock(false);
                    }
                    None
                }
            };
            if sh.quit(id) {
                break 'epochs;
            }
            if let Some(v) = &cur_view {
                if v.ver != ver {
                    continue 'epochs;
                }
            } else if sh.epoch_ver.load(Ordering::Acquire) != ver || (is_root && p3.is_none() && sh.p3_ser.load(Ordering::Acquire) != seen_p3) {
                continue 'epochs;
            }
            if super::solver::heurcl('f') && sh.cl_ser.load(Ordering::Acquire) != seen_cl {
                continue 'epochs;
            }
            // `i`: ほかのスレッドの最良・主の暫定解を Local-MIP に渡す (版 `ver` の問題の空間から探す問題の空間へ写す)
            if has('i') {
                let bs = sh.best_ser.load(Ordering::Acquire);
                let lb = cur_view.as_ref().map(|v| v.best.as_ref().map(|(bv, bz, _)| (*bv, bz.to_bits())));
                let fresh = match &lb {
                    Some(k) => *k != seen_lbest,
                    None => bs != seen_best,
                };
                if fresh {
                    match lb {
                        Some(k) => seen_lbest = k,
                        None => seen_best = bs,
                    }
                    let b = match &cur_view {
                        Some(v) => v.best.clone(),
                        None => sh.best.lock().unwrap().clone(),
                    };
                    if let (Some((bv, _, x)), Some(l)) = (b, lm.as_mut()) {
                        if let Some(y) = (bv == ver).then(|| to_sp(&x)).flatten() {
                            let z = sp.objective(&y);
                            if better(z, my_best) && l.inject(&y) {
                                my_best = z;
                                if fjl || cpol {
                                    my_best_x = Some(y.clone());
                                }
                                sh.n_inject.fetch_add(1, Ordering::Relaxed);
                            }
                        }
                    }
                }
                let ms = sh.main_ser.load(Ordering::Acquire);
                if ms != seen_main && is_root {
                    seen_main = ms;
                    let b = sh.main_inc.lock().unwrap().clone();
                    if let (Some((_, x)), Some(l)) = (b, lm.as_mut()) {
                        let y = to_sp(&x).filter(|y| sp.is_feasible(y, 1e-6));
                        if let Some(y) = y {
                            let z = sp.objective(&y);
                            if better(z, my_best) && l.inject(&y) {
                                my_best = z;
                                if fjl || cpol {
                                    my_best_x = Some(y.clone());
                                }
                                sh.n_inject.fetch_add(1, Ordering::Relaxed);
                            }
                        } else if has('R') && x.len() == sp.n && better(sp.objective(&x), my_best) && l.seed_outside(&x, sp.objective(&x)) {
                            // `R`: 主の暫定解が締まった範囲 (再スタートで固定した列など) の外: 範囲に収めた点から目的の行だけ締めて探す
                            // (目的値は探す問題の費用・定数で測り直す)
                            sh.n_seed.fetch_add(1, Ordering::Relaxed);
                        }
                    }
                }
            }
            // `b`: FJ の範囲を締める (列の番号は同じ)
            if has('b') {
                let s = sh.bnd_ser.load(Ordering::Acquire);
                let lk = cur_view.as_ref().map(|v| v.bounds.as_ref().map(|(_, b)| Arc::as_ptr(b) as usize));
                let fresh = match &lk {
                    Some(k) => *k != seen_lbnd,
                    None => s != seen_bnd,
                };
                if fresh {
                    let nb = match lk {
                        Some(k) => {
                            seen_lbnd = k;
                            cur_view.as_ref().and_then(|v| v.bounds.clone())
                        }
                        None => {
                            seen_bnd = s;
                            sh.bounds.lock().unwrap().clone()
                        }
                    };
                    if let Some((bv, b)) = nb {
                        if bv == ver && b.0.len() == sp.n {
                            for j in 0..sp.n {
                                let (l, u) = (lo0[j].max(b.0[j]), up0[j].min(b.1[j]));
                                if l <= u {
                                    fj_lo[j] = l;
                                    fj_up[j] = u;
                                }
                            }
                        }
                    }
                }
            }
            // `FJLCG1T`: 腕の期限を、渡された秒の期限で切る
            let t_end = match sh.baton.as_ref().and_then(|b| b.until()) {
                Some(u) => sh.deadline().min(u),
                None => sh.deadline(),
            };
            let lm_share = match leader {
                0 => 0.5,
                2 => lead,
                _ => 1.0 - lead,
            };
            let lm_alive = lm.as_ref().is_some_and(|l| !l.done);
            let sh3 = |a: u8| match leader {
                0 => 1.0 / 3.0,
                w if w == a => lead,
                _ => 0.5 * (1.0 - lead),
            };
            let blk_due = if blk_on { sh3(3) * (t_fj + t_lm + t_blk) - t_blk } else { 0.0 };
            // `c`: 暫定解が出た後は `l` の腕の配分 (FJ・Local-MIP・LCG・塊を成果 ÷ 秒で選ぶ) に移す
            let fjl_now = fjl || (cpol && (my_best.is_finite() || x_cons));
            // `FJLCG` の `l`: 新しい暫定解 (このスレッドの最良が良くなった。ほかのスレッド・主の解の受け取りを含む) で見込みを戻す
            if fjl_now && my_best < seen_my {
                seen_my = my_best;
                alloc.reset();
            }
            // `c`: 最良の解がまだ磨き終えていなければ、磨きの巡を 1 つ (腕 5)。出発点はその時点の最良の解だけで、もっと良い解が来れば
            // (ほかのスレッド・主の解の受け取りを含む) 次の巡はそこから。巡で良くならなければ、その解を磨き終えた印を付ける
            let pol_due = cpol && my_best_x.as_ref().is_some_and(|x| pol_done != Some(super::fjlcg::sol_hash(x)));
            let arm: u8 = if pol_due {
                5
            } else if fjl_now {
                // 推論だけの LCG の腕は、壊す元のスレッドの最良の解ができてから
                let xok = |k: usize| xa[k].as_ref().is_some_and(|a| !a.dead() && (!a.needs_best() || my_best_x.is_some()));
                let ok = [
                    true,
                    lm_alive,
                    !lcg_dead && (!infer || my_best_x.is_some()) && (my_best.is_finite() || !x_cons || fjl),
                    blk_on && !blk_dead,
                    xok(super::fjlcg::A_LAGR),
                    false,
                    xok(super::fjlcg::A_BINPACK),
                    xok(super::fjlcg::A_RNF),
                ];
                match alloc.pick(&ok) {
                    super::fjlcg::A_FJ => 1,
                    super::fjlcg::A_LM => 2,
                    super::fjlcg::A_BLK => 3,
                    k @ (super::fjlcg::A_LAGR | super::fjlcg::A_BINPACK | super::fjlcg::A_RNF) => 20 + k as u8,
                    _ => 4,
                }
            } else if blk_on {
                let tot = t_fj + t_lm + t_blk;
                let mut a = 1u8;
                let mut d = sh3(1) * tot - t_fj;
                if lm_alive && sh3(2) * tot - t_lm > d + 1e-9 {
                    a = 2;
                    d = sh3(2) * tot - t_lm;
                }
                if !blk_dead && blk_due > d + 1e-9 {
                    a = 3;
                }
                a
            } else if lm_alive && t_lm < lm_share * (t_fj + t_lm) - 1e-9 {
                2
            } else {
                1
            };
            let use_lm = arm == 2;
            let t = Instant::now();
            // `C`: 腕の秒は手間の秒 (手間 × 1e-9) で数える (配分・Thompson 抽出・Local-MIP の 1 切れが実行ごとに同じになる)
            let (det, tk0) = (cur_view.is_some(), crate::ticks::total());
            let el = || if det { (crate::ticks::total() - tk0) * 1e-9 } else { t.elapsed().as_secs_f64() };
            let best_before = my_best;
            let got: Option<Vec<f64>> = if arm == 5 {
                // 磨きの巡 (主のスレッドの `p` の [`super::solver::Solver::fjlcg_polish_rounds`] と同じ形): 最良の解に phase を置いた
                // 解探し向きの LCG を 1 回、続けて Local-MIP をその回の最良の解から。1 切れはどちらも FJ の 1 切れと同じ秒
                let x0 = my_best_x.clone().unwrap();
                let z0 = my_best;
                let sl = if mixs { last_fj.unwrap_or(slice) } else { slice };
                if plcg.is_none() && !lcg_dead {
                    plcg = super::fjlcg::PLcg::new(sp, &lo0, &up0, seed ^ 0x4C43_4750_5249_4D00 ^ ver);
                    if plcg.is_none() {
                        lcg_dead = true;
                    }
                }
                let mut cur = (z0, x0.clone());
                if let Some(e) = plcg.as_mut().filter(|e| !e.closed) {
                    if let Some(y) = e.run(sp, sl, t_end, Some(&*sh.wstop[id]), Some((cur.0, cur.1.as_slice()))) {
                        let zy = sp.objective(&y);
                        if zy < cur.0 {
                            cur = (zy, y);
                        }
                    }
                    if e.closed {
                        lcg_dead = true;
                        lcg_tot[2] += 1;
                    }
                }
                if pol_lm.is_none() {
                    pol_lm = super::localmip::LocalMip::new(sp, &lo0, &up0, seed ^ 0x504F_4C49_5348_4C4D ^ ver, true);
                }
                if let Some(l) = pol_lm.as_mut() {
                    l.set_start(&cur.1);
                    let best: std::cell::RefCell<Option<(f64, Vec<f64>)>> = std::cell::RefCell::new(None);
                    let zc = cur.0;
                    let cb = |y: &[f64]| {
                        let zy = sp.objective(y);
                        let mut b = best.borrow_mut();
                        if zy < zc && b.as_ref().is_none_or(|(zb, _)| zy < *zb) {
                            *b = Some((zy, y.to_vec()));
                        }
                    };
                    if det {
                        l.run_work_until(sl * 1e9, t_end, Some(&*sh.wstop[id]), &cb);
                    } else {
                        l.run((Instant::now() + Duration::from_secs_f64(sl)).min(t_end), Some(&*sh.wstop[id]), &cb);
                    }
                    if let Some((zy, y)) = best.into_inner() {
                        if zy < cur.0 {
                            cur = (zy, y);
                        }
                    }
                }
                pol_tot[0] += 1;
                if cur.0 < z0 && sp.is_feasible(&cur.1, 1e-6) {
                    pol_tot[1] += 1;
                    Some(cur.1)
                } else {
                    // 良くならなかった: 磨き終えた (もっと良い解が来るまで磨き直さない)
                    pol_done = Some(super::fjlcg::sol_hash(&x0));
                    pol_tot[2] += 1;
                    None
                }
            } else if arm >= 20 {
                // 構造を使う解探しの腕 ([`super::fjlcg::XArm`]): 1 回は FJ の 1 切れと同じ秒が目安
                let sl = if mixs { last_fj.unwrap_or(slice) } else { slice };
                let cx = super::fjlcg::XCtx {
                    sp,
                    lo: &lo0,
                    up: &up0,
                    best: my_best_x.as_ref().map(|x| (my_best, x.as_slice())),
                    secs: sl,
                    t_end,
                    stop: &sh.wstop[id],
                    seed: seed ^ ver ^ x_n.wrapping_mul(0x9E37_79B9_7F4A_7C15),
                };
                x_n += 1;
                let r = xa[(arm - 20) as usize].as_mut().and_then(|a| a.run(&cx));
                r.filter(|y| y.len() == sp.n && sp.is_feasible(y, 1e-6) && better(sp.objective(y), my_best))
            } else if arm == 4 {
                // `FJLCG` の `l`: 解探し向きの LCG を 1 回 (再スタート 1 回、手間の予算は FJ の 1 切れと同じ秒)
                if plcg.is_none() {
                    plcg = super::fjlcg::PLcg::new(sp, &lo0, &up0, seed ^ 0x4C43_4750_5249_4D00 ^ ver);
                    if plcg.is_none() {
                        lcg_dead = true;
                    }
                }
                let sl = if mixs { last_fj.unwrap_or(slice) } else { slice };
                let r = match (plcg.as_mut(), ruin.as_mut(), my_best_x.as_ref()) {
                    (Some(e), Some(ru), Some(x)) => e.infer(sp, ru, &lo0, &up0, sl, t_end, Some(&*sh.wstop[id]), (my_best, x.as_slice())),
                    (Some(_), Some(_), None) => None,
                    (e, _, _) => e.and_then(|e| e.run(sp, sl, t_end, Some(&*sh.wstop[id]), my_best_x.as_ref().map(|x| (my_best, x.as_slice())))),
                };
                if plcg.as_ref().is_some_and(|e| e.closed) {
                    lcg_dead = true;
                    lcg_tot[2] += 1;
                }
                lcg_tot[0] += 1;
                lcg_tot[1] += u64::from(r.is_some());
                if infer {
                    inf_tot[1] += 1;
                    inf_tot[0] = plcg.as_ref().map_or(inf_tot[0], |e| e.cores);
                }
                r
            } else if arm == 3 {
                // 塊の腕 ([`super::heuristics::fj_lmip_mix`] と同じ回し方): 違反の段は Local-MIP の今の点から、改善の段はこのスレッドの最良の解から
                if blk.is_none() {
                    blk = super::blocklns::BlockLns::new(std::borrow::Cow::Borrowed(sp), &lo0, &up0, seed ^ 0xB10C_4C45_5F4C_4E53 ^ ver);
                    match blk.as_mut() {
                        None => blk_dead = true,
                        Some(b) => {
                            if let Some(x) = my_best_x.as_ref() {
                                b.offer_solution(x);
                            }
                        }
                    }
                }
                let r = match blk.as_mut() {
                    Some(b) => {
                        if b.best.is_none() {
                            if let Some(l) = lm.as_ref() {
                                let (xl, nv) = l.point();
                                if !b.has_point() || (b.stalled() && nv < b.nviol()) {
                                    b.set_point(xl);
                                }
                            }
                        }
                        let sl = if mixs { last_fj.unwrap_or(slice) } else { slice };
                        let secs = blk_due.max(sl).min(t_end.saturating_duration_since(t).as_secs_f64());
                        let (f, mv) = b.step(secs, seed.wrapping_add(k.wrapping_mul(0xD1B5_4A32_D192_ED03)) ^ ver);
                        k += 1;
                        if mv.is_none() {
                            blk_dead = true;
                        }
                        f
                    }
                    None => None,
                };
                t_blk += el();
                r
            } else if use_lm {
                let l = lm.as_mut().unwrap();
                let before = l.best_obj();
                let sl = if mixs { last_fj.unwrap_or(slice) } else { slice };
                if det {
                    l.run_work_until(sl * 1e9, t_end, Some(&*sh.wstop[id]), &|_| {});
                } else {
                    l.run((t + Duration::from_secs_f64(sl)).min(t_end), Some(&*sh.wstop[id]), &|_| {});
                }
                t_lm += el();
                n_lm += 1;
                if l.best_obj() < before { l.res.best.clone() } else { None }
            } else {
                let left = t_end.saturating_duration_since(t).as_secs_f64();
                // 今の根の FJ のスレッドと同じく、FJ の LP 修復などを有効にする ([`crate::set_fj_p3_force`])
                crate::set_fj_p3_force(fj_p3);
                let r = super::fj::fj2_search(sp, &fj_lo, &fj_up, left, seed.wrapping_add(k.wrapping_mul(0x9E37_79B9_7F4A_7C15)), Some(&*sh.wstop[id]));
                crate::set_fj_p3_force(false);
                k += 1;
                n_fj += 1;
                t_fj += el();
                last_fj = Some(el());
                r
            };
            if let Some(x) = got {
                let z = sp.objective(&x);
                if better(z, my_best) {
                    my_best = z;
                    leader = arm;
                    if !use_lm {
                        if let Some(l) = lm.as_mut() {
                            l.inject(&x);
                        }
                    }
                    if fjl || cpol {
                        my_best_x = Some(x.clone());
                    }
                    if blk_on {
                        if arm != 3 {
                            if let Some(b) = blk.as_mut() {
                                b.offer_solution(&x);
                            }
                        } else {
                            sh.n_blk_sol.fetch_add(1, Ordering::Relaxed);
                        }
                        my_best_x = Some(x.clone());
                    }
                    let y = to_q(x);
                    if q.is_feasible(&y, 1e-6) {
                        let zq = q.objective(&y);
                        let ls = ls_on().filter(|_| cur_view.is_some());
                        if let (Some(ls), Some(v)) = (ls, cur_view.as_mut()) {
                            // `C`: 記録に積み、良くなったかと締めの元は、この区切りで見た状態 (と自分の解) で決める
                            let ya = Arc::new(y.clone());
                            ls.post(me, Msg::Sol(ver, ya.clone()));
                            let imp = v.offer(ver, &ya);
                            sh.offer(ver, &q, &y);
                            if imp && has('b') && q.nnz <= 20_000_000 {
                                sh.tighten_on(ver, &q, zq, Some((me, v.bounds.clone())));
                            }
                        } else if sh.offer(ver, &q, &y) && has('b') && q.nnz <= 20_000_000 {
                            sh.tighten(ver, &q, zq);
                        }
                    } else {
                        sh.n_drop.fetch_add(1, Ordering::Relaxed);
                    }
                }
            }
            if fjl_now && arm != 5 {
                // 成果: このスレッドの最良の改善の相対の量 (最初の解は 1)、LCG が閉じたら 1
                let mut r = if my_best < best_before { if best_before.is_finite() { super::lcgprimal::rel_imp(best_before - sp.offset, my_best - sp.offset) } else { 1.0 } } else { 0.0 };
                if arm == 4 && plcg.as_ref().is_some_and(|e| e.closed) {
                    r = 1.0;
                }
                let k = match arm {
                    1 => super::fjlcg::A_FJ,
                    2 => super::fjlcg::A_LM,
                    3 => super::fjlcg::A_BLK,
                    a if a >= 20 => (a - 20) as usize,
                    _ => super::fjlcg::A_LCG,
                };
                alloc.note(k, r, el());
                // 自分の改善では見込みを戻さない (戻すのはほかから来た暫定解と、改善の後の次の区切り)
                seen_my = seen_my.min(my_best);
            }
            if lm.as_ref().is_none_or(|l| l.done) && t_end.saturating_duration_since(Instant::now()).as_secs_f64() < 1e-3 {
                break 'epochs;
            }
        }
    }
    super::fj::SKIP_REPAIR_ON_STOP.with(|c| c.set(false));
    if (super::fjlcg::has('l') || super::fjlcg::has('c')) && sh.verbose {
        eprintln!(
            "MIP: FJLCG (PRECHAIN thread {id}): {}; LCG calls {} solutions {} closed {}; polish rounds {} improved {} finished {} ({:.2}s)",
            alloc.line(),
            lcg_tot[0],
            lcg_tot[1],
            lcg_tot[2],
            pol_tot[0],
            pol_tot[1],
            pol_tot[2],
            sh.t0.elapsed().as_secs_f64()
        );
    }
    if sh.verbose && inf_tot[1] > 0 {
        eprintln!("MIP: FJLCG infer (PRECHAIN thread {id}): {} inference-only LCG slices, {} neighbourhoods dropped (cores)", inf_tot[1], inf_tot[0]);
    }
    if sh.verbose && crate::simplex::mip_lp::lpacct_on() {
        let a = crate::simplex::mip_lp::lpacct_thread();
        eprintln!("MIP: LPACCT PRECHAIN thread {id}: {} solves, {} iters, {:.3}s", a.0, a.1, a.2);
    }
    sh.running.fetch_sub(1, Ordering::AcqRel);
    if super::blocklns::on() {
        eprintln!("BLOCKLNS (PRECHAIN thread {id}): improved the thread's best {} times in all threads, ended at {:.2}s", sh.n_blk_sol.load(Ordering::Relaxed), sh.t0.elapsed().as_secs_f64());
        super::blocklns::summary(&format!("PRECHAIN thread {id}"));
    }
    if sh.verbose && env_str!("ENOMOTO_MIP_FJ_DEBUG").is_some() {
        eprintln!("MIP: PRECHAIN thread {id}: {n_fj} FJ runs, {n_lm} Local-MIP slices, epochs {n_ep}, ended at {:.2}s", sh.t0.elapsed().as_secs_f64());
    }
}

/// 主のスレッドが持つ連鎖 (分け合う状態と、スレッドの手)
pub(crate) struct Chain {
    pub(crate) sh: Arc<Shared>,
    handles: Vec<std::thread::JoinHandle<()>>,
}

impl Chain {
    /// スレッドが全部終わったか
    pub(crate) fn all_done(&self) -> bool {
        self.handles.iter().all(|h| h.is_finished())
    }

    /// 止めの合図を出し、スレッドが終わるのを待つ (2 回目からは何もしない)
    fn stop_join(&mut self) {
        self.sh.ls_end();
        if self.sh.solve_dl.is_some_and(|d| Instant::now() >= d) {
            self.sh.late.store(true, Ordering::Relaxed);
        }
        self.sh.stop.store(true, Ordering::Relaxed);
        for w in &self.sh.wstop {
            w.store(true, Ordering::Relaxed);
        }
        for h in self.handles.drain(..) {
            let _ = h.join();
        }
    }

    /// 止めて待つ
    pub(crate) fn finish(mut self) {
        self.stop_join();
        let sh = &self.sh;
        if sh.verbose {
            eprintln!(
                "MIP: PRECHAIN summary: found {} improvements (first at {}), dropped {} when mapped to the root problem, injected {}, last tightened bounds {}, seeded outside {}",
                sh.n_found.load(Ordering::Relaxed),
                sh.first_at.lock().unwrap().map_or("-".to_string(), |t| format!("{t:.2}s")),
                sh.n_drop.load(Ordering::Relaxed),
                sh.n_inject.load(Ordering::Relaxed),
                sh.n_tight.load(Ordering::Relaxed),
                sh.n_seed.load(Ordering::Relaxed)
            );
            if let Some(ls) = &sh.ls {
                eprintln!("MIP: PRECHAIN C: lockstep waits (count/secs) {}; {} records", ls.line(), ls.log.lock().unwrap().len());
            }
        }
    }
}

/// [`Chain::finish`] を通らずに捨てられたとき (求解が途中で戻った、スレッドローカルの置き場がスレッドの終わりで片付けられたなど) も、
/// スレッドを止めて待つ (analysis/unify_20261208 の 5 節。`finish` の後は空なので何もしない)
impl Drop for Chain {
    fn drop(&mut self) {
        self.stop_join();
    }
}

/// `L`: 前処理の LCG との受け渡しの状態 (主のスレッド)
#[derive(Default)]
struct LcgX {
    /// 1 スレッド: 最初の LCG の回の前に回す FJ の用意 (時間上限, 始めの時刻, ログ, 種)
    pre1t: Option<(f64, Instant, bool, u64)>,
    /// 試作 `ENOMOTO_MIP_PRE1T_INFFIRST` の `o` ([`pre1t_at_presolve_end`]): 前処理の最初の LCG の回の時点の問題 (前の既定で FJ を回していた問題)
    pre1t_prob: Option<MipProblem>,
    /// 前処理の中で知った最良の解 (前処理の途中の問題の列。列の番号は前処理で変わらない)
    best: Option<Vec<f64>>,
    /// 主のスレッドが前処理の中で見つけた解のうち、見つけた問題での目的値 (写さない値) が一番良いもの ([`take_orig_best`])
    orig_best: Option<(f64, Vec<f64>)>,
    verbose: bool,
    t0: Option<Instant>,
    first_take: Option<f64>,
    n_take: u64,
    n_give_sol: u64,
    n_give_units: u64,
    lpp_calls: u64,
    lpp_cut: u64,
    lpp_rc: u64,
    /// LP による固定が打ち切り値で問題を絞った (被約費用の固定か、打ち切り値で切った子による固定があった)。前処理の終わりに確かめる
    /// ([`presolve_retry`])
    lpp_used: bool,
    /// 打ち切り値で絞った前処理をやり直したので、LP による固定に打ち切り値を渡さない
    lpp_off: bool,
    /// 前処理の後の開始解を前処理で知った暫定解に置き換えてよい (打ち切り値で絞った前処理をそのまま使うとき)
    must_start: bool,
    /// 前処理の LCG が打ち切り値の下で出した衝突・学んだ節・長さ 1 の節 (締め) の数
    lcg_obj_conflicts: u64,
    lcg_obj_learned: u64,
    lcg_obj_units: u64,
    /// `Y` の 1 スレッド: (時間上限, 始めの時刻, 種)。立てたときだけ
    y1t: Option<(f64, Instant, u64)>,
    /// `Y` の 1 スレッド: 使った秒・一切れの成功と失敗の数・回数・乱数の状態・前の回の終わりの時刻
    y_used: f64,
    y_succ: u32,
    y_fail: u32,
    y_slices: u32,
    y_rng: u64,
    y_last: Option<Instant>,
    /// `Y` の 1 スレッド: 一切れが使った手間 ([`crate::ticks::total`]) の合計 ([`y_ticks`])
    y_ticks: f64,
}

thread_local! {
    static LCGX: std::cell::RefCell<LcgX> = std::cell::RefCell::new(LcgX::default());
}

/// `x` を問題 `q` に写し、`q` での目的値と並べて返す (写せなければ `None`)
fn mapped(q: &MipProblem, x: &[f64]) -> Option<(f64, Vec<f64>)> {
    map_to(q, x).map(|y| (q.objective(&y), y))
}

/// 1 スレッドの `L`: 最初の LCG の回の前に FJ・Local-MIP を短く回す (ROOTFJ p の窓: 0.05 × 時間上限・5 秒まで。最初の解で止める)
fn pre1t_fj(prob: &MipProblem) {
    let Some((tl, t0, verbose, seed)) = LCGX.with(|c| c.borrow_mut().pre1t.take()) else { return };
    if super::heuristics::fj_feas_extend(prob) || prob.n == 0 {
        return;
    }
    let win = if tl.is_finite() { (tunable!("ENOMOTO_T_MIP_FJ_TIME_FRAC", 0.05, f64) * tl).min(tunable!("ENOMOTO_T_MIP_PRE1T_FJ_MAX", 5.0, f64)) } else { tunable!("ENOMOTO_T_MIP_PRE1T_FJ_MAX", 5.0, f64) };
    let cap = if tl.is_finite() { win.min((tl - t0.elapsed().as_secs_f64()).max(0.0)) } else { win };
    if cap <= 0.0 {
        return;
    }
    let stop = AtomicBool::new(false);
    let found: Mutex<Option<Vec<f64>>> = Mutex::new(None);
    let on_sol = |x: &[f64]| {
        *found.lock().unwrap() = Some(x.to_vec());
        stop.store(true, Ordering::Relaxed);
    };
    let t = Instant::now();
    let prev_stall = super::heuristics::MIX_STALL.with(|c| c.replace(0.0));
    // 時計を手間にして回す (`ENOMOTO_MIP_HYBRID` の `k` の副の流れと同じ形): 壁時計の窓だと、窓の境目で解が見つかるかどうかが
    // 走りごとに変わり、1 スレッドでも道筋がずれた (swath1 1T で 2350 / 9771 ノード、PRELCG の既定化の決定性の確かめ)
    let vprev = crate::ticks::vclock();
    crate::ticks::set_vclock(true);
    let _ = super::heuristics::fj_lmip_mix(prob, &prob.col_lo, &prob.col_up, cap, seed ^ 0x5851_F42D_4C95_7F2D, &stop, &on_sol);
    crate::ticks::set_vclock(vprev);
    super::heuristics::MIX_STALL.with(|c| c.set(prev_stall));
    let x = found.into_inner().unwrap().filter(|x| prob.is_feasible(x, 1e-6));
    LCGX.with(|c| c.borrow_mut().y_used += t.elapsed().as_secs_f64());
    PRE1T_SECS.with(|c| c.set(t.elapsed().as_secs_f64()));
    if verbose {
        eprintln!(
            "MIP: PRECHAIN L: 1-thread FJ + Local-MIP before the first presolve LCG round {:.2}s (cap {cap:.2}s): {} ({:.2}s)",
            t.elapsed().as_secs_f64(),
            x.as_ref().map_or("no solution".to_string(), |x| format!("solution {:.10e}", prob.objective(x))),
            t0.elapsed().as_secs_f64()
        );
    }
    if let Some(x) = x {
        // 全体の暫定解の記録にもその時点で入れる (前処理の終わりまで遅れて見えた、analysis/lockfill_20261213。記録だけで道筋は変えない)
        super::record_incumbent(prob.objective(&x));
        note_orig(prob, &x);
        LCGX.with(|c| c.borrow_mut().best = Some(x));
    }
}

/// `ENOMOTO_MIP_PRE1T_INFFIRST` (analysis/pre1tfj_infeas_20261220 の 4 節・5 節。既定は `po` (2026-12-20 から、その前は `p`)、`p` で `o` なし、`0`・`off` で前の形、`1` で最初の回の後): 1 スレッドで、前処理の最初の
/// LCG の回の前に回す FJ + Local-MIP ([`pre1t_fj`]) を、その回の後に回す。回が実行不能を示せば FJ は回さずに終わる (実行不能で解の
/// ない小さい問題で、FJ が上限 (手間の時計で 5 秒) まで解を探し続けていた)。示せなければ回の直後に今と同じ FJ を回し、その解は
/// 次の回と前処理の後に渡る。最初の回は FJ の解 (打ち切り値による伝播) なしで回る
/// 値 `p` (4 節の続き): 前処理の LCG の回の全部と前処理の残り (HNFPRE など) の後、前処理の後の問題で FJ を回す
/// ([`pre1t_at_presolve_end`])。前処理のどこかで実行不能が示せれば FJ は回らない。前処理の中の LCG の回・LP による固定は FJ の解なしで回る
/// 2026-12-20 に利用者の判断で `p` を既定化 (HEAD5 の依頼)。根拠 (README 4 節): P58 1T 600 秒 (種 1) で解けた数 49 / 49、シフト付き
/// 幾何平均 16.95 / 16.96 秒。実行不能の小さい問題の 1T が 1 秒台 → 0.01 秒 (enlight4/9/11・stein9inf、fuzz の実行不能 21 種の平均
/// 1.87 → 0.52 秒)。副作用: 道筋は 2/3 ほどの問題で変わり、blend2 (0.05 → 1.26 秒)・blp-ar98 (0.72 → 2.16 秒) で最初の暫定解が遅れる
/// (前処理の後の問題で FJ が解を見つけにくい)。HNFPRE の置き換えがあるとき・前処理を使わないときは FJ を回さない
/// 戻り値: 0 = 切 (前の形)、1 = 最初の回の後、2 = 前処理の後 (`p`・`po`、既定は `po` ([`pre1t_orig_on`]))
pub(crate) fn pre1t_inffirst_mode() -> u8 {
    static V: std::sync::OnceLock<u8> = std::sync::OnceLock::new();
    *V.get_or_init(|| match env_str!("ENOMOTO_MIP_PRE1T_INFFIRST") {
        Some("0") | Some("off") => 0,
        None => 2,
        Some(v) if v.contains('p') => 2,
        Some(_) => 1,
    })
}

/// `ENOMOTO_MIP_PRE1T_INFFIRST` の `o` (`po` のように `p` と合わせる。既定は `po`、`=p` で `o` なし、analysis/pre1tfj_infeas_20261220 の 5 節): 前処理の後に
/// 回す FJ を、前処理の後の問題ではなく、前処理の最初の LCG の回の時点の問題 (前の既定 (`0`) で FJ を回していた問題) を写して取っておいたもので
/// 回す。前処理の後の問題は FJ に解きにくいことがあった (blend2 1T: 元の形では 0.02 秒で解、前処理の後では上限 0.10 秒で解なし。最初の暫定解が
/// 0.05 → 1.26 秒に遅れた)。解は前処理で列の番号が変わらないので、[`take_presolve_solution`] で前処理の後の問題に写す (固定の列をそろえ、
/// 実行可能なら開始解、そうでなければ元の問題の答えの候補)。前処理の中の LCG の回・LP による固定が FJ の解なしで回るのは `p` と同じ
/// 2026-12-20 に既定にした (利用者の承認)、analysis/pre1tfj_infeas_20261220/README.md 5 節。P58 1T 600 秒 (種 1) で `p` と比べ、解けた数 49 / 49、
/// シフト付き幾何平均 15.70 / 15.46 秒、最初の暫定解の時刻の幾何平均 0.091 / 0.091 秒。blend2・blp-ar98 の最初の暫定解の遅れが直り、flugpl・30n20b8
/// などでは逆に遅れる (どちらの問題が FJ に解きやすいかは問題による)
fn pre1t_orig_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| pre1t_inffirst_mode() == 2 && env_str!("ENOMOTO_MIP_PRE1T_INFFIRST").is_none_or(|v| v.contains('o')))
}

/// `ENOMOTO_MIP_PRE1T_INFFIRST=p`・`po` (既定は `po`): 前処理が実行不能を示さずに終わった後 (前処理の後の問題 `prob`) に呼ぶ。1 スレッドの FJ の用意が残っていれば
/// ここで回す (解は [`take_presolve_solution`] で開始解の候補になる)
pub(crate) fn pre1t_at_presolve_end(prob: &MipProblem) {
    if has('L') && pre1t_inffirst_mode() == 2 {
        // `o`: 最初の LCG の回の時点の問題を取っておいたなら、それで回す
        match LCGX.with(|c| c.borrow_mut().pre1t_prob.take()) {
            Some(q) => pre1t_fj(&q),
            None => pre1t_fj(prob),
        }
    }
}

thread_local! {
    /// [`inffirst_begin`] から [`inffirst_end`] まで (最初の LCG の回の間) 立つ
    static PRE1T_DEFER: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// `ENOMOTO_MIP_PRE1T_INFFIRST`: LCG の回の始めに呼ぶ。1 スレッドの FJ がまだ回っていなければ、この回の間は回さない印を立てて `true`
pub(crate) fn inffirst_begin() -> bool {
    if !has('L') || pre1t_inffirst_mode() != 1 || LCGX.with(|c| c.borrow().pre1t.is_none()) {
        return false;
    }
    PRE1T_DEFER.with(|c| c.set(true));
    true
}

/// `ENOMOTO_MIP_PRE1T_INFFIRST`: [`inffirst_begin`] が `true` だった回の終わりに呼ぶ。回が実行不能を示さなければ、ここで FJ を回す
/// (回が早く戻って FJ の用意が残っていれば。実行不能なら用意を捨てる)
pub(crate) fn inffirst_end(prob: &MipProblem, infeasible: bool) {
    PRE1T_DEFER.with(|c| c.set(false));
    if infeasible {
        let v = LCGX.with(|c| c.borrow_mut().pre1t.take()).is_some_and(|p| p.2);
        if v {
            eprintln!("MIP: PRE1T_INFFIRST: the first presolve LCG round proved infeasibility; the 1-thread FJ + Local-MIP is skipped");
        }
        return;
    }
    pre1t_fj(prob);
}

/// 主のスレッドで前処理の途中の問題 `prob` で実行可能な解 `x` を見つけたら、写さない目的値で [`LcgX::orig_best`] を更新する
fn note_orig(prob: &MipProblem, x: &[f64]) {
    let z = prob.objective(x);
    LCGX.with(|c| {
        let mut c = c.borrow_mut();
        if c.orig_best.as_ref().is_none_or(|(bz, _)| better(z, *bz)) {
            c.orig_best = Some((z, x.to_vec()));
        }
    });
}

/// `L`: 前処理の中で見つけた解のうち、見つけた問題での目的値が一番良いもの (主のスレッドと連鎖のスレッドの両方。値, 解) を取り出す。
/// 前処理の中で知った最良 ([`take_presolve_solution`]) は前処理の今の問題に写し直されて持たれ、後の前処理の固定で値が上がったり外れたり
/// する (neos-4532248-waihi 1T: PRECHAIN L の FJ の 102.2 が写すと 643.2 になり、それが開始解になった)。見つけた問題で実行可能な点は
/// 元の問題の解 (前処理は列の番号と目的を変えない) なので、呼ぶ側 (前処理の終わり) が元の問題の空間に戻して答えの候補にする
pub(crate) fn take_orig_best() -> Option<(f64, Vec<f64>)> {
    if !has('L') {
        return None;
    }
    let mine = LCGX.with(|c| c.borrow_mut().orig_best.take());
    let chain = CUR.with(|c| {
        c.borrow().as_ref().and_then(|c| match c.sh.main_view() {
            Some(v) => v.orig_best.map(|(z, x)| (z, x.to_vec())),
            None => c.sh.orig_best.lock().unwrap().clone(),
        })
    });
    match (mine, chain) {
        (Some(a), Some(b)) => Some(if better(b.0, a.0) { b } else { a }),
        (a, b) => a.or(b),
    }
}

/// 前処理の中で知った最良の解を問題 `prob` に写して返す (目的値つき)。連鎖のスレッドの最良も見る
fn pre_best(prob: &MipProblem) -> Option<(f64, Vec<f64>)> {
    let mut b = LCGX.with(|c| c.borrow().best.as_ref().and_then(|x| mapped(prob, x)));
    let chain = CUR.with(|c| {
        c.borrow().as_ref().and_then(|c| match c.sh.main_view() {
            Some(v) => v.best.map(|(_, _, x)| x),
            None => c.sh.best.lock().unwrap().as_ref().map(|(_, _, x)| x.clone()),
        })
    });
    if let Some(x) = chain {
        if let Some((z, y)) = mapped(prob, &x) {
            if b.as_ref().is_none_or(|(bz, _)| better(z, *bz)) {
                b = Some((z, y));
            }
        }
    }
    b
}

/// `L`: 前処理の LCG の回の始めに呼ぶ ([`super::prelcg::round`])。FJ・Local-MIP の暫定解 (1 スレッドなら最初の回の前に短く回した FJ の解)
/// を前処理の今の問題 `prob` に写して返す (実行可能なときだけ)。`L` でなければ `None`
pub(crate) fn lcg_take_incumbent(prob: &MipProblem) -> Option<Vec<f64>> {
    if !has('L') {
        return None;
    }
    // `ENOMOTO_MIP_PRE1T_INFFIRST`: `1` なら最初の回の間は 1 スレッドの FJ を回さず回の後に回す ([`inffirst_begin`])、`p` (既定) ならここでは回さず前処理の後に回す
    if !PRE1T_DEFER.with(|c| c.get()) && pre1t_inffirst_mode() != 2 {
        pre1t_fj(prob);
    }
    // `o` (既定、[`pre1t_orig_on`]): FJ の用意が残っている最初の回で、その時点の問題を写して取っておく (前処理の後に回す)
    if pre1t_inffirst_mode() == 2 && pre1t_orig_on() {
        LCGX.with(|c| {
            let mut c = c.borrow_mut();
            if c.pre1t.is_some() && c.pre1t_prob.is_none() {
                c.pre1t_prob = Some(prob.clone());
            }
        });
    }
    let (z, y) = pre_best(prob)?;
    LCGX.with(|c| {
        let mut c = c.borrow_mut();
        c.n_take += 1;
        if c.first_take.is_none() {
            c.first_take = c.t0.map(|t| t.elapsed().as_secs_f64());
        }
        c.best = Some(y.clone());
        if c.verbose {
            eprintln!("MIP: PRECHAIN L: incumbent {z:.10e} to the presolve LCG");
        }
    });
    Some(y)
}

/// `L`: 前処理の LCG の回の終わりに呼ぶ ([`super::prelcg::round`])。LCG の解 `sol` (前処理の今の問題 `prob` の列) は連鎖の最良として
/// Local-MIP に渡し (`i`)、打ち切り値に頼る長さ 1 の衝突 `units` (前処理には使わない締め) は FJ の範囲にだけ重ねる (`b`)
pub(crate) fn lcg_give(prob: &MipProblem, sol: Option<&[f64]>, units: &[super::conflict_pool::Lit], obj_used: (u64, u64)) {
    if !has('L') {
        return;
    }
    // `Y`: 回の終わりにも乗り換えを判定する (2 スレッド以上) / 一切れ回す (1 スレッド。LCG の解を受け取った後)
    if has('Y') {
        refresh(prob);
    }
    let _y = YSlice(prob);
    LCGX.with(|c| {
        let mut c = c.borrow_mut();
        c.lcg_obj_conflicts += obj_used.0;
        c.lcg_obj_learned += obj_used.1;
        c.lcg_obj_units += units.len() as u64;
    });
    if let Some(x) = sol.filter(|x| x.len() == prob.n && prob.is_feasible(x, 1e-6)) {
        note_orig(prob, x);
        let z = prob.objective(x);
        let better_than_known = LCGX.with(|c| c.borrow().best.as_ref().and_then(|b| mapped(prob, b)).is_none_or(|(bz, _)| better(z, bz)));
        if better_than_known {
            LCGX.with(|c| c.borrow_mut().best = Some(x.to_vec()));
        }
        CUR.with(|c| {
            if let Some(c) = c.borrow().as_ref() {
                let (ver, q) = c.sh.epoch();
                if let Some(y) = map_to(&q, x) {
                    // `C`: 記録にも積む (版は主のもの。主だけが版を進めるので、主の今の版は実行ごとに同じ)
                    if let Some(ls) = c.sh.ls.as_ref().filter(|l| l.on()) {
                        ls.post(0, Msg::Sol(ver, Arc::new(y.clone())));
                    }
                    if c.sh.offer(ver, &q, &y) {
                        LCGX.with(|l| l.borrow_mut().n_give_sol += 1);
                    }
                }
            }
        });
    }
    if units.is_empty() {
        return;
    }
    CUR.with(|c| {
        let c = c.borrow();
        let Some(c) = c.as_ref() else { return };
        let (ver, q) = c.sh.epoch();
        if q.n != prob.n {
            return;
        }
        // `C`: 重ねる元は、待って見た記録の範囲 (連鎖の締めが届いた時点によらない)
        let lsv = c.sh.main_view();
        let mut b = c.sh.bounds.lock().unwrap();
        let base = match &lsv {
            Some(v) => v.bounds.clone(),
            None => b.clone(),
        };
        let (mut lo, mut up) = match base.as_ref() {
            Some((v, old)) if *v == ver && old.0.len() == q.n => (old.0.clone(), old.1.clone()),
            _ => (q.col_lo.clone(), q.col_up.clone()),
        };
        let mut k = 0u64;
        // 衝突 {x <= v} なら x >= v + 1、{x >= v} なら x <= v − 1 (整数列だけ。空になる締めは置かない)
        for &(j, is_up, v) in units {
            if j >= q.n || !q.is_int[j] {
                continue;
            }
            if is_up && v + 1.0 > lo[j] && v + 1.0 <= up[j] {
                lo[j] = v + 1.0;
                k += 1;
            } else if !is_up && v - 1.0 < up[j] && v - 1.0 >= lo[j] {
                up[j] = v - 1.0;
                k += 1;
            }
        }
        if k > 0 {
            let nb = Arc::new((lo, up));
            if let Some(ls) = c.sh.ls.as_ref().filter(|l| l.on()) {
                ls.post(0, Msg::Bnd(ver, nb.clone()));
            }
            *b = Some((ver, nb));
            c.sh.bnd_ser.fetch_add(1, Ordering::Release);
            LCGX.with(|l| l.borrow_mut().n_give_units += k);
        }
    });
}

/// `Y` の 1 スレッド: [`lcg_give`] の終わり (LCG の解を最良に入れた後) に一切れ回すための印
struct YSlice<'a>(&'a MipProblem);

impl Drop for YSlice<'_> {
    fn drop(&mut self) {
        if has('Y') {
            y1t_slice(self.0);
        }
    }
}

/// `Y` の 1 スレッドの一切れが使った手間の合計 (前処理の LCG の回の長さの勘定から除く、[`super::prelcg`])
pub(crate) fn y_ticks() -> f64 {
    LCGX.with(|c| c.borrow().y_ticks)
}

/// [0, 1) の一様乱数 (xorshift64*)
fn y_unif(s: &mut u64) -> f64 {
    *s ^= *s >> 12;
    *s ^= *s << 25;
    *s ^= *s >> 27;
    (s.wrapping_mul(0x2545_F491_4F6C_DD1D) >> 11) as f64 / (1u64 << 53) as f64
}

/// Beta(a, b) (a, b は正の整数) を引く: (a + b − 1) 個の一様乱数の a 番目に小さい値
fn y_beta(s: &mut u64, a: u32, b: u32) -> f64 {
    let mut u: Vec<f64> = (0..(a + b - 1)).map(|_| y_unif(s)).collect();
    u.sort_by(|x, y| x.total_cmp(y));
    u[(a - 1) as usize]
}

/// `Y` の 1 スレッド: 前処理の LCG の回の終わりに、今の問題 `prob` の上で Local-MIP を一切れ回す (上の `Y` の説明)
fn y1t_slice(prob: &MipProblem) {
    let Some((tl, t0, seed)) = LCGX.with(|c| c.borrow().y1t) else { return };
    if prob.n == 0 || super::heuristics::fj_feas_extend(prob) {
        return;
    }
    let budget = if tl.is_finite() { (tunable!("ENOMOTO_T_MIP_FJ_TIME_FRAC", 0.05, f64) * tl).min(5.0) } else { 5.0 };
    let (round_secs, left, theta, k) = LCGX.with(|c| {
        let mut c = c.borrow_mut();
        let now = Instant::now();
        let r = now.duration_since(c.y_last.unwrap_or(t0)).as_secs_f64();
        c.y_last = Some(now);
        let (a, b) = (c.y_succ + 1, c.y_fail + 1);
        let th = y_beta(&mut c.y_rng, a, b);
        (r, budget - c.y_used, th, c.y_slices)
    });
    let mut secs = (round_secs * theta).min(left);
    if tl.is_finite() {
        secs = secs.min((tl - t0.elapsed().as_secs_f64()).max(0.0));
    }
    if secs <= 1e-3 {
        return;
    }
    let verbose = LCGX.with(|c| c.borrow().verbose);
    let best = pre_best(prob);
    let found: Mutex<Option<Vec<f64>>> = Mutex::new(None);
    let bz = best.as_ref().map_or(f64::INFINITY, |b| b.0);
    let on_sol = |x: &[f64]| {
        if prob.is_feasible(x, 1e-6) && better(prob.objective(x), found.lock().unwrap().as_ref().map_or(bz, |y| prob.objective(y))) {
            *found.lock().unwrap() = Some(x.to_vec());
        }
    };
    let t = Instant::now();
    let tk0 = crate::ticks::total();
    let salt = seed ^ 0x3C6E_F372_FE94_F82B ^ (k as u64).wrapping_mul(0x9E37_79B9_7F4A_7C15);
    match &best {
        Some((_, y)) => {
            if let Some(mut lm) = super::localmip::LocalMip::new(prob, &prob.col_lo, &prob.col_up, salt, true) {
                lm.inject(y);
                lm.run_secs(secs, None, &on_sol);
            }
        }
        None => {
            let stop = AtomicBool::new(false);
            let prev_stall = super::heuristics::MIX_STALL.with(|c| c.replace(0.0));
            let _ = super::heuristics::fj_lmip_mix(prob, &prob.col_lo, &prob.col_up, secs, salt, &stop, &on_sol);
            super::heuristics::MIX_STALL.with(|c| c.set(prev_stall));
        }
    }
    let used = t.elapsed().as_secs_f64();
    let x = found.into_inner().unwrap();
    let ok = x.is_some();
    LCGX.with(|c| {
        let mut c = c.borrow_mut();
        c.y_used += used;
        c.y_ticks += crate::ticks::total() - tk0;
        c.y_slices += 1;
        if ok {
            c.y_succ += 1;
        } else {
            c.y_fail += 1;
        }
        if let Some(x) = &x {
            // 写さない目的値の最良 ([`note_orig`] と同じ。ここは借りの中なので直に)
            if x.len() == prob.n && prob.is_feasible(x, 1e-6) {
                let z = prob.objective(x);
                if c.orig_best.as_ref().is_none_or(|(bz, _)| better(z, *bz)) {
                    c.orig_best = Some((z, x.clone()));
                }
            }
            c.best = Some(x.clone());
        }
        // 一切れの秒は次の回の秒に数えない
        c.y_last = Some(Instant::now());
    });
    if verbose {
        eprintln!(
            "MIP: PRECHAIN Y: 1-thread slice {} on {} free columns: {used:.3}s (round {round_secs:.3}s x theta {theta:.3}, left {:.3}s): {}",
            k + 1,
            (0..prob.n).filter(|&j| prob.col_lo[j] < prob.col_up[j]).count(),
            left - used,
            x.as_ref().map_or("no better solution".to_string(), |x| format!("solution {:.10e}", prob.objective(x)))
        );
    }
}

/// 試作 `ENOMOTO_MIP_HEURCL` の `f` ([`super::solver::heurcl`]): 前処理の LCG の回の終わりに、その回に学んだ長さ 2 以上の節 (文字, 印 `u`) を
/// 連鎖へ渡す (列の番号は前処理の間で同じ)。連鎖は区切りで 0-1 列だけの節を行にして FJ・Local-MIP の問題に足す ([`clause_rows`])
pub(crate) fn lcg_give_clauses(prob: &MipProblem, cl: Vec<(Vec<super::conflict_pool::Lit>, f64)>) {
    if !has('L') || cl.is_empty() {
        return;
    }
    CUR.with(|c| {
        let c = c.borrow();
        let Some(c) = c.as_ref() else { return };
        let mut g = c.sh.clauses.lock().unwrap();
        let mut k = 0;
        for (l, u) in cl {
            if l.iter().all(|&(j, _, _)| j < prob.n) && g.1.insert(super::conflict_pool::clause_key(&l)) {
                g.0.push((l, u));
                k += 1;
            }
        }
        if k > 0 {
            c.sh.cl_ser.fetch_add(1, Ordering::Release);
            super::solver::hc_add(11, k);
        }
    });
}

/// 試作 `ENOMOTO_MIP_HEURCL` の `f`: 問題 `sp` に、節 `cl` (文字, 印) のうち使えるものを行にして足した写しを返す (足す行がなければ `None`)。
/// 使える節: 印が Global、または `best` (知っている最良の目的値) があってそれ以上の印 (Below(u) の節は u より良い解でだけ成り立つ。
/// 最良より良い解を探すので正しい)。0-1 列 (`sp` で 0..1 の整数列) の文字だけの節を、短い順 (同じ長さは来た順) に並べて上から `k` 本。
/// 行は Σ(x = 0 の文字の列) − Σ(x = 1 の文字の列) ≥ 1 − (x = 1 の文字の数)。0-1 でない文字を含む節は数えるだけ (`hc` の 12)
pub(crate) fn clause_rows(sp: &MipProblem, cl: &[(Vec<super::conflict_pool::Lit>, f64)], best: f64, k: usize) -> Option<MipProblem> {
    let mut cand: Vec<(usize, usize, Vec<(usize, f64)>, f64)> = Vec::new();
    let mut nonbin = 0u64;
    for (i, (c, u)) in cl.iter().enumerate() {
        if !(*u == f64::INFINITY || (best.is_finite() && *u >= best)) {
            continue;
        }
        let mut row = Vec::with_capacity(c.len());
        let mut n1 = 0.0;
        let mut ok = true;
        for &(j, upper, v) in c {
            if j >= sp.n || !(sp.is_int[j] && sp.col_lo[j] >= 0.0 && sp.col_up[j] <= 1.0) {
                ok = false;
                break;
            }
            match (upper, v) {
                (true, v) if v < 1.0 => row.push((j, 1.0)),
                (false, v) if v > 0.0 => {
                    row.push((j, -1.0));
                    n1 += 1.0;
                }
                _ => {
                    ok = false;
                    break;
                }
            }
        }
        if !ok {
            nonbin += 1;
            continue;
        }
        row.sort_by_key(|e| e.0);
        cand.push((c.len(), i, row, 1.0 - n1));
    }
    super::solver::hc_add(12, nonbin);
    cand.sort_by_key(|a| (a.0, a.1));
    cand.truncate(k);
    if cand.is_empty() {
        return None;
    }
    super::solver::hc_add(13, 1);
    super::solver::hc_add(14, cand.len() as u64);
    let mut rows = sp.rows.clone();
    let mut row_lo = sp.row_lo.clone();
    let mut row_up = sp.row_up.clone();
    for (_, _, r, l) in cand {
        rows.push(r);
        row_lo.push(l);
        row_up.push(f64::INFINITY);
    }
    let mut q = MipProblem::from_rows(sp.col_lo.clone(), sp.col_up.clone(), sp.cost.clone(), sp.offset, sp.sense_sign, sp.is_int.clone(), rows, row_lo, row_up);
    q.conflict_edges = sp.conflict_edges.clone();
    q.implied_bounds = sp.implied_bounds.clone();
    Some(q)
}

/// `L`: 前処理の中で知った最良の解 (前処理の途中の問題の列) を取り出す (前処理の後で開始解にする)
pub(crate) fn take_presolve_solution() -> Option<Vec<f64>> {
    if !has('L') {
        return None;
    }
    LCGX.with(|c| c.borrow_mut().best.take())
}

/// `L`: 前処理の LP による固定 ([`super::lp_probe`]) の打ち切り値 (前処理の今の問題 `prob` の目的値。定数項を含む)。前処理の中で知った最良の解の値
pub(crate) fn lpprobe_cutoff(prob: &MipProblem) -> Option<f64> {
    if !has('L') {
        return None;
    }
    if LCGX.with(|c| c.borrow().lpp_off) {
        return None;
    }
    pre_best(prob).map(|(z, _)| z)
}

/// 試作 `ENOMOTO_MIP_REGPROBE` ([`super::regprobe`]): [`lpprobe_cutoff`] と同じ条件で、前処理の中で知った最良の解 (値は定数項を含む) と解
pub(crate) fn lpprobe_best(prob: &MipProblem) -> Option<(f64, Vec<f64>)> {
    if !has('L') || LCGX.with(|c| c.borrow().lpp_off) {
        return None;
    }
    pre_best(prob)
}

/// `L`: 前処理の終わりに呼ぶ ([`super::solve_problem_inner`])。前処理の LP による固定が打ち切り値 (前処理の中で知った暫定解の値) で
/// 問題を絞ったときは、その暫定解が答えに残ることを確かめる。打ち切り値は暫定解の値の解を残す非厳密なものだが、残るのが許容誤差
/// (1e-6) の内でだけ実行可能な点だと、その後の前処理 (より狭い許容誤差) が実行不能と言うことがある (fuzz_tiny の種 1223:
/// HiGHS の最適 -38.86 に対し実行不能と答えた)。前処理が実行不能 (`final_prob` が `None`) か、暫定解が前処理の後の問題 `final_prob`
/// で実行可能でなければ真を返す (呼ぶ側は打ち切り値を使わずに前処理をやり直す)。実行可能なら、その解を前処理の後の開始解として置き、
/// ほかの開始解より悪くても優先させる ([`must_start`])
pub(crate) fn presolve_retry(final_prob: Option<&MipProblem>) -> bool {
    if !has('L') || !LCGX.with(|c| c.borrow().lpp_used) {
        return false;
    }
    let keep = final_prob.and_then(pre_best);
    LCGX.with(|c| {
        let mut c = c.borrow_mut();
        match keep {
            Some((_, y)) => {
                c.best = Some(y);
                c.must_start = true;
                false
            }
            None => {
                if c.verbose {
                    eprintln!(
                        "MIP: PRECHAIN L: the presolve narrowed by the cutoff {} the incumbent; presolve again without the cutoff",
                        if final_prob.is_none() { "ended infeasible without" } else { "lost" }
                    );
                }
                c.lpp_used = false;
                c.lpp_off = true;
                true
            }
        }
    })
}

/// `L`: 前処理の後の開始解を、前処理で知った暫定解に置き換えるべきか (打ち切り値で絞った前処理をそのまま使うとき。[`presolve_retry`])
pub(crate) fn must_start() -> bool {
    has('L') && LCGX.with(|c| c.borrow().must_start)
}

/// `L`: LP による固定が打ち切り値を使えた量を数える (呼んだ回, 打ち切り値で切った子, 被約費用による固定)
pub(crate) fn lpprobe_count(cut: u64, rc: u64) {
    LCGX.with(|c| {
        let mut c = c.borrow_mut();
        c.lpp_calls += 1;
        c.lpp_cut += cut;
        c.lpp_rc += rc;
        c.lpp_used |= cut + rc > 0;
    });
}

thread_local! {
    /// 最初の求解の前処理の始めに置く: (スレッドの数, 求解の時間の上限 (秒), 前処理の始めの時刻, ログ, 乱数の種 (`MipParams::seed`))
    static PENDING: std::cell::Cell<Option<(usize, f64, Instant, bool, u64)>> = const { std::cell::Cell::new(None) };
    /// 走っている連鎖 (前処理で立て、根で受け取る)
    static CUR: std::cell::RefCell<Option<Chain>> = const { std::cell::RefCell::new(None) };
}

/// 試作 PRELCG の `N` ([`super::prelcg`]): 連鎖のスレッドを `n` 本まで前処理の LCG の補助の探索役に貸す (番号の大きい方から休ませる)。
/// 貸した数 (走っている数を越えない) を返す。連鎖がなければ 0
pub(crate) fn lend(n: usize) -> usize {
    CUR.with(|c| {
        let c = c.borrow();
        let Some(c) = c.as_ref() else { return 0 };
        let k = n.min(c.sh.active.load(Ordering::Relaxed)).min(c.sh.running.load(Ordering::Relaxed));
        c.sh.lent.store(k, Ordering::Relaxed);
        k
    })
}

/// 試作 PRELCG の `N`: 貸したスレッドを返す ([`lend`])
pub(crate) fn unlend() {
    CUR.with(|c| {
        if let Some(c) = c.borrow().as_ref() {
            c.sh.lent.store(0, Ordering::Relaxed);
        }
    })
}

/// 試作 PRELCG の `N`: 連鎖が立っていれば (走っているスレッドの数, 最良が良くなった通算の回数)
pub(crate) fn chain_state() -> Option<(usize, u64)> {
    CUR.with(|c| c.borrow().as_ref().map(|c| (c.sh.running.load(Ordering::Relaxed).min(c.sh.active.load(Ordering::Relaxed)), c.sh.best_ser.load(Ordering::Relaxed))))
}

/// 最初の求解の始めに呼ぶ ([`super::solve_problem_inner`])
pub(crate) fn arm(threads: usize, time_limit: f64, verbose: bool, seed: u64) {
    LCGX.with(|c| *c.borrow_mut() = LcgX { verbose, t0: Some(Instant::now()), ..Default::default() });
    BATON_MODE.store(on() && threads == 1 && super::fjlcg1t::on(), Ordering::Relaxed);
    if on() && (threads >= 2 || BATON_MODE.load(Ordering::Relaxed)) {
        PENDING.with(|p| p.set(Some((threads, time_limit, Instant::now(), verbose, seed))));
    }
    if on() && threads < 2 && has('L') {
        LCGX.with(|c| {
            let mut c = c.borrow_mut();
            c.pre1t = Some((time_limit, Instant::now(), verbose, seed));
            if has('Y') {
                c.y1t = Some((time_limit, Instant::now(), seed));
                c.y_rng = seed ^ 0x2545_F491_4F6C_DD1D;
            }
        });
    }
}

/// 最初の求解の終わりに呼ぶ: 残っていれば止める
pub(crate) fn disarm() {
    PENDING.with(|p| p.set(None));
    LCGX.with(|c| {
        let mut c = c.borrow_mut();
        c.pre1t = None;
        c.pre1t_prob = None;
        // `Y` の 1 スレッドの一切れは最初の求解の前処理の間だけ (手間の合計 `y_ticks` は残す。前処理の LCG の時計が戻らないように)
        c.y1t = None;
        if c.verbose && (c.n_take > 0 || c.n_give_sol > 0 || c.n_give_units > 0 || c.lpp_calls > 0 || c.lcg_obj_conflicts > 0) {
            eprintln!(
                "MIP: PRECHAIN L summary: incumbents to the LCG {} (first at {}), LCG under the cutoff: {} conflicts, {} learned ({} units), LCG solutions to Local-MIP {}, cutoff-based LCG bounds to FJ {}, LP probing with a cutoff {} (children cut by the cutoff {}, reduced-cost fixings {})",
                c.n_take,
                c.first_take.map_or("-".to_string(), |t| format!("{t:.2}s")),
                c.lcg_obj_conflicts,
                c.lcg_obj_learned,
                c.lcg_obj_units,
                c.n_give_sol,
                c.n_give_units,
                c.lpp_calls,
                c.lpp_cut,
                c.lpp_rc
            );
        }
        c.verbose = false;
    });
    // `FJLCG1T`: 根の終わりで止めなかった (根の途中で時間切れ) なら、ここで記録を出す
    super::fjlcg1t::end();
    if let Some(c) = CUR.with(|c| c.borrow_mut().take()) {
        c.finish();
    }
}

/// `p` のとき、並列のプロービングに回すスレッドの数
pub(crate) fn prepar_share(threads: usize) -> Option<usize> {
    (has('p') && threads >= 3).then_some(2)
}

/// `k` 本のスレッドを問題 `q` で立てる。`root` なら `q` を根の問題 (版 0) とする (`R` の再スタートの後の立て直し)。
/// `salt` は種に混ぜる (再スタートの回数)。`seed` は求解の乱数の種 (`MipParams::seed`)
#[allow(clippy::too_many_arguments)]
fn spawn(q: Arc<MipProblem>, k: usize, deadline: (Instant, Instant), t0: Instant, verbose: bool, salt: u64, root: bool, seed: u64) -> (Arc<Shared>, Vec<std::thread::JoinHandle<()>>) {
    let sh = Arc::new(Shared {
        inc_ctx: super::inc_ctx(),
        stop: Arc::new(AtomicBool::new(false)),
        active: AtomicUsize::new(k),
        running: AtomicUsize::new(k),
        lent: AtomicUsize::new(0),
        wstop: (0..k).map(|_| Arc::new(AtomicBool::new(false))).collect(),
        deadline: Mutex::new(deadline),
        solve_dl: SOLVE_DL.lock().ok().and_then(|g| *g),
        late: Arc::new(AtomicBool::new(false)),
        epoch: Mutex::new(Epoch { ver: 0, prob: q.clone() }),
        epoch_ver: AtomicU64::new(0),
        root_ver: AtomicU64::new(if root { 0 } else { u64::MAX }),
        best: Mutex::new(None),
        orig_best: Mutex::new(None),
        best_ser: AtomicU64::new(0),
        main_inc: Mutex::new(None),
        main_ser: AtomicU64::new(0),
        bounds: Mutex::new(None),
        bnd_ser: AtomicU64::new(0),
        bnd_busy: AtomicBool::new(false),
        clauses: Mutex::new((Vec::new(), std::collections::HashSet::new())),
        cl_ser: AtomicU64::new(0),
        p3: Mutex::new(None),
        p3_ser: AtomicU64::new(0),
        mailbox: Default::default(),
        has_inc: Arc::new(AtomicBool::new(false)),
        t0,
        first_at: Mutex::new(None),
        n_found: AtomicU64::new(0),
        n_drop: AtomicU64::new(0),
        n_blk_sol: AtomicU64::new(0),
        n_tight: AtomicU64::new(0),
        n_inject: AtomicU64::new(0),
        n_seed: AtomicU64::new(0),
        ep_t: Mutex::new(Instant::now()),
        setup_ns: AtomicU64::new(0),
        verbose,
        ls: (lockstep() && !root && salt == 0).then(|| Lock::new(k, q.clone())),
        baton: BATON_MODE.load(Ordering::Relaxed).then(Baton::new),
    });
    let base = seed.wrapping_mul(0xD1B5_4A32_D192_ED03) ^ 0x5851_F42D_4C95_7F2D ^ salt.wrapping_mul(0xA076_1D64_78BD_642F);
    let handles = (0..k)
        .map(|id| {
            let sh = sh.clone();
            let seed = base.wrapping_add((id as u64 + 1).wrapping_mul(0x9E37_79B9_7F4A_7C15));
            std::thread::spawn(move || {
                let late = sh.late.clone();
                super::localmip::HALT_STEP.with(|c| c.set(true));
                crate::cancel::with_halt(Some(late), || worker(sh, id, seed))
            })
        })
        .collect();
    (sh, handles)
}

/// 前処理の途中 (軽い縮約の後、重い前処理の前) で呼ぶ: 立っていれば FJ・Local-MIP のスレッドを立てる。戻り値はプロービングに回すスレッドの数
/// 外側の求解の期限 ([`start`] が置く。再スタートの後に立て直す連鎖 ([`spawn`]) も同じものを使う)
static SOLVE_DL: Mutex<Option<Instant>> = Mutex::new(None);

pub(crate) fn start(prob: &MipProblem) -> Option<usize> {
    let (threads, tl, t0, verbose, seed) = PENDING.with(|p| p.take())?;
    if super::heuristics::fj_feas_extend(prob) || prob.n == 0 {
        return None;
    }
    let par = prepar_share(threads);
    let k = threads.saturating_sub(par.unwrap_or(1)).max(1);
    let far = if tl.is_finite() { t0 + Duration::from_secs_f64(tl.max(0.0)) } else { t0 + Duration::from_secs(1 << 30) };
    if let Ok(mut g) = SOLVE_DL.lock() {
        *g = tl.is_finite().then_some(far);
    }
    let (sh, handles) = spawn(Arc::new(prob.clone()), k, (far, far), t0, verbose, 0, false, seed);
    // `C`: 主の時計を出し始める (連鎖のスレッドは立ってから自分で出す。どちらも 0 から)
    if let Some(ls) = &sh.ls {
        crate::ticks::set_publish(Some(ls.clk[0].clone()));
    }
    if verbose {
        eprintln!("MIP: PRECHAIN: started {k} FJ/Local-MIP threads on the problem in the presolve ({} rows, {} free columns, {:.2}s)", prob.m, (0..prob.n).filter(|&j| prob.col_lo[j] < prob.col_up[j]).count(), t0.elapsed().as_secs_f64());
    }
    CUR.with(|c| *c.borrow_mut() = Some(Chain { sh, handles }));
    par
}

/// 前処理の途中で問題が縮んだら呼ぶ ([`super::presolve_mip_depth`] の連鎖を立てる位置を、かけ直しの前処理が通るたび):
/// 自由な列が今の問題の `ENOMOTO_T_MIP_PRECHAIN_REFRESH` (0.8) 倍以下になっていれば、スレッドを次の区切りでその問題に乗り換えさせる
pub(crate) fn refresh(prob: &MipProblem) {
    CUR.with(|c| {
        let c = c.borrow();
        let Some(c) = c.as_ref() else { return };
        let (_, q0) = c.sh.epoch();
        if q0.n != prob.n {
            return;
        }
        let free = |q: &MipProblem| (0..q.n).filter(|&j| q.col_lo[j] < q.col_up[j]).count();
        let (f0, f1) = (free(&q0), free(prob));
        let go = if has('Y') {
            // 縮んだ量と乗り換えの手間の比 (上の `Y` の説明)
            let (w0, w1) = (free_nnz(&q0), free_nnz(prob));
            let c_set = c.sh.setup_ns.load(Ordering::Relaxed) as f64 * 1e-9;
            let t_ep = c.sh.ep_t.lock().unwrap().elapsed().as_secs_f64();
            w0 > 0 && w1 < w0 && c_set > 0.0 && (1.0 - w1 as f64 / w0 as f64) * t_ep >= c_set
        } else {
            (f1 as f64) <= tunable!("ENOMOTO_T_MIP_PRECHAIN_REFRESH", 0.8, f64) * f0 as f64 || prob.m as f64 <= 0.8 * q0.m as f64
        };
        if go {
            if c.sh.verbose {
                eprintln!("MIP: PRECHAIN: the FJ/Local-MIP threads move to the smaller problem in the presolve ({} -> {} rows, {f0} -> {f1} free columns, {:.2}s)", q0.m, prob.m, c.sh.t0.elapsed().as_secs_f64());
            }
            c.sh.publish(Arc::new(prob.clone()), false);
        }
    });
}

/// `Y`: 自由な列 (下限 < 上限) の非零の数 (FJ・Local-MIP の手の重さの目安)
fn free_nnz(q: &MipProblem) -> usize {
    q.rows.iter().map(|r| r.iter().filter(|&&(j, _)| q.col_lo[j] < q.col_up[j]).count()).sum()
}

/// 根に入るときに主が呼ぶ: 走っている連鎖があれば根の問題 `q` を渡し、分け合う状態を返す (`None` なら今までどおり主が FJ のスレッドを
/// 立てる)。連鎖そのものは主のスレッドに置いたまま ([`stop_current`] か [`disarm`] で止める)。`t_end` と `t_ext` は今の FJ のスレッドと
/// 同じ打ち切り (解があるとき / 主が FJ のスレッド以外の暫定解を持たないとき)。`r` なら再スタートの後の根でも呼び、再スタートの
/// 前処理で縮んだ問題に乗り換えさせる
pub(crate) fn attach(q: Arc<MipProblem>, t_end: Instant, t_ext: Instant, restarts: u32, verbose: bool, seed: u64) -> Option<Arc<Shared>> {
    let cur = CUR.with(|c| c.borrow().as_ref().map(|c| c.sh.clone()));
    let alive = cur.as_ref().is_some_and(|sh| sh.epoch().1.n == q.n && !sh.stop.load(Ordering::Relaxed) && sh.running.load(Ordering::Acquire) > 0);
    if !alive {
        stop_current();
        // `R`: 再スタートの後の根で、スレッドが終わっていれば (打ち切りに達した・木に入って止めた) 縮んだ問題で立て直す
        if !(has('R') && restarts > 0 && q.n > 0) {
            return None;
        }
        let k = root_keep();
        let (sh, handles) = spawn(q.clone(), k, (t_end, t_ext.max(t_end)), Instant::now(), verbose, restarts as u64, true, seed);
        if verbose {
            eprintln!("MIP: PRECHAIN R: restarted {k} FJ/Local-MIP threads on the problem after restart {restarts} ({} rows, {} free columns)", q.m, (0..q.n).filter(|&j| q.col_lo[j] < q.col_up[j]).count());
        }
        CUR.with(|c| *c.borrow_mut() = Some(Chain { sh: sh.clone(), handles }));
        return Some(sh);
    }
    let sh = cur.unwrap();
    sh.ls_end();
    *sh.deadline.lock().unwrap() = (t_end, t_ext.max(t_end));
    let keep = root_keep();
    sh.active.fetch_min(keep, Ordering::Relaxed);
    for w in sh.wstop.iter().skip(keep) {
        w.store(true, Ordering::Relaxed);
    }
    sh.publish(q, true);
    Some(sh)
}

/// 根に残す FJ/Local-MIP の本数 (`ENOMOTO_T_MIP_PRECHAIN_ROOT_KEEP`、既定 1)。試作 `ENOMOTO_MIP_PARHOLD` の `c` では、空きの数
/// (スレッドの数 − 主 − LCG のスレッド) まで増やす。並列の区間の間は、番号が空きの数以上の worker が休む ([`super::fj::hold_point`])
fn root_keep() -> usize {
    let keep = tunable!("ENOMOTO_T_MIP_PRECHAIN_ROOT_KEEP", 1usize, usize).max(1);
    let t = super::fj::par_threads();
    if super::fj::parhold('c') && t > 1 {
        keep.max(t.saturating_sub(1 + (super::lcgthread::on() as usize)))
    } else {
        keep
    }
}

/// `R`: 根のカットのループの終わりに呼ぶ。打ち切りを `t` (求解の期限) まで延ばし、再スタートの判定 (木に入る直前) まで回す
pub(crate) fn extend_to(t: Instant) {
    CUR.with(|c| {
        if let Some(c) = c.borrow().as_ref() {
            *c.sh.deadline.lock().unwrap() = (t, t);
        }
    });
}

/// 走っている連鎖を止めて待つ (根のカットのループの終わり、`r` なら木に入るとき)
pub(crate) fn stop_current() {
    super::fjlcg1t::end();
    if let Some(c) = CUR.with(|c| c.borrow_mut().take()) {
        c.finish();
    }
}

/// 連鎖が走っているか (主のスレッド)
pub(crate) fn running() -> bool {
    CUR.with(|c| c.borrow().as_ref().is_some_and(|c| !c.all_done()))
}

impl Shared {
    /// `C`: 歩調合わせを終える (主のスレッドから。主の時計を出すのもやめる)
    fn ls_end(&self) {
        if let Some(ls) = &self.ls {
            if ls.on() {
                ls.end();
                crate::ticks::set_publish(None);
            }
        }
    }

    /// `C`: 歩調合わせの間なら、主 (番号 0) として待って今の状態を見る
    fn main_view(&self) -> Option<View> {
        let ls = self.ls.as_ref().filter(|l| l.on())?;
        let r = ls.sync(0, &|| self.stop.load(Ordering::Relaxed) || crate::cancel::is_cancelled());
        Some(ls.view(r, 0))
    }

    /// スレッドが全部終わったか
    pub(crate) fn all_done(&self) -> bool {
        self.running.load(Ordering::Acquire) == 0
    }

    /// 主の暫定解を渡す (`i`)
    pub(crate) fn post_main(&self, z: f64, x: &[f64]) {
        if !has('i') {
            return;
        }
        let mut m = self.main_inc.lock().unwrap();
        if m.as_ref().is_some_and(|(mz, _)| z >= *mz - 1e-9 * mz.abs().max(1.0)) {
            return;
        }
        *m = Some((z, Arc::new(x.to_vec())));
        self.main_ser.fetch_add(1, Ordering::Release);
    }

    /// 主の大域的な境界を渡す (`b`、根の問題の空間)
    pub(crate) fn post_bounds(&self, lo: &[f64], up: &[f64]) {
        if !has('b') {
            return;
        }
        let mut b = self.bounds.lock().unwrap();
        let (l, u) = match b.as_ref() {
            Some((v, old)) if *v == self.root_ver.load(Ordering::Acquire) && old.0.len() == lo.len() => ((0..lo.len()).map(|j| lo[j].max(old.0[j])).collect(), (0..lo.len()).map(|j| up[j].min(old.1[j])).collect()),
            _ => (lo.to_vec(), up.to_vec()),
        };
        *b = Some((self.root_ver.load(Ordering::Acquire), Arc::new((l, u))));
        self.bnd_ser.fetch_add(1, Ordering::Release);
    }
}

/// 試作 `ENOMOTO_MIP_FJLCG1T`: この求解で 1 スレッドの交互の連鎖 ([`Baton`]) を立てるか (最初の求解の [`arm`] で決める)
static BATON_MODE: AtomicBool = AtomicBool::new(false);

/// `FJLCG1T`: 交互の連鎖が走っているか (主のスレッド)
pub(crate) fn baton_on() -> bool {
    BATON_MODE.load(Ordering::Relaxed) && CUR.with(|c| c.borrow().as_ref().is_some_and(|c| c.sh.baton.is_some() && !c.all_done()))
}

/// `FJLCG1T`: 交互の連鎖が付いているか (worker が期限で先に終わっていても真)。主が連鎖を止めて残りの解を受け取る判定に使う
/// ([`baton_on`] は worker が終わると偽になり、根の LP の時間切れと worker の期限が重なると受け渡し箱を読まずに返していた。
/// neos-873061、analysis/structheur_20261218 の 14.5 節)
pub(crate) fn baton_attached() -> bool {
    BATON_MODE.load(Ordering::Relaxed) && CUR.with(|c| c.borrow().as_ref().is_some_and(|c| c.sh.baton.is_some()))
}

/// `FJLCG1T`: worker に `secs` 秒渡し、休みに入るまで待つ (主はその間動かない)。使った秒を返す (連鎖がなければ 0)
pub(crate) fn baton_give(secs: f64) -> f64 {
    let Some(sh) = CUR.with(|c| c.borrow().as_ref().filter(|c| !c.all_done()).map(|c| c.sh.clone())) else { return 0.0 };
    let Some(b) = sh.baton.as_ref() else { return 0.0 };
    let t = Instant::now();
    let mut g = b.m.lock().unwrap();
    g.gen += 1;
    g.until = Some(t + Duration::from_secs_f64(secs.max(0.0)));
    let my = g.gen;
    b.cv.notify_all();
    // worker が休みに入る (この回の番号を書く) か、抜けるまで待つ
    while g.parked < my {
        if sh.running.load(Ordering::Acquire) == 0 || sh.stop.load(Ordering::Relaxed) {
            break;
        }
        g = b.cv.wait_timeout(g, Duration::from_millis(5)).unwrap().0;
    }
    g.until = None;
    t.elapsed().as_secs_f64()
}

/// `FJLCG1T`: 連鎖のスレッドの最良の解を、根の問題の空間で返す (版が根より古ければ根の問題へ写す。根に入る前・写せないときは `None`)。
/// 主が受け取り口に来られない間 (根の LP の後・連鎖を止めるとき) に、主が直接受け取る ([`super::solver`] の `take_chain_now`)
pub(crate) fn chain_best_root() -> Option<Vec<f64>> {
    CUR.with(|c| {
        let c = c.borrow();
        let sh = &c.as_ref()?.sh;
        let (ver, _, x) = sh.best.lock().unwrap().clone()?;
        let rv = sh.root_ver.load(Ordering::Acquire);
        if ver == rv {
            return Some(x.to_vec());
        }
        let (ev, q) = sh.epoch();
        if ev == rv { map_to(&q, &x) } else { None }
    })
}

/// `FJLCG1T`: 連鎖のスレッドの最良の目的値 (成果を数える。版の問題の空間)
pub(crate) fn chain_best_z() -> Option<f64> {
    CUR.with(|c| c.borrow().as_ref().and_then(|c| c.sh.best.lock().unwrap().as_ref().map(|(_, z, _)| *z)))
}

thread_local! {
    /// 試作 `ENOMOTO_MIP_FJLCG1T` の `u` ([`super::fjlcg1t`]): 前処理の 1 スレッドの FJ・Local-MIP の窓 ([`pre1t_fj`]) が使った秒
    /// (worker が版を替えて探し始める用意の秒の見積もり。用意 + 探しなので多めに出る。回っていなければ 0)
    static PRE1T_SECS: std::cell::Cell<f64> = const { std::cell::Cell::new(0.0) };
}

/// `FJLCG1T` の `u`: [`PRE1T_SECS`] の値
pub(crate) fn pre1t_secs() -> f64 {
    PRE1T_SECS.with(|c| c.get())
}
